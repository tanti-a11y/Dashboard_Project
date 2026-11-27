"""
POST /api/report -> teks analisis AI (Gemma lewat Google AI Studio / Gemini API) untuk halaman Report.

Body: {"brand": "...", "facts": {...}} — facts = ringkasan angka periode yang sudah dihitung dashboard
(total, target, per minggu, per channel, top creator/produk/video). Data mentah sheet tidak dikirim.
Balasan: {"text": {kunci: teks | [teks] | [{...}]}, "model": "..."}.

Env: GEMINI_API_KEY (wajib), GEMMA_MODEL (opsional, dicoba lebih dulu; default gemini-3.5-flash-lite).
Hanya untuk sesi yang sudah login (allowlist dicek ulang). Kunci API tidak pernah dikirim ke browser.
"""

import json
import os
import re
import sys
import traceback
import urllib.error
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler

sys.path.insert(0, os.path.dirname(__file__))
import _auth  # noqa: E402

MAX_BODY = 60_000  # byte; facts ringkas biasanya < 10 KB
# Gemma 3 dan Gemini 2.5 Flash-Lite sudah tidak tersedia di Gemini API (404). Urutan: Gemini Flash-Lite (cepat), Gemma 4 31B
# (kadang 503 saat ramai), lalu Gemini 3.8 Flash. Tiap model dibatasi 20 detik supaya 3 percobaan muat di batas fungsi 60 detik.
DEFAULT_MODELS = ['gemini-3.5-flash-lite', 'gemma-4-31b-it', 'gemini-3.8-flash']
MODEL_TIMEOUT = 20
API = 'https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent'

# kunci yang diisi AI -> jenis: 's' teks, 'l' daftar teks, 'r' daftar rencana
FIELDS = {
    'risiko': 's', 'aksi': 's', 'kpi': 's', 'pembanding': 's', 'gmv': 's', 'channel': 's', 'konten': 's', 'video': 's',
    'produk': 's', 'kreator': 's', 'baik': 'l', 'perbaiki': 'l', 'rencana': 'r',
}
PLAN_KEYS = ('inisiatif', 'tujuan', 'target', 'pic', 'timeline')

PROMPT = """Kamu analis performa program affiliate TikTok Shop di agensi PT Warna Emas Indonesia (WEI).
Tulis analisis untuk laporan {jenis} brand {brand}, periode {periode}, dalam {bahasa} yang ringkas dan profesional.{catatan_bahasa}

ATURAN:
- Pakai HANYA angka dari DATA di bawah. Jangan mengarang angka, kampanye, penyebab, atau nama yang tidak ada di DATA.
- Kalau menebak penyebab, pakai kata "kemungkinan". Kalau data tidak cukup, katakan singkat.
- Format uang: Rp1,2 jt / Rp350 rb / Rp9.299.387. Persen pakai koma: 14,5%.
- Setiap teks analisis 1-3 kalimat, maksimal 60 kata.
- "rencana" 3 baris; "pic" pilih dari: "Tim WEI", "Tim WEI & Brand", "Brand"; "timeline" pakai minggu (mis. "W2", "W2 s.d. W4") atau "Bulan depan".
- Jawab HANYA dengan satu objek JSON valid, tanpa teks lain, tanpa ```.

BENTUK JSON:
{{"risiko": "risiko utama periode ini (1 kalimat)",
 "aksi": "aksi prioritas (maks 8 kata)",
 "kpi": "catatan untuk tabel KPI",
 "pembanding": "analisis perbandingan periode ini vs pembanding (pakai DATA.perbandingan; kalau null tulis bahwa belum ada pembanding)",
 "gmv": "analisis GMV per minggu, termasuk pace/proyeksi bila ada; kalau DATA.komisi tidak null, sebut juga total komisi dan persentasenya terhadap GMV (persenDariGmv)",
 "channel": "analisis kontribusi channel LS/SV/SL",
 "konten": "analisis capaian konten video & live, GMV per konten",
 "video": "insight video terbaik",
 "produk": "analisis produk teratas",
 "kreator": "analisis kreator: konsentrasi GMV, kreator baru, kreator yang perlu diaktifkan ulang",
 "baik": ["3 hal yang berjalan baik"],
 "perbaiki": ["3 hal yang perlu diperbaiki"],
 "rencana": [{{"inisiatif": "...", "tujuan": "...", "target": "...", "pic": "...", "timeline": "..."}}]}}

DATA:
{data}
"""


