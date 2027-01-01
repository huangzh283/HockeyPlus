import os, sys, math
os.environ["SDL_VIDEODRIVER"]="dummy"; os.environ["SDL_AUDIODRIVER"]="dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import hockey
from hockey import GameState, InputState, ZERO_INPUT
D=1/60.0

def fresh_play(seed=1):
    g=GameState(seed=seed)
    for _ in range(200):
        g.update(D, ZERO_INPUT, ZERO_INPUT)
        if g.phase=="play": break
    assert g.phase=="play", g.phase
    return g

# 1. serve after countdown
g=GameState(seed=1)
assert g.phase=="countdown"
times=0
while g.phase=="countdown":
    g.update(D, ZERO_INPUT, ZERO_INPUT); times+=1
assert 2.3 < times*D < 2.5, times*D
assert g.phase=="play" and math.hypot(g.puck.vx,g.puck.vy)>300
print("serve ok", times*D)

# 2. movement + boundaries
g=fresh_play()
g.puck.vx=0; g.puck.vy=0; g.puck.x=640; g.puck.y=390
x0=g.red.x
for _ in range(30): g.update(D, InputState(right=True,charge=True), ZERO_INPUT)
assert g.red.x > x0+40, g.red.x
assert 0<g.red.charge<0.6, g.red.charge
# charge slows movement
g2=fresh_play(); g2.puck.vx=0; g2.puck.vy=0; g2.puck.x=640; g2.puck.y=390
x0=g2.red.x
for _ in range(30): g2.update(D, InputState(right=True,charge=False), ZERO_INPUT)
assert abs((g2.red.x-x0) - 520*0.5) < 8, (g2.red.x-x0)
# clamp
for _ in range(200): g.update(D, InputState(left=True), ZERO_INPUT); g.puck.vx=0; g.puck.vy=0; g.puck.x=640; g.puck.y=390
assert abs(g.red.x-hockey.PADDLE_MIN_X)<0.01
print("movement/charge slow ok")

# 3. charged pulse launches puck
g=fresh_play()
g.red.x=508; g.blue.x=772
g.puck.x=508; g.puck.y=hockey.RED_LANE_Y+88; g.puck.vx=0; g.puck.vy=0
ev2=g.ev[2]; ev0=g.ev[0]
for _ in range(36): g.update(D, InputState(charge=True), ZERO_INPUT)  # 0.6 s
assert g.red.charge>0.5, g.red.charge
# keep puck still near paddle while charging? paddle collision at 88 > 49 so no collision
assert g.puck.x==508 and g.puck.y==hockey.RED_LANE_Y+88
g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.ev[2]==ev2+1 and g.ev[0]==ev0+1, g.ev
assert g.red.charge==0 and g.puck.vy>700 and g.ev[0]>=ev0+1, (g.red.charge,g.puck.vx,g.puck.vy)
assert g.red.pulse_t>0 and g.red.lunge_t>0
print("pulse ok vy", round(g.puck.vy,1), "vx", round(g.puck.vx,1))

# quick tap still fires weak pulse
g=fresh_play(); g.red.x=508; g.puck.x=508; g.puck.y=hockey.RED_LANE_Y+80; g.puck.vx=0; g.puck.vy=0
ev2=g.ev[2]
g.update(D, InputState(charge=True), ZERO_INPUT)
g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.ev[2]==ev2+1 and g.puck.vy>700
print("tap pulse ok")

# out-of-range pulse does nothing to puck
g=fresh_play(); g.red.x=508; g.puck.x=508; g.puck.y=hockey.CENTER_Y; g.puck.vx=0; g.puck.vy=0
ev0=g.ev[0]; ev2=g.ev[2]
for _ in range(66): g.update(D, InputState(charge=True), ZERO_INPUT)
g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.ev[2]==ev2+1 and g.ev[0]==ev0 and g.puck.vy==0, (g.ev, g.puck.vy)
print("miss pulse ok, ev", g.ev)

# 4. normal paddle collision
g=fresh_play(); g.red.x=508; g.blue.x=772
g.puck.x=508; g.puck.y=hockey.RED_LANE_Y+60; g.puck.vx=0; g.puck.vy=-300
ev0=g.ev[0]
for _ in range(12): g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.ev[0]>ev0 and g.puck.vy>0, (g.ev[0],ev0,g.puck.vy,g.puck.y)
print("paddle return ok vy", round(g.puck.vy,1))

