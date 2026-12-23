"""
/api/login
  GET    -> {clientId, email|null, name, idleIn, ended}  status sesi BACA SAJA (tidak memperpanjang sesi)
  POST   -> {credential: <ID token Google>} -> set cookie sesi kalau email diizinkan
            login kode (dashboard external saja): {invite: email} dari sesi tim -> {code, until};
            {email, code} -> set cookie sesi; {email} saja -> set cookie bila email terdaftar persis di ALLOWED_EMAILS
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
import _code  # noqa: E402


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        cookie = self.headers.get('Cookie')
        s = _auth.authorized(cookie) or {}  # akses dicabut -> tampil layar login
        self._send(200, {'clientId': os.environ.get('GOOGLE_CLIENT_ID', ''),
                         'email': s.get('e'), 'name': s.get('n', ''), 'picture': s.get('p', ''),
                         # detik sampai batas 1 jam menurut server (aktivitas terakhir terkonfirmasi + 1 jam); relatif,
                         # jadi tidak bergantung jam perangkat. Untuk koordinasi antar tab / mode tanpa storage.
                         'idleIn': s['a'] + _auth.IDLE - int(time.time()) if s else None, 'sid': s.get('i') if s else None,
                         'ended': None if s else _auth.ended(cookie), 'codeLogin': _auth.code_login_enabled(),
                         'canInvite': _auth.can_invite(s)})

    def do_PUT(self):
        cookie = self.headers.get('Cookie')
        s = _auth.authorized(cookie)  # idle/batas mutlak/allowlist dicek DULU; sesi yang sudah berakhir tidak dihidupkan lagi
        if not s:
            return self._send(401, {'error': 'Sesi berakhir, silakan masuk lagi.', 'ended': _auth.ended(cookie)})
        self._send(200, {'idleIn': _auth.IDLE, 'sid': s.get('i')}, cookie=_auth.renew_cookie(s))

    def _code_login(self, data):
        if not _auth.code_login_enabled():
            return self._send(404, {'error': 'Login kode tidak tersedia.'})
        inviting = 'invite' in data
        if inviting:
            team = _auth.authorized(self.headers.get('Cookie'))
            if not _auth.can_invite(team):
                return self._send(403, {'error': 'Hanya tim Warna Emas Indonesia yang bisa membuat kode.'})
        email = _code.clean_email(data.get('invite' if inviting else 'email'))
        if not email:
            return self._send(400, {'error': 'Alamat email tidak valid.'})
        if inviting:
            code, until = _code.create(email)
            print(f"kode dibuat: untuk={email} oleh={team['e']}")
            return self._send(200, {'email': email, 'code': code, 'until': until})
        if not data.get('code'):  # email saja: hanya email yang terdaftar persis di ALLOWED_EMAILS
            if not _auth.email_only_allowed(email):
                print(f'login email ditolak: email={email}')
                return self._send(403, {'error': 'Email ini belum terdaftar. Hubungi tim Warna Emas Indonesia.'})
        elif not _code.verify(email, data.get('code')):
            return self._send(403, {'error': 'Kode salah atau sudah kedaluwarsa.'})
        print(f'login kode: email={email}')
        name = email.partition('@')[0]
        cookie = _auth.make_cookie(email, name, via='code')
        s = _auth.session(cookie.split(';')[0])
        self._send(200, {'email': email, 'name': name, 'picture': '', 'sid': s.get('i')}, cookie=cookie)

    def do_POST(self):
        try:
            length = int(self.headers.get('Content-Length') or 0)
            data = json.loads(self.rfile.read(length) or b'{}')
        except ValueError:
            data = None
        if not isinstance(data, dict):
            return self._send(400, {'error': 'Permintaan tidak valid.'})
        if 'email' in data or 'invite' in data:
            return self._code_login(data)

        from google.auth.transport.requests import Request
        from google.oauth2 import id_token

        try:
            token = data.get('credential', '')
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
