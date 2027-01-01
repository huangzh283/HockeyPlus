// HOCKEY+ browser edition — deterministic, host-authoritative simulation.
// Direct JavaScript port of GameState from hockey.py (same rules, buffs and
// snapshot format).

import {
  ARENA_LEFT, ARENA_RIGHT, ARENA_TOP, ARENA_BOTTOM, CENTER_X, CENTER_Y,
  POCKET_DEPTH, PUCK_R, PUCK_MAX_SPEED, PUCK_SERVE_SPEED,
  PUCK_RESTITUTION, WALL_RESTITUTION, PUCK_FRICTION, POST_R,
  RED_LANE_Y, BLUE_LANE_Y, RED_START_X, BLUE_START_X, PADDLE_SPEED,
  CHARGE_TIME, CHARGE_SLOW, PULSE_R, PULSE_BONUS, PULSE_TIME, LUNGE_TIME,
  PULSE_SPEED_BASE, PULSE_SPEED_BONUS, COUNTDOWN_TIME, GOAL_PAUSE, STALL_LIMIT,
  WIN_SCORE, BUFF_FAST, BUFF_STICK, BUFF_COUNT, BUFF_HALF, BUFF_INTERVALS, BUFF_DURATIONS,
  BUFF_LIFETIME, BUFF_BLINK_TIME, DEBUFF_INTERVAL, DEBUFF_LIFETIME, EXPLODE_TOTAL,
  FOG_INTERVAL, FOG_DURATION, STICK_LAUNCH_SPEED,
  BUFF_X_MARGIN, BUFF_EDGE_OFFSET, FAST_MULT, BIG_MULT,
  SLOW_MULT, FIELD_OFFSET, FIELD_MARGIN, clamp, paddleY, paddleRadiusFor, goalHalfWidth,
  isDisarmed, isSlowed, fieldActive,
} from './config.js';

export const ZERO_INPUT = Object.freeze({ left: false, right: false, charge: false });

export function makeInput(left = false, right = false, charge = false) {
  return { left: !!left, right: !!right, charge: !!charge };
}

// Small seedable PRNG (mulberry32).  The server/host uses a random seed so
// every match differs; tests can pass a fixed seed.
export class Rng {
  constructor(seed) {
    this.state = (Number.isFinite(seed) ? seed : (Date.now() ^ Math.floor(Math.random() * 0xffffffff))) >>> 0;
    if (this.state === 0) this.state = 0x9e3779b9;
  }
  next() {
    this.state = (this.state + 0x6d2b79f5) | 0;
    let t = this.state;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  }
  uniform(lo, hi) { return lo + (hi - lo) * this.next(); }
  randrange(n) { return Math.floor(this.next() * n); }
  choice(items) { return items[this.randrange(items.length)]; }
}

function round(value, digits) {
  const m = 10 ** digits;
  return Math.round(value * m) / m;
}

class Paddle {
  constructor(x) {
    this.x = x;
    this.charge = 0;
    this.prevC = false;
    this.lungeT = 0;
    this.lungePower = 0;
    this.pulseT = 0;
    this.pulsePower = 0;
  }
}

class Puck {
  constructor(x, y, vx = 0, vy = 0) {
    this.x = x; this.y = y; this.vx = vx; this.vy = vy;
  }
}

export class FieldBuff {
  constructor(owner, kind, x, y, ttl, age = 0) {
    this.owner = owner; this.kind = kind; this.x = x; this.y = y;
    this.ttl = ttl; this.age = age;
  }
}

export class GameState {
  constructor(winScore = WIN_SCORE, seed = null, timedSeconds = 0) {
    this.winScore = winScore;
    this.timedSeconds = Math.max(0, Number(timedSeconds) || 0);
    this.timeLeft = this.timedSeconds;
    this.rng = new Rng(seed);
    // [hits, walls, pulses, goals, buffs collected, buffs spawned, black-bomb explosions]
    this.ev = [0, 0, 0, 0, 0, 0, 0];
    this.seq = 0;
    this.buffLastKind = [-1, -1];
    this.score = [0, 0];
    this.winner = -1;
    this.lastScorer = -1;
    this.paused = false;
    this.rematch = [false, false];
    this.serveTo = 0;
    this.red = new Paddle(RED_START_X);
    this.blue = new Paddle(BLUE_START_X);
    this.puck = new Puck(CENTER_X, CENTER_Y);
    this.paddleVel = [[0, 0], [0, 0]];
    this.phase = 'countdown';
    this.timer = COUNTDOWN_TIME;
    this.stallT = 0;
    this.fieldBuffs = [];
    this.buffActive = [null, null];
    this.buffHeld = [-1, -1];        // saved buff waiting for click/tap activation
    this.buffNextKind = [-1, -1];    // kind scheduled to appear next on each side
    this.buffTimers = [0, 0];        // spawn delay counting down for buffNextKind
    this.debuffTimers = [DEBUFF_INTERVAL, DEBUFF_INTERVAL];
    this.fogTimer = FOG_INTERVAL;
    this.fogTime = 0;
    this.fieldDebuffs = [];          // black hazard squares: {owner,x,y,ttl,age}
    this.blackUfo = [false, false];  // exploded UFOs stay black until the next round/face-off
    this.explodeTeam = -1;           // victim whose bomb sequence is playing
    this.puckLastToucher = -1;       // most recent paddle/pulse to touch the puck this rally
    this.puckStuck = -1;             // Stick buff: team the puck is stuck to, or -1
    this.puckStickDx = 0;            // offset from the paddle centre while stuck
    this.puckStickDy = 0;
    this.resetMatch();
  }

