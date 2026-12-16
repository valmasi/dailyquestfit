// DailyQuestFit engine: one deterministic 2D canvas scene per Short.
// boot(spec) loads assets; seek(t) draws the frame at time t (seconds). Nothing depends on wall-clock time.
// Layout rule: during the video, text stays inside SAFE (YouTube Shorts UI covers the top bar, the bottom
// caption/title area and the right-hand buttons). Frame 0 is the thumbnail and may use the full frame.
'use strict';
const W = 1080, H = 1920;
const SAFE = { x0: 50, x1: 930, y0: 190, y1: 1480 };
const C = { bg0: '#060a13', bg1: '#0c1730', cyan: '#3ef2ff', cyanDim: 'rgba(62,242,255,.35)', gold: '#ffc94a',
  hot: '#ff5a2a', red: '#ff3b4e', white: '#f4f7ff', grey: '#8a96b0', panel: 'rgba(8,20,40,.82)' };
const cv = document.getElementById('c'), ctx = cv.getContext('2d');
let S = null; const IMG = {}; let BOXES = [];

// ---------- helpers ----------
const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
const lerp = (a, b, t) => a + (b - a) * t;
const ease = t => t < .5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
const easeOut = t => 1 - Math.pow(1 - clamp(t), 3);
const back = t => { t = clamp(t); const c = 1.70158; return 1 + (c + 1) * Math.pow(t - 1, 3) + c * Math.pow(t - 1, 2); };
const win = (t, a, b) => clamp((t - a) / (b - a));
function rnd(i) { const x = Math.sin(i * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); }
function rr(x, y, w, h, r) { ctx.beginPath(); ctx.moveTo(x + r, y); ctx.arcTo(x + w, y, x + w, y + h, r); ctx.arcTo(x + w, y + h, x, y + h, r); ctx.arcTo(x, y + h, x, y, r); ctx.arcTo(x, y, x + w, y, r); ctx.closePath(); }
function font(px, fam = 'Anton', wt = '') { ctx.font = `${wt} ${px}px ${fam}`.trim(); }
function box(name, x, y, w, h, inVideo = true) {
  const m = ctx.getTransform(), pts = [[x, y], [x + w, y], [x, y + h], [x + w, y + h]].map(([a, b]) => [m.a * a + m.c * b + m.e, m.b * a + m.d * b + m.f]);
  const xs = pts.map(p => p[0]), ys = pts.map(p => p[1]);
  if (ctx.globalAlpha < .15) return;          // invisible text does not count
  BOXES.push({ name, x: Math.min(...xs), y: Math.min(...ys), w: Math.max(...xs) - Math.min(...xs), h: Math.max(...ys) - Math.min(...ys), inVideo });
}

function text(s, x, y, o = {}) {
  // o: size, fam, wt, fill, stroke, sw, align, glow, maxW, name
  const size = o.size || 80; font(size, o.fam || 'Anton', o.wt || '');
  ctx.textAlign = o.align || 'center'; ctx.textBaseline = 'alphabetic';
  let w = ctx.measureText(s).width;
  if (o.maxW && w > o.maxW) { const k = o.maxW / w; font(size * k, o.fam || 'Anton', o.wt || ''); w = o.maxW; }
  ctx.lineJoin = 'round';
  if (o.glow) { ctx.save(); ctx.shadowColor = o.glow; ctx.shadowBlur = o.glowBlur || 30; ctx.fillStyle = o.fill || C.white; ctx.fillText(s, x, y); ctx.restore(); }
  if (o.stroke) { ctx.strokeStyle = o.stroke; ctx.lineWidth = o.sw || size * .16; ctx.strokeText(s, x, y); }
  ctx.fillStyle = o.fill || C.white; ctx.fillText(s, x, y);
  const x0 = (o.align === 'left') ? x : (o.align === 'right') ? x - w : x - w / 2;
  if (o.name) box(o.name, x0, y - size * .82, w, size, o.inVideo !== false);
  return w;
}

// ---------- background ----------
function background(t, warm = 0) {
  const g = ctx.createLinearGradient(0, 0, 0, H);
  g.addColorStop(0, C.bg1); g.addColorStop(.55, C.bg0); g.addColorStop(1, '#04060c');
  ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
  // perspective floor grid
  ctx.save(); ctx.globalAlpha = .55; ctx.strokeStyle = 'rgba(62,242,255,.16)'; ctx.lineWidth = 2;
  const hy = 1060, fy = H;
  for (let i = -12; i <= 12; i++) { ctx.beginPath(); ctx.moveTo(W / 2 + i * 26, hy); ctx.lineTo(W / 2 + i * 260, fy); ctx.stroke(); }
  const sc = (t * .35) % 1;
  for (let j = 0; j < 14; j++) { const z = (j + sc) / 14, y = hy + (fy - hy) * z * z; ctx.globalAlpha = .55 * z; ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke(); }
  ctx.restore();
  // horizon glow
  const hg = ctx.createRadialGradient(W / 2, 1060, 10, W / 2, 1060, 700);
  hg.addColorStop(0, warm ? 'rgba(255,170,60,.28)' : 'rgba(62,242,255,.20)'); hg.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.fillStyle = hg; ctx.fillRect(0, 300, W, 1500);
  // floating motes
  for (let i = 0; i < 46; i++) {
    const x = rnd(i) * W, sp = 20 + rnd(i + 9) * 50, y = (H - ((t * sp + rnd(i + 3) * H) % H)), r = 1 + rnd(i + 5) * 3;
    ctx.globalAlpha = .25 + .35 * Math.sin(t * 2 + i); ctx.fillStyle = i % 5 ? C.cyan : C.gold;
    ctx.beginPath(); ctx.arc(x, y, r, 0, 7); ctx.fill();
  }
  ctx.globalAlpha = 1;
  // vignette
  const v = ctx.createRadialGradient(W / 2, H / 2, 500, W / 2, H / 2, 1250);
  v.addColorStop(0, 'rgba(0,0,0,0)'); v.addColorStop(1, 'rgba(0,0,0,.65)');
  ctx.fillStyle = v; ctx.fillRect(0, 0, W, H);
}

