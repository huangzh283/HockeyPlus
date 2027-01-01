import * as H from '../js/config.js';
import { GameState, makeInput, ZERO_INPUT, FieldBuff } from '../js/engine.js';
const D = 1/60;
let passed = 0;
const ok = (cond, msg) => { if (!cond) throw new Error('FAIL: ' + msg); passed++; };
const near = (a,b,t=1e-6) => Math.abs(a-b) <= t;
const freshPlay = (seed=1) => { const g = new GameState(7, seed); for (let i=0;i<200 && g.phase!=='play';i++) g.update(D, ZERO_INPUT, ZERO_INPUT); for (let i=0;i<200 && g.phase!=='play';i++) g.update(D, ZERO_INPUT, ZERO_INPUT); ok(g.phase==='play','fresh play'); g.fieldBuffs=[]; g.buffActive=[null,null]; g.buffTimers=[100,100]; g.puck.x=H.CENTER_X; g.puck.y=H.CENTER_Y; g.puck.vx=0; g.puck.vy=0; return g; };
const clearPuck = (g) => { g.puck.x=H.CENTER_X; g.puck.y=H.CENTER_Y; g.puck.vx=0; g.puck.vy=0; };

// 1. countdown + serve
{
  const g = new GameState(7, 1); let t=0;
  while (g.phase==='countdown' && t<4) { g.update(D, ZERO_INPUT, ZERO_INPUT); t+=D; }
  ok(g.phase==='play','countdown to play'); ok(t>2.35 && t<2.55,'countdown duration '+t);
  ok(Math.hypot(g.puck.vx,g.puck.vy)>300,'serve speed');
  ok(Array.isArray(g.ev) && g.ev.length===7,'ev length');
}
// 2. movement / charge slow / clamp
{
  const g = freshPlay(2); const x0=g.red.x;
  for (let i=0;i<30;i++){ clearPuck(g); g.update(D, makeInput(false,true,true), ZERO_INPUT); }
  ok(g.red.x>x0+35,'red moved right charging'); ok(g.red.charge>0.35 && g.red.charge<0.60,'charge grows');
  const g2 = freshPlay(2); const x1=g2.red.x;
  for (let i=0;i<30;i++){ clearPuck(g2); g2.update(D, makeInput(false,true,false), ZERO_INPUT); }
  const dxFastish = g2.red.x-x1; const dxCharge = g.red.x-x0;
  ok(Math.abs(dxFastish-520*0.5)<8,'base speed '+dxFastish); ok(Math.abs(dxCharge/dxFastish-H.CHARGE_SLOW)<0.02,'charge slow ratio');
  const g3 = freshPlay(2); g3.red.x=902;
  for (let i=0;i<300;i++){ clearPuck(g3); g3.update(D, makeInput(true,false,false), ZERO_INPUT); }
  ok(near(g3.red.x, H.PADDLE_MIN_X, 0.01),'left clamp');
  for (let i=0;i<300;i++){ clearPuck(g3); g3.update(D, makeInput(false,true,false), ZERO_INPUT); }
  ok(near(g3.red.x, H.PADDLE_MAX_X, 0.01),'right clamp');
}
// 3. pulse launch / miss
{
  const g = freshPlay(3); g.red.x=508; g.puck.x=508; g.puck.y=H.RED_LANE_Y+88; g.puck.vx=0; g.puck.vy=0;
  for (let i=0;i<36;i++) g.update(D, makeInput(false,false,true), ZERO_INPUT);
  ok(g.red.charge>0.5,'charged');
  g.update(D, ZERO_INPUT, ZERO_INPUT);
  ok(g.ev[2]===1 && g.ev[0]>=1 && g.puck.vy>700 && g.red.charge===0 && g.red.pulseT>0 && g.red.lungeT>0,'charged pulse '+JSON.stringify([g.ev,g.puck.vy]));
  const gm = freshPlay(3); gm.red.x=508; gm.puck.x=508; gm.puck.y=H.CENTER_Y; gm.puck.vx=0; gm.puck.vy=0;
  for (let i=0;i<66;i++) gm.update(D, makeInput(false,false,true), ZERO_INPUT);
  gm.update(D, ZERO_INPUT, ZERO_INPUT);
  ok(gm.ev[2]===1 && gm.ev[0]===0 && gm.puck.vy===0,'miss pulse '+JSON.stringify(gm.ev));
}
// 4. paddle return, walls, top wall, goals, rematch
{
  const g = freshPlay(4); g.red.x=508; g.puck.x=508; g.puck.y=H.RED_LANE_Y+60; g.puck.vx=0; g.puck.vy=-300;
  for (let i=0;i<12;i++) g.update(D, ZERO_INPUT, ZERO_INPUT);
  ok(g.ev[0]>0 && g.puck.vy>0,'paddle return '+g.puck.vy);
  const gw = freshPlay(4); gw.puck.x=H.ARENA_LEFT+20; gw.puck.y=400; gw.puck.vx=-600; gw.puck.vy=40;
  for (let i=0;i<5;i++) gw.update(D, ZERO_INPUT, ZERO_INPUT);
  ok(gw.puck.vx>0 && gw.ev[1]>0 && gw.puck.x>=H.ARENA_LEFT+H.PUCK_R-0.01,'left wall');
  const gt = freshPlay(4); gt.score=[0,0]; gt.puck.x=H.CENTER_X; gt.puck.y=H.ARENA_TOP+20; gt.puck.vx=0; gt.puck.vy=-700;
  for (let i=0;i<8;i++) gt.update(D, ZERO_INPUT, ZERO_INPUT);
  ok(gt.phase==='goal' && gt.score[0]===0 && gt.score[1]===1 && gt.lastScorer===1 && gt.ev[3]===1,'top goal '+JSON.stringify([gt.phase,gt.score]));
  let t=0; while (gt.phase!=='play' && t<6){ gt.update(D, ZERO_INPUT, ZERO_INPUT); t+=D; }
  ok(t>3.5 && t<3.9 && gt.puck.vy<0,'top goal reset serve toward red');
  const gb = freshPlay(4); gb.score=[0,0]; gb.puck.x=H.CENTER_X; gb.puck.y=H.ARENA_BOTTOM-20; gb.puck.vx=0; gb.puck.vy=700;
  for (let i=0;i<8;i++) gb.update(D, ZERO_INPUT, ZERO_INPUT);
  ok(gb.phase==='goal' && gb.score[0]===1 && gb.score[1]===0 && gb.lastScorer===0,'bottom goal');
  const go = freshPlay(4); go.score=[0,0]; go.puck.x=H.GOAL_L-40; go.puck.y=H.ARENA_TOP+20; go.puck.vx=0; go.puck.vy=-500;
  for (let i=0;i<5;i++) go.update(D, ZERO_INPUT, ZERO_INPUT);
  ok(go.phase==='play' && go.puck.vy>0 && go.score[0]===0,'top wall outside mouth');
  // win + rematch
  const gw2 = freshPlay(5); gw2.score=[6,2]; gw2.puck.x=H.CENTER_X; gw2.puck.y=H.ARENA_BOTTOM-20; gw2.puck.vx=0; gw2.puck.vy=700;
  for (let i=0;i<8;i++) gw2.update(D, ZERO_INPUT, ZERO_INPUT);
  ok(gw2.score[0]===7 && gw2.winner===0,'win set');
  let s=0; while (gw2.phase!=='over' && s<3){ gw2.update(D, ZERO_INPUT, ZERO_INPUT); s+=D; }
  ok(gw2.phase==='over' && gw2.winner===0,'phase over '+gw2.phase);
  gw2.setPaused(true); ok(!gw2.paused,'pause ignored at over');
  ok(gw2.requestRematch(0)===false && gw2.phase==='over' && gw2.rematch[0]===true,'first rematch');
  ok(gw2.requestRematch(1)===true && gw2.phase==='countdown' && gw2.score[0]===0 && gw2.score[1]===0 && !gw2.rematch[0] && gw2.winner===-1,'second rematch');
}
// 5. pause + anti-stall
{
  const g = freshPlay(6); g.setPaused(true); const x=g.red.x, px=g.puck.x, t=g.timer;
  for (let i=0;i<30;i++) g.update(D, makeInput(false,true,true), ZERO_INPUT);
  ok(g.red.x===x && g.puck.x===px && g.timer===t && g.red.charge===0,'pause freezes');
  g.setPaused(false); clearPuck(g); g.update(D, makeInput(false,true,false), ZERO_INPUT); ok(g.red.x>x,'unpause');
  const ga = freshPlay(6); ga.red.x=400; ga.blue.x=880; clearPuck(ga);
  for (let i=0;i<100;i++) ga.update(D, ZERO_INPUT, ZERO_INPUT);
  ok(Math.hypot(ga.puck.vx,ga.puck.vy)>300,'anti-stall '+Math.hypot(ga.puck.vx,ga.puck.vy));
  const gsnap = JSON.parse(JSON.stringify(ga.snapshot()));
  for (const k of ['t','seq','phase','timer','score','puck','pads','paused','rematch','ev','buffs_active','buffs_field','puck_last_toucher','winner','last_scorer']) ok(k in gsnap, 'snapshot key '+k);
  ok(gsnap.pads.length===2 && gsnap.pads[0].length===6,'pads shape');
}
// 6. buffs: spawn ranges, owner, one per side, variety/no repeat, timers
{
  const g = freshPlay(11); g.buffTimers=[0.05,100];
  for (let i=0;i<5;i++) g.update(D, ZERO_INPUT, ZERO_INPUT);
  ok(g.fieldBuffs.length===1 && g.fieldBuffs[0].owner===0 && g.ev[5]===1,'buff spawn owner0');
  const b=g.fieldBuffs[0];
  ok(b.x>=H.ARENA_LEFT+H.BUFF_X_MARGIN-0.01 && b.x<=H.ARENA_RIGHT-H.BUFF_X_MARGIN+0.01,'buff x range');
  ok(b.y>=H.ARENA_TOP+H.BUFF_EDGE_OFFSET[0]-0.01 && b.y<=H.ARENA_TOP+H.BUFF_EDGE_OFFSET[1]+0.01,'buff top-side y');
  ok(Math.abs(b.x-g.red.x)>=78-1e-9,'buff avoids paddle');
  const age0=b.age; for (let i=0;i<20;i++) g.update(D, ZERO_INPUT, ZERO_INPUT);
  ok(g.fieldBuffs.length===1 && g.ev[5]===1 && g.fieldBuffs[0].age>age0,'buff ages, no duplicate');
  g.buffTimers[1]=0.01; for (let i=0;i<3;i++) g.update(D, ZERO_INPUT, ZERO_INPUT);
  ok(g.fieldBuffs.length===2 && g.fieldBuffs.some(x=>x.owner===1),'owner1 spawn');
  const b1=g.fieldBuffs.find(x=>x.owner===1);
  ok(b1.y>=H.ARENA_BOTTOM-H.BUFF_EDGE_OFFSET[1]-0.01 && b1.y<=H.ARENA_BOTTOM-H.BUFF_EDGE_OFFSET[0]+0.01,'buff bottom-side y');
  // expire without collecting: park paddles at far ends relative to the squares
  g.red.x = b.x > 640 ? 380 : 900; g.blue.x = b1.x > 640 ? 380 : 900;
  for (let i=0;i<Math.ceil(H.BUFF_LIFETIME*60)+8;i++){ clearPuck(g); g.update(D, ZERO_INPUT, ZERO_INPUT); }
  ok(g.fieldBuffs.every(bb=>bb.ttl<=H.BUFF_LIFETIME+0.01),'ttl bounded');
  // variety over seeds
  const kinds=new Set();
  for (let seed=0; seed<20; seed++){ const gs=freshPlay(seed); gs.red.x=640; let last=null; for(let i=0;i<6;i++){ gs._spawnBuff(0); const bb=gs.fieldBuffs[gs.fieldBuffs.length-1]; kinds.add(bb.kind); if(last!==null) ok(bb.kind!==last,'no consecutive same kind'); last=bb.kind; gs.fieldBuffs=[]; } }
  ok(kinds.size===H.BUFF_COUNT,'all buff kinds occur '+[...kinds]);
}
// 7. collection + effects
{
  const g = freshPlay(12); g.red.x=600; g.blue.x=800;
  const far = new FieldBuff(0, H.BUFF_FAST, 880, H.ARENA_TOP+32, 7.5, 1);
  g.fieldBuffs=[far];
  for (let i=0;i<10;i++){ clearPuck(g); g.update(D, ZERO_INPUT, ZERO_INPUT); }
  ok(g.fieldBuffs.length===1 && g.buffActive[0]===null,'far buff not collected');
  g.fieldBuffs=[new FieldBuff(1, H.BUFF_BIG, g.red.x+10, H.RED_LANE_Y-38, 7.5, 1)];
  for (let i=0;i<4;i++) g.update(D, ZERO_INPUT, ZERO_INPUT);
  ok(g.fieldBuffs.length===1 && g.buffActive[0]===null && g.buffActive[1]===null,'wrong owner not collected');
  g.fieldBuffs=[new FieldBuff(0, H.BUFF_FAST, g.red.x+20, H.RED_LANE_Y-38, 7.0, 1)];
  for (let i=0;i<3;i++) g.update(D, ZERO_INPUT, ZERO_INPUT);
  ok(g.fieldBuffs.length===0 && g.buffHeld[0]===H.BUFF_FAST && g.buffActive[0]===null && g.ev[4]===1,'owner collect '+JSON.stringify(g.buffHeld));
  ok(g.buffTimers[0]>=10.0,'respawn timer set');
  ok(g.activateBuff(0) && g.buffHeld[0]===-1 && g.buffActive[0][0]===H.BUFF_FAST && g.buffActive[0][1]>19.8,'activate stored buff');
  // Fast speed 1.55x
  const gf=freshPlay(13); gf.red.x=508; gf.buffActive[0]=[H.BUFF_FAST, 9];
  for (let i=0;i<24;i++){ clearPuck(gf); gf.update(D, makeInput(false,true,false), ZERO_INPUT); }
  const dxFast=gf.red.x-508;
  const gb2=freshPlay(13); gb2.red.x=508;
  for (let i=0;i<24;i++){ clearPuck(gb2); gb2.update(D, makeInput(false,true,false), ZERO_INPUT); }
  const dxBase=gb2.red.x-508;
  ok(Math.abs(dxFast/dxBase - H.FAST_MULT)<0.01,'fast multiplier '+dxFast/dxBase);
  // Big radius, clamp, collision reach
  const gbig=freshPlay(14); gbig.red.x=902; gbig.blue.x=800; gbig.buffActive[0]=[H.BUFF_BIG, 5]; gbig.update(D, ZERO_INPUT, ZERO_INPUT);
  const bigR=H.PADDLE_R*H.BIG_MULT; ok(near(gbig._paddleRadius(0),bigR) && near(gbig.red.x,H.ARENA_RIGHT-bigR,0.02),'big radius/clamp');
  const gb3=freshPlay(14); gb3.red.x=600; gb3.blue.x=800; gb3.puck.x=600; gb3.puck.y=H.RED_LANE_Y+55; gb3.puck.vx=0; gb3.puck.vy=-180; const evBase=gb3.ev[0]; gb3.update(D, ZERO_INPUT, ZERO_INPUT); ok(gb3.ev[0]===evBase,'base no hit at 55px');
  const gb4=freshPlay(14); gb4.red.x=600; gb4.blue.x=800; gb4.buffActive[0]=[H.BUFF_BIG,5]; gb4.puck.x=600; gb4.puck.y=H.RED_LANE_Y+55; gb4.puck.vx=0; gb4.puck.vy=-180; gb4.update(D, ZERO_INPUT, ZERO_INPUT); ok(gb4.ev[0]>0 && gb4.puck.vy>0,'big paddle hits at 55px');
  // Tini shrinks opponent, combines with Big, replaces active, expires
  const gt2=freshPlay(15); gt2.buffActive[1]=[H.BUFF_TINI, 5]; gt2.update(D, ZERO_INPUT, ZERO_INPUT);
  ok(near(gt2._paddleRadius(0), H.PADDLE_R*H.TINI_MULT) && near(gt2._paddleRadius(1),H.PADDLE_R),'tini shrinks opponent');
  gt2.buffActive[0]=[H.BUFF_BIG,5]; gt2.update(D, ZERO_INPUT, ZERO_INPUT);
  ok(near(gt2._paddleRadius(0), H.PADDLE_R*H.BIG_MULT*H.TINI_MULT),'big+tini multiplicative');
  gt2.buffActive[1]=[H.BUFF_TINI, 0.01]; gt2.update(D, ZERO_INPUT, ZERO_INPUT);
  ok(gt2.buffActive[1]===null && near(gt2._paddleRadius(0), H.PADDLE_R*H.BIG_MULT),'tini expires');
  const gr=freshPlay(15); gr.red.x=600; gr.buffActive[0]=[H.BUFF_FAST,3]; gr.fieldBuffs=[new FieldBuff(0,H.BUFF_BIG,600,H.RED_LANE_Y-36,7,1)];
  for(let i=0;i<3;i++) gr.update(D, ZERO_INPUT, ZERO_INPUT);
  ok(gr.buffHeld[0]===H.BUFF_BIG && gr.buffActive[0][0]===H.BUFF_FAST,'new buff stored while active continues');
  ok(gr.activateBuff(0) && gr.buffActive[0][0]===H.BUFF_BIG && gr.buffActive[0][1]>19.8,'activating stored buff replaces active');
  // pause freezes buff timers
  const gp=freshPlay(16); gp.buffActive[0]=[H.BUFF_FAST,5]; gp.fieldBuffs=[new FieldBuff(0,H.BUFF_BIG,400,H.ARENA_TOP+30,5,1)]; gp.buffTimers=[2,2]; gp.setPaused(true);
  for(let i=0;i<60;i++) gp.update(D, makeInput(false,true,true), makeInput(true,false,true));
  ok(gp.buffActive[0][1]===5 && gp.fieldBuffs[0].ttl===5 && gp.fieldBuffs[0].age===1 && gp.buffTimers[0]===2,'pause freezes buffs');
  gp.setPaused(false); gp.update(D, ZERO_INPUT, ZERO_INPUT); ok(gp.buffActive[0][1]<5 && gp.fieldBuffs[0].ttl<5,'resume ticks buffs');
  // goal clears buffs; next round resets timers
  const gg=freshPlay(17); gg.red.x=600; gg.blue.x=800; gg.score=[0,0]; gg.buffActive=[[H.BUFF_FAST,5],[H.BUFF_BIG,5]]; gg.fieldBuffs=[new FieldBuff(0,H.BUFF_BIG,450,H.ARENA_TOP+30,5,1)];
  gg.puck.x=H.CENTER_X; gg.puck.y=H.ARENA_BOTTOM-20; gg.puck.vx=0; gg.puck.vy=700;
  for(let i=0;i<8;i++) gg.update(D, ZERO_INPUT, ZERO_INPUT);
  ok(gg.phase==='goal' && gg.score[0]===1 && gg.fieldBuffs.length===0 && gg.buffActive[0]!==null && gg.buffActive[1]!==null,'goal clears field, keeps active during pause');
  const snap=gg.snapshot(); ok(snap.buffs_active[0][0]===H.BUFF_FAST && snap.buffs_active[1][0]===H.BUFF_BIG && snap.buffs_field.length===0,'goal snapshot keeps active, clears field');
  while(gg.phase!=='play'){ gg.update(D, ZERO_INPUT, ZERO_INPUT); ok(gg.fieldBuffs.length===0,'no buffs during break'); }
  ok(gg.buffActive[0]===null && gg.buffActive[1]===null,'face-off clears active buffs');
  ok(gg.buffTimers.every(t=>t>9.9 && t<=60.0),'timers reset '+gg.buffTimers);
}
// 8. natural movement to collect for each team/kind
for (const team of [0,1]) for (let kind=0; kind<H.BUFF_COUNT; kind++) {
  const g=freshPlay(20+team); const p=team===0?g.red:g.blue; const xt=team===0?420:860; const off=33;
  const by=team===0?H.ARENA_TOP+off:H.ARENA_BOTTOM-off; g.fieldBuffs=[new FieldBuff(team,kind,xt,by,7,1)]; g.buffTimers=[100,100];
  let got=false;
  for(let i=0;i<200;i++){ const inp=makeInput(p.x>xt+3, p.x<xt-3, false); if(team===0) g.update(D, inp, ZERO_INPUT); else g.update(D, ZERO_INPUT, inp); if(g.buffHeld[team]>=0){got=true;break;} clearPuck(g); }
  ok(got && g.buffHeld[team]===kind && g.activateBuff(team) && g.buffActive[team][0]===kind,'natural collect team '+team+' kind '+kind);
}
// 9. stress: simple bot plays full matches, invariants hold
let finished=0;
for (let seed=1; seed<=6; seed++) {
  const g = new GameState(7, seed); let steps=0; let t=0;
  while (g.phase!=='over' && steps<60*300) {
    const puck=g.puck;
    const ai=(team, holdRef)=>{ const p=team===0?g.red:g.blue; const d=puck.x-p.x; const lane=team===0?H.RED_LANE_Y:H.BLUE_LANE_Y; const ahead=team===0?puck.y>lane-8:puck.y<lane+8; const dist=Math.hypot(puck.x-p.x,puck.y-lane); const near=ahead&&dist<165; if(g._b && false){} return makeInput(d<-7,d>7, near && (steps+team*7)%23<12 && !(p.charge>0.55)); };
    g.update(D, ai(0), ai(1)); steps++; t+=D;
    for (const team of [0,1]) { const p=team===0?g.red:g.blue; const rad=g._paddleRadius(team); ok(p.x>=H.ARENA_LEFT+rad-0.02 && p.x<=H.ARENA_RIGHT-rad+0.02,'paddle bounds stress'); ok(p.charge>=0 && p.charge<=1,'charge bounds'); }
    ok(g.puck.x>=H.ARENA_LEFT+H.PUCK_R-1 && g.puck.x<=H.ARENA_RIGHT-H.PUCK_R+1,'puck x bounds');
    if (g.phase==='play'||g.phase==='countdown') ok(g.puck.y>=H.ARENA_TOP-1 && g.puck.y<=H.ARENA_BOTTOM+1,'puck y bounds');
    ok(g.fieldBuffs.filter(b=>b.owner===0).length<=1 && g.fieldBuffs.filter(b=>b.owner===1).length<=1,'one buff per side');
    for (const b of g.fieldBuffs) ok(b.x>=H.ARENA_LEFT+H.BUFF_X_MARGIN-0.1 && b.x<=H.ARENA_RIGHT-H.BUFF_X_MARGIN+0.1,'field buff x');
    ok(Math.max(...g.score)<=7,'score cap');
  }
  if (g.phase==='over') { ok(Math.max(...g.score)===7 && (g.winner===0||g.winner===1),'stress winner seed '+seed); finished++; }
  else ok(g.phase==='play'||g.phase==='goal'||g.phase==='countdown','stress valid phase '+g.phase);
}
console.log('stress matches finished', finished, 'of 6');
console.log('JS ENGINE TESTS PASSED ('+passed+' assertions)');