  // -- setup ------------------------------------------------------------
  resetMatch() {
    this.score = [0, 0];
    this.winner = -1;
    this.lastScorer = -1;
    this.paused = false;
    this.rematch = [false, false];
    this.buffLastKind = [-1, -1];
    this.timeLeft = this.timedSeconds;
    this.debuffTimers = [DEBUFF_INTERVAL, DEBUFF_INTERVAL];
    this.fogTimer = FOG_INTERVAL;
    this.fogTime = 0;
    this.fieldDebuffs = [];
    this.blackUfo = [false, false];
    this.explodeTeam = -1;
    this.puckStuck = -1;
    this.puckStickDx = 0;
    this.puckStickDy = 0;
    this.serveTo = this.rng.choice([0, 1]);
    this._setupRound();
  }

  _setupRound() {
    this.red = new Paddle(RED_START_X);
    this.blue = new Paddle(BLUE_START_X);
    this.puck = new Puck(CENTER_X, CENTER_Y);
    this.paddleVel = [[0, 0], [0, 0]];
    this.phase = 'countdown';
    this.timer = COUNTDOWN_TIME;
    this.stallT = 0;
    this.fieldBuffs = [];
    this.fieldDebuffs = [];
    this.blackUfo = [false, false];   // colour returns to normal for the next round
    this.explodeTeam = -1;
    this.buffActive = [null, null];
    this.buffHeld = [-1, -1];
    this.buffNextKind = [-1, -1];
    this.buffTimers = [0, 0];
    this._scheduleNextBuff(0);
    this._scheduleNextBuff(1);
    this.puckLastToucher = -1;
    this.puckStuck = -1;
    this.puckStickDx = 0;
    this.puckStickDy = 0;
  }

  // Pick the next square for a side and start that buff kind's spawn delay.
  _scheduleNextBuff(team) {
    let kind = this.rng.randrange(BUFF_COUNT);
    if (kind === this.buffLastKind[team]) {
      kind = (kind + 1 + this.rng.randrange(BUFF_COUNT - 1)) % BUFF_COUNT;
    }
    this.buffLastKind[team] = kind;
    this.buffNextKind[team] = kind;
    this.buffTimers[team] = BUFF_INTERVALS[kind];
  }

  _canStoreBuff(team) {
    // Two slots: one Stored buff and one Used (active) buff. Only the Stored
    // slot blocks collecting; an active Used buff does not.
    return this.buffHeld[team] < 0 && !isDisarmed(this.buffActive, team);
  }

  // Buffs are saved on pickup and stay idle until the player activates them.
  activateBuff(team) {
    team = team | 0;
    if (team !== 0 && team !== 1) return false;
    if (this.phase !== 'play' || this.paused) return false;
    const kind = this.buffHeld[team];
    if (kind < 0 || kind >= BUFF_COUNT) return false;
    this.buffHeld[team] = -1;
    const old = this.buffActive[team];
    if (old && old[0] === BUFF_STICK && this.puckStuck === team) this._releaseStuckPuck();
    this.buffActive[team] = [kind, BUFF_DURATIONS[kind] ?? 10];
    this._clampPaddleX(team);
    return true;
  }

  _paddle(team) { return team === 0 ? this.red : this.blue; }

  _stickActive(team) {
    const active = this.buffActive[team];
    return !!(active && active[0] === BUFF_STICK && active[1] > 0);
  }

  _releaseStuckPuck() {
    this.puckStuck = -1;
    this.puckStickDx = 0;
    this.puckStickDy = 0;
  }

