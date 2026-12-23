"""
Payload dashboard EXTERNAL brand (project Vercel terpisah, env EXTERNAL_BRAND=npure; user 27 Nov 2026).
Menu meniru dashboard klien Blood: Ringkasan, Creator, Produk, Konten, Kampanye, Peta Creator, report.

ATURAN: payload disusun dengan DAFTAR PUTIH. Yang tidak disebut di sini tidak dikirim: peringatan data sheet, nama
sheet/tab, nomor baris, data brand lain, link form pendaftaran & link responses kampanye, dan data pribadi creator.
Angka dihitung sama dengan dashboard internal (GMV = rincian per creator; video/live bulanan = angka resmi Performance).
"""

import calendar
import datetime
import re

CAMPAIGN_TAB = 'Strategy and Plan Activity'
LIVE_TAB = 'Live Streaming'
# kolom kampanye yang boleh tampil: kunci -> header (tanpa beda huruf besar & spasi). Link Form / Link responses TIDAK ada.
CAMPAIGN_COLS = {
    'name': 'categoryactivity', 'product': 'productfocus', 'mechanism': 'mechanism', 'detail': 'detail',
    'hashtag': 'hashtag', 'period': 'periode', 'announce': 'tanggalpengumuman', 'prize': 'hadiah',
    'prizeTotal': 'totalvaluehadiah', 'participants': '#ofaffiliateparticipants',
    'output': '#ofcontent/gmv/lsgenerated', 'winners': 'winner&recapsv/gmv',
}
# per brand: tab kampanye, tab live, dan header kolom (Cussons: tab STRATEGY & ACTIVATION PLAN)
BRAND_CFG = {
    'npure': {'campaign': CAMPAIGN_TAB, 'live': LIVE_TAB, 'cols': CAMPAIGN_COLS},
    'cussons': {'campaign': 'STRATEGY & ACTIVATION PLAN', 'live': 'LIVE STREAMING', 'cols': {
        'name': 'categoryactivity', 'product': 'tier/group', 'mechanism': 'mechanism', 'detail': 'detail', 'hashtag': 'hashtag',
        'period': 'periode', 'announce': 'tanggalpengumuman', 'prize': 'hadiah', 'prizeTotal': 'value',
        'participants': 'affiliatessubmission', 'output': '#ofcontentsv', 'winners': 'linkrecapofcreator&video'}},
}
MONTHS = {'jan': 1, 'feb': 2, 'mar': 3, 'apr': 4, 'mei': 5, 'may': 5, 'jun': 6, 'jul': 7, 'agu': 8, 'aug': 8, 'sep': 9,
          'okt': 10, 'oct': 10, 'nov': 11, 'des': 12, 'dec': 12}
URL_RX = re.compile(r'(?:https?://|www\.|forms\.gle/|docs\.google\.com/|bit\.ly/)\S+', re.I)


def cell(row, i):
    return row[i] if i is not None and i < len(row) else ''


def clean(v, limit=2000):
    """teks sel -> aman ditampilkan: link dibuang, spasi dirapikan, "-" = kosong"""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    s = URL_RX.sub('', str(v)).replace('\r', '')
    s = '\n'.join(re.sub(r'[ \t]+', ' ', line).strip() for line in s.split('\n'))
    s = re.sub(r'\n{3,}', '\n\n', s).strip()
    return '' if s in ('-', '–', '—') else s[:limit]


def parse_period(text, year):
    """"1–30 SEP 2026" / "21-27 sept" -> (bulan, dari, sampai); tidak terbaca -> None (tidak ditebak)"""
    m = re.search(r'(\d{1,2})\s*[-–—]\s*(\d{1,2})\s*([A-Za-z]{3,})', str(text))
    mm = m and MONTHS.get(m.group(3)[:3].lower())
    if not mm:
        return None
    a, b = int(m.group(1)), int(m.group(2))
    return (mm, a, b) if 1 <= a <= b <= calendar.monthrange(year, mm)[1] else None


