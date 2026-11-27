"""python test_code.py -- login kode dashboard external."""

import io
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'api'))
import _auth  # noqa: E402
import _code  # noqa: E402
import login  # noqa: E402

os.environ.update(SESSION_SECRET='tes', ALLOWED_DOMAINS='tim.com', ALLOWED_EMAILS='klien@brand.com', EXTERNAL_BRAND='npure')


def post(body, cookie=''):
    sent = []
    h = login.handler.__new__(login.handler)
    raw = body if isinstance(body, bytes) else json.dumps(body).encode()
    h.headers, h.rfile = {'Content-Length': str(len(raw)), 'Cookie': cookie}, io.BytesIO(raw)
    h._send = lambda code, data, cookie=None: sent.append((code, data, cookie))
    h.do_POST()
    return sent[0]


def sess(email, **kw):
    return _auth.make_cookie(email, **kw).split(';')[0]


team, client = sess('a@tim.com'), sess('klien@brand.com')
# hanya tim yang bisa membuat kode
for who in ('', client, sess('x@luar.com'), team[:-1] + ('0' if team[-1] != '0' else '1'), sess('b@luar.com', via='code'),
            sess('c@tim.com', via='code')):
    code, data, _ = post({'invite': 'orang@luar.com'}, who)
    assert code == 403 and 'code' not in data, (who, code, data)
code, data, cookie = post({'invite': ' Orang@Luar.com '}, team)
assert code == 200 and data['email'] == 'orang@luar.com' and cookie is None and data['until'].endswith('WIB'), (code, data)
secret = data['code']

assert post({'email': 'lain@luar.com', 'code': secret})[0] == 403  # kode terikat ke email
assert post({'email': 'orang@luar.com', 'code': 'AAAA-AAAA'})[0] == 403
for bad in ('', 'x', 'a@b', 'a@b.com\nBcc: c@d.com', 'a@b.com,c@d.com', 5, None):
    assert post({'email': bad, 'code': secret})[0] == 400 and post({'invite': bad}, team)[0] == 400, bad
for bad in (None, 5, '', 'é' * 8, ['x']):
    assert post({'email': 'orang@luar.com', 'code': bad})[0] == 403, bad
assert post({'email': 'orang@luar.com'})[0] == 403
assert post(b'bukan json')[0] == 400 and post(b'[1]')[0] == 400

code, data, cookie = post({'email': 'orang@luar.com', 'code': f' {secret.lower()} '})
assert code == 200 and data['email'] == 'orang@luar.com', (code, data)
guest = cookie.split(';')[0]
assert _auth.authorized(guest)['e'] == 'orang@luar.com' and not _auth.can_invite(_auth.authorized(guest))
assert _auth.authorized(_auth.renew_cookie(_auth.session(guest)).split(';')[0])

# masa berlaku: jendela sekarang + berikutnya
t = _code.WINDOW * 1_000_000
c = _code.create('a@b.com', t)[0]
assert _code.verify('a@b.com', c, t + 2 * _code.WINDOW - 1) and not _code.verify('a@b.com', c, t + 2 * _code.WINDOW)

# dashboard internal / tanpa domain tim: endpoint tidak ada dan sesi kode langsung ditolak
for off in ('ALLOWED_DOMAINS', 'EXTERNAL_BRAND'):
    keep = os.environ.pop(off)
    assert post({'email': 'orang@luar.com', 'code': secret})[0] == 404, off
    assert post({'invite': 'orang@luar.com'}, team)[0] == 404 and _auth.authorized(guest) is None, off
    os.environ[off] = keep
# sesi Google biasa tetap tunduk pada daftar akses
assert _auth.authorized(sess('orang@luar.com')) is None
print('OK')