  _launchStuckPuck(team) {
    const p = this._paddle(team);
    const rad = this._paddleRadius(team);
    const py = this._effY(team);
    const ty = team === 0 ? 1 : -1;   // Red attacks downward, Blue upward
    const aim = clamp(this.puckStickDx / Math.max(rad, 1), -0.85, 0.85);
    const norm = Math.hypot(aim, 1) || 1;
    const ux = aim / norm;
    const uy = ty / norm;
    const puck = this.puck;
    puck.vx = ux * STICK_LAUNCH_SPEED;
    puck.vy = uy * STICK_LAUNCH_SPEED;
    const startDist = rad + PUCK_R + 2.0;
    puck.x = clamp(p.x + ux * startDist, ARENA_LEFT + PUCK_R, ARENA_RIGHT - PUCK_R);
    puck.y = clamp(py + uy * startDist, ARENA_TOP + PUCK_R, ARENA_BOTTOM - PUCK_R);
    this.puckStuck = -1;
    this.puckStickDx = 0;
    this.puckStickDy = 0;
    this.puckLastToucher = team;
    this.stallT = 0;
  }

  _serve() {
    const team = this.serveTo;
    const angle = this.rng.uniform(0.22, 0.66);
    const speed = PUCK_SERVE_SPEED;
    const vx = speed * Math.sin(angle) * this.rng.choice([-1, 1]);
    const vy = speed * Math.cos(angle) * (team === 1 ? 1 : -1);
    this.puck.vx = vx;
    this.puck.vy = vy;
    this.phase = 'play';
    this.timer = 0;
    this.stallT = 0;
    this.puckLastToucher = -1;
    this._releaseStuckPuck();
  }

  setPaused(value) {
    value = !!value;
    if (value === this.paused || this.phase === 'over') return;
    this.paused = value;
    if (value) {
      for (const p of [this.red, this.blue]) {
        p.charge = 0;
        p.prevC = false;
      }
    }
  }

  requestRematch(team) {
    if (this.phase !== 'over') return false;
    this.rematch[team] = true;
    if (this.rematch[0] && this.rematch[1]) {
      this.resetMatch();
      return true;
    }
    return false;
  }

  // -- main loop --------------------------------------------------------
  update(dt, inpRed, inpBlue) {
    dt = clamp(dt, 0, 0.05);
    if (this.paused || dt <= 0 || this.phase === 'over') return;
    const steps = Math.max(1, Math.ceil(dt / (1 / 120)));
    const h = dt / steps;
    for (let i = 0; i < steps; i++) this._step(h, inpRed, inpBlue);
  }

  _step(h, inpRed, inpBlue) {
    if (this.phase === 'over') return;
    if (this.timedSeconds > 0 && (this.phase === 'play' || this.phase === 'goal')) {
      this.timeLeft = Math.max(0, this.timeLeft - h);
      if (this.timeLeft <= 0) { this._finishTimed(); return; }
    }
    if (this.phase === 'countdown') {
      this.timer -= h;
      if (this.timer <= 0) this._serve();
      return;
    }
    if (this.phase === 'goal') {
      this.timer -= h;
      this._moveGoalPuck(h);
      if (this.timer <= 0) this._afterGoal();
      return;
    }
    if (this.phase === 'explode') {
      // 2 s gray-cloud reveal + 1 s buffer, then the round result is applied.
      this.timer -= h;
      if (this.timer <= 0) this._resolveExplosion();
      return;
    }

    // phase === 'play'
    const oldRy = this._effY(0);
    const oldBy = this._effY(1);
    const oldRx = this.red.x;
    const oldBx = this.blue.x;
    this._updatePaddle(0, inpRed, h);
    this._updatePaddle(1, inpBlue, h);
    this._updateBuffs(h);
    this._updateDebuffs(h);
    if (this.phase !== 'play') return;
    this.paddleVel[0] = [(this.red.x - oldRx) / h, (this._effY(0) - oldRy) / h];
    this.paddleVel[1] = [(this.blue.x - oldBx) / h, (this._effY(1) - oldBy) / h];
    this._updatePuck(h);
  }

  _finishTimed() {
    this.timeLeft = 0;
    this.phase = 'over';
    this.timer = 0;
    this.puck.vx = 0;
    this.puck.vy = 0;
    this._releaseStuckPuck();
    for (const p of [this.red, this.blue]) { p.charge = 0; p.prevC = false; }
    this.winner = this.score[0] > this.score[1] ? 0 : this.score[1] > this.score[0] ? 1 : -1;
  }

  _effY(team) {
    const p = this._paddle(team);
    return paddleY(team, p.lungeT, p.lungePower);
  }

  _paddleRadius(team) { return paddleRadiusFor(this.buffActive, team); }

  _clampPaddleX(team) {
    const p = this._paddle(team);
    const rad = this._paddleRadius(team);
    p.x = clamp(p.x, ARENA_LEFT + rad, ARENA_RIGHT - rad);
  }

