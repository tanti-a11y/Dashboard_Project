"""
GET /api/data?brand=cussons|npure -> ringkasan dashboard satu brand (JSON).
Baca sheet brand itu pakai service account, scope READ-ONLY. Tidak ada
penulisan ke sheet sama sekali. Tanpa ?brand = cussons (link/klien lama).

Sumber angka resmi = tab "Creator Performance PZ Cussons <Month>'26" (sama dengan
laporan tim). Target dari "Performance <Bulan>". Produk dari "Gabungan TAP&SC <Mon>"
atau "Performa Product" (bulan yang belum punya Gabungan).
Konten per minggu dari "LIVE STREAMING" & " VIDEO BANK".
Hansaplast memakai pembangun yang sama (build(..., 'hansaplast')): produk dari "Summary (1-31 October) ",
VIDEO BANK & target (PHASING) dari spreadsheet Affiliate Tracker, tanpa live dan tanpa target mingguan.

Jalankan langsung (python api/data.py) buat cek total per bulan vs tab Performance.
"""

import calendar
import datetime
import json
import os
import re
import sys
import time
import traceback
import urllib.parse
import uuid
from http.server import BaseHTTPRequestHandler

sys.path.insert(0, os.path.dirname(__file__))
import _auth  # noqa: E402
import _demografi  # noqa: E402
import _seeding  # noqa: E402
import _external  # noqa: E402
import category  # noqa: E402

SPREADSHEET_ID = '1ZBOvn5fReBECSzgXrAS6SNuq7tWDaem9Cf_QhQN4b_8'  # [INT] PZ Cussons
# Brand yang dikenal server (enum tetap, bukan ID sheet dari klien). None = dashboard belum siap.
NPURE_ID = '1DDTEyL4L1Pyn72PejKN0_rZauyYz9Tjf1-XCD77QE_Q'  # [INT] NPURE - Community Performance 2026
BLOOD_ID = '1BLTC_aaBTNzTjQ06fOke-If-Gi0jo5uWBbLlVIxRZ3o'  # [INT] Blood - Community Performance 2026 (struktur mirip NPURE)
HANSA_ID = '1CQTr5QloyRfLTeFqzenpAqg4CwULBO7CyiNfJr_eaII'  # [INT] CONTENT TRACKER HANSAPLAST (Creator Performance + Summary)
# VIDEO BANK & PHASING (target) Hansaplast ada di spreadsheet lain
HANSA_AFF_ID = '12tnwn4Oc_Ppc3gUWV7WUDyDM9qZXd2LNUzJoP0C8rqA'  # 2026_HANSAPLAST x WEI_..._TikTok_Affiliate_Tracker
OUJI_ID = '1MM0Xy4l0RumZR2A8F44wwPYdsLHliGWHnvRD4orZE9A'  # [EXT] Ouji x WEI.ID (struktur mirip Blood; tab & judul beda, lihat NP_CFG)
BRANDS = {'cussons': SPREADSHEET_ID, 'npure': NPURE_ID, 'blood': BLOOD_ID, 'hansaplast': HANSA_ID, 'ouji': OUJI_ID}
# nama sheet/tab untuk pesan di UI; dikirim hanya setelah login (dulu tertulis di index.html, terbaca sebelum login)
LABELS = {
    'cussons': {'sheet': '[INT] PZ Cussons', 'tab': "Creator Performance PZ Cussons <Bulan>'<tahun>"},
    'npure': {'sheet': '[INT] NPURE - Community Performance 2026', 'tab': 'Creator Performance-<Bulan>'},
    'blood': {'sheet': '[INT] Blood - Community Performance 2026', 'tab': 'Creator Performance-<Bulan>'},
    'ouji': {'sheet': '[EXT] Ouji x WEI.ID', 'tab': 'Performa Creator (<Bulan>)'},
    'hansaplast': {'sheet': '[INT] CONTENT TRACKER HANSAPLAST', 'tab': "Creator Performance Hansaplast <Bulan>'<tahun>"},
}
SCOPES = ['https://www.googleapis.com/auth/spreadsheets.readonly']  # sengaja readonly
CACHE_TTL = 3600
REFRESH_MIN_GAP = 60

BULAN_ID = ['', 'Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni', 'Juli',
            'Agustus', 'September', 'Oktober', 'November', 'Desember']

# Kolom (0-based) di tab Creator Performance
CP_USER, CP_LS, CP_SV = 1, 4, 5
CP_SC0, CP_TAP0, CP_TOTAL = 7, 22, 40  # H, W, AO; tiap minggu 3 kolom: LS, SV, SL
CP_COM = 41  # AP: komisi bulanan per creator (tab Creator Performance Cussons)

_cache = {}  # brand -> {'at': waktu ambil, 'data': hasil build}


def parse_num(v):
    """Angka dari sel. None = sel error/rusak (mis. '#N/A', '#REF!'); teks tanpa angka & kosong = 0."""
    if isinstance(v, bool):
        return 0
    if isinstance(v, (int, float)):
        return v
    raw = str(v).strip()
    if raw.startswith('#'):
        return None
    s = re.sub(r'[^\d,.\-]', '', raw)
    if not re.search(r'\d', s):
        return 0
    if ',' in s and '.' in s:  # pemisah yang paling kanan = desimal ("1.234,56" / "1,234.56")
        dec, grp = (',', '.') if s.rfind(',') > s.rfind('.') else ('.', ',')
        s = s.replace(grp, '').replace(dec, '.')
    elif ',' in s:  # "1,5" = desimal; "1,234,567" = ribuan
        s = s.replace(',', '.') if s.count(',') == 1 else s.replace(',', '')
    elif s.count('.') > 1 or re.fullmatch(r'-?\d{1,3}\.\d{3}', s):  # "1.234.567" / "1.234" = ribuan
        s = s.replace('.', '')
    try:
        return float(s)
    except ValueError:
        return None


def num(v):
    n = parse_num(v)
    return 0 if n is None else n