def parse_campaigns(rows, year, cols=CAMPAIGN_COLS):
    """tab "Strategy and Plan Activity": baris judul bulan (hanya kolom A) lalu baris kampanye."""
    norm = lambda v: re.sub(r'\s+', '', str(v)).lower()  # noqa: E731
    h = next((i for i, r in enumerate(rows) if 'categoryactivity' in [norm(v) for v in r]), None)
    if h is None:
        return []
    head = [norm(v) for v in rows[h]]
    idx = {k: head.index(n) if n in head else None for k, n in cols.items()}
    out, month = [], None
    for r in rows[h + 1:]:
        filled = [str(v).strip() for v in r if str(v).strip()]
        if not filled:
            continue
        first = str(cell(r, idx['name'])).strip()
        if len(filled) == 1 and MONTHS.get(filled[0][:3].lower()):  # judul bulan: di kolom mana pun (Cussons: kolom A)
            month = MONTHS[filled[0][:3].lower()]
            continue
        c = {k: clean(cell(r, i)) for k, i in idx.items()}
        if not c['name'] or month is None:
            continue
        if not c['hashtag'].startswith('#'):  # kolom hashtag kadang berisi catatan lain
            c['hashtag'] = ''
        if c['product'].lower() == 'product focus':  # sisa teks header di baris data
            c['product'] = ''
        p = parse_period(c['period'], year)
        c.update(year=year, month=p[0] if p else month, **{'from': p[1] if p else None, 'to': p[2] if p else None})
        out.append(c)
    return out


def duration_minutes(v):
    """"0:32:00" atau pecahan hari (angka sheet) -> menit; lainnya None"""
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return round(v * 1440) if 0 < v < 2 else None
    m = re.fullmatch(r'(\d{1,3}):(\d{2})(?::(\d{2}))?', str(v).strip())
    return round(int(m.group(1)) * 60 + int(m.group(2)) + int(m.group(3) or 0) / 60) if m else None


