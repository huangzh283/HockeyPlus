import * as H from '../js/config.js';
import { GameState, makeInput, ZERO_INPUT } from '../js/engine.js';
const ok = (c, m) => { if (!c) throw new Error('FAIL ' + m); console.log('ok', m); };
ok(H.BUFF_COUNT === 9 && H.BUFF_NAMES[7] === 'STICK' && H.BUFF_INTERVALS[7] === 60 && H.BUFF_DURATIONS[7] === 10, 'stick config');
ok(H.BUFF_COLORS[7] === '#b5763f' && H.BUFF_BADGE_LETTERS[7] === 'K', 'stick colour/letter');
ok(H.FOG_INTERVAL === 50 && H.FOG_DURATION === 5, 'fog config');
function fresh(seed = 5) {
  const g = new GameState(7, seed);
  g.phase = 'play'; g.timer = 0; g.serveTo = 0; g.stallT = 0;
  g.fieldBuffs = []; g.fieldDebuffs = []; g.buffNextKind = [-1, -1]; g.buffTimers = [999, 999];
  g.debuffTimers = [999, 999]; g.fogTimer = 999; g.fogTime = 0;
  g.puck.x = H.CENTER_X; g.puck.y = H.CENTER_Y; g.puck.vx = 0; g.puck.vy = 0;
  g.red.x = 500; g.blue.x = 800; g.red.charge = 0; g.blue.charge = 0; g.red.prevC = false; g.blue.prevC = false;
  g.puckLastToucher = -1;
  return g;
}
const ry = H.paddleY(0, 0, 0), by = H.paddleY(1, 0, 0);
// Red sticks on right-side contact and carries
let g = fresh(); g.buffHeld[0] = H.BUFF_STICK; g.activateBuff(0);
ok(g.buffActive[0][0] === H.BUFF_STICK && Math.abs(g.buffActive[0][1] - 10) < 1e-9, 'stick duration 10');
g.puck.x = g.red.x + 36 + 8; g.puck.y = ry;
g.update(1 / 120, ZERO_INPUT, ZERO_INPUT);
ok(g.puckStuck === 0, 'puck sticks to red side contact');
ok(Math.abs(Math.hypot(g.puck.x - g.red.x, g.puck.y - ry) - (36 + 13)) < 0.2, 'offset on UFO edge');
const dx0 = g.puck.x - g.red.x, dy0 = g.puck.y - ry;
g.update(0.1, makeInput(true, false, false), ZERO_INPUT);
ok(g.puckStuck === 0 && g.red.x < 500, 'puck carried with moving paddle');
ok(Math.abs((g.puck.x - g.red.x) - dx0) < 0.1 && Math.abs((g.puck.y - ry) - dy0) < 0.01, 'offset preserved');
g.update(1 / 120, makeInput(false, false, true), ZERO_INPUT);
ok(g.puckStuck === -1, 'press charge launches stuck puck');
ok(g.puck.vy > 500 && Math.abs(Math.hypot(g.puck.vx, g.puck.vy) - H.STICK_LAUNCH_SPEED) < 8, 'red launches forward '+g.puck.vy.toFixed(1));
ok(g.buffActive[0] && g.buffActive[0][0] === H.BUFF_STICK, 'stick buff remains after launch');
// Blue launch aims from contact side
let g2 = fresh(7); g2.buffHeld[1] = H.BUFF_STICK; g2.activateBuff(1);
g2.puck.x = g2.blue.x - 40; g2.puck.y = by;
g2.update(1 / 120, ZERO_INPUT, ZERO_INPUT);
ok(g2.puckStuck === 1, 'blue sticks');
g2.update(1 / 120, ZERO_INPUT, makeInput(false, false, true));
ok(g2.puck.vy < -500 && g2.puck.vx < 0, 'blue launches forward/aim left ' + g2.puck.vx.toFixed(1) + ',' + g2.puck.vy.toFixed(1));
// Expiry releases
let g3 = fresh(9); g3.buffActive[0] = [H.BUFF_STICK, 0.05];
g3.puck.x = g3.red.x + 36 + 8; g3.puck.y = ry;
g3.update(1 / 120, ZERO_INPUT, ZERO_INPUT); ok(g3.puckStuck === 0, 'stuck before expiry');
for (let i = 0; i < 4; i++) g3.update(0.05, ZERO_INPUT, ZERO_INPUT);
ok(g3.buffActive[0] === null && g3.puckStuck === -1, 'expiry releases stuck puck');
// No stick without buff
let g4 = fresh(11); g4.puck.x = g4.red.x + 36 + 8; g4.puck.y = ry;
g4.update(1 / 120, ZERO_INPUT, ZERO_INPUT); ok(g4.puckStuck === -1, 'no stick without buff');
// Blink helper
ok(H.buffExpiring([[0, 2.9], [-1, 0]], 0) === true && H.buffExpiring([[0, 3.0], [-1, 0]], 0) === false
  && H.buffExpiring([[0, 0.0], [-1, 0]], 0) === false && H.buffExpiring([[-1, 0], [-1, 0]], 0) === false, 'buffExpiring <3s');
// Fog appears after 50 s and lasts 5 s, next after another 50 s
let g5 = fresh(13); g5.fogTimer = 0.02;
g5.update(0.03, ZERO_INPUT, ZERO_INPUT);
ok(g5.fogTime > 4.9 && g5.fogTime <= 5 && g5.snapshot().fog_time > 4.9, 'fog starts after timer');
for (let i = 0; i < 120; i++) g5.update(0.05, ZERO_INPUT, ZERO_INPUT);
ok(g5.fogTime === 0, 'fog lasts 5 s then expires');
ok(g5.fogTimer > 43.5 && g5.fogTimer < 44.5, 'next fog timer counts down after 50 s cycle');
let g6 = fresh(15); g6.fogTimer = 0.01; g6.update(0.02, ZERO_INPUT, ZERO_INPUT);
ok(g6.fogTime > 4.9 && Math.abs(g6.fogTimer - (50 - 0.02)) < 0.02, 'fog timer resets +50s');
// Snapshot fields
let g7 = fresh(17); g7.buffActive[0] = [H.BUFF_STICK, 9]; g7.puck.x = g7.red.x + 36 + 8; g7.puck.y = ry;
g7.update(1 / 120, ZERO_INPUT, ZERO_INPUT);
ok(g7.snapshot().puck_stuck === 0, 'snapshot includes puck_stuck');
console.log('JS STICK/FOG ENGINE TESTS PASSED');
