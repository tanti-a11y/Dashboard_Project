"""
/api/login
  GET    -> {clientId, email|null, name, idleIn, ended}  status sesi BACA SAJA (tidak memperpanjang sesi)
  POST   -> {credential: <ID token Google>} -> set cookie sesi kalau email diizinkan
  PUT    -> perpanjang sesi karena ada interaksi pengguna (a = sekarang; batas mutlak x tetap). Sesi tidak sah -> 401
  DELETE -> hapus cookie (Keluar). ?sid=<id>: hanya bila cookie saat ini sesi itu (sesi login yang lebih baru dibiarkan)
"""

import json
import os
import sys
import time
from http.server import BaseHTTPRequestHandler

sys.path.insert(0, os.path.dirname(__file__))
import _auth  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        cookie = self.headers.get('Cookie')
        s = _auth.authorized(cookie) or {}  # akses dicabut -> tampil layar login
        self._send(200, {'clientId': os.environ.get('GOOGLE_CLIENT_ID', ''),
                         'email': s.get('e'), 'name': s.get('n', ''), 'picture': s.get('p', ''),
                         # detik sampai batas 1 jam menurut server (aktivitas terakhir terkonfirmasi + 1 jam); relatif,
                         # jadi tidak bergantung jam perangkat. Untuk koordinasi antar tab / mode tanpa storage.
                         'idleIn': s['a'] + _auth.IDLE - int(time.time()) if s else None, 'sid': s.get('i') if s else None,
                         'ended': None if s else _auth.ended(cookie)})

    def do_PUT(self):
        cookie = self.headers.get('Cookie')
        s = _auth.authorized(cookie)  # idle/batas mutlak/allowlist dicek DULU; sesi yang sudah berakhir tidak dihidupkan lagi
        if not s:
            return self._send(401, {'error': 'Sesi berakhir, silakan masuk lagi.', 'ended': _auth.ended(cookie)})
        self._send(200, {'idleIn': _auth.IDLE, 'sid': s.get('i')}, cookie=_auth.renew_cookie(s))

    def do_POST(self):
        from google.auth.transport.requests import Request
        from google.oauth2 import id_token

        try:
            length = int(self.headers.get('Content-Length') or 0)
            token = json.loads(self.rfile.read(length) or b'{}').get('credential', '')
            info = id_token.verify_oauth2_token(token, Request(), os.environ['GOOGLE_CLIENT_ID'])
        except Exception:  # noqa: BLE001 -- token rusak/kedaluwarsa = gagal login biasa
            return self._send(400, {'error': 'Login Google gagal diverifikasi. Coba masuk lagi.'})

        email = info.get('email', '')
        reason = _auth.deny_reason(email, info.get('hd'), info.get('email_verified'))
        if reason:
            # tercatat di log Vercel supaya penyebab penolakan bisa dicek tanpa menebak
            print(f"login ditolak: email={email} hd={info.get('hd')!r} verified={info.get('email_verified')!r}")
            return self._send(403, {'error': f'Akun {email} belum punya akses ke dashboard ini. {reason}'})
        name = info.get('given_name') or info.get('name') or ''
        cookie = _auth.make_cookie(email, name, info.get('hd'), info.get('picture', ''))
        s = _auth.session(cookie.split(';')[0])
        self._send(200, {'email': email, 'name': name, 'picture': s.get('p', ''), 'sid': s.get('i')}, cookie=cookie)

    def do_DELETE(self):
        from urllib.parse import parse_qs, urlsplit
        want = (parse_qs(urlsplit(self.path).query).get('sid') or [''])[0]
        cur = _auth.session_id(self.headers.get('Cookie'))
        if want and cur and cur != want:  # cookie sekarang sesi login lain (lebih baru): jangan dihapus
            return self._send(200, {'email': None, 'kept': True})
        self._send(200, {'email': None}, cookie=_auth.clear_cookie())

    def _send(self, code, body, cookie=None):
        raw = json.dumps(body).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        if cookie:
            self.send_header('Set-Cookie', cookie)
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)
