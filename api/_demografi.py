"""
Demografi creator per provinsi (halaman Demografi, user 26 Nov 2026) dari tab daftar creator kumulatif.
Hanya baris dengan Status Produk "Delivered" yang dihitung (permintaan user 26 Nov 2026).
Jumlah creator = username unik gabungan SV + LS, ditambah baris username dobel di satu tab (dihitung sebagai creator
terpisah supaya sama dengan hitungan tim, user 26 Nov 2026).

PRIVASI: kolom Alamat berisi data pribadi (nama, nomor HP, alamat rumah). Dibaca HANYA di server untuk mengambil nama
provinsi; yang dikirim ke browser hanya angka agregat per provinsi + nomor baris yang provinsinya tidak dikenali.
Username, nama, nomor HP dan teks alamat tidak boleh masuk payload, log, atau peringatan.
"""

import difflib
import re

# nama baku (sama dengan peta-indonesia.json) -> ejaan lain, ditulis tanpa spasi & tanda baca
PROVINCES = {
    'Aceh': ['nanggroeacehdarussalam', 'nad'],
    'Sumatera Utara': ['sumut', 'sumaterautara'],
    'Sumatera Barat': ['sumbar'],
    'Riau': [],
    'Kepulauan Riau': ['kepri', 'kepriau', 'kepulauanriau'],
    'Jambi': [],
    'Sumatera Selatan': ['sumsel'],
    'Kepulauan Bangka Belitung': ['bangkabelitung', 'babel', 'kepbangkabelitung', 'bangkabelitungislands'],
    'Bengkulu': [],
    'Lampung': [],
    'DKI Jakarta': ['jakarta', 'dki', 'jakartaraya', 'daerahkhususibukotajakarta', 'jakartapusat', 'jakartautara',
                    'jakartabarat', 'jakartaselatan', 'jakartatimur', 'dkjakarta'],
    'Jawa Barat': ['jabar', 'westjava'],
    'Banten': [],
    'Jawa Tengah': ['jateng', 'centraljava'],
    'DI Yogyakarta': ['yogyakarta', 'diy', 'diyogyakarta', 'daerahistimewayogyakarta', 'jogja', 'jogjakarta', 'yogya',
                      'dijogjakarta', 'dijogja', 'diyogya'],
    'Jawa Timur': ['jatim', 'eastjava'],
    'Bali': [],
    'Nusa Tenggara Barat': ['ntb'],
    'Nusa Tenggara Timur': ['ntt'],
    'Kalimantan Barat': ['kalbar'],
    'Kalimantan Tengah': ['kalteng'],
    'Kalimantan Selatan': ['kalsel'],
    'Kalimantan Timur': ['kaltim'],
    'Kalimantan Utara': ['kaltara', 'kalut'],
    'Sulawesi Utara': ['sulut'],
    'Gorontalo': [],
    'Sulawesi Tengah': ['sulteng'],
    'Sulawesi Barat': ['sulbar'],
    'Sulawesi Selatan': ['sulsel'],
    'Sulawesi Tenggara': ['sultra'],
    'Maluku': [],
    'Maluku Utara': ['malut'],
    'Papua': [],
    'Papua Barat': [],
    'Papua Barat Daya': [],
    'Papua Tengah': [],
    'Papua Pegunungan': [],
    'Papua Selatan': [],
}


def squash(s):
    """huruf saja, tanpa kata "provinsi"/"prov"; "sumatra" disamakan dengan "sumatera" """
    s = re.sub(r'\b(provinsi|propinsi|prov|prop)\b\.?', ' ', str(s).lower())
    s = re.sub(r'[^a-z]', '', s).replace('provinsi', '').replace('propinsi', '')
    return s.replace('sumatra', 'sumatera')


ALIAS = {}
for _name, _others in PROVINCES.items():
    for _a in [_name] + _others:
        ALIAS[squash(_a)] = _name
# alias cukup panjang untuk dicari di dalam teks yang lebih panjang ("jawabaratindonesia"); terpanjang dulu
LONG = sorted((a for a in ALIAS if len(a) >= 6), key=len, reverse=True)
# nama lengkap di teks alamat bebas (cadangan): boleh ada spasi di antara kata, harus berdiri sebagai kata
_FULL = sorted({n.lower() for n in PROVINCES} | {'yogyakarta', 'jakarta', 'jawabarat', 'jawatengah', 'jawatimur'},
               key=len, reverse=True)