  _updatePaddle(team, inp, h) {
    const p = this._paddle(team);
    if (p.lungeT > 0) p.lungeT = Math.max(0, p.lungeT - h);
    if (p.pulseT > 0) p.pulseT = Math.max(0, p.pulseT - h);

    const c = !!inp.charge;
    const press = c && !p.prevC;
    if (press && this.puckStuck === team && this._stickActive(team)) {
      // Stick buff: pressing the charge/launch button fires the stuck puck.
      this._launchStuckPuck(team);
      p.charge = 0;
    } else if (c) {
      p.charge = Math.min(1, p.charge + h / CHARGE_TIME);
    } else if (p.prevC) {
      const power = Math.max(p.charge, 0.05);
      p.charge = 0;
      this._firePulse(team, power);
    } else {
      p.charge = 0;
    }
    p.prevC = c;

    const dir = (inp.right ? 1 : 0) - (inp.left ? 1 : 0);
    const active = this.buffActive[team];
    const fast = active !== null && active[0] === BUFF_FAST;
    const slowed = isSlowed(this.buffActive, team);
    if (dir) {
      const speed = PADDLE_SPEED * (fast ? FAST_MULT : 1) * (slowed ? SLOW_MULT : 1) * (c ? CHARGE_SLOW : 1);
      p.x += dir * speed * h;
    }
    this._clampPaddleX(team);
  }

  _spawnBuff(team) {
    if (this.buffNextKind[team] < 0) this._scheduleNextBuff(team);
    const kind = this.buffNextKind[team];
    this.buffNextKind[team] = -1;
    const p = this._paddle(team);
    const lo = ARENA_LEFT + BUFF_X_MARGIN;
    const hi = ARENA_RIGHT - BUFF_X_MARGIN;
    let x = this.rng.uniform(lo, hi);
    for (let i = 0; i < 8; i++) {
      if (Math.abs(x - p.x) >= 78) break;
      x = this.rng.uniform(lo, hi);
    }
    const off = this.rng.uniform(BUFF_EDGE_OFFSET[0], BUFF_EDGE_OFFSET[1]);
    const y = team === 0 ? ARENA_TOP + off : ARENA_BOTTOM - off;
    this.fieldBuffs.push(new FieldBuff(team, kind, x, y, BUFF_LIFETIME));
    this.ev[5] += 1;
  }

  _clearBuffs() {
    // Full reset (used at face-offs and by tests/tools).
    this.fieldBuffs = [];
    this.fieldDebuffs = [];
    this.buffActive = [null, null];
    this.buffHeld = [-1, -1];
    this.buffNextKind = [-1, -1];
    this.buffTimers = [0, 0];
    this._releaseStuckPuck();
    this._clampPaddleX(0);
    this._clampPaddleX(1);
  }

  _collectBuffsWithPuck() {
    if (!this.fieldBuffs.length) return;
    const puck = this.puck;
    for (const buff of [...this.fieldBuffs]) {
      if (!GameState._circleHitsSquare(puck.x, puck.y, PUCK_R, buff.x, buff.y, BUFF_HALF)) continue;
      // The most recent paddle/pulse to touch the puck gets the buff (the
      // puck's claim colour switches to whoever touched it last).  If nobody
      // has touched it yet, the square goes to its own side.
      const team = this.puckLastToucher === 0 || this.puckLastToucher === 1
        ? this.puckLastToucher : buff.owner;
      // A player can carry only one buff at a time (saved or active).
      if (!this._canStoreBuff(team)) continue;
      this.fieldBuffs = this.fieldBuffs.filter((b) => b !== buff);
      this.buffHeld[team] = buff.kind;
      this._scheduleNextBuff(buff.owner);
      this.ev[4] += 1;
      this._clampPaddleX(0);
      this._clampPaddleX(1);
      break;
    }
  }

  static _circleHitsSquare(cx, cy, radius, sx, sy, half) {
    const nx = clamp(cx, sx - half, sx + half);
    const ny = clamp(cy, sy - half, sy + half);
    const dx = cx - nx;
    const dy = cy - ny;
    return dx * dx + dy * dy <= radius * radius;
  }