# 5. walls
g=fresh_play(); g.puck.x=hockey.ARENA_LEFT+20; g.puck.y=400; g.puck.vx=-600; g.puck.vy=40
ev1=g.ev[1]
for _ in range(5): g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.puck.vx>0 and g.ev[1]>ev1 and g.puck.x>=hockey.ARENA_LEFT+hockey.PUCK_R-0.01, (g.puck.vx,g.ev[1],g.puck.x)
g=fresh_play(); g.puck.x=hockey.ARENA_RIGHT-20; g.puck.y=400; g.puck.vx=600; g.puck.vy=40
ev1=g.ev[1]
for _ in range(5): g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.puck.vx<0 and g.ev[1]>ev1 and g.puck.x<=hockey.ARENA_RIGHT-hockey.PUCK_R+0.01
print("side walls ok")

# 6. goal at top -> blue scores, bottom -> red scores
g=fresh_play(seed=3); g.score=[0,0]; g.winner=-1
g.puck.x=640; g.puck.y=hockey.ARENA_TOP+20; g.puck.vx=0; g.puck.vy=-700
ev3=g.ev[3]
for _ in range(8): g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.phase=="goal" and g.score==[0,1] and g.last_scorer==1 and g.ev[3]==ev3+1, (g.phase,g.score,g.last_scorer)
# wait through goal pause and countdown
secs=0
while g.phase!="play" and secs<5:
    g.update(D, ZERO_INPUT, ZERO_INPUT); secs+=D
assert g.phase=="play" and secs>1.3+2.2, secs
# serve should head toward red (conceder) = -vy
assert g.puck.vy<0, g.puck.vy
print("top goal + resets ok, secs", round(secs,2))
g=fresh_play(seed=4); g.score=[0,0]
g.puck.x=640; g.puck.y=hockey.ARENA_BOTTOM-20; g.puck.vx=0; g.puck.vy=700
for _ in range(8): g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.phase=="goal" and g.score==[1,0] and g.last_scorer==0
# after countdown serve toward blue (conceder) = +vy
while g.phase in ("goal","countdown"): g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.phase=="play" and g.puck.vy>0, (g.phase,g.puck.vy)
print("bottom goal ok")

# 7. non-goal outside mouth bounces
g=fresh_play(); g.score=[0,0]
g.puck.x=hockey.GOAL_L-40; g.puck.y=hockey.ARENA_TOP+20; g.puck.vx=0; g.puck.vy=-500
for _ in range(5): g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.phase=="play" and g.puck.vy>0 and g.score==[0,0], (g.phase,g.puck.vy,g.score)
print("top wall outside mouth ok")

# 8. win + rematch handshake
g=fresh_play(seed=5); g.score=[6,2]; g.winner=-1
g.puck.x=640; g.puck.y=hockey.ARENA_BOTTOM-20; g.puck.vx=0; g.puck.vy=700
for _ in range(8): g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.score==[7,2] and g.winner==0
secs=0
while g.phase!="over" and secs<3: g.update(D, ZERO_INPUT, ZERO_INPUT); secs+=D
assert g.phase=="over" and g.winner==0, (g.phase, g.winner, secs)
snap=g.snapshot(); assert snap["phase"]=="over" and snap["winner"]==0 and snap["score"]==[7,2]
# paused ignored at over
g.set_paused(True); assert not g.paused
assert g.request_rematch(0) is False and g.phase=="over" and g.rematch==[True,False]
assert g.request_rematch(1) is True and g.phase=="countdown" and g.score==[0,0] and g.rematch==[False,False] and g.winner==-1
print("win/rematch ok")

# 9. pause freezes everything
g=fresh_play(); g.set_paused(True)
x=g.red.x; px=g.puck.x; t=g.timer; seqx=g.seq
for _ in range(30): g.update(D, InputState(right=True,charge=True), ZERO_INPUT)
assert g.red.x==x and g.puck.x==px and g.timer==t and g.red.charge==0
g.set_paused(False)
g.update(D, InputState(right=True), ZERO_INPUT)
assert g.red.x>x
print("pause ok")

# 10. anti-stall nudge
g=fresh_play(seed=6); g.red.x=400; g.blue.x=880
g.puck.x=640; g.puck.y=390; g.puck.vx=0; g.puck.vy=0
for _ in range(100): g.update(D, ZERO_INPUT, ZERO_INPUT)
sp=math.hypot(g.puck.vx,g.puck.vy)
assert sp>300, sp
print("anti-stall ok speed", round(sp,1))

