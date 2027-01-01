import os, sys, math
os.environ["SDL_VIDEODRIVER"] = "dummy"; os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pygame; pygame.init()
from hockey import *
def ok(c, m):
    if not c: raise AssertionError('FAIL ' + m)
    print('ok', m)
ok(BUFF_COUNT == 9 and BUFF_NAMES[7] == 'STICK' and BUFF_INTERVALS[7] == 60.0 and BUFF_DURATIONS[7] == 10.0, 'stick config')
ok(BUFF_COLORS[7] == STICK_BROWN and BUFF_BADGE_LETTERS[7] == 'K', 'stick colour/letter')
ok(FOG_INTERVAL == 50.0 and FOG_DURATION == 5.0, 'fog config')
def fresh(seed=5):
    g = GameState(7, seed)
    g.phase = 'play'; g.timer = 0.0; g.serve_to = 0; g.stall_t = 0.0
    g.field_buffs = []; g.field_debuffs = []; g.buff_next_kind = [-1, -1]; g.buff_timers = [999.0, 999.0]
    g.debuff_timers = [999.0, 999.0]; g.fog_timer = 999.0; g.fog_time = 0.0
    g.puck.x = CENTER_X; g.puck.y = CENTER_Y; g.puck.vx = 0.0; g.puck.vy = 0.0
    g.red.x = 500.0; g.blue.x = 800.0; g.red.charge = 0.0; g.blue.charge = 0.0
    g.red.prev_c = False; g.blue.prev_c = False; g.puck_last_toucher = -1
    return g
ry = paddle_y(0, 0, 0); by = paddle_y(1, 0, 0)
g = fresh(); g.buff_held[0] = BUFF_STICK; g.activate_buff(0)
ok(g.buff_active[0][0] == BUFF_STICK and abs(g.buff_active[0][1] - 10) < 1e-9, 'stick duration 10')
g.puck.x = g.red.x + 36 + 8; g.puck.y = ry
g.update(1/120, ZERO_INPUT, ZERO_INPUT)
ok(g.puck_stuck == 0, 'puck sticks red side')
ok(abs(math.hypot(g.puck.x - g.red.x, g.puck.y - ry) - (36 + PUCK_R)) < 0.2, 'offset on edge')
dx0, dy0 = g.puck.x - g.red.x, g.puck.y - ry
g.update(0.1, InputState(True, False, False), ZERO_INPUT)
ok(g.puck_stuck == 0 and g.red.x < 500, 'puck carried')
ok(abs((g.puck.x - g.red.x) - dx0) < 0.1 and abs((g.puck.y - ry) - dy0) < 0.01, 'offset preserved')
g.update(1/120, InputState(False, False, True), ZERO_INPUT)
ok(g.puck_stuck == -1, 'press launches')
ok(g.puck.vy > 500 and abs(math.hypot(g.puck.vx, g.puck.vy) - STICK_LAUNCH_SPEED) < 8, 'red launches forward')
ok(g.buff_active[0] is not None and g.buff_active[0][0] == BUFF_STICK, 'buff stays active')
g2 = fresh(7); g2.buff_held[1] = BUFF_STICK; g2.activate_buff(1)
g2.puck.x = g2.blue.x - 40; g2.puck.y = by
g2.update(1/120, ZERO_INPUT, ZERO_INPUT); ok(g2.puck_stuck == 1, 'blue sticks')
g2.update(1/120, ZERO_INPUT, InputState(False, False, True))
ok(g2.puck.vy < -500 and g2.puck.vx < 0, 'blue launches forward left')
g3 = fresh(9); g3.buff_active[0] = [BUFF_STICK, 0.05]; g3.puck.x = g3.red.x + 36 + 8; g3.puck.y = ry
g3.update(1/120, ZERO_INPUT, ZERO_INPUT); ok(g3.puck_stuck == 0, 'stuck before expire')
for _ in range(4): g3.update(0.05, ZERO_INPUT, ZERO_INPUT)
ok(g3.buff_active[0] is None and g3.puck_stuck == -1, 'expire releases')
g4 = fresh(11); g4.puck.x = g4.red.x + 36 + 8; g4.puck.y = ry
g4.update(1/120, ZERO_INPUT, ZERO_INPUT); ok(g4.puck_stuck == -1, 'no stick without buff')
ok(buff_expiring([[0, 2.9], [-1, 0]], 0) and not buff_expiring([[0, 3.0], [-1, 0]], 0)
   and not buff_expiring([[0, 0.0], [-1, 0]], 0) and not buff_expiring([[-1, 0], [-1, 0]], 0), 'buffExpiring <3s')
g5 = fresh(13); g5.fog_timer = 0.02; g5.update(0.03, ZERO_INPUT, ZERO_INPUT)
ok(g5.fog_time > 4.9 and g5.snapshot()['fog_time'] > 4.9, 'fog starts')
for _ in range(120): g5.update(0.05, ZERO_INPUT, ZERO_INPUT)
ok(g5.fog_time == 0.0, 'fog lasts 5s then expires')
ok(43.5 < g5.fog_timer < 44.5, 'next fog timer')
g6 = fresh(15); g6.fog_timer = 0.01; g6.update(0.02, ZERO_INPUT, ZERO_INPUT)
ok(g6.fog_time > 4.9 and abs(g6.fog_timer - (50 - 0.02)) < 0.02, 'fog resets +50s')
g7 = fresh(17); g7.buff_active[0] = [BUFF_STICK, 9.0]; g7.puck.x = g7.red.x + 36 + 8; g7.puck.y = ry
g7.update(1/120, ZERO_INPUT, ZERO_INPUT); ok(g7.snapshot()['puck_stuck'] == 0, 'snapshot puck_stuck')
print('PY STICK/FOG ENGINE TESTS PASSED')
