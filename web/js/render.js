// HOCKEY+ browser edition — Canvas 2D renderer (arena, HUD, effects, POV flip).
// Visual companion to hockey.py's pygame renderer.

import {
  WIDTH, HEIGHT, WIN_SCORE, ARENA_LEFT, ARENA_TOP, ARENA_W, ARENA_H,
  ARENA_RIGHT, ARENA_BOTTOM, CENTER_X, CENTER_Y, RAIL_W, POCKET_DEPTH,
  BASE_GOAL_HALF, PUCK_R, PADDLE_R, POST_R, RED_LANE_Y, BLUE_LANE_Y,
  RED_START_X, BLUE_START_X, PULSE_R, PULSE_BONUS, PULSE_TIME,
  BUFF_HALF, BUFF_NAMES, BUFF_COLORS, BUFF_BRIGHT, BUFF_DARK, BUFF_BLINK_TIME, BUFF_BADGE_LETTERS,
  BUFF_FIELD, BUFF_DISARM, BUFF_LONG, BUFF_SLOW, BUFF_STICK, BUFF_ANTIDOTE, FIELD_OFFSET, FIELD_MARGIN,
  FOG_DURATION, antidoteActive,
  EXPLODE_CLOUD_TIME, EXPLODE_TOTAL, C, MODE_LABEL,
  clamp, easeOutCubic, easeOutBack, rgba, mixHex, teamRgb, goalSideLabel,
  statePaddleRadius, paddleY, goalHalfWidth, fieldActive, isSlowed, isDisarmed, buffExpiring,
} from './config.js';
import { Rng } from './engine.js';

const SANS = '"DejaVu Sans", "Liberation Sans", "Segoe UI", Arial, sans-serif';
const MONO = '"DejaVu Sans Mono", "Liberation Mono", Consolas, "Courier New", monospace';
const FLIP_RECT = { x: ARENA_LEFT - RAIL_W - 16, y: 60, w: ARENA_W + 2 * (RAIL_W + 16), h: HEIGHT - 60 };
const CARD_L = { x: 28, y: 84, w: 262, h: 322 };
const CARD_R = { x: 990, y: 84, w: 262, h: 322 };
const HELP_L = { x: 28, y: 422, w: 262, h: 266 };
const HELP_R = { x: 990, y: 422, w: 262, h: 266 };
const METAL_STOPS = [
  [0.0, [20, 26, 40]], [0.10, [72, 86, 110]], [0.28, [170, 190, 218]],
  [0.44, [104, 120, 146]], [0.68, [52, 64, 86]], [0.86, [138, 158, 186]],
  [1.0, [22, 28, 42]],
];

function fontString(size, weight = 400, mono = false) {
  return `${weight} ${size}px ${mono ? MONO : SANS}`;
}

export function matchFormatText(state) {
  const s = state || {};
  if (s.timed) {
    const total = Math.max(0, Math.ceil(Number(s.time_left) || 0));
    const mm = Math.floor(total / 60);
    const ss = String(total % 60).padStart(2, '0');
    return `TIMED ${mm}:${ss}`;
  }
  return `FIRST TO ${s.win_score || WIN_SCORE}`;
}

function clockText(timeLeft) {
  const ms = Math.max(0, Math.ceil((Number(timeLeft) || 0) * 1000));
  const totalSec = Math.floor(ms / 1000);
  const mm = Math.floor(totalSec / 60);
  const ss = String(totalSec % 60).padStart(2, '0');
  const mmm = String(ms % 1000).padStart(3, '0');
  return `TIME ${mm}:${ss}.${mmm}`;
}

