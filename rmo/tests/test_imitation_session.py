"""No hardware or live app. Synthetic SDK buffers and owner-local test sockets."""
import json
import os
from pathlib import Path
from types import SimpleNamespace
import socket
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

import numpy as np

from rmo_chat import imitation as ipc, teach
from rmo_chat.camera import Camera
from rmo_chat.imitation_engine import compile_move, observe, retime, Store
from rmo_chat.imitation_motion import neutral
from rmo_chat.motion import Motion, STILL, THINKING
from test_imitation_engine import clip, sample


class Library(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.store = Store(Path(directory) / 'examples.json')
        self.r = teach.Review(self.store)

    def test_save_replace_edit_repreview_delete(self):
        r = self.r
        r.stage(retime(teach.example("nod"), 6.))
        with self.assertRaises(ValueError):
            r.save("Nod")
        r.previewed()
        r.save("Nod")
        key = r.entry.id
        with self.assertRaises(ValueError):
            r.replay()
        r.previewed()
        req = r.replay()
        self.assertEqual(req['digest'], ipc.fingerprint(self.store.get(key)))
        self.assertNotIn("Nod", str(req))
        self.assertNotIn("shape", str(req))
        with self.assertRaises(ValueError):
            r.replay()
        r.stage(retime(r.curve, 5.), r.entry)
        r.previewed()
        with self.assertRaises(ValueError):
            r.replay()
        with self.assertRaises(ValueError):
            r.save("Renamed")
        r.save("Renamed", confirmed=True)
        self.assertEqual(r.entry.revision, 2)
        self.assertNotEqual(req['digest'], ipc.fingerprint(r.entry))
        r.stage(teach.example('shake'), r.entry)
        r.previewed()
        r.save("New", confirmed=True)
        r.select(key)
        self.assertEqual(r.curve.gesture, 'shake')
        r.delete()
        self.assertFalse(self.store.list())
        self.assertIsNone(r.approved)

    def test_discard_timeout_and_other_writer(self):
        r = self.r
        r.stage(teach.example("tilt"))
        r.previewed()
        r.discard()
        self.assertFalse(self.store.path.exists())
        entry = self.store.save("Tilt", teach.example("tilt"))
        r.select(entry.id)
        r.previewed()
        r.expiry = 0
        with self.assertRaises(ValueError):
            r.replay()
        r.select(entry.id)
        r.previewed()
        self.store.delete(entry.id, entry.revision)
        with self.assertRaises(ValueError):
            r.replay()

    def test_minimum_travel_and_retiming_hint(self):
        for tag in ("nod", "tilt", "shake"):
            original = teach.example(tag)
            move = compile_move(original)
            self.assertIn("Retime", move.retime_hint)
            seconds = float(move.retime_hint.split()[4])
            revised = retime(original, seconds)
            self.assertEqual(revised.shape, original.shape)
            move = compile_move(revised, replay=True)
            self.assertFalse(move.retime_hint)
            angles = [move.degrees(t) for t in np.arange(0., seconds, .02)]
            self.assertGreaterEqual(np.ptp(angles), 13.95 if tag == "shake" else 6.98)
            self.assertLessEqual(max(abs(np.diff(angles))) * 2500, 650)
            self.assertEqual(retime(original, 9.).duration, 9.)

    def test_preview_all_axes(self):
        for tag in ("nod", "shake", "tilt"):
            c = teach.example(tag)
            canvas = Mock()
            for t in (0, 1.2, 2.7, 4.):
                teach.draw(canvas, c, compile_move(c), t)
            self.assertEqual(canvas.create_polygon.call_count, 4)
            self.assertEqual(canvas.create_oval.call_count, 16)
            self.assertGreater(canvas.create_line.call_count, 12)

    def test_no_access_in_demo(self):
        desk = object.__new__(teach.Desk)
        desk.demo = True
        with patch.object(socket, 'socket') as client, self.assertRaises(ValueError):
            desk.request(dict(action='capture'))
        client.assert_not_called()


class Video(unittest.TestCase):
    def test_reader_stale_or_closed(self):
        camera = object.__new__(Camera)
        camera.is_open = True
        reader = Mock(resolution=(8, 4))
        camera.media = SimpleNamespace(camera=reader)
        buf = reader._appsink_video.try_pull_sample.return_value.get_buffer.return_value
        buf.pts = 1_000_000_000
        buf.get_size.return_value = 96
        buf.extract_dup.return_value = bytes(96)
        reader.pipeline.get_clock.return_value.get_time.return_value = 3_010_000_000
        reader.pipeline.get_base_time.return_value = 2_000_000_000
        stamp, image = camera.teaching_frame()
        self.assertEqual((stamp, image.shape), (1., (4, 8, 3)))
        buf.pts = 0
        with self.assertRaises(ValueError):
            camera.teaching_frame()
        camera.is_open = False
        with self.assertRaises(ValueError):
            camera.teaching_frame()
        reader.open.assert_not_called()
        self.assertEqual(reader._appsink_video.try_pull_sample.call_count, 2)

    def test_pixel_rescale_and_ambiguity(self):
        image = np.zeros((300, 300, 3), np.uint8)
        detector = Mock()
        face = sample(span=12, center=(40, 40))
        detector.detect.return_value = [face]
        found, = ipc.landmarks(detector, image)
        np.testing.assert_allclose(found.nose, face.nose * 3)
        self.assertFalse(hasattr(found, 'signature'))
        detector.detect.return_value = [face, sample()]
        with self.assertRaises(ValueError):
            ipc.landmarks(detector, image)

    def test_repeated_frame_or_skipped_timestamp(self):
        for frames in [[(0., 120), (.1, 120)], [(0., 120), (.25, 122)]]:
            camera = Mock()
            camera.teaching_frame.side_effect = [(t, np.full((300,300,3), v, np.uint8)) for t,v in frames]
            detector = Mock()
            detector.detect.return_value = [sample(span=15, center=(40, 40))]
            with self.assertRaises(ValueError):
                ipc.capture(camera, detector, lambda _: None)


class Mini:
    def __init__(self):
        self.pose = neutral()
        self.commands = []
        self.stops = 0

    def stop_head_tracking(self):
        self.stops += 1

    def get_current_head_pose(self):
        return self.pose[0]

    def get_current_joint_positions(self):
        return [self.pose[2]], self.pose[1]

    def set_target(self, *, head, antennas, body_yaw):
        self.pose = head, np.asarray(antennas), body_yaw
        self.commands.append(self.pose)


class Session(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory(dir='/tmp')))
        self.mini = Mini()
        self.body = Motion(self.mini, gentle=True, face_voices=False)
        self.body.listen()
        self.body._following = True
        self.camera = Mock(is_open=True)
        self.detector = Mock()
        self.service = ipc.Teaching(self.body, self.camera, self.detector, ['nod'], self.tmp)
        self.addCleanup(self.service.close)
        self.client = socket.socket(socket.AF_UNIX)
        self.addCleanup(self.client.close)
        self.client.settimeout(.5)
        self.client.connect(str(self.service.path))
        self.t = 100.
        self.frames = 0

    def advance(self, readers, _, __, timeout):
        if timeout:
            self.t += timeout
            body = self.body
            if body._lesson:
                body._lesson_tick(body._lesson, self.t, self.mini.pose)
        return [], [], []

    def run_request(self, req, busy=lambda:False):
        self.client.sendall(ipc.packet(at=self.t, **req))
        clock = lambda: self.t
        original = ipc.capture
        with patch.object(ipc, "select", SimpleNamespace(select=self.advance)), \
             patch.object(ipc, "time", SimpleNamespace(monotonic=clock)), \
             patch.object(ipc, 'capture', lambda *args: original(*args, clock=clock)):
            self.service.poll(busy)
        self.assertIsNone(self.body._lesson)
        with self.client.makefile('rb') as f:
            return [json.loads(row) for row in f]

    def replay(self, tag='nod'):
        entry = self.service.store.save("Sample", retime(teach.example(tag), 6.) if tag == "nod" else teach.example(tag))
        return dict(action='replay', id=entry.id, revision=entry.revision, digest=ipc.fingerprint(entry))

    def fake_camera(self):
        self.camera.teaching_frame.side_effect = [(t, np.full((300,300,3), 120+i, np.uint8))
                                                  for i, (t, _) in enumerate(clip(seconds=4))]
        self.detector.detect.side_effect = [[sample(span=16, center=(50,50), y=(faces[0].nose[1]-180)/75-.45)]
                                            for _, faces in clip(seconds=4)]

    def test_capture_releases_without_saving(self):
        self.fake_camera()
        result = self.run_request(dict(action='capture'))
        self.assertEqual(result[-1].get('state'), 'review', result[-1])
        self.assertEqual(result[-1]['curve']['gesture'], 'nod')
        self.assertEqual(self.camera.teaching_frame.call_count, 41)
        self.assertFalse(self.service.store.path.exists())
        self.assertEqual(self.mini.stops, 1)
        self.assertTrue(all(np.array_equal(h,np.eye(4)) for h,_,_ in self.mini.commands))

    def test_one_approved_move(self):
        result = self.run_request(self.replay())
        self.assertEqual([row['state'] for row in result], ['settling','playing','finished'])
        self.assertGreater(len(self.mini.commands), 200)
        self.assertTrue(any(abs(h[2,0]) > .06 for h, _, _ in self.mini.commands))
        np.testing.assert_allclose(self.mini.pose[0], np.eye(4))
        self.assertTrue(self.body.idle)
        self.camera.teaching_frame.assert_not_called()

    def test_fast_shake_needs_explicit_retiming_before_motion(self):
        self.service.allowed = {"shake"}
        result = self.run_request(self.replay("shake"))
        self.assertIn("Retime", result[-1]["error"])
        self.assertFalse(self.mini.commands)
        entry, = self.service.store.list()
        self.assertEqual(entry.curve.duration, 4.)
        compile_move(retime(entry.curve, 6.), replay=True)

    def test_unapproved_axis(self):
        result = self.run_request(self.replay('shake'))
        self.assertIn('error',result[-1])
        self.assertFalse(self.mini.commands)

    def test_deleted_before_replay(self):
        req = self.replay()
        self.service.store.delete(req['id'], req['revision'])
        self.assertIn('error',self.run_request(req)[-1])
        self.assertFalse(self.mini.commands)

    def test_deletion_during_replay(self):
        req = self.replay()
        def change():
            if self.t > 101.3 and self.service.store.list():
                self.service.store.delete(req['id'], req['revision'])
            return False
        self.assertIn('error',self.run_request(req, change)[-1])
        self.assertLess(len(self.mini.commands), 85)
        self.assertIsNone(self.body._queued)

    def test_interrupt_capture(self):
        self.fake_camera()
        self.assertIn('error',self.run_request(dict(action='capture'), lambda: self.t > 104.)[-1])
        self.assertLess(self.camera.teaching_frame.call_count, 10)
        self.assertFalse(self.service.store.path.exists())

    def test_busy_or_napping(self):
        self.assertIn('error',self.run_request(dict(action='capture'), lambda: True)[-1])
        self.assertFalse(self.mini.commands)
        self.camera.teaching_frame.assert_not_called()

    def test_disconnect(self):
        self.client.sendall(ipc.packet(at=time.monotonic(), action='capture'))
        self.client.close()
        self.service.poll(lambda: False)
        self.assertIsNone(self.body._lesson)
        self.assertFalse(self.mini.commands)

    def test_timeout(self):
        self.client.sendall(ipc.packet(at=time.monotonic()-5, action='capture'))
        self.service.poll(lambda:False)
        self.assertIn(b'error', self.client.recv(256))
        self.assertFalse(self.mini.commands)

    def test_single_owner(self):
        with self.assertRaises(OSError):
            ipc.Teaching(self.body, self.camera, self.detector, directory=self.tmp)

    def test_disabled_and_gentle_dependency(self):
        with patch.dict(os.environ, RMO_IMITATION="0"):
            self.assertIsNone(ipc.Teaching.configured(self.body, self.camera, None))
            os.environ["RMO_IMITATION"] = "1"
            self.body.gentle = False
            self.assertIsNone(ipc.Teaching.configured(self.body, self.camera, None))

    def test_stop_attention_and_restraint_preempt(self):
        for action in [lambda: self.body.attend(1.), lambda: self.body.restrained(True),
                       self.body.cancel, lambda: self.body.set(STILL), lambda: self.body.set(THINKING)]:
            self.body.restrained(False)
            self.body.listen()
            self.body._attend = None
            win = self.body.reserve_lesson(None, self.t)
            action()
            self.body._lesson_tick(win, self.t, self.mini.pose)
            self.assertTrue(win.cancelled)
            self.assertFalse(self.mini.commands)
            self.body.release_lesson(win)

    def test_motion_gap_and_camera_drift_abort(self):
        for gap, drift in [(.15, 0.), (.02, .02)]:
            win = self.body.reserve_lesson(None, self.t)
            self.body._lesson_tick(win, self.t, self.mini.pose)
            head, ant, yaw = self.mini.pose
            moved = head.copy()
            moved[0, 3] += drift
            self.mini.pose = moved, ant, yaw
            sent = len(self.mini.commands)
            self.body._lesson_tick(win, self.t + gap, self.mini.pose)
            self.assertTrue(win.cancelled)
            self.assertEqual(len(self.mini.commands), sent)
            self.body.release_lesson(win)

    def test_stop_between_compute_and_write(self):
        win = self.body.reserve_lesson(None, self.t)
        def interrupt(*args):
            self.body.cancel()
            return self.mini.pose
        with patch.object(win, 'step', side_effect=interrupt):
            self.body._lesson_tick(win, self.t, self.mini.pose)
        self.assertFalse(self.mini.commands)
        self.body.release_lesson(win)


    def test_partial_command_never_starts_a_lesson(self):
        self.client.sendall(b'{"action":"capture"}')
        self.service.poll(lambda: False)
        self.assertIn(b'error', self.client.recv(256))
        self.assertIsNone(self.body._lesson)

    def test_speech_preempts_before_next_app_poll(self):
        win = self.body.reserve_lesson(None, self.t)
        self.body.hearing = lambda: True
        self.body._lesson_tick(win, self.t, self.mini.pose)
        self.assertTrue(win.cancelled)
        self.assertFalse(self.mini.commands)
        self.body.release_lesson(win)

    def test_lesson_started_during_gesture_lookup(self):
        self.body.refined = True
        self.body.moves = Mock()

        def pick(tag):
            self.body.reserve_lesson(None, self.t)
            return tag, compile_move(teach.example('nod'))

        self.body.moves.pick.side_effect = pick
        self.body.play('yes')
        self.assertIsNone(self.body._queued)
        self.assertIsNone(self.body._sample)
        self.assertFalse(self.body.feedback())
        self.body.release_lesson(self.body._lesson)

    def test_final_write_failure_does_not_complete_replay(self):
        win = self.body.reserve_lesson(compile_move(teach.example('nod')), self.t)
        win.started = self.t - win.move.duration - .5
        self.mini.set_target = Mock(side_effect=OSError)
        with self.assertRaises(OSError):
            self.body._lesson_tick(win, self.t, self.mini.pose)
        self.assertFalse(win.finished)
        self.body.release_lesson(win)
        self.assertTrue(win.cancelled)

    def test_stuck_head_aborts_replay(self):
        win = self.body.reserve_lesson(compile_move(teach.example('nod')), self.t)
        win.started = self.t
        pose = self.mini.pose
        for i in range(100):
            self.mini.pose = neutral()
            pose = self.body._lesson_tick(win, self.t + i/50, pose)
            if win.cancelled:
                break
        self.assertTrue(win.cancelled)
        self.assertFalse(win.finished)
        self.body.release_lesson(win)


