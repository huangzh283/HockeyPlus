import os, sys, math
os.environ["SDL_VIDEODRIVER"] = "dummy"; os.environ["SDL_AUDIODRIVER"] = "dummy"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pygame; pygame.init()
from hockey import *

def ok(c, m):
    if not c: raise AssertionError('FAIL ' + m)
    print('ok', m)

def fresh(seed=5):
    g = GameState(7, seed)
    g.phase = "play"; g.timer = 0.0; g.serve_to = 0; g.stall_t = 0.0
    g.field_buffs = []; g.field_debuffs = []; g.buff_next_kind = [-1, -1]; g.buff_timers = [999.0, 999.0]
    g.buff_held = [-1, -1]; g.buff_active = [None, None]
    g.debuff_timers = [999.0, 999.0]; g.fog_timer = 999.0; g.fog_time = 0.0
    g.puck.x = CENTER_X; g.puck.y = CENTER_Y; g.puck.vx = 0.0; g.puck.vy = 0.0
    g.red.x = 500.0; g.blue.x = 800.0; g.red.charge = 0.0; g.blue.charge = 0.0
    g.red.prev_c = False; g.blue.prev_c = False; g.puck_last_toucher = -1
    return g

# Config
ok(BUFF_COUNT == 9 and BUFF_ANTIDOTE == 8 and BUFF_NAMES[8] == "ANTIDOTE", 'antidote kind/name')
ok(BUFF_INTERVALS[8] == 30.0 and BUFF_DURATIONS[8] == 15.0, 'antidote 30s spawn gap, 15s duration')
ok(BUFF_COLORS[8] == ANTIDOTE_TEAL and BUFF_BADGE_LETTERS[8] == 'A', 'antidote teal/letter')

# Spawn delay scheduling picks 30s for antidote
g = fresh(1); g.buff_next_kind[0] = -1; g.buff_timers[0] = 0.0
g._schedule_next_buff(0); g.buff_last_kind[0] = BUFF_ANTIDOTE - 1
# deterministic: force random to pick antidote index
class FixedRng:
    def randrange(self, n): return BUFF_ANTIDOTE if n == BUFF_COUNT else 0
    def choice(self, seq): return seq[0]
old_rng = g.rng; g.rng = FixedRng(); g._schedule_next_buff(0); g.rng = old_rng
ok(g.buff_next_kind[0] == BUFF_ANTIDOTE and g.buff_timers[0] == 30.0, 'antidote scheduled after 30s')

# Activate and duration 15s
g = fresh(2); g.buff_held[0] = BUFF_ANTIDOTE; ok(g.activate_buff(0), 'activate antidote')
ok(g.buff_active[0][0] == BUFF_ANTIDOTE and abs(g.buff_active[0][1] - 15.0) < 1e-9, 'antidote 15s')
for _ in range(14 * 10): g._update_buffs(0.1)
ok(g.buff_active[0] is not None and 0 < g.buff_active[0][1] < 1.2, 'antidote still active at 14s')
for _ in range(15): g._update_buffs(0.1)
ok(g.buff_active[0] is None, 'antidote expires after 15s')

# Tini blocked
g = fresh(3); g.buff_active = [[BUFF_ANTIDOTE, 12.0], [BUFF_TINI, 8.0]]
ok(abs(paddle_radius_for(g.buff_active, 0) - PADDLE_R) < 1e-9, 'antidote blocks Tini')
g.buff_active[0][1] = 0.0
ok(abs(paddle_radius_for(g.buff_active, 0) - PADDLE_R * TINI_MULT) < 1e-9, 'Tini applies once antidote is gone')

# Slow blocked
def move(active):
    g = fresh(4); g.buff_active = active; g.blue.x = 900.0; g.red.x = 380.0
    for _ in range(60):
        g.update(1/60, ZERO_INPUT, InputState(left=True)); g.puck.x = CENTER_X; g.puck.y = CENTER_Y; g.puck.vx = 0; g.puck.vy = 0
    return 900.0 - g.blue.x