  _updateBuffs(h) {
    for (let team = 0; team < 2; team++) {
      const active = this.buffActive[team];
      if (active !== null) {
        active[1] -= h;
        if (active[1] <= 0) {
          if (active[0] === BUFF_STICK && this.puckStuck === team) this._releaseStuckPuck();
          this.buffActive[team] = null;
        }
      }
    }

    const kept = [];
    for (const buff of this.fieldBuffs) {
      buff.age += h;
      buff.ttl -= h;
      if (buff.ttl <= 0) {
        this._scheduleNextBuff(buff.owner);
      } else {
        kept.push(buff);
      }
    }
    this.fieldBuffs = kept;

    for (let team = 0; team < 2; team++) {
      if (this.fieldBuffs.some((b) => b.owner === team)) continue;
      if (this.buffNextKind[team] < 0) this._scheduleNextBuff(team);
      this.buffTimers[team] -= h;
      if (this.buffTimers[team] <= 0) this._spawnBuff(team);
    }

    for (let team = 0; team < 2; team++) {
      const p = this._paddle(team);
      const rad = this._paddleRadius(team);
      const py = this._effY(team);
      for (const buff of [...this.fieldBuffs]) {
        if (buff.owner !== team) continue;
        if (!this._canStoreBuff(team)) continue;
        if (GameState._circleHitsSquare(p.x, py, rad, buff.x, buff.y, BUFF_HALF)) {
          this.fieldBuffs = this.fieldBuffs.filter((b) => b !== buff);
          this.buffHeld[team] = buff.kind;
          this._scheduleNextBuff(team);
          this.ev[4] += 1;
          break;
        }
      }
    }

    this._clampPaddleX(0);
    this._clampPaddleX(1);
  }

  _firePulse(team, power) {
    const p = this._paddle(team);
    p.pulseT = PULSE_TIME;
    p.pulsePower = power;
    p.lungeT = LUNGE_TIME;
    p.lungePower = 15 + 23 * power;
    this.ev[2] += 1;

    const px = p.x;
    const py = team === 0 ? RED_LANE_Y : BLUE_LANE_Y;
    const reach = PULSE_R + PULSE_BONUS * power;
    const puck = this.puck;
    const dx = puck.x - px;
    const dy = puck.y - py;
    const dist = Math.hypot(dx, dy);
    const forwardOk = team === 0 ? dy > -8 : dy < 8;
    if (!forwardOk || dist > reach + PUCK_R * 0.45) return;

    const aim = clamp(dx / Math.max(reach * 0.80, 1), -0.82, 0.82);
    const tx = aim * 0.72;
    const ty = team === 0 ? 1 : -1;
    const norm = Math.hypot(tx, ty) || 1;
    const curFwd = puck.vy * ty;
    let speed = Math.max(PULSE_SPEED_BASE + PULSE_SPEED_BONUS * power, curFwd + 120);
    speed = Math.min(speed, PUCK_MAX_SPEED);
    puck.vx = (tx / norm) * speed;
    puck.vy = (ty / norm) * speed;
    this.puckLastToucher = team;
    this.ev[0] += 1;
    this.stallT = 0;
  }

