import * as H from '../js/config.js';
import { GameState, makeInput, ZERO_INPUT, FieldBuff } from '../js/engine.js';
const D = 1 / 60;
let passed = 0;
const ok = (c, m) => { if (!c) throw new Error('FAIL: ' + m); passed++; };
const clearP = (g) => { g.puck.x = H.CENTER_X; g.puck.y = H.CENTER_Y; g.puck.vx = 0; g.puck.vy = 0; };
const fresh = (seed = 1) => {
  const g = new GameState(7, seed);
  for (let i = 0; i < 300 && g.phase !== 'play'; i++) g.update(D, ZERO_INPUT, ZERO_INPUT);
  ok(g.phase === 'play', 'fresh');
  g.fieldBuffs = []; g.buffActive = [null, null]; g.buffTimers = [100, 100]; clearP(g);
  return g;
};

// Buff lifetime: solid 3 s, blinking for final 2 s, vanish at 5 s total.
ok(H.BUFF_LIFETIME === 5.0, 'BUFF_LIFETIME 5s');
ok(H.BUFF_BLINK_TIME === 2.0, 'BUFF_BLINK_TIME 2s');
{
  const g = fresh(11);
  g._spawnBuff(0);
  ok(g.fieldBuffs.length === 1 && g.fieldBuffs[0].ttl === H.BUFF_LIFETIME, 'spawn ttl=5');
  // 3 seconds pass: square still present, ttl is now 2.0 (blink window starts)
  for (let i = 0; i < 180; i++) { clearP(g); g.red.x = 900; g.blue.x = 380; g.update(D, ZERO_INPUT, ZERO_INPUT); }
  ok(g.fieldBuffs.length === 1, 'still present after 3s');
  ok(Math.abs(g.fieldBuffs[0].ttl - H.BUFF_BLINK_TIME) < 1e-6, 'blink window starts at 2s remaining, got ' + g.fieldBuffs[0].ttl);
  // 2 more seconds: square disappears and respawn timer starts
  for (let i = 0; i < 121; i++) { clearP(g); g.red.x = 900; g.blue.x = 380; g.update(D, ZERO_INPUT, ZERO_INPUT); }
  ok(g.fieldBuffs.length === 0, 'vanished after 5s total');
  ok(g.buffNextKind[0] >= 0 && Math.abs(g.buffTimers[0] - H.BUFF_INTERVALS[g.buffNextKind[0]]) < 0.05, 'next spawn delay (interval) started after expiry');
}

// Last-toucher claim: Blue hits -> Blue; Red hits -> Red.
{
  const g = fresh(2); g.red.x = 600; g.blue.x = 600;
  g.puck.x = 600; g.puck.y = H.BLUE_LANE_Y - 60; g.puck.vx = 0; g.puck.vy = 300;
  for (let i = 0; i < 10 && g.puckLastToucher !== 1; i++) g.update(D, ZERO_INPUT, ZERO_INPUT);
  ok(g.puckLastToucher === 1, 'blue hit sets blue claim');
  let snap = g.snapshot();
  ok(snap.puck_last_toucher === 1 && !('puck_first_toucher' in snap), 'snapshot carries last toucher');
  // Blue hits a Red-owned square -> Blue gets it
  g.fieldBuffs = [new FieldBuff(0, H.BUFF_FAST, g.puck.x, g.puck.y, 5, 1)];
  g.update(D, ZERO_INPUT, ZERO_INPUT);
  ok(g.buffHeld[1] === H.BUFF_FAST && g.buffActive[1] === null && g.buffActive[0] === null, 'blue stores red-owned square');
  ok(g.activateBuff(1) && g.buffActive[1][0] === H.BUFF_FAST && g.buffHeld[1] === -1, 'blue activates stored square');

  // Red now hits the puck -> claim flips to Red
  g.puck.x = 600; g.puck.y = H.RED_LANE_Y + 60; g.puck.vx = 0; g.puck.vy = -300;
  for (let i = 0; i < 10 && g.puckLastToucher !== 0; i++) g.update(D, ZERO_INPUT, ZERO_INPUT);
  ok(g.puckLastToucher === 0, 'red hit flips claim to red');
  // Red hits a Blue-owned square -> Red gets it
  g.fieldBuffs = [new FieldBuff(1, H.BUFF_TINI, g.puck.x, g.puck.y, 5, 1)];
  g.update(D, ZERO_INPUT, ZERO_INPUT);
  ok(g.buffHeld[0] === H.BUFF_TINI && g.buffActive[0] === null && g.buffActive[1][0] === H.BUFF_FAST, 'red stores blue-owned square');
  ok(g.activateBuff(0) && g.buffActive[0][0] === H.BUFF_TINI && g.buffActive[1][0] === H.BUFF_FAST, 'red activates stored square');
  snap = g.snapshot();
  ok(snap.puck_last_toucher === 0, 'snapshot claim red');

  // Pulse flips the claim as well
  g.red.x = 600; g.blue.x = 600;
  g.puck.x = 600; g.puck.y = H.RED_LANE_Y + 80; g.puck.vx = 0; g.puck.vy = 0; g.puckLastToucher = 1;
  for (let i = 0; i < 36; i++) g.update(D, makeInput(false, false, true), ZERO_INPUT);
  g.update(D, ZERO_INPUT, ZERO_INPUT);
  ok(g.puckLastToucher === 0, 'red pulse flips claim');
}
console.log('JS UPDATES TESTS PASSED (' + passed + ' assertions)');