// ---------- the exercising character ----------
function repState(t) {
  const R = S.reps;
  for (let i = 0; i < R.length; i++) {
    const [a, b] = R[i];
    if (t >= a && t < b) return { i, p: (t - a) / (b - a) };
  }
  if (R.length && t >= R[R.length - 1][1]) return { i: R.length, p: 0 };
  return { i: -1, p: 0 };
}
function frameIndex(p) {
  const n = S.ex.count;
  // down 50%, hold 6% at bottom, up 44%: a controlled lowering, a slightly faster press
  let u;
  if (p < .50) u = ease(p / .50); else if (p < .56) u = 1; else u = 1 - ease((p - .56) / .44);
  return Math.round(u * (n - 1));
}
function drawSprite(kind, idx, alpha = 1, clipX = null) {
  const e = S.ex, im = IMG[`${kind}_${idx}`]; if (!im) return;
  const s = e.scale, x = e.cx - e.ux * s, y = e.floor - e.uy * s;
  ctx.save(); ctx.globalAlpha *= alpha;     // multiply: the frame fades the whole character via the outer alpha
  if (clipX !== null) { ctx.beginPath(); ctx.rect(0, 0, clipX, H); ctx.clip(); }
  ctx.drawImage(im, x, y, im.width * s, im.height * s);
  ctx.restore();
}
function bodyX() { const e = S.ex; return e.cx + ((e.ub[0] + e.ub[2]) / 2 - e.ux) * e.scale; }
function floorGlow(t, warm) {
  const e = { ...S.ex, cx: bodyX() }; const g = ctx.createRadialGradient(e.cx, e.floor + 8, 10, e.cx, e.floor + 8, 560);
  g.addColorStop(0, warm ? 'rgba(255,190,80,.40)' : 'rgba(62,242,255,.30)'); g.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.save(); ctx.translate(e.cx, e.floor + 8); ctx.scale(1, .12); ctx.translate(-e.cx, -(e.floor + 8));
  ctx.fillStyle = g; ctx.fillRect(e.cx - 600, e.floor - 600, 1200, 1200); ctx.restore();
  ctx.save(); ctx.strokeStyle = warm ? 'rgba(255,201,74,.7)' : 'rgba(62,242,255,.6)'; ctx.lineWidth = 3;
  ctx.beginPath(); ctx.ellipse(e.cx, e.floor + 8, 470, 26, 0, 0, 7); ctx.stroke(); ctx.restore();
}
function scanLevel(t) {   // 0 = normal skin, 1 = fully scanned; returns sweep fraction
  const sc = S.scan; if (!sc) return 0;
  if (t < sc.t0) return 0; if (t < sc.t0 + .55) return ease((t - sc.t0) / .55);
  if (t < sc.t1 - .45) return 1; if (t < sc.t1) return 1 - ease((t - (sc.t1 - .45)) / .45); return 0;
}
function character(t) {
  const rs = repState(t), idx = rs.i >= 0 && rs.i < S.reps.length ? frameIndex(rs.p) : 0;
  const lvl = scanLevel(t), e = S.ex;
  floorGlow(t, false);
  drawSprite('pose', idx);
  if (lvl > 0) {
    // the scan sweeps left-to-right over the body: x range of the body on screen
    const bx0 = e.cx - (e.ux - e.ub[0]) * e.scale, bx1 = e.cx + (e.ub[2] - e.ux) * e.scale;
    const sx = lerp(bx0 - 40, bx1 + 40, lvl);
    drawSprite('scan', idx, 1, sx);
    // pulse the glowing muscles on the effort phase of the rep (the press)
    if (lvl >= 1) { ctx.save(); ctx.globalCompositeOperation = 'lighter'; drawSprite('scan', idx, .10 + .14 * Math.max(0, Math.sin(rs.p * Math.PI * 2 - .6))); ctx.restore(); }
    if (lvl < 1) {   // the scan line
      ctx.save(); const g = ctx.createLinearGradient(sx - 60, 0, sx + 8, 0);
      g.addColorStop(0, 'rgba(62,242,255,0)'); g.addColorStop(1, 'rgba(62,242,255,.55)');
      ctx.fillStyle = g; ctx.fillRect(sx - 60, e.floor - 760, 68, 800);
      ctx.fillStyle = '#e8feff'; ctx.shadowColor = C.cyan; ctx.shadowBlur = 30; ctx.fillRect(sx - 3, e.floor - 760, 6, 800); ctx.restore();
    }
  }
  return { rs, idx, lvl };
}

// camera: slow push-in on the working muscles while the scan is on
function camera(t) {
  const e = S.ex, lv = scanLevel(t), sc = S.scan;
  const g = e.glow.filter(Boolean); const gx = g.length ? g.reduce((s, p) => s + p[0], 0) / g.length : e.ux, gy = g.length ? g.reduce((s, p) => s + p[1], 0) / g.length : e.uy;
  const fx = e.cx + (gx - e.ux) * e.scale, fy = e.floor + (gy - e.uy) * e.scale;
  const on = sc ? ease(clamp((t - sc.t0) / 1.2)) * (1 - ease(clamp((t - (sc.t1 - .6)) / .6))) : 0;
  return { x: fx, y: fy, z: 1 + .28 * on };
}

// ---------- HUD pieces ----------
function panel(x, y, w, h, o = {}) {
  ctx.save();
  ctx.shadowColor = o.glow || C.cyan; ctx.shadowBlur = 40;
  rr(x, y, w, h, 18); ctx.fillStyle = o.fill || C.panel; ctx.fill();
  ctx.shadowBlur = 0; ctx.lineWidth = 3; ctx.strokeStyle = o.stroke || C.cyan; ctx.stroke();
  // corner brackets
  ctx.lineWidth = 6; ctx.strokeStyle = o.stroke || C.cyan; const L = 34;
  for (const [cx, cy, dx, dy] of [[x, y, 1, 1], [x + w, y, -1, 1], [x, y + h, 1, -1], [x + w, y + h, -1, -1]]) {
    ctx.beginPath(); ctx.moveTo(cx + dx * L, cy - dy * 8); ctx.lineTo(cx - dx * 8, cy - dy * 8); ctx.lineTo(cx - dx * 8, cy + dy * L); ctx.stroke();
  }
  // scan lines
  ctx.globalAlpha = .07; ctx.fillStyle = '#fff';
  for (let yy = y + 6; yy < y + h; yy += 7) ctx.fillRect(x + 6, yy, w - 12, 2);
  ctx.restore();
}