  _updatePuck(h) {
    const p = this.puck;
    if (this.puckStuck === 0 || this.puckStuck === 1) {
      const team = this.puckStuck;
      if (this._stickActive(team)) {
        const pad = this._paddle(team);
        const py = this._effY(team);
        p.x = clamp(pad.x + this.puckStickDx, ARENA_LEFT + PUCK_R, ARENA_RIGHT - PUCK_R);
        p.y = clamp(py + this.puckStickDy, ARENA_TOP + PUCK_R, ARENA_BOTTOM - PUCK_R);
        p.vx = this.paddleVel[team][0];
        p.vy = 0;
        this.stallT = 0;
        return;
      }
      this._releaseStuckPuck();
    }
    p.x += p.vx * h;
    p.y += p.vy * h;
    const damp = Math.exp(-PUCK_FRICTION * h);
    p.vx *= damp;
    p.vy *= damp;

    // Side barriers
    if (p.x - PUCK_R < ARENA_LEFT) {
      p.x = ARENA_LEFT + PUCK_R;
      if (p.vx < 0) { p.vx = -p.vx * WALL_RESTITUTION; this.ev[1] += 1; }
    } else if (p.x + PUCK_R > ARENA_RIGHT) {
      p.x = ARENA_RIGHT - PUCK_R;
      if (p.vx > 0) { p.vx = -p.vx * WALL_RESTITUTION; this.ev[1] += 1; }
    }

    // Goal posts (their positions move outward while a Long buff is active)
    const topHalfPost = goalHalfWidth(this.buffActive, 0);
    const bottomHalfPost = goalHalfWidth(this.buffActive, 1);
    const posts = [
      [CENTER_X - topHalfPost, ARENA_TOP], [CENTER_X + topHalfPost, ARENA_TOP],
      [CENTER_X - bottomHalfPost, ARENA_BOTTOM], [CENTER_X + bottomHalfPost, ARENA_BOTTOM],
    ];
    const minPost = POST_R + PUCK_R;
    for (const [px, py] of posts) {
      const dx = p.x - px;
      const dy = p.y - py;
      const d2 = dx * dx + dy * dy;
      if (d2 > 0 && d2 < minPost * minPost) {
        const d = Math.sqrt(d2);
        const nx = dx / d;
        const ny = dy / d;
        p.x = px + nx * minPost;
        p.y = py + ny * minPost;
        const vn = p.vx * nx + p.vy * ny;
        if (vn < 0) {
          p.vx -= (1 + 0.92) * vn * nx;
          p.vy -= (1 + 0.92) * vn * ny;
          this.ev[1] += 1;
        }
      } else if (d2 <= 1e-9) {
        p.y += minPost;
      }
    }

    // Force fields in front of protected goals (Field buff).
    this._applyForceFields();

    // Paddles (each touch switches the puck's claim to that player)
    this._collidePaddle(0);
    this._collidePaddle(1);

    // The puck can also pick up buff squares.  Do this before the goal check
    // so collecting Long can widen a goal in time to matter.
    this._collectBuffsWithPuck();
    const topHalf = goalHalfWidth(this.buffActive, 0);
    const bottomHalf = goalHalfWidth(this.buffActive, 1);
    const inTopMouth = p.x > CENTER_X - topHalf && p.x < CENTER_X + topHalf;
    const inBottomMouth = p.x > CENTER_X - bottomHalf && p.x < CENTER_X + bottomHalf;

    // Top / bottom walls and goals
    if (inTopMouth) {
      if (p.y < ARENA_TOP) { this._scoreGoal(1); return; }
    } else if (p.y - PUCK_R < ARENA_TOP) {
      p.y = ARENA_TOP + PUCK_R;
      if (p.vy < 0) { p.vy = -p.vy * WALL_RESTITUTION; this.ev[1] += 1; }
    }
    if (inBottomMouth) {
      if (p.y > ARENA_BOTTOM) { this._scoreGoal(0); return; }
    } else if (p.y + PUCK_R > ARENA_BOTTOM) {
      p.y = ARENA_BOTTOM - PUCK_R;
      if (p.vy > 0) { p.vy = -p.vy * WALL_RESTITUTION; this.ev[1] += 1; }
    }

    // Speed cap
    let speed = Math.hypot(p.vx, p.vy);
    if (speed > PUCK_MAX_SPEED) {
      const scale = PUCK_MAX_SPEED / speed;
      p.vx *= scale;
      p.vy *= scale;
      speed = PUCK_MAX_SPEED;
    }

    // Anti-stall relaunch
    if (speed < 95) {
      this.stallT += h;
      if (this.stallT >= STALL_LIMIT) {
        this.stallT = 0;
        const tx = CENTER_X + this.rng.uniform(-130, 130);
        const ty = p.y > CENTER_Y ? CENTER_Y - 60 : CENTER_Y + 60;
        const dx = tx - p.x;
        const dy = ty - p.y;
        const n = Math.hypot(dx, dy) || 1;
        p.vx = (dx / n) * 380;
        p.vy = (dy / n) * 380;
      }
    } else {
      this.stallT = 0;
    }
  }

  _applyForceFields() {
    const p = this.puck;
    if (fieldActive(this.buffActive, 0)) {
      const barrierY = ARENA_TOP + FIELD_OFFSET;
      const reach = goalHalfWidth(this.buffActive, 0) + FIELD_MARGIN + PUCK_R;
      if (Math.abs(p.x - CENTER_X) <= reach && p.y < barrierY + PUCK_R) {
        p.y = barrierY + PUCK_R;
        if (p.vy < 0) { p.vy = -p.vy * WALL_RESTITUTION; this.ev[1] += 1; }
      }
    }
    if (fieldActive(this.buffActive, 1)) {
      const barrierY = ARENA_BOTTOM - FIELD_OFFSET;
      const reach = goalHalfWidth(this.buffActive, 1) + FIELD_MARGIN + PUCK_R;
      if (Math.abs(p.x - CENTER_X) <= reach && p.y > barrierY - PUCK_R) {
        p.y = barrierY - PUCK_R;
        if (p.vy > 0) { p.vy = -p.vy * WALL_RESTITUTION; this.ev[1] += 1; }
      }
    }
  }

