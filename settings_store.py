"""Persistent desktop settings for HOCKEY+.

Settings live in a small JSON file under the user's config directory
(``$HOCKEYPLUS_CONFIG`` overrides the full path, useful for tests and for
portable installs).  Missing or corrupt files fall back to defaults.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile

APP_DIR = "hockeyplus"
FILE_NAME = "settings.json"

DEFAULTS = {
    "muted": False,
    "volume": 1.0,
    "fullscreen": False,
    "render_mode": "2d",
    "cpu_difficulty": "normal",
    "cpu_format": "first",
    "cpu_points": 7,
    "cpu_time": 300,
}

_CPU_LEVELS = ("easy", "normal", "hard")
_FORMATS = ("first", "timed")
_POINTS = (3, 5, 7, 10)
_TIMES = (60, 120, 180, 300)
_RENDER_MODES = ("2d", "3d")


def settings_path() -> str:
    override = os.environ.get("HOCKEYPLUS_CONFIG")
    if override:
        return os.path.abspath(os.path.expanduser(override))
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    elif sys.platform == "darwin":
        base = os.path.join(os.path.expanduser("~"), "Library", "Application Support")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, APP_DIR, FILE_NAME)


def _clamp(value, low, high):
    return max(low, min(high, value))


def normalize_settings(raw) -> dict:
    """Return a complete, validated copy of ``raw`` merged over DEFAULTS."""
    out = dict(DEFAULTS)
    if not isinstance(raw, dict):
        return out

    value = raw.get("muted")
    if isinstance(value, bool):
        out["muted"] = value
    elif value in (0, 1):
        out["muted"] = bool(value)

    value = raw.get("fullscreen")
    if isinstance(value, bool):
        out["fullscreen"] = value
    elif value in (0, 1):
        out["fullscreen"] = bool(value)

    value = raw.get("volume")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        out["volume"] = round(_clamp(float(value), 0.0, 1.0), 3)

    value = raw.get("render_mode")
    if isinstance(value, str) and value.strip().lower() in _RENDER_MODES:
        out["render_mode"] = value.strip().lower()

    value = raw.get("cpu_difficulty")
    if isinstance(value, str) and value.strip().lower() in _CPU_LEVELS:
        out["cpu_difficulty"] = value.strip().lower()

    value = raw.get("cpu_format")
    if isinstance(value, str) and value.strip().lower() in _FORMATS:
        out["cpu_format"] = value.strip().lower()

    value = raw.get("cpu_points")
    if isinstance(value, int) and not isinstance(value, bool) and value in _POINTS:
        out["cpu_points"] = value

    value = raw.get("cpu_time")
    if isinstance(value, int) and not isinstance(value, bool) and value in _TIMES:
        out["cpu_time"] = value

    return out


def load_settings(path=None) -> dict:
    """Load settings, returning defaults when the file is missing or invalid."""
    target = path or settings_path()
    try:
        with open(target, "r", encoding="utf-8") as fh:
            raw = json.load(fh)
    except (OSError, ValueError):
        return dict(DEFAULTS)
    return normalize_settings(raw)


def save_settings(settings, path=None) -> bool:
    """Atomically write validated settings; never raises on I/O errors."""
    target = path or settings_path()
    clean = normalize_settings(settings)
    folder = os.path.dirname(target) or "."
    try:
        os.makedirs(folder, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".settings-", suffix=".tmp", dir=folder)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(clean, fh, indent=2, sort_keys=True)
                fh.write("\n")
            os.replace(tmp, target)
        except OSError:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            return False
    except OSError:
        return False
    return True
