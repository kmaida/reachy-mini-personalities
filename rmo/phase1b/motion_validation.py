"""Offline, deterministic motion audit. Run with -m phase1b.motion_validation."""
import hashlib
import json
import math
import os
import time
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from importlib.metadata import version
from importlib.resources import files
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from reachy_mini.kinematics.analytical_kinematics import AnalyticalKinematics
from scipy.spatial.transform import Rotation

from rmo_chat import motion as m, moves, social

HZ = m.RATE_HZ
EXCLUDED = set("""chin_lead head_tilt_roll polyrhythm_combo groovy_sway_and_roll neck_recoil
                  sharp_side_tilt simple_nod pendulum_swing chicken_peck dance3""".split())
JOINTS = ['yaw_body'] + [f'stewart_{i}' for i in range(1, 7)] + ['right_antenna', 'left_antenna']
URDF = files('reachy_mini') / 'descriptions/reachy_mini/urdf/robot.urdf'
MODEL = ET.fromstring(URDF.read_bytes())
LOW, HIGH, SPEED = np.array([[float(MODEL.find(f"joint[@name='{j}']/limit").get(k))
                             for j in JOINTS] for k in ('lower', 'upper', 'velocity')])
IK = AnalyticalKinematics(automatic_body_yaw=False)
AUTO = AnalyticalKinematics(automatic_body_yaw=True)


def margin(head):
    pitch, down, forward = m.nod_of(head)
    return m.lip_limit(down, forward) - pitch


class Track:
    def __init__(self):
        self.pose = (np.eye(4), np.array([-.6, .6]), 0.)
        self.joints = np.r_[IK.ik(self.pose[0]), self.pose[1]]
        self.omega = None

    def tick(self, motion, want, ease, metrics):
        head, ant, yaw = self.pose
        self.pose = h, a, y = motion.step(self.pose, want, ease)
        assert np.isfinite(h).all() and np.isfinite(a).all() and math.isfinite(y)
        omega = Rotation.from_matrix(h[:3, :3] @ head[:3, :3].T).as_rotvec() * HZ
        step = np.linalg.norm(omega) / HZ
        antenna = np.abs(a - ant).max()
        body = abs(y - yaw)
        assert step <= m.MAX_HEAD_STEP + 1e-8 and antenna <= m.MAX_ANTENNA_STEP + 1e-8
        assert body <= m.MAX_YAW_STEP + 1e-8 and margin(want[0]) >= -1e-7
        translation = np.linalg.norm(h[:3, 3] - head[:3, 3]) * 1000
        metrics['translation_mm_tick'] = translation
        if motion.gentle:
            assert step <= math.radians(1.5) + 1e-7 and antenna <= .15 + 1e-7
            assert body <= math.radians(1.5) + 1e-7 and translation <= 1.000001
        metrics['head_deg_tick'] = math.degrees(step)
        metrics['antenna_rad_tick'] = antenna
        metrics['body_deg_tick'] = math.degrees(body)
        if self.omega is not None:
            metrics['head_deg_s2'] = math.degrees(np.linalg.norm(omega - self.omega) * HZ)
        self.omega = omega
        metrics['min_lip_deg'] = margin(h)
        metrics['min_outward_rad'] = min(-a[0], a[1])
        # Both tips leaning inward together is distinct from one antenna tilting.
        metrics['paired_inward_rad'] = min(a[0], -a[1])
        flags = set()
        if metrics['min_lip_deg'] < -1e-7:
            flags.add('lip')
        if metrics['paired_inward_rad'] >= .5:
            flags.add('paired_inward')
        try:
            auto = AUTO.ik(h, float(y))
            if not np.isfinite(auto).all():
                flags.add('auto_nonfinite')
            elif abs(auto[0] - y) > 1e-7:
                flags.add('auto_yaw_change')
        except (ValueError, RuntimeError):
            flags.add('auto_exception')
        try:
            q = np.r_[IK.ik(h, float(y)), a]
        except (ValueError, RuntimeError):
            self.joints = None
            return flags | {'ik_exception'}
        if not np.isfinite(q).all():
            self.joints = None
            return flags | {'ik_nonfinite'}
        metrics['min_joint_margin_rad'] = min((q - LOW).min(), (HIGH - q).min())
        if metrics['min_joint_margin_rad'] < -1e-7:
            flags.add('position')
        if self.joints is not None:
            rates = np.abs(q - self.joints) * HZ
            for group, sl in [('platform', slice(0, 7)), ('antenna', slice(7, 9))]:
                metrics[group + '_rad_s'] = rates[sl].max()
                if (rates[sl] > SPEED[sl] + 1e-7).any():
                    flags.add(group + '_speed')
        self.joints = q
        return flags


