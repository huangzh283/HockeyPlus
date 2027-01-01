// HOCKEY+ browser edition — presentation state for a match: particles,
// puck trail, countdown/GO flashes and sound triggers. Port of MatchView.

import {
  ARENA_LEFT, ARENA_RIGHT, ARENA_TOP, ARENA_BOTTOM, CENTER_X, CENTER_Y, PUCK_R,
  BUFF_COLORS, BUFF_DURATIONS, C, clamp, paddleY,
} from './config.js';

export class MatchView {
  constructor(audio) {
    this.audio = audio;
    this.lastEv = null;
    this.prevPhase = null;
    this.lastCount = null;
    this.goFlash = 0;
    this.trail = [];
    this.particles = [];
    this.time = 0;
    this.flipped = false;
    this.rng = { state: 4242 >>> 0 };
  }

  _rand() {
    // Local mulberry32 so particle bursts are deterministic and independent
    // of the game physics RNG.
    this.rng.state = (this.rng.state + 0x6d2b79f5) | 0;
    let t = this.rng.state;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  }

  _uniform(lo, hi) { return lo + (hi - lo) * this._rand(); }
  _choice(items) { return items[Math.floor(this._rand() * items.length)]; }

  _burst(x, y, color, count, speedLo, speedHi, sizeLo, sizeHi, lifeLo, lifeHi, gravity = 0) {
    for (let i = 0; i < count; i++) {
      const ang = this._uniform(0, Math.PI * 2);
      const speed = this._uniform(speedLo, speedHi);
      const life = this._uniform(lifeLo, lifeHi);
      this.particles.push({
        x, y, vx: Math.cos(ang) * speed, vy: Math.sin(ang) * speed,
        life, maxLife: life, color, size: this._uniform(sizeLo, sizeHi), gravity,
      });
    }
  }

  _goalBurst(scorer) {
    const accent = scorer === 0 ? C.red : C.blue;
    const topGoal = scorer === 1;
    const gx = CENTER_X;
    const gy = topGoal ? ARENA_TOP + 6 : ARENA_BOTTOM - 6;
    const baseAng = topGoal ? Math.PI / 2 : -Math.PI / 2;
    for (let i = 0; i < 46; i++) {
      const ang = baseAng + this._uniform(-1.05, 1.05);
      const speed = this._uniform(90, 440);
      const life = this._uniform(0.45, 1.05);
      const color = this._choice([accent, C.puck, C.ink]);
      this.particles.push({
        x: gx + this._uniform(-32, 32), y: gy, vx: Math.cos(ang) * speed, vy: Math.sin(ang) * speed,
        life, maxLife: life, color, size: this._uniform(1.6, 4.2), gravity: 95,
      });
    }
  }

  _confetti(winner) {
    const w = winner === 0 || winner === 1 ? winner : 0;
    const colors = [w === 0 ? C.red : C.blue, C.puck, C.ink, w === 0 ? C.blue : C.red];
    // Spawn from the visual top: world bottom when the view is flipped.
    const dir = this.flipped ? -1 : 1;
    const origin = this.flipped ? ARENA_BOTTOM - 10 : ARENA_TOP + 10;
    for (let i = 0; i < 70; i++) {
      const x = this._uniform(ARENA_LEFT + 20, ARENA_RIGHT - 20);
      const y = origin + dir * this._uniform(0, 110);
      const life = this._uniform(1.3, 2.4);
      this.particles.push({
        x, y, vx: this._uniform(-110, 110), vy: dir * this._uniform(20, 170),
        life, maxLife: life, color: this._choice(colors), size: this._uniform(2.0, 4.4), gravity: dir * 120,
      });
    }
  }

