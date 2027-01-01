// HOCKEY+ browser edition — shared constants and palette.
// Geometry and rules mirror hockey.py so both editions play identically.

export const WIDTH = 1280;
export const HEIGHT = 720;
export const WIN_SCORE = 7;

export const ARENA_LEFT = 342;
export const ARENA_TOP = 92;
export const ARENA_W = 596;
export const ARENA_H = 596;
export const ARENA_RIGHT = ARENA_LEFT + ARENA_W;
export const ARENA_BOTTOM = ARENA_TOP + ARENA_H;
export const CENTER_X = ARENA_LEFT + ARENA_W / 2;
export const CENTER_Y = ARENA_TOP + ARENA_H / 2;
export const RAIL_W = 30;
export const POCKET_DEPTH = 24;

export const GOAL_W = 176;
export const BASE_GOAL_HALF = GOAL_W / 2;
export const GOAL_L = CENTER_X - BASE_GOAL_HALF;
export const GOAL_R = CENTER_X + BASE_GOAL_HALF;

export const PUCK_R = 13;
export const PADDLE_R = 36;
export const POST_R = 7;
export const RED_LANE_Y = ARENA_TOP + 64;
export const BLUE_LANE_Y = ARENA_BOTTOM - 64;
export const PADDLE_MIN_X = ARENA_LEFT + PADDLE_R;
export const PADDLE_MAX_X = ARENA_RIGHT - PADDLE_R;
export const RED_START_X = CENTER_X - 132;
export const BLUE_START_X = CENTER_X + 132;

export const PADDLE_SPEED = 520;
export const CHARGE_TIME = 1.10;
export const CHARGE_SLOW = 0.52;
export const PULSE_R = 100;
export const PULSE_BONUS = 38;
export const PULSE_TIME = 0.42;
export const LUNGE_TIME = 0.24;
export const PULSE_SPEED_BASE = 760;
export const PULSE_SPEED_BONUS = 520;
export const PUCK_MAX_SPEED = 1300;
export const PUCK_SERVE_SPEED = 430;
export const PUCK_RESTITUTION = 0.96;
export const WALL_RESTITUTION = 0.97;
export const PUCK_FRICTION = 0.22;
export const COUNTDOWN_TIME = 2.40;
export const GOAL_PAUSE = 1.35;
export const STALL_LIMIT = 1.35;

export const BUFF_FAST = 0;
export const BUFF_TINI = 1;
export const BUFF_BIG = 2;
export const BUFF_FIELD = 3;
export const BUFF_DISARM = 4;
export const BUFF_LONG = 5;
export const BUFF_SLOW = 6;
export const BUFF_STICK = 7;
export const BUFF_ANTIDOTE = 8;
export const BUFF_COUNT = 9;
export const BUFF_SIZE = 32;
export const BUFF_HALF = BUFF_SIZE / 2;
// Per-buff balance table (seconds): spawn delay per kind and active effect time.
// FAST, TINI, BIG, FIELD, DISARM, LONG, SLOW, STICK, ANTIDOTE
export const BUFF_INTERVALS = [10, 20, 15, 30, 45, 35, 30, 60, 30];
export const BUFF_DURATIONS = [20, 10, 20, 10, 10, 10, 10, 10, 15];
// A waiting square stays solid for 3 s, blinks for its final 2 s, then vanishes.
export const BUFF_LIFETIME = 5.0;
export const BUFF_BLINK_TIME = 2.0;
// Black bomb hazards appear on each player's side every 40 seconds of play.
export const DEBUFF_INTERVAL = 40.0;
export const DEBUFF_LIFETIME = 5.0;
// Arena fog debuff rolls in every 50 seconds of play and lasts 5 seconds.
export const FOG_INTERVAL = 50.0;
export const FOG_DURATION = 5.0;
// Speed of a puck launched from an active Stick buff.
export const STICK_LAUNCH_SPEED = 980.0;
// A UFO blinks when its active buff has less than this many seconds left.
export const BUFF_BLINK_WARN = 3.0;
// Bomb sequence: 2 s gray cloud reveals the blackened UFO, then a 1 s buffer
// before the round result (goal) is applied.
export const EXPLODE_CLOUD_TIME = 2.0;
export const EXPLODE_BUFFER_TIME = 1.0;
export const EXPLODE_TOTAL = EXPLODE_CLOUD_TIME + EXPLODE_BUFFER_TIME;
export const BUFF_X_MARGIN = 46.0;
export const BUFF_EDGE_OFFSET = [25.0, 41.0];
export const FAST_MULT = 1.55;
export const BIG_MULT = 1.38;
export const TINI_MULT = 0.64;
export const LONG_GOAL_MULT = 1.5;
export const SLOW_MULT = 0.5;
export const FIELD_OFFSET = 34.0;
export const FIELD_MARGIN = 18.0;

