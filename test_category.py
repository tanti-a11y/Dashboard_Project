"""python test_category.py -- endpoint edit kategori (sheet palsu, tanpa jaringan)."""
import io
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'api'))
import _auth  # noqa: E402
import category  # noqa: E402

os.environ.update(SESSION_SECRET='tes', ALLOWED_DOMAINS='warnaemasindonesia.com', ALLOWED_EMAILS='', GOOGLE_WRITE_REFRESH_TOKEN='x')
os.environ.pop('EXTERNAL_BRAND', None)
P = '1729577784628185731'
HEAD = ['Product ID', 'Nama Produk', 'KATEGORI']
sheet, writes = [], []


def reset(*rows):
    sheet[:] = [list(HEAD)] + [list(r) for r in rows]
    writes.clear()


def fake(method, path, body=None):
    if method == 'GET':
        return {'values': [r[:3] for r in sheet]}
    writes.append((method, path, body))
    v = body['values'][0]
    if method == 'POST':
        sheet.append(v)
    else:
        i = int(path.split('%21C')[1].split('%3A')[0]) - 1
        sheet[i] = sheet[i][:2] + v
    return {}


category.save.__defaults__ = (fake,)


def post(data, cookie, origin='https://h.app', ctype='application/json'):
    out = []
    h = category.handler.__new__(category.handler)
    raw = json.dumps(data).encode()
    h.headers = {'Content-Length': str(len(raw)), 'Cookie': cookie, 'Origin': origin, 'Host': 'h.app', 'Content-Type': ctype}
    h.rfile = io.BytesIO(raw)
    h._send = lambda code, body: out.append((code, body))
    h.do_POST()
    return out[0][0]


def sess(e, **k):
    return _auth.make_cookie(e, **k).split(';')[0]


me = sess('Tanti@warnaemasindonesia.com')
ok = {'pid': P, 'name': 'Shampoo', 'old': '', 'category': 'SERUM'}
reset([P, 'Shampoo'], ['1729577784904288899', 'Cologne', 'COLOGNE'])
# hanya satu email; kode login, email mirip, cookie rusak, dan tanpa cookie ditolak
for c, want in (('', 401), (sess('lain@warnaemasindonesia.com'), 403), (sess('tanti@warnaemasindonesia.com.evil.com', hd='warnaemasindonesia.com'), 403),
                (me[:-1] + ('0' if me[-1] != '0' else '1'), 401)):
    assert post(ok, c) == want, (c, want)
assert not category.can_edit({'e': 'tanti@warnaemasindonesia.com', 'v': 'code'})
# CSRF
assert post(ok, me, origin='https://jahat.app') == 403 and post(ok, me, origin='') == 403 and post(ok, me, ctype='text/plain') == 403
# isi tidak valid
for bad in ({**ok, 'category': '=IMPORTDATA(1)'}, {**ok, 'category': 'ASAL'}, {**ok, 'pid': 'A1'}, {**ok, 'pid': 5}, {**ok, 'old': None}, {}, []):
    assert post(bad, me) == 400, bad
assert not writes
# simpan, konflik nilai lama, kosongkan
assert post(ok, me) == 200 and sheet[1][2] == 'SERUM' and 'tanti@' in sheet[1][3] and sheet[2][2] == 'COLOGNE'
assert post(ok, me) == 409
assert post({**ok, 'old': 'SERUM', 'category': ''}, me) == 200 and sheet[1][2] == ''
assert all('RAW' in p for _, p, _ in writes)
# produk baru ditambah; produk hilang, dobel, header berubah ditolak
reset()
assert post(ok, me) == 200 and sheet[1][:3] == [P, 'Shampoo', 'SERUM']
reset(); assert post({**ok, 'old': 'SERUM'}, me) == 409 and not writes
reset([P, 'a', ''], [P, 'b', '']); assert post(ok, me) == 409 and not writes
reset([P, 'a', '']); sheet[0][2] = 'LAIN'; assert post(ok, me) == 409 and not writes
# nonaktif tanpa token, dan tidak ada di dashboard external
os.environ['GOOGLE_WRITE_REFRESH_TOKEN'] = ''
assert post(ok, me) == 503
os.environ['EXTERNAL_BRAND'] = 'npure'
assert post(ok, me) == 404 and not category.can_edit({'e': 'tanti@warnaemasindonesia.com'})
print('OK')
