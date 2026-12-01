"""python test_external.py [keluaran.json] -- payload dashboard external (data karangan, tanpa akses sheet)."""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'api'))
import _external as x  # noqa: E402
import data as d  # noqa: E402

HEAD = ['Category Activity', 'Product Focus', 'Mechanism', 'Detail', 'Hashtag', 'Periode', 'Tanggal Pengumuman', 'Hadiah',
        'Total Value Hadiah', 'Link Form Submission (Content only)', 'Link responses', '# of Affiliate Participants',
        '# of Content / GMV / LS generated', 'Winner & Recap SV/ GMV']
LINKS = ['https://forms.gle/RAHASIA', 'https://docs.google.com/spreadsheets/d/RAHASIA/edit']
CAMP = [[''] * 11 + ['OUTPUT'], HEAD, ['SEPTEMBER'],
        ['Most SV', 'All Product', 'Upload video.\nPakai link: https://affiliate-id.tokopedia.com/api/v1/share/ABC', 'Minimal 40 video',
         '#NPURE', '1–30 SEP 2026', '4 Okt 2026', 'Top 1: Rp1.500.000', '3,250,000', *LINKS, 34, '806 konten', 'creator_a 411'],
        [], ['OKTOBER'],
        ['Most GMV', 'Product Focus', 'Isi', 'Minimal GMV', 'Hadiah 1.100.000', '', '', 'Top 15', '-', '-', '', '-', '-'],
        ['NOVEMBER'], ['Most LS', 'All Product', 'Live', 'Top 3', '#NPURE', '15–30 November 2026', '5 Desember 2026', 'Rp350.000']]

rows = x.parse_campaigns(CAMP, 2026)
assert [(c['name'], c['month'], c['from'], c['to']) for c in rows] == [
    ('Most SV', 9, 1, 30), ('Most GMV', 10, None, None), ('Most LS', 11, 15, 30)], rows
assert rows[1]['hashtag'] == '' and rows[1]['product'] == '' and rows[1]['prizeTotal'] == '' and rows[1]['participants'] == ''
text = json.dumps(rows)
assert 'RAHASIA' not in text and 'http' not in text and 'forms.gle' not in text, text
assert x.parse_period('21-27 sept ', 2026) == (9, 21, 27) and x.parse_period('17 - 30 sept 2026', 2026) == (9, 17, 30)
assert x.parse_period('minggu kedua', 2026) is None and x.parse_period('30-31 SEP', 2026) is None
assert x.duration_minutes('0:32:00') == 32 and x.duration_minutes(1 / 24) == 60 and x.duration_minutes('') is None

# data karangan berbentuk keluaran build_npure
import random  # noqa: E402

random.seed(7)
names = [f'creator_{i:03d}' for i in range(1, 121)]
products = ['NPURE Cica Toner 150ml', 'NPURE Noni Cleanser 50ml', 'NPURE Micellar Water Acne 300ml', 'NPURE Sunscreen SPF50']
months, videos, live_rows = [], [], [['No', 'Creator Username', 'cek', 'Live Room ID', 'Count', 'Live Date', 'Live Start', 'End',
                                     'Duration', 'Date', 'Month', 'Year', 'GMV']]
