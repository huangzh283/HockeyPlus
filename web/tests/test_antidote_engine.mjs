import * as H from '../js/config.js';
import { GameState, makeInput, ZERO_INPUT, FieldBuff } from '../js/engine.js';
const ok = (c, m) => { if (!c) throw new Error('FAIL ' + m); console.log('ok', m); };
function fresh(seed = 5) {
  const g = new GameState(7, seed);
  g.phase = 'play'; g.timer = 0; g.serveTo = 0; g.stallT = 0;
  g.fieldBuffs = []; g.fieldDebuffs = []; g.buffNextKind = [-1, -1]; g.buffTimers = [999, 999];
  g.buffHeld = [-1, -1]; g.buffActive = [null, null];
  g.debuffTimers = [999, 999]; g.fogTimer = 999; g.fogTime = 0;
  g.puck.x = H.CENTER_X; g.puck.y = H.CENTER_Y; g.puck.vx = 0; g.puck.vy = 0;
  g.red.x = 500; g.blue.x = 800; g.red.charge = 0; g.blue.charge = 0; g.red.prevC = false; g.blue.prevC = false;
  g.puckLastToucher = -1;
  return g;
}
const ry = H.paddleY(0, 0, 0), by = H.paddleY(1, 0, 0);
// Config
ok(H.BUFF_COUNT === 9 && H.BUFF_ANTIDOTE === 8 && H.BUFF_NAMES[8] === 'ANTIDOTE', 'antidote kind/name');
ok(H.BUFF_INTERVALS[8] === 30 && H.BUFF_DURATIONS[8] === 15, 'antidote 30s spawn gap, 15s duration');
ok(H.BUFF_COLORS[8] === '#39e6d0' && H.BUFF_BADGE_LETTERS[8] === 'A', 'antidote teal/letter');
// Scheduling
{
  const g = fresh(1);
  g.rng = { next(){return 0;}, randrange(n){ return n === H.BUFF_COUNT ? H.BUFF_ANTIDOTE : 0; }, choice(a){return a[0];} };
  g._scheduleNextBuff(0);
  ok(g.buffNextKind[0] === H.BUFF_ANTIDOTE && g.buffTimers[0] === 30, 'antidote scheduled after 30s');
}
// Activation + 15s duration (tick just buff timers)
{
  const g = fresh(2); g.buffHeld[0] = H.BUFF_ANTIDOTE; ok(g.activateBuff(0), 'activate antidote');
  ok(g.buffActive[0][0] === H.BUFF_ANTIDOTE && Math.abs(g.buffActive[0][1] - 15) < 1e-9, 'antidote 15s');
  for (let i = 0; i < 140; i++) g._updateBuffs(0.1);
  ok(g.buffActive[0] && g.buffActive[0][1] > 0 && g.buffActive[0][1] < 1.2, 'antidote still active at 14s');
  for (let i = 0; i < 15; i++) g._updateBuffs(0.1);
  ok(g.buffActive[0] === null, 'antidote expires after 15s');
}
// Tini
ok(Math.abs(H.paddleRadiusFor([[H.BUFF_ANTIDOTE, 12], [H.BUFF_TINI, 8]], 0) - H.PADDLE_R) < 1e-9, 'antidote blocks Tini');
ok(Math.abs(H.paddleRadiusFor([[0, 0], [H.BUFF_TINI, 8]], 0) - H.PADDLE_R * H.TINI_MULT) < 1e-9, 'Tini applies once antidote is gone');
// Slow
function move(active) {
  const g = fresh(4); g.buffActive = active; g.blue.x = 900; g.red.x = 380;
  for (let i = 0; i < 60; i++) { g.update(1/60, ZERO_INPUT, makeInput(true, false, false)); g.puck.x = H.CENTER_X; g.puck.y = H.CENTER_Y; g.puck.vx = 0; g.puck.vy = 0; }
  return 900 - g.blue.x;
}
const normal = move([null, null]), slowed = move([[H.BUFF_SLOW, 8], null]), blocked = move([[H.BUFF_SLOW, 8], [H.BUFF_ANTIDOTE, 12]]);
ok(Math.abs(slowed / normal - 0.5) < 0.08, 'Slow active without antidote');
ok(Math.abs(blocked / normal - 1.0) < 0.08, 'antidote blocks Slow ' + blocked + '/' + normal);
// Disarm blocked
{
  const g = fresh(5); g.buffActive = [[H.BUFF_ANTIDOTE, 12], [H.BUFF_DISARM, 8]]; g.blue.x = 600; g.red.x = 380;
  g.fieldBuffs = [new FieldBuff(1, H.BUFF_FAST, 600, H.BLUE_LANE_Y - 38, 5, 1)];
  for (let i = 0; i < 3; i++) { g.blue.x = 600; g.puck.x = H.CENTER_X; g.puck.y = H.CENTER_Y; g.puck.vx = 0; g.puck.vy = 0; g.update(1/60, ZERO_INPUT, ZERO_INPUT); }
  ok(g.buffHeld[1] === H.BUFF_FAST, 'antidote lets player collect despite rival Disarm');
  const g2 = fresh(6); g2.buffActive = [[H.BUFF_ANTIDOTE, 12], null]; g2.red.x = 380; g2.blue.x = 600;
  g2.fieldBuffs = [new FieldBuff(1, H.BUFF_BIG, 600, H.BLUE_LANE_Y - 38, 5, 1)];
  g2.puckLastToucher = 1; g2.puck.x = 600; g2.puck.y = H.BLUE_LANE_Y - 38; g2.puck.vx = 0; g2.puck.vy = 0;
  g2.update(1/60, ZERO_INPUT, ZERO_INPUT);
  ok(g2.buffHeld[1] === H.BUFF_BIG, 'antidote lets puck-collected buff through Disarm');
}
// Long
ok(H.goalHalfWidth([[H.BUFF_LONG, 8], [H.BUFF_ANTIDOTE, 12]], 1) === H.BASE_GOAL_HALF, 'antidote blocks rival Long');
ok(H.goalHalfWidth([[H.BUFF_LONG, 8], [null, 0]], 1) === H.BASE_GOAL_HALF * H.LONG_GOAL_MULT, 'Long applies once antidote is gone');
ok(H.goalHalfWidth([[H.BUFF_LONG, 8], [H.BUFF_ANTIDOTE, 12]], 0) === H.BASE_GOAL_HALF, 'other goal unchanged');
// Bomb NOT blocked
{
  const g = fresh(7); g.buffActive = [[H.BUFF_ANTIDOTE, 12], null]; g.red.x = 640;
  g.fieldDebuffs = [{ owner: 0, x: 640, y: ry, ttl: 5, age: 1 }];
  g.update(1/60, ZERO_INPUT, ZERO_INPUT);
  ok(g.phase === 'explode' && g.explodeTeam === 0, 'antidote does NOT block the black bomb');
  ok(g.score[0] === 0 && g.score[1] === 0, 'no score yet during explosion');
  for (let i = 0; i < 200; i++) { g.update(1/60, ZERO_INPUT, ZERO_INPUT); if (g.phase === 'goal') break; }
  ok(g.phase === 'goal' && g.score[0] === 0 && g.score[1] === 1 && g.blackUfo[0], 'bomb still costs the round ' + JSON.stringify([g.phase, g.score, g.blackUfo]));
}
ok(H.isDebuffBlocked([[H.BUFF_ANTIDOTE, 12], null], 0) && !H.isDebuffBlocked([[H.BUFF_ANTIDOTE, 12], null], 1), 'fog block helper per team');
console.log('JS ANTIDOTE ENGINE TESTS PASSED');