function questWindow(t) {
  const q = S.quest; const a = q.t0, b = q.t1;
  if (t < a - .01 || t > b + .5) return;
  const inn = back(win(t, a, a + .35)), out = ease(win(t, b, b + .4));
  // panel collapses upward into the tracker at the end
  const w = lerp(860, 600, out), h = lerp(560, 110, out), x = (W - w) / 2, y = lerp(560, 200, out);
  ctx.save(); ctx.globalAlpha = clamp(inn * (1 - out * 1.6));
  ctx.translate(W / 2, y + h / 2); ctx.scale(lerp(.6, 1, inn), lerp(.2, 1, inn)); ctx.translate(-W / 2, -(y + h / 2));
  panel(x, y, w, h);
  // glitch slice on entry
  if (t - a < .25) { ctx.globalAlpha = .5; ctx.fillStyle = C.cyan; ctx.fillRect(x, y + h * rnd(Math.floor(t * 40)), w, 10); ctx.globalAlpha = clamp(inn * (1 - out * 1.6)); }
  text('!  DAILY QUEST  !', W / 2, y + 92, { size: 54, fam: 'Orbitron', wt: 900, fill: C.cyan, glow: C.cyan, name: 'quest_title' });
  ctx.fillStyle = C.cyanDim; ctx.fillRect(x + 60, y + 128, w - 120, 3);
  text(q.objective, W / 2, y + 232, { size: 96, fill: C.white, maxW: w - 100, name: 'quest_obj' });
  text(q.detail, W / 2, y + 300, { size: 42, fam: 'Rajdhani', wt: 700, fill: C.grey, maxW: w - 100, name: 'quest_detail' });
  text('REWARD', x + 90, y + 410, { size: 40, fam: 'Orbitron', wt: 700, fill: C.grey, align: 'left', name: 'quest_rlabel' });
  text(q.reward, x + w - 90, y + 414, { size: 64, fill: C.gold, align: 'right', glow: 'rgba(255,201,74,.6)', name: 'quest_reward' });
  text(q.penalty, W / 2, y + 500, { size: 34, fam: 'Rajdhani', wt: 600, fill: 'rgba(244,247,255,.55)', maxW: w - 100, name: 'quest_pen' });
  ctx.restore();
}

// Boss HP bar (2026-12-06): each finished rep chunks the boss's HP (hit flash + shake, a pale "damage lag" bar
// catches up), the last rep shatters the bar and the HUD says BOSS DEFEATED. Without quest.boss: the old progress bar.
function tracker(t, rs) {
  const q = S.quest, n = S.reps.length, boss = q.boss, tEnd = n ? S.reps[n - 1][1] : 0;
  const tOff = boss ? S.outro.t0 + 1.0 : S.outro.t0 + .2;
  if (t < q.t1 + .3 || t > tOff) return;
  const a = easeOut(win(t, q.t1 + .3, q.t1 + .7)) * (boss ? 1 - clamp((t - (tOff - .3)) / .3) : 1);
  const done = Math.min(n, Math.max(0, rs.i));
  // time since the latest finished rep (the hit)
  let hitD = 9; for (let i = 0; i < n; i++) { const d = t - S.reps[i][1]; if (d >= 0 && d < hitD) hitD = d; }
  const shake = boss && hitD < .22 ? Math.sin(hitD * 120) * 7 * (1 - hitD / .22) : 0;
  ctx.save(); ctx.globalAlpha = a; ctx.translate(shake, 0);
  panel(60, 200, 600, 112, { fill: 'rgba(6,16,34,.78)', stroke: boss ? C.red : C.cyan, glow: boss ? C.red : C.cyan });
  const px = 400, pw = 230;
  if (!boss) {
    text('DAILY QUEST', 92, 246, { size: 30, fam: 'Orbitron', wt: 800, fill: C.cyan, align: 'left', name: 'trk_title' });
    text(`${q.short} ${done}/${n}`, 92, 294, { size: 44, fam: 'Rajdhani', wt: 700, fill: C.white, align: 'left', name: 'trk_obj' });
    const f = (done + (rs.i >= 0 && rs.i < n ? rs.p : 0)) / n;
    rr(px, 270, pw, 22, 11); ctx.fillStyle = 'rgba(255,255,255,.12)'; ctx.fill();
    rr(px, 270, Math.max(22, pw * f), 22, 11); ctx.fillStyle = C.gold; ctx.shadowColor = C.gold; ctx.shadowBlur = 16; ctx.fill();
    ctx.restore(); return;
  }
  const dead = t >= tEnd, dd = t - tEnd;
  text('BOSS: ' + boss, 92, 246, { size: 30, fam: 'Orbitron', wt: 800, fill: C.red, align: 'left', maxW: 540, name: 'trk_title' });
  if (dead) text('BOSS DEFEATED', 92, 294, { size: 44, fam: 'Rajdhani', wt: 700, fill: C.gold, align: 'left', glow: 'rgba(255,201,74,.7)', name: 'trk_obj' });
  else text(`${q.short} ${done}/${n}`, 92, 294, { size: 44, fam: 'Rajdhani', wt: 700, fill: C.white, align: 'left', maxW: 290, name: 'trk_obj' });
  const by = 262, bh = 30;
  if (!dead) {
    const hp = 1 - done / n, lag = hitD < .45 ? Math.min(1, hp + (1 / n) * (1 - easeOut(clamp((hitD - .12) / .33)))) : hp;
    rr(px, by, pw, bh, 6); ctx.fillStyle = 'rgba(255,255,255,.10)'; ctx.fill();
    if (lag > hp) { rr(px, by, pw * lag, bh, 6); ctx.fillStyle = 'rgba(255,230,230,.85)'; ctx.fill(); }
    if (hp > 0) {
      ctx.save(); rr(px, by, Math.max(12, pw * hp), bh, 6);
      const g = ctx.createLinearGradient(0, by, 0, by + bh); g.addColorStop(0, '#ff7a6a'); g.addColorStop(1, '#c4102a');
      ctx.fillStyle = hitD < .1 ? '#fff' : g; ctx.shadowColor = C.red; ctx.shadowBlur = 18; ctx.fill(); ctx.restore();
    }
    ctx.strokeStyle = 'rgba(6,10,19,.75)'; ctx.lineWidth = 3;       // one notch per rep
    for (let i = 1; i < n; i++) { ctx.beginPath(); ctx.moveTo(px + pw * i / n, by + 3); ctx.lineTo(px + pw * i / n, by + bh - 3); ctx.stroke(); }
    rr(px, by, pw, bh, 6); ctx.strokeStyle = 'rgba(255,255,255,.55)'; ctx.lineWidth = 2; ctx.stroke();
  } else if (dd < 1.0) {
    // the frame of the bar bursts into shards that fly out and fall
    for (let k = 0; k < 12; k++) {
      const sx = px + pw * (k + .5) / 12, vx = (rnd(k + 40) - .5) * 520, vy = -120 - rnd(k + 60) * 260;
      const x = sx + vx * dd, y = by + bh / 2 + vy * dd + 900 * dd * dd, r = dd * (rnd(k + 80) - .5) * 14;
      ctx.save(); ctx.globalAlpha = a * (1 - clamp((dd - .5) / .5)); ctx.translate(x, y); ctx.rotate(r);
      ctx.fillStyle = k % 3 ? C.red : '#fff'; ctx.shadowColor = C.red; ctx.shadowBlur = 14;
      ctx.beginPath(); ctx.moveTo(-10, -9); ctx.lineTo(12, -4); ctx.lineTo(4, 11); ctx.closePath(); ctx.fill(); ctx.restore();
    }
    if (dd < .2) { ctx.save(); ctx.globalAlpha = a * (1 - dd / .2); ctx.fillStyle = '#fff'; rr(px - 10, by - 10, pw + 20, bh + 20, 10); ctx.fill(); ctx.restore(); }
  }
  ctx.restore();
}