for mm, last in ((9, 30), (10, 31), (11, 22)):
    weeks = [{'n': n, 'from': a, 'to': b, 'label': ''} for n, (a, b) in enumerate(
        ((1, 7), (8, 14), (15, 21), (22, 28), (29, 30 if mm != 10 else 31)), 1)]
    creators, daily_c, daily_k, total = [], {}, {}, [[0, 0, 0] for _ in range(30 if mm != 10 else 31)]
    for u in names:
        sc, tap, vid, liv = [0] * 15, [0] * 15, [0] * 5, [0] * 5
        for day in range(1, last + 1):
            wk = next(w['n'] for w in weeks if w['from'] <= day <= w['to']) - 1
            if random.random() < 0.05:
                g = [random.choice([0, 0, random.randint(20, 400) * 1000]), random.randint(0, 150) * 1000, random.choice([0, 0, 0, 15000])]
                for j in range(3):
                    tap[wk * 3 + j] += g[j]
                    total[day - 1][j] += g[j]
                daily_c.setdefault(u, []).append([day, *g])
            if random.random() < 0.07:
                vid[wk] += 2
                daily_k.setdefault(u, []).append([day, 2, 0])
        creators.append([u, 0, 0, sc, tap, vid, liv, 0])
        if random.random() < 0.2:
            videos.append([f'2026-{mm:02d}-{random.randint(1, last):02d}', u, str(7600000000000000000 + len(videos)),
                           random.randint(50, 900) * 1000, random.choice(products)])
        if random.random() < 0.15:
            live_rows.append(['1', u, u, '76', 1, '', '', '', '1:12:00', random.randint(1, last), mm, 2026, random.randint(10, 800) * 1000])
    sheet_gmv = sum(map(sum, total))
    months.append({'key': f'2026-{mm:02d}', 'label': '', 'weeks': weeks, 'cutoff': f'{last} {"Nov" if mm == 11 else "x"}',
                   'target': {'gmv': round(sheet_gmv * 1.3), 'creator': 150, 'sv': 900, 'ls': 60, 'weekly': [round(sheet_gmv * 0.26)] * 5,
                              'weeklySv': [200] * 5, 'weeklyLs': None},
                   'official': {'gmv': sheet_gmv, 'sv': 700, 'ls': 33, 'acquire': 120}, 'creators': creators,
                   'products': [[str(1000 + i), p, '', (4 - i) * 5000000, (4 - i) * 70] for i, p in enumerate(products)],
                   'daily': {'total': total, 'creators': daily_c, 'content': daily_k, 'products': {}, 'undated': 0},
                   'gmvAvail': [True, True, True, True, mm != 11], 'warnings': ['PERINGATAN INTERNAL baris 12'],
                   'weekError': None, 'productSource': 'RAW DATA RAHASIA', 'dailySource': 'RAW DATA RAHASIA'})

