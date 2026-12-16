"""Offline cue and trajectory checks, including the app loop with simulated SDK ticks."""
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np
from scipy.spatial.transform import Rotation

import test_voice_lessons as voice
import test_beat
import test_app_updates
from test_imitation_engine import clip, sample, pulse
from rmo_chat import movement_cues as cues, teach
from rmo_chat.imitation_engine import Store, observe, compile_move, retime
from rmo_chat.voice_lessons import VoiceLessons, words


def dance(t):
    return dict(angle=.18*pulse(t, .65, 1.8), y=.17*pulse(t, 1.6, 1.9),
                x=.18*pulse(t, 3.3, 1.8))


def recording():
    return observe(clip(dance, 6), combined=True)


class Combined(unittest.TestCase):
    def test_mirror_and_gentle_bounds_at_50_hz(self):
        curve = recording()
        self.assertEqual(curve.axes, {"tilt", "nod", "shake"})
        move = compile_move(curve, replay=True)
        samples = [move.evaluate(i/50) for i in range(round(curve.duration*50) + 1)]
        heads, antennas, body = map(np.array, zip(*samples))
        angles = Rotation.from_matrix(heads[:, :3, :3]).as_rotvec(degrees=True)
        self.assertGreater(angles[:, 0].max(), 5)
        self.assertGreater(angles[:, 1].max(), 5)
        self.assertLess(angles[:, 2].min(), -5)
        self.assertLess(angles[:, 0].argmax(), angles[:, 1].argmax())
        self.assertTrue(np.any((angles[:, 0] > 2) & (angles[:, 1] > 2)))
        self.assertLessEqual(np.linalg.norm(angles, axis=1).max(), 7.00001)
        np.testing.assert_allclose(angles[[0, -1]], 0, atol=1e-9)
        self.assertLess(np.linalg.norm(np.diff(angles, axis=0), axis=1).max()*50, 13)
        self.assertLess(np.linalg.norm(np.diff(angles, 2, axis=0), axis=1).max()*2500, 650)
        self.assertLess(abs(np.diff(body)).max(), np.radians(1.5))
        self.assertGreater(abs(body).max(), .025)
        self.assertGreater(np.ptp(antennas[:, 0]), .12)
        self.assertLess(abs(np.diff(antennas, axis=0)).max(), .15)
        teach.draw(Mock(), curve, move, 1.)

    def test_five_beats_keep_direction_and_order_under_retiming(self):
        def combo(t):
            return dict(angle=.18*(pulse(t, .6, .9) - pulse(t, 3.3, .9)),
                        y=.18*(pulse(t, 1.5, .9) + pulse(t, 2.4, .9)),
                        x=.18*pulse(t, 4.2, .9))
        curve = observe(clip(combo, 6)[:59], combined=True)
        self.assertTrue(9 < curve.duration <= 15)
        move = compile_move(curve, replay=True)
        values = np.array([move.degrees(t * curve.duration/5.8) for t in (1.05, 1.95, 2.85, 3.75, 4.65)])
        self.assertTrue((values[[0, 1, 2, 3, 4], [2, 1, 1, 2, 0]] * [1, 1, 1, -1, -1] > 5).all())
        self.assertRaises(ValueError, retime, curve, 15.1)

    def test_combined_and_existing_entries_round_trip(self):
        path = Path(self.enterContext(TemporaryDirectory())) / "moves.json"
        old = Store(path).save("Nod", teach.example("nod"))
        new = Store(path).save("Dance", recording())
        self.assertEqual(Store(path).list(), [old, new])

    def test_bad_combination_or_unsafe_rate_rejected(self):
        c = recording()
        for row in ((1, 1), (0, True, 0), (float("nan"), 0, 0), (0, 2, 0)):
            with self.assertRaises(ValueError):
                compile_move(replace(c, shape=c.shape[:12] + (row,) + c.shape[13:]))
        with self.assertRaises(ValueError):
            compile_move(replace(c, shape=((1., 0., 0.),) + c.shape[1:]))
        with self.assertRaises(ValueError):
            compile_move(replace(c, duration=3.), replay=True)

    def test_drift_noise_and_failed_tracking(self):
        seq = clip(lambda t: dict(y=.18*pulse(t), angle=.02*pulse(t)))
        self.assertEqual(observe(seq, combined=True).gesture, "nod")
        bad = clip(dance, 6)
        bad[21][1].append(sample())
        self.assertRaises(ValueError, observe, bad, combined=True)


