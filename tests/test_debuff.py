import os, sys, math
os.environ["SDL_VIDEODRIVER"]="dummy"; os.environ["SDL_AUDIODRIVER"]="dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import hockey
from hockey import *
D=1/60
def fresh(seed=1,win=7,timed=0):
    g=GameState(win,seed,timed_seconds=timed)
    for _ in range(300):
        g.update(D,ZERO_INPUT,ZERO_INPUT)
        if g.phase=="play": break
    assert g.phase=="play"
    g.field_buffs=[]; g.buff_active=[None,None]; g.buff_held=[-1,-1]; g.buff_next_kind=[0,0]; g.buff_timers=[1e9,1e9]
    g.red.x=380.0; g.blue.x=900.0; g.puck.x=CENTER_X; g.puck.y=CENTER_Y; g.puck.vx=0; g.puck.vy=0
    return g
def freeze(g):
    g.puck.x=CENTER_X; g.puck.y=CENTER_Y; g.puck.vx=0; g.puck.vy=0; g.red.x=380.0; g.blue.x=900.0
# interval + lifetime
g=GameState(7,3)
assert DEBUFF_INTERVAL==40.0 and g.debuff_timers==[40.0,40.0] and not g.field_debuffs and g.black_ufo==[False,False]
assert EXPLODE_CLOUD_TIME==2.0 and EXPLODE_BUFFER_TIME==1.0 and EXPLODE_TOTAL==3.0
for _ in range(300):
    g.update(D,ZERO_INPUT,ZERO_INPUT)
    if g.phase=="play": break
g.field_buffs=[]; g.buff_next_kind=[0,0]; g.buff_timers=[1e9,1e9]
t=0.0
while t<39.5: freeze(g); g.update(D,ZERO_INPUT,ZERO_INPUT); t+=D
assert len(g.field_debuffs)==0
while t<40.1: freeze(g); g.update(D,ZERO_INPUT,ZERO_INPUT); t+=D
assert len(g.field_debuffs)==2 and all(4.8 < d.ttl <= 5.0 for d in g.field_debuffs)
s=g.snapshot(); assert len(s["debuffs_field"])==2 and s["black_ufo"]==[False,False] and len(s["ev"])==7
while t<45.4: freeze(g); g.update(D,ZERO_INPUT,ZERO_INPUT); t+=D
assert len(g.field_debuffs)==0
while t<79.8: freeze(g); g.update(D,ZERO_INPUT,ZERO_INPUT); t+=D
assert len(g.field_debuffs)==0
while t<80.2: freeze(g); g.update(D,ZERO_INPUT,ZERO_INPUT); t+=D
assert len(g.field_debuffs)==2
print("python debuff interval/lifetime ok")
# non-owner ignored; owner sequence
g=fresh(5); g.score=[0,0]
g.field_debuffs=[FieldBuff(1,-1,g.red.x,RED_LANE_Y,5.0,1.0)]
g.update(D,ZERO_INPUT,ZERO_INPUT)
assert g.phase=="play" and g.score==[0,0] and not g.black_ufo[0]
g.red.x=500.0; g.blue.x=900.0; g.field_debuffs=[FieldBuff(0,-1,500.0,RED_LANE_Y,5.0,1.0)]
g.update(D,ZERO_INPUT,ZERO_INPUT)
assert g.phase=="explode" and g.explode_team==0 and g.score==[0,0] and g.last_scorer==-1 and g.ev[3]==0
assert g.black_ufo==[True,False] and g.ev[6]==1 and not g.field_debuffs and not g.field_buffs
s=g.snapshot(); assert s["phase"]=="explode" and s["explode_team"]==0 and abs(s["timer"]-3.0)<0.02
guard=0
while g.phase=="explode" and g.timer>1.0 and guard<400:
    g.update(D,ZERO_INPUT,ZERO_INPUT); freeze(g); guard+=1
assert g.phase=="explode" and g.score==[0,0] and 0.9 < g.timer <= 1.02, (g.phase,g.timer,g.score)
while g.phase=="explode" and guard<500:
    g.update(D,ZERO_INPUT,ZERO_INPUT); freeze(g); guard+=1
assert g.phase=="goal" and g.score==[0,1] and g.last_scorer==1 and g.ev[3]==1 and g.explode_team==-1 and g.black_ufo[0]
guard=0
while g.phase!="play" and guard<500:
    g.update(D,ZERO_INPUT,ZERO_INPUT); freeze(g); guard+=1
assert g.phase=="play" and g.score==[0,1] and g.black_ufo==[False,False]
print("python cloud 2s + buffer 1s + result + next round colour ok")
# blue explosion winning point
g=fresh(6); g.score=[6,0]; g.blue.x=600.0; g.red.x=380.0
g.field_debuffs=[FieldBuff(1,-1,600.0,BLUE_LANE_Y,5.0,1.0)]
g.update(D,ZERO_INPUT,ZERO_INPUT)
assert g.phase=="explode" and g.score==[6,0] and g.black_ufo==[False,True]
guard=0
while g.phase!="over" and guard<800:
    g.update(D,ZERO_INPUT,ZERO_INPUT); freeze(g); guard+=1
assert g.phase=="over" and g.score==[7,0] and g.winner==0
print("python blue explosion winning point ok")
# timed: clock frozen through explode
g=fresh(7,7,120); g.score=[1,1]; g.blue.x=600.0; g.red.x=380.0
g.field_debuffs=[FieldBuff(1,-1,600.0,BLUE_LANE_Y,5.0,1.0)]
g.update(D,ZERO_INPUT,ZERO_INPUT); t0=g.time_left
assert g.phase=="explode" and t0>119.9
for _ in range(150): g.update(D,ZERO_INPUT,ZERO_INPUT); freeze(g)
assert g.phase=="explode" and g.time_left==t0
for _ in range(60): g.update(D,ZERO_INPUT,ZERO_INPUT); freeze(g)
assert g.phase=="goal" and g.score==[2,1] and g.black_ufo[1] is True
tg=g.time_left
for _ in range(10): g.update(D,ZERO_INPUT,ZERO_INPUT); freeze(g)
assert g.time_left < tg
print("ALL PYTHON BLACK DEBUFF TESTS PASSED")