normal = move([None, None]); slowed = move([[BUFF_SLOW, 8.0], None]); blocked = move([[BUFF_SLOW, 8.0], [BUFF_ANTIDOTE, 12.0]])
ok(abs(slowed / normal - 0.5) < 0.08, 'Slow active without antidote')
ok(abs(blocked / normal - 1.0) < 0.08, f'antidote blocks Slow ({blocked:.1f} vs {normal:.1f})')

# Disarm blocked + antidote clears existing Disarm
g = fresh(5); g.buff_active = [[BUFF_ANTIDOTE, 12.0], [BUFF_DISARM, 8.0]]
g.blue.x = 600.0; g.red.x = 380.0
g.field_buffs = [FieldBuff(1, BUFF_FAST, 600.0, BLUE_LANE_Y - 38.0, 5.0, 1.0)]
for _ in range(3):
    g.blue.x = 600.0; g.puck.x = CENTER_X; g.puck.y = CENTER_Y; g.puck.vx = 0; g.puck.vy = 0
    g.update(1/60, ZERO_INPUT, ZERO_INPUT)
ok(g.buff_held[1] == BUFF_FAST, 'antidote lets player collect buffs despite rival Disarm')
g = fresh(6); g.buff_active = [[BUFF_ANTIDOTE, 12.0], None]
g.red.x = 380.0; g.blue.x = 600.0
g.field_buffs = [FieldBuff(1, BUFF_FAST, 600.0, BLUE_LANE_Y - 38.0, 5.0, 1.0)]
g.puck_last_toucher = 1; g.puck.x = 600.0; g.puck.y = BLUE_LANE_Y - 38.0; g.puck.vx = 0; g.puck.vy = 0
g.update(1/60, ZERO_INPUT, ZERO_INPUT)
ok(g.buff_held[1] == BUFF_FAST, 'antidote lets puck-collected buff through Disarm')

# Long blocked for protected goal: RED (team 0) holds Long, BLUE (team 1) holds Antidote
ok(state_goal_half({"buffs_active": [[BUFF_LONG, 8.0], [BUFF_ANTIDOTE, 12.0]]}, 1) == BASE_GOAL_HALF, 'antidote blocks rival Long')
ok(state_goal_half({"buffs_active": [[BUFF_LONG, 8.0], [None, 0.0]]}, 1) == BASE_GOAL_HALF * LONG_GOAL_MULT, 'Long applies once antidote is gone')
# Unprotected goal still uses normal base width
ok(state_goal_half({"buffs_active": [[BUFF_LONG, 8.0], [BUFF_ANTIDOTE, 12.0]]}, 0) == BASE_GOAL_HALF, 'other goal unchanged')

# Bomb is NOT blocked
g = fresh(7); g.buff_active = [[BUFF_ANTIDOTE, 12.0], None]
g.red.x = 640.0
ry = paddle_y(0, 0, 0)
g.field_debuffs = [FieldBuff(0, -1, 640.0, ry, 5.0, 1.0)]
g.update(1/60, ZERO_INPUT, ZERO_INPUT)
ok(g.phase == "explode" and g.explode_team == 0, 'antidote does NOT block the black bomb')
ok(g.score == [0, 0], 'no score yet during explosion')
for _ in range(200):
    g.update(1/60, ZERO_INPUT, ZERO_INPUT)
    if g.phase == "goal": break
ok(g.phase == "goal" and g.score == [0, 1] and g.black_ufo[0], 'bomb still costs the round: ' + str((g.phase, g.score, g.black_ufo)))

# Fog is visual; helper should report blocking for protected player
ok(is_debuff_blocked([[BUFF_ANTIDOTE, 12.0], None], 0) and not is_debuff_blocked([[BUFF_ANTIDOTE, 12.0], None], 1), 'fog block helper per team')
print('PY ANTIDOTE ENGINE TESTS PASSED')
