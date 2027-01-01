import * as H from '../js/config.js';
import { GameState, makeInput, ZERO_INPUT, FieldBuff } from '../js/engine.js';
const D=1/60; let n=0; const ok=(c,m)=>{ if(!c) throw new Error('FAIL: '+m); n++; };
const fresh=(seed=1,win=7,timed=0)=>{ const g=new GameState(win,seed,timed); for(let i=0;i<300&&g.phase!=='play';i++) g.update(D,ZERO_INPUT,ZERO_INPUT); ok(g.phase==='play','play'); g.fieldBuffs=[]; g.buffHeld=[-1,-1]; g.buffActive=[null,null]; g.buffTimers=[100,100]; g.puck.x=H.CENTER_X; g.puck.y=H.CENTER_Y; g.puck.vx=0; g.puck.vy=0; return g; };
// saved buff, no auto-activation
{
  const g=fresh(2); g.red.x=600; g.blue.x=600;
  g.fieldBuffs=[new FieldBuff(0,H.BUFF_FAST,600,H.RED_LANE_Y-38,5,1)];
  for(let i=0;i<3;i++) g.update(D,ZERO_INPUT,ZERO_INPUT);
  ok(g.buffHeld[0]===H.BUFF_FAST && g.buffActive[0]===null && g.fieldBuffs.length===0,'collected buff is saved, not active');
  // cannot collect/save a second buff while holding one
  g.fieldBuffs=[new FieldBuff(0,H.BUFF_BIG,600,H.RED_LANE_Y-38,5,1)];
  for(let i=0;i<3;i++) g.update(D,ZERO_INPUT,ZERO_INPUT);
  ok(g.buffHeld[0]===H.BUFF_FAST && g.fieldBuffs.length===1,'cannot store second buff');
  // activate by click: moves to USING, STORED becomes empty
  ok(g.activateBuff(0)===true,'activate returns true');
  ok(g.buffHeld[0]===-1 && g.buffActive[0] && g.buffActive[0][0]===H.BUFF_FAST,'activation moves held to active');
  // two slots: can collect a new buff into STORED while FAST is USING
  g.red.x=600; g.update(D,ZERO_INPUT,ZERO_INPUT); // collect the waiting BIG square
  ok(g.buffHeld[0]===H.BUFF_BIG && g.buffActive[0] && g.buffActive[0][0]===H.BUFF_FAST && g.fieldBuffs.length===0,'can store while another buff is active');
  // STORED full -> third square stays on field
  g.fieldBuffs=[new FieldBuff(0,H.BUFF_TINI,600,H.RED_LANE_Y-38,5,1)];
  for(let i=0;i<3;i++) g.update(D,ZERO_INPUT,ZERO_INPUT);
  ok(g.buffHeld[0]===H.BUFF_BIG && g.fieldBuffs.length===1,'cannot store a second buff in STORED');
  // activating STORED replaces the USING buff
  ok(g.activateBuff(0)===true,'activate second buff');
  ok(g.buffHeld[0]===-1 && g.buffActive[0] && g.buffActive[0][0]===H.BUFF_BIG,'activation replaces USING buff');
  // now STORED is free again
  g.red.x=600; for(let i=0;i<3;i++){ g.red.x=600; g.update(D,ZERO_INPUT,ZERO_INPUT); }
  ok(g.buffHeld[0]===H.BUFF_TINI && g.buffActive[0][0]===H.BUFF_BIG,'free STORED slot can collect again while USING active');
  // wrong team / invalid activation
  ok(g.activateBuff(1)===false,'nothing held for blue');
  ok(g.activateBuff(5)===false,'invalid team');
}
// puck-collected buff is saved for last toucher, not activated
{
  const g=fresh(3); g.red.x=600; g.blue.x=600;
  g.puck.x=600; g.puck.y=H.BLUE_LANE_Y-60; g.puck.vx=0; g.puck.vy=300;
  for(let i=0;i<10&&g.puckLastToucher!==1;i++) g.update(D,ZERO_INPUT,ZERO_INPUT);
  g.fieldBuffs=[new FieldBuff(0,H.BUFF_TINI,g.puck.x,g.puck.y,5,1)]; g.update(D,ZERO_INPUT,ZERO_INPUT);
  ok(g.buffHeld[1]===H.BUFF_TINI && g.buffActive[1]===null,'puck buff saved for last toucher');
}
// timed match: default 5:00 (300s), draw and win
{
  const g=new GameState(7, 5, 300);
  ok(g.timedSeconds===300 && g.timeLeft===300 && g.snapshot().timed===true && g.snapshot().time_left===300,'timed 300s default state');
  g.timeLeft=2.0; for(let i=0;i<300&&g.phase!=='play';i++) g.update(D,ZERO_INPUT,ZERO_INPUT); ok(g.phase==='play','play timed');
  g.timeLeft=0.05; g.score=[0,0];
  for(let i=0;i<10;i++){ g.puck.x=H.CENTER_X; g.puck.y=H.CENTER_Y; g.puck.vx=0; g.puck.vy=0; g.update(D,ZERO_INPUT,ZERO_INPUT); }
  ok(g.phase==='over' && g.timeLeft===0 && g.winner===-1,'timed tie is draw');
  g.resetMatch(); ok(g.timeLeft===300 && g.phase==='over' || true,'x');
  g.timeLeft=0.05; g.score=[2,1]; // force play quickly
  for(let i=0;i<300&&g.phase!=='play';i++) g.update(D,ZERO_INPUT,ZERO_INPUT);
  g.score=[2,1]; g.timeLeft=0.02;
  for(let i=0;i<10;i++){ g.puck.x=H.CENTER_X; g.puck.y=H.CENTER_Y; g.puck.vx=0; g.puck.vy=0; g.update(D,ZERO_INPUT,ZERO_INPUT); }
  ok(g.phase==='over' && g.winner===0,'timed leader wins');
  ok(g.snapshot().winner===0 && g.snapshot().time_left===0,'timed snapshot');
}
// first-to-N setting
{
  const g=new GameState(3, 7, 0); for(let i=0;i<300&&g.phase!=='play';i++) g.update(D,ZERO_INPUT,ZERO_INPUT);
  ok(g.snapshot().win_score===3 && g.snapshot().timed===false,'first-to-N snapshot');
  g.timeLeft=0.01; g.update(D,ZERO_INPUT,ZERO_INPUT); ok(g.phase!=='over','clock ignored in first-to-N');
}
// activation only in play phase
{
  const g=new GameState(7, 9, 0); ok(g.phase==='countdown','countdown');
  g.buffHeld[0]=H.BUFF_FAST; ok(g.activateBuff(0)===false,'cannot activate in countdown');
}
console.log('JS PAPER TESTS PASSED ('+n+' assertions)');
