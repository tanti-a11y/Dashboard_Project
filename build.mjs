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
  if (EXT !== 'npure') throw new Error(`EXTERNAL_BRAND tidak dikenal: ${EXT}`);
  const js = (await minifyJs(readFileSync('external/app.js', 'utf8'), { compress: true, mangle: true })).code;
  writeFileSync('public/app.js', js);
  for (const f of ['index.html', 'privacy.html']) writeFileSync(`public/${f}`, await minifyHtml(readFileSync(`external/${f}`, 'utf8'), { removeComments: true, minifyCSS: true }));
  for (const f of ['favicon.png', 'logo-wei.png', `logo-${EXT}.png`, 'peta-indonesia.json']) copyFileSync(f, `public/${f}`);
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
