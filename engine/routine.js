// Routine format (owner 2026-12-15: "fundamentally change the Shorts, aggressive and creative").
// Modelled on @Workout4D's structure: a before/after hook, then 3-4 DIFFERENT moves shown one after another with
// "#1 MOVE · 30 SEC · x3" labels and the working muscles glowing, then the whole routine as a 2x2 grid to save.
// Loaded after dqf.js and reuses its helpers (text, panel, rr, background, hookScene, bell, ease, ...).
// spec.format === 'routine' switches boot/seek/audit to this file; the old single-exercise format still works.

const ARENA = { x: 70, y: 860, w: 840, h: 560 };     // the move demo (character only; text stays in the safe area)

function mvFrame(m, t) {
  const p = (((t - m.t0) / m.cycle) % 1 + 1) % 1;
  const u = m.pingpong ? (p < .5 ? ease(p * 2) : 1 - ease((p - .5) * 2)) : p;
  return Math.round(u * (m.count - 1));
}
function fitMove(m, box) {
  const bw = m.ub[2] - m.ub[0], bh = m.ub[3] - m.ub[1];
  const s = Math.min(box.w / bw, box.h / bh);
  return { s, x0: box.x + (box.w - bw * s) / 2 - m.ub[0] * s, y0: box.y + box.h - bh * s - m.ub[1] * s, bw: bw * s, bh: bh * s };
}
function drawMove(m, t, box, scanA = 0, alpha = 1) {
  const f = fitMove(m, box), i = mvFrame(m, t);
  // floor glow under the feet
  ctx.save(); ctx.globalAlpha *= alpha * .9;
  const cx = f.x0 + (m.ub[0] + m.ub[2]) / 2 * f.s, fy = box.y + box.h + 6;
  const g = ctx.createRadialGradient(cx, fy, 10, cx, fy, f.bw * .7); g.addColorStop(0, 'rgba(62,242,255,.32)'); g.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.translate(cx, fy); ctx.scale(1, .12); ctx.fillStyle = g; ctx.fillRect(-f.bw, -f.bw, f.bw * 2, f.bw * 2); ctx.restore();
  ctx.save(); ctx.globalAlpha *= alpha; ctx.strokeStyle = 'rgba(62,242,255,.55)'; ctx.lineWidth = 3;
  ctx.beginPath(); ctx.ellipse(cx, fy, Math.min(f.bw * .62, box.w * .55), 20, 0, 0, 7); ctx.stroke(); ctx.restore();
  const im = IMG[`m${m.j}_pose_${i}`], sc = IMG[`m${m.j}_scan_${i}`];
  ctx.save(); ctx.globalAlpha *= alpha;
  if (im) ctx.drawImage(im, f.x0, f.y0, im.width * f.s, im.height * f.s);
  if (sc && scanA > 0) {
    ctx.globalAlpha *= scanA; ctx.drawImage(sc, f.x0, f.y0, sc.width * f.s, sc.height * f.s);
    ctx.globalCompositeOperation = 'lighter'; ctx.globalAlpha = alpha * scanA * (.12 + .14 * Math.max(0, Math.sin((t - m.t0) / m.cycle * Math.PI * 2)));
    ctx.drawImage(sc, f.x0, f.y0, sc.width * f.s, sc.height * f.s);
  }
  ctx.restore();
  return f;
}

function chip(s, x, y, o = {}) {
  font(o.size || 40, o.fam || 'Anton', o.wt || ''); const w = ctx.measureText(s).width + 44, h = (o.size || 40) + 24;
  const x0 = o.align === 'right' ? x - w : o.align === 'center' ? x - w / 2 : x;
  ctx.save(); rr(x0, y - h / 2, w, h, h / 2); ctx.fillStyle = o.bg || 'rgba(6,16,34,.88)'; ctx.fill();
  ctx.strokeStyle = o.stroke || C.cyan; ctx.lineWidth = 3; ctx.stroke(); ctx.restore();
  text(s, x0 + w / 2, y + (o.size || 40) * .36, { size: o.size || 40, fam: o.fam || 'Anton', wt: o.wt, fill: o.fill || C.white, name: o.name || 'chip' });
  return w;
}

function routineHeader(t, a) {
  const R = S.routine; ctx.save(); ctx.globalAlpha = a;
  chip(R.series, W / 2 - 50, 250, { size: 38, fam: 'Orbitron', wt: 900, fill: C.gold, stroke: C.gold, align: 'center', name: 'series' });
  let y = 300;
  R.title.forEach((l, i) => {
    const size = i ? 104 : 86; y += size * .98;
    text(l, W / 2 - 50, y, { size, fill: i ? C.gold : C.white, stroke: '#05070d', sw: size * .12, maxW: 860, glow: i ? 'rgba(255,201,74,.5)' : null, name: 'r_title' });
  });
  text(R.setting, W / 2 - 50, y + 62, { size: 34, fam: 'Orbitron', wt: 900, fill: C.cyan, glow: C.cyan, maxW: 860, name: 'r_setting' });
  ctx.restore();
}