def call_model(model, prompt, key):
    body = json.dumps({'contents': [{'role': 'user', 'parts': [{'text': prompt}]}],
                       'generationConfig': {'temperature': 0.3, 'maxOutputTokens': 4096}}).encode()  # longgar: model berpikir ikut memakai token
    req = urllib.request.Request(API.format(model), data=body, method='POST',
                                 headers={'Content-Type': 'application/json', 'x-goog-api-key': key})
    with urllib.request.urlopen(req, timeout=MODEL_TIMEOUT) as r:
        res = json.load(r)
    parts = (((res.get('candidates') or [{}])[0].get('content') or {}).get('parts')) or []
    return ''.join(p.get('text', '') for p in parts if not p.get('thought'))  # bagian "berpikir" Gemma 4 dibuang


def parse_json(text):
    """objek JSON pertama di jawaban model (model kadang menambah ``` atau kalimat pembuka)"""
    t = re.sub(r'```(?:json)?', '', text or '')
    a, b = t.find('{'), t.rfind('}')
    if a < 0 or b <= a:
        raise ValueError('jawaban AI tidak berisi JSON')
    return json.loads(t[a:b + 1])


def clean(obj):
    """ambil hanya kunci yang dikenal, tipe benar, panjang dibatasi (teks AI = data, bukan HTML)"""
    def s(v, n=600):
        return re.sub(r'\s+', ' ', str(v)).strip()[:n] if isinstance(v, (str, int, float)) else ''
    out = {}
    for k, kind in FIELDS.items():
        v = obj.get(k)
        if kind == 's':
            if s(v):
                out[k] = s(v)
        elif kind == 'l' and isinstance(v, list):
            items = [s(x, 300) for x in v if s(x, 300)][:5]
            if items:
                out[k] = items
        elif kind == 'r' and isinstance(v, list):
            rows = [{pk: s(x.get(pk), 200) for pk in PLAN_KEYS} for x in v if isinstance(x, dict)][:5]
            rows = [r for r in rows if r['inisiatif']]
            if rows:
                out[k] = rows
    return out


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if os.environ.get('EXTERNAL_BRAND', '').strip():  # analisis AI hanya di dashboard internal
            return self._send(404, {'error': 'Tidak tersedia.'})
        if not _auth.authorized(self.headers.get('Cookie')):
            return self._send(401, {'error': 'Sesi berakhir atau akses sudah dicabut, silakan masuk lagi.'})
        key = os.environ.get('GEMINI_API_KEY', '').strip()
        if not key:
            return self._send(503, {'error': 'Analisis AI belum diaktifkan: GEMINI_API_KEY belum diisi di Vercel.', 'noKey': True})
        try:
            length = int(self.headers.get('Content-Length') or 0)
            if length <= 0 or length > MAX_BODY:
                return self._send(413, {'error': 'Data report terlalu besar.'})
            req = json.loads(self.rfile.read(length))
            facts = req.get('facts')
            if not isinstance(facts, dict):
                raise ValueError
        except Exception:  # noqa: BLE001
            return self._send(400, {'error': 'Permintaan tidak valid.'})

        meta = facts.get('meta') or {}
        en = req.get('lang') == 'en'
        prompt = PROMPT.format(bahasa='bahasa Inggris (English)' if en else 'Bahasa Indonesia',
                               catatan_bahasa=(' Semua teks nilai JSON wajib berbahasa Inggris; kunci JSON tetap seperti contoh. '
                                               'Format uang tetap Rp (mis. Rp1,2 mn / Rp350k).') if en else '',
                               jenis=str(meta.get('jenis', 'bulanan'))[:20], brand=str(meta.get('brand', ''))[:40],
                               periode=str(meta.get('periode', ''))[:60],
                               data=json.dumps(facts, ensure_ascii=False, separators=(',', ':')))
        models = [m for m in [os.environ.get('GEMMA_MODEL', '').strip()] if m] + DEFAULT_MODELS
        ref = uuid.uuid4().hex[:8]
        last = None
        for model in dict.fromkeys(models):
            try:
                text = clean(parse_json(call_model(model, prompt, key)))
                if text:
                    return self._send(200, {'text': text, 'model': model})
                last = 'jawaban kosong'
            except urllib.error.HTTPError as e:
                last = f'HTTP {e.code}'
                print(f'[api/report] ref={ref} model={model} HTTP {e.code} {e.read()[:300]!r}', file=sys.stderr)
                if e.code in (401, 403, 429):  # kunci salah / kuota habis: model lain juga akan gagal
                    break
            except Exception:  # noqa: BLE001
                last = 'gagal dibaca'
                print(f'[api/report] ref={ref} model={model}', file=sys.stderr)
                traceback.print_exc(file=sys.stderr)
        msg = ('Kuota AI sedang habis, coba lagi beberapa menit lagi.' if last == 'HTTP 429'
               else 'Kunci AI ditolak Google, cek GEMINI_API_KEY di Vercel.' if last in ('HTTP 401', 'HTTP 403')
               else f'Analisis AI gagal dibuat ({last}, kode {ref}). Teks otomatis tetap dipakai.')
        self._send(502, {'error': msg})

    def _send(self, code, body):
        raw = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)