class Audit:
    def __init__(self):
        self.extrema = defaultdict(dict)
        self.counts = Counter()
        self.warnings = defaultdict(Counter)
        self.first = {}

    def sample(self, name, label, frame, values):
        for key, value in values.items():
            old = self.extrema[name].get(key)
            if old is None or (value < old[0] if key.startswith('min_') else value > old[0]):
                self.extrema[name][key] = [float(value), label, frame]

    def run(self, label, frames, events, protected=()):
        clock = SimpleNamespace(monotonic=lambda: now)
        with patch.object(m, 'time', clock):
            now = 100.
            pair = []
            for mode in ('off', 'on', 'gentle'):
                with patch.dict(os.environ, RMO_SOCIAL='1', RMO_EXPRESSION=str(int(mode != 'off'))):
                    state = social.Social.configured()
                state.clock = clock.monotonic
                state.clear()
                beat = SimpleNamespace(locked=False, found_at=100., bpm=128., period=60/128,
                                       at=lambda t: (t - 100) * 128 / 60, stop=lambda: None)
                motion = m.Motion(None, face_voices=False, follow_faces=False, dance=m.DanceAlong(beat),
                                  gentle=mode == 'gentle')
                motion.listen()
                pair.append((mode, motion, state, Track()))
            for frame in range(frames):
                now = 100 + frame / HZ
                if frame % 100 == 0:
                    time.sleep(.025)
                flags, targets = [], []
                for mode, motion, state, track in pair:
                    if frame in events:
                        events[frame](motion, state, now)
                    want, ease = motion._want(now)
                    targets.append((want, ease))
                    if want is None:
                        assert motion.state == m.STILL and motion._expression is None
                        continue
                    metrics = {}
                    flags.append(track.tick(motion, want, ease, metrics))
                    self.sample(mode, label, frame, metrics)
                    for warning in flags[-1]:
                        self.warnings[mode + '_' + warning][label] += 1
                        self.first.setdefault(mode + '_' + warning, [label, frame])
                (a, ea), (b, eb), (g, _) = targets
                assert (g is None) == (a is None)
                motion = pair[1][1]
                assert ea == eb and (a is None) == (b is None)
                if a is None:
                    self.counts['still'] += 1
                    continue
                self.counts['paired_ticks'] += 1
                for warning in flags[1] - flags[0]:
                    self.warnings['on_only_' + warning][label] += 1
                    self.first.setdefault('on_only_' + warning, [label, frame])
                for warning in flags[0] - flags[1]:
                    self.warnings['off_only_' + warning][label] += 1
                    self.first.setdefault('off_only_' + warning, [label, frame])
                assert a[2] == b[2]
                if motion._move or motion._dancing or motion.state == m.LOOKING or frame in protected:
                    assert all(np.array_equal(x, y) for x, y in zip(a, b))
                    self.counts['priority_equal'] += 1
                elif (motion.ready and motion.state == m.LISTENING) or motion.state == m.THINKING:
                    assert np.array_equal(a[1], b[1])
                    self.counts['signal_equal'] += 1
                h0, a0, _ = pair[0][-1].pose
                h1, a1, _ = pair[1][-1].pose
                self.sample('difference', label, frame, {
                    'head_deg': math.degrees(m.angle_between(h0, h1)),
                    'antenna_rad': np.abs(a1-a0).max()})
                if not np.array_equal(a[0], b[0]):
                    self.counts['different_head_targets'] += 1

    def result(self):
        return dict(counts=self.counts, warnings=self.warnings, first_warning=self.first, extrema=self.extrema)


def feel(tag):
    def apply(motion, state, now):
        state.feel(tag)
        motion.expression(*state.affect())
    return apply


