#!/usr/bin/env python3
"""HOCKEY+ — orbital air hockey for two players on a LAN.

Run ``python hockey.py`` for the menu, or use the launchers:
    python lan_host.py [--port 50007]
    python lan_join.py [HOST[:PORT]]      (no address opens the Join screen)

Browser edition: run ``python web_server.py`` and open http://127.0.0.1:8080/.
Solo desktop play: choose "PLAY VS CPU" on the main menu (Easy / Normal / Hard).

Host is RED, joiner is BLUE.  In a LAN match each player's point of view puts
their own deflector at the bottom of the screen.  Both LAN players use A/D or
the arrow keys to slide, and hold/release SPACE to charge a gravity pulse.

Coloured squares (Fast = green, Tini = purple, Big = orange) surface at random
on each player's own bottom side; touch one with your deflector to collect it.
In local 2-player mode, Red is at the top and Blue at the bottom, and Blue
charges with Right Shift or Enter instead.
"""

from __future__ import annotations

import argparse
import array
import json
import math
import os
import random
import select
import socket
import struct
import sys
import time
from collections import deque

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame

try:
    from OpenGL import GL, GLU
    _HAS_OPENGLOPEN = True
except ImportError:
    _HAS_OPENGLOPEN = False

import settings_store

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

WIDTH, HEIGHT = 1280, 720
FPS = 60
GAME_TITLE = "HOCKEY+"
WIN_SCORE = 7
PROTO_VERSION = 1
DEFAULT_PORT = 50007
DISCOVERY_PORT = 50008

# Arena geometry (logical pixels)
ARENA_LEFT = 342
ARENA_TOP = 92
ARENA_W = 596
ARENA_H = 596
ARENA_RIGHT = ARENA_LEFT + ARENA_W          # 938
ARENA_BOTTOM = ARENA_TOP + ARENA_H          # 688
CENTER_X = ARENA_LEFT + ARENA_W / 2.0       # 640
CENTER_Y = ARENA_TOP + ARENA_H / 2.0        # 390
RAIL_W = 30

GOAL_W = 176
BASE_GOAL_HALF = GOAL_W / 2.0
GOAL_L = CENTER_X - BASE_GOAL_HALF          # 552
GOAL_R = CENTER_X + BASE_GOAL_HALF          # 728
POCKET_DEPTH = 24

PUCK_R = 13.0
PADDLE_R = 36.0
POST_R = 7.0
RED_LANE_Y = ARENA_TOP + 64.0               # 156
BLUE_LANE_Y = ARENA_BOTTOM - 64.0           # 624
PADDLE_MIN_X = ARENA_LEFT + PADDLE_R          # 378 (flush with the barrier)
PADDLE_MAX_X = ARENA_RIGHT - PADDLE_R         # 902
RED_START_X = CENTER_X - 132.0              # 508
BLUE_START_X = CENTER_X + 132.0             # 772

PADDLE_SPEED = 520.0
CHARGE_TIME = 1.10
CHARGE_SLOW = 0.52
PULSE_R = 100.0
PULSE_BONUS = 38.0
PULSE_TIME = 0.42
LUNGE_TIME = 0.24
PULSE_SPEED_BASE = 760.0
PULSE_SPEED_BONUS = 520.0
PUCK_MAX_SPEED = 1300.0
PUCK_SERVE_SPEED = 430.0
PUCK_RESTITUTION = 0.96
WALL_RESTITUTION = 0.97
PUCK_FRICTION = 0.22
COUNTDOWN_TIME = 2.40
GOAL_PAUSE = 1.35
STALL_LIMIT = 1.35

# Buffs: collectible squares that surface on each player's own bottom side.
BUFF_FAST, BUFF_TINI, BUFF_BIG, BUFF_FIELD, BUFF_DISARM, BUFF_LONG, BUFF_SLOW, BUFF_STICK, BUFF_ANTIDOTE = range(9)
BUFF_COUNT = 9
BUFF_SIZE = 32.0
BUFF_HALF = BUFF_SIZE / 2.0
# Per-buff balance table (seconds): spawn delay per kind and active effect time.
BUFF_INTERVALS = (10.0, 20.0, 15.0, 30.0, 45.0, 35.0, 30.0, 60.0, 30.0)
BUFF_DURATIONS = (20.0, 10.0, 20.0, 10.0, 10.0, 10.0, 10.0, 10.0, 15.0)
# A waiting square stays solid for 3 s, blinks for its final 2 s, then vanishes.
BUFF_LIFETIME = 5.0
BUFF_BLINK_TIME = 2.0
# Black bomb hazards appear on each player's side every 40 seconds of play.
DEBUFF_INTERVAL = 40.0
DEBUFF_LIFETIME = 5.0
FOG_INTERVAL = 50.0
FOG_DURATION = 5.0
STICK_LAUNCH_SPEED = 980.0
BUFF_BLINK_WARN = 3.0
# Bomb sequence: 2 s gray cloud reveals the blackened UFO, then a 1 s buffer
# before the round result (goal) is applied.
EXPLODE_CLOUD_TIME = 2.0
EXPLODE_BUFFER_TIME = 1.0
EXPLODE_TOTAL = EXPLODE_CLOUD_TIME + EXPLODE_BUFFER_TIME
BUFF_X_MARGIN = 46.0
BUFF_EDGE_OFFSET = (25.0, 41.0)
FAST_MULT = 1.55
BIG_MULT = 1.38
TINI_MULT = 0.64
LONG_GOAL_MULT = 1.5
SLOW_MULT = 0.5
FIELD_OFFSET = 34.0
FIELD_MARGIN = 18.0

POSTS = (
    (GOAL_L, ARENA_TOP), (GOAL_R, ARENA_TOP),
    (GOAL_L, ARENA_BOTTOM), (GOAL_R, ARENA_BOTTOM),
)

# Palette
BG_BLACK = (2, 3, 8)
STAR_YELLOW = (255, 224, 102)
STAR_PALE = (255, 240, 170)
STAR_GOLD = (250, 202, 62)

RED = (255, 58, 90)
RED_BRIGHT = (255, 130, 148)
RED_DARK = (112, 18, 42)
RED_DEEP = (54, 8, 22)
BLUE = (54, 150, 255)
BLUE_BRIGHT = (142, 208, 255)
BLUE_DARK = (16, 52, 136)
BLUE_DEEP = (6, 20, 56)
PUCK_YELLOW = (255, 220, 62)
PUCK_BRIGHT = (255, 244, 160)
PUCK_DARK = (150, 104, 14)
INK = (226, 236, 255)
DIM = (128, 146, 180)
FAINT = (72, 88, 122)
PANEL = (10, 15, 30)
PANEL_LIGHT = (16, 24, 46)
BORDER = (42, 60, 102)
BOLT_BLUE = (52, 162, 255)
BOLT_BRIGHT = (176, 228, 255)
BOLT_DARK = (8, 38, 92)

GREEN = (64, 236, 140)
GREEN_BRIGHT = (186, 255, 214)
GREEN_DARK = (8, 78, 46)
PURPLE = (178, 104, 255)
PURPLE_BRIGHT = (224, 194, 255)
PURPLE_DARK = (54, 22, 102)
ORANGE = (255, 158, 60)
ORANGE_BRIGHT = (255, 218, 154)
ORANGE_DARK = (106, 48, 12)
BUFF_YELLOW = (255, 225, 74)
BUFF_YELLOW_BRIGHT = (255, 246, 194)
BUFF_YELLOW_DARK = (106, 82, 8)
FIELD_BLUE = (58, 168, 255)
FIELD_BLUE_BRIGHT = (184, 228, 255)
FIELD_BLUE_DARK = (8, 44, 92)
DISARM_RED = (255, 77, 94)
DISARM_RED_BRIGHT = (255, 192, 200)
DISARM_RED_DARK = (92, 12, 24)
SLOW_PINK = (255, 110, 199)
SLOW_PINK_BRIGHT = (255, 208, 236)
SLOW_PINK_DARK = (92, 22, 70)
STICK_BROWN = (181, 118, 63)
STICK_BROWN_BRIGHT = (255, 214, 170)
STICK_BROWN_DARK = (74, 42, 18)
ANTIDOTE_TEAL = (57, 230, 208)
ANTIDOTE_TEAL_BRIGHT = (194, 255, 246)
ANTIDOTE_TEAL_DARK = (10, 74, 68)
BUFF_NAMES = ("FAST", "TINI", "BIG", "FIELD", "DISARM", "LONG", "SLOW", "STICK", "ANTIDOTE")
BUFF_COLORS = (GREEN, PURPLE, ORANGE, FIELD_BLUE, DISARM_RED, BUFF_YELLOW, SLOW_PINK, STICK_BROWN, ANTIDOTE_TEAL)
BUFF_BRIGHT = (GREEN_BRIGHT, PURPLE_BRIGHT, ORANGE_BRIGHT, FIELD_BLUE_BRIGHT,
               DISARM_RED_BRIGHT, BUFF_YELLOW_BRIGHT, SLOW_PINK_BRIGHT, STICK_BROWN_BRIGHT, ANTIDOTE_TEAL_BRIGHT)
BUFF_DARK = (GREEN_DARK, PURPLE_DARK, ORANGE_DARK, FIELD_BLUE_DARK,
             DISARM_RED_DARK, BUFF_YELLOW_DARK, SLOW_PINK_DARK, STICK_BROWN_DARK, ANTIDOTE_TEAL_DARK)
BUFF_BADGE_LETTERS = ("F", "T", "B", "O", "X", "L", "S", "K", "A")

MODE_LABEL = {"local": "LOCAL 2P", "host": "LAN · HOST", "client": "LAN · CLIENT", "cpu": "SOLO VS CPU"}


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def clamp(value, low, high):
    return low if value < low else high if value > high else value


def ease_out_cubic(t):
    t = clamp(t, 0.0, 1.0)
    return 1.0 - (1.0 - t) ** 3


def ease_out_back(t):
    t = clamp(t, 0.0, 1.0)
    c1 = 1.70158
    c3 = c1 + 1.0
    return 1.0 + c3 * (t - 1.0) ** 3 + c1 * (t - 1.0) ** 2


def lerp_color(a, b, t):
    t = clamp(t, 0.0, 1.0)
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def team_rgb(team):
    return RED if team == 0 else BLUE


def has_antidote(active, team):
    return active_kind(active, team) == BUFF_ANTIDOTE


def is_debuff_blocked(active, team):
    return has_antidote(active, team)


def radius_multiplier(active, team):
    """Deflector size multiplier from active buffs ([kind, time_left] or None)."""
    mult = 1.0
    if active:
        own = active[team] if team < len(active) else None
        if own is not None and own[0] == BUFF_BIG:
            mult *= BIG_MULT
        other = active[1 - team] if (1 - team) < len(active) else None
        if (other is not None and other[0] == BUFF_TINI
                and not is_debuff_blocked(active, team)):
            mult *= TINI_MULT
    return mult


def paddle_radius_for(active, team):
    return PADDLE_R * radius_multiplier(active, team)


def goal_half_width(active, goal_team):
    """Half-width of the goal defended by `goal_team` (0 = top, 1 = bottom).

    A Long buff held by that goal's opponent widens it by LONG_GOAL_MULT.
    """
    half = BASE_GOAL_HALF
    if active and (1 - goal_team) < len(active):
        attacker = active[1 - goal_team]
        if (attacker is not None and attacker[0] == BUFF_LONG and (len(attacker) < 2 or attacker[1] > 0.0)
                and not is_debuff_blocked(active, goal_team)):
            half *= LONG_GOAL_MULT
    return half


def state_goal_half(state, goal_team):
    return goal_half_width(state.get("buffs_active"), goal_team)


def state_paddle_radius(state, team):
    return paddle_radius_for(state.get("buffs_active"), team)


def active_kind(active, team):
    """Return the active buff kind for `team`, or -1."""
    if not active or team >= len(active):
        return -1
    own = active[team]
    if own is None or len(own) < 1:
        return -1
    if len(own) > 1 and own[1] <= 0.0:
        return -1
    return int(own[0])


def buff_expiring(active, team):
    """True while a player's own active buff is in its final seconds."""
    if not active or team >= len(active):
        return False
    own = active[team]
    return bool(own is not None and len(own) >= 2 and 0.0 < own[1] < BUFF_BLINK_WARN)


def is_disarmed(active, team):
    """A Disarm buff held by the opponent blocks this player from obtaining buffs."""
    if is_debuff_blocked(active, team):
        return False
    return active_kind(active, 1 - team) == BUFF_DISARM


def is_slowed(active, team):
    """A Slow buff held by the opponent halves this player's movement speed."""
    if is_debuff_blocked(active, team):
        return False
    return active_kind(active, 1 - team) == BUFF_SLOW


def field_active(active, goal_team):
    """A Field buff protects the holder's own goal (goal_team == holder)."""
    return active_kind(active, goal_team) == BUFF_FIELD


def paddle_offset(lunge_t, lunge_power):
    """Forward lunge displacement toward the centre line (always positive)."""
    if lunge_t <= 0.0 or lunge_power <= 0.0:
        return 0.0
    elapsed = clamp(1.0 - lunge_t / LUNGE_TIME, 0.0, 1.0)
    return lunge_power * math.sin(math.pi * elapsed)


def paddle_y(team, lunge_t, lunge_power):
    off = paddle_offset(lunge_t, lunge_power)
    return RED_LANE_Y + off if team == 0 else BLUE_LANE_Y - off


def local_ip_addresses():
    """Best-effort list of this machine's LAN IPv4 addresses (primary first)."""
    found = []

    def add(ip):
        if ip and not ip.startswith("127.") and ip not in found:
            found.append(ip)

    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            probe.connect(("8.8.8.8", 80))
            add(probe.getsockname()[0])
        finally:
            probe.close()
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            add(info[4][0])
    except OSError:
        pass
    if not found:
        found.append("127.0.0.1")
    return found


def parse_address(text, default_port=DEFAULT_PORT):
    """Parse ``host``, ``host:port`` or ``[ipv6]:port`` into (host, port)."""
    text = (text or "").strip()
    if not text:
        raise ValueError("Enter a host address first.")
    text = text.split("://", 1)[-1].split("/", 1)[0]
    host, port = text, default_port
    if text.startswith("["):
        end = text.find("]")
        if end < 0:
            raise ValueError("Invalid address.")
        host = text[1:end]
        rest = text[end + 1:]
        if rest.startswith(":"):
            try:
                port = int(rest[1:])
            except ValueError:
                raise ValueError("Port must be a number (use HOST or HOST:PORT).")
    elif text.count(":") == 1:
        host, port_text = text.rsplit(":", 1)
        try:
            port = int(port_text)
        except ValueError:
            raise ValueError("Port must be a number (use HOST or HOST:PORT).")
    elif text.count(":") > 1:
        # Bare IPv6 address; no port.
        host = text
    if not host.strip():
        raise ValueError("Enter a host address first.")
    if not (1 <= port <= 65535):
        raise ValueError("Port must be between 1 and 65535.")
    return host.strip(), port


def short_hostname(limit=22):
    name = socket.gethostname() or "hockey-host"
    return name if len(name) <= limit else name[: limit - 1] + "…"


def copy_to_clipboard(text):
    """Copy text to the OS clipboard, using SDL2 when available (Tk fallback)."""
    import warnings
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            if hasattr(pygame.scrap, "put_text") and pygame.display.get_init():
                if not pygame.scrap.get_init():
                    pygame.scrap.init()
                pygame.scrap.put_text(str(text))
                pygame.event.pump()
                return True
    except Exception:
        pass
    try:
        import tkinter
        root = tkinter.Tk()
        root.withdraw()
        root.clipboard_clear()
        root.clipboard_append(str(text))
        root.update()
        root.destroy()
        return True
    except Exception:
        return False


def paste_from_clipboard():
    """Return text from the OS clipboard, or an empty string."""
    import warnings
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            if hasattr(pygame.scrap, "get_text") and pygame.display.get_init():
                if not pygame.scrap.get_init():
                    pygame.scrap.init()
                pygame.event.pump()
                text = pygame.scrap.get_text()
                if text:
                    return str(text)
    except Exception:
        pass
    try:
        import tkinter
        root = tkinter.Tk()
        root.withdraw()
        text = root.clipboard_get()
        root.destroy()
        return str(text)
    except Exception:
        return ""


# ---------------------------------------------------------------------------
# Game simulation (host-authoritative)
# ---------------------------------------------------------------------------

class InputState:
    __slots__ = ("left", "right", "charge")

    def __init__(self, left=False, right=False, charge=False):
        self.left = bool(left)
        self.right = bool(right)
        self.charge = bool(charge)

    def key(self):
        return (self.left, self.right, self.charge)


ZERO_INPUT = InputState()

# ---------------------------------------------------------------------------
# Solo CPU rival (mirrors web/js/ai.js so both editions feel the same)
# ---------------------------------------------------------------------------

CPU_LEVELS = {
    "easy": {
        "label": "EASY", "reaction": (0.31, 0.557), "noise": 70.0,
        "predict": (0.03, 0.098), "charge_chance": 0.06, "charge_range": 128.0,
        "hold": (0.156, 0.42), "hesitate": 0.3723, "buff_seek": 0.01,
    },
    "normal": {
        "label": "NORMAL", "reaction": (0.135, 0.225), "noise": 10.0,
        "predict": (0.283, 0.715), "charge_chance": 0.42, "charge_range": 160.0,
        "hold": (0.192, 0.753), "hesitate": 0.027, "buff_seek": 0.4,
    },
    "hard": {
        "label": "HARD", "reaction": (0.111, 0.146), "noise": 6.0,
        "predict": (0.418, 0.733), "charge_chance": 0.44, "charge_range": 177.0,
        "hold": (0.201, 0.707), "hesitate": 0.03, "buff_seek": 0.73,
    },
}
CPU_DIFFICULTY_LABELS = {key: cfg["label"] for key, cfg in CPU_LEVELS.items()}
CPU_DIFFICULTY_COLORS = {
    "easy": (GREEN, GREEN_BRIGHT),
    "normal": (PUCK_YELLOW, PUCK_BRIGHT),
    "hard": ((255, 107, 124), (255, 170, 180)),
}


class CpuBrain:
    """Easy / Normal / Hard CPU opponent.  Plays RED; the human is BLUE.

    Difficulty changes reaction time, aim noise, prediction, pulse frequency,
    hesitation and how eagerly the CPU collects its own buff squares.
    """

    def __init__(self, difficulty="normal"):
        self.level = "normal"
        self.cfg = CPU_LEVELS["normal"]
        self.next_decision_at = 0.0
        self.charging = False
        self.hold = 0.0
        self.left = False
        self.right = False
        self.set_difficulty(difficulty)

    def set_difficulty(self, difficulty):
        self.level = difficulty if difficulty in CPU_LEVELS else "normal"
        self.cfg = CPU_LEVELS[self.level]
        self.reset()

    def reset(self):
        self.next_decision_at = 0.0
        self.charging = False
        self.hold = 0.0
        self.left = False
        self.right = False

    def _choose_target(self, engine, cfg):
        puck = engine.puck
        lane = RED_LANE_Y
        target = puck.x
        if abs(puck.vy) > 40.0:
            tt = (lane - puck.y) / puck.vy
            if 0.02 < tt < 0.75:
                blend = random.uniform(cfg["predict"][0], cfg["predict"][1])
                target = puck.x + puck.vx * tt * blend
        can_collect = engine.buff_held[0] < 0
        own_buff = (next((b for b in engine.field_buffs if b.owner == 0 and b.ttl > 0.8), None)
                    if can_collect else None)
        threat = puck.vy < -60.0 and lane < puck.y < 520.0
        if own_buff is not None and not threat and random.random() < cfg["buff_seek"]:
            target = own_buff.x + random.uniform(-cfg["noise"] * 0.35, cfg["noise"] * 0.35)
        target = clamp(target, ARENA_LEFT + 42.0, ARENA_RIGHT - 42.0)
        return target + random.uniform(-cfg["noise"], cfg["noise"])

    def next_input(self, engine, elapsed, dt):
        if engine.phase != "play":
            self.reset()
            return ZERO_INPUT
        if engine.paused:
            return ZERO_INPUT
        # The CPU uses a saved buff immediately.
        if engine.buff_held[0] >= 0:
            engine.activate_buff(0)
        # Stick buff: press (and release first if needed) to launch a stuck puck.
        if engine.puck_stuck == 0:
            self.charging = False
            if engine.red.prev_c:
                return InputState(False, False, False)
            return InputState(False, False, True)
        cfg = self.cfg
        p = engine.red
        puck = engine.puck
        lane = RED_LANE_Y

        if elapsed >= self.next_decision_at:
            self.next_decision_at = elapsed + random.uniform(cfg["reaction"][0], cfg["reaction"][1])
            target = self._choose_target(engine, cfg)
            d = target - p.x
            left = d < -7.0
            right = d > 7.0
            if random.random() < cfg["hesitate"]:
                left = False
                right = False
            self.left = left
            self.right = right
            dist = math.hypot(puck.x - p.x, puck.y - lane)
            ahead = puck.y > lane - 8.0
            if (not self.charging and ahead and dist < cfg["charge_range"]
                    and random.random() < cfg["charge_chance"]):
                self.charging = True
                self.hold = random.uniform(cfg["hold"][0], cfg["hold"][1])

        if self.charging:
            self.hold -= dt
            if self.hold <= 0.0:
                self.charging = False
                return InputState(self.left, self.right, False)
            return InputState(self.left, self.right, True)
        return InputState(self.left, self.right, False)


class Paddle:
    __slots__ = ("x", "charge", "prev_c", "lunge_t", "lunge_power", "pulse_t", "pulse_power")

    def __init__(self, x):
        self.x = float(x)
        self.charge = 0.0
        self.prev_c = False
        self.lunge_t = 0.0
        self.lunge_power = 0.0
        self.pulse_t = 0.0
        self.pulse_power = 0.0

    def reset_round(self):
        self.charge = 0.0
        self.prev_c = False
        self.lunge_t = 0.0
        self.lunge_power = 0.0
        self.pulse_t = 0.0
        self.pulse_power = 0.0


class Puck:
    __slots__ = ("x", "y", "vx", "vy")

    def __init__(self, x, y, vx=0.0, vy=0.0):
        self.x = float(x)
        self.y = float(y)
        self.vx = float(vx)
        self.vy = float(vy)


class FieldBuff:
    """A collectible square waiting on the field."""
    __slots__ = ("owner", "kind", "x", "y", "ttl", "age")

    def __init__(self, owner, kind, x, y, ttl, age=0.0):
        self.owner = int(owner)
        self.kind = int(kind)
        self.x = float(x)
        self.y = float(y)
        self.ttl = float(ttl)
        self.age = float(age)


class GameState:
    """All match rules and physics.  The host (and local mode) runs this."""

    def __init__(self, win_score=WIN_SCORE, seed=None, timed_seconds=0):
        self.win_score = int(win_score)
        self.timed_seconds = max(0, int(timed_seconds))
        self.time_left = float(self.timed_seconds)
        self.rng = random.Random(seed)
        # hits, walls, pulses, goals, buffs collected, buffs spawned, black-bomb explosions (monotonic)
        self.ev = [0, 0, 0, 0, 0, 0, 0]
        self.seq = 0
        self.buff_last_kind = [-1, -1]
        self.score = [0, 0]
        self.winner = -1
        self.last_scorer = -1
        self.paused = False
        self.rematch = [False, False]
        self.serve_to = 0
        self.red = Paddle(RED_START_X)
        self.blue = Paddle(BLUE_START_X)
        self.puck = Puck(CENTER_X, CENTER_Y)
        self.paddle_vel = [(0.0, 0.0), (0.0, 0.0)]
        self.phase = "countdown"
        self.timer = COUNTDOWN_TIME
        self.stall_t = 0.0
        self.puck_last_toucher = -1
        self.buff_held = [-1, -1]
        self.buff_next_kind = [-1, -1]
        self.buff_timers = [0.0, 0.0]
        self.debuff_timers = [DEBUFF_INTERVAL, DEBUFF_INTERVAL]
        self.fog_timer = FOG_INTERVAL
        self.fog_time = 0.0
        self.field_debuffs = []
        self.black_ufo = [False, False]
        self.explode_team = -1
        self.puck_stuck = -1
        self.puck_stick_dx = 0.0
        self.puck_stick_dy = 0.0
        self.reset_match()

    # -- setup ------------------------------------------------------------
    def reset_match(self):
        self.score = [0, 0]
        self.winner = -1
        self.last_scorer = -1
        self.paused = False
        self.rematch = [False, False]
        self.buff_last_kind = [-1, -1]
        self.time_left = float(self.timed_seconds)
        self.debuff_timers = [DEBUFF_INTERVAL, DEBUFF_INTERVAL]
        self.fog_timer = FOG_INTERVAL
        self.fog_time = 0.0
        self.field_debuffs = []
        self.black_ufo = [False, False]
        self.explode_team = -1
        self.puck_stuck = -1
        self.puck_stick_dx = 0.0
        self.puck_stick_dy = 0.0
        self.serve_to = self.rng.choice((0, 1))
        self._setup_round()

    def _setup_round(self):
        self.red = Paddle(RED_START_X)
        self.blue = Paddle(BLUE_START_X)
        self.puck = Puck(CENTER_X, CENTER_Y)
        self.paddle_vel = [(0.0, 0.0), (0.0, 0.0)]
        self.phase = "countdown"
        self.timer = COUNTDOWN_TIME
        self.stall_t = 0.0
        self.field_buffs = []
        self.field_debuffs = []
        self.black_ufo = [False, False]   # colour returns to normal for the next round
        self.explode_team = -1
        self.buff_active = [None, None]
        self.buff_held = [-1, -1]
        self.buff_next_kind = [-1, -1]
        self.buff_timers = [0.0, 0.0]
        self._schedule_next_buff(0)
        self._schedule_next_buff(1)
        self.puck_last_toucher = -1
        self.puck_stuck = -1
        self.puck_stick_dx = 0.0
        self.puck_stick_dy = 0.0

    def _schedule_next_buff(self, team):
        """Pick the next square for a side and start that kind's spawn delay."""
        kind = self.rng.randrange(BUFF_COUNT)
        if kind == self.buff_last_kind[team]:
            kind = (kind + 1 + self.rng.randrange(BUFF_COUNT - 1)) % BUFF_COUNT
        self.buff_last_kind[team] = kind
        self.buff_next_kind[team] = kind
        self.buff_timers[team] = BUFF_INTERVALS[kind]

    def _can_store_buff(self, team):
        # Two slots: one Stored buff and one Used (active) buff. Only the
        # Stored slot blocks collecting; an active Used buff does not.
        return self.buff_held[team] < 0 and not is_disarmed(self.buff_active, team)

    def activate_buff(self, team):
        """Activate a player's saved buff (called by click/tap or the CPU)."""
        if team not in (0, 1):
            return False
        if self.phase != "play" or self.paused:
            return False
        kind = self.buff_held[team]
        if not (0 <= kind < BUFF_COUNT):
            return False
        self.buff_held[team] = -1
        old = self.buff_active[team]
        if old is not None and old[0] == BUFF_STICK and self.puck_stuck == team:
            self._release_stuck_puck()
        self.buff_active[team] = [kind, BUFF_DURATIONS[kind]]
        self._clamp_paddle_x(team)
        return True

    def _paddle(self, team):
        return self.red if team == 0 else self.blue

    def _stick_active(self, team):
        active = self.buff_active[team]
        return bool(active is not None and active[0] == BUFF_STICK and active[1] > 0.0)

    def _release_stuck_puck(self):
        self.puck_stuck = -1
        self.puck_stick_dx = 0.0
        self.puck_stick_dy = 0.0

    def _launch_stuck_puck(self, team):
        p = self._paddle(team)
        rad = self._paddle_radius(team)
        py = self._eff_y(team)
        ty = 1.0 if team == 0 else -1.0   # Red attacks down, Blue up
        aim = clamp(self.puck_stick_dx / max(rad, 1.0), -0.85, 0.85)
        norm = math.hypot(aim, 1.0) or 1.0
        ux = aim / norm
        uy = ty / norm
        puck = self.puck
        puck.vx = ux * STICK_LAUNCH_SPEED
        puck.vy = uy * STICK_LAUNCH_SPEED
        start_dist = rad + PUCK_R + 2.0
        puck.x = clamp(p.x + ux * start_dist, ARENA_LEFT + PUCK_R, ARENA_RIGHT - PUCK_R)
        puck.y = clamp(py + uy * start_dist, ARENA_TOP + PUCK_R, ARENA_BOTTOM - PUCK_R)
        self.puck_stuck = -1
        self.puck_stick_dx = 0.0
        self.puck_stick_dy = 0.0
        self.puck_last_toucher = team
        self.stall_t = 0.0

    def _serve(self):
        team = self.serve_to
        angle = self.rng.uniform(0.22, 0.66)
        speed = PUCK_SERVE_SPEED
        vx = speed * math.sin(angle) * self.rng.choice((-1, 1))
        vy = speed * math.cos(angle) * (1 if team == 1 else -1)
        self.puck.vx = vx
        self.puck.vy = vy
        self.phase = "play"
        self.timer = 0.0
        self.stall_t = 0.0
        self.puck_last_toucher = -1
        self._release_stuck_puck()

    def set_paused(self, value):
        value = bool(value)
        if value == self.paused or self.phase == "over":
            return
        self.paused = value
        if value:
            for p in (self.red, self.blue):
                p.charge = 0.0
                p.prev_c = False

    def request_rematch(self, team):
        """Mark a side ready.  Both sides ready -> fresh match."""
        if self.phase != "over":
            return False
        self.rematch[int(team)] = True
        if self.rematch[0] and self.rematch[1]:
            self.reset_match()
            return True
        return False

    # -- main loop --------------------------------------------------------
    def update(self, dt, inp_red, inp_blue):
        dt = clamp(dt, 0.0, 0.05)
        if self.paused or dt <= 0.0 or self.phase == "over":
            return
        steps = max(1, int(math.ceil(dt / (1.0 / 120.0))))
        h = dt / steps
        for _ in range(steps):
            self._step(h, inp_red, inp_blue)

    def _step(self, h, inp_red, inp_blue):
        if self.phase == "over":
            return
        if self.timed_seconds > 0 and self.phase in ("play", "goal"):
            self.time_left = max(0.0, self.time_left - h)
            if self.time_left <= 0.0:
                self._finish_timed()
                return
        if self.phase == "countdown":
            self.timer -= h
            if self.timer <= 0.0:
                self._serve()
            return

        if self.phase == "goal":
            self.timer -= h
            self._move_goal_puck(h)
            if self.timer <= 0.0:
                self._after_goal()
            return
        if self.phase == "explode":
            # 2 s gray-cloud reveal + 1 s buffer, then apply the round result.
            self.timer -= h
            if self.timer <= 0.0:
                self._resolve_explosion()
            return

        # phase == "play"
        old_ry = self._eff_y(0)
        old_by = self._eff_y(1)
        old_rx, old_bx = self.red.x, self.blue.x
        self._update_paddle(0, inp_red, h)
        self._update_paddle(1, inp_blue, h)
        self._update_buffs(h)
        self._update_debuffs(h)
        if self.phase != "play":
            return
        self.paddle_vel[0] = ((self.red.x - old_rx) / h, (self._eff_y(0) - old_ry) / h)
        self.paddle_vel[1] = ((self.blue.x - old_bx) / h, (self._eff_y(1) - old_by) / h)
        self._update_puck(h)

    def _finish_timed(self):
        self.time_left = 0.0
        self.phase = "over"
        self.timer = 0.0
        self.puck.vx = 0.0
        self.puck.vy = 0.0
        self._release_stuck_puck()
        for p in (self.red, self.blue):
            p.charge = 0.0
            p.prev_c = False
        if self.score[0] > self.score[1]:
            self.winner = 0
        elif self.score[1] > self.score[0]:
            self.winner = 1
        else:
            self.winner = -1

    def _eff_y(self, team):
        p = self._paddle(team)
        return paddle_y(team, p.lunge_t, p.lunge_power)

    def _paddle_radius(self, team):
        return paddle_radius_for(self.buff_active, team)

    def _clamp_paddle_x(self, team):
        p = self._paddle(team)
        rad = self._paddle_radius(team)
        p.x = clamp(p.x, ARENA_LEFT + rad, ARENA_RIGHT - rad)

    def _update_paddle(self, team, inp, h):
        p = self._paddle(team)
        if p.lunge_t > 0.0:
            p.lunge_t = max(0.0, p.lunge_t - h)
        if p.pulse_t > 0.0:
            p.pulse_t = max(0.0, p.pulse_t - h)

        c = bool(inp.charge)
        press = c and not p.prev_c
        if press and self.puck_stuck == team and self._stick_active(team):
            # Stick buff: pressing the charge/launch button fires the stuck puck.
            self._launch_stuck_puck(team)
            p.charge = 0.0
        elif c:
            p.charge = min(1.0, p.charge + h / CHARGE_TIME)
        elif p.prev_c:
            power = max(p.charge, 0.05)
            p.charge = 0.0
            self._fire_pulse(team, power)
        else:
            p.charge = 0.0
        p.prev_c = c

        direction = (1 if inp.right else 0) - (1 if inp.left else 0)
        active = self.buff_active[team]
        fast = active is not None and active[0] == BUFF_FAST
        slowed = is_slowed(self.buff_active, team)
        if direction:
            speed = (PADDLE_SPEED * (FAST_MULT if fast else 1.0) * (SLOW_MULT if slowed else 1.0)
                     * (CHARGE_SLOW if c else 1.0))
            p.x += direction * speed * h
        # Big / Tini can change the deflector's width mid-round.
        self._clamp_paddle_x(team)

    def _spawn_buff(self, team):
        if self.buff_next_kind[team] < 0:
            self._schedule_next_buff(team)
        kind = self.buff_next_kind[team]
        self.buff_next_kind[team] = -1
        p = self._paddle(team)
        lo = ARENA_LEFT + BUFF_X_MARGIN
        hi = ARENA_RIGHT - BUFF_X_MARGIN
        x = self.rng.uniform(lo, hi)
        # Make the player travel for it: do not drop a square onto the paddle.
        for _ in range(8):
            if abs(x - p.x) >= 78.0:
                break
            x = self.rng.uniform(lo, hi)
        off = self.rng.uniform(BUFF_EDGE_OFFSET[0], BUFF_EDGE_OFFSET[1])
        y = ARENA_TOP + off if team == 0 else ARENA_BOTTOM - off
        self.field_buffs.append(FieldBuff(team, kind, x, y, BUFF_LIFETIME))
        self.ev[5] += 1

    def _clear_buffs(self):
        # Full reset (face-offs and tools/tests).
        self.field_buffs = []
        self.field_debuffs = []
        self.buff_active = [None, None]
        self.buff_held = [-1, -1]
        self.buff_next_kind = [-1, -1]
        self.buff_timers = [0.0, 0.0]
        self._release_stuck_puck()
        self._clamp_paddle_x(0)
        self._clamp_paddle_x(1)

    def _collect_buffs_with_puck(self):
        """The puck can pick up any buff square.

        The most recent player to touch the puck in the current rally (paddle
        hit or connecting pulse) receives it.  Each touch switches the puck's
        claim colour to that player.  If nobody has touched the puck since the
        serve, the square goes to the player whose side it spawned on.
        """
        if not self.field_buffs:
            return
        puck = self.puck
        for buff in list(self.field_buffs):
            if not self._circle_hits_square(puck.x, puck.y, PUCK_R, buff.x, buff.y, BUFF_HALF):
                continue
            team = self.puck_last_toucher if self.puck_last_toucher in (0, 1) else buff.owner
            # A player can carry only one buff at a time (saved or active).
            if not self._can_store_buff(team):
                continue
            self.field_buffs.remove(buff)
            self.buff_held[team] = buff.kind
            self._schedule_next_buff(buff.owner)
            self.ev[4] += 1
            self._clamp_paddle_x(0)
            self._clamp_paddle_x(1)
            break

    @staticmethod
    def _circle_hits_square(cx, cy, radius, sx, sy, half):
        nx = clamp(cx, sx - half, sx + half)
        ny = clamp(cy, sy - half, sy + half)
        dx, dy = cx - nx, cy - ny
        return dx * dx + dy * dy <= radius * radius

    def _update_buffs(self, h):
        # Active buff timers
        for team in (0, 1):
            active = self.buff_active[team]
            if active is not None:
                active[1] -= h
                if active[1] <= 0.0:
                    if active[0] == BUFF_STICK and self.puck_stuck == team:
                        self._release_stuck_puck()
                    self.buff_active[team] = None

        # Squares on the field age out after a few seconds
        kept = []
        for buff in self.field_buffs:
            buff.age += h
            buff.ttl -= h
            if buff.ttl <= 0.0:
                self._schedule_next_buff(buff.owner)
            else:
                kept.append(buff)
        self.field_buffs = kept

        # Spawn delays: at most one waiting square per player.
        for team in (0, 1):
            if any(buff.owner == team for buff in self.field_buffs):
                continue
            if self.buff_next_kind[team] < 0:
                self._schedule_next_buff(team)
            self.buff_timers[team] -= h
            if self.buff_timers[team] <= 0.0:
                self._spawn_buff(team)

        # Pick-up check: the owning player's deflector touches the square.
        for team in (0, 1):
            p = self._paddle(team)
            rad = self._paddle_radius(team)
            py = self._eff_y(team)
            for buff in list(self.field_buffs):
                if buff.owner != team:
                    continue
                if not self._can_store_buff(team):
                    continue
                if self._circle_hits_square(p.x, py, rad, buff.x, buff.y, BUFF_HALF):
                    self.field_buffs.remove(buff)
                    self.buff_held[team] = buff.kind
                    self._schedule_next_buff(team)
                    self.ev[4] += 1
                    break

        # Big, Tini and expiring buffs can all change the legal x range.
        self._clamp_paddle_x(0)
        self._clamp_paddle_x(1)

    def _fire_pulse(self, team, power):
        p = self._paddle(team)
        p.pulse_t = PULSE_TIME
        p.pulse_power = power
        p.lunge_t = LUNGE_TIME
        p.lunge_power = 15.0 + 23.0 * power
        self.ev[2] += 1

        px = p.x
        py = RED_LANE_Y if team == 0 else BLUE_LANE_Y
        reach = PULSE_R + PULSE_BONUS * power
        puck = self.puck
        dx = puck.x - px
        dy = puck.y - py
        dist = math.hypot(dx, dy)
        forward_ok = dy > -8.0 if team == 0 else dy < 8.0
        if not forward_ok or dist > reach + PUCK_R * 0.45:
            return

        aim = clamp(dx / max(reach * 0.80, 1.0), -0.82, 0.82)
        tx = aim * 0.72
        ty = 1.0 if team == 0 else -1.0
        norm = math.hypot(tx, ty) or 1.0
        cur_fwd = puck.vy * ty
        speed = max(PULSE_SPEED_BASE + PULSE_SPEED_BONUS * power, cur_fwd + 120.0)
        speed = min(speed, PUCK_MAX_SPEED)
        puck.vx = tx / norm * speed
        puck.vy = ty / norm * speed
        self.puck_last_toucher = team
        self.ev[0] += 1
        self.stall_t = 0.0

    def _update_puck(self, h):
        p = self.puck
        if self.puck_stuck in (0, 1):
            team = self.puck_stuck
            if self._stick_active(team):
                pad = self._paddle(team)
                py = self._eff_y(team)
                p.x = clamp(pad.x + self.puck_stick_dx, ARENA_LEFT + PUCK_R, ARENA_RIGHT - PUCK_R)
                p.y = clamp(py + self.puck_stick_dy, ARENA_TOP + PUCK_R, ARENA_BOTTOM - PUCK_R)
                p.vx = self.paddle_vel[team][0]
                p.vy = 0.0
                self.stall_t = 0.0
                return
            self._release_stuck_puck()
        p.x += p.vx * h
        p.y += p.vy * h
        damp = math.exp(-PUCK_FRICTION * h)
        p.vx *= damp
        p.vy *= damp

        # Side barriers
        if p.x - PUCK_R < ARENA_LEFT:
            p.x = ARENA_LEFT + PUCK_R
            if p.vx < 0.0:
                p.vx = -p.vx * WALL_RESTITUTION
                self.ev[1] += 1
        elif p.x + PUCK_R > ARENA_RIGHT:
            p.x = ARENA_RIGHT - PUCK_R
            if p.vx > 0.0:
                p.vx = -p.vx * WALL_RESTITUTION
                self.ev[1] += 1

        # Goal posts (positions move outward while a Long buff is active)
        top_post_half = goal_half_width(self.buff_active, 0)
        bottom_post_half = goal_half_width(self.buff_active, 1)
        posts = (
            (CENTER_X - top_post_half, ARENA_TOP), (CENTER_X + top_post_half, ARENA_TOP),
            (CENTER_X - bottom_post_half, ARENA_BOTTOM), (CENTER_X + bottom_post_half, ARENA_BOTTOM),
        )
        min_post = POST_R + PUCK_R
        for px, py in posts:
            dx = p.x - px
            dy = p.y - py
            d2 = dx * dx + dy * dy
            if 0.0 < d2 < min_post * min_post:
                d = math.sqrt(d2)
                nx, ny = dx / d, dy / d
                p.x = px + nx * min_post
                p.y = py + ny * min_post
                vn = p.vx * nx + p.vy * ny
                if vn < 0.0:
                    p.vx -= (1.0 + 0.92) * vn * nx
                    p.vy -= (1.0 + 0.92) * vn * ny
                    self.ev[1] += 1
            elif d2 <= 1e-9:
                p.y += min_post

        # Force fields in front of protected goals (Field buff).
        self._apply_force_fields()

        # Paddles (each touch switches the puck's claim to that player)
        self._collide_paddle(0)
        self._collide_paddle(1)

        # The puck can also pick up buff squares.  Do this before the goal
        # check so collecting Long can widen a goal in time to matter.
        self._collect_buffs_with_puck()
        top_half = goal_half_width(self.buff_active, 0)
        bottom_half = goal_half_width(self.buff_active, 1)
        in_top_mouth = (CENTER_X - top_half) < p.x < (CENTER_X + top_half)
        in_bottom_mouth = (CENTER_X - bottom_half) < p.x < (CENTER_X + bottom_half)

        # Top / bottom walls and goals
        if in_top_mouth:
            if p.y < ARENA_TOP:
                self._score_goal(1)      # Blue scores in Red's north goal
                return
        elif p.y - PUCK_R < ARENA_TOP:
            p.y = ARENA_TOP + PUCK_R
            if p.vy < 0.0:
                p.vy = -p.vy * WALL_RESTITUTION
                self.ev[1] += 1
        if in_bottom_mouth:
            if p.y > ARENA_BOTTOM:
                self._score_goal(0)      # Red scores in Blue's south goal
                return
        elif p.y + PUCK_R > ARENA_BOTTOM:
            p.y = ARENA_BOTTOM - PUCK_R
            if p.vy > 0.0:
                p.vy = -p.vy * WALL_RESTITUTION
                self.ev[1] += 1

        # Speed cap
        speed = math.hypot(p.vx, p.vy)
        if speed > PUCK_MAX_SPEED:
            scale = PUCK_MAX_SPEED / speed
            p.vx *= scale
            p.vy *= scale
            speed = PUCK_MAX_SPEED

        # Anti-stall: gently relaunch a puck that has almost stopped.
        if speed < 95.0:
            self.stall_t += h
            if self.stall_t >= STALL_LIMIT:
                self.stall_t = 0.0
                tx = CENTER_X + self.rng.uniform(-130.0, 130.0)
                ty = CENTER_Y - 60.0 if p.y > CENTER_Y else CENTER_Y + 60.0
                dx, dy = tx - p.x, ty - p.y
                n = math.hypot(dx, dy) or 1.0
                p.vx = dx / n * 380.0
                p.vy = dy / n * 380.0
        else:
            self.stall_t = 0.0

    def _apply_force_fields(self):
        """Field buff: bounce the puck off a barrier in front of the holder's goal."""
        p = self.puck
        if field_active(self.buff_active, 0):
            barrier_y = ARENA_TOP + FIELD_OFFSET
            reach = goal_half_width(self.buff_active, 0) + FIELD_MARGIN + PUCK_R
            if abs(p.x - CENTER_X) <= reach and p.y < barrier_y + PUCK_R:
                p.y = barrier_y + PUCK_R
                if p.vy < 0.0:
                    p.vy = -p.vy * WALL_RESTITUTION
                    self.ev[1] += 1
        if field_active(self.buff_active, 1):
            barrier_y = ARENA_BOTTOM - FIELD_OFFSET
            reach = goal_half_width(self.buff_active, 1) + FIELD_MARGIN + PUCK_R
            if abs(p.x - CENTER_X) <= reach and p.y > barrier_y - PUCK_R:
                p.y = barrier_y - PUCK_R
                if p.vy > 0.0:
                    p.vy = -p.vy * WALL_RESTITUTION
                    self.ev[1] += 1

    def _collide_paddle(self, team):
        p = self._paddle(team)
        pvx, pvy = self.paddle_vel[team]
        py = self._eff_y(team)
        puck = self.puck
        dx = puck.x - p.x
        dy = puck.y - py
        min_d = self._paddle_radius(team) + PUCK_R
        d2 = dx * dx + dy * dy
        if d2 >= min_d * min_d:
            return
        self.puck_last_toucher = team
        d = math.sqrt(d2)
        if d < 1e-6:
            nx, ny = 0.0, 1.0 if team == 0 else -1.0
        else:
            nx, ny = dx / d, dy / d
        if self._stick_active(team):
            # Stick buff: the puck locks onto the contact point anywhere on the UFO.
            self.puck_stuck = team
            self.puck_stick_dx = nx * min_d
            self.puck_stick_dy = ny * min_d
            puck.x = p.x + self.puck_stick_dx
            puck.y = py + self.puck_stick_dy
            puck.vx = 0.0
            puck.vy = 0.0
            self.ev[0] += 1
            self.stall_t = 0.0
            return
        new_x = p.x + nx * (min_d + 0.05)
        new_y = py + ny * (min_d + 0.05)
        # A mallet flush with a barrier leaves no gap for the puck: if the
        # push-out would cross a side wall, slide the puck out vertically.
        wall_lo = ARENA_LEFT + PUCK_R
        wall_hi = ARENA_RIGHT - PUCK_R
        if new_x < wall_lo or new_x > wall_hi:
            new_x = clamp(new_x, wall_lo, wall_hi)
            horiz = new_x - p.x
            remaining = min_d * min_d - horiz * horiz
            if remaining > 0.0:
                if ny > 0.0:
                    sign = 1.0
                elif ny < 0.0:
                    sign = -1.0
                else:
                    sign = 1.0 if team == 0 else -1.0
                new_y = py + sign * (math.sqrt(remaining) + 0.05)
        puck.x = new_x
        puck.y = new_y
        rvx = puck.vx - pvx
        rvy = puck.vy - pvy
        vn = rvx * nx + rvy * ny
        if vn < 0.0:
            j = -(1.0 + PUCK_RESTITUTION) * vn
            puck.vx += j * nx
            puck.vy += j * ny
        # Make sure the puck leaves the mallet decisively.
        sep = puck.vx * nx + puck.vy * ny
        if sep < 150.0:
            add = 150.0 - sep
            puck.vx += add * nx
            puck.vy += add * ny
        self.ev[0] += 1
        self.stall_t = 0.0

    def _spawn_debuff(self, team):
        p = self._paddle(team)
        lo = ARENA_LEFT + BUFF_X_MARGIN
        hi = ARENA_RIGHT - BUFF_X_MARGIN
        x = self.rng.uniform(lo, hi)
        for _ in range(8):
            if abs(x - p.x) >= 78.0:
                break
            x = self.rng.uniform(lo, hi)
        off = self.rng.uniform(BUFF_EDGE_OFFSET[0], BUFF_EDGE_OFFSET[1])
        y = ARENA_TOP + off if team == 0 else ARENA_BOTTOM - off
        self.field_debuffs.append(FieldBuff(team, -1, x, y, DEBUFF_LIFETIME))

    def _update_debuffs(self, h):
        """Black bomb hazards and arena fog timers."""
        # Arena fog: appears every 50 s of play and lasts 5 s.
        self.fog_timer -= h
        if self.fog_timer <= 0.0:
            self.fog_timer += FOG_INTERVAL
            self.fog_time = FOG_DURATION
        if self.fog_time > 0.0:
            self.fog_time = max(0.0, self.fog_time - h)
        for team in (0, 1):
            self.debuff_timers[team] -= h
            if self.debuff_timers[team] <= 0.0:
                self.debuff_timers[team] += DEBUFF_INTERVAL
                self._spawn_debuff(team)
        kept = []
        for debuff in self.field_debuffs:
            debuff.age += h
            debuff.ttl -= h
            if debuff.ttl > 0.0:
                kept.append(debuff)
        self.field_debuffs = kept

        # Only the owning player's UFO can set off their own black bomb.
        for team in (0, 1):
            p = self._paddle(team)
            rad = self._paddle_radius(team)
            py = self._eff_y(team)
            for debuff in list(self.field_debuffs):
                if debuff.owner != team:
                    continue
                if self._circle_hits_square(p.x, py, rad, debuff.x, debuff.y, BUFF_HALF):
                    # The black skull is a bomb hazard: Antidote does not defuse it.
                    self._start_explosion(team)
                    return

    def _start_explosion(self, team):
        """Black bomb: explosion sound + gray cloud reveal (2 s) + buffer (1 s),
        then _resolve_explosion applies the round result.  The victim's UFO is
        blackened now and stays black through the goal pause; next face-off resets it."""
        if self.phase != "play":
            return
        self.black_ufo[team] = True
        self.explode_team = team
        self.phase = "explode"
        self.timer = EXPLODE_TOTAL
        self.ev[6] += 1              # explosion sound / burst at the victim's UFO
        self.puck.vx = 0.0
        self.puck.vy = 0.0
        self._release_stuck_puck()
        for p in (self.red, self.blue):
            p.charge = 0.0
            p.prev_c = False
        self.serve_to = team
        self.field_buffs = []
        self.field_debuffs = []
        self.puck_last_toucher = -1

    def _resolve_explosion(self):
        victim = self.explode_team
        if victim not in (0, 1):
            self.explode_team = -1
            return
        scorer = 1 - victim
        self.explode_team = -1
        self.score[scorer] += 1
        self.last_scorer = scorer
        self.ev[3] += 1              # goal sound / goal burst after the buffer
        self.phase = "goal"
        self.timer = GOAL_PAUSE
        self.puck.vx = 0.0
        self.puck.vy = 0.0
        self.serve_to = victim
        if self.timed_seconds <= 0 and self.score[scorer] >= self.win_score:
            self.winner = scorer

    def _score_goal(self, scorer):
        self.score[scorer] += 1
        self.last_scorer = scorer
        self.ev[3] += 1
        self.phase = "goal"
        self.timer = GOAL_PAUSE
        self.puck.vx *= 0.45
        self.puck.vy *= 0.45
        self._release_stuck_puck()
        self.serve_to = 1 - scorer
        # Waiting squares disappear at the goal.  Active buffs (including
        # Long's goal width) stay visible through the goal pause and reset at
        # the next countdown / face-off via _setup_round().
        self.field_buffs = []
        self.field_debuffs = []
        self.puck_last_toucher = -1
        if self.timed_seconds <= 0 and self.score[scorer] >= self.win_score:
            self.winner = scorer

    def _move_goal_puck(self, h):
        p = self.puck
        p.x += p.vx * h
        p.y += p.vy * h
        damp = math.exp(-7.0 * h)
        p.vx *= damp
        p.vy *= damp
        if self.last_scorer == 0:       # red scored at the south end
            half = goal_half_width(self.buff_active, 1)
            p.x = clamp(p.x, CENTER_X - half + 8.0, CENTER_X + half - 8.0)
            p.y = min(p.y, ARENA_BOTTOM + POCKET_DEPTH - 2.0)
        else:
            half = goal_half_width(self.buff_active, 0)
            p.x = clamp(p.x, CENTER_X - half + 8.0, CENTER_X + half - 8.0)
            p.y = max(p.y, ARENA_TOP - POCKET_DEPTH + 2.0)

    def _after_goal(self):
        self.timer = 0.0
        if self.winner >= 0:
            self.phase = "over"
            self.puck.vx = 0.0
            self.puck.vy = 0.0
            self._release_stuck_puck()
            for p in (self.red, self.blue):
                p.charge = 0.0
                p.prev_c = False
            return
        self._setup_round()

    # -- snapshots --------------------------------------------------------
    def snapshot(self):
        self.seq += 1
        p = self.puck
        return {
            "t": "state",
            "seq": self.seq,
            "phase": self.phase,
            "timer": round(self.timer, 3),
            "score": [self.score[0], self.score[1]],
            "puck": [round(p.x, 2), round(p.y, 2), round(p.vx, 2), round(p.vy, 2)],
            "pads": [
                [round(self.red.x, 2), round(self.red.charge, 3), round(self.red.lunge_t, 3),
                 round(self.red.lunge_power, 2), round(self.red.pulse_t, 3), round(self.red.pulse_power, 3)],
                [round(self.blue.x, 2), round(self.blue.charge, 3), round(self.blue.lunge_t, 3),
                 round(self.blue.lunge_power, 2), round(self.blue.pulse_t, 3), round(self.blue.pulse_power, 3)],
            ],
            "paused": self.paused,
            "rematch": [self.rematch[0], self.rematch[1]],
            "ev": [self.ev[0], self.ev[1], self.ev[2], self.ev[3], self.ev[4], self.ev[5], self.ev[6]],
            "buffs_active": [
                [a[0], round(a[1], 2)] if a is not None else [-1, 0.0]
                for a in self.buff_active
            ],
            "buffs_held": [self.buff_held[0], self.buff_held[1]],
            "buffs_field": [
                [b.owner, b.kind, round(b.x, 1), round(b.y, 1), round(b.ttl, 2), round(b.age, 2)]
                for b in self.field_buffs
            ],
            "debuffs_field": [
                [d.owner, round(d.x, 1), round(d.y, 1), round(d.ttl, 2), round(d.age, 2)]
                for d in self.field_debuffs
            ],
            "black_ufo": [bool(self.black_ufo[0]), bool(self.black_ufo[1])],
            "explode_team": self.explode_team,
            "puck_last_toucher": self.puck_last_toucher,
            "puck_stuck": self.puck_stuck,
            "fog_time": round(float(self.fog_time), 3),
            "win_score": self.win_score,
            "timed": self.timed_seconds > 0,
            "time_left": round(self.time_left, 3),
            "winner": self.winner,
            "last_scorer": self.last_scorer,
        }