export const POSTS = [
  [GOAL_L, ARENA_TOP], [GOAL_R, ARENA_TOP],
  [GOAL_L, ARENA_BOTTOM], [GOAL_R, ARENA_BOTTOM],
];

export const BUFF_NAMES = ['FAST', 'TINI', 'BIG', 'FIELD', 'DISARM', 'LONG', 'SLOW', 'STICK', 'ANTIDOTE'];
export const BUFF_COLORS = ['#40ec8c', '#b268ff', '#ff9e3c', '#3aa8ff', '#ff4d5e', '#ffe14a', '#ff6ec7', '#b5763f', '#39e6d0'];
export const BUFF_BRIGHT = ['#baffd6', '#e0c2ff', '#ffda9a', '#b8e4ff', '#ffc0c8', '#fff6c2', '#ffd0ec', '#ffd6aa', '#c2fff6'];
export const BUFF_DARK = ['#084e2e', '#361666', '#6a300c', '#082c5c', '#5c0c18', '#6a5208', '#5c1646', '#4a2a12', '#0a4a44'];
export const BUFF_BADGE_LETTERS = ['F', 'T', 'B', 'O', 'X', 'L', 'S', 'K', 'A'];

export const C = {
  bg: '#020308',
  ink: '#e2ecff',
  dim: '#8092b4',
  faint: '#48587a',
  panel: '#0a0f1e',
  border: '#2a3c66',
  red: '#ff3a5a',
  redBright: '#ff8294',
  redDark: '#70122a',
  blue: '#3696ff',
  blueBright: '#8ed0ff',
  blueDark: '#103488',
  puck: '#ffdc3e',
  puckBright: '#fff4a0',
  yellow: '#ffdc3e',
  boltBlue: '#34a2ff',
  boltBright: '#b0e4ff',
  boltDark: '#08265c',
  green: '#40ec8c',
  greenBright: '#baffd6',
  purple: '#b268ff',
  purpleBright: '#e0c2ff',
  orange: '#ff9e3c',
  orangeBright: '#ffda9a',
  star: '#ffe066',
  starPale: '#fff0aa',
  starGold: '#faca3e',
};

export const MODE_LABEL = {
  local: 'LOCAL 2P',
  host: 'ONLINE · HOST',
  client: 'ONLINE · CLIENT',
  cpu: 'SOLO VS CPU',
};

export function clamp(value, low, high) {
  return value < low ? low : value > high ? high : value;
}

export function easeOutCubic(t) {
  t = clamp(t, 0, 1);
  return 1 - Math.pow(1 - t, 3);
}

export function easeOutBack(t) {
  t = clamp(t, 0, 1);
  const c1 = 1.70158;
  const c3 = c1 + 1;
  return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2);
}

export function teamRgb(team) {
  return team === 0 ? C.red : C.blue;
}