function moveCard(m, t, k) {
  // slides in from the right on each new move
  const d = t - m.t0, sl = 1 - easeOut(clamp(d / .3));
  ctx.save(); ctx.translate(sl * 700, 0); ctx.globalAlpha = clamp(d / .15);
  panel(70, 640, 840, 170, { fill: 'rgba(6,16,34,.86)' });
  text(`#${k + 1}`, 135, 742, { size: 92, fill: C.gold, glow: 'rgba(255,201,74,.6)', align: 'left', name: 'mv_num' });
  text(m.name.toUpperCase(), 520, 728, { size: 78, fill: C.white, maxW: 600, name: 'mv_name' });
  text(m.muscles, 520, 784, { size: 36, fam: 'Rajdhani', wt: 700, fill: C.hot || '#ff6a3d', maxW: 600, name: 'mv_muscles' });
  ctx.restore();
  // time and sets chips + progress dots under the card
  const cy = 852;
  ctx.save(); ctx.globalAlpha = clamp(d / .2);
  let x = 90; x += chip(m.time, x, cy, { size: 38, name: 'mv_time' }) + 14; chip(m.sets + ' SETS', x, cy, { size: 38, stroke: C.gold, fill: C.gold, name: 'mv_sets' });
  const n = S.moves.length;
  for (let i = 0; i < n; i++) { ctx.beginPath(); ctx.arc(880 - (n - 1 - i) * 34, cy, i === k ? 12 : 9, 0, 7); ctx.fillStyle = i < k ? C.gold : i === k ? C.cyan : 'rgba(255,255,255,.25)'; ctx.fill(); }
  ctx.restore();
}

function timerRing(m, t) {   // a countdown ring for the move's on-screen time (decorative pacing, top right of the card)
  const p = clamp((t - m.t0) / (m.t1 - m.t0)), x = 860, y = 595, r = 34;
  ctx.save(); ctx.lineWidth = 8; ctx.strokeStyle = 'rgba(255,255,255,.15)'; ctx.beginPath(); ctx.arc(x, y, r, 0, 7); ctx.stroke();
  ctx.strokeStyle = C.cyan; ctx.shadowColor = C.cyan; ctx.shadowBlur = 14; ctx.beginPath(); ctx.arc(x, y, r, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * (1 - p)); ctx.stroke(); ctx.restore();
}

function finale(t) {
  const F = S.finale, d = t - F.t0, a = easeOut(clamp(d / .35));
  ctx.save(); ctx.globalAlpha = a;
  text('FULL QUEST', W / 2 - 50, 300, { size: 110, fill: C.gold, stroke: '#1a0d00', sw: 14, glow: 'rgba(255,201,74,.7)', name: 'fin_title' });
  text(F.line, W / 2 - 50, 362, { size: 38, fam: 'Orbitron', wt: 900, fill: C.cyan, glow: C.cyan, maxW: 860, name: 'fin_line' });
  ctx.restore();
  const cells = [[70, 420], [500, 420], [70, 800], [500, 800]];
  S.moves.slice(0, 4).forEach((m, i) => {
    const [x, y] = cells[i], c = easeOut(clamp((d - .08 * i) / .3));
    ctx.save(); ctx.globalAlpha = c; ctx.translate(0, (1 - c) * 40);
    panel(x, y, 410, 360, { fill: 'rgba(6,16,34,.8)' });
    drawMove(m, t, { x: x + 20, y: y + 70, w: 370, h: 250 }, .35);
    text(`${i + 1}. ${m.name.toUpperCase()}`, x + 205, y + 52, { size: 40, fill: C.white, maxW: 370, name: 'fin_cell' });
    text(`${m.time} · ${m.sets}`, x + 205, y + 345, { size: 30, fam: 'Rajdhani', wt: 700, fill: C.gold, name: 'fin_cell_t' });
    ctx.restore();
  });
  // save prompt + subscribe pill
  const s2 = easeOut(clamp((d - .5) / .3));
  ctx.save(); ctx.globalAlpha = s2;
  text(F.save, W / 2 - 50, 1236, { size: 54, fill: C.white, stroke: '#05070d', sw: 8, maxW: 860, name: 'fin_save' });
  ctx.restore();
  if (F.sub != null && t >= F.sub) {
    const e = t - F.sub, tap = .7, pressed = e > tap, c = easeOut(clamp(e / .25));
    ctx.save(); ctx.globalAlpha = c; ctx.translate(W / 2 - 50, 1340); const k = (e > tap && e < tap + .14) ? .93 : 1; ctx.scale(k, k);
    const w = 560, h = 104; ctx.save(); rr(-w / 2, -h / 2, w, h, h / 2);
    ctx.fillStyle = pressed ? '#2c313c' : '#ff2b2b'; ctx.shadowColor = pressed ? 'rgba(62,242,255,.5)' : 'rgba(255,43,43,.85)'; ctx.shadowBlur = 40; ctx.fill(); ctx.restore();
    bell(-w / 2 + 76, -4, pressed && e - tap < 1 ? Math.sin((e - tap) * 38) * .45 * (1 - (e - tap)) : 0, pressed ? C.gold : '#fff');
    text(pressed ? 'SUBSCRIBED' : 'SUBSCRIBE', 34, 24, { size: 62, fill: '#fff', name: 'fin_sub' });
    ctx.restore();
  }
}

