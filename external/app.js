// Dashboard Affiliate NPURE untuk pihak brand (external). Menu meniru dashboard klien Blood.
// Data: /api/data (payload daftar putih, api/_external.py). Peta: /peta-indonesia.json.
'use strict';
(() => {
  const BRAND = 'NPURE';
  const LANG = (() => { try { return localStorage.getItem('dash-lang') === 'en' ? 'en' : 'id'; } catch (e) { return 'id'; } })();
  document.documentElement.lang = LANG;
  const CUSSONS = BRAND === 'PZ Cussons';  // revisi tampilan khusus external Cussons (nama brand diganti saat build)
  const BULAN = ['', 'Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni', 'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember'];
  const BLN = ['', 'Jan', 'Feb', 'Mar', 'Apr', 'Mei', 'Jun', 'Jul', 'Agu', 'Sep', 'Okt', 'Nov', 'Des'];
  const CH = [
    { k: 'ls', n: 'Live', long: 'Live Streaming', c: 'var(--ls)', hex: '#2a78d6' },
    { k: 'sv', n: 'Video', long: 'Short Video', c: 'var(--sv)', hex: '#eb6834' },
    { k: 'sl', n: 'Sharelink', long: 'Sharelink', c: 'var(--sl)', hex: '#1baf7a' },
  ];
  const PAGES = [['ringkasan', 'Ringkasan'], ['creator', 'Creator'], ['produk', 'Produk'], ['konten', 'Konten'], ['kampanye', 'Kampanye'], ['peta', 'Peta Creator'], ['plan', 'Proyeksi & Plan']].filter((p) => !(CUSSONS && p[0] === 'kampanye'));  // Cussons: kampanye disembunyikan
  let K = null, GEO = null;
  const u = { mi: 0, page: 'ringkasan', back: 'ringkasan', charts: {}, mapMode: 'n', cq: '', cn: 25, cs: 'cur', cd: -1, cx: null, nbAll: false, mv10: false, prov: '', fk: 0.5, tgt: {}, ntgt: {}, fb: 3, planChart: null };

  // ---------- util ----------
  const $ = (s) => document.querySelector(s);
  const b = (t) => String(t ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const num = (x, d = 0) => (x || 0).toLocaleString('id-ID', { maximumFractionDigits: d });
  const rpFull = (x) => 'Rp' + num(Math.round(x || 0));
  // format angka = format dashboard INT (user 23 Des 2026: angka INT dan EXT harus tally): rb/jt/M dan persen 1 desimal
  function rp(x) {
    const a = Math.abs(x || 0), s = x < 0 ? '-' : '';
    if (a >= 1e9) return `${s}Rp${num(a / 1e9, 1)}${LANG === 'en' ? 'B' : ' M'}`;
    if (a >= 1e6) return `${s}Rp${num(a / 1e6, 1)}${LANG === 'en' ? 'M' : ' jt'}`;
    if (a >= 1e3) return `${s}Rp${num(a / 1e3, 1)}${LANG === 'en' ? 'k' : ' rb'}`;
    return `${s}Rp${num(Math.round(a))}`;
  }
  const pc = (x) => (x == null || !isFinite(x) ? '—' : num(x * 100, 1) + '%');
  const signed = (x) => (x >= 0 ? '+' : '') + pc(x);
  const sum = (a, f = (v) => v) => a.reduce((s, v) => s + (f(v) || 0), 0);
  const total = (c) => c.ls + c.sv + c.sl;
  const shortName = (t) => { const s = String(t).split('|')[0].trim(); return s.length > 52 ? s.slice(0, 50) + '…' : s; };
  const safeUrl = (s) => (/^https:\/\/www\.tiktok\.com\//.test(s || '') ? s : '');
  const dm = (iso) => (iso ? `${+iso.slice(8, 10)} ${BLN[+iso.slice(5, 7)]}` : '—');
  const dmy = (iso) => (iso ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}` : '—');
  const hms = (min) => (min == null ? '—' : `${Math.floor(min / 60)} j ${min % 60} m`);

  const ICON = {
    good: '<svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><circle cx="7" cy="7" r="7" fill="var(--good)"/><path d="M3.8 7.2l2.1 2.1 4.3-4.6" stroke="#fff" stroke-width="1.8" fill="none"/></svg>',
    warn: '<svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><circle cx="7" cy="7" r="7" fill="var(--warn)"/><path d="M3.8 7h6.4" stroke="#000" stroke-width="1.8"/></svg>',
    crit: '<svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true"><circle cx="7" cy="7" r="7" fill="var(--crit)"/><path d="M4.5 4.5l5 5M9.5 4.5l-5 5" stroke="#fff" stroke-width="1.8"/></svg>',
    info: '<svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="6.8" fill="none" stroke="currentColor" stroke-width="1.4"/><path d="M8 7.2v4M8 4.7v.1" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/></svg>',
  };
  const info = (t) => `<span class="info" title="${b(t)}" role="img" aria-label="Penjelasan: ${b(t)}">${ICON.info}</span>`;
  const level = (r) => (r >= 1 ? 'good' : r >= 0.75 ? 'warn' : 'crit');
  const statusTag = (r) => `<span class="tag">${ICON[level(r)]} ${{ good: 'Sesuai target', warn: 'Sedikit di bawah', crit: 'Tertinggal' }[level(r)]} (${pc(r, 1)})</span>`;
  const deltaTag = (a, c) => { const d = a / c - 1; return `<span class="delta"><span style="color:${d >= 0 ? '#5aa9ff' : '#ff8a8a'}">${d >= 0 ? '▲' : '▼'}</span> ${d >= 0 ? 'naik' : 'turun'} ${pc(Math.abs(d), 1)}</span>`; };

  // ---------- olah data ----------
  const dayRows = (mo) => (mo.daily && mo.daily.total) || [];
  const daySum = (mo, to) => (dayRows(mo).length ? sum(dayRows(mo).slice(0, to), (t) => t[0] + t[1] + t[2]) : null);
  const prevOf = (i) => { const p = K.months[i - 1], c = K.months[i]; return p && p.year * 12 + p.m === c.year * 12 + c.m - 1 ? p : null; };
  const creatorsOf = (mo) => mo.creators.map(([name, ls, sv, sl]) => ({ u: name, ls, sv, sl }));

  function analyze(i) {
    const cur = K.months[i], prev = prevOf(i), el = cur.cutoff || 0, full = el >= cur.days;
    const gmv = cur.kpi.gmv[1], target = cur.kpi.gmv[0] || 0;
    // minggu periode, target periode dan pembanding = aturan INT (weeksOf, gmvTarget, prevCompare/cmpWeeks)
    const hasW = (mo, n) => mo.weeks.some((w) => w.n === n && w.ls != null);
    const wsN = cur.weeks.filter((w) => (cur.complete || w.n <= (cur.lastWeek || cur.weeks.length)) && w.ls != null).map((w) => w.n);
    const weeks = cur.weeks.filter((w) => wsN.includes(w.n)).map((w) => ({ ...w, gmv: w.ls + w.sv + w.sl }));
    const wkOK = weeks.length > 0 && weeks.every((w) => w.target > 0);
    const wT = (w) => (w.target != null ? w.target : target ? target * (w.to - w.from + 1) / cur.days : 0);
    const tTo = !target && !weeks.some((w) => w.target) ? 0 : sum(weeks, wT);
    const all = creatorsOf(cur), cr = all.filter((c) => total(c) > 0).sort((a, c) => total(c) - total(a));
    const before = new Map(prev ? creatorsOf(prev).map((c) => [c.u.toLowerCase(), c]) : []);
    const newC = prev ? cr.filter((c) => !before.has(c.u.toLowerCase()) || total(before.get(c.u.toLowerCase())) === 0) : [];
    // minggu kosong di tengah periode (INT curGaps) -> tidak dibandingkan
    const gaps = cur.weeks.filter((w) => (cur.complete || w.n < cur.lastWeek) && !(w.ls != null && (w.ls + w.sv + w.sl > 0 || w.vid > 0 || w.live > 0))).length;
    let cmp = null;
    if (prev && !prev.broken && !gaps && wsN.length) {
      const pws = full && cur.complete ? prev.weeks.filter((w) => w.ls != null).map((w) => w.n) : wsN.filter((n) => hasW(prev, n));
      const okAll = full && cur.complete ? pws.length === prev.weeks.length : pws.length === wsN.length;
      if (pws.length && okAll) {
        const b2 = sum(prev.weeks.filter((w) => pws.includes(w.n)), (w) => w.ls + w.sv + w.sl);
        const whole = (full && cur.complete) || wsN.length === cur.weeks.length;
        const wl = (ns) => (ns.length === 1 ? 'W' + ns[0] : `W${ns[0]}-W${ns[ns.length - 1]}`);
        cmp = { label: whole ? BLN[prev.m] : `${BLN[prev.m]} ${wl(pws)}`, a: sum(weeks, (w) => w.gmv), b: b2, tip: whole ? 'Total bulan penuh.' : `Minggu yang sama: ${wl(wsN)} ${BLN[cur.m]} dibanding ${wl(pws)} ${BLN[prev.m]}.` };
      }
    }
    return { cur, prev, el, full, gmv, target, tTo, wkOK, weeks, all, cr, newC, cmp, M: BLN[cur.m], per: full ? `${BULAN[cur.m]}` : `1–${el} ${BLN[cur.m]}` };
  }

  // insight sederhana yang dihitung dari angka periode ini (bukan karangan model AI)
  function insights(A) {
    const { cur, prev, el, gmv } = A, out = [];
    if (A.cmp && A.cmp.b) {
      const d = A.cmp.a / A.cmp.b - 1, pts = [];
      if (prev) for (const c of CH) {
        const a = cur.channels[c.k] / (el || 1), p = prev.channels[c.k] / (prev.cutoff || 1);
        if (p) pts.push(`${c.long}: ${rp(a)} per hari, ${a >= p ? 'naik' : 'turun'} ${pc(Math.abs(a / p - 1))} dari ${BULAN[prev.m]}.`);
      }
      out.push({ tone: d >= 0 ? 'up' : 'down', h: `GMV ${d >= 0 ? 'naik' : 'turun'} ${pc(Math.abs(d), 1)} dibanding ${A.cmp.label}`, pts });
    }
    if (A.tTo) { const r = gmv / A.tTo; out.push({ tone: r >= 1 ? 'up' : 'down', h: r >= 1 ? `GMV di atas target periode ini (${pc(r)})` : `GMV baru ${pc(r)} dari target periode ini, kurang ${rp(A.tTo - gmv)}`, pts: [`Target bulan ${rp(A.target)}, tercapai ${pc(gmv / A.target, 1)}.`] }); }
    const chan = CH.map((c) => [c, cur.channels[c.k]]).sort((a, c) => c[1] - a[1])[0];
    if (gmv) out.push({ tone: 'up', h: `${chan[0].long} menjadi penyumbang GMV terbesar (${pc(chan[1] / gmv)})`, pts: [] });
    for (const [key, label] of [['sv', 'Video (SV)'], ['ls', 'Sesi live (LS)']]) {
      const [t, a] = cur.kpi[key];
      if (t && a != null) { const r = a / (t * Math.min(1, el / cur.days)); out.push({ tone: r >= 1 ? 'up' : 'down', h: `${label}: ${num(a)} dari target bulan ${num(t)} (${pc(a / t)})`, pts: [] }); }
    }
    if (A.cr.length && gmv) {
      const top5 = sum(A.cr.slice(0, 5), total) / gmv;
      out.push({ tone: top5 > 0.5 ? 'down' : 'up', h: `5 creator teratas menyumbang ${pc(top5)} GMV`, pts: top5 > 0.5 ? ['Konsentrasi tinggi: kalau salah satu berhenti, GMV ikut turun.'] : [] });
    }
    if (prev && A.newC.length) out.push({ tone: 'up', h: `${num(A.newC.length)} creator ber-GMV yang bulan lalu belum ber-GMV`, pts: [`Menyumbang ${rp(sum(A.newC, total))}.`] });
    const p = cur.products;
    if (p.length) out.push({ tone: 'up', h: `Produk terlaris: ${b(shortName(p[0][1]))}`, pts: [`${rp(p[0][2])}, ${num(p[0][3])} terjual (${pc(p[0][2] / (sum(p, (x) => x[2]) || 1))} dari penjualan produk).`] });
    const best = [...A.weeks].sort((a, c) => c.gmv - a.gmv)[0];
    if (best && A.weeks.length > 1) out.push({ tone: 'up', h: `Minggu tertinggi W${best.n} (${best.from}–${best.to} ${A.M}): ${rp(best.gmv)}`, pts: [] });
    return out;
  }
  const insightItem = (x) => `<li class="ins ${x.tone === 'up' ? 'pos' : 'neg'}"><p class="ih"><span class="mk" aria-label="${x.tone === 'up' ? 'positif' : 'perlu perhatian'}">${x.tone === 'up' ? '▲' : '▼'}</span>${x.h}</p>${x.pts.length ? `<ul>${x.pts.map((t) => `<li>${t}</li>`).join('')}</ul>` : ''}</li>`;
  function insightCard(A) {
    const list = insights(A), first = list.slice(0, 3), rest = list.slice(3);
    if (!list.length) return '';
    return `<section class="card insight"><div class="ihead"><h2>Insight</h2><span class="cap">${A.per} · dihitung otomatis dari data</span></div>
      <ol class="inslist">${first.map(insightItem).join('')}</ol>
      ${rest.length ? `<details class="more"><summary>Lihat ${rest.length} insight lain</summary><ol class="inslist">${rest.map(insightItem).join('')}</ol></details>` : ''}</section>`;
  }

  // ---------- komponen ----------
  const legend = () => `<div class="legend">${CH.map((c) => `<span><i class="dot" style="background:${c.hex}"></i>${c.n}</span>`).join('')}</div>`;
  const bar = (v, t, color = '#000') => `<div class="tbar"><i style="width:${Math.max(0, Math.min(100, t ? v / t * 100 : 0))}%;background:${color}"></i></div>`;
  function kpiCard(label, [t, a], fmt = num) {
    return `<div class="card stat"><div class="k">${label}</div><div class="v">${a == null ? '—' : fmt(a)}</div>
      <div class="k">${t ? `Target ${fmt(t)}${a == null ? '' : ` · <b style="color:#000">${pc(a / t)}</b>`}` : 'Belum ada target'}</div>${t && a != null ? bar(a, t) : ''}</div>`;
  }
  const stat = (label, value, sub) => `<div class="card stat"><div class="k">${label}</div><div class="v">${value}</div><div class="k">${sub || ''}</div></div>`;
  function ring(done, due, label) {
    const f = Math.max(0, Math.min(1, done)), g = Math.max(0, Math.min(1, due)), r = 80, c = 2 * Math.PI * r, at = g * 2 * Math.PI;
    const color = g > 0 ? `var(--${level(done / due)})` : '#fff';
    return `<div class="ringbox"><div class="ring" role="img" aria-label="Realisasi ${pc(done, 1)} dari target bulan"><svg viewBox="0 0 200 200" aria-hidden="true">
      <circle cx="100" cy="100" r="${r}" fill="none" stroke="var(--itrack)" stroke-width="16"/>
      <circle cx="100" cy="100" r="${r}" fill="none" stroke="${color}" stroke-width="16" stroke-linecap="round" stroke-dasharray="${(f * c).toFixed(1)} ${c.toFixed(1)}"/>
      ${g > 0 ? `<circle cx="${(100 + r * Math.cos(at)).toFixed(1)}" cy="${(100 + r * Math.sin(at)).toFixed(1)}" r="7" fill="#fff" stroke="#000" stroke-width="3"/>` : ''}</svg>
      <div class="rt"><b>${pc(done, 1)}</b><span>Progres bulan</span></div></div>${g > 0 ? `<div class="rmk"><i></i>${b(label)}: ${pc(due, 1)}</div>` : ''}</div>`;
  }

  // ---------- Ringkasan ----------
  function hero(A) {
    const { cur, gmv, el } = A, lastW = A.weeks.length ? A.weeks[A.weeks.length - 1].n : 0, upto = A.full ? 'bulan' : lastW ? `s.d. W${lastW}` : `s.d. ${el} ${A.M}`;
    const parts = CH.map((c) => [c, cur.channels[c.k]]), mixSum = sum(parts, (p) => Math.max(0, p[1]));
    const stats = [
      ...(A.full ? [] : [[`Target ${upto}${info(A.wkOK ? 'Jumlah target mingguan sampai minggu terakhir yang ada datanya (sama dengan dashboard internal).' : 'Target bulan dibagi per hari, dijumlah sampai minggu terakhir yang ada datanya.')}`, A.tTo ? rp(A.tTo) : '—']]),
      ['Target bulan', A.target ? rp(A.target) : 'Belum ada'], ['Rata-rata per creator ber-GMV', rp(A.cr.length ? gmv / A.cr.length : 0)]];
    return `<section class="hero" aria-label="Ringkasan GMV"><div class="hmain">
      <div class="hlabel">GMV ${A.full ? BULAN[cur.m] : lastW ? `s.d. minggu ${lastW}` : upto}${info(`Jumlah GMV per creator bulan ${BULAN[cur.m]}, data sampai ${el} ${A.M}. Gabungan Live, Video dan Sharelink.`)}</div>
      <div class="big">${rpFull(gmv)}</div>
      <div class="hchips">${A.cmp ? `<span class="hchip">vs ${A.cmp.label}${info(A.cmp.tip)} <b>${rp(A.cmp.b)}</b> ${deltaTag(A.cmp.a, A.cmp.b)}</span>` : ''}
        <span class="hchip">${A.tTo ? `${statusTag(gmv / A.tTo)} <button class="more" type="button" data-goto="mingguan">Lihat rincian</button>` : 'Belum ada target'}</span></div>
      ${mixSum > 0 ? `<div class="mix" role="img" aria-label="Komposisi GMV">${parts.map(([c, v]) => (v > 0 ? `<span style="width:${v / mixSum * 100}%;background:${c.hex}"></span>` : '')).join('')}</div>` : ''}
      <div class="mixleg">${parts.map(([c, v]) => `<div><div class="ml-k"><i style="background:${c.hex}"></i>${c.long}</div><div class="ml-v">${rp(v)}</div><div class="ml-s">${pc(gmv ? v / gmv : 0, 1)} dari GMV</div></div>`).join('')}</div></div>
      <div class="hside">${A.target ? ring(gmv / A.target, A.tTo / A.target, `target ${upto}`) : ''}
        <div class="hstats">${stats.map(([k, v]) => `<div class="hs"><div class="hs-k">${k}</div><div class="hs-v">${v}</div></div>`).join('')}</div></div></section>`;
  }
  function pageRingkasan(A) {
    const k = A.cur.kpi;
    const rows = A.cur.weeks.map((w) => {
      const label = `<td class="nw">W${w.n} (${w.from}–${w.to})</td>`, t = `<td class="num">${w.target ? rp(w.target) : '—'}</td>`;
      if (w.from > A.el || w.ls == null) return `<tr>${label}<td colspan="4" class="num empty">${w.from > A.el ? 'belum berjalan' : 'belum tersedia'}</td>${t}<td class="num">—</td></tr>`;
      const g = w.ls + w.sv + w.sl;
      return `<tr>${label}${CH.map((c) => `<td class="num">${rp(w[c.k])}</td>`).join('')}<td class="num"><b>${rp(g)}</b></td>${t}<td class="num">${w.target ? pc(g / w.target) : '—'}</td></tr>`;
    }).join('');
    return `${insightCard(A)}${hero(A)}
      <div class="grid g4 rowgap">${kpiCard('GMV', k.gmv, rp)}${kpiCard('Creator bergabung', k.creator)}${kpiCard('Video (SV)', k.sv)}${kpiCard('Sesi live (LS)', k.ls)}</div>
      <section class="card" id="mingguan"><h2>GMV per minggu</h2><p class="cap">Batang = GMV per channel, garis = target minggu</p>${legend()}
        <div class="chart"><canvas id="chWeek" aria-label="GMV per minggu"></canvas></div>
        <div class="tw"><table><thead><tr><th>Minggu</th>${CH.map((c) => `<th class="num">${c.n}</th>`).join('')}<th class="num">Total</th><th class="num">Target</th><th class="num">%</th></tr></thead><tbody>${rows || '<tr><td colspan="7" class="empty">Definisi minggu bulan ini belum tersedia.</td></tr>'}</tbody></table></div></section>`;
  }
  function chartWeek(A) {
    const el = $('#chWeek');
    if (!el || !window.Chart) return;
    const ws = A.cur.weeks, shown = (w) => !(w.from > A.el || w.ls == null);
    u.charts.week = new Chart(el, {
      type: 'bar',
      data: { labels: ws.map((w) => `W${w.n} (${w.from}–${w.to})`), datasets: [
        ...CH.map((c) => ({ label: c.n, data: ws.map((w) => (shown(w) ? w[c.k] : null)), backgroundColor: c.hex, stack: 'g', borderRadius: 4, borderSkipped: false, borderColor: '#fff', borderWidth: { top: 2 } })),
        { type: 'line', label: trText('Target'), data: ws.map((w) => w.target), borderColor: '#000', borderWidth: 2, borderDash: [5, 4], pointRadius: 4, pointBackgroundColor: '#000' }] },
      options: { maintainAspectRatio: false, interaction: { mode: 'index', intersect: false }, plugins: { legend: { display: false }, tooltip: { callbacks: { label: (c) => `${c.dataset.label}: ${rpFull(c.raw)}` } } },
        scales: { x: { stacked: true, grid: { display: false } }, y: { stacked: true, grid: { color: '#eee' }, ticks: { callback: (v) => rp(v) } } } },
    });
  }

  // ---------- Creator ----------
  const DAILY_NOTE = 'Dihitung dari data transaksi harian pada tanggal yang sama, jadi totalnya bisa sedikit beda dari angka bulanan.';
  function creatorDaily(A) {
    const { cur, prev, el } = A, pel = prev ? Math.min(el, prev.days) : 0;
    const map = (mo, key) => (mo && mo.daily && mo.daily[key]) || {};
    const g = map(cur, 'creators'), c = map(cur, 'content'), pg = map(prev, 'creators');
    const add = (rows, to, n) => (rows || []).reduce((acc, [d, ...v]) => (d <= to ? acc.map((x, j) => x + (v[j] || 0)) : acc), Array(n).fill(0));
    const names = new Map(cur.creators.map((r) => [r[0].toLowerCase(), r[0]]));
    const keys = new Set([...names.keys(), ...Object.keys(g).filter((k) => g[k].some((r) => r[0] <= el)), ...Object.keys(c).filter((k) => c[k].some((r) => r[0] <= el))]);
    const rows = [...keys].map((k) => {
      const now = add(g[k], el, 3), old = prev ? add(pg[k], pel, 3) : [0, 0, 0], [vids, lives] = add(c[k], el, 2);
      const curT = now[0] + now[1] + now[2], oldT = old[0] + old[1] + old[2];
      const status = curT > 0 ? (vids + lives ? 'Posting & ada GMV' : now[0] + now[1] === 0 ? 'GMV dari Sharelink' : 'Ada GMV, posting tidak tercatat') : vids + lives ? 'Posting, belum ada GMV' : 'Belum posting';
      return { k, name: names.get(k) || k, c: now, o: old, cur: curT, old: oldT, vids, lives, status, main: curT > 0 ? CH[now.indexOf(Math.max(...now))] : null };
    });
    return { rows, el, pel, has: Object.keys(g).length > 0, g, c, pg, cap: `1–${el} ${BLN[cur.m]}`, pcap: prev ? `1–${pel} ${BLN[prev.m]}` : '' };
  }
  const pick = (r) => `<button type="button" class="cpick" data-pick="${b(r.k)}">${b(r.name)}</button>`;
  const area = (values) => {
    const max = Math.max(...values, 1), n = Math.max(values.length - 1, 1);
    const pts = values.map((v, i) => `${(i / n * 100).toFixed(1)},${(38 - v / max * 34).toFixed(1)}`).join(' ');
    return `<svg viewBox="0 0 100 40" preserveAspectRatio="none" aria-hidden="true"><polygon points="0,40 ${pts} 100,40"/><polyline points="${pts}" fill="none" stroke-width="1.5" vector-effect="non-scaling-stroke"/></svg>`;
  };
  function newBoard(A, R) {
    const head = (title, sumGmv) => `<div class="nb-head"><div><div class="nb-eye">Creator baru ber-GMV${info('Creator yang punya GMV di periode ini dan Rp0 di tanggal yang sama bulan lalu (bukan berarti baru direkrut). ' + DAILY_NOTE)}</div>
      <div class="nb-title">${title}</div><p class="cap">${R.cap} vs ${R.pcap || 'bulan lalu'} · ada GMV di periode ini, Rp0 di pembanding</p></div>${sumGmv != null ? `<div class="nb-sum"><div class="nb-big">${rp(sumGmv)}</div><div class="cap">total GMV creator baru</div></div>` : ''}</div>`;
    if (!A.prev) return `<section class="card nb">${head('Butuh bulan pembanding')}<p class="empty">Bulan ini bulan pertama di dashboard.</p></section>`;
    if (!R.has) return `<section class="card nb">${head('Data harian belum tersedia')}<p class="empty">Data transaksi harian bulan ini belum ada.</p></section>`;
    const list = R.rows.filter((r) => r.cur > 0 && r.old === 0).sort((a, c) => c.cur - a.cur), all = sum(list, (r) => r.cur), max = Math.max(list[0]?.cur || 1, 1);
    const days = (r) => { const v = Array.from({ length: R.el }, (_, i) => { const x = (R.g[r.k] || []).find((y) => y[0] === i + 1); return x ? x[1] + x[2] + x[3] : 0; }); const first = v.findIndex((x) => x > 0); return { v, first: first + 1, n: v.filter((x) => x > 0).length }; };
    const card = (r, i) => { const d = days(r); return `<article class="nb-card${i === 0 ? ' first' : ''}"><span class="nb-rk" aria-hidden="true">${i + 1}</span><div class="nb-name">${pick(r)}</div>
      <div class="ts">${d.n ? `mulai ${d.first} ${BLN[A.cur.m]} · ${d.n} hari ber-GMV` : ''}</div><div class="tv">${rp(r.cur)}</div><div class="ts">${pc(all ? r.cur / all : 0, 1)} dari GMV creator baru</div>
      <div class="nb-area">${area(d.v)}</div><div class="nb-foot">${r.main ? `<span class="nb-tag"><i style="background:${r.main.hex}"></i>${r.main.long}</span>` : '<span></span>'}<button type="button" class="nb-link" data-pick="${b(r.k)}">Lihat harian</button></div></article>`; };
    const rest = list.slice(3), shown = u.nbAll ? rest : rest.slice(0, 7);
    return `<section class="card nb">${head(`${num(list.length)} creator mulai menghasilkan GMV`, all)}
      ${list.length ? `<div class="nb-podium">${list.slice(0, 3).map(card).join('')}</div>
        ${rest.length ? `<ol class="nb-list">${shown.map((r, i) => `<li><span class="no">${i + 4}</span><span class="nb-nm">${pick(r)}</span><span class="mt">${r.main ? r.main.long : ''}</span><span class="nb-bar"><i style="width:${(r.cur / max * 100).toFixed(1)}%"></i></span><span class="gv">${rp(r.cur)}</span></li>`).join('')}</ol>` : ''}
        ${rest.length > 7 ? `<button type="button" class="chip nb-more" data-tog="nb">${u.nbAll ? 'Tampilkan 10 teratas' : `Tampilkan semua ${num(list.length)}`}</button>` : ''}` : '<p class="empty">Tidak ada creator baru ber-GMV di periode ini.</p>'}</section>`;
  }
  function movers(A, R) {
    if (!A.prev || !R.has) return '';
    const both = R.rows.filter((r) => r.old > 0), up = both.filter((r) => r.cur > r.old).sort((a, c) => c.cur - c.old - (a.cur - a.old)), down = both.filter((r) => r.cur < r.old).sort((a, c) => a.cur - a.old - (c.cur - c.old));
    const n = u.mv10 ? 10 : 5, li = (r, i) => `<li><span class="no">${i + 1}</span><div class="mvn">${pick(r)}<span class="mvsub">dari ${rp(r.old)} jadi ${rp(r.cur)}</span></div><b class="${r.cur >= r.old ? 'up' : 'down'}">${r.cur >= r.old ? '+' : '-'}${rp(Math.abs(r.cur - r.old))}</b></li>`;
    return `<section class="card"><h2>Creator naik/turun${info('Creator yang punya GMV di periode pembanding. ' + DAILY_NOTE)}</h2><p class="cap">GMV ${R.cap} vs ${R.pcap}.</p>
      <div class="mvstats"><div><b>${num(up.length)}</b><span>Naik</span></div><div><b>${num(down.length)}</b><span>Turun</span></div><div><b>${num(both.length - up.length - down.length)}</b><span>Tetap</span></div></div>
      <div class="grid g2"><div><h3>Naik paling banyak</h3><ol class="mvl">${up.slice(0, n).map(li).join('') || '<li class="empty">Tidak ada.</li>'}</ol></div><div><h3>Turun paling banyak</h3><ol class="mvl">${down.slice(0, n).map(li).join('') || '<li class="empty">Tidak ada.</li>'}</ol></div></div>
      ${Math.max(up.length, down.length) > 5 ? `<button type="button" class="chip mvmore" data-tog="mv">${u.mv10 ? 'Tampilkan 5 teratas' : 'Tampilkan 10 teratas'}</button>` : ''}</section>`;
  }
  let TABLE = null;
  function creatorTable() {
    const { A, R } = TABLE, q = u.cq.trim().toLowerCase(), cmp = !!A.prev;
    const key = (r) => (u.cs === 'chg' ? (r.old ? r.cur / r.old - 1 : r.cur > 0 ? Infinity : -Infinity) : u.cs === 'name' ? r.k : r[u.cs]);
    const rows = R.rows.filter((r) => !q || r.k.includes(q)).sort((a, c) => { const x = key(a), y = key(c); return (x > y ? 1 : x < y ? -1 : c.cur - a.cur) * u.cd; });
    const shown = rows.slice(0, u.cn);
    const change = (r) => (!cmp ? '—' : r.old ? `<span class="${r.cur >= r.old ? 'up' : 'down'}">${r.cur >= r.old ? 'naik' : 'turun'} ${pc(Math.abs(r.cur / r.old - 1), 1)}</span>` : r.cur ? '<span class="empty">baru</span>' : '—');
    const th = (s, label, right) => `<th class="${right ? 'num ' : ''}sortable"><button type="button" data-sort="${s}">${label}${u.cs === s ? (u.cd < 0 ? ' ▾' : ' ▴') : ''}</button></th>`;
    const detail = (r) => {
      const find = (src, d) => (src[r.k] || []).find((y) => y[0] === d);
      const body = Array.from({ length: R.el }, (_, i) => { const d = i + 1, x = find(R.g, d) || [d, 0, 0, 0], c = find(R.c, d) || [d, 0, 0], p = cmp && d <= R.pel ? find(R.pg, d) || [d, 0, 0, 0] : null;
        return `<tr><td>${d} ${BLN[A.cur.m]}</td><td class="num">${rpFull(x[1])}</td><td class="num">${rpFull(x[2])}</td><td class="num">${rpFull(x[3])}</td><td class="num"><b>${rpFull(x[1] + x[2] + x[3])}</b></td><td class="num">${num(c[1])}</td><td class="num">${num(c[2])}</td>${cmp ? `<td class="num">${p ? rpFull(p[1] + p[2] + p[3]) : '—'}</td>` : ''}</tr>`; }).join('');
      return `<tr class="cday"><td colspan="${(cmp ? 8 : 6) - (CUSSONS ? 1 : 0)}"><div class="tw"><table class="mini"><thead><tr><th>Tanggal</th><th class="num">LS</th><th class="num">SV</th><th class="num">SL</th><th class="num">Total</th><th class="num">Video</th><th class="num">Live</th>${cmp ? '<th class="num">Total pembanding</th>' : ''}</tr></thead><tbody>${body}</tbody></table></div></td></tr>`;
    };
    return `<p class="cap">${num(rows.length)} creator${q ? ` cocok dengan "${b(q)}"` : ''} · ${R.cap}${cmp ? ` vs ${R.pcap}` : ''}</p>
      <div class="tw"><table class="ctab"><thead><tr>${th('name', 'Creator')}${CUSSONS ? '' : '<th>Status</th>'}${th('cur', `Bulan ini <small>${R.cap}</small>`, 1)}${cmp ? th('old', `Bulan lalu <small>${R.pcap}</small>`, 1) + th('chg', 'Perubahan', 1) : ''}${CH.map((c) => `<th class="num"><i class="dot" style="background:${c.hex}"></i> ${c.k.toUpperCase()}</th>`).join('')}</tr></thead><tbody>
      ${shown.map((r) => `<tr class="${u.cx === r.k ? 'open' : ''}"><td><button type="button" class="cx" data-cx="${b(r.k)}" aria-expanded="${u.cx === r.k}"><span aria-hidden="true">${u.cx === r.k ? '▾' : '▸'}</span> <b>${b(r.name)}</b></button><a class="tt" href="https://www.tiktok.com/@${encodeURIComponent(r.name)}" target="_blank" rel="noopener noreferrer">Buka TikTok</a></td>${CUSSONS ? '' : `<td>${r.status}</td>`}
        <td class="num"><b>${rpFull(r.cur)}</b></td>${cmp ? `<td class="num">${rpFull(r.old)}</td><td class="num">${change(r)}</td>` : ''}${[0, 1, 2].map((j) => `<td class="num">${rpFull(r.c[j])}</td>`).join('')}</tr>${u.cx === r.k ? detail(r) : ''}`).join('') || '<tr><td colspan="8" class="empty">Tidak ada creator yang cocok.</td></tr>'}</tbody></table></div>
      ${rows.length > shown.length ? `<button type="button" class="chip" data-more>Tampilkan ${num(Math.min(50, rows.length - shown.length))} lagi (${num(rows.length - shown.length)} tersisa)</button>` : ''}`;
  }
  const redrawTable = () => { const el = $('#ctwrap'); if (el) el.innerHTML = creatorTable(); };
  function pageCreator(A) {
    const R = creatorDaily(A);
    TABLE = { A, R };
    const prevMap = new Map(A.prev ? creatorsOf(A.prev).map((c) => [c.u.toLowerCase(), c]) : []);
    const top = A.cr.slice(0, 10), max = top[0] ? total(top[0]) : 1;
    const newCount = R.has ? R.rows.filter((r) => r.cur > 0 && r.old === 0).length : A.newC.length;
    return `<div class="grid g4 rowgap">${kpiCard('Creator bergabung', A.cur.kpi.creator)}${stat('Creator ber-GMV', num(A.cr.length), `${pc(A.cr.length / (A.cur.creators.length || 1))} dari ${num(A.cur.creators.length)} creator terdaftar`)}
        ${stat('Creator baru ber-GMV', A.prev ? num(newCount) : '—', A.prev ? (R.has ? `Rp0 di ${R.pcap}` : 'belum ber-GMV bulan lalu') : 'butuh data bulan lalu')}${stat('Rata-rata GMV per creator ber-GMV', rp(A.gmv / (A.cr.length || 1)), A.per)}</div>
      <section class="card"><h2>Kontribusi GMV per channel</h2><p class="cap">${A.per} · ${num(A.cr.length)} creator menghasilkan GMV</p>
        <div class="donut"><div class="dbox"><canvas id="chDonut" aria-label="Kontribusi GMV per channel"></canvas><div class="dmid"><span>Total GMV</span><b>${rp(A.gmv)}</b></div></div>
        <ul class="dleg">${CH.map((c) => `<li><div><span class="dk"><i style="background:${c.hex}"></i>${c.long} (${c.k.toUpperCase()})</span><small>${pc(A.gmv ? A.cur.channels[c.k] / A.gmv : 0, 1)} dari GMV</small></div><b>${rp(A.cur.channels[c.k])}</b></li>`).join('')}</ul></div></section>
      ${newBoard(A, R)}
      <section class="card"><h2>Top 10 creator</h2><p class="cap">${A.per} · urut GMV</p>${legend()}<div class="tw"><table><thead><tr><th>#</th><th>Creator</th><th>GMV</th>${CH.map((c) => `<th class="num">${c.n}</th>`).join('')}<th class="num">% GMV</th>${A.prev ? '<th class="num">Bulan lalu</th>' : ''}</tr></thead><tbody>
        ${top.map((c, i) => { const p = prevMap.get(c.u.toLowerCase()); return `<tr><td>${i + 1}</td><td><b>${b(c.u)}</b>${A.prev && (!p || total(p) === 0) ? ' <span class="tag run">Baru</span>' : ''}</td>
          <td><div class="inl"><span class="num" style="min-width:84px">${rp(total(c))}</span><div class="tbar" style="display:flex">${CH.map((h) => `<i style="width:${c[h.k] / max * 100}%;background:${h.c}"></i>`).join('')}</div></div></td>
          ${CH.map((h) => `<td class="num">${rp(c[h.k])}</td>`).join('')}<td class="num">${pc(total(c) / A.gmv, 1)}</td>${A.prev ? `<td class="num">${p ? rp(total(p)) : '—'}</td>` : ''}</tr>`; }).join('') || '<tr><td colspan="8" class="empty">Belum ada creator ber-GMV.</td></tr>'}</tbody></table></div></section>
      ${movers(A, R)}
      <section class="card" id="ctable"><h2>${num(R.rows.length)} creator${info('Creator terdaftar bulan ini ditambah creator yang punya GMV atau posting di periode ini. ' + DAILY_NOTE)}</h2>
        <label class="csearch"><span class="sr">Cari creator</span><input id="cq" type="search" placeholder="Cari username…" value="${b(u.cq)}" autocomplete="off"></label><div id="ctwrap">${creatorTable()}</div></section>`;
  }
  function chartDonut(A) {
    const el = $('#chDonut');
    if (!el || !window.Chart) return;
    u.charts.donut = new Chart(el, { type: 'doughnut', data: { labels: CH.map((c) => c.long), datasets: [{ data: CH.map((c) => A.cur.channels[c.k]), backgroundColor: CH.map((c) => c.hex), borderColor: '#fff', borderWidth: 2 }] },
      options: { cutout: '72%', maintainAspectRatio: false, plugins: { legend: { display: false }, tooltip: { callbacks: { label: (c) => `${c.label}: ${rpFull(c.raw)} (${pc(c.raw / (A.gmv || 1), 1)})` } } } } });
  }

  // ---------- Produk ----------
  function pageProduk(A) {
    const list = A.cur.products, max = list[0]?.[2] || 1, all = sum(list, (p) => p[2]), before = new Map(A.prev ? A.prev.products.map((p) => [p[0], p]) : []);
    return `<section class="card"><h2>Produk</h2><p class="cap">${A.per} · ${num(list.length)} produk terjual${A.prev ? ' · perbandingan pakai rata-rata per hari' : ''}</p><div class="tw"><table>
      <thead><tr><th>#</th><th>Produk</th><th>GMV</th><th class="num">Terjual</th><th class="num">% GMV</th>${A.prev ? `<th class="num">vs ${BLN[A.prev.m]}</th>` : ''}</tr></thead><tbody>
      ${list.map((p, i) => { const q = before.get(p[0]), d = q && q[2] ? (p[2] / (A.el || 1)) / (q[2] / (A.prev.cutoff || 1)) - 1 : null;
        return `<tr><td>${i + 1}</td><td class="pname no-tr" title="${b(p[1])}">${`<span class="no-tr">${b(shortName(p[1]))}</span>`}</td><td><div class="inl"><span class="num" style="min-width:84px">${rp(p[2])}</span>${bar(p[2], max, 'var(--brand)')}</div></td><td class="num">${num(p[3])}</td><td class="num">${pc(p[2] / (all || 1), 1)}</td>
          ${A.prev ? `<td class="num ${d == null ? '' : d >= 0 ? 'up' : 'down'}">${d == null ? '<span class="tag run">Baru</span>' : signed(d)}</td>` : ''}</tr>`; }).join('') || '<tr><td colspan="6" class="empty">Belum ada data produk.</td></tr>'}</tbody></table></div></section>`;
  }

  // ---------- Konten ----------
  const videoLink = (v) => (safeUrl(v.url) ? `<a href="${b(v.url)}" target="_blank" rel="noopener noreferrer">${b(v.c)}</a>` : b(v.c));
  function pageKonten(A) {
    const k = A.cur.kpi, c = A.cur.channels;
    return `<div class="grid g4 rowgap">${kpiCard('Video (SV)', k.sv)}${kpiCard('Sesi live (LS)', k.ls)}${stat('GMV per video', rp(k.sv[1] ? c.sv / k.sv[1] : 0), `GMV video ${rp(c.sv)}`)}${stat('GMV per sesi live', rp(k.ls[1] ? c.ls / k.ls[1] : 0), `GMV live ${rp(c.ls)}`)}</div>
      <section class="card"><h2>Konten per minggu</h2><p class="cap">Jumlah konten creator terdaftar vs target minggu</p><div class="tw"><table><thead><tr><th>Minggu</th><th class="num">Video</th><th class="num">Target video</th><th class="num">Live</th><th class="num">Target live</th></tr></thead><tbody>
        ${A.cur.weeks.map((w) => `<tr><td class="nw">W${w.n} (${w.from}–${w.to})</td><td class="num">${w.from > A.el ? '—' : num(w.vid)}</td><td class="num">${w.tVid ? num(w.tVid) : '—'}</td><td class="num">${w.from > A.el ? '—' : num(w.live)}</td><td class="num">${w.tLive ? num(w.tLive) : '—'}</td></tr>`).join('') || '<tr><td colspan="5" class="empty">Belum ada data.</td></tr>'}</tbody></table></div></section>
      <div class="grid g2"><section class="card"><h2>Video terlaris</h2><p class="cap">GMV per video, diunggah di bulan ini</p><div class="tw"><table><thead><tr><th>#</th><th>Creator</th><th>Produk</th><th class="num">GMV</th></tr></thead><tbody>
        ${A.cur.videos.map((v, i) => `<tr><td>${i + 1}</td><td>${videoLink(v)}</td><td class="no-tr" title="${b(v.p)}">${b(shortName(v.p))}</td><td class="num">${rp(v.gmv)}</td></tr>`).join('') || '<tr><td colspan="4" class="empty">Belum ada data.</td></tr>'}</tbody></table></div></section>
      <section class="card"><h2>Live terlaris</h2><p class="cap">GMV per sesi live</p><div class="tw"><table><thead><tr><th>#</th><th>Creator</th><th>Tanggal</th><th class="num">Durasi</th><th class="num">GMV</th></tr></thead><tbody>
        ${A.cur.lives.map((l, i) => `<tr><td>${i + 1}</td><td>${b(l.c)}</td><td class="nw">${dm(l.d)}</td><td class="num">${hms(l.dur)}</td><td class="num">${rp(l.gmv)}</td></tr>`).join('') || '<tr><td colspan="5" class="empty">Belum ada sesi live ber-GMV yang tercatat.</td></tr>'}</tbody></table></div></section></div>`;
  }

  // ---------- Kampanye ----------
  const campaignsOf = (mo) => K.campaigns.filter((c) => c.year === mo.year && c.month === mo.m);
  function campaignStatus(c) {
    if (!c.from) return ['', 'Periode belum diisi'];
    const last = K.months[K.months.length - 1], now = last.year * 10000 + last.m * 100 + last.cutoff, base = c.year * 10000 + c.month * 100;
    return base + c.to <= now ? ['done', 'Selesai'] : base + c.from <= now ? ['run', 'Berjalan'] : ['', 'Akan datang'];
  }
  const pre = (t) => b(t).replace(/\n/g, '<br>');
  function pageKampanye(A) {
    const list = campaignsOf(A.cur), line = (label, v) => (v ? `<div class="cline"><span>${label}</span><div class="no-tr">${pre(v)}</div></div>` : '');
    return `<section class="card"><h2>Kampanye ${BULAN[A.cur.m]}</h2><p class="cap">${num(list.length)} kampanye · status per data terakhir</p><div class="grid g2">
      ${list.map((c) => { const [cls, label] = campaignStatus(c); return `<div class="card camp"><span class="tag ${cls}">${label}</span><h2 class="no-tr">${b(c.name)}</h2><p class="cap">${b(c.period || 'periode belum diisi')}${c.product ? ` · ${b(c.product)}` : ''}</p>
        ${c.detail ? `<p class="rule no-tr">${pre(c.detail)}</p>` : ''}${line('Hadiah', c.prize)}${line('Total hadiah', c.prizeTotal && /\d/.test(c.prizeTotal) ? c.prizeTotal.replace(/^(rp\.?\s*)?/i, 'Rp') : c.prizeTotal)}${line('Pengumuman', c.announce)}${line('Peserta', c.participants)}${line('Hasil', c.output)}${line('Pemenang', c.winners)}
        ${c.mechanism ? `<details class="more"><summary>Lihat mekanisme</summary><p class="no-tr">${pre(c.mechanism)}</p></details>` : ''}${c.hashtag ? `<p class="cap">${b(c.hashtag)}</p>` : ''}</div>`; }).join('') || '<p class="empty">Belum ada kampanye bulan ini.</p>'}</div></section>`;
  }

  // ---------- Peta Creator ----------
  const JAWA = ['Banten', 'DKI Jakarta', 'Jawa Barat', 'Jawa Tengah', 'DI Yogyakarta', 'Jawa Timur'];
  const MAP_LO = [226, 241, 228], MAP_HI = [16, 62, 34];
  const provGmv = (p) => p.gmvSv + p.gmvLs + (p.gmvSl || 0);
  const provRow = (name) => K.map.provinces.find((p) => p.name === name) || { name, creators: 0, sv: 0, ls: 0, gmvSv: 0, gmvLs: 0 };
  const provValue = (p) => (u.mapMode === 'n' ? p.creators : provGmv(p));
  const shade = (t) => `rgb(${MAP_LO.map((a, i) => Math.round(a + (MAP_HI[i] - a) * t)).join(',')})`;
  function pagePeta() {
    if (!K.map) return '<section class="card"><h2>Data peta belum tersedia</h2><p class="cap">Coba lagi beberapa saat lagi.</p></section>';
    const m = K.map, mapped = m.totals.creators - m.unknown, outside = sum(m.provinces.filter((p) => !JAWA.includes(p.name)), (p) => p.creators);
    const rows = [...m.provinces].sort((a, c) => provValue(c) - provValue(a)), max = Math.max(...rows.map(provValue), 1);
    const color = (v) => (v > 0 ? shade(Math.log(1 + v) / Math.log(1 + max)) : '#e9e9ec');
    const label = u.mapMode === 'n' ? 'creator' : 'GMV', fmt = (v) => (u.mapMode === 'n' ? num(v) : rp(v));
    const paths = GEO ? GEO.provinces.map((g) => { const p = provRow(g.n); return `<path d="${g.d}" fill="${color(provValue(p))}" data-p="${b(g.n)}"><title>${b(g.n)}: ${num(p.creators)} creator · GMV ${rp(provGmv(p))}</title></path>`; }).join('') : '';
    const labels = GEO ? GEO.provinces.filter((g) => JAWA.includes(g.n)).map((g) => `<text x="${g.c[0]}" y="${g.c[1]}">${fmt(provValue(provRow(g.n)))}</text>`).join('') : '';
    return `<div class="grid g4 rowgap">${stat('Total creator', num(m.totals.creators), `${num(m.totals.sv)} SV · ${num(m.totals.ls)} LS`)}${stat('Creator terpetakan', num(mapped), `${num(m.unknown)} ${m.roster ? 'provinsi belum tercatat' : 'alamat belum terbaca'}`)}${stat('Provinsi', num(m.provinces.length), 'dari 38 provinsi')}${stat('Di luar Pulau Jawa', num(outside), `${pc(mapped ? outside / mapped : 0)} creator terpetakan`)}</div>
      <section class="card"><div class="maphead"><div><h2>Sebaran creator per provinsi</h2><p class="cap">${m.roster ? 'Semua creator yang bergabung, data kumulatif.' : 'Creator dengan produk sudah diterima.'} Makin gelap = makin banyak ${label}. Arahkan kursor atau ketuk provinsi untuk angka. Alamat tidak ditampilkan.</p></div>
        <div class="chips"><button type="button" class="chip ${u.mapMode === 'n' ? 'on' : ''}" data-mm="n">Jumlah creator</button><button type="button" class="chip ${u.mapMode === 'gmv' ? 'on' : ''}" data-mm="gmv">GMV</button></div></div>
        ${GEO ? `<div class="mapwrap" id="mapwrap"><svg viewBox="${GEO.viewBox.join(' ')}" role="img" aria-label="Peta sebaran creator ${BRAND} per provinsi">${paths}</svg><div class="tip" id="tip" hidden></div></div>
        <div class="scale"><span>${u.mapMode === 'n' ? '1' : 'Rp1'}</span><i></i><span>${fmt(max)}</span><span class="none"><i></i>belum ada</span></div>
        <h3>Perbesaran Pulau Jawa</h3><div class="mapwrap jawa"><svg viewBox="${GEO.jawa.join(' ')}" role="img" aria-label="Perbesaran peta Pulau Jawa">${paths}${labels}</svg></div>
        <p class="note">Batas provinsi: <a href="https://github.com/denyherianto/indonesia-geojson-topojson-maps-with-38-provinces" target="_blank" rel="noopener noreferrer">Indonesia GeoJSON &amp; TopoJSON Maps (38 Provinces)</a>, CC BY 4.0, disederhanakan.</p>` : '<p class="empty">Peta gagal dimuat. Tabel di bawah tetap lengkap.</p>'}</section>
      <section class="card"><h2>Per provinsi</h2><p class="cap">Urut ${label}</p><div class="tw"><table><thead><tr><th>#</th><th>Provinsi</th><th class="num">Creator</th><th class="num">Creator SV</th><th class="num">Creator LS</th><th class="num">GMV</th></tr></thead><tbody>
        ${rows.map((p, i) => `<tr><td>${i + 1}</td><td>${b(p.name)}</td><td class="num">${num(p.creators)}</td><td class="num">${num(p.sv)}</td><td class="num">${num(p.ls)}</td><td class="num">${rp(provGmv(p))}</td></tr>`).join('')}</tbody></table></div></section>`;
  }
  function bindMap() {
    const wrap = $('#mapwrap'), tip = $('#tip');
    if (!wrap) return;
    const show = (e) => {
      const path = e.target.closest('path');
      if (!path) { tip.hidden = true; return; }
      const p = provRow(path.dataset.p), box = wrap.getBoundingClientRect();
      tip.innerHTML = `<b>${b(p.name)}</b><br>${num(p.creators)} creator<br>GMV ${rp(provGmv(p))}`;
      tip.style.left = Math.max(80, Math.min(box.width - 80, e.clientX - box.left)) + 'px';
      tip.style.top = e.clientY - box.top + 'px';
      tip.hidden = false;
    };
    wrap.addEventListener('pointermove', show);
    wrap.addEventListener('click', show);
    wrap.addEventListener('pointerleave', () => { tip.hidden = true; });
  }

  // ---------- Proyeksi & Plan (meniru halaman internal; user 4 Des 2026) ----------
  // 1) Landing: GMV akhir bulan kalau laju sekarang berlanjut (pace rata-rata, dan pace 7 hari terakhir dari data harian).
  // 2) Plan bulan depan: selisih ke target dan creator yang didorong. Potensi = estimasi dari pola konten vs GMV creator itu
  //    sendiri dikali asumsi realisasi (25/50/75%), bukan janji. Target bulan depan default = target bulan ini.
  const PLAN_FK = [0.25, 0.5, 0.75];
  const PLAN_TYPE = { reaktif: 'Aktifkan lagi', efisien: 'Naikkan posting', coaching: 'Coaching konten' };
  const median = (a) => { if (!a.length) return 0; const s = a.slice().sort((x, y) => x - y), m = s.length >> 1; return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2; };
  const quantile = (a, q) => { if (!a.length) return 0; const t = a.slice().sort((x, y) => x - y), k = (t.length - 1) * q, f = Math.floor(k); return t[f] + (t[Math.min(t.length - 1, f + 1)] - t[f]) * (k - f); };
  // creator bulan itu: GMV total + jumlah konten (video + live); konten null = rincian konten tidak terbaca (tidak dipetakan)
  const planRows = (mo) => mo.creators.map((c) => ({ u: c[0], gmv: c[1] + c[2] + c[3], konten: c[4] ?? null }));
  function segmentRows(rows) {
    const known = rows.filter((r) => r.konten != null);
    const xs = known.filter((r) => r.konten > 0).map((r) => r.konten), ys = known.filter((r) => r.gmv > 0).map((r) => r.gmv);
    if (!xs.length || !ys.length) return null;
    const gp = known.filter((r) => r.konten > 0 && r.gmv > 0).map((r) => r.gmv / r.konten);
    return { xT: median(xs), yT: median(ys), medGpk: median(gp) };
  }
  // format angka halaman Proyeksi & Plan = format INT (1 desimal untuk %, rb/jt), supaya angka yang tampil sama persis
  const nf1 = new Intl.NumberFormat('id-ID', { maximumFractionDigits: 1 });
  const pcI = (x) => (x == null || !isFinite(x) ? '—' : nf1.format(x * 100) + '%');
  const rpI = (x) => { const a = Math.abs(x || 0), s = x < 0 ? '-' : '', en = LANG === 'en';
    return a >= 1e9 ? `${s}Rp${nf1.format(a / 1e9)}${en ? 'B' : ' M'}` : a >= 1e6 ? `${s}Rp${nf1.format(a / 1e6)}${en ? 'M' : ' jt'}`
      : a >= 1e3 ? `${s}Rp${nf1.format(a / 1e3)}${en ? 'k' : ' rb'}` : `${s}Rp${num(Math.round(a))}`; };
  const plink = (name) => `<button type="button" class="cpick" data-pc="${b(name)}">${b(name)}</button>`;
  function pagePlan(A) {
    const rp = rpI, pc = pcI;
    const { cur, el, full, gmv } = A, dim = cur.days, M = A.M, nm = BULAN[cur.m];
    const tIn = u.tgt[cur.key] > 0 ? u.tgt[cur.key] * 1e6 : null, tG = tIn || A.target || null;  // target manual per bulan (sama dengan INT)
    u.planChart = null;
    if (!el || !cur.creators.length) return '<section class="card"><h2>Belum ada data untuk diproyeksikan</h2><p class="cap">Pilih bulan lain.</p></section>';
    const remain = dim - el, scale = full ? 1 : dim / el;
    const daily = dayRows(cur).length ? dayRows(cur).map((t) => t[0] + t[1] + t[2]) : null;
    const avg = gmv / el, recent = daily && el >= 7 ? sum(daily.slice(el - 7, el)) / 7 : null;
    const landAvg = full ? gmv : gmv + avg * remain, landRecent = !full && recent != null ? gmv + recent * remain : null;
    const need = tG && remain > 0 ? Math.max(0, tG - gmv) / remain : null;
    const needFull = tG ? tG / dim : null;  // pace dari tanggal 1 supaya tepat target

    // ---- 1) landing bulan ini ----
    const card = (lab, val, sub, ratio, pace) => `<div class="card stat"><div class="k">${lab}</div><div class="v">${val}</div>${ratio != null ? `<div>${statusTag(ratio)}</div>` : ''}${pace ? `<div class="k"><b>${pace}</b></div>` : ''}<div class="k">${sub || ''}</div></div>`;
    const cards = [
      card(full ? 'Realisasi akhir bulan' : `Realisasi s.d. ${el} ${M}`, rpFull(gmv), tG ? `Target bulan ${rpFull(tG)}` : 'Belum ada target GMV bulan ini', tG ? gmv / tG : null, `Pace aktual ${rpFull(avg)} per hari`),
      !full && card('Landing: pace rata-rata', rpFull(landAvg), `${rpFull(avg)} per hari × ${dim} hari`, tG ? landAvg / tG : null),
      landRecent != null && card('Landing: pace 7 hari terakhir', rpFull(landRecent), `${rpFull(recent)} per hari (7 hari terakhir)`, tG ? landRecent / tG : null),
      full && card('Pace rata-rata harian', rpFull(avg), `per hari · ${rpFull(gmv)} ÷ ${dim} hari`, null),
      full && recent != null && card('Pace 7 hari terakhir', rpFull(recent), `per hari (${dim - 6}–${dim} ${M})`, null),
      full && needFull && card('Pace yang dibutuhkan', rpFull(needFull), `per hari untuk target · aktual ${pc(avg / needFull)} dari itu`, avg / needFull),
      need != null && card('GMV harian yang dibutuhkan', rpFull(need), `${remain} hari tersisa${avg > 0 ? ` · ${num(need / avg, 1)}× rata-rata sekarang` : ''}`, null),
    ].filter(Boolean);
    const gapTxt = !full && tG ? `Kalau laju sekarang berlanjut, ${nm} mendarat di ${rpFull(landAvg)} (${pc(landAvg / tG)} dari target)${landAvg >= tG ? ', sudah di atas target.' : `, kurang ${rpFull(tG - landAvg)}.`}` : '';
    const kpiRows = [['Video (SV)', cur.kpi.sv], ['Sesi live (LS)', cur.kpi.ls]].filter(([, [, a]]) => a != null)
      .map(([n, [t, a]]) => { const land = a * scale; return `<tr><td>${n}</td><td class="num">${num(a)}</td><td class="num">${t ? num(t) : '—'}</td><td class="num">${num(Math.round(land))}</td><td>${t ? statusTag(land / t) : '<span class="empty">Belum ada target</span>'}</td></tr>`; }).join('');
    const land = `<section class="card"><h2>Proyeksi landing ${nm} ${cur.year}${info('Landing = perkiraan GMV di akhir bulan. Pace rata-rata = GMV per hari sejauh ini × jumlah hari bulan. Pace 7 hari terakhir memakai rata-rata 7 hari terbaru (data harian), jadi lebih peka terhadap tren terbaru. Ini perkiraan linear, bukan jaminan.')}</h2>
      <p class="cap">${full ? `Bulan sudah selesai (1–${dim} ${M}).` : `Data s.d. ${el} ${M}, sisa ${remain} hari.`} ${gapTxt}</p>
      <div class="grid g${cards.length > 2 ? 4 : 2} rowgap">${cards.join('')}</div>
      <div class="chart"><canvas id="chPlan" aria-label="GMV kumulatif, proyeksi, dan target"></canvas></div>
      ${kpiRows ? `<div class="tw" style="margin-top:16px"><table><thead><tr><th>KPI konten</th><th class="num">Realisasi</th><th class="num">Target bulan</th><th class="num">${full ? 'Akhir bulan' : 'Landing'}</th><th>Status landing</th></tr></thead><tbody>${kpiRows}</tbody></table></div>` : ''}</section>`;

    // ---- 2) plan bulan depan ----
    const nName = `${nm} ${cur.year}`, nDim = dim;  // plan = bulan yang dipilih (sama dengan INT)
    const fk = u.fk, nTarget = tG;
    const base = landAvg, gap = nTarget ? Math.max(0, nTarget - base) : null;
    const rows = planRows(cur), seg = segmentRows(rows);
    const prevMap = A.prev && !A.prev.broken ? new Map(planRows(A.prev).map((r) => [r.u.toLowerCase(), r])) : null;
    const p75 = seg ? quantile(rows.filter((r) => r.gmv > 0).map((r) => r.gmv), 0.75) * scale : 0;  // batas wajar: level creator papan atas
    const inRoster = new Set(rows.map((r) => r.u.toLowerCase())), cands = [];
    if (seg) for (const r of rows) {
      if (r.konten == null) continue;
      const gM = r.gmv * scale, kM = r.konten * scale, old = prevMap && prevMap.get(r.u.toLowerCase()), oldG = old ? old.gmv : 0;
      let type, up, goal, act;
      if (oldG > 0 && gM < 0.5 * oldG) {
        type = 'reaktif'; up = (oldG - gM) * fk; goal = oldG;
        act = `Hubungi dan aktifkan lagi: ${rp(oldG)} bulan lalu, ${rp(gM)} bulan ini.`;
      } else if (r.konten > 0 && r.gmv / r.konten < seg.medGpk) {
        type = 'coaching'; goal = Math.min(gM + (seg.medGpk - r.gmv / r.konten) * kM, Math.max(gM, p75)); up = (goal - gM) * fk;
        act = `Coaching konten dan pilihan produk: ${num(Math.round(kM))} konten sebulan, GMV per konten ${rp(r.gmv / r.konten)} (median ${rp(seg.medGpk)}).`;
      } else if (r.konten < seg.xT && r.gmv > 0) {
        const g = r.konten > 0 ? r.gmv / r.konten : seg.medGpk;
        type = 'efisien'; goal = Math.min(gM + (seg.xT - r.konten) * scale * g, Math.max(gM, p75)); up = (goal - gM) * fk;
        act = `Naikkan posting dari ${num(Math.round(kM))} ke ${num(Math.round(seg.xT * scale))} konten sebulan.`;
      } else continue;
      if (up > 0) cands.push({ u: r.u, type, up, goal, act, gM, kM });
    }
    if (seg && prevMap) for (const [key, o] of prevMap) {  // ber-GMV bulan lalu tapi tidak ada di roster bulan ini
      if (inRoster.has(key) || !(o.gmv > 0)) continue;
      cands.push({ u: o.u, type: 'reaktif', up: o.gmv * fk, goal: o.gmv, gM: 0, kM: 0, out: true, act: `Tidak di roster ${nm}: ${rp(o.gmv)} bulan lalu. Masukkan kembali dan aktifkan.` });
    }
    cands.sort((a, c) => c.up - a.up);
    const potTotal = sum(cands, (c) => c.up);
    let picks = [], cum = 0;
    if (gap > 0) { for (const c of cands) { if (cum >= gap) break; picks.push(c); cum += c.up; } } else picks = cands.slice(0, 10);
    const short = gap > 0 ? Math.max(0, gap - potTotal) : 0, medG = seg ? seg.yT * scale : null, newN = short > 0 && medG ? Math.ceil(short / (medG * fk)) : 0;
    const top3 = A.cr.slice(0, 3), top3Share = gmv ? sum(top3, total) / gmv : 0, berGmv = A.cr.length;
    const needCreators = nTarget && berGmv && gmv > 0 ? Math.ceil(nTarget / (gmv * scale / berGmv)) : null;
    const sumCards = [
      card(`Target ${nName}`, nTarget ? rpFull(nTarget) : '—', tIn ? 'Diisi manual' : tG ? 'Target bulan dari sheet' : 'Isi target di kotak atas', null),
      card(`Dasar (landing ${nm})`, rpFull(base), full ? 'Realisasi bulan itu' : 'Pace rata-rata', null),
      nTarget && card('Selisih yang harus ditambah', gap > 0 ? rpFull(gap) : 'Sudah di atas target', base > 0 && gap > 0 ? `+${pc(gap / base)} dari dasar` : 'Fokus pertahankan', null),
      nTarget && card('Ritme per minggu', rpFull(nTarget / nDim * 7), `${rpFull(nTarget / nDim)} per hari · ${nDim} hari`, null),
    ].filter(Boolean);
    const SHOWN = 30;
    let run = 0;
    const rowsH = picks.slice(0, SHOWN).map((c, k) => { run += c.up; return `<tr><td>${k + 1}</td><td>${plink(c.u)}<br><span class="tag">${PLAN_TYPE[c.type]}</span>${c.out ? ' <span class="empty">(tidak di roster)</span>' : ''}</td>
      <td style="min-width:240px">${c.act}</td><td class="num">${c.out ? '—' : num(Math.round(c.kM))}</td><td class="num">${rpFull(c.gM)}</td><td class="num">${rpFull(c.goal)}</td><td class="num"><b>+${rpFull(c.up)}</b></td><td class="num">${gap > 0 ? pc(Math.min(1, run / gap)) : '—'}</td></tr>`; }).join('');
    const verdict = !nTarget ? 'Isi target bulan depan di kotak atas untuk melihat creator yang perlu didorong.'
      : gap === 0 ? `Landing ${nm} sudah di atas target ${nName}. Prioritas: jaga creator utama dan dorong yang masih punya ruang tumbuh.`
      : !seg ? 'Belum cukup creator yang posting dan ber-GMV untuk menyusun rekomendasi.'
      : picks.length && cum >= gap ? `${num(picks.length)} creator di bawah ini cukup untuk menutup selisih ${rpFull(gap)} (dengan asumsi ${fk * 100}% dari potensi tercapai).`
      : `Seluruh potensi creator yang ada (${num(cands.length)} creator, ${rpFull(potTotal)}) belum menutup selisih ${rpFull(gap)}. Masih kurang ${rpFull(short)}${newN ? `, setara ± ${num(newN)} creator baru ber-GMV` : ''}.`;
    const def = A.target ? Math.round(A.target / 1e5) / 10 : '';
    const inputs = `<div class="pform"><label><span class="k">Target ${nName} (Rp juta)</span><input id="ptgt" type="number" min="0" step="0.1" inputmode="decimal" placeholder="${def || 'isi target'}" value="${u.tgt[cur.key] > 0 ? u.tgt[cur.key] : ''}"></label>
      <div><span class="k">Asumsi realisasi</span><div class="chips" role="group" aria-label="Asumsi realisasi">${PLAN_FK.map((v) => `<button type="button" class="chip ${fk === v ? 'on' : ''}" data-fk="${v}" aria-pressed="${fk === v}">${v * 100}%</button>`).join('')}</div></div>
      <p class="cap">Kosong = pakai target ${nName} dari sheet${def ? ` (${rp(A.target)})` : ''}. Asumsi = berapa persen dari potensi creator yang dianggap tercapai.</p></div>`;
    const plan = `<section class="card"><h2>Plan ${nName}: siapa yang di-push${info('Potensi tiap creator dihitung dari pola konten dan GMV-nya sendiri: (1) Aktifkan lagi = GMV bulan lalu yang hilang; (2) Naikkan posting = tambah konten sampai median creator aktif, dengan GMV per konten miliknya; (3) Coaching = naikkan GMV per konten ke median. Semua dikalikan asumsi realisasi. Ini estimasi untuk prioritas, bukan target resmi.')}</h2>
      ${inputs}<p class="cap">${verdict}</p>
      <div class="grid g${sumCards.length > 2 ? 4 : 2} rowgap">${sumCards.join('')}</div>
      ${picks.length ? `<div class="tw"><table><thead><tr><th>#</th><th>Creator</th><th>Langkah</th><th class="num">Konten/bln (setara)</th><th class="num">GMV/bln (setara)</th><th class="num">Target dorongan</th><th class="num">Kontribusi ke plan</th><th class="num">Kumulatif</th></tr></thead><tbody>${rowsH}</tbody></table></div>
      <p class="note">Konten dan GMV "setara" = angka ${nm}${full ? '' : ` dikali ${dim}/${el} (diproyeksikan ke sebulan penuh)`}. Kontribusi ke plan = potensi × asumsi ${fk * 100}%. Kumulatif = porsi selisih yang tertutup sampai baris itu. Target dorongan dibatasi sampai level creator papan atas (persentil 75).${picks.length > SHOWN ? ` Ada ${num(picks.length - SHOWN)} creator lain dengan total kontribusi ${rpFull(sum(picks.slice(SHOWN), (c) => c.up))}.` : ''}</p>` : ''}
      <div class="grid g2" style="margin-top:20px">
        <div><h3>Jaga creator utama</h3><p class="cap">3 creator teratas menyumbang ${pc(top3Share)} dari GMV ${nm}${top3Share >= 0.4 ? ', konsentrasinya tinggi: kalau salah satu berhenti, target bulan depan ikut goyah.' : '.'}</p>
          <ol class="mvl">${top3.map((c, i) => `<li><span class="no">${i + 1}</span><div class="mvn">${plink(c.u)}</div><b>${rp(total(c) * scale)}</b></li>`).join('')}</ol></div>
        <div><h3>Kebutuhan creator aktif</h3><p class="cap">${needCreators ? `Dengan rata-rata ${rp(gmv * scale / berGmv)} per creator ber-GMV (sekarang ${num(berGmv)} creator), target ${nName} butuh ± ${num(needCreators)} creator ber-GMV.` : 'Belum bisa dihitung.'}</p>
          ${cur.kpi.creator[0] ? `<p class="cap">Target akuisisi creator: ${num(cur.kpi.creator[0])}${cur.kpi.creator[1] == null ? '' : `, tercapai ${num(cur.kpi.creator[1])}`}.</p>` : ''}</div></div></section>`;
    u.planChart = { daily, el, dim, landAvg, landRecent, tG, full };
    return land + planNeeds(A, nTarget, nName) + plan + planForecast(A);
  }
  // ---- kebutuhan untuk capai target (meniru INT; user 23 Des 2026). Rasio dari realisasi bulan yang dipilih.
  //      Data external tidak memuat durasi live dan jumlah semua video ber-GMV, jadi baris jam LS & video convert tidak ada.
  function planNeeds(A, T, label, bare) {
    const rp = rpI, pc = pcI, { cur, gmv } = A;
    if (!T || !(gmv > 0)) return '';
    const ch = cur.channels, share = (x) => x / gmv, ceil = (x) => (isFinite(x) && x > 0 ? Math.ceil(x) : null);
    const ls = ch.ls, sv = ch.sv, sl = ch.sl, ber = A.cr.length, posting = cur.posting || 0;
    const conv = cur.nConv || 0, newV = cur.nVid, sess = cur.nLive;
    // durasi live per hari dari data harian (sama dengan INT): content[u] = [hari, video, live, menit], creators[u] = [hari, ls, sv, sl]
    let dur = 0; const buckets = [[0, 60], [60, 120], [120, 180], [180, 1e9]].map(([a, c]) => ({ a, b: c, n: 0, g: 0 }));
    const dc = (cur.daily && cur.daily.content) || {}, dg = (cur.daily && cur.daily.creators) || {};
    for (const [usr, rows] of Object.entries(dc)) {
      const gm = new Map((dg[usr] || []).map(([d, ...v]) => [d, v]));
      for (const [d, , lv, mn] of rows) {
        if (!lv) continue;
        dur += mn || 0;
        const per = (mn || 0) / lv, gd = gm.get(d), bk = buckets.find((x) => per >= x.a && per < x.b);
        if (bk && mn) { bk.n += lv; bk.g += gd ? gd[0] : 0; }
      }
    }
    const svT = T * share(sv), lsT = T * share(ls), slT = T * share(sl);
    const gpc = conv ? sv / conv : null, rate = conv && newV ? Math.min(1, conv / newV) : null;
    const needConv = gpc ? ceil(svT / gpc) : null, needNew = needConv && rate ? ceil(needConv / rate) : null;
    const gpb = ber ? gmv / ber : null, needBer = gpb ? ceil(T / gpb) : null;
    const ppb = ber ? posting / ber : null, needPost = needBer && ppb ? ceil(needBer * ppb) : null;
    const gps = sess ? ls / sess : null, gph = dur ? ls / (dur / 60) : null;
    const best = buckets.filter((x) => x.n >= 5).sort((x, y) => y.g / y.n - x.g / x.n)[0];
    const bLabel = (x) => (x.b > 1e8 ? '≥ 3 jam' : `${x.a / 60}–${x.b / 60} jam`);
    const vs = (x) => (x ? ` · target sheet ${num(x)}` : '');
    const row = (k, v, how) => `<tr><td>${k}</td><td class="num"><b>${v == null ? '—' : typeof v === 'number' ? num(v) : v}</b></td><td>${how}</td></tr>`;
    const rows = [
      row('GMV SV yang dibutuhkan', rpFull(svT), `${pc(share(sv))} dari target (porsi SV ${BULAN[cur.m]} ${cur.year})`),
      row('Video SV yang convert (ber-GMV)', needConv, gpc ? `${rpFull(svT)} ÷ ${rp(gpc)} per video ber-GMV (${num(conv)} video ber-GMV)` : 'Belum ada video ber-GMV di bulan ini'),
      row('Video SV baru yang harus diposting', needNew, rate ? `${pc(rate)} video baru convert (${num(conv)} dari ${num(newV)})${vs(cur.kpi.sv[0])}` : 'Jumlah video baru belum terbaca'),
      row('Creator ber-GMV', needBer, gpb ? `${rp(gpb)} per creator ber-GMV (sekarang ${num(ber)})` : '—'),
      row('Creator aktif posting', needPost, ppb ? `${num(posting)} posting : ${num(ber)} ber-GMV${vs(cur.kpi.creator[0])}` : '—'),
      row('GMV LS yang dibutuhkan', rpFull(lsT), `${pc(share(ls))} dari target`),
      row('Sesi LS', gps ? ceil(lsT / gps) : null, gps ? `${rp(gps)} per sesi (${num(sess)} sesi)${vs(cur.kpi.ls[0])}` : 'Jumlah sesi belum terbaca'),
      row('Jam LS yang harus di-generate', gph ? ceil(lsT / gph) : null, gph ? `${rp(gph)} per jam live (${num(Math.round(dur / 60))} jam)` : 'Durasi live belum terbaca'),
      row('Durasi terbaik per sesi', best ? bLabel(best) : null, best ? `GMV ${rp(best.g / best.n)} per sesi (${num(best.n)} sesi); rata-rata sekarang ${sess && dur ? num(Math.round(dur / sess)) + ' menit' : '—'} per sesi` : 'Belum cukup sesi ber-durasi'),
      ...(slT > 0 ? [row('GMV Sharelink', rpFull(slT), `${pc(share(sl))} dari target`)] : []),
    ].join('');
    const table = `<div class="tw"><table><thead><tr><th>Kebutuhan</th><th class="num">Jumlah</th><th>Dasar hitungan</th></tr></thead><tbody>${rows}</tbody></table></div>`;
    if (bare) return table;
    return `<section class="card"><h2>Kebutuhan untuk capai target ${label} (${rpFull(T)})${info('Dihitung dari rasio realisasi bulan ini: porsi GMV per channel, GMV per video ber-GMV, persen video baru yang convert, GMV per creator, GMV LS per sesi dan per jam. Durasi terbaik = kelompok durasi sesi dengan GMV per sesi tertinggi (minimal 5 sesi). Perkiraan, bukan janji.')}</h2>${table}</section>`;
  }
  // ---- proyeksi bulan depan dari histori bulanan (meniru INT). Bulan berjalan = landing pace rata-rata.
  function monthValue(m) {
    const g = m.kpi.gmv[1], el = m.cutoff || 0;
    if (!el || !(g > 0)) return null;
    return { m, gmv: el >= m.days ? g : g * m.days / el, est: el < m.days };
  }
  function planForecast(A) {
    const rp = rpI, pc = pcI;
    const i = u.mi, cur = A.cur, basis = u.fb === 1 ? 1 : 3;
    const nY = cur.m === 12 ? cur.year + 1 : cur.year, nM = cur.m % 12 + 1, nKey = `${nY}-${String(nM).padStart(2, '0')}`, nName = `${BULAN[nM]} ${nY}`, nDim = new Date(nY, nM, 0).getDate();
    const hist = K.months.slice(0, i + 1).map(monthValue).filter(Boolean).slice(-basis - 1), use = hist.slice(-basis), ys = use.map((h) => h.gmv), last = ys[ys.length - 1];
    const clamp = (g) => Math.max(-0.5, Math.min(0.5, g)), sgn = (g) => (g >= 0 ? '+' : '');
    const methods = [];
    if (ys.length) {
      if (basis === 1) {
        const prev = hist.length > 1 ? hist[hist.length - 2].gmv : null, g = prev ? clamp(last / prev - 1) : null;
        methods.push({ k: 'Naive (sama dengan bulan ini)', v: last });
        if (g != null) methods.push({ k: `Naive + pertumbuhan MoM (${sgn(g)}${pc(g)})`, v: last * (1 + g), main: true }); else methods[0].main = true;
      } else {
        const n = ys.length, xs = ys.map((_, k) => k), mx = sum(xs) / n, my = sum(ys) / n;
        const bb = n > 1 ? sum(xs.map((x, k) => (x - mx) * (ys[k] - my))) / sum(xs.map((x) => (x - mx) ** 2)) : 0;
        const lin = Math.max(0, my + bb * (n - mx)), wts = ys.map((_, k) => k + 1), wma = sum(ys.map((y, k) => y * wts[k])) / sum(wts);
        const gs = ys.slice(1).map((y, k) => clamp(y / ys[k] - 1)), ag = gs.length ? sum(gs) / gs.length : 0;
        methods.push({ k: 'Tren linear', v: lin }, { k: 'Rata-rata bergerak tertimbang (1-2-3)', v: wma },
          { k: `Pertumbuhan rata-rata (${sgn(ag)}${pc(ag)}/bulan)`, v: last * (1 + ag) }, { k: 'Gabungan tren + WMA (utama)', v: (lin + wma) / 2, main: true });
      }
    }
    const main = methods.find((x) => x.main), nxt = K.months.find((m) => m.key === nKey);
    const nIn = u.ntgt[nKey] > 0 ? u.ntgt[nKey] * 1e6 : null, shT = nxt && nxt.kpi.gmv[0], nT = nIn || shT || null;
    const card = (lab, val, sub, ratio) => `<div class="card stat"><div class="k">${lab}</div><div class="v">${val}</div>${ratio != null ? `<div>${statusTag(ratio)}</div>` : ''}<div class="k">${sub || ''}</div></div>`;
    const chips = [[1, '1 bulan terakhir'], [3, '3 bulan terakhir']].map(([v, t]) => `<button type="button" class="chip ${basis === v ? 'on' : ''}" data-fb="${v}" aria-pressed="${basis === v}">${t}</button>`).join('');
    const inputs = `<div class="pform"><div><span class="k">Basis histori</span><div class="chips" role="group" aria-label="Basis histori">${chips}</div></div>
      <label><span class="k">Target ${nName} (Rp juta)</span><input id="pntgt" data-key="${nKey}" type="number" min="0" step="0.1" inputmode="decimal" placeholder="${shT ? Math.round(shT / 1e5) / 10 : 'isi target'}" value="${nIn ? nIn / 1e6 : ''}"></label>
      <p class="cap">${shT ? `Kosong = target sheet (${rp(shT)}).` : 'Isi target untuk menghitung kebutuhan SV, LS dan creator.'}</p></div>`;
    const short = basis === 3 && use.length && use.length < 3 ? `<p class="cap">Baru ada ${use.length} bulan data, jadi dihitung dari ${use.length} bulan.</p>` : '';
    u.fcChart = main ? { labels: [...hist.map((h) => BLN[h.m.m]), BLN[nM]], hist: hist.map((h) => h.gmv), tg: hist.map((h) => h.m.kpi.gmv[0] || null), v: main.v, nT } : null;
    return `<section class="card"><h2>Proyeksi bulan depan: ${nName}${info('Perkiraan GMV bulan depan dari histori bulanan. Bulan berjalan dihitung dengan landing pace rata-rata. Basis 1 bulan: naive (sama dengan bulan ini) dan naive + pertumbuhan bulan ke bulan. Basis 3 bulan: tren linear, rata-rata bergerak tertimbang dan pertumbuhan rata-rata; angka utama = rata-rata tren linear dan WMA. Pertumbuhan dibatasi ±50% per bulan. Perkiraan, bukan janji.')}</h2>
      ${inputs}${short}
      ${!main ? '<p class="cap">Belum ada histori bulanan yang cukup.</p>' : `
      <div class="grid g4 rowgap">${card(`Proyeksi GMV ${nName}`, rpFull(main.v), b(main.k), nT ? main.v / nT : null)}
        ${card(`Target ${nName}`, nT ? rpFull(nT) : '—', nIn ? 'Diisi manual' : nT ? 'Dari sheet' : 'Isi target di kotak atas', null)}
        ${card('Perkiraan achievement', nT ? pc(main.v / nT) : '—', nT ? (main.v >= nT ? `lebih ${rpFull(main.v - nT)}` : `kurang ${rpFull(nT - main.v)}`) : '', null)}
        ${card('Pace harian yang dibutuhkan', nT ? rpFull(nT / nDim) : '—', nT ? `proyeksi ${rpFull(main.v / nDim)} per hari · ${nDim} hari` : '', null)}</div>
      <div class="tw" style="margin-top:12px"><table><thead><tr><th>Metode</th><th class="num">Proyeksi GMV</th><th class="num">vs target</th></tr></thead><tbody>
        ${methods.map((x) => `<tr><td>${x.main ? `<b>${b(x.k)}</b>` : b(x.k)}</td><td class="num">${rpFull(x.v)}</td><td class="num">${nT ? pc(x.v / nT) : '—'}</td></tr>`).join('')}</tbody></table></div>
      <div class="chart" style="margin-top:12px"><canvas id="chFc" aria-label="GMV bulanan dan proyeksi bulan depan"></canvas></div>
      ${nT ? `<h3 style="margin-top:18px">Kebutuhan untuk capai target ${nName} (${rpFull(nT)})</h3><p class="cap">Memakai rasio realisasi ${BULAN[cur.m]} (porsi channel, GMV per video/sesi/creator).</p>${planNeeds(A, nT, nName, true)}` : ''}
      <p class="cap">Histori: ${hist.map((h) => `${BLN[h.m.m]} ${rp(h.gmv)}${h.est ? ' (landing)' : ''}`).join(' · ')}</p>`}</section>`;
  }
  function chartFc() {
    const el = $('#chFc'), F = u.fcChart;
    if (!el || !window.Chart || !F) return;
    const ds = [{ label: trText('GMV bulanan'), data: [...F.hist, null], backgroundColor: '#000' }, { label: trText('Proyeksi'), data: [...F.hist.map(() => null), F.v], backgroundColor: CH[1].hex }];
    if (F.nT) ds.push({ type: 'line', label: trText('Target'), data: [...F.tg, F.nT], borderColor: '#888', backgroundColor: '#888', borderDash: [6, 4], pointRadius: 3 });
    u.charts.fc = new Chart(el, { type: 'bar', data: { labels: F.labels, datasets: ds }, options: { maintainAspectRatio: false,
      plugins: { legend: { display: true, position: 'bottom', labels: { usePointStyle: true, boxWidth: 8 } }, tooltip: { callbacks: { label: (x) => ` ${x.dataset.label}: ${rpFull(x.parsed.y)}` } } },
      scales: { x: { stacked: true, grid: { display: false } }, y: { min: 0, grid: { color: '#eee' }, ticks: { callback: (v) => rp(v) } } } } });
  }
  function chartPlan(A) {
    const el = $('#chPlan'), P = u.planChart;
    if (!el || !window.Chart || !P) return;
    const pts = P.daily ? P.daily.slice(0, P.el).map((v, k) => [k + 1, v]) : A.weeks.map((w) => [Math.min(w.to, P.el), w.gmv]);
    let c = 0;
    const act = [{ x: 0, y: 0 }, ...pts.map(([d, v]) => ({ x: d, y: (c += v) }))], last = act[act.length - 1];
    const ds = [{ label: trText('Realisasi kumulatif'), data: act, borderColor: '#000', backgroundColor: '#000', borderWidth: 2.5, pointRadius: 0 },
      ...(P.full ? [] : [{ label: trText('Proyeksi pace rata-rata'), data: [last, { x: P.dim, y: P.landAvg }], borderColor: CH[1].hex, borderDash: [6, 4], borderWidth: 2, pointRadius: [0, 4] }])];
    if (P.full && P.tG) ds.push({ label: trText('Pace yang dibutuhkan'), data: [{ x: 0, y: 0 }, { x: P.dim, y: P.tG }], borderColor: CH[1].hex, borderDash: [6, 4], borderWidth: 2, pointRadius: 0 });
    if (P.landRecent != null) ds.push({ label: trText('Proyeksi pace 7 hari terakhir'), data: [last, { x: P.dim, y: P.landRecent }], borderColor: CH[2].hex, borderDash: [2, 4], borderWidth: 2, pointRadius: [0, 4] });
    if (P.tG) ds.push({ label: trText('Target bulan'), data: [{ x: 0, y: P.tG }, { x: P.dim, y: P.tG }], borderColor: '#888', borderDash: [8, 4], borderWidth: 1.5, pointRadius: 0 });
    u.charts.plan = new Chart(el, { type: 'line', data: { datasets: ds }, options: { maintainAspectRatio: false, interaction: { mode: 'nearest', axis: 'x', intersect: false },
      plugins: { legend: { display: true, position: 'bottom', labels: { usePointStyle: true, boxWidth: 8 } }, tooltip: { callbacks: { title: (it) => trText(`${num(it[0].parsed.x)} ${A.M}`), label: (x) => ` ${x.dataset.label}: ${rpFull(x.parsed.y)}` } } },
      scales: { x: { type: 'linear', min: 0, max: P.dim, title: { display: true, text: trText(`Tanggal (${A.M})`) }, grid: { display: false }, ticks: { stepSize: 5 } }, y: { min: 0, grid: { color: '#eee' }, ticks: { callback: (v) => rp(v) } } } } });
  }

  // ---------- Report bulanan (cetak / simpan PDF) ----------
  function reportHTML(A) {
    const { cur, el, gmv } = A, k = cur.kpi, per = A.full ? `${BULAN[cur.m]} ${cur.year}` : `1–${el} ${BULAN[cur.m]} ${cur.year}`;
    const table = (head, rows) => `<div class="tw"><table><thead><tr>${head.map((h) => `<th>${h}</th>`).join('')}</tr></thead><tbody>${rows.map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join('')}</tr>`).join('') || `<tr><td colspan="${head.length}">Belum ada data.</td></tr>`}</tbody></table></div>`;
    const kpis = [['Kreator diakuisisi', k.creator, num], ['Konten Short Video (SV)', k.sv, num], ['Konten Live Streaming (LS)', k.ls, num], ['GMV', k.gmv, rpFull]];
    const camps = campaignsOf(cur);
    return `<article class="rep"><header class="rhead"><img src="logo-npure.png" alt="${BRAND}"><div class="weibox"><img src="logo-wei.png" alt="Warna Emas Indonesia"></div></header>
      <h1>Laporan Performa Bulanan ${BRAND} x WEI</h1>
      <table class="meta"><tbody>${[['Brand', BRAND], ['Program', 'Community Performance (TikTok Shop Affiliate)'], ['Periode laporan', `${BULAN[cur.m]} ${cur.year}`], ['Data sampai', `${el} ${BULAN[cur.m]} ${cur.year}${A.full ? '' : ' (bulan berjalan)'}`], ['Disusun oleh', 'PT Warna Emas Indonesia (WEI)']].map(([a, c]) => `<tr><th>${a}</th><td>${c}</td></tr>`).join('')}</tbody></table>
      <h2>1. Ringkasan</h2><ul>${insights(A).slice(0, 6).map((x) => `<li>${x.h}</li>`).join('')}</ul>
      <h2>2. KPI Utama</h2>${table(['Metrik', 'Target', 'Capaian', '% Capaian'], kpis.map(([n, [t, a], f]) => [n, t ? f(t) : '—', a == null ? '—' : f(a), t && a != null ? pc(a / t, 1) : '—']))}
      <h2>3. Performa GMV (${per})</h2><h3>GMV per minggu</h3>${table(['Minggu', 'Tanggal', ...CH.map((c) => c.n), 'Total', 'Target', '%'], cur.weeks.map((w) => { const on = !(w.from > el || w.ls == null), g = on ? w.ls + w.sv + w.sl : 0; return [`W${w.n}`, `${w.from}–${w.to}`, ...CH.map((c) => (on ? rp(w[c.k]) : '—')), on ? rp(g) : '—', w.target ? rp(w.target) : '—', on && w.target ? pc(g / w.target) : '—']; }))}
      <h3>GMV per channel</h3>${table(['Channel', 'GMV', 'Kontribusi'], CH.map((c) => [c.long, rpFull(cur.channels[c.k]), pc(gmv ? cur.channels[c.k] / gmv : 0, 1)]))}
      <h2>4. Konten Terbaik</h2><h3>Short Video</h3>${table(['No', 'Kreator', 'Produk', 'GMV', 'Tanggal', 'Link'], cur.videos.slice(0, 5).map((v, i) => [i + 1, b(v.c), b(shortName(v.p)), rpFull(v.gmv), dmy(v.d), safeUrl(v.url) ? `<a href="${b(v.url)}">Lihat video</a>` : '—']))}
      <h3>Live Streaming</h3>${table(['No', 'Kreator', 'GMV', 'Tanggal', 'Durasi'], cur.lives.map((l, i) => [i + 1, b(l.c), rpFull(l.gmv), dmy(l.d), hms(l.dur)]))}
      <h2>5. Top Produk</h2>${table(['No', 'Produk', 'GMV', 'Terjual'], cur.products.slice(0, 10).map((p, i) => [i + 1, `<span class="no-tr">${b(shortName(p[1]))}</span>`, rpFull(p[2]), num(p[3])]))}
      <h2>6. Top Kreator</h2>${table(['No', 'Kreator', 'GMV LS', 'GMV SV', 'GMV SL', 'Total'], A.cr.slice(0, 10).map((c, i) => [i + 1, b(c.u), rp(c.ls), rp(c.sv), rp(c.sl), rp(total(c))]))}
      ${CUSSONS ? '' : `<h2>7. Kampanye</h2>${table(['Kampanye', 'Periode', 'Peserta', 'Hasil', 'Pemenang'], camps.map((c) => [b(c.name), b(c.period || '—'), b(c.participants || '—'), pre(c.output || '—'), pre(c.winners || '—')]))}`}
      <p class="foot">Dibuat otomatis dari dashboard pada ${new Date().toLocaleDateString('id-ID', { day: 'numeric', month: 'long', year: 'numeric' })}.</p></article>`;
  }
  const monthChips = () => `<div class="chips${CUSSONS ? ' mchips' : ''}" role="group" aria-label="Bulan">${K.months.map((m, i) => `<button type="button" class="chip ${i === u.mi ? 'on' : ''}" data-mi="${i}" aria-pressed="${i === u.mi}" aria-label="${BULAN[m.m]}">${CUSSONS ? BLN[m.m] : BULAN[m.m]}</button>`).join('')}</div>`;

  // ---------- render ----------
  function render() {
    for (const c of Object.values(u.charts)) c.destroy();
    u.charts = {};
    const rpt = u.page === 'report';
    document.body.classList.toggle('full', rpt);
    document.body.classList.toggle('rpt', rpt);
    $('#nav').innerHTML = PAGES.map(([k, n]) => `<a href="#/${k}" class="${u.page === k ? 'on' : ''}" ${u.page === k ? 'aria-current="page"' : ''}>${n}</a>`).join('');
    const main = $('#main'), print = $('#print');
    if (!K.months.length) { main.innerHTML = '<section class="card"><h2>Data sedang disiapkan</h2><p class="cap">Coba muat ulang beberapa saat lagi.</p></section>'; return; }
    const A = analyze(u.mi);
    if (rpt) {
      main.innerHTML = `<div class="reptop"><button class="back" type="button" data-back>← Kembali</button><b>Laporan bulanan</b>${monthChips()}<div data-langsw></div><span class="cap">Pilih "Simpan sebagai PDF" di jendela cetak.</span><button class="btn" type="button" data-print>Simpan sebagai PDF</button></div>`;
      print.innerHTML = reportHTML(A);
      main.querySelectorAll('[data-langsw]').forEach((el) => { el.innerHTML = langSwitch(); });
      document.title = trText(`Laporan bulanan · Affiliate ${BRAND}`);
      return;
    }
    const title = PAGES.find((p) => p[0] === u.page)[1];
    const top = `<div class="top"><div><h1>${CUSSONS ? '' : '<img class="brandlogo" src="logo-npure.png" alt="">'}${title}</h1><div class="when">${u.page === 'peta' ? 'Data kumulatif creator' : `${A.per} ${A.cur.year} · data sampai ${A.el} ${A.M}`}</div></div>
      <div class="topr">${u.page === 'peta' ? '' : monthChips()}<a class="btn ghost" href="#/report">Unduh report ${BLN[A.cur.m]} (PDF)</a>${langSwitch()}</div></div>`;
    const warn = A.cur.broken && u.page !== 'peta' ? '<section class="card"><h2>Rincian per minggu belum tersedia</h2><p class="cap">Angka mingguan bulan ini sedang disiapkan.</p></section>' : '';
    const body = { ringkasan: pageRingkasan, creator: pageCreator, produk: pageProduk, konten: pageKonten, kampanye: pageKampanye, peta: pagePeta, plan: pagePlan }[u.page](A);
    main.innerHTML = top + warn + body;
    print.innerHTML = reportHTML(A);
    document.title = trText(`${title} · Affiliate ${BRAND}`);
    if (u.page === 'ringkasan') chartWeek(A);
    if (u.page === 'creator') chartDonut(A);
    if (u.page === 'peta') bindMap();
    if (u.page === 'plan') { chartPlan(A); chartFc(); }
  }
  function route() {
    const p = location.hash.replace(/^#\/?/, '');
    if (u.page !== 'report') u.back = u.page;
    u.page = p === 'report' || PAGES.some((x) => x[0] === p) ? p : 'ringkasan';
    render();
    window.scrollTo(0, 0);
  }
  document.addEventListener('click', (e) => {
    const t = e.target.closest('[data-mi],[data-mm],[data-print],[data-goto],[data-back],[data-pick],[data-sort],[data-more],[data-cx],[data-tog],[data-fk],[data-fb],[data-pc]');
    if (!t || !K) return;
    const d = t.dataset;
    if (d.mi != null) { u.mi = +d.mi; u.cx = null; u.cn = 25; return render(); }
    if (d.mm) { u.mapMode = d.mm; return render(); }
    if (d.fk) { u.fk = +d.fk; return render(); }
    if (d.fb) { u.fb = +d.fb; return render(); }
    if (d.pc != null) { u.cq = d.pc.toLowerCase(); u.cx = u.cq; u.cn = 25; location.hash = '#/creator'; return; }
    if (t.hasAttribute('data-print')) return window.print();
    if (d.goto) return document.getElementById(d.goto)?.scrollIntoView({ behavior: 'smooth' });
    if (t.hasAttribute('data-back')) { location.hash = '#/' + u.back; return; }
    if (d.pick != null) { u.cq = d.pick; u.cx = d.pick; u.cn = 25; render(); return $('#ctable')?.scrollIntoView({ behavior: 'smooth' }); }
    if (d.tog) { if (d.tog === 'nb') u.nbAll = !u.nbAll; else u.mv10 = !u.mv10; return render(); }
    if (d.sort) { u.cd = u.cs === d.sort ? -u.cd : d.sort === 'name' ? 1 : -1; u.cs = d.sort; }
    if (t.hasAttribute('data-more')) u.cn += 50;
    if (d.cx) u.cx = u.cx === d.cx ? null : d.cx;
    redrawTable();
  });
  // target bulan depan (Rp juta) di Proyeksi & Plan: hitung ulang saat selesai diketik
  document.addEventListener('change', (e) => { if (!K) return; const v = Number(e.target.value);
    if (e.target.id === 'ptgt') { u.tgt[K.months[u.mi].key] = v > 0 ? v : 0; render(); }
    if (e.target.id === 'pntgt') { u.ntgt[e.target.dataset.key] = v > 0 ? v : 0; render(); } });
  document.addEventListener('input', (e) => { if (e.target.id === 'cq') { u.cq = e.target.value; u.cn = 25; redrawTable(); } });

  // ---------- bahasa tampilan ID / EN (meniru dashboard internal; user 4 Des 2026) ----------
  // Halaman ditulis dalam bahasa Indonesia; di mode EN teks di DOM diterjemahkan lewat kamus (EN) dan pola ber-angka (TPL).
  // Data dari sheet (nama produk, isi kampanye) ditandai .no-tr dan tidak diterjemahkan.
  const EN = {
    Ringkasan: 'Summary', Creator: 'Creators', Produk: 'Products', Konten: 'Content', Kampanye: 'Campaigns', 'Peta Creator': 'Creator Map', 'Proyeksi & Plan': 'Projection & Plan',
    Keluar: 'Log out', 'Buat kode': 'Create code', 'Buat kode akses': 'Create access code', 'Sumber: laporan tim WEI, diperbarui otomatis.': 'Source: WEI team reports, updated automatically.',
    'Masuk dengan akun Google untuk melihat performa affiliate.': 'Sign in with your Google account to view affiliate performance.', 'Punya kode akses dari tim WEI?': 'Have an access code from the WEI team?',
    'Email Anda': 'Your email', 'Masuk dengan email terdaftar': 'Sign in with your registered email', 'Masuk': 'Sign in', 'Email ini belum terdaftar. Hubungi tim Warna Emas Indonesia.': 'This email is not registered. Contact the Warna Emas Indonesia team.', 'Kode akses': 'Access code', 'Kode 8 karakter': '8-character code', 'Masuk dengan kode': 'Sign in with code', 'Kebijakan privasi': 'Privacy policy',
    'Email penerima': 'Recipient email', 'Salin pesan': 'Copy message', Tersalin: 'Copied', Tutup: 'Close', 'Mohon tunggu…': 'Please wait…', 'Memeriksa akses…': 'Checking access…',
    'Untuk orang di luar WEI. Siapa pun yang menerima kode ini bisa melihat dashboard.': 'For people outside WEI. Anyone who receives this code can view the dashboard.',
    'Tidak bisa menghubungi server. Coba lagi.': 'Cannot reach the server. Try again.', 'Gagal. Coba lagi.': 'Failed. Try again.', 'Login gagal. Coba lagi.': 'Sign-in failed. Try again.',
    'Tidak bisa menyalin otomatis. Blok kodenya lalu salin manual.': 'Could not copy automatically. Select the code and copy it manually.',
    'Login belum diatur. Hubungi tim Warna Emas Indonesia.': 'Sign-in is not set up. Contact the Warna Emas Indonesia team.',
    'Tombol login Google tidak termuat. Cek koneksi lalu muat ulang.': 'The Google sign-in button did not load. Check your connection and reload.',
    'Memuat data…': 'Loading data…', 'Biasanya selesai dalam beberapa detik.': 'Usually done in a few seconds.', 'Dashboard gagal dimuat': 'Dashboard failed to load',
    'Periksa koneksi lalu muat ulang halaman.': 'Check your connection and reload the page.', 'Coba muat ulang halaman.': 'Try reloading the page.',
    'Data sedang disiapkan': 'Data is being prepared', 'Coba muat ulang beberapa saat lagi.': 'Try reloading in a moment.', 'Coba lagi beberapa saat lagi.': 'Try again in a moment.',
    'Rincian per minggu belum tersedia': 'Weekly breakdown not available yet', 'Angka mingguan bulan ini sedang disiapkan.': "This month's weekly figures are being prepared.",
    Insight: 'Insights', 'Ringkasan GMV': 'GMV summary', 'Komposisi GMV': 'GMV mix', 'Progres bulan': 'Month progress', 'Lihat rincian': 'See details', 'Belum ada target': 'No target yet',
    'Target bulan': 'Monthly target', 'Belum ada': 'None yet', 'Rata-rata per creator ber-GMV': 'Average per creator with GMV', 'Creator bergabung': 'Creators joined',
    'Video (SV)': 'Videos (SV)', 'Sesi live (LS)': 'Live sessions (LS)', 'GMV per minggu': 'GMV per week', 'Batang = GMV per channel, garis = target minggu': 'Bars = GMV per channel, line = weekly target',
    Minggu: 'Week', 'belum berjalan': 'not started', 'belum tersedia': 'not available yet', 'Definisi minggu bulan ini belum tersedia.': "This month's week definitions are not available yet.",
    'Total bulan penuh.': 'Full-month total.', 'Konsentrasi tinggi: kalau salah satu berhenti, GMV ikut turun.': 'High concentration: if one of them stops, GMV drops too.',
    'Jumlah target mingguan; minggu yang sedang berjalan dihitung sebagian sesuai hari yang sudah lewat.': 'Sum of weekly targets; the current week is counted pro rata by days elapsed.',
    'Target bulan dibagi rata per hari.': 'Monthly target spread evenly per day.', positif: 'positive', 'perlu perhatian': 'needs attention',
    'Creator ber-GMV': 'Creators with GMV', 'Creator baru ber-GMV': 'New creators with GMV', 'butuh data bulan lalu': "needs last month's data", 'belum ber-GMV bulan lalu': 'no GMV last month',
    'Rata-rata GMV per creator ber-GMV': 'Average GMV per creator with GMV', 'Kontribusi GMV per channel': 'GMV contribution by channel',
    'Butuh bulan pembanding': 'Needs a comparison month', 'Bulan ini bulan pertama di dashboard.': 'This is the first month in the dashboard.', 'Data harian belum tersedia': 'Daily data not available yet',
    'Data transaksi harian bulan ini belum ada.': "This month's daily transaction data is not available yet.", 'total GMV creator baru': 'total GMV of new creators',
    'Lihat harian': 'View daily', 'Tidak ada creator baru ber-GMV di periode ini.': 'No new creators with GMV in this period.', 'Tampilkan 10 teratas': 'Show top 10', 'Tampilkan 5 teratas': 'Show top 5',
    'Creator naik/turun': 'Creators up/down', Naik: 'Up', Turun: 'Down', Tetap: 'Flat', 'Naik paling banyak': 'Biggest gains', 'Turun paling banyak': 'Biggest drops', 'Tidak ada.': 'None.',
    'Top 10 creator': 'Top 10 creators', 'Bulan lalu': 'Last month', 'Bulan ini': 'This month', Baru: 'New', baru: 'new', 'Belum ada creator ber-GMV.': 'No creators with GMV yet.',
    'Cari creator': 'Search creator', 'Cari username…': 'Search username…', Perubahan: 'Change', 'Buka TikTok': 'Open TikTok', 'Tidak ada creator yang cocok.': 'No matching creators.',
    Tanggal: 'Date', 'Total pembanding': 'Comparison total', 'Posting & ada GMV': 'Posting & has GMV', 'GMV dari Sharelink': 'GMV from Sharelink', 'Ada GMV, posting tidak tercatat': 'Has GMV, posts not recorded',
    'Posting, belum ada GMV': 'Posting, no GMV yet', 'Belum posting': 'Not posting yet',
    'Creator yang punya GMV di periode pembanding.': 'Creators with GMV in the comparison period.',
    'Dihitung dari data transaksi harian pada tanggal yang sama, jadi totalnya bisa sedikit beda dari angka bulanan.': 'Calculated from daily transaction data on the same dates, so totals may differ slightly from monthly figures.',
    'Creator terdaftar bulan ini ditambah creator yang punya GMV atau posting di periode ini.': 'Creators registered this month plus creators with GMV or posts in this period.',
    Terjual: 'Sold', 'Belum ada data produk.': 'No product data yet.', 'Belum ada data.': 'No data yet.',
    'Konten per minggu': 'Content per week', 'Jumlah konten creator terdaftar vs target minggu': 'Content by registered creators vs weekly target', 'Target video': 'Video target', 'Target live': 'Live target',
    'Video terlaris': 'Top videos', 'GMV per video, diunggah di bulan ini': 'GMV per video, uploaded this month', 'Live terlaris': 'Top live sessions', 'GMV per sesi live': 'GMV per live session',
    Durasi: 'Duration', 'Belum ada sesi live ber-GMV yang tercatat.': 'No live sessions with GMV recorded yet.',
    'Periode belum diisi': 'Period not filled in', 'periode belum diisi': 'period not filled in', Selesai: 'Finished', Berjalan: 'Running', 'Akan datang': 'Upcoming', Hadiah: 'Prize', 'Total hadiah': 'Total prize',
    Pengumuman: 'Announcement', Peserta: 'Participants', Hasil: 'Results', Pemenang: 'Winners', 'Lihat mekanisme': 'View mechanism', 'Belum ada kampanye bulan ini.': 'No campaigns this month.',
    'Data peta belum tersedia': 'Map data not available yet', 'Total creator': 'Total creators', 'Creator terpetakan': 'Mapped creators', Provinsi: 'Province', 'Di luar Pulau Jawa': 'Outside Java',
    'Sebaran creator per provinsi': 'Creator distribution by province', 'Jumlah creator': 'Number of creators', 'Perbesaran Pulau Jawa': 'Java close-up', 'belum ada': 'none yet',
    'Peta gagal dimuat. Tabel di bawah tetap lengkap.': 'The map failed to load. The table below is still complete.', 'Per provinsi': 'By province', 'Creator SV': 'SV creators', 'Creator LS': 'LS creators',
    'Semua creator yang bergabung, data kumulatif.': 'All creators who joined, cumulative data.', 'Creator dengan produk sudah diterima.': 'Creators who have received products.',
    'Arahkan kursor atau ketuk provinsi untuk angka. Alamat tidak ditampilkan.': 'Hover or tap a province for figures. Addresses are not shown.', 'Data kumulatif creator': 'Cumulative creator data',
    'Batas provinsi:': 'Province boundaries:', 'Laporan bulanan': 'Monthly report', '← Kembali': '← Back', 'Simpan sebagai PDF': 'Save as PDF', 'Pilih "Simpan sebagai PDF" di jendela cetak.': 'Choose "Save as PDF" in the print dialog.',
    'Periode laporan': 'Report period', 'Data sampai': 'Data through', 'Disusun oleh': 'Prepared by', Metrik: 'Metric', Capaian: 'Achieved', '% Capaian': '% Achieved',
    'Kreator diakuisisi': 'Creators acquired', 'Konten Short Video (SV)': 'Short Video content (SV)', 'Konten Live Streaming (LS)': 'Live Streaming content (LS)', 'GMV per channel': 'GMV by channel',
    Kontribusi: 'Contribution', Kreator: 'Creator', 'Lihat video': 'View video', Periode: 'Period', Bulan: 'Month',
    'KPI Utama': 'Key KPIs', 'Konten Terbaik': 'Best Content', 'Top Produk': 'Top Products', 'Top Kreator': 'Top Creators',
    'Belum ada data untuk diproyeksikan': 'No data to project yet', 'Pilih bulan lain.': 'Pick another month.', 'Realisasi akhir bulan': 'Month-end actual', 'Landing: pace rata-rata': 'Landing: average pace',
    'Landing: pace 7 hari terakhir': 'Landing: last-7-day pace', 'GMV harian yang dibutuhkan': 'Daily GMV needed', 'Belum ada target GMV bulan ini': 'No GMV target this month yet',
    'KPI konten': 'Content KPI', Realisasi: 'Actual', 'Akhir bulan': 'Month end', 'Status landing': 'Landing status', 'GMV kumulatif, proyeksi, dan target': 'Cumulative GMV, projection, and target',
    'Realisasi kumulatif': 'Cumulative actual', 'Proyeksi pace rata-rata': 'Average-pace projection', 'Proyeksi pace 7 hari terakhir': 'Last-7-day-pace projection',
    'Asumsi realisasi': 'Realization assumption', 'Diisi manual': 'Entered manually', 'Sama dengan target bulan ini': "Same as this month's target", 'Isi target di kotak atas': 'Enter a target in the box above',
    'Realisasi bulan itu': "That month's actual", 'Pace rata-rata': 'Average pace', 'Selisih yang harus ditambah': 'Gap to close', 'Sudah di atas target': 'Already above target', 'Fokus pertahankan': 'Focus on maintaining',
    'Ritme per minggu': 'Weekly pace', Langkah: 'Action', 'Konten/bln (setara)': 'Content/mo (equiv.)', 'GMV/bln (setara)': 'GMV/mo (equiv.)', 'Target dorongan': 'Push target',
    'Kontribusi ke plan': 'Contribution to plan', 'Pace rata-rata harian': 'Average daily pace', 'Pace 7 hari terakhir': 'Last-7-day pace', 'Pace yang dibutuhkan': 'Required pace', 'Kebutuhan': 'Need', 'Jumlah': 'Amount', 'Dasar hitungan': 'Basis',
    'GMV SV yang dibutuhkan': 'SV GMV needed', 'Video SV yang convert (ber-GMV)': 'Converting SV videos (with GMV)', 'Video SV baru yang harus diposting': 'New SV videos to post', 'Jam LS yang harus di-generate': 'LS hours to generate', 'Durasi terbaik per sesi': 'Best duration per session', 'Belum cukup sesi ber-durasi': 'Not enough sessions with duration', 'Durasi live belum terbaca': 'Live duration not available', 'Jumlah sesi belum terbaca': 'Session count not available', 'Jumlah video baru belum terbaca': 'New video count not available', 'Belum ada video ber-GMV di bulan ini': 'No converting videos this month', 'Creator ber-GMV': 'Creators with GMV', 'Creator aktif posting': 'Active posting creators', 'GMV LS yang dibutuhkan': 'LS GMV needed', 'Sesi LS': 'LS sessions', 'GMV Sharelink': 'Sharelink GMV',
    'Basis histori': 'History basis', '1 bulan terakhir': 'Last 1 month', '3 bulan terakhir': 'Last 3 months', 'Perkiraan achievement': 'Expected achievement', 'Pace harian yang dibutuhkan': 'Daily pace needed', Metode: 'Method', 'Proyeksi GMV': 'Projected GMV',
    'Tren linear': 'Linear trend', 'Rata-rata bergerak tertimbang (1-2-3)': 'Weighted moving average (1-2-3)', 'Gabungan tren + WMA (utama)': 'Blend of trend + WMA (main)', 'Naive (sama dengan bulan ini)': 'Naive (same as this month)', 'GMV bulanan': 'Monthly GMV', Proyeksi: 'Projection',
    'Target bulan dari sheet': 'Monthly target from sheet', 'Dari sheet': 'From sheet', 'Diisi manual': 'Entered manually', 'Belum ada histori bulanan yang cukup.': 'Not enough monthly history yet.', 'Isi target untuk menghitung kebutuhan SV, LS dan creator.': 'Enter a target to calculate SV, LS and creator needs.', Kumulatif: 'Cumulative', 'Aktifkan lagi': 'Reactivate', 'Naikkan posting': 'Post more', 'Coaching konten': 'Content coaching', '(tidak di roster)': '(not in roster)',
    'Jaga creator utama': 'Keep top creators', 'Kebutuhan creator aktif': 'Active creators needed', 'Belum bisa dihitung.': 'Cannot be calculated yet.', 'isi target': 'enter target',
    'Isi target bulan depan di kotak atas untuk melihat creator yang perlu didorong.': "Enter next month's target in the box above to see which creators to push.",
    'Belum cukup creator yang posting dan ber-GMV untuk menyusun rekomendasi.': 'Not enough creators posting and generating GMV to build recommendations.',
    'Target dorongan dibatasi sampai level creator papan atas (persentil 75).': 'Push targets are capped at top-creator level (75th percentile).',
    'Kumulatif = porsi selisih yang tertutup sampai baris itu.': 'Cumulative = share of the gap closed up to that row.',
    'Asumsi = berapa persen dari potensi creator yang dianggap tercapai.': 'Assumption = what percentage of creator potential is assumed to be achieved.',
    'Landing = perkiraan GMV di akhir bulan. Pace rata-rata = GMV per hari sejauh ini × jumlah hari bulan. Pace 7 hari terakhir memakai rata-rata 7 hari terbaru (data harian), jadi lebih peka terhadap tren terbaru. Ini perkiraan linear, bukan jaminan.':
      'Landing = estimated GMV at month end. Average pace = GMV per day so far × days in the month. Last-7-day pace uses the latest 7-day average (daily data), so it reacts more to recent trends. This is a linear estimate, not a guarantee.',
    'Potensi tiap creator dihitung dari pola konten dan GMV-nya sendiri: (1) Aktifkan lagi = GMV bulan lalu yang hilang; (2) Naikkan posting = tambah konten sampai median creator aktif, dengan GMV per konten miliknya; (3) Coaching = naikkan GMV per konten ke median. Semua dikalikan asumsi realisasi. Ini estimasi untuk prioritas, bukan target resmi.':
      "Each creator's potential comes from their own content and GMV pattern: (1) Reactivate = GMV lost since last month; (2) Post more = add content up to the active-creator median, at their own GMV per content; (3) Coaching = raise GMV per content to the median. All multiplied by the realization assumption. This is an estimate for prioritizing, not an official target.",
  };
  const MON = { Januari: 'January', Februari: 'February', Maret: 'March', Mei: 'May', Juni: 'June', Juli: 'July', Agustus: 'August', Oktober: 'October', Desember: 'December', Agu: 'Aug', Okt: 'Oct', Des: 'Dec' };
  // pola: {} = bagian yang ikut diterjemahkan (angka, bulan); {n} di teks Inggris = bagian ke-n
  const TPL = [
    ['GMV naik {} dibanding {}', 'GMV up {1} vs {2}'], ['GMV turun {} dibanding {}', 'GMV down {1} vs {2}'],
    ['{}: {} per hari, naik {} dari {}.', '{1}: {2} per day, up {3} from {4}.'], ['{}: {} per hari, turun {} dari {}.', '{1}: {2} per day, down {3} from {4}.'],
    ['GMV di atas target periode ini ({})', 'GMV above target for this period ({1})'], ['GMV baru {} dari target periode ini, kurang {}', 'GMV only {1} of target for this period, short by {2}'],
    ['Target bulan {}, tercapai {}.', 'Monthly target {1}, {2} achieved.'], ['{} menjadi penyumbang GMV terbesar ({})', '{1} is the largest GMV contributor ({2})'],
    ['{}: {} dari target bulan {} ({})', '{1}: {2} of monthly target {3} ({4})'], ['{} creator teratas menyumbang {} GMV', 'Top {1} creators contribute {2} of GMV'],
    ['{} creator ber-GMV yang bulan lalu belum ber-GMV', '{1} creators with GMV who had none last month'], ['Menyumbang {}.', 'Contributing {1}.'], ['Produk terlaris:', 'Best-selling product:'],
    ['{}, {} terjual ({} dari penjualan produk).', '{1}, {2} sold ({3} of product sales).'], ['Minggu tertinggi {} ({}): {}', 'Highest week {1} ({2}): {3}'],
    ['Lihat {} insight lain', 'See {1} more insights'], ['{} · dihitung otomatis dari data', '{1} · calculated automatically from data'],
    ['Sesuai target ({})', 'On target ({1})'], ['Sedikit di bawah ({})', 'Slightly below ({1})'], ['Tertinggal ({})', 'Behind ({1})'], ['Realisasi {} dari target bulan', 'Actual {1} of monthly target'],
    ['target s.d. {}: {}', 'target to {1}: {2}'], ['target bulan: {}', 'monthly target: {1}'], ['Target s.d. {}', 'Target to {1}'], ['GMV s.d. minggu {}', 'GMV through week {1}'], ['GMV s.d. {}', 'GMV to {1}'],
    ['Jumlah GMV per creator bulan {}, data sampai {}. Gabungan Live, Video dan Sharelink.', 'Total GMV per creator for {1}, data through {2}. Live, Video and Sharelink combined.'],
    ['Tanggal yang sama: {} dibanding {}, dari data transaksi harian. Bisa sedikit beda dari total bulan.', 'Same dates: {1} vs {2}, from daily transaction data. May differ slightly from the monthly total.'],
['{} · data sampai {}', '{1} · data through {2}'], ['Unduh report {} (PDF)', 'Download {1} report (PDF)'], ['Target {} ·', 'Target {1} ·'],
    ['{} dari {} creator terdaftar', '{1} of {2} registered creators'], ['{} dari GMV', '{1} of GMV'], ['{} dari GMV creator baru', '{1} of new-creator GMV'], ['Rp0 di {}', 'Rp0 in {1}'],
    ['{} · {} creator menghasilkan GMV', '{1} · {2} creators generated GMV'], ['{} creator mulai menghasilkan GMV', '{1} creators started generating GMV'],
    ['{} vs {} · ada GMV di periode ini, Rp0 di pembanding', '{1} vs {2} · GMV in this period, Rp0 in comparison'], ['mulai {} · {} hari ber-GMV', 'from {1} · {2} days with GMV'],
    ['Tampilkan semua {}', 'Show all {1}'], ['Tampilkan {} lagi ({} tersisa)', 'Show {1} more ({2} left)'], ['dari {} jadi {}', 'from {1} to {2}'], ['GMV {} vs {}.', 'GMV {1} vs {2}.'],
    ['{} creator · {} vs {}', '{1} creators · {2} vs {3}'], ['{} creator cocok dengan "{}" · {}', '{1} creators matching "{2}" · {3}'], ['{} creator · {}', '{1} creators · {2}'], ['{} creator', '{1} creators'],
    ['Creator yang punya GMV di periode ini dan Rp0 di tanggal yang sama bulan lalu (bukan berarti baru direkrut). {}', 'Creators with GMV in this period and Rp0 on the same dates last month (not necessarily newly recruited). {1}'],
    ['naik {}', 'up {1}'], ['turun {}', 'down {1}'], ['{} · urut GMV', '{1} · sorted by GMV'], ['{} · {} produk terjual · perbandingan pakai rata-rata per hari', '{1} · {2} products sold · compared using daily average'],
    ['{} · {} produk terjual', '{1} · {2} products sold'], ['GMV video {}', 'Video GMV {1}'], ['GMV live {}', 'Live GMV {1}'], ['Kampanye {}', 'Campaigns {1}'], ['{} kampanye · status per data terakhir', '{1} campaigns · status as of latest data'],
    ['{} provinsi belum tercatat', '{1} provinces not recorded'], ['{} alamat belum terbaca', '{1} addresses unreadable'], ['dari 38 provinsi', 'of 38 provinces'], ['{} creator terpetakan', '{1} of mapped creators'],
    ['Makin gelap = makin banyak {}.', 'Darker = more {1}.'], ['Urut {}', 'Sorted by {1}'], ['{} creator · GMV {}', '{1} creators · GMV {2}'],
    ['Laporan Performa Bulanan {} x WEI', '{1} x WEI Monthly Performance Report'], ['Performa GMV ({})', 'GMV Performance ({1})'], ['Dibuat otomatis dari dashboard pada {}.', 'Generated automatically from the dashboard on {1}.'],
    ['{} (bulan berjalan)', '{1} (month in progress)'], ['Laporan bulanan · Affiliate {}', 'Monthly report · Affiliate {1}'], ['{} · Affiliate {}', '{1} · Affiliate {2}'],
    ['Proyeksi landing {}', 'Landing projection {1}'], ['Realisasi s.d. {}', 'Actual to {1}'], ['Target bulan {}', 'Monthly target {1}'], ['{} per hari × {} hari', '{1} per day × {2} days'],
    ['{} per hari (7 hari terakhir)', '{1} per day (last 7 days)'], ['{} hari tersisa · {}× rata-rata sekarang', '{1} days left · {2}× current average'], ['{} hari tersisa', '{1} days left'],
    ['Bulan sudah selesai ({}).', 'Month finished ({1}).'], ['Data s.d. {}, sisa {} hari.', 'Data through {1}, {2} days left.'],
    ['Kalau laju sekarang berlanjut, {} mendarat di {} ({} dari target), sudah di atas target.', 'If the current pace continues, {1} lands at {2} ({3} of target), already above target.'],
    ['Kalau laju sekarang berlanjut, {} mendarat di {} ({} dari target), kurang {}.', 'If the current pace continues, {1} lands at {2} ({3} of target), short by {4}.'],
    ['Plan {}: siapa yang di-push', '{1} plan: who to push'], ['Kebutuhan untuk capai target {} ({})', 'What it takes to hit the {1} target ({2})'], ['Proyeksi bulan depan: {}', 'Next-month projection: {1}'],
    ['Proyeksi GMV {}', 'Projected GMV {1}'], ['Pace aktual {} per hari', 'Actual pace {1} per day'], ['lebih {}', 'above by {1}'], ['kurang {}', 'short by {1}'], ['Kosong = target sheet ({}).', 'Empty = sheet target ({1}).'], ['Target {} (Rp juta)', '{1} target (Rp million)'], ['Dasar (landing {})', 'Baseline ({1} landing)'],
    ['+{} dari dasar', '+{1} over baseline'], ['{} per hari · {} hari', '{1} per day · {2} days'], ['Kosong = pakai target bulan ini ({}).', "Empty = use this month's target ({1})."], ['Kosong = pakai target bulan ini.', "Empty = use this month's target."],
    ['Landing {} sudah di atas target {}. Prioritas: jaga creator utama dan dorong yang masih punya ruang tumbuh.', '{1} landing is already above the {2} target. Priority: keep top creators and push those with room to grow.'],
    ['{} creator di bawah ini cukup untuk menutup selisih {} (dengan asumsi {} dari potensi tercapai).', 'The {1} creators below are enough to close the {2} gap (assuming {3} of potential is achieved).'],
    ['Seluruh potensi creator yang ada ({} creator, {}) belum menutup selisih {}. Masih kurang {}, setara ± {} creator baru ber-GMV.', 'All available creator potential ({1} creators, {2}) does not yet close the {3} gap. Still short by {4}, about {5} new creators with GMV.'],
    ['Seluruh potensi creator yang ada ({} creator, {}) belum menutup selisih {}. Masih kurang {}.', 'All available creator potential ({1} creators, {2}) does not yet close the {3} gap. Still short by {4}.'],
    ['Hubungi dan aktifkan lagi: {} bulan lalu, {} bulan ini.', 'Contact and reactivate: {1} last month, {2} this month.'],
    ['Coaching konten dan pilihan produk: {} konten sebulan, GMV per konten {} (median {}).', 'Coach content and product choice: {1} posts a month, GMV per post {2} (median {3}).'],
    ['Naikkan posting dari {} ke {} konten sebulan.', 'Increase posting from {1} to {2} posts a month.'], ['Tidak di roster {}: {} bulan lalu. Masukkan kembali dan aktifkan.', 'Not in the {1} roster: {2} last month. Re-add and activate.'],
    ['Konten dan GMV "setara" = angka {} dikali {} (diproyeksikan ke sebulan penuh).', 'Content and GMV "equivalent" = {1} figures × {2} (projected to a full month).'], ['Konten dan GMV "setara" = angka {}.', 'Content and GMV "equivalent" = {1} figures.'],
    ['Kontribusi ke plan = potensi × asumsi {}.', 'Contribution to plan = potential × {1} assumption.'], ['Ada {} creator lain dengan total kontribusi {}', '{1} more creators with total contribution {2}'],
    ['{} creator teratas menyumbang {} dari GMV {}, konsentrasinya tinggi: kalau salah satu berhenti, target bulan depan ikut goyah.', "The top {1} creators contribute {2} of {3} GMV; concentration is high: if one stops, next month's target is at risk."],
    ['{} creator teratas menyumbang {} dari GMV {}.', 'The top {1} creators contribute {2} of {3} GMV.'],
    ['Dengan rata-rata {} per creator ber-GMV (sekarang {} creator), target {} butuh ± {} creator ber-GMV.', 'At an average of {1} per creator with GMV (currently {2} creators), the {3} target needs about {4} creators with GMV.'],
    ['Target akuisisi creator: {}, tercapai {}.', 'Creator acquisition target: {1}, {2} achieved.'], ['Target akuisisi creator: {}.', 'Creator acquisition target: {1}.'],
    ['Target {}', '{1} target'], ['Tanggal ({})', 'Date ({1})'], ['Untuk {}, berlaku sampai {}.', 'For {1}, valid until {2}.'], ['{} j {} m', '{1} h {2} m'],
  ].map(([id, en]) => [new RegExp('^' + id.replace(/[.*+?^$()|[\]\\]/g, '\\$&').replace(/\{\}/g, '((?:(?!\\. ).)+?)') + '$'), en]);  // bagian {} tidak melewati batas kalimat
  const EN_RX = [[/\b(Januari|Februari|Maret|Mei|Juni|Juli|Agustus|Oktober|Desember|Agu|Okt|Des)\b/g, (m) => MON[m]], [/\bbulan lalu\b/g, 'last month'], [/\bbulan ini\b/g, 'this month'], [/(\d) hari\b/g, '$1 days']];
  const TRC = new Map();
  function trCore(t) {
    if (!t || !/[A-Za-z]/.test(t)) return t;
    if (Object.hasOwn(EN, t)) return EN[t];
    let r = TRC.get(t);
    if (r === undefined) { r = trWork(t); if (TRC.size > 5000) TRC.clear(); TRC.set(t, r); }
    return r;
  }
  function trWork(t) {
    if (t.startsWith('Penjelasan: ')) return 'Explanation: ' + trCore(t.slice(12));  // label ikon info, isinya bisa beberapa kalimat
    for (const [rx, en] of TPL) { const m = t.match(rx); if (m) return en.replace(/\{(\d)\}/g, (_, i) => trCore(m[+i].trim())); }
    const parts = t.split(/(?<!s\.d\.)(?<=[.;])\s+(?=[A-Z0-9"(%])/);  // per kalimat
    if (parts.length > 1) { const r = parts.map(trCore).join(' '); if (r !== t) return r; }
    const m = t.match(/^(\d+\.) (.+)$/);  // "3. Performa GMV"
    if (m) { const r = trCore(m[2]); if (r !== m[2]) return m[1] + ' ' + r; }
    for (const sep of [' · ', ' vs ']) if (t.includes(sep)) { const r = t.split(sep).map((x) => trCore(x.trim())).join(sep); if (r !== t) return r; }
    let o = t;
    for (const [rx, r] of EN_RX) o = o.replace(rx, r);
    return o;
  }
  function trText(s) {
    if (LANG !== 'en' || typeof s !== 'string') return s;
    const t = s.replace(/\s+/g, ' ').trim();
    if (!t || !/[A-Za-z]/.test(t)) return s;
    const r = trCore(t);
    return r === t ? s : (/^\s/.test(s) ? ' ' : '') + r + (/\s$/.test(s) ? ' ' : '');
  }
  const trSkip = (el) => !!(el && el.closest && el.closest('script, style, .no-tr'));
  const trNode = (n) => { if (trSkip(n.parentElement)) return; const v = n.nodeValue, o = trText(v); if (o !== v) n.nodeValue = o; };
  const TR_ATTRS = ['placeholder', 'title', 'aria-label'];
  const trAttrs = (el) => { if (trSkip(el)) return; for (const a of TR_ATTRS) { const v = el.getAttribute(a); if (v) { const o = trText(v); if (o !== v) el.setAttribute(a, o); } } };
  function trTree(root) {
    if (root.nodeType === 3) return trNode(root);
    if (root.nodeType !== 1 || trSkip(root)) return;
    trAttrs(root);
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT,
      { acceptNode: (n) => (n.nodeType === 1 && n.matches('script, style, .no-tr') ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT) });
    for (let n = w.nextNode(); n; n = w.nextNode()) { if (n.nodeType === 3) trNode(n); else trAttrs(n); }
  }
  if (LANG === 'en') {
    trTree(document.body);
    new MutationObserver((ms) => {
      for (const m of ms) {
        if (m.type === 'characterData') trNode(m.target);
        else if (m.type === 'attributes') trAttrs(m.target);
        else m.addedNodes.forEach((n) => trTree(n));
      }
    }).observe(document.body, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: TR_ATTRS });
  }
  // tombol ID / EN: [data-langsw] di sidebar & kartu login, juga bar report; pilihan disimpan di browser (kunci sama dengan dashboard internal)
  const langSwitch = () => `<div class="langsw no-tr" role="group" aria-label="${LANG === 'en' ? 'Language' : 'Bahasa'}">${[['id', 'ID'], ['en', 'EN']].map(([v, t]) => `<button type="button" data-lang="${v}" aria-pressed="${LANG === v}" title="${v === 'id' ? 'Bahasa Indonesia' : 'English'}">${t}</button>`).join('')}</div>`;
  document.querySelectorAll('[data-langsw]').forEach((el) => { el.innerHTML = langSwitch(); });
  document.addEventListener('click', (e) => {
    const t = e.target.closest('[data-lang]');
    if (!t || t.dataset.lang === LANG) return;
    try { localStorage.setItem('dash-lang', t.dataset.lang); } catch (err) { /* penyimpanan diblok: tetap bahasa sekarang */ }
    location.reload();
  });

  // ---------- login & sesi ----------
  const api = (method, body) => fetch('/api/login', { method, credentials: 'same-origin', headers: body ? { 'Content-Type': 'application/json' } : undefined, body: body ? JSON.stringify(body) : undefined });
  // sesi berakhir / akses dicabut: muat ulang supaya angka tidak tertinggal di layar, lalu tampil login
  const expire = () => { $('#main').innerHTML = ''; $('#print').innerHTML = ''; location.reload(); };
  function watchSession() {
    let renewed = Date.now(), active = Date.now();
    const onActivity = (e) => {
      if (!e.isTrusted) return;
      active = Date.now();
      if (active - renewed < 60e3) return;
      renewed = active;
      api('PUT').then((r) => { if (r.status === 401) expire(); }).catch(() => { renewed = 0; });
    };
    for (const t of ['pointerdown', 'keydown', 'wheel', 'touchstart']) window.addEventListener(t, onActivity, { capture: true, passive: true });
    const check = () => api('GET').then((r) => r.json()).then((s) => { if (!s.email) expire(); }).catch(() => {});
    setInterval(check, 60e3);
    document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'visible') check(); });
  }
  // login kode: kirim form ke /api/login, pesan gagal di `msg`
  const codeForm = (form, msg, body, done) => {
    form.onsubmit = async (e) => {
      e.preventDefault();
      const btn = form.querySelector('button');
      btn.disabled = true;
      msg.textContent = 'Mohon tunggu…';
      try {
        const r = await api('POST', body());
        const d = await r.json().catch(() => ({}));
        msg.textContent = r.ok ? '' : d.error || 'Gagal. Coba lagi.';
        if (r.ok) done(d);
      } catch (err) { msg.textContent = 'Tidak bisa menghubungi server. Coba lagi.'; }
      btn.disabled = false;
    };
  };
  // email di luar daftar akses: masuk dengan kode yang dibuat tim WEI
  function showCodeLogin(msg) {
    $('#lcode').hidden = false;
    // email terdaftar: cukup email. Kode akses (dari tim WEI) opsional, dibuka lewat tautan
    $('#tcode').onclick = (e) => { e.preventDefault(); $('#ccode').hidden = false; $('#ccode').required = true; $('#ccode').focus(); e.target.hidden = true; };
    codeForm($('#fcode'), msg, () => ($('#ccode').hidden ? { email: $('#cmail').value } : { email: $('#cmail').value, code: $('#ccode').value }), () => location.reload());
  }
  // tim WEI: buat kode untuk satu email lalu teruskan sendiri
  function setupInvite() {
    const dlg = $('#dinv'), msg = $('#imsg'), copy = $('#icopy');
    let text = '';
    $('#invite').hidden = false;
    $('#invite').onclick = () => { $('#finv').reset(); $('#iout').hidden = true; msg.textContent = ''; dlg.showModal(); };
    $('#imail').oninput = () => { $('#iout').hidden = true; }; // kode lama tidak berlaku untuk email yang sedang diketik
    codeForm($('#finv'), msg, () => ({ invite: $('#imail').value }), (d) => {
      $('#icode').textContent = d.code;
      $('#iinfo').textContent = `Untuk ${d.email}, berlaku sampai ${d.until}.`;
      text = `Kode akses Dashboard Affiliate NPURE\nLink: ${location.origin}\nEmail: ${d.email}\nKode: ${d.code}\nBerlaku sampai ${d.until}.`;
      copy.textContent = 'Salin pesan';
      $('#iout').hidden = false;
    });
    copy.onclick = () => navigator.clipboard.writeText(text).then(() => { copy.textContent = 'Tersalin'; })
      .catch(() => { msg.textContent = 'Tidak bisa menyalin otomatis. Blok kodenya lalu salin manual.'; });
  }
  async function showLogin(cfg) {
    $('.shell').hidden = true;
    $('#login').hidden = false;
    const msg = $('#lmsg');
    if (cfg.codeLogin) showCodeLogin(msg); // sebelum skrip Google: tetap tampil walau tombol Google gagal termuat
    if (!cfg.clientId) { msg.textContent = 'Login belum diatur. Hubungi tim Warna Emas Indonesia.'; return; }
    await new Promise((res, rej) => { const s = document.createElement('script'); s.src = 'https://accounts.google.com/gsi/client'; s.onload = res; s.onerror = rej; document.head.appendChild(s); })
      .catch(() => { msg.textContent = 'Tombol login Google tidak termuat. Cek koneksi lalu muat ulang.'; });
    if (!window.google?.accounts) return;
    google.accounts.id.initialize({ client_id: cfg.clientId, ux_mode: 'popup', callback: async ({ credential }) => {
      msg.textContent = 'Memeriksa akses…';
      try {
        const r = await api('POST', { credential });
        if (r.ok) return location.reload();
        const d = await r.json().catch(() => ({}));
        msg.textContent = r.status === 403 ? `${d.error || 'Akun ini belum punya akses.'} Hubungi tim Warna Emas Indonesia.` : d.error || 'Login gagal. Coba lagi.';
      } catch (e) { msg.textContent = 'Tidak bisa menghubungi server. Coba lagi.'; }
    } });
    google.accounts.id.renderButton($('#gbtn'), { theme: 'outline', size: 'large', text: 'signin_with', locale: 'id' });
  }
  async function start() {
    const me = await (await api('GET')).json();
    if (!me.email) return showLogin(me);
    $('#login').hidden = true;
    $('.shell').hidden = false;
    $('#who').innerHTML = `<b>${b(me.name || '')}</b><br>${b(me.email)}`;
    $('#main').innerHTML = '<section class="card"><h2>Memuat data…</h2><p class="cap">Biasanya selesai dalam beberapa detik.</p></section>';
    watchSession();
    if (me.canInvite) setupInvite();
    const [r, geo] = await Promise.all([fetch('/api/data', { credentials: 'same-origin' }), fetch('/peta-indonesia.json').then((x) => (x.ok ? x.json() : null)).catch(() => null)]);
    if (r.status === 401) return expire();
    const body = await r.json();
    if (!r.ok) { $('#main').innerHTML = `<section class="card"><h2>Dashboard gagal dimuat</h2><p class="cap">${b(body.error || 'Coba muat ulang halaman.')}</p></section>`; return; }
    K = body; GEO = geo; u.mi = Math.max(0, K.months.length - 1);
    window.addEventListener('hashchange', route);
    route();
  }
  $('#logout').addEventListener('click', async () => { await api('DELETE').catch(() => {}); location.hash = ''; expire(); });
  start().catch(() => { $('.shell').hidden = false; $('#main').innerHTML = '<section class="card"><h2>Dashboard gagal dimuat</h2><p class="cap">Periksa koneksi lalu muat ulang halaman.</p></section>'; });
})();