class Rules(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(TemporaryDirectory())
        self.service = Mock(store=Store(Path(tmp) / "moves.json"), allowed={"nod", "tilt", "shake"})
        self.entry = self.service.store.save("Josh Shuffle", recording())
        self.v = VoiceLessons(self.service)
        self.out = []

    def ask(self, line, addressed=True):
        command = self.v.command(line, addressed)
        self.assertIsNotNone(command, line)
        self.v.handle(command, self.out.append, lambda: False, Mock())

    def bind(self, trigger):
        self.ask("Armo, " + trigger + ", do the Josh Shuffle.")
        self.assertIn("yes, save it", self.out[-1])
        self.ask("Yes, save it", False)
        self.assertIn("automatically", self.out[-1])

    def test_teaching_examples_and_restart(self):
        for trigger in ("Whenever I say touchdown", "When Josh gets home", "When you hear music",
                        "When you're excited", "Every morning at eight", "When you tell a joke",
                        "When I win trivia"):
            self.bind(trigger)
        v = VoiceLessons(self.service)
        self.assertEqual(v.cues.rules, self.v.cues.rules)
        self.assertEqual(len(v.cues.rules), 7)
        self.assertEqual(v.cues.path.stat().st_mode & 0o777, 0o600)
        self.assertIsNone(v.command("I said touchdown", False))
        self.assertIsNone(v.command("Don't do touchdown", True))
        self.assertEqual(v.command("Touchdown!", False)[0], "automatic")
        self.ask("Armo, list cues")
        self.assertIn("touchdown", self.out[-1])
        self.ask("Armo, list moves")
        self.assertIn("Josh Shuffle", self.out[-1])

    def test_confirmation_cancel_expiry_and_revision(self):
        setup = "Armo, do the Josh Shuffle when I say touchdown"
        self.ask(setup)
        self.assertIsNone(self.v.command("yes", False))
        self.assertIsNone(self.v.command("replay it", False))
        self.ask("cancel", False)
        self.ask(setup)
        confirm = self.v.command("yes save it", False)
        self.v.expires = 0
        self.v.handle(confirm, self.out.append, lambda: False, Mock())
        self.ask(setup)
        self.service.store.save("Josh Shuffle", self.entry.curve, replace_id=self.entry.id, revision=1)
        self.ask("yes save it", False)
        self.assertFalse(self.v.cues.rules)
        self.service.perform.assert_not_called()

    def test_wrong_axis_and_invalid_commands(self):
        self.service.allowed.remove("shake")
        self.ask("Armo when I say touchdown do Josh Shuffle")
        self.assertIn("off", self.out[-1])
        for phrase in ("stop", "yes", "cancel it", "dont move", "go to sleep"):
            with self.assertRaises(ValueError):
                cues.cue_name("when i say " + phrase)
        for q in ("When did you do that?", "Do you know when I get home?", "When I say hi what do you think?",
                  "How do you dance?", "Don't dance", "Do you remember my dance?"):
            self.assertIsNone(self.v.command(q, True), q)
        self.assertIsNone(self.v.command("when I say touchdown do Josh Shuffle", False))

    def test_remove_clear_delete(self):
        self.bind("When I say touchdown")
        self.ask("Armo, forget the cue touchdown")
        self.ask("yes remove it", False)
        self.assertFalse(self.v.cues.rules)
        self.bind("When you hear music")
        self.ask("Armo, disable automatic replay")
        self.ask("Yes clear it", False)
        self.assertFalse(VoiceLessons(self.service).cues.rules)
        self.bind("When you hear music")
        self.ask("Armo delete the dance Josh Shuffle")
        self.ask("yes delete it", False)
        self.assertFalse(VoiceLessons(self.service).cues.rules)
        self.assertFalse(self.service.store.list())

    def test_corrupt_file_fails_closed_without_breaking_manual_replay(self):
        self.v.cues.path.write_text("{")
        with self.assertLogs("rmo.cues", level="WARNING"):
            self.v = VoiceLessons(self.service)
        self.assertFalse(self.v.cues.rules)
        self.ask("Armo replay Josh Shuffle")
        self.ask("yes replay it", False)
        self.service.perform.assert_called_once()

    def test_music_and_faces_need_edges(self):
        self.bind("When you hear music")
        self.bind("When Josh gets home")
        c = self.v.cues
        dance_player = Mock(on=False)
        dance_player.beat.locked = False
        faces = Mock()
        faces.see.return_value = [SimpleNamespace(name="Josh")]
        with patch.object(cues.time, "monotonic") as now:
            for t in (100, 104, 151):
                now.return_value = t
                c.idle(lambda: False, Mock(), faces, dance_player)
            self.assertEqual(self.service.perform.call_count, 1)
            dance_player.beat.locked = True
            for t in (155, 205):
                now.return_value = t
                c.idle(lambda: False, Mock(), faces, dance_player)
            self.assertEqual(self.service.perform.call_count, 2)
            faces.see.return_value = []
            now.return_value = 270
            c.idle(lambda: False, Mock(), faces, dance_player)
            faces.see.return_value = [SimpleNamespace(name="Josh")]
            for t in (274, 278):
                now.return_value = t
                c.idle(lambda: False, Mock(), faces, dance_player)
            self.assertEqual(self.service.perform.call_count, 3)

    def test_actual_beat_tracker_only_fires_for_music(self):
        from rmo_chat.dance import DanceAlong
        from rmo_chat.beat import RATE
        self.bind("when you hear music")
        player = DanceAlong()
        audio = np.concatenate([test_beat.talking(12), test_beat.clicks(120, 18)[0]])
        step = RATE // 2
        with patch.object(cues.time, "monotonic") as now:
            for i in range(0, len(audio), step):
                now.return_value = 100 + i/RATE
                player.heard(audio[i:i+step], now.return_value)
                self.v.cues.idle(lambda: False, None, None, player)
                if i < 12*RATE:
                    self.service.perform.assert_not_called()
        self.service.perform.assert_called_once()
        self.assertFalse(player.on)

    def test_joke_marker_in_real_stream_never_speaks_or_sends_cue_details(self):
        self.bind("when you tell a joke")
        h = test_app_updates.Updates()
        self.addCleanup(h.doCleanups)
        h.setUp()
        h.app._movement_cues = self.v.cues
        h.h.claude.replies.append("Why was the computer cold? [joke] It left its windows open!")
        h.respond()
        self.assertEqual(self.v.cues.events[0][0], cues.JOKE)
        self.assertNotIn("Josh Shuffle", str(h.h.claude.sent))
        self.assertNotIn("[joke]", str(h.h.brain.history))
        body = Mock(idle=True)
        self.v.cues.react(body, lambda: True, 99.)
        self.service.perform.assert_not_called()
        self.v.cues.react(body, lambda: False, 99.)
        body.listen.assert_called_with(99.)
        self.service.perform.assert_called_once()
        self.assertFalse(self.v.cues.events)
        h.respond()
        self.assertFalse(self.v.cues.events)

    def test_rebind_requires_consent_and_keeps_old_rule_on_write_failure(self):
        self.bind("when I say touchdown")
        self.service.store.save("New", retime(teach.example("nod"), 6.))
        self.ask("Armo, when I say touchdown do New")
        self.assertIn("replace", self.out[-1])
        with patch("os.replace", side_effect=OSError):
            self.ask("yes save it", False)
        key = cues.PHRASE + "touchdown"
        self.assertEqual(self.v.cues.rules[key].name, self.entry.name)
        self.assertEqual(cues.Cues(self.service).rules, self.v.cues.rules)
        self.ask("Armo, when I say touchdown do New")
        self.ask("yes save it", False)
        self.assertEqual(cues.Cues(self.service).rules[key].name, "New")

    def test_daily_once_even_after_restart(self):
        self.bind("Every morning at eight")
        for phrase, expected in [("every day at 8:30 PM", "20:30"), ("every day at 12 am", "00:00"),
                                 ("every day at 12 pm", "12:00")]:
            self.assertEqual(cues.cue_name(words(phrase)), cues.DAILY + expected)
        with patch.object(cues, "datetime") as clock:
            for day in (16, 16, 17):
                clock.now.return_value = datetime(2026, 12, day, 8)
                c = cues.Cues(self.service)
                c.idle(lambda: True, None, None, None)
                c.idle(lambda: False, None, None, None)
        self.assertEqual(self.service.perform.call_count, 2)

    def test_events_use_only_bound_reactions_and_expire(self):
        for key in (cues.JOKE, cues.WIN, cues.FEEL + "excited"):
            self.bind(key)
        c = self.v.cues
        def speech(text, move=None):
            return [SimpleNamespace(line=SimpleNamespace(text=text, move=move))]
        c.after_reply(speech("You win!"), False)
        self.assertFalse(c.events)
        c.after_reply(speech("You win!"), True)
        self.assertEqual(c.events[0][0], cues.WIN)
        c.after_reply(speech("Knock knock!"), False, joke=True)
        self.assertEqual(c.events[0][0], cues.JOKE)
        c.after_reply(speech("Hooray!", "excited"), False)
        self.assertEqual(c.events[0][0], cues.FEEL + "excited")
        with patch.object(cues.time, "monotonic", return_value=1e12):
            c.react(Mock(idle=True), lambda: False, 0.)
        self.service.perform.assert_not_called()


class HouseholdDance(unittest.TestCase):
    setUp = voice.Household.setUp
    run_lines = voice.Household.run_lines

    def test_hands_free_dance_then_phrase_after_restart(self):
        f = self.f
        f.camera.teaching_frame.side_effect = [(100+i/10, np.full((300, 300, 3), 120+i, np.uint8))
                                              for i in range(59)]
        f.detector.detect.side_effect = [[sample(span=16, center=(50, 50), **dance(i/10))] for i in range(59)]
        self.run_lines("Armo, I want to teach you a dance", "Save it as Josh Shuffle",
                       "Whenever I say touchdown, do it", "Yes save it")
        self.assertEqual(f.camera.teaching_frame.call_count, 59)
        self.assertEqual(f.service.store.list()[0].curve.gesture, "dance")
        self.assertTrue(all(np.array_equal(h, np.eye(4)) for h, _, _ in f.mini.commands))
        self.stop.clear()
        self.run_lines("That's a touchdown", "Touchdown!", "Touchdown!")
        self.assertTrue(any(abs(y) > .02 for _, _, y in f.mini.commands))
        self.assertLess(f.t, 117)
        self.assertTrue(f.body.idle)
        np.testing.assert_allclose(f.mini.pose[0], np.eye(4))

    def test_stale_rule_never_follows_a_replacement(self):
        f = self.f
        entry = f.service.store.save("Victory", retime(teach.example("nod"), 6.))
        cues.Cues(f.service).bind(cues.PHRASE + "touchdown", entry)
        f.service.store.save("Victory", recording(), replace_id=entry.id, revision=1)
        self.run_lines("Touchdown!")
        self.assertFalse(f.mini.commands)


    def test_automatic_dance_yields_to_speech(self):
        f = self.f
        entry = f.service.store.save("Victory", recording())
        cues.Cues(f.service).bind(cues.PHRASE + "touchdown", entry)
        def interrupt(*args):
            result = f.advance(*args)
            if f.t > 102.:
                self.listener.busy = True
            return result
        with patch.object(voice.ipc.select, "select", side_effect=interrupt):
            self.run_lines("Touchdown!")
        self.assertTrue(40 < len(f.mini.commands) < 110)
        self.assertIsNone(f.body._lesson)
        self.assertTrue(f.body.idle)

    def test_no_automatic_motion_in_quiet_or_during_game(self):
        f = self.f
        entry = f.service.store.save("Victory", recording())
        cues.Cues(f.service).bind(cues.PHRASE + "touchdown", entry)
        self.brain.social.silent = True
        self.run_lines("Touchdown!")
        self.stop.clear()
        self.brain.social.silent = False
        self.brain.guessing = True
        self.run_lines("Touchdown!")
        self.assertFalse(f.mini.commands)
