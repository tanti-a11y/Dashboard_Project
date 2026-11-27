"""
/api/presence — siapa yang sedang membuka dashboard & riwayat akses per email (user 16 Nov 2026).
  POST {brand, page, nav}  -> catat "terakhir terlihat" pengguna ini; nav=true (pindah brand/halaman) juga masuk riwayat.
                              Balasan sama dengan GET.
  GET                      -> {active: [...aktif 5 menit terakhir], users: [...semua yang pernah tercatat]}
  GET ?email=x             -> {history: [{b, p, t}...]} 100 akses terakhir email itu
Hanya untuk sesi yang sudah login (allowlist dicek ulang). Email diambil dari cookie sesi, bukan dari klien.

Penyimpanan: Upstash Redis lewat REST (Vercel Marketplace). Env: KV_REST_API_URL + KV_REST_API_TOKEN
atau UPSTASH_REDIS_REST_URL + UPSTASH_REDIS_REST_TOKEN. Tanpa env -> 503 {noStore: true} (fitur nonaktif).
"""

import json
import os
import sys
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler

sys.path.insert(0, os.path.dirname(__file__))
import _auth  # noqa: E402

ACTIVE_SEC = 300   # dianggap sedang aktif kalau terlihat dalam 5 menit terakhir
HIST_MAX = 100     # riwayat per email
BRANDS = {'cussons', 'npure', 'blood', 'hansaplast', 'ouji', 'picker'}
PAGES = {'ringkasan', 'creator', 'produk', 'konten', 'plan', 'demografi', 'report', 'rincian', ''}


def store():
    url = os.environ.get('KV_REST_API_URL') or os.environ.get('UPSTASH_REDIS_REST_URL')
    tok = os.environ.get('KV_REST_API_TOKEN') or os.environ.get('UPSTASH_REDIS_REST_TOKEN')
    return (url.rstrip('/'), tok) if url and tok else None


def redis(cmds):
    """pipeline perintah Redis -> daftar hasil"""
    url, tok = store()
    req = urllib.request.Request(url + '/pipeline', data=json.dumps(cmds).encode(), method='POST',
                                 headers={'Authorization': f'Bearer {tok}', 'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=10) as r:
        return [x.get('result') for x in json.load(r)]


def users_payload(now):
    raw = redis([['HGETALL', 'presence']])[0] or []
    users = []
    for k in range(0, len(raw) - 1, 2):
        try:
            u = json.loads(raw[k + 1])
        except (TypeError, ValueError):
            continue
        u['e'] = raw[k]
        users.append(u)
    users.sort(key=lambda u: -u.get('t', 0))
    return {'now': now, 'active': [u for u in users if now - u.get('t', 0) <= ACTIVE_SEC], 'users': users}


class handler(BaseHTTPRequestHandler):
    def _who(self):
        if os.environ.get('EXTERNAL_BRAND', '').strip():  # daftar pengguna tidak ada di dashboard external
            return None
        cookie = self.headers.get('Cookie')
        s = _auth.authorized(cookie)
        return s or None

    def do_GET(self):
        s = self._who()
        if not s:
            return self._send(401, {'error': 'Sesi berakhir, silakan masuk lagi.'})
        if not store():
            return self._send(503, {'noStore': True})
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        email = (q.get('email') or [''])[0].strip().lower()
        try:
            if email:
                rows = redis([['LRANGE', f'log:{email}', 0, HIST_MAX - 1]])[0] or []
                return self._send(200, {'email': email, 'history': [json.loads(x) for x in rows]})
            return self._send(200, users_payload(int(time.time())))
        except Exception as e:  # noqa: BLE001
            print(f'[api/presence] GET {e!r}', file=sys.stderr)
            return self._send(502, {'error': 'Data akses tidak bisa dibaca.'})

    def do_POST(self):
        s = self._who()
        if not s:
            return self._send(401, {'error': 'Sesi berakhir, silakan masuk lagi.'})
        if not store():
            return self._send(503, {'noStore': True})
        try:
            n = int(self.headers.get('Content-Length') or 0)
            body = json.loads(self.rfile.read(min(n, 2000)) or b'{}') if n else {}
        except (ValueError, TypeError):
            body = {}
        brand = body.get('brand') if body.get('brand') in BRANDS else 'picker'
        page = body.get('page') if body.get('page') in PAGES else ''
        email, now = str(s.get('e', '')).lower(), int(time.time())
        rec = {'n': str(s.get('n', ''))[:60], 'b': brand, 'p': page, 't': now}
        cmds = [['HSET', 'presence', email, json.dumps(rec)]]
        if body.get('nav'):
            cmds += [['LPUSH', f'log:{email}', json.dumps({'b': brand, 'p': page, 't': now})], ['LTRIM', f'log:{email}', 0, HIST_MAX - 1]]
        try:
            redis(cmds)
            return self._send(200, {**users_payload(now), 'me': email})
        except Exception as e:  # noqa: BLE001
            print(f'[api/presence] POST {e!r}', file=sys.stderr)
            return self._send(502, {'error': 'Data akses tidak bisa disimpan.'})

    def _send(self, code, body):
        raw = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)
