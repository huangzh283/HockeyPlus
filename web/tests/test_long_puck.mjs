import * as H from '../js/config.js';
import { GameState, makeInput, ZERO_INPUT, FieldBuff } from '../js/engine.js';
const D=1/60;
let passed=0; const ok=(c,m)=>{ if(!c) throw new Error('FAIL: '+m); passed++; };
const clearP=(g)=>{ g.puck.x=H.CENTER_X; g.puck.y=H.CENTER_Y; g.puck.vx=0; g.puck.vy=0; };
const fresh=(seed=1)=>{ const g=new GameState(7,seed); for(let i=0;i<300&&g.phase!=='play';i++) g.update(D,ZERO_INPUT,ZERO_INPUT); ok(g.phase==='play','fresh'); g.fieldBuffs=[]; g.buffActive=[null,null]; g.buffTimers=[100,100]; clearP(g); return g; };
// goal widths
{
  const g=fresh();
  ok(Math.abs(H.goalHalfWidth(g.buffActive,0)-88)<1e-9 && Math.abs(H.goalHalfWidth(g.buffActive,1)-88)<1e-9,'base halves');
  g.buffActive=[[H.BUFF_LONG,5],null]; ok(Math.abs(H.goalHalfWidth(g.buffActive,1)-132)<1e-9 && Math.abs(H.goalHalfWidth(g.buffActive,0)-88)<1e-9,'red Long widens bottom');
  g.buffActive=[null,[H.BUFF_LONG,5]]; ok(Math.abs(H.goalHalfWidth(g.buffActive,0)-132)<1e-9 && Math.abs(H.goalHalfWidth(g.buffActive,1)-88)<1e-9,'blue Long widens top');
  const st={buffs_active:g.buffActive}; ok(Math.abs(H.stateGoalHalf(st,0)-132)<1e-9,'stateGoalHalf');
}
// top/bottom scoring through widened corners
for (const [active,expect] of [[ [null,null], false ], [ [null,[H.BUFF_LONG,5]], true ]]) {
  const g=fresh(); g.buffActive=active.map(a=>a?[...a]:null); g.score=[0,0];
  g.puck.x=H.CENTER_X+110; g.puck.y=H.ARENA_TOP+18; g.puck.vx=0; g.puck.vy=-700;
  for(let i=0;i<6;i++) g.update(D,ZERO_INPUT,ZERO_INPUT);
  if(expect) ok(g.phase==='goal'&&g.score[0]===0&&g.score[1]===1,'widened top scores '+JSON.stringify([g.phase,g.score])); else ok(g.phase==='play'&&g.score[0]===0&&g.score[1]===0&&g.puck.vy>0,'base top corner bounces');
}
for (const [active,expect] of [[ [null,null], false ], [ [[H.BUFF_LONG,5],null], true ]]) {
  const g=fresh(); g.buffActive=active.map(a=>a?[...a]:null); g.score=[0,0];
  g.puck.x=H.CENTER_X-110; g.puck.y=H.ARENA_BOTTOM-18; g.puck.vx=0; g.puck.vy=700;
  for(let i=0;i<6;i++) g.update(D,ZERO_INPUT,ZERO_INPUT);
  if(expect) ok(g.phase==='goal'&&g.score[0]===1&&g.score[1]===0,'widened bottom scores'); else ok(g.phase==='play'&&g.score[0]===0&&g.score[1]===0&&g.puck.vy<0,'base bottom corner bounces');
}
// expiry
{
  const g=fresh(); g.buffActive[1]=[H.BUFF_LONG,0.01]; g.update(D,ZERO_INPUT,ZERO_INPUT);
  ok(g.buffActive[1]===null && Math.abs(H.goalHalfWidth(g.buffActive,0)-88)<1e-9,'Long expires');
}
// Red touches first, Blue later -> claim switches to Blue; Blue gets the next puck buff
{
  const g=fresh(2); g.red.x=600; g.blue.x=600; g.puck.x=600; g.puck.y=H.RED_LANE_Y+60; g.puck.vx=0; g.puck.vy=-300;
  for(let i=0;i<10 && g.puckLastToucher!==0;i++) g.update(D,ZERO_INPUT,ZERO_INPUT);
  ok(g.puckLastToucher===0,'red first touch');
  g.puck.x=600; g.puck.y=H.BLUE_LANE_Y-60; g.puck.vx=0; g.puck.vy=300;
  for(let i=0;i<10;i++) g.update(D,ZERO_INPUT,ZERO_INPUT);
  ok(g.puckLastToucher===1,'latest touch switches claim to blue');
  g.fieldBuffs=[new FieldBuff(1,H.BUFF_FAST,600,400,7,1)]; g.puck.x=600; g.puck.y=385; g.puck.vx=0; g.puck.vy=200;
  for(let i=0;i<4 && g.ev[4]===0;i++) g.update(D,ZERO_INPUT,ZERO_INPUT);
  ok(g.ev[4]===1 && g.fieldBuffs.length===0,'puck collected square');
  ok(g.buffHeld[1]===H.BUFF_FAST&&g.buffActive[1]===null&&g.buffActive[0]===null,'blue got blue square via last touch '+JSON.stringify(g.buffHeld));
  ok(g.buffTimers[1]>=10,'square owner respawn timer');
  ok(g.activateBuff(1) && g.buffActive[1][0]===H.BUFF_FAST && g.buffHeld[1]===-1,'blue activates stored square');
  g.fieldBuffs=[new FieldBuff(0,H.BUFF_TINI,g.puck.x,g.puck.y,7,1)]; g.update(D,ZERO_INPUT,ZERO_INPUT);
  ok(g.buffHeld[1]===H.BUFF_TINI&&g.buffActive[1][0]===H.BUFF_FAST&&g.buffActive[0]===null,'last toucher persists until someone else touches');
}
// Blue first, Red later -> claim switches to Red; Red gets Red's square
{
  const g=fresh(3); g.red.x=600; g.blue.x=600; g.puck.x=600; g.puck.y=H.BLUE_LANE_Y-60; g.puck.vx=0; g.puck.vy=300;
  for(let i=0;i<10&&g.puckLastToucher!==1;i++) g.update(D,ZERO_INPUT,ZERO_INPUT);
  ok(g.puckLastToucher===1,'blue first');
  g.puck.x=600; g.puck.y=H.RED_LANE_Y+60; g.puck.vx=0; g.puck.vy=-300;
  for(let i=0;i<10;i++) g.update(D,ZERO_INPUT,ZERO_INPUT);
  ok(g.puckLastToucher===0,'latest touch switches claim to red');
  g.fieldBuffs=[new FieldBuff(0,H.BUFF_BIG,600,400,7,1)]; g.puck.x=600; g.puck.y=385; g.puck.vx=0; g.puck.vy=200;
  for(let i=0;i<4&&g.ev[4]===0;i++) g.update(D,ZERO_INPUT,ZERO_INPUT);
  ok(g.buffHeld[0]===H.BUFF_BIG&&g.buffActive[0]===null&&g.buffActive[1]===null,'red got red square via last touch');
}
// untouched fallback to owner
for (const owner of [0,1]) {
  const g=fresh(4); g.puckLastToucher=-1; g.fieldBuffs=[new FieldBuff(owner,H.BUFF_LONG,600,400,7,1)];
  g.puck.x=600; g.puck.y=385; g.puck.vx=0; g.puck.vy=200;
  for(let i=0;i<4&&g.ev[4]===0;i++) g.update(D,ZERO_INPUT,ZERO_INPUT);
  ok(g.buffHeld[owner]===H.BUFF_LONG&&g.buffActive[owner]===null&&g.buffActive[1-owner]===null,'untouched fallback owner '+owner);
  ok(g.puckLastToucher===-1,'fallback leaves firstToucher -1');
}
// pulse sets the latest toucher, overwriting the other player's claim
{
  let g=fresh(5); g.red.x=600; g.blue.x=600; g.puck.x=600; g.puck.y=H.RED_LANE_Y+80; g.puck.vx=0; g.puck.vy=0;
  for(let i=0;i<36;i++) g.update(D,makeInput(false,false,true),ZERO_INPUT);
  g.update(D,ZERO_INPUT,ZERO_INPUT); ok(g.puckLastToucher===0,'red pulse touch');
  g=fresh(5); g.red.x=600; g.blue.x=600; g.puckLastToucher=1; g.puck.x=600; g.puck.y=H.RED_LANE_Y+80; g.puck.vx=0; g.puck.vy=0;
  for(let i=0;i<36;i++) g.update(D,makeInput(false,false,true),ZERO_INPUT);
  g.update(D,ZERO_INPUT,ZERO_INPUT); ok(g.puckLastToucher===0,'red pulse overwrites blue claim');
}
// goal keeps active Long during goal pause and uses widened pocket clamp; next play resets
{
  const g=fresh(6); g.red.x=600; g.blue.x=600; g.buffActive=[[H.BUFF_LONG,5],[H.BUFF_FAST,5]]; g.fieldBuffs=[new FieldBuff(0,H.BUFF_TINI,450,H.ARENA_TOP+30,5,1)];
  g.score=[0,0]; g.puckLastToucher=0; g.puck.x=H.CENTER_X+110; g.puck.y=H.ARENA_BOTTOM-18; g.puck.vx=0; g.puck.vy=700;
  for(let i=0;i<8;i++) g.update(D,ZERO_INPUT,ZERO_INPUT);
  ok(g.phase==='goal' && g.score[0]===1 && g.score[1]===0,'widened bottom goal scored '+JSON.stringify([g.phase,g.score,g.puck.x,g.puck.y]));
  ok(g.buffActive[0]&&g.buffActive[0][0]===H.BUFF_LONG&&g.buffActive[1]&&g.buffActive[1][0]===H.BUFF_FAST,'active kept during goal '+JSON.stringify(g.buffActive));
  ok(g.fieldBuffs.length===0 && g.puckLastToucher===-1,'field cleared + first reset at goal');
  const snap=g.snapshot(); ok(snap.puck_last_toucher===-1 && snap.buffs_active[0][0]===H.BUFF_LONG,'snapshot goal');
  const ttl=g.buffActive[0][1]; for(let i=0;i<20;i++) g.update(D,ZERO_INPUT,ZERO_INPUT); ok(g.buffActive[0][1]===ttl,'buff timers frozen during goal');
  ok(g.puck.x>=H.CENTER_X-132+8-0.01 && g.puck.x<=H.CENTER_X+132-8+0.01,'goal puck clamp uses widened pocket '+g.puck.x);
  while(g.phase!=='play') g.update(D,ZERO_INPUT,ZERO_INPUT);
  ok(g.buffActive[0]===null&&g.buffActive[1]===null,'face-off clears active');
  ok(Math.abs(H.goalHalfWidth(g.buffActive,1)-88)<1e-9,'goal width back to base');
}
// puck-collected Long (stored, then activated) widens goal in time to score
{
  const g=fresh(7); g.score=[0,0]; g.puckLastToucher=1;
  g.fieldBuffs=[new FieldBuff(0,H.BUFF_LONG,H.CENTER_X+110,H.ARENA_TOP+44,5,1)];
  g.puck.x=H.CENTER_X+110; g.puck.y=H.ARENA_TOP+44; g.puck.vx=0; g.puck.vy=-1500;
  for(let i=0;i<2 && g.buffHeld[1]!==H.BUFF_LONG;i++) g.update(D,ZERO_INPUT,ZERO_INPUT);
  ok(g.buffHeld[1]===H.BUFF_LONG && g.phase==='play','puck collects Long into STORED '+JSON.stringify([g.phase,g.buffHeld]));
  ok(g.activateBuff(1) && Math.abs(H.goalHalfWidth(g.buffActive,0)-132)<1e-9,'activate stored Long widens top goal');
  g.score=[0,0]; g.puckLastToucher=1; g.puck.x=H.CENTER_X+110; g.puck.y=H.ARENA_TOP+20; g.puck.vx=0; g.puck.vy=-1500;
  for(let i=0;i<6&&g.phase!=='goal';i++) g.update(D,ZERO_INPUT,ZERO_INPUT);
  ok(g.phase==='goal'&&g.score[0]===0&&g.score[1]===1,'activated Long score '+JSON.stringify([g.phase,g.score,g.buffActive]));
  ok(g.buffActive[1]&&g.buffActive[1][0]===H.BUFF_LONG,'blue owns Long');
}
// all kinds, no repeat; paddle pickup works
{
  const kinds=new Set();
  for(let seed=0;seed<40;seed++){ const g=fresh(seed); g.red.x=640; let last=null; for(let i=0;i<10;i++){ g._spawnBuff(0); const b=g.fieldBuffs[g.fieldBuffs.length-1]; if(last!==null) ok(b.kind!==last,'no repeat'); last=b.kind; kinds.add(b.kind); g.fieldBuffs=[]; } }
  ok(kinds.size===H.BUFF_COUNT,'all '+H.BUFF_COUNT+' kinds, got '+kinds.size);
  const g=fresh(8); g.red.x=600; g.fieldBuffs=[new FieldBuff(0,H.BUFF_LONG,610,H.RED_LANE_Y-38,7,1)];
  for(let i=0;i<3;i++) g.update(D,ZERO_INPUT,ZERO_INPUT);
  ok(g.buffHeld[0]===H.BUFF_LONG && g.buffActive[0]===null && g.fieldBuffs.length===0,'paddle LONG pickup stores');
  ok(g.activateBuff(0) && Math.abs(H.goalHalfWidth(g.buffActive,1)-132)<1e-9,'paddle LONG widens bottom');
}
console.log('JS LONG/PUCK BUFF TESTS PASSED ('+passed+' assertions)');
