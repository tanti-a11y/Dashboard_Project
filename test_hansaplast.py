"""Cek parser Hansaplast tanpa akses sheet: python test_hansaplast.py"""
import sys

sys.path.insert(0, 'api')
import data  # noqa: E402

# PHASING A7:BZ11: judul blok baris 7, total baris 9, header bulan (tanggal serial) baris 11
row7 = [''] * 60
row7[1], row7[23], row7[41], row7[52] = 'Creator Target', 'SV Target', 'LS Target', 'GMV Target'
row9, row11 = [''] * 60, [''] * 60
OCT, NOV = 46296, 46327  # 1 Okt & 1 Nov 2026
row11[10], row9[10] = OCT, 0          # creator target 0 -> belum ada
row11[30], row9[30] = OCT, '-'        # SV target '-' -> belum ada
row11[46], row9[46] = OCT, 99         # blok LS diabaikan
row11[57], row9[57] = OCT, 55000000
row11[58], row9[58] = NOV, '#N/A'
t, bad = data.phasing_targets([row7, [], row9, [], row11])
assert t[(2026, 10)] == {'creator': None, 'sv': None, 'gmv': 55000000}, t
assert t[(2026, 11)] == {'gmv': None} and bad == ['BG9 (error)'], (t, bad)

assert data.dmy_iso('09-09-2026') == '2026-09-09' and data.dmy_iso('2026-10-05') == '2026-10-05'
assert data.dmy_iso(46300.5) == 46300.5

# header VIDEO BANK: "Creator Username" di kolom D (Hansaplast) dan di kolom B (Cussons/NPURE)
head = ['', 'Account', 'Creator Tier', 'Creator Username', 'Count', 'Upload Date', 'Date', 'Month', 'Year']
m, err = data.content_columns([[], head], data.CONTENT_VB)
assert err is None and (m['user'], m['count'], m['date']) == (3, 4, 6), (m, err)
m, err = data.content_columns([['', 'Creator Username', 'Count', 'Date', 'Month', 'Year']], data.CONTENT_VB)
assert err is None and m['user'] == 1, (m, err)

# 10 Best Konten: video ber-GMV dari kolom GMV, atau dari peta GMV per video id (Hansaplast); id dobel -> GMV terbesar
cmap = {'user': 1, 'count': 2, 'date': 3, 'month': 4, 'year': 5, 'vid': 6, 'gmv': 7}
vals = {'user': [['Creator Username'], ['a'], ['b'], ['a']], 'dmy': [[], [5, 10, 2026], [6, 10, 2026], [5, 10, 2026]],
        'vid': [[], ['111'], ['222'], ['111']], 'gmv': [[], [100], [0], [300]], 'prod': [[], ['P' * 120], [''], ['']]}
v = data.video_list(vals, cmap)
assert v == [['2026-10-05', 'a', '111', 300, 'P' * 89 + '…']], v
v = data.video_list(vals, {k: c for k, c in cmap.items() if k != 'gmv'}, {'222': 50}, {'222': 'Salep'})
assert v == [['2026-10-06', 'b', '222', 50, 'Salep']], v
assert data.video_list(vals, {k: c for k, c in cmap.items() if k != 'vid'}) is None
# label minggu: format bebas di dalam kurung (Blood Nov 2026)
for lab, rng in [('TAP NOV W1 (1-7)', (1, 7)), ('W2 (8 - 14 Nov)', (8, 14)), ('W3 (15 Nov - 21 Nov)', (15, 21)),
                 ('W4 (22/11 - 28/11)', (22, 28)), ('W5 (29/11/2026-30/11/2026)', (29, 30)), ('Week 1 (1-7)', (1, 7))]:
    ws = data.week_ranges([lab])
    assert len(ws) == 1 and (ws[0]['from'], ws[0]['to']) == rng, (lab, ws)
assert data.week_ranges(['TAP NOV W1']) == [] and data.week_ranges(['NEW1 (1-7)']) == []

print('ok')