provs = [{'name': n, 'creators': c, 'sv': c, 'ls': c // 5, 'video': c, 'live': c, 'gmvSv': c * 9000, 'gmvLs': c * 4000} for n, c in
         (('Jawa Barat', 760), ('Jawa Timur', 500), ('Jawa Tengah', 480), ('Banten', 200), ('DKI Jakarta', 180), ('DI Yogyakarta', 90),
          ('Sumatera Utara', 130), ('Lampung', 70), ('Bali', 40), ('Sulawesi Selatan', 55), ('Kalimantan Timur', 20), ('Papua', 2))]
internal = {'generatedAt': '2026-11-26T03:00:00+00:00', 'months': months, 'videos': videos, 'brand': 'npure',
            'sheet': '[INT] SHEET RAHASIA', 'tab': 'TAB RAHASIA',
            'demografi': {'provinces': provs, 'totals': {'creators': 2534, 'sv': 2200, 'ls': 600}, 'duplicates': 2,
                          'unknown': {'creators': 7, 'rows': {'sv': [758]}}, 'sources': {'sv': 'TAB RAHASIA'}, 'warnings': ['baris RAHASIA']}}
TITLES = ['Strategy and Plan Activity ', 'Live Streaming', 'Database Creator WEI']


def batch(ranges):
    out = []
    for r in ranges:
        tab, a1 = r.rsplit('!', 1)
        if 'Strategy' in tab:
            out.append(CAMP)
        elif a1 == 'A1:AZ300':
            out.append(live_rows[:300])
        else:
            col = ord(a1.split(':')[0]) - 65
            out.append([[row[col]] for row in live_rows])
    return out


res = x.build('npure', internal, TITLES, batch, d.content_columns, d.num)
assert res['missing'] == [] and len(res['months']) == 3 and len(res['campaigns']) == 3
nov, src = res['months'][-1], months[-1]
assert nov['cutoff'] == 22 and res['months'][0]['cutoff'] == 30, (nov['cutoff'], res['months'][0]['cutoff'])
assert nov['kpi']['gmv'][1] == sum(nov['channels'].values()) == src['official']['gmv'], nov['kpi']
assert sum(c[1] + c[2] + c[3] for c in nov['creators']) == nov['kpi']['gmv'][1]
assert nov['kpi']['sv'] == [900, 700] and nov['weeks'][4]['ls'] is None and nov['lives'] and nov['lives'][0]['dur'] == 72
assert nov['videos'] and nov['videos'][0]['url'].startswith('https://www.tiktok.com/@')
assert res['map']['unknown'] == 7 and 'rows' not in json.dumps(res['map'])
payload = json.dumps(res)
for secret in ('RAHASIA', 'PERINGATAN', 'warnings', 'sheet', 'forms.gle', 'docs.google', 'Database Creator'):
    assert secret not in payload, f'ikut ke payload external: {secret}'

# Cussons: header kampanye beda, peta roster + share link, tanpa kebocoran
CC = [['', 'PLANNING'], ['Brand', 'Category Activity ', 'Tier/Group', 'Mechanism', 'Detail', 'Hashtag', 'Month', 'Periode', 'Tanggal Pengumuman',
      'Hadiah', 'Value', 'Estimate # of SV Submission', 'Link Recap of Creator & Video ', 'Affiliates Submission', '# Of Content SV',
      'TOTAL GMV / Total Video', 'Top Product Sold', 'Link PID'], ['(nama brand)', '(contoh)', '(tier)'], ['JULI'],
      ['Cussons', 'Competition', 'All Product', 'isi', 'min', '#A', 'Juli', '1-31 Juli', '', 'Juara 1', 'Rp1', 'RAHASIA', LINKS[1], '3 Creator', '61 SV', 'RAHASIA', 'RAHASIA', LINKS[0]]]
cp = x.parse_campaigns(CC, 2026, x.BRAND_CFG['cussons']['cols'])
assert len(cp) == 1 and (cp[0]['month'], cp[0]['from'], cp[0]['to'], cp[0]['participants']) == (7, 1, 31, '3 Creator'), cp
assert 'RAHASIA' not in json.dumps(cp)
ci = {**internal, 'brand': 'cussons', 'categorySource': 'RAHASIA', 'sheetEditedAt': 'RAHASIA', 'catEdit': ['RAHASIA'], 'demografi': {
    **internal['demografi'], 'mode': 'roster', 'sources': {'alamat': 'RAHASIA'}}}
ci['months'] = [{**m, 'commission': 987654321} for m in months]
cr = x.build('cussons', ci, ['STRATEGY & ACTIVATION PLAN', 'LIVE STREAMING'], lambda r: [CC] if 'STRATEGY' in r[0] else batch(r), d.content_columns, d.num)
assert cr['missing'] == [] and cr['map']['roster'] and len(cr['campaigns']) == 1 and cr['months'][-1]['lives']
for secret in ('RAHASIA', 'PERINGATAN', 'warnings', 'sheet', 'docs.google', 'commission', '987654321', 'catEdit'):
    assert secret not in json.dumps(cr), f'ikut ke payload external cussons: {secret}'
assert d.EXTERNAL_BRANDS == {'npure', 'cussons'}

# mode external: hanya brand itu; env tak dikenal tidak jatuh menjadi dashboard internal
os.environ['EXTERNAL_BRAND'] = 'npure'
assert d.external_brand() == 'npure'
os.environ['EXTERNAL_BRAND'] = 'salah'
assert d.external_brand() == 'salah' and 'salah' not in d.EXTERNAL_BRANDS
del os.environ['EXTERNAL_BRAND']
assert d.external_brand() is None

# handler: brand lain ditolak, tanpa sesi ditolak
sent = []
h = d.handler.__new__(d.handler)
h._send = lambda code, body: sent.append((code, body))
d.get_external = lambda brand: {'brand': brand}
for path, want in (('/api/data', 200), ('/api/data?brand=npure', 200), ('/api/data?brand=cussons', 400),
                   ('/api/data?brand=npure&brand=cussons', 400), ('/api/data?brand=', 400)):
    h.path, sent[:] = path, []
    h._external('npure')
    assert sent[0][0] == want, (path, sent)
os.environ.update(EXTERNAL_BRAND='npure', SESSION_SECRET='tes', ALLOWED_DOMAINS='', ALLOWED_EMAILS='')
h.path, h.headers, sent[:] = '/api/data', {}, []
h.do_GET()
assert sent[0][0] == 401, sent
del os.environ['EXTERNAL_BRAND']
for path, want in (('/api/data', 200), ('/api/data?brand=cussons', 200), ('/api/data?brand=npure', 400)):
    h.path, sent[:] = path, []
    h._external('cussons')
    assert sent[0][0] == want, (path, sent)

if len(sys.argv) > 1:
    with open(sys.argv[1], 'w', encoding='utf-8') as f:
        json.dump(res, f)
print('OK')
