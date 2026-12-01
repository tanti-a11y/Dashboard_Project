"""python test_demografi.py -- pengenalan provinsi & agregat halaman Demografi (data karangan, tanpa akses sheet)."""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'api'))
import _demografi as d  # noqa: E402

form = lambda prov, jalan='Jalan Contoh 1': (  # noqa: E731
    f'Username : x\nNama Lengkap : Y\nNama Jalan : {jalan}\nKab/Kota : Z\nProvinsi : {prov}\nKode Pos : 1')

CASES = {
    'Jawa Barat': ['Jawa Barat', 'jawa barat', 'JAWA BARAT ', 'Jawabarat', 'provinsi jawa barat', 'Jabar', 'Jawa Barat, 40225'],
    'Banten': ['Banten', 'Banaten'],
    'DI Yogyakarta': ['Di yogyakarta', 'Yogyakarta', 'DIY', 'Daerah Istimewa Yogyakarta', 'Jogjakarta'],
    'DKI Jakarta': ['DKI Jakarta', 'Jakarta Barat', 'dki'],
    'Nusa Tenggara Timur': ['NUSA TENGGARA TIMUR', 'NTT'],
    'Sumatera Utara': ['Sumatera utara', 'Sumatra Utara', 'Sumut'],
    'Sumatera Selatan': ['Sumatera Selatan '],
    'Kepulauan Riau': ['Kepulauan Riau', 'Kepri'],
    'Riau': ['Riau'],
    'Papua Barat Daya': ['Papua Barat Daya'],
    'Papua Barat': ['Papua Barat'],
    'Jawa Tengah': ['jawa tengah', 'Jawa tengah ', 'Jateng'],
    'Jawa Timur': ['jawatimur', 'Jawa Timur'],
    'Kalimantan Selatan': ['Kalimantan Selatan'],
}
for want, inputs in CASES.items():
    for text in inputs:
        got = d.province_of(form(text))
        assert got == want, f'{text!r} -> {got}, seharusnya {want}'
for text in ['', '-', 'Indonesia', 'Kalimantan', 'Sulawesi', 'Jawa', 'Bandung']:
    assert d.province_of(form(text)) is None, f'{text!r} -> {d.province_of(form(text))}'
# cadangan: provinsi kosong tetapi tertulis di alamat; nama jalan tidak dianggap provinsi
assert d.province_of(form('', 'Desa A, Kab. Kendal, Jawa Tengah 51383')) == 'Jawa Tengah'
assert d.province_of('Jl. Sumatera Utara no 3, Bandung') is None
assert d.province_of('Jl. Sumatera no 3, Kota Bandung, JAWA BARAT, ID') == 'Jawa Barat'
assert d.province_of('') is None

# peta Cussons: roster Creator Performance + tab ALAMAT CREATOR
_m = [{'creators': [['Ani', 0, 0, [1, 2, 3] + [0] * 12, 0, [1, 0, 0, 0, 0], 0, 0], ['budi', 0, 0, 0, 0, 0, 0, 0]]},
      {'creators': [['ani', 0, 0, 0, [10, 20, 30] + [0] * 12, 0, [0, 2, 0, 0, 0], 0]]}]
_b = lambda rows: lambda r: [rows]  # noqa: E731
_q = lambda t: t  # noqa: E731
_r = d.build_roster(_m, [d.ADDR_TAB], _b([['Username', 'Provinsi'], ['@ANI', 'Jawabarat'], ['lain', 'Bali']]), _q)
assert _r['totals'] == {'creators': 2, 'sv': 1, 'ls': 1, 'video': 1, 'live': 2, 'gmvSv': 22, 'gmvLs': 11, 'gmvSl': 33}, _r
assert [p['name'] for p in _r['provinces']] == ['Jawa Barat'] and _r['unknown']['creators'] == 1 == _r['unknown']['emptyAddress']
assert 'ani' not in json.dumps(_r).lower().replace('mania', '') and d.build_roster(_m, [], None, _q) is None
assert 'error' in d.build_roster(_m, [d.ADDR_TAB], _b([['X']]), _q)

# setiap nama baku ada di peta, dan sebaliknya
peta = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'peta-indonesia.json'), encoding='utf-8'))
assert {p['n'] for p in peta['provinces']} == set(d.PROVINCES), {p['n'] for p in peta['provinces']} ^ set(d.PROVINCES)

# agregat dari sheet tiruan (header di baris 3)
SHEETS = {
    'SV': [['x'], [], ['No', 'CreatorUsername', 'Alamat', 'SOW', 'GMV', 'Status Produk'],
           ['1', 'Ani', form('Jawa Barat'), 4, 1000, 'Delivered'], ['2', 'budi', form('Bali'), 2, 0, ' delivered '],
           ['3', 'ANI', form('Bali'), 9, 9999, 'Delivered'], ['4', 'cici', '', 1, 5, 'Delivered'], [],
           ['5', 'eka', form('Bali'), 7, 700, 'On Process'], ['6', 'fani', form('Bali'), 7, 700, '']],
    'LS': [['No', 'CreatorUsername', 'Alamat', 'Live Streaming', 'GMV LS', 'Status Produk'],
           ['1', 'dodi', form('Bali'), 8, 800, 'On Process'], ['2', 'ani', form(''), 3, 500, 'Delivered'],
           ['3', 'dodi', form('Aceh'), 1, '2,000', 'Delivered']],
}


def batch(ranges):
    out = []
    for r in ranges:
        tab, a1 = r.rsplit('!', 1)
        rows = SHEETS[tab.strip("'")]
        start, end = a1.split(':')
        if start == 'A1':
            out.append(rows)
            continue
        col, first = ord(start[0]) - 65, int(start[1:])
        out.append([[row[col]] if col < len(row) else [] for row in rows[first - 1:]])
    return out


cfg = {'sv': {'tab': 'SV', 'content': 'SOW', 'gmv': 'GMV'}, 'ls': {'tab': 'LS', 'content': 'Live Streaming', 'gmv': 'GMV LS'}}
num = lambda v: float(str(v).replace(',', '') or 0)  # noqa: E731
res = d.build(['SV', 'LS'], batch, cfg, num, lambda i: chr(65 + i), lambda t: f"'{t}'")
by = {p['name']: p for p in res['provinces']}
assert by['Jawa Barat'] == {'name': 'Jawa Barat', 'creators': 2, 'sv': 2, 'ls': 1, 'video': 13, 'live': 3,
                            'gmvSv': 10999, 'gmvLs': 500}, by['Jawa Barat']
assert by['Bali']['creators'] == 1 and by['Aceh']['gmvLs'] == 2000
assert res['duplicates'] == 1 and res['totals']['creators'] == 5 and res['unknown']['creators'] == 1 and res['unknown']['emptyAddress'] == 1
assert res['unknown']['rows'] == {'sv': [7]}, res['unknown']
# bukan Delivered: tidak dihitung; baris Delivered berikutnya milik username yang sama tetap masuk (dodi -> Aceh)
assert res['skipped'] == {'sv': 2, 'ls': 1}, res['skipped']
assert by['Bali']['video'] == 2 and by['Aceh']['live'] == 1 and res['totals']['video'] == 16, res['totals']
assert any('dobel' in w and 'baris 6' in w for w in res['warnings']), res['warnings']
payload = json.dumps(res).lower()
for private in ('ani"', 'budi', 'cici', 'dodi', 'eka"', 'fani', 'jalan contoh', 'nama lengkap', 'username :'):
    assert private not in payload, f'data pribadi ikut ke payload: {private}'
print('OK')
