"""Start RMO's conversation app in RMO's own Python environment.

The daemon runs an app as `<apps_venv python> -u -m rmo.main`. This module
replaces that process with `<personalities/rmo/.venv python> -u -m rmo_chat`
(os.execve: same process id), so the daemon's stop signal and log capture
reach the real app unchanged.

The environment is cleaned first, for the same reason the daemon cleans it
before starting an app: apps_venv's startup set GStreamer and Python paths
that point into apps_venv, and RMO's environment sets its own.
"""

from __future__ import annotations

import os
import sys
import threading
from pathlib import Path

from reachy_mini import ReachyMini, ReachyMiniApp

RMO_DIR = Path(__file__).resolve().parents[2]  # personalities/rmo (editable install)
RMO_PYTHON = RMO_DIR / ".venv" / "bin" / "python"

# What the daemon scrubs before starting an app (reachy_mini/apps/manager.py),
# plus GIO_EXTRA_MODULES, which apps_venv's GStreamer bundle also sets.
_ENV_FROM_APPS_VENV = (
    "GIO_EXTRA_MODULES",
    "GST_PLUGIN_PATH_1_0",
    "GST_PLUGIN_SYSTEM_PATH_1_0",
    "GST_REGISTRY_1_0",
    "GST_PLUGIN_SCANNER_1_0",
    "GI_TYPELIB_PATH",
    "PYGI_DLL_DIRS",
    "XDG_DATA_DIRS",
    "XDG_CONFIG_DIRS",
    "PYTHONPATH",
    "GST_PYTHONPATH_1_0",
    "VIRTUAL_ENV",
)


def exec_rmo() -> None:
    if not RMO_PYTHON.exists():
        sys.exit(f"RMO's environment is missing: run `uv sync` in {RMO_DIR}")
    env = {k: v for k, v in os.environ.items() if k not in _ENV_FROM_APPS_VENV}
    os.chdir(RMO_DIR)
    os.execve(str(RMO_PYTHON), [str(RMO_PYTHON), "-u", "-m", "rmo_chat"], env)


class RMO(ReachyMiniApp):
    """The entry point the daemon lists. Never instantiated by the daemon,
    which runs this module as a script; `run` is here for completeness."""

    # RMO's settings page, served by RMO's own process (rmo_chat/settings.py has
    # the same address). The daemon reads it from this file's text, so it must
    # stay a plain quoted string.
    custom_app_url: str | None = "http://127.0.0.1:8043"

    def run(self, reachy_mini: ReachyMini, stop_event: threading.Event) -> None:
        raise RuntimeError("start RMO with `python -m rmo.main`, which runs it in its own environment")


if __name__ == "__main__":
    exec_rmo()