def main():
    if not __debug__:
        raise RuntimeError('Assertions are required for the motion checks')
    options = [o for _, choices in moves.TAGS.values() for o in choices]
    names = {n for o in options for n in moves._names(o)}
    assert not names & EXCLUDED
    data = moves._recordings(names)
    assert names == set(data), sorted(names - set(data))
    library = moves.Moves(data)
    assert len(options) == sum(map(len, library._options.values()))
    result = dict(sdk=version('reachy-mini'), hz=HZ, recordings=len(names), options=len(options),
                  cache_sha256=hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest(),
                  urdf_sha256=hashlib.sha256(URDF.read_bytes()).hexdigest())
    gestures = Audit()
    for tag, choices in library._options.items():
        for label, move in choices:
            def play(motion, state, now):
                motion._queued = (move, now + .1)
                feel(tag)(motion, state, now)
            gestures.run(label, 100 + math.ceil(move.duration * HZ),
                         {0: lambda x, *_: x.set(m.SPEAKING), 10: feel('excited'), 30: play})
    result['gestures'] = gestures.result()

    procedural = Audit()
    for state in (m.IDLE, m.READY, m.THINKING, m.SPEAKING):
        def setup(x, *_):
            if state == m.READY:
                x.listen(math.inf)
            elif state != m.IDLE:
                x.set(state)
        events = {i*60+1: feel(tag) for i, tag in enumerate(social._TONE)}
        events[0] = setup
        procedural.run(state, 60*len(social._TONE)+420, events,
                       range(60*len(social._TONE)+342, 60*len(social._TONE)+420))
    result['tones'] = procedural.result()

    stress = Audit()
    def corner(x, s, now):
        if s.expressive:
            x.expression(energy, warmth)
    for energy in (-1, 1):
        for warmth in (-1, 1):
            events = {i: corner for i in range(0, 1600, 120)}
            events.update({1: lambda x, *_: x.set(m.SPEAKING),
                           2: lambda x, *_: setattr(x, '_face_target', m.FACE_MAX),
                           400: lambda x, *_: x.listen(math.inf),
                           500: lambda x, *_: setattr(x, '_face_target', -m.FACE_MAX),
                           800: lambda x, *_: x.set(m.THINKING), 1201: lambda x, *_: x.listen()})
            stress.run(f'{energy},{warmth}', 1600, events)
    result['corners'] = stress.result()

    switches = Audit()
    for tag in ('excited', 'sad', 'love'):
        def switch(x, s, t):
            x.set(m.THINKING if x.state == m.SPEAKING else m.SPEAKING)
            feel(tag)(x, s, t)
        switches.run(tag, 31 * 64, {i: switch for i in range(0, 31 * 64, 31)})
    result['switches'] = switches.result()

    priority = Audit()
    def interrupt(x, *_):
        x.cancel()
        assert not (x._expression or x._queued or x._move)
    def quiet(x, *_):
        x.restrained(True)
        x.expression(1, 1)
        assert not (x._expression or x._queued or x._move or x._dancing or x.notice_until)
    priority.run('handoffs', 2500, {
        0: feel('excited'), 20: lambda x, s, t: setattr(x, 'notice_until', t + .6),
        60: lambda x, *_: x.set(m.LOOKING), 100: lambda x, *_: x.listen(),
        110: lambda x, *_: setattr(x.dance, 'on', True),
        130: lambda x, *_: setattr(x.dance.beat, 'locked', True),
        **{i: feel('sad') for i in range(150, 1700, 200)},
        1700: lambda x, *_: x.dance.stop(), 1701: feel('happy'),
        1720: lambda x, s, t: setattr(x, '_queued', (library._options['happy'][0][1], t)),
        1740: interrupt, 1760: feel('love'), 1780: lambda x, *_: x.set(m.STILL),
        1800: lambda x, *_: x.listen(), 1820: feel('happy'),
        1840: lambda x, *_: setattr(x.dance, 'on', True), 1850: quiet,
    }, set(range(20, 50)) | set(range(1740, 1760)) | set(range(1850, 2500)))
    result['priority'] = priority.result()
    result['gentle_warning_ticks_by_type'] = dict(sum(
        (Counter({k: sum(v.values()) for k, v in run['warnings'].items() if k.startswith('gentle_')})
         for run in result.values() if isinstance(run, dict)), Counter()))
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
