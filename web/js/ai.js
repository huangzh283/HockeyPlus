// HOCKEY+ browser edition — CPU rival for solo matches.
// The CPU plays RED (top in the natural solo view) and the human plays BLUE
// at the bottom.  Three difficulty presets change reaction time, aim noise,
// prediction, pulse frequency and how eagerly the CPU collects its buffs.

import { RED_LANE_Y, ARENA_LEFT, ARENA_RIGHT, CENTER_X } from './config.js';
import { makeInput } from './engine.js';

export const CPU_DIFFICULTY_LABELS = {
  easy: 'EASY',
  normal: 'NORMAL',
  hard: 'HARD',
};

export const CPU_LEVELS = {
  easy: {
    label: 'EASY',
    reactionMin: 0.31,
    reactionMax: 0.557,
    noise: 70,
    predictMin: 0.03,
    predictMax: 0.098,
    chargeChance: 0.06,
    chargeRange: 128,
    holdMin: 0.156,
    holdMax: 0.42,
    hesitate: 0.3723,
    buffSeek: 0.01,
  },
  normal: {
    label: 'NORMAL',
    reactionMin: 0.135,
    reactionMax: 0.225,
    noise: 10,
    predictMin: 0.283,
    predictMax: 0.715,
    chargeChance: 0.42,
    chargeRange: 160,
    holdMin: 0.192,
    holdMax: 0.753,
    hesitate: 0.027,
    buffSeek: 0.4,
  },
  hard: {
    label: 'HARD',
    reactionMin: 0.111,
    reactionMax: 0.146,
    noise: 6,
    predictMin: 0.418,
    predictMax: 0.733,
    chargeChance: 0.44,
    chargeRange: 177,
    holdMin: 0.201,
    holdMax: 0.707,
    hesitate: 0.03,
    buffSeek: 0.73,
  },
};

export class CpuBrain {
  constructor(difficulty = 'normal') {
    this.level = 'normal';
    this.cfg = CPU_LEVELS.normal;
    this.setDifficulty(difficulty);
  }

  setDifficulty(difficulty) {
    const level = Object.prototype.hasOwnProperty.call(CPU_LEVELS, difficulty) ? difficulty : 'normal';
    this.level = level;
    this.cfg = CPU_LEVELS[level];
    this.reset();
  }

  reset() {
    this.nextDecisionAt = 0;
    this.charging = false;
    this.hold = 0;
    this.left = false;
    this.right = false;
  }

  _rand(lo, hi) {
    return lo + (hi - lo) * Math.random();
  }

  _chooseTarget(engine, cfg) {
    const p = engine.red;
    const puck = engine.puck;
    const lane = RED_LANE_Y;
    let target = puck.x;

    // Predict where the puck will cross the CPU's lane.
    if (Math.abs(puck.vy) > 40) {
      const tt = (lane - puck.y) / puck.vy;
      if (tt > 0.02 && tt < 0.75) {
        target = puck.x + puck.vx * tt * this._rand(cfg.predictMin, cfg.predictMax);
      }
    }

    // When it is safe, better levels detour to collect their own buff square
    // (only while their single buff slot is free).
    const canCollect = engine.buffHeld[0] < 0;
    const ownBuff = canCollect ? engine.fieldBuffs.find((b) => b.owner === 0 && b.ttl > 0.8) : null;
    const threat = puck.vy < -60 && puck.y > lane && puck.y < 520;
    if (ownBuff && !threat && Math.random() < cfg.buffSeek) {
      target = ownBuff.x + this._rand(-cfg.noise * 0.35, cfg.noise * 0.35);
    }

    target = Math.max(ARENA_LEFT + 42, Math.min(ARENA_RIGHT - 42, target));
    return target + this._rand(-cfg.noise, cfg.noise);
  }

  nextInput(engine, elapsed, dt) {
    if (engine.phase !== 'play') {
      this.reset();
      return { left: false, right: false, charge: false };
    }
    if (engine.paused) return { left: false, right: false, charge: false };
    // The CPU uses a saved buff immediately.
    if (engine.buffHeld && engine.buffHeld[0] >= 0) engine.activateBuff(0);
    // Stick buff: press (and release first if needed) to launch a stuck puck.
    if (engine.puckStuck === 0) {
      this.charging = false;
      if (engine.red && engine.red.prevC) return makeInput(false, false, false);
      return makeInput(false, false, true);
    }

    const cfg = this.cfg;
    const p = engine.red;
    const puck = engine.puck;
    const lane = RED_LANE_Y;

    if (elapsed >= this.nextDecisionAt) {
      this.nextDecisionAt = elapsed + this._rand(cfg.reactionMin, cfg.reactionMax);
      const target = this._chooseTarget(engine, cfg);
      const d = target - p.x;
      let left = d < -7;
      let right = d > 7;
      // Easy level sometimes hesitates instead of reacting immediately.
      if (Math.random() < cfg.hesitate) {
        left = false;
        right = false;
      }
      this.left = left;
      this.right = right;

      const dist = Math.hypot(puck.x - p.x, puck.y - lane);
      const ahead = puck.y > lane - 8;
      if (!this.charging && ahead && dist < cfg.chargeRange && Math.random() < cfg.chargeChance) {
        this.charging = true;
        this.hold = this._rand(cfg.holdMin, cfg.holdMax);
      }
    }

    if (this.charging) {
      this.hold -= dt;
      if (this.hold <= 0) {
        this.charging = false;
        return makeInput(this.left, this.right, false);
      }
      return makeInput(this.left, this.right, true);
    }
    return makeInput(this.left, this.right, false);
  }
}
