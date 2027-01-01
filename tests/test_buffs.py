import os, sys, math, random
os.environ["SDL_VIDEODRIVER"]="dummy"; os.environ["SDL_AUDIODRIVER"]="dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import hockey
from hockey import GameState, InputState, ZERO_INPUT, FieldBuff
D=1/60.0

def fresh_play(seed=1):
    g=GameState(seed=seed)
    for _ in range(200):
        g.update(D, ZERO_INPUT, ZERO_INPUT)
        if g.phase=="play": break
    assert g.phase=="play"
    # neutralise random buffs for controlled tests
    g.field_buffs=[]; g.buff_active=[None,None]; g.buff_held=[-1,-1]; g.buff_timers=[100.0,100.0]
    g.puck.x=640.0; g.puck.y=390.0; g.puck.vx=0.0; g.puck.vy=0.0
    return g

# 1. spawn timing, side, ranges, one per side, variety, no immediate repeat
g=fresh_play(seed=11)
g.buff_timers=[0.05, 100.0]
ev5=g.ev[5]
for _ in range(5): g.update(D, ZERO_INPUT, ZERO_INPUT)
assert len(g.field_buffs)==1 and g.field_buffs[0].owner==0 and g.ev[5]==ev5+1, (g.field_buffs, g.ev)
b=g.field_buffs[0]
assert hockey.ARENA_LEFT+hockey.BUFF_X_MARGIN-0.01 <= b.x <= hockey.ARENA_RIGHT-hockey.BUFF_X_MARGIN+0.01
assert hockey.ARENA_TOP+hockey.BUFF_EDGE_OFFSET[0]-0.01 <= b.y <= hockey.ARENA_TOP+hockey.BUFF_EDGE_OFFSET[1]+0.01
assert abs(b.x-g.red.x) >= 78.0, (b.x, g.red.x)
assert 0 <= b.kind < hockey.BUFF_COUNT and 4.8 < b.ttl <= 5.0 and b.age > 0
old_age=b.age
# keeps aging, no second spawn for same owner, large timer for owner1
for _ in range(30): g.update(D, ZERO_INPUT, ZERO_INPUT)
assert len(g.field_buffs)==1 and g.ev[5]==ev5+1 and g.field_buffs[0].age>old_age
# second side spawn
g.buff_timers[1]=0.01
for _ in range(3): g.update(D, ZERO_INPUT, ZERO_INPUT)
assert len(g.field_buffs)==2 and {b.owner for b in g.field_buffs}=={0,1}
b1=[x for x in g.field_buffs if x.owner==1][0]
assert hockey.ARENA_BOTTOM-hockey.BUFF_EDGE_OFFSET[1]-0.01 <= b1.y <= hockey.ARENA_BOTTOM-hockey.BUFF_EDGE_OFFSET[0]+0.01
# expiry after BUFF_LIFETIME: remove while not collecting by moving paddles away from squares
g.red.x=378.0 if abs(b.x-378)>90 else 902.0
g.blue.x=378.0 if abs(b1.x-378)>90 else 902.0
# put them at the opposite side of each buff to avoid accidental pickup
g.red.x = 380.0 if b.x > 640 else 900.0
g.blue.x = 380.0 if b1.x > 640 else 900.0
for _ in range(int(hockey.BUFF_LIFETIME*60)+8): g.update(D, ZERO_INPUT, ZERO_INPUT)
assert len(g.field_buffs)==0 or all(bb.ttl>4.5 for bb in g.field_buffs), [(bb.owner,round(bb.ttl,2),round(bb.age,2)) for bb in g.field_buffs]
# new buffs would have spawned after expiry timers only after 4.2s; age check ensures old ones gone
assert all(bb.age < 0.2 for bb in g.field_buffs)
print("spawn/age/expire ok")

# variety across seeds and no consecutive same kind per side
kinds=set()
for seed in range(20):
    g=fresh_play(seed=seed); g.red.x=640; g.blue.x=640
    last=None
    for i in range(6):
        g._spawn_buff(0)
        bb=g.field_buffs[-1]; kinds.add(bb.kind)
        if last is not None: assert bb.kind != last, (seed,i,bb.kind,last)
        last=bb.kind
        g.field_buffs.clear(); g.buff_timers[0]=rng_dummy if False else 100.0
assert kinds==set(range(hockey.BUFF_COUNT)), kinds
print("variety/no-repeat ok", sorted(kinds))

