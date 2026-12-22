"""
Tracker Seeding Sample Blood (user 22 Des 2026).
Sumber paket: tab "[Kumulatif] Creator List Blood" (satu baris = satu paket produk yang dikirim).
SOW per paket: 2 Short Video + 1 Live Streaming, dihitung mulai Tgl Diterima.
Konten dari VIDEO BANK (tanggal per video) dan Live Streaming (tanggal + durasi per sesi), yang sudah dibaca data.py.
Kalau satu creator menerima beberapa paket, konten dihitung untuk paket terakhir yang sudah diterima sebelum tanggal konten.
"""
import datetime
import re

TAB_RX = re.compile(r'^\s*\[kumulatif\] creator list', re.I)
BULAN = {'jan': 1, 'feb': 2, 'mar': 3, 'apr': 4, 'mei': 5, 'may': 5, 'jun': 6, 'jul': 7, 'agu': 8, 'ags': 8, 'aug': 8,
         'sep': 9, 'okt': 10, 'oct': 10, 'nov': 11, 'des': 12, 'dec': 12}
SOW_SV, SOW_LS = 2, 1  # per 1 produk; target paket = jumlah produk x ini (user 22 Des 2026)


def prod_qty(text):
    """Jumlah produk di "Product to send": tiap baris '2x MenstruHeat' = 2, baris tanpa 'Nx' = 1. Kosong -> 1 (paket tetap 1 produk)."""
    n = 0
    for line in str(text or '').splitlines():
        line = line.strip()
        if not line:
            continue
        m = re.match(r'(\d+)\s*[x×]\s*', line, re.I)
        n += int(m.group(1)) if m else 1
    return n or 1


def _norm(v):
    return re.sub(r'[^a-z]', '', str(v).lower())


def parse_tgl(v, year, serial_date):
    """Tanggal dengan tahun meleset jauh (mis. '19/11/16' terbaca 2016) dianggap tahun sheet (user 22 Des 2026)."""
    d = _parse_tgl(v, year, serial_date)
    if d and abs(d.year - year) > 1:
        try:
            return d.replace(year=year)
        except ValueError:  # 29 Feb
            return None
    return d


def _parse_tgl(v, year, serial_date):
    """'11 Oktober', '3 Desember 2026', '03/12/2026', '2026-12-03' atau serial Sheets -> date; lainnya None."""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return serial_date(v)
    s = str(v or '').strip().lower()
    if not s:
        return None
    m = re.match(r'(\d{1,2})\s+([a-z]+)\.?\s*(\d{4})?', s)
    if m and m.group(2)[:3] in BULAN:
        y = int(m.group(3) or year)
    else:
        m2 = re.fullmatch(r'(\d{1,2})[/.-]+(\d{1,2})[/.-]+(\d{4})', s)  # '26/10//2026' (garis dobel) juga
        if m2:
            a, b = int(m2.group(1)), int(m2.group(2))
            day, mon = (b, a) if b > 12 >= a else (a, b)  # '10/23/2026' = bulan/tanggal; selain itu tanggal/bulan
            try:
                return datetime.date(int(m2.group(3)), mon, day)
            except ValueError:
                return None
        m3 = re.fullmatch(r'(\d{4})-(\d{2})-(\d{2})', s)
        try:
            return datetime.date(int(m3.group(1)), int(m3.group(2)), int(m3.group(3))) if m3 else None
        except ValueError:
            return None
    try:
        return datetime.date(y, BULAN[m.group(2)[:3]], int(m.group(1)))
    except ValueError:
        return None


def build(titles, batch, quote, videos, lives, year, serial_date, live_minutes, wa=None):
    """-> {'sow': {'sv': 2, 'ls': 1}, 'tab': ..., 'rows': [[username, nama, bulan, tgl kirim, status produk, tgl diterima ISO|'',
          [[ISO, jumlah video]], [[ISO, menit live]], wa]]} atau None kalau tab tidak ada."""
    tab = next((t for t in titles if TAB_RX.match(t)), None)
    if not tab:
        return None
    rows = batch([f'{quote(tab)}!A1:Z5000'])[0]
    h = next((i for i, r in enumerate(rows[:30]) if any(_norm(v) == 'creatorusername' for v in r)), None)
    if h is None:
        return None
    head = [_norm(v) for v in rows[h]]
    col = lambda *names: next((i for i, v in enumerate(head) if v in names), None)  # noqa: E731
    ci = {'u': col('creatorusername'), 'nama': col('namalengkap'), 'bulan': col('bulan'), 'kirim': col('tgldikirim'),
          'status': col('statusproduct', 'statusproduk'), 'terima': col('tglditerima'), 'prod': col('producttosend', 'produk')}
    g = lambda r, k: (r[ci[k]] if ci[k] is not None and ci[k] < len(r) else '')  # noqa: E731

    pk = []
    for r in rows[h + 1:]:
        u = str(g(r, 'u')).strip().lower().lstrip('@')
        if not u:
            continue
        recv = parse_tgl(g(r, 'terima'), year, serial_date)
        pk.append({'u': u, 'nama': str(g(r, 'nama')).strip(), 'bulan': str(g(r, 'bulan')).strip(),
                   'kirim': str(g(r, 'kirim')).strip(), 'prod': str(g(r, 'prod')).strip(), 'status': str(g(r, 'status')).strip(), 'recv': recv,
                   'recv_raw': str(g(r, 'terima')).strip(), 'sv': {}, 'ls': []})

    by_u = {}
    for p in pk:
        if p['recv']:
            by_u.setdefault(p['u'], []).append(p)
    for lst in by_u.values():
        lst.sort(key=lambda p: p['recv'])

    def owner(u, d):
        cur = None
        for p in by_u.get(u, []):
            if p['recv'] <= d:
                cur = p
        return cur

    for y, m, d, u, c, *rest in videos:
        try:
            dt = datetime.date(y, m, d)
        except ValueError:
            continue
        p = owner(u, dt) if c else None
        if p:
            p['sv'][dt] = p['sv'].get(dt, 0) + int(c)
    for y, m, d, u, c, ex, *rest in lives:
        try:
            dt = datetime.date(y, m, d)
        except ValueError:
            continue
        p = owner(u, dt) if c else None
        if p:
            p['ls'].append([dt, round(live_minutes(ex))])

    # semua tanggal per username (cara hitung kolom Short Video / Live Streaming di sheet: COUNTIFS tanpa tanggal), untuk
    # pencocokan angka dengan sheet & daftar creator yang sudah posting tapi Tgl Diterima kosong (user 22 Des 2026)
    all_sv, all_ls = {}, {}
    for y, m, d, u, c, *rest in videos:
        all_sv[u] = all_sv.get(u, 0) + int(c or 0)
    for y, m, d, u, c, *rest in lives:
        all_ls[u] = all_ls.get(u, 0) + int(c or 0)
    wa = wa or {}
    out = [[p['u'], p['nama'], p['bulan'], p['kirim'], p['status'],
            p['recv'].isoformat() if p['recv'] else '',
            [[d.isoformat(), n] for d, n in sorted(p['sv'].items())],
            [[d.isoformat(), mnt] for d, mnt in sorted(p['ls'])], wa.get(p['u'], ''), p['prod'], prod_qty(p['prod']),
            all_sv.get(p['u'], 0), all_ls.get(p['u'], 0)] for p in pk]
    unparsed = sum(1 for p in pk if p['recv_raw'] and not p['recv'])
    return {'sow': {'sv': SOW_SV, 'ls': SOW_LS}, 'tab': tab, 'rows': out, 'unparsed': unparsed}