  _collidePaddle(team) {
    const p = this._paddle(team);
    const [pvx, pvy] = this.paddleVel[team];
    const py = this._effY(team);
    const puck = this.puck;
    const dx = puck.x - p.x;
    const dy = puck.y - py;
    const minD = this._paddleRadius(team) + PUCK_R;
    const d2 = dx * dx + dy * dy;
    if (d2 >= minD * minD) return;
    this.puckLastToucher = team;

    const d = Math.sqrt(d2);
    let nx;
    let ny;
    if (d < 1e-6) {
      nx = 0;
      ny = team === 0 ? 1 : -1;
    } else {
      nx = dx / d;
      ny = dy / d;
    }
    if (this._stickActive(team)) {
      // Stick buff: the puck locks onto the contact point anywhere on the UFO.
      this.puckStuck = team;
      this.puckStickDx = nx * minD;
      this.puckStickDy = ny * minD;
      puck.x = p.x + this.puckStickDx;
      puck.y = py + this.puckStickDy;
      puck.vx = 0;
      puck.vy = 0;
      this.ev[0] += 1;
      this.stallT = 0;
      return;
    }
    let newX = p.x + nx * (minD + 0.05);
    let newY = py + ny * (minD + 0.05);
    const wallLo = ARENA_LEFT + PUCK_R;
    const wallHi = ARENA_RIGHT - PUCK_R;
    if (newX < wallLo || newX > wallHi) {
      newX = clamp(newX, wallLo, wallHi);
      const horiz = newX - p.x;
      const remaining = minD * minD - horiz * horiz;
      if (remaining > 0) {
        let sign;
        if (ny > 0) sign = 1;
        else if (ny < 0) sign = -1;
        else sign = team === 0 ? 1 : -1;
        newY = py + sign * (Math.sqrt(remaining) + 0.05);
      }
    }
    puck.x = newX;
    puck.y = newY;
    const rvx = puck.vx - pvx;
    const rvy = puck.vy - pvy;
    const vn = rvx * nx + rvy * ny;
    if (vn < 0) {
      const j = -(1 + PUCK_RESTITUTION) * vn;
      puck.vx += j * nx;
      puck.vy += j * ny;
    }
    const sep = puck.vx * nx + puck.vy * ny;
    if (sep < 150) {
      const add = 150 - sep;
      puck.vx += add * nx;
      puck.vy += add * ny;
    }
    this.ev[0] += 1;
    this.stallT = 0;
  }

  _spawnDebuff(team) {
    const p = this._paddle(team);
    const lo = ARENA_LEFT + BUFF_X_MARGIN;
    const hi = ARENA_RIGHT - BUFF_X_MARGIN;
    let x = this.rng.uniform(lo, hi);
    for (let i = 0; i < 8; i++) {
      if (Math.abs(x - p.x) >= 78) break;
      x = this.rng.uniform(lo, hi);
    }
    const off = this.rng.uniform(BUFF_EDGE_OFFSET[0], BUFF_EDGE_OFFSET[1]);
    const y = team === 0 ? ARENA_TOP + off : ARENA_BOTTOM - off;
    this.fieldDebuffs.push({ owner: team, x, y, ttl: DEBUFF_LIFETIME, age: 0 });
  }

  _updateDebuffs(h) {
    // Arena fog: appears every 50 s of play and lasts 5 s.
    this.fogTimer -= h;
    if (this.fogTimer <= 0) {
      this.fogTimer += FOG_INTERVAL;
      this.fogTime = FOG_DURATION;
    }
    if (this.fogTime > 0) this.fogTime = Math.max(0, this.fogTime - h);
    // Timers run continuously through the match (40 s of play per side).
    for (let team = 0; team < 2; team++) {
      this.debuffTimers[team] -= h;
      if (this.debuffTimers[team] <= 0) {
        this.debuffTimers[team] += DEBUFF_INTERVAL;
        this._spawnDebuff(team);
      }
    }
    const kept = [];
    for (const d of this.fieldDebuffs) {
      d.age += h;
      d.ttl -= h;
      if (d.ttl > 0) kept.push(d);
    }
    this.fieldDebuffs = kept;

    // Only the owning player's UFO can set off their own black bomb.
    for (let team = 0; team < 2; team++) {
      const p = this._paddle(team);
      const rad = this._paddleRadius(team);
      const py = this._effY(team);
      for (const d of [...this.fieldDebuffs]) {
        if (d.owner !== team) continue;
        if (GameState._circleHitsSquare(p.x, py, rad, d.x, d.y, BUFF_HALF)) {
          // The black skull is a bomb hazard: Antidote does not defuse it.
          this._startExplosion(team);
          return;
        }
      }
    }
  }

  _startExplosion(team) {
    // Black bomb: explosion sound + gray cloud reveal (2 s) + buffer (1 s),
    // then _resolveExplosion applies the round result.  The victim's UFO is
    // blackened now and stays black through the goal pause; next face-off resets it.
    if (this.phase !== 'play') return;
    this.blackUfo[team] = true;
    this.explodeTeam = team;
    this.phase = 'explode';
    this.timer = EXPLODE_TOTAL;
    this.ev[6] += 1;               // explosion sound / burst at the victim's UFO
    this.puck.vx = 0;
    this.puck.vy = 0;
    this._releaseStuckPuck();
    for (const p of [this.red, this.blue]) { p.charge = 0; p.prevC = false; }
    this.serveTo = team;
    this.fieldBuffs = [];
    this.fieldDebuffs = [];
    this.puckLastToucher = -1;
  }

