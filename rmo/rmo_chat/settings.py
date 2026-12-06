"""RMO's settings page: Claude model, accent, robot effect, volume, personality.

The page (static/index.html) is served by RMO's own process while it runs, at
URL below; the Reachy Mini Control app links to it (the launcher's main.py
carries the same URL, which is where the daemon reads it). It listens on this
Mac only.

Settings live in settings.json (gitignored) and are read when RMO starts, so
saving restarts RMO through the daemon (about 15 seconds). Volume is the
robot's own setting in the daemon and changes at once. The personality editor
rewrites the body of profile.md and keeps its +++ front matter.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
import urllib.request
from pathlib import Path

log = logging.getLogger("rmo.settings")

ROOT = Path(__file__).resolve().parent.parent
SETTINGS_FILE = ROOT / "settings.json"
THEME_FILE = ROOT / "control_app_theme.json"  # the Control app's colors, for its pop-out
PROFILE = ROOT / "profile.md"
URL = "http://127.0.0.1:8043"
DAEMON = "http://127.0.0.1:8000"

MODELS = {
    "claude-sonnet-5-5": "Sonnet 5.5: quick and careful",
    "claude-haiku-5-5": "Haiku 5.5: fastest, looser with facts",
    "claude-opus-5-5": "Opus 5.5: most careful, slowest to start talking",
}
ACCENTS = {
    "none": "Off: plain English",
    "subtle": "Subtle: one word per sentence",
    "medium": "Medium: two words per sentence",
    "lr": "L and R (the tuned accent)",
    "full": "Strong: every word in the table",
}
DEFAULTS = {"model": "claude-sonnet-5-5", "accent": "lr", "robot_fx": 0.4}
ROBOT_FX_MAX = 0.8
# Each setting is handed to the app as an environment variable at startup.
ENV = {"model": "RMO_MODEL", "accent": "RMO_ACCENT", "robot_fx": "RMO_ROBOT_FX"}


def load() -> dict:
    try:
        saved = json.loads(SETTINGS_FILE.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        saved = {}
    return validate({**DEFAULTS, **saved})


def validate(s: dict) -> dict:
    out = dict(DEFAULTS)
    if s.get("model") in MODELS:
        out["model"] = s["model"]
    if s.get("accent") in ACCENTS:
        out["accent"] = s["accent"]
    try:
        out["robot_fx"] = round(min(ROBOT_FX_MAX, max(0.0, float(s.get("robot_fx", out["robot_fx"])))), 2)
    except (TypeError, ValueError):
        pass
    return out


def save(s: dict) -> dict:
    s = validate(s)
    SETTINGS_FILE.write_text(json.dumps(s, indent=2) + "\n")
    return s


def apply_to_env(s: dict) -> None:
    """Settings saved on the page win over personalities/.env."""
    for key, var in ENV.items():
        os.environ[var] = str(s[key])


# -- daemon --------------------------------------------------------------------

def _daemon(method: str, path: str, body: dict | None = None, timeout: float = 5.0) -> dict | None:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(DAEMON + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        text = r.read().decode()
    return json.loads(text) if text else None


def running_under_daemon() -> bool:
    try:
        status = _daemon("GET", "/api/apps/current-app-status")
        return bool(status) and status["info"]["name"] == "rmo"
    except Exception:
        return False


def restart_soon() -> None:
    """Ask the daemon to restart RMO, after this request's reply has gone out
    (the restart stops this process)."""
    def go() -> None:
        time.sleep(0.5)
        try:
            _daemon("POST", "/api/apps/restart-current-app", timeout=60)
        except Exception as e:  # expected: the daemon stops us mid-call
            log.info("restart requested (%s)", type(e).__name__)
    threading.Thread(target=go, daemon=True).start()


# -- personality ---------------------------------------------------------------

def read_profile() -> tuple[str, str]:
    """(front matter including its +++ lines, body)."""
    text = PROFILE.read_text()
    if text.startswith("+++"):
        _, front, body = text.split("+++", 2)
        return f"+++{front}+++\n", body.lstrip("\n")
    return "", text


def write_profile(body: str) -> None:
    front, _ = read_profile()
    body = body.replace("\r\n", "\n").strip() + "\n"
    if not body.strip():
        raise ValueError("the personality can't be empty")
    PROFILE.write_text(f"{front}\n{body}" if front else body)


# -- routes --------------------------------------------------------------------

def mount(app) -> None:
    """Add the settings API to the app's settings server (a FastAPI app)."""
    from fastapi import Body, HTTPException

    @app.get("/api/settings")
    def get_settings() -> dict:
        try:
            volume = _daemon("GET", "/api/volume/current")["volume"]
        except Exception:
            volume = None
        return {
            "settings": load(),
            "defaults": DEFAULTS,
            "models": MODELS,
            "accents": ACCENTS,
            "robot_fx_max": ROBOT_FX_MAX,
            "volume": volume,
            "can_restart": running_under_daemon(),
        }

    @app.post("/api/settings")
    def post_settings(s: dict = Body(...)) -> dict:
        saved = save(s)
        restarting = running_under_daemon()
        if restarting:
            restart_soon()
        log.info("settings saved: %s (restarting: %s)", saved, restarting)
        return {"settings": saved, "restarting": restarting}

    @app.post("/api/volume")
    def post_volume(v: dict = Body(...)) -> dict:
        try:
            volume = max(0, min(100, int(v["volume"])))
            return {"volume": _daemon("POST", "/api/volume/set", {"volume": volume})["volume"]}
        except (KeyError, TypeError, ValueError):
            raise HTTPException(400, "volume must be a number from 0 to 100")
        except Exception as e:
            raise HTTPException(502, f"the robot didn't take the volume: {e}")

    @app.get("/api/profile")
    def get_profile() -> dict:
        return {"body": read_profile()[1]}

    @app.post("/api/profile")
    def post_profile(p: dict = Body(...)) -> dict:
        try:
            write_profile(str(p.get("body", "")))
        except ValueError as e:
            raise HTTPException(400, str(e))
        restarting = bool(p.get("restart")) and running_under_daemon()
        if restarting:
            restart_soon()
        log.info("personality saved (restarting: %s)", restarting)
        return {"restarting": restarting}

    @app.get("/api/theme")
    def get_theme() -> dict:
        try:
            return json.loads(THEME_FILE.read_text())
        except (FileNotFoundError, json.JSONDecodeError):
            return {}

    @app.post("/api/theme")
    def post_theme(t: dict = Body(...)) -> dict:
        """The Control app's colors, as its panel passed them, for its pop-out
        window, which gets none (see static/index.html)."""
        theme = {k: str(t.get(k) or "")[:16] for k in ("theme", "bg", "fg", "accent")}
        THEME_FILE.write_text(json.dumps(theme) + "\n")
        return theme

    @app.post("/api/restart")
    def post_restart() -> dict:
        if not running_under_daemon():
            raise HTTPException(409, "RMO was started by hand, so the daemon can't restart it")
        restart_soon()
        return {"restarting": True}
