import os, sys, math, random
os.environ["SDL_VIDEODRIVER"]="dummy"; os.environ["SDL_AUDIODRIVER"]="dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import hockey
from hockey import *
D=1/60
def fresh(seed=1):
    g=GameState(7,seed)
    for _ in range(200):
        g.update(D, ZERO_INPUT, ZERO_INPUT)
        if g.phase=="play": break
    g.field_buffs=[]; g.buff_active=[None,None]; g.buff_timers=[100.0,100.0]
    g.puck.x=CENTER_X; g.puck.y=CENTER_Y; g.puck.vx=0; g.puck.vy=0
    return g
def clearp(g):
    g.puck.x=CENTER_X; g.puck.y=CENTER_Y; g.puck.vx=0; g.puck.vy=0

# --- LONG goal width mechanics ---
g=fresh()
assert abs(goal_half_width(g.buff_active,0)-88)<1e-9 and abs(goal_half_width(g.buff_active,1)-88)<1e-9
g.buff_active[0]=[BUFF_LONG, 5.0]   # Red -> Blue's bottom goal widens
assert abs(goal_half_width(g.buff_active,1)-132)<1e-9 and abs(goal_half_width(g.buff_active,0)-88)<1e-9
g.buff_active=[None,[BUFF_LONG,5.0]]  # Blue -> Red's top goal widens
assert abs(goal_half_width(g.buff_active,0)-132)<1e-9 and abs(goal_half_width(g.buff_active,1)-88)<1e-9
assert abs(goal_half_width([[-1,0],[-1,0]],0)-88)<1e-9
# Long active via snapshot helper
g.buff_active=[None,[BUFF_LONG,4.0]]; st=g.snapshot(); assert abs(state_goal_half(st,0)-132)<1e-6 and abs(state_goal_half(st,1)-88)<1e-6
# scoring through widened top corner without/with Long
for active, expect_goal in (([None,None], False), ([None,[BUFF_LONG,5.0]], True)):
    g=fresh(); g.buff_active=[list(a) if a else None for a in active]; g.score=[0,0]
    g.puck.x=CENTER_X+110; g.puck.y=ARENA_TOP+18; g.puck.vx=0; g.puck.vy=-700
    for _ in range(6): g.update(D, ZERO_INPUT, ZERO_INPUT)
    if expect_goal:
        assert g.phase=="goal" and g.score==[0,1], (g.phase,g.score,g.puck.x,g.puck.y)
    else:
        assert g.phase=="play" and g.score==[0,0] and g.puck.vy>0, (g.phase,g.score,g.puck.vy,g.puck.x,g.puck.y)
print("LONG top goal width scoring ok")
# bottom goal widened by Red's Long
for active, expect_goal in (([None,None], False), ([[BUFF_LONG,5.0],None], True)):
    g=fresh(); g.buff_active=[list(a) if a else None for a in active]; g.score=[0,0]
    g.puck.x=CENTER_X-110; g.puck.y=ARENA_BOTTOM-18; g.puck.vx=0; g.puck.vy=700
    for _ in range(6): g.update(D, ZERO_INPUT, ZERO_INPUT)
    if expect_goal: assert g.phase=="goal" and g.score==[1,0], (g.phase,g.score)
    else: assert g.phase=="play" and g.score==[0,0] and g.puck.vy<0
print("LONG bottom goal width scoring ok")
# inside base mouth scores regardless
g=fresh(); g.puck.x=CENTER_X+60; g.puck.y=ARENA_TOP+18; g.puck.vx=0; g.puck.vy=-700
for _ in range(6): g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.phase=="goal" and g.score==[0,1]
print("base mouth still works")
# Long expires
g=fresh(); g.buff_active[1]=[BUFF_LONG,0.05]
for _ in range(4): clearp(g); g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.buff_active[1] is None and abs(goal_half_width(g.buff_active,0)-88)<1e-9
print("LONG expiry ok")
# Dynamic posts: puck at x=CENTER_X+120 hits nothing when no Long? top wall bounce; with Long, post at 132 may be hit
# replacing active buff ends Long
g=fresh(); g.red.x=600; g.buff_active[0]=[BUFF_LONG,5.0]; g.field_buffs=[FieldBuff(0,BUFF_FAST,600,RED_LANE_Y-36,7,1)]
for _ in range(3): g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.buff_held[0]==BUFF_FAST
assert g.activate_buff(0)
assert g.buff_active[0][0]==BUFF_FAST and abs(goal_half_width(g.buff_active,1)-88)<1e-9
print("LONG replaced ends effect ok")