def num_or_none(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def is_broken(v):
    """Sel terisi tapi bukan angka (error #N/A/#REF! atau teks)."""
    return v != '' and num_or_none(v) is None and (parse_num(v) is None or not re.search(r'\d', str(v)))


def no_target(v):
    """Sel target kosong atau '-' = memang belum ada target (aturan owner), tanpa peringatan."""
    return v == '' or str(v).strip() in ('-', '–', '—')


def describe(v):
    """Fakta isi sel tanpa menafsirkan maksudnya: kosong / error formula / berisi teks."""
    if v == '':
        return 'kosong'
    return 'error' if parse_num(v) is None else f'berisi teks "{str(v)[:20]}"'


def col_letter(i):
    """0 -> A, 26 -> AA"""
    s = ''
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def cell(row, i):
    return row[i] if i < len(row) else ''


def quote(tab):
    return "'" + tab.replace("'", "''") + "'"


def perf_figures(summary, weekly, perf_tab, missing_name, warnings, vb_tab, ls_tab, srow=5, wrow=11):
    """Target & angka resmi dari tab Performance (baris ringkasan srow, target mingguan GMV baris wrow).
    Template sama di sheet Cussons dan NPURE. -> (target, official); peringatan ditambahkan ke warnings."""
    # Target: sel kosong / '-' = memang tanpa target; sel rusak = tanpa target + peringatan
    target, broken_t = {}, []
    for k, c, lab in (('gmv', 10, 'GMV'), ('creator', 1, 'akuisisi creator'), ('sv', 4, 'video SV'), ('ls', 7, 'sesi live')):
        v = cell(summary, c)
        target[k] = num_or_none(v)
        if is_broken(v) and not no_target(v):
            broken_t.append(f'{lab} ({col_letter(c)}{srow} {describe(v)})')
    if broken_t:
        warnings.append(f'Target di tab "{perf_tab}" bukan angka: {", ".join(broken_t)}. '
                        'Bagian itu ditampilkan tanpa target.')
    wk_cells = [(c, cell(weekly, c)) for c in (1, 4, 7, 10, 13)]
    week_target = [num_or_none(v) for _, v in wk_cells]
    if not all(isinstance(v, (int, float)) and v > 1000 for v in week_target):
        week_target = None  # Juni isinya persentase, bukan Rupiah -> dianggap tidak ada
    # teks (mis. salah ketik "16.596.25") dihitung rusak juga: dulu terbaca diam-diam sebagai angka lain
    broken_w = [f'{col_letter(c)}{wrow} {describe(v)}' for c, v in wk_cells
                if (is_broken(v) or (isinstance(v, str) and v.strip())) and not no_target(v)]
    if broken_w:
        warnings.append(f'Target mingguan di tab "{perf_tab}" bukan angka ({", ".join(broken_w)}). '
                        'Target per minggu yang tampil adalah PERKIRAAN (target bulan dibagi rata per hari), '
                        'bukan target resmi.')
    target['weekly'] = week_target

    # Angka resmi: None = tidak tersedia (tab tidak ada / sel kosong / sel error), bukan 0
    official, missing = {}, []
    akibat = {'gmv': 'pencocokan dengan GMV per creator dilewati',
              'sv': f'video SV memakai rincian tab {vb_tab.strip()}',
              'ls': f'sesi live memakai rincian tab {ls_tab}',
              'acquire': 'akuisisi creator tidak ditampilkan'}
    for k, c in (('gmv', 11), ('sv', 5), ('ls', 8), ('acquire', 2)):
        v = cell(summary, c) if perf_tab else ''
        official[k] = None if (v == '' or is_broken(v)) else num(v)
        if perf_tab and official[k] is None:
            missing.append(f'{col_letter(c)}{srow} {describe(v)}, {akibat[k]}')
    if not perf_tab:
        warnings.append(f'Tab "{missing_name}" tidak ditemukan: target dan angka resmi bulan ini '
                        'tidak tersedia. Video SV dan sesi live memakai rincian per creator.')
    elif missing:
        warnings.append(f'Angka resmi di tab "{perf_tab}" tidak tersedia: ' + '; '.join(missing) + '.')
    return target, official


def dup_matters(kept, ls, sv, sc, tap):
    """Baris username ganda yang diabaikan perlu diperingatkan? Tidak kalau barisnya kosong (semua 0) atau angkanya sama
    persis dengan baris yang dihitung (salinan, mis. username dengan spasi/enter di belakang) -> tidak ada data yang hilang."""
    if not (ls or sv or any(sc) or any(tap)):
        return False
    return (ls, sv, list(sc), list(tap)) != (kept[1], kept[2], list(kept[3]), list(kept[4]))


def header_index(users):
    for i, r in enumerate(users):
        if ' '.join(str(cell(r, 0)).split()).lower() == 'creator username':  # sama dengan content_columns
            return i + 1
    return len(users)


def content_rows(users, counts, dmy, cnt_col, dmy_col, bad_dates, extra=None, bad_users=None):
    """-> list of (year, month, day, user_lower, count, extra_value, alamat sel jumlah kalau error).
    bad_users (set): username yang punya baris bertanggal error -> konten creator itu tidak lengkap di bulan mana pun."""
    out = []
    for i in range(header_index(users), len(users)):
        u = str(cell(users[i], 0)).strip().lower()
        d = cell(dmy, i) or []
        if u and any(parse_num(cell(d, k)) is None for k in range(3)):
            bad_dates.append(f'{dmy_col}{i + 1}')  # tanggal error -> baris tidak bisa masuk bulan mana pun
            if bad_users is not None:
                bad_users.add(u)
        day, mon, yr = num(cell(d, 0)), num(cell(d, 1)), num(cell(d, 2))
        if u and day and mon and yr:
            c = cell(cell(counts, i) or [], 0)
            out.append((int(yr), int(mon), int(day), u, num(c),
                        str(cell(cell(extra, i) or [], 0)).strip() if extra else '',
                        f'{cnt_col}{i + 1}' if parse_num(c) is None else None))
    return out


CONTENT_VB = {'count': ('Count',), 'date': ('Date',), 'month': ('Month',), 'year': ('Year',),
              'pid?': ('Product ID', 'PID'), 'cat?': ('CAT',),
              # 10 Best Konten (user 4 Nov 2026): GMV per video; Hansaplast tanpa kolom GMV -> dari tab Summary
              'vid?': ('Video ID',), 'gmv?': ('GMV',), 'prod?': ('Product',)}
VIDEO_KEYS = ['vid', 'gmv', 'prod']


def video_list(vals, cmap, gmv_by_vid=None, prod_by_vid=None):
    """10 Best Konten: video VIDEO BANK ber-GMV, tanggal = Date/Month/Year (tanggal upload).
    GMV dari kolom GMV VIDEO BANK, atau gmv_by_vid {video id: GMV} kalau tab itu tidak punya kolom GMV (Hansaplast).
    -> [['YYYY-MM-DD', username, video id, GMV, produk]] (video id dobel: GMV terbesar), None = tidak bisa dihitung"""
    if not cmap or 'vid' not in cmap or ('gmv' not in cmap and gmv_by_vid is None):
        return None
    users, dmy, vids = vals.get('user', []), vals.get('dmy', []), vals.get('vid', [])
    gm, pr = vals.get('gmv', []), vals.get('prod', [])
    out = {}
    for i in range(header_index(users), len(users)):
        u, v = str(cell(users[i], 0)).strip(), cell(cell(vids, i) or [], 0)
        vid = f'{int(v)}' if isinstance(v, (int, float)) and not isinstance(v, bool) else str(v).strip()
        d = cell(dmy, i) or []
        day, mon, yr = num(cell(d, 0)), num(cell(d, 1)), num(cell(d, 2))
        if not (u and vid and day and mon and yr):
            continue
        g = gmv_by_vid.get(vid, 0) if gmv_by_vid is not None else num(cell(cell(gm, i) or [], 0))
        if g > 0 and (vid not in out or g > out[vid][3]):
            prod = str(cell(cell(pr, i) or [], 0)).strip() or (prod_by_vid or {}).get(vid, '')
            prod = prod if len(prod) <= 90 else prod[:89].rstrip() + '…'  # nama produk TikTok bisa ratusan huruf
            prod = prod or (out[vid][4] if vid in out else '')
            out[vid] = [f'{int(yr)}-{int(mon):02d}-{int(day):02d}', u, vid, round(g), prod]
    return list(out.values())
CONTENT_LS = {'count': ('Count',), 'date': ('Date',), 'month': ('Month',), 'year': ('Year',), 'dur?': ('Duration',)}


def live_minutes(v):
    """durasi sesi live (kolom Duration): '0:32:00' / '1:05' / pecahan hari (0.0222) -> menit; lainnya 0"""
    v = str(v).strip()
    m = re.fullmatch(r'(\d{1,3}):(\d{2})(?::(\d{2}))?', v)
    if m:
        return int(m.group(1)) * 60 + int(m.group(2)) + int(m.group(3) or 0) / 60
    try:
        f = float(v.replace(',', '.'))
    except ValueError:
        return 0
    return f * 1440 if 0 < f < 2 else 0


def content_columns(rows, need):
    """Peta kolom tab konten (VIDEO BANK / LIVE STREAMING) dari teks baris header ("Creator Username": kolom B di
    Cussons/NPURE, kolom D di Hansaplast), bukan posisi tetap: tim bisa menyisipkan kolom (Okt 2026: GMV & VV di
    VIDEO BANK Cussons). rows = A1:AZ300.
    need = {kunci: (nama header, ...)}, kunci berakhiran '?' opsional. -> (peta indeks kolom, None) / (None, alasan)"""
    norm = lambda v: ' '.join(str(v).split()).lower()  # noqa: E731 -- spasi ganda/di ujung & huruf besar diabaikan
    h = next((i for i, r in enumerate(rows) if norm(cell(r, 1)) == 'creator username'), None)
    user = 1
    if h is None:  # tidak di kolom B: baris pertama yang punya tepat satu sel "Creator Username"
        h = next((i for i, r in enumerate(rows) if [norm(x) for x in r].count('creator username') == 1), None)
        if h is None:
            return None, 'baris header "Creator Username" tidak ditemukan di 300 baris pertama'
        user = [norm(x) for x in rows[h]].index('creator username')
    head = [norm(x) for x in rows[h]]
    out = {'user': user}
    for key, names in need.items():
        opt, key = key.endswith('?'), key.rstrip('?')
        idx = [i for i, v in enumerate(head) if v in {norm(n) for n in names}]
        if len(idx) == 1:
            out[key] = idx[0]
        elif idx or not opt:
            return None, f'kolom "{names[0]}" {"ada lebih dari satu" if idx else "tidak ditemukan"} di baris header {h + 1}'
    if (out['month'], out['year']) != (out['date'] + 1, out['date'] + 2):
        return None, 'kolom Date, Month, Year tidak berurutan'
    return out, None


def content_plan(tab, cmap, keys):
    """[(kunci, range)] kolom tab konten yang dibaca: username, jumlah, Date:Year, + kolom opsional yang ada"""
    if not cmap:
        return []
    L = col_letter
    out = [('user', f'{quote(tab)}!{L(cmap["user"])}:{L(cmap["user"])}'), ('count', f'{quote(tab)}!{L(cmap["count"])}:{L(cmap["count"])}'),
           ('dmy', f'{quote(tab)}!{L(cmap["date"])}:{L(cmap["year"])}')]
    return out + [(k, f'{quote(tab)}!{L(cmap[k])}:{L(cmap[k])}') for k in keys if k in cmap]


def content_read(tab, cmap, vals, bad_dates, extra=None, bad_users=None):
    """baris konten bertanggal dari hasil content_plan; tab tidak dikenali -> []"""
    if not cmap:
        return []
    L = col_letter
    return content_rows(vals['user'], vals['count'], vals['dmy'], L(cmap['count']),
                        f'{L(cmap["date"])}:{L(cmap["year"])} baris ', bad_dates, vals.get(extra) if extra else None, bad_users)


def week_ranges(labels):
    """['SC JUNE W1 (1–7)', ...] -> [{'n':1,'from':1,'to':7}, ...]"""
    """Format yang diterima (isi dalam kurung bebas, yang diambil hanya tanggal):
    'W1 (1-7)', 'W1 (1 - 7 Nov)', 'W1 (1 Nov - 7 Nov)', 'W1 (01/11 - 07/11)', 'W1 (1/11/2026-7/11/2026)',
    'Week 1 (1-7)', 'Minggu 1 (1-7)', 'W 1 (1–7)'."""
    out = []
    for lab in labels:
        m = re.search(r'(?:\bW(?:EEK)?|\bMINGGU)\s*(\d)\s*\(([^)]*)\)', str(lab), re.I)
        if not m:
            continue
        inner = m.group(2)
        # tanggal berformat d/m atau d/m/y (pemisah / atau .): ambil harinya saja
        dates = re.findall(r'(\d{1,2})[/.]\d{1,2}(?:[/.]\d{2,4})?', inner)
        if len(dates) != 2:
            dates = re.findall(r'\d+', inner)  # '1-7', '1 Nov - 7 Nov' (nama bulan bukan angka)
        if len(dates) == 2:
            out.append({'n': int(m.group(1)), 'from': int(dates[0]), 'to': int(dates[1])})
    return out


def week_of_day(weeks, day):
    for w in weeks:  # minggu overlap (mis. tgl 24 di W4 & W5) ikut minggu pertama
        if w['from'] <= day <= w['to']:
            return w['n']
    return None


def compact(arr):
    """Array nol semua -> 0 biar JSON kecil."""
    return arr if any(arr) else 0


def daily_block(gmv_rows, yr, mm, videos, lives, roster):
    """GMV & konten per hari (filter tanggal bebas di halaman Creator, grafik GMV per hari di Ringkasan; user 21 Okt 2026).
    gmv_rows: (username, sel tanggal, ls, sv, sl, product id, qty) dari tab transaksi bertanggal (Cussons: Gabungan TAP&SC
    = TAP + SC, NPURE: RAW DATA SC TAP). Konten hanya creator roster bulan itu (sama dengan hitungan per minggu).
    -> {'total': [[ls, sv, sl] per hari, termasuk baris tanpa username], 'creators': {u: [[hari, ls, sv, sl]]},
        'content': {u: [[hari, video, live, menit live]]}, 'products': {pid: [[hari, gmv, qty]]} (baris tanpa PID tidak masuk, sama
        dengan total produk bulanan), 'undated': GMV yang tanggalnya tidak terbaca / di luar bulan}"""
    dim = calendar.monthrange(yr, mm)[1]
    total = [[0.0, 0.0, 0.0] for _ in range(dim)]
    per, prod, undated = {}, {}, 0.0
    for u, dv, ls, sv, sl, pid, qty in gmv_rows:
        if not (ls or sv or sl or qty):
            continue
        d = parse_date(dv)
        if d is None or (d.year, d.month) != (yr, mm):
            undated += ls + sv + sl
            continue
        for x in (total[d.day - 1], per.setdefault(str(u).strip().lower(), {}).setdefault(d.day, [0.0, 0.0, 0.0])):
            x[0] += ls
            x[1] += sv
            x[2] += sl
        pid = str(pid).strip()
        if pid:
            p = prod.setdefault(pid, {}).setdefault(d.day, [0.0, 0.0])
            p[0] += ls + sv + sl
            p[1] += qty
    per.pop('', None)  # baris tanpa username: ikut total harian, tidak punya creator
    content = {}
    for k, rows in ((0, videos), (1, lives)):
        for y, m_, d, u, c, ex, *_ in rows:
            if (y, m_) == (yr, mm) and (roster is None or u in roster) and 1 <= d <= dim and c:
                x = content.setdefault(u, {}).setdefault(d, [0, 0, 0])
                x[k] += c
                if k:  # durasi live (menit) di elemen ke-3
                    x[2] += live_minutes(ex)
    return {'total': [[round(v) for v in t] for t in total],
            'creators': {u: [[d, *(round(v) for v in x)] for d, x in sorted(days.items())] for u, days in per.items()},
            'content': {u: [[d, x[0], x[1], round(x[2])] for d, x in sorted(days.items())] for u, days in content.items()},
            'products': {k: [[d, round(x[0]), round(x[1])] for d, x in sorted(days.items())] for k, days in prod.items()},
            'undated': round(undated)}


def fetch_sheets(spreadsheet_id=SPREADSHEET_ID):
    from google.auth.transport.requests import AuthorizedSession

    if os.environ.get('GOOGLE_OAUTH_REFRESH_TOKEN'):
        # OAuth akun Google pemilik dashboard (refresh token dibuat sekali lewat get_oauth_token.py)
        from google.oauth2.credentials import Credentials
        creds = Credentials(None, refresh_token=os.environ['GOOGLE_OAUTH_REFRESH_TOKEN'],
                            token_uri='https://oauth2.googleapis.com/token',
                            client_id=os.environ['GOOGLE_OAUTH_CLIENT_ID'],
                            client_secret=os.environ['GOOGLE_OAUTH_CLIENT_SECRET'], scopes=SCOPES)
    else:
        from google.oauth2 import service_account
        creds = service_account.Credentials.from_service_account_info(
            json.loads(os.environ['GOOGLE_SERVICE_ACCOUNT_JSON']), scopes=SCOPES)
    session = AuthorizedSession(creds)
    base = f'https://sheets.googleapis.com/v4/spreadsheets/{spreadsheet_id}'

    def get(url, params):
        r = session.get(url, params=params, timeout=60)
        if not r.ok:  # alasan dari Google (mis. tab tidak ditemukan) ikut ke log server; UI tetap pesan umum + kode
            print(f'[sheets] {r.status_code} {r.text[:400]}', file=sys.stderr)
        r.raise_for_status()
        return r.json()

    meta = get(base, {'fields': 'properties.title,sheets.properties.title'})
    titles = [s['properties']['title'] for s in meta['sheets']]

    def batch(ranges):
        params = [('ranges', r) for r in ranges] + [('valueRenderOption', 'UNFORMATTED_VALUE')]
        return [v.get('values', []) for v in get(base + '/values:batchGet', params)['valueRanges']]

    return titles, batch, meta.get('properties', {}).get('title', '')


def sheet_edited_at(ids):
    """Waktu edit terakhir spreadsheet menurut Google Drive (beberapa sheet: yang terbaru), ISO UTC. None = tidak diketahui.
    Sheets API tidak punya info ini, jadi pakai token terpisah GOOGLE_META_REFRESH_TOKEN (scope drive.metadata.readonly:
    tidak bisa membaca isi file). Gagal di sini tidak boleh menjatuhkan dashboard."""
    token = os.environ.get('GOOGLE_META_REFRESH_TOKEN', '').strip()
    if not token:
        return None
    try:
        from google.auth.transport.requests import AuthorizedSession
        from google.oauth2.credentials import Credentials
        session = AuthorizedSession(Credentials(
            None, refresh_token=token, token_uri='https://oauth2.googleapis.com/token',
            client_id=os.environ['GOOGLE_OAUTH_CLIENT_ID'], client_secret=os.environ['GOOGLE_OAUTH_CLIENT_SECRET'],
            scopes=['https://www.googleapis.com/auth/drive.metadata.readonly']))
        times = []
        for i in ids:
            r = session.get(f'https://www.googleapis.com/drive/v3/files/{i}',
                            params={'fields': 'modifiedTime', 'supportsAllDrives': 'true'}, timeout=10)
            r.raise_for_status()
            times.append(r.json()['modifiedTime'])
        return max(times)  # format Google seragam (RFC 3339 UTC), urutan teks = urutan waktu
    except Exception as e:  # noqa: BLE001
        print(f'[drive] waktu edit gagal dibaca: {type(e).__name__} {str(e)[:200]}', file=sys.stderr)
        return None


# header tab Summary Hansaplast (baris 5, indeks dari kolom L) yang dipakai
SUMMARY_HEAD = {0: 'USERNAME', 1: 'PRODUK', 3: 'PRO', 4: 'WAKTU', 5: 'WEEK', 10: 'GMV LS', 12: 'GMV SL', 14: 'GMV SV',
                15: 'TOTAL QTY'}


# kolom tab "Gabungan TAP&SC <Mon>" (Cussons) yang dipakai, dicari dari teks baris header, bukan posisi tetap:
# tab Jun–Jul tanpa kolom "Product Fokus" (kolom sesudah CAT bergeser satu) dan header Jun ada di baris 3, bukan 2
GAB_HEAD = {'user': 'CREATOR USERNAME', 'pid': 'PRODUCT ID', 'name': 'PRODUK NAME', 'date': 'DATE', 'week': 'WEEK',
            'ls': 'GMV LS', 'sl': 'GMV SL', 'sv': 'GMV SV', 'qty': 'KUANTITAS SOLD'}


def gabungan_columns(rows):
    """rows = A1:R tab Gabungan. -> (indeks baris header, {kunci: indeks kolom}, None) / (None, None, alasan)"""
    for h, row in enumerate(rows[:10]):
        head = [' '.join(str(v).split()).upper() for v in row]
        if GAB_HEAD['user'] in head:
            lost = [n for n in GAB_HEAD.values() if head.count(n) != 1]
            if lost:
                return None, None, f'kolom {", ".join(lost)} di baris {h + 1} tidak ada atau dobel'
            cols = {k: head.index(n) for k, n in GAB_HEAD.items()}
            # KATEGORI (opsional): rumus lookup ke tab "KATEGORI PRODUK" per Product ID; None = tab belum punya kolomnya
            cols['cat'] = head.index('KATEGORI') if head.count('KATEGORI') == 1 else None
            return h, cols, None
    return None, None, 'baris header "Creator Username" tidak ditemukan di 10 baris pertama'


def dmy_iso(v):
    """Tanggal teks DD-MM-YYYY (tab Summary Hansaplast Sep 2026, mis. "09-09-2026") -> "YYYY-MM-DD"; lainnya apa adanya"""
    m = re.fullmatch(r'(\d{2})-(\d{2})-(\d{4})', str(v).strip())
    return f'{m.group(3)}-{m.group(2)}-{m.group(1)}' if m else v


def phasing_targets(rows):
    """Target bulanan Hansaplast dari tab PHASING (A7:BZ11): baris 7 judul blok ("Creator Target", "SV Target",
    "LS Target", "GMV Target"), baris 9 total semua kategori, baris 11 header bulan (tanggal, tampil " Jul 26").
    Kolom dicari dari isi header, bukan posisi. 0 / kosong / '-' = belum ada target (aturan owner 4 Nov 2026).
    -> ({(tahun, bulan): {'gmv', 'sv', 'creator'}}, [sel rusak])"""
    titles, total, head = cell(rows, 0) or [], cell(rows, 2) or [], cell(rows, 4) or []
    blocks = [(i, ' '.join(str(v).split()).lower()) for i, v in enumerate(titles) if str(v).strip()]
    keys = {'creator target': 'creator', 'sv target': 'sv', 'gmv target': 'gmv'}  # LS: Hansaplast tanpa live
    out, broken = {}, []
    for j, v in enumerate(head):
        d = serial_date(v)
        blk = next((b for i, b in reversed(blocks) if i <= j), None)
        if not d or blk not in keys:
            continue
        t = cell(total, j)
        if is_broken(t) and not no_target(t):
            broken.append(f'{col_letter(j)}9 ({describe(t)})')
        n = num_or_none(t)
        out.setdefault((d.year, d.month), {})[keys[blk]] = n if n else None
    return out, broken


def blood_phasing(rows):
    """Target bulanan Blood dari tab PHASING (user 10 Des 2026): blok vertikal "CREATOR TARGET" / "SV TARGET " / "LS TARGET " /
    "GMV TARGET " di kolom B; baris header bulan ("Okt 26", "Nov 26", ...) di baris judul itu atau baris sesudahnya, angka di
    baris sesudah header. -> {(tahun, bulan): {'creator', 'sv', 'ls', 'gmv'}} (0 / kosong = belum ada target)"""
    keys = {'creator': 'creator', 'sv': 'sv', 'ls': 'ls', 'gmv': 'gmv'}
    out = {}
    def month_of(v):
        m = re.fullmatch(r"([a-z]+)\.?\s*'?(\d{2}|\d{4})", ' '.join(str(v).split()).lower())
        if not m or m.group(1) not in NPURE_MONTHS:
            return None
        y = int(m.group(2))
        return (y + 2000 if y < 100 else y, NPURE_MONTHS[m.group(1)])
    for i, r in enumerate(rows):
        title = ' '.join(str(cell(r, 1)).split()).lower()
        m = re.fullmatch(r'(creator|sv|ls|gmv) target', title)
        if not m:
            continue
        for h in (i, i + 1):
            head = cell(rows, h) or []
            cols = {j: month_of(v) for j, v in enumerate(head) if j >= 2 and month_of(v)}
            if cols:
                vals = cell(rows, h + 1) or []
                for j, ym in cols.items():
                    n = parse_num(cell(vals, j))
                    out.setdefault(ym, {})[keys[m.group(1)]] = n if n else None
                break
    return out


def build(titles, batch, brand='cussons', aff=None):
    """aff = (titles, batch) spreadsheet kedua (Hansaplast: VIDEO BANK & PHASING), selain itu None"""
    hansa = brand == 'hansaplast'
    en_to_num = {calendar.month_name[i]: i for i in range(1, 13)}
    id_to_num = {BULAN_ID[i]: i for i in range(1, 13)}

    months = []  # (year, month, cp_tab, perf_tab)
    cp_re = r"Creator Performance Hansaplast (\w+)'(\d\d)" if hansa else r"Creator Performance PZ Cussons (\w+)'(\d\d)"
    for t in titles:
        m = re.fullmatch(cp_re, t.strip())
        if m and m.group(1) in en_to_num:
            mm = en_to_num[m.group(1)]
            perf = None if hansa else next((p for p in titles if re.fullmatch(r'Performance\s+(\w+)', p)
                                            and en_to_num.get(p.split()[-1], id_to_num.get(p.split()[-1])) == mm), None)
            months.append((2000 + int(m.group(2)), mm, t, perf))
    months.sort()

    # tab transaksi bertanggal per bulan. Cussons: "Gabungan TAP&SC <Mon>" (A1:R);
    # Hansaplast: "Summary (1-31 October) " (L5:AC, header baris 5), sumber SUMIFS tab Creator Performance
    gabungan, gab_clash = {}, []
    for t in titles:
        if hansa:
            m = re.fullmatch(r'Summary \(1-\d+ (\w+)\)', t.strip())
            mon = m and en_to_num.get(m.group(1).capitalize())
            mon = mon if any(mm == mon for _, mm, _, _ in months) else None  # Summary Jan–Jun: format lama, tanpa roster
        else:
            m = re.fullmatch(r'Gabungan TAP&SC (\w{3})', t.strip())  # dicocokkan tanpa spasi tepi (tab Okt berakhiran spasi);
            mon = m and datetime.datetime.strptime(m.group(1), '%b').month  # range tetap memakai judul asli
        if mon:
            if mon in gabungan:
                gab_clash.append(f'Ada dua tab produk untuk {BULAN_ID[mon]}: "{gabungan[mon]}" dan "{t}"; yang dipakai "{gabungan[mon]}".')
                continue
            gabungan[mon] = t

    ranges = []
    for _, _, cp, perf in months:
        ranges.append(f'{quote(cp)}!A1:AQ')  # sampai AQ: kolom komisi Cussons ada di AP (setelah GMV TOTAL di AO)
        ranges.append(f'{quote(perf)}!A1:P11' if perf else f'{quote(cp)}!A1:A1')
    gab_months = sorted(gabungan)
    ranges += [f'{quote(gabungan[m])}!{"L5:AC" if hansa else "A1:R"}' for m in gab_months]
    if not hansa:
        ranges.append("'Performa Product'!A3:P")
    VB_TAB, LS_TAB = ('VIDEO BANK', None) if hansa else (' VIDEO BANK', 'LIVE STREAMING')
    vb_batch = aff[1] if hansa else batch  # VIDEO BANK Hansaplast ada di spreadsheet Affiliate Tracker
    head = vb_batch([f'{quote(VB_TAB)}!A1:AZ300'] + ([f'{quote(LS_TAB)}!A1:AZ300'] if LS_TAB else ['PHASING!A7:BZ11']))
    vb_head = head[0]
    vbm, vb_err = content_columns(vb_head, CONTENT_VB)
    lsm, ls_err = content_columns(head[1], CONTENT_LS) if LS_TAB else (None, None)
    phasing, phasing_bad = phasing_targets(head[1]) if hansa else ({}, [])
    vb_plan, ls_plan = content_plan(VB_TAB, vbm, ['pid', 'cat'] + VIDEO_KEYS), content_plan(LS_TAB, lsm, ['dur'])
    if hansa:
        vals = batch(ranges)
        tail = vb_batch([r for _, r in vb_plan]) if vb_plan else []
    else:
        vals = batch(ranges + [r for _, r in vb_plan + ls_plan])
        tail = vals[len(ranges):]
        vals = vals[:len(ranges)]

    cp_vals = vals[0:2 * len(months):2]
    perf_vals = vals[1:2 * len(months):2]
    rest = vals[2 * len(months):]
    gab_vals = dict(zip(gab_months, rest[:len(gab_months)]))
    if hansa:  # baris 5 = header; kolom bergeser -> bulan itu tanpa produk & harian (bukan angka salah)
        for m_ in list(gab_vals):
            hd = [' '.join(str(v).split()).upper() for v in cell(gab_vals[m_], 0) or []]
            lost = [n for i, n in SUMMARY_HEAD.items() if cell(hd, i) != n]
            if lost:
                gab_clash.append(f'Header tab "{gabungan[m_].strip()}" baris 5 tidak sesuai (kolom {", ".join(lost)} '
                                 f'tidak di tempatnya): produk dan data harian {BULAN_ID[m_]} tidak ditampilkan.')
                del gab_vals[m_]
            else:
                gab_vals[m_] = gab_vals[m_][1:]
    gab_cols = {}  # Cussons: bulan -> (indeks baris data pertama, peta kolom)
    if not hansa:
        for m_ in list(gab_vals):
            h, cols, err = gabungan_columns(gab_vals[m_])
            if err:
                gab_clash.append(f'Header tab "{gabungan[m_].strip()}" tidak sesuai ({err}): data harian {BULAN_ID[m_]} '
                                 'tidak ditampilkan dan produk memakai tab "Performa Product".')
                del gab_vals[m_]
            else:
                gab_cols[m_] = (h + 1, cols)
                gab_vals[m_] = gab_vals[m_][h + 1:]
    pp_vals = [] if hansa else rest[len(gab_months)]
    vbv = {k: v for (k, _), v in zip(vb_plan, tail)}
    lsv = {k: v for (k, _), v in zip(ls_plan, tail[len(vb_plan):])}

    # Kategori produk: VIDEO BANK (Product ID -> CAT), sama dengan logika XLOOKUP di Performa Product
    pid_cat = {}
    vb_pid, vb_cat = vbv.get('pid', []), vbv.get('cat', [])
    for i in range(len(vb_pid)):
        pid, cat = str(cell(vb_pid[i], 0)).strip(), str(cell(cell(vb_cat, i) or [], 0)).strip()
        if pid and cat and pid != 'Product ID':
            pid_cat.setdefault(pid, cat)

    VB, LS = 'VIDEO BANK', 'LIVE STREAMING'
    bad_dates = {VB: [], LS: []}
    # username dengan baris konten bertanggal error, per jenis -> rincian jenis itu untuk creator tsb tidak lengkap
    date_err = {1: set(), 2: set()}
    videos = content_read(VB_TAB, vbm, vbv, bad_dates[VB], 'pid', date_err[1])
    lives = content_read(LS_TAB, lsm, lsv, bad_dates[LS], 'dur', date_err[2])
    date_warnings = [f'{len(v)} baris di tab "{t}" punya tanggal error dan tidak dihitung: '
                     f'{", ".join(v[:5])}{f" dan {len(v) - 5} lainnya" if len(v) > 5 else ""}; '
                     'status posting creator terkait ditandai belum diketahui.'
                     for t, v in bad_dates.items() if v]
    date_warnings += [f'Kolom tab "{t}" tidak dikenali ({e}): {n} per creator dan per minggu tidak dihitung; '
                      f'angka {n} bulan memakai tab Performance.'
                      for t, e, n in ((VB, vb_err, 'video'), (LS, ls_err, 'sesi live')) if e]
    date_warnings += gab_clash

    out_months = []
    for (yr, mm, cp_tab, perf_tab), cp, perf in zip(months, cp_vals, perf_vals):
        label_cols = (7, 10, 13, 16, 19)  # H10, K10, N10, Q10, T10 = label W1..W5 (slot ke-k = W(k+1))
        labels = [cell(cell(cp, 9), c) for c in label_cols]
        weeks = week_ranges(labels)
        for w in weeks:
            w['label'] = f"W{w['n']} ({w['from']}-{w['to']})"

        perf = perf if perf_tab else []
        summary, weekly = cell(perf, 4) or [], cell(perf, 10) or []
        warnings = list(date_warnings)
        rp = lambda v: f'Rp{v:,.0f}'.replace(',', '.')  # noqa: E731
        bad = {}  # nama tab -> alamat sel rincian yang error (mis. #N/A) dan dihitung 0

        def note_bad(tab, row_i, col_i, v):
            if parse_num(v) is None:
                bad.setdefault(tab, []).append(f'{col_letter(col_i)}{row_i + 1}')

        if hansa:
            # tanpa tab Performance: target bulanan dari PHASING (tanpa target mingguan & live, keputusan owner 4 Nov 2026),
            # angka resmi dari ringkasan baris 3–7 tab Creator Performance (N7 total GMV, F5 SOW Short Video)
            target = {'gmv': None, 'creator': None, 'sv': None, **phasing.get((yr, mm), {}), 'ls': None, 'weekly': None}
            if phasing_bad:
                warnings.append(f'Target di tab PHASING bukan angka ({", ".join(phasing_bad[:5])}); '
                                'bagian itu ditampilkan tanpa target.')
            # jumlah video SV = VIDEO BANK (semua creator), bukan sel F5 (user 21 Des 2026)
            official = {'gmv': num_or_none(cell(cell(cp, 6), 13)), 'sv': None, 'ls': None, 'acquire': None}
        else:
            target, official = perf_figures(summary, weekly, perf_tab, f'Performance {BULAN_ID[mm]}', warnings,
                                            ' VIDEO BANK', 'LIVE STREAMING')

        # Komisi bulan ini: kolom "Comission <Bulan>" di header baris 10 (Cussons, kolom setelah GMV TOTAL). Nilainya
        # dihitung sheet dari data yang sama dengan GMV, jadi cut off-nya otomatis sama dengan GMV yang sudah masuk.
        com_i = next((i for i, v in enumerate(cell(cp, 9) or []) if re.search(r'comm?is+ion', str(v), re.I)), None)
        if com_i is None and not hansa:
            com_i = CP_COM  # Cussons: komisi selalu di kolom AP, walau teks header bulan itu beda/tidak terbaca
        commission = 0 if com_i is not None else None

        creators, dupes = {}, {}  # dupes: username -> [baris dihitung, baris diabaikan...]
        for ri, r in enumerate(cp[11:], start=11):
            u = str(cell(r, CP_USER)).strip()
            if not u:
                continue
            for ci in [CP_LS, CP_SV] + list(range(CP_SC0, CP_SC0 + 15)) + list(range(CP_TAP0, CP_TAP0 + 15)):
                note_bad(cp_tab, ri, ci, cell(r, ci))
            sc = [num(cell(r, CP_SC0 + k)) for k in range(15)]
            tap = [num(cell(r, CP_TAP0 + k)) for k in range(15)]
            if u.lower() in creators:  # username dobel di roster -> hanya baris pertama yang dihitung (aturan owner)
                if dup_matters(creators[u.lower()], num(cell(r, CP_LS)), num(cell(r, CP_SV)), sc, tap):
                    dupes.setdefault(u.lower(), [creators[u.lower()][7]]).append(ri + 1)
                continue
            if com_i is not None:
                note_bad(cp_tab, ri, com_i, cell(r, com_i))
                commission += num(cell(r, com_i))
            creators[u.lower()] = [u, num(cell(r, CP_LS)), num(cell(r, CP_SV)), sc, tap, [0] * 5, [0] * 5, ri + 1]
        if dupes:
            items = [f'{creators[k][0]} (dihitung baris {rows[0]}, diabaikan baris {", ".join(map(str, rows[1:]))})'
                     for k, rows in sorted(dupes.items())]
            warnings.append(f'{len(dupes)} username muncul lebih dari sekali di tab "{cp_tab}"; hanya baris pertama '
                            f'yang dihitung: {"; ".join(items[:5])}{" …" if len(items) > 5 else ""}.')

        # Validasi definisi minggu. Struktur yang salah = weekError (angka per minggu/target/status/pembanding ditahan):
        # - slot berisi GMV tapi labelnya tidak terbaca / nomor salah / tanggal di luar bulan
        # - rentang antar minggu tumpang tindih (konten & panjang periode target jadi salah)
        dim = calendar.monthrange(yr, mm)[1]
        slot_gmv = [sum(sum(c[3][k * 3:k * 3 + 3]) + sum(c[4][k * 3:k * 3 + 3]) for c in creators.values()) for k in range(5)]
        valid, bad_slots = [], []  # bad_slots: (slot, label, alasan)
        for k, lab in enumerate(labels):
            ws = week_ranges([lab])
            if len(ws) == 1 and ws[0]['n'] == k + 1 and 1 <= ws[0]['from'] <= ws[0]['to'] <= dim:
                valid.append(ws[0])
            elif len(ws) == 1 and ws[0]['n'] == k + 1 and ws[0]['from'] <= ws[0]['to']:
                bad_slots.append((k, lab, f'tanggal {ws[0]["to"]} melewati akhir bulan ({dim})'))
            elif str(lab).strip() or slot_gmv[k]:
                bad_slots.append((k, lab, 'tidak terbaca'))
        severe = []
        lost_slots = [b for b in bad_slots if slot_gmv[b[0]]]
        if lost_slots:
            cells = ', '.join(f'{col_letter(label_cols[k])}10 ("{str(lab)[:20]}")' for k, lab, _ in lost_slots)
            why = '; '.join(sorted({r for _, _, r in lost_slots}))
            severe.append(f'label {cells} {why}, padahal GMV {rp(sum(slot_gmv[b[0]] for b in lost_slots))} ada di minggu itu')
        for a, b in zip(valid, valid[1:]):
            if b['from'] <= a['to']:
                severe.append(f'W{a["n"]} ({a["from"]}–{a["to"]}) tumpang tindih dengan W{b["n"]} ({b["from"]}–{b["to"]})')
        week_error = None
        if severe:
            week_error = (f'Definisi minggu di tab "{cp_tab}" tidak valid: {"; ".join(severe)}. Angka per minggu, target, '
                          'status capaian dan pembanding bulan ini tidak ditampilkan.')
            warnings.append(week_error)
        soft = [b for b in bad_slots if not slot_gmv[b[0]]]
        if soft:
            cells = ', '.join(f'{col_letter(label_cols[k])}10 ({r})' for k, _, r in soft)
            warnings.append(f'Label minggu di tab "{cp_tab}" dilewati: {cells}; minggu itu tidak berisi GMV.')
        # minggu = HANYA slot yang valid (nomor unik = posisi slot), bukan filter nomor dari semua label
        weeks = [{**v, 'label': f"W{v['n']} ({v['from']}-{v['to']})"} for v in valid]
        # cakupan tanggal: hari yang tidak masuk minggu mana pun -> konten di hari itu tidak terhitung
        covered = {d for w in weeks for d in range(w['from'], w['to'] + 1)}
        missing_days = [d for d in range(1, dim + 1) if d not in covered]
        if weeks and missing_days and not week_error:
            warnings.append(f'Rentang minggu di tab "{cp_tab}" tidak mencakup tanggal {", ".join(map(str, missing_days[:10]))}'
                            f'{" …" if len(missing_days) > 10 else ""}; video/live di tanggal itu tidak terhitung per minggu.')

        # Konten per minggu, hanya creator roster bulan itu (sama dengan SUMIFS di sheet)
        vid_cat = {}
        # cerr: username -> bitmask jenis konten yang rinciannya tidak lengkap (1 video, 2 live; sel jumlah/tanggal error)
        cerr = {u: (1 if u in date_err[1] else 0) | (2 if u in date_err[2] else 0) for u in creators}
        # Hansaplast (user 21 Des 2026): jumlah konten = semua creator di VIDEO BANK; creator di luar roster -> vb_extra
        # (hanya hitungan video per minggu, tanpa GMV roster)
        vb_extra = {}
        for y, m_, d, u, c, pid, bad_at in videos:
            if hansa and (y, m_) == (yr, mm) and u not in creators:
                wk = week_of_day(weeks, d)
                if wk:
                    vb_extra.setdefault(u, [0] * 5)[wk - 1] += c
                continue
            if (y, m_) == (yr, mm) and u in creators:
                wk = week_of_day(weeks, d)
                if wk:
                    if bad_at:
                        bad.setdefault(VB, []).append(bad_at)
                        cerr[u] |= 1
                    creators[u][5][wk - 1] += c
                    cat = pid_cat.get(pid, 'Tanpa kategori')
                    vid_cat.setdefault(cat, [0] * 5)[wk - 1] += c
        for y, m_, d, u, c, _, bad_at in lives:
            if (y, m_) == (yr, mm) and u in creators:
                wk = week_of_day(weeks, d)
                if wk:
                    if bad_at:
                        bad.setdefault(LS, []).append(bad_at)
                        cerr[u] |= 2
                    creators[u][6][wk - 1] += c

        # Rekonsiliasi: jumlah rincian creator vs total header tab Creator Performance vs tab Performance
        note_bad(cp_tab, 8, CP_TOTAL, cell(cell(cp, 8), CP_TOTAL))
        cp_total = num(cell(cell(cp, 8), CP_TOTAL))
        detail_total = sum(sum(c[3]) + sum(c[4]) for c in creators.values())
        if abs(detail_total - cp_total) > 1:
            warnings.append(f'Jumlah GMV per creator ({rp(detail_total)}) beda dengan total di '
                            f'tab "{cp_tab}" ({rp(cp_total)}). Dashboard memakai rincian per creator.')
        if official['gmv'] is not None and abs(cp_total - official['gmv']) > 1:
            warnings.append(f'Total GMV di tab "{cp_tab}" ({rp(cp_total)}) beda dengan '
                            + (f'tab "{perf_tab}"' if perf_tab else 'ringkasan sel N7 tab yang sama')
                            + f' ({rp(official["gmv"])}). Dashboard memakai angka per creator.')

        # Produk
        products, unknown_creator_gmv = {}, 0
        wrows, p_weeks, p_weekly, p_probs, p_support = [], None, {}, {}, 'no-dates'
        daily = None  # bulan tanpa tab transaksi bertanggal -> tanpa data harian
        if mm in gab_vals:
            src = gabungan[mm].strip() if hansa else f'Gabungan TAP&SC {calendar.month_abbr[mm]}'
            # kolom Gabungan: dari teks header (gabungan_columns). Summary Hansaplast (L5:AC, indeks dari L): L username,
            # M nama produk (tanpa ID -> nama = kunci produk), O PRO (kategori, keputusan owner), P tanggal,
            # Q label minggu, V GMV LS, X GMV SL, Z GMV SV, AA total qty
            # row0 = baris data pertama - 1, col0 = indeks kolom pertama range
            if hansa:
                C = dict(user=0, pid=1, name=1, cat=3, date=4, week=5, ls=10, sl=12, sv=14, qty=15)
                row0, col0 = 5, 11
            else:
                row0, cols = gab_cols[mm]
                C, col0 = cols, 0
            date_of = (lambda r: dmy_iso(cell(r, C['date']))) if hansa else (lambda r: cell(r, C['date']))  # noqa: E731
            num_cols = (C['ls'], C['sl'], C['sv'], C['qty'])
            for ri, r in enumerate(gab_vals[mm], start=row0):
                pid = str(cell(r, C['pid'])).strip()
                vals = [cell(r, ci) for ci in num_cols]
                # relevan: punya PID, angka bukan 0, atau sel error (baris sisa rumus berisi 0 tanpa PID = bukan data).
                # Hansaplast: qty tidak dihitung, karena baris ringkasan di atas data (baris 6) hanya berisi total qty
                if pid or any(parse_num(v) != 0 for v in (vals[:3] if hansa else vals)):
                    wrows.append((pid, num(vals[0]) + num(vals[1]) + num(vals[2]), num(vals[3]), date_of(r),
                                  cell(r, C['week']), any(parse_num(v) is None for v in vals)))
                if not pid:
                    continue
                for ci in num_cols:
                    note_bad(src, ri, col0 + ci, cell(r, ci))
                gmv = num(vals[0]) + num(vals[1]) + num(vals[2])
                if not str(cell(r, C['user'])).strip():  # creator tidak diketahui -> tetap dihitung ke produk
                    unknown_creator_gmv += gmv
                cat = str(cell(r, C['cat'])).strip() if C['cat'] is not None else pid_cat.get(pid, '')
                p = products.setdefault(pid, [pid, str(cell(r, C['name'])).strip(), cat, 0, 0])
                p[2] = p[2] or cat
                p[3] += gmv
                p[4] += num(vals[3])
            p_weeks, p_weekly, p_probs, p_support = product_weekly(wrows, yr, mm)
            daily = daily_block([(cell(r, C['user']), date_of(r), num(cell(r, C['ls'])), num(cell(r, C['sv'])),
                                  num(cell(r, C['sl'])), cell(r, C['pid']), num(cell(r, C['qty'])))
                                 for r in gab_vals[mm]], yr, mm, videos, lives, None if hansa else creators)
        elif hansa:
            src = None  # bulan tanpa tab Summary: tanpa data produk & harian
        else:
            src = 'Performa Product'
            for ri, r in enumerate(pp_vals, start=2):  # range mulai baris 3
                if str(cell(r, 0)).strip() != calendar.month_name[mm]:
                    continue
                for ci in (11, 15):
                    note_bad(src, ri, ci, cell(r, ci))
                pid = str(cell(r, 1)).strip()
                p = products.setdefault(pid, [pid, str(cell(r, 2)).strip(),
                                              str(cell(r, 3)).strip() or pid_cat.get(pid, ''), 0, 0])
                p[3] += num(cell(r, 11))
                p[4] += num(cell(r, 15))

        for tab, cells in bad.items():
            more = f' dan {len(cells) - 5} sel lain' if len(cells) > 5 else ''
            warnings.append(f'{len(cells)} sel berisi error (mis. #N/A) di tab "{tab}" dihitung sebagai 0: '
                            f'{", ".join(cells[:5])}{more}.')

        out_months.append({
            'key': f'{yr}-{mm:02d}', 'label': f'{BULAN_ID[mm]} {yr}', 'short': BULAN_ID[mm][:3],
            'weeks': weeks, 'target': target, 'official': official,
            'roster': {'total': num(cell(cell(cp, 2), 2)), 'posting': num(cell(cell(cp, 3), 2))},
            'cpTotal': cp_total, 'warnings': warnings, 'productSource': src,
            'weekError': week_error, 'detailGmv': round(detail_total),
            'commission': None if commission is None else round(commission),  # None = tab bulan itu tanpa kolom komisi
            'productUnknownCreatorGmv': round(unknown_creator_gmv),
            # rincian konten per creator terbaca? false = tab konten tidak dikenali -> status posting tidak diketahui
            # Hansaplast tanpa live: live dianggap terbaca (0) supaya status posting creator tetap dari video
            'contentAvail': {'video': vbm is not None, 'live': hansa or lsm is not None},
            # ada creator yang rincian jenis ini tidak lengkap -> total/peringkat/grafik jenis itu bulan ini tidak lengkap
            'contentPartial': {'video': any(v & 1 for v in cerr.values()), 'live': any(v & 2 for v in cerr.values())},
            # elemen ke-8: bitmask jenis konten yang rinciannya tidak lengkap untuk creator ini (1 video, 2 live)
            'creators': [[c[0], c[1], c[2], compact(c[3]), compact(c[4]), compact(c[5]), compact(c[6]), cerr[k]]
                         for k, c in creators.items()],
            'videoByCat': vid_cat,
            'vbExtra': vb_extra if hansa else None,  # Hansaplast: username di luar roster -> video per minggu (VIDEO BANK)
            'products': product_rows_out(products, p_weekly),
            # produk per minggu (Tahap 3): kalender minggu produk, dukungan ('ok' / 'no-dates' / 'bad-calendar'),
            # jumlah baris bermasalah (bukan nilai bersih) -> pembanding mingguan ditahan bila ada
            'productWeeks': p_weeks, 'productWeekly': p_support, 'productProblems': p_probs,
            'daily': daily, 'dailySource': src if daily else None,
        })

    out = {'generatedAt': datetime.datetime.now(datetime.timezone.utc).isoformat(), 'months': out_months}
    if hansa:  # tanpa sesi live, tanpa target mingguan, VIDEO BANK tanpa kategori produk (keputusan owner 4 Nov 2026)
        out['capabilities'] = {'live': False, 'weeklyTarget': False, 'videoCategory': False}
        # VIDEO BANK Hansaplast tanpa kolom GMV: GMV per video = jumlah GMV LS+SL+SV per "ID Konten" (kolom R) di semua tab Summary
        gmv_by_vid, prod_by_vid = {}, {}
        for rows in gab_vals.values():
            for r in rows:
                vid = str(cell(r, 6)).strip()
                if vid:
                    gmv_by_vid[vid] = gmv_by_vid.get(vid, 0) + num(cell(r, 10)) + num(cell(r, 12)) + num(cell(r, 14))
                    prod_by_vid.setdefault(vid, str(cell(r, 1)).strip())
        out['videos'] = video_list(vbv, vbm, gmv_by_vid, prod_by_vid)
        out['videoSource'] = 'GMV per ID Konten di tab Summary, dicocokkan dengan Video ID di VIDEO BANK'
    else:
        out['videos'] = video_list(vbv, vbm)
        out['videoSource'] = 'kolom GMV di tab VIDEO BANK'
        if any(c['cat'] is not None for _, c in gab_cols.values()):
            out['categorySource'] = 'Gabungan TAP&SC (kolom KATEGORI)'
        try:
            demo = _demografi.build_roster(out_months, titles, batch, quote)
        except Exception:  # noqa: BLE001 -- demografi gagal tidak boleh menjatuhkan dashboard; isi sheet tidak ikut ke log
            ref = uuid.uuid4().hex[:8]
            print(f'[demografi] error ref={ref}', file=sys.stderr)
            traceback.print_exc(file=sys.stderr)
            demo = {'error': f'Data demografi gagal dibaca (kode {ref}).'}
        if demo:
            out['demografi'] = demo
    return out


# ---------- NPURE ----------
# Sheet "[INT] NPURE - Community Performance 2026". Struktur beda dari Cussons:
# - tab "Creator Performance-<August|Sept|Oct|…>": posisi kolom bergeser antarbulan -> kolom dicari dari teks header;
# - kalender minggu = label tab "Performance <bulan>" (Kamis–Rabu; keputusan owner 2026-10-12: Okt W1 = 1–7),
#   label tab Creator Performance yang berbeda -> peringatan;
# - target mingguan video SV & sesi live ada di tab Performance;
# - produk dari "RAW DATA SC TAP" (semua bulan), tanpa kategori;
# - kolom C–L tab Creator Performance berisi data pribadi (HP, alamat): TIDAK PERNAH diminta.
NPURE_MONTHS = {w: i for i, ws in enumerate([
    (), ('january', 'jan', 'januari'), ('february', 'feb', 'februari'), ('march', 'mar', 'maret'),
    ('april', 'apr'), ('may', 'mei'), ('june', 'jun', 'juni'), ('july', 'jul', 'juli'),
    ('august', 'aug', 'agustus', 'agu', 'agus'), ('september', 'sept', 'sep'),
    ('october', 'oct', 'okt', 'oktober'), ('november', 'nov'), ('december', 'dec', 'des', 'desember')]) for w in ws}
NP_VB, NP_LS, NP_RAW = 'VIDEO BANK', 'Live Streaming', 'RAW DATA SC & TAP'  # tab diganti nama dari 'RAW DATA SC TAP' (dicek 2 Nov 2026)
# beda antarbrand untuk pembangun bergaya NPURE: tab transaksi bertanggal & baris headernya (NPURE: header baris 2, Blood: baris 1)
# 'demo' = daftar creator kumulatif ber-alamat untuk halaman Demografi (peta per provinsi; lihat _demografi.py)
NP_CFG = {'npure': {'raw': 'RAW DATA SC & TAP', 'raw_row': 2,
                    'demo': {'sv': {'tab': '[Kumulatif] Creator List SV NPURE', 'content': 'SOW', 'gmv': 'GMV'},
                             'ls': {'tab': '[Kumulatif] Creator List LS NPURE', 'content': 'Live Streaming', 'gmv': 'GMV LS'}}},
          'blood': {'raw': 'RAW TAP SC', 'raw_row': 1, 'prov': True, 'phasing': True},  # prov: Peta Creator dari tab Kreator List
          # Ouji: tab creator "Performa Creator (<Bulan>)", judul sheet tanpa tahun (-> year); tab VIDEO BANK (header "Creator Username"
          # di baris 91, GMV & Product ada), tab Live Streaming kosong (tanpa sesi live), tanpa kategori video
          'ouji': {'raw': 'RAW TAP SC', 'raw_row': 1, 'cp_re': r'Performa Creator \((\w+)\)', 'year': 2026}}
NP_RAW_HEAD = ['creator wei', 'id produk', 'produk', 'date', 'week', 'source', 'gmv ls', 'item ls', 'gmv sv', 'item sv',
               'gmv sl', 'item sl', 'total gmv', 'total item sold']
NP_PERF_HEAD = ['', 'target', 'acquire', '%achacquire', 'target', 'achievement', '%ach', 'target', 'achievement', '%ach',
                'target', 'achievement', '%ach']
WEEK_COLS = (1, 4, 7, 10, 13)  # kolom label/target W1..W5 di blok mingguan tab Performance (B, E, H, K, N)


def npure_columns(head, sub):
    """Peta kolom tab Creator Performance NPURE dari baris header & sub-header. -> (peta, None) / (None, alasan)"""
    def one(name):
        found = [i for i, v in enumerate(head) if str(v).strip() == name]
        return found[0] if len(found) == 1 else None
    c = {k: one(k) for k in ('Live Streaming', 'Short Video', 'Total SOW', 'OVERALL', 'GMV TOTAL')}
    lost = [k for k, v in c.items() if v is None]
    if lost:
        return None, f'kolom {", ".join(lost)} tidak ditemukan (atau ada lebih dari satu) di baris header'
    groups = {}
    for src in ('TAP', 'SC'):
        starts = [i for i, v in enumerate(head) if re.match(rf'{src}\s+\S+\s+W1\b', str(v).strip())]
        if len(starts) != 1:
            return None, f'grup "{src} … W1" tidak ditemukan (atau ada lebih dari satu)'
        labels = []
        for n in range(1, 6):
            k = starts[0] + 3 * (n - 1)
            lab = str(cell(head, k)).strip()
            if lab and not re.match(rf'{src}\s+\S+\s+W{n}\b', lab):
                return None, f'label {col_letter(k)} "{lab[:25]}" bukan {src} W{n}'
            if [str(cell(sub, k + j)).strip() for j in range(3)] != ['GMV LS', 'GMV SV', 'GMV Sharelink']:
                return None, f'sub-header {col_letter(k)}:{col_letter(k + 2)} bukan GMV LS / GMV SV / GMV Sharelink'
            labels.append(lab)
        groups[src] = (starts[0], labels)
    tap, sc = groups['TAP'][0], groups['SC'][0]
    if not (c['Short Video'] == c['Live Streaming'] + 1 and c['Total SOW'] == c['Short Video'] + 1
            and tap > c['Total SOW'] and sc == tap + 15 and c['OVERALL'] == sc + 15 and c['GMV TOTAL'] == c['OVERALL'] + 3):
        return None, ('urutan kolom tidak sesuai pola Live Streaming, Short Video, Total SOW, TAP W1–W5, SC W1–W5, '
                      'OVERALL, GMV TOTAL')
    return {'ls': c['Live Streaming'], 'sv': c['Short Video'], 'tap': tap, 'sc': sc, 'total': c['GMV TOTAL'],
            'tap_labels': groups['TAP'][1], 'sc_labels': groups['SC'][1]}, None


def find_row(rows, text):
    """indeks baris pertama yang kolom A diawali `text` (tanpa beda huruf besar/kecil)"""
    return next((i for i, r in enumerate(rows) if str(cell(r, 0)).strip().lower().startswith(text.lower())), None)


def slot_weeks(labels, dim):
    """label W1..W5 (posisi = nomor minggu) -> {n: {'n','from','to'}} untuk label yang sah di bulan itu"""
    out = {}
    for k, lab in enumerate(labels):
        ws = week_ranges([lab])
        if len(ws) == 1 and ws[0]['n'] == k + 1 and 1 <= ws[0]['from'] <= ws[0]['to'] <= dim:
            out[k + 1] = ws[0]
    return out


def serial_date(v):
    """Tanggal serial Google Sheets (mis. 46253) -> date; None kalau bukan tanggal."""
    n = num_or_none(v)
    if n is None or not 20000 < n < 80000:
        return None
    return (datetime.datetime(1899, 12, 30) + datetime.timedelta(days=int(n))).date()


def parse_date(v):
    """Tanggal baris produk: serial Google Sheets (termasuk pecahan hari) atau teks ISO YYYY-MM-DD.
    Format lain (mis. 03/04 yang ambigu) tidak ditebak -> None."""
    d = serial_date(v)
    if d:
        return d
    m = re.fullmatch(r'(\d{4})-(\d{2})-(\d{2})', str(v).strip())
    if not m:
        return None
    try:
        return datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


WEEK_MON = {'JAN': 1, 'FEB': 2, 'MAR': 3, 'APR': 4, 'MEI': 5, 'MAY': 5, 'JUN': 6, 'JUL': 7, 'AGU': 8, 'AGS': 8, 'AUG': 8,
            'SEP': 9, 'OKT': 10, 'OCT': 10, 'NOV': 11, 'DES': 12, 'DEC': 12}


def week_label(v):
    """Label minggu tab produk, mis. "OKT W1 (1-5)" -> (bulan, n, dari, sampai); selain itu None."""
    m = re.fullmatch(r'([A-Za-z]{3})\s*W(\d)\s*\(\s*(\d{1,2})\s*[-\u2013]\s*(\d{1,2})\s*\)', str(v).strip(), re.I)
    if not m or m.group(1).upper() not in WEEK_MON:
        return None
    return WEEK_MON[m.group(1).upper()], int(m.group(2)), int(m.group(3)), int(m.group(4))


def product_weekly(rows, yr, mm, base_cal=None):
    """Produk per minggu (Tahap 3). rows: (pid, gmv, qty, sel_tanggal, sel_label, sel_error) untuk baris yang punya
    PID atau angka. Kalender = base_cal {n: (dari, sampai)} kalau diberikan (NPURE: kalender Performance), selain itu
    dari label minggu tab produk bulan ini (Cussons, keputusan owner 15 Okt: ikut tab Gabungan).
    Baris bermasalah (tanggal kosong/error/di luar bulan, label tidak cocok, sel error, PID kosong) tetap di total bulan
    tetapi tidak masuk minggu mana pun dan DIHITUNG -> pembanding mingguan bulan itu ditahan di dashboard.
    Hasil: (kalender [{n, from, to}] | None, {pid: ([gmv per minggu], [qty per minggu])}, masalah {...}, dukungan)."""
    dim = calendar.monthrange(yr, mm)[1]
    if base_cal is None:  # kalender dari label: tiap nomor minggu harus satu rentang, berurutan mulai tanggal 1
        seen = {}
        for r in rows:
            lab = week_label(r[4])
            if lab and lab[0] == mm:
                seen.setdefault(lab[1], set()).add((lab[2], lab[3]))
        cal, prev_to = {}, 0
        for n in sorted(seen):
            if len(seen[n]) != 1 or n != len(cal) + 1:
                return None, {}, {}, 'bad-calendar'
            a, b = next(iter(seen[n]))
            if a != prev_to + 1 or b < a or b > dim:
                return None, {}, {}, 'bad-calendar'
            cal[n], prev_to = (a, b), b
        if not cal:
            return None, {}, {}, 'no-dates'
    else:
        cal = dict(base_cal)
    k = len(cal)
    probs = {'undated': 0, 'outOfMonth': 0, 'labelMismatch': 0, 'errorCells': 0, 'missingPid': 0}
    weekly = {}
    for pid, gmv, qty, dv, wv, err in rows:
        if not pid:
            probs['missingPid'] += 1
            continue
        w = weekly.setdefault(pid, ([0.0] * k, [0.0] * k))
        d = parse_date(dv)
        if d is None:
            probs['undated'] += 1
            continue
        if (d.year, d.month) != (yr, mm):
            probs['outOfMonth'] += 1
            continue
        n = next((n for n, (a, b) in cal.items() if a <= d.day <= b), None)
        lab = week_label(wv)
        if n is None or lab != (mm, n, *cal[n]):
            probs['labelMismatch'] += 1
            continue
        if err:
            probs['errorCells'] += 1
            continue
        w[0][n - 1] += gmv
        w[1][n - 1] += qty
    return [{'n': n, 'from': a, 'to': b} for n, (a, b) in sorted(cal.items())], weekly, probs, 'ok'


def product_rows_out(products, weekly):
    """Baris produk payload: [pid, nama, kategori, gmv, qty] (indeks 0-4 tetap) + [gmv/minggu, qty/minggu, bulanan].
    Produk dengan total bulan 0 tetapi ada angka mingguan tetap dikirim dengan bulanan=0 (tidak masuk tabel bulanan)."""
    out = []
    for p in products.values():
        wk = weekly.get(p[0])
        has_w = bool(wk) and any(v != 0 for v in wk[0] + wk[1])
        if not (p[3] or p[4] or has_w):
            continue
        row = [p[0], p[1], p[2] or 'Tanpa kategori', round(p[3]), round(p[4])]
        if wk is not None:
            row += [[round(v) for v in wk[0]], [round(v) for v in wk[1]], 1 if (p[3] or p[4]) else 0]
        out.append(row)
    return out


def build_npure(titles, batch, doc_title, brand='npure'):
    cfg = NP_CFG[brand]
    phasing = {}
    if cfg.get('phasing') and 'PHASING' in [t.strip() for t in titles]:
        try:
            tab = next(t for t in titles if t.strip() == 'PHASING')
            phasing = blood_phasing(batch([f'{quote(tab)}!A1:Z80'])[0])
        except Exception:  # noqa: BLE001
            print('[phasing] error', file=sys.stderr)
            traceback.print_exc(file=sys.stderr)
    NP_RAW, raw_row = cfg['raw'], cfg['raw_row']  # menimpa nama modul hanya di fungsi ini
    yr_m = re.search(r'\b(20\d\d)\b', doc_title or '')
    if yr_m:
        yr = int(yr_m.group(1))
    elif cfg.get('year'):
        yr = cfg['year']  # judul sheet tanpa tahun (Ouji)
    else:
        raise ValueError(f'Tahun tidak bisa ditentukan dari judul sheet NPURE ("{doc_title}").')

    months, month_warn = {}, []
    for t in titles:
        m = re.fullmatch(cfg.get('cp_re', r'Creator Performance-(\w+)'), t.strip())
        mm = m and NPURE_MONTHS.get(m.group(1).lower())
        if not mm:
            continue
        if mm in months:
            month_warn.append(f'Ada dua tab untuk {BULAN_ID[mm]}: "{months[mm][0]}" dan "{t}"; yang dipakai "{months[mm][0]}".')
            continue
        perf = next((p for p in titles if (pm := re.fullmatch(r'Performance(?:\s+Summary)?\s+(\w+)', p.strip()))
                     and NPURE_MONTHS.get(pm.group(1).lower()) == mm), None)
        months[mm] = (t, perf)
    order = sorted(months)

    # tahap 1: kolom B (cari baris header) + tab Performance + sumber bertanggal (konten & produk)
    r1 = []
    for mm in order:
        cp, perf = months[mm]
        r1 += [f'{quote(cp)}!B1:B80', f'{quote(perf)}!A1:N30' if perf else f'{quote(cp)}!A1:A1']
    r1 += [f"{quote(NP_VB)}!A1:AZ300", f"{quote(NP_LS)}!A1:AZ300",
           f"{quote(NP_RAW)}!A{raw_row}:N"]
    v1 = batch(r1)
    colb = {mm: v1[2 * i] for i, mm in enumerate(order)}
    perfs = {mm: (v1[2 * i + 1] if months[mm][1] else []) for i, mm in enumerate(order)}
    vb_head, ls_head, raw = v1[2 * len(order):]
    vbm, vb_err = content_columns(vb_head, CONTENT_VB)
    lsm, ls_err = content_columns(ls_head, CONTENT_LS)
    vb_plan, ls_plan = content_plan(NP_VB, vbm, VIDEO_KEYS), content_plan(NP_LS, lsm, ['dur'])

    # tahap 2: baris total + header + sub-header (tanpa baris creator)
    hdr = {}
    for mm in order:
        h = next((i for i, r in enumerate(colb[mm]) if str(cell(r, 0)).strip() == 'CreatorUsername'), None)
        if h is not None and h >= 1:
            hdr[mm] = h
    r2 = [f'{quote(months[mm][0])}!A{hdr[mm]}:DZ{hdr[mm] + 2}' for mm in order if mm in hdr]
    v2all = batch(r2 + [r for _, r in vb_plan + ls_plan]) if r2 or vb_plan or ls_plan else []
    v2 = dict(zip([mm for mm in order if mm in hdr], v2all[:len(r2)]))
    vbv = {k: v for (k, _), v in zip(vb_plan, v2all[len(r2):])}
    lsv = {k: v for (k, _), v in zip(ls_plan, v2all[len(r2) + len(vb_plan):])}
    colmap, struct_err = {}, {}
    for mm in order:
        if mm not in hdr:
            struct_err[mm] = 'baris header "CreatorUsername" tidak ditemukan di kolom B baris 1–80'
            continue
        rows = v2[mm]
        cmap, err = npure_columns(cell(rows, 1) or [], cell(rows, 2) or [])
        if err:
            struct_err[mm] = err
        else:
            colmap[mm] = {**cmap, 'total_row': cell(rows, 0) or []}

    # tahap 3: username + kolom angka saja (mulai kolom jumlah Live Streaming sampai GMV TOTAL)
    ok = [mm for mm in order if mm in colmap]
    r3 = []
    for mm in ok:
        first = hdr[mm] + 3  # baris data pertama (1-based) = header + 2
        cp, c = months[mm][0], colmap[mm]
        r3 += [f'{quote(cp)}!B{first}:B', f'{quote(cp)}!{col_letter(c["ls"])}{first}:{col_letter(c["total"])}']
    v3 = batch(r3) if r3 else []
    data_rows = {mm: (v3[2 * i], v3[2 * i + 1]) for i, mm in enumerate(ok)}

    # konten bertanggal (header "Creator Username" di kolom B, sama dengan Cussons)
    bad_dates = {NP_VB: [], NP_LS: []}
    date_err = {1: set(), 2: set()}
    videos = content_read(NP_VB, vbm, vbv, bad_dates[NP_VB], None, date_err[1])
    lives = content_read(NP_LS, lsm, lsv, bad_dates[NP_LS], 'dur', date_err[2])
    date_warnings = [f'{len(v)} baris di tab "{t}" punya tanggal error dan tidak dihitung: '
                     f'{", ".join(v[:5])}{f" dan {len(v) - 5} lainnya" if len(v) > 5 else ""}; '
                     'status posting creator terkait ditandai belum diketahui.'
                     for t, v in bad_dates.items() if v]
    date_warnings += [f'Kolom tab "{t}" tidak dikenali ({e}): {n} per creator dan per minggu tidak dihitung; '
                      f'angka {n} bulan memakai tab Performance.'
                      for t, e, n in ((NP_VB, vb_err, 'video'), (NP_LS, ls_err, 'sesi live')) if e]

    # produk (RAW DATA SC TAP, range mulai baris 2 = header)
    raw_head = [str(x).strip().lower() for x in (cell(raw, 0) or [])]
    raw_ok = raw_head[:len(NP_RAW_HEAD)] == NP_RAW_HEAD
    raw_bad_date, raw_by_month = [], {}
    if raw_ok:
        for ri, r in enumerate(raw[1:], start=raw_row + 1):
            # relevan = punya PID, angka GMV/qty bukan 0, atau sel error (sisa rumus berisi 0 tanpa PID bukan transaksi)
            if not str(cell(r, 1)).strip() and not any(parse_num(cell(r, ci)) != 0 for ci in (6, 8, 10, 13)):
                continue
            d = serial_date(cell(r, 3))
            if not d:
                raw_bad_date.append(f'D{ri}')
                continue
            raw_by_month.setdefault((d.year, d.month), []).append((ri, r))

    rp = lambda v: f'Rp{v:,.0f}'.replace(',', '.')  # noqa: E731
    out_months = []
    for mm in order:
        cp_tab, perf_tab = months[mm]
        dim = calendar.monthrange(yr, mm)[1]
        warnings = list(month_warn) + list(date_warnings)
        perf = perfs[mm]
        base = {'key': f'{yr}-{mm:02d}', 'label': f'{BULAN_ID[mm]} {yr}', 'short': BULAN_ID[mm][:3]}
        c = colmap.get(mm)  # None = struktur tab Creator Performance tidak dikenali
        bad = {}

        def note_bad(tab, row_i, col_i, v):
            if parse_num(v) is None:
                bad.setdefault(tab, []).append(f'{col_letter(col_i)}{row_i + 1}')

        def month_products(pw=None):
            """produk bulan ini dari RAW DATA SC TAP (sumber terpisah dari tab Creator Performance).
            pw = kalender minggu Performance {n: {'from', 'to'}} untuk produk per minggu (Tahap 3)."""
            products, unknown, wrows = {}, 0, []
            if not raw_ok:
                warnings.append(f'Header tab "{NP_RAW}" (baris {raw_row}) tidak dikenali; data produk tidak ditampilkan.')
            for ri, r in raw_by_month.get((yr, mm), []):
                pid = str(cell(r, 1)).strip()
                vals = [cell(r, ci) for ci in (6, 8, 10, 13)]
                if pid or any(parse_num(v) != 0 for v in vals):  # relevan: punya PID, angka bukan 0, atau sel error
                    wrows.append((pid, num(vals[0]) + num(vals[1]) + num(vals[2]), num(vals[3]), cell(r, 3), cell(r, 4),
                                  any(parse_num(v) is None for v in vals)))
                if not pid:
                    continue
                for ci in (6, 8, 10, 13):
                    note_bad(NP_RAW, ri - 1, ci, cell(r, ci))
                gmv = num(cell(r, 6)) + num(cell(r, 8)) + num(cell(r, 10))
                if not str(cell(r, 0)).strip():
                    unknown += gmv
                p = products.setdefault(pid, [pid, str(cell(r, 2)).strip(), '', 0, 0])
                p[3] += gmv
                p[4] += num(cell(r, 13))
            if raw_bad_date and mm == order[-1]:
                warnings.append(f'{len(raw_bad_date)} baris di tab "{NP_RAW}" tanggalnya tidak terbaca dan tidak masuk bulan '
                                f'mana pun: {", ".join(raw_bad_date[:5])}{" …" if len(raw_bad_date) > 5 else ""}.')
            for tab, cells in bad.items():
                more = f' dan {len(cells) - 5} sel lain' if len(cells) > 5 else ''
                warnings.append(f'{len(cells)} sel berisi error (mis. #N/A) di tab "{tab}" dihitung sebagai 0: '
                                f'{", ".join(cells[:5])}{more}.')
            weekly_meta = {'productWeeks': None, 'productWeekly': 'bad-calendar', 'productProblems': {}}  # RAW selalu bertanggal
            weekly = {}
            if raw_ok and pw:
                cal, weekly, probs, sup = product_weekly(wrows, yr, mm, {n: (w['from'], w['to']) for n, w in pw.items()})
                # RAW lintas bulan: baris bertanggal tak terbaca tidak bisa dialokasikan ke bulan mana pun -> semua bulan
                # dianggap belum terjamin lengkap per minggu (bukan ditebak ke satu bulan)
                probs['undated'] += len(raw_bad_date)
                weekly_meta = {'productWeeks': cal, 'productWeekly': sup, 'productProblems': probs}
            for p in products.values():
                p[2] = p[2] or 'Tanpa kategori'
            return product_rows_out(products, weekly), round(unknown), weekly_meta

        # ---- tab Performance: ringkasan, blok mingguan, cut off ----
        sum_i = find_row(perf, 'brand')
        perf_ok = perf_tab and sum_i is not None and \
            [str(x).strip().lower() for x in (cell(perf, sum_i + 1) or [])][:13] == NP_PERF_HEAD
        if perf_tab and not perf_ok:
            warnings.append(f'Baris ringkasan tab "{perf_tab}" tidak dikenali: target dan angka resmi tidak dipakai.')
        g_i = find_row(perf, 'byweek-gmv') if perf_ok else None
        summary = cell(perf, sum_i + 2) if perf_ok else []
        weekly = cell(perf, g_i + 3) if g_i is not None else []
        if perf_tab and not perf_ok:  # tab ada tapi strukturnya lain: target & angka resmi tidak tersedia (bukan 0)
            target = {'gmv': None, 'creator': None, 'sv': None, 'ls': None, 'weekly': None}
            official = {'gmv': None, 'sv': None, 'ls': None, 'acquire': None}
        else:
            target, official = perf_figures(summary, weekly, perf_tab, f'Performance {BULAN_ID[mm]}', warnings, NP_VB, NP_LS,
                                            srow=sum_i + 3 if perf_ok else 5, wrow=g_i + 4 if g_i is not None else 11)
        # teks "Cut off - 18 Nov": Blood/NPURE di B2, Ouji di A1 -> cari di 3 baris pertama
        cut_m = next((mt for r in (perf[:3] if perf_ok else []) for v in r[:3]
                      if (mt := re.search(r'cut\s*off\s*[:\-]?\s*(.+)', str(v), re.I))), None)
        cutoff = cut_m.group(1).strip() if cut_m else None
        for k, v in phasing.get((yr, mm), {}).items():  # Blood: target bulanan dari tab PHASING (user 10 Des 2026)
            if v:
                target[k] = v

        # ---- kalender minggu: tab Performance (keputusan owner), dibandingkan dengan label Creator Performance ----
        perf_labels = [cell(cell(perf, g_i + 1), k) for k in WEEK_COLS] if g_i is not None else []
        pw = slot_weeks(perf_labels, dim)
        tw = slot_weeks(c['tap_labels'], dim) if c else {}
        sw = slot_weeks(c['sc_labels'], dim) if c else {}
        pn = sorted(pw)  # minggu yang berlabel sah; bulan boleh 4 atau 5 minggu (user 16 Nov 2026)
        perf_valid = len(pn) >= 4 and pn == list(range(1, len(pn) + 1)) and pw[1]['from'] == 1 and pw[pn[-1]]['to'] == dim \
            and all(pw[n + 1]['from'] == pw[n]['to'] + 1 for n in pn[:-1])
        if perf_valid and g_i is not None:
            # target GMV mingguan resmi untuk minggu yang ada; target di slot setelah minggu terakhir = tidak punya minggu
            wn = [num_or_none(cell(weekly, k)) for k in WEEK_COLS]
            if all(isinstance(wn[k], (int, float)) and wn[k] > 1000 for k in range(len(pn))):
                target['weekly'] = [wn[k] if k < len(pn) else None for k in range(5)]
            for k in range(len(pn), 5):
                if wn[k]:
                    warnings.append(f'Target GMV W{k + 1} di tab "{perf_tab}" ({col_letter(WEEK_COLS[k])}{g_i + 4}: '
                                    f'{rp(wn[k])}) terisi, padahal {BULAN_ID[mm]} hanya {len(pn)} minggu; target itu tidak '
                                    'masuk minggu mana pun (target bulanan tetap angka di baris ringkasan).')
        source = pw if perf_valid else tw
        if not perf_valid and perf_ok and c:
            warnings.append(f'Label minggu di tab "{perf_tab}" tidak lengkap/tidak berurutan; '
                            f'dashboard memakai label minggu tab "{cp_tab}".')

        if not c:  # struktur tidak dikenali: tanpa angka creator (bukan Rp0); Performance & produk tetap tampil
            err = f'Struktur tab "{cp_tab}" tidak dikenali: {struct_err[mm]}. Angka creator bulan ini tidak ditampilkan.'
            warnings.append(err)
            prods, unknown, wmeta = month_products(pw if perf_valid else None)
            out_months.append({**base, **wmeta, 'weeks': [{**pw[n], 'label': f"W{n} ({pw[n]['from']}-{pw[n]['to']})"} for n in sorted(pw)]
                               if perf_valid else [], 'target': target, 'official': official,
                               'roster': {'total': None, 'posting': None}, 'cpTotal': None, 'warnings': warnings,
                               'productSource': NP_RAW, 'weekError': err, 'structError': err, 'detailGmv': None,
                               'productUnknownCreatorGmv': unknown, 'cutoff': cutoff, 'gmvAvail': [False] * 5,
                               'contentAvail': {'video': vbm is not None, 'live': lsm is not None},
                               'creators': [], 'videoByCat': {}, 'products': prods})
            continue
        diffs = []
        for n in range(1, 6):
            for nm, lab_src in (('TAP', tw), ('SC', sw)):
                if perf_valid and n in lab_src and (lab_src[n]['from'], lab_src[n]['to']) != (pw[n]['from'], pw[n]['to']):
                    diffs.append(f'{nm} W{n} {lab_src[n]["from"]}–{lab_src[n]["to"]} vs {pw[n]["from"]}–{pw[n]["to"]}')
        if diffs:
            warnings.append(f'Label minggu di tab "{cp_tab}" beda dengan tab "{perf_tab}" ({"; ".join(diffs)}). '
                            'Dashboard memakai rentang tab Performance (keputusan owner 12 Okt 2026).')

        # ---- creator (baris pertama untuk username ganda, aturan owner) ----
        users, metrics = data_rows[mm]
        first = hdr[mm] + 2  # indeks 0-based baris data pertama
        creators, dupes = {}, {}
        slot_has = [False] * 5  # slot minggu yang selnya terisi (angka 0 pun dihitung terisi)
        slot_nz = [False] * 5   # slot minggu yang punya minimal satu sel GMV bukan 0
        for i, ur in enumerate(users):
            u = str(cell(ur, 0)).strip()
            if not u:
                continue
            mrow, ri = cell(metrics, i) or [], first + i
            vals = {}
            for off in [0, 1] + [c['sc'] - c['ls'] + k for k in range(15)] + [c['tap'] - c['ls'] + k for k in range(15)]:
                v = cell(mrow, off)
                note_bad(cp_tab, ri, c['ls'] + off, v)
                vals[off] = v
            sc = [num(vals[c['sc'] - c['ls'] + k]) for k in range(15)]
            tap = [num(vals[c['tap'] - c['ls'] + k]) for k in range(15)]
            if u.lower() in creators:
                if dup_matters(creators[u.lower()], num(vals[0]), num(vals[1]), sc, tap):
                    dupes.setdefault(u.lower(), [creators[u.lower()][7]]).append(ri + 1)
                continue
            for k in range(5):
                cells = [vals[c[src] - c['ls'] + 3 * k + j] for src in ('sc', 'tap') for j in range(3)]
                if any(str(v).strip() != '' for v in cells):
                    slot_has[k] = True
                if any(parse_num(v) != 0 for v in cells):  # None (error) juga dihitung bukan 0
                    slot_nz[k] = True
            creators[u.lower()] = [u, num(vals[0]), num(vals[1]), sc, tap, [0] * 5, [0] * 5, ri + 1]
        if dupes:
            items = [f'{creators[k][0]} (dihitung baris {rows[0]}, diabaikan baris {", ".join(map(str, rows[1:]))})'
                     for k, rows in sorted(dupes.items())]
            warnings.append(f'{len(dupes)} username muncul lebih dari sekali di tab "{cp_tab}"; hanya baris pertama '
                            f'yang dihitung: {"; ".join(items[:5])}{" …" if len(items) > 5 else ""}.')

        # ---- validasi minggu: slot berisi GMV harus punya rentang; slot kosong di tengah = belum diisi ----
        slot_gmv = [sum(sum(cr[3][k * 3:k * 3 + 3]) + sum(cr[4][k * 3:k * 3 + 3]) for cr in creators.values()) for k in range(5)]
        cut_m = re.match(r'(\d{1,2})\s*([A-Za-z]+)', cutoff or '')
        cut_day = int(cut_m.group(1)) if cut_m and NPURE_MONTHS.get(cut_m.group(2).lower()) == mm else None
        if cut_day:
            for n in sorted(source):
                if source[n]['from'] > cut_day and slot_has[n - 1]:
                    if slot_nz[n - 1]:  # ada sel bukan 0 (total bersih bisa saja 0) -> tetap dipakai, beri tahu
                        warnings.append(f'Kolom GMV W{n} di tab "{cp_tab}" sudah berisi angka (total {rp(slot_gmv[n - 1])}) '
                                        f'padahal minggu itu mulai setelah cut off {cutoff}; angkanya tetap dipakai.')
                    else:  # SETIAP sel 0 setelah cut off = angka bawaan sheet, bukan hasil terukur
                        slot_has[n - 1] = False
        for k in range(5):  # slot tanpa label yang SEMUA selnya 0 = minggu tidak dipakai (mis. Blood Nov 2026: 4 minggu,
            if (k + 1) not in source and not slot_nz[k]:  # kolom W5 berisi rumus bernilai 0), bukan definisi rusak
                slot_has[k] = False
        severe = []
        lost = [k for k in range(5) if (slot_has[k] or slot_gmv[k]) and (k + 1) not in source]
        if lost:
            severe.append(f'rentang {", ".join(f"W{k + 1}" for k in lost)} tidak terbaca padahal kolom minggu itu terisi')
        ns = sorted(source)
        for a, b in zip(ns, ns[1:]):
            if source[b]['from'] <= source[a]['to']:
                severe.append(f'W{a} ({source[a]["from"]}–{source[a]["to"]}) tumpang tindih dengan '
                              f'W{b} ({source[b]["from"]}–{source[b]["to"]})')
        if not perf_valid:  # kalender cadangan dari label Creator Performance: TAP dan SC harus sama
            beda = [f'W{n} TAP {tw[n]["from"]}–{tw[n]["to"]} vs SC {sw[n]["from"]}–{sw[n]["to"]}'
                    for n in sorted(set(tw) & set(sw)) if (tw[n]['from'], tw[n]['to']) != (sw[n]['from'], sw[n]['to'])]
            beda += [f'W{n} hanya berlabel di {"TAP" if n in tw else "SC"}' for n in sorted(set(tw) ^ set(sw))
                     if slot_has[n - 1]]
            if beda:
                severe.append('label TAP dan SC tidak sama (' + '; '.join(beda) + ')')
        week_error = None
        if severe:
            week_error = (f'Definisi minggu {BULAN_ID[mm]} tidak valid: {"; ".join(severe)}. Angka per minggu, target, '
                          'status capaian dan pembanding bulan ini tidak ditampilkan.')
            warnings.append(week_error)
        weeks = [{**source[n], 'label': f"W{n} ({source[n]['from']}-{source[n]['to']})"} for n in sorted(source)]
        last_filled = max((k + 1 for k in range(5) if slot_has[k]), default=0)
        empty_mid = [k + 1 for k in range(last_filled - 1) if not slot_has[k]]
        if empty_mid:
            warnings.append(f'Kolom GMV {", ".join(f"W{n}" for n in empty_mid)} di tab "{cp_tab}" masih kosong '
                            f'padahal W{last_filled} sudah terisi; minggu itu dianggap belum ada data, bukan 0.')

        # ---- target mingguan video SV & sesi live (tab Performance) ----
        def weekly_content(label, key):
            i = find_row(perf, label) if perf_valid else None
            if i is None:
                return None
            labs = [cell(cell(perf, i + 1), k) for k in WEEK_COLS]
            vals = [cell(cell(perf, i + 3), k) for k in WEEK_COLS]
            notes = []
            for k, lab in enumerate(labs):
                if k + 1 not in pw:  # slot setelah minggu terakhir (bulan 4 minggu)
                    continue
                ws = week_ranges([lab])
                if len(ws) != 1 or (ws[0]['from'], ws[0]['to']) != (pw[k + 1]['from'], pw[k + 1]['to']):
                    warnings.append(f'Label minggu {key} di tab "{perf_tab}" ({col_letter(WEEK_COLS[k])}{i + 2}: '
                                    f'"{str(lab)[:20]}") tidak cocok dengan rentang W{k + 1}; target mingguan {key} '
                                    'yang tampil adalah PERKIRAAN (target bulan dibagi rata per hari).')
                    return None
                if ws[0]['n'] != k + 1:
                    notes.append(f'{col_letter(WEEK_COLS[k])}{i + 2} tertulis W{ws[0]["n"]} ({ws[0]["from"]}–{ws[0]["to"]})')
            nums = [num_or_none(v) if k + 1 in pw else None for k, v in enumerate(vals)]
            if any(nums[k] is None for k in range(5) if k + 1 in pw):
                broken = [f'{col_letter(WEEK_COLS[k])}{i + 4} {describe(v)}' for k, v in enumerate(vals) if k + 1 in pw and num_or_none(v) is None]
                warnings.append(f'Target mingguan {key} di tab "{perf_tab}" bukan angka ({", ".join(broken)}); '
                                'target mingguan yang tampil adalah PERKIRAAN (target bulan dibagi rata per hari).')
                return None
            if notes:
                warnings.append(f'Label minggu {key} di tab "{perf_tab}" salah nomor ({"; ".join(notes)}), tetapi '
                                'rentang tanggal dan posisinya sesuai; dipakai sesuai posisi kolom.')
            return nums
        target['weeklySv'] = weekly_content('contentsv', 'video SV')
        target['weeklyLs'] = weekly_content('contentls', 'sesi live')

        # ---- konten per creator per minggu (hanya creator roster; sama dengan Cussons) ----
        if weeks and not week_error:
            covered = {d for w in weeks for d in range(w['from'], w['to'] + 1)}
            gap_days = [d for d in range(1, dim + 1) if d not in covered]
            if gap_days:
                warnings.append(f'Rentang minggu tidak mencakup tanggal {", ".join(map(str, gap_days[:10]))}'
                                f'{" …" if len(gap_days) > 10 else ""}; video/live di tanggal itu tidak terhitung per minggu.')
        outside = {NP_VB: 0, NP_LS: 0}
        outside_u = {NP_VB: {}, NP_LS: {}}  # username di luar roster -> jumlah konten (disebut di peringatan)
        cerr = {u: (1 if u in date_err[1] else 0) | (2 if u in date_err[2] else 0) for u in creators}
        for tab, rows, idx in ((NP_VB, videos, 5), (NP_LS, lives, 6)):
            for y, m_, d, u, cnt, _, bad_at in rows:
                if (y, m_) != (yr, mm):
                    continue
                if u not in creators:
                    outside[tab] += cnt
                    outside_u[tab][u] = outside_u[tab].get(u, 0) + cnt
                    continue
                wk = week_of_day(weeks, d)
                if wk:
                    if bad_at:
                        bad.setdefault(tab, []).append(bad_at)
                        cerr[u] |= 1 if idx == 5 else 2
                    creators[u][idx][wk - 1] += cnt
        for tab, n in outside.items():
            if n:
                who = sorted(outside_u[tab].items(), key=lambda x: (-x[1], x[0]))
                names = '; '.join(f'{u} ({int(k)} konten)' for u, k in who[:5]) + (' …' if len(who) > 5 else '')
                warnings.append(f'{int(n)} konten di tab "{tab}" bulan ini dari username yang tidak ada di tab "{cp_tab}": '
                                f'{names}. Tidak dihitung per creator; tambahkan username itu ke tab "{cp_tab}" kalau memang creator program.')

        # ---- rekonsiliasi: rincian creator vs baris total tab Creator Performance vs tab Performance ----
        cp_total_v = cell(c['total_row'], c['total'])
        cp_total = None if (cp_total_v == '' or is_broken(cp_total_v)) else num(cp_total_v)
        detail_total = sum(sum(cr[3]) + sum(cr[4]) for cr in creators.values())
        if cp_total is not None and abs(detail_total - cp_total) > 1:
            warnings.append(f'Jumlah GMV per creator ({rp(detail_total)}) beda dengan total di '
                            f'tab "{cp_tab}" ({rp(cp_total)}). Dashboard memakai rincian per creator.')
        ref_total = cp_total if cp_total is not None else detail_total
        if official['gmv'] is not None and abs(ref_total - official['gmv']) > 1:
            warnings.append(f'Total GMV di tab "{cp_tab}" ({rp(ref_total)}) beda dengan '
                            f'tab "{perf_tab}" ({rp(official["gmv"])}). Dashboard memakai angka per creator.')

        # produk per minggu HANYA memakai kalender tab Performance (keputusan owner); kalender Performance tidak sah ->
        # per minggu tidak tersedia, walau halaman lain memakai label Creator Performance sebagai cadangan
        prods, unknown, wmeta = month_products(pw if perf_valid else None)
        out_months.append({
            **base, **wmeta, 'weeks': weeks, 'target': target, 'official': official,
            'roster': {'total': len(creators), 'posting': None},
            'cpTotal': cp_total, 'warnings': warnings, 'productSource': NP_RAW,
            'weekError': week_error, 'detailGmv': round(detail_total),
            'productUnknownCreatorGmv': unknown, 'cutoff': cutoff,
            # GMV per minggu tersedia? false = semua sel GMV minggu itu kosong (belum diisi), bukan 0
            'gmvAvail': [bool(slot_has[n - 1]) for n in range(1, 6)],
            'contentAvail': {'video': vbm is not None, 'live': lsm is not None},
            'contentPartial': {'video': any(v & 1 for v in cerr.values()), 'live': any(v & 2 for v in cerr.values())},
            'creators': [[cr[0], cr[1], cr[2], compact(cr[3]), compact(cr[4]), compact(cr[5]), compact(cr[6]), cerr[k]]
                         for k, cr in creators.items()],
            'videoByCat': {},
            'products': prods,
            # RAW DATA SC TAP: A creator, B product id, D tanggal, G GMV LS, I GMV SV, K GMV SL, N kuantitas
            'daily': daily_block([(cell(r, 0), cell(r, 3), num(cell(r, 6)), num(cell(r, 8)), num(cell(r, 10)),
                                   cell(r, 1), num(cell(r, 13))) for _, r in raw_by_month.get((yr, mm), [])],
                                 yr, mm, videos, lives, creators) if raw_ok else None,
            'dailySource': NP_RAW if raw_ok else None,
        })

    extra = {}
    if phasing:  # target PHASING semua bulan (termasuk bulan yang belum ada datanya) untuk proyeksi bulan depan
        extra['phasing'] = {f'{y}-{m:02d}': v for (y, m), v in sorted(phasing.items())}
    if cfg.get('demo'):
        try:
            extra['demografi'] = _demografi.build(titles, batch, cfg['demo'], num, col_letter, quote)
        except Exception:  # noqa: BLE001 -- demografi gagal tidak boleh menjatuhkan dashboard; isi sheet tidak ikut ke log
            ref = uuid.uuid4().hex[:8]
            print(f'[demografi] error ref={ref}', file=sys.stderr)
            traceback.print_exc(file=sys.stderr)
            extra['demografi'] = {'error': f'Data demografi gagal dibaca (kode {ref}).'}

    if cfg.get('prov'):
        try:
            cp = _demografi.creator_provinces(titles, batch, quote)
            if cp:
                extra['creatorProv'] = cp
        except Exception:  # noqa: BLE001 -- peta gagal tidak boleh menjatuhkan dashboard; isi sheet tidak ikut ke log
            print('[creatorProv] error', file=sys.stderr)
            traceback.print_exc(file=sys.stderr)
        # Tracker Seeding Sample (user 22 Des 2026): SOW 2 SV + 1 LS per paket sejak Tgl Diterima
        try:
            sd = _seeding.build(titles, batch, quote, videos, lives, yr, serial_date, live_minutes,
                                (extra.get('creatorProv') or {}).get('wa'))
            if sd:
                extra['seeding'] = sd
        except Exception:  # noqa: BLE001
            print('[seeding] error', file=sys.stderr)
            traceback.print_exc(file=sys.stderr)

    return {'generatedAt': datetime.datetime.now(datetime.timezone.utc).isoformat(), 'months': out_months, **extra,
            # Ouji: tanpa sesi live (tab Live Streaming kosong) dan tanpa kategori video (VIDEO BANK tanpa kolom CAT)
            'capabilities': ({'productCategory': False, 'live': False, 'videoCategory': False} if brand == 'ouji'
                             else {'productCategory': False}),
            'videos': video_list(vbv, vbm), 'videoSource': 'kolom GMV di tab VIDEO BANK'}


def get_data(brand='cussons', force=False):
    c = _cache.setdefault(brand, {'at': 0, 'data': None})
    now = time.time()
    fresh = c['data'] and now - c['at'] < CACHE_TTL
    if fresh and not (force and now - c['at'] >= REFRESH_MIN_GAP):
        return c['data']
    # dibaca SEBELUM isi sheet: edit yang masuk di tengah proses tidak diakui sebagai sudah tampil
    edited = sheet_edited_at([BRANDS[brand]] + ([HANSA_AFF_ID] if brand == 'hansaplast' else []))
    f = fetch_sheets(BRANDS[brand])
    if brand in NP_CFG:
        data = build_npure(f[0], f[1], f[2] if len(f) > 2 else '', brand)
    elif brand == 'hansaplast':
        data = build(f[0], f[1], brand, fetch_sheets(HANSA_AFF_ID))
    else:
        data = build(f[0], f[1])
    c['data'] = {**data, 'brand': brand, 'sheetEditedAt': edited, **LABELS[brand]}
    c['at'] = now
    return c['data']


# dashboard external: project Vercel terpisah dengan env EXTERNAL_BRAND; hanya brand itu, payload daftar putih
EXTERNAL_BRANDS = {'npure', 'cussons'}


def external_brand():
    """None = dashboard internal. Nilai env yang tidak dikenal tetap dianggap external (ditolak, bukan jadi internal)."""
    return os.environ.get('EXTERNAL_BRAND', '').strip().lower() or None


def get_external(brand):
    c = _cache.setdefault('external:' + brand, {'at': 0, 'data': None})
    if not c['data'] or time.time() - c['at'] >= CACHE_TTL:
        data = get_data(brand, force=True)
        titles, batch, _ = fetch_sheets(BRANDS[brand])
        c['data'] = _external.build(brand, data, titles, batch, content_columns, num)
        c['at'] = time.time()
    return c['data']


def parse_query(path):
    """-> (brand, refresh). brand None = ditolak: kosong, ganda atau tidak dikenal. Tanpa ?brand = cussons."""
    q = urllib.parse.parse_qs(urllib.parse.urlsplit(path or '').query, keep_blank_values=True)
    brands = q.get('brand', ['cussons'])
    brand = brands[0] if len(brands) == 1 and brands[0] in BRANDS else None
    return brand, q.get('refresh') == ['1']


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        sess = _auth.authorized(self.headers.get('Cookie'))
        if not sess:  # allowlist dicek ulang tiap request
            return self._send(401, {'error': 'Sesi berakhir atau akses sudah dicabut, silakan masuk lagi.'})
        ext = external_brand()
        if ext:
            return self._external(ext)
        brand, force = parse_query(self.path)
        if brand is None:
            return self._send(400, {'error': 'Brand tidak dikenal.'})
        if BRANDS[brand] is None:
            return self._send(503, {'error': 'Dashboard brand ini sedang disiapkan.', 'brand': brand, 'unavailable': True})
        try:
            data = get_data(brand, force=force)
        except Exception:  # noqa: BLE001 -- detail cuma di log server, UI dapat pesan umum + kode
            ref = uuid.uuid4().hex[:8]
            print(f'[api/data] error ref={ref}', file=sys.stderr)
            traceback.print_exc(file=sys.stderr)
            return self._send(502, {'error': f'Data dari sheet gagal dibaca (kode {ref}).'})
        if brand == 'cussons' and data.get('categorySource') and category.enabled() and category.can_edit(sess):
            data = {**data, 'catEdit': category.CATEGORIES}  # salinan: izin edit tidak ikut tersimpan di cache bersama
        self._send(200, data)

    def _external(self, brand):
        asked = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path or '').query, keep_blank_values=True).get('brand')
        if brand not in EXTERNAL_BRANDS or (asked and asked != [brand]):
            return self._send(400, {'error': 'Brand tidak dikenal.'})
        try:
            data = get_external(brand)
        except Exception:  # noqa: BLE001 -- detail cuma di log server
            ref = uuid.uuid4().hex[:8]
            print(f'[api/data external] error ref={ref}', file=sys.stderr)
            traceback.print_exc(file=sys.stderr)
            return self._send(502, {'error': f'Data belum bisa dibaca (kode {ref}).'})
        self._send(200, data)

    def _send(self, code, body):
        raw = json.dumps(body, ensure_ascii=False, separators=(',', ':')).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Cache-Control', 'private, no-store')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


