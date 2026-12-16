"""Read-only candidate and optional loopback status checks. No app launch or media."""
import argparse
import hashlib
import http.client
import json
import os
import sys
import time
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = "1.16.0"


def candidate():
    digest = hashlib.sha256()
    for path in sorted([*ROOT.glob("rmo_chat/*.py"), *ROOT.glob("launcher/rmo/*.py"),
                        ROOT / "profile.md", ROOT / "rmo_tts.py", ROOT / "uv.lock"]):
        digest.update(str(path.relative_to(ROOT)).encode() + b"\0" + hashlib.sha256(path.read_bytes()).digest())
    return {"source_sha256": digest.hexdigest(), "python": sys.version.split()[0],
            "sdk": version("reachy-mini"), "venv": Path(sys.prefix).resolve() == (ROOT / ".venv").resolve(),
            "sound_helper": os.access(ROOT / ".build/sound-shared", os.X_OK)}


def read(route):
    connection = http.client.HTTPConnection("127.0.0.1", 8000, timeout=3)
    try:
        connection.request("GET", "/api/" + route)
        response = connection.getresponse()
        if response.status != 200:
            raise OSError("status unavailable")
        return json.loads(response.read(65536))
    finally:
        connection.close()


def health(get=read):
    daemon = get("daemon/status")
    current = get("apps/current-app-status") or {}
    startup = get("apps/startup-app")
    b = daemon.get("backend_status") or {}
    counters = b.get("control_loop_stats") or {}
    # Return aggregate booleans only. Never include raw status, errors, face data or identifiers.
    return dict(daemon=daemon.get("state") == "running", version=daemon.get("version") == EXPECTED,
                app=current.get("state") == "running" and (current.get("info") or {}).get("name") == "rmo",
                startup=startup.get("startup_app") == "rmo", ready=b.get("ready") is True,
                hardware=daemon.get("simulation_enabled") is False and daemon.get("mockup_sim_enabled") is False,
                no_errors=all("error" in d and not d["error"] for d in (daemon, current, b)),
                control_errors_zero=counters.get("nb_error") == 0,
                media_configured=daemon.get("no_media") is False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--status", action="store_true", help="also read three local status snapshots")
    options = parser.parse_args()
    info = candidate()
    print(json.dumps(info, sort_keys=True))
    ok = info["venv"] and info["sound_helper"] and info["sdk"] == EXPECTED and sys.version_info[:2] == (3, 12)
    if options.status:
        for i in range(3):
            if i:
                time.sleep(2)
            try:
                checks = health()
            except (OSError, http.client.HTTPException, AttributeError, ValueError, TypeError) as error:
                print("incomplete", type(error).__name__)
                return 1
            print(json.dumps(checks, sort_keys=True))
            ok &= all(checks.values())
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
