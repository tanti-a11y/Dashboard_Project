"""Cookie sesi bertanda tangan HMAC (dipakai bersama login.py & data.py, bukan route)."""

import base64
import hashlib
import hmac
import json
import os
import secrets
import time

COOKIE = 'cussons_sess'
MAX_AGE = 24 * 3600  # batas mutlak sesi 1 hari sejak login (tidak bergeser walau aktif)
IDLE = 3600          # keluar otomatis setelah 1 jam tanpa interaksi (keputusan owner 15 Okt 2026)
IDLE_TOL = 120       # toleransi server 2 menit (owner): klien mengonfirmasi aktivitas paling sering tiap 60 detik
SKEW = 60            # jam server/klien boleh beda sedikit: 'a' maksimal 60 detik di masa depan


def _sign(body):
    return hmac.new(os.environ['SESSION_SECRET'].encode(), body.encode(), hashlib.sha256).hexdigest()


GOOGLE_PIC = 'https://lh3.googleusercontent.com/'  # foto profil hanya dari server foto Google


def _cookie(payload):
    body = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode()
    max_age = max(0, payload['x'] - int(time.time()))  # cookie browser tidak hidup melewati batas mutlak x
    return f'{COOKIE}={body}.{_sign(body)}; Max-Age={max_age}; Path=/; HttpOnly; Secure; SameSite=Lax'


def make_cookie(email, name='', hd='', pic='', via=''):
    # hd (hosted domain Google) ikut disimpan supaya allowlist bisa dicek ulang tiap request
    pic = pic if (pic or '').startswith(GOOGLE_PIC) and len(pic) <= 400 else ''
    now = int(time.time())
    # a = aktivitas terakhir yang terkonfirmasi (login = aktivitas), x = batas mutlak,
    # i = ID sesi acak per login: DELETE dari tab/respons lama hanya menghapus sesi yang memang dimaksud
    # v = 'code' untuk login kode (email di luar daftar akses)
    return _cookie({'e': email, 'n': name[:60], 'h': hd or '', 'p': pic, 'a': now, 'x': now + MAX_AGE, 'i': secrets.token_hex(8),
                    **({'v': via} if via else {})})


def code_login_enabled():
    """Login kode hanya di dashboard external dan hanya bila ada domain tim yang boleh membuat kode."""
    return all(os.environ.get(k, '').strip() for k in ('EXTERNAL_BRAND', 'ALLOWED_DOMAINS'))


def can_invite(s):
    """Boleh membuat kode: hanya tim (login Google dengan domain di ALLOWED_DOMAINS).
    Email perorangan di ALLOWED_EMAILS dan sesi login kode tidak boleh."""
    if not s or s.get('v') or not code_login_enabled():
        return False
    domains = {d.strip().lower() for d in os.environ['ALLOWED_DOMAINS'].split(',') if d.strip()}
    return (s.get('e') or '').lower().rpartition('@')[2] in domains or (s.get('h') or '').lower() in domains


def renew_cookie(s):
    """Cookie sesi yang SAMA dengan a = sekarang; x (batas mutlak) tidak bergeser. s = hasil session()/authorized()."""
    return _cookie({**s, 'a': int(time.time())})


def clear_cookie():
    return f'{COOKIE}=; Max-Age=0; Path=/; HttpOnly; Secure; SameSite=Lax'