function repPop(t, rs) {
  // a big number pops at the top of each finished rep
  for (let i = 0; i < S.reps.length; i++) {
    const end = S.reps[i][1], d = t - end;
    if (d >= 0 && d < .7 && t < S.outro.t0) {
      const k = back(d / .25), fade = 1 - clamp((d - .35) / .35);
      ctx.save(); ctx.globalAlpha = fade;
      ctx.translate(850, 960 - d * 60); ctx.scale(k, k);
      text(String(i + 1), 0, 0, { size: 190, fill: C.gold, stroke: '#1a0d00', sw: 14, glow: 'rgba(255,201,74,.8)', glowBlur: 50, name: 'rep_pop' });
      ctx.restore();
      // ring burst at the hands
      ctx.save(); ctx.globalAlpha = .6 * (1 - d / .7); ctx.strokeStyle = C.cyan; ctx.lineWidth = 6;
      ctx.beginPath(); ctx.ellipse(bodyX(), S.ex.floor + 8, 200 + d * 600, 18 + d * 50, 0, 0, 7); ctx.stroke(); ctx.restore();
    }
  }
}

function scanCallout(t, st) {
  const sc = S.scan; if (!sc || st.lvl <= 0) return;
  const a = clamp((t - sc.t0 - .35) / .3) * (1 - clamp((t - (sc.t1 - .4)) / .3));
  if (a <= 0) return;
  const e = S.ex, gc = (e.glow && e.glow[st.idx]) || [e.ux, e.uy - 200];
  let tx = e.cx + (gc[0] - e.ux) * e.scale, ty = e.floor + (gc[1] - e.uy) * e.scale;
  if (st.cam) { tx = st.cam.x + (tx - st.cam.x) * st.cam.z; ty = st.cam.y + (ty - st.cam.y) * st.cam.z; }
  ctx.save(); ctx.globalAlpha = a;
  // target reticle on the working muscles
  const rot = t * 1.8; ctx.strokeStyle = C.hot; ctx.lineWidth = 5; ctx.shadowColor = C.hot; ctx.shadowBlur = 20;
  for (let k = 0; k < 4; k++) { ctx.beginPath(); ctx.arc(tx, ty, 92, rot + k * Math.PI / 2, rot + k * Math.PI / 2 + .9); ctx.stroke(); }
  ctx.beginPath(); ctx.arc(tx, ty, 10, 0, 7); ctx.fillStyle = C.hot; ctx.fill();
  // leader line up to the label
  const lx = 300, ly = 560;
  ctx.lineWidth = 4; ctx.beginPath(); ctx.moveTo(tx - 60, ty - 70); ctx.lineTo(tx - 60, ly + 30); ctx.lineTo(lx + 470, ly + 30); ctx.stroke();
  ctx.shadowBlur = 0;
  panel(70, 380, 720, 190 + 52 * (sc.secondary.length ? 1 : 0), { stroke: C.hot, glow: C.hot, fill: 'rgba(30,8,4,.80)' });
  text('MUSCLE SCAN', 110, 432, { size: 32, fam: 'Orbitron', wt: 800, fill: C.hot, align: 'left', name: 'scan_title' });
  text(sc.primary, 110, 515, { size: 72, fill: C.white, align: 'left', maxW: 650, name: 'scan_primary' });
  if (sc.secondary.length) text('+ ' + sc.secondary, 112, 572, { size: 40, fam: 'Rajdhani', wt: 700, fill: C.gold, align: 'left', maxW: 640, name: 'scan_secondary' });
  ctx.restore();
}

function factCard(t) {
  const f = S.fact; if (!f || t < f.t0 || t > f.t1 + .3) return;
  const a = easeOut(win(t, f.t0, f.t0 + .3)) * (1 - clamp((t - f.t1) / .3));
  ctx.save(); ctx.globalAlpha = a; ctx.translate(0, (1 - a) * 40);
  panel(70, 380, 860, 250, { stroke: C.gold, glow: C.gold, fill: 'rgba(28,20,4,.84)' });
  text('LORE UNLOCKED', 110, 432, { size: 32, fam: 'Orbitron', wt: 800, fill: C.gold, align: 'left', name: 'fact_title' });
  const lines = f.lines;
  lines.forEach((l, i) => text(l, 110, 505 + i * 62, { size: 54, fam: 'Rajdhani', wt: 700, fill: C.white, align: 'left', maxW: 780, name: 'fact_line' }));
  if (f.source) text(f.source, 110, 610, { size: 26, fam: 'Rajdhani', wt: 600, fill: 'rgba(244,247,255,.5)', align: 'left', maxW: 780, name: 'fact_src' });
  ctx.restore();
}

function captions(t) {
  const cs = S.captions || []; const c = cs.find(c => t >= c.t0 && t < c.t1); if (!c) return;
  const a = easeOut(win(t, c.t0, c.t0 + .12));
  ctx.save(); ctx.globalAlpha = a;
  const y = 1395, size = 76; font(size, 'Montserrat', 900);
  const words = c.words; const sp = ctx.measureText(' ').width * 1.6;
  const widths = words.map(w => ctx.measureText(w.w.toUpperCase()).width);
  let total = widths.reduce((s, x) => s + x, 0) + sp * (words.length - 1);
  const k = Math.min(1, 800 / total); font(size * k, 'Montserrat', 900); total *= k;
  const CX = 490; let x = CX - total / 2;
  ctx.textAlign = 'left'; ctx.lineJoin = 'round';
  words.forEach((w, i) => {
    const on = t >= w.t0, s = w.w.toUpperCase(), ww = widths[i] * k;
    ctx.save();
    if (on && t < w.t1 + .05) { ctx.translate(x + ww / 2, y - 20); ctx.scale(1.08, 1.08); ctx.translate(-(x + ww / 2), -(y - 20)); }
    ctx.strokeStyle = '#000'; ctx.lineWidth = 16 * k; ctx.strokeText(s, x, y);
    ctx.fillStyle = on ? (w.hl ? C.gold : C.white) : 'rgba(244,247,255,.55)'; ctx.fillText(s, x, y);
    ctx.restore(); x += ww + sp * k;
  });
  box('caption', CX - total / 2, y - size * .8, total, size, true);
  ctx.restore();
}