FULL_RX = re.compile(r'(?<![a-z])(' + '|'.join(r'\s*'.join(map(re.escape, n.split())) for n in _FULL) + r')(?![a-z])')
# "Jalan Sumatera Utara No. 3" = nama jalan, bukan provinsi
STREET_RX = re.compile(r'\b(jl|jln|jalan|gg|gang)\b\.?\s*$')


def match_field(text):
    """isi baris "Provinsi : ..." -> nama baku / None"""
    s = squash(text)
    if not s:
        return None
    if s in ALIAS:
        return ALIAS[s]
    inside = next((a for a in LONG if a in s), None)
    if inside:
        return ALIAS[inside]
    close = difflib.get_close_matches(s, [a for a in ALIAS if len(a) >= 5], n=1, cutoff=0.84)  # salah ketik: "Banaten"
    return ALIAS[close[0]] if close else None


def province_of(address):
    """alamat (teks bebas dari form) -> nama provinsi baku / None. Utama: baris "Provinsi : X". Cadangan: nama provinsi
    yang tertulis di mana pun di alamat (yang paling belakang, karena provinsi ditulis di akhir)."""
    text = str(address)
    for field in re.findall(r'(?im)^[ \t]*(?:provinsi|propinsi)[ \t]*[:=][ \t]*(.*)$', text):
        found = match_field(field)
        if found:
            return found
    low = re.sub(r'(?im)^[ \t]*(username|nama lengkap)[ \t]*[:=].*$', ' ', text).lower().replace('sumatra', 'sumatera')
    hits = [m for m in FULL_RX.finditer(low) if not STREET_RX.search(low[:m.start()])]
    return ALIAS.get(squash(hits[-1].group(1))) if hits else None


DELIVERED = 'delivered'  # isi kolom Status Produk yang dihitung (tanpa beda huruf besar & spasi tepi)


def norm_head(v):
    return re.sub(r'\s+', '', str(v)).lower()