if __name__ == '__main__':
    # Cek lokal: GOOGLE_SERVICE_ACCOUNT_JSON boleh diisi path file credentials.json
    v = os.environ.get('GOOGLE_SERVICE_ACCOUNT_JSON', '')
    if v and not v.lstrip().startswith('{'):
        os.environ['GOOGLE_SERVICE_ACCOUNT_JSON'] = open(v, encoding='utf-8').read()
    t = time.time()
    data = get_data(sys.argv[1] if len(sys.argv) > 1 else 'cussons')  # python api/data.py hansaplast
    size = len(json.dumps(data, separators=(',', ':')))
    for mo in data['months']:
        gmv = sum(sum(c[3] or [0]) + sum(c[4] or [0]) for c in mo['creators'])
        sv = sum(sum(c[5] or [0]) for c in mo['creators'])
        lv = sum(sum(c[6] or [0]) for c in mo['creators'])
        ok = 'OK ' if mo['official']['gmv'] is not None and abs(gmv - mo['official']['gmv']) <= 1 else 'BEDA'
        print(f"{mo['label']:<15} {ok} GMV creator {gmv:>14,.0f} | resmi {mo['official']['gmv'] or 0:>14,.0f} | "
              f"SV {sv:>5.0f}/{mo['official']['sv'] or 0:<5.0f} LS {lv:>4.0f}/{mo['official']['ls'] or 0:<4.0f} | "
              f"creator {len(mo['creators'])} | produk {len(mo['products'])} ({mo['productSource']}) | "
              f"minggu {[w['label'] for w in mo['weeks']]} | target mingguan {mo['target']['weekly']}")
        if mo.get('daily'):
            dly = mo['daily']
            dsum = sum(map(sum, dly['total']))
            per_c = sum(sum(sum(r[1:]) for r in rows) for rows in dly['creators'].values())
            print(f"   harian ({mo['dailySource']}): {dsum:,.0f} | selisih vs creator {dsum - gmv:+,.0f} | "
                  f"tanpa username {dsum - per_c:,.0f} | tanggal tak terbaca {dly['undated']:,.0f} | "
                  f"hari terakhir {max((k + 1 for k, t in enumerate(dly['total']) if any(t)), default=0)}")
            pg = sum(r[1] for rows in dly['products'].values() for r in rows)
            pq = sum(r[2] for rows in dly['products'].values() for r in rows)
            mg, mq = sum(p[3] for p in mo['products']), sum(p[4] for p in mo['products'])
            print(f"   produk harian: GMV {pg:,.0f} vs bulanan {mg:,.0f} (selisih {pg - mg:+,.0f}) | "
                  f"qty {pq:,.0f} vs {mq:,.0f} (selisih {pq - mq:+,.0f}) | {len(dly['products'])} produk")
        for wrn in mo['warnings']:
            print('   PERINGATAN:', wrn)
        # username dobel di roster: sheet menjumlah semua baris, dashboard hanya baris pertama (aturan owner)
        assert ok == 'OK ' or any('lebih dari sekali' in w for w in mo['warnings']), f"GMV {mo['label']} tidak sama dengan tab Performance"
    print(f'{time.time() - t:.1f} detik, JSON {size / 1e6:.2f} MB')