function roundRectPath(ctx, x, y, w, h, r) {
  r = Math.max(0, Math.min(r, w / 2, h / 2));
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

function fillRound(ctx, x, y, w, h, r, fill) {
  roundRectPath(ctx, x, y, w, h, r);
  ctx.fillStyle = fill;
  ctx.fill();
}

function strokeRound(ctx, x, y, w, h, r, stroke, width = 1) {
  roundRectPath(ctx, x, y, w, h, r);
  ctx.strokeStyle = stroke;
  ctx.lineWidth = width;
  ctx.stroke();
}

function drawText(ctx, str, size, color, x, y, opts = {}) {
  const { align = 'left', baseline = 'alphabetic', weight = 400, mono = false, alpha = 1, shadow = null } = opts;
  ctx.save();
  ctx.font = fontString(size, weight, mono);
  ctx.textAlign = align;
  ctx.textBaseline = baseline;
  ctx.fillStyle = color;
  ctx.globalAlpha *= alpha;
  if (shadow) { ctx.shadowColor = shadow.color; ctx.shadowBlur = shadow.blur; }
  ctx.fillText(String(str), x, y);
  ctx.restore();
}

// Manual letter spacing so it renders the same across browsers. Returns width.
function spacedText(ctx, str, size, color, x, y, opts = {}) {
  const {
    align = 'left', baseline = 'middle', weight = 700, mono = false, spacing = 2,
    alpha = 1, shadowColor = null, shadowBlur = 0, stroke = null, lineWidth = 2,
  } = opts;
  const text = String(str);
  ctx.save();
  ctx.font = fontString(size, weight, mono);
  ctx.textBaseline = baseline;
  ctx.textAlign = 'left';
  ctx.fillStyle = color;
  ctx.globalAlpha *= alpha;
  if (shadowColor) { ctx.shadowColor = shadowColor; ctx.shadowBlur = shadowBlur; }
  const chars = [...text];
  let total = 0;
  const widths = chars.map((ch) => { const w = ctx.measureText(ch).width; total += w; return w; });
  total += Math.max(0, chars.length - 1) * spacing;
  let cx = align === 'center' ? x - total / 2 : align === 'right' ? x - total : x;
  for (let i = 0; i < chars.length; i++) {
    if (stroke) {
      ctx.strokeStyle = stroke;
      ctx.lineWidth = lineWidth;
      ctx.strokeText(chars[i], cx, y);
    }
    ctx.fillText(chars[i], cx, y);
    cx += widths[i] + spacing;
  }
  ctx.restore();
  return total;
}

function glowText(ctx, str, size, color, x, y, glow, blur, opts = {}) {
  const { weight = 700, mono = false, spacing = 0, align = 'center', baseline = 'middle', passes = 2 } = opts;
  for (let i = 0; i < passes; i++) {
    spacedText(ctx, str, size, color, x, y, {
      align, baseline, weight, mono, spacing,
      shadowColor: rgba(glow, 0.92), shadowBlur: blur,
    });
  }
}

function makeStars() {
  const rng = new Rng(1977);
  const stars = [];
  for (let i = 0; i < 230; i++) {
    const x = rng.uniform(0, WIDTH);
    const y = rng.uniform(0, HEIGHT);
    const tier = rng.next();
    let radius;
    let base;
    if (tier < 0.66) { radius = rng.uniform(0.8, 1.45); base = rng.uniform(125, 225); }
    else if (tier < 0.93) { radius = rng.uniform(1.6, 2.15); base = rng.uniform(180, 255); }
    else { radius = rng.uniform(2.3, 3.0); base = 255; }
    const color = rng.choice([C.star, C.star, C.starPale, C.starGold]);
    stars.push({ x, y, radius, color, base, speed: rng.uniform(0.5, 2.1), phase: rng.uniform(0, Math.PI * 2), sparkle: false });
  }
  const fixed = [
    [72, 118, 4.4], [1196, 84, 4.8], [118, 648, 4.0], [1174, 606, 4.2],
    [248, 286, 3.2], [1042, 300, 3.3], [1000, 52, 3.0], [292, 522, 3.0],
    [392, 40, 2.6], [884, 708, 2.8],
  ];
  for (const [x, y, radius] of fixed) {
    stars.push({ x, y, radius, color: C.star, base: 255, speed: rng.uniform(0.8, 1.8), phase: rng.uniform(0, Math.PI * 2), sparkle: true });
  }
  return stars;
}

function buildFloorLayer() {
  const cv = document.createElement('canvas');
  cv.width = ARENA_W; cv.height = ARENA_H;
  const g = cv.getContext('2d');
  const grad = g.createLinearGradient(0, 0, 0, ARENA_H);
  grad.addColorStop(0.0, rgba('#260a18', 0.60));
  grad.addColorStop(0.24, rgba('#0c0b1a', 0.70));
  grad.addColorStop(0.52, rgba('#050914', 0.75));
  grad.addColorStop(0.78, rgba('#081024', 0.70));
  grad.addColorStop(1.0, rgba('#091432', 0.60));
  g.fillStyle = grad;
  g.fillRect(0, 0, ARENA_W, ARENA_H);

  const cx = ARENA_W / 2;
  const cy = ARENA_H / 2;
  g.lineWidth = 1;
  g.strokeStyle = rgba('#6e96e6', 0.063);
  for (let x = 0; x <= ARENA_W; x += 74) { g.beginPath(); g.moveTo(x + 0.5, 0); g.lineTo(x + 0.5, ARENA_H); g.stroke(); }
  for (let y = 0; y <= ARENA_H; y += 74) { g.beginPath(); g.moveTo(0, y + 0.5); g.lineTo(ARENA_W, y + 0.5); g.stroke(); }

  // Centre line and circle
  g.strokeStyle = rgba('#86d0ff', 0.30);
  g.lineWidth = 2;
  g.beginPath();
  for (let x = 0; x < ARENA_W; x += 30) { g.moveTo(x, cy); g.lineTo(Math.min(ARENA_W, x + 17), cy); }
  g.stroke();
  g.strokeStyle = rgba('#86d0ff', 0.25);
  g.beginPath(); g.arc(cx, cy, 68, 0, Math.PI * 2); g.stroke();
  g.strokeStyle = rgba('#86d0ff', 0.11);
  g.beginPath(); g.arc(cx, cy, 54, 0, Math.PI * 2); g.stroke();
  g.fillStyle = rgba('#bee6ff', 0.41);
  g.beginPath(); g.arc(cx, cy, 4, 0, Math.PI * 2); g.fill();

  // Goal creases
  g.lineWidth = 2;
  g.strokeStyle = rgba('#ff5a78', 0.36);
  g.beginPath(); g.arc(cx, 0, 138, 0, Math.PI); g.stroke();
  g.strokeStyle = rgba('#56aaff', 0.39);
  g.beginPath(); g.arc(cx, ARENA_H, 138, Math.PI, Math.PI * 2); g.stroke();

  // Deflector lanes (dashed)
  for (const [laneY, color] of [[RED_LANE_Y - ARENA_TOP, '#ff5a78'], [BLUE_LANE_Y - ARENA_TOP, '#56aaff']]) {
    g.strokeStyle = rgba(color, 0.16);
    g.lineWidth = 1;
    g.beginPath();
    for (let x = 14; x < ARENA_W - 14; x += 26) { g.moveTo(x, laneY + 0.5); g.lineTo(Math.min(ARENA_W - 14, x + 12), laneY + 0.5); }
    g.stroke();
  }
  return cv;
}

export class Renderer {
  constructor(canvas) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d');
    this.stars = makeStars();
    this.floor = buildFloorLayer();
    this.glowCache = new Map();
    this.flipCanvas = document.createElement('canvas');
    this.flipCanvas.width = FLIP_RECT.w;
    this.flipCanvas.height = FLIP_RECT.h;
    this.flipCtx = this.flipCanvas.getContext('2d');
  }

  getGlow(color) {
    let sp = this.glowCache.get(color);
    if (sp) return sp;
    sp = document.createElement('canvas');
    sp.width = 128; sp.height = 128;
    const g = sp.getContext('2d');
    const grd = g.createRadialGradient(64, 64, 0, 64, 64, 64);
    grd.addColorStop(0, rgba(color, 0.86));
    grd.addColorStop(0.30, rgba(color, 0.48));
    grd.addColorStop(0.64, rgba(color, 0.14));
    grd.addColorStop(1, rgba(color, 0));
    g.fillStyle = grd;
    g.fillRect(0, 0, 128, 128);
    this.glowCache.set(color, sp);
    return sp;
  }

  blitGlow(ctx, color, x, y, radius, alpha = 0.55) {
    if (radius <= 1 || alpha <= 0) return;
    const sp = this.getGlow(color);
    ctx.save();
    ctx.globalAlpha = clamp(alpha, 0, 1);
    ctx.drawImage(sp, x - radius, y - radius, radius * 2, radius * 2);
    ctx.restore();
  }

  // ---------------------------------------------------------------- space
  drawSpace(ctx, now) {
    ctx.fillStyle = C.bg;
    ctx.fillRect(0, 0, WIDTH, HEIGHT);
    for (const s of this.stars) {
      const twinkle = 0.72 + 0.28 * Math.sin(now * s.speed + s.phase);
      const a = s.base * twinkle;
      if (s.sparkle) {
        this.blitGlow(ctx, s.color, s.x, s.y, s.radius * 5.0, (a / 255) * 0.30);
        ctx.save();
        ctx.globalAlpha = clamp(a / 255, 0, 1);
        ctx.strokeStyle = s.color;
        ctx.lineWidth = 1;
        const arm = s.radius * 2.8;
        ctx.beginPath();
        ctx.moveTo(s.x - arm, s.y + 0.5); ctx.lineTo(s.x + arm, s.y + 0.5);
        ctx.moveTo(s.x + 0.5, s.y - arm); ctx.lineTo(s.x + 0.5, s.y + arm);
        ctx.stroke();
        ctx.fillStyle = '#fff8d6';
        ctx.globalAlpha = clamp(Math.min(1, a / 220), 0, 1);
        ctx.beginPath(); ctx.arc(s.x, s.y, Math.max(1, s.radius * 0.45), 0, Math.PI * 2); ctx.fill();
        ctx.restore();
      } else {
        if (s.radius >= 1.9) this.blitGlow(ctx, s.color, s.x, s.y, s.radius * 3.8, (a / 255) * 0.22);
        ctx.save();
        ctx.globalAlpha = clamp(a / 255, 0, 1);
        ctx.fillStyle = s.color;
        ctx.beginPath();
        ctx.arc(s.x, s.y, Math.max(0.9, Math.round(s.radius)), 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
      }
    }
  }

  // ------------------------------------------------------------ static rink
  metalBar(ctx, x, y, w, h, horizontal) {
    ctx.save();
    roundRectPath(ctx, x, y, w, h, Math.min(9, w / 2, h / 2));
    ctx.clip();
    const grad = horizontal ? ctx.createLinearGradient(0, y, 0, y + h) : ctx.createLinearGradient(x, 0, x + w, 0);
    for (const [stop, rgb] of METAL_STOPS) grad.addColorStop(stop, `rgb(${rgb[0]},${rgb[1]},${rgb[2]})`);
    ctx.fillStyle = grad;
    ctx.fillRect(x, y, w, h);
    ctx.restore();
  }

  drawBolt(ctx, cx, cy, size = 7) {
    this.blitGlow(ctx, C.boltBlue, cx, cy, size * 3.0, 0.57);
    const hexPoints = (radius) => {
      const pts = [];
      for (let i = 0; i < 6; i++) {
        const ang = Math.PI / 6 + i * Math.PI / 3;
        pts.push([cx + Math.cos(ang) * radius, cy + Math.sin(ang) * radius]);
      }
      return pts;
    };
    const poly = (points, fill, stroke = null, lw = 1) => {
      ctx.beginPath();
      points.forEach(([px, py], i) => { if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py); });
      ctx.closePath();
      if (fill) { ctx.fillStyle = fill; ctx.fill(); }
      if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = lw; ctx.stroke(); }
    };
    ctx.save();
    poly(hexPoints(size + 3.2), '#7a90b2');
    poly(hexPoints(size + 3.2), null, '#1c263a', 2);
    poly(hexPoints(size + 1.6).map(([px, py]) => [px, py - 0.4]), null, '#b2c6e0', 1);
    const circle = (x, y, r, fill) => { ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fillStyle = fill; ctx.fill(); };
    circle(cx, cy, size + 0.5, C.boltDark);
    circle(cx, cy, size - 0.6, '#167af4');
    circle(cx - size * 0.25, cy - size * 0.25, Math.max(1, size * 0.33), C.boltBright);
    circle(cx - size * 0.34, cy - size * 0.34, Math.max(1, size * 0.16), '#dcf6ff');
    ctx.restore();
  }

  drawGoalPocket(ctx, rect, team, top, widened = false) {
    const teamCol = teamRgb(team);
    const accent = widened ? C.yellow : teamCol;
    const deep = mixHex('#0e060e', widened ? mixHex(teamCol, C.yellow, 0.5) : teamCol, 0.13);
    ctx.save();
    fillRound(ctx, rect.x, rect.y, rect.w, rect.h, 4, deep);
    ctx.save();
    ctx.beginPath(); ctx.rect(rect.x + 3, rect.y + 3, rect.w - 6, rect.h - 6); ctx.clip();
    const netCol = mixHex('#120610', accent, 0.52);
    ctx.strokeStyle = netCol; ctx.lineWidth = 1; ctx.beginPath();
    for (let x = rect.x + 4; x < rect.right; x += 12) { ctx.moveTo(x + 0.5, rect.y); ctx.lineTo(x + 0.5, rect.bottom); }
    for (let y = rect.y + 3; y < rect.bottom; y += 7) { ctx.moveTo(rect.x, y + 0.5); ctx.lineTo(rect.right, y + 0.5); }
    ctx.stroke();
    ctx.restore();
    this.blitGlow(ctx, accent, rect.x + rect.w / 2, top ? rect.y + 5 : rect.bottom - 5, widened ? 100 : 72, widened ? 0.4 : 0.23);
    const backY = top ? rect.y + 3 : rect.bottom - 7;
    fillRound(ctx, rect.x + 5, backY, rect.w - 10, 4, 2, mixHex(accent, C.puckBright, widened ? 0.38 : 0.18));
    for (const sx of [rect.x, rect.x + rect.w - 3]) {
      fillRound(ctx, sx - 1, rect.y - 1, 4, rect.h + 2, 2, '#263046');
    }
    if (top) {
      fillRound(ctx, rect.x - 2, rect.y - 3, rect.w + 4, 4, 2, '#768ea8');
      ctx.fillStyle = '#d0e0f4'; ctx.fillRect(rect.x + 4, rect.y - 3, rect.w - 8, 1);
    } else {
      fillRound(ctx, rect.x - 2, rect.bottom - 1, rect.w + 4, 4, 2, '#768ea8');
      ctx.fillStyle = '#d0e0f4'; ctx.fillRect(rect.x + 4, rect.bottom + 1, rect.w - 8, 1);
    }
    strokeRound(ctx, rect.x + 4, rect.y + 2, rect.w - 8, rect.h - 4, 3, mixHex(accent, '#ffffff', 0.25), widened ? 2 : 1);
    ctx.restore();
  }

  drawRail(ctx, rect, innerSide) {
    fillRound(ctx, rect.x + 5, rect.y + 6, rect.w, rect.h, 12, rgba('#000000', 0.51));
    this.metalBar(ctx, rect.x, rect.y, rect.w, rect.h, false);
    ctx.save();
    const lx = rect.x + 1.5;
    const rx = rect.right - 1.5;
    ctx.lineWidth = 2; ctx.strokeStyle = '#0e121e';
    ctx.beginPath(); ctx.moveTo(lx, rect.y + 12); ctx.lineTo(lx, rect.bottom - 12); ctx.stroke();
    ctx.lineWidth = 1; ctx.strokeStyle = '#748aaA';
    ctx.beginPath();
    ctx.moveTo(rect.x + 4.5, rect.y + 10); ctx.lineTo(rect.x + 4.5, rect.bottom - 10);
    ctx.moveTo(rect.right - 4.5, rect.y + 10); ctx.lineTo(rect.right - 4.5, rect.bottom - 10);
    ctx.stroke();
    let y = rect.y + 62;
    while (y < rect.bottom - 30) {
      ctx.strokeStyle = '#121826'; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.moveTo(rect.x + 4, y); ctx.lineTo(rect.right - 4, y); ctx.stroke();
      ctx.strokeStyle = '#92a8c6'; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(rect.x + 4, y + 2); ctx.lineTo(rect.right - 4, y + 2); ctx.stroke();
      y += 72;
    }
    const edgeX = innerSide > 0 ? rect.right - 1 : rect.x;
    ctx.strokeStyle = '#3e84e8'; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.moveTo(edgeX, rect.y + 14); ctx.lineTo(edgeX, rect.bottom - 14); ctx.stroke();
    ctx.strokeStyle = '#badeff'; ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(edgeX - innerSide, rect.y + 18); ctx.lineTo(edgeX - innerSide, rect.bottom - 18); ctx.stroke();
    ctx.restore();
    const count = 9;
    for (let i = 0; i < count; i++) {
      const by = rect.y + 34 + (rect.h - 68) * i / (count - 1);
      this.drawBolt(ctx, rect.x + rect.w / 2, by, 7.4);
    }
  }

  drawRink(ctx, now, state = null) {
    const active = state ? state.buffs_active : null;
    const topHalf = goalHalfWidth(active, 0);
    const bottomHalf = goalHalfWidth(active, 1);
    const topL = CENTER_X - topHalf;
    const topR = CENTER_X + topHalf;
    const bottomL = CENTER_X - bottomHalf;
    const bottomR = CENTER_X + bottomHalf;
    const topWidened = topHalf > BASE_GOAL_HALF + 0.01;
    const bottomWidened = bottomHalf > BASE_GOAL_HALF + 0.01;
    this.drawSpace(ctx, now);
    this.blitGlow(ctx, C.red, CENTER_X, ARENA_TOP + 14, 190, 0.10);
    this.blitGlow(ctx, C.blue, CENTER_X, ARENA_BOTTOM - 14, 190, 0.11);

    // Outer neon frame
    ctx.save();
    strokeRound(ctx, ARENA_LEFT - 13, ARENA_TOP - 13, ARENA_W + 26, ARENA_H + 26, 16, rgba('#3074ff', 0.14), 6);
    ctx.restore();

    ctx.drawImage(this.floor, ARENA_LEFT, ARENA_TOP);
    ctx.save();
    ctx.strokeStyle = rgba('#5e84be', 0.86); ctx.lineWidth = 2;
    ctx.strokeRect(ARENA_LEFT + 1, ARENA_TOP + 1, ARENA_W - 2, ARENA_H - 2);
    ctx.restore();

    // Goal pockets behind the walls (Long buff widens the target goal)
    this.drawGoalPocket(ctx, { x: topL, y: ARENA_TOP - POCKET_DEPTH, w: topR - topL, h: POCKET_DEPTH + 2, right: topR, bottom: ARENA_TOP + 2 }, 0, true, topWidened);
    this.drawGoalPocket(ctx, { x: bottomL, y: ARENA_BOTTOM - 2, w: bottomR - bottomL, h: POCKET_DEPTH + 2, right: bottomR, bottom: ARENA_BOTTOM + POCKET_DEPTH }, 1, false, bottomWidened);

    // Top and bottom bumpers
    for (const [team, top, goalL, goalR] of [[0, true, topL, topR], [1, false, bottomL, bottomR]]) {
      const barY = top ? ARENA_TOP - 8 : ARENA_BOTTOM;
      const teamCol = top ? C.red : C.blue;
      for (const [x1, x2] of [[ARENA_LEFT, goalL - 1], [goalR + 1, ARENA_RIGHT]]) {
        const w = Math.round(x2) - Math.round(x1);
        this.metalBar(ctx, Math.round(x1), barY, w, 8, true);
        for (let bx = Math.round(x1) + 15; bx < x2 - 8; bx += 46) {
          this.blitGlow(ctx, C.boltBlue, bx, barY + 4, 7, 0.27);
          ctx.save();
          ctx.fillStyle = C.boltDark; ctx.beginPath(); ctx.arc(bx, barY + 4, 3, 0, Math.PI * 2); ctx.fill();
          ctx.fillStyle = C.boltBlue; ctx.beginPath(); ctx.arc(bx, barY + 4, 2, 0, Math.PI * 2); ctx.fill();
          ctx.fillStyle = C.boltBright; ctx.beginPath(); ctx.arc(bx - 1, barY + 3, 1, 0, Math.PI * 2); ctx.fill();
          ctx.restore();
        }
        const edgeY = top ? barY + 7 : barY;
        ctx.save();
        ctx.strokeStyle = teamCol; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.moveTo(x1 + 2, edgeY); ctx.lineTo(x2 - 2, edgeY); ctx.stroke();
        ctx.restore();
      }
    }

    // Steel goal posts with blue bolt centres
    const posts = [[topL, ARENA_TOP], [topR, ARENA_TOP], [bottomL, ARENA_BOTTOM], [bottomR, ARENA_BOTTOM]];
    for (const [px, py] of posts) {
      this.blitGlow(ctx, C.boltBlue, px, py, 19, 0.37);
      ctx.save();
      const circ = (x, y, r, fill) => { ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fillStyle = fill; ctx.fill(); };
      circ(px, py, 11, '#1a2234');
      circ(px, py, 9, '#849abA');
      ctx.strokeStyle = '#b8cce6'; ctx.lineWidth = 1; ctx.beginPath(); ctx.arc(px - 1, py - 1, 7, 0, Math.PI * 2); ctx.stroke();
      circ(px, py, 5, C.boltDark);
      circ(px, py, 4, '#1c8aff');
      circ(px - 1, py - 1, 2, C.boltBright);
      circ(px - 1, py - 2, 1, '#e6f8ff');
      ctx.restore();
    }

    // Side barriers
    this.drawRail(ctx, { x: ARENA_LEFT - RAIL_W, y: ARENA_TOP - 14, w: RAIL_W, h: ARENA_H + 28 }, +1);
    this.drawRail(ctx, { x: ARENA_RIGHT, y: ARENA_TOP - 14, w: RAIL_W, h: ARENA_H + 28 }, -1);
  }

  // ---------------------------------------------------------------- entities
  drawDebuff(ctx, debuff, now) {
    // Black bomb hazard: black square with a glowing red rim and white skull.
    if (!debuff || debuff.length < 5) return;
    const [, bx, by, ttl, age] = debuff;
    const x = bx;
    const y = by;
    const red = '#ff304e';
    const redBright = '#ffb0bc';
    const grow = clamp(age / 0.24, 0, 1);
    const pop = 0.35 + 0.65 * easeOutBack(grow);
    let blink = 1;
    if (ttl <= BUFF_BLINK_TIME) {
      const wave = 0.5 + 0.5 * Math.sin(now * 18.0 + 2.1 + bx * 0.03);
      blink = 0.25 + 0.75 * wave;
    }
    const half = Math.max(4, BUFF_HALF * pop);
    const pulse = 0.5 + 0.5 * Math.sin(now * 5.5 + bx * 0.03);
    this.blitGlow(ctx, red, x, y, 46 * pop + 8, ((105 + 35 * pulse) * blink) / 255);

    if (age < 0.42) {
      const prog = clamp(age / 0.42, 0, 1);
      ctx.save();
      ctx.beginPath(); ctx.rect(ARENA_LEFT - 4, ARENA_TOP - 4, ARENA_W + 8, ARENA_H + 8); ctx.clip();
      ctx.globalAlpha = 1 - prog;
      ctx.strokeStyle = red; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(x, y, Math.max(2, BUFF_HALF + 38 * easeOutCubic(prog)), 0, Math.PI * 2); ctx.stroke();
      ctx.restore();
    }

    ctx.save();
    if (blink < 1) ctx.globalAlpha = blink;
    const corner = Math.max(3, half * 0.32);
    fillRound(ctx, x - half + Math.max(2, half / 9), y - half + Math.max(3, half / 8), half * 2, half * 2, corner, rgba('#02040b', 0.92));
    fillRound(ctx, x - half, y - half, half * 2, half * 2, corner, redBright);
    fillRound(ctx, x - half + 2, y - half + 2, half * 2 - 4, half * 2 - 4, Math.max(2, corner - 1), red);
    fillRound(ctx, x - half + 4, y - half + 4, half * 2 - 8, half * 2 - 8, Math.max(2, corner - 2), '#06060a');
    fillRound(ctx, x - half + 6, y - half + 6, half * 2 - 12, half * 2 - 12, Math.max(2, corner - 2), '#101018');

    // White skull icon.
    const r = half * 0.40;
    const bone = '#f4f4fb';
    const hole = '#101018';
    ctx.fillStyle = bone;
    ctx.beginPath(); ctx.arc(x, y - half * 0.06, r, 0, Math.PI * 2); ctx.fill();
    fillRound(ctx, x - r * 0.64, y + r * 0.26, r * 1.28, r * 0.80, 2, bone);
    ctx.fillStyle = hole;
    ctx.beginPath(); ctx.arc(x - r * 0.40, y - half * 0.08, r * 0.24, 0, Math.PI * 2); ctx.fill();
    ctx.beginPath(); ctx.arc(x + r * 0.40, y - half * 0.08, r * 0.24, 0, Math.PI * 2); ctx.fill();
    ctx.beginPath();
    ctx.moveTo(x, y + r * 0.06);
    ctx.lineTo(x - r * 0.13, y + r * 0.30);
    ctx.lineTo(x + r * 0.13, y + r * 0.30);
    ctx.closePath(); ctx.fill();
    ctx.strokeStyle = hole; ctx.lineWidth = Math.max(1, r * 0.12); ctx.lineCap = 'butt';
    for (const dx of [-r * 0.30, 0, r * 0.30]) {
      ctx.beginPath(); ctx.moveTo(x + dx, y + r * 0.55); ctx.lineTo(x + dx, y + r * 0.98); ctx.stroke();
    }
    ctx.restore();
  }

  drawFieldBuff(ctx, buff, now) {
    if (!buff || buff.length < 6) return;
    const [, rawKind, bx, by, ttl, age] = buff;
    const kind = rawKind | 0;
    if (kind < 0 || kind >= BUFF_NAMES.length) return;
    const col = BUFF_COLORS[kind];
    const bright = BUFF_BRIGHT[kind];
    const dark = BUFF_DARK[kind];
    const x = bx;
    const y = by;
    const grow = clamp(age / 0.24, 0, 1);
    const pop = 0.35 + 0.65 * easeOutBack(grow);
    // Solid while 3 s remain, then blink for the final 2 s before vanishing.
    let blink = 1;
    if (ttl <= BUFF_BLINK_TIME) {
      const wave = 0.5 + 0.5 * Math.sin(now * 18.0 + kind * 2.1 + bx * 0.03);
      blink = 0.25 + 0.75 * wave;
    }
    const half = Math.max(4, BUFF_HALF * pop);
    const pulse = 0.5 + 0.5 * Math.sin(now * 4.2 + bx * 0.02 + kind * 1.7);
    this.blitGlow(ctx, col, x, y, 43 * pop + 8, ((94 + 24 * pulse) * blink) / 255);

    if (age < 0.42) {
      const prog = clamp(age / 0.42, 0, 1);
      ctx.save();
      ctx.beginPath(); ctx.rect(ARENA_LEFT - 4, ARENA_TOP - 4, ARENA_W + 8, ARENA_H + 8); ctx.clip();
      ctx.globalAlpha = 1 - prog;
      ctx.strokeStyle = col; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(x, y, Math.max(2, BUFF_HALF + 38 * easeOutCubic(prog)), 0, Math.PI * 2); ctx.stroke();
      ctx.restore();
    }

    ctx.save();
    if (blink < 1) ctx.globalAlpha = blink;
    const corner = Math.max(3, half * 0.32);
    // drop shadow
    fillRound(ctx, x - half + Math.max(2, half / 9), y - half + Math.max(3, half / 8), half * 2, half * 2, corner, rgba('#02040b', 0.9));
    fillRound(ctx, x - half, y - half, half * 2, half * 2, corner, bright);
    fillRound(ctx, x - half + 2, y - half + 2, half * 2 - 4, half * 2 - 4, Math.max(2, corner - 1), col);
    const inset = Math.max(8, half / 2);
    const ix = x - half + inset;
    const iy = y - half + inset;
    const iw = half * 2 - inset * 2;
    fillRound(ctx, ix, iy, iw, iw, Math.max(2, corner - 2), mixHex(dark, col, 0.24));
    ctx.strokeStyle = bright; ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(ix + 4, iy + 2.5); ctx.lineTo(ix + iw - 4, iy + 2.5); ctx.stroke();

    if (kind === 0) {
      // FAST: lightning bolt
      const sx = half * 0.60;
      const sy = half * 0.66;
      const pts = [[0.16, -0.98], [-0.66, 0.08], [-0.10, 0.08], [-0.26, 0.98], [0.68, -0.16], [0.10, -0.16]];
      ctx.beginPath();
      pts.forEach(([px, py], i) => { const X = x + px * sx; const Y = y + py * sy; if (i === 0) ctx.moveTo(X, Y); else ctx.lineTo(X, Y); });
      ctx.closePath();
      ctx.fillStyle = '#f2fff6'; ctx.fill();
      ctx.strokeStyle = dark; ctx.lineWidth = 1; ctx.stroke();
    } else if (kind === 1) {
      // TINI: small cube with four arrows pressing inward
      const s = half * 0.62;
      fillRound(ctx, x - s / 2, y - s / 2, s, s, 2, '#f7f0ff');
      ctx.fillStyle = bright;
      for (const [dx, dy] of [[0, -1], [1, 0], [0, 1], [-1, 0]]) {
        const px = -dy;
        const py = dx;
        const baseX = x + dx * half * 0.74;
        const baseY = y + dy * half * 0.74;
        ctx.beginPath();
        ctx.moveTo(x + dx * half * 0.40, y + dy * half * 0.40);
        ctx.lineTo(baseX + px * half * 0.19, baseY + py * half * 0.19);
        ctx.lineTo(baseX - px * half * 0.19, baseY - py * half * 0.19);
        ctx.closePath(); ctx.fill();
      }
    } else if (kind === 2) {
      // BIG: bold plus with corner brackets
      const arm = half * 0.44;
      const bar = Math.max(4, half * 0.32);
      fillRound(ctx, x - bar / 2, y - arm, bar, arm * 2, 2, '#fff5e2');
      fillRound(ctx, x - arm, y - bar / 2, arm * 2, bar, 2, '#fff5e2');
      const bracket = half * 0.42;
      const off = half * 0.67;
      ctx.strokeStyle = bright; ctx.lineWidth = 2; ctx.beginPath();
      for (const [sx, sy] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) {
        const cx0 = x + sx * off;
        const cy0 = y + sy * off;
        ctx.moveTo(cx0, cy0); ctx.lineTo(cx0 - sx * bracket, cy0);
        ctx.moveTo(cx0, cy0); ctx.lineTo(cx0, cy0 - sy * bracket);
      }
      ctx.stroke();
    } else if (kind === BUFF_FIELD) {
      // FIELD: shield around the holder's goal
      const w = half * 0.74;
      const h = half * 0.84;
      ctx.beginPath();
      ctx.moveTo(x, y - h * 0.52);
      ctx.lineTo(x + w * 0.5, y - h * 0.28);
      ctx.lineTo(x + w * 0.5, y + h * 0.06);
      ctx.quadraticCurveTo(x + w * 0.48, y + h * 0.36, x, y + h * 0.52);
      ctx.quadraticCurveTo(x - w * 0.48, y + h * 0.36, x - w * 0.5, y + h * 0.06);
      ctx.lineTo(x - w * 0.5, y - h * 0.28);
      ctx.closePath();
      ctx.fillStyle = '#eef9ff'; ctx.fill();
      ctx.strokeStyle = dark; ctx.lineWidth = 1.3; ctx.stroke();
      ctx.strokeStyle = col; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.moveTo(x, y - h * 0.26); ctx.lineTo(x, y + h * 0.25); ctx.stroke();
    } else if (kind === BUFF_DISARM) {
      // DISARM: bold X (rival cannot collect buffs)
      const s = half * 0.36;
      ctx.save();
      ctx.lineCap = 'round';
      ctx.strokeStyle = dark; ctx.lineWidth = half * 0.30;
      ctx.beginPath(); ctx.moveTo(x - s, y - s); ctx.lineTo(x + s, y + s); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(x + s, y - s); ctx.lineTo(x - s, y + s); ctx.stroke();
      ctx.strokeStyle = '#fff0f2'; ctx.lineWidth = half * 0.18;
      ctx.beginPath(); ctx.moveTo(x - s, y - s); ctx.lineTo(x + s, y + s); ctx.stroke();
      ctx.beginPath(); ctx.moveTo(x + s, y - s); ctx.lineTo(x - s, y + s); ctx.stroke();
      ctx.restore();
    } else if (kind === BUFF_LONG) {
      // LONG: goal posts with outward arrows (wider target goal)
      const postH = half * 0.78;
      const postW = Math.max(3, half * 0.15);
      const off = half * 0.58;
      const ink = '#fff9d6';
      fillRound(ctx, x - off - postW / 2, y - postH / 2, postW, postH, 2, ink);
      fillRound(ctx, x + off - postW / 2, y - postH / 2, postW, postH, 2, ink);
      ctx.fillStyle = ink; ctx.strokeStyle = ink; ctx.lineWidth = 2;
      const tipL = x - off + postW / 2 + 1;
      const tipR = x + off - postW / 2 - 1;
      ctx.beginPath(); ctx.moveTo(tipL, y); ctx.lineTo(tipR, y); ctx.stroke();
      for (const dir of [-1, 1]) {
        const tipX = dir < 0 ? tipL : tipR;
        const baseX = tipX - dir * 7;
        ctx.beginPath();
        ctx.moveTo(tipX, y);
        ctx.lineTo(baseX, y - half * 0.27);
        ctx.lineTo(baseX, y + half * 0.27);
        ctx.closePath(); ctx.fill();
      }
    } else if (kind === BUFF_SLOW) {
      // SLOW: hourglass (rival moves at half speed)
      const w = half * 0.40;
      const h = half * 0.36;
      ctx.beginPath();
      ctx.moveTo(x - w, y - h); ctx.lineTo(x + w, y - h); ctx.lineTo(x + w * 0.22, y);
      ctx.lineTo(x + w, y + h); ctx.lineTo(x - w, y + h); ctx.lineTo(x - w * 0.22, y);
      ctx.closePath();
      ctx.fillStyle = '#fff2fa'; ctx.fill();
      ctx.strokeStyle = dark; ctx.lineWidth = 1.3; ctx.stroke();
    } else if (kind === BUFF_STICK) {
      // STICK: glue droplet with small satellite drops.
      ctx.beginPath();
      ctx.moveTo(x, y - half * 0.54);
      ctx.bezierCurveTo(x - half * 0.42, y - half * 0.08, x - half * 0.34, y + half * 0.36, x, y + half * 0.38);
      ctx.bezierCurveTo(x + half * 0.34, y + half * 0.36, x + half * 0.42, y - half * 0.08, x, y - half * 0.54);
      ctx.closePath();
      ctx.fillStyle = '#fff5e8'; ctx.fill();
      ctx.strokeStyle = dark; ctx.lineWidth = 1.2; ctx.stroke();
      ctx.fillStyle = bright;
      ctx.beginPath(); ctx.arc(x - half * 0.48, y + half * 0.25, half * 0.10, 0, Math.PI * 2); ctx.fill();
      ctx.beginPath(); ctx.arc(x + half * 0.48, y + half * 0.08, half * 0.085, 0, Math.PI * 2); ctx.fill();
    } else if (kind === BUFF_ANTIDOTE) {
      // ANTIDOTE: protective ring with a medical plus.
      ctx.save();
      ctx.strokeStyle = '#f0fffb'; ctx.lineWidth = Math.max(1.8, half * 0.12);
      ctx.beginPath(); ctx.arc(x, y, half * 0.46, 0, Math.PI * 2); ctx.stroke();
      const arm = half * 0.28;
      const bar = Math.max(4, half * 0.22);
      fillRound(ctx, x - bar / 2, y - arm, bar, arm * 2, 2, '#f2fffc');
      fillRound(ctx, x - arm, y - bar / 2, arm * 2, bar, 2, '#f2fffc');
      ctx.restore();
    }
    ctx.restore();
  }

  drawBuffBadge(ctx, kind, x, y, size = 13) {
    kind = kind | 0;
    if (kind < 0 || kind >= BUFF_NAMES.length) return;
    const col = BUFF_COLORS[kind];
    const bright = BUFF_BRIGHT[kind];
    const dark = BUFF_DARK[kind];
    ctx.save();
    fillRound(ctx, x, y, size, size, 3, dark);
    fillRound(ctx, x + 1, y + 1, size - 2, size - 2, 2, col);
    strokeRound(ctx, x + 0.5, y + 0.5, size - 1, size - 1, 3, bright, 1);
    drawText(ctx, BUFF_BADGE_LETTERS[kind] || '?', 9, '#ffffff', x + size / 2, y + size / 2 + 0.5,
      { align: 'center', baseline: 'middle', weight: 700, mono: true });
    ctx.restore();
  }

  drawPaddleBuffAura(ctx, state, team, x, y, radius, now) {
    const active = state.buffs_active || [[-1, 0], [-1, 0]];
    const own = active[team];
    const other = active[1 - team];
    if (own && own[0] >= 0 && own[0] < BUFF_NAMES.length && own[1] > 0) {
      const kind = own[0] | 0;
      const col = BUFF_COLORS[kind];
      const bright = BUFF_BRIGHT[kind];
      const pulse = 0.5 + 0.5 * Math.sin(now * 5.0 + team * 1.8);
      this.blitGlow(ctx, col, x, y, radius * 2.15, (54 + 22 * pulse) / 255);
      if (kind === 0) {
        ctx.save();
        ctx.beginPath(); ctx.rect(ARENA_LEFT - 4, ARENA_TOP - 4, ARENA_W + 8, ARENA_H + 8); ctx.clip();
        ctx.strokeStyle = col; ctx.lineWidth = 2;
        for (const side of [-1, 1]) {
          for (const [dyFrac, lnFrac, alpha] of [[-0.50, 0.55, 0.5], [0.0, 0.88, 0.65], [0.50, 0.55, 0.5]]) {
            const y1 = y + dyFrac * radius;
            const x0 = x + side * (radius + 7);
            ctx.globalAlpha = alpha;
            ctx.beginPath(); ctx.moveTo(x0, y1); ctx.lineTo(x0 + side * lnFrac * radius, y1); ctx.stroke();
          }
        }
        ctx.restore();
      } else if (kind === 2) {
        ctx.save();
        ctx.strokeStyle = bright; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.arc(x, y, radius + 6, 0, Math.PI * 2); ctx.stroke();
        ctx.restore();
      } else if (kind === BUFF_FIELD) {
        // FIELD: double blue shield ring around the saucer.
        ctx.save();
        ctx.strokeStyle = bright; ctx.lineWidth = 2.5;
        ctx.beginPath(); ctx.arc(x, y, radius + 7, 0, Math.PI * 2); ctx.stroke();
        ctx.strokeStyle = rgba(col, 0.7); ctx.lineWidth = 2;
        ctx.beginPath(); ctx.arc(x, y, radius + 13 + 2 * pulse, 0, Math.PI * 2); ctx.stroke();
        ctx.restore();
      } else if (kind === BUFF_DISARM) {
        // DISARM: red X around the saucer.
        ctx.save();
        ctx.strokeStyle = bright; ctx.lineWidth = 3; ctx.lineCap = 'round';
        const r = radius + 9;
        ctx.beginPath(); ctx.moveTo(x - r * 0.72, y - r * 0.72); ctx.lineTo(x + r * 0.72, y + r * 0.72); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(x + r * 0.72, y - r * 0.72); ctx.lineTo(x - r * 0.72, y + r * 0.72); ctx.stroke();
        ctx.restore();
      } else if (kind === BUFF_LONG) {
        // LONG: two golden arrows pushing outward from the saucer's sides.
        ctx.save();
        ctx.beginPath(); ctx.rect(ARENA_LEFT - 4, ARENA_TOP - 4, ARENA_W + 8, ARENA_H + 8); ctx.clip();
        ctx.strokeStyle = bright; ctx.fillStyle = bright; ctx.lineWidth = 2.5;
        for (const side of [-1, 1]) {
          const inner = x + side * (radius + 5);
          const tip = x + side * (radius + 23);
          const base = tip - side * 8;
          ctx.beginPath(); ctx.moveTo(inner, y); ctx.lineTo(tip, y); ctx.stroke();
          ctx.beginPath(); ctx.moveTo(tip, y); ctx.lineTo(base, y - 6.5); ctx.lineTo(base, y + 6.5); ctx.closePath(); ctx.fill();
        }
        ctx.restore();
      } else if (kind === BUFF_SLOW) {
        // SLOW: pink hourglass ring on the holder.
        ctx.save();
        ctx.strokeStyle = bright; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.arc(x, y, radius + 7, 0, Math.PI * 2); ctx.stroke();
        ctx.fillStyle = bright;
        for (const side of [-1, 1]) {
          const bx = x + side * (radius + 15);
          ctx.beginPath(); ctx.moveTo(bx - 5, y - 5); ctx.lineTo(bx + 5, y - 5); ctx.lineTo(bx, y); ctx.closePath(); ctx.fill();
          ctx.beginPath(); ctx.moveTo(bx - 5, y + 5); ctx.lineTo(bx + 5, y + 5); ctx.lineTo(bx, y); ctx.closePath(); ctx.fill();
        }
        ctx.restore();
      } else if (kind === BUFF_STICK) {
        // STICK: brown sticky blobs orbiting the saucer.
        ctx.save();
        ctx.strokeStyle = bright; ctx.lineWidth = 2.5;
        ctx.setLineDash([5, 6]);
        ctx.beginPath(); ctx.arc(x, y, radius + 8, 0, Math.PI * 2); ctx.stroke();
        ctx.setLineDash([]);
        ctx.fillStyle = col;
        for (let i = 0; i < 8; i++) {
          const ang = now * 0.9 + i * Math.PI * 2 / 8;
          const br = 2.6 + 1.1 * Math.sin(now * 4.0 + i * 1.7);
          ctx.beginPath();
          ctx.arc(x + Math.cos(ang) * (radius + 11), y + Math.sin(ang) * (radius + 11), br, 0, Math.PI * 2);
          ctx.fill();
        }
        ctx.restore();
      } else if (kind === BUFF_ANTIDOTE) {
        // ANTIDOTE: protective teal ring with orbiting plus signs.
        ctx.save();
        ctx.strokeStyle = bright; ctx.lineWidth = 2.5;
        ctx.setLineDash([7, 5]); ctx.lineDashOffset = -now * 12;
        ctx.beginPath(); ctx.arc(x, y, radius + 8, 0, Math.PI * 2); ctx.stroke();
        ctx.setLineDash([]);
        ctx.strokeStyle = col; ctx.lineWidth = 2;
        for (let i = 0; i < 5; i++) {
          const ang = now * 1.0 + i * Math.PI * 2 / 5;
          const px = x + Math.cos(ang) * (radius + 16);
          const py = y + Math.sin(ang) * (radius + 16);
          ctx.beginPath(); ctx.moveTo(px - 3, py); ctx.lineTo(px + 3, py);
          ctx.moveTo(px, py - 3); ctx.lineTo(px, py + 3); ctx.stroke();
        }
        ctx.restore();
      } else {
        // TINI: purple orbit sparks while active.
        ctx.save();
        ctx.fillStyle = C.purpleBright;
        for (let i = 0; i < 6; i++) {
          const ang = now * 2.4 + i * Math.PI * 2 / 6;
          ctx.beginPath();
          ctx.arc(x + Math.cos(ang) * (radius + 10), y + Math.sin(ang) * (radius + 10), 2, 0, Math.PI * 2);
          ctx.fill();
        }
        ctx.restore();
      }
    }
    if (other && other[0] === 1 && other[1] > 0) {
      ctx.save();
      ctx.fillStyle = C.purple;
      const ring = radius + 7;
      for (let i = 0; i < 14; i++) {
        const ang = now * 0.9 + i * Math.PI * 2 / 14;
        ctx.beginPath();
        ctx.arc(x + Math.cos(ang) * ring, y + Math.sin(ang) * ring, 2, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();
    }
    if (isSlowed(active, team)) {
      // Pink broken ring + downward chevrons: this saucer is slowed by Slow.
      ctx.save();
      const sc = BUFF_COLORS[BUFF_SLOW];
      ctx.strokeStyle = sc; ctx.lineWidth = 3; ctx.setLineDash([6, 7]);
      ctx.lineDashOffset = -now * 14;
      ctx.beginPath(); ctx.arc(x, y, radius + 8, 0, Math.PI * 2); ctx.stroke();
      ctx.setLineDash([]);
      ctx.strokeStyle = BUFF_BRIGHT[BUFF_SLOW]; ctx.lineWidth = 2;
      ctx.beginPath();
      for (const side of [-1, 1]) {
        const bx = x + side * (radius + 16);
        ctx.moveTo(bx - 5, y - 3); ctx.lineTo(bx, y + 3); ctx.lineTo(bx + 5, y - 3);
      }
      ctx.stroke();
      ctx.restore();
    }
  }

  drawPaddle(ctx, x, y, team, radius = PADDLE_R, charge = 0, showCharge = true, now = 0, blackened = false) {
    // Red / blue flying saucers: layered hull, glowing rim lights and a glass
    // cockpit dome.  The collision circle is still exactly `radius`.
    // A UFO blown up by a black bomb is rendered charred black.
    const red = team === 0;
    const teamC = blackened ? '#7a7a8c' : (red ? C.red : C.blue);
    const pal = blackened ? {
      team: '#262630', bright: '#7c7c90', light: '#3a3a48', dark: '#0a0a10', rim: '#040408', outline: '#000000',
      domeLight: '#8a8a9c', domeMid: '#3c3c4c', domeLow: '#101018', domeRim: '#000000',
    } : red ? {
      team: '#ff3a5a', bright: '#ff8294', light: '#ffc2cc', dark: '#66122a', rim: '#3a0814', outline: '#1a030a',
      domeLight: '#fff2f5', domeMid: '#ff8294', domeLow: '#b41e48', domeRim: '#3c0c1e',
    } : {
      team: '#3696ff', bright: '#8ed0ff', light: '#cdeaff', dark: '#082058', rim: '#06143c', outline: '#020716',
      domeLight: '#f2fbff', domeMid: '#8ed0ff', domeLow: '#1e66d0', domeRim: '#06143a',
    };
    const r = radius;
    const circle = (cx, cy, rad, fill) => {
      ctx.beginPath(); ctx.arc(cx, cy, Math.max(0, rad), 0, Math.PI * 2);
      if (fill) { ctx.fillStyle = fill; ctx.fill(); }
    };
    ctx.save();
    this.blitGlow(ctx, teamC, x, y, r * 1.78, (74 + 42 * clamp(charge, 0, 1)) / 255);

    // Drop shadow
    circle(x + Math.max(2, r * 0.09), y + Math.max(3, r * 0.13), r, '#02040b');

    // Outer hull with metallic vertical sheen
    circle(x, y, r, pal.outline);
    const hull = ctx.createLinearGradient(x - r * 0.55, y - r * 0.85, x + r * 0.55, y + r * 0.85);
    hull.addColorStop(0, pal.bright);
    hull.addColorStop(0.26, pal.team);
    hull.addColorStop(0.62, pal.dark);
    hull.addColorStop(1, pal.rim);
    circle(x, y, r - 1.2, hull);
    ctx.strokeStyle = pal.bright; ctx.lineWidth = Math.max(1.5, r * 0.045);
    ctx.beginPath(); ctx.arc(x, y, r - 1.8, 0, Math.PI * 2); ctx.stroke();

    // Saucer seam rings (dark groove + highlight)
    ctx.strokeStyle = rgba(pal.outline, 0.78); ctx.lineWidth = Math.max(1.5, r * 0.05);
    ctx.beginPath(); ctx.arc(x, y, r * 0.80, 0, Math.PI * 2); ctx.stroke();
    ctx.strokeStyle = rgba(pal.bright, 0.6); ctx.lineWidth = Math.max(1, r * 0.026);
    ctx.beginPath(); ctx.arc(x, y, r * 0.765, 0, Math.PI * 2); ctx.stroke();

    // Inner lifting-body disc
    const disc = ctx.createRadialGradient(x - r * 0.18, y - r * 0.22, r * 0.08, x, y, r * 0.76);
    disc.addColorStop(0, pal.bright);
    disc.addColorStop(0.42, pal.team);
    disc.addColorStop(0.80, pal.dark);
    disc.addColorStop(1, pal.rim);
    circle(x, y, r * 0.73, disc);
    ctx.strokeStyle = rgba(pal.outline, 0.85); ctx.lineWidth = Math.max(1.2, r * 0.042);
    ctx.beginPath(); ctx.arc(x, y, r * 0.73, 0, Math.PI * 2); ctx.stroke();

    // Running lights around the saucer rim (slowly rotating)
    const lightCount = 7;
    const spin = now * 0.55;
    for (let i = 0; i < lightCount; i++) {
      const ang = -Math.PI / 2 + spin + i * Math.PI * 2 / lightCount;
      const lx = x + Math.cos(ang) * r * 0.865;
      const ly = y + Math.sin(ang) * r * 0.865;
      const lit = blackened ? (i % 2 === 0 ? '#845232' : pal.light) : (i % 2 === 0 ? '#ffe27a' : pal.light);
      this.blitGlow(ctx, lit, lx, ly, r * 0.24, 0.6);
      circle(lx, ly, r * 0.092, pal.outline);
      circle(lx, ly, r * 0.070, lit);
      circle(lx - r * 0.022, ly - r * 0.022, r * 0.026, '#ffffff');
    }

    // Cockpit dome (slightly raised toward the top of the saucer)
    const cy = y - r * 0.055;
    circle(x, cy, r * 0.535, pal.outline);
    circle(x, cy, r * 0.495, pal.bright);
    circle(x, cy, r * 0.46, pal.dark);
    const dome = ctx.createRadialGradient(x - r * 0.16, cy - r * 0.20, r * 0.03, x, cy, r * 0.43);
    dome.addColorStop(0, '#ffffff');
    dome.addColorStop(0.20, pal.domeLight);
    dome.addColorStop(0.50, pal.domeMid);
    dome.addColorStop(0.84, pal.domeLow);
    dome.addColorStop(1, pal.domeRim);
    circle(x, cy, r * 0.435, dome);
    ctx.strokeStyle = rgba(pal.outline, 0.85); ctx.lineWidth = Math.max(1.2, r * 0.04);
    ctx.beginPath(); ctx.arc(x, cy, r * 0.435, 0, Math.PI * 2); ctx.stroke();
    // Glass specular highlights
    ctx.save();
    ctx.fillStyle = 'rgba(255,255,255,0.82)';
    ctx.beginPath();
    ctx.ellipse(x - r * 0.15, cy - r * 0.18, r * 0.135, r * 0.075, -0.55, 0, Math.PI * 2);
    ctx.fill();
    ctx.globalAlpha = 0.55;
    ctx.beginPath(); ctx.arc(x - r * 0.23, cy - r * 0.02, r * 0.042, 0, Math.PI * 2); ctx.fill();
    ctx.restore();
    // Tiny beacon inside the cockpit
    this.blitGlow(ctx, pal.light, x, cy, r * 0.30, 0.45);
    circle(x, cy, r * 0.085, rgba('#ffffff', 0.9));
    circle(x, cy, r * 0.045, '#ffffff');

    // Optional pulse charge ring (same behaviour as the desktop game)
    if (showCharge && charge > 0.002) {
      const ch = clamp(charge, 0, 1);
      const ringR = r + 11;
      const full = ch >= 0.995;
      this.blitGlow(ctx, full ? C.puck : teamC, x, y, ringR + 25, (34 + 56 * ch) / 255);
      ctx.strokeStyle = '#121a2e'; ctx.lineWidth = 4;
      ctx.beginPath(); ctx.arc(x, y, ringR, 0, Math.PI * 2); ctx.stroke();
      ctx.strokeStyle = '#344266'; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.arc(x, y, ringR + 3, 0, Math.PI * 2); ctx.stroke();
      const count = Math.max(2, Math.floor(ch * 72));
      const col = full ? C.puckBright : mixHex(teamC, C.puck, 0.72);
      ctx.fillStyle = col;
      for (let i = 0; i <= count; i++) {
        const ang = -Math.PI / 2 + Math.PI * 2 * ch * i / count;
        ctx.beginPath();
        ctx.arc(x + Math.cos(ang) * ringR, y + Math.sin(ang) * ringR, full ? 3 : 2, 0, Math.PI * 2);
        ctx.fill();
      }
      const la = -Math.PI / 2 + Math.PI * 2 * ch;
      ctx.fillStyle = '#ffffff';
      ctx.beginPath();
      ctx.arc(x + Math.cos(la) * ringR, y + Math.sin(la) * ringR, full ? 4 : 3, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.restore();
  }

  drawPuck(ctx, x, y, radius = PUCK_R) {
    const r = radius;
    ctx.save();
    this.blitGlow(ctx, '#ffd636', x, y, r * 3.5, 0.49);
    const circle = (cx, cy, rad, fill) => { ctx.beginPath(); ctx.arc(cx, cy, Math.max(0, rad), 0, Math.PI * 2); ctx.fillStyle = fill; ctx.fill(); };
    circle(x, y, r + 1.5, '#4a3006');
    circle(x - 1, y, r, '#f4c426');
    circle(x - 1, y - 1, r - 1.5, C.puck);
    circle(x - 2, y - 2, r - 4.5, '#ffea68');
    circle(x - 4, y - 4, r * 0.38, C.puckBright);
    circle(x - 5, y - 5, r * 0.17, '#fffce2');
    ctx.strokeStyle = '#fff6b8'; ctx.lineWidth = 1;
    ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.stroke();
    ctx.restore();
  }

  drawPulseRing(ctx, state, team) {
    const p = state.pads[team];
    const pulseT = p[4];
    const power = p[5];
    if (pulseT <= 0) return;
    const progress = clamp(1 - pulseT / PULSE_TIME, 0, 1);
    const startR = statePaddleRadius(state, team);
    const maxR = Math.max(PULSE_R + PULSE_BONUS * power, startR);
    const radius = startR + (maxR - startR) * easeOutCubic(progress);
    const x = p[0];
    const y = paddleY(team, p[2], p[3]);
    const accent = teamRgb(team);
    const alpha = 205 * Math.pow(1 - progress, 1.15);
    if (alpha <= 1) return;
    const col = mixHex(accent, C.puck, 0.55);
    ctx.save();
    ctx.beginPath(); ctx.rect(ARENA_LEFT - 4, ARENA_TOP - 4, ARENA_W + 8, ARENA_H + 8); ctx.clip();
    ctx.strokeStyle = rgba(col, alpha / 255); ctx.lineWidth = 3;
    ctx.beginPath(); ctx.arc(x, y, radius, 0, Math.PI * 2); ctx.stroke();
    ctx.strokeStyle = rgba(C.puck, (alpha * 0.70) / 255); ctx.lineWidth = 2;
    ctx.beginPath(); ctx.arc(x, y, Math.max(1, radius - 7), 0, Math.PI * 2); ctx.stroke();
    ctx.strokeStyle = rgba(accent, (alpha * 0.55) / 255); ctx.lineWidth = 1;
    ctx.beginPath(); ctx.arc(x, y, Math.max(1, radius + 4), 0, Math.PI * 2); ctx.stroke();
    ctx.restore();
    if (progress < 0.35) this.blitGlow(ctx, col, x, y, 72, (alpha * 0.85) / 255);
  }

  drawForceFields(ctx, state, now) {
    const active = state.buffs_active || [];
    if (!fieldActive(active, 0) && !fieldActive(active, 1)) return;
    const col = BUFF_COLORS[BUFF_FIELD];
    const bright = BUFF_BRIGHT[BUFF_FIELD];
    ctx.save();
    ctx.beginPath(); ctx.rect(ARENA_LEFT - 4, ARENA_TOP - 4, ARENA_W + 8, ARENA_H + 8); ctx.clip();
    for (const goalTeam of [0, 1]) {
      if (!fieldActive(active, goalTeam)) continue;
      const half = goalHalfWidth(active, goalTeam) + FIELD_MARGIN;
      const topGoal = goalTeam === 0;
      const barrierY = topGoal ? ARENA_TOP + FIELD_OFFSET : ARENA_BOTTOM - FIELD_OFFSET;
      const goalY1 = topGoal ? ARENA_TOP : barrierY;
      const pulse = 0.5 + 0.5 * Math.sin(now * 5.2 + goalTeam * 1.7);
      this.blitGlow(ctx, col, CENTER_X, barrierY, half * 1.05, 0.28 + 0.10 * pulse);
      // Translucent shield curtain between the barrier and the goal line.
      const grad = ctx.createLinearGradient(0, topGoal ? ARENA_TOP : ARENA_BOTTOM, 0, barrierY);
      grad.addColorStop(0, rgba(bright, 0.26 + 0.08 * pulse));
      grad.addColorStop(1, rgba(col, 0.05));
      ctx.fillStyle = grad;
      ctx.fillRect(CENTER_X - half, goalY1, half * 2, FIELD_OFFSET);
      // Curved shield arcs bulging toward the rink.
      for (let k = 0; k < 2; k++) {
        ctx.strokeStyle = rgba(bright, 0.42 - k * 0.16);
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.ellipse(CENTER_X, barrierY, half - k * 6, 12 + k * 7, 0, 0, Math.PI, !topGoal);
        ctx.stroke();
      }
      // Main glowing barrier line and end posts.
      ctx.lineCap = 'round';
      ctx.strokeStyle = rgba(col, 0.85); ctx.lineWidth = 8;
      ctx.beginPath(); ctx.moveTo(CENTER_X - half, barrierY); ctx.lineTo(CENTER_X + half, barrierY); ctx.stroke();
      ctx.strokeStyle = rgba(bright, 0.96); ctx.lineWidth = 3;
      ctx.beginPath(); ctx.moveTo(CENTER_X - half, barrierY); ctx.lineTo(CENTER_X + half, barrierY); ctx.stroke();
      ctx.strokeStyle = rgba(bright, 0.78); ctx.lineWidth = 2;
      for (const side of [-1, 1]) {
        const ex = CENTER_X + side * half;
        ctx.beginPath();
        ctx.moveTo(ex, barrierY);
        ctx.lineTo(ex, barrierY + (topGoal ? 18 : -18));
        ctx.stroke();
      }
      ctx.fillStyle = rgba('#ffffff', 0.85);
      for (let i = 0; i < 6; i++) {
        const x0 = CENTER_X - half + ((i + 0.5) / 6) * half * 2;
        ctx.beginPath(); ctx.arc(x0, barrierY, 2.2, 0, Math.PI * 2); ctx.fill();
      }
    }
    ctx.restore();
  }

  drawWorld(ctx, state, view, opts = {}) {
    const pads = state.pads;
    const puck = state.puck;
    ctx.save();
    ctx.beginPath(); ctx.rect(ARENA_LEFT - 4, ARENA_TOP - 4, ARENA_W + 8, ARENA_H + 8); ctx.clip();
    if (view.trail.length) {
      const total = view.trail.length;
      for (let i = 0; i < total; i++) {
        const [tx, ty] = view.trail[i];
        const frac = (i + 1) / total;
        ctx.fillStyle = rgba(C.puck, (86 * frac * frac) / 255);
        ctx.beginPath(); ctx.arc(tx, ty, Math.max(2, PUCK_R * 0.78 * frac), 0, Math.PI * 2); ctx.fill();
      }
    }
    ctx.restore();

    for (const team of [0, 1]) this.drawPulseRing(ctx, state, team);

    this.drawForceFields(ctx, state, view.time);

    for (const d of state.debuffs_field || []) this.drawDebuff(ctx, d, view.time);
    for (const buff of state.buffs_field || []) this.drawFieldBuff(ctx, buff, view.time);

    for (const team of [0, 1]) {
      const pad = pads[team];
      const py = paddleY(team, pad[2], pad[3]);
      const rad = statePaddleRadius(state, team);
      const expiring = buffExpiring(state.buffs_active, team);
      const blink = expiring ? (0.25 + 0.75 * (0.5 + 0.5 * Math.sin(view.time * 18.0 + team))) : 1;
      ctx.save();
      if (blink < 1) ctx.globalAlpha = blink;
      this.drawPaddleBuffAura(ctx, state, team, pad[0], py, rad, view.time);
      const blackened = !!(state.black_ufo && state.black_ufo[team]);
      this.drawPaddle(ctx, pad[0], py, team, rad, pad[1], true, view.time, blackened);
      ctx.restore();
    }

    this.drawPuck(ctx, puck[0], puck[1], PUCK_R);
    if (state.puck_stuck === 0 || state.puck_stuck === 1) {
      const team = state.puck_stuck;
      const pad = pads[team];
      const py = paddleY(team, pad[2], pad[3]);
      ctx.save();
      ctx.strokeStyle = BUFF_BRIGHT[BUFF_STICK];
      ctx.lineWidth = 3;
      ctx.setLineDash([4, 5]);
      ctx.beginPath(); ctx.moveTo(pad[0], py); ctx.lineTo(puck[0], puck[1]); ctx.stroke();
      ctx.setLineDash([]);
      ctx.strokeStyle = BUFF_COLORS[BUFF_STICK];
      ctx.lineWidth = 2.5;
      ctx.beginPath(); ctx.arc(puck[0], puck[1], PUCK_R + 5, 0, Math.PI * 2); ctx.stroke();
      ctx.restore();
    }
    // A coloured arc around the puck marks its most recent toucher, who claims
    // any buff square the puck touches.  Each touch switches the arc's colour.
    const last = state.puck_last_toucher;
    if (last === 0 || last === 1) {
      ctx.save();
      ctx.strokeStyle = last === 0 ? C.red : C.blue;
      ctx.lineWidth = 2.5; ctx.lineCap = 'round';
      ctx.beginPath();
      ctx.arc(puck[0], puck[1], PUCK_R + 7, -Math.PI * 0.78, -Math.PI * 0.06);
      ctx.stroke();
      ctx.restore();
    }
    this.drawExplosionCloud(ctx, state);
    this.drawParticles(ctx, view);
    this.drawFog(ctx, state, view.time, opts.fogBlock || null);
  }

  drawFog(ctx, state, now, fogBlock = null) {
    const fog = Number(state.fog_time) || 0;
    if (fog <= 0) return;
    const block = fogBlock || [false, false];
    if (block[0] && block[1]) return;
    const elapsed = FOG_DURATION - fog;
    const vis = clamp(Math.min(elapsed, fog) / 0.45, 0, 1);
    if (vis <= 0.001) return;
    ctx.save();
    ctx.beginPath();
    if (block[0] && !block[1]) ctx.rect(ARENA_LEFT - 4, CENTER_Y, ARENA_W + 8, ARENA_H / 2 + 4);
    else if (!block[0] && block[1]) ctx.rect(ARENA_LEFT - 4, ARENA_TOP - 4, ARENA_W + 8, ARENA_H / 2 + 4);
    else ctx.rect(ARENA_LEFT - 4, ARENA_TOP - 4, ARENA_W + 8, ARENA_H + 8);
    ctx.clip();
    ctx.fillStyle = rgba('#1c2638', 0.38 * vis);
    ctx.fillRect(ARENA_LEFT, ARENA_TOP, ARENA_W, ARENA_H);
    const cols = ['#2b3850', '#3b4a64', '#141c2c'];
    for (let i = 0; i < 18; i++) {
      const seed = i * 1.73;
      const drift = (now * (12 + (i % 5) * 4) + i * 73) % (ARENA_W + 180);
      const x = ARENA_LEFT - 90 + ((drift + Math.sin(now * 0.6 + seed) * 24 + ARENA_W + 180) % (ARENA_W + 180));
      const y = ARENA_TOP + ((i * 137 + Math.sin(now * 0.8 + seed) * 35 + 60) % ARENA_H);
      const rad = 72 + (i % 4) * 20 + Math.sin(now * 0.9 + seed) * 8;
      this.blitGlow(ctx, cols[i % 3], x, y, rad, 0.38 * vis);
      this.blitGlow(ctx, cols[(i + 1) % 3], x + 30, y + 12, rad * 0.7, 0.28 * vis);
    }
    ctx.restore();
  }

  drawExplosionCloud(ctx, state) {
    // Bomb sequence: an opaque gray cloud covers the victim's UFO, then thins
    // out over 2 s to reveal the blackened saucer.  The next 1 s is cloud-free
    // buffer time before the goal result is applied.
    if (state.phase !== 'explode') return;
    const team = state.explode_team;
    if (team !== 0 && team !== 1) return;
    const elapsed = Math.max(0, EXPLODE_TOTAL - Number(state.timer || 0));
    if (elapsed >= EXPLODE_CLOUD_TIME) return;
    const u = clamp(elapsed / EXPLODE_CLOUD_TIME, 0, 1);
    let alpha;
    if (u < 0.20) alpha = 0.98;
    else alpha = 0.98 * Math.pow(1 - (u - 0.20) / 0.80, 1.25);
    if (alpha <= 0.004) return;
    const pad = state.pads[team];
    const cx = pad[0];
    const cy = paddleY(team, pad[2], pad[3]);
    ctx.save();
    ctx.beginPath(); ctx.rect(ARENA_LEFT - 4, ARENA_TOP - 4, ARENA_W + 8, ARENA_H + 8); ctx.clip();
    // Opening blast flash ring.
    if (elapsed < 0.18) {
      const f = elapsed / 0.18;
      ctx.strokeStyle = rgba('#ffd27a', (1 - f) * 0.9);
      ctx.lineWidth = 4;
      ctx.beginPath(); ctx.arc(cx, cy, 26 + 74 * easeOutCubic(f), 0, Math.PI * 2); ctx.stroke();
    }
    const expand = 0.55 + 0.85 * easeOutCubic(u);
    const puffs = [];
    // Dense dark core so the blackened UFO is initially hidden.
    for (let i = 0; i < 5; i++) {
      const a = i * 2.399963 + (team === 0 ? 0.3 : 1.1) + u * 0.4;
      puffs.push({
        x: cx + Math.cos(a) * (5 + 12 * u) + (i === 0 ? 0 : (i - 2) * 7),
        y: cy + Math.sin(a) * (3 + 7 * u),
        r: (27 + 9 * u) * (0.9 + 0.1 * ((i * 17) % 5) / 5),
        tone: 92 + i * 9, a: 0.92,
      });
    }
    // Expanding gray smoke ring (outer lighter, inner darker).
    for (let layer = 0; layer < 2; layer++) {
      const count = layer === 0 ? 16 : 22;
      for (let i = 0; i < count; i++) {
        const a = i * 2.399963 + layer * 0.7 + (team === 0 ? 0.3 : 1.1) + u * 0.45 * layer;
        const f1 = ((i * 37 + layer * 19) % 100) / 100;
        const f2 = ((i * 53 + layer * 11) % 100) / 100;
        const dist = (18 + 46 * f1) * expand;
        const px = cx + Math.cos(a) * dist * 1.45;
        const py = cy + Math.sin(a) * dist * 0.78;
        const pr = (14 + 20 * f2) * (0.78 + 0.42 * u) * (layer === 0 ? 1.0 : 0.78);
        const base = layer === 0 ? 82 : 126;
        puffs.push({
          x: px, y: py, r: pr,
          tone: Math.round(base + 50 * f1),
          a: layer === 0 ? 0.82 : 0.68,
        });
      }
    }
    for (const p of puffs) {
      const t = clamp(p.tone, 0, 235);
      ctx.fillStyle = `rgba(${t},${t},${Math.min(255, t + 6)},${(alpha * p.a).toFixed(3)})`;
      ctx.beginPath(); ctx.arc(p.x, p.y, Math.max(1, p.r), 0, Math.PI * 2); ctx.fill();
    }
    ctx.restore();
  }

  drawParticles(ctx, view) {
    if (!view.particles.length) return;
    ctx.save();
    ctx.beginPath(); ctx.rect(ARENA_LEFT - 4, ARENA_TOP - 4, ARENA_W + 8, ARENA_H + 8); ctx.clip();
    for (const p of view.particles) {
      ctx.fillStyle = rgba(p.color, clamp(p.life / p.maxLife, 0, 1));
      ctx.beginPath(); ctx.arc(p.x, p.y, Math.max(1, p.size), 0, Math.PI * 2); ctx.fill();
    }
    ctx.restore();
  }

  flipRegion(ctx) {
    const r = FLIP_RECT;
    this.flipCtx.clearRect(0, 0, r.w, r.h);
    this.flipCtx.drawImage(this.canvas, r.x, r.y, r.w, r.h, 0, 0, r.w, r.h);
    ctx.save();
    ctx.translate(r.x, r.y + r.h);
    ctx.scale(1, -1);
    ctx.drawImage(this.flipCanvas, 0, 0);
    ctx.restore();
  }

  // -------------------------------------------------------------------- HUD
  drawPanel(ctx, x, y, w, h, opts = {}) {
    const { fill = C.panel, alpha = 0.93, border = C.border, radius = 18, lineWidth = 1 } = opts;
    ctx.save();
    fillRound(ctx, x, y, w, h, radius, rgba(fill, alpha));
    if (border && lineWidth > 0) strokeRound(ctx, x + 0.5, y + 0.5, w - 1, h - 1, radius, border, lineWidth);
    ctx.restore();
  }

  drawKeycap(ctx, label, x, y, opts = {}) {
    const { h = 28, accent = null, fontSize = 13, minW = 28 } = opts;
    ctx.save();
    ctx.font = fontString(fontSize, 700, true);
    const textW = ctx.measureText(label).width;
    const w = Math.max(minW, Math.ceil(textW + 16));
    const lip = '#070a14';
    const base = accent ? mixHex('#161c2c', accent, 0.16) : '#141b2f';
    const edge = accent || '#485c88';
    const ink = accent ? mixHex(accent, '#ffffff', 0.55) : '#dee8fa';
    fillRound(ctx, x, y + 2, w, h, 7, lip);
    fillRound(ctx, x, y, w, h, 7, base);
    strokeRound(ctx, x + 0.5, y + 0.5, w - 1, h - 1, 7, edge, 1);
    drawText(ctx, label, fontSize, ink, x + w / 2, y + h / 2 + 0.5, { align: 'center', baseline: 'middle', weight: 700, mono: true });
    ctx.restore();
    return { x, y, w, h, right: x + w, centerY: y + h / 2 };
  }

  teamRole(mode, team) {
    if (mode === 'local') return team === 0 ? 'PLAYER 1' : 'PLAYER 2';
    if (mode === 'cpu') return team === 0 ? 'CPU' : 'YOU';
    if (mode === 'host') return team === 0 ? 'HOST · YOU' : 'CHALLENGER';
    return team === 0 ? 'HOST' : 'CHALLENGER · YOU';
  }

  chargeKey(mode, team) {
    return mode === 'local' && team === 1 ? 'R-SHIFT' : 'SPACE';
  }

  chargeLabel(mode, team, device = 'keyboard') {
    if (device === 'controller') return 'A / B / X / RT';
    if (device === 'keyboard-full') return 'SPACE';
    return this.chargeKey(mode, team);
  }

  buffLabel(device = 'keyboard') {
    return device === 'controller' ? 'CLICK / Y' : 'CLICK / Q';
  }

  drawHeader(ctx, mode, statusLine, muted, modeLabel = null, state = null) {
    this.drawPuck(ctx, 30, 35, 7.0);
    ctx.save();
    const w1 = spacedText(ctx, 'HOCKEY', 30, C.ink, 48, 35, {
      align: 'left', baseline: 'middle', weight: 700, spacing: 3,
      shadowColor: 'rgba(0,0,0,0.7)', shadowBlur: 4,
    });
    const plusX = 48 + w1 + 6;
    const w2 = spacedText(ctx, '+', 31, C.puck, plusX, 35, {
      align: 'left', baseline: 'middle', weight: 700, spacing: 0,
      shadowColor: 'rgba(0,0,0,0.7)', shadowBlur: 4,
    });
    drawText(ctx, 'ORBITAL AIR HOCKEY', 11, C.dim, plusX + w2 + 16, 39, { baseline: 'middle', mono: true });
    ctx.restore();

    let label = modeLabel || MODE_LABEL[mode] || '';
    if (muted) label += ' · MUTED';
    const accent = mode === 'local' || mode === 'cpu' ? C.puck : mode === 'host' ? C.red : C.blue;
    spacedText(ctx, label, 13, accent, 1252, 24, { align: 'right', baseline: 'middle', weight: 700, mono: true, spacing: 1 });
    if (state && state.timed) {
      // Timed matches show the live remaining time in the top status line.
      const clock = clockText(state.time_left);
      ctx.save();
      ctx.font = fontString(12, 700, true);
      const cw = ctx.measureText(clock).width;
      ctx.restore();
      drawText(ctx, clock, 12, C.puck, 1252, 43, { align: 'right', baseline: 'middle', weight: 700, mono: true });
      if (statusLine) {
        drawText(ctx, statusLine, 11, C.dim, 1252 - cw - 14, 43, { align: 'right', baseline: 'middle', mono: true });
      }
    } else if (statusLine) {
      drawText(ctx, statusLine, 11, C.dim, 1252, 43, { align: 'right', baseline: 'middle', mono: true });
    }
    ctx.save();
    ctx.strokeStyle = rgba('#192540', 1); ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(28, 62.5); ctx.lineTo(1252, 62.5); ctx.stroke();
    ctx.strokeStyle = accent; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.moveTo(28, 62.5); ctx.lineTo(104, 62.5); ctx.stroke();
    ctx.restore();
  }

  drawTeamCard(ctx, rect, team, state, mode, side, device = 'keyboard') {
    const accent = team === 0 ? C.red : C.blue;
    const score = state.score[team];
    const charge = clamp(state.pads[team][1], 0, 1);
    const x = rect.x;
    const y = rect.y;
    const w = rect.w;
    const right = x + w;
    const centerx = x + w / 2;
    this.blitGlow(ctx, accent, centerx, y + 10, 135, 0.11);
    this.drawPanel(ctx, x, y, w, rect.h, {
      fill: mixHex(C.panel, accent, 0.035), alpha: 0.935, border: mixHex(C.border, accent, 0.42), radius: 18,
    });
    fillRound(ctx, x + 22, y + 18, 46, 4, 2, accent);
    spacedText(ctx, team === 0 ? 'RED' : 'BLUE', 27, accent, x + 21, y + 43, { align: 'left', baseline: 'middle', weight: 700, spacing: 3 });
    drawText(ctx, `${side} GOAL  ·  ${this.teamRole(mode, team)}`, 10, C.dim, x + 23, y + 74, { baseline: 'middle', mono: true });
    drawText(ctx, 'SCORE', 10, C.faint, centerx, y + 96, { align: 'center', baseline: 'middle', mono: true });
    glowText(ctx, String(score), 112, C.ink, centerx, y + 160, accent, 26, { weight: 700 });

    ctx.save();
    ctx.strokeStyle = '#202e4e'; ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(x + 22, y + 222.5); ctx.lineTo(right - 22, y + 222.5); ctx.stroke();
    ctx.restore();

    drawText(ctx, 'PULSE CHARGE', 10, C.dim, x + 22, y + 242, { baseline: 'middle', mono: true });
    drawText(ctx, `${String(Math.round(charge * 100)).padStart(2, '0')}%`, 15, charge > 0.002 ? C.puck : C.dim,
      right - 22, y + 240, { align: 'right', baseline: 'middle', weight: 700, mono: true });
    const bar = { x: x + 22, y: y + 258, w: w - 44, h: 10 };
    fillRound(ctx, bar.x, bar.y, bar.w, bar.h, 5, '#050912');
    strokeRound(ctx, bar.x + 0.5, bar.y + 0.5, bar.w - 1, bar.h - 1, 5, '#28365a', 1);
    if (charge > 0.004) {
      const fw = Math.max(3, (bar.w - 4) * charge);
      const full = charge >= 0.995;
      const col = full ? C.puckBright : mixHex(C.puck, accent, 0.26);
      this.blitGlow(ctx, col, bar.x + 2 + fw / 2, bar.y + 5, 36, 0.14);
      fillRound(ctx, bar.x + 2, bar.y + 2, fw, bar.h - 4, 4, col);
      if (fw > 10) {
        ctx.save(); ctx.strokeStyle = '#ffffeb'; ctx.lineWidth = 1;
        ctx.beginPath(); ctx.moveTo(bar.x + 2 + 4, bar.y + 3.5); ctx.lineTo(bar.x + 2 + fw - 4, bar.y + 3.5); ctx.stroke(); ctx.restore();
      }
    }
    ctx.save(); ctx.strokeStyle = '#162036'; ctx.lineWidth = 1;
    for (const frac of [0.25, 0.50, 0.75]) {
      const tx = Math.round(bar.x + bar.w * frac) + 0.5;
      ctx.beginPath(); ctx.moveTo(tx, bar.y + 2); ctx.lineTo(tx, bar.y + bar.h - 2); ctx.stroke();
    }
    ctx.restore();

    let status;
    let statusCol;
    if (charge >= 0.995) { status = 'FULL CHARGE  ·  RELEASE!'; statusCol = C.puckBright; }
    else if (charge > 0.002) { status = 'CHARGING  ·  SLOWED'; statusCol = C.puck; }
    else { status = 'READY  ·  HOLD ' + this.chargeLabel(mode, team, device); statusCol = C.faint; }
    drawText(ctx, status, 10, statusCol, x + 22, y + 282, { baseline: 'middle', mono: true });

    const active = state.buffs_active || [[-1, 0], [-1, 0]];
    const own = active[team];
    const other = active[1 - team];
    const held = (state.buffs_held || [-1, -1])[team];
    const usingY = y + 295;
    const storedY = y + 314;

    // USING slot: the active effect (plus rival Tini/Slow indicators when empty).
    drawText(ctx, 'USING', 9, C.faint, x + 22, usingY, { baseline: 'middle', weight: 700, mono: true });
    if (own && own[0] >= 0 && own[0] < BUFF_NAMES.length && own[1] > 0) {
      const kind = own[0] | 0;
      this.drawBuffBadge(ctx, kind, x + 56, usingY - 6, 12);
      drawText(ctx, BUFF_NAMES[kind], 10, BUFF_COLORS[kind], x + 74, usingY, { baseline: 'middle', weight: 700, mono: true });
      drawText(ctx, `${own[1].toFixed(1)}s`, 10, C.ink, right - 22, usingY, { align: 'right', baseline: 'middle', weight: 700, mono: true });
    } else if (other && other[0] === 1 && other[1] > 0 && statePaddleRadius(state, team) < PADDLE_R) {
      this.drawBuffBadge(ctx, 1, x + 56, usingY - 6, 12);
      drawText(ctx, 'SHRUNK BY RIVAL TINI', 10, C.purpleBright, x + 74, usingY, { baseline: 'middle', mono: true });
    } else if (other && other[0] === BUFF_SLOW && other[1] > 0) {
      this.drawBuffBadge(ctx, BUFF_SLOW, x + 56, usingY - 6, 12);
      drawText(ctx, 'SLOWED BY RIVAL SLOW', 10, BUFF_BRIGHT[BUFF_SLOW], x + 74, usingY, { baseline: 'middle', mono: true });
    } else if (isDisarmed(active, team)) {
      this.drawBuffBadge(ctx, BUFF_DISARM, x + 56, usingY - 6, 12);
      drawText(ctx, 'DISARMED', 10, BUFF_BRIGHT[BUFF_DISARM], x + 74, usingY, { baseline: 'middle', weight: 700, mono: true });
    } else {
      drawText(ctx, 'EMPTY', 10, C.faint, x + 58, usingY, { baseline: 'middle', mono: true });
    }

    // STORED slot: one saved buff, activated with a click/tap or Q.
    if (held >= 0 && held < BUFF_NAMES.length) {
      const kind = held | 0;
      fillRound(ctx, x + 13, storedY - 7.5, w - 26, 15, 6, rgba(BUFF_COLORS[kind], 0.16));
      strokeRound(ctx, x + 13.5, storedY - 7, w - 27, 14, 6, rgba(BUFF_COLORS[kind], 0.85), 1);
      drawText(ctx, 'STORED', 9, BUFF_COLORS[kind], x + 22, storedY, { baseline: 'middle', weight: 700, mono: true });
      this.drawBuffBadge(ctx, kind, x + 62, storedY - 6, 12);
      drawText(ctx, BUFF_NAMES[kind], 10, BUFF_COLORS[kind], x + 80, storedY, { baseline: 'middle', weight: 700, mono: true });
      drawText(ctx, this.buffLabel(device), 10, C.puckBright, right - 22, storedY, { align: 'right', baseline: 'middle', weight: 700, mono: true });
    } else {
      drawText(ctx, 'STORED', 9, C.faint, x + 22, storedY, { baseline: 'middle', weight: 700, mono: true });
      drawText(ctx, 'EMPTY', 10, C.faint, x + 64, storedY, { baseline: 'middle', mono: true });
      if (isDisarmed(active, team)) {
        drawText(ctx, 'DISARMED', 10, BUFF_BRIGHT[BUFF_DISARM], right - 22, storedY, { align: 'right', baseline: 'middle', weight: 700, mono: true });
      } else {
        drawText(ctx, 'GRAB A SQUARE', 10, '#627498', right - 22, storedY, { align: 'right', baseline: 'middle', mono: true });
      }
    }
  }

  drawHelpCard(ctx, rect, team, mode, cpuDifficulty = null, state = null, device = 'keyboard') {
    const accent = team === 0 ? C.red : C.blue;
    const x = rect.x;
    const y = rect.y;
    const right = x + rect.w;
    this.drawPanel(ctx, x, y, rect.w, rect.h, { fill: '#090e1c', alpha: 0.91, border: '#223256', radius: 18 });
    spacedText(ctx, 'CONTROLS', 12, C.dim, x + 22, y + 24, { align: 'left', baseline: 'middle', weight: 700, mono: true, spacing: 2 });
    spacedText(ctx, team === 0 ? 'RED' : 'BLUE', 11, accent, right - 22, y + 24, { align: 'right', baseline: 'middle', weight: 700, mono: true, spacing: 1 });
    ctx.save(); ctx.strokeStyle = '#1e2c4a'; ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(x + 22, y + 42.5); ctx.lineTo(right - 22, y + 42.5); ctx.stroke(); ctx.restore();

    if (mode === 'cpu' && team === 0) {
      const level = cpuDifficulty || 'normal';
      const heading = 'CPU RIVAL' + (level ? ' · ' + level.toUpperCase() : '');
      drawText(ctx, heading, 10, C.faint, x + 22, y + 59, { baseline: 'middle', mono: true });
      const descriptions = {
        easy: [
          'The CPU reacts slowly, misses',
          'wide shots and rarely fires',
          'charged pulses.',
          '',
          'You play BLUE at the bottom.',
        ],
        normal: [
          'Moderate reactions. It tracks',
          'the puck, fires charged pulses',
          'and sometimes grabs a buff.',
          '',
          'You play BLUE at the bottom.',
        ],
        hard: [
          'Quick reactions, strong pulses',
          'and it actively collects buffs.',
          'Expect accurate shots and',
          'tough rallies!',
          'You play BLUE at the bottom.',
        ],
      };
      const lines = descriptions[level] || descriptions.normal;
      lines.forEach((line, i) => drawText(ctx, line, 12, '#b0c0dc', x + 22, y + 88 + i * 22, { baseline: 'middle' }));
    } else {
      drawText(ctx, 'MOVE', 10, C.faint, x + 22, y + 55, { baseline: 'middle', mono: true });
      let kx = x + 22;
      if (device === 'controller') {
        this.drawKeycap(ctx, 'STICK / D-PAD', x + 22, y + 62, { h: 27, fontSize: 11, minW: 30 });
      } else {
        const full = device === 'keyboard-full' || mode !== 'local';
        const moveKeys = full ? ['A', 'D', '←', '→'] : (team === 0 ? ['A', 'D'] : ['←', '→']);
        for (const label of moveKeys) {
          const kr = this.drawKeycap(ctx, label, kx, y + 62, { h: 27, fontSize: 13, minW: 28 });
          kx = kr.right + 5;
        }
      }
      drawText(ctx, 'CHARGE & BLAST', 10, C.faint, x + 22, y + 102, { baseline: 'middle', mono: true });
      if (device === 'controller') {
        let cx = x + 22;
        for (const label of ['A', 'B', 'X', 'RT']) {
          const kr = this.drawKeycap(ctx, label, cx, y + 109, { h: 27, accent: C.puck, fontSize: 12, minW: 28 });
          cx = kr.right + 5;
        }
        drawText(ctx, 'or TRIGGER', 10, C.dim, cx + 3, y + 123, { baseline: 'middle', mono: true });
      } else {
        const ck = this.drawKeycap(ctx, this.chargeLabel(mode, team, device), x + 22, y + 109, { h: 27, accent: C.puck, fontSize: 12, minW: 28 });
        if (mode === 'local' && team === 1) {
          drawText(ctx, 'or ENTER', 10, C.dim, ck.right + 9, ck.centerY, { baseline: 'middle', mono: true });
        }
      }
      drawText(ctx, 'QUICK STORED BUFF', 10, C.faint, x + 22, y + 150, { baseline: 'middle', mono: true });
      let alt = '';
      let buffKey;
      if (device === 'controller') {
        buffKey = 'Y'; alt = 'or B / LB';
      } else {
        const full = device === 'keyboard-full' || mode !== 'local';
        if (full) { buffKey = 'Q'; alt = 'or E'; }
        else { buffKey = team === 0 ? 'Q' : 'E'; }
      }
      const qk = this.drawKeycap(ctx, buffKey, x + 22, y + 157, { h: 24, accent: C.puck, fontSize: 12, minW: 28 });
      if (alt) drawText(ctx, alt, 10, C.dim, qk.right + 8, qk.centerY, { baseline: 'middle', mono: true });
      drawText(ctx, 'Hold to charge, release to fire.', 10, C.dim, x + 22, y + 194, { baseline: 'middle', mono: true });
    }

    ctx.save(); ctx.strokeStyle = '#1e2c4a'; ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(x + 22, y + 207.5); ctx.lineTo(right - 22, y + 207.5); ctx.stroke(); ctx.restore();
    const ek = this.drawKeycap(ctx, device === 'controller' ? 'START' : 'ESC', x + 22, y + 220, { h: 22, fontSize: 10, minW: 26 });
    drawText(ctx, 'PAUSE', 10, C.faint, ek.right + 5, ek.centerY + 0.5, { baseline: 'middle', mono: true });
    const mk = this.drawKeycap(ctx, 'M', ek.right + 48, y + 220, { h: 22, fontSize: 10, minW: 26 });
    drawText(ctx, 'MUTE', 10, C.faint, mk.right + 5, mk.centerY + 0.5, { baseline: 'middle', mono: true });
    drawText(ctx, matchFormatText(state), 10, C.faint, right - 22, y + 250, { align: 'right', baseline: 'middle', mono: true });
  }

  drawHud(ctx, state, mode, statusLine, muted, flipped, opts = {}) {
    const devices = opts.teamDevices || ['keyboard', 'keyboard'];
    const norm = (d) => (d === 'controller' ? 'controller' : d === 'keyboard-full' ? 'keyboard-full' : 'keyboard');
    const redDev = norm(devices[0]);
    const blueDev = norm(devices[1]);
    this.drawHeader(ctx, mode, statusLine, muted, opts.modeLabel || null, state);
    this.drawTeamCard(ctx, CARD_L, 0, state, mode, goalSideLabel(0, flipped), redDev);
    this.drawTeamCard(ctx, CARD_R, 1, state, mode, goalSideLabel(1, flipped), blueDev);
    this.drawHelpCard(ctx, HELP_L, 0, mode, opts.cpuDifficulty || null, state, redDev);
    this.drawHelpCard(ctx, HELP_R, 1, mode, null, state, blueDev);
  }

  // -------------------------------------------------------- in-arena overlays
  tintArena(ctx, alpha) {
    ctx.save();
    ctx.fillStyle = rgba('#02040c', alpha);
    ctx.fillRect(ARENA_LEFT, ARENA_TOP, ARENA_W, ARENA_H);
    ctx.restore();
  }

  drawCountdownOverlay(ctx, state, mode, teamDevices = null) {
    this.tintArena(ctx, 78 / 255);
    const cx = CENTER_X;
    const cy = CENTER_Y;
    spacedText(ctx, 'FACE-OFF IN', 15, '#b0c8ee', cx, cy - 94, { align: 'center', baseline: 'middle', weight: 700, mono: true, spacing: 5 });
    const count = Math.min(3, Math.max(1, Math.ceil(Math.max(0, state.timer) / 0.8)));
    glowText(ctx, String(count), 132, '#fff8e0', cx, cy, C.puck, 30, { weight: 700 });
    const devs = (teamDevices || ['keyboard', 'keyboard']).map((d) => (
      d === 'controller' ? 'controller' : d === 'keyboard-full' ? 'keyboard-full' : 'keyboard'));
    const redKbd = this.chargeKey('local', 0);
    const blueKbd = this.chargeKey('local', 1);
    const kbdCharge = (team, dev) => (
      dev === 'controller' ? 'A / B / X / RT' : dev === 'keyboard-full' ? 'SPACE' : this.chargeKey('local', team));
    const kbdBuff = (team, dev) => (
      dev === 'controller' ? 'Y' : dev === 'keyboard-full' ? 'Q / E' : (team === 0 ? 'Q' : 'E'));
    let hint;
    let buffHint;
    if (mode === 'local') {
      if (devs[0] === 'controller' && devs[1] === 'controller') {
        hint = 'HOLD A / B / X / RT ON YOUR CONTROLLER  ·  RELEASE TO BLAST';
        buffHint = 'COLLECT BUFF SQUARES WITH YOUR UFO OR THE PUCK  ·  CLICK STORED OR PRESS Y';
      } else if (devs[0] === 'keyboard' && devs[1] === 'keyboard') {
        hint = `RED: HOLD ${redKbd}  ·  BLUE: HOLD ${blueKbd}  ·  RELEASE TO BLAST`;
        buffHint = 'COLLECT BUFF SQUARES WITH YOUR UFO OR THE PUCK  ·  CLICK STORED OR PRESS Q (RED) / E (BLUE)';
      } else {
        const rc = kbdCharge(0, devs[0]);
        const bc = kbdCharge(1, devs[1]);
        const rb = kbdBuff(0, devs[0]);
        const bb = kbdBuff(1, devs[1]);
        hint = `RED: HOLD ${rc}  ·  BLUE: HOLD ${bc}  ·  RELEASE TO BLAST`;
        buffHint = `COLLECT BUFF SQUARES  ·  CLICK STORED OR PRESS  ·  RED: ${rb}  ·  BLUE: ${bb}`;
      }
    } else {
      const human = mode === 'host' ? 0 : 1;
      const dev = devs[human];
      hint = dev === 'controller'
        ? 'HOLD A / B / X / RT OR TRIGGER TO CHARGE  ·  RELEASE TO BLAST'
        : `HOLD ${this.chargeKey(mode, human)} TO CHARGE  ·  RELEASE TO BLAST`;
      buffHint = dev === 'controller'
        ? 'COLLECT BUFF SQUARES WITH YOUR UFO OR THE PUCK  ·  CLICK STORED OR PRESS Y'
        : 'COLLECT BUFF SQUARES WITH YOUR UFO OR THE PUCK  ·  CLICK STORED OR PRESS Q';
    }
    drawText(ctx, hint, 11, '#96aacd', cx, cy + 104, { align: 'center', baseline: 'middle', mono: true });
    drawText(ctx, buffHint, 10, '#6e82a8', cx, cy + 125,
      { align: 'center', baseline: 'middle', mono: true });
  }

  drawGoOverlay(ctx, view) {
    if (view.goFlash <= 0) return;
    const alpha = clamp(view.goFlash / 0.25, 0, 1);
    const cx = CENTER_X;
    const cy = CENTER_Y - 26 - (0.62 - view.goFlash) * 22;
    this.blitGlow(ctx, C.puck, cx, cy, 120, 0.25 * alpha);
    spacedText(ctx, 'GO!', 70, C.puckBright, cx, cy, {
      align: 'center', baseline: 'middle', weight: 700, spacing: 5, alpha,
      shadowColor: 'rgba(0,0,0,0.6)', shadowBlur: 5,
    });
  }

  drawGoalOverlay(ctx, state) {
    const scorer = state.last_scorer === 0 || state.last_scorer === 1 ? state.last_scorer : 0;
    const accent = teamRgb(scorer);
    this.tintArena(ctx, 62 / 255);
    const cx = CENTER_X;
    const cy = CENTER_Y;
    glowText(ctx, 'GOAL!', 98, '#fffaea', cx, cy - 26, accent, 28, { weight: 700 });
    spacedText(ctx, scorer === 0 ? 'RED SCORES' : 'BLUE SCORES', 25, accent, cx, cy + 48,
      { align: 'center', baseline: 'middle', weight: 700, spacing: 5 });
    let sub;
    if (state.score[scorer] >= WIN_SCORE) sub = 'MATCH COMPLETE!';
    else if (state.score[scorer] === WIN_SCORE - 1) sub = 'MATCH POINT!';
    else sub = 'NEXT FACE-OFF IN A MOMENT';
    drawText(ctx, sub, 11, '#96aacd', cx, cy + 86, { align: 'center', baseline: 'middle', mono: true });
  }

  // ---------------------------------------------------------------- entries
  renderMenuBackdrop(now) {
    this.drawSpace(this.ctx, now);
  }

  renderMatch(state, view, opts) {
    const ctx = this.ctx;
    const { mode, statusLine, muted, flipped, modeLabel = null, cpuDifficulty = null, teamDevices = null, renderMode = '2d', modeLabel3d = null } = opts;

    // Three.js owns the rink and players in 3D mode. Keep this canvas
    // transparent and draw only the familiar HUD and phase overlays above it.
    if (renderMode === '3d') {
      ctx.clearRect(0, 0, WIDTH, HEIGHT);
      this.drawHud(ctx, state, mode, statusLine, muted, flipped, { modeLabel, cpuDifficulty, teamDevices });

      const phase = state.phase;
      if (phase === 'countdown') this.drawCountdownOverlay(ctx, state, mode, teamDevices);
      else if (phase === 'play') this.drawGoOverlay(ctx, view);
      else if (phase === 'goal') this.drawGoalOverlay(ctx, state);

      if (modeLabel3d) {
        spacedText(ctx, modeLabel3d, 13, C.puck, 1252, 24, {
          align: 'right', baseline: 'middle', weight: 700, mono: true, spacing: 1,
        });
      }
      return;
    }

    // Normal 2D render path
    this.drawRink(ctx, view.time, state);
    const activeBuffs = state.buffs_active || [];
    let fogBlock = [false, false];
    if (mode === 'local') {
      fogBlock = [antidoteActive(activeBuffs, 0), antidoteActive(activeBuffs, 1)];
    } else {
      const human = mode === 'host' ? 0 : 1;
      const blocked = antidoteActive(activeBuffs, human);
      fogBlock = [blocked, blocked];
    }
    this.drawWorld(ctx, state, view, { fogBlock });
    if (flipped) this.flipRegion(ctx);
    this.drawHud(ctx, state, mode, statusLine, muted, flipped, { modeLabel, cpuDifficulty, teamDevices });
    const phase = state.phase;
    if (phase === 'countdown') this.drawCountdownOverlay(ctx, state, mode, teamDevices);
    else if (phase === 'play') this.drawGoOverlay(ctx, view);
    else if (phase === 'goal') this.drawGoalOverlay(ctx, state);
  }
}
