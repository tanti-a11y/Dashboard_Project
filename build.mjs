// Build Vercel: halaman tanpa komentar -> public/ (file source tetap berkomentar). Hanya isi public/ yang disajikan.
// JS inline di-minify terser sendiri: minifyJS bawaan html-minifier merusak string '<?xml ...?>' (export Excel).
import { copyFileSync, mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { minify as minifyHtml } from 'html-minifier-terser';
import { minify as minifyJs } from 'terser';

rmSync('public', { recursive: true, force: true });  // tidak ada sisa build sebelumnya (penting untuk build external)
mkdirSync('public', { recursive: true });
// Dashboard external (project Vercel terpisah, env EXTERNAL_BRAND): HANYA berkas external yang disajikan,
// halaman & logo brand lain tidak ikut. Tanpa env = dashboard internal seperti biasa.
const EXT = (process.env.EXTERNAL_BRAND || '').trim().toLowerCase();
if (EXT) {
  // sumber external ditulis untuk NPURE; brand lain = teks, logo dan warna diganti saat build (tiap pengganti WAJIB ketemu)
  const THEMES = { npure: { logo: 'logo-npure.png', swap: {} }, cussons: { logo: 'logo-cussons.webp', swap: {
    'logo-npure.png': 'logo-cussons.webp', NPURE: 'PZ Cussons', '#1e5631': '#b3151c', '#10261a': '#3d0709', '#e2f1e4': '#fbe3e4',
    '#103e22': '#7a0b10', '#f3f8f4': '#fdf4f4', '[226, 241, 228]': '[251, 227, 228]', '[16, 62, 34]': '[122, 11, 16]' } } };
  const theme = Object.hasOwn(THEMES, EXT) ? THEMES[EXT] : null, used = new Set();
  const brandize = (s) => Object.entries(theme.swap).reduce((t, [a, b]) => { if (t.includes(a)) used.add(a); return t.replaceAll(a, b); }, s);
  if (!theme) throw new Error(`EXTERNAL_BRAND tidak dikenal: ${EXT}`);
  const js = (await minifyJs(brandize(readFileSync('external/app.js', 'utf8')), { compress: true, mangle: true })).code;
  writeFileSync('public/app.js', js);
  for (const f of ['index.html', 'privacy.html']) writeFileSync(`public/${f}`, await minifyHtml(brandize(readFileSync(`external/${f}`, 'utf8')), { removeComments: true, minifyCSS: true }));
  for (const f of ['favicon.png', 'logo-wei.png', theme.logo, 'peta-indonesia.json']) copyFileSync(f, `public/${f}`);
  const lost = Object.keys(theme.swap).filter((k) => !used.has(k));
  if (lost.length) throw new Error(`teks brand tidak ditemukan di external/: ${lost.join(', ')}`);
  console.log('public/ (external):', readdirSync('public').join(', '));
  process.exit(0);
}
for (const f of ['index.html', 'privacy.html']) {
  let s = readFileSync(f, 'utf8');
  for (const [tag, code] of [...s.matchAll(/<script>([\s\S]*?)<\/script>/g)]) {
    const out = (await minifyJs(code, { compress: true, mangle: true })).code;
    s = s.replace(tag, () => `<script>${out}</script>`);
  }
  s = await minifyHtml(s, { removeComments: true, minifyCSS: true });
  if (/<!--|\/\/ |\/\*/.test(s.replace(/https?:\/\/|<\?xml/g, ''))) console.warn(`peringatan: ${f} mungkin masih berkomentar`);
  writeFileSync(`public/${f}`, s);
}
for (const f of readdirSync('.').filter((f) => /^(favicon|logo-[\w-]+)\.(png|webp)$/.test(f))) copyFileSync(f, `public/${f}`);
// foto report per brand (report-img/<brand>/*.jpg): latar PPT & PDF halaman Report
for (const b of readdirSync('report-img', { withFileTypes: true }).filter((d) => d.isDirectory())) {
  mkdirSync(`public/report-img/${b.name}`, { recursive: true });
  for (const f of readdirSync(`report-img/${b.name}`).filter((f) => /\.(jpe?g|png|webp)$/i.test(f))) copyFileSync(`report-img/${b.name}/${f}`, `public/report-img/${b.name}/${f}`);
}
copyFileSync('peta-indonesia.json', 'public/peta-indonesia.json');  // peta provinsi halaman Demografi
console.log('public/:', readdirSync('public').join(', '));