// ---------- kinetic hook (2026-12-10) ----------
// Frame 0 stays the still thumbnail, but from the first video frame the hook MOVES: an impact punch-in with a short
// shake (+ boom SFX), a gold shockwave off LV.99, then a slow push-in while an XP bar charges LV.1 -> LV.99 until the
// quest opens (+ riser SFX). Short #1 lost 72.5% of feed viewers at the swipe on a near-static opening.
function hookKick(t) {
  const im = S.hook.impact ?? .06, d = t - im, end = S.hook.t1;
  if (t <= 0) return null;
  const punch = d < 0 ? 0 : .07 * Math.exp(-d * 9);                     // snap in, settle
  const push = .045 * ease(clamp(t / end));                             // then a slow camera push toward LV.99
  const sh = d < 0 ? 0 : 13 * Math.exp(-d * 11);
  return { z: 1 + punch + push, dx: sh * Math.sin(d * 71), dy: sh * Math.cos(d * 53), d, charge: clamp((t - im - .12) / Math.max(.4, end - im - .4)) };
}
function shockwave(d) {
  if (d < 0 || d > .55) return;
  const p = d / .55; ctx.save(); ctx.globalAlpha = (1 - p) * .9; ctx.strokeStyle = C.gold; ctx.shadowColor = C.gold; ctx.shadowBlur = 40;
  ctx.lineWidth = 26 * (1 - p) + 3; ctx.beginPath(); ctx.ellipse(800, 1000, 120 + 520 * easeOut(p), 160 + 700 * easeOut(p), 0, 0, 7); ctx.stroke(); ctx.restore();
}
function chargeBar(y, k) {
  const x0 = 150, x1 = 930, h = 20, f = k.charge, xf = lerp(x0, x1, f);
  ctx.save(); rr(x0, y, x1 - x0, h, h / 2); ctx.fillStyle = 'rgba(6,16,34,.85)'; ctx.fill(); ctx.strokeStyle = 'rgba(62,242,255,.6)'; ctx.lineWidth = 3; ctx.stroke();
  if (f > 0) {
    const g = ctx.createLinearGradient(x0, 0, x1, 0); g.addColorStop(0, C.cyan); g.addColorStop(1, C.gold);
    ctx.save(); rr(x0, y, x1 - x0, h, h / 2); ctx.clip(); ctx.fillStyle = g; ctx.shadowColor = C.gold; ctx.shadowBlur = 24; ctx.fillRect(x0, y, xf - x0, h); ctx.restore();
    ctx.fillStyle = '#fff'; ctx.shadowColor = '#fff'; ctx.shadowBlur = 30; ctx.beginPath(); ctx.arc(xf, y + h / 2, 15 + 4 * Math.sin(k.d * 30), 0, 7); ctx.fill();
  }
  ctx.restore();
}