# --- Puck collecting buffs + last toucher ---
# Red touches first, then Blue touches -> claim switches to Blue; Blue gets the next puck buff
g=fresh(2); g.red.x=600; g.blue.x=600
g.puck.x=600; g.puck.y=RED_LANE_Y+60; g.puck.vx=0; g.puck.vy=-300
for _ in range(8):
    g.update(D, ZERO_INPUT, ZERO_INPUT)
    if g.puck_last_toucher==0: break
assert g.puck_last_toucher==0, g.puck_last_toucher
# send puck to Blue paddle
g.puck.x=600; g.puck.y=BLUE_LANE_Y-60; g.puck.vx=0; g.puck.vy=300
for _ in range(10):
    g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.puck_last_toucher==1, "latest toucher must switch to Blue"
# puck hits a Blue-owned Fast square
g.field_buffs=[FieldBuff(1, BUFF_FAST, 600.0, 400.0, 7.0, 1.0)]
g.puck.x=600.0; g.puck.y=385.0; g.puck.vx=0; g.puck.vy=200
ev4=g.ev[4]
for _ in range(4):
    g.update(D, ZERO_INPUT, ZERO_INPUT)
    if g.ev[4]>ev4: break
assert g.ev[4]==ev4+1 and not g.field_buffs, (g.ev, g.field_buffs)
assert g.buff_held==[-1, BUFF_FAST] and g.buff_active==[None,None], (g.buff_held, g.buff_active)
assert g.buff_timers[1] >= 10.0
print("puck buff -> latest toucher Blue gets it (Blue square) ok")
# activate it, then claim persists to a second puck buff in same rally while Blue still last touched
assert g.activate_buff(1) and g.buff_active[1][0]==BUFF_FAST and g.buff_held[1]==-1
g.field_buffs=[FieldBuff(0, BUFF_TINI, g.puck.x, g.puck.y, 7.0, 1.0)]
g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.buff_held==[-1, BUFF_TINI] and g.buff_active[1][0]==BUFF_FAST and g.buff_active[0] is None, (g.buff_held, g.buff_active)
print("last toucher persists until someone else touches the puck ok")
# Blue first then Red -> claim switches to Red; Red gets the next puck buff
g=fresh(3); g.red.x=600; g.blue.x=600
g.puck.x=600; g.puck.y=BLUE_LANE_Y-60; g.puck.vx=0; g.puck.vy=300
for _ in range(8):
    g.update(D, ZERO_INPUT, ZERO_INPUT)
    if g.puck_last_toucher==1: break
assert g.puck_last_toucher==1
g.puck.x=600; g.puck.y=RED_LANE_Y+60; g.puck.vx=0; g.puck.vy=-300
for _ in range(10): g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.puck_last_toucher==0, "latest toucher must switch to Red"
g.field_buffs=[FieldBuff(0, BUFF_BIG, 600.0, 400.0, 7.0, 1.0)]
g.puck.x=600.0; g.puck.y=385.0; g.puck.vx=0; g.puck.vy=200
for _ in range(4):
    g.update(D, ZERO_INPUT, ZERO_INPUT)
    if g.ev[4]>0: break
assert g.buff_held==[BUFF_BIG, -1] and g.buff_active==[None,None], (g.buff_held,g.buff_active)
print("Red latest toucher gets Red-side square ok")
# Untouched puck hits square -> falls back to the square's owner, last_toucher stays -1
g=fresh(4); g.puck_last_toucher=-1; g.field_buffs=[FieldBuff(0, BUFF_FAST, 600.0, 400.0, 7.0, 1.0)]
g.puck.x=600.0; g.puck.y=385.0; g.puck.vx=0; g.puck.vy=200
for _ in range(4):
    g.update(D, ZERO_INPUT, ZERO_INPUT)
    if g.ev[4]>0: break
assert g.buff_held==[BUFF_FAST, -1] and g.buff_active==[None,None], (g.buff_held,g.buff_active)
assert g.puck_last_toucher==-1
# owner 1 fallback
g=fresh(4); g.puck_last_toucher=-1; g.field_buffs=[FieldBuff(1, BUFF_LONG, 600.0, 400.0, 7.0, 1.0)]
g.puck.x=600.0; g.puck.y=385.0; g.puck.vx=0; g.puck.vy=200
for _ in range(4):
    g.update(D, ZERO_INPUT, ZERO_INPUT)
    if g.ev[4]>0: break
