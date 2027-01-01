import * as H from '../js/config.js';
import { GameState, ZERO_INPUT, FieldBuff } from '../js/engine.js';
const D=1/60; let n=0; const ok=(c,m)=>{ if(!c) throw new Error('FAIL: '+m); n++; };
const fresh=(seed=1,win=7,timed=0)=>{ const g=new GameState(win,seed,timed); for(let i=0;i<300&&g.phase!=='play';i++) g.update(D,ZERO_INPUT,ZERO_INPUT); ok(g.phase==='play','play'); g.fieldBuffs=[]; g.buffActive=[null,null]; g.buffHeld=[-1,-1]; g.buffNextKind=[0,0]; g.buffTimers=[1e9,1e9]; g.red.x=380; g.blue.x=900; g.puck.x=H.CENTER_X; g.puck.y=H.CENTER_Y; g.puck.vx=0; g.puck.vy=0; return g; };
const freeze=(g)=>{ g.puck.x=H.CENTER_X; g.puck.y=H.CENTER_Y; g.puck.vx=0; g.puck.vy=0; g.red.x=380; g.blue.x=900; };
// interval + lifetime + snapshot
{
  const g=new GameState(7,3);
  ok(H.DEBUFF_INTERVAL===40 && g.debuffTimers[0]===40 && g.debuffTimers[1]===40 && g.fieldDebuffs.length===0 && g.blackUfo[0]===false,'debuff initial state');
  ok(H.EXPLODE_CLOUD_TIME===2 && H.EXPLODE_BUFFER_TIME===1 && H.EXPLODE_TOTAL===3,'explosion constants 2s + 1s');
  for(let i=0;i<300&&g.phase!=='play';i++) g.update(D,ZERO_INPUT,ZERO_INPUT);
  g.fieldBuffs=[]; g.buffNextKind=[0,0]; g.buffTimers=[1e9,1e9];
  let t=0; while(t<39.5){ freeze(g); g.update(D,ZERO_INPUT,ZERO_INPUT); t+=D; }
  ok(g.fieldDebuffs.length===0,'no debuff before 40s');
  while(t<40.1){ freeze(g); g.update(D,ZERO_INPUT,ZERO_INPUT); t+=D; }
  ok(g.fieldDebuffs.length===2,'one black debuff per side at 40s');
  ok(g.fieldDebuffs.every(d=>d.ttl>4.8 && d.ttl<=5.0),'debuff ttl 5s');
  const snap=g.snapshot(); ok(snap.debuffs_field.length===2 && snap.black_ufo.join()==='false,false','snapshot debuff fields');
  while(t<45.4){ freeze(g); g.update(D,ZERO_INPUT,ZERO_INPUT); t+=D; }
  ok(g.fieldDebuffs.length===0,'black debuffs expire after 5s');
  while(t<79.8){ freeze(g); g.update(D,ZERO_INPUT,ZERO_INPUT); t+=D; }
  ok(g.fieldDebuffs.length===0,'no debuff before second 40s window');
  while(t<80.2){ freeze(g); g.update(D,ZERO_INPUT,ZERO_INPUT); t+=D; }
  ok(g.fieldDebuffs.length===2,'debuffs respawn every 40s');
}
// non-owner doesn't trigger; owner sequence: explode 2s cloud + 1s buffer, then result
{
  const g=fresh(5); g.score=[0,0];
  g.fieldDebuffs=[{owner:1,x:g.red.x,y:H.RED_LANE_Y,ttl:5,age:1}];
  g.update(D,ZERO_INPUT,ZERO_INPUT);
  ok(g.phase==='play' && g.score[0]===0 && g.score[1]===0 && g.blackUfo[0]===false,'non-owner debuff ignored');
  g.red.x=500; g.blue.x=900; g.fieldDebuffs=[{owner:0,x:500,y:H.RED_LANE_Y,ttl:5,age:1}];
  g.update(D,ZERO_INPUT,ZERO_INPUT);
  ok(g.phase==='explode' && g.explodeTeam===0,'red touch starts explode sequence');
  ok(g.score[0]===0 && g.score[1]===0 && g.lastScorer===-1 && g.ev[3]===0,'no score yet during sequence');
  ok(g.blackUfo[0]===true && g.blackUfo[1]===false,'red UFO turns black immediately');
  ok(g.ev[6]===1 && g.fieldDebuffs.length===0 && g.fieldBuffs.length===0,'explosion event + field cleared');
  ok(g.snapshot().phase==='explode' && g.snapshot().explode_team===0 && Math.abs(g.snapshot().timer-3)<0.02,'snapshot explode phase/timer');
  // 2 s cloud reveal: still explode, no score
  let guard=0; while(g.phase==='explode' && g.timer>1.0 && guard++<400){ g.update(D,ZERO_INPUT,ZERO_INPUT); freeze(g); }
  ok(g.phase==='explode' && g.score[0]===0 && g.score[1]===0,'cloud phase 2s keeps score unchanged');
  ok(g.timer>0.9 && g.timer<=1.02,'after 2s cloud, 1s buffer remains: '+g.timer);
  // 1 s buffer: still explode, no score
  while(g.phase==='explode' && guard++<500){ g.update(D,ZERO_INPUT,ZERO_INPUT); freeze(g); }
  ok(g.phase==='goal' && g.score[0]===0 && g.score[1]===1,'after 1s buffer blue gets the point');
  ok(g.lastScorer===1 && g.ev[3]===1 && g.explodeTeam===-1,'goal result applied after buffer');
  ok(g.blackUfo[0]===true,'black UFO persists through goal');
  // next round: normal colour, score persists
  guard=0; while(g.phase!=='play' && guard++<500){ g.update(D,ZERO_INPUT,ZERO_INPUT); freeze(g); }
  ok(g.phase==='play' && g.score[0]===0 && g.score[1]===1 && g.blackUfo[0]===false && g.blackUfo[1]===false,'colour normal by next round, score persists');
}
// blue explosion and match-winning point after buffer/goal pause
{
  const g=fresh(6); g.score=[6,0];
  g.blue.x=600; g.red.x=380; g.fieldDebuffs=[{owner:1,x:600,y:H.BLUE_LANE_Y,ttl:5,age:1}];
  g.update(D,ZERO_INPUT,ZERO_INPUT);
  ok(g.phase==='explode' && g.score[0]===6 && g.blackUfo[1]===true,'blue explosion starts sequence; no winning point yet');
  let guard=0; while(g.phase!=='over' && guard++<800){ g.update(D,ZERO_INPUT,ZERO_INPUT); freeze(g); }
  ok(g.phase==='over' && g.score[0]===7 && g.winner===0,'winning point applied after buffer and goal pause');
}
// timed match: clock frozen during explode sequence, then play resumes
{
  const g=fresh(7,7,120); g.score=[1,1]; g.blue.x=600; g.red.x=380;
  g.fieldDebuffs=[{owner:1,x:600,y:H.BLUE_LANE_Y,ttl:5,age:1}];
  g.update(D,ZERO_INPUT,ZERO_INPUT);
  ok(g.phase==='explode' && g.timeLeft>119.9,'timed clock frozen at start of explode');
  const t0=g.timeLeft;
  for(let i=0;i<150;i++){ g.update(D,ZERO_INPUT,ZERO_INPUT); freeze(g); } // 2.5 s
  ok(g.phase==='explode' && g.timeLeft===t0,'timed clock frozen for whole sequence');
  for(let i=0;i<60;i++){ g.update(D,ZERO_INPUT,ZERO_INPUT); freeze(g); }
  ok(g.phase==='goal' && g.score[0]===2 && g.score[1]===1 && g.blackUfo[1]===true,'timed explosion result after buffer');
  const tGoal=g.timeLeft;
  for(let i=0;i<10;i++){ g.update(D,ZERO_INPUT,ZERO_INPUT); freeze(g); }
  ok(g.timeLeft < tGoal,'timed clock resumes during goal pause');
}
console.log('JS BLACK DEBUFF TESTS PASSED ('+n+' assertions)');