# 11. snapshot fields / round-trip JSON
import json
s=g.snapshot(); js=json.dumps(s); s2=json.loads(js)
for key in ("t","seq","phase","timer","score","puck","pads","paused","rematch","ev","buffs_active","buffs_field","puck_last_toucher","winner","last_scorer"):
    assert key in s2, key
assert len(s2["pads"])==2 and len(s2["pads"][0])==6
print("snapshot ok")

# 12. AI vs AI full matches - invariants over time
for seed in range(12):
    g=GameState(seed=seed)
    steps=0
    while g.phase!="over" and steps<60*1200:
        puck=g.puck
        def ai(team):
            p=g.red if team==0 else g.blue
            target=puck.x
            # move toward predicted x; charge when puck in front & near
            d=target-p.x
            left=d<-6; right=d>6
            ahead = (puck.y > hockey.RED_LANE_Y-5) if team==0 else (puck.y < hockey.BLUE_LANE_Y+5)
            near = (math.hypot(puck.x-p.x, puck.y-(hockey.RED_LANE_Y if team==0 else hockey.BLUE_LANE_Y)) < 150 + 38)
            toward = (puck.vy < -20) if team==0 else (puck.vy > 20)
            charge = ahead and near and (toward or abs(d)<50) and (steps//30 + team) % 3 != 0
            # occasionally release
            if p.charge > 0.5 and near and ahead:
                charge = False
            return InputState(left, right, charge)
        ir, ib = ai(0), ai(1)
        g.update(D, ir, ib)
        steps+=1
        # invariants
        for ti, p in enumerate((g.red,g.blue)):
            rad = g._paddle_radius(ti)
            assert hockey.ARENA_LEFT + rad - 0.01 <= p.x <= hockey.ARENA_RIGHT - rad + 0.01, (ti, p.x, rad)
            assert 0.0 <= p.charge <= 1.0
        for fb in g.field_buffs:
            assert hockey.ARENA_LEFT + hockey.BUFF_X_MARGIN - 0.1 <= fb.x <= hockey.ARENA_RIGHT - hockey.BUFF_X_MARGIN + 0.1
            if fb.owner == 0:
                assert hockey.ARENA_TOP + hockey.BUFF_EDGE_OFFSET[0] - 0.1 <= fb.y <= hockey.ARENA_TOP + hockey.BUFF_EDGE_OFFSET[1] + 0.1
            else:
                assert hockey.ARENA_BOTTOM - hockey.BUFF_EDGE_OFFSET[1] - 0.1 <= fb.y <= hockey.ARENA_BOTTOM - hockey.BUFF_EDGE_OFFSET[0] + 0.1
            assert 0 < fb.ttl <= hockey.BUFF_LIFETIME + 0.01
            assert 0 <= fb.kind < hockey.BUFF_COUNT
        assert sum(1 for fb in g.field_buffs if fb.owner == 0) <= 1
        assert sum(1 for fb in g.field_buffs if fb.owner == 1) <= 1
        for act in g.buff_active:
            if act is not None:
                assert 0 <= act[0] < hockey.BUFF_COUNT and 0 < act[1] <= hockey.BUFF_DURATIONS[act[0]] + 0.01
        puck=g.puck
        assert hockey.ARENA_LEFT+hockey.PUCK_R-1 <= puck.x <= hockey.ARENA_RIGHT-hockey.PUCK_R+1, (puck.x, g.phase)
        if g.phase in ("play","countdown"):
            assert hockey.ARENA_TOP-1 <= puck.y <= hockey.ARENA_BOTTOM+1, (puck.y,g.phase)
        if g.phase=="goal":
            assert hockey.ARENA_TOP-hockey.POCKET_DEPTH-1 <= puck.y <= hockey.ARENA_BOTTOM+hockey.POCKET_DEPTH+1
        assert max(g.score)<=7
        if g.phase=="over":
            assert max(g.score)==7 and g.winner in (0,1)
    assert g.phase=="over", (seed, g.phase, g.score, steps)
    print("ai match seed",seed,"done in",round(steps*D,1),"s score",g.score,"ev",g.ev)
print("ALL ENGINE TESTS PASSED")
