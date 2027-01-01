import os, sys, math
os.environ["SDL_VIDEODRIVER"]="dummy"; os.environ["SDL_AUDIODRIVER"]="dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import hockey
from hockey import *
D=1/60
def quiet(g):
    g.field_buffs=[]; g.buff_active=[None,None]; g.buff_held=[-1,-1]; g.buff_next_kind=[0,0]; g.buff_timers=[1e9,1e9]
    g.red.x=380.0; g.blue.x=900.0; g.puck.x=CENTER_X; g.puck.y=CENTER_Y; g.puck.vx=0; g.puck.vy=0
def fresh(seed=1,win=7,timed=0):
    g=GameState(win,seed,timed_seconds=timed)
    for _ in range(300):
        g.update(D,ZERO_INPUT,ZERO_INPUT)
        if g.phase=="play": break
    assert g.phase=="play"
    quiet(g); return g
def resetp(g):
    g.puck.x=CENTER_X; g.puck.y=CENTER_Y; g.puck.vx=0; g.puck.vy=0
# constants
assert BUFF_COUNT==9 and BUFF_NAMES==("FAST","TINI","BIG","FIELD","DISARM","LONG","SLOW","STICK","ANTIDOTE")
assert BUFF_INTERVALS==(10.0,20.0,15.0,30.0,45.0,35.0,30.0,60.0,30.0)
assert BUFF_DURATIONS==(20.0,10.0,20.0,10.0,10.0,10.0,10.0,10.0,15.0)
assert (BUFF_FAST,BUFF_TINI,BUFF_BIG,BUFF_FIELD,BUFF_DISARM,BUFF_LONG,BUFF_SLOW)==(0,1,2,3,4,5,6)
assert BUFF_COLORS[BUFF_DISARM]==DISARM_RED and BUFF_COLORS[BUFF_FIELD]==FIELD_BLUE and BUFF_COLORS[BUFF_SLOW]==SLOW_PINK and BUFF_COLORS[BUFF_STICK]==STICK_BROWN and BUFF_STICK==7 and BUFF_ANTIDOTE==8 and BUFF_COLORS[BUFF_ANTIDOTE]==ANTIDOTE_TEAL
print("python config table ok")
# spawn scheduling + delay
kinds=set(); prevs=set()
for seed in range(1,31):
    g=GameState(7,seed)
    assert g.buff_next_kind[0]>=0 and g.buff_timers[0]==BUFF_INTERVALS[g.buff_next_kind[0]]
    kind=g.buff_next_kind[0]; delay=BUFF_INTERVALS[kind]
    for _ in range(300):
        g.update(D,ZERO_INPUT,ZERO_INPUT)
        if g.phase=="play": break
    g.red.x=380.0; g.blue.x=900.0
    assert g.buff_timers[0] <= delay and g.buff_timers[0] > delay-5.0
    g.buff_timers[0]=0.04
    for _ in range(6):
        resetp(g); g.update(D,ZERO_INPUT,ZERO_INPUT)
    assert any(b.owner==0 and b.kind==kind for b in g.field_buffs), (seed,kind,g.buff_next_kind,g.field_buffs)
    kinds.add(kind)
assert len(kinds)>=4, kinds
print("python spawn delay/scheduling ok", kinds)
# expiry -> next schedule; direct spawn kind
g=fresh(3); g.buff_next_kind[0]=BUFF_LONG; g.buff_timers[0]=35.0
g._spawn_buff(0); assert g.field_buffs[-1].kind==BUFF_LONG and g.buff_next_kind[0]==-1
g.field_buffs[-1].ttl=0.001; g.update(D,ZERO_INPUT,ZERO_INPUT); resetp(g)
assert g.buff_next_kind[0]>=0 and g.buff_next_kind[0]!=BUFF_LONG and abs(g.buff_timers[0]-BUFF_INTERVALS[g.buff_next_kind[0]])<0.02
print("python expiry reschedule ok")
# durations
for kind in range(9):
    g=fresh(10+kind); g.buff_held[0]=kind; assert g.activate_buff(0)
    assert g.buff_active[0][0]==kind and abs(g.buff_active[0][1]-BUFF_DURATIONS[kind])<1e-9
    g.update(D,ZERO_INPUT,ZERO_INPUT); resetp(g); assert g.buff_active[0][1]>BUFF_DURATIONS[kind]-0.05