  _resolveExplosion() {
    const victim = this.explodeTeam;
    if (victim !== 0 && victim !== 1) { this.explodeTeam = -1; return; }
    const scorer = 1 - victim;
    this.explodeTeam = -1;
    this.score[scorer] += 1;
    this.lastScorer = scorer;
    this.ev[3] += 1;               // goal sound / goal burst after the buffer
    this.phase = 'goal';
    this.timer = GOAL_PAUSE;
    this.puck.vx = 0;
    this.puck.vy = 0;
    this.serveTo = victim;
    if (!this.timedSeconds && this.score[scorer] >= this.winScore) this.winner = scorer;
  }

  _scoreGoal(scorer) {
    this.score[scorer] += 1;
    this.lastScorer = scorer;
    this.ev[3] += 1;
    this.phase = 'goal';
    this.timer = GOAL_PAUSE;
    this.puck.vx *= 0.45;
    this.puck.vy *= 0.45;
    this._releaseStuckPuck();
    this.serveTo = 1 - scorer;
    // Waiting squares disappear at the goal.  Active buffs (including Long's
    // goal width) stay visible during the goal pause and reset at the next
    // countdown / face-off via _setupRound().
    this.fieldBuffs = [];
    this.fieldDebuffs = [];
    this.puckLastToucher = -1;
    if (!this.timedSeconds && this.score[scorer] >= this.winScore) this.winner = scorer;
  }

  _moveGoalPuck(h) {
    const p = this.puck;
    p.x += p.vx * h;
    p.y += p.vy * h;
    const damp = Math.exp(-7 * h);
    p.vx *= damp;
    p.vy *= damp;
    if (this.lastScorer === 0) {
      const half = goalHalfWidth(this.buffActive, 1);
      p.x = clamp(p.x, CENTER_X - half + 8, CENTER_X + half - 8);
      p.y = Math.min(p.y, ARENA_BOTTOM + POCKET_DEPTH - 2);
    } else {
      const half = goalHalfWidth(this.buffActive, 0);
      p.x = clamp(p.x, CENTER_X - half + 8, CENTER_X + half - 8);
      p.y = Math.max(p.y, ARENA_TOP - POCKET_DEPTH + 2);
    }
  }

  _afterGoal() {
    this.timer = 0;
    if (this.winner >= 0) {
      this.phase = 'over';
      this.puck.vx = 0;
      this.puck.vy = 0;
      this._releaseStuckPuck();
      for (const p of [this.red, this.blue]) { p.charge = 0; p.prevC = false; }
      return;
    }
    this._setupRound();
  }

  // -- snapshots --------------------------------------------------------
  snapshot() {
    this.seq += 1;
    const p = this.puck;
    return {
      t: 'state',
      seq: this.seq,
      phase: this.phase,
      timer: round(this.timer, 3),
      score: [this.score[0], this.score[1]],
      puck: [round(p.x, 2), round(p.y, 2), round(p.vx, 2), round(p.vy, 2)],
      pads: [
        [round(this.red.x, 2), round(this.red.charge, 3), round(this.red.lungeT, 3),
          round(this.red.lungePower, 2), round(this.red.pulseT, 3), round(this.red.pulsePower, 3)],
        [round(this.blue.x, 2), round(this.blue.charge, 3), round(this.blue.lungeT, 3),
          round(this.blue.lungePower, 2), round(this.blue.pulseT, 3), round(this.blue.pulsePower, 3)],
      ],
      paused: this.paused,
      rematch: [this.rematch[0], this.rematch[1]],
      ev: [...this.ev],
      buffs_active: this.buffActive.map((a) => (a ? [a[0], round(a[1], 2)] : [-1, 0])),
      buffs_held: [this.buffHeld[0], this.buffHeld[1]],
      buffs_field: this.fieldBuffs.map((b) => [b.owner, b.kind, round(b.x, 1), round(b.y, 1), round(b.ttl, 2), round(b.age, 2)]),
      debuffs_field: this.fieldDebuffs.map((d) => [d.owner, round(d.x, 1), round(d.y, 1), round(d.ttl, 2), round(d.age, 2)]),
      black_ufo: [!!this.blackUfo[0], !!this.blackUfo[1]],
      explode_team: this.explodeTeam,
      puck_last_toucher: this.puckLastToucher,
      puck_stuck: this.puckStuck,
      fog_time: round(this.fogTime, 3),
      win_score: this.winScore,
      timed: this.timedSeconds > 0,
      time_left: round(this.timeLeft, 3),
      winner: this.winner,
      last_scorer: this.lastScorer,
    };
  }
}