// ---------- hook = thumbnail composition ----------
function hookScene(t, alpha = 1, inVideo = false, kick = null) {
  const hk = S.hook; ctx.save(); ctx.globalAlpha = alpha;
  // split background: cold grey left, gold aura right
  const lg = ctx.createLinearGradient(0, 0, W, 0);
  lg.addColorStop(0, 'rgba(70,80,100,.55)'); lg.addColorStop(.48, 'rgba(20,28,44,.2)'); lg.addColorStop(.52, 'rgba(255,170,50,.12)'); lg.addColorStop(1, 'rgba(255,170,50,.45)');
  ctx.fillStyle = lg; ctx.fillRect(0, 0, W, H);
  // the world (rays, figures, tags) punches and shakes; the headline stays put so it never leaves the safe area
  if (kick) { ctx.save(); ctx.translate(W / 2 + kick.dx, 1000 + kick.dy); ctx.scale(kick.z, kick.z); ctx.translate(-W / 2 - 60 * (kick.z - 1) / .1, -1000); }
  // god rays behind AFTER
  ctx.save(); ctx.translate(810, 1000); ctx.rotate(t * .25); ctx.globalAlpha = alpha * .22; ctx.fillStyle = C.gold;
  for (let i = 0; i < 12; i++) { ctx.rotate(Math.PI / 6); ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(-60, -900); ctx.lineTo(60, -900); ctx.fill(); }
  ctx.restore();
  // figures
  const z = 1 + .03 * Math.sin(t * 2.2);
  const fig = (im, cx, hgt, filt, glow, maxW) => {      // height-led, but a wide gag pose must not cross the split line
    if (!im) return; const s = Math.min(hgt / im.height, maxW / im.width); hgt = im.height * s; const w = im.width * s;
    ctx.save(); ctx.translate(cx, 1540); ctx.scale(z, z);
    if (glow) { ctx.shadowColor = glow; ctx.shadowBlur = 60; }
    if (filt) ctx.filter = filt;
    ctx.drawImage(im, -w / 2, -hgt, w, hgt); ctx.restore();
  };
  fig(IMG.stand_lv1, 285, 1020, 'saturate(.6) brightness(.88)', null, 470);
  fig(IMG.stand_lv99, 800, 1080, 'saturate(1.15) brightness(1.06)', 'rgba(255,190,70,.9)', 560);
  // split line
  ctx.save(); ctx.strokeStyle = '#fff'; ctx.lineWidth = 8; ctx.shadowColor = C.cyan; ctx.shadowBlur = 30;
  ctx.beginPath(); ctx.moveTo(585, 560); ctx.lineTo(495, 1700); ctx.stroke(); ctx.restore();
  // arrow chevrons
  for (let i = 0; i < 3; i++) {
    const ph = (t * 2.5 - i * .25) % 1; ctx.save(); ctx.globalAlpha = alpha * (.35 + .65 * (1 - Math.abs(ph - .5) * 2));
    ctx.translate(462 + i * 46, 800); ctx.fillStyle = C.gold; ctx.shadowColor = C.gold; ctx.shadowBlur = 20;
    ctx.beginPath(); ctx.moveTo(0, -50); ctx.lineTo(36, 0); ctx.lineTo(0, 50); ctx.lineTo(-14, 50); ctx.lineTo(22, 0); ctx.lineTo(-14, -50); ctx.fill(); ctx.restore();
  }
  // tags
  const tag = (s, x, y, bg, fg, rot) => {
    ctx.save(); ctx.translate(x, y); ctx.rotate(rot); font(84, 'Anton'); const w = ctx.measureText(s).width + 50;
    ctx.fillStyle = bg; ctx.shadowColor = 'rgba(0,0,0,.6)'; ctx.shadowBlur = 20; rr(-w / 2, -62, w, 96, 12); ctx.fill();
    ctx.shadowBlur = 0; ctx.fillStyle = fg; ctx.textAlign = 'center'; ctx.fillText(s, 0, 14); ctx.restore();
  };
  const TG = hk.tags || [['BEFORE', C.red, '#fff'], ['AFTER', C.gold, '#1a1000']];   // quest3d form checks: WRONG / RIGHT
  tag(TG[0][0], 270, 1640, TG[0][1], TG[0][2], -.04);
  tag(TG[1][0], 815, 1640, TG[1][1], TG[1][2], .04);
  const P = hk.progress;
  if (P) {   // the difference AND the time: Day 1 reps vs the Day-N rep goal, plus minutes a day (an honest goal, not a body promise)
    // the REPS are the big number (2026-12-08: "DAY 30" under the muscular figure read as a 30-day body change)
    text(`${P.start} ${P.unit}`, 270, 1752, { size: 74, fill: C.white, stroke: '#05070d', sw: 8, inVideo: false });
    text('DAY 1', 270, 1806, { size: 40, fam: 'Orbitron', wt: 900, fill: 'rgba(255,255,255,.75)', inVideo: false });
    text(`${P.goal} ${P.unit}`, 815, 1752, { size: 74, fill: C.gold, stroke: '#1a0d00', sw: 8, glow: 'rgba(255,201,74,.6)', inVideo: false });
    text(`DAY ${P.days} GOAL`, 815, 1806, { size: 40, fam: 'Orbitron', wt: 900, fill: C.gold, glow: C.gold, inVideo: false });
  } else {
    text(hk.lv_before || 'LV. 1', 270, 1745, { size: 50, fam: 'Orbitron', wt: 900, fill: 'rgba(255,255,255,.75)', inVideo: false });
    text(hk.lv_after || 'LV. 99', 815, 1745, { size: 50, fam: 'Orbitron', wt: 900, fill: C.gold, glow: C.gold, inVideo: false });
  }
  if (kick) { shockwave(kick.d); ctx.restore(); }
  // headline
  const L = hk.lines; let y = 205;
  L.forEach((l, i) => {
    const size = l.size || 128; y += size * (i ? .98 : .82);
    text(l.text, W / 2, y, { size, fill: l.color === 'gold' ? C.gold : l.color === 'cyan' ? C.cyan : C.white, stroke: '#05070d', sw: size * .14, maxW: 1000,
      glow: l.color === 'gold' ? 'rgba(255,201,74,.55)' : null, name: 'hook_line', inVideo });
    y += size * .14;
  });
  if (kick) chargeBar(y + 26, kick);
  if (P && P.minutes) {   // time badge: a stopwatch + "2 MIN A DAY"
    const s = `${P.minutes} MIN A DAY`; font(54, 'Anton'); const tw = ctx.measureText(s).width, bw = tw + 130, bx = W / 2 - bw / 2, by = 1846;
    ctx.save(); rr(bx, by, bw, 66, 33); ctx.fillStyle = 'rgba(6,16,34,.9)'; ctx.shadowColor = C.cyan; ctx.shadowBlur = 24; ctx.fill();
    ctx.shadowBlur = 0; ctx.strokeStyle = C.cyan; ctx.lineWidth = 4; ctx.stroke();
    const cx = bx + 46, cy = by + 35; ctx.strokeStyle = C.cyan; ctx.lineWidth = 5; ctx.beginPath(); ctx.arc(cx, cy, 19, 0, 7); ctx.stroke();
    ctx.fillStyle = C.cyan; ctx.fillRect(cx - 5, cy - 29, 10, 6); ctx.beginPath(); ctx.moveTo(cx, cy); ctx.lineTo(cx, cy - 12); ctx.moveTo(cx, cy); ctx.lineTo(cx + 9, cy + 4); ctx.stroke();
    ctx.restore();
    text(s, bx + 84 + tw / 2, by + 54, { size: 54, fill: C.white, inVideo: false });
  } else {
    text('DAILY QUEST FIT', W / 2, 1850, { size: 40, fam: 'Orbitron', wt: 900, fill: C.cyan, glow: C.cyan, inVideo: false });
  }
  ctx.restore();
}

// the stamp fades in one frame later (2026-12-13): at 2.2x scale 'COMPLETE' is wider than the frame for its first ~15 ms
// of visibility, which the 6/s layout audit caught in ~1 Short in 12 (a random hold); 30 ms later it is already < 1.6x
const STAMP_IN = .03;
const SUB_SWAP = .18, SUB_Y = 862;   // the subscribe button takes the XP panel's spot (centre 855), above the comment prompt
function outro(t) {
  const o = S.outro; if (t < o.t0) return;
  const d = t - o.t0;
  // stamp
  const k = back(clamp(d / .35)), shake = d < .3 ? Math.sin(d * 90) * 8 * (1 - d / .3) : 0;
  ctx.save(); ctx.translate(W / 2 + shake, 560); ctx.rotate(-.05); ctx.scale(lerp(2.2, 1, k), lerp(2.2, 1, k)); ctx.globalAlpha = clamp((d - STAMP_IN) / .12);
  text('QUEST', 0, -40, { size: 150, fill: C.gold, stroke: '#1a0d00', sw: 16, glow: 'rgba(255,201,74,.9)', glowBlur: 60, name: 'outro_q' });
  text('COMPLETE', 0, 110, { size: 150, fill: C.white, stroke: '#1a0d00', sw: 16, name: 'outro_c' });
  ctx.restore();
  // xp bar + stat gain. Two-beat end screen (2026-12-14): the reward fills by +1.0 s, then hands its spot to the
  // subscribe button when the narrator says "subscribe" (the AI viewer flagged 5 stacked boxes as crowded on #6 and #7)
  const f = easeOut(clamp((d - .35) / .6)), handOff = o.sub == null ? 0 : clamp((t - o.sub) / SUB_SWAP);
  if (handOff < 1) {
  ctx.save(); ctx.globalAlpha = clamp((d - .3) / .2) * (1 - handOff); ctx.translate(0, -40 * ease(handOff));
  panel(120, 760, 840, 190, { stroke: C.gold, glow: C.gold, fill: 'rgba(28,20,4,.82)' });
  text(`+${o.xp} XP`, 160, 840, { size: 64, fill: C.gold, align: 'left', name: 'outro_xp' });
  text(o.stat, 920, 840, { size: 64, fill: C.cyan, align: 'right', glow: C.cyan, name: 'outro_stat' });
  rr(160, 880, 760, 34, 17); ctx.fillStyle = 'rgba(255,255,255,.12)'; ctx.fill();
  rr(160, 880, Math.max(34, 760 * f), 34, 17); ctx.fillStyle = C.gold; ctx.shadowColor = C.gold; ctx.shadowBlur = 24; ctx.fill();
  ctx.restore();
  }
  if (d > 1.2) {
    const c = easeOut(clamp((d - 1.2) / .3));
    ctx.save(); ctx.globalAlpha = c; ctx.translate(0, (1 - c) * 30);
    panel(90, 1000, 800, 120, { fill: 'rgba(6,16,34,.85)' });
    text(o.cta, 490, 1078, { size: 54, fam: 'Rajdhani', wt: 700, fill: C.white, maxW: 740, name: 'outro_cta' });
    ctx.restore();
  }
}

