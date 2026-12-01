"""
POST /api/category {pid, name, old, category} -> ubah kategori satu produk Cussons di tab "KATEGORI PRODUK".

Satu-satunya endpoint yang menulis ke sheet. Pengaman: hanya email di EDITORS (login Google, bukan kode), hanya tab itu,
hanya kolom KATEGORI & Sumber kategori, kategori dari daftar tetap, dan nilai lama harus masih sama (cegah menimpa).
Token tulis terpisah dari token baca: env GOOGLE_WRITE_REFRESH_TOKEN (python get_oauth_token.py credentials.json --write).
Modul ini juga dipakai data.py (can_edit, CATEGORIES).
"""

import datetime
import json
import os
import re
import sys
import traceback
import urllib.parse
import uuid
from http.server import BaseHTTPRequestHandler

sys.path.insert(0, os.path.dirname(__file__))
import _auth  # noqa: E402

EDITORS = {'tanti@warnaemasindonesia.com'}
SHEET = '1ZBOvn5fReBECSzgXrAS6SNuq7tWDaem9Cf_QhQN4b_8'  # [INT] PZ Cussons
TAB = "'KATEGORI PRODUK'"
CATEGORIES = ['BUNDLE HAIR CARE', 'COLOGNE', 'CUDDLE CALM', 'DEEP MOISTURE', 'DETERGENT', 'HAIR LOTION', 'LIQUID CLEANSER',
              'MILD & GENTLE', 'NEWBORN', 'NOURISH & CARE', 'ORIGINAL SOURCE', 'SERUM', 'SOFT & SMOOTH', 'SOFTENER',
              'TELON PLUS', 'WIPES', 'Non Fokus']
MAX_BODY = 4000


def can_edit(s):
    """s = hasil _auth.authorized(); sesi login kode dan dashboard external tidak pernah boleh."""
    return bool(s and not s.get('v') and not os.environ.get('EXTERNAL_BRAND', '').strip()
                and (s.get('e') or '').lower() in EDITORS)


def enabled():
    return bool(os.environ.get('GOOGLE_WRITE_REFRESH_TOKEN', '').strip())


def _session():
    from google.auth.transport.requests import AuthorizedSession
    from google.oauth2.credentials import Credentials
    return AuthorizedSession(Credentials(
        None, refresh_token=os.environ['GOOGLE_WRITE_REFRESH_TOKEN'].strip(), token_uri='https://oauth2.googleapis.com/token',
        client_id=os.environ['GOOGLE_OAUTH_CLIENT_ID'], client_secret=os.environ['GOOGLE_OAUTH_CLIENT_SECRET'],
        scopes=['https://www.googleapis.com/auth/spreadsheets']))


def call(method, path, body=None):
    r = _session().request(method, f'https://sheets.googleapis.com/v4/spreadsheets/{SHEET}/values/{path}', json=body, timeout=30)
    if not r.ok:
        print(f'[api/category] sheets {r.status_code} {r.text[:300]}', file=sys.stderr)
    r.raise_for_status()
    return r.json()


def rng(a1):
    return urllib.parse.quote(f'{TAB}!{a1}', safe='')


def save(pid, name, old, new, email, api=call):
    """-> (kode HTTP, balasan)"""
    rows = api('GET', rng('A1:C')).get('values', [])
    if [str(x).strip() for x in (rows[0] if rows else [])] != ['Product ID', 'Nama Produk', 'KATEGORI']:
        return 409, {'error': 'Header tab KATEGORI PRODUK berubah, jadi tidak ada yang disimpan.'}
    hit = [i + 1 for i, r in enumerate(rows) if i and r and str(r[0]).strip() == pid]
    note = f'Dashboard: {email}, {datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=7))):%Y-%m-%d %H:%M} WIB'
    if len(hit) > 1:
        return 409, {'error': f'Product ID ini dobel di tab KATEGORI PRODUK (baris {", ".join(map(str, hit))}).'}
    if not hit:
        if old:
            return 409, {'error': 'Produk tidak ada lagi di tab KATEGORI PRODUK. Klik Perbarui data dulu.'}
        api('POST', rng('A1:D') + ':append?valueInputOption=RAW&insertDataOption=INSERT_ROWS', {'values': [[pid, name, new, note]]})
    else:
        row = rows[hit[0] - 1]
        cur = str(row[2]).strip() if len(row) > 2 else ''
        if cur != old:
            return 409, {'error': f'Kategori di sheet sudah berubah menjadi "{cur or "kosong"}". Klik Perbarui data dulu.'}
        api('PUT', rng(f'C{hit[0]}:D{hit[0]}') + '?valueInputOption=RAW', {'values': [[new, note]]})
    # baca ulang: pastikan nilai benar-benar ada di baris produk itu (baris bisa bergeser kalau sheet sedang disortir)
    back = [r for r in api('GET', rng('A1:C')).get('values', []) if r and str(r[0]).strip() == pid]
    if len(back) != 1 or (str(back[0][2]).strip() if len(back[0]) > 2 else '') != new:
        return 502, {'error': 'Hasil simpan tidak cocok saat dibaca ulang. Cek tab KATEGORI PRODUK.'}
    print(f'kategori diubah: pid={pid} {old!r} -> {new!r} oleh={email}')
    return 200, {'pid': pid, 'category': new}


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if os.environ.get('EXTERNAL_BRAND', '').strip():
            return self._send(404, {'error': 'Tidak tersedia.'})
        s = _auth.authorized(self.headers.get('Cookie'))
        if not s:
            return self._send(401, {'error': 'Sesi berakhir atau akses sudah dicabut, silakan masuk lagi.'})
        if not can_edit(s):
            return self._send(403, {'error': 'Akun ini tidak boleh mengubah kategori.'})
        # CSRF: permintaan lintas situs tidak bisa mengirim JSON tanpa preflight, dan Origin harus host ini sendiri
        origin = self.headers.get('Origin') or ''
        if (self.headers.get('Content-Type') or '').split(';')[0].strip().lower() != 'application/json' \
                or urllib.parse.urlsplit(origin).netloc != (self.headers.get('Host') or '-'):
            return self._send(403, {'error': 'Permintaan ditolak.'})
        if not enabled():
            return self._send(503, {'error': 'Edit kategori belum aktif: GOOGLE_WRITE_REFRESH_TOKEN belum diisi di Vercel.'})
        try:
            length = int(self.headers.get('Content-Length') or 0)
            if not 0 < length <= MAX_BODY:
                raise ValueError
            d = json.loads(self.rfile.read(length))
            pid, name, old, new = (d[k] for k in ('pid', 'name', 'old', 'category'))
            if not all(isinstance(v, str) for v in (pid, name, old, new)) or not re.fullmatch(r'[0-9]{10,25}', pid) \
                    or len(old) > 60 or (new and new not in CATEGORIES):
                raise ValueError
        except Exception:  # noqa: BLE001
            return self._send(400, {'error': 'Permintaan tidak valid.'})
        try:
            code, body = save(pid, re.sub(r'\s+', ' ', name).strip()[:300], old, new, s['e'].lower())
        except Exception:  # noqa: BLE001 -- detail hanya di log server
            ref = uuid.uuid4().hex[:8]
            print(f'[api/category] error ref={ref}', file=sys.stderr)
            traceback.print_exc(file=sys.stderr)
            code, body = 502, {'error': f'Kategori gagal disimpan ke sheet (kode {ref}).'}
        self._send(code, body)

    def _send(self, code, body):
        raw = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)