class Integration(unittest.TestCase):
    def test_default_household_studio_and_rollback(self):
        import test_household_launch
        with patch.dict(os.environ, RMO_GENTLE_MOTION="1"), patch.object(ipc.Teaching, "poll", autospec=True) as poll:
            os.environ.pop("RMO_IMITATION", None)
            os.environ.pop("RMO_IMITATION_REPLAY", None)
            observed = []

            def inspect(service, busy):
                observed.append((service.path.is_socket(), busy(), service.allowed))

            poll.side_effect = inspect
            launch = test_household_launch.Launch().launch
            launch(1, 1)
            self.assertEqual(observed, [(True, False, frozenset())])
            os.environ["RMO_IMITATION"] = "0"
            launch(1, 1)
            poll.assert_called_once()

    def test_unavailable_channel_and_cleanup_preserve_household(self):
        import test_household_launch
        with patch.object(ipc.Teaching, "configured") as init:
            init.side_effect = OSError("local channel unavailable")
            test_household_launch.Launch().launch(1, 1)
            init.side_effect = None
            init.return_value.close.side_effect = OSError("already closed")
            test_household_launch.Launch().launch(1, 1)
            init.return_value.close.assert_called_once()

    def test_enabled_launch_and_listener_failure(self):
        import test_household_launch
        for failure in (False, True):
            with patch.dict(os.environ, RMO_IMITATION="1"), patch.object(ipc.Teaching, "configured") as init:
                test_household_launch.Launch().launch(1, 1, failure=failure)
                init.assert_called_once()
                init.return_value.close.assert_called_once()

    def test_desktop_demo_preview_and_escape(self):
        from unittest.mock import MagicMock
        tk = MagicMock()
        with tempfile.TemporaryDirectory() as tmp, patch.dict("sys.modules", tkinter=tk), \
                patch.object(socket, "socket") as client:
            desk = teach.Desk(Mock(), Path(tmp), demo=True)
            try:
                self.assertEqual(len(desk.entries), 3)
                for label in desk.entries:
                    desk.choice.get.return_value = label
                    desk.select()
                    desk.tick()
                    self.assertIsNone(desk.review.approved)
                    desk.last_frame -= 1
                    desk.tick()
                    self.assertIsNone(desk.review.approved)
                    self.assertIsNone(desk.preview_start)
                    desk.preview()
                    with patch.object(teach, "time") as clock:
                        for frame in range(21):
                            clock.monotonic.return_value = desk.preview_start + frame * .2
                            desk.tick()
                    self.assertEqual(desk.review.approved, desk.review.curve)
                    desk.cancel()
                    self.assertIsNone(desk.review.curve)
                client.assert_not_called()
            finally:
                desk.close()
