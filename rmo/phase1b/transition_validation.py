"""Rehearse combined turns, beats, expression, recordings and cancellations offline."""
import json
import math
import random
from collections import Counter
from types import SimpleNamespace
from unittest.mock import patch

from .motion_validation import HZ, Audit, Track, m, moves, time

SEED = 16122026


def rehearse():
    rng = random.Random(SEED)
    audit, track = Audit(), Track()
    library = moves.Moves()
    options = [choice for group in library._options.values() for choice in group]
    assert len(options) == 53
    counts, warnings = Counter(), Counter()
    tick = 0
    clock = SimpleNamespace(monotonic=lambda: 100. + tick / HZ)
    beat = SimpleNamespace(locked=True, found_at=100., bpm=120, period=.5,
                           at=lambda t: (t - 100) / beat.period, stop=lambda: None)
    with patch.object(m, "time", clock):
        body = m.Motion(None, face_voices=False, follow_faces=False,
                        dance=m.DanceAlong(beat), gentle=True)
        body.listen()
        for repetition in range(4):
            rng.shuffle(options)
            for label, move in options:
                body.restrained(False)
                body.set(m.SPEAKING)
                body.expression(rng.uniform(-1, 1), rng.uniform(-1, 1))
                body._queued = (move, clock.monotonic())
                counts["recording_or_look"] += 1
                duration = math.ceil(move.duration * HZ)
                cut = duration if repetition < 2 else rng.randrange(1, duration)
                for frame in range(cut + 48):
                    if frame % 40 == 0:
                        body._face_target = m.FACE_MAX * rng.choice((-1, 1))
                        body._voice_at = clock.monotonic()
                        counts["direction_targets"] += 1
                    if frame == cut:
                        body.cancel()
                        if cut < duration:
                            counts["interrupted"] += 1
                        follow = rng.choice(("quiet", "beat", "thinking", "ready", "camera"))
                        counts[follow] += 1
                        body.listen(math.inf if follow == "ready" else 0.)
                        if follow == "quiet":
                            body.restrained(True)
                        elif follow == "beat":
                            beat.bpm = rng.choice((70, 110, 140, 170))
                            beat.period = 60 / beat.bpm
                            beat.found_at = clock.monotonic()
                            body.dance.on = True
                        elif follow == "thinking":
                            body.set(m.THINKING)
                        elif follow == "camera":
                            body.set(m.LOOKING)
                    metrics = {}
                    want, ease = body._want(clock.monotonic())
                    flags = track.tick(body, want, ease, metrics)
                    audit.sample("gentle", label, tick, metrics)
                    warnings.update(flags)
                    tick += 1
                    if tick % 100 == 0:
                        time.sleep(.02)
                body.dance.stop()
    return dict(seed=SEED, ticks=tick, counts=counts, warnings=warnings, extrema=audit.extrema["gentle"])


if __name__ == "__main__":
    result = rehearse()
    print(json.dumps(result, indent=2, sort_keys=True))
    if result["warnings"]:
        raise SystemExit(1)
