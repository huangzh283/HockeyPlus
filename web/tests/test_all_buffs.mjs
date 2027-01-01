import * as H from '../js/config.js';
import { GameState, makeInput, ZERO_INPUT, FieldBuff } from '../js/engine.js';
const D=1/60; let n=0; const ok=(c,m)=>{ if(!c) throw new Error('FAIL: '+m); n++; };
const fresh=(seed=1,win=7,timed=0)=>{ const g=new GameState(win,seed,timed); for(let i=0;i<300&&g.phase!=='play';i++) g.update(D,ZERO_INPUT,ZERO_INPUT); ok(g.phase==='play','play'); quiet(g); resetPuck(g); return g; };
function resetPuck(g){ g.puck.x=H.CENTER_X; g.puck.y=H.CENTER_Y; g.puck.vx=0; g.puck.vy=0; }
function quiet(g){ g.fieldBuffs=[]; g.buffActive=[null,null]; g.buffHeld=[-1,-1]; g.buffNextKind=[0,0]; g.buffTimers=[1e9,1e9]; g.red.x=380; g.blue.x=900; resetPuck(g); }
// table/config
ok(H.BUFF_COUNT===9 && H.BUFF_NAMES.join()==='FAST,TINI,BIG,FIELD,DISARM,LONG,SLOW,STICK,ANTIDOTE','names');
ok(H.BUFF_INTERVALS.join()==='10,20,15,30,45,35,30,60,30','intervals '+H.BUFF_INTERVALS);
ok(H.BUFF_DURATIONS.join()==='20,10,20,10,10,10,10,10,15','durations '+H.BUFF_DURATIONS);
ok(H.BUFF_FAST===0&&H.BUFF_TINI===1&&H.BUFF_BIG===2&&H.BUFF_FIELD===3&&H.BUFF_DISARM===4&&H.BUFF_LONG===5&&H.BUFF_SLOW===6&&H.BUFF_STICK===7&&H.BUFF_ANTIDOTE===8,'kinds');
ok(H.BUFF_COLORS[H.BUFF_DISARM]==='#ff4d5e'&&H.BUFF_COLORS[H.BUFF_FIELD]==='#3aa8ff'&&H.BUFF_COLORS[H.BUFF_SLOW]==='#ff6ec7'&&H.BUFF_COLORS[H.BUFF_STICK]==='#b5763f'&&H.BUFF_COLORS[H.BUFF_ANTIDOTE]==='#39e6d0','buff colours');
// spawn delay per kind: fresh setup schedules kind, timer equals that interval, spawn happens after it
{
  let seen=new Set();
  for(let seed=1; seed<=20; seed++){
    const g=new GameState(7,seed);
    ok(g.buffNextKind[0]>=0 && g.buffTimers[0]===H.BUFF_INTERVALS[g.buffNextKind[0]],'scheduled at setup');
    const kind=g.buffNextKind[0], delay=H.BUFF_INTERVALS[kind];
    for(let i=0;i<300&&g.phase!=='play';i++) g.update(D,ZERO_INPUT,ZERO_INPUT);
    ok(g.phase==='play','play spawn test');
    g.red.x=380; g.blue.x=900; g.buffTimers[0]=Math.min(g.buffTimers[0],0.05);
    for(let i=0;i<6;i++){ g.puck.x=H.CENTER_X; g.puck.y=H.CENTER_Y; g.puck.vx=0; g.puck.vy=0; g.update(D,ZERO_INPUT,ZERO_INPUT); }
    ok(g.fieldBuffs.some(b=>b.owner===0&&b.kind===kind),'spawned scheduled kind '+kind);
    seen.add(kind);
  }
  ok(seen.size>=4,'variety in scheduled kinds '+seen.size);
}
// direct spawn uses scheduled kind + interval; then next one scheduled after expiry/collection
{
  const g=fresh(3); g.buffNextKind[0]=H.BUFF_LONG; g.buffTimers[0]=35;
  ok(g.buffTimers[0]===H.BUFF_INTERVALS[H.BUFF_LONG],'Long delay 35');
  g.red.x=380; g.blue.x=900; g._spawnBuff(0);
  ok(g.fieldBuffs.length===1 && g.fieldBuffs[0].kind===H.BUFF_LONG,'spawned Long');
  ok(g.buffNextKind[0]===-1,'pending kind consumed');
  const b=g.fieldBuffs[0]; b.ttl=0.01; g.update(D,ZERO_INPUT,ZERO_INPUT); resetPuck(g);
  ok(g.buffNextKind[0]>=0 && Math.abs(g.buffTimers[0]-H.BUFF_INTERVALS[g.buffNextKind[0]])<0.02,'new schedule after expiry '+g.buffTimers[0]);
  ok(g.buffNextKind[0]!==H.BUFF_LONG,'no same kind twice in a row');
}
// durations per kind when activated
for(const kind of [0,1,2,3,4,5,6,7,8]){
  const g=fresh(5+kind); g.buffHeld[0]=kind; ok(g.activateBuff(0),'activate '+kind);
  ok(g.buffActive[0][0]===kind && Math.abs(g.buffActive[0][1]-H.BUFF_DURATIONS[kind])<1e-9,'duration kind '+kind+' '+g.buffActive[0][1]);
  g.red.x=500; g.update(D,ZERO_INPUT,ZERO_INPUT); resetPuck(g); ok(g.buffActive[0][1]>H.BUFF_DURATIONS[kind]-0.05,'ticks kind '+kind);
}
// Disarm: opponent cannot obtain buffs by UFO or puck, holder still can
{
  const g=fresh(11); g.buffHeld[0]=H.BUFF_DISARM; g.activateBuff(0);
  g.blue.x=600; g.red.x=380; g.blue.x=600;
  g.fieldBuffs=[new FieldBuff(1,H.BUFF_FAST,600,H.BLUE_LANE_Y-38,5,1)];
  for(let i=0;i<3;i++){ g.update(D,ZERO_INPUT,ZERO_INPUT); resetPuck(g); }
  ok(g.buffHeld[1]===-1 && g.fieldBuffs.length===1,'disarmed blue cannot pick up with UFO');
  // puck: last toucher blue -> disarmed, cannot get square
  g.puckLastToucher=1; g.puck.x=g.fieldBuffs[0].x; g.puck.y=g.fieldBuffs[0].y; g.puck.vx=0; g.puck.vy=0;
  g.update(D,ZERO_INPUT,ZERO_INPUT); resetPuck(g);
  ok(g.buffHeld[1]===-1 && g.fieldBuffs.length===1,'disarmed blue cannot get puck buff');
  // after disarm expires, blue can collect
  g.buffActive[0]=null; g.buffHeld[0]=-1; g.blue.x=600; g.red.x=380;
  g.fieldBuffs=[new FieldBuff(1,H.BUFF_BIG,600,H.BLUE_LANE_Y-38,5,1)];
  for(let i=0;i<3;i++){ g.update(D,ZERO_INPUT,ZERO_INPUT); resetPuck(g); g.blue.x=600; }
  ok(g.buffHeld[1]===H.BUFF_BIG,'blue collects after disarm ends');
}
// Slow: opponent 2x slower
{
  const measure=(slow)=>{ const g=fresh(21); if(slow){ g.buffHeld[0]=H.BUFF_SLOW; g.activateBuff(0); } g.blue.x=900; g.red.x=380;
    for(let i=0;i<60;i++){ g.update(D,ZERO_INPUT,makeInput(true,false,false)); resetPuck(g); }
    return 900-g.blue.x; };
  const normal=measure(false), slowed=measure(true);
  ok(Math.abs(slowed/normal-0.5)<0.08,'Slow halves rival speed '+slowed+'/'+normal);
  // Fast + rival Slow multiply
  const g=fresh(22); g.buffHeld[0]=H.BUFF_SLOW; g.activateBuff(0); g.buffHeld[1]=H.BUFF_FAST; g.activateBuff(1); g.blue.x=900; g.red.x=380;
  for(let i=0;i<60;i++){ g.update(D,ZERO_INPUT,makeInput(true,false,false)); resetPuck(g); }
  const both=900-g.blue.x;
  ok(Math.abs(both/normal-(H.FAST_MULT*H.SLOW_MULT))<0.12,'Fast×Slow '+both/normal);
}
// Field: bounces puck before own goal; blue field protects bottom goal, red field protects top
{
  // no field: shot into top goal center scores for Blue
  let g=fresh(31); g.score=[0,0]; g.puck.x=H.CENTER_X; g.puck.y=H.ARENA_TOP+70; g.puck.vx=0; g.puck.vy=-900;
  for(let i=0;i<10;i++){ g.update(D,ZERO_INPUT,ZERO_INPUT); if(g.phase==='goal') break; }
  ok(g.phase==='goal' && g.score[1]===1,'baseline top goal');
  // red Field: same shot blocked and bounces down
  g=fresh(31); g.score=[0,0]; g.buffHeld[0]=H.BUFF_FIELD; g.activateBuff(0); g.red.x=380; g.blue.x=900;
  g.puck.x=H.CENTER_X; g.puck.y=H.ARENA_TOP+70; g.puck.vx=0; g.puck.vy=-900;
  let minY=999; for(let i=0;i<20;i++){ g.update(D,ZERO_INPUT,ZERO_INPUT); minY=Math.min(minY,g.puck.y); if(g.phase!=='play') break; }
  ok(g.phase!=='goal' && g.score[0]===0 && g.score[1]===0,'red Field blocks top goal '+JSON.stringify([g.phase,g.score,g.puck.y,g.puck.vy]));
  ok(minY>=H.ARENA_TOP+H.FIELD_OFFSET+H.PUCK_R-0.5,'barrier held at offset '+minY);
  ok(g.puck.vy>0,'puck bounced back');
  // blue Field protects bottom goal
  g=fresh(32); g.score=[0,0]; g.buffHeld[1]=H.BUFF_FIELD; g.activateBuff(1); g.red.x=380; g.blue.x=900;
  g.puck.x=H.CENTER_X; g.puck.y=H.ARENA_BOTTOM-70; g.puck.vx=0; g.puck.vy=900;
  let maxY=0; for(let i=0;i<20;i++){ g.update(D,ZERO_INPUT,ZERO_INPUT); maxY=Math.max(maxY,g.puck.y); if(g.phase!=='play') break; }
  ok(g.phase!=='goal' && g.puck.vy<0 && maxY<=H.ARENA_BOTTOM-H.FIELD_OFFSET-H.PUCK_R+0.5,'blue Field blocks bottom goal');
  // Field spans widened goal when opponent holds Long
  g=fresh(33); g.buffHeld[1]=H.BUFF_FIELD; g.activateBuff(1); g.buffHeld[0]=H.BUFF_LONG; g.activateBuff(0); g.red.x=380; g.blue.x=900;
  g.puck.x=H.CENTER_X+128; g.puck.y=H.ARENA_BOTTOM-70; g.puck.vx=0; g.puck.vy=900;
  for(let i=0;i<12;i++){ g.update(D,ZERO_INPUT,ZERO_INPUT); resetPuckY(g); }
  function resetPuckY(g){ /* keep puck state until event; nothing */ }
  ok(g.puck.vy<0,'widened Field covers Long-widened corner');
  // and field expires
  g.buffActive[1][1]=0.001; g.update(D,ZERO_INPUT,ZERO_INPUT); ok(g.buffActive[1]===null,'Field expired');
}
// colours/names sanity and snapshot shape
{
  const g=fresh(41); const s=g.snapshot();
  ok(Array.isArray(s.buffs_held)&&s.buffs_held.length===2,'snapshot buffs_held');
}
console.log('JS ALL BUFFS TESTS PASSED ('+n+' assertions)');
