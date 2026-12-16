"""Isolated conversation, diary rollover and delayed writer tests."""
import json
import tempfile
import threading
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch

import test_social
from rmo_chat.diary import Days, Diary, Diarist, KEEP_DAYS, write_entry
from rmo_chat.trivia import SessionTrivia, Question, Trivia
from rmo_chat.voices import Heard


class Audience(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.now = datetime(2026, 12, 16, 12)
        self.days = Days(folder / "days", lambda: self.now)
        self.diary = Diary(folder / "diary.md", lambda: self.now)
        self.yesterday = self.now.date() - timedelta(days=1)

    def test_shutdown_does_not_start_another_day_or_delete_unfinished_work(self):
        for _ in range(2):
            self.now -= timedelta(days=1)
            self.days.add("hello", "there", audience="Sam")
        self.now += timedelta(days=2)
        stop = threading.Event()
        writer = Mock(side_effect=lambda *args: stop.set() or ["Should be discarded."])
        Diarist(self.days, self.diary, writer).catch_up(stop)
        writer.assert_called_once()
        self.assertFalse(self.diary.load())
        self.assertEqual(len(self.days.finished()), 2)
        client = Mock()
        with self.assertRaises(InterruptedError):
            write_entry(self.yesterday, [], client, "mock", stopping=stop.is_set)
        client.beta.messages.create.assert_not_called()

    def test_scope_comes_only_from_complete_homogeneous_days(self):
        for ago, speakers in enumerate((["Sam", "Sam"], ["Sam", "Kim"], [None], ["Sam", None], ["Sam"]), 1):
            self.now -= timedelta(days=ago)
            for person in speakers:
                self.days.add("Sam mentioned puzzles.", "Interesting.", audience=person)
            if ago == 5:
                with self.days._file(self.now.date()).open("a") as stream:
                    stream.write("{broken\n")
            self.now += timedelta(days=ago)
        writer = Mock(return_value=["Sam asked about a puzzle."])
        Diarist(self.days, self.diary, writer).catch_up()
        self.assertEqual(writer.call_count, 5)
        self.assertEqual(len(self.diary.load()), 5)
        self.assertEqual(self.diary.for_audience("Sam").count("puzzle"), 1)
        for person in ("Kim", "sam", "", None):
            self.assertFalse(self.diary.for_audience(person))
        self.assertEqual(list(self.days.folder.iterdir()), [])

    def test_legacy_edits_corruption_and_expiry_fail_closed(self):
        d = self.diary
        d.put(self.yesterday, ["Sam mentioned a puzzle."])
        self.assertFalse(d.for_audience("Sam"))
        d.put(self.yesterday, ["Puzzle."], audience="Sam")
        d.path.write_text(d.path.read_text().replace("Puzzle.", "Secret."))
        self.assertFalse(d.for_audience("Sam"))
        d.put(self.yesterday, ["Puzzle."], audience="Sam")
        data = json.loads(d.audience_path.read_text())
        data[str(self.yesterday)]["audience"] = "Kim"
        d.audience_path.write_text(json.dumps(data))
        self.assertFalse(d.for_audience("Kim"))
        d.audience_path.write_text("broken")
        self.assertFalse(d.for_audience("Sam"))
        d.put(self.yesterday, ["Puzzle."], audience="Sam")
        self.now += timedelta(days=KEEP_DAYS)
        self.assertFalse(d.for_audience("Sam"))
        d.prune()
        self.assertEqual(json.loads(d.audience_path.read_text()), {})

    def test_replacement_and_undo_do_not_inherit_scope(self):
        self.diary.put(self.yesterday, ["Puzzles."], audience="Sam")
        self.diary.put_back(self.diary.forget("everything"))
        self.assertFalse(self.diary.for_audience("Sam"))
        self.diary.put(self.yesterday, ["Puzzles."], audience="Sam")
        self.diary.put(self.yesterday, ["Puzzles."])
        self.assertFalse(self.diary.for_audience("Sam"))


class Game(unittest.TestCase):
    def test_inflight_result_is_discarded_and_slot_is_bounded(self):
        jobs = []

        attempts = []

        def old_writer(*args):
            game.stop()
            game.play("science")
            for _ in range(5):
                attempts.append((game.next(), game.failed, len(jobs)))
            return [Question("Private?", "yes")]

        game = SessionTrivia(old_writer, jobs.append)
        game.play("science", "private")
        game.next()
        jobs.pop()()
        self.assertEqual(attempts, [(None, True, 0)] * 5)
        self.assertFalse(game.topics["science"].ready)
        self.assertFalse(game.waiting or game.news())
        game.writer = Mock(return_value=[Question("Fresh?", "yes")])
        game.next()
        jobs.pop()()
        self.assertEqual(game.next().ask, "Fresh?")
        game.writer.assert_called_once_with("science", "", [], 4)
        self.assertFalse(jobs)

    def test_shutdown_before_job_and_during_job(self):
        for early in (True, False):
            jobs = []
            stopped = False

            def writer(*args):
                nonlocal stopped
                stopped = True
                return [Question("Late?", "yes")]

            game = SessionTrivia(Mock(side_effect=writer), jobs.append, lambda: stopped)
            game.play("cats")
            game.next()
            stopped = early
            jobs.pop()()
            self.assertEqual(game.writer.call_count, int(not early))
            self.assertFalse(game.topics["cats"].ready or game.waiting or game.news())

    def test_expired_request_does_not_start(self):
        jobs = []
        now = 0
        game = SessionTrivia(Mock(), jobs.append, clock=lambda: now)
        game.play("science")
        game.next()
        now += 121
        jobs.pop()()
        game.writer.assert_not_called()
        self.assertFalse(game.waiting)

    def test_no_paid_continuation_after_stop(self):
        jobs = []
        game = SessionTrivia(spawn=jobs.append)
        game.play("science")
        game.next()
        with patch("anthropic.Anthropic") as client:
            start = client.return_value.beta.messages.stream
            def cancelled_after_dispatch():
                game.stop()
                return Mock(stop_reason="pause_turn", content=[])
            start.return_value.__enter__.return_value.get_final_message.side_effect = cancelled_after_dispatch
            jobs.pop()()
            self.assertEqual(start.call_count, 1)
        self.assertFalse(game.topics)

    def test_no_disk_or_implicit_refill_and_bounded_game(self):
        with patch.object(Trivia, "_load", side_effect=AssertionError), patch.object(Trivia, "_save", side_effect=AssertionError):
            writer = Mock(side_effect=lambda *args: [Question(f"Question number{writer.call_count}?", str(writer.call_count))])
            game = SessionTrivia(writer, lambda job: job())
            game.play("math")
            for i in range(70):
                self.assertIsNone(game.next())
                self.assertEqual(game.next().answer, str(i + 1))
            self.assertEqual(len(game.topics["math"].asked), 64)
            self.assertEqual(writer.call_count, 70)


class Conversation(unittest.TestCase):
    say = test_social.Stream.say

    def setUp(self):
        # Reuse the synthetic face, voice and stream doubles.
        harness = test_social.Stream()
        harness.setUp()
        self.addCleanup(harness.doCleanups)
        self.path, self.brain, self.claude = harness.path, harness.brain, harness.claude
        self.eyes, self.seen, self.heard = harness.eyes, harness.seen, harness.heard
        self.brain.voices.hear = lambda _: self.heard
        self.brain.faces.see = lambda _: [test_social.SimpleNamespace(name=n, where="ahead", score=.9)
                                         for n in self.seen]
        self.jobs = []
        self.writer = Mock(return_value=[Question("Which planet has rings?", "Saturn")])
        self.game = self.brain.trivia = SessionTrivia(self.writer, self.jobs.append)

    def test_diary_prompt_follows_owner_and_boundary(self):
        d = self.brain.diary = Diary(self.path.with_name("diary.md"))
        self.brain.days = Days(self.path.parent / "days")
        d.put(d.now().date() - timedelta(days=2), ["Marmalade."], audience="Sam")
        self.say("Armo, what were we talking about?", "Marmalade.")
        self.assertIn("Marmalade", str(self.claude.sent[-1]["messages"]))
        self.assertEqual(self.brain.days.recent(1)[0]["audience"], "Sam")
        self.seen = ["Sam", "Kim"]
        self.say("Armo, what?", "Hello.")
        self.assertNotIn("audience", self.brain.days.recent(1)[0])
        self.seen, self.heard = ["Kim"], Heard("Kim", .9, 2)
        self.say("Armo, hello", "Hi there.")
        self.seen, self.heard = ["Sam"], Heard("Sam", .9, 2)
        self.say("Armo, quiet")
        self.say("Armo, how many?", "Seven.")
        for req in self.claude.sent[1:]:
            self.assertNotIn("Marmalade", str(req["messages"]))

    def test_requested_game_needs_explicit_next_and_same_person(self):
        self.say("Armo, play hard science trivia", "Okay! [players: Kim] [trivia: science | hard]")
        self.assertFalse(self.game.players)
        self.jobs.pop()()
        self.writer.assert_called_once_with("science", "hard", [], 4)
        self.assertFalse(self.brain.has_trivia_news or self.brain.trivia_news())
        self.say("Armo, what's up?", "Hi there. [trivia: next]")
        self.assertFalse(self.game.open)
        out = self.say("Armo, next question", "[trivia: next]")
        self.assertIn("Which planet", str(out))
        self.assertTrue(self.brain.guessing)
        self.say("I think it's Saturn", "Yes! [trivia: answered]")
        self.assertIn("Answer: Saturn", str(self.claude.sent[-1]["messages"]))
        self.assertFalse(self.brain.guessing or self.jobs)
        self.seen, self.heard = ["Kim"], Heard("Kim", .9, 2)
        self.say("Armo, play science trivia", "Okay. [trivia: science]")
        self.assertNotIn("Saturn", str(self.claude.sent[-1]["messages"]))
        self.jobs.pop()()
        self.writer.assert_called_with("science", "", [], 4)

    def test_no_spurious_or_unverified_writer(self):
        for text, tag in (("Armo, do you like trivia?", "science"),
                          ("Armo, play a game", "science"),
                          ("Armo, don't play science trivia", "science"),
                          ("Armo, play science trivia", "science | private"),
                          ("Armo, play science trivia", "science] [trivia: science")):
            self.say(text, f"Okay. [trivia: {tag}]")
        self.seen = []
        self.say("Armo, play science trivia", "Okay. [trivia: science]")
        self.assertFalse(self.jobs or self.game.game)

    def test_cancel_during_recognition_precedes_diary_and_request(self):
        self.brain.diary = Diary(self.path.with_name("diary.md"))
        stopping = Mock(side_effect=[False, True])
        with patch.object(self.brain.diary, "for_audience") as read:
            self.say("Armo, what happened?", stopping=stopping)
            read.assert_not_called()
        self.assertFalse(self.claude.sent)

    def test_stream_closed_before_completion_does_not_enter_diary(self):
        self.brain.days = Days(self.path.parent / "days")
        self.claude.replies.append("This is the first sentence. This is the second.")
        reply = self.brain.reply("Armo, tell me something", audio="sound", eyes=self.eyes)
        next(reply)
        reply.close()
        self.assertFalse(self.brain.days.recent(1))

    def test_cancel_before_worker_runs(self):
        self.say("Armo, play science trivia", "Okay. [trivia: science]")
        self.brain.cut_short("Okay.")
        self.jobs.pop()()
        self.writer.assert_not_called()
        self.assertFalse(self.game.game)