export function hexToRgb(hex) {
  const h = hex.replace('#', '');
  const n = parseInt(h.length === 3 ? h.split('').map((c) => c + c).join('') : h, 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

export function rgba(hex, alpha) {
  const [r, g, b] = hexToRgb(hex);
  return `rgba(${r},${g},${b},${clamp(alpha, 0, 1).toFixed(3)})`;
}

export function mixHex(a, b, t) {
  const ca = hexToRgb(a);
  const cb = hexToRgb(b);
  t = clamp(t, 0, 1);
  const n = (Math.round(ca[0] + (cb[0] - ca[0]) * t) << 16)
    | (Math.round(ca[1] + (cb[1] - ca[1]) * t) << 8)
    | Math.round(ca[2] + (cb[2] - ca[2]) * t);
  return '#' + n.toString(16).padStart(6, '0');
}

// Which screen edge a team's goal is on for the current point of view.
export function goalSideLabel(team, flipped) {
  const topTeam = flipped ? 1 : 0;
  return team === topTeam ? 'TOP' : 'BOTTOM';
}

export function antidoteActive(active, team) {
  const own = active && active.length ? active[team] : null;
  return !!(own && own[0] === BUFF_ANTIDOTE && (!own[1] || own[1] > 0));
}

export function isDebuffBlocked(active, team) {
  return antidoteActive(active, team);
}

export function radiusMultiplier(active, team) {
  let mult = 1;
  if (active && active.length) {
    const own = active[team];
    if (own && own[0] === BUFF_BIG) mult *= BIG_MULT;
    const other = active[1 - team];
    if (other && other[0] === BUFF_TINI && !isDebuffBlocked(active, team)) mult *= TINI_MULT;
  }
  return mult;
}

export function paddleRadiusFor(active, team) {
  return PADDLE_R * radiusMultiplier(active, team);
}

// Half-width of the goal defended by `goalTeam` (0 = top / Red, 1 = bottom /
// Blue).  A Long buff held by that goal's opponent widens it.
export function goalHalfWidth(active, goalTeam) {
  let half = BASE_GOAL_HALF;
  const attacker = active && active.length ? active[1 - goalTeam] : null;
  if (attacker && attacker[0] === BUFF_LONG && (!attacker[1] || attacker[1] > 0)
      && !isDebuffBlocked(active, goalTeam)) {
    half *= LONG_GOAL_MULT;
  }
  return half;
}

export function stateGoalHalf(state, goalTeam) {
  return goalHalfWidth(state.buffs_active, goalTeam);
}

export function statePaddleRadius(state, team) {
  return paddleRadiusFor(state.buffs_active, team);
}

// A Disarm buff held by the opponent blocks this player from obtaining buffs.
export function isDisarmed(active, team) {
  if (isDebuffBlocked(active, team)) return false;
  const other = active && active.length ? active[1 - team] : null;
  return !!(other && other[0] === BUFF_DISARM && (!other[1] || other[1] > 0));
}

// A Slow buff held by the opponent halves this player's movement speed.
export function isSlowed(active, team) {
  if (isDebuffBlocked(active, team)) return false;
  const other = active && active.length ? active[1 - team] : null;
  return !!(other && other[0] === BUFF_SLOW && (!other[1] || other[1] > 0));
}

// A Field buff protects the holder's own goal (goalTeam === holder).
export function fieldActive(active, goalTeam) {
  const own = active && active.length ? active[goalTeam] : null;
  return !!(own && own[0] === BUFF_FIELD && (!own[1] || own[1] > 0));
}

export function buffDuration(kind) {
  return BUFF_DURATIONS[kind] ?? 10;
}

// True while a player's own active buff is in its final few seconds.
export function buffExpiring(active, team) {
  const own = active && active.length ? active[team] : null;
  return !!(own && own[0] >= 0 && own[1] > 0 && own[1] < BUFF_BLINK_WARN);
}

export function paddleOffset(lungeT, lungePower) {
  if (lungeT <= 0 || lungePower <= 0) return 0;
  const elapsed = clamp(1 - lungeT / LUNGE_TIME, 0, 1);
  return lungePower * Math.sin(Math.PI * elapsed);
}

export function paddleY(team, lungeT, lungePower) {
  const off = paddleOffset(lungeT, lungePower);
  return team === 0 ? RED_LANE_Y + off : BLUE_LANE_Y - off;
}
