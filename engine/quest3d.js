// 3D quest format (owner 2026-12-16 "Pilot Shorts now"): Blender move clips (cel-shaded hero, glowing muscles,
// x-ray scan) drawn 1:1 in a large arena, with move titles, WRONG / RIGHT verdict stamps, muscle callouts that follow
// the body (anchor points exported per frame by blender/motion.py), optional AI-video cinematic segments, spoken
// captions and a save/subscribe finale. Loaded after dqf.js + routine.js and reuses their helpers.
// spec.format === 'quest3d'.

const Q3 = { x: 40, y: 590, w: 1000, h: 880 };     // arena = the clip's own pixel size (rendered 1000x880)
// owner 2026-12-18 "fix weak spots": the hero filled ~45% of the frame. The clip is now drawn 1.18x with the feet on a
// floor line at y 1540 (inside the image-only band above the Shorts title overlay) and the header packed tighter.
// 2026-12-20 (owner: "recent 3D videos are so bad"): the hero is drawn ~30% bigger (1.53x of a 1000 px-wide clip; the
// clips are rendered 1500 px wide, so that is ~1:1), capped so the figure's top stays under the header (Q3_TOP) and wide
// floor moves stay inside the frame.
const Q3S = 1.53, Q3_FLOOR = 1540, Q3_TOP = 520;
const VERD = { red: '#ff3b4e', green: '#38f28a', gold: '#ffc94a', cyan: '#3ef2ff' };

function q3Frame(clip, seg, t) {
  const sp = seg.speed || 1, f = Math.floor(((t - seg.t0) * clip.fps * sp) + (seg.offset || 0));
  return ((f % clip.count) + clip.count) % clip.count;
}
function q3Draw(name, seg, t, box = Q3, alpha = 1, fixed = null) {
  const c = S.clips[name], i = fixed != null ? fixed : q3Frame(c, seg, t), im = IMG[`c_${name}_${i}`];
  if (!im) return null;
  let s = 1, x0 = box.x, y0 = box.y;
  if (box !== Q3) {        // small cells: fit the union box of the visible pixels
    const bw = c.ub[2] - c.ub[0], bh = c.ub[3] - c.ub[1]; s = Math.min(box.w / bw, box.h / bh);
    x0 = box.x + (box.w - bw * s) / 2 - c.ub[0] * s; y0 = box.y + box.h - bh * s - c.ub[1] * s;
  } else {
    // wide floor moves (push-up, bridge) must keep head and feet inside the frame: cap the scale by the clip's widest
    // pose, and centre the figure itself (its union box), not the render frame
    const uw = c.ub[2] - c.ub[0], cw = c.w || 1000;
    s = Math.min(Q3S * 1000 / cw, (W - 60) / uw, (Q3_FLOOR - Q3_TOP) / Math.max(1, c.ub[3] - c.ub[1]));
    x0 = W / 2 - (c.ub[0] + uw / 2) * s; y0 = Q3_FLOOR - im.height * s;
    if (c.ub[3] < c.h - 60) y0 += (c.h - 12 - c.ub[3]) * s;   // floor moves (push-up, bridge) are framed higher: drop the body onto the floor ring
  }
  ctx.save(); ctx.globalAlpha *= alpha; ctx.drawImage(im, x0, y0, im.width * s, im.height * s); ctx.restore();
  return { i, s, x0, y0, a: c.anchors[i] };
}