# ---------------------------------------------------------------------------
# LAN networking: newline-delimited JSON over TCP, UDP discovery beacons
# ---------------------------------------------------------------------------

def _encode_message(obj):
    return (json.dumps(obj, separators=(",", ":")) + "\n").encode("utf-8")


class LineSocket:
    """Non-blocking JSON-lines transport with explicit read/write buffers."""

    MAX_BUFFER = 256 * 1024

    def __init__(self, sock):
        self.sock = sock
        self.sock.setblocking(False)
        self.rx = bytearray()
        self.tx = bytearray()
        self.closed = False

    def queue(self, obj):
        if self.closed:
            return
        self.tx.extend(_encode_message(obj))
        if len(self.tx) > self.MAX_BUFFER:
            self.close()

    def flush(self):
        while self.tx and not self.closed:
            try:
                sent = self.sock.send(self.tx)
            except BlockingIOError:
                break
            except OSError:
                self.close()
                break
            if sent <= 0:
                break
            del self.tx[:sent]

    def read(self):
        while not self.closed:
            try:
                data = self.sock.recv(65536)
            except BlockingIOError:
                break
            except OSError:
                self.close()
                break
            if not data:
                self.closed = True
                break
            self.rx.extend(data)
            if len(self.rx) > self.MAX_BUFFER:
                self.close()
                break
        messages = []
        while True:
            idx = self.rx.find(b"\n")
            if idx < 0:
                break
            raw = bytes(self.rx[:idx])
            del self.rx[:idx + 1]
            if not raw.strip():
                continue
            try:
                msg = json.loads(raw.decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                continue
            if isinstance(msg, dict):
                messages.append(msg)
        return messages

    def close(self):
        if not self.closed:
            self.closed = True
        try:
            self.sock.close()
        except OSError:
            pass


class Beacon:
    """Broadcasts this host's TCP address on the local network."""

    def __init__(self, port, host_name):
        self.sock = None
        self.next_send = 0.0
        self.payload = _encode_message({
            "t": "hockey_beacon", "v": PROTO_VERSION, "port": int(port),
            "name": str(host_name)[:24],
        })
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.setblocking(False)
            self.sock = sock
        except OSError:
            self.sock = None

    def update(self, now):
        if self.sock is None or now < self.next_send:
            return
        self.next_send = now + 0.65
        for target in (("255.255.255.255", DISCOVERY_PORT), ("127.0.0.1", DISCOVERY_PORT)):
            try:
                self.sock.sendto(self.payload, target)
            except OSError:
                pass

    def close(self):
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None


class DiscoveryListener:
    """Listens for host beacons so the Join screen can list nearby games."""

    def __init__(self):
        self.sock = None
        self.enabled = False
        self.hosts = {}
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            if hasattr(socket, "SO_REUSEPORT"):
                try:
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
                except OSError:
                    pass
            sock.bind(("", DISCOVERY_PORT))
            sock.setblocking(False)
            self.sock = sock
            self.enabled = True
        except OSError:
            self.enabled = False

    def update(self, now):
        if self.sock is None:
            return
        for _ in range(32):
            try:
                data, addr = self.sock.recvfrom(2048)
            except (BlockingIOError, InterruptedError):
                break
            except OSError:
                break
            try:
                msg = json.loads(data.decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                continue
            if not isinstance(msg, dict) or msg.get("t") != "hockey_beacon":
                continue
            if msg.get("v") != PROTO_VERSION:
                continue
            try:
                port = int(msg.get("port", 0))
            except (TypeError, ValueError):
                continue
            if not (1 <= port <= 65535):
                continue
            name = str(msg.get("name", "hockey-host"))[:24]
            ip = addr[0]
            self.hosts[(ip, port)] = {"name": name, "ip": ip, "port": port, "seen": now}
        stale = [key for key, item in self.hosts.items() if now - item["seen"] > 3.0]
        for key in stale:
            del self.hosts[key]

    def nearby(self):
        # The beacon is also sent to loopback for same-PC testing; hide that
        # duplicate whenever the host is reachable on its LAN address.
        chosen = {}
        ordered = sorted(self.hosts.values(), key=lambda item: (item["ip"].startswith("127."), item["name"].lower()))
        for item in ordered:
            key = (item["name"].lower(), item["port"])
            if key not in chosen:
                chosen[key] = item
        return sorted(chosen.values(), key=lambda item: (item["name"].lower(), item["ip"]))

    def close(self):
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None


class HostNet:
    """Host-side transport.  The host listens, handshakes and exchanges state."""

    def __init__(self, port=DEFAULT_PORT, host_name=None):
        self.host_name = (host_name or short_hostname())[:24]
        self.error = None
        self.line = None
        self.listener = None
        self.beacon = None
        self.pending_since = 0.0
        self.peer_addr = None
        self.peer_name = ""
        self.state = "waiting"           # waiting -> connected -> disconnected / closed
        self.remote_input = InputState()
        self.last_state_time = 0.0
        self.last_peer_time = 0.0

        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("", int(port)))
            self.port = sock.getsockname()[1]
            sock.listen(4)
            sock.setblocking(False)
        except OSError:
            sock.close()
            raise
        self.listener = sock
        self.beacon = Beacon(self.port, self.host_name)

    def _close_pending(self):
        if self.line is not None:
            self.line.close()
            self.line = None
        self.pending_since = 0.0

    def _poll_lobby(self, now):
        if self.beacon is not None:
            self.beacon.update(now)
        if self.line is None:
            try:
                conn, addr = self.listener.accept()
            except BlockingIOError:
                return
            except OSError as exc:
                self.error = "Could not accept a connection: %s" % exc
                return
            try:
                conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except OSError:
                pass
            self.line = LineSocket(conn)
            self.peer_addr = addr
            self.pending_since = now
            self.peer_name = ""
            return

        for msg in self.line.read():
            if msg.get("t") == "hello":
                if msg.get("v") != PROTO_VERSION:
                    self.line.queue({"t": "error", "msg": "Version mismatch — update both copies of HOCKEY+."})
                    self.line.flush()
                    self._close_pending()
                    return
                self.peer_name = str(msg.get("name", "challenger"))[:24]
                self.remote_input = InputState()
                self.line.queue({
                    "t": "welcome", "v": PROTO_VERSION, "win": WIN_SCORE,
                    "you": "blue", "host": self.host_name,
                })
                self.line.flush()
                self.state = "connected"
                self.last_state_time = now
                self.last_peer_time = now
                if self.beacon is not None:
                    self.beacon.close()
                    self.beacon = None
                try:
                    self.listener.close()
                except OSError:
                    pass
                self.listener = None
                return

        if self.line is None:
            return
        if self.line.closed:
            self._close_pending()
        elif now - self.pending_since > 3.0:
            self._close_pending()

    def _poll_connected(self, engine, now):
        if self.line is None:
            self.state = "disconnected"
            self.error = "Opponent disconnected."
            return
        for msg in self.line.read():
            self.last_peer_time = now
            kind = msg.get("t")
            if kind == "input":
                self.remote_input = InputState(msg.get("l"), msg.get("r"), msg.get("c"))
            elif kind == "pause":
                if "v" in msg:
                    engine.set_paused(bool(msg["v"]))
            elif kind == "rematch":
                engine.request_rematch(1)
            elif kind == "use":
                engine.activate_buff(1)
            elif kind == "ping":
                self.line.queue({"t": "pong", "ts": msg.get("ts")})
            elif kind == "bye":
                self.line.close()
        if self.line is None or self.line.closed:
            self.state = "disconnected"
            self.error = "Opponent disconnected."
            return
        self.line.flush()
        if now - self.last_peer_time > 7.0 or now - self.last_state_time > 8.0:
            self.state = "disconnected"
            self.error = "Connection timed out."
            if self.line is not None:
                self.line.close()

    def update(self, engine, now):
        if self.state == "waiting":
            if self.listener is not None:
                self._poll_lobby(now)
        elif self.state == "connected":
            self._poll_connected(engine, now)

    def send_state(self, snapshot, now):
        if self.state != "connected" or self.line is None or self.line.closed:
            return
        self.last_state_time = now
        self.line.queue(snapshot)
        self.line.flush()

    def send_pause(self, engine, paused):
        engine.set_paused(paused)

    def close(self):
        self._close_pending()
        if self.listener is not None:
            try:
                self.listener.close()
            except OSError:
                pass
            self.listener = None
        if self.beacon is not None:
            self.beacon.close()
            self.beacon = None
        if self.state != "disconnected":
            self.state = "closed"


class ClientNet:
    """Joiner-side transport with a non-blocking connect and handshake."""

    def __init__(self, host, port, player_name=None):
        self.host = host
        self.port = int(port)
        self.player_name = (player_name or short_hostname())[:24]
        self.state = "connecting"        # connecting -> handshaking -> connected -> failed/disconnected/closed
        self.error = None
        self.state_data = None
        self.host_name = ""
        self.remote_label = "%s:%d" % (host, self.port)
        self.last_sent = None
        self.last_recv = time.monotonic()
        self.last_heartbeat = time.monotonic()
        self.deadline = time.monotonic() + 6.0
        self._sock = None
        self.line = None
        self._start_connect()

    def _fail(self, message):
        self.error = message
        self.state = "failed"
        self._close_socket()

    def _close_socket(self):
        if self.line is not None:
            self.line.close()
            self.line = None
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None

    def _start_connect(self):
        import errno
        try:
            infos = socket.getaddrinfo(self.host, self.port, 0, socket.SOCK_STREAM)
        except socket.gaierror:
            self._fail("Could not find that host. Check the address and try again.")
            return
        if not infos:
            self._fail("Could not find that host. Check the address and try again.")
            return
        info = next((item for item in infos if item[0] == socket.AF_INET), infos[0])
        family, socktype, proto, _canon, sockaddr = info
        try:
            sock = socket.socket(family, socktype, proto)
            sock.setblocking(False)
            try:
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except OSError:
                pass
            result = sock.connect_ex(sockaddr)
        except OSError as exc:
            self._fail("Could not connect: %s" % exc)
            return
        self._sock = sock
        if result == 0:
            self._begin_handshake()
        elif result in (errno.EINPROGRESS, errno.EWOULDBLOCK, errno.EALREADY):
            self.state = "connecting"
        else:
            self._fail(self._connect_error_text(result))

    @staticmethod
    def _connect_error_text(code):
        import errno
        if code == errno.ECONNREFUSED:
            return "Connection refused — make sure the host is in the hosting lobby."
        if code in (errno.ETIMEDOUT, errno.EHOSTUNREACH, errno.ENETUNREACH):
            return "Host unreachable — check that you are on the same LAN."
        return "Could not connect (network error %s)." % code

    def _begin_handshake(self):
        self.line = LineSocket(self._sock)
        self.line.queue({"t": "hello", "v": PROTO_VERSION, "name": self.player_name})
        self.line.flush()
        self.state = "handshaking"
        self.deadline = time.monotonic() + 6.0

    def update(self, now):
        if self.state == "connecting":
            if self._sock is None:
                self._fail("Could not connect.")
                return
            try:
                _, writable, errored = select.select([], [self._sock], [self._sock], 0)
            except (OSError, ValueError) as exc:
                self._fail("Could not connect: %s" % exc)
                return
            if writable or errored:
                code = self._sock.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR)
                if code == 0:
                    self._begin_handshake()
                else:
                    self._fail(self._connect_error_text(code))
                return
            if now > self.deadline:
                self._fail("Connection timed out — check the address and your Wi-Fi/LAN.")
            return

        if self.state == "handshaking":
            if self.line is None:
                self._fail("Could not connect.")
                return
            for msg in self.line.read():
                kind = msg.get("t")
                if kind == "welcome":
                    if msg.get("v") != PROTO_VERSION:
                        self._fail("Version mismatch — update both copies of HOCKEY+.")
                        return
                    self.host_name = str(msg.get("host", "hockey-host"))[:24]
                    self.state = "connected"
                    self.last_recv = now
                    self.last_heartbeat = now
                    self.deadline = now + 8.0
                    return
                if kind == "error":
                    self._fail(str(msg.get("msg", "The host refused the connection."))[:120])
                    return
            if self.line is not None and self.line.closed:
                self._fail("The host closed the connection during the handshake.")
            elif now > self.deadline:
                self._fail("The host did not answer — make sure both players run the same version.")
            return

        if self.state == "connected":
            if self.line is None:
                self._fail("Connection lost.")
                return
            for msg in self.line.read():
                if msg.get("t") == "state":
                    self.state_data = msg
                    self.last_recv = now
                    self.deadline = now + 8.0
                elif msg.get("t") == "error":
                    self.error = str(msg.get("msg", "The host reported an error."))[:120]
            if self.line is not None and not self.line.closed and now - self.last_heartbeat >= 1.0:
                self.last_heartbeat = now
                self.line.queue({"t": "ping", "ts": round(now, 3)})
                self.line.flush()
            if self.line is not None and self.line.closed:
                self.line = None
                self.state = "disconnected"
                self.error = "The host closed the connection."
                return
            if now > self.deadline:
                self._close_socket()
                self.state = "disconnected"
                self.error = "Connection timed out."

    def send_input(self, inp):
        if self.state != "connected" or self.line is None or self.line.closed:
            return
        key = inp.key()
        if key == self.last_sent:
            return
        self.last_sent = key
        self.line.queue({"t": "input", "l": inp.left, "r": inp.right, "c": inp.charge})
        self.line.flush()

    def send_pause(self, paused):
        if self.state != "connected" or self.line is None or self.line.closed:
            return
        self.line.queue({"t": "pause", "v": bool(paused)})
        self.line.flush()

    def send_rematch(self):
        if self.state != "connected" or self.line is None or self.line.closed:
            return
        self.line.queue({"t": "rematch"})
        self.line.flush()

    def send_use(self):
        if self.state != "connected" or self.line is None or self.line.closed:
            return
        self.line.queue({"t": "use"})
        self.line.flush()

    def close(self, notify=False):
        if notify and self.line is not None and not self.line.closed:
            self.line.queue({"t": "bye"})
            self.line.flush()
        self._close_socket()
        if self.state not in ("failed", "disconnected"):
            self.state = "closed"


# ---------------------------------------------------------------------------
# Synthesised sound effects (no asset files required)
# ---------------------------------------------------------------------------

SAMPLE_RATE = 44100


def _synth(duration, sweep, volume=0.35, decay=12.0, wave="sine", noise=0.0, harmonic=0.0):
    n = max(1, int(SAMPLE_RATE * duration))
    rng = random.Random(9001 + int(sweep[0]) + int(duration * 1000))
    out = array.array("h")
    phase = 0.0
    f0, f1 = sweep
    for i in range(n):
        t = i / SAMPLE_RATE
        k = i / max(1, n - 1)
        freq = f0 + (f1 - f0) * k
        phase += 2.0 * math.pi * freq / SAMPLE_RATE
        if wave == "triangle":
            sample = (2.0 / math.pi) * math.asin(math.sin(phase))
        elif wave == "square":
            sample = 0.7 if math.sin(phase) >= 0.0 else -0.7
        else:
            sample = math.sin(phase)
        if harmonic:
            sample += harmonic * math.sin(2.0 * phase) * 0.5
        if noise:
            sample = (1.0 - noise) * sample + noise * rng.uniform(-1.0, 1.0)
        env = min(1.0, t / 0.004) * math.exp(-decay * t)
        tail = duration - t
        if tail < 0.010:
            env *= max(0.0, tail / 0.010)
        value = int(clamp(sample * volume * env, -1.0, 1.0) * 32767.0)
        out.append(value)
    return out


def _sequence(parts):
    joined = array.array("h")
    for part in parts:
        joined.extend(part)
    return joined.tobytes()


class Audio:
    def __init__(self, muted=False, volume=1.0):
        self.ok = False
        self.muted = bool(muted)
        self.volume = clamp(float(volume), 0.0, 1.0)
        self.sounds = {}
        self.last_played = {}
        try:
            if not pygame.mixer.get_init():
                return
            self.sounds["hit"] = pygame.mixer.Sound(buffer=_synth(0.085, (330, 150), 0.55, 20.0, harmonic=0.3).tobytes())
            self.sounds["wall"] = pygame.mixer.Sound(buffer=_synth(0.060, (175, 105), 0.38, 30.0, wave="triangle").tobytes())
            self.sounds["pulse"] = pygame.mixer.Sound(buffer=_synth(0.280, (150, 680), 0.34, 5.0, noise=0.38, harmonic=0.25).tobytes())
            self.sounds["explosion"] = pygame.mixer.Sound(buffer=_sequence([
                _synth(0.090, (920, 170), 0.30, 22.0, noise=0.28, harmonic=0.2),
                _synth(0.460, (170, 32), 0.62, 5.2, noise=0.42, harmonic=0.35),
                _synth(0.300, (72, 34), 0.28, 8.0, wave="triangle", noise=0.25),
            ]))
            self.sounds["goal"] = pygame.mixer.Sound(buffer=_sequence([
                _synth(0.075, (392, 392), 0.34, 12.0, harmonic=0.25),
                _synth(0.075, (523, 523), 0.36, 12.0, harmonic=0.25),
                _synth(0.240, (784, 784), 0.42, 8.0, harmonic=0.3),
            ]))
            self.sounds["win"] = pygame.mixer.Sound(buffer=_sequence([
                _synth(0.110, (523, 523), 0.34, 8.0, harmonic=0.2),
                _synth(0.110, (659, 659), 0.34, 8.0, harmonic=0.2),
                _synth(0.110, (784, 784), 0.36, 8.0, harmonic=0.2),
                _synth(0.340, (1047, 1047), 0.40, 5.0, harmonic=0.25),
            ]))
            self.sounds["tick"] = pygame.mixer.Sound(buffer=_synth(0.080, (680, 680), 0.30, 24.0, harmonic=0.15).tobytes())
            self.sounds["go"] = pygame.mixer.Sound(buffer=_synth(0.220, (980, 980), 0.36, 10.0, harmonic=0.25).tobytes())
            self.sounds["buff"] = pygame.mixer.Sound(buffer=_sequence([
                _synth(0.070, (523, 523), 0.30, 14.0, harmonic=0.2),
                _synth(0.070, (659, 659), 0.32, 14.0, harmonic=0.2),
                _synth(0.150, (880, 880), 0.36, 9.0, harmonic=0.25),
            ]))
            self.sounds["spawn"] = pygame.mixer.Sound(buffer=_synth(0.090, (460, 760), 0.16, 18.0, harmonic=0.15).tobytes())
            self.sounds["click"] = pygame.mixer.Sound(buffer=_synth(0.050, (560, 640), 0.22, 32.0).tobytes())
            self.sounds["hover"] = pygame.mixer.Sound(buffer=_synth(0.030, (820, 820), 0.10, 40.0).tobytes())
            for sound in self.sounds.values():
                sound.set_volume(self.volume)
            self.ok = True
        except (pygame.error, ValueError, TypeError):
            self.ok = False
            self.sounds = {}

    def play(self, name, gap=0.035):
        if not self.ok or self.muted:
            return
        sound = self.sounds.get(name)
        if sound is None:
            return
        now = time.monotonic()
        if now - self.last_played.get(name, -10.0) < gap:
            return
        self.last_played[name] = now
        try:
            sound.play()
        except pygame.error:
            pass

    def toggle(self):
        self.muted = not self.muted
        return self.muted

    def set_volume(self, volume):
        self.volume = clamp(float(volume), 0.0, 1.0)
        for sound in self.sounds.values():
            try:
                sound.set_volume(self.volume)
            except pygame.error:
                pass
        return self.volume

    def adjust_volume(self, delta):
        return self.set_volume(round(self.volume + delta, 3))


# ---------------------------------------------------------------------------
# Local 2P keyboard device discovery and per-device input (Linux evdev)
# ---------------------------------------------------------------------------

# Linux input-event codes (include/uapi/linux/input-event-codes.h) used by
# the two Local 2P control layouts.
_KEY_A, _KEY_D, _KEY_Q, _KEY_E = 30, 32, 16, 18
_KEY_SPACE, _KEY_ENTER, _KEY_KPENTER = 57, 28, 96
_KEY_LEFTSHIFT, _KEY_RIGHTSHIFT = 42, 54
_KEY_LEFT, _KEY_RIGHT = 105, 106
_INPUT_EVENT = struct.Struct("llHHi")
_INPUT_KEY_TYPES = (
    "button", "sleep", "power", "video bus", "hid events", "hid 5 button",
    "hid button", "wmi hotkeys", "rfkill", "lid switch", "headphone",
    "headset", "microphone", "mouse", "touchpad", "trackpad", "stick",
    "consumer control", "camera", "webcam", "audio", "speaker", "backlight",
    "hdmi", "ac adapter", "tablet pen",
)


class KeyboardDevice:
    """One discovered keyboard (built-in/USB 'Keyboard' or 'Bluetooth')."""

    __slots__ = ("id", "path", "name", "kind", "bus", "direct", "readable", "category")

    def __init__(self, device_id, path, name, kind="Keyboard", bus="", direct=True, readable=False):
        self.id = str(device_id)
        self.path = path or ""
        self.name = str(name)
        self.kind = "Bluetooth" if kind == "Bluetooth" else "Keyboard"
        self.bus = bus
        self.direct = self.kind != "Bluetooth"
        self.readable = bool(readable)
        self.category = "keyboard"

    @property
    def is_bluetooth(self):
        return self.kind == "Bluetooth"

    @property
    def badge(self):
        return "BLUETOOTH" if self.is_bluetooth else "KEYBOARD"

    def __repr__(self):
        return "KeyboardDevice(%r, %r, %r, readable=%r)" % (
            self.id, self.name, self.kind, self.readable)


class ControllerDevice:
    """One discovered game controller/gamepad (USB or Bluetooth)."""

    __slots__ = ("id", "path", "name", "kind", "bus", "direct", "readable", "category",
                 "joy_index", "instance_id")

    def __init__(self, device_id, name, kind="Controller", joy_index=0, instance_id=0,
                 bluetooth=False):
        self.id = str(device_id)
        self.path = ""
        self.name = str(name)
        self.kind = "Bluetooth Controller" if bluetooth else "Controller"
        self.bus = "0005" if bluetooth else ""
        self.direct = not bluetooth
        self.readable = True
        self.category = "controller"
        self.joy_index = int(joy_index)
        self.instance_id = int(instance_id)

    @property
    def is_bluetooth(self):
        return self.kind == "Bluetooth Controller"

    @property
    def badge(self):
        return "BT CONTROLLER" if self.is_bluetooth else "CONTROLLER"

    def __repr__(self):
        return "ControllerDevice(%r, %r, index=%r, instance=%r)" % (
            self.id, self.name, self.joy_index, self.instance_id)