# 2. collection: touches, owner only, not from far away
g=fresh_play(seed=3)
g.red.x=600.0; g.blue.x=800.0
far=FieldBuff(0, hockey.BUFF_FAST, 880.0, hockey.ARENA_TOP+32.0, 7.5, 1.0)
g.field_buffs=[far]; ev4=g.ev[4]
for _ in range(10): g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.field_buffs==[far] and g.buff_held[0]==-1 and g.buff_active[0] is None and g.ev[4]==ev4
# wrong owner cannot collect even if touching red paddle
g.field_buffs=[FieldBuff(1, hockey.BUFF_BIG, g.red.x, hockey.RED_LANE_Y-38.0, 7.5, 1.0)]
for _ in range(5): g.update(D, ZERO_INPUT, ZERO_INPUT)
assert len(g.field_buffs)==1 and g.buff_held==[-1,-1] and g.buff_active[0] is None and g.buff_active[1] is None
# owner square at bottom side within reach gets collected
g.field_buffs=[FieldBuff(0, hockey.BUFF_FAST, g.red.x+20.0, hockey.RED_LANE_Y-38.0, 7.0, 1.0)]
for _ in range(3): g.update(D, ZERO_INPUT, ZERO_INPUT)
assert len(g.field_buffs)==0 and g.buff_held[0]==hockey.BUFF_FAST and g.buff_active[0] is None and g.ev[4]==ev4+1
assert g.buff_timers[0] >= 10.0
assert g.activate_buff(0) and g.buff_held[0]==-1 and g.buff_active[0][0]==hockey.BUFF_FAST
assert 19.8 < g.buff_active[0][1] <= 20.0
print("collection rules ok")

# 3. Fast: 1.55x movement, expiring restores speed
g=fresh_play(seed=4); g.red.x=508.0; g.blue.x=800.0
g.buff_active[0]=[hockey.BUFF_FAST, 9.0]
x0=g.red.x
for _ in range(24): g.update(D, InputState(right=True), ZERO_INPUT); g.puck.x=640; g.puck.y=390; g.puck.vx=0; g.puck.vy=0
dx_fast=g.red.x-x0
g2=fresh_play(seed=4); g2.red.x=508.0; x0=g2.red.x
for _ in range(24): g2.update(D, InputState(right=True), ZERO_INPUT); g2.puck.x=640; g2.puck.y=390; g2.puck.vx=0; g2.puck.vy=0
dx_base=g2.red.x-x0
ratio=dx_fast/dx_base
assert abs(ratio-1.55)<0.01, (dx_fast, dx_base, ratio)
# charging still slows Fast
g=fresh_play(seed=4); g.red.x=508.0; g.buff_active[0]=[hockey.BUFF_FAST, 9.0]
x0=g.red.x
for _ in range(24): g.update(D, InputState(right=True, charge=True), ZERO_INPUT); g.puck.x=640; g.puck.y=390; g.puck.vx=0; g.puck.vy=0
ratio_charge=(g.red.x-x0)/dx_base
assert abs(ratio_charge-1.55*0.52)<0.02, ratio_charge
# expiry
g=fresh_play(seed=4); g.red.x=508.0; g.buff_active[0]=[hockey.BUFF_FAST, 0.01]
g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.buff_active[0] is None
x0=g.red.x
for _ in range(12): g.update(D, InputState(right=True), ZERO_INPUT); g.puck.x=640; g.puck.y=390; g.puck.vx=0; g.puck.vy=0
assert abs((g.red.x-x0)-520*12/60)<5, (g.red.x-x0)
print("fast effect ok ratio", round(ratio,3), "charging ratio", round(ratio_charge,3))

# 4. Big: 1.38 radius, bigger collision reach, clamps at rail, expires
g=fresh_play(seed=5); g.red.x=902.0; g.blue.x=800.0
g.buff_active[0]=[hockey.BUFF_BIG, 5.0]
g.update(D, ZERO_INPUT, ZERO_INPUT)
rad=hockey.PADDLE_R*hockey.BIG_MULT
assert abs(g._paddle_radius(0)-rad)<1e-6 and abs(g.red.x-(hockey.ARENA_RIGHT-rad))<0.02, (g._paddle_radius(0), g.red.x)
# puck at 55px from big paddle gets hit; with normal paddle it doesn't
g=fresh_play(seed=5); g.red.x=600; g.blue.x=800; g.puck.x=600; g.puck.y=hockey.RED_LANE_Y+55.0; g.puck.vx=0; g.puck.vy=-180
ev0=g.ev[0]
for _ in range(1): g.update(D, ZERO_INPUT, ZERO_INPUT)
hit_base = g.ev[0] > ev0
assert not hit_base, ("unexpected base hit", g.puck.y)
g=fresh_play(seed=5); g.red.x=600; g.blue.x=800; g.buff_active[0]=[hockey.BUFF_BIG, 5.0]
g.puck.x=600; g.puck.y=hockey.RED_LANE_Y+55.0; g.puck.vx=0; g.puck.vy=-180
ev0=g.ev[0]
for _ in range(1): g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.ev[0] > ev0 and g.puck.vy>0, (g.ev[0], ev0, g.puck.vy, g.puck.y)
# expiry restores radius and legality
g.buff_active[0]=[hockey.BUFF_BIG, 0.02]
for _ in range(4): g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.buff_active[0] is None and abs(g._paddle_radius(0)-hockey.PADDLE_R)<1e-6
assert hockey.ARENA_LEFT+hockey.PADDLE_R-0.01 <= g.red.x <= hockey.ARENA_RIGHT-hockey.PADDLE_R+0.01, g.red.x
print("big effect ok")