// achievement toast (2026-12-09): slides down from the top on the QUEST COMPLETE screen, where the boss bar was
function trophy(x, y, col) {
  ctx.save(); ctx.translate(x, y); ctx.fillStyle = col;
  ctx.beginPath(); ctx.moveTo(-20, -22); ctx.lineTo(20, -22); ctx.quadraticCurveTo(20, 8, 0, 10); ctx.quadraticCurveTo(-20, 8, -20, -22); ctx.fill();
  ctx.lineWidth = 5; ctx.strokeStyle = col;
  ctx.beginPath(); ctx.arc(-20, -10, 9, Math.PI * .5, Math.PI * 1.5); ctx.stroke();
  ctx.beginPath(); ctx.arc(20, -10, 9, -Math.PI * .5, Math.PI * .5); ctx.stroke();
  ctx.fillRect(-4, 9, 8, 10); ctx.fillRect(-13, 18, 26, 6); ctx.restore();
}
const ACH_SLIDE = 24;
function achievementToast(t) {
  const A = S.achievement; if (!A || t < A.t0) return;
  const d = t - A.t0, a = easeOut(clamp(d / .3));
  // slide distance 24 px (was 70): 'ACHIEVEMENT UNLOCKED' sits ~31 px under the safe-area top, so a 70 px slide put it
  // above the safe area for ~0.06 s and the 6/s layout audit caught that in about 1 Short in 3 (2026-12-13: #6 held)
  ctx.save(); ctx.globalAlpha = a; ctx.translate(0, (1 - a) * -ACH_SLIDE);
  const x = 70, y = 196, w = 760, h = 156;
  panel(x, y, w, h, { fill: 'rgba(10,14,24,.90)', stroke: C.gold, glow: C.gold });
  // trophy disc with a one-off shine sweep
  ctx.save(); ctx.beginPath(); ctx.arc(x + 66, y + h / 2, 44, 0, 7);
  const g = ctx.createRadialGradient(x + 56, y + h / 2 - 14, 6, x + 66, y + h / 2, 46); g.addColorStop(0, '#ffe7a0'); g.addColorStop(1, '#c98a10');
  ctx.fillStyle = g; ctx.shadowColor = C.gold; ctx.shadowBlur = d < .6 ? 40 : 18; ctx.fill(); ctx.restore();
  trophy(x + 66, y + h / 2 + 4, '#1a0d00');
  if (d < .9) {
    const sx = x + lerp(-40, w + 40, clamp(d / .9));
    ctx.save(); rr(x, y, w, h, 18); ctx.clip(); ctx.globalAlpha = a * .35; ctx.fillStyle = '#fff';
    ctx.beginPath(); ctx.moveTo(sx, y); ctx.lineTo(sx + 40, y); ctx.lineTo(sx - 20, y + h); ctx.lineTo(sx - 60, y + h); ctx.fill(); ctx.restore();
  }
  text('ACHIEVEMENT UNLOCKED', x + 132, y + 46, { size: 28, fam: 'Orbitron', wt: 800, fill: C.gold, align: 'left', maxW: 600, name: 'ach_head' });
  text(A.title, x + 132, y + 96, { size: 50, fam: 'Rajdhani', wt: 700, fill: C.white, align: 'left', maxW: 600, name: 'ach_title' });
  if (A.sub) text(A.sub, x + 132, y + 136, { size: 34, fam: 'Rajdhani', wt: 700, fill: C.cyan, align: 'left', maxW: 600, name: 'ach_sub' });
  ctx.restore();
}

// subscribe reminder: a red button slides in when the narrator says "subscribe", a finger taps it, it turns
// SUBSCRIBED and the bell rings (owner request 2026-12-06: "so they won't miss a reminder")
function bell(x, y, rot, col) {
  ctx.save(); ctx.translate(x, y); ctx.rotate(rot); ctx.fillStyle = col; ctx.beginPath();
  ctx.moveTo(-22, 14); ctx.quadraticCurveTo(-24, -26, 0, -28); ctx.quadraticCurveTo(24, -26, 22, 14); ctx.lineTo(30, 22); ctx.lineTo(-30, 22);
  ctx.closePath(); ctx.fill(); ctx.beginPath(); ctx.arc(0, 29, 7, 0, 7); ctx.fill(); ctx.fillRect(-3, -37, 6, 10); ctx.restore();
}
function subscribe(t) {
  const o = S.outro; if (o.sub == null || t < o.sub) return;
  const d = t - o.sub, tap = .8, pressed = d > tap, dt = d - tap;
  const c = easeOut(clamp((d - SUB_SWAP) / .25));     // only once the XP panel has left (no crossfade overlap)
  const k = (pressed ? 1 : 1 + .035 * Math.sin(d * 11)) * (dt > 0 && dt < .14 ? .93 : 1);
  ctx.save(); ctx.globalAlpha = c; ctx.translate(490, SUB_Y + (1 - c) * 40); ctx.scale(k, k);
  const w = 580, h = 108;
  ctx.save(); rr(-w / 2, -h / 2, w, h, h / 2);
  ctx.fillStyle = pressed ? '#2c313c' : '#ff2b2b'; ctx.shadowColor = pressed ? 'rgba(62,242,255,.5)' : 'rgba(255,43,43,.85)'; ctx.shadowBlur = 44; ctx.fill(); ctx.restore();
  if (pressed) { ctx.save(); rr(-w / 2, -h / 2, w, h, h / 2); ctx.strokeStyle = C.cyan; ctx.lineWidth = 4; ctx.stroke(); ctx.restore(); }
  bell(-w / 2 + 78, -4, dt > 0 && dt < 1 ? Math.sin(dt * 38) * .45 * (1 - dt) : 0, pressed ? C.gold : '#fff');
  text(pressed ? 'SUBSCRIBED' : 'SUBSCRIBE', 34, 24, { size: 66, fill: '#fff', name: 'sub_btn' });
  ctx.restore();
  // the tap: a fingertip dot slides in, presses, and leaves a ripple
  if (d > tap - .45 && d < tap + .6) {
    const a = clamp((d - (tap - .45)) / .3), fx = lerp(720, 640, a), fy = lerp(SUB_Y + 125, SUB_Y + 17, a);
    ctx.save(); ctx.globalAlpha = .9 * (d < tap + .3 ? 1 : 1 - (d - tap - .3) / .3);
    ctx.fillStyle = 'rgba(255,255,255,.9)'; ctx.beginPath(); ctx.arc(fx, fy, 22, 0, 7); ctx.fill();
    if (pressed) { ctx.strokeStyle = 'rgba(255,255,255,.8)'; ctx.lineWidth = 5; ctx.beginPath(); ctx.arc(640, SUB_Y + 17, 22 + dt * 160, 0, 7); ctx.stroke(); }
    ctx.restore();
  }
}