function q3Header(seg, t) {
  const d = t - seg.t0, a = easeOut(clamp(d / .25)), sl = 1 - easeOut(clamp(d / .3));
  ctx.save(); ctx.globalAlpha = a; ctx.translate(sl * 50, 0);   // a short slide: a long one leaves the safe area for a frame (pilot 2 QA)
  chip(S.header.series, W / 2 - 50, 220, { size: 34, fam: 'Orbitron', wt: 900, fill: C.gold, stroke: C.gold, align: 'center', name: 'series' });
  const title = (seg.num ? seg.num + ' ' : '') + seg.title.toUpperCase();
  text(title, W / 2 - 50, 326, { size: 96, fill: seg.badge ? (VERD[seg.badge.color] || C.white) : C.white, stroke: '#05070d', sw: 14, maxW: 860,
    glow: seg.badge ? (seg.badge.color === 'red' ? 'rgba(255,59,78,.5)' : 'rgba(56,242,138,.45)') : null, name: 'q_title' });
  if (seg.sub) text(seg.sub, W / 2 - 50, 372, { size: 36, fam: 'Rajdhani', wt: 700, fill: C.hot, maxW: 860, name: 'q_sub' });
  if (seg.chips && seg.chips.length) {
    font(32, 'Anton'); const ws = seg.chips.map(c => ctx.measureText(c).width + 44); const tot = ws.reduce((a, b) => a + b, 0) + 14 * (ws.length - 1);
    let x = W / 2 - 50 - tot / 2;
    seg.chips.forEach((c, k) => { chip(c, x, 422, { size: 32, stroke: k ? C.gold : C.cyan, fill: k ? C.gold : C.white, name: 'q_chip' }); x += ws[k] + 14; });
  }
  ctx.restore();
}

function q3Stamp(seg, t) {     // WRONG / RIGHT / SLOW-MO stamp, top right of the arena
  const b = seg.badge; if (!b) return;
  const d = t - seg.t0 - (b.at || .35); if (d < 0) return;
  const k = d < .18 ? 1.9 - 0.9 * easeOut(d / .18) : 1, col = VERD[b.color] || C.gold;
  ctx.save(); ctx.translate(770, 690); ctx.rotate(b.color === 'red' ? -.12 : .1); ctx.scale(k, k); ctx.globalAlpha = clamp(d / .06);
  font(70, 'Anton'); const s = (b.icon === 'x' ? '✖ ' : b.icon === 'check' ? '✔ ' : '') + b.text, w = ctx.measureText(s).width + 56;
  rr(-w / 2, -54, w, 100, 14); ctx.fillStyle = 'rgba(6,10,19,.78)'; ctx.fill(); ctx.lineWidth = 7; ctx.strokeStyle = col; ctx.shadowColor = col; ctx.shadowBlur = 26; ctx.stroke();
  ctx.shadowBlur = 0; ctx.restore();
  ctx.save(); ctx.translate(770, 690); ctx.rotate(b.color === 'red' ? -.12 : .1); ctx.scale(k, k); ctx.globalAlpha = clamp(d / .06);
  text(s, 0, 24, { size: 70, fill: col, name: 'q_stamp' }); ctx.restore();
}

