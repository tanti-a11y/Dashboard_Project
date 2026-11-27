"""Login kode untuk email di luar daftar akses (hanya dashboard external; user 27 Nov 2026).

Tim WEI (sudah login) membuat kode untuk satu email dari dalam dashboard lalu meneruskannya sendiri;
pemilik email masuk dengan email + kode. Tanpa database: kode = HMAC(SESSION_SECRET, email | jendela waktu).
"""

import hashlib
import hmac
import os
import re
import time
from datetime import datetime, timedelta, timezone

ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'  # 32 karakter tanpa 0/O/1/I; 8 karakter = 40 bit, tidak bisa ditebak
LENGTH = 8
WINDOW = 1800  # kode berlaku sampai akhir jendela berikutnya: 30-60 menit
EMAIL = re.compile(r"[a-z0-9._%+'-]{1,64}@[a-z0-9-]+(\.[a-z0-9-]+)+")


def clean_email(value):
    email = value.strip().lower() if isinstance(value, str) else ''
    return email if len(email) <= 254 and EMAIL.fullmatch(email) else None


def _make(email, bucket):
    digest = hmac.new(os.environ['SESSION_SECRET'].encode(), f'kode|{email}|{bucket}'.encode(), hashlib.sha256).digest()
    return ''.join(ALPHABET[x % 32] for x in digest[:LENGTH])


def create(email, now=None):
    """(kode 'ABCD-EFGH', batas berlaku 'HH.MM WIB') untuk email itu."""
    bucket = int(now or time.time()) // WINDOW
    code = _make(email, bucket)
    until = datetime.fromtimestamp((bucket + 2) * WINDOW, timezone(timedelta(hours=7)))
    return f'{code[:4]}-{code[4:]}', until.strftime('%H.%M WIB')


def verify(email, code, now=None):
    code = re.sub(r'[\s-]', '', code).upper() if isinstance(code, str) else ''
    if len(code) != LENGTH or not code.isascii():
        return False
    bucket = int(now or time.time()) // WINDOW
    return any(hmac.compare_digest(code, _make(email, b)) for b in (bucket, bucket - 1))