function routineCaption(t) {   // one short spoken line at a time, big, under the arena's top (keeps the demo clear)
  const c = (S.lines || []).find(c => t >= c.t0 && t < c.t1); if (!c) return;
  const a = easeOut(win(t, c.t0, c.t0 + .12));
  ctx.save(); ctx.globalAlpha = a;
  text(c.text.toUpperCase(), W / 2 - 50, 1462, { size: 52, fam: 'Montserrat', wt: 900, fill: C.white, stroke: '#05070d', sw: 10, maxW: 820, name: 'r_caption' });
  ctx.restore();
}

function drawRoutine(t) {
  BOXES = [];
  const hookEnd = S.hook.t1, loopIn = S.duration - .45;
  if (t < hookEnd) {
    background(t, 1); hookScene(t, 1, t > 0, typeof hookKick === 'function' ? hookKick(t) : null);
    const fo = clamp((t - (hookEnd - .2)) / .2); if (fo > 0) { ctx.fillStyle = `rgba(6,10,19,${fo})`; ctx.fillRect(0, 0, W, H); }
    flash(t); return;
  }
  const fin = t >= S.finale.t0;
  background(t, fin ? 1 : 0);
  if (!fin) {
    const k = S.moves.findIndex(m => t >= m.t0 && t < m.t1), m = S.moves[Math.max(0, k)];
    routineHeader(t, clamp((t - hookEnd) / .25));
    const d = t - m.t0, dur = m.t1 - m.t0;
    // scan: the muscles light up for the second half of each move (the anatomy-suit look viewers expect)
    const scanA = clamp((d - dur * .45) / .35) * (1 - clamp((d - (dur - .2)) / .2));
    const enter = easeOut(clamp(d / .3));
    ctx.save(); ctx.translate((1 - enter) * 500, 0);
    drawMove(m, t, ARENA, scanA, clamp(d / .2));
    ctx.restore();
    moveCard(m, t, Math.max(0, k));
    timerRing(m, t);
  } else finale(t);
  routineCaption(t);
  flash(t);
  if (t > loopIn) { const a = (t - loopIn) / .45; ctx.save(); ctx.globalAlpha = a; background(0, 1); hookScene(0, 1, true); ctx.restore(); }
}

// ---------- switch the driver API when the spec is a routine ----------
const _boot = window.boot, _seek = window.seek, _boxes = window.boxes, _audit = window.audit;
window.boot = async function (spec) {
  if (spec.format !== 'routine') return _boot(spec);
  S = spec;
  const jobs = [];
  spec.moves.forEach((m, j) => {
    m.j = j;
    for (let i = 0; i < m.count; i++) {
      const n = String(i).padStart(3, '0');
      jobs.push(loadImg(`m${j}_pose_${i}`, `${m.dir}/pose_${n}.${m.ext}`));
      jobs.push(loadImg(`m${j}_scan_${i}`, `${m.dir}/scan_${n}.${m.ext}`).catch(() => null));
    }
  });
  for (const [k, v] of Object.entries(spec.images || {})) jobs.push(loadImg(k, v));
  await Promise.all(jobs);
  await Promise.all(['900 80px Montserrat', '80px Anton', '900 40px Orbitron', '700 40px Rajdhani', '600 40px Rajdhani'].map(f => document.fonts.load(f)));
  drawRoutine(0); return true;
};
window.seek = function (t) { if (S && S.format === 'routine') { drawRoutine(t); return true; } return _seek(t); };
window.boxes = function (t) { if (S && S.format === 'routine') { drawRoutine(t); return BOXES.map(b => ({ ...b })); } return _boxes(t); };
window.audit = function (times) {
  if (!(S && S.format === 'routine')) return _audit(times);
  const bad = [];
  for (const t of times) {
    drawRoutine(t);
    for (const b of BOXES) {
      if (!b.inVideo) continue;
      if (b.x < SAFE.x0 - 2 || b.x + b.w > W - 50 || b.y < SAFE.y0 - 2 || b.y + b.h > SAFE.y1 + 2)
        bad.push({ t: +t.toFixed(2), name: b.name, x: Math.round(b.x), y: Math.round(b.y), w: Math.round(b.w), h: Math.round(b.h) });
      if (b.x + b.w > SAFE.x1 && b.y + b.h > 1000) bad.push({ t: +t.toFixed(2), name: b.name + ' (under buttons)', x: Math.round(b.x), w: Math.round(b.w), y: Math.round(b.y) });
    }
  }
  return bad;
};