def _payload(cookie_header):
    """Isi cookie sesi bila tanda tangannya sah (belum dicek kedaluwarsa), selain itu None."""
    # Parse manual: SimpleCookie berhenti di cookie ber-JSON (g_state dari Google) dan
    # cookie sesi sesudahnya jadi tidak terbaca.
    value = None
    for part in (cookie_header or '').split(';'):
        name, _, v = part.strip().partition('=')
        if name == COOKIE:
            value = v
    if not value or '.' not in value:
        return None
    body, sig = value.rsplit('.', 1)
    # compare_digest melempar TypeError untuk str non-ASCII -> anggap cookie tidak sah
    if not sig.isascii() or not hmac.compare_digest(sig, _sign(body)):
        return None
    try:
        data = json.loads(base64.urlsafe_b64decode(body.encode()))
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _ended(data, now):
    """None = masih berlaku; 'expired' = lewat batas mutlak; 'idle' = > 1 jam (+toleransi) tanpa aktivitas; 'invalid'."""
    x = data.get('x')
    if not _is_int(x) or now >= x:
        return 'expired'
    a = data.get('a', x - MAX_AGE)  # cookie lama tanpa 'a': waktu login (migrasi sekali, bukan aktivitas nyata)
    if not _is_int(a) or a > now + SKEW or a < x - MAX_AGE:
        return 'invalid'
    return 'idle' if now - a > IDLE + IDLE_TOL else None


def session(cookie_header):
    """Isi cookie yang sah, belum lewat batas mutlak, dan belum idle; selain itu None. 'a' selalu ada di hasil."""
    data = _payload(cookie_header)
    if data is None or _ended(data, int(time.time())):
        return None
    return {**data, 'a': data.get('a', data['x'] - MAX_AGE)}


def session_id(cookie_header):
    """ID sesi ('i') dari cookie bertanda tangan sah, walau sudah kedaluwarsa; None bila tidak ada."""
    data = _payload(cookie_header)
    return data.get('i') if data else None


def ended(cookie_header):
    """Alasan sesi bertanda tangan sah sudah berakhir ('idle' / 'expired'), selain itu None (tanpa cookie, palsu, masih berlaku)."""
    data = _payload(cookie_header)
    r = _ended(data, int(time.time())) if data is not None else None
    return r if r in ('idle', 'expired') else None


def session_email(cookie_header):
    s = session(cookie_header)
    return s['e'] if s else None


def authorized(cookie_header):
    """Sesi yang sah DAN emailnya masih ada di allowlist saat ini (akses dicabut = langsung ditolak)."""
    s = session(cookie_header)
    if not s:
        return None
    if s.get('v') == 'code':  # sesi login kode: dicabut dengan mematikan login kode (atau habis sendiri dalam 24 jam)
        return s if code_login_enabled() else None
    return s if is_allowed(s.get('e'), s.get('h')) else None


def deny_reason(email, hosted_domain, verified):
    """Alasan penolakan yang bisa dibaca user (None = diizinkan)."""
    if not verified:
        return 'Email akun Google ini belum terverifikasi.'
    if is_allowed(email, hosted_domain):
        return None
    if hosted_domain:
        return f'Akun ini dari domain Google Workspace "{hosted_domain}", yang tidak termasuk daftar akses.'
    return 'Akun ini tidak termasuk daftar akses.'


def email_only_allowed(email):
    """Login email saja (tanpa Google/kode; keputusan user 23 Des 2026): hanya email yang TERTULIS PERSIS di
    ALLOWED_EMAILS. Entri domain (@pzcussons.com) dan ALLOWED_DOMAINS tidak ikut, supaya email tebakan di domain
    itu tidak bisa masuk. Risiko yang diterima: siapa pun yang tahu email terdaftar bisa melihat dashboard."""
    email = (email or '').lower()
    emails = {e.strip().lower() for e in os.environ.get('ALLOWED_EMAILS', '').split(',') if e.strip()}
    return bool(email) and not email.startswith('@') and email in emails


def is_allowed(email, hosted_domain):
    # Domain diizinkan lewat akun Workspace (hd) ATAU akun Google pribadi yang memakai email domain itu
    # (keputusan user 2026-10-11). Email harus sudah terverifikasi Google (dicek di deny_reason saat login).
    # Risiko yang diterima: akun pribadi seperti itu tetap bisa login walaupun orangnya sudah keluar kantor;
    # cabut lewat ALLOWED_DOMAINS/ALLOWED_EMAILS kalau perlu.
    email = (email or '').lower()
    domains = {d.strip().lower() for d in os.environ.get('ALLOWED_DOMAINS', '').split(',') if d.strip()}
    emails = {e.strip().lower() for e in os.environ.get('ALLOWED_EMAILS', '').split(',') if e.strip()}
    # entri ALLOWED_EMAILS yang diawali @ (mis. @pzcussons.com) = seluruh domain itu boleh LIHAT saja (tidak bisa Buat kode)
    viewers = {e[1:] for e in emails if e.startswith('@')}
    dom, hd = email.rpartition('@')[2], (hosted_domain or '').lower()
    return email in emails or dom in domains or hd in domains or dom in viewers or hd in viewers