def build(titles, batch, cfg, num, col_letter, quote):
    """cfg = {'sv'|'ls': {'tab', 'content': header jumlah konten, 'gmv': header GMV}}.
    -> {'provinces': [...], 'unknown': {...}, 'totals': {...}, 'sources': {...}, 'skipped': {...}, 'warnings': [...]}"""
    cell = lambda r, i: r[i] if i < len(r) else ''  # noqa: E731
    warnings, found = [], {}
    for kind, c in cfg.items():
        tab = next((t for t in titles if t.strip() == c['tab']), None)
        if tab:
            found[kind] = tab
        else:
            warnings.append(f'Tab "{c["tab"]}" tidak ditemukan.')

    cols = {}
    heads = batch([f'{quote(t)}!A1:Z40' for t in found.values()]) if found else []
    for (kind, tab), rows in zip(found.items(), heads):
        h = next((i for i, r in enumerate(rows) if 'creatorusername' in [norm_head(v) for v in r]), None)
        if h is None:
            warnings.append(f'Tab "{tab}": baris header "CreatorUsername" tidak ditemukan di 40 baris pertama.')
            continue
        head = [norm_head(v) for v in rows[h]]
        want = {'user': 'CreatorUsername', 'addr': 'Alamat', 'status': 'Status Produk', 'content': cfg[kind]['content'],
                'gmv': cfg[kind]['gmv']}
        lost = [n for n in want.values() if head.count(norm_head(n)) != 1]
        if lost:
            warnings.append(f'Tab "{tab}": kolom {", ".join(lost)} tidak ditemukan (atau ada lebih dari satu).')
            continue
        cols[kind] = (tab, h + 2, {k: head.index(norm_head(n)) for k, n in want.items()})  # h + 2 = baris data (1-based)

    plan = [(kind, key, f'{quote(tab)}!{col_letter(i)}{first}:{col_letter(i)}')
            for kind, (tab, first, idx) in cols.items() for key, i in idx.items()]
    got = {}
    for (kind, key, _), v in zip(plan, batch([p[2] for p in plan]) if plan else []):
        got.setdefault(kind, {})[key] = v

    # username -> {'prov', 'sv': [konten, gmv, baris pertama, jumlah baris], 'ls': [...], 'addr': ada isi alamat?}
    creators, duplicates = {}, 0
    skipped = {}  # jenis -> jumlah baris ber-username yang statusnya bukan Delivered
    for kind, (tab, first, _) in cols.items():
        v, dupes = got.get(kind, {}), []  # nomor baris username dobel di tab ini
        skipped[kind] = 0
        for i, ur in enumerate(v.get('user', [])):
            u = str(cell(ur, 0)).strip().lower()
            if not u:
                continue
            if str(cell(cell(v.get('status', []), i) or [], 0)).strip().lower() != DELIVERED:
                skipped[kind] += 1  # disaring sebelum cek dobel: baris Delivered milik username yang sama tetap dihitung
                continue
            c = creators.setdefault(u, {'prov': None, 'addr': False})
            address = str(cell(cell(v.get('addr', []), i) or [], 0)).strip()
            content = num(cell(cell(v.get('content', []), i) or [], 0))
            gmv = num(cell(cell(v.get('gmv', []), i) or [], 0))
            if kind in c:  # username dobel di satu tab: ikut dihitung (jumlah, konten dan GMV)
                dupes.append(first + i)
                c[kind][0] += content
                c[kind][1] += gmv
                c[kind][3] += 1
            else:
                c[kind] = [content, gmv, first + i, 1]
            c['addr'] = c['addr'] or bool(address)
            c['prov'] = c['prov'] or province_of(address)
        if dupes:
            duplicates += len(dupes)
            warnings.append(f'{len(dupes)} baris dengan username dobel di tab "{tab}" ikut dihitung sebagai creator '
                            f'terpisah (baris {", ".join(map(str, dupes[:15]))}{" …" if len(dupes) > 15 else ""}).')

    blank = lambda: {'creators': 0, 'sv': 0, 'ls': 0, 'video': 0, 'live': 0, 'gmvSv': 0, 'gmvLs': 0}  # noqa: E731
    per, unknown, totals = {}, blank(), blank()
    rows_unknown, empty = {k: [] for k in cols}, 0
    for c in creators.values():
        target = per.setdefault(c['prov'], blank()) if c['prov'] else unknown
        for box in (target, totals):
            box['creators'] += 1 + sum(c[kind][3] - 1 for kind in cols if kind in c)
            for kind, count_key, gmv_key in (('sv', 'video', 'gmvSv'), ('ls', 'live', 'gmvLs')):
                if kind in c:
                    box[kind] += c[kind][3]
                    box[count_key] += c[kind][0]
                    box[gmv_key] += c[kind][1]
        if not c['prov']:
            empty += not c['addr']
            for kind in cols:
                if kind in c:
                    rows_unknown[kind].append(c[kind][2])

    rounded = lambda box: {k: round(v) for k, v in box.items()}  # noqa: E731
    return {
        'provinces': sorted(({'name': n, **rounded(b)} for n, b in per.items()), key=lambda p: (-p['creators'], p['name'])),
        'unknown': {**rounded(unknown), 'emptyAddress': empty,
                    'rows': {k: sorted(v)[:15] for k, v in rows_unknown.items() if v}},
        'totals': rounded(totals),
        'sources': {k: t for k, (t, _, _) in cols.items()},
        'skipped': skipped,
        'duplicates': duplicates,
        'warnings': warnings,
    }


ADDR_TAB = 'ALAMAT CREATOR'  # Cussons: Username, Provinsi, Kota saja (tanpa nama, HP, alamat rumah)