  update(state, dt) {
    this.time += dt;
    if (this.goFlash > 0) this.goFlash = Math.max(0, this.goFlash - dt);

    const damping = Math.exp(-0.9 * dt);
    const alive = [];
    for (const p of this.particles) {
      p.life -= dt;
      if (p.life <= 0) continue;
      p.vy += p.gravity * dt;
      p.vx *= damping;
      p.x += p.vx * dt;
      p.y += p.vy * dt;
      alive.push(p);
    }
    this.particles = alive;

    if (!state) return;
    const phase = state.phase;
    const paused = !!state.paused;
    const puck = state.puck;
    const ev = state.ev;

    if (this.lastEv === null) {
      this.lastEv = [...ev];
    } else {
      const prev = this.lastEv;
      if (ev[0] > prev[0]) {
        this.audio.play('hit');
        this._burst(puck[0], puck[1], C.puck, 6, 50, 185, 1.0, 3.0, 0.16, 0.34);
      }
      if (ev[1] > prev[1]) this.audio.play('wall', 0.055);
      if (ev[2] > prev[2]) this.audio.play('pulse', 0.06);
      if (ev[3] > prev[3]) {
        this.audio.play('goal', 0.1);
        const scorer = state.last_scorer === 0 || state.last_scorer === 1 ? state.last_scorer : 0;
        this._goalBurst(scorer);
      }
      if (ev.length > 4 && prev.length > 4 && ev[4] > prev[4]) {
        this.audio.play('buff', 0.08);
        const active = state.buffs_active || [];
        for (const team of [0, 1]) {
          const act = active[team];
          if (act && act[0] >= 0 && act[0] < BUFF_COLORS.length && act[1] > (BUFF_DURATIONS[act[0]] ?? 10) - 0.6) {
            const pad = state.pads[team];
            const px = pad[0];
            const py = paddleY(team, pad[2], pad[3]);
            this._burst(px, py, BUFF_COLORS[act[0] | 0], 15, 70, 245, 1.5, 4.2, 0.25, 0.58);
          }
        }
      }
      if (ev.length > 5 && prev.length > 5 && ev[5] > prev[5]) {
        this.audio.play('spawn', 0.1);
      }
      if (ev.length > 6 && prev.length > 6 && ev[6] > prev[6]) {
        // Black-bomb explosion at the victim's UFO (scorer is the survivor).
        const victim = state.explode_team === 0 || state.explode_team === 1
          ? state.explode_team
          : (state.last_scorer === 0 ? 1 : 0);
        const pad = state.pads[victim];
        const px = pad[0];
        const py = paddleY(victim, pad[2], pad[3]);
        this._burst(px, py, '#ff8a3c', 26, 70, 360, 1.5, 4.5, 0.30, 0.80);
        this._burst(px, py, '#ff304e', 14, 50, 280, 1.5, 4.0, 0.25, 0.65);
        this._burst(px, py, '#17171f', 18, 40, 220, 2.0, 5.0, 0.35, 0.85);
        this._burst(px, py, '#8a8f98', 22, 35, 190, 3.0, 7.0, 0.50, 1.10);
        this._burst(px, py, '#ffdc3e', 10, 90, 390, 1.2, 3.0, 0.25, 0.55);
        this.audio.play('explosion', 0.1);
      }
      this.lastEv = [...ev];
    }

    if (phase !== this.prevPhase) {
      if (phase === 'play' && this.prevPhase === 'countdown') {
        this.goFlash = 0.62;
        this.audio.play('go');
      } else if (phase === 'over') {
        this.audio.play('win');
        this._confetti(state.winner);
      }
      if (phase === 'goal' || phase === 'over' || phase === 'countdown' || phase === 'explode') this.trail.length = 0;
      if (phase === 'countdown' && this.prevPhase === 'over') this.particles.length = 0;
      this.prevPhase = phase;
    }

    if (phase === 'countdown') {
      const count = Math.min(3, Math.max(1, Math.ceil(Math.max(0, state.timer) / 0.8)));
      if (count !== this.lastCount) {
        this.lastCount = count;
        this.audio.play('tick', 0.12);
      }
    } else {
      this.lastCount = null;
    }

    if (phase === 'play' && !paused) {
      if (this.trail.length) {
        const [lx, ly] = this.trail[this.trail.length - 1];
        if (Math.hypot(puck[0] - lx, puck[1] - ly) > 95) this.trail.length = 0;
      }
      this.trail.push([puck[0], puck[1]]);
      if (this.trail.length > 10) this.trail.shift();
    } else if (phase === 'countdown' || phase === 'over') {
      this.trail.length = 0;
    }
  }
}
