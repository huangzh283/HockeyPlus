"""Desktop 3D presentation safety: HUD-only overlay, GL scene, fallback, no drift."""

import os, sys, tempfile, types
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

TMP = tempfile.mkdtemp(prefix="hockeyplus-3d-")
os.environ["HOCKEYPLUS_CONFIG"] = os.path.join(TMP, "settings.json")

import pygame
import hockey
import settings_store


class FakeGL(types.ModuleType):
    def __init__(self):
        super().__init__("OpenGL.GL")
        self.calls = {}
        self.const_map = {}
        self.begin_depth = 0
        self.vertex_count = 0
        self.texture_uploads = 0
        self.errors = []
        self.fail_once = None

    def __getattr__(self, name):
        if name.startswith("GL_"):
            if name == "GL_CIRCLE":
                raise AttributeError("GL_CIRCLE is not a real OpenGL token")
            if name not in self.const_map:
                self.const_map[name] = 1000 + len(self.const_map)
            return self.const_map[name]
        if name.startswith("gl"):
            def fn(*args):
                self.calls[name] = self.calls.get(name, 0) + 1
                if self.fail_once == name:
                    self.fail_once = None
                    raise RuntimeError("synthetic GL failure")
                if name == "glBegin":
                    if self.begin_depth > 0:
                        self.errors.append("nested glBegin")
                    self.begin_depth += 1
                elif name == "glEnd":
                    self.begin_depth -= 1
                    if self.begin_depth < 0:
                        self.errors.append("unmatched glEnd")
                elif name == "glGenTextures":
                    return 7
                elif name in ("glVertex3f", "glVertex2f"):
                    self.vertex_count += 1
                elif name in ("glTexImage2D", "glTexSubImage2D"):
                    if len(args) < 9:
                        self.errors.append(name + " args")
                    self.texture_uploads += 1
                return None
            return fn
        raise AttributeError(name)


class FakeGLU(types.ModuleType):
    def __init__(self, gl):
        super().__init__("OpenGL.GLU")
        self.gl = gl

    def __getattr__(self, name):
        def fn(*args):
            if self.gl.fail_once == name:
                self.gl.fail_once = None
                raise RuntimeError("synthetic GLU failure")
            return None
        return fn


fake_gl = FakeGL()
fake_glu = FakeGLU(fake_gl)
pkg = types.ModuleType("OpenGL")
pkg.__path__ = []
pkg.GL = fake_gl
pkg.GLU = fake_glu
sys.modules["OpenGL"] = pkg
sys.modules["OpenGL.GL"] = fake_gl
sys.modules["OpenGL.GLU"] = fake_glu

hockey._HAS_OPENGLOPEN = True
pygame.init()
screen = pygame.Surface((hockey.WIDTH, hockey.HEIGHT))
audio = hockey.Audio(muted=True)
app = hockey.App(screen, audio, gl_active=True, settings={"render_mode": "3d"})
assert app.gl_active and app.render_mode == "3d"
assert app.display is not screen and app.display.get_flags() & pygame.SRCALPHA

app._start_cpu("easy")
for _ in range(240):
    app.engine.update(1 / 60, hockey.ZERO_INPUT, hockey.ZERO_INPUT)
    if app.engine.phase == "play":
        break
if app.view is None:
    app.view = hockey.MatchView(audio)
state = app.engine.snapshot()
# Exercise every indicator branch without touching gameplay state.
state["buffs_active"] = [[hockey.BUFF_FIELD, 2.2], [hockey.BUFF_STICK, 1.5]]
state["buffs_held"] = [hockey.BUFF_FAST, hockey.BUFF_ANTIDOTE]
state["buffs_field"] = [
    [0, kind, hockey.CENTER_X - 80 + kind * 18, hockey.CENTER_Y - 30, 9.0, 0.6]
    for kind in range(len(hockey.BUFF_NAMES))
]
state["debuffs_field"] = [[1, hockey.CENTER_X + 90, hockey.CENTER_Y + 40, 5.0, 0.8]]
state["fog_time"] = 3.0
state["puck_stuck"] = 1
state["black_ufo"] = [True, False]
app.current_state = state
app.screen = "match"
now = 12.0

# HUD-only match pass leaves the offscreen surface transparent outside the HUD
# and renders the 2D match opaque when called normally.
app._render_match(now, hud_only=True)
assert app.display.get_at((4, 4)).a == 0
app._render_match(now)
assert app.display.get_at((4, 4)).a == 255

# 3D scene uses valid balanced GL calls, uploads the HUD texture and leaves the
# gameplay snapshot untouched.
before = {k: v for k, v in state.items() if k != "seq"}
app._render_3d(now)
assert not fake_gl.errors, fake_gl.errors
assert fake_gl.begin_depth == 0
assert fake_gl.vertex_count > 500, fake_gl.vertex_count
assert fake_gl.texture_uploads == 1 and app._gl_hud_texture == 7
assert {k: v for k, v in app.current_state.items() if k != "seq"} == before
print("desktop 3D scene + buff indicators + HUD overlay ok")

# GL failures fall back to 2D automatically with a toast and persist the choice.
fake_gl.fail_once = "gluPerspective"
app.render_mode = "3d"
app.render(now)
assert app.render_mode == "2d"
assert "3D VIEW FAILED" in app.toast_text
assert settings_store.load_settings()["render_mode"] == "2d"
assert not fake_gl.errors, fake_gl.errors
assert fake_gl.begin_depth == 0
print("desktop 3D failure fallback ok")

# Menu screens in a GL window are presented through the 2D surface upload.
fake_gl.texture_uploads = 0
app.screen = "menu"
app.render(now)
assert fake_gl.texture_uploads == 1
assert not fake_gl.errors, fake_gl.errors
print("desktop GL menu presentation ok")
print("DESKTOP 3D RENDER TESTS PASSED")