def build_roster(months, titles, batch, quote):
    """Peta Cussons: SEMUA creator di tab Creator Performance (username unik), provinsi dari tab ALAMAT CREATOR.
    GMV & konten = angka dashboard (bukan kolom konten tab Creator Performance). None = tab alamat belum ada."""
    tab = next((t for t in titles if t.strip() == ADDR_TAB), None)
    if not tab:
        return None
    rows = batch([f'{quote(tab)}!A1:B'])[0]
    if [norm_head(v) for v in (rows[0] if rows else [])][:2] != ['username', 'provinsi']:
        return {'error': f'Header tab {ADDR_TAB} tidak sesuai (kolom A Username, B Provinsi).'}
    prov, listed = {}, set()
    for r in rows[1:]:
        u = str(r[0]).strip().lower().lstrip('@').strip() if r else ''
        if u and u not in listed:
            listed.add(u)
            prov[u] = match_field(r[1]) if len(r) > 1 else None
    blank = lambda: {'creators': 0, 'sv': 0, 'ls': 0, 'video': 0, 'live': 0, 'gmvSv': 0, 'gmvLs': 0, 'gmvSl': 0}  # noqa: E731
    people = {}
    for mo in months:
        for c in mo['creators']:
            x = people.setdefault(str(c[0]).strip().lower().lstrip('@').strip(), [0] * 5)  # video, live, ls, sv, sl
            x[0] += sum(c[5] or [])
            x[1] += sum(c[6] or [])
            for slots in (c[3] or [], c[4] or []):
                for j in range(3):
                    x[2 + j] += sum(slots[j::3])
    per, unknown, totals, empty = {}, blank(), blank(), 0
    for u, (vid, live, ls, sv, sl) in people.items():
        p = prov.get(u)
        empty += u not in listed
        for box in (per.setdefault(p, blank()) if p else unknown, totals):
            for k, v in (('creators', 1), ('sv', 1 if vid else 0), ('ls', 1 if live else 0), ('video', vid), ('live', live),
                         ('gmvSv', sv), ('gmvLs', ls), ('gmvSl', sl)):
                box[k] += v
    rounded = lambda box: {k: round(v) for k, v in box.items()}  # noqa: E731
    return {'mode': 'roster', 'provinces': sorted(({'name': n, **rounded(b)} for n, b in per.items()),
                                                  key=lambda p: (-p['creators'], p['name'])),
            'unknown': {**rounded(unknown), 'emptyAddress': empty, 'rows': {}}, 'totals': rounded(totals),
            'sources': {'alamat': tab}, 'skipped': {}, 'duplicates': 0, 'warnings': []}


# ---------- Peta Creator internal Blood (user 10 Des 2026) ----------
# Tab "Kreator List <bulan>" (header "Username tiktok", "Alamat lengkap"). Hasil: {username: provinsi | None}; teks alamat
# tidak pernah keluar dari server. Angka creator & GMV dihitung di browser dari baris creator periode terpilih, jadi sama
# dengan halaman Creator saat filter bulan/minggu/tanggal diubah.
LIST_RX = re.compile(r'^\s*(kreator list|\[kumulatif\] creator list|seeding creator|\[database\] creator)', re.I)
# [Database] Creator Blood (user 22 Des 2026): tab gabungan yang diisi tim CM; dibaca paling dulu, jadi nomor WA/alamat di sana yang menang
_TAB_ORDER = lambda t: 0 if 'database' in t.lower() else 1 if 'kumulatif' in t.lower() else 2  # Kumulatif dibaca lebih dulu (user 11 Des 2026)

# kode pos -> provinsi (2 digit awal; cadangan terakhir kalau provinsi & kota tidak terbaca)
POS2 = {}
for _rng, _prov in [((10, 14), 'DKI Jakarta'), ((15, 15), 'Banten'), ((42, 42), 'Banten'), ((16, 17), 'Jawa Barat'), ((40, 41), 'Jawa Barat'),
                    ((43, 46), 'Jawa Barat'), ((50, 54), 'Jawa Tengah'), ((56, 59), 'Jawa Tengah'), ((55, 55), 'DI Yogyakarta'),
                    ((60, 69), 'Jawa Timur'), ((20, 22), 'Sumatera Utara'), ((23, 24), 'Aceh'), ((25, 27), 'Sumatera Barat'), ((28, 28), 'Riau'),
                    ((29, 29), 'Kepulauan Riau'), ((30, 32), 'Sumatera Selatan'), ((33, 33), 'Kepulauan Bangka Belitung'), ((34, 35), 'Lampung'),
                    ((36, 37), 'Jambi'), ((38, 39), 'Bengkulu'), ((70, 72), 'Kalimantan Selatan'), ((73, 74), 'Kalimantan Tengah'),
                    ((75, 76), 'Kalimantan Timur'), ((77, 77), 'Kalimantan Utara'), ((78, 79), 'Kalimantan Barat'), ((80, 82), 'Bali'),
                    ((83, 84), 'Nusa Tenggara Barat'), ((85, 87), 'Nusa Tenggara Timur'), ((90, 92), 'Sulawesi Selatan'), ((93, 93), 'Sulawesi Tenggara'),
                    ((94, 94), 'Sulawesi Tengah'), ((95, 95), 'Sulawesi Utara'), ((96, 96), 'Gorontalo'), ((97, 97), 'Maluku'), ((98, 99), 'Papua')]:
    for _k in range(_rng[0], _rng[1] + 1):
        POS2[_k] = _prov