# 5. Tini: shrinks opponent, combines with Big, expires, replaced on new collect
g=fresh_play(seed=6); g.red.x=600; g.blue.x=800
g.buff_active[1]=[hockey.BUFF_TINI, 5.0]
g.update(D, ZERO_INPUT, ZERO_INPUT)
assert abs(g._paddle_radius(0)-hockey.PADDLE_R*hockey.TINI_MULT)<1e-6 and abs(g._paddle_radius(1)-hockey.PADDLE_R)<1e-6
# Big + rival Tini multiplicative
g.buff_active[0]=[hockey.BUFF_BIG, 5.0]
g.update(D, ZERO_INPUT, ZERO_INPUT)
assert abs(g._paddle_radius(0)-hockey.PADDLE_R*hockey.BIG_MULT*hockey.TINI_MULT)<1e-6
# Tini expires -> Big alone
g.buff_active[1]=[hockey.BUFF_TINI, 0.02]
for _ in range(4): g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.buff_active[1] is None and abs(g._paddle_radius(0)-hockey.PADDLE_R*hockey.BIG_MULT)<1e-6
# shrunk paddle leaves a gap at wall? it stays flush (x clamp expands)
g=fresh_play(seed=6); g.red.x=500; g.blue.x=880; g.buff_active[0]=[hockey.BUFF_TINI, 5.0]
g.buff_timers=[100,100]
for _ in range(90): g.update(D, ZERO_INPUT, InputState(right=True)); g.puck.x=640; g.puck.y=390; g.puck.vx=0; g.puck.vy=0
rblue=hockey.PADDLE_R*hockey.TINI_MULT
assert abs(g.blue.x-(hockey.ARENA_RIGHT-rblue))<0.05, (g.blue.x, rblue)
# collision reach shrinks: puck 40px from shrunk Blue should not be hit (base min 49)
g=fresh_play(seed=7); g.red.x=450; g.blue.x=700; g.buff_active[0]=[hockey.BUFF_TINI, 5.0]
g.puck.x=700; g.puck.y=hockey.BLUE_LANE_Y-40.0; g.puck.vx=0; g.puck.vy=120
ev0=g.ev[0]
for _ in range(1): g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.ev[0]==ev0, (g.ev[0], ev0, g.puck.y)
# same distance without Tini: normal deflctor does hit
g=fresh_play(seed=7); g.red.x=450; g.blue.x=700
g.puck.x=700; g.puck.y=hockey.BLUE_LANE_Y-40.0; g.puck.vx=0; g.puck.vy=120
ev0=g.ev[0]
for _ in range(1): g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.ev[0]>ev0, (g.ev[0], ev0, g.puck.y)
# replacing active buff with a new collected buff
g=fresh_play(seed=8); g.red.x=600; g.blue.x=800
g.buff_active[0]=[hockey.BUFF_FAST, 3.0]
g.field_buffs=[FieldBuff(0, hockey.BUFF_BIG, 600.0, hockey.RED_LANE_Y-36.0, 7.0, 1.0)]
for _ in range(3): g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.buff_held[0]==hockey.BUFF_BIG and g.buff_active[0][0]==hockey.BUFF_FAST
assert g.activate_buff(0) and g.buff_active[0][0]==hockey.BUFF_BIG and g.buff_active[0][1]>19.8
# collecting TINI by red and activating it makes blue small immediately
g=fresh_play(seed=8); g.red.x=600; g.blue.x=800
g.field_buffs=[FieldBuff(0, hockey.BUFF_TINI, 600.0, hockey.RED_LANE_Y-36.0, 7.0, 1.0)]
for _ in range(3): g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.buff_held[0]==hockey.BUFF_TINI
assert g.activate_buff(0) and g.buff_active[0][0]==hockey.BUFF_TINI
assert abs(g._paddle_radius(1)-hockey.PADDLE_R*hockey.TINI_MULT)<1e-6
print("tini/replace effects ok")