def _parse_input_devices(text):
    """Parse /proc/bus/input/devices text into KeyboardDevice entries."""
    devices = []
    for block in text.replace("\r\n", "\n").split("\n\n"):
        bus, name, handlers = "", "", ""
        for line in block.splitlines():
            if line.startswith("I:"):
                if "Bus=" in line:
                    bus = line.split("Bus=", 1)[1].split()[0]
            elif line.startswith("N: Name="):
                name = line.split("=", 1)[1].strip().strip('"')
            elif line.startswith("H: Handlers="):
                handlers = line.split("=", 1)[1].strip()
        tokens = handlers.split()
        if not name or "kbd" not in tokens:
            continue
        event = next((tok for tok in tokens if tok.startswith("event")), None)
        if not event:
            continue
        lower = name.lower()
        if any(word in lower for word in _INPUT_KEY_TYPES):
            continue
        blue = (bus == "0005" or "bluetooth" in lower or lower.startswith("bt ")
                or " bt " in lower or "bt-" in lower)
        devices.append(KeyboardDevice(event, "/dev/input/" + event, name,
                                      "Bluetooth" if blue else "Keyboard", bus,
                                      not blue, False))
    # Disambiguate identical names for the picker.
    counts = {}
    for dev in devices:
        counts[dev.name] = counts.get(dev.name, 0) + 1
        if counts[dev.name] > 1:
            dev.name = "%s (%d)" % (dev.name, counts[dev.name])
    return devices


def discover_keyboards(proc_text=None, check_readable=True):
    """Detect keyboards.  On Linux this reads /proc/bus/input/devices.

    If no keyboards can be detected (or on other platforms), two virtual
    keyboard entries are returned so Blue and Red can still each be linked.
    """
    if proc_text is None:
        try:
            with open("/proc/bus/input/devices", "r", encoding="utf-8", errors="replace") as fh:
                proc_text = fh.read()
        except OSError:
            proc_text = ""
    devices = _parse_input_devices(proc_text or "")
    if check_readable:
        for dev in devices:
            if not dev.path:
                continue
            try:
                fd = os.open(dev.path, os.O_RDONLY | os.O_NONBLOCK)
                os.close(fd)
                dev.readable = True
            except OSError:
                dev.readable = False
    if not devices:
        devices = [
            KeyboardDevice("virtual-1", "", "Keyboard 1", "Keyboard", "", True, False),
            KeyboardDevice("virtual-2", "", "Keyboard 2", "Keyboard", "", False, False),
        ]
    else:
        # Direct keyboards first (Blue defaults to a direct keyboard), then Bluetooth.
        devices.sort(key=lambda d: (0 if d.direct else 1))
    return devices


