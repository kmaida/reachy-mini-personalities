"""Run RMO's conversation app: `.venv/bin/python -m rmo_chat` from personalities/rmo.

The daemon's stop button sends SIGINT, which arrives here as KeyboardInterrupt.
Logs go to stderr (the daemon shows them) and to logs/rmo.log. Options such as
RMO_MODEL come from the environment, then personalities/.env.
"""

from __future__ import annotations

import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:  # rmo_tts, accent, effects and audio live beside the package
    sys.path.insert(0, str(ROOT))


def load_env(path: Path = ROOT.parent / ".env") -> None:
    """Options from personalities/.env (gitignored), such as RMO_MODEL. Values
    already in the environment win."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        key, sep, value = line.strip().partition("=")
        if sep and key and not key.startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip("'\""))


def setup_logging() -> None:
    fmt = logging.Formatter("%(asctime)s %(name)s %(levelname)s %(message)s")
    (ROOT / "logs").mkdir(exist_ok=True)
    handlers = [logging.StreamHandler(), RotatingFileHandler(ROOT / "logs" / "rmo.log", maxBytes=2_000_000, backupCount=3)]
    for h in handlers:
        h.setFormatter(fmt)
    logging.basicConfig(level=logging.INFO, handlers=handlers)
    for noisy in ("httpx2", "httpx", "httpcore", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def main() -> None:
    load_env()
    setup_logging()
    from .app import RMOChat

    app = RMOChat()
    try:
        app.wrapped_run()
    except KeyboardInterrupt:
        app.stop()


if __name__ == "__main__":
    main()
