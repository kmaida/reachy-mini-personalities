"""Synthetic turns, in-memory results and mocked network calls only."""

import json
import unittest
from unittest.mock import MagicMock, Mock, patch

import numpy as np
import test_thinking_sounds as interruptions
from test_hearing import line, reading
from test_timers import _App

from hearing_replay import replay
from rmo_chat.hearing import Hearing, HearingStats, Sound
from rmo_chat.listen import Listener, Written


class Counters(unittest.TestCase):
    def test_only_definite_comparisons_and_no_decision_change(self):
        hearing = Hearing()
        with patch.object(Listener, "_write_down", return_value=reading("Why are hats purple?", -.55)), \
                patch("rmo_chat.hearing.evidence") as apple:
            for opinion, apple.return_value, edited in [
                (None, Sound.SPEECH, True), (False, Sound.SPEECH, True),
                (True, Sound.SPEECH, True), (False, Sound.EVENT, False),
                (True, Sound.UNKNOWN, False), (None, Sound.UNKNOWN, True),
            ]:
                turn = line()
                turn.yamnet_background = opinion
                original = reading(score=-.81)
                self.assertEqual(hearing.review(turn, original, None) != original, edited)
        self.assertEqual(apple.call_count, 6)
        s = hearing.stats
        self.assertEqual((s.retries, s.higher_score, s.edits), (6, 6, 4))
        self.assertEqual((s.comparisons, s.disagreements), (3, 2))
        self.assertTrue(all(type(n) is int for n in vars(s).values()))

    def test_replay_uses_live_silence_and_confidence_checks(self):
        text = Written.from_segments([
            {"text": "ignored", "no_speech_prob": .99, "avg_logprob": -2.},
            {"text": "retained", "avg_logprob": -.5, "temperature": .2},
        ])
        self.assertEqual(text, "retained")
        self.assertEqual(text.score, -.5)
        self.assertTrue(text.failed)

    def test_no_voice_is_not_zero_latency(self):
        stats = HearingStats(turns=2, transcript_ms=1300)
        with self.assertLogs("rmo.hearing") as records:
            stats.report()
        self.assertIn("mean_transcript_ms=650 spoken=0 mean_first_voice_ms=NA", records.output[0])

    def test_replay_only_returns_totals(self):
        folder, clip = Mock(), Mock()
        folder.glob.return_value = [clip]
        clip.with_suffix.return_value.read_text.return_value = json.dumps(
            {"heard": "private input", "sound": "score -1.20", "over_rmo": True})
        data = MagicMock()
        data.getframerate.return_value = 16000
        data.getnchannels.return_value = 1
        data.getsampwidth.return_value = 2
        data.readframes.return_value = np.zeros(16000, dtype="<i2").tobytes()
        with patch("hearing_replay.wave.open") as opened, \
                patch("hearing_replay.decode", return_value=reading("private alternative", -.5)):
            opened.return_value.__enter__.return_value = data
            result = replay(folder, MagicMock())
            opened.assert_called_once_with(str(clip), "rb")
            clip.with_suffix.return_value.read_text.return_value = json.dumps(
                {"heard": "private input", "sound": "score -0.10 score -1.50", "over_rmo": True})
            ambiguous = replay(folder, MagicMock())
            self.assertTrue(all(v["comparable"] == 0 and v["higher_score"] == 0 for v in ambiguous.values()))
        self.assertEqual(len(result), 4)
        self.assertNotIn("private", json.dumps(result))
        self.assertTrue(all(v["higher_score"] == 1 and v["eligible_edits"] == 0 for v in result.values()))


class InConversation(_App):
    def test_closed_gate_contributes_nothing(self):
        with patch.object(HearingStats, "report") as report:
            self.run_app(40, [(25, "Private side conversation.")], [])
        report.assert_not_called()
        self.assertFalse(self.claude.sent)

    def test_report_once_per_ten_admitted_turns(self):
        with self.assertLogs("rmo.hearing") as records:
            self.run_app(110, [(5 + 10*i, "Armo, count for me.") for i in range(10)], ["Okay."] * 10)
        self.assertEqual(len(records.output), 1)
        self.assertIn("turns=10 ", records.output[0])

    def test_first_voice_once_and_interruption_resume(self):
        case = interruptions.SpokenOver
        with self.assertLogs("rmo.hearing") as records:
            case.rmo(self, [case.ASKED, (9.2, "Hmm.", 1.3, True)], [case.COUNT], over=(9.5,))
        self.assertEqual(len(records.output), 1)
        summary = records.output[0]
        self.assertRegex(summary, r"turns=1 mean_transcript_ms=\d+ spoken=1 mean_first_voice_ms=[1-9]\d* ")
        self.assertIn("interruptions=1 resumed=1", summary)
        self.assertNotIn("potato", summary)
        self.assertNotIn("Armo", summary)
