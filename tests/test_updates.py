import os, sys, math
os.environ["SDL_VIDEODRIVER"] = "dummy"; os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import hockey
from hockey import *
D = 1 / 60

def fresh(seed=1):
    g = GameState(7, seed)
    for _ in range(200):
        g.update(D, ZERO_INPUT, ZERO_INPUT)
        if g.phase == "play": break
    assert g.phase == "play"
    g.field_buffs = []; g.buff_active = [None, None]; g.buff_timers = [100.0, 100.0]
    g.puck.x = CENTER_X; g.puck.y = CENTER_Y; g.puck.vx = 0; g.puck.vy = 0
    return g

def clearp(g):
    g.puck.x = CENTER_X; g.puck.y = CENTER_Y; g.puck.vx = 0; g.puck.vy = 0

# Buff lifetime: solid 3 s, blinking final 2 s, vanish at 5 s total.
assert hockey.BUFF_LIFETIME == 5.0 and hockey.BUFF_BLINK_TIME == 2.0
g = fresh(11)
g.red.x = 900.0; g.blue.x = 380.0
g._spawn_buff(0)
assert len(g.field_buffs) == 1 and g.field_buffs[0].ttl == hockey.BUFF_LIFETIME
for _ in range(180):
    clearp(g); g.update(D, ZERO_INPUT, ZERO_INPUT)
assert len(g.field_buffs) == 1, "still present after 3s"
assert abs(g.field_buffs[0].ttl - hockey.BUFF_BLINK_TIME) < 1e-6, g.field_buffs[0].ttl
for _ in range(121):
    clearp(g); g.update(D, ZERO_INPUT, ZERO_INPUT)
assert len(g.field_buffs) == 0, "vanished after 5s total"
assert g.buff_next_kind[0] >= 0 and abs(g.buff_timers[0] - hockey.BUFF_INTERVALS[g.buff_next_kind[0]]) < 0.05
print("buff lifetime 3s solid + 2s blink window ok")

# Last-toucher claim: Blue hits -> Blue; Red hits -> Red.
g = fresh(2); g.red.x = 600; g.blue.x = 600
g.puck.x = 600; g.puck.y = BLUE_LANE_Y - 60; g.puck.vx = 0; g.puck.vy = 300
for _ in range(10):
    g.update(D, ZERO_INPUT, ZERO_INPUT)
    if g.puck_last_toucher == 1: break
assert g.puck_last_toucher == 1, "blue hit sets blue claim"
s = g.snapshot(); assert s["puck_last_toucher"] == 1 and "puck_first_toucher" not in s
g.field_buffs = [FieldBuff(0, BUFF_FAST, g.puck.x, g.puck.y, 5.0, 1.0)]
g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.buff_held[1] == BUFF_FAST and g.buff_active[1] is None and g.buff_active[0] is None, (g.buff_held, g.buff_active)
assert g.activate_buff(1) and g.buff_active[1][0] == BUFF_FAST and g.buff_held[1] == -1, (g.buff_held, g.buff_active)
print("blue last toucher stores red-owned square ok")

g.puck.x = 600; g.puck.y = RED_LANE_Y + 60; g.puck.vx = 0; g.puck.vy = -300
for _ in range(10):
    g.update(D, ZERO_INPUT, ZERO_INPUT)
    if g.puck_last_toucher == 0: break
assert g.puck_last_toucher == 0, "red hit flips claim to red"
g.field_buffs = [FieldBuff(1, BUFF_TINI, g.puck.x, g.puck.y, 5.0, 1.0)]
g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.buff_held[0] == BUFF_TINI and g.buff_active[0] is None and g.buff_active[1][0] == BUFF_FAST, (g.buff_held, g.buff_active)
assert g.activate_buff(0) and g.buff_active[0][0] == BUFF_TINI and g.buff_active[1][0] == BUFF_FAST, g.buff_active
assert g.snapshot()["puck_last_toucher"] == 0
print("red last toucher stores blue-owned square ok")

# Pulse flips the claim as well
g.red.x = 600; g.blue.x = 600; g.puck.x = 600; g.puck.y = RED_LANE_Y + 80
g.puck.vx = 0; g.puck.vy = 0; g.puck_last_toucher = 1
for _ in range(36): g.update(D, InputState(charge=True), ZERO_INPUT)
g.update(D, ZERO_INPUT, ZERO_INPUT)
assert g.puck_last_toucher == 0, g.puck_last_toucher
print("pulse flips claim ok")
print("ALL PYTHON UPDATES TESTS PASSED")