def _bluetooth_input_names():
    names = set()
    try:
        with open("/proc/bus/input/devices", "r", encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError:
        return names
    for block in text.replace("\r\n", "\n").split("\n\n"):
        bus, name = "", ""
        for line in block.splitlines():
            if line.startswith("I:") and "Bus=" in line:
                bus = line.split("Bus=", 1)[1].split()[0]
            elif line.startswith("N: Name="):
                name = line.split("=", 1)[1].strip().strip('"').lower()
        if bus == "0005" and name:
            names.add(name)
    return names


def discover_controllers():
    """Detect controllers through pygame's SDL joystick layer."""
    devices = []
    try:
        # Pump events so SDL notices controllers connected after launch.
        try:
            pygame.event.pump()
        except pygame.error:
            pass
        if not pygame.joystick.get_init():
            pygame.joystick.init()
        count = pygame.joystick.get_count()
    except pygame.error:
        return devices
    bt_names = _bluetooth_input_names()
    for i in range(count):
        try:
            joy = pygame.joystick.Joystick(i)
            joy.init()
            name = joy.get_name() or ("Controller %d" % (i + 1))
            inst = joy.get_instance_id() if hasattr(joy, "get_instance_id") else i
        except pygame.error:
            continue
        lname = name.lower()
        bluetooth = (lname in bt_names
                     or any(b and (b in lname or lname in b) for b in bt_names)
                     or "bluetooth" in lname)
        devices.append(ControllerDevice("joy:%s" % inst, name,
                                        joy_index=i, instance_id=inst, bluetooth=bluetooth))
    return devices


def discover_local_devices():
    """All Local 2P linkable devices: keyboards first, then controllers."""
    return discover_keyboards() + discover_controllers()


def _find_joystick(device):
    try:
        if not pygame.joystick.get_init():
            pygame.joystick.init()
        count = pygame.joystick.get_count()
        for i in range(count):
            joy = pygame.joystick.Joystick(i)
            joy.init()
            if hasattr(joy, "get_instance_id") and joy.get_instance_id() == device.instance_id:
                return joy
        if 0 <= device.joy_index < count:
            joy = pygame.joystick.Joystick(device.joy_index)
            joy.init()
            return joy
    except pygame.error:
        pass
    return None


def controller_input_state(joy):
    """Read (left, right, charge, buff) from a pygame joystick-like object.

    Left stick / D-pad move, A/B/X or either trigger charges/launches,
    Y (or LB) quick-activates the Stored buff.
    """
    try:
        left = right = charge = False
        naxes = joy.get_numaxes()
        x = joy.get_axis(0) if naxes > 0 else 0.0
        left = x < -0.35
        right = x > 0.35
        if joy.get_numhats() > 0:
            hx, _hy = joy.get_hat(0)
            left = left or hx < 0
            right = right or hx > 0
        nbuttons = joy.get_numbuttons()

        def btn(index):
            return index < nbuttons and bool(joy.get_button(index))

        left = left or btn(13)
        right = right or btn(14)
        charge = btn(0) or btn(1) or btn(2)
        for axis in (4, 5):
            if naxes > axis and joy.get_axis(axis) > 0.30:
                charge = True
        buff = btn(3) or btn(9)
        return left, right, charge, buff
    except pygame.error:
        return False, False, False, False


def controller_menu_state(joy):
    """Menu navigation from a controller: (dx, dy, confirm, back, start)."""
    try:
        dx = dy = 0
        naxes = joy.get_numaxes()
        ax = joy.get_axis(0) if naxes > 0 else 0.0
        ay = joy.get_axis(1) if naxes > 1 else 0.0
        if ax < -0.55:
            dx = -1
        elif ax > 0.55:
            dx = 1
        if ay < -0.55:
            dy = -1
        elif ay > 0.55:
            dy = 1
        if joy.get_numhats() > 0:
            hx, hy = joy.get_hat(0)
            if hx:
                dx = hx
            if hy:
                dy = hy
        nbuttons = joy.get_numbuttons()

        def btn(index):
            return index < nbuttons and bool(joy.get_button(index))

        if btn(14):
            dx = -1
        if btn(15):
            dx = 1
        if btn(12):
            dy = -1
        if btn(13):
            dy = 1
        return dx, dy, (btn(0) or btn(9)), btn(1), btn(9)
    except pygame.error:
        return 0, 0, False, False, False


class LocalInputManager:
    """Reads per-device keyboard state for Local 2P.

    Devices with readable Linux event nodes are captured individually so the
    two players can use separate (including Bluetooth) keyboards.  A selected
    device that is not readable falls back to the classic per-player key
    layouts from pygame's shared keyboard stream.
    """

    def __init__(self, blue_device=None, red_device=None):
        self.devices = {0: red_device, 1: blue_device}
        self.fds = {}
        self.partials = {}
        self.raw_active = [False, False]
        self.key_state = [
            {"left": False, "right": False, "charge": False},
            {"left": False, "right": False, "charge": False},
        ]
        self.joysticks = {}
        self.joy_active = [False, False]
        self.joy_prev_buff = [False, False]
        self.buff_queue = []
        self._open()

    def _open(self):
        self.close()
        for team in (0, 1):
            device = self.devices.get(team)
            if device is None:
                continue
            if getattr(device, "category", "keyboard") == "controller":
                joy = self.joysticks.get(device.id)
                if joy is None:
                    joy = _find_joystick(device)
                if joy is not None:
                    self.joysticks[device.id] = joy
                    self.joy_active[team] = True
                continue
            if not device.path:
                continue
            path = device.path
            if path not in self.fds:
                try:
                    self.fds[path] = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
                except OSError:
                    self.fds[path] = None
            ok = self.fds.get(path) is not None
            self.raw_active[team] = ok
            if ok:
                self.partials.setdefault(path, b"")

    def close(self):
        for fd in self.fds.values():
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass
        self.fds = {}
        self.partials = {}
        self.raw_active = [False, False]
        self.key_state = [
            {"left": False, "right": False, "charge": False},
            {"left": False, "right": False, "charge": False},
        ]
        self.joysticks = {}
        self.joy_active = [False, False]
        self.joy_prev_buff = [False, False]

    def team_raw_active(self, team):
        return bool(self.raw_active[team])

    def team_controller_active(self, team):
        return bool(self.joy_active[team])

    @staticmethod
    def _is_controller_device(device):
        return getattr(device, "category", "keyboard") == "controller"

    def keyboard_regular(self, team):
        """True when this team's keyboard is not shared with another keyboard
        player, so it can use the regular controls (A/D or arrows, Space,
        Q/E for its own Stored buff).  This is the case when the rival is on
        an active controller, or when both keyboards are captured separately."""
        device = self.devices.get(team)
        if device is None or self._is_controller_device(device):
            return False
        other = self.devices.get(1 - team)
        if other is not None and self._is_controller_device(other):
            return bool(self.joy_active[1 - team])
        if other is None:
            return bool(self.raw_active[team])
        same_device = other is device or (
            getattr(device, "path", "") and getattr(device, "path", "") == getattr(other, "path", ""))
        if same_device:
            return False
        if not (self.raw_active[team] and self.raw_active[1 - team]):
            return False
        return True

    def _layouts(self, team):
        if self.keyboard_regular(team):
            return {
                "left": (_KEY_A, _KEY_LEFT),
                "right": (_KEY_D, _KEY_RIGHT),
                "charge": (_KEY_SPACE, _KEY_RIGHTSHIFT, _KEY_ENTER, _KEY_KPENTER),
                "buff": (_KEY_Q, _KEY_E),
            }
        if team == 0:
            return {"left": (_KEY_A,), "right": (_KEY_D,), "charge": (_KEY_SPACE,),
                    "buff": (_KEY_Q,)}
        return {"left": (_KEY_LEFT,), "right": (_KEY_RIGHT,),
                "charge": (_KEY_RIGHTSHIFT, _KEY_ENTER, _KEY_KPENTER), "buff": (_KEY_E,)}

    def _handle_key(self, path, code, value):
        down = value != 0
        edge = (value == 1)
        for team in (0, 1):
            device = self.devices.get(team)
            if not self.raw_active[team] or device is None or device.path != path:
                continue
            lay = self._layouts(team)
            state = self.key_state[team]
            if code in lay["left"]:
                state["left"] = down
            elif code in lay["right"]:
                state["right"] = down
            elif code in lay["charge"]:
                state["charge"] = down
            elif code in lay["buff"] and edge:
                self.buff_queue.append(team)

    def poll(self):
        """Drain device event nodes and return teams that pressed their buff key."""
        for path, fd in list(self.fds.items()):
            if fd is None:
                continue
            while True:
                try:
                    ready, _, _ = select.select([fd], [], [], 0)
                except (OSError, ValueError):
                    break
                if not ready:
                    break
                try:
                    data = os.read(fd, 4096)
                except (BlockingIOError, InterruptedError):
                    break
                except OSError:
                    break
                if not data:
                    break
                buf = self.partials.get(path, b"") + data
                size = _INPUT_EVENT.size
                while len(buf) >= size:
                    chunk, buf = buf[:size], buf[size:]
                    try:
                        _sec, _usec, ev_type, code, value = _INPUT_EVENT.unpack(chunk)
                    except struct.error:
                        continue
                    if ev_type == 1:
                        self._handle_key(path, code, value)
                self.partials[path] = buf
        # Controller buff-button edges.
        for team in (0, 1):
            if not self.joy_active[team]:
                continue
            device = self.devices.get(team)
            joy = self.joysticks.get(device.id) if device is not None else None
            if joy is None:
                continue
            _left, _right, _charge, buff = controller_input_state(joy)
            if buff and not self.joy_prev_buff[team]:
                self.buff_queue.append(team)
            self.joy_prev_buff[team] = buff
        out = self.buff_queue
        self.buff_queue = []
        return out

    def read_inputs(self, keys):
        results = []
        for team in (0, 1):
            device = self.devices.get(team)
            if (getattr(device, "category", "keyboard") == "controller"
                    and self.joy_active[team]):
                joy = self.joysticks.get(device.id)
                left, right, charge, _buff = controller_input_state(joy) if joy is not None else (False, False, False, False)
                results.append(InputState(left, right, charge))
            elif self.raw_active[team]:
                st = self.key_state[team]
                results.append(InputState(st["left"], st["right"], st["charge"]))
            elif self.keyboard_regular(team):
                results.append(InputState(
                    keys[pygame.K_a] or keys[pygame.K_LEFT],
                    keys[pygame.K_d] or keys[pygame.K_RIGHT],
                    keys[pygame.K_SPACE] or keys[pygame.K_RSHIFT]
                    or keys[pygame.K_RETURN] or keys[pygame.K_KP_ENTER]))
            elif team == 0:
                results.append(InputState(keys[pygame.K_a], keys[pygame.K_d], keys[pygame.K_SPACE]))
            else:
                results.append(InputState(keys[pygame.K_LEFT], keys[pygame.K_RIGHT],
                                          keys[pygame.K_RSHIFT] or keys[pygame.K_RETURN]))
        return results[0], results[1]


# ---------------------------------------------------------------------------
# Drawing helpers
# ---------------------------------------------------------------------------

_FONT_CACHE = {}
_GLOW_CACHE = {}
_GLOW_TEXT_CACHE = {}
_SANS = "dejavusans,liberation sans,arial,freesans,segoeui"
_MONO = "dejavusansmono,liberation mono,couriernew,freemono,consolas"


def get_font(size, bold=False, mono=False):
    key = (int(size), bool(bold), bool(mono))
    font = _FONT_CACHE.get(key)
    if font is None:
        path = pygame.font.match_font(_MONO if mono else _SANS, bold=bold)
        if path:
            font = pygame.font.Font(path, int(size))
        else:
            font = pygame.font.Font(None, int(size))
            font.set_bold(bool(bold))
        _FONT_CACHE[key] = font
    return font


def render_text(text, size, color, bold=False, mono=False):
    return get_font(size, bold=bold, mono=mono).render(str(text), True, color)


def draw_text(surf, text, size, color, pos, anchor="topleft", bold=False, mono=False, alpha=255):
    img = render_text(text, size, color, bold=bold, mono=mono)
    if alpha < 255:
        img.set_alpha(alpha)
    rect = img.get_rect(**{anchor: pos})
    surf.blit(img, rect)
    return rect


def _render_spaced(text, size, color, bold, mono, spacing):
    font = get_font(size, bold=bold, mono=mono)
    text = str(text)
    if not spacing:
        return font.render(text, True, color)
    glyphs = [font.render(ch, True, color) for ch in text]
    width = sum(g.get_width() for g in glyphs) + spacing * max(0, len(glyphs) - 1)
    height = font.get_height()
    out = pygame.Surface((max(1, width), height), pygame.SRCALPHA)
    x = 0
    for glyph in glyphs:
        out.blit(glyph, (x, 0))
        x += glyph.get_width() + spacing
    return out


def draw_spaced(surf, text, size, color, pos, anchor="topleft", bold=True, mono=False,
                spacing=2, alpha=255, shadow=None):
    img = _render_spaced(text, size, color, bold, mono, spacing)
    if shadow is not None:
        sh = _render_spaced(text, size, shadow[0], bold, mono, spacing)
        sh.set_alpha(shadow[1])
        srect = sh.get_rect(**{anchor: (pos[0] + 2, pos[1] + 3)})
        surf.blit(sh, srect)
    if alpha < 255:
        img.set_alpha(alpha)
    rect = img.get_rect(**{anchor: pos})
    surf.blit(img, rect)
    return rect


def draw_glow_text(surf, text, size, color, center, glow_color=None, radius=10,
                   bold=True, mono=False, spacing=0, glow_strength=105):
    """Centred text with a soft halo.  Results are cached."""
    key = (str(text), int(size), tuple(color), tuple(glow_color or color),
           int(radius), bool(bold), bool(mono), int(spacing), int(glow_strength))
    entry = _GLOW_TEXT_CACHE.get(key)
    if entry is None:
        if len(_GLOW_TEXT_CACHE) > 400:
            _GLOW_TEXT_CACHE.clear()
        main = _render_spaced(text, size, color, bold, mono, spacing)
        halo_glyphs = _render_spaced(text, size, glow_color or color, bold, mono, spacing)
        pad = max(4, int(radius) * 2 + 2)
        size_out = (main.get_width() + pad * 2, main.get_height() + pad * 2)
        halo_src = pygame.Surface(size_out, pygame.SRCALPHA)
        halo_src.blit(halo_glyphs, (pad, pad))
        out = pygame.Surface(size_out, pygame.SRCALPHA)
        # Blur by down/up-sampling at several scales: a smooth neon halo.
        for factor, strength in ((10.0, 1.55), (4.5, 1.05), (2.2, 0.55)):
            sw = max(1, int(size_out[0] / factor))
            sh = max(1, int(size_out[1] / factor))
            soft = pygame.transform.smoothscale(halo_src, (sw, sh))
            soft = pygame.transform.smoothscale(soft, size_out)
            soft.set_alpha(int(clamp(glow_strength * strength, 0, 255)))
            out.blit(soft, (0, 0))
        out.blit(main, (pad, pad))
        entry = out
        _GLOW_TEXT_CACHE[key] = entry
    rect = entry.get_rect(center=(int(center[0]), int(center[1])))
    surf.blit(entry, rect)
    return rect


def blit_glow(surf, color, x, y, radius, alpha=150):
    radius = int(round(radius))
    if radius < 2 or alpha <= 0:
        return
    color = tuple(color[:3])
    key = (color, radius)
    glow = _GLOW_CACHE.get(key)
    if glow is None:
        if len(_GLOW_CACHE) > 500:
            _GLOW_CACHE.clear()
        size = radius * 2
        glow = pygame.Surface((size, size), pygame.SRCALPHA)
        for rr in range(radius, 0, -1):
            frac = rr / float(radius)
            a = int(210 * ((1.0 - frac) ** 1.7))
            if a <= 0:
                continue
            pygame.draw.circle(glow, (*color, a), (radius, radius), rr)
        _GLOW_CACHE[key] = glow
    glow.set_alpha(int(clamp(alpha, 0, 255)))
    surf.blit(glow, (int(round(x - radius)), int(round(y - radius))))


def draw_panel(surf, rect, fill=PANEL, alpha=235, border=BORDER, radius=16, width=1):
    rect = pygame.Rect(rect)
    layer = pygame.Surface((rect.w, rect.h), pygame.SRCALPHA)
    r = min(radius, rect.w // 2, rect.h // 2)
    pygame.draw.rect(layer, (*fill[:3], int(alpha)), (0, 0, rect.w, rect.h), border_radius=r)
    if border is not None and width > 0:
        pygame.draw.rect(layer, (*border[:3], 255), (0, 0, rect.w, rect.h), width=width, border_radius=r)
    surf.blit(layer, rect.topleft)


def draw_keycap(surf, label, x, y, h=28, accent=None, font_size=13, min_w=28):
    font = get_font(font_size, bold=True, mono=True)
    width = max(min_w, font.size(label)[0] + 16)
    rect = pygame.Rect(int(x), int(y), int(width), int(h))
    lip = (7, 10, 20)
    base = (20, 27, 47) if accent is None else lerp_color((22, 28, 44), accent, 0.16)
    edge = (72, 92, 136) if accent is None else accent
    ink = (222, 232, 250) if accent is None else lerp_color(accent, (255, 255, 255), 0.55)
    pygame.draw.rect(surf, lip, (rect.x, rect.y + 2, rect.w, rect.h), border_radius=7)
    pygame.draw.rect(surf, base, rect, border_radius=7)
    pygame.draw.rect(surf, edge, rect, width=1, border_radius=7)
    draw_text(surf, label, font_size, ink, rect.center, anchor="center", bold=True, mono=True)
    return rect


def draw_button(surf, rect, label, sub=None, accent=BLUE, selected=False, disabled=False):
    rect = pygame.Rect(rect)
    radius = 14
    if disabled:
        fill, border, text_color, sub_color = (12, 16, 28), (44, 54, 78), (112, 126, 154), (84, 96, 124)
    elif selected:
        fill = lerp_color((16, 24, 46), accent, 0.16)
        border, text_color, sub_color = accent, (255, 255, 255), lerp_color(accent, (255, 255, 255), 0.35)
    else:
        fill = (12, 18, 36)
        border, text_color, sub_color = lerp_color(BORDER, accent, 0.22), INK, DIM
    if selected and not disabled:
        blit_glow(surf, accent, rect.x + 10, rect.centery, max(24, rect.h // 2 + 8), alpha=42)
    draw_panel(surf, rect, fill=fill, alpha=242, border=border, radius=radius, width=2 if selected and not disabled else 1)
    if selected and not disabled:
        bar = pygame.Rect(rect.x, rect.y + 10, 4, rect.h - 20)
        pygame.draw.rect(surf, accent, bar, border_radius=2)
        tip_x = rect.right - 26
        pygame.draw.polygon(surf, accent, [(tip_x - 5, rect.centery - 7), (tip_x + 6, rect.centery), (tip_x - 5, rect.centery + 7)])
    text_x = rect.x + 26
    if sub:
        draw_text(surf, label, 21, text_color, (text_x, rect.y + rect.h // 2 - 12), anchor="midleft", bold=True)
        draw_text(surf, sub, 12, sub_color, (text_x + 1, rect.y + rect.h // 2 + 14), anchor="midleft", mono=True)
    else:
        draw_text(surf, label, 20, text_color, (text_x, rect.centery), anchor="midleft", bold=True)


def make_stars():
    rng = random.Random(1977)
    stars = []
    for _ in range(230):
        x = rng.uniform(0, WIDTH)
        y = rng.uniform(0, HEIGHT)
        tier = rng.random()
        if tier < 0.66:
            radius, base = rng.uniform(0.8, 1.45), rng.uniform(125, 225)
            sparkle = False
        elif tier < 0.93:
            radius, base = rng.uniform(1.6, 2.15), rng.uniform(180, 255)
            sparkle = False
        else:
            radius, base = rng.uniform(2.3, 3.0), 255.0
            sparkle = False
        color = rng.choice((STAR_YELLOW, STAR_YELLOW, STAR_PALE, STAR_GOLD))
        stars.append((x, y, radius, color, base, rng.uniform(0.5, 2.1), rng.uniform(0, math.tau), sparkle))
    # A handful of hand-placed sparkle stars keep the composition lively.
    for x, y, radius in ((72, 118, 4.4), (1196, 84, 4.8), (118, 648, 4.0),
                         (1174, 606, 4.2), (248, 286, 3.2), (1042, 300, 3.3),
                         (1000, 52, 3.0), (292, 522, 3.0), (392, 40, 2.6),
                         (884, 708, 2.8)):
        stars.append((x, y, radius, STAR_YELLOW, 255.0, rng.uniform(0.8, 1.8), rng.uniform(0, math.tau), True))
    return stars


def draw_space(surf, now, stars):
    """Black space with yellow stars."""
    surf.fill(BG_BLACK)
    for x, y, radius, color, base, speed, phase, sparkle in stars:
        twinkle = 0.72 + 0.28 * math.sin(now * speed + phase)
        a = base * twinkle
        if sparkle:
            blit_glow(surf, color, x, y, radius * 5.0, alpha=int(a * 0.30))
            c = tuple(int(ch * a / 255.0) for ch in color)
            arm = radius * 2.8
            pygame.draw.line(surf, c, (int(x - arm), int(y)), (int(x + arm), int(y)), 1)
            pygame.draw.line(surf, c, (int(x), int(y - arm)), (int(x), int(y + arm)), 1)
            inner = tuple(int(ch * min(1.0, a / 220.0)) for ch in (255, 248, 214))
            pygame.draw.circle(surf, inner, (int(x), int(y)), max(1, int(radius * 0.45)))
        else:
            if radius >= 1.9:
                blit_glow(surf, color, x, y, radius * 3.8, alpha=int(a * 0.22))
            c = tuple(int(ch * a / 255.0) for ch in color)
            pygame.draw.circle(surf, c, (int(round(x)), int(round(y))), max(1, int(round(radius))))


# ---------------------------------------------------------------------------
# Arena, paddle and puck rendering
# ---------------------------------------------------------------------------

ARENA_RECT = pygame.Rect(ARENA_LEFT, ARENA_TOP, ARENA_W, ARENA_H)
CARD_L = pygame.Rect(28, 84, 262, 322)
CARD_R = pygame.Rect(990, 84, 262, 322)
HELP_L = pygame.Rect(28, 422, 262, 266)
HELP_R = pygame.Rect(990, 422, 262, 266)
RAIL_L_RECT = pygame.Rect(ARENA_LEFT - RAIL_W, ARENA_TOP - 14, RAIL_W, ARENA_H + 28)
RAIL_R_RECT = pygame.Rect(ARENA_RIGHT, ARENA_TOP - 14, RAIL_W, ARENA_H + 28)
GOAL_TOP_RECT = pygame.Rect(int(GOAL_L), ARENA_TOP - POCKET_DEPTH, int(GOAL_W), POCKET_DEPTH + 2)
GOAL_BOT_RECT = pygame.Rect(int(GOAL_L), ARENA_BOTTOM - 2, int(GOAL_W), POCKET_DEPTH + 2)
# Central strip containing the whole rink below the header.  Flipping it
# vertically (mirroring around the arena's centre line) gives the LAN host
# RED's point of view without touching the HUD or letting the flipped rink
# spill into the header.
FLIP_RECT = pygame.Rect(ARENA_LEFT - RAIL_W - 16, 60, ARENA_W + 2 * (RAIL_W + 16), HEIGHT - 60)

_METAL_CACHE = {}
_FLOOR_LAYER = None
_METAL_STOPS = (
    (0.00, (20, 26, 40)), (0.10, (72, 86, 110)), (0.28, (170, 190, 218)),
    (0.44, (104, 120, 146)), (0.68, (52, 64, 86)), (0.86, (138, 158, 186)),
    (1.00, (22, 28, 42)),
)


def _gradient_at(t):
    for i in range(len(_METAL_STOPS) - 1):
        t0, c0 = _METAL_STOPS[i]
        t1, c1 = _METAL_STOPS[i + 1]
        if t <= t1:
            return lerp_color(c0, c1, (t - t0) / (t1 - t0))
    return _METAL_STOPS[-1][1]


def get_metal_surface(w, h, horizontal=False):
    key = (int(w), int(h), bool(horizontal))
    cached = _METAL_CACHE.get(key)
    if cached is not None:
        return cached
    base = pygame.Surface((int(w), int(h)), pygame.SRCALPHA)
    if horizontal:
        for y in range(int(h)):
            color = _gradient_at(y / max(1, h - 1))
            pygame.draw.line(base, (*color, 255), (0, y), (w, y))
    else:
        for x in range(int(w)):
            color = _gradient_at(x / max(1, w - 1))
            pygame.draw.line(base, (*color, 255), (x, 0), (x, h))
    mask = pygame.Surface((int(w), int(h)), pygame.SRCALPHA)
    pygame.draw.rect(mask, (255, 255, 255, 255), (0, 0, int(w), int(h)),
                     border_radius=min(9, int(w) // 2, int(h) // 2))
    base.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    _METAL_CACHE[key] = base
    return base


def _hex_points(cx, cy, radius):
    points = []
    for i in range(6):
        ang = math.pi / 6.0 + i * math.pi / 3.0
        points.append((int(round(cx + math.cos(ang) * radius)), int(round(cy + math.sin(ang) * radius))))
    return points


def draw_bolt(surf, cx, cy, size=7.0):
    blit_glow(surf, BOLT_BLUE, cx, cy, size * 3.0, alpha=145)
    hexagon = _hex_points(cx, cy, size + 3.2)
    pygame.draw.polygon(surf, (122, 144, 178), hexagon)
    pygame.draw.polygon(surf, (28, 38, 58), hexagon, 2)
    pygame.draw.polygon(surf, (178, 198, 224), _hex_points(cx, cy - 0.4, size + 1.6), 1)
    pygame.draw.circle(surf, BOLT_DARK, (int(cx), int(cy)), int(size + 0.5))
    pygame.draw.circle(surf, (22, 122, 244), (int(cx), int(cy)), int(size - 0.6))
    pygame.draw.circle(surf, BOLT_BRIGHT, (int(cx - size * 0.25), int(cy - size * 0.25)), max(1, int(size * 0.33)))
    pygame.draw.circle(surf, (220, 246, 255), (int(cx - size * 0.34), int(cy - size * 0.34)), max(1, int(size * 0.16)))


def draw_rail(surf, rect, inner_side):
    """A vertical metal barrier with blue bolts. inner_side: +1 right, -1 left."""
    draw_panel(surf, rect.move(5, 6), fill=(0, 0, 0), alpha=130, border=None, radius=12)
    base = get_metal_surface(rect.w, rect.h, horizontal=False)
    surf.blit(base, rect.topleft)
    # Edge bevels
    pygame.draw.line(surf, (14, 18, 30), (rect.left + 1, rect.top + 12), (rect.left + 1, rect.bottom - 12), 2)
    pygame.draw.line(surf, (116, 138, 170), (rect.left + 4, rect.top + 10), (rect.left + 4, rect.bottom - 10), 1)
    pygame.draw.line(surf, (116, 138, 170), (rect.right - 4, rect.top + 10), (rect.right - 4, rect.bottom - 10), 1)
    # Panel seams every 72 px
    y = rect.top + 62
    while y < rect.bottom - 30:
        pygame.draw.line(surf, (18, 24, 38), (rect.left + 4, y), (rect.right - 4, y), 2)
        pygame.draw.line(surf, (146, 168, 198), (rect.left + 4, y + 2), (rect.right - 4, y + 2), 1)
        y += 72
    # Neon edge facing the rink
    edge_x = rect.right - 1 if inner_side > 0 else rect.left
    pygame.draw.line(surf, (62, 132, 232), (edge_x, rect.top + 14), (edge_x, rect.bottom - 14), 2)
    pygame.draw.line(surf, (186, 222, 255), (edge_x - inner_side, rect.top + 18), (edge_x - inner_side, rect.bottom - 18), 1)
    # Blue bolts
    count = 9
    for i in range(count):
        by = rect.top + 34 + (rect.h - 68) * i / (count - 1)
        draw_bolt(surf, rect.centerx, by, 7.4 if rect.h > 200 else 4.0)


def draw_goal_pocket(surf, rect, team, top, widened=False):
    team_col = team_rgb(team)
    accent = BUFF_YELLOW if widened else team_col
    deep = lerp_color((14, 6, 14), lerp_color(team_col, BUFF_YELLOW, 0.5) if widened else team_col, 0.13)
    pygame.draw.rect(surf, deep, rect, border_radius=4)
    inner = rect.inflate(-6, -6)
    old_clip = surf.get_clip()
    surf.set_clip(inner)
    net_col = lerp_color((18, 6, 16), accent, 0.52)
    for x in range(rect.left + 4, rect.right, 12):
        pygame.draw.line(surf, net_col, (x, rect.top), (x, rect.bottom), 1)
    for y in range(rect.top + 3, rect.bottom, 7):
        pygame.draw.line(surf, net_col, (rect.left, y), (rect.right, y), 1)
    surf.set_clip(old_clip)
    blit_glow(surf, accent, rect.centerx, rect.top + (5 if top else rect.h - 5), 100 if widened else 72,
              alpha=100 if widened else 58)
    back_y = rect.top + 3 if top else rect.bottom - 7
    pygame.draw.rect(surf, lerp_color(accent, PUCK_BRIGHT, 0.38 if widened else 0.18),
                     (rect.left + 5, back_y, rect.w - 10, 4), border_radius=2)
    frame = (118, 142, 178)
    # Side struts and back lip
    for x in (rect.left, rect.right - 3):
        pygame.draw.rect(surf, (38, 48, 70), (x - 1, rect.top - 1, 4, rect.h + 2), border_radius=2)
    if top:
        pygame.draw.rect(surf, frame, (rect.left - 2, rect.top - 3, rect.w + 4, 4), border_radius=2)
        pygame.draw.rect(surf, (208, 224, 244), (rect.left + 4, rect.top - 3, rect.w - 8, 1))
    else:
        pygame.draw.rect(surf, frame, (rect.left - 2, rect.bottom - 1, rect.w + 4, 4), border_radius=2)
        pygame.draw.rect(surf, (208, 224, 244), (rect.left + 4, rect.bottom + 1, rect.w - 8, 1))
    pygame.draw.rect(surf, lerp_color(accent, (255, 255, 255), 0.25), (rect.left + 4, rect.top + 2, rect.w - 8, rect.h - 4),
                     2 if widened else 1, border_radius=3)


def build_floor_layer():
    layer = pygame.Surface((ARENA_W, ARENA_H), pygame.SRCALPHA)
    for y in range(ARENA_H):
        t = y / (ARENA_H - 1)
        if t < 0.24:
            col = lerp_color((38, 10, 24, 152), (12, 11, 26, 178), t / 0.24)
        elif t < 0.52:
            col = lerp_color((12, 11, 26, 178), (5, 9, 20, 192), (t - 0.24) / 0.28)
        elif t < 0.78:
            col = lerp_color((5, 9, 20, 192), (8, 16, 36, 178), (t - 0.52) / 0.26)
        else:
            col = lerp_color((8, 16, 36, 178), (9, 20, 50, 152), (t - 0.78) / 0.22)
        pygame.draw.line(layer, col, (0, y), (ARENA_W, y))

    grid = pygame.Surface((ARENA_W, ARENA_H), pygame.SRCALPHA)
    cx, cy = ARENA_W // 2, ARENA_H // 2
    # Subtle orbital grid
    for gx in range(0, ARENA_W + 1, 74):
        pygame.draw.line(grid, (110, 150, 230, 16), (gx, 0), (gx, ARENA_H), 1)
    for gy in range(0, ARENA_H + 1, 74):
        pygame.draw.line(grid, (110, 150, 230, 16), (0, gy), (ARENA_W, gy), 1)
    # Centre line (dashed) and centre circle
    for x in range(0, ARENA_W, 30):
        pygame.draw.line(grid, (134, 208, 255, 76), (x, cy), (min(ARENA_W, x + 17), cy), 2)
    pygame.draw.circle(grid, (134, 208, 255, 64), (cx, cy), 68, 2)
    pygame.draw.circle(grid, (134, 208, 255, 28), (cx, cy), 54, 1)
    pygame.draw.circle(grid, (190, 230, 255, 105), (cx, cy), 4)
    # Goal creases
    crease = pygame.Rect(cx - 138, -138, 276, 276)
    pygame.draw.arc(grid, (255, 90, 120, 92), crease, 0.0, math.pi, 2)
    crease_b = pygame.Rect(cx - 138, ARENA_H - 138, 276, 276)
    pygame.draw.arc(grid, (86, 170, 255, 100), crease_b, math.pi, math.tau, 2)
    # Deflector lanes (dashed)
    for lane_y, col in ((int(RED_LANE_Y - ARENA_TOP), (255, 90, 120, 34)),
                        (int(BLUE_LANE_Y - ARENA_TOP), (86, 170, 255, 38))):
        for x in range(14, ARENA_W - 14, 26):
            pygame.draw.line(grid, col, (x, lane_y), (min(ARENA_W - 14, x + 12), lane_y), 1)
    layer.blit(grid, (0, 0))
    return layer


def draw_rink(surf, now, stars, goal_top_half=BASE_GOAL_HALF, goal_bottom_half=BASE_GOAL_HALF):
    """Everything behind the players: space, floor, goals and barriers.

    Goal halves come from the active buffs (Long widens the target goal).
    """
    top_l = int(round(CENTER_X - goal_top_half))
    top_r = int(round(CENTER_X + goal_top_half))
    bot_l = int(round(CENTER_X - goal_bottom_half))
    bot_r = int(round(CENTER_X + goal_bottom_half))
    top_widened = goal_top_half > BASE_GOAL_HALF + 0.01
    bottom_widened = goal_bottom_half > BASE_GOAL_HALF + 0.01
    draw_space(surf, now, stars)
    global _FLOOR_LAYER
    if _FLOOR_LAYER is None:
        _FLOOR_LAYER = build_floor_layer()
    # Soft team-coloured light spilling toward each goal.
    blit_glow(surf, RED, CENTER_X, ARENA_TOP + 14, 190, alpha=26)
    blit_glow(surf, BLUE, CENTER_X, ARENA_BOTTOM - 14, 190, alpha=28)
    # Outer neon frame glow
    frame = pygame.Surface((ARENA_W + 32, ARENA_H + 32), pygame.SRCALPHA)
    pygame.draw.rect(frame, (48, 116, 255, 34), (0, 0, frame.get_width(), frame.get_height()), 6, border_radius=16)
    surf.blit(frame, (ARENA_LEFT - 16, ARENA_TOP - 16))
    surf.blit(_FLOOR_LAYER, (ARENA_LEFT, ARENA_TOP))
    pygame.draw.rect(surf, (94, 132, 190), ARENA_RECT, 2)

    # Goal pockets behind the walls (Long buff widens the target goal)
    top_rect = pygame.Rect(top_l, ARENA_TOP - POCKET_DEPTH, top_r - top_l, POCKET_DEPTH + 2)
    bot_rect = pygame.Rect(bot_l, ARENA_BOTTOM - 2, bot_r - bot_l, POCKET_DEPTH + 2)
    draw_goal_pocket(surf, top_rect, 0, True, top_widened)
    draw_goal_pocket(surf, bot_rect, 1, False, bottom_widened)

    # Top and bottom bumpers (metal, blue bolts, team-coloured inner edge)
    for team, top, gl, gr in ((0, True, top_l, top_r), (1, False, bot_l, bot_r)):
        bar_y = ARENA_TOP - 8 if top else ARENA_BOTTOM
        team_col = RED if top else BLUE
        for x1, x2 in ((ARENA_LEFT, gl - 1), (gr + 1, ARENA_RIGHT)):
            x1, x2 = int(x1), int(x2)
            w = x2 - x1
            if w <= 0:
                continue
            base = get_metal_surface(w, 8, horizontal=True)
            surf.blit(base, (x1, bar_y))
            # tiny bolts along the bumper
            bx = x1 + 15
            while bx < x2 - 8:
                blit_glow(surf, BOLT_BLUE, bx, bar_y + 4, 7, alpha=70)
                pygame.draw.circle(surf, BOLT_DARK, (bx, bar_y + 4), 3)
                pygame.draw.circle(surf, BOLT_BLUE, (bx, bar_y + 4), 2)
                pygame.draw.circle(surf, BOLT_BRIGHT, (bx - 1, bar_y + 3), 1)
                bx += 46
            edge_y = bar_y + 7 if top else bar_y
            pygame.draw.line(surf, team_col, (x1 + 2, edge_y), (x2 - 2, edge_y), 2)
    # Steel goal posts with blue bolt centres
    posts = ((top_l, ARENA_TOP), (top_r, ARENA_TOP), (bot_l, ARENA_BOTTOM), (bot_r, ARENA_BOTTOM))
    for px, py in posts:
        blit_glow(surf, BOLT_BLUE, px, py, 19, alpha=95)
        pygame.draw.circle(surf, (26, 34, 52), (int(px), int(py)), 11)
        pygame.draw.circle(surf, (132, 154, 186), (int(px), int(py)), 9)
        pygame.draw.circle(surf, (184, 204, 230), (int(px - 1), int(py - 1)), 7, 1)
        pygame.draw.circle(surf, BOLT_DARK, (int(px), int(py)), 5)
        pygame.draw.circle(surf, (28, 138, 255), (int(px), int(py)), 4)
        pygame.draw.circle(surf, BOLT_BRIGHT, (int(px - 1), int(py - 1)), 2)
        pygame.draw.circle(surf, (230, 248, 255), (int(px - 1), int(py - 2)), 1)
    # Side barriers (the big metal thingies with blue bolts)
    draw_rail(surf, RAIL_L_RECT, +1)
    draw_rail(surf, RAIL_R_RECT, -1)


def draw_paddle_entity(surf, x, y, team, radius=PADDLE_R, charge=0.0, show_charge=True, now=0.0,
                       blackened=False):
    """Red / blue UFO deflectors: saucer hull, glowing rim lights, glass dome.
    A UFO blown up by a black bomb is rendered charred black."""
    x, y = int(round(x)), int(round(y))
    r = float(radius)
    red = team == 0
    if blackened:
        team_c, bright, light = (38, 38, 48), (124, 124, 144), (58, 58, 72)
        dark, rim, outline = (10, 10, 16), (4, 4, 8), (0, 0, 0)
        dome_light, dome_mid, dome_low, dome_rim = (138, 138, 156), (60, 60, 76), (16, 16, 24), (0, 0, 0)
    elif red:
        team_c, bright, light = RED, RED_BRIGHT, (255, 194, 204)
        dark, rim, outline = (102, 18, 42), (58, 8, 20), (26, 3, 10)
        dome_light, dome_mid, dome_low, dome_rim = (255, 242, 245), (255, 130, 148), (180, 30, 72), (60, 12, 30)
    else:
        team_c, bright, light = BLUE, BLUE_BRIGHT, (205, 234, 255)
        dark, rim, outline = (8, 32, 88), (6, 20, 60), (2, 7, 22)
        dome_light, dome_mid, dome_low, dome_rim = (242, 251, 255), (142, 208, 255), (30, 102, 208), (6, 20, 58)

    def circle(cx, cy, rad, color, width=0):
        rad = int(rad)
        if rad > 0:
            pygame.draw.circle(surf, color, (int(cx), int(cy)), rad, width)

    blit_glow(surf, team_c, x, y, r * 1.78, alpha=74 + int(42 * clamp(charge, 0, 1)))
    # Shadow and saucer hull
    circle(x + max(2, r * 0.09), y + max(3, r * 0.13), r, (2, 4, 11))
    circle(x, y, r, outline)
    circle(x, y, r - 1.2, rim)
    circle(x, y, r - 2.4, team_c)
    # Upper-left metallic sheen and lower-right shading
    sheen = pygame.Rect(x - int(r - 2), y - int(r - 2), int((r - 2) * 2), int((r - 2) * 2))
    if sheen.w > 8:
        pygame.draw.arc(surf, bright, sheen, 2.15, 3.55, max(2, int(r * 0.07)))
        pygame.draw.arc(surf, dark, sheen, 5.55, 6.75, max(2, int(r * 0.06)))
    # Saucer seam rings
    circle(x, y, r * 0.80, outline, max(2, int(round(r * 0.05))))
    circle(x, y, r * 0.765, bright, max(1, int(round(r * 0.026))))
    # Inner lifting-body disc
    circle(x, y, r * 0.73, rim)
    circle(x, y, r * 0.70, dark)
    circle(x, y, r * 0.64, team_c)
    inner_arc = pygame.Rect(x - int(r * 0.62), y - int(r * 0.62), int(r * 1.24), int(r * 1.24))
    if inner_arc.w > 8:
        pygame.draw.arc(surf, bright, inner_arc, 2.35, 3.75, max(1, int(r * 0.035)))
    # Running lights around the rim (slowly rotating)
    light_count = 7
    spin = now * 0.55
    for i in range(light_count):
        ang = -math.pi / 2.0 + spin + i * math.tau / light_count
        lx = x + math.cos(ang) * r * 0.865
        ly = y + math.sin(ang) * r * 0.865
        if blackened:
            lit = (132, 82, 48) if i % 2 == 0 else light
        else:
            lit = (255, 226, 122) if i % 2 == 0 else light
        blit_glow(surf, lit, lx, ly, r * 0.24, alpha=150)
        circle(lx, ly, r * 0.092, outline)
        circle(lx, ly, r * 0.070, lit)
        circle(lx - r * 0.022, ly - r * 0.022, r * 0.026, (255, 255, 255))
    # Glass cockpit dome, slightly raised on the saucer
    cy = y - r * 0.055
    circle(x, cy, r * 0.535, outline)
    circle(x, cy, r * 0.495, bright)
    circle(x, cy, r * 0.46, dark)
    circle(x, cy, r * 0.435, dome_rim)
    circle(x, cy, r * 0.40, dome_low)
    circle(x - r * 0.05, cy - r * 0.07, r * 0.32, dome_mid)
    circle(x - r * 0.10, cy - r * 0.12, r * 0.22, dome_light)
    circle(x - r * 0.14, cy - r * 0.17, r * 0.11, (255, 255, 255))
    circle(x - r * 0.23, cy - r * 0.02, r * 0.042, (235, 246, 255))
    circle(x, cy, r * 0.435, outline, max(1, int(round(r * 0.04))))
    # Tiny beacon inside the cockpit
    blit_glow(surf, light, x, cy, r * 0.30, alpha=105)
    circle(x, cy, r * 0.085, (245, 252, 255))
    circle(x, cy, r * 0.045, (255, 255, 255))

    if show_charge and charge > 0.002:
        charge = clamp(charge, 0.0, 1.0)
        ring_r = int(r + 11)
        full = charge >= 0.995
        blit_glow(surf, PUCK_YELLOW if full else team_c, x, y, ring_r + 25, alpha=34 + int(56 * charge))
        pygame.draw.circle(surf, (18, 26, 46), (x, y), ring_r, 4)
        pygame.draw.circle(surf, (52, 66, 102), (x, y), ring_r + 3, 1)
        count = max(2, int(charge * 72))
        col = PUCK_BRIGHT if full else lerp_color(team_c, PUCK_YELLOW, 0.72)
        for i in range(count + 1):
            ang = -math.pi / 2.0 + math.tau * charge * i / count
            px = x + math.cos(ang) * ring_r
            py = y + math.sin(ang) * ring_r
            pygame.draw.circle(surf, col, (int(px), int(py)), 3 if full else 2)
        lead_ang = -math.pi / 2.0 + math.tau * charge
        lx = x + math.cos(lead_ang) * ring_r
        ly = y + math.sin(lead_ang) * ring_r
        pygame.draw.circle(surf, (255, 255, 255), (int(lx), int(ly)), 4 if full else 3)


def draw_puck_entity(surf, x, y, radius=PUCK_R):
    x, y = int(round(x)), int(round(y))
    r = float(radius)
    blit_glow(surf, (255, 214, 54), x, y, r * 3.5, alpha=125)
    pygame.draw.circle(surf, (74, 48, 6), (x, y), int(round(r + 1.5)))
    pygame.draw.circle(surf, (244, 196, 38), (x - 1, y), int(round(r)))
    pygame.draw.circle(surf, PUCK_YELLOW, (x - 1, y - 1), int(round(r - 1.5)))
    pygame.draw.circle(surf, (255, 234, 104), (x - 2, y - 2), int(round(r - 4.5)))
    pygame.draw.circle(surf, PUCK_BRIGHT, (x - 4, y - 4), max(1, int(round(r * 0.38))))
    pygame.draw.circle(surf, (255, 252, 226), (x - 5, y - 5), max(1, int(round(r * 0.17))))
    pygame.draw.circle(surf, (255, 246, 184), (x, y), int(round(r)), 1)


def draw_buff_badge(surf, kind, x, y, size=13):
    """Small square badge used in the HUD buff row."""
    kind = int(kind)
    if not (0 <= kind < len(BUFF_NAMES)):
        return pygame.Rect(int(x), int(y), size, size)
    col, bright, dark = BUFF_COLORS[kind], BUFF_BRIGHT[kind], BUFF_DARK[kind]
    rect = pygame.Rect(int(x), int(y), int(size), int(size))
    pygame.draw.rect(surf, dark, rect, border_radius=3)
    pygame.draw.rect(surf, col, rect.inflate(-2, -2), border_radius=2)
    pygame.draw.rect(surf, bright, rect, 1, border_radius=3)
    draw_text(surf, BUFF_BADGE_LETTERS[kind], 9, (255, 255, 255), rect.center, anchor="center",
              bold=True, mono=True)
    return rect


def draw_field_debuff(surf, fx, buff, now):
    """Black bomb hazard: [owner, x, y, ttl, age]. Explodes the owner's UFO."""
    if buff is None or len(buff) < 5:
        return
    _owner, bx, by, ttl, age = buff[:5]
    x, y = int(round(bx)), int(round(by))
    grow = clamp(float(age) / 0.24, 0.0, 1.0)
    pop = 0.35 + 0.65 * ease_out_back(grow)
    blink = 1.0
    if ttl <= BUFF_BLINK_TIME:
        wave = 0.5 + 0.5 * math.sin(now * 18.0 + 2.1 + bx * 0.03)
        blink = 0.25 + 0.75 * wave
    half = max(4, int(round(BUFF_HALF * pop)))
    pulse = 0.5 + 0.5 * math.sin(now * 5.5 + bx * 0.03)
    red, red_bright, bone, hole = (255, 48, 78), (255, 176, 188), (244, 244, 251), (10, 10, 18)
    blit_glow(surf, red, x, y, int(46 * pop) + 8, alpha=int((105 + 35 * pulse) * blink))

    if age < 0.42:
        prog = clamp(float(age) / 0.42, 0.0, 1.0)
        ring_r = int(BUFF_HALF + 38.0 * ease_out_cubic(prog))
        ring_a = int(185 * (1.0 - prog))
        fx.fill((0, 0, 0, 0))
        pygame.draw.circle(fx, (*red, ring_a), (x, y), max(2, ring_r), 2)
        old_clip = surf.get_clip()
        surf.set_clip(ARENA_RECT.inflate(4, 4))
        surf.blit(fx, (0, 0))
        surf.set_clip(old_clip)

    if blink < 1.0:
        shade = (4, 7, 16)
        red = lerp_color(red, shade, 1.0 - blink)
        red_bright = lerp_color(red_bright, shade, 1.0 - blink)
        bone = lerp_color(bone, shade, 1.0 - blink)
    corner = max(3, int(half * 0.32))
    rect = pygame.Rect(x - half, y - half, half * 2, half * 2)
    pygame.draw.rect(surf, (2, 4, 11), rect.move(max(2, half // 9), max(3, half // 8)), border_radius=corner)
    pygame.draw.rect(surf, red_bright, rect, border_radius=corner)
    pygame.draw.rect(surf, red, rect.inflate(-4, -4), border_radius=max(2, corner - 1))
    pygame.draw.rect(surf, (6, 6, 10), rect.inflate(-8, -8), border_radius=max(2, corner - 2))
    pygame.draw.rect(surf, (16, 16, 24), rect.inflate(-12, -12), border_radius=max(2, corner - 2))

    # White skull icon.
    r = half * 0.40
    head_y = int(round(y - half * 0.06))
    pygame.draw.circle(surf, bone, (x, head_y), max(1, int(round(r))))
    jaw = pygame.Rect(int(round(x - r * 0.64)), int(round(y + r * 0.26)), max(2, int(round(r * 1.28))),
                      max(2, int(round(r * 0.80))))
    pygame.draw.rect(surf, bone, jaw, border_radius=2)
    er = max(1, int(round(r * 0.24)))
    pygame.draw.circle(surf, hole, (int(round(x - r * 0.40)), int(round(y - half * 0.08))), er)
    pygame.draw.circle(surf, hole, (int(round(x + r * 0.40)), int(round(y - half * 0.08))), er)
    pygame.draw.polygon(surf, hole, (
        (x, int(round(y + r * 0.06))), (int(round(x - r * 0.13)), int(round(y + r * 0.30))),
        (int(round(x + r * 0.13)), int(round(y + r * 0.30))),
    ))
    tw = max(1, int(round(r * 0.12)))
    for dx in (-r * 0.30, 0.0, r * 0.30):
        tx = int(round(x + dx))
        pygame.draw.line(surf, hole, (tx, int(round(y + r * 0.55))), (tx, int(round(y + r * 0.98))), tw)


def draw_field_buff(surf, fx, buff, now):
    """A collectible square on the ice: [owner, kind, x, y, ttl, age]."""
    if buff is None or len(buff) < 6:
        return
    _owner, kind, bx, by, ttl, age = buff[:6]
    kind = int(kind)
    if not (0 <= kind < len(BUFF_NAMES)):
        return
    col, bright, dark = BUFF_COLORS[kind], BUFF_BRIGHT[kind], BUFF_DARK[kind]
    x, y = int(round(bx)), int(round(by))
    grow = clamp(float(age) / 0.24, 0.0, 1.0)
    pop = 0.35 + 0.65 * ease_out_back(grow)
    # Solid while 3 s remain, then blink for the final 2 s before vanishing.
    blink = 1.0
    if ttl <= BUFF_BLINK_TIME:
        wave = 0.5 + 0.5 * math.sin(now * 18.0 + kind * 2.1 + bx * 0.03)
        blink = 0.25 + 0.75 * wave
    half = max(4, int(round(BUFF_HALF * pop)))
    pulse = 0.5 + 0.5 * math.sin(now * 4.2 + bx * 0.02 + kind * 1.7)
    blit_glow(surf, col, x, y, int(43 * pop) + 8, alpha=int((94 + 24 * pulse) * blink))

    if age < 0.42:
        prog = clamp(float(age) / 0.42, 0.0, 1.0)
        ring_r = int(BUFF_HALF + 38.0 * ease_out_cubic(prog))
        ring_a = int(185 * (1.0 - prog))
        fx.fill((0, 0, 0, 0))
        pygame.draw.circle(fx, (*col, ring_a), (x, y), max(2, ring_r), 2)
        old_clip = surf.get_clip()
        surf.set_clip(ARENA_RECT.inflate(4, 4))
        surf.blit(fx, (0, 0))
        surf.set_clip(old_clip)

    # Fade the whole square towards the dark rink while it blinks.
    if blink < 1.0:
        shade = (4, 7, 16)
        col = lerp_color(col, shade, 1.0 - blink)
        bright = lerp_color(bright, shade, 1.0 - blink)
        dark = lerp_color(dark, shade, 1.0 - blink)
    ink = lerp_color((255, 250, 228), (4, 7, 16), 1.0 - blink)

    corner = max(3, int(half * 0.32))
    rect = pygame.Rect(x - half, y - half, half * 2, half * 2)
    pygame.draw.rect(surf, (2, 4, 11), rect.move(max(2, half // 9), max(3, half // 8)), border_radius=corner)
    pygame.draw.rect(surf, bright, rect, border_radius=corner)
    pygame.draw.rect(surf, col, rect.inflate(-4, -4), border_radius=max(2, corner - 1))
    inset = max(8, half // 2)
    inner = rect.inflate(-inset, -inset)
    pygame.draw.rect(surf, lerp_color(dark, col, 0.24), inner, border_radius=max(2, corner - 2))
    pygame.draw.line(surf, bright, (inner.x + 4, inner.y + 2), (inner.right - 4, inner.y + 2), 1)

    if kind == BUFF_FAST:
        sx, sy = half * 0.60, half * 0.66
        pts = ((0.16, -0.98), (-0.66, 0.08), (-0.10, 0.08), (-0.26, 0.98), (0.68, -0.16), (0.10, -0.16))
        poly = [(int(round(x + px * sx)), int(round(y + py * sy))) for px, py in pts]
        pygame.draw.polygon(surf, ink, poly)
        pygame.draw.polygon(surf, dark, poly, 1)
    elif kind == BUFF_TINI:
        # A small cube with four arrows pressing inward.
        small = pygame.Rect(0, 0, int(half * 0.62), int(half * 0.62))
        small.center = (x, y)
        pygame.draw.rect(surf, ink, small, border_radius=2)
        for dx, dy in ((0, -1), (1, 0), (0, 1), (-1, 0)):
            px, py = -dy, dx
            base_x, base_y = x + dx * half * 0.74, y + dy * half * 0.74
            tri = (
                (int(round(x + dx * half * 0.40)), int(round(y + dy * half * 0.40))),
                (int(round(base_x + px * half * 0.19)), int(round(base_y + py * half * 0.19))),
                (int(round(base_x - px * half * 0.19)), int(round(base_y - py * half * 0.19))),
            )
            pygame.draw.polygon(surf, bright, tri)
    elif kind == BUFF_BIG:
        # Big: bold plus with corner brackets.
        arm = half * 0.44
        bar = max(4, int(half * 0.32))
        pygame.draw.rect(surf, ink, (x - bar // 2, y - int(arm), bar, int(arm * 2)), border_radius=2)
        pygame.draw.rect(surf, ink, (x - int(arm), y - bar // 2, int(arm * 2), bar), border_radius=2)
        bracket = int(half * 0.42)
        off = int(half * 0.67)
        for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
            cx0, cy0 = x + sx * off, y + sy * off
            pygame.draw.line(surf, bright, (cx0, cy0), (cx0 - sx * bracket, cy0), 2)
            pygame.draw.line(surf, bright, (cx0, cy0), (cx0, cy0 - sy * bracket), 2)
    elif kind == BUFF_FIELD:
        # FIELD: shield protecting the holder's goal.
        w, h = half * 0.74, half * 0.84
        shield = (
            (x, int(y - h * 0.52)), (int(x + w * 0.50), int(y - h * 0.28)),
            (int(x + w * 0.50), int(y + h * 0.06)), (int(x + w * 0.30), int(y + h * 0.36)),
            (x, int(y + h * 0.52)), (int(x - w * 0.30), int(y + h * 0.36)),
            (int(x - w * 0.50), int(y + h * 0.06)), (int(x - w * 0.50), int(y - h * 0.28)),
        )
        pygame.draw.polygon(surf, ink, shield)
        pygame.draw.polygon(surf, dark, shield, 1)
        pygame.draw.line(surf, col, (x, int(y - h * 0.26)), (x, int(y + h * 0.25)), 2)
    elif kind == BUFF_DISARM:
        # DISARM: bold X (rival cannot collect buffs).
        s = half * 0.36
        for col_x, width in ((dark, max(3, int(half * 0.30))), (lerp_color(ink, (255, 230, 234), 0.5), max(2, int(half * 0.18)))):
            pygame.draw.line(surf, col_x, (int(x - s), int(y - s)), (int(x + s), int(y + s)), width)
            pygame.draw.line(surf, col_x, (int(x + s), int(y - s)), (int(x - s), int(y + s)), width)
    elif kind == BUFF_LONG:
        # LONG: goal posts with outward arrows (wider target goal).
        post_h = half * 0.78
        post_w = max(3, int(half * 0.15))
        off = int(half * 0.58)
        for sx in (-1, 1):
            pygame.draw.rect(surf, ink, (int(x + sx * off - post_w / 2), int(y - post_h / 2), post_w, int(post_h)),
                             border_radius=2)
        tip_l = int(x - off + post_w / 2 + 1)
        tip_r = int(x + off - post_w / 2 - 1)
        pygame.draw.line(surf, ink, (tip_l, y), (tip_r, y), 2)
        wing = int(half * 0.27)
        pygame.draw.polygon(surf, ink, ((tip_l, y), (tip_l + 7, y - wing), (tip_l + 7, y + wing)))
        pygame.draw.polygon(surf, ink, ((tip_r, y), (tip_r - 7, y - wing), (tip_r - 7, y + wing)))
    elif kind == BUFF_SLOW:
        # SLOW: hourglass (rival moves at half speed).
        w, h = half * 0.40, half * 0.36
        glass = (
            (int(x - w), int(y - h)), (int(x + w), int(y - h)), (int(x + w * 0.22), y),
            (int(x + w), int(y + h)), (int(x - w), int(y + h)), (int(x - w * 0.22), y),
        )
        pygame.draw.polygon(surf, lerp_color(ink, (255, 232, 246), 0.5), glass)
        pygame.draw.polygon(surf, dark, glass, 1)
    elif kind == BUFF_STICK:
        # STICK: glue droplet with two small satellite drops.
        cx, cy = x, y
        drop = (
            (cx, int(round(cy - half * 0.54))),
            (int(round(cx - half * 0.35)), int(round(cy - half * 0.06))),
            (int(round(cx - half * 0.30)), int(round(cy + half * 0.22))),
            (cx, int(round(cy + half * 0.38))),
            (int(round(cx + half * 0.30)), int(round(cy + half * 0.22))),
            (int(round(cx + half * 0.35)), int(round(cy - half * 0.06))),
        )
        pygame.draw.polygon(surf, (255, 245, 232), drop)
        pygame.draw.polygon(surf, dark, drop, 1)
        pygame.draw.circle(surf, bright, (int(round(cx - half * 0.48)), int(round(cy + half * 0.25))),
                           max(2, int(round(half * 0.10))))
        pygame.draw.circle(surf, bright, (int(round(cx + half * 0.48)), int(round(cy + half * 0.08))),
                           max(2, int(round(half * 0.085))))
    elif kind == BUFF_ANTIDOTE:
        # ANTIDOTE: protective ring with a medical plus.
        pygame.draw.circle(surf, (240, 255, 251), (x, y), max(3, int(round(half * 0.46))),
                           max(2, int(round(half * 0.12))))
        arm = int(round(half * 0.28))
        bar = max(4, int(round(half * 0.22)))
        pygame.draw.rect(surf, (242, 255, 252), (x - bar // 2, y - arm, bar, arm * 2), border_radius=2)
        pygame.draw.rect(surf, (242, 255, 252), (x - arm, y - bar // 2, arm * 2, bar), border_radius=2)


def draw_paddle_buff_aura(surf, fx, state, team, x, y, radius, now):
    active = state.get("buffs_active") or [[-1, 0.0], [-1, 0.0]]
    own = active[team] if team < len(active) else None
    other = active[1 - team] if (1 - team) < len(active) else None
    x_i, y_i, r_i = int(round(x)), int(round(y)), int(round(radius))
    if own is not None and 0 <= own[0] < len(BUFF_NAMES) and own[1] > 0.0:
        kind = int(own[0])
        col, bright = BUFF_COLORS[kind], BUFF_BRIGHT[kind]
        pulse = 0.5 + 0.5 * math.sin(now * 5.0 + team * 1.8)
        blit_glow(surf, col, x, y, radius * 2.15, alpha=int(54 + 22 * pulse))
        if kind == BUFF_FAST:
            fx.fill((0, 0, 0, 0))
            for side in (-1, 1):
                for dy_frac, ln_frac, alpha in ((-0.50, 0.55, 125), (0.0, 0.88, 165), (0.50, 0.55, 125)):
                    y1 = y + dy_frac * radius
                    x0 = x + side * (radius + 7)
                    x1 = x0 + side * ln_frac * radius
                    pygame.draw.line(fx, (*col, alpha), (int(x0), int(y1)), (int(x1), int(y1)), 2)
            old_clip = surf.get_clip()
            surf.set_clip(ARENA_RECT.inflate(4, 4))
            surf.blit(fx, (0, 0))
            surf.set_clip(old_clip)
        elif kind == BUFF_BIG:
            pygame.draw.circle(surf, bright, (x_i, y_i), r_i + 6, 2)
        elif kind == BUFF_TINI:
            for i in range(6):
                ang = now * 2.4 + i * math.tau / 6.0
                px = int(x_i + math.cos(ang) * (radius + 10))
                py = int(y_i + math.sin(ang) * (radius + 10))
                pygame.draw.circle(surf, PURPLE_BRIGHT, (px, py), 2)
        elif kind == BUFF_FIELD:
            pygame.draw.circle(surf, bright, (x_i, y_i), r_i + 7, 3)
            pygame.draw.circle(surf, col, (x_i, y_i), r_i + 13 + int(2 * pulse), 2)
        elif kind == BUFF_DISARM:
            rr = radius + 9
            for dx, dy in ((1, 1), (1, -1)):
                pygame.draw.line(surf, bright, (int(x - dx * rr * 0.72), int(y - dy * rr * 0.72)),
                                 (int(x + dx * rr * 0.72), int(y + dy * rr * 0.72)), 3)
        elif kind == BUFF_SLOW:
            pygame.draw.circle(surf, bright, (x_i, y_i), r_i + 7, 2)
            for side in (-1, 1):
                bx = int(x + side * (radius + 15))
                pygame.draw.polygon(surf, bright, ((bx - 5, y_i - 5), (bx + 5, y_i - 5), (bx, y_i)))
                pygame.draw.polygon(surf, bright, ((bx - 5, y_i + 5), (bx + 5, y_i + 5), (bx, y_i)))
        elif kind == BUFF_LONG:
            # Golden arrows pushing outward from the saucer's sides.
            fx.fill((0, 0, 0, 0))
            for side in (-1, 1):
                x0 = x + side * (radius + 5)
                tip = x + side * (radius + 23)
                base = tip - side * 8
                pygame.draw.line(fx, (*bright, 235), (int(x0), y_i), (int(tip), y_i), 3)
                pygame.draw.polygon(fx, (*bright, 240),
                                    ((int(tip), y_i), (int(base), y_i - 7), (int(base), y_i + 7)))
            old_clip = surf.get_clip()
            surf.set_clip(ARENA_RECT.inflate(4, 4))
            surf.blit(fx, (0, 0))
            surf.set_clip(old_clip)
        elif kind == BUFF_STICK:
            # STICK: brown ring + sticky blobs orbiting the saucer.
            ring = radius + 8.0
            count = 16
            for i in range(count):
                if i % 2 == 0:
                    ang = now * 1.1 + i * math.tau / count
                    px = int(round(x + math.cos(ang) * ring))
                    py = int(round(y + math.sin(ang) * ring))
                    pygame.draw.circle(surf, bright, (px, py), 2)
            for i in range(8):
                ang = now * 0.9 + i * math.tau / 8.0
                br = 2.6 + 1.1 * math.sin(now * 4.0 + i * 1.7)
                px = int(round(x + math.cos(ang) * (radius + 11)))
                py = int(round(y + math.sin(ang) * (radius + 11)))
                pygame.draw.circle(surf, col, (px, py), max(2, int(round(br))))
        elif kind == BUFF_ANTIDOTE:
            # ANTIDOTE: protective dashed ring + orbiting plus signs.
            ring = radius + 8.0
            count = 18
            for i in range(count):
                if i % 2 == 0:
                    ang = now * 1.1 + i * math.tau / count
                    px = int(round(x + math.cos(ang) * ring))
                    py = int(round(y + math.sin(ang) * ring))
                    pygame.draw.circle(surf, bright, (px, py), 2)
            for i in range(5):
                ang = now * 1.0 + i * math.tau / 5.0
                px = int(round(x + math.cos(ang) * (radius + 16)))
                py = int(round(y + math.sin(ang) * (radius + 16)))
                pygame.draw.line(surf, col, (px - 3, py), (px + 3, py), 2)
                pygame.draw.line(surf, col, (px, py - 3), (px, py + 3), 2)
    if other is not None and other[0] == BUFF_TINI and other[1] > 0.0:
        # This paddle is currently shrunk by the opponent's Tini buff.
        ring = radius + 7.0
        for i in range(14):
            ang = now * 0.9 + i * math.tau / 14.0
            px = int(round(x + math.cos(ang) * ring))
            py = int(round(y + math.sin(ang) * ring))
            pygame.draw.circle(surf, PURPLE, (px, py), 2)
    if is_slowed(active, team):
        # Pink dashed ring + downward chevrons: this saucer is slowed by Slow.
        ring = radius + 8.0
        count = 16
        for i in range(count):
            if i % 2 == 0:
                ang = now * 1.2 + i * math.tau / count
                px = int(round(x + math.cos(ang) * ring))
                py = int(round(y + math.sin(ang) * ring))
                pygame.draw.circle(surf, SLOW_PINK, (px, py), 2)
        for side in (-1, 1):
            bx = int(x + side * (radius + 16))
            pygame.draw.lines(surf, SLOW_PINK_BRIGHT, False,
                              ((bx - 5, y_i - 3), (bx, y_i + 3), (bx + 5, y_i - 3)), 2)


def draw_pulse_ring(surf, fx, state, team):
    p = state["pads"][team]
    pulse_t, power = p[4], p[5]
    if pulse_t <= 0.0:
        return
    progress = clamp(1.0 - pulse_t / PULSE_TIME, 0.0, 1.0)
    max_r = max(PULSE_R + PULSE_BONUS * power, state_paddle_radius(state, team))
    start_r = state_paddle_radius(state, team)
    radius = start_r + (max_r - start_r) * ease_out_cubic(progress)
    x = p[0]
    y = paddle_y(team, p[2], p[3])
    accent = team_rgb(team)
    alpha = int(205 * ((1.0 - progress) ** 1.15))
    if alpha <= 1:
        return
    fx.fill((0, 0, 0, 0))
    col = lerp_color(accent, PUCK_YELLOW, 0.55)
    pygame.draw.circle(fx, (*col, alpha), (int(x), int(y)), int(radius), 3)
    pygame.draw.circle(fx, (*PUCK_YELLOW, int(alpha * 0.70)), (int(x), int(y)), max(1, int(radius - 7)), 2)
    pygame.draw.circle(fx, (*accent, int(alpha * 0.55)), (int(x), int(y)), max(1, int(radius + 4)), 1)
    old_clip = surf.get_clip()
    surf.set_clip(ARENA_RECT.inflate(4, 4))
    surf.blit(fx, (0, 0))
    surf.set_clip(old_clip)
    if progress < 0.35:
        blit_glow(surf, col, x, y, 72, alpha=int(alpha * 0.85))


# ---------------------------------------------------------------------------
# Presentation state for one match: particles, trail, sound triggers
# ---------------------------------------------------------------------------

class MatchView:
    def __init__(self, audio):
        self.audio = audio
        self.last_ev = None
        self.prev_phase = None
        self.last_count = None
        self.go_flash = 0.0
        self.trail = deque(maxlen=10)
        self.particles = []
        self.time = 0.0
        self.rng = random.Random(4242)

    def _burst(self, x, y, color, count, speed_lo, speed_hi, size_lo, size_hi, life_lo, life_hi, gravity=0.0):
        for _ in range(count):
            ang = self.rng.uniform(0.0, math.tau)
            speed = self.rng.uniform(speed_lo, speed_hi)
            life = self.rng.uniform(life_lo, life_hi)
            self.particles.append([
                x, y, math.cos(ang) * speed, math.sin(ang) * speed, life, life,
                color, self.rng.uniform(size_lo, size_hi), gravity,
            ])

    def _goal_burst(self, scorer):
        accent = team_rgb(scorer)
        top_goal = scorer == 1        # Blue scored in the north goal
        gx = CENTER_X
        gy = ARENA_TOP + 6.0 if top_goal else ARENA_BOTTOM - 6.0
        base_ang = math.pi / 2.0 if top_goal else -math.pi / 2.0
        for _ in range(46):
            ang = base_ang + self.rng.uniform(-1.05, 1.05)
            speed = self.rng.uniform(90.0, 440.0)
            life = self.rng.uniform(0.45, 1.05)
            color = self.rng.choice((accent, lerp_color(accent, (255, 255, 255), 0.45), PUCK_YELLOW))
            self.particles.append([
                gx + self.rng.uniform(-32.0, 32.0), gy, math.cos(ang) * speed, math.sin(ang) * speed,
                life, life, color, self.rng.uniform(1.6, 4.2), 95.0,
            ])

    def _confetti(self, winner):
        colors = [team_rgb(max(0, winner)), PUCK_YELLOW, INK]
        other = team_rgb(1 - max(0, winner))
        colors.append(other)
        for _ in range(70):
            x = self.rng.uniform(ARENA_LEFT + 20, ARENA_RIGHT - 20)
            y = self.rng.uniform(ARENA_TOP + 10, ARENA_TOP + 120)
            life = self.rng.uniform(1.3, 2.4)
            self.particles.append([
                x, y, self.rng.uniform(-110.0, 110.0), self.rng.uniform(20.0, 170.0),
                life, life, self.rng.choice(colors), self.rng.uniform(2.0, 4.4), 120.0,
            ])

    def update(self, state, dt):
        self.time += dt
        if self.go_flash > 0.0:
            self.go_flash = max(0.0, self.go_flash - dt)

        alive = []
        damping = math.exp(-0.9 * dt)
        for part in self.particles:
            part[4] -= dt
            if part[4] <= 0.0:
                continue
            part[3] += part[8] * dt
            part[2] *= damping
            part[0] += part[2] * dt
            part[1] += part[3] * dt
            alive.append(part)
        self.particles = alive

        if state is None:
            return
        phase = state["phase"]
        paused = bool(state.get("paused"))
        puck = state["puck"]
        ev = list(state["ev"])

        if self.last_ev is None:
            self.last_ev = ev
        else:
            prev = self.last_ev
            if ev[0] > prev[0]:
                self.audio.play("hit")
                self._burst(puck[0], puck[1], PUCK_YELLOW, 6, 50.0, 185.0, 1.0, 3.0, 0.16, 0.34)
            if ev[1] > prev[1]:
                self.audio.play("wall", gap=0.055)
            if ev[2] > prev[2]:
                self.audio.play("pulse", gap=0.06)
            if ev[3] > prev[3]:
                self.audio.play("goal", gap=0.1)
                scorer = state.get("last_scorer", 0)
                self._goal_burst(scorer if scorer in (0, 1) else 0)
            if len(ev) > 4 and len(prev) > 4 and ev[4] > prev[4]:
                self.audio.play("buff", gap=0.08)
                active = state.get("buffs_active") or []
                for team in (0, 1):
                    if team >= len(active):
                        continue
                    act = active[team]
                    if (act is not None and 0 <= act[0] < len(BUFF_DURATIONS)
                            and act[1] > BUFF_DURATIONS[int(act[0])] - 0.6):
                        pad = state["pads"][team]
                        col = BUFF_COLORS[int(act[0])]
                        px = pad[0]
                        py = paddle_y(team, pad[2], pad[3])
                        self._burst(px, py, col, 15, 70.0, 245.0, 1.5, 4.2, 0.25, 0.58)
            if len(ev) > 5 and len(prev) > 5 and ev[5] > prev[5]:
                self.audio.play("spawn", gap=0.1)
            if len(ev) > 6 and len(prev) > 6 and ev[6] > prev[6]:
                # Black-debuff explosion at the victim's UFO.
                victim = state.get("explode_team", -1)
                if victim not in (0, 1):
                    scorer = state.get("last_scorer", 0)
                    victim = (1 - scorer) if scorer in (0, 1) else 0
                pad = state["pads"][victim]
                px = pad[0]
                py = paddle_y(victim, pad[2], pad[3])
                self._burst(px, py, (255, 138, 60), 26, 70.0, 360.0, 1.5, 4.5, 0.30, 0.80)
                self._burst(px, py, (255, 48, 78), 14, 50.0, 280.0, 1.5, 4.0, 0.25, 0.65)
                self._burst(px, py, (23, 23, 31), 18, 40.0, 220.0, 2.0, 5.0, 0.35, 0.85)
                self._burst(px, py, (138, 143, 152), 22, 35.0, 190.0, 3.0, 7.0, 0.50, 1.10)
                self._burst(px, py, (255, 220, 62), 10, 90.0, 390.0, 1.2, 3.0, 0.25, 0.55)
                self.audio.play("explosion", gap=0.1)
            self.last_ev = ev

        if phase != self.prev_phase:
            if phase == "play" and self.prev_phase == "countdown":
                self.go_flash = 0.62
                self.audio.play("go")
            elif phase == "over":
                self.audio.play("win")
                self._confetti(state.get("winner", -1))
            if phase in ("goal", "over", "countdown", "explode"):
                self.trail.clear()
            if phase == "countdown" and self.prev_phase == "over":
                self.particles.clear()
            self.prev_phase = phase

        if phase == "countdown":
            count = min(3, max(1, int(math.ceil(max(0.0, state["timer"]) / 0.8))))
            if count != self.last_count:
                self.last_count = count
                self.audio.play("tick", gap=0.12)
        else:
            self.last_count = None

        if phase == "play" and not paused:
            if self.trail and math.hypot(puck[0] - self.trail[-1][0], puck[1] - self.trail[-1][1]) > 95.0:
                self.trail.clear()
            self.trail.append((puck[0], puck[1]))
        elif phase in ("countdown", "over"):
            self.trail.clear()


def draw_particles(surf, fx, view):
    if not view.particles:
        return
    fx.fill((0, 0, 0, 0))
    for x, y, _vx, _vy, life, maxlife, color, size, _grav in view.particles:
        alpha = int(255 * clamp(life / maxlife, 0.0, 1.0))
        if alpha <= 1:
            continue
        pygame.draw.circle(fx, (*color, alpha), (int(round(x)), int(round(y))), max(1, int(round(size))))
    old_clip = surf.get_clip()
    surf.set_clip(ARENA_RECT.inflate(4, 4))
    surf.blit(fx, (0, 0))
    surf.set_clip(old_clip)


def draw_force_fields(surf, fx, state, now):
    """Field buff: glowing shield curtains in front of protected goals."""
    active = state.get("buffs_active") or []
    if not field_active(active, 0) and not field_active(active, 1):
        return
    col, bright = FIELD_BLUE, FIELD_BLUE_BRIGHT
    fx.fill((0, 0, 0, 0))
    for goal_team in (0, 1):
        if not field_active(active, goal_team):
            continue
        half = goal_half_width(active, goal_team) + FIELD_MARGIN
        top = goal_team == 0
        barrier_y = ARENA_TOP + FIELD_OFFSET if top else ARENA_BOTTOM - FIELD_OFFSET
        x0, x1, y = int(round(CENTER_X - half)), int(round(CENTER_X + half)), int(round(barrier_y))
        pulse = 0.5 + 0.5 * math.sin(now * 5.2 + goal_team * 1.7)
        blit_glow(surf, col, CENTER_X, barrier_y, half * 1.05, alpha=int(55 + 22 * pulse))
        curtain = pygame.Rect(x0, int(ARENA_TOP if top else barrier_y), x1 - x0, int(FIELD_OFFSET))
        overlay = pygame.Surface((max(1, curtain.w), max(1, curtain.h)), pygame.SRCALPHA)
        overlay.fill((*col, int(24 + 10 * pulse)))
        fx.blit(overlay, curtain.topleft)
        for k in range(2):
            rr = pygame.Rect(x0 + 6 * k, y - 14 - 7 * k, max(4, (x1 - x0) - 12 * k), 28 + 14 * k)
            alpha = max(0, 105 - 36 * k)
            if top:
                pygame.draw.arc(fx, (*bright, alpha), rr, math.pi, math.tau, 2)
            else:
                pygame.draw.arc(fx, (*bright, alpha), rr, 0.0, math.pi, 2)
        pygame.draw.line(fx, (*col, 220), (x0, y), (x1, y), 8)
        pygame.draw.line(fx, (*bright, 245), (x0, y), (x1, y), 3)
        for ex in (x0, x1):
            pygame.draw.line(fx, (*bright, 200), (ex, y), (ex, y + (18 if top else -18)), 2)
        for i in range(6):
            px = int(x0 + (i + 0.5) / 6.0 * (x1 - x0))
            pygame.draw.circle(fx, (255, 255, 255, 220), (px, y), 2)
    old_clip = surf.get_clip()
    surf.set_clip(ARENA_RECT.inflate(4, 4))
    surf.blit(fx, (0, 0))
    surf.set_clip(old_clip)


def draw_explosion_cloud(surf, fx, state):
    """Bomb sequence: a gray cloud covers the victim's UFO, then thins out over
    2 s to reveal the blackened saucer.  The following 1 s is cloud-free buffer."""
    if state.get("phase") != "explode":
        return
    team = state.get("explode_team", -1)
    if team not in (0, 1):
        return
    elapsed = max(0.0, EXPLODE_TOTAL - float(state.get("timer", 0.0)))
    if elapsed >= EXPLODE_CLOUD_TIME:
        return
    u = clamp(elapsed / EXPLODE_CLOUD_TIME, 0.0, 1.0)
    if u < 0.20:
        alpha = 0.98
    else:
        alpha = 0.98 * ((1.0 - (u - 0.20) / 0.80) ** 1.25)
    if alpha <= 0.004:
        return
    pad = state["pads"][team]
    cx = pad[0]
    cy = paddle_y(team, pad[2], pad[3])
    fx.fill((0, 0, 0, 0))
    if elapsed < 0.18:
        f = elapsed / 0.18
        ring_r = int(26 + 74 * ease_out_cubic(f))
        ring_a = int((1.0 - f) * 0.9 * 255)
        pygame.draw.circle(fx, (255, 210, 122, ring_a), (int(cx), int(cy)), max(2, ring_r), 4)
    expand = 0.55 + 0.85 * ease_out_cubic(u)
    puffs = []
    # Dense dark core so the blackened UFO is initially hidden.
    for i in range(5):
        a = i * 2.399963 + (0.3 if team == 0 else 1.1) + u * 0.4
        px = cx + math.cos(a) * (5 + 12 * u) + (0 if i == 0 else (i - 2) * 7)
        py = cy + math.sin(a) * (3 + 7 * u)
        pr = (27 + 9 * u) * (0.9 + 0.1 * ((i * 17) % 5) / 5.0)
        puffs.append((px, py, pr, 92 + i * 9, 0.92))
    # Expanding gray smoke ring (outer lighter, inner darker).
    for layer in range(2):
        count = 16 if layer == 0 else 22
        for i in range(count):
            a = i * 2.399963 + layer * 0.7 + (0.3 if team == 0 else 1.1) + u * 0.45 * layer
            f1 = ((i * 37 + layer * 19) % 100) / 100.0
            f2 = ((i * 53 + layer * 11) % 100) / 100.0
            dist = (18 + 46 * f1) * expand
            px = cx + math.cos(a) * dist * 1.45
            py = cy + math.sin(a) * dist * 0.78
            pr = (14 + 20 * f2) * (0.78 + 0.42 * u) * (1.0 if layer == 0 else 0.78)
            base = 82 if layer == 0 else 126
            puffs.append((px, py, pr, int(round(base + 50 * f1)), 0.82 if layer == 0 else 0.68))
    for px, py, pr, tone, pa in puffs:
        t = max(0, min(235, int(tone)))
        col = (t, t, min(255, t + 6), int(round(alpha * pa * 255)))
        pygame.draw.circle(fx, col, (int(round(px)), int(round(py))), max(1, int(round(pr))))
    old_clip = surf.get_clip()
    surf.set_clip(ARENA_RECT.inflate(4, 4))
    surf.blit(fx, (0, 0))
    surf.set_clip(old_clip)


def draw_world(surf, fx, state, view, fog_block=None):
    """Pulse rings, deflectors, puck, trail and particles (inside the rink)."""
    pads = state["pads"]
    puck = state["puck"]

    if view.trail:
        fx.fill((0, 0, 0, 0))
        total = len(view.trail)
        for i, (tx, ty) in enumerate(view.trail):
            frac = (i + 1) / float(total)
            alpha = int(86 * frac * frac)
            radius = max(2, int(PUCK_R * 0.78 * frac))
            pygame.draw.circle(fx, (*PUCK_YELLOW, alpha), (int(round(tx)), int(round(ty))), radius)
        old_clip = surf.get_clip()
        surf.set_clip(ARENA_RECT.inflate(2, 2))
        surf.blit(fx, (0, 0))
        surf.set_clip(old_clip)

    for team in (0, 1):
        draw_pulse_ring(surf, fx, state, team)

    draw_force_fields(surf, fx, state, view.time)

    for debuff in state.get("debuffs_field") or []:
        draw_field_debuff(surf, fx, debuff, view.time)

    # Collectible buff squares sit near their owner's own goal side.
    for buff in state.get("buffs_field") or []:
        draw_field_buff(surf, fx, buff, view.time)

    for team in (0, 1):
        pad = pads[team]
        py = paddle_y(team, pad[2], pad[3])
        radius = state_paddle_radius(state, team)
        draw_paddle_buff_aura(surf, fx, state, team, pad[0], py, radius, view.time)
        blackened = bool((state.get("black_ufo") or [False, False])[team])
        blink = 1.0
        if buff_expiring(state.get("buffs_active"), team):
            wave = 0.5 + 0.5 * math.sin(view.time * 18.0 + team)
            blink = 0.25 + 0.75 * wave
        if blink >= 0.999:
            draw_paddle_entity(surf, pad[0], py, team, radius, pad[1], True, now=view.time,
                               blackened=blackened)
        else:
            margin = int(radius * 2.3) + 20
            layer = pygame.Surface((margin * 2, margin * 2), pygame.SRCALPHA)
            draw_paddle_entity(layer, margin, margin, team, radius, pad[1], True, now=view.time,
                               blackened=blackened)
            layer.set_alpha(int(round(255 * clamp(blink, 0.0, 1.0))))
            surf.blit(layer, (int(round(pad[0])) - margin, int(round(py)) - margin))

    draw_puck_entity(surf, puck[0], puck[1], PUCK_R)
    stuck = state.get("puck_stuck", -1)
    if stuck in (0, 1):
        spad = pads[stuck]
        spy = paddle_y(stuck, spad[2], spad[3])
        pygame.draw.line(surf, STICK_BROWN_BRIGHT, (int(round(spad[0])), int(round(spy))),
                         (int(round(puck[0])), int(round(puck[1]))), 3)
        pygame.draw.circle(surf, STICK_BROWN, (int(round(puck[0])), int(round(puck[1]))),
                           int(PUCK_R + 5), 3)
    # A coloured arc around the puck marks its most recent toucher, who claims
    # any buff square the puck touches.  Each touch switches the arc's colour.
    last = state.get("puck_last_toucher", -1)
    if last in (0, 1):
        arc_r = PUCK_R + 7.0
        arc_rect = pygame.Rect(int(round(puck[0] - arc_r)), int(round(puck[1] - arc_r)),
                               int(round(arc_r * 2)), int(round(arc_r * 2)))
        pygame.draw.arc(surf, team_rgb(last), arc_rect, -math.pi * 0.50, 0.05, 3)
    draw_explosion_cloud(surf, fx, state)
    draw_particles(surf, fx, view)
    draw_fog(surf, state, view.time, fog_block)


def draw_fog(surf, state, now, fog_block=None):
    """Arena fog debuff: dark drifting mist over the rink for 5 seconds."""
    fog = float(state.get("fog_time", 0.0) or 0.0)
    if fog <= 0.0:
        return
    block = fog_block or [False, False]
    if block[0] and block[1]:
        return
    elapsed = FOG_DURATION - fog
    vis = clamp(min(elapsed, fog) / 0.45, 0.0, 1.0)
    if vis <= 0.001:
        return
    old_clip = surf.get_clip()
    if block[0] and not block[1]:
        clip_rect = pygame.Rect(ARENA_LEFT - 4, int(CENTER_Y), ARENA_W + 8, ARENA_H // 2 + 4)
    elif block[1] and not block[0]:
        clip_rect = pygame.Rect(ARENA_LEFT - 4, ARENA_TOP - 4, ARENA_W + 8, ARENA_H // 2 + 4)
    else:
        clip_rect = ARENA_RECT.inflate(4, 4)
    surf.set_clip(clip_rect)
    haze = pygame.Surface((ARENA_W, ARENA_H), pygame.SRCALPHA)
    haze.fill((28, 38, 56, int(97 * vis)))
    surf.blit(haze, ARENA_RECT.topleft)
    cols = ((43, 56, 80), (59, 74, 100), (20, 28, 44))
    width = ARENA_W + 180.0
    for i in range(18):
        seed = i * 1.73
        drift = (now * (12.0 + (i % 5) * 4.0) + i * 73.0) % width
        x = ARENA_LEFT - 90.0 + ((drift + math.sin(now * 0.6 + seed) * 24.0 + width) % width)
        y = ARENA_TOP + ((i * 137.0 + math.sin(now * 0.8 + seed) * 35.0 + 60.0) % ARENA_H)
        rad = 72.0 + (i % 4) * 20.0 + math.sin(now * 0.9 + seed) * 8.0
        blit_glow(surf, cols[i % 3], x, y, rad, alpha=int(97 * vis))
        blit_glow(surf, cols[(i + 1) % 3], x + 30.0, y + 12.0, rad * 0.7, alpha=int(71 * vis))
    surf.set_clip(old_clip)


# ---------------------------------------------------------------------------
# HUD and in-match overlays
# ---------------------------------------------------------------------------

def team_role(mode, team):
    if mode == "local":
        return "PLAYER 1" if team == 0 else "PLAYER 2"
    if mode == "cpu":
        return "CPU" if team == 0 else "YOU"
    if mode == "host":
        return "HOST · YOU" if team == 0 else "CHALLENGER"
    return "HOST" if team == 0 else "CHALLENGER · YOU"


def charge_key(mode, team):
    return "R-SHIFT" if mode == "local" and team == 1 else "SPACE"


def device_kind(device):
    if device == "controller":
        return "controller"
    if device == "keyboard-full":
        return "keyboard-full"
    return "keyboard"


def charge_hint(mode, team, device="keyboard"):
    kind = device_kind(device)
    if kind == "controller":
        return "A / B / X / RT"
    if kind == "keyboard-full":
        return "SPACE"
    return charge_key(mode, team)


def buff_hint(device="keyboard"):
    return "CLICK / Y" if device_kind(device) == "controller" else "CLICK / Q"


def goal_side_label(team, flipped):
    """Which screen edge this team's goal sits on for the current POV."""
    top_team = 1 if flipped else 0
    return "TOP" if team == top_team else "BOTTOM"


def clock_text(state):
    """'TIME m:ss.mmm' for timed matches, otherwise an empty string."""
    if not state or not state.get("timed"):
        return ""
    ms = max(0, int(math.ceil(float(state.get("time_left", 0.0)) * 1000.0)))
    total_sec = ms // 1000
    return "TIME %d:%02d.%03d" % (total_sec // 60, total_sec % 60, ms % 1000)


def draw_header(surf, mode, status_line, audio, mode_label=None, state=None):
    draw_puck_entity(surf, 30, 35, 7.0)
    title = draw_spaced(surf, "HOCKEY", 30, INK, (48, 34), anchor="midleft", bold=True, spacing=3,
                        shadow=((0, 0, 0), 160))
    plus = draw_spaced(surf, "+", 31, PUCK_YELLOW, (title.right + 6, 34), anchor="midleft", bold=True,
                       spacing=0, shadow=((0, 0, 0), 160))
    draw_text(surf, "ORBITAL AIR HOCKEY", 11, DIM, (plus.right + 16, 38), anchor="midleft", mono=True)

    label = mode_label or MODE_LABEL.get(mode, "")
    if audio.muted:
        label += " · MUTED"
    elif getattr(audio, "volume", 1.0) < 0.999:
        label += " · VOL %d%%" % int(round(float(audio.volume) * 100))
    accent = PUCK_YELLOW if mode in ("local", "cpu") else (RED if mode == "host" else BLUE)
    draw_spaced(surf, label, 13, accent, (1252, 24), anchor="midright", bold=True, mono=True, spacing=1)
    clock = clock_text(state)
    status_right = 1252
    if clock:
        # Timed matches show the live remaining time in the top status line.
        draw_text(surf, clock, 12, PUCK_YELLOW, (1252, 43), anchor="midright", bold=True, mono=True)
        status_right = 1252 - get_font(12, bold=True, mono=True).size(clock)[0] - 14
    if status_line:
        draw_text(surf, status_line, 11, DIM, (status_right, 43), anchor="midright", mono=True)
    pygame.draw.line(surf, (25, 37, 64), (28, 62), (1252, 62), 1)
    pygame.draw.line(surf, accent, (28, 62), (104, 62), 2)


def draw_team_card(surf, rect, team, state, mode, side="BOTTOM", device="keyboard"):
    accent = RED if team == 0 else BLUE
    score = state["score"][team]
    charge = clamp(float(state["pads"][team][1]), 0.0, 1.0)
    blit_glow(surf, accent, rect.centerx, rect.y + 10, 135, alpha=28)
    draw_panel(surf, rect, fill=lerp_color(PANEL, accent, 0.035), alpha=238,
               border=lerp_color(BORDER, accent, 0.42), radius=18)
    pygame.draw.rect(surf, accent, (rect.x + 22, rect.y + 18, 46, 4), border_radius=2)
    draw_spaced(surf, "RED" if team == 0 else "BLUE", 27, accent, (rect.x + 21, rect.y + 30),
                anchor="topleft", spacing=3, bold=True)
    draw_text(surf, "%s GOAL  ·  %s" % (side, team_role(mode, team)), 10, DIM,
              (rect.x + 23, rect.y + 65), mono=True)
    draw_text(surf, "SCORE", 10, FAINT, (rect.centerx, rect.y + 96), anchor="center", mono=True)
    draw_glow_text(surf, str(score), 112, INK, (rect.centerx, rect.y + 163), glow_color=accent, radius=14)
    pygame.draw.line(surf, (32, 46, 78), (rect.x + 22, rect.y + 222), (rect.right - 22, rect.y + 222), 1)

    draw_text(surf, "PULSE CHARGE", 10, DIM, (rect.x + 22, rect.y + 236), mono=True)
    draw_text(surf, "%02d%%" % int(round(charge * 100.0)), 15,
              PUCK_YELLOW if charge > 0.002 else DIM, (rect.right - 22, rect.y + 232),
              anchor="topright", bold=True, mono=True)
    bar = pygame.Rect(rect.x + 22, rect.y + 258, rect.w - 44, 10)
    pygame.draw.rect(surf, (5, 9, 18), bar, border_radius=5)
    pygame.draw.rect(surf, (40, 54, 88), bar, 1, border_radius=5)
    if charge > 0.004:
        fill = bar.inflate(-4, -4)
        fill.w = max(3, int(fill.w * charge))
        full = charge >= 0.995
        col = PUCK_BRIGHT if full else lerp_color(PUCK_YELLOW, accent, 0.26)
        blit_glow(surf, col, fill.x + fill.w * 0.5, fill.centery, 36, alpha=36)
        pygame.draw.rect(surf, col, fill, border_radius=4)
        if fill.w > 10:
            pygame.draw.line(surf, (255, 255, 235), (fill.x + 4, fill.y + 1), (fill.right - 4, fill.y + 1), 1)
    for frac in (0.25, 0.50, 0.75):
        tx = bar.x + int(bar.w * frac)
        pygame.draw.line(surf, (22, 32, 54), (tx, bar.y + 2), (tx, bar.bottom - 2), 1)

    if charge >= 0.995:
        status, col = "FULL CHARGE  ·  RELEASE!", PUCK_BRIGHT
    elif charge > 0.002:
        status, col = "CHARGING  ·  SLOWED", PUCK_YELLOW
    else:
        status, col = "READY  ·  HOLD " + charge_hint(mode, team, device), FAINT
    draw_text(surf, status, 10, col, (rect.x + 22, rect.y + 272), mono=True)

    # Two buff slots: USING (active effect) and STORED (saved for click/Q).
    active = state.get("buffs_active") or [[-1, 0.0], [-1, 0.0]]
    held_list = state.get("buffs_held") or [-1, -1]
    own = active[team] if team < len(active) else None
    other = active[1 - team] if (1 - team) < len(active) else None
    held = held_list[team] if team < len(held_list) else -1
    using_y = rect.y + 289
    stored_y = rect.y + 308

    draw_text(surf, "USING", 9, FAINT, (rect.x + 22, using_y + 1), bold=True, mono=True)
    if own is not None and 0 <= own[0] < len(BUFF_NAMES) and own[1] > 0.0:
        kind = int(own[0])
        col = BUFF_COLORS[kind]
        draw_buff_badge(surf, kind, rect.x + 56, using_y, size=12)
        draw_text(surf, BUFF_NAMES[kind], 10, col, (rect.x + 74, using_y), bold=True, mono=True)
        draw_text(surf, "%.1fs" % float(own[1]), 10, INK, (rect.right - 22, using_y),
                  anchor="topright", bold=True, mono=True)
    elif other is not None and other[0] == BUFF_TINI and other[1] > 0.0 and state_paddle_radius(state, team) < PADDLE_R:
        draw_buff_badge(surf, BUFF_TINI, rect.x + 56, using_y, size=12)
        draw_text(surf, "SHRUNK BY RIVAL TINI", 10, PURPLE_BRIGHT, (rect.x + 74, using_y), mono=True)
    elif other is not None and other[0] == BUFF_SLOW and other[1] > 0.0:
        draw_buff_badge(surf, BUFF_SLOW, rect.x + 56, using_y, size=12)
        draw_text(surf, "SLOWED BY RIVAL SLOW", 10, SLOW_PINK_BRIGHT, (rect.x + 74, using_y), mono=True)
    elif is_disarmed(active, team):
        draw_buff_badge(surf, BUFF_DISARM, rect.x + 56, using_y, size=12)
        draw_text(surf, "DISARMED", 10, DISARM_RED_BRIGHT, (rect.x + 74, using_y), bold=True, mono=True)
    else:
        draw_text(surf, "EMPTY", 10, FAINT, (rect.x + 58, using_y), mono=True)

    if 0 <= held < len(BUFF_NAMES):
        kind = int(held)
        col = BUFF_COLORS[kind]
        hi = pygame.Rect(rect.x + 13, stored_y - 2, rect.w - 26, 15)
        layer = pygame.Surface((hi.w, hi.h), pygame.SRCALPHA)
        layer.fill((*col, 40))
        surf.blit(layer, hi.topleft)
        pygame.draw.rect(surf, lerp_color(col, (10, 16, 34), 0.2), hi, 1, border_radius=6)
        draw_text(surf, "STORED", 9, col, (rect.x + 22, stored_y + 1), bold=True, mono=True)
        draw_buff_badge(surf, kind, rect.x + 62, stored_y, size=12)
        draw_text(surf, BUFF_NAMES[kind], 10, col, (rect.x + 80, stored_y), bold=True, mono=True)
        draw_text(surf, buff_hint(device), 10, PUCK_BRIGHT, (rect.right - 22, stored_y),
                  anchor="topright", bold=True, mono=True)
    else:
        draw_text(surf, "STORED", 9, FAINT, (rect.x + 22, stored_y + 1), bold=True, mono=True)
        draw_text(surf, "EMPTY", 10, FAINT, (rect.x + 64, stored_y), mono=True)
        if is_disarmed(active, team):
            draw_text(surf, "DISARMED", 10, DISARM_RED_BRIGHT, (rect.right - 22, stored_y),
                      anchor="topright", bold=True, mono=True)
        else:
            draw_text(surf, "GRAB A SQUARE", 10, (98, 116, 152), (rect.right - 22, stored_y),
                      anchor="topright", mono=True)


def match_format_text(state):
    if not state:
        return "FIRST TO %d" % WIN_SCORE
    if state.get("timed"):
        total = max(0, int(math.ceil(float(state.get("time_left", 0.0)))))
        return "TIMED %d:%02d" % (total // 60, total % 60)
    return "FIRST TO %d" % int(state.get("win_score", WIN_SCORE) or WIN_SCORE)


def draw_help_card(surf, rect, team, mode, cpu_difficulty=None, state=None, device="keyboard"):
    accent = RED if team == 0 else BLUE
    kind = device_kind(device)
    is_ctrl = kind == "controller"
    is_full = kind == "keyboard-full"
    key = charge_hint(mode, team, device)
    draw_panel(surf, rect, fill=(9, 14, 28), alpha=232, border=(34, 50, 86), radius=18)
    draw_spaced(surf, "CONTROLS", 12, DIM, (rect.x + 22, rect.y + 17), anchor="topleft", bold=True,
                mono=True, spacing=2)
    draw_spaced(surf, "RED" if team == 0 else "BLUE", 11, accent, (rect.right - 22, rect.y + 17),
                anchor="topright", bold=True, mono=True, spacing=1)
    pygame.draw.line(surf, (30, 44, 74), (rect.x + 22, rect.y + 42), (rect.right - 22, rect.y + 42), 1)

    if mode == "cpu" and team == 0:
        level = cpu_difficulty if cpu_difficulty in CPU_LEVELS else "normal"
        draw_text(surf, "CPU RIVAL  ·  %s" % CPU_DIFFICULTY_LABELS[level], 10, FAINT,
                  (rect.x + 22, rect.y + 54), mono=True)
        lines_by_level = {
            "easy": ["The CPU reacts slowly, misses", "wide shots and rarely fires", "charged pulses.", "",
                     "You play BLUE at the bottom."],
            "normal": ["Moderate reactions. It tracks", "the puck, fires charged pulses", "and sometimes grabs a buff.",
                       "", "You play BLUE at the bottom."],
            "hard": ["Quick reactions, strong pulses", "and it actively collects buffs.", "Expect accurate shots and",
                     "tough rallies!", "You play BLUE at the bottom."],
        }
        for i, line in enumerate(lines_by_level[level]):
            if line:
                draw_text(surf, line, 12, (176, 192, 220), (rect.x + 22, rect.y + 79 + i * 21))
    else:
        draw_text(surf, "MOVE", 10, FAINT, (rect.x + 22, rect.y + 48), mono=True)
        kx = rect.x + 22
        ky = rect.y + 64
        if is_ctrl:
            draw_keycap(surf, "STICK / D-PAD", kx, ky, h=27, font_size=11, min_w=30)
        else:
            if is_full or mode != "local":
                move_keys = ("A", "D", "←", "→")
            elif team == 0:
                move_keys = ("A", "D")
            else:
                move_keys = ("←", "→")
            for label in move_keys:
                kr = draw_keycap(surf, label, kx, ky, h=27, font_size=13, min_w=28)
                kx = kr.right + 5

        draw_text(surf, "CHARGE & BLAST", 10, FAINT, (rect.x + 22, rect.y + 97), mono=True)
        if is_ctrl:
            cx = rect.x + 22
            for label in ("A", "B", "X", "RT"):
                kr = draw_keycap(surf, label, cx, rect.y + 111, h=27, accent=PUCK_YELLOW,
                                 font_size=12, min_w=28)
                cx = kr.right + 5
            draw_text(surf, "or TRIGGER", 10, DIM, (cx + 3, rect.y + 124), anchor="midleft", mono=True)
            quick_key, quick_alt = "Y", "or B / LB"
        else:
            ck = draw_keycap(surf, key, rect.x + 22, rect.y + 111, h=27, accent=PUCK_YELLOW,
                             font_size=12, min_w=28)
            if mode == "local" and team == 1:
                draw_text(surf, "or ENTER", 10, DIM, (ck.right + 9, ck.centery), anchor="midleft", mono=True)
            if is_full or mode != "local":
                quick_key, quick_alt = "Q", "or E"
            elif team == 0:
                quick_key, quick_alt = "Q", ""
            else:
                quick_key, quick_alt = "E", ""

        draw_text(surf, "QUICK STORED BUFF", 10, FAINT, (rect.x + 22, rect.y + 144), mono=True)
        qk = draw_keycap(surf, quick_key, rect.x + 22, rect.y + 158, h=24, accent=PUCK_YELLOW,
                         font_size=12, min_w=28)
        if quick_alt:
            draw_text(surf, quick_alt, 10, DIM, (qk.right + 8, qk.centery), anchor="midleft", mono=True)
        draw_text(surf, "Hold to charge, release to fire.", 10, DIM, (rect.x + 22, rect.y + 190), mono=True)

    pygame.draw.line(surf, (30, 44, 74), (rect.x + 22, rect.y + 207), (rect.right - 22, rect.y + 207), 1)
    ek = draw_keycap(surf, "START" if is_ctrl else "ESC", rect.x + 22, rect.y + 220,
                     h=22, font_size=10, min_w=26)
    draw_text(surf, "PAUSE", 10, FAINT, (ek.right + 5, ek.centery), anchor="midleft", mono=True)
    mk = draw_keycap(surf, "M", ek.right + 48, rect.y + 220,
                     h=22, font_size=10, min_w=26)
    draw_text(surf, "MUTE", 10, FAINT, (mk.right + 5, mk.centery), anchor="midleft", mono=True)
    draw_text(surf, match_format_text(state), 10, FAINT, (rect.right - 22, rect.y + 250), anchor="midright", mono=True)


def draw_hud(surf, state, mode, status_line, audio, flipped=False, cpu_difficulty=None, mode_label=None,
             team_devices=None):
    devices = list(team_devices) if team_devices else ["keyboard", "keyboard"]
    while len(devices) < 2:
        devices.append("keyboard")
    red_dev = device_kind(devices[0])
    blue_dev = device_kind(devices[1])
    draw_header(surf, mode, status_line, audio, mode_label, state)
    draw_team_card(surf, CARD_L, 0, state, mode, goal_side_label(0, flipped), red_dev)
    draw_team_card(surf, CARD_R, 1, state, mode, goal_side_label(1, flipped), blue_dev)
    draw_help_card(surf, HELP_L, 0, mode, cpu_difficulty, state, red_dev)
    draw_help_card(surf, HELP_R, 1, mode, None, state, blue_dev)


def _tint_arena(surf, alpha=70):
    layer = pygame.Surface((ARENA_W, ARENA_H), pygame.SRCALPHA)
    layer.fill((2, 4, 12, int(alpha)))
    surf.blit(layer, ARENA_RECT.topleft)


def draw_countdown_overlay(surf, state, mode="host", team_devices=None):
    _tint_arena(surf, 78)
    cx, cy = int(CENTER_X), int(CENTER_Y)
    draw_spaced(surf, "FACE-OFF IN", 15, (176, 200, 238), (cx, cy - 94), anchor="center",
                bold=True, mono=True, spacing=5)
    count = min(3, max(1, int(math.ceil(max(0.0, state["timer"]) / 0.8))))
    draw_glow_text(surf, str(count), 132, (255, 248, 224), (cx, cy), glow_color=PUCK_YELLOW, radius=22)
    devs = [device_kind(d) for d in (team_devices or ["keyboard", "keyboard"])]
    while len(devs) < 2:
        devs.append("keyboard")
    def kbd_charge(team, dev):
        return "A / B / X / RT" if dev == "controller" else (
            "SPACE" if dev == "keyboard-full" else charge_key("local", team))
    def kbd_buff(team, dev):
        return "Y" if dev == "controller" else (
            "Q / E" if dev == "keyboard-full" else ("Q" if team == 0 else "E"))
    if mode == "local":
        if devs[0] == "controller" and devs[1] == "controller":
            hint = "HOLD A / B / X / RT ON YOUR CONTROLLER  ·  RELEASE TO BLAST"
            buff_hint_line = ("COLLECT BUFF SQUARES WITH YOUR UFO OR THE PUCK  ·  "
                              "CLICK STORED OR PRESS Y")
        elif devs[0] == "keyboard" and devs[1] == "keyboard":
            hint = "RED: HOLD %s  ·  BLUE: HOLD %s  ·  RELEASE TO BLAST" % (
                charge_key("local", 0), charge_key("local", 1))
            buff_hint_line = ("COLLECT BUFF SQUARES WITH YOUR UFO OR THE PUCK  ·  "
                              "CLICK STORED OR PRESS Q (RED) / E (BLUE)")
        else:
            rc = kbd_charge(0, devs[0])
            bc = kbd_charge(1, devs[1])
            rb = kbd_buff(0, devs[0])
            bb = kbd_buff(1, devs[1])
            hint = "RED: HOLD %s  ·  BLUE: HOLD %s  ·  RELEASE TO BLAST" % (rc, bc)
            buff_hint_line = ("COLLECT BUFF SQUARES  ·  CLICK STORED OR PRESS  ·  "
                              "RED: %s  ·  BLUE: %s" % (rb, bb))
    else:
        human = 0 if mode == "host" else 1
        if devs[human] == "controller":
            hint = "HOLD A / B / X / RT OR TRIGGER TO CHARGE  ·  RELEASE TO BLAST"
            buff_hint_line = ("COLLECT BUFF SQUARES WITH YOUR UFO OR THE PUCK  ·  "
                              "CLICK STORED OR PRESS Y")
        else:
            hint = "HOLD %s TO CHARGE  ·  RELEASE TO BLAST" % charge_key(mode, human)
            buff_hint_line = ("COLLECT BUFF SQUARES WITH YOUR UFO OR THE PUCK  ·  "
                              "CLICK STORED OR PRESS Q")
    draw_text(surf, hint, 11, (150, 170, 205), (cx, cy + 104), anchor="center", mono=True)
    draw_text(surf, buff_hint_line, 10, (110, 130, 168), (cx, cy + 124), anchor="center", mono=True)


def draw_go_overlay(surf, view):
    if view.go_flash <= 0.0:
        return
    alpha = int(255 * clamp(view.go_flash / 0.25, 0.0, 1.0))
    cx = int(CENTER_X)
    cy = int(CENTER_Y - 26 - (0.62 - view.go_flash) * 22)
    blit_glow(surf, PUCK_YELLOW, cx, cy, 120, alpha=int(alpha * 0.25))
    draw_spaced(surf, "GO!", 70, PUCK_BRIGHT, (cx, cy), anchor="center", bold=True, spacing=5,
                alpha=alpha, shadow=((0, 0, 0), int(alpha * 0.6)))


def draw_goal_overlay(surf, state):
    scorer = state.get("last_scorer", 0)
    scorer = scorer if scorer in (0, 1) else 0
    accent = team_rgb(scorer)
    _tint_arena(surf, 62)
    cx, cy = int(CENTER_X), int(CENTER_Y)
    draw_glow_text(surf, "GOAL!", 98, (255, 250, 236), (cx, cy - 26), glow_color=accent, radius=20)
    draw_spaced(surf, "RED SCORES" if scorer == 0 else "BLUE SCORES", 25, accent, (cx, cy + 48),
                anchor="center", bold=True, spacing=5)
    target = int(state.get("win_score", WIN_SCORE) or WIN_SCORE)
    if state.get("timed"):
        sub = "NEXT FACE-OFF IN A MOMENT"
    elif state["score"][scorer] >= target:
        sub = "MATCH COMPLETE!"
    elif state["score"][scorer] == target - 1:
        sub = "MATCH POINT!"
    else:
        sub = "NEXT FACE-OFF IN A MOMENT"
    draw_text(surf, sub, 11, (150, 170, 205), (cx, cy + 86), anchor="center", mono=True)


def draw_dim(surf, alpha=170):
    layer = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
    layer.fill((1, 3, 8, int(alpha)))
    surf.blit(layer, (0, 0))


def draw_modal_shell(surf, accent, title, subtitle=None, height=380, title_size=48,
                     glow_color=None, dim_alpha=172):
    """Draws the dimmed modal backdrop, panel and title.  Returns the panel rect."""
    draw_dim(surf, dim_alpha)
    panel = pygame.Rect((WIDTH - 536) // 2, (HEIGHT - height) // 2, 536, height)
    blit_glow(surf, accent, panel.centerx, panel.top + 4, 180, alpha=42)
    draw_panel(surf, panel, fill=(8, 13, 27), alpha=252, border=accent, radius=22, width=2)
    pygame.draw.rect(surf, accent, (panel.centerx - 34, panel.y + 13, 68, 4), border_radius=2)
    draw_glow_text(surf, title, title_size, INK, (panel.centerx, panel.y + 65), glow_color=glow_color or accent,
                   radius=14, spacing=2)
    if subtitle:
        draw_spaced(surf, subtitle, 11, DIM, (panel.centerx, panel.y + 104), anchor="center",
                    bold=True, mono=True, spacing=3)
    pygame.draw.line(surf, (32, 46, 78), (panel.x + 46, panel.y + 128), (panel.right - 46, panel.y + 128), 1)
    return panel


# ---------------------------------------------------------------------------
# Application: screens, menus, input and the main loop
# ---------------------------------------------------------------------------

def wrap_lines(text, size, max_width, bold=False, mono=False):
    font = get_font(size, bold=bold, mono=mono)
    lines, line = [], ""
    for word in str(text).split():
        trial = (line + " " + word).strip()
        if not line or font.size(trial)[0] <= max_width:
            line = trial
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines or [""]


JOIN_CHARS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.:-[]_")


class App:
    def __init__(self, screen, audio, port=DEFAULT_PORT, gl_active=False, settings=None):
        self.display = screen
        self.screen = "menu"
        self.audio = audio
        self.port = int(port)
        self.gl_active = bool(gl_active)
        self.settings = settings_store.normalize_settings(settings or {})
        self.render_mode = self.settings["render_mode"] if self.gl_active else "2d"
        self.settings["render_mode"] = self.render_mode
        self.toast_text = ""
        self.toast_until = 0.0
        self.fade_started = 0.0
        self.audio.set_volume(self.settings.get("volume", 1.0))
        self.stars = make_stars()
        # When gl_active, self.display is an offscreen 2D surface for the existing HUD renderer.
        # When not GL, self.display remains the window surface (same as before).
        self._gl_hud_texture = None
        if self.gl_active and _HAS_OPENGLOPEN:
            # Offscreen 2D surface: the existing renderer draws HUD/world into it,
            # and we later composite it as a textured fullscreen quad over the 3D scene.
            self.display = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        else:
            self.display = screen
        self.fx = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self.running = True
        self.now = time.monotonic()
        self.screen_time = self.now
        self.buttons = []
        self.selected = 0

        # Join screen
        self.join_text = "127.0.0.1"
        self.join_error = ""
        self.discovery = None
        self.discovered = []

        # Host lobby
        self.host_net = None
        self.host_error = ""
        self.host_ips = local_ip_addresses()
        self.host_copied_until = 0.0
        # Host-chosen match rules: first to N points or a timed match (5:00 default).
        self.host_format = "first"
        self.host_points = WIN_SCORE
        self.host_time = 300
        # CPU match rules, picked on the CPU setup screen (same defaults).
        # Restored from the saved desktop settings when available.
        self.cpu_format = self.settings.get("cpu_format", "first")
        self.cpu_points = self.settings.get("cpu_points", WIN_SCORE)
        self.cpu_time = self.settings.get("cpu_time", 300)
        # Local 2P device linking (keyboards + controllers; blue_id, red_id).
        self.local_devices = []
        self.local_blue_id = None
        self.local_red_id = None
        self.local_input = None
        # Controller menu navigation state.
        self._menu_pad_last = 0.0
        self._menu_pad_prev = None

        # Connecting screen
        self.client_net = None
        self.connect_target = ""

        # Match
        self.mode = None
        self.engine = None
        self.client_net = None
        self.view = None
        self.current_state = None
        self.match_status = ""
        self.match_notice = None
        self.rematch_clicked = False
        self.client_rematch_sent_at = 0.0
        self.modal_kind = None
        self.flip_view = False          # LAN host (RED) sees their paddle at the bottom
        self.cpu_difficulty = self.settings.get("cpu_difficulty", "normal")
        self.cpu_brain = CpuBrain(self.cpu_difficulty)
        self.match_elapsed = 0.0

    # -- screen / session plumbing ---------------------------------------
    def _set_screen(self, name):
        if self.screen == "join" and name != "join":
            self._close_discovery()
        if self.screen == "match" and name != "match":
            self._close_local_inputs()
        if name != self.screen:
            self.fade_started = self.now
        self.screen = name
        self.buttons = []
        self.selected = 0
        self.screen_time = self.now

    # -- saved settings, toast and view mode -------------------------------
    def _save_settings(self):
        self.settings["muted"] = bool(self.audio.muted)
        self.settings["volume"] = float(self.audio.volume)
        self.settings["render_mode"] = self.render_mode
        self.settings["cpu_difficulty"] = self.cpu_difficulty
        self.settings["cpu_format"] = self.cpu_format
        self.settings["cpu_points"] = self.cpu_points
        self.settings["cpu_time"] = self.cpu_time
        settings_store.save_settings(self.settings)

    def _show_toast(self, text, duration=1.6):
        self.toast_text = str(text)
        self.toast_until = time.monotonic() + float(duration)

    def _toggle_render_mode(self):
        if not self.gl_active:
            self._show_toast("3D VIEW NEEDS PYOPENGL + OPENGL")
            self.audio.play("click")
            return
        self.render_mode = "3d" if self.render_mode == "2d" else "2d"
        if self.render_mode == "3d":
            self._show_toast("3D VIEW ON · EXPERIMENTAL")
        else:
            self._show_toast("3D VIEW OFF")
        self.audio.play("click")
        self._save_settings()

    def _present_2d_gl(self):
        """Draw the offscreen 2D surface onto the OpenGL window."""
        if not self.gl_active or not _HAS_OPENGLOPEN:
            return
        import OpenGL.GL as gl
        gl.glViewport(0, 0, WIDTH, HEIGHT)
        gl.glDisable(gl.GL_DEPTH_TEST)
        gl.glDisable(gl.GL_CULL_FACE)
        gl.glClearColor(0.01, 0.02, 0.05, 1.0)
        gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
        self._draw_surface_overlay(gl, self.display)

    def _draw_surface_overlay(self, gl, surf):
        """Upload a pygame surface and draw it as a screen-aligned textured quad."""
        gl.glMatrixMode(gl.GL_PROJECTION)
        gl.glLoadIdentity()
        gl.glOrtho(0, WIDTH, HEIGHT, 0, -1, 1)
        gl.glMatrixMode(gl.GL_MODELVIEW)
        gl.glLoadIdentity()
        gl.glDisable(gl.GL_DEPTH_TEST)
        gl.glDisable(gl.GL_CULL_FACE)
        gl.glEnable(gl.GL_BLEND)
        gl.glBlendFunc(gl.GL_SRC_ALPHA, gl.GL_ONE_MINUS_SRC_ALPHA)
        gl.glEnable(gl.GL_TEXTURE_2D)
        data = pygame.image.tobytes(surf, "RGBA", False)
        if self._gl_hud_texture is None:
            tex = gl.glGenTextures(1)
            try:
                tex = int(tex[0])
            except (TypeError, IndexError):
                tex = int(tex)
            self._gl_hud_texture = tex
            gl.glBindTexture(gl.GL_TEXTURE_2D, tex)
            gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_MIN_FILTER, gl.GL_LINEAR)
            gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_MAG_FILTER, gl.GL_LINEAR)
            gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_WRAP_S, gl.GL_CLAMP_TO_EDGE)
            gl.glTexParameteri(gl.GL_TEXTURE_2D, gl.GL_TEXTURE_WRAP_T, gl.GL_CLAMP_TO_EDGE)
            gl.glTexImage2D(gl.GL_TEXTURE_2D, 0, gl.GL_RGBA, WIDTH, HEIGHT, 0,
                            gl.GL_RGBA, gl.GL_UNSIGNED_BYTE, data)
        else:
            gl.glBindTexture(gl.GL_TEXTURE_2D, self._gl_hud_texture)
            gl.glTexSubImage2D(gl.GL_TEXTURE_2D, 0, 0, 0, WIDTH, HEIGHT,
                               gl.GL_RGBA, gl.GL_UNSIGNED_BYTE, data)
        gl.glColor4f(1.0, 1.0, 1.0, 1.0)
        gl.glBegin(gl.GL_QUADS)
        gl.glTexCoord2f(0.0, 0.0); gl.glVertex2f(0.0, 0.0)
        gl.glTexCoord2f(1.0, 0.0); gl.glVertex2f(WIDTH, 0.0)
        gl.glTexCoord2f(1.0, 1.0); gl.glVertex2f(WIDTH, HEIGHT)
        gl.glTexCoord2f(0.0, 1.0); gl.glVertex2f(0.0, HEIGHT)
        gl.glEnd()
        gl.glDisable(gl.GL_TEXTURE_2D)
        gl.glDisable(gl.GL_BLEND)

    def _render_3d(self, now):
        """Render the experimental desktop OpenGL match scene and HUD overlay.

        The rules still run in the 2D engine: this reads the snapshot only and
        draws a perspective rink, saucers, puck, pickups, buff/status rings,
        stored-buff badges, field shields, fog, explosions, then composites the
        transparent 2D HUD surface on top.
        """
        if not self.gl_active or not _HAS_OPENGLOPEN:
            return
        state = self._current_state()
        if state is None:
            self._present_2d_gl()
            return

        import OpenGL.GL as gl
        import OpenGL.GLU as glu

        def col(color, alpha=1.0):
            gl.glColor4f(color[0] / 255.0, color[1] / 255.0, color[2] / 255.0, alpha)

        def wx(x):
            return float(x) - CENTER_X

        def wz(y):
            return float(y) - CENTER_Y

        def disc(cx, cz, radius, y, color, alpha=1.0, segments=28):
            col(color, alpha)
            gl.glBegin(gl.GL_TRIANGLE_FAN)
            gl.glVertex3f(cx, y, cz)
            for i in range(segments + 1):
                ang = i * math.tau / segments
                gl.glVertex3f(cx + math.cos(ang) * radius, y, cz + math.sin(ang) * radius)
            gl.glEnd()

        def ring(cx, cz, radius, y, color, alpha=1.0, segments=48, width=3.0):
            if radius <= 0.0:
                return
            gl.glLineWidth(width)
            col(color, alpha)
            gl.glBegin(gl.GL_LINE_LOOP)
            for i in range(segments):
                ang = i * math.tau / segments
                gl.glVertex3f(cx + math.cos(ang) * radius, y, cz + math.sin(ang) * radius)
            gl.glEnd()

        def partial_ring(cx, cz, radius, y, color, alpha, frac, segments=40, width=4.0):
            frac = clamp(frac, 0.0, 1.0)
            if frac <= 0.001:
                return
            steps = max(1, int(round(segments * frac)))
            gl.glLineWidth(width)
            col(color, alpha)
            gl.glBegin(gl.GL_LINE_STRIP)
            for i in range(steps + 1):
                ang = -math.pi / 2.0 + math.tau * frac * (i / float(steps))
                gl.glVertex3f(cx + math.cos(ang) * radius, y, cz + math.sin(ang) * radius)
            gl.glEnd()

        def cylinder(cx, cz, r_bottom, r_top, y0, y1, color_bottom, color_top, segments=28):
            gl.glBegin(gl.GL_QUAD_STRIP)
            for i in range(segments + 1):
                ang = i * math.tau / segments
                ca, sa = math.cos(ang), math.sin(ang)
                col(color_bottom)
                gl.glVertex3f(cx + ca * r_bottom, y0, cz + sa * r_bottom)
                col(color_top)
                gl.glVertex3f(cx + ca * r_top, y1, cz + sa * r_top)
            gl.glEnd()
            disc(cx, cz, r_top, y1, color_top, 1.0, segments)

        def box(cx, cy, cz, sx, sy, sz, color, alpha=1.0):
            hx, hy, hz = sx / 2.0, sy / 2.0, sz / 2.0
            x0, x1 = cx - hx, cx + hx
            y0, y1 = cy - hy, cy + hy
            z0, z1 = cz - hz, cz + hz
            col(color, alpha)
            gl.glBegin(gl.GL_QUADS)
            for quad in (
                ((x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)),
                ((x0, y0, z0), (x0, y1, z0), (x1, y1, z0), (x1, y0, z0)),
                ((x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)),
                ((x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0)),
                ((x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)),
            ):
                for vx, vy, vz in quad:
                    gl.glVertex3f(vx, vy, vz)
            gl.glEnd()

        def wall(x1, z1, x2, z2, height, color, alpha=1.0):
            col(color, alpha)
            gl.glBegin(gl.GL_QUADS)
            gl.glVertex3f(x1, 0.0, z1)
            gl.glVertex3f(x2, 0.0, z2)
            gl.glVertex3f(x2, height, z2)
            gl.glVertex3f(x1, height, z1)
            gl.glEnd()

        def glyph(kind, cx, y, cz, r, color):
            shapes = {
                BUFF_FAST: (((0.25, -0.75), (-0.2, -0.1)), ((-0.2, -0.1), (0.15, -0.1)),
                            ((0.15, -0.1), (-0.2, 0.75))),
                BUFF_TINI: (((-0.32, -0.32), (0.32, -0.32)), ((0.32, -0.32), (0.32, 0.32)),
                            ((0.32, 0.32), (-0.32, 0.32)), ((-0.32, 0.32), (-0.32, -0.32))),
                BUFF_BIG: (((0.0, -0.65), (0.0, 0.65)), ((-0.65, 0.0), (0.65, 0.0))),
                BUFF_FIELD: (((0.0, -0.65), (0.5, -0.35)), ((0.5, -0.35), (0.42, 0.35)),
                             ((0.42, 0.35), (0.0, 0.7)), ((0.0, 0.7), (-0.42, 0.35)),
                             ((-0.42, 0.35), (-0.5, -0.35)), ((-0.5, -0.35), (0.0, -0.65))),
                BUFF_DISARM: (((-0.45, -0.45), (0.45, 0.45)), ((0.45, -0.45), (-0.45, 0.45))),
                BUFF_LONG: (((-0.65, 0.0), (0.65, 0.0)), ((-0.65, 0.0), (-0.3, -0.3)),
                            ((-0.65, 0.0), (-0.3, 0.3)), ((0.65, 0.0), (0.3, -0.3)),
                            ((0.65, 0.0), (0.3, 0.3))),
                BUFF_SLOW: (((-0.45, -0.5), (0.45, -0.5)), ((0.45, -0.5), (0.0, 0.0)),
                            ((0.0, 0.0), (0.45, 0.5)), ((0.45, 0.5), (-0.45, 0.5)),
                            ((-0.45, 0.5), (0.0, 0.0)), ((0.0, 0.0), (-0.45, -0.5))),
                BUFF_STICK: (((0.0, -0.65), (0.45, 0.0)), ((0.45, 0.0), (0.0, 0.65)),
                             ((0.0, 0.65), (-0.45, 0.0)), ((-0.45, 0.0), (0.0, -0.65))),
                BUFF_ANTIDOTE: (((0.0, -0.6), (0.0, 0.6)), ((-0.6, 0.0), (0.6, 0.0)),
                                ((-0.42, -0.42), (0.42, -0.42)), ((0.42, -0.42), (0.42, 0.42)),
                                ((0.42, 0.42), (-0.42, 0.42)), ((-0.42, 0.42), (-0.42, -0.42))),
            }
            gl.glLineWidth(3.0)
            col(color, 0.95)
            gl.glBegin(gl.GL_LINES)
            for (x1, z1), (x2, z2) in shapes.get(kind, ()):
                gl.glVertex3f(cx + x1 * r, y, cz + z1 * r)
                gl.glVertex3f(cx + x2 * r, y, cz + z2 * r)
            gl.glEnd()

        gl.glViewport(0, 0, WIDTH, HEIGHT)
        gl.glClearColor(0.027, 0.051, 0.098, 1.0)
        gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
        gl.glEnable(gl.GL_DEPTH_TEST)
        gl.glDepthFunc(gl.GL_LEQUAL)
        gl.glDisable(gl.GL_CULL_FACE)
        gl.glEnable(gl.GL_BLEND)
        gl.glBlendFunc(gl.GL_SRC_ALPHA, gl.GL_ONE_MINUS_SRC_ALPHA)
        gl.glShadeModel(gl.GL_FLAT)

        pads = state.get("pads") or [[CENTER_X - 132, 0, 0, 0, 0, 0],
                                     [CENTER_X + 132, 0, 0, 0, 0, 0]]
        active = state.get("buffs_active") or []
        local_team = 0 if self.flip_view else 1
        lpad = pads[local_team] if local_team < len(pads) else pads[0]
        player_x = float(lpad[0]) - CENTER_X
        player_y = paddle_y(local_team, float(lpad[2]), float(lpad[3]))
        player_z = player_y - CENTER_Y
        direction = 1.0 if local_team == 0 else -1.0
        cam_x = player_x
        cam_y = 270.0
        cam_z = player_z - direction * 430.0
        look_x = player_x
        look_z = player_z + direction * 440.0

        gl.glMatrixMode(gl.GL_PROJECTION)
        gl.glLoadIdentity()
        glu.gluPerspective(52.0, WIDTH / float(HEIGHT), 1.0, 3000.0)
        gl.glMatrixMode(gl.GL_MODELVIEW)
        gl.glLoadIdentity()
        glu.gluLookAt(cam_x, cam_y, cam_z, look_x, 4.0, look_z, 0.0, 1.0, 0.0)

        half_w = ARENA_W / 2.0
        half_h = ARENA_H / 2.0

        # Table slab and ice floor.
        box(0.0, -12.0, 0.0, ARENA_W + 36.0, 24.0, ARENA_H + 36.0, (16, 26, 43))
        col((7, 17, 31))
        gl.glBegin(gl.GL_QUADS)
        gl.glVertex3f(-half_w, 0.6, -half_h)
        gl.glVertex3f(half_w, 0.6, -half_h)
        gl.glVertex3f(half_w, 0.6, half_h)
        gl.glVertex3f(-half_w, 0.6, half_h)
        gl.glEnd()

        # Floor grid, center line and rings.
        gl.glLineWidth(1.0)
        col((24, 48, 82), 0.85)
        gl.glBegin(gl.GL_LINES)
        gx = -half_w + 48.0
        while gx < half_w:
            gl.glVertex3f(gx, 1.0, -half_h + 8.0)
            gl.glVertex3f(gx, 1.0, half_h - 8.0)
            gx += 84.0
        gz = -half_h + 48.0
        while gz < half_h:
            gl.glVertex3f(-half_w + 8.0, 1.0, gz)
            gl.glVertex3f(half_w - 8.0, 1.0, gz)
            gz += 84.0
        gl.glEnd()
        gl.glLineWidth(2.0)
        col((62, 110, 160), 0.9)
        gl.glBegin(gl.GL_LINES)
        gl.glVertex3f(-half_w + 8.0, 1.2, 0.0)
        gl.glVertex3f(half_w - 8.0, 1.2, 0.0)
        gl.glEnd()
        ring(0.0, 0.0, 74.0, 1.4, (62, 110, 160), 0.85, 64, 2.0)
        ring(0.0, (ARENA_TOP + 105.0) - CENTER_Y, 118.0, 1.4, RED, 0.55, 64, 2.0)
        ring(0.0, (ARENA_BOTTOM - 105.0) - CENTER_Y, 118.0, 1.4, BLUE, 0.55, 64, 2.0)

        # Perimeter rails, split around goal mouths (LONG widens the gap).
        goal_top = state_goal_half(state, 0)
        goal_bot = state_goal_half(state, 1)
        rail_h = 24.0
        rail_col = (58, 82, 114)
        rail_edge = (150, 180, 220)
        wall(-half_w, -half_h, -half_w, half_h, rail_h, rail_col)
        wall(half_w, -half_h, half_w, half_h, rail_h, rail_col)
        for side, half_goal, team in ((-half_h, goal_top, 0), (half_h, goal_bot, 1)):
            wall(-half_w, side, -half_goal, side, rail_h, rail_col)
            wall(half_goal, side, half_w, side, rail_h, rail_col)
            depth = -18.0 if side < 0 else 18.0
            wall(-half_goal, side + depth, half_goal, side + depth, rail_h * 0.72, team_rgb(team))
            wall(-half_goal, side, -half_goal, side + depth, rail_h * 0.72, team_rgb(team))
            wall(half_goal, side, half_goal, side + depth, rail_h * 0.72, team_rgb(team))
        col(rail_edge, 0.85)
        gl.glLineWidth(2.0)
        gl.glBegin(gl.GL_LINES)
        for xline in (-half_w, half_w):
            gl.glVertex3f(xline, rail_h, -half_h)
            gl.glVertex3f(xline, rail_h, half_h)
        for side, half_goal in ((-half_h, goal_top), (half_h, goal_bot)):
            gl.glVertex3f(-half_w, rail_h, side)
            gl.glVertex3f(-half_goal, rail_h, side)
            gl.glVertex3f(half_goal, rail_h, side)
            gl.glVertex3f(half_w, rail_h, side)
        gl.glEnd()

        # FIELD force-field barriers (translucent wall across the protected goal).
        for team in (0, 1):
            if field_active(active, team):
                side = -half_h if team == 0 else half_h
                z_plane = side + (10.0 if team == 0 else -10.0)
                x_span = state_goal_half(state, team) + FIELD_MARGIN
                pulse = 0.5 + 0.5 * math.sin(now * 4.0 + team)
                col(FIELD_BLUE, 0.14 + 0.05 * pulse)
                gl.glBegin(gl.GL_QUADS)
                gl.glVertex3f(-x_span, 0.6, z_plane)
                gl.glVertex3f(x_span, 0.6, z_plane)
                gl.glVertex3f(x_span, 46.0, z_plane)
                gl.glVertex3f(-x_span, 46.0, z_plane)
                gl.glEnd()
                gl.glLineWidth(2.0)
                col(FIELD_BLUE_BRIGHT, 0.55 + 0.25 * pulse)
                gl.glBegin(gl.GL_LINE_LOOP)
                for vx, vy in ((-x_span, 0.6), (x_span, 0.6), (x_span, 46.0), (-x_span, 46.0)):
                    gl.glVertex3f(vx, vy, z_plane)
                gl.glEnd()

        # Field pickups (buffs and bomb debuffs).
        for item in state.get("buffs_field") or []:
            if len(item) < 6:
                continue
            kind = item[1]
            if not isinstance(kind, int) or not (0 <= kind < len(BUFF_NAMES)):
                continue
            bx, by, ttl, age = float(item[2]), float(item[3]), float(item[4]), float(item[5])
            if ttl <= BUFF_BLINK_TIME and math.sin(now * 18.0 + bx * 0.03 + by * 0.02) < -0.25:
                continue
            scale = (0.35 + 0.65 * clamp(age / 0.24, 0.0, 1.0)) if age < 0.24 else 1.0
            cx, cz = wx(bx), wz(by)
            bob = math.sin(now * 3.0 + bx * 0.03 + by * 0.02) * 2.0
            disc(cx, cz, 27.0 * scale, 1.2, BUFF_COLORS[kind], 0.18, 24)
            box(cx, 5.5 + bob, cz, 30.0 * scale, 8.0 * scale, 30.0 * scale, BUFF_DARK[kind], 0.95)
            box(cx, 11.0 + bob, cz, 23.0 * scale, 4.0 * scale, 23.0 * scale, BUFF_COLORS[kind], 0.95)
            glyph(kind, cx, 13.6 + bob, cz, 12.0 * scale, BUFF_BRIGHT[kind])

        for item in state.get("debuffs_field") or []:
            if len(item) < 5:
                continue
            bx, by, ttl, age = float(item[1]), float(item[2]), float(item[3]), float(item[4])
            if ttl <= BUFF_BLINK_TIME and math.sin(now * 18.0 + bx * 0.03 + by * 0.02) < -0.25:
                continue
            scale = (0.35 + 0.65 * clamp(age / 0.24, 0.0, 1.0)) if age < 0.24 else 1.0
            cx, cz = wx(bx), wz(by)
            bob = math.sin(now * 3.0 + bx * 0.05) * 2.0
            disc(cx, cz, 30.0 * scale, 1.2, DISARM_RED, 0.18, 24)
            box(cx, 5.5 + bob, cz, 32.0 * scale, 8.0 * scale, 32.0 * scale, (6, 7, 11), 0.96)
            for edge_x, edge_z in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                if edge_x:
                    box(cx + edge_x * 16.0 * scale, 10.4 + bob, cz,
                        2.4, 2.4, 34.0 * scale, DISARM_RED, 0.95)
                else:
                    box(cx, 10.4 + bob, cz + edge_z * 16.0 * scale,
                        34.0 * scale, 2.4, 2.4, DISARM_RED, 0.95)
            glyph(BUFF_DISARM, cx, 12.4 + bob, cz, 11.0 * scale, (255, 176, 188))

        # Arena fog (hidden on sides protected by Antidote).
        fog_time = float(state.get("fog_time") or 0.0)
        if fog_time > 0.0:
            elapsed = FOG_DURATION - fog_time
            vis = clamp(min(elapsed, fog_time) / 0.45, 0.0, 1.0)
            if vis > 0.01:
                block_red = has_antidote(active, 0)
                block_blue = has_antidote(active, 1)
                for i in range(9):
                    fz = math.cos(now * 0.28 + i * 2.3) * (half_h * 0.68)
                    if (fz < 0.0 and block_red) or (fz >= 0.0 and block_blue):
                        continue
                    fx = math.sin(now * 0.22 + i * 1.7) * (half_w * 0.68)
                    disc(fx, fz, 82.0, 2.6 + i * 0.02, (12, 16, 28), 0.16 * vis, 20)

        # Puck trail.
        trail = getattr(self.view, "trail", None) or []
        trail_total = len(trail)
        for i, (tx, ty) in enumerate(trail):
            frac = (i + 1) / float(trail_total)
            disc(wx(tx), wz(ty), max(2.0, PUCK_R * 0.78 * frac),
                 1.8 + i * 0.01, PUCK_YELLOW, 0.35 * frac * frac, 16)

        # Saucers with charge, active/debuff rings, stored-buff badges and pulses.
        for team in (0, 1):
            pad = pads[team] if team < len(pads) else [CENTER_X, 0, 0, 0, 0, 0]
            x = wx(pad[0])
            z = wz(paddle_y(team, float(pad[2]), float(pad[3])))
            radius = state_paddle_radius(state, team)
            blackened = bool((state.get("black_ufo") or [False, False])[team])
            if blackened:
                body_dark, body, body_light = (14, 14, 20), (38, 38, 48), (124, 124, 144)
                dome, accent = (60, 60, 76), (255, 77, 94)
            elif team == 0:
                body_dark, body, body_light = RED_DARK, RED, RED_BRIGHT
                dome, accent = INK, RED_BRIGHT
            else:
                body_dark, body, body_light = BLUE_DARK, BLUE, BLUE_BRIGHT
                dome, accent = INK, BLUE_BRIGHT

            disc(x, z, radius * 1.08, 1.3, (0, 0, 0), 0.42, 28)
            cylinder(x, z, radius, radius * 0.72, 4.0, 16.0, body_dark, body, 28)
            disc(x, z, radius * 0.72, 16.5, body_light, 1.0, 28)
            cylinder(x, z, radius * 0.38, radius * 0.26, 17.0, 24.0, body, dome, 20)
            disc(x, z, radius * 0.26, 24.5, dome, 0.95, 20)
            ring(x, z, radius, 5.0, accent, 0.85, 32, 2.5)

            charge = clamp(float(pad[1]), 0.0, 1.0)
            if charge > 0.005:
                full = charge >= 0.995
                partial_ring(x, z, radius + 9.0, 6.0,
                             PUCK_YELLOW if full else accent, 0.9,
                             1.0 if full else charge, 40, 4.0)

            own = active[team] if team < len(active) else None
            own_kind = int(own[0]) if own else -1
            own_time = float(own[1]) if own and len(own) > 1 else 0.0
            effect = None
            effect_alpha = 0.88
            if 0 <= own_kind < len(BUFF_COLORS) and own_time > 0.0:
                effect = BUFF_COLORS[own_kind]
                if own_time <= BUFF_BLINK_WARN and math.sin(now * 18.0 + team) < -0.15:
                    effect_alpha = 0.22
            elif is_slowed(active, team):
                effect = SLOW_PINK
            elif is_disarmed(active, team):
                effect = DISARM_RED
            elif radius < PADDLE_R * 0.98:
                effect = PURPLE
            if effect is not None:
                ring(x, z, radius + 22.0, 7.0, effect, effect_alpha, 48, 4.0)
                ring(x, z, radius + 25.5, 7.0, effect, effect_alpha * 0.45, 48, 2.0)

            held = (state.get("buffs_held") or [-1, -1])[team]
            if isinstance(held, int) and 0 <= held < len(BUFF_COLORS):
                bx = x + radius * 0.95
                by = 27.0 + math.sin(now * 3.2 + team) * 2.0
                ring(bx, z, 9.5, 1.9, BUFF_COLORS[held], 0.5, 18, 2.0)
                box(bx, by, z, 12.0, 12.0, 12.0, BUFF_COLORS[held], 0.96)
                box(bx, by + 7.0, z, 7.0, 2.0, 7.0, BUFF_BRIGHT[held], 0.95)

            pulse_t = float(pad[4])
            if pulse_t > 0.0:
                progress = clamp(1.0 - pulse_t / PULSE_TIME, 0.0, 1.0)
                start_r = state_paddle_radius(state, team)
                max_r = max(PULSE_R + PULSE_BONUS * float(pad[5]), start_r)
                pr = start_r + (max_r - start_r) * ease_out_cubic(progress)
                pa = (1.0 - progress) ** 1.15 * 0.85
                ring(x, z, pr, 3.0, PUCK_YELLOW, pa, 48, 3.0)
                ring(x, z, max(1.0, pr - 7.0), 3.0, accent, pa * 0.6, 48, 2.0)

            if state.get("puck_stuck") == team:
                puck0 = state.get("puck") or [CENTER_X, CENTER_Y]
                gl.glLineWidth(3.0)
                col(BUFF_BRIGHT[BUFF_STICK], 0.95)
                gl.glBegin(gl.GL_LINES)
                gl.glVertex3f(x, 15.0, z)
                gl.glVertex3f(wx(puck0[0]), 15.0, wz(puck0[1]))
                gl.glEnd()

        # Puck.
        puck = state.get("puck") or [CENTER_X, CENTER_Y]
        px, pz = wx(puck[0]), wz(puck[1])
        disc(px, pz, PUCK_R * 1.15, 1.4, (0, 0, 0), 0.4, 20)
        cylinder(px, pz, PUCK_R, PUCK_R * 0.93, 2.0, 15.0, PUCK_DARK, PUCK_YELLOW, 24)
        disc(px, pz, PUCK_R * 0.93, 15.5, PUCK_BRIGHT, 1.0, 24)
        if state.get("puck_last_toucher") in (0, 1):
            ring(px, pz, PUCK_R + 5.0, 1.9, team_rgb(state["puck_last_toucher"]), 0.85, 24, 2.5)

        # Explosion puffs during a black-bomb blast.
        if state.get("phase") == "explode" and state.get("explode_team") in (0, 1):
            team = state["explode_team"]
            pad = pads[team] if team < len(pads) else pads[0]
            x = wx(pad[0])
            z = wz(paddle_y(team, float(pad[2]), float(pad[3])))
            elapsed = max(0.0, EXPLODE_TOTAL - float(state.get("timer") or 0.0))
            if elapsed < EXPLODE_CLOUD_TIME:
                u = clamp(elapsed / EXPLODE_CLOUD_TIME, 0.0, 1.0)
                alpha = 0.98 if u < 0.20 else 0.98 * ((1.0 - (u - 0.20) / 0.80) ** 1.25)
                expand = 0.55 + 0.85 * (1.0 - (1.0 - u) ** 3)
                for i in range(6):
                    ang = i * math.tau / 6.0 + u * 0.8
                    fx = x + math.cos(ang) * 22.0 * expand
                    fz = z + math.sin(ang) * 22.0 * expand
                    fy = 17.0 + 12.0 * expand + math.sin(i * 1.7) * 5.0
                    disc(fx, fz, 25.0 * expand, fy, (140, 146, 158), alpha * 0.38, 16)
                disc(x, z, 32.0 * expand, 15.0, (255, 92, 62), alpha * 0.45, 20)

        gl.glDisable(gl.GL_DEPTH_TEST)
        gl.glDisable(gl.GL_BLEND)
        self._draw_surface_overlay(gl, self.display)

    def _change_volume(self, delta):
        volume = self.audio.adjust_volume(delta)
        if self.audio.muted:
            self.audio.muted = False
        self._save_settings()
        self._show_toast("VOLUME %d%%" % int(round(volume * 100)))
        self.audio.play("hover")

    def _close_discovery(self):
        if self.discovery is not None:
            try:
                self.discovery.close()
            except Exception:
                pass
            self.discovery = None

    def _close_host(self):
        if self.host_net is not None:
            try:
                self.host_net.close()
            except Exception:
                pass
            self.host_net = None

    def _close_client(self, notify=False):
        if self.client_net is not None:
            try:
                self.client_net.close(notify=notify)
            except Exception:
                pass
            self.client_net = None

    def goto_menu(self):
        self._close_discovery()
        self._close_host()
        self._close_client(notify=False)
        self.mode = None
        self.engine = None
        self.view = None
        self.current_state = None
        self.match_notice = None
        self.modal_kind = None
        self._set_screen("menu")

    def goto_join(self, error=None):
        self._close_discovery()
        self._close_host()
        self._close_client(notify=False)
        self.join_error = error or ""
        self.discovered = []
        self._set_screen("join")
        try:
            self.discovery = DiscoveryListener()
        except Exception:
            self.discovery = None

    def _close_local_inputs(self):
        if self.local_input is not None:
            try:
                self.local_input.close()
            except Exception:
                pass
            self.local_input = None

    def _local_device_by_id(self, device_id):
        for dev in self.local_devices:
            if dev.id == device_id:
                return dev
        return None

    def _default_local_links(self):
        devices = self.local_devices
        if not devices:
            self.local_blue_id = None
            self.local_red_id = None
            return
        keyboards = [d for d in devices if getattr(d, "category", "keyboard") == "keyboard"]
        controllers = [d for d in devices if getattr(d, "category", "") == "controller"]
        direct = [d for d in keyboards if d.direct]
        if len(controllers) >= 2:
            # Two (or more) controllers: first two link to Blue and Red.
            blue, red = controllers[0], controllers[1]
        elif direct:
            # Direct keyboard still links to Blue first; Red prefers a controller
            # if one is connected, otherwise the next device.
            blue = direct[0]
            red = controllers[0] if controllers else next(
                (d for d in devices if d.id != blue.id), blue)
        elif controllers:
            # Only Bluetooth keyboards / no direct keyboard: one controller goes
            # to Blue, Red gets the next device (keyboard or second controller).
            blue = controllers[0]
            red = next((d for d in devices if d.id != blue.id), blue)
        else:
            # Bluetooth-only or virtual keyboards.
            blue = devices[0]
            red = next((d for d in devices if d.id != blue.id), blue)
        self.local_blue_id = blue.id
        self.local_red_id = red.id

    def goto_local_setup(self):
        self._close_discovery()
        self._close_host()
        self._close_client(notify=False)
        self._close_local_inputs()
        self.local_devices = discover_local_devices()
        self._default_local_links()
        self._local_setup_first_frame = True
        self._set_screen("local_setup")

    def _refresh_local_devices(self):
        old_blue, old_red = self.local_blue_id, self.local_red_id
        self.local_devices = discover_local_devices()
        ids = {d.id for d in self.local_devices}
        if old_blue in ids and old_red in ids:
            self.local_blue_id, self.local_red_id = old_blue, old_red
        else:
            self._default_local_links()

    def _assign_local_device(self, slot, device_id):
        # slot 0 = BLUE, slot 1 = RED
        devices = self.local_devices
        ids = [d.id for d in devices]
        if device_id not in ids:
            return
        if slot == 0:
            if device_id == self.local_blue_id:
                return
            old_blue = self.local_blue_id
            self.local_blue_id = device_id
            if len(ids) >= 2 and self.local_red_id == device_id:
                self.local_red_id = old_blue if old_blue in ids else next(i for i in ids if i != device_id)
        else:
            if device_id == self.local_red_id:
                return
            old_red = self.local_red_id
            self.local_red_id = device_id
            if len(ids) >= 2 and self.local_blue_id == device_id:
                self.local_blue_id = old_red if old_red in ids else next(i for i in ids if i != device_id)

    def _start_local_selected(self):
        blue = self._local_device_by_id(self.local_blue_id)
        red = self._local_device_by_id(self.local_red_id)
        self.start_local(blue, red)

    @staticmethod
    def _short_device_name(device, limit=20):
        name = device.name if device is not None else "Keyboard"
        if len(name) > limit:
            name = name[:limit - 1].rstrip() + "…"
        return name

    def _local_match_status(self, blue, red):
        if blue is None and red is None:
            return "SHARED KEYBOARD  ·  RED: A/D + SPACE  ·  BLUE: ARROWS + R-SHIFT"
        if blue is not None and red is not None and blue.id == red.id:
            return "SHARED %s [%s]  ·  RED: A/D + SPACE  ·  BLUE: ARROWS + R-SHIFT" % (
                self._short_device_name(blue, 18), blue.badge)
        tags = []
        if blue is not None:
            tags.append("BLUE: %s [%s]" % (self._short_device_name(blue, 18), blue.badge))
        if red is not None:
            tags.append("RED: %s [%s]" % (self._short_device_name(red, 18), red.badge))
        return "  ·  ".join(tags)

    def start_local(self, blue_device=None, red_device=None):
        self._close_discovery()
        self._close_host()
        self._close_client(notify=False)
        self._close_local_inputs()
        self.local_input = LocalInputManager(blue_device=blue_device, red_device=red_device)
        self.mode = "local"
        self.engine = GameState()
        self.view = MatchView(self.audio)
        self.current_state = self.engine.snapshot()
        self.match_status = self._local_match_status(blue_device, red_device)
        self.match_notice = None
        self.rematch_clicked = False
        self.modal_kind = None
        self.flip_view = False
        self._set_screen("match")

    def _start_cpu(self, difficulty="normal"):
        level = difficulty if difficulty in CPU_LEVELS else "normal"
        self._close_discovery()
        self._close_host()
        self._close_client(notify=False)
        self.mode = "cpu"
        self.cpu_difficulty = level
        self._save_settings()
        self.cpu_brain.set_difficulty(level)
        self.match_elapsed = 0.0
        if self.cpu_format == "timed":
            self.engine = GameState(WIN_SCORE, timed_seconds=self.cpu_time)
        else:
            self.engine = GameState(self.cpu_points)
        self.view = MatchView(self.audio)
        self.view.flipped = False
        self.flip_view = False
        self.current_state = self.engine.snapshot()
        self.match_status = "YOU ARE BLUE  ·  %s DIFFICULTY  ·  DEFEND THE BOTTOM" % CPU_DIFFICULTY_LABELS[level]
        self.match_notice = None
        self.rematch_clicked = False
        self.modal_kind = None
        self._set_screen("match")

    def start_host_lobby(self):
        self._close_discovery()
        self._close_host()
        self._close_client(notify=False)
        self.host_error = ""
        self.host_copied_until = 0.0
        self.host_ips = local_ip_addresses()
        try:
            self.host_net = HostNet(self.port)
        except OSError as exc:
            self.host_net = None
            if getattr(exc, "errno", None) in (98, 48, 10048):
                next_port = self.port + 1 if self.port < 65535 else 50007
                self.host_error = "Port %d is already in use. Close the other host or try --port %d." % (
                    self.port, next_port)
            else:
                self.host_error = "Could not open the hosting socket: %s" % exc
        self._set_screen("host_lobby")

    def _start_host_match(self):
        self.mode = "host"
        if self.host_format == "timed":
            self.engine = GameState(WIN_SCORE, timed_seconds=self.host_time)
        else:
            self.engine = GameState(self.host_points)
        self.view = MatchView(self.audio)
        self.current_state = self.engine.snapshot()
        primary = self.host_ips[0] if self.host_ips else "127.0.0.1"
        port = self.host_net.port if self.host_net is not None else self.port
        peer = "CHALLENGER"
        if self.host_net is not None and self.host_net.peer_name:
            peer = self.host_net.peer_name.upper()
        self.match_status = "YOU ARE RED  ·  %s:%d  ·  VS %s" % (primary, port, peer)
        self.match_notice = None
        self.rematch_clicked = False
        self.modal_kind = None
        self.flip_view = True           # LAN POV: the host's RED deflector is at the bottom
        self._set_screen("match")

    def _start_connect_to(self, host, port):
        self._close_client(notify=False)
        self.connect_target = "%s:%d" % (host, port) if ":" not in host else "[%s]:%d" % (host, port)
        try:
            net = ClientNet(host, port)
        except Exception as exc:
            self.goto_join(error="Could not start the connection: %s" % exc)
            return
        if net.state == "failed":
            error = net.error or "Could not connect."
            net.close()
            self.goto_join(error=error)
            return
        self.client_net = net
        self._set_screen("connecting")

    def _start_connect_from_field(self):
        try:
            host, port = parse_address(self.join_text, self.port)
        except ValueError as exc:
            msg = str(exc)
            if not msg or "invalid literal" in msg or "base 10" in msg:
                msg = "Invalid address. Use HOST or HOST:PORT."
            self.join_error = msg
            self.audio.play("wall", gap=0.1)
            return
        self._start_connect_to(host, port)

    def _start_client_match(self):
        net = self.client_net
        host_name = (net.host_name if net is not None and net.host_name else "HOST").upper()
        target = self.connect_target or (net.remote_label if net is not None else "")
        self.mode = "client"
        self.engine = None
        self.view = MatchView(self.audio)
        self.current_state = net.state_data if net is not None else None
        self.match_status = "YOU ARE BLUE  ·  HOST %s @ %s" % (host_name, target)
        self.match_notice = None
        self.rematch_clicked = False
        self.modal_kind = None
        self.flip_view = False          # LAN POV: the joiner's BLUE deflector is already at the bottom
        self._set_screen("match")

    def _leave_match_to_menu(self):
        mode = self.mode
        if mode == "client":
            self._close_client(notify=True)
        elif mode == "host":
            self._close_host()
        self.mode = None
        self.engine = None
        self.view = None
        self.current_state = None
        self.match_notice = None
        self.modal_kind = None
        self.rematch_clicked = False
        self._set_screen("menu")

    # -- autostart / buttons ----------------------------------------------
    def autostart(self, args):
        if args.host:
            self.start_host_lobby()
        elif args.join:
            try:
                host, port = parse_address(args.join, self.port)
            except ValueError as exc:
                self.goto_join(error=str(exc))
                if args.join.strip():
                    self.join_text = args.join.strip()[:36]
                return
            self._start_connect_to(host, port)
        elif args.local:
            self.start_local()
        elif getattr(args, "open_join", False):
            self.goto_join()

    def _add_button(self, rect, action, value=None, disabled=False, accent=BLUE):
        idx = len(self.buttons)
        self.buttons.append({
            "rect": pygame.Rect(rect), "action": action, "value": value,
            "disabled": bool(disabled), "accent": accent,
        })
        return idx

    def _hit_button(self, pos):
        for i, button in enumerate(self.buttons):
            if button["rect"].collidepoint(pos):
                return i
        return None

    def _activate_selected(self):
        if 0 <= self.selected < len(self.buttons):
            button = self.buttons[self.selected]
            if not button["disabled"]:
                self._activate(button["action"], button["value"])

    def _activate(self, action, value=None):
        if action != "hover":
            self.audio.play("click")
        if action == "host":
            self.start_host_lobby()
        elif action == "join":
            self.goto_join()
        elif action == "cpu":
            self._close_discovery()
            self._set_screen("cpu_select")
        elif action == "cpu_start":
            self._start_cpu(value or "normal")
        elif action == "local":
            self.goto_local_setup()
        elif action == "local_pick" and value:
            try:
                team, device_id = value
                self._assign_local_device(int(team), str(device_id))
            except (TypeError, ValueError):
                pass
        elif action == "local_start":
            self._start_local_selected()
        elif action == "local_refresh":
            self._refresh_local_devices()
        elif action == "howto":
            self._close_discovery()
            self._set_screen("howto")
        elif action == "quit":
            self.running = False
        elif action == "back":
            self.goto_menu()
        elif action == "connect":
            self._start_connect_from_field()
        elif action == "join_host" and value:
            self._start_connect_to(value["ip"], int(value["port"]))
        elif action == "cancel_host":
            self.goto_menu()
        elif action == "copy_addr":
            self._copy_host_address()
        elif action == "render_mode":
            self._toggle_render_mode()
        elif action == "restart":
            self._restart_match()
        elif action == "host_format":
            self.host_format = "timed" if value == "timed" else "first"
        elif action == "host_points":
            try:
                points = int(value)
            except (TypeError, ValueError):
                points = WIN_SCORE
            self.host_points = points if points in (3, 5, 7, 10) else WIN_SCORE
        elif action == "host_time":
            try:
                seconds = int(value)
            except (TypeError, ValueError):
                seconds = 300
            self.host_time = seconds if seconds in (60, 120, 180, 300) else 300
        elif action == "cpu_format":
            self.cpu_format = "timed" if value == "timed" else "first"
            self._save_settings()
        elif action == "cpu_points":
            try:
                points = int(value)
            except (TypeError, ValueError):
                points = WIN_SCORE
            self.cpu_points = points if points in (3, 5, 7, 10) else WIN_SCORE
            self._save_settings()
        elif action == "cpu_time":
            try:
                seconds = int(value)
            except (TypeError, ValueError):
                seconds = 300
            self.cpu_time = seconds if seconds in (60, 120, 180, 300) else 300
            self._save_settings()
        elif action == "cancel_connect":
            self._close_client(notify=False)
            self.goto_join()
        elif action == "resume":
            self._request_pause(False)
        elif action == "rematch":
            self._request_rematch()
        elif action == "leave":
            self._leave_match_to_menu()

    def _copy_host_address(self):
        if self.host_net is None:
            return
        primary = self.host_ips[0] if self.host_ips else "127.0.0.1"
        address = "%s:%d" % (primary, self.host_net.port)
        if copy_to_clipboard(address):
            self.host_copied_until = self.now + 1.8

    # -- input helpers -----------------------------------------------------
    @staticmethod
    def _read_lan_inputs():
        keys = pygame.key.get_pressed()
        return InputState(
            keys[pygame.K_a] or keys[pygame.K_LEFT],
            keys[pygame.K_d] or keys[pygame.K_RIGHT],
            keys[pygame.K_SPACE],
        )

    def _read_local_inputs(self):
        keys = pygame.key.get_pressed()
        if self.local_input is not None:
            return self.local_input.read_inputs(keys)
        red = InputState(keys[pygame.K_a], keys[pygame.K_d], keys[pygame.K_SPACE])
        blue = InputState(keys[pygame.K_LEFT], keys[pygame.K_RIGHT],
                          keys[pygame.K_RSHIFT] or keys[pygame.K_RETURN])
        return red, blue

    def _current_state(self):
        if self.mode == "client":
            return self.client_net.state_data if self.client_net is not None else None
        return self.current_state

    def _request_use_buff(self, team):
        """Activate a saved buff (click on its side-card row, or Q/E)."""
        state = self._current_state()
        if state is None or self.match_notice is not None:
            return False
        if state["phase"] != "play" or state.get("paused"):
            return False
        if self.mode == "cpu" and team != 1:
            return False
        if self.mode == "host" and team != 0:
            return False
        if self.mode == "client":
            if team != 1 or self.client_net is None:
                return False
            held = state.get("buffs_held") or [-1, -1]
            if held[1] < 0:
                return False
            self.audio.play("buff", gap=0.08)
            self.client_net.send_use()
            return True
        if self.engine is None:
            return False
        if self.engine.activate_buff(team):
            self.audio.play("buff", gap=0.08)
            return True
        return False

    def _request_pause(self, paused):
        if self.mode in ("local", "cpu"):
            if self.engine is not None:
                self.engine.set_paused(paused)
        elif self.mode == "host":
            if self.engine is not None:
                self.engine.set_paused(paused)
        elif self.mode == "client":
            if self.client_net is not None:
                self.client_net.send_pause(paused)

    def _restart_match(self):
        """Pause-menu Restart: reset the current solo/local match immediately."""
        if self.mode not in ("local", "cpu") or self.engine is None:
            return
        self.engine.reset_match()
        self.current_state = self.engine.snapshot()
        if self.view is not None:
            self.view.last_ev = None
            self.view.prev_phase = None
            self.view.trail.clear()
            self.view.particles.clear()
        self.audio.play("click")
        self._show_toast("MATCH RESTARTED")

    def _request_rematch(self):
        state = self._current_state()
        if state is None or self.match_notice is not None or state["phase"] != "over":
            return
        if self.mode in ("local", "cpu"):
            if self.engine is not None:
                self.engine.reset_match()
        elif self.mode == "host":
            if self.engine is not None and not state["rematch"][0]:
                self.engine.request_rematch(0)
        elif self.mode == "client":
            if self.client_net is not None and not state["rematch"][1] and not self.rematch_clicked:
                self.rematch_clicked = True
                self.client_rematch_sent_at = time.monotonic()
                self.client_net.send_rematch()

    def _menu_joystick(self):
        try:
            if not pygame.joystick.get_init():
                pygame.joystick.init()
            for i in range(pygame.joystick.get_count()):
                try:
                    joy = pygame.joystick.Joystick(i)
                    joy.init()
                    return joy
                except pygame.error:
                    continue
        except pygame.error:
            pass
        return None

    def _menu_gamepad_navigate(self, dx, dy):
        if self.screen == "match" and self.modal_kind is None:
            return
        if not self.buttons:
            return
        if dx < 0 or dy < 0:
            self._nav(-1)
        elif dx > 0 or dy > 0:
            self._nav(1)

    def _menu_gamepad_confirm(self):
        if self.screen == "match":
            if self.modal_kind in ("paused", "over", "notice"):
                if self.buttons:
                    self._activate_selected()
                elif self.modal_kind == "paused":
                    self._request_pause(False)
                elif self.modal_kind == "over":
                    self._request_rematch()
                else:
                    self._leave_match_to_menu()
            return
        if self.buttons:
            self._activate_selected()

    def _menu_gamepad_back(self):
        if self.screen == "match":
            if self.modal_kind == "paused":
                self._request_pause(False)
            elif self.modal_kind in ("over", "notice"):
                self._leave_match_to_menu()
            return
        if self.screen == "menu":
            return
        if self.screen == "connecting":
            self._activate("cancel_connect")
        elif self.screen == "host_lobby":
            self._activate("cancel_host")
        else:
            self._activate("back")

    def _poll_menu_gamepad(self, now):
        if now - self._menu_pad_last < 0.03:
            return
        self._menu_pad_last = now
        joy = self._menu_joystick()
        if joy is None:
            self._menu_pad_prev = None
            return
        dx, dy, confirm, back, start = controller_menu_state(joy)
        live = self.screen == "match" and self.modal_kind is None
        if live:
            prev = self._menu_pad_prev or {}
            if start and not prev.get("start", False):
                self._request_pause(True)
                # Keep the held Start/A state so the paused modal doesn't
                # immediately activate Resume on the next poll.
                self._menu_pad_prev = {"dx": 0, "dy": 0, "confirm": bool(confirm),
                                       "back": bool(back), "start": True, "next_at": now + 0.4}
            else:
                self._menu_pad_prev = None
            return
        prev = self._menu_pad_prev or {
            "dx": 0, "dy": 0, "confirm": False, "back": False, "start": False, "next_at": 0.0,
        }
        next_at = prev["next_at"]
        if dx or dy:
            if (dx, dy) != (prev["dx"], prev["dy"]):
                self._menu_gamepad_navigate(dx, dy)
                self.audio.play("hover", gap=0.04)
                next_at = now + 0.36
            elif now >= next_at:
                self._menu_gamepad_navigate(dx, dy)
                self.audio.play("hover", gap=0.04)
                next_at = now + 0.13
        if confirm and not prev["confirm"]:
            self._menu_gamepad_confirm()
        if back and not prev["back"]:
            self._menu_gamepad_back()
        self._menu_pad_prev = {"dx": dx, "dy": dy, "confirm": bool(confirm),
                               "back": bool(back), "start": bool(start), "next_at": next_at}

    # -- per-frame update --------------------------------------------------
    def update(self, dt, now):
        self.now = now
        self._poll_menu_gamepad(now)
        if self.screen == "join":
            if self.discovery is not None:
                self.discovery.update(now)
                self.discovered = self.discovery.nearby()[:3]
            else:
                self.discovered = []
        elif self.screen == "host_lobby":
            if self.host_net is not None:
                self.host_net.update(None, now)
                if self.host_net.state == "connected":
                    self._start_host_match()
        elif self.screen == "connecting":
            self._update_connecting(now)
        elif self.screen == "match":
            self._update_match(dt, now)

    def _update_connecting(self, now):
        net = self.client_net
        if net is None:
            self.goto_join(error="Connection cancelled.")
            return
        net.update(now)
        if net.state in ("failed", "disconnected"):
            error = net.error or "Connection failed."
            self._close_client(notify=False)
            self.goto_join(error=error)
        elif net.state == "connected" and net.state_data is not None:
            self._start_client_match()

    def _update_match(self, dt, now):
        if self.mode == "host":
            if self.host_net is None:
                self.match_notice = "Host connection is unavailable."
            else:
                self.host_net.update(self.engine, now)
                if self.host_net.state == "disconnected":
                    self.match_notice = self.host_net.error or "Opponent disconnected."
        elif self.mode == "client":
            if self.client_net is None:
                self.match_notice = "Connection is unavailable."
            else:
                self.client_net.update(now)
                if self.client_net.state in ("disconnected", "failed"):
                    self.match_notice = self.client_net.error or "Connection lost."

        if self.match_notice is not None:
            st = self._current_state()
            if self.view is not None:
                self.view.update(st, dt)
            return

        state = None
        if self.mode == "local":
            if self.local_input is not None:
                for buff_team in self.local_input.poll():
                    self._request_use_buff(buff_team)
            inp_red, inp_blue = self._read_local_inputs()
            self.engine.update(dt, inp_red, inp_blue)
            state = self.engine.snapshot()
        elif self.mode == "cpu":
            self.match_elapsed += dt
            inp_red = self.cpu_brain.next_input(self.engine, self.match_elapsed, dt)
            inp_blue = self._read_lan_inputs()
            self.engine.update(dt, inp_red, inp_blue)
            state = self.engine.snapshot()
        elif self.mode == "host":
            inp_red = self._read_lan_inputs()
            remote = self.host_net.remote_input if self.host_net is not None else ZERO_INPUT
            self.engine.update(dt, inp_red, remote)
            state = self.engine.snapshot()
            if self.host_net is not None:
                self.host_net.send_state(state, now)
        elif self.mode == "client":
            if self.client_net is not None:
                self.client_net.update(now)
                state = self.client_net.state_data
                if self.client_net.state in ("disconnected", "failed"):
                    self.match_notice = self.client_net.error or "Connection lost."
                    return
                if state is not None:
                    self.client_net.send_input(self._read_lan_inputs())
                    if state["phase"] != "over":
                        self.rematch_clicked = False
                    elif (self.rematch_clicked and not state["rematch"][1]
                          and now - self.client_rematch_sent_at > 0.45):
                        self.client_rematch_sent_at = now
                        self.client_net.send_rematch()
        else:
            return

        if state is not None:
            self.current_state = state
        if self.view is not None:
            self.view.update(state, dt)

    # -- events ------------------------------------------------------------
    def handle_events(self, events):
        for event in events:
            if event.type == pygame.QUIT:
                self.running = False
                return
            if event.type == pygame.KEYDOWN and event.key == pygame.K_F11:
                self._toggle_fullscreen()
                continue
            if event.type == pygame.KEYDOWN and event.key == pygame.K_m and self.screen != "join":
                self.audio.toggle()
                self._save_settings()
                self._show_toast("SOUND MUTED" if self.audio.muted else "SOUND ON")
                continue
            if event.type == pygame.KEYDOWN and self.screen != "join":
                if event.key == pygame.K_v and not (event.mod & (pygame.KMOD_CTRL | pygame.KMOD_ALT | pygame.KMOD_META)):
                    self._toggle_render_mode()
                    continue
                if event.key in (pygame.K_MINUS, getattr(pygame, "K_KP_MINUS", -1)):
                    self._change_volume(-0.1)
                    continue
                if event.key in (pygame.K_EQUALS, pygame.K_PLUS, getattr(pygame, "K_KP_PLUS", -2)):
                    self._change_volume(0.1)
                    continue
            screen = self.screen
            if screen == "match":
                self._match_event(event)
            elif screen == "join":
                self._join_event(event)
            elif screen == "connecting":
                self._list_event(event, escape_action="cancel_connect")
            elif screen == "host_lobby":
                self._host_lobby_event(event)
            elif screen == "cpu_select":
                self._cpu_select_event(event)
            elif screen == "local_setup":
                self._list_event(event, escape_action="back")
            elif screen == "howto":
                self._list_event(event, escape_action="back")
            else:
                self._menu_event(event)

    def _toggle_fullscreen(self):
        try:
            pygame.display.toggle_fullscreen()
            self.settings["fullscreen"] = not bool(self.settings.get("fullscreen"))
            self._save_settings()
            self._show_toast("FULLSCREEN ON" if self.settings["fullscreen"] else "FULLSCREEN OFF")
        except pygame.error:
            pass

    def _nav(self, delta):
        if not self.buttons:
            return
        if not (0 <= self.selected < len(self.buttons)):
            self.selected = 0 if delta > 0 else len(self.buttons) - 1
        else:
            self.selected = (self.selected + delta) % len(self.buttons)

    def _mouse_motion(self, pos):
        idx = self._hit_button(pos)
        if idx is not None and idx != self.selected:
            self.selected = idx
            self.audio.play("hover", gap=0.04)

    def _mouse_click(self, pos):
        idx = self._hit_button(pos)
        if idx is None:
            return False
        self.selected = idx
        button = self.buttons[idx]
        if not button["disabled"]:
            self._activate(button["action"], button["value"])
        return True

    def _menu_event(self, event):
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_UP, pygame.K_LEFT, pygame.K_w, pygame.K_a):
                self._nav(-1)
            elif event.key in (pygame.K_DOWN, pygame.K_RIGHT, pygame.K_s, pygame.K_d):
                self._nav(1)
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self._activate_selected()
            elif event.key == pygame.K_ESCAPE:
                self.running = False
        elif event.type == pygame.MOUSEMOTION:
            self._mouse_motion(event.pos)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self._mouse_click(event.pos)

    def _list_event(self, event, escape_action):
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_UP, pygame.K_LEFT, pygame.K_w, pygame.K_a):
                self._nav(-1)
            elif event.key in (pygame.K_DOWN, pygame.K_RIGHT, pygame.K_s, pygame.K_d):
                self._nav(1)
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self._activate_selected()
            elif event.key in (pygame.K_ESCAPE, pygame.K_BACKSPACE):
                self._activate(escape_action)
        elif event.type == pygame.MOUSEMOTION:
            self._mouse_motion(event.pos)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self._mouse_click(event.pos)

    def _cpu_select_event(self, event):
        if event.type == pygame.KEYDOWN:
            shortcuts = {pygame.K_1: "easy", pygame.K_2: "normal", pygame.K_3: "hard"}
            for attr, level in (("K_KP1", "easy"), ("K_KP2", "normal"), ("K_KP3", "hard")):
                code = getattr(pygame, attr, None)
                if code is not None:
                    shortcuts[code] = level
            level = shortcuts.get(event.key)
            if level is not None:
                self._activate("cpu_start", level)
                return
        self._list_event(event, escape_action="back")

    def _host_lobby_event(self, event):
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_c:
                if self.host_net is not None:
                    self.audio.play("click")
                    self._copy_host_address()
            elif event.key in (pygame.K_UP, pygame.K_LEFT, pygame.K_w, pygame.K_a):
                self._nav(-1)
            elif event.key in (pygame.K_DOWN, pygame.K_RIGHT, pygame.K_s, pygame.K_d):
                self._nav(1)
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self._activate_selected()
            elif event.key in (pygame.K_ESCAPE, pygame.K_BACKSPACE):
                self.goto_menu()
        elif event.type == pygame.MOUSEMOTION:
            self._mouse_motion(event.pos)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self._mouse_click(event.pos)

    def _join_event(self, event):
        if event.type == pygame.KEYDOWN:
            key = event.key
            if key == pygame.K_ESCAPE:
                self.goto_menu()
            elif key == pygame.K_RETURN or key == pygame.K_KP_ENTER:
                self._activate_selected()
            elif key == pygame.K_UP:
                self._nav(-1)
            elif key == pygame.K_DOWN:
                self._nav(1)
            elif key == pygame.K_BACKSPACE:
                self.join_text = self.join_text[:-1]
                self.join_error = ""
                self.selected = 0
            elif key == pygame.K_DELETE:
                self.join_text = ""
                self.join_error = ""
                self.selected = 0
            elif key == pygame.K_v and (event.mod & pygame.KMOD_CTRL):
                pasted = paste_from_clipboard()
                cleaned = "".join(ch for ch in str(pasted).strip() if ch in JOIN_CHARS)
                if cleaned:
                    self.join_text = cleaned[:36]
                    self.join_error = ""
                    self.selected = 0
            else:
                text = event.unicode or ""
                if text and all(ch in JOIN_CHARS for ch in text):
                    if len(self.join_text) < 36:
                        self.join_text = (self.join_text + text)[:36]
                        self.join_error = ""
                        self.selected = 0
        elif event.type == pygame.MOUSEMOTION:
            self._mouse_motion(event.pos)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self._mouse_click(event.pos)

    def _match_event(self, event):
        if event.type == pygame.KEYDOWN:
            key = event.key
            if self.match_notice is not None:
                if key in (pygame.K_ESCAPE, pygame.K_BACKSPACE, pygame.K_RETURN,
                           pygame.K_KP_ENTER, pygame.K_SPACE):
                    self._leave_match_to_menu()
                return
            state = self._current_state()
            if state is None:
                if key == pygame.K_ESCAPE:
                    self._leave_match_to_menu()
                return
            if state["phase"] == "over":
                if key in (pygame.K_LEFT, pygame.K_UP, pygame.K_a, pygame.K_w):
                    self._nav(-1)
                elif key in (pygame.K_RIGHT, pygame.K_DOWN, pygame.K_d, pygame.K_s):
                    self._nav(1)
                elif key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                    if self.buttons:
                        self._activate_selected()
                    else:
                        self._request_rematch()
                elif key in (pygame.K_ESCAPE, pygame.K_BACKSPACE):
                    self._leave_match_to_menu()
            elif state.get("paused"):
                if key in (pygame.K_ESCAPE, pygame.K_p, pygame.K_BACKSPACE):
                    self._request_pause(False)
                elif key in (pygame.K_LEFT, pygame.K_UP, pygame.K_a, pygame.K_w):
                    self._nav(-1)
                elif key in (pygame.K_RIGHT, pygame.K_DOWN, pygame.K_d, pygame.K_s):
                    self._nav(1)
                elif key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                    if self.buttons:
                        self._activate_selected()
                    else:
                        self._request_pause(False)
            else:
                if key in (pygame.K_q, pygame.K_e):
                    if self.mode == "local":
                        li = self.local_input
                        if li is None:
                            self._request_use_buff(0 if key == pygame.K_q else 1)
                        else:
                            # Linked controllers / readable keyboards report their
                            # own buff buttons directly. For a shared/fallback
                            # keyboard, Q/E drive the keyboard player; when the
                            # rival is on an active controller, Q and E both
                            # activate the keyboard player's own Stored buff.
                            ctrl_teams = [t for t in (0, 1) if li.team_controller_active(t)]
                            kbd_teams = [t for t in (0, 1)
                                         if not li.team_raw_active(t)
                                         and not li.team_controller_active(t)]
                            if len(ctrl_teams) == 1:
                                other = 1 - ctrl_teams[0]
                                if other in kbd_teams:
                                    self._request_use_buff(other)
                            else:
                                buff_team = 0 if key == pygame.K_q else 1
                                if buff_team in kbd_teams:
                                    self._request_use_buff(buff_team)
                    else:
                        self._request_use_buff(1 if self.mode in ("cpu", "client") else 0)
                elif key in (pygame.K_ESCAPE, pygame.K_p):
                    self._request_pause(True)
        elif event.type == pygame.MOUSEMOTION:
            self._mouse_motion(event.pos)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            state = self._current_state()
            if (state is not None and self.match_notice is None and state["phase"] == "play"
                    and not state.get("paused")):
                buff_team = None
                if pygame.Rect(CARD_L.x + 10, CARD_L.y + 278, CARD_L.w - 20, 42).collidepoint(event.pos):
                    buff_team = 0
                elif pygame.Rect(CARD_R.x + 10, CARD_R.y + 278, CARD_R.w - 20, 42).collidepoint(event.pos):
                    buff_team = 1
                if buff_team is not None:
                    if self._request_use_buff(buff_team):
                        return
            self._mouse_click(event.pos)


# ---------------------------------------------------------------------------
# Menu / lobby screens
# ---------------------------------------------------------------------------

    def _render_menu(self, now):
        self.buttons = []
        surf = self.display
        draw_space(surf, now, self.stars)

        # Decorative deflectors on either side of the menu
        sides = (
            (166, 0, "RED // HOST", ("A", "D", "SPACE"), "LAN: YOU AT THE BOTTOM"),
            (1114, 1, "BLUE // JOINER", ("←", "→", "SPACE"), "LAN: YOU AT THE BOTTOM"),
        )
        for cx, team, title, keys, caption in sides:
            accent = RED if team == 0 else BLUE
            cy = 398
            self.fx.fill((0, 0, 0, 0))
            wobble = int(2.0 * math.sin(now * 1.3 + team * 1.7))
            pygame.draw.circle(self.fx, (*accent, 52), (cx, cy), 138 + wobble, 1)
            pygame.draw.circle(self.fx, (*accent, 28), (cx, cy), 110 - wobble, 1)
            for i in range(3):
                ang = now * (0.22 if team == 0 else -0.22) + team * 1.3 + i * math.tau / 3.0
                dx = int(cx + math.cos(ang) * 138)
                dy = int(cy + math.sin(ang) * 138)
                pygame.draw.circle(self.fx, (*PUCK_YELLOW, 120), (dx, dy), 3)
            surf.blit(self.fx, (0, 0))
            charge = 0.42 + 0.22 * math.sin(now * 1.1 + team * 2.1)
            draw_paddle_entity(surf, cx, cy, team, radius=80.0, charge=charge, show_charge=True, now=now)
            draw_spaced(surf, title, 13, accent, (cx, 208), anchor="center", bold=True, mono=True, spacing=2)
            widths = []
            font = get_font(14, bold=True, mono=True)
            for label in keys:
                widths.append(max(30, font.size(label)[0] + 16))
            total = sum(widths) + 6 * (len(keys) - 1)
            kx = cx - total // 2
            for label, width in zip(keys, widths):
                accent_key = PUCK_YELLOW if label == "SPACE" else None
                draw_keycap(surf, label, kx, 568, h=34, accent=accent_key, font_size=14, min_w=width)
                kx += width + 6
            draw_text(surf, caption, 11, FAINT, (cx, 624), anchor="center", mono=True)

        # Title block
        draw_glow_text(surf, "HOCKEY+", 106, INK, (WIDTH // 2, 104), glow_color=PUCK_YELLOW, radius=20,
                       spacing=5)
        draw_spaced(surf, "ORBITAL AIR HOCKEY", 17, PUCK_YELLOW, (WIDTH // 2, 174), anchor="center",
                    bold=True, spacing=7)
        draw_text(surf, "LAN + SOLO  //  UFO AIR HOCKEY  //  FIRST-TO/TIMED", 11, DIM,
                  (WIDTH // 2, 202), anchor="center", mono=True)

        entries = (
            ("host", "HOST LAN GAME", "Create a rink and play as RED", RED),
            ("join", "JOIN LAN GAME", "Connect to a host and play as BLUE", BLUE),
            ("cpu", "PLAY VS CPU", "Solo match · Easy, Normal or Hard", GREEN),
            ("local", "LOCAL 2 PLAYERS", "Link keyboards / controllers to Blue and Red", PUCK_YELLOW),
            ("howto", "HOW TO PLAY", "Controls, pulses, buffs and rules", (150, 176, 222)),
            ("quit", "QUIT", "Close HOCKEY+", (106, 120, 148)),
        )
        draw_panel(surf, (414, 218, 452, 426), fill=(4, 7, 16), alpha=126, border=(22, 34, 62), radius=24)
        x, w, h, gap, y = 430, 420, 58, 9, 230
        records = []
        for action, label, sub, accent in entries:
            rect = pygame.Rect(x, y, w, h)
            idx = self._add_button(rect, action, accent=accent)
            records.append((idx, rect, label, sub, accent))
            y += h + gap
        if not (0 <= self.selected < len(self.buttons)):
            self.selected = 0
        for idx, rect, label, sub, accent in records:
            draw_button(surf, rect, label, sub, accent=accent, selected=(self.selected == idx))

        # Small clickable 3D toggle at the top-right corner.
        chip = pygame.Rect(1106, 22, 146, 30)
        chip_idx = self._add_button(chip, "render_mode", accent=GREEN if self.render_mode == "3d" else (150, 176, 222))
        chip_on = self.render_mode == "3d"
        chip_col = GREEN if chip_on else (150, 176, 222)
        draw_panel(surf, chip, fill=(7, 12, 26), alpha=225, border=chip_col,
                   radius=12, width=2 if self.selected == chip_idx else 1)
        chip_label = "3D EXP · ON" if (chip_on and self.gl_active) else "3D EXP · OFF"
        if not self.gl_active:
            chip_label = "3D VIEW · N/A"
        draw_text(surf, chip_label, 10, chip_col, chip.center, anchor="center", bold=True, mono=True)

        draw_text(surf, "UP/DOWN SELECT  ·  ENTER CONFIRM  ·  V 2D/3D  ·  -/= VOLUME  ·  F11 FULLSCREEN", 10, FAINT,
                  (WIDTH // 2, 680), anchor="center", mono=True)

    def _render_cpu_select(self, now):
        self.buttons = []
        surf = self.display
        draw_space(surf, now, self.stars)
        draw_glow_text(surf, "SOLO VS CPU", 46, INK, (WIDTH // 2, 54), glow_color=GREEN, radius=14, spacing=3)
        draw_spaced(surf, "CHOOSE YOUR DIFFICULTY & MATCH RULES", 11, DIM, (WIDTH // 2, 92), anchor="center",
                    bold=True, mono=True, spacing=3)
        panel = pygame.Rect(330, 104, 620, 448)
        draw_panel(surf, panel, fill=(8, 13, 27), alpha=240, border=(38, 56, 96), radius=20)
        pygame.draw.rect(surf, GREEN, (panel.x + 32, panel.y + 12, 56, 4), border_radius=2)

        options = (
            ("easy", "EASY", "Relaxed rival. Slow reactions, wide misses and rare pulses.",
             "Great for learning the controls and buffs."),
            ("normal", "NORMAL", "Fair rival. Moderate reactions, charged pulse shots",
             "and the occasional trip to grab a buff."),
            ("hard", "HARD", "Serious rival. Quick reactions, strong charged pulses",
             "and it actively collects its own buffs."),
        )
        card_x, card_w, card_h, card_gap, y = 354, 572, 76, 7, 128
        records = []
        for level, name, line1, line2 in options:
            rect = pygame.Rect(card_x, y, card_w, card_h)
            main, bright = CPU_DIFFICULTY_COLORS[level]
            idx = self._add_button(rect, "cpu_start", value=level, accent=main)
            records.append((idx, rect, level, name, line1, line2))
            y += card_h + card_gap

        def draw_toggle(rect, label, active, accent):
            if active:
                fill = lerp_color((16, 24, 46), accent, 0.22)
                border = accent
                text_col = INK
            else:
                fill = (10, 16, 31)
                border = (42, 58, 92)
                text_col = DIM
            draw_panel(surf, rect, fill=fill, alpha=246, border=border, radius=8, width=2 if active else 1)
            draw_text(surf, label, 11, text_col, rect.center, anchor="center", bold=True, mono=True)

        fmt_y = 384
        draw_text(surf, "MATCH RULES", 10, FAINT, (panel.x + 44, fmt_y + 14), anchor="midleft", mono=True)
        fx = panel.centerx - 118
        for value, label in (("first", "FIRST TO"), ("timed", "TIMED")):
            rect = pygame.Rect(fx, fmt_y, 112, 28)
            idx = self._add_button(rect, "cpu_format", value=value, accent=PUCK_YELLOW)
            draw_toggle(rect, label, self.cpu_format == value, PUCK_YELLOW)
            if self.selected == idx:
                pygame.draw.rect(surf, PUCK_BRIGHT, rect.inflate(4, 4), 1, border_radius=9)
            fx += 124

        opt_y = 414
        if self.cpu_format == "timed":
            draw_text(surf, "TIME LIMIT", 10, FAINT, (panel.x + 44, opt_y + 13), anchor="midleft", mono=True)
            opts = ((60, "1:00"), (120, "2:00"), (180, "3:00"), (300, "5:00"))
            current = self.cpu_time
            action = "cpu_time"
        else:
            draw_text(surf, "POINTS TO WIN", 10, FAINT, (panel.x + 44, opt_y + 13), anchor="midleft", mono=True)
            opts = ((3, "3"), (5, "5"), (7, "7"), (10, "10"))
            current = self.cpu_points
            action = "cpu_points"
        ox = panel.centerx - 137
        for value, label in opts:
            rect = pygame.Rect(ox, opt_y, 64, 26)
            idx = self._add_button(rect, action, value=value, accent=BLUE)
            draw_toggle(rect, label, current == value, BLUE)
            if self.selected == idx:
                pygame.draw.rect(surf, PUCK_BRIGHT, rect.inflate(4, 4), 1, border_radius=8)
            ox += 70

        back_rect = pygame.Rect(540, 566, 200, 42)
        back_idx = self._add_button(back_rect, "back", accent=PUCK_YELLOW)
        if not (0 <= self.selected < len(self.buttons)):
            self.selected = 0

        for idx, rect, level, name, line1, line2 in records:
            main, bright = CPU_DIFFICULTY_COLORS[level]
            selected = self.selected == idx
            if selected:
                blit_glow(surf, main, rect.x + 12, rect.centery, 84, alpha=38)
            draw_panel(surf, rect, fill=lerp_color(PANEL, main, 0.055), alpha=240,
                       border=main if selected else lerp_color(BORDER, main, 0.42), radius=14,
                       width=2 if selected else 1)
            pygame.draw.rect(surf, main, (rect.x, rect.y + 10, 4, rect.h - 20), border_radius=2)
            draw_spaced(surf, name, 20, bright, (rect.x + 22, rect.y + 8), anchor="topleft",
                        bold=True, spacing=2)
            on_count = {"easy": 1, "normal": 2, "hard": 3}[level]
            pip_x, pip_y = rect.x + 148, rect.y + 21
            for i in range(3):
                pip = pygame.Rect(pip_x + i * 21, pip_y, 17, 6)
                if i < on_count:
                    blit_glow(surf, main, pip.centerx, pip.centery, 16, alpha=55)
                    pygame.draw.rect(surf, main, pip, border_radius=3)
                else:
                    pygame.draw.rect(surf, (38, 52, 80), pip, border_radius=3)
            draw_text(surf, line1, 11, (176, 192, 220), (rect.x + 23, rect.y + 38))
            draw_text(surf, line2, 11, (176, 192, 220), (rect.x + 23, rect.y + 53))
            ax, cy = rect.right - 24, rect.centery
            pygame.draw.polygon(surf, main if selected else lerp_color(main, FAINT, 0.35),
                                [(ax - 5, cy - 7), (ax + 6, cy), (ax - 5, cy + 7)])

        tip_y = panel.bottom - 42
        pygame.draw.line(surf, (30, 44, 74), (panel.x + 26, tip_y), (panel.right - 26, tip_y), 1)
        draw_text(surf, "YOU PLAY BLUE AT THE BOTTOM  ·  DEFEND THE BOTTOM GOAL  ·  ATTACK THE TOP",
                  10, DIM, (panel.centerx, panel.bottom - 21), anchor="center", mono=True)
        draw_button(surf, back_rect, "BACK", accent=PUCK_YELLOW, selected=(self.selected == back_idx))
        draw_text(surf, "1 EASY  ·  2 NORMAL  ·  3 HARD  ·  ESC BACK", 10, FAINT,
                  (WIDTH // 2, 634), anchor="center", mono=True)

    def _render_local_setup(self, now):
        self.buttons = []
        surf = self.display
        draw_space(surf, now, self.stars)
        draw_glow_text(surf, "LOCAL 2 PLAYERS", 46, INK, (WIDTH // 2, 52), glow_color=PUCK_YELLOW, radius=14,
                       spacing=3)
        draw_spaced(surf, "LINK KEYBOARDS OR CONTROLLERS TO BLUE AND RED", 11, DIM, (WIDTH // 2, 89),
                    anchor="center", bold=True, mono=True, spacing=3)
        panel = pygame.Rect(140, 110, 1000, 548)
        draw_panel(surf, panel, fill=(8, 13, 27), alpha=240, border=(38, 56, 96), radius=20)
        pygame.draw.rect(surf, PUCK_YELLOW, (panel.x + 30, panel.y + 12, 56, 4), border_radius=2)

        devices = self.local_devices
        blue = self._local_device_by_id(self.local_blue_id)
        red = self._local_device_by_id(self.local_red_id)

        def draw_link_card(rect, team, device):
            accent = BLUE if team == 1 else RED
            bright = BLUE_BRIGHT if team == 1 else RED_BRIGHT
            draw_panel(surf, rect, fill=lerp_color(PANEL, accent, 0.06), alpha=246,
                       border=lerp_color(BORDER, accent, 0.55), radius=14)
            draw_text(surf, "BLUE DEVICE" if team == 1 else "RED DEVICE", 10, bright,
                      (rect.x + 16, rect.y + 12), bold=True, mono=True)
            if device is not None:
                is_ctrl = getattr(device, "category", "keyboard") == "controller"
                kind_col = (FIELD_BLUE_BRIGHT if device.is_bluetooth
                            else (PURPLE_BRIGHT if is_ctrl else GREEN_BRIGHT))
                badge = pygame.Rect(rect.right - 112, rect.y + 9, 96, 20)
                draw_panel(surf, badge, fill=lerp_color((10, 16, 31), kind_col, 0.12), alpha=246,
                           border=lerp_color((42, 58, 92), kind_col, 0.55), radius=6)
                draw_text(surf, device.badge, 9, kind_col, badge.center, anchor="center",
                          bold=True, mono=True)
                draw_text(surf, self._short_device_name(device, 34), 17, INK, (rect.x + 16, rect.y + 32),
                          bold=True)
                same = blue is not None and red is not None and blue.id == red.id
                other_dev = (red if team == 1 else blue)
                other_ctrl = (other_dev is not None
                              and getattr(other_dev, "category", "keyboard") == "controller")
                if is_ctrl:
                    if same:
                        status = "SHARED · SAME CONTROLLER"
                    else:
                        status = "LIVE · STICK/D-PAD · A/B/X/RT CHARGE · Y QUICK BUFF"
                    status_col = PURPLE_BRIGHT
                elif other_ctrl:
                    status = "REGULAR KEYBOARD · A/D OR ←/→ · SPACE · Q/E"
                    status_col = GREEN_BRIGHT if device.readable else PUCK_YELLOW
                elif same:
                    status = "SHARED · SAME KEYBOARD" + (" · LIVE" if device.readable else " · LAYOUT FALLBACK")
                    status_col = GREEN_BRIGHT if device.readable else PUCK_YELLOW
                elif device.readable:
                    status = "LIVE · PER-DEVICE INPUT"
                    status_col = GREEN_BRIGHT
                else:
                    status = "FALLBACK · SHARED KEY LAYOUTS (NO EVENT ACCESS)"
                    status_col = PUCK_YELLOW
                draw_text(surf, status, 10, status_col, (rect.x + 16, rect.y + 62), mono=True)
            else:
                draw_text(surf, "NO DEVICE DETECTED", 16, FAINT, (rect.x + 16, rect.y + 34), bold=True)
                draw_text(surf, "PRESS REFRESH OR USE THE SHARED KEYBOARD", 10, FAINT,
                          (rect.x + 16, rect.y + 62), mono=True)

        card_w = (panel.w - 52 - 16) // 2
        blue_card = pygame.Rect(panel.x + 26, panel.y + 22, card_w, 92)
        red_card = pygame.Rect(blue_card.right + 16, panel.y + 22, card_w, 92)
        draw_link_card(blue_card, 1, blue)
        draw_link_card(red_card, 0, red)

        sec_y = panel.y + 132
        draw_spaced(surf, "DETECTED KEYBOARDS & CONTROLLERS", 11, INK, (panel.x + 30, sec_y),
                    bold=True, mono=True, spacing=2)
        hint = ("SELECTING THE OTHER SIDE'S DEVICE SWAPS THEM"
                if len(devices) >= 2 else "ONE DEVICE AVAILABLE · BOTH SIDES SHARE IT")
        draw_text(surf, hint, 10, FAINT, (panel.right - 30, sec_y + 1), anchor="topright", mono=True)

        max_rows = 7
        row_y = panel.y + 160
        row_h = 43
        visible = devices[:max_rows]
        for dev in visible:
            row = pygame.Rect(panel.x + 26, row_y, panel.w - 52, row_h - 5)
            is_blue = blue is not None and dev.id == blue.id
            is_red = red is not None and dev.id == red.id
            border = lerp_color(BORDER, (88, 104, 142), 0.3)
            draw_panel(surf, row, fill=(9, 15, 29), alpha=242, border=border, radius=10)

            is_ctrl = getattr(dev, "category", "keyboard") == "controller"
            kind_col = (FIELD_BLUE_BRIGHT if dev.is_bluetooth
                        else (PURPLE_BRIGHT if is_ctrl else GREEN_BRIGHT))
            badge = pygame.Rect(row.x + 10, row.y + 7, 96, 20)
            draw_panel(surf, badge, fill=lerp_color((10, 16, 31), kind_col, 0.11), alpha=246,
                       border=lerp_color((42, 58, 92), kind_col, 0.5), radius=6)
            draw_text(surf, dev.badge, 9, kind_col, badge.center, anchor="center", bold=True, mono=True)

            nm = self._short_device_name(dev, 34)
            nx = row.x + 116
            draw_text(surf, nm, 13, INK, (nx, row.centery), anchor="midleft", bold=True)
            nm_w = get_font(13, bold=True).size(nm)[0]
            live_txt = "LIVE" if dev.readable else "SHARED"
            live_col = PURPLE_BRIGHT if is_ctrl else (GREEN_BRIGHT if dev.readable else FAINT)
            draw_text(surf, "· " + live_txt, 9, live_col,
                      (nx + nm_w + 10, row.centery + 1), anchor="midleft", mono=True)

            def draw_pick(rect, label, active, accent, selected):
                if active:
                    fill = lerp_color((16, 24, 46), accent, 0.27)
                    border = accent
                    text_col = INK
                else:
                    fill = (11, 18, 34)
                    border = (44, 60, 96)
                    text_col = DIM
                draw_panel(surf, rect, fill=fill, alpha=246, border=border, radius=7,
                           width=2 if active else 1)
                draw_text(surf, label, 10, text_col, rect.center, anchor="center", bold=True, mono=True)
                if selected:
                    pygame.draw.rect(surf, PUCK_BRIGHT, rect.inflate(4, 4), 1, border_radius=8)

            b_rect = pygame.Rect(row.right - 178, row.y + 4, 78, 25)
            r_rect = pygame.Rect(row.right - 92, row.y + 4, 78, 25)
            b_idx = self._add_button(b_rect, "local_pick", value=(0, dev.id), accent=BLUE)
            r_idx = self._add_button(r_rect, "local_pick", value=(1, dev.id), accent=RED)
            draw_pick(b_rect, "BLUE", is_blue, BLUE, self.selected == b_idx)
            draw_pick(r_rect, "RED", is_red, RED, self.selected == r_idx)
            row_y += row_h

        if not visible:
            draw_text(surf, "No keyboards or controllers discovered yet.", 13, FAINT, (panel.x + 34, row_y + 8))
        elif len(devices) > max_rows:
            draw_text(surf, "+%d more device(s) detected  ·  press REFRESH" % (len(devices) - max_rows),
                      10, FAINT, (panel.x + 34, row_y + 4), mono=True)

        btn_y = panel.bottom - 56
        back_rect = pygame.Rect(panel.x + 26, btn_y, 170, 42)
        refresh_rect = pygame.Rect(panel.x + 208, btn_y, 190, 42)
        start_rect = pygame.Rect(panel.right - 26 - 270, btn_y, 270, 46)
        back_idx = self._add_button(back_rect, "back", accent=(150, 176, 222))
        refresh_idx = self._add_button(refresh_rect, "local_refresh", accent=BLUE)
        start_idx = self._add_button(start_rect, "local_start", accent=PUCK_YELLOW)
        # Default keyboard focus to START MATCH on first open.
        if getattr(self, "_local_setup_first_frame", False) or not (0 <= self.selected < len(self.buttons)):
            self.selected = start_idx
            self._local_setup_first_frame = False
        draw_button(surf, back_rect, "BACK", accent=(150, 176, 222), selected=(self.selected == back_idx))
        draw_button(surf, refresh_rect, "REFRESH", accent=BLUE, selected=(self.selected == refresh_idx))
        draw_button(surf, start_rect, "START MATCH", accent=PUCK_YELLOW, selected=(self.selected == start_idx))
        fallback_play = any(
            d is not None and getattr(d, "category", "keyboard") == "keyboard" and not d.readable
            for d in (blue, red)
        )
        blue_ctrl = blue is not None and getattr(blue, "category", "") == "controller"
        red_ctrl = red is not None and getattr(red, "category", "") == "controller"
        has_ctrl = blue_ctrl or red_ctrl
        if blue_ctrl and red_ctrl:
            foot = ("CONTROLLER: LEFT STICK / D-PAD MOVE  ·  A / B / X / RT CHARGE  ·  "
                    "Y QUICK STORED BUFF  ·  SELECTING THE OTHER SIDE'S DEVICE SWAPS THEM")
        elif blue_ctrl or red_ctrl:
            foot = ("CONTROLLER: STICK/D-PAD · A/B/X/RT CHARGE · Y QUICK BUFF  ·  "
                    "KEYBOARD: A/D OR ←/→ MOVE · SPACE CHARGE · Q/E BUFF")
        elif fallback_play:
            foot = ("KEYBOARD FALLBACK: RED KEYS (A/D + SPACE + Q) = RED  ·  BLUE KEYS "
                    "(ARROWS + R-SHIFT/ENTER + E) = BLUE  ·  CONTROLLERS WORK TOO")
        else:
            foot = "BLUETOOTH AND KEYBOARD DEVICES CAN BE MIXED FOR BLUE AND RED  ·  LOCAL 2P ONLY"
        draw_text(surf, foot, 10, PUCK_YELLOW if fallback_play else FAINT,
                  (panel.centerx, panel.bottom + 22), anchor="center", mono=True)

    def _render_howto(self, now):
        self.buttons = []
        surf = self.display
        draw_space(surf, now, self.stars)
        draw_glow_text(surf, "HOW TO PLAY", 46, INK, (WIDTH // 2, 54), glow_color=PUCK_YELLOW, radius=14,
                       spacing=3)
        draw_spaced(surf, "ORBITAL AIR HOCKEY  //  FIELD MANUAL", 11, DIM, (WIDTH // 2, 92), anchor="center",
                    bold=True, mono=True, spacing=3)
        panel = pygame.Rect(248, 112, 784, 534)
        draw_panel(surf, panel, fill=(8, 13, 27), alpha=240, border=(38, 56, 96), radius=20)
        pygame.draw.rect(surf, PUCK_YELLOW, (panel.x + 32, panel.y + 12, 56, 4), border_radius=2)

        xl, xt = 280, 470
        body = (176, 192, 220)
        row_gap = 19

        def label(y, text, color):
            draw_spaced(surf, text, 12, color, (xl, y), anchor="topleft", bold=True, mono=True, spacing=2)

        def paragraph(y, lines, size=12, color=body, step=row_gap):
            for i, line in enumerate(lines):
                draw_text(surf, line, size, color, (xt, y + i * step))

        label(146, "OBJECTIVE", PUCK_YELLOW)
        paragraph(146, [
            "First to 7 goals (or a picked timed match). Defend your own",
            "goal and shoot the yellow puck into your opponent's.",
        ])

        label(197, "MOVE", BLUE_BRIGHT)
        kx = xl
        for key in ("A", "D", "←", "→"):
            kr = draw_keycap(surf, key, kx, 211, h=26, font_size=13, min_w=28)
            kx = kr.right + 5
        paragraph(197, [
            "Slide your deflector along its lane. In LAN use A/D or the",
            "arrow keys on your own keyboard.",
        ])

        label(246, "CHARGE & BLAST", PUCK_YELLOW)
        draw_keycap(surf, "SPACE", xl, 259, h=28, accent=PUCK_YELLOW, font_size=13, min_w=30)
        paragraph(246, [
            "Hold SPACE to store energy — you move slower while",
            "charging. Release to fire a gravity pulse at a nearby",
            "puck. Longer charge = harder shot and longer reach.",
        ])

        label(314, "BUFFS", GREEN_BRIGHT)
        for i, name in enumerate(BUFF_NAMES):
            bx = xl + (i // 5) * 88
            by = 330 + (i % 5) * 17
            draw_buff_badge(surf, i, bx, by, size=14)
            draw_text(surf, name, 10, BUFF_COLORS[i], (bx + 21, by + 1), bold=True, mono=True)
        paragraph(314, [
            "Use your UFO or the puck — the last toucher gets it. Two slots: STORED + USING.",
            "Click STORED (or press Q) to activate; Local 2P: Q = RED, E = BLUE.",
            "FAST faster · TINI rival smaller · BIG bigger · FIELD shield · SLOW slower.",
            "DISARM no rival buffs · LONG wider goal · STICK sticky puck (launch SPACE)!",
            "ANTIDOTE blocks rival debuffs + Fog for 15s (30s spawn gap) — not the bomb.",
        ])

        label(424, "DEFEND", RED_BRIGHT)
        paragraph(424, [
            "Your UFO returns the puck; use pulses early. Black skulls every 40s = BOMB!",
            "Fog rolls in every 50s for 5s; your UFO blinks in a buff's last 3s.",
        ])

        label(472, "LAN PLAY", BLUE_BRIGHT)
        paragraph(472, [
            "One player hosts, the other joins with the shown address.",
            "Each LAN player sees their own deflector at the bottom.",
            "Host is RED, joiner is BLUE. Both use A/D or arrows + SPACE.",
        ])

        label(532, "CPU / LOCAL", RED_BRIGHT)
        paragraph(532, [
            "VS CPU: pick Easy, Normal or Hard; you are BLUE at the bottom.",
            "Local 2P: RED (top) A/D + SPACE; BLUE (bottom) ←/→ + R-SHIFT/ENTER.",
        ])

        pygame.draw.line(surf, (30, 44, 74), (xl, 578), (panel.right - 32, 578), 1)
        draw_text(surf, "ESC / P  PAUSE   ·   M  MUTE   ·   F11  FULLSCREEN", 11, FAINT,
                  (panel.centerx, 598), anchor="center", mono=True)

        rect = pygame.Rect(540, 660, 200, 42)
        idx = self._add_button(rect, "back", accent=PUCK_YELLOW)
        self.selected = idx
        draw_button(surf, rect, "BACK", accent=PUCK_YELLOW, selected=True)

    def _render_join(self, now):
        self.buttons = []
        surf = self.display
        draw_space(surf, now, self.stars)
        draw_glow_text(surf, "JOIN LAN GAME", 50, INK, (WIDTH // 2, 76), glow_color=BLUE, radius=16,
                       spacing=3)
        draw_spaced(surf, "CONNECT TO A HOST ON YOUR LOCAL NETWORK", 11, DIM, (WIDTH // 2, 118),
                    anchor="center", bold=True, mono=True, spacing=3)
        panel = pygame.Rect(344, 148, 592, 518)
        draw_panel(surf, panel, fill=(8, 13, 27), alpha=242, border=(38, 56, 96), radius=20)
        pygame.draw.rect(surf, BLUE, (panel.x + 34, panel.y + 13, 56, 4), border_radius=2)

        draw_text(surf, "HOST ADDRESS", 11, DIM, (384, 172), mono=True)
        draw_text(surf, "IP OR IP:PORT", 10, FAINT, (896, 173), anchor="topright", mono=True)
        field = pygame.Rect(384, 192, 512, 54)
        draw_panel(surf, field, fill=(4, 8, 18), alpha=252, border=BLUE, radius=12, width=2)
        text = self.join_text
        avail = field.w - 36
        shown = text
        font = get_font(22, bold=True, mono=True)
        while shown and font.size(shown)[0] > avail:
            shown = shown[1:]
        if shown:
            draw_text(surf, shown, 22, INK, (field.x + 18, field.centery - 1), anchor="midleft",
                      bold=True, mono=True)
            cursor_x = field.x + 18 + font.size(shown)[0] + 2
        else:
            draw_text(surf, "192.168.1.42", 22, (72, 86, 116), (field.x + 18, field.centery - 1),
                      anchor="midleft", bold=True, mono=True)
            cursor_x = field.x + 20
        if int(now * 2.0) % 2 == 0:
            pygame.draw.rect(surf, BLUE_BRIGHT, (cursor_x, field.y + 15, 2, 24))

        if self.join_error:
            lines = wrap_lines(self.join_error, 11, 512, mono=True)[:2]
            for i, line in enumerate(lines):
                draw_text(surf, line, 11, (255, 148, 124), (384, 254 + i * 15), mono=True)
        else:
            draw_text(surf, "Ask the host for the address shown in their hosting lobby.", 11, DIM,
                      (384, 258), mono=True)

        connect_rect = pygame.Rect(384, 292, 246, 52)
        back_rect = pygame.Rect(650, 292, 246, 52)
        records = [
            (self._add_button(connect_rect, "connect", accent=BLUE), connect_rect, "CONNECT", BLUE),
            (self._add_button(back_rect, "back", accent=(116, 136, 176)), back_rect, "BACK", (116, 136, 176)),
        ]
        host_records = []
        y = 398
        for info in self.discovered[:3]:
            rect = pygame.Rect(384, y, 512, 62)
            idx = self._add_button(rect, "join_host", value={"ip": info["ip"], "port": info["port"]}, accent=BLUE)
            host_records.append((idx, rect, info))
            y += 70
        if not (0 <= self.selected < len(self.buttons)):
            self.selected = 0

        for idx, rect, label, accent in records:
            draw_button(surf, rect, label, accent=accent, selected=(self.selected == idx))

        pygame.draw.line(surf, (30, 44, 74), (384, 362), (896, 362), 1)
        draw_text(surf, "LAN GAMES ON THIS NETWORK", 11, DIM, (384, 374), mono=True)
        draw_text(surf, "CLICK TO JOIN", 10, FAINT, (896, 375), anchor="topright", mono=True)

        if host_records:
            for idx, rect, info in host_records:
                name = str(info["name"])[:20]
                sub = "%s:%d  ·  CLICK TO JOIN" % (info["ip"], info["port"])
                draw_button(surf, rect, name, sub, accent=BLUE, selected=(self.selected == idx))
        else:
            draw_panel(surf, (384, 404, 512, 58), fill=(6, 10, 21), alpha=226, border=(30, 44, 74), radius=12)
            if self.discovery is not None and not self.discovery.enabled:
                message = "AUTO-DISCOVERY UNAVAILABLE — TYPE THE ADDRESS ABOVE"
            else:
                message = "SCANNING YOUR LOCAL NETWORK" + "." * (1 + int(now * 2.0) % 3)
            draw_text(surf, message, 11, DIM, (640, 433), anchor="center", mono=True)

        draw_text(surf, "HOST IS RED  ·  YOU ARE BLUE  ·  A/D OR ARROWS + SPACE", 10, FAINT,
                  (640, 630), anchor="center", mono=True)

    def _render_connecting(self, now):
        self.buttons = []
        surf = self.display
        draw_space(surf, now, self.stars)
        draw_dim(surf, 108)
        panel = pygame.Rect(400, 200, 480, 320)
        blit_glow(surf, BLUE, panel.centerx, panel.top, 160, alpha=44)
        draw_panel(surf, panel, fill=(8, 13, 27), alpha=250, border=BLUE, radius=22, width=2)
        pygame.draw.rect(surf, BLUE, (panel.centerx - 30, panel.y + 13, 60, 4), border_radius=2)
        draw_glow_text(surf, "CONNECTING", 38, INK, (panel.centerx, panel.y + 54), glow_color=BLUE, radius=13,
                       spacing=2)
        draw_text(surf, self.connect_target, 18, PUCK_YELLOW, (panel.centerx, panel.y + 104), anchor="center",
                  bold=True, mono=True)
        # spinner
        cx, cy, ring_r = panel.centerx, panel.y + 156, 22
        pygame.draw.circle(surf, (30, 44, 76), (cx, cy), ring_r, 2)
        for i in range(10):
            ang = now * 2.4 + i * 0.55
            px = int(cx + math.cos(ang) * ring_r)
            py = int(cy + math.sin(ang) * ring_r)
            frac = 1.0 - i / 10.0
            col = lerp_color((30, 48, 86), BLUE_BRIGHT, frac)
            pygame.draw.circle(surf, col, (px, py), 2 if frac < 0.55 else 3)
        draw_text(surf, "WAITING FOR THE HOST TO ANSWER...", 11, DIM, (panel.centerx, panel.y + 198),
                  anchor="center", mono=True)
        rect = pygame.Rect(540, 428, 200, 52)
        idx = self._add_button(rect, "cancel_connect", accent=BLUE)
        self.selected = idx
        draw_button(surf, rect, "CANCEL", accent=BLUE, selected=True)

    def _draw_radar(self, surf, cx, cy, radius, color, now):
        self.fx.fill((0, 0, 0, 0))
        blit_glow(surf, color, cx, cy, radius * 1.9, alpha=36)
        for rr, alpha in ((radius, 84), (radius * 0.66, 48), (radius * 0.33, 36)):
            pygame.draw.circle(self.fx, (*color, alpha), (cx, cy), int(rr), 1)
        pygame.draw.line(self.fx, (*color, 46), (cx - radius, cy), (cx + radius, cy), 1)
        pygame.draw.line(self.fx, (*color, 46), (cx, cy - radius), (cx, cy + radius), 1)
        ang = now * 2.1
        for i in range(16):
            a1 = ang - i * 0.06
            a2 = ang - (i + 1) * 0.06
            alpha = int(82 * ((1.0 - i / 16.0) ** 1.6))
            pts = [(cx, cy),
                   (cx + math.cos(a1) * radius, cy + math.sin(a1) * radius),
                   (cx + math.cos(a2) * radius, cy + math.sin(a2) * radius)]
            pygame.draw.polygon(self.fx, (*PUCK_YELLOW, alpha), pts)
        pygame.draw.line(self.fx, (*PUCK_BRIGHT, 190), (cx, cy),
                         (int(cx + math.cos(ang) * radius), int(cy + math.sin(ang) * radius)), 2)
        for i, rr in enumerate((0.55, 0.78, 0.4)):
            ba = ang * 0.35 + i * 2.3
            bx = int(cx + math.cos(ba) * radius * rr)
            by = int(cy + math.sin(ba) * radius * rr)
            blink = 130 + int(90 * abs(math.sin(now * 1.7 + i)))
            pygame.draw.circle(self.fx, (*PUCK_YELLOW, blink), (bx, by), 3)
        surf.blit(self.fx, (0, 0))
        pygame.draw.circle(surf, (156, 180, 216), (cx, cy), 3)

    def _render_host_lobby(self, now):
        self.buttons = []
        surf = self.display
        draw_space(surf, now, self.stars)

        if self.host_net is None:
            draw_glow_text(surf, "HOSTING LAN RINK", 50, INK, (WIDTH // 2, 82), glow_color=RED, radius=16,
                           spacing=3)
            panel = pygame.Rect(372, 196, 536, 340)
            blit_glow(surf, RED, panel.centerx, panel.top, 150, alpha=36)
            draw_panel(surf, panel, fill=(8, 13, 27), alpha=248, border=RED, radius=22, width=2)
            pygame.draw.rect(surf, RED, (panel.centerx - 30, panel.y + 13, 60, 4), border_radius=2)
            draw_spaced(surf, "COULD NOT START HOSTING", 22, RED_BRIGHT, (panel.centerx, panel.y + 54),
                        anchor="center", bold=True, spacing=2)
            error = self.host_error or "The hosting socket could not be opened."
            lines = wrap_lines(error, 13, 440)[:4]
            for i, line in enumerate(lines):
                draw_text(surf, line, 13, INK, (panel.centerx, panel.y + 94 + i * 21), anchor="center")
            next_port = self.port + 1 if self.port < 65535 else 50007
            draw_text(surf, "Try another port:  python lan_host.py --port %d" % next_port, 11, DIM,
                      (panel.centerx, panel.y + 190), anchor="center", mono=True)
            rect = pygame.Rect(540, panel.y + 236, 200, 52)
            idx = self._add_button(rect, "back", accent=PUCK_YELLOW)
            self.selected = idx
            draw_button(surf, rect, "BACK", accent=PUCK_YELLOW, selected=True)
            return

        port = self.host_net.port
        ips = self.host_ips or ["127.0.0.1"]
        primary = "%s:%d" % (ips[0], port)
        dots = "." * (1 + int(now * 2.0) % 3)
        draw_glow_text(surf, "HOSTING LAN RINK", 50, INK, (WIDTH // 2, 78), glow_color=RED, radius=16,
                       spacing=3)
        draw_spaced(surf, "WAITING FOR A CHALLENGER" + dots, 12, PUCK_YELLOW, (WIDTH // 2, 121),
                    anchor="center", bold=True, mono=True, spacing=3)

        panel = pygame.Rect(322, 136, 636, 524)
        blit_glow(surf, RED, panel.centerx, panel.top, 170, alpha=30)
        draw_panel(surf, panel, fill=(8, 13, 27), alpha=242, border=(38, 56, 96), radius=20)
        pygame.draw.rect(surf, RED, (panel.x + 32, panel.y + 13, 56, 4), border_radius=2)

        draw_text(surf, "SHARE THIS ADDRESS WITH YOUR CHALLENGER", 11, DIM, (panel.centerx, panel.y + 20),
                  anchor="center", mono=True)
        draw_glow_text(surf, primary, 32, INK, (panel.centerx, panel.y + 52), glow_color=BOLT_BLUE, radius=10,
                       mono=True, spacing=1)
        if len(ips) > 1:
            alt = "ALSO  " + "  ·  ".join("%s:%d" % (ip, port) for ip in ips[1:3])
            draw_text(surf, alt, 11, DIM, (panel.centerx, panel.y + 76), anchor="center", mono=True)
        else:
            draw_text(surf, "SAME WI-FI / LAN REQUIRED", 10, FAINT, (panel.centerx, panel.y + 77),
                      anchor="center", mono=True)

        copy_rect = pygame.Rect(395, panel.y + 92, 238, 40)
        cancel_rect = pygame.Rect(647, panel.y + 92, 238, 40)
        idx_copy = self._add_button(copy_rect, "copy_addr", accent=PUCK_YELLOW)
        idx_cancel = self._add_button(cancel_rect, "cancel_host", accent=(116, 136, 176))
        if not (0 <= self.selected < len(self.buttons)):
            self.selected = 0
        draw_button(surf, copy_rect, "COPY ADDRESS", accent=PUCK_YELLOW, selected=(self.selected == idx_copy))
        draw_button(surf, cancel_rect, "CANCEL", accent=(116, 136, 176), selected=(self.selected == idx_cancel))

        # Host picks the match rules: first to N points or timed (default 5:00).
        def draw_toggle(rect, label, active, accent):
            if active:
                fill = lerp_color((16, 24, 46), accent, 0.22)
                border = accent
                text_col = INK
            else:
                fill = (10, 16, 31)
                border = (42, 58, 92)
                text_col = DIM
            draw_panel(surf, rect, fill=fill, alpha=246, border=border, radius=8, width=2 if active else 1)
            draw_text(surf, label, 11, text_col, rect.center, anchor="center", bold=True, mono=True)

        fmt_y = panel.y + 145
        draw_text(surf, "HOST PICKS", 10, FAINT, (panel.x + 44, fmt_y + 15), anchor="midleft", mono=True)
        fx = panel.centerx - 118
        for value, label in (("first", "FIRST TO"), ("timed", "TIMED")):
            rect = pygame.Rect(fx, fmt_y, 112, 30)
            idx = self._add_button(rect, "host_format", value=value, accent=PUCK_YELLOW)
            draw_toggle(rect, label, self.host_format == value, PUCK_YELLOW)
            if self.selected == idx:
                pygame.draw.rect(surf, PUCK_BRIGHT, rect.inflate(4, 4), 1, border_radius=9)
            fx += 124

        opt_y = panel.y + 181
        if self.host_format == "timed":
            draw_text(surf, "TIME LIMIT", 10, FAINT, (panel.x + 44, opt_y + 13), anchor="midleft", mono=True)
            options = ((60, "1:00"), (120, "2:00"), (180, "3:00"), (300, "5:00"))
            current = self.host_time
            action = "host_time"
        else:
            draw_text(surf, "POINTS TO WIN", 10, FAINT, (panel.x + 44, opt_y + 13), anchor="midleft", mono=True)
            options = ((3, "3"), (5, "5"), (7, "7"), (10, "10"))
            current = self.host_points
            action = "host_points"
        ox = panel.centerx - 137
        for value, label in options:
            rect = pygame.Rect(ox, opt_y, 64, 26)
            idx = self._add_button(rect, action, value=value, accent=BLUE)
            draw_toggle(rect, label, current == value, BLUE)
            if self.selected == idx:
                pygame.draw.rect(surf, PUCK_BRIGHT, rect.inflate(4, 4), 1, border_radius=8)
            ox += 70

        pygame.draw.line(surf, (30, 44, 74), (panel.x + 36, panel.y + 220), (panel.right - 36, panel.y + 220), 1)
        self._draw_radar(surf, panel.centerx, panel.y + 258, 32, BLUE, now)
        draw_spaced(surf, "WAITING FOR A CHALLENGER" + dots, 13, INK, (panel.centerx, panel.y + 310),
                    anchor="center", bold=True, mono=True, spacing=2)
        lines = (
            "1 · Both devices join the same Wi-Fi / LAN.",
            "2 · Your challenger picks JOIN LAN GAME and enters the address.",
            "3 · You are RED, they are BLUE. Each player sees their own deflector at the bottom.",
        )
        for i, line in enumerate(lines):
            draw_text(surf, line, 12, DIM, (panel.centerx, panel.y + 336 + i * 19), anchor="center")
        if now < self.host_copied_until:
            draw_text(surf, "ADDRESS COPIED TO CLIPBOARD", 11, PUCK_YELLOW, (panel.centerx, panel.y + 458),
                      anchor="center", mono=True)
        else:
            draw_text(surf, "PRESS C TO COPY ADDRESS  ·  ESC TO CANCEL", 11, FAINT,
                      (panel.centerx, panel.y + 458), anchor="center", mono=True)


    def _render_notice_modal(self):
        surf = self.display
        panel = draw_modal_shell(surf, RED, "CONNECTION LOST", "THE MATCH HAS ENDED", height=296,
                                 title_size=42, glow_color=RED)
        lines = wrap_lines(self.match_notice or "The connection was interrupted.", 14, 440)[:2]
        for i, line in enumerate(lines):
            draw_text(surf, line, 14, INK, (panel.centerx, panel.y + 158 + i * 21), anchor="center")
        rect = pygame.Rect(panel.centerx - 130, panel.y + 206, 260, 56)
        self._add_button(rect, "leave", accent=PUCK_YELLOW)
        self.selected = 0
        draw_button(surf, rect, "MAIN MENU", "PRESS ENTER", accent=PUCK_YELLOW, selected=True)

    def _render_paused_modal(self, state):
        surf = self.display
        panel = draw_modal_shell(surf, PUCK_YELLOW, "PAUSED", "MATCH FROZEN  ·  BOTH PLAYERS SEE THIS",
                                 height=272, title_size=44, glow_color=PUCK_YELLOW)
        can_restart = self.mode in ("local", "cpu") and self.engine is not None
        y, h, gap = panel.y + 150, 64, 12
        if can_restart:
            w = 150
            x0 = panel.centerx - (3 * w + 2 * gap) // 2
            resume_rect = pygame.Rect(x0, y, w, h)
            restart_rect = pygame.Rect(x0 + w + gap, y, w, h)
            leave_rect = pygame.Rect(x0 + 2 * (w + gap), y, w, h)
            idx_resume = self._add_button(resume_rect, "resume", accent=PUCK_YELLOW)
            idx_restart = self._add_button(restart_rect, "restart", accent=GREEN)
            idx_leave = self._add_button(leave_rect, "leave", accent=(150, 176, 222))
            if not (0 <= self.selected < len(self.buttons)):
                self.selected = 0
            draw_button(surf, resume_rect, "RESUME", "ESC / ENTER", accent=PUCK_YELLOW,
                        selected=(self.selected == idx_resume))
            draw_button(surf, restart_rect, "RESTART", "RESET SCORE", accent=GREEN,
                        selected=(self.selected == idx_restart))
            draw_button(surf, leave_rect, "LEAVE MATCH", "MAIN MENU", accent=(150, 176, 222),
                        selected=(self.selected == idx_leave))
            return
        w = 214
        x0 = panel.centerx - (2 * w + 16) // 2
        resume_rect = pygame.Rect(x0, y, w, h)
        leave_rect = pygame.Rect(x0 + w + 16, y, w, h)
        idx_resume = self._add_button(resume_rect, "resume", accent=PUCK_YELLOW)
        idx_leave = self._add_button(leave_rect, "leave", accent=(150, 176, 222))
        if not (0 <= self.selected < len(self.buttons)):
            self.selected = 0
        draw_button(surf, resume_rect, "RESUME", "ESC / ENTER", accent=PUCK_YELLOW,
                    selected=(self.selected == idx_resume))
        draw_button(surf, leave_rect, "LEAVE MATCH", "END SESSION", accent=(150, 176, 222),
                    selected=(self.selected == idx_leave))

    def _render_over_modal(self, state):
        surf = self.display
        winner = state.get("winner", -1)
        draw = (winner not in (0, 1)) and state["score"][0] == state["score"][1]
        if draw:
            accent = PUCK_YELLOW
            title = "DRAW"
        else:
            if winner not in (0, 1):
                winner = 0 if state["score"][0] >= state["score"][1] else 1
            accent = team_rgb(winner)
            title = "RED WINS" if winner == 0 else "BLUE WINS"
        subtitle = match_format_text(state) + "  ·  MATCH COMPLETE"
        panel = draw_modal_shell(surf, accent, title, subtitle, height=384,
                                 title_size=50, glow_color=accent)
        draw_text(surf, "FINAL SCORE", 10, FAINT, (panel.centerx, panel.y + 146), anchor="center", mono=True)
        draw_glow_text(surf, "%d  –  %d" % (state["score"][0], state["score"][1]), 62, INK,
                       (panel.centerx, panel.y + 194), glow_color=PUCK_YELLOW, radius=10)

        own_ready = False
        if self.mode == "host":
            own_ready = bool(state["rematch"][0])
        elif self.mode == "client":
            own_ready = bool(state["rematch"][1])
        y, w, h, gap = panel.y + 288, 214, 64, 16
        x0 = panel.centerx - (2 * w + gap) // 2
        rematch_rect = pygame.Rect(x0, y, w, h)
        leave_rect = pygame.Rect(x0 + w + gap, y, w, h)
        idx_rematch = self._add_button(rematch_rect, "rematch", disabled=own_ready, accent=accent)
        idx_leave = self._add_button(leave_rect, "leave", accent=(150, 176, 222))
        if not (0 <= self.selected < len(self.buttons)):
            self.selected = 0
        sub = "WAITING FOR RIVAL…" if own_ready else "PRESS ENTER"
        draw_button(surf, rematch_rect, "REMATCH", sub, accent=accent,
                    selected=(self.selected == idx_rematch), disabled=own_ready)
        draw_button(surf, leave_rect, "MAIN MENU", "PRESS ESC", accent=(150, 176, 222),
                    selected=(self.selected == idx_leave))

    def _render_match(self, now, hud_only=False):
        surf = self.display
        state = self._current_state()
        if hud_only:
            # 3D mode: transparent surface used only for the 2D HUD/overlays.
            surf.fill((0, 0, 0, 0))
        if state is None:
            if not hud_only:
                draw_space(surf, now, self.stars)
            draw_text(surf, "SYNCING RINK...", 18, INK, (WIDTH // 2, HEIGHT // 2), anchor="center", mono=True)
            return
        if not hud_only:
            draw_rink(surf, now, self.stars,
                      goal_top_half=state_goal_half(state, 0), goal_bottom_half=state_goal_half(state, 1))
            active_buffs = state.get("buffs_active") or []
            fog_block = [False, False]
            if self.mode == "local" or self.mode is None:
                fog_block = [has_antidote(active_buffs, 0), has_antidote(active_buffs, 1)]
            else:
                human = 1 if self.mode in ("cpu", "client") else 0
                blocked = has_antidote(active_buffs, human)
                fog_block = [blocked, blocked]
            if self.view is not None:
                draw_world(surf, self.fx, state, self.view, fog_block=fog_block)
            if self.flip_view:
                # LAN host POV: RED's goal, buffs and deflector all appear at the bottom.
                region = surf.subsurface(FLIP_RECT).copy()
                surf.blit(pygame.transform.flip(region, False, True), FLIP_RECT.topleft)
        mode = self.mode or "local"
        cpu_level = self.cpu_difficulty if mode == "cpu" else None
        mode_label = ("SOLO · " + CPU_DIFFICULTY_LABELS.get(cpu_level, "NORMAL")) if cpu_level else None
        team_devices = ["keyboard", "keyboard"]
        if mode == "local" and self.local_input is not None:
            for team in (0, 1):
                if self.local_input.team_controller_active(team):
                    team_devices[team] = "controller"
                elif self.local_input.keyboard_regular(team):
                    team_devices[team] = "keyboard-full"
        draw_hud(surf, state, mode, self.match_status, self.audio, self.flip_view,
                 cpu_difficulty=cpu_level, mode_label=mode_label, team_devices=team_devices)

        phase = state["phase"]
        if phase == "countdown":
            draw_countdown_overlay(surf, state, self.mode or "host", team_devices=team_devices)
        elif phase == "play":
            draw_go_overlay(surf, self.view)
        elif phase == "goal":
            draw_goal_overlay(surf, state)

        modal = None
        if self.match_notice is not None:
            modal = "notice"
        elif phase == "over":
            modal = "over"
        elif state.get("paused"):
            modal = "paused"
        if modal != self.modal_kind:
            self.modal_kind = modal
            self.selected = 0
        self.buttons = []
        if modal == "notice":
            self._render_notice_modal()
        elif modal == "over":
            self._render_over_modal(state)
        elif modal == "paused":
            self._render_paused_modal(state)

    def _draw_toast(self, surf, now):
        if not self.toast_text or now >= self.toast_until:
            return
        text = self.toast_text
        font = get_font(11, bold=True, mono=True)
        tw = font.size(text)[0]
        rect = pygame.Rect(0, 0, min(WIDTH - 40, tw + 36), 32)
        rect.midbottom = (WIDTH // 2, HEIGHT - 14)
        draw_panel(surf, rect, fill=(4, 8, 20), alpha=238, border=PUCK_YELLOW, radius=12, width=1)
        draw_text(surf, text, 11, PUCK_YELLOW, rect.center, anchor="center", bold=True, mono=True)

    def _apply_fade(self, surf, now):
        if not self.fade_started:
            return
        elapsed = max(0.0, now - self.fade_started)
        duration = 0.20
        if elapsed >= duration:
            return
        alpha = int(round(210 * (1.0 - elapsed / duration) ** 2))
        if alpha <= 0:
            return
        layer = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        layer.fill((2, 3, 8, alpha))
        surf.blit(layer, (0, 0))

    def render(self, now):
        if self.screen == "match" and self.gl_active and self.render_mode == "3d":
            try:
                self._render_match(now, hud_only=True)
                self._apply_fade(self.display, now)
                self._draw_toast(self.display, now)
                self._render_3d(now)
                return
            except Exception:
                # Experimental desktop GL path: never let it block play.
                self.render_mode = "2d"
                self._save_settings()
                self._show_toast("3D VIEW FAILED · SWITCHED TO 2D")
        if self.screen == "menu":
            self._render_menu(now)
        elif self.screen == "cpu_select":
            self._render_cpu_select(now)
        elif self.screen == "local_setup":
            self._render_local_setup(now)
        elif self.screen == "howto":
            self._render_howto(now)
        elif self.screen == "join":
            self._render_join(now)
        elif self.screen == "connecting":
            self._render_connecting(now)
        elif self.screen == "host_lobby":
            self._render_host_lobby(now)
        elif self.screen == "match":
            self._render_match(now)
        self._apply_fade(self.display, now)
        self._draw_toast(self.display, now)
        if self.gl_active:
            self._present_2d_gl()

    # -- main loop ---------------------------------------------------------
    def run(self):
        clock = pygame.time.Clock()
        try:
            while self.running:
                dt = min(clock.tick(FPS) / 1000.0, 0.05)
                now = time.monotonic()
                events = pygame.event.get()
                self.handle_events(events)
                if not self.running:
                    break
                self.update(dt, now)
                self.render(now)
                pygame.display.flip()
        finally:
            self._close_discovery()
            self._close_host()
            self._close_client(notify=False)


# ---------------------------------------------------------------------------
# Window creation and entry point
# ---------------------------------------------------------------------------

def create_window(gl_active=False):
    flags = getattr(pygame, "RESIZABLE", 0)
    scaled = getattr(pygame, "SCALED", 0)
    attempts = []
    if gl_active and _HAS_OPENGLOPEN:
        attempts.append((pygame.OPENGL | pygame.DOUBLEBUF | flags, 1))
    if scaled:
        attempts.extend([(scaled | flags, 1), (scaled | flags, 0)])
    attempts.extend([(flags, 0), (0, 0)])
    last_error = None
    for mode_flags, vsync in attempts:
        try:
            return pygame.display.set_mode((WIDTH, HEIGHT), mode_flags, vsync=vsync)
        except (pygame.error, TypeError) as exc:
            last_error = exc
    raise last_error or pygame.error("Could not create a game window.")


def make_window_icon():
    icon = pygame.Surface((64, 64), pygame.SRCALPHA)
    pygame.draw.rect(icon, (8, 12, 26), (0, 0, 64, 64), border_radius=14)
    pygame.draw.circle(icon, RED, (19, 21), 11)
    pygame.draw.circle(icon, RED_BRIGHT, (16, 18), 4)
    pygame.draw.circle(icon, BLUE, (45, 43), 11)
    pygame.draw.circle(icon, BLUE_BRIGHT, (42, 40), 4)
    blit_glow(icon, PUCK_YELLOW, 32, 32, 18, alpha=150)
    pygame.draw.circle(icon, PUCK_YELLOW, (32, 32), 8)
    pygame.draw.circle(icon, PUCK_BRIGHT, (30, 30), 3)
    return icon


def _port_number(value):
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("port must be an integer")
    if not (1 <= number <= 65535):
        raise argparse.ArgumentTypeError("port must be between 1 and 65535")
    return number


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="hockey.py",
        description="HOCKEY+ — outer-space LAN air hockey for two players.",
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--host", action="store_true", help="open the LAN hosting lobby immediately")
    group.add_argument("--join", metavar="HOST[:PORT]", help="connect to a host immediately")
    group.add_argument("--open-join", action="store_true", help="open the Join LAN Game screen immediately")
    group.add_argument("--local", action="store_true", help="start a local 2-player match immediately")
    parser.add_argument("--port", type=_port_number, default=DEFAULT_PORT,
                        help="TCP port for hosting / the default join port (default: %d)" % DEFAULT_PORT)
    parser.add_argument("--mute", action="store_true", help="start with sound effects muted")
    parser.add_argument("--version", action="version", version="HOCKEY+ 1.0")
    args = parser.parse_args(argv)

    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    pygame.mixer.pre_init(SAMPLE_RATE, -16, 1, 512)
    pygame.init()
    try:
        if not pygame.mixer.get_init():
            pygame.mixer.init(SAMPLE_RATE, -16, 1, 512)
    except pygame.error:
        pass

    try:
        window = create_window(_HAS_OPENGLOPEN)
    except pygame.error as exc:
        print("HOCKEY+ could not open a window: %s" % exc, file=sys.stderr)
        pygame.quit()
        return 1
    gl_active = bool(window.get_flags() & pygame.OPENGL)

    pygame.display.set_caption("HOCKEY+  —  Orbital Air Hockey")
    try:
        pygame.display.set_icon(make_window_icon())
    except pygame.error:
        pass

    settings = settings_store.load_settings()
    if args.mute:
        settings["muted"] = True
    audio = Audio(muted=settings.get("muted", False), volume=settings.get("volume", 1.0))
    app = App(window, audio, port=args.port, settings=settings)
    app.autostart(args)
    try:
        app.run()
    finally:
        pygame.quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())