def _postal_province(text):
    t = str(text)
    m = re.search(r'(?im)kode\s*pos[^\d\n]*(\d{5})', t) or (re.findall(r'(?<!\d)(\d{5})(?!\d)', t) or [None])[-1]
    code = m.group(1) if hasattr(m, 'group') else m
    return POS2.get(int(code[:2])) if code else None


def _city_province(text):
    import _kota
    t = str(text).lower()
    cands = re.findall(r'(?:kab(?:upaten)?\.?|kota)\s*(?:[:=]\s*)?((?:kab(?:upaten)?\.?\s+|kota\s+)?[a-z .]{3,40}?)(?=[,\n\r]|$)', t)
    lab = re.findall(r'(?im)^[ \t]*(?:kab(?:upaten)?\s*/\s*kota|kota\s*/\s*kab(?:upaten)?|kota|kabupaten)[ \t]*[:=][ \t]*(.*)$', t)
    for c in lab + cands:
        words = re.sub(r'[^a-z ]', ' ', c).split()
        for drop in range(min(3, len(words))):
            w = words[:len(words) - drop]
            if not w:
                break
            s = ''.join(w)
            for pre in ('kota', 'kabupaten', 'kab'):
                if s.startswith(pre) and len(s) > len(pre):
                    b = s[len(pre):]
                    hit = _kota.FULL.get(('kabupaten' if pre == 'kab' else pre) + b) or _kota.BASE.get(b)
                    if hit:
                        return hit
            hit = _kota.FULL.get('kabupaten' + s) or _kota.FULL.get('kota' + s) or _kota.BASE.get(s)
            if hit:
                return hit
    return None


def _wa(v):
    """Nomor WA -> format 62xxx untuk wa.me, atau '' kalau tidak terbaca."""
    d = re.sub(r'\D', '', str(v or ''))
    if d.startswith('0'):
        d = '62' + d[1:]
    elif d.startswith('8'):
        d = '62' + d
    return d if d.startswith('62') and 10 <= len(d) <= 15 else ''


def creator_provinces(titles, batch, quote):
    """-> {'prov': {username: provinsi|None}, 'tabs': [...]} atau None kalau tab daftar creator tidak ada."""
    tabs = sorted((t for t in titles if LIST_RX.match(t)), key=_TAB_ORDER)
    if not tabs:
        return None
    out, used, wa = {}, [], {}
    for tab, rows in zip(tabs, batch([f'{quote(t)}!A1:Z4000' for t in tabs])):
        h = next((i for i, r in enumerate(rows[:20]) if any('username' in norm_head(v) for v in r)), None)
        if h is None:
            continue
        head = [norm_head(v) for v in rows[h]]
        ui = next(i for i, v in enumerate(head) if 'username' in v)
        ai = next((i for i, v in enumerate(head) if v.startswith('alamat')), None)
        # nomor WA (user 22 Des 2026): "Nomor whatsapp aktif" (Kreator List/Seeding) atau "No HP" (Kumulatif)
        wi = next((i for i, v in enumerate(head) if 'whatsapp' in v or v.replace('.', '') in ('nohp', 'nomorhp', 'nowa', 'nomorwa')), None)
        if ai is None and wi is None:
            continue
        if ai is not None:
            used.append(tab)
        for r in rows[h + 1:]:
            u = str(r[ui] if ui < len(r) else '').strip().lower().lstrip('@').strip()
            u = re.sub(r'^https?://(www\.)?tiktok\.com/@', '', u).split('?')[0].strip('/ ')
            if not u:
                continue
            if wi is not None and u not in wa:
                n = _wa(r[wi] if wi < len(r) else '')
                if n:
                    wa[u] = n
            if ai is None:
                continue
            a = r[ai] if ai < len(r) else ''
            p = (province_of(a) or _city_province(a) or _postal_province(a)) if str(a).strip() else None
            if p or u not in out:
                out[u] = p or out.get(u)
    return {'prov': out, 'tabs': used, 'wa': wa}
