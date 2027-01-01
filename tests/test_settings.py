"""Desktop polish: persistent settings, volume, pause restart and view toggle."""

import os, sys, tempfile, json
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

TMP = tempfile.mkdtemp(prefix="hockeyplus-settings-")
CONFIG = os.path.join(TMP, "nested", "settings.json")
os.environ["HOCKEYPLUS_CONFIG"] = CONFIG

import pygame
import hockey
import settings_store

# --- settings validation and atomic save/load ------------------------------
assert settings_store.load_settings() == settings_store.DEFAULTS, "missing file -> defaults"
saved = settings_store.save_settings({
    "muted": 1, "volume": 2.7, "fullscreen": False, "render_mode": "3D",
    "cpu_difficulty": "hard", "cpu_format": "timed", "cpu_points": 99,
    "cpu_time": 120, "unknown": "ignored",
})
assert saved and os.path.isfile(CONFIG)
raw = json.load(open(CONFIG, encoding="utf-8"))
assert raw["muted"] is True and raw["volume"] == 1.0 and raw["render_mode"] == "3d"
assert raw["cpu_difficulty"] == "hard" and raw["cpu_format"] == "timed"
assert raw["cpu_points"] == 7 and raw["cpu_time"] == 120 and "unknown" not in raw
assert settings_store.load_settings()["render_mode"] == "3d"
# Corrupt file falls back to defaults instead of crashing.
open(CONFIG, "w", encoding="utf-8").write("{not json")
assert settings_store.load_settings() == settings_store.DEFAULTS
# Invalid value types are ignored field by field.
bad = settings_store.normalize_settings({"volume": "loud", "cpu_difficulty": "insane",
                                         "render_mode": "vr", "muted": "yes", "cpu_points": True})
for key in ("volume", "cpu_difficulty", "render_mode", "muted", "cpu_points"):
    assert bad[key] == settings_store.DEFAULTS[key], (key, bad[key])
print("settings validation + persistence ok")

# --- Audio volume wiring ----------------------------------------------------
audio = hockey.Audio(volume=0.4)
assert abs(audio.volume - 0.4) < 1e-6
assert abs(audio.adjust_volume(0.2) - 0.6) < 1e-6
assert abs(audio.adjust_volume(9.0) - 1.0) < 1e-6
assert abs(audio.adjust_volume(-9.0) - 0.0) < 1e-6
audio.set_volume(0.75)
if audio.ok:
    for snd in audio.sounds.values():
        assert abs(snd.get_volume() - 0.75) < 0.02, snd.get_volume()
print("audio volume ok")

# --- App: saved preferences, persistence, pause restart, 2D fallback --------
os.remove(CONFIG)
settings_store.save_settings({"muted": False, "volume": 0.5, "render_mode": "3d",
                              "cpu_difficulty": "hard", "cpu_format": "timed",
                              "cpu_points": 10, "cpu_time": 180})
pygame.init()
os.environ["SDL_VIDEODRIVER"] = "dummy"
try:
    screen = pygame.display.set_mode((hockey.WIDTH, hockey.HEIGHT))
except pygame.error:
    screen = pygame.Surface((hockey.WIDTH, hockey.HEIGHT))
audio = hockey.Audio(muted=False, volume=1.0)
settings = settings_store.load_settings()
app = hockey.App(screen, audio, gl_active=False, settings=settings)

# Without an OpenGL context the app safely falls back to the 2D renderer.
assert app.render_mode == "2d" and app.gl_active is False
assert app.cpu_difficulty == "hard" and app.cpu_format == "timed"
assert app.cpu_points == 10 and app.cpu_time == 180
assert abs(app.audio.volume - 0.5) < 1e-6, app.audio.volume

# CPU rule changes are saved immediately.
app._activate("cpu_format", "first")
app._activate("cpu_points", "10")
assert settings_store.load_settings()["cpu_format"] == "first"
assert settings_store.load_settings()["cpu_points"] == 10

# Volume keys update volume, unmute and persist.
app.audio.muted = True
app._change_volume(-0.1)
assert abs(app.audio.volume - 0.4) < 1e-6 and app.audio.muted is False
assert abs(settings_store.load_settings()["volume"] - 0.4) < 1e-6
app._change_volume(0.1)
assert abs(settings_store.load_settings()["volume"] - 0.5) < 1e-6

# Toggling 3D without OpenGL keeps 2D and shows the hint toast.
app._toggle_render_mode()
assert app.render_mode == "2d" and "PYOPENGL" in app.toast_text

# Start a CPU match, then pause and restart it.
app._start_cpu("easy")
assert app.mode == "cpu" and app.screen == "match"
assert settings_store.load_settings()["cpu_difficulty"] == "easy"
for _ in range(240):
    app.engine.update(1 / 60, hockey.ZERO_INPUT, hockey.ZERO_INPUT)
    if app.engine.phase == "play":
        break
assert app.engine.phase == "play"
app.engine.score = [4, 2]
app.engine.set_paused(True)
assert app.engine.paused is True and app.engine.phase == "play"
state = app.engine.snapshot()
app._render_paused_modal(state)
actions = [b["action"] for b in app.buttons]
assert actions == ["resume", "restart", "leave"], actions
app._activate("restart")
assert app.engine.score == [0, 0] and app.engine.paused is False
assert app.engine.phase == "countdown" and app.toast_text == "MATCH RESTARTED"

# Online pause modal has no unilateral restart button.
app.mode = "host"
app.engine.set_paused(True)
app.buttons = []
app._render_paused_modal(app.engine.snapshot())
assert [b["action"] for b in app.buttons] == ["resume", "leave"]

# Toast and fade helpers draw on both 2D and overlay surfaces without error.
app._draw_toast(app.display, __import__("time").monotonic())
app._apply_fade(app.display, app.fade_started + 0.05)
print("app settings, volume keys, pause restart and 2D fallback ok")
print("DESKTOP POLISH TESTS PASSED")
