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
    g.field_buffs=[]; g.buff_held=[-1,-1]; g.buff_active=[None,None]; g.buff_timers=[100.0,100.0]
    g.puck.x=CENTER_X; g.puck.y=CENTER_Y; g.puck.vx=0; g.puck.vy=0
    return g
# saved buff
g=fresh(2); g.red.x=600; g.blue.x=600
g.field_buffs=[FieldBuff(0,BUFF_FAST,600,RED_LANE_Y-38,5,1)]
for _ in range(3): g.update(D,ZERO_INPUT,ZERO_INPUT)
assert g.buff_held[0]==BUFF_FAST and g.buff_active[0] is None and not g.field_buffs
g.field_buffs=[FieldBuff(0,BUFF_BIG,600,RED_LANE_Y-38,5,1)]
for _ in range(3): g.update(D,ZERO_INPUT,ZERO_INPUT)
assert g.buff_held[0]==BUFF_FAST and len(g.field_buffs)==1
assert g.activate_buff(0) is True
assert g.buff_held[0]==-1 and g.buff_active[0][0]==BUFF_FAST
# two slots: collect BIG into STORED while FAST is USING
g.red.x=600; g.update(D,ZERO_INPUT,ZERO_INPUT)
assert g.buff_held[0]==BUFF_BIG and g.buff_active[0][0]==BUFF_FAST and len(g.field_buffs)==0
# STORED full -> third square stays on field
g.field_buffs=[FieldBuff(0,BUFF_TINI,600,RED_LANE_Y-38,5,1)]
for _ in range(3): g.update(D,ZERO_INPUT,ZERO_INPUT)
assert g.buff_held[0]==BUFF_BIG and len(g.field_buffs)==1
# activating STORED replaces USING
assert g.activate_buff(0) is True
assert g.buff_held[0]==-1 and g.buff_active[0][0]==BUFF_BIG
# STORED free again -> collect TINI while BIG is USING
for _ in range(3): g.red.x=600; g.update(D,ZERO_INPUT,ZERO_INPUT)
assert g.buff_held[0]==BUFF_TINI and g.buff_active[0][0]==BUFF_BIG, (g.buff_held, g.buff_active, g.field_buffs)
assert g.activate_buff(1) is False and g.activate_buff(5) is False
print("python saved/activate ok")
# timed match
g=GameState(7,5,timed_seconds=300)
assert g.timed_seconds==300 and g.time_left==300 and g.snapshot()["timed"] is True
g.time_left=2.0
for _ in range(300):
    g.update(D,ZERO_INPUT,ZERO_INPUT)
    if g.phase=="play": break
g.score=[0,0]; g.time_left=0.05
for _ in range(10):
    g.puck.x=CENTER_X; g.puck.y=CENTER_Y; g.puck.vx=0; g.puck.vy=0; g.update(D,ZERO_INPUT,ZERO_INPUT)
assert g.phase=="over" and g.time_left==0.0 and g.winner==-1, (g.phase,g.time_left,g.winner,g.score)
s=g.snapshot(); assert s["timed"] is True and s["winner"]==-1 and s["time_left"]==0.0 and "buffs_held" in s
g.reset_match(); assert g.time_left==300.0 and g.phase=="countdown"
g.time_left=0.05
for _ in range(300):
    g.update(D,ZERO_INPUT,ZERO_INPUT)
    if g.phase=="play": break
g.score=[2,1]; g.time_left=0.02
for _ in range(10):
    g.puck.x=CENTER_X; g.puck.y=CENTER_Y; g.puck.vx=0; g.puck.vy=0; g.update(D,ZERO_INPUT,ZERO_INPUT)
assert g.phase=="over" and g.winner==0, (g.phase,g.winner,g.score)
print("python timed match ok")
g=GameState(3,7); 
for _ in range(300):
    g.update(D,ZERO_INPUT,ZERO_INPUT)
    if g.phase=="play": break
assert g.snapshot()["win_score"]==3 and g.snapshot()["timed"] is False
g2=GameState(7,9); g2.buff_held[0]=BUFF_FAST; assert g2.activate_buff(0) is False
print("ALL PYTHON PAPER TESTS PASSED")