def read_lives(titles, batch, content_columns, num, live_tab=LIVE_TAB):
    """sesi live ber-GMV -> [(tahun, bulan, hari, username, menit | None, gmv)]; tab tidak dikenali -> []"""
    tab = next((t for t in titles if t.strip() == live_tab), None)
    if not tab:
        return []
    q = "'" + tab.replace("'", "''") + "'"
    need = {'count': ('Count',), 'date': ('Date',), 'month': ('Month',), 'year': ('Year',), 'gmv?': ('GMV',),
            'dur?': ('Duration',)}
    cmap, err = content_columns(batch([f'{q}!A1:AZ300'])[0], need)
    if err or 'gmv' not in cmap:
        return []
    L = lambda i: chr(65 + i) if i < 26 else chr(64 + i // 26) + chr(65 + i % 26)  # noqa: E731
    keys = [k for k in ('user', 'date', 'month', 'year', 'gmv', 'dur') if k in cmap]
    cols = dict(zip(keys, batch([f'{q}!{L(cmap[k])}:{L(cmap[k])}' for k in keys])))
    one = lambda k, i: cell(cell(cols.get(k, []), i) or [], 0)  # noqa: E731
    out = []
    for i in range(len(cols['user'])):
        u, gmv = str(one('user', i)).strip(), num(one('gmv', i))
        d, m, y = (num(one(k, i)) for k in ('date', 'month', 'year'))
        if u and gmv > 0 and d and m and y:
            out.append((int(y), int(m), int(d), u.lower(), duration_minutes(one('dur', i)), round(gmv)))
    return out


def month_out(mo, videos, lives, generated):
    y, m = (int(x) for x in mo['key'].split('-'))
    days = calendar.monthrange(y, m)[1]
    broken = bool(mo.get('weekError'))
    avail = mo.get('gmvAvail')
    target, official = mo.get('target') or {}, mo.get('official') or {}
    tw = lambda key, n: ((target.get(key) or [None] * 5) + [None] * 5)[n - 1]  # noqa: E731
    slot = lambda arr, k: arr[k] if arr else 0  # noqa: E731

    # SAMA DENGAN INT (index.html, persiapan bulan & periodSummary; user 23 Des 2026): minggu yang dihitung, cut off,
    # status konten per creator dan jumlah video/live memakai aturan yang persis sama, supaya angka INT = EXT.
    src = mo.get('creators', [])
    avail_c, part = mo.get('contentAvail') or {}, mo.get('contentPartial') or {}
    known = lambda kind: avail_c.get(kind) is not False and not part.get(kind)  # noqa: E731  (contentKnown)
    vid_ok, live_ok = known('video'), known('live')
    wk_tot = []
    for w in mo.get('weeks', []):
        k = w['n'] - 1
        g = sum(slot(c[3], k * 3 + j) + slot(c[4], k * 3 + j) for c in src for j in range(3))
        v = sum(slot(c[5], k) for c in src) + sum((a or [0] * 5)[k] or 0 for a in (mo.get('vbExtra') or {}).values())
        lv = sum(slot(c[6], k) for c in src)
        wk_tot.append((w, g, v, lv))
    na = [w['n'] for w, *_ in wk_tot if avail and avail[w['n'] - 1] is False]
    with_data = [w['n'] for w, g, v, lv in wk_tot if (not w['n'] in na if avail else (g > 0 or v > 0 or lv > 0))]
    last = with_data[-1] if with_data else 0
    complete = generated >= datetime.date(y + (m == 12), m % 12 + 1, 1)
    ws = [w['n'] for w, *_ in wk_tot if (complete or w['n'] <= (last or len(wk_tot))) and w['n'] not in na]  # weeksOf(mo, 0)

    creators, channels, posting = [], [0, 0, 0], 0
    for c in src:
        g = [sum(slot(c[3], (n - 1) * 3 + j) + slot(c[4], (n - 1) * 3 + j) for n in ws) for j in range(3)]
        channels = [a + b for a, b in zip(channels, g)]
        vid, live = sum(slot(c[5], n - 1) for n in ws), sum(slot(c[6], n - 1) for n in ws)
        err = c[7] if len(c) > 7 and c[7] else 0
        c_known = avail_c.get('video') is not False and avail_c.get('live') is not False and not err & 3
        konten = round(vid + live)
        posting += 1 if konten > 0 else 0
        # jumlah konten untuk Proyeksi & Plan; None = status 'tak-tahu' di INT (0 konten dan rincian tidak terbaca)
        creators.append([c[0], *(round(v) for v in g), konten if konten > 0 or c_known else None])

    weeks = []
    for w, g_, v_, lv_ in ([] if broken else wk_tot):
        n, k = w['n'], w['n'] - 1
        has = n not in na
        g = [sum(slot(c[3], k * 3 + j) + slot(c[4], k * 3 + j) for c in src) for j in range(3)]
        weeks.append({'n': n, 'from': w['from'], 'to': w['to'],
                      'ls': round(g[0]) if has else None, 'sv': round(g[1]) if has else None,
                      'sl': round(g[2]) if has else None, 'target': tw('weekly', n) or None,
                      'vid': round(v_), 'live': round(lv_),
                      'tVid': tw('weeklySv', n) or None, 'tLive': tw('weeklyLs', n) or None})

    # cut off = hari data (sama dengan INT): bulan sudah lewat -> penuh; selain itu hari terakhir yang ada GMV harian,
    # kalau tidak ada data harian -> tanggal akhir minggu terakhir yang ada datanya
    daily = mo.get('daily') or {}
    last_gmv = max((k + 1 for k, t in enumerate(daily.get('total') or []) if any(t)), default=0)
    last_wk = next((w for w, *_ in wk_tot if w['n'] == last), None)
    cutoff = days if complete else min(days, last_gmv or (last_wk['to'] if last_wk else 0))

    sum_vid = sum(v for _, _, v, _ in wk_tot) if vid_ok else None
    sum_live = sum(lv for _, _, _, lv in wk_tot) if live_ok else None
    actual = lambda key, fallback: official.get(key) if official.get(key) is not None else fallback  # noqa: E731
    roster = {c[0].lower(): c[0] for c in mo.get('creators', [])}
    prefix = mo['key'] + '-'
    best_videos = sorted((v for v in videos if v[0].startswith(prefix)), key=lambda v: -v[3])[:10]
    best_lives = sorted((r for r in lives if (r[0], r[1]) == (y, m) and r[3] in roster), key=lambda r: -r[5])[:10]
    products = sorted((p for p in mo.get('products', []) if p[3] or p[4]), key=lambda p: -p[3])

    return {
        'key': mo['key'], 'year': y, 'm': m, 'days': days, 'cutoff': cutoff, 'broken': broken,
        'lastWeek': last, 'complete': complete,  # sama dengan INT mo._last / mo._complete (minggu periode & pembanding)
        'weeks': weeks, 'channels': dict(zip(('ls', 'sv', 'sl'), (round(v) for v in channels))),
        'kpi': {'gmv': [target.get('gmv') or None, round(sum(channels))],
                'creator': [target.get('creator') or None, official.get('acquire')],
                'sv': [target.get('sv') or None, actual('sv', sum_vid)],
                'ls': [target.get('ls') or None, actual('ls', sum_live)]},
        'creators': creators, 'posting': posting,
        # untuk "Kebutuhan untuk capai target" (sama dengan INT periodSummary): video/live dari rincian creator di minggu
        # yang dihitung (None = tab konten tidak terbaca) dan jumlah video ber-GMV bulan ini
        'nVid': round(sum(slot(c[5], n - 1) for c in src for n in ws)) if vid_ok else None,
        'nLive': round(sum(slot(c[6], n - 1) for c in src for n in ws)) if live_ok else None,
        'nConv': sum(1 for v in videos if str(v[0]).startswith(prefix) and v[3] > 0),
        'products': [[p[0], p[1], p[3], p[4]] for p in products],
        'videos': [{'c': v[1], 'd': v[0], 'gmv': v[3], 'p': v[4],
                    'url': f'https://www.tiktok.com/@{v[1]}/video/{v[2]}' if str(v[2]).isdigit() else ''}
                   for v in best_videos],
        'lives': [{'c': roster[r[3]], 'd': f'{r[0]}-{r[1]:02d}-{r[2]:02d}', 'dur': r[4], 'gmv': r[5]} for r in best_lives],
        'daily': {k: daily.get(k) for k in ('total', 'creators', 'content')} if daily else None,
    }


def demografi_out(d):
    """agregat peta saja (tanpa nomor baris, nama tab, atau catatan perbaikan sheet)"""
    if not d or d.get('error') or not d.get('totals'):
        return None
    return {'provinces': d['provinces'], 'totals': d['totals'], 'unknown': d['unknown']['creators'],
            'duplicates': d.get('duplicates', 0), 'roster': d.get('mode') == 'roster'}


def build(brand, data, titles, batch, content_columns, num):
    """data = hasil build_npure (dashboard internal). Bagian tambahan (kampanye, sesi live) gagal -> bagian itu kosong."""
    cfg = BRAND_CFG[brand]
    generated = datetime.datetime.fromisoformat(data['generatedAt']).astimezone(
        datetime.timezone(datetime.timedelta(hours=7))).date()
    year = int(data['months'][-1]['key'][:4]) if data['months'] else generated.year
    campaigns, lives, missing = [], [], []
    try:
        tab = next((t for t in titles if t.strip() == cfg['campaign']), None)
        if tab:
            quoted = "'" + tab.replace("'", "''") + "'"
            campaigns = parse_campaigns(batch([f'{quoted}!A1:Z500'])[0], year, cfg['cols'])
        else:
            missing.append('campaigns')
    except Exception as e:  # noqa: BLE001 -- isi sheet tidak ikut ke log
        print(f'[external] kampanye gagal: {type(e).__name__}')
        missing.append('campaigns')
    try:
        lives = read_lives(titles, batch, content_columns, num, cfg['live'])
    except Exception as e:  # noqa: BLE001
        print(f'[external] sesi live gagal: {type(e).__name__}')
        missing.append('lives')
    videos = data.get('videos') or []
    return {'brand': brand, 'generatedAt': data['generatedAt'],
            'months': [month_out(mo, videos, lives, generated) for mo in data['months']],
            'campaigns': campaigns, 'map': demografi_out(data.get('demografi')), 'missing': missing}
