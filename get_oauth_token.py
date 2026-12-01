"""Buat GOOGLE_OAUTH_REFRESH_TOKEN sekali saja (tanpa library tambahan):

    python get_oauth_token.py path/ke/credentials.json

credentials.json = OAuth client tipe Desktop ("installed") dari Google Cloud Console.
Browser terbuka -> login akun Google yang bisa membuka semua sheet dashboard -> Allow.
Hasilnya: tiga nilai untuk Environment Variables Vercel. Jangan simpan hasilnya di repo.
"""
import base64
import hashlib
import http.server
import json
import secrets
import sys
import urllib.parse
import urllib.request
import webbrowser

# --write: token TULIS untuk edit kategori (api/category.py), disimpan di env terpisah dari token baca
WRITE = '--write' in sys.argv[2:]
SCOPE = 'https://www.googleapis.com/auth/spreadsheets' + ('' if WRITE else '.readonly')
# --meta: token waktu edit sheet (label dashboard); hanya metadata Drive, tidak bisa membaca isi file
META = '--meta' in sys.argv[2:]
if META:
    SCOPE = 'https://www.googleapis.com/auth/drive.metadata.readonly'

cfg = json.load(open(sys.argv[1], encoding='utf-8'))
cfg = cfg.get('installed') or cfg.get('web')
verifier = secrets.token_urlsafe(64)
challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
state = secrets.token_urlsafe(16)
result = {}


class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        if q.get('state', [''])[0] == state:
            result.update({k: v[0] for k, v in q.items()})
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.end_headers()
        self.wfile.write('Selesai, tab ini boleh ditutup dan kembali ke terminal.'.encode())

    def log_message(self, *a):
        pass


srv = http.server.HTTPServer(('127.0.0.1', 0), H)
redirect = f'http://127.0.0.1:{srv.server_port}'
url = cfg['auth_uri'] + '?' + urllib.parse.urlencode({
    'client_id': cfg['client_id'], 'redirect_uri': redirect, 'response_type': 'code', 'scope': SCOPE,
    'access_type': 'offline', 'prompt': 'consent', 'state': state,
    'code_challenge': challenge, 'code_challenge_method': 'S256'})
print('Membuka browser. Kalau tidak terbuka, salin link ini ke browser:\n' + url + '\n', flush=True)
webbrowser.open(url)
while 'code' not in result and 'error' not in result:
    srv.handle_request()
if 'error' in result:
    sys.exit('Gagal: ' + result['error'])

body = urllib.parse.urlencode({
    'code': result['code'], 'client_id': cfg['client_id'], 'client_secret': cfg['client_secret'],
    'redirect_uri': redirect, 'grant_type': 'authorization_code', 'code_verifier': verifier}).encode()
tok = json.load(urllib.request.urlopen(cfg['token_uri'], body))
if 'refresh_token' not in tok:
    sys.exit('Google tidak mengirim refresh token: ' + json.dumps(tok))
print('Isi Environment Variables di Vercel:\n')
if META:
    print('GOOGLE_META_REFRESH_TOKEN =', tok['refresh_token'])
    sys.exit()
if WRITE:
    print('GOOGLE_WRITE_REFRESH_TOKEN =', tok['refresh_token'])
    sys.exit()
print('GOOGLE_OAUTH_CLIENT_ID     =', cfg['client_id'])
print('GOOGLE_OAUTH_CLIENT_SECRET =', cfg['client_secret'])
print('GOOGLE_OAUTH_REFRESH_TOKEN =', tok['refresh_token'])
