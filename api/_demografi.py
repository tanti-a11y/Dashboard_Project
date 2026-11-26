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