assert g.buff_held==[-1, BUFF_LONG] and g.buff_active==[None,None], (g.buff_held,g.buff_active)
print("untouched fallback to square owner ok")
# Pulse connection always sets the latest toucher (even if the other player touched before)
g=fresh(5); g.red.x=600; g.blue.x=600; g.puck.x=600; g.puck.y=RED_LANE_Y+80; g.puck.vx=0; g.puck.vy=0
for _ in range(36): g.update(D, InputState(charge=True), ZERO_INPUT)
g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.puck_last_toucher==0, g.puck_last_toucher
g=fresh(5); g.red.x=600; g.blue.x=600; g.puck_last_toucher=1; g.puck.x=600; g.puck.y=RED_LANE_Y+80; g.puck.vx=0; g.puck.vy=0
for _ in range(36): g.update(D, InputState(charge=True), ZERO_INPUT)
g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.puck_last_toucher==0, "Red pulse must overwrite Blue's claim"
print("pulse counts as touch and switches the claim ok")
# Reset on next serve/countdown
g=fresh(6); assert g.puck_last_toucher==-1
g.puck_last_toucher=0; g.score=[0,0]; g.puck.x=CENTER_X; g.puck.y=ARENA_BOTTOM-20; g.puck.vx=0; g.puck.vy=700
for _ in range(8): g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.phase=="goal" and g.puck_last_toucher==-1
# active buffs retained during goal pause, wide goal retained; field squares cleared
g=fresh(6); g.red.x=600; g.blue.x=600; g.buff_active=[[BUFF_LONG,5.0],[BUFF_FAST,5.0]]; g.field_buffs=[FieldBuff(0,BUFF_TINI,450,ARENA_TOP+30,5,1)]
g.score=[0,0]; g.puck.x=CENTER_X; g.puck.y=ARENA_BOTTOM-18; g.puck.vx=0; g.puck.vy=700
for _ in range(8): g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.phase=="goal" and g.score==[1,0], (g.phase,g.score)
assert g.buff_active[0] is not None and g.buff_active[0][0]==BUFF_LONG and g.buff_active[1][0]==BUFF_FAST, g.buff_active
assert g.field_buffs==[], g.field_buffs
assert abs(goal_half_width(g.snapshot()["buffs_active"],1)-132)<1e-9
# during goal phase active timers frozen
ttl=g.buff_active[0][1]
for _ in range(30): g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.buff_active[0][1]==ttl
# run to next play -> active resets, goal width base
while g.phase!="play": g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.buff_active==[None,None] and g.puck_last_toucher==-1 and abs(goal_half_width(g.snapshot()["buffs_active"],1)-88)<1e-9
print("goal keeps active during pause, next face-off resets ok")
# Blue collects LONG with the puck (stored), activates it, then scores through the widened top corner
g=fresh(7); g.score=[0,0]; g.puck_last_toucher=1
g.field_buffs=[FieldBuff(0, BUFF_LONG, CENTER_X+110, ARENA_TOP+44, 5.0, 1.0)]
g.puck.x=CENTER_X+110; g.puck.y=ARENA_TOP+44; g.puck.vx=0; g.puck.vy=-1500
for _ in range(2):
    g.update(D, ZERO_INPUT, ZERO_INPUT)
    if g.buff_held[1]==BUFF_LONG: break
assert g.buff_held[1]==BUFF_LONG and g.phase=="play", (g.phase, g.buff_held)
assert g.activate_buff(1) and abs(goal_half_width(g.buff_active,0)-132)<1e-9
g.score=[0,0]; g.puck_last_toucher=1; g.puck.x=CENTER_X+110; g.puck.y=ARENA_TOP+20; g.puck.vx=0; g.puck.vy=-1500
for _ in range(6):
    g.update(D, ZERO_INPUT, ZERO_INPUT)
    if g.phase=="goal": break
assert g.phase=="goal" and g.score==[0,1], (g.phase, g.score, g.puck.x, g.puck.y, g.buff_active)
assert g.buff_active[1] is not None and g.buff_active[1][0]==BUFF_LONG, g.buff_active
print("puck-collected + activated LONG widens goal in time to score ok")
# Spawn distribution covers every buff kind, no consecutive repeats
kinds=set()
for seed in range(40):
    g=fresh(seed); g.red.x=640; last=None
    for i in range(10):
        g._spawn_buff(0); bb=g.field_buffs[-1]
        if last is not None: assert bb.kind!=last
        last=bb.kind; kinds.add(bb.kind); g.field_buffs=[]
assert kinds==set(range(hockey.BUFF_COUNT)), kinds
print("all-kind spawning/no-repeat ok")
# Paddle pickup stores LONG; activating widens the bottom goal
g=fresh(8); g.red.x=600; g.buff_active=[None,None]; g.field_buffs=[FieldBuff(0,BUFF_LONG,610,RED_LANE_Y-38,7,1)]
for _ in range(3): g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.buff_held[0]==BUFF_LONG and not g.field_buffs and g.buff_active[0] is None
assert g.activate_buff(0) and abs(goal_half_width(g.buff_active,1)-132)<1e-9
print("paddle pickup + activate LONG widens bottom goal ok")
# Snapshot fields
s=g.snapshot(); assert "puck_last_toucher" in s and len(s["buffs_active"][0])==2
print("ALL PYTHON LONG/PUCK BUFF TESTS PASSED")
