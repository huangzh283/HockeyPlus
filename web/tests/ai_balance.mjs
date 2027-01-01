// CPU difficulty balance check for HOCKEY+ (Node 18+, no dependencies).
//
//   node web/tests/ai_balance.mjs
//
// Runs 14 seeded matches per difficulty (first to 5) with the CPU playing RED
// and a fixed scripted "moderate human" opponent playing BLUE.  The seeds are
// fixed so the reported scores are reproducible (including the UFO/buff rules
// and the puck-collects-buffs / Long goal rule):
//
//   Easy   3/14   Normal   7/14   Hard   12/14

import { BLUE_LANE_Y } from '../js/config.js';
import { GameState, makeInput, ZERO_INPUT } from '../js/engine.js';
import { CpuBrain } from '../js/ai.js';

const DT = 1 / 60;
const WIN_SCORE = 5;
const MATCHES_PER_LEVEL = 14;
const ROW_SEED_BASE = 2370;        // per-row RNG seed = ROW_SEED_BASE + m * 7919
const EXPECTED_WINS = { easy: 3, normal: 7, hard: 12 };

function mulberry32(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// Scripted moderate opponent for BLUE (bottom): tracks/predicts the puck with
// human-like reaction delay and noise, and fires charged pulses now and then.
function makeBlueBot() {
  let nextDecision = 0;
  let left = false;
  let right = false;
  let charging = false;
  let hold = 0;
  return (game, t, dt) => {
    if (game.phase !== 'play' || game.paused) return ZERO_INPUT;
    if (game.buffHeld[1] >= 0) game.activateBuff(1);
    const p = game.blue;
    const puck = game.puck;
    const lane = BLUE_LANE_Y;
    if (t >= nextDecision) {
      nextDecision = t + 0.11 + Math.random() * 0.12;
      let target = puck.x;
      if (Math.abs(puck.vy) > 40) {
        const tt = (lane - puck.y) / puck.vy;
        if (tt > 0.02 && tt < 0.75) {
          target = puck.x + puck.vx * tt * (0.25 + Math.random() * 0.35);
        }
      }
      target += (Math.random() * 2 - 1) * 20;
      const d = target - p.x;
      left = d < -7;
      right = d > 7;
      const dist = Math.hypot(puck.x - p.x, puck.y - lane);
      const ahead = puck.y < lane + 8;
      if (!charging && ahead && dist < 160 && Math.random() < 0.35) {
        charging = true;
        hold = 0.18 + Math.random() * 0.5;
      }
    }
    if (charging) {
      hold -= dt;
      if (hold <= 0) {
        charging = false;
        return makeInput(left, right, false);
      }
      return makeInput(left, right, true);
    }
    return makeInput(left, right, false);
  };
}

function playMatch(level, index) {
  Math.random = mulberry32(ROW_SEED_BASE + index * 7919);
  const game = new GameState(WIN_SCORE, 1000 + index * 37);
  const cpu = new CpuBrain(level);
  const bot = makeBlueBot();
  let t = 0;
  while (game.phase !== 'over' && t < 60 * 480) {
    t += DT;
    game.update(DT, cpu.nextInput(game, t, DT), bot(game, t, DT));
  }
  return {
    finished: game.phase === 'over',
    winner: game.winner,
    score: game.score,
    cpuGoals: game.score[0],
    blueGoals: game.score[1],
  };
}

function runLevel(level) {
  let wins = 0;
  let done = 0;
  let cpuGoals = 0;
  let blueGoals = 0;
  const scores = [];
  for (let i = 0; i < MATCHES_PER_LEVEL; i++) {
    const result = playMatch(level, i);
    if (!result.finished) continue;
    done++;
    cpuGoals += result.cpuGoals;
    blueGoals += result.blueGoals;
    if (result.winner === 0) wins++;
    scores.push(`${result.cpuGoals}-${result.blueGoals}`);
  }
  return { wins, done, cpuGoals, blueGoals, scores };
}

console.log(`CPU difficulty balance — ${MATCHES_PER_LEVEL} seeded matches per level, first to ${WIN_SCORE}`);
console.log('CPU plays RED; a fixed moderate scripted opponent plays BLUE.');
let failed = false;
for (const level of ['easy', 'normal', 'hard']) {
  const r = runLevel(level);
  const expected = EXPECTED_WINS[level];
  const mark = r.wins === expected && r.done === MATCHES_PER_LEVEL ? 'OK' : 'MISMATCH';
  console.log(
    `${level.toUpperCase().padEnd(6)} ${String(r.wins).padStart(2)}/${MATCHES_PER_LEVEL} wins` +
    `  (goals ${r.cpuGoals}-${r.blueGoals})  [${mark}; expected ${expected}/${MATCHES_PER_LEVEL}]`,
  );
  console.log(`       ${r.scores.join(' ')}`);
  if (r.wins !== expected || r.done !== MATCHES_PER_LEVEL) failed = true;
}
if (failed) {
  console.error('Difficulty balance drifted from the expected Easy 3/14, Normal 7/14, Hard 12/14.');
  process.exitCode = 1;
} else {
  console.log('AI BALANCE TEST PASSED — Easy 3/14, Normal 7/14, Hard 12/14');
}