function flash(t) {
  for (const f of (S.flashes || [])) { const d = t - f; if (d >= 0 && d < .18) { ctx.fillStyle = `rgba(255,255,255,${.5 * (1 - d / .18)})`; ctx.fillRect(0, 0, W, H); } }
}

const TELEPORT = .5;
function teleportBeam(p) {
  const x = bodyX(), fl = S.ex.floor, w = lerp(640, 60, ease(p)), a = Math.sin(Math.PI * p);
  ctx.save(); ctx.globalCompositeOperation = 'lighter';
  const g = ctx.createLinearGradient(x - w / 2, 0, x + w / 2, 0);
  g.addColorStop(0, 'rgba(255,201,74,0)'); g.addColorStop(.5, `rgba(255,230,160,${.55 * a})`); g.addColorStop(1, 'rgba(255,201,74,0)');
  ctx.fillStyle = g; ctx.fillRect(x - w / 2, 0, w, fl + 40);
  for (let k = 0; k < 14; k++) {          // sparks rising up the beam
    const sx = x + (rnd(k + 300) - .5) * w * .9, sy = fl - ((rnd(k + 320) * .6 + p * 1.2) % 1) * 900;
    ctx.globalAlpha = a * (.4 + .6 * rnd(k + 340)); ctx.fillStyle = k % 2 ? C.gold : '#fff';
    ctx.beginPath(); ctx.arc(sx, sy, 3 + 4 * rnd(k + 360), 0, 7); ctx.fill();
  }
  ctx.restore();
}

// ---------- frame ----------
function draw(t) {
  BOXES = [];
  const hookEnd = S.hook.t1, loopIn = S.duration - .45;
  if (t < hookEnd) {
    background(t, 1);
    hookScene(t, 1, t > 0, hookKick(t));
    const fadeOut = clamp((t - (hookEnd - .25)) / .25);
    if (fadeOut > 0) { ctx.fillStyle = `rgba(6,10,19,${fadeOut})`; ctx.fillRect(0, 0, W, H); }
    flash(t); return;
  }
  const warm = t >= S.outro.t0;
  background(t, warm ? 1 : 0);
  // teleport out (2026-12-14): the AI viewer called the old 0.3 s fade "the character fades out abruptly on rep 10";
  // now the character glows gold inside a light beam for TELEPORT s after the last rep, then is gone at QUEST COMPLETE
  const tp = clamp((t - (S.outro.t0 - TELEPORT)) / TELEPORT);
  const dim = t < S.quest.t1 ? 0 : t < S.quest.t1 + .4 ? (t - S.quest.t1) / .4 : t > S.outro.t0 - TELEPORT ? 1 - ease(tp) : 1;
  const cam = camera(t);
  ctx.save(); ctx.globalAlpha = dim; ctx.translate(cam.x, cam.y); ctx.scale(cam.z, cam.z); ctx.translate(-cam.x, -cam.y);
  const st = character(t);
  if (tp > 0 && tp < 1) { ctx.save(); ctx.globalCompositeOperation = 'lighter'; ctx.globalAlpha = Math.sin(Math.PI * tp) * .75; drawSprite('pose', st.idx); ctx.restore(); }
  ctx.restore();
  if (tp > 0 && tp < 1) teleportBeam(tp);
  st.cam = cam;
  questWindow(t);
  tracker(t, st.rs);
  repPop(t, st.rs);
  scanCallout(t, st);
  factCard(t);
  outro(t);
  achievementToast(t);
  subscribe(t);
  captions(t);
  flash(t);
  if (t > loopIn) {     // dissolve back to the opening frame so the Short loops cleanly
    const a = (t - loopIn) / .45; background(0, 1); ctx.save(); ctx.globalAlpha = a; hookScene(0, 1, true); ctx.restore();
    ctx.save(); ctx.globalAlpha = 1 - a; ctx.restore();
  }
}

// ---------- API for the Python driver ----------
function loadImg(k, src) { return new Promise((ok, no) => { const i = new Image(); i.onload = () => { IMG[k] = i; ok(); }; i.onerror = () => no(new Error('image ' + src)); i.src = src; }); }
window.boot = async function (spec) {
  S = spec;
  const jobs = [];
  for (let i = 0; i < spec.ex.count; i++) {
    jobs.push(loadImg(`pose_${i}`, `${spec.ex.dir}/pose_${String(i).padStart(3, '0')}.${spec.ex.ext || 'png'}`));
    if (spec.scan) jobs.push(loadImg(`scan_${i}`, `${spec.ex.dir}/scan_${String(i).padStart(3, '0')}.${spec.ex.ext || 'png'}`));
  }
  for (const [k, v] of Object.entries(spec.images || {})) jobs.push(loadImg(k, v));
  await Promise.all(jobs);
  await Promise.all(['900 80px Montserrat', '80px Anton', '900 40px Orbitron', '700 40px Rajdhani', '600 40px Rajdhani'].map(f => document.fonts.load(f)));
  draw(0); return true;
};
window.seek = function (t) { draw(t); return true; };
window.boxes = function (t) { draw(t); return BOXES.map(b => ({ ...b })); };
window.audit = function (times) {
  // text boxes outside the safe area while the video plays (the opening thumbnail frame is exempt)
  const bad = [];
  for (const t of times) {
    draw(t);
    for (const b of BOXES) {
      if (!b.inVideo) continue;
      if (b.x < SAFE.x0 - 2 || b.x + b.w > W - 50 || b.y < SAFE.y0 - 2 || b.y + b.h > SAFE.y1 + 2)
        bad.push({ t: +t.toFixed(2), name: b.name, x: Math.round(b.x), y: Math.round(b.y), w: Math.round(b.w), h: Math.round(b.h) });
      // the right-hand button column (like/comment/share) sits at x > 930 from y 1000 down
      if (b.x + b.w > SAFE.x1 && b.y + b.h > 1000) bad.push({ t: +t.toFixed(2), name: b.name + ' (under buttons)', x: Math.round(b.x), w: Math.round(b.w), y: Math.round(b.y) });
    }
  }
  return bad;
};
window.ready = Promise.resolve(true);