function q3Callouts(seg, t, fr) {
  if (!fr || !seg.callouts) return;
  const items = seg.callouts.map((c, k) => {
    const p = fr.a[c.at]; if (!p) return null;
    const ax = fr.x0 + p[0] * fr.s, ay = fr.y0 + p[1] * fr.s, st = seg.t0 + (c.from != null ? c.from : .6 + .25 * k);
    return { ...c, ax, ay, st, side: ax < Q3.x + Q3.w / 2 ? 'L' : 'R' };
  }).filter(Boolean).filter(c => t >= c.st);
  // keep the labels apart: per side, sort by anchor height and push down where they would overlap
  const cross = (p1, p2, p3, p4) => {     // do segments p1-p2 and p3-p4 intersect?
    const d = (a, b, c) => (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
    return d(p1, p2, p3) * d(p1, p2, p4) < 0 && d(p3, p4, p1) * d(p3, p4, p2) < 0;
  };
  const perms = a => a.length <= 1 ? [a] : a.flatMap((x, i) => perms([...a.slice(0, i), ...a.slice(i + 1)]).map(p => [x, ...p]));
  for (const side of ['L', 'R']) {
    const g = items.filter(c => c.side === side).sort((a, b) => a.ay - b.ay); let last = -1e9;
    const slots = g.map(c => { const y = clamp(Math.max(c.ay, last + 96), 560, 1450); last = y; return y; });
    // give the label slots to the body points in the order whose leader lines do not cross (glute bridge, 2026-12-18)
    const lx = side === 'L' ? 70 : 930; let best = null, bestN = 1e9;
    for (const p of perms(g.map((_, i) => i))) {
      let n = 0;
      for (let i = 0; i < g.length; i++) for (let j = i + 1; j < g.length; j++)
        if (cross([lx, slots[p[i]]], [g[i].ax, g[i].ay], [lx, slots[p[j]]], [g[j].ax, g[j].ay])) n++;
      if (n < bestN) { bestN = n; best = p; }
    }
    g.forEach((c, i) => { c.ly = slots[best ? best[i] : i]; });
  }
  for (const c of items) {
    const a = easeOut(clamp((t - c.st) / .25)), col = VERD[c.color] || C.hot, pulse = .5 + .5 * Math.sin((t - c.st) * 9);
    const lx = c.side === 'L' ? 70 : 930;
    ctx.save(); ctx.globalAlpha = a;
    // ring on the body point
    ctx.strokeStyle = col; ctx.lineWidth = 5; ctx.shadowColor = col; ctx.shadowBlur = 18;
    ctx.beginPath(); ctx.arc(c.ax, c.ay, 16 + 8 * pulse, 0, 7); ctx.stroke();
    ctx.fillStyle = col; ctx.beginPath(); ctx.arc(c.ax, c.ay, 7, 0, 7); ctx.fill();
    // label + leader line
    font(42, 'Anton'); const w = ctx.measureText(c.label).width + 44, x0 = c.side === 'L' ? lx : lx - w, ex = c.side === 'L' ? x0 + w : x0;
    ctx.beginPath(); ctx.moveTo(ex, c.ly); ctx.lineTo(lerp(ex, c.ax, .55), c.ly); ctx.lineTo(c.ax, c.ay); ctx.lineWidth = 4; ctx.stroke();
    ctx.shadowBlur = 0; ctx.restore();
    ctx.save(); ctx.globalAlpha = a;
    chip(c.label, x0, c.ly, { size: 42, stroke: col, fill: col === C.hot ? '#ffd2bf' : col, name: 'q_callout' });
    ctx.restore();
  }
}

function q3Spot(t) {
  // a warm stage light behind the hero + a cool back glow, so the cel-shaded figure stands off the dark arena
  const cx = W / 2, cy = Q3_FLOOR - 470;
  let g = ctx.createRadialGradient(cx, cy, 40, cx, cy, 760);
  g.addColorStop(0, 'rgba(255,196,120,.30)'); g.addColorStop(.55, 'rgba(255,150,70,.10)'); g.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.save(); ctx.fillStyle = g; ctx.fillRect(0, cy - 800, W, 1600);
  g = ctx.createRadialGradient(cx, cy - 60, 200, cx, cy - 60, 620);
  g.addColorStop(0, 'rgba(62,242,255,0)'); g.addColorStop(.8, 'rgba(62,242,255,.07)'); g.addColorStop(1, 'rgba(62,242,255,0)');
  ctx.fillStyle = g; ctx.fillRect(0, cy - 700, W, 1400); ctx.restore();
}
function q3Floor(t) {
  const cx = Q3.x + Q3.w / 2, fy = Q3_FLOOR - 10;
  q3Spot(t);
  ctx.save(); ctx.strokeStyle = 'rgba(62,242,255,.62)'; ctx.lineWidth = 3; ctx.beginPath(); ctx.ellipse(cx, fy, 380, 38, 0, 0, 7); ctx.stroke();
  const g = ctx.createRadialGradient(cx, fy, 10, cx, fy, 420); g.addColorStop(0, 'rgba(62,242,255,.34)'); g.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.translate(cx, fy); ctx.scale(1, .14); ctx.fillStyle = g; ctx.fillRect(-440, -440, 880, 880); ctx.restore();
}

function q3Cine(seg, t) {
  const i = Math.min(seg.count - 1, Math.floor((t - seg.t0) * seg.fps)), im = IMG[`cine${seg.k}_${i}`];
  if (!im) return;
  const s = Math.max(W / im.width, H / im.height), z = 1 + .04 * clamp((t - seg.t0) / (seg.t1 - seg.t0));
  ctx.save(); ctx.translate(W / 2, H / 2); ctx.scale(s * z, s * z); ctx.drawImage(im, -im.width / 2, -im.height / 2); ctx.restore();
  const vg = ctx.createLinearGradient(0, 0, 0, H); vg.addColorStop(0, 'rgba(6,10,19,.55)'); vg.addColorStop(.3, 'rgba(6,10,19,0)'); vg.addColorStop(.8, 'rgba(6,10,19,0)'); vg.addColorStop(1, 'rgba(6,10,19,.6)');
  ctx.fillStyle = vg; ctx.fillRect(0, 0, W, H);
  if (seg.label) text(seg.label, W / 2 - 50, 330, { size: 96, fill: C.gold, stroke: '#1a0d00', sw: 12, glow: 'rgba(255,201,74,.6)', maxW: 860, name: 'cine_label' });
}

function q3Finale(t) {
  const F = S.finale, d = t - F.t0, a = easeOut(clamp(d / .35));
  ctx.save(); ctx.globalAlpha = a;
  text(F.title, W / 2 - 50, 300, { size: 104, fill: C.gold, stroke: '#1a0d00', sw: 14, glow: 'rgba(255,201,74,.7)', maxW: 860, name: 'fin_title' });
  // 'next quest' teaser (2026-12-19): the summary line shows for 1.1 s, then flips (0.25 s) to the next Short's quest in gold,
  // pulsing, so the spoken "subscribe for tomorrow's quest" has something concrete to miss
  const nx = F.next ? easeOut(clamp((d - 1.1) / .25)) : 0;
  if (F.line && nx < 1) { ctx.save(); ctx.globalAlpha *= 1 - nx;
    text(F.line, W / 2 - 50, 362, { size: 38, fam: 'Orbitron', wt: 900, fill: C.cyan, glow: C.cyan, maxW: 860, name: 'fin_line' }); ctx.restore(); }
  if (nx > 0) { ctx.save(); ctx.globalAlpha *= nx; ctx.translate(0, (1 - nx) * 14);
    text(F.next, W / 2 - 50, 364, { size: 40, fam: 'Orbitron', wt: 900, fill: C.gold, glow: 'rgba(255,201,74,' + (.45 + .3 * Math.sin(t * 9)).toFixed(2) + ')', maxW: 840, name: 'fin_next' });
    ctx.restore(); }
  ctx.restore();
  const cells = F.cells || [], pos = cells.length <= 2 ? [[70, 420], [500, 420]] : cells.length === 3 ? [[70, 420], [500, 420], [285, 800]]   // 3 moves: no empty 4th box
    : [[70, 420], [500, 420], [70, 800], [500, 800]];
  cells.slice(0, 4).forEach((cl, i) => {
    const [x, y] = pos[i], c = easeOut(clamp((d - .08 * i) / .3));
    ctx.save(); ctx.globalAlpha = c; ctx.translate(0, (1 - c) * 40);
    panel(x, y, 410, 360, { fill: 'rgba(6,16,34,.8)' });
    q3Draw(cl.clip, { t0: F.t0, speed: 1 }, t, { x: x + 20, y: y + 70, w: 370, h: 250 });
    const col = cl.color ? VERD[cl.color] : C.white;
    text(cl.label, x + 205, y + 52, { size: 40, fill: col, maxW: 370, name: 'fin_cell' });
    if (cl.icon) text(cl.icon === 'x' ? '✖' : '✔', x + 370, y + 340, { size: 52, fill: col, name: 'fin_icon' });
    if (cl.note) text(cl.note, x + 205, y + 345, { size: 30, fam: 'Rajdhani', wt: 700, fill: C.gold, maxW: 330, name: 'fin_cell_t' });
    ctx.restore();
  });
  if (!cells.length && F.hero) {     // single-move finale: the hero keeps going big in the middle
    q3Draw(F.hero, { t0: F.t0, speed: 1 }, t, { x: 140, y: 420, w: 720, h: 700 });   // no arena floor ring here (it sat behind the subscribe pill)
  }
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

// Quest progress pips (2026-12-20 improvement task: viewers left at 3-6 s; a visible "2/3" with a filling pip shows how
// little is left, like a cooldown ring). spec.qbar = [{t0, t1, c}] from dqf.quest3d.quest_bar; drawn beside the series
// chip, outside the header's slide so it stays put across segments. Done = gold, active fills in its colour, next = dim.
function q3Bar(t) {
  const B = S.qbar; if (!B || B.length < 2) return;
  const k = B.findIndex(b => t >= b.t0 && t < b.t1); if (k < 0) return;
  const n = B.length, x0 = 806, x1 = 922, gap = 8, pw = (x1 - x0 - gap * (n - 1)) / n, y = 208, h = 24;
  text(`${k + 1}/${n}`, 726, 232, { size: 30, fam: 'Orbitron', wt: 900, fill: C.white, align: 'left', name: 'q_bar' });
  B.forEach((b, i) => {
    const x = x0 + i * (pw + gap), col = VERD[b.c] || C.cyan;
    ctx.save(); rr(x, y, pw, h, 5); ctx.fillStyle = 'rgba(6,16,34,.85)'; ctx.fill();
    ctx.lineWidth = 2.5; ctx.strokeStyle = i < k ? C.gold : i === k ? col : 'rgba(62,242,255,.35)'; ctx.stroke();
    const f = i < k ? 1 : i === k ? clamp((t - b.t0) / Math.max(.1, b.t1 - b.t0)) : 0;
    if (f > 0) { ctx.save(); rr(x, y, pw, h, 5); ctx.clip(); ctx.fillStyle = i < k ? C.gold : col; ctx.shadowColor = ctx.fillStyle; ctx.shadowBlur = 12; ctx.fillRect(x, y, pw * f, h); ctx.restore(); }
    ctx.restore();
  });
}

function q3Caption(t, y = 496) {
  const c = (S.lines || []).find(c => t >= c.t0 && t < c.t1); if (!c) return;
  const a = easeOut(win(t, c.t0, c.t0 + .12));
  ctx.save(); ctx.globalAlpha = a;
  text(c.text.toUpperCase(), W / 2 - 50, y, { size: 46, fam: 'Montserrat', wt: 900, fill: C.white, stroke: '#05070d', sw: 10, maxW: 840, name: 'q_caption' });
  ctx.restore();
}

function drawQuest3d(t) {
  BOXES = [];
  const hookEnd = S.hook.t1, loopIn = S.duration - .45;
  if (t < hookEnd) {
    background(t, 1); hookScene(t, 1, t > 0, typeof hookKick === 'function' ? hookKick(t) : null);
    const fo = clamp((t - (hookEnd - .2)) / .2); if (fo > 0) { ctx.fillStyle = `rgba(6,10,19,${fo})`; ctx.fillRect(0, 0, W, H); }
    flash(t); return;
  }
  const fin = t >= S.finale.t0;
  if (fin) { background(t, 1); q3Finale(t); q3Caption(t, 1450); }
  else {
    const seg = S.segs.find(s => t >= s.t0 && t < s.t1) || S.segs[S.segs.length - 1];
    if (seg.kind === 'cine') { background(t, 1); q3Cine(seg, t); q3Caption(t, 1440); }
    else {
      background(t, seg.badge && seg.badge.color === 'red' ? 0 : 1);
      if (seg.badge && seg.badge.color === 'red') {   // a red alarm tint on mistakes
        ctx.save(); ctx.globalAlpha = .10 + .05 * Math.sin(t * 8); ctx.fillStyle = VERD.red; ctx.fillRect(0, 0, W, H); ctx.restore();
      }
      const d = t - seg.t0, enter = easeOut(clamp(d / .3));
      q3Floor(t);
      ctx.save(); ctx.translate((1 - enter) * 500, 0);
      const fr = q3Draw(seg.clip, seg, t, Q3, clamp(d / .2));
      ctx.restore();
      if (enter > .98) q3Callouts(seg, t, fr);
      q3Header(seg, t); q3Bar(t); q3Stamp(seg, t);
      if (seg.slowmo || (seg.speed && seg.speed < 1)) text('SLOW-MO', 120, 1440, { size: 44, fam: 'Orbitron', wt: 900, fill: C.cyan, glow: C.cyan, align: 'left', name: 'q_slowmo' });
      q3Caption(t);
    }
  }
  flash(t);
  if (t > loopIn) { const a = (t - loopIn) / .45; ctx.save(); ctx.globalAlpha = a; background(0, 1); hookScene(0, 1, true); ctx.restore(); }
}

// ---------- driver API for quest3d specs ----------
const _q3boot = window.boot, _q3seek = window.seek, _q3boxes = window.boxes, _q3audit = window.audit;
window.boot = async function (spec) {
  if (spec.format !== 'quest3d') return _q3boot(spec);
  S = spec;
  const jobs = [];
  for (const [name, c] of Object.entries(spec.clips))
    for (let i = 0; i < c.count; i++) jobs.push(loadImg(`c_${name}_${i}`, `${c.dir}/f_${String(i).padStart(3, '0')}.webp`));
  spec.segs.forEach((s, k) => {
    if (s.kind !== 'cine') return; s.k = k;
    for (let i = 0; i < s.count; i++) jobs.push(loadImg(`cine${k}_${i}`, `${s.dir}/f_${String(i).padStart(3, '0')}.webp`));
  });
  for (const [k, v] of Object.entries(spec.images || {})) jobs.push(loadImg(k, v));
  await Promise.all(jobs);
  await Promise.all(['900 80px Montserrat', '80px Anton', '900 40px Orbitron', '700 40px Rajdhani', '600 40px Rajdhani'].map(f => document.fonts.load(f)));
  drawQuest3d(0); return true;
};
window.seek = function (t) { if (S && S.format === 'quest3d') { drawQuest3d(t); return true; } return _q3seek(t); };
window.boxes = function (t) { if (S && S.format === 'quest3d') { drawQuest3d(t); return BOXES.map(b => ({ ...b })); } return _q3boxes(t); };
window.audit = function (times) {
  if (!(S && S.format === 'quest3d')) return _q3audit(times);
  const bad = [];
  for (const t of times) {
    drawQuest3d(t);
    for (const b of BOXES) {
      if (!b.inVideo) continue;
      if (b.x < SAFE.x0 - 2 || b.x + b.w > W - 50 || b.y < SAFE.y0 - 2 || b.y + b.h > SAFE.y1 + 2)
        bad.push({ t: +t.toFixed(2), name: b.name, x: Math.round(b.x), y: Math.round(b.y), w: Math.round(b.w), h: Math.round(b.h) });
      if (b.x + b.w > SAFE.x1 && b.y + b.h > 1000) bad.push({ t: +t.toFixed(2), name: b.name + ' (under buttons)', x: Math.round(b.x), w: Math.round(b.w), y: Math.round(b.y) });
    }
  }
  return bad;
};