# 6. Pause freezes buff timers and field squares
g=fresh_play(seed=9); g.red.x=600; g.blue.x=800
g.buff_active[0]=[hockey.BUFF_FAST, 5.0]
g.field_buffs=[FieldBuff(0, hockey.BUFF_BIG, 400.0, hockey.ARENA_TOP+30.0, 5.0, 1.0)]
g.buff_timers=[2.0, 2.0]
g.set_paused(True)
for _ in range(60): g.update(D, InputState(right=True, charge=True), InputState(left=True, charge=True))
assert g.buff_active[0][1]==5.0 and g.field_buffs[0].ttl==5.0 and g.field_buffs[0].age==1.0 and g.buff_timers==[2.0,2.0]
g.set_paused(False); g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.buff_active[0][1] < 5.0 and g.field_buffs[0].ttl < 5.0
print("pause freeze ok")

# 7. Goal clears buffs immediately; next round resets timers
g=fresh_play(seed=10); g.red.x=600; g.blue.x=800; g.score=[0,0]
g.buff_active=[[hockey.BUFF_FAST,5.0],[hockey.BUFF_BIG,5.0]]
g.field_buffs=[FieldBuff(0, hockey.BUFF_BIG, 450.0, hockey.ARENA_TOP+30.0, 5.0, 1.0)]
g.puck.x=640; g.puck.y=hockey.ARENA_BOTTOM-20; g.puck.vx=0; g.puck.vy=700
for _ in range(8): g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.phase=="goal" and g.score==[1,0]
assert g.field_buffs==[]
# Goal pause keeps the existing active buffs (so Long's goal width stays steady)
assert g.buff_active[0] is not None and g.buff_active[0][0]==hockey.BUFF_FAST
assert g.buff_active[1] is not None and g.buff_active[1][0]==hockey.BUFF_BIG
snap=g.snapshot(); assert snap["buffs_active"][0][0]==hockey.BUFF_FAST and snap["buffs_active"][1][0]==hockey.BUFF_BIG and snap["buffs_field"]==[]
for _ in range(20):
    g.update(D, ZERO_INPUT, ZERO_INPUT)
    assert g.field_buffs==[] and g.buff_active[0] is not None and g.buff_active[1] is not None
# Countdown resets active buffs, field and timers
while g.phase!="play":
    g.update(D, ZERO_INPUT, ZERO_INPUT)
    if g.phase=="countdown":
        assert g.field_buffs==[] and g.buff_active==[None,None]
assert g.buff_active==[None,None]
assert all(9.9 < t <= 60.0 for t in g.buff_timers), g.buff_timers
print("goal pause keeps active; face-off resets ok")

# 8. Snapshot shape roundtrip
import json
s=json.loads(json.dumps(g.snapshot()))
assert len(s["ev"])==7 and len(s["buffs_active"])==2 and isinstance(s["buffs_field"],list)
assert len(s["buffs_active"][0])==2
g.field_buffs=[FieldBuff(0, hockey.BUFF_FAST, 450.0, hockey.ARENA_TOP+30.0, 5.0, 1.0)]
s=g.snapshot(); assert len(s["buffs_field"][0])==6 and s["buffs_field"][0][:2]==[0,0]
print("snapshot buffs ok")

# 9. Full natural spawn + move collection for both players, all kinds via forced spawn
for team, p_attr, lane in ((0,"red",hockey.RED_LANE_Y),(1,"blue",hockey.BLUE_LANE_Y)):
    g=fresh_play(seed=12+team)
    p=g.red if team==0 else g.blue
    for kind in range(hockey.BUFF_COUNT):
        g.buff_active=[None,None]; g.buff_held=[-1,-1]; g.field_buffs=[]; g.buff_timers=[100,100]
        x_target=420.0 if team==0 else 860.0
        off=33.0
        by=hockey.ARENA_TOP+off if team==0 else hockey.ARENA_BOTTOM-off
        g.field_buffs=[FieldBuff(team, kind, x_target, by, 7.0, 1.0)]
        # move horizontally toward target until collected
        for _ in range(200):
            inp=InputState(left=p.x>x_target+3, right=p.x<x_target-3, charge=False)
            if team==0: g.update(D, inp, ZERO_INPUT)
            else: g.update(D, ZERO_INPUT, inp)
            if g.buff_held[team] >= 0: break
            # keep puck out of the way
            g.puck.x=640; g.puck.y=390; g.puck.vx=0; g.puck.vy=0
        assert g.buff_held[team]==kind and g.activate_buff(team), (team,kind,g.buff_held,g.buff_active,g.field_buffs,p.x)
        assert g.buff_active[team][0]==kind
        assert not g.field_buffs
        # don't let puck score while testing
        g.score=[0,0]; g.phase="play"; g.timer=0
    print("natural collect team", team, "all kinds ok")
print("ALL BUFF TESTS PASSED")