if __name__ == '__main__':
    os.environ.update(SESSION_SECRET='tes', ALLOWED_DOMAINS='warnaemasindonesia.com', ALLOWED_EMAILS='a@gmail.com')
    c = make_cookie('x@warnaemasindonesia.com', 'Budi').split(';')[0]
    assert session(c)['n'] == 'Budi'
    assert session(make_cookie('a@b.c', 'A', '', GOOGLE_PIC + 'a/x=s96-c').split(';')[0])['p'].startswith(GOOGLE_PIC)
    assert session(make_cookie('a@b.c', 'A', '', 'https://jahat.example/x.png').split(';')[0])['p'] == ''  # selain Google ditolak
    assert session_email(c) == 'x@warnaemasindonesia.com'
    assert session_email(c[:-1] + ('0' if c[-1] != '0' else '1')) is None  # tanda tangan diubah
    assert session_email(None) is None and session_email('lain=1') is None
    assert session_email('g_state={"i_l":0}; ' + c) == 'x@warnaemasindonesia.com'  # cookie Google di depan
    assert is_allowed('x@warnaemasindonesia.com', 'warnaemasindonesia.com')
    assert is_allowed('A@gmail.com', None)
    assert is_allowed('X@WarnaEmasIndonesia.com', None)  # akun pribadi pakai email kantor: diizinkan (keputusan user)
    assert not is_allowed('x@sub.warnaemasindonesia.com', None) and not is_allowed('warnaemasindonesia.com@gmail.com', None)
    assert not is_allowed('b@gmail.com', None)
    assert deny_reason('x@warnaemasindonesia.com', 'warnaemasindonesia.com', True) is None
    assert deny_reason('data@warnaemasindonesia.com', None, True) is None
    assert 'belum terverifikasi' in deny_reason('data@warnaemasindonesia.com', None, False)
    assert 'domain Google Workspace "lain.com"' in deny_reason('x@lain.com', 'lain.com', True)
    assert 'belum terverifikasi' in deny_reason('A@gmail.com', None, False)
    assert session_email(c.rsplit('.', 1)[0] + '.é' + 'a' * 63) is None  # tanda tangan non-ASCII tidak crash
    d = make_cookie('x@warnaemasindonesia.com', 'Budi', 'warnaemasindonesia.com').split(';')[0]
    g = make_cookie('A@gmail.com', 'A').split(';')[0]
    assert authorized(d)['e'] == 'x@warnaemasindonesia.com' and authorized(g)['e'] == 'A@gmail.com'
    assert authorized(c)['e'] == 'x@warnaemasindonesia.com'  # tanpa hd tetap sah lewat domain email
    os.environ['ALLOWED_EMAILS'] = 'a@gmail.com, @PZCussons.com'
    assert is_allowed('Susi@pzcussons.com', None) and is_allowed('x@gmail.com', 'pzcussons.com') and is_allowed('a@gmail.com', None)
    assert not is_allowed('x@sub.pzcussons.com', None) and not is_allowed('pzcussons.com@gmail.com', None)
    assert not can_invite(authorized(make_cookie('s@pzcussons.com', 'S').split(';')[0]))  # domain lihat saja: tidak bisa Buat kode
    os.environ.update(ALLOWED_DOMAINS='', ALLOWED_EMAILS='')  # akses dicabut
    assert session_email(d) and authorized(d) is None and authorized(g) is None
    print('auth OK')