print("python durations ok")
# Disarm
g=fresh(11); g.buff_held[0]=BUFF_DISARM; g.activate_buff(0)
g.blue.x=600.0; g.red.x=380.0
g.field_buffs=[FieldBuff(1,BUFF_FAST,600.0,BLUE_LANE_Y-38.0,5.0,1.0)]
for _ in range(3): g.update(D,ZERO_INPUT,ZERO_INPUT); resetp(g)
assert g.buff_held[1]==-1 and len(g.field_buffs)==1, "blue disarmed UFO pickup blocked"
g.puck_last_toucher=1; g.puck.x=600.0; g.puck.y=BLUE_LANE_Y-38.0; g.puck.vx=0; g.puck.vy=0
g.update(D,ZERO_INPUT,ZERO_INPUT); resetp(g)
assert g.buff_held[1]==-1 and len(g.field_buffs)==1, "blue disarmed puck pickup blocked"
g.buff_active[0]=None; g.buff_held[0]=-1; g.blue.x=600.0; g.red.x=380.0
for _ in range(3): g.blue.x=600.0; resetp(g); g.update(D,ZERO_INPUT,ZERO_INPUT)
assert g.buff_held[1]==BUFF_FAST, "blue collects after disarm"
print("python Disarm ok")
# Slow
def measure(slow):
    g=fresh(21)
    if slow: g.buff_held[0]=BUFF_SLOW; g.activate_buff(0)
    g.blue.x=900.0; g.red.x=380.0
    for _ in range(60):
        g.update(D,ZERO_INPUT,InputState(left=True)); resetp(g)
    return 900.0-g.blue.x
normal=measure(False); slowed=measure(True)
assert abs(slowed/normal-0.5)<0.08, (normal,slowed)
g=fresh(22); g.buff_held[0]=BUFF_SLOW; g.activate_buff(0); g.buff_held[1]=BUFF_FAST; g.activate_buff(1); g.blue.x=900.0; g.red.x=380.0
for _ in range(60): g.update(D,ZERO_INPUT,InputState(left=True)); resetp(g)
assert abs((900.0-g.blue.x)/normal-(FAST_MULT*SLOW_MULT))<0.12
print("python Slow ok", round(normal,1), round(slowed,1))
# Field
g=fresh(31); g.buff_held[0]=BUFF_FIELD; g.activate_buff(0); g.score=[0,0]; g.red.x=380.0; g.blue.x=900.0
g.puck.x=CENTER_X; g.puck.y=ARENA_TOP+70.0; g.puck.vx=0; g.puck.vy=-900.0
miny=999.0
for _ in range(20):
    g.update(D,ZERO_INPUT,ZERO_INPUT); miny=min(miny,g.puck.y)
    if g.phase!="play": break
assert g.phase!="goal" and g.score==[0,0] and g.puck.vy>0 and miny>=ARENA_TOP+FIELD_OFFSET+PUCK_R-0.5, (g.phase,g.score,miny,g.puck.vy)
g=fresh(32); g.buff_held[1]=BUFF_FIELD; g.activate_buff(1); g.score=[0,0]; g.red.x=380.0; g.blue.x=900.0
g.puck.x=CENTER_X; g.puck.y=ARENA_BOTTOM-70.0; g.puck.vx=0; g.puck.vy=900.0
maxy=0.0
for _ in range(20):
    g.update(D,ZERO_INPUT,ZERO_INPUT); maxy=max(maxy,g.puck.y)
    if g.phase!="play": break
assert g.phase!="goal" and g.puck.vy<0 and maxy<=ARENA_BOTTOM-FIELD_OFFSET-PUCK_R+0.5
# baseline goal still works without Field
g=fresh(31); g.score=[0,0]; g.puck.x=CENTER_X; g.puck.y=ARENA_TOP+70.0; g.puck.vx=0; g.puck.vy=-900.0
for _ in range(20):
    g.update(D,ZERO_INPUT,ZERO_INPUT)
    if g.phase=="goal": break
assert g.phase=="goal" and g.score==[1,0+1] if False else (g.phase=="goal" and g.score[1]==1)
# widened Field covers Long-widened corner
g=fresh(33); g.buff_held[1]=BUFF_FIELD; g.activate_buff(1); g.buff_held[0]=BUFF_LONG; g.activate_buff(0); g.red.x=380.0; g.blue.x=900.0
g.puck.x=CENTER_X+128.0; g.puck.y=ARENA_BOTTOM-70.0; g.puck.vx=0; g.puck.vy=900.0
for _ in range(15): g.update(D,ZERO_INPUT,ZERO_INPUT)
assert g.puck.vy<0, (g.puck.x,g.puck.y,g.puck.vy,g.phase)
print("python Field ok")
# snapshot includes new fields
g=fresh(41); s=g.snapshot(); assert "buffs_held" in s and s["timed"] is False and s["win_score"]==7
print("ALL PYTHON BUFF TESTS PASSED")
