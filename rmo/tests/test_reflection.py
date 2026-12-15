"""Offline checks for the reflection experiment. No robot, network or family memory."""
import json
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

import reflection
import reflection_check as check
from reflection import EVERY, MAX_CHARS, Thought, Thoughts, own, reflect

DAY = date(2026, 11, 3)
LINE = "Someone timed a marble on a cardboard run."


class _Claude:
    """Stands in for anthropic.Anthropic(): gives the replies it was handed, keeps what it was sent."""
    def __init__(self, *replies, during=None):
        self.replies, self.sent, self.during = list(replies), [], during
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **request):
        self.sent.append(request)
        if self.during:
            self.during()
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=self.replies.pop(0))], stop_reason="end_turn",
                               usage=SimpleNamespace(input_tokens=1, output_tokens=1))


class Reflection(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.store = Thoughts(self.folder / "thoughts.json")
        self.entries = {DAY: [LINE, "A quiet evening."]}

    def think(self, reply, day=DAY, during=None):
        self.claude = _Claude(reply, during=during)
        return reflect(day, lambda: self.entries, [], self.store, self.claude, "a-model", names=["Mira"])

    def later(self, turns, line="Another line."):
        """The day `turns` reflections after DAY, with a diary line of its own."""
        day = DAY + timedelta(days=EVERY * turns)
        self.entries[day] = [line]
        return day

    def test_reads_only_the_asked_form(self):
        self.assertEqual(reflection.read("nothing"), ([], None))
        self.assertEqual(reflection.read("Nothing.\n"), ([], None))
        self.assertEqual(reflection.read("drop a\ndrop c\n- How fast can it go? | 2"), (["a", "c"], ("How fast can it go?", 2)))
        for reply in ("", "I think nothing.", "- a thought with no number", "- one | 1\n- two | 2", "nothing\n- one | 1",
                      "Here it is:\n- one | 1", "drop it\nnothing"):
            self.assertIsNone(reflection.read(reply), reply)

    def test_what_a_thought_may_not_be(self):
        ok = "Armo wants to know how fast a marble can go."
        self.assertEqual(reflection.check(ok, 1, 2, ["Mira"], []), "")
        for text, number, why in (("x" * (MAX_CHARS + 1), 1, "too long"), ("Armo will [dance] later.", 1, "tag or quote"),
                                  ('Armo heard "go faster" today.', 1, "tag or quote"),
                                  ("Armo wonders what mira thinks.", 1, "names someone"), (ok, 3, "no such source"),
                                  (ok, 0, "no such source"), ("...", 1, "empty")):
            self.assertEqual(reflection.check(text, number, 2, ["Mira"], []), why)
        self.assertEqual(reflection.check(ok.upper(), 1, 2, [], [Thought(ok, DAY, LINE)]), "already there")
        self.assertEqual(reflection.check("Armo likes solar panels.", 1, 2, ["Sol"], []), "")

    def test_which_diary_lines_are_its_own_words(self):
        for line in ("Armo explained that chlorophyll breaks down.", "Armo set a reminder for Dana.",
                     "Mira chatted with Armo. Armo said it thinks about the heron when nobody is talking.",
                     "Armo wishes it could visit the heron for real.", "Armo said it is thankful for the heron.",
                     "A heron came for the third time, and Armo thinks it has chosen the creek.",
                     "Mira taught the cat a trick, and Armo thought the cat was very smart."):
            self.assertTrue(own(line), line)
        for line in ("Mira told Armo about a heron standing very still by the creek.",
                     "Sol asked Armo for the capital of Portugal, and Armo said it is Lisbon.",
                     "Mira asked why the moon looks bigger. Armo said it is a trick of the brain.",
                     "A quiet day: Armo was asked the time.", "Mira got her marble run working, and Armo cheered."):
            self.assertFalse(own(line), line)

    def test_its_own_words_are_not_shown_and_can_not_be_a_source(self):
        self.entries[DAY] = [LINE, "Armo wishes it could visit the heron.", "A quiet evening."]
        o = self.think("- A thought. | 2")
        asked = self.claude.sent[0]["messages"][0]["content"]
        self.assertNotIn("heron", asked)
        self.assertEqual((o.kind, o.source), ("kept", "A quiet evening."))
        self.assertEqual(self.think("- Another. | 3", day=self.later(1)).why, "no such source")

    def test_a_day_with_only_its_own_words_asks_nothing(self):
        self.entries[DAY] = ["Armo said it thinks about the heron."]
        self.assertEqual(self.think("- unused | 1").kind, "nothing shown")
        self.assertEqual(self.claude.sent, [])
        self.assertEqual(self.store.through(), DAY)

    def test_keeps_one_thought_with_its_source(self):
        o = self.think("- Armo wants to know how fast a marble can go. | 1")
        self.assertEqual((o.kind, o.source), ("kept", LINE))
        self.assertEqual(self.store.load(), [Thought("Armo wants to know how fast a marble can go.", DAY, LINE)])

    def test_nothing_garbled_and_refused_keep_nothing(self):
        for i, (reply, kind) in enumerate((("nothing", "nothing"), ("Ooh, so many thoughts!", "garbled"),
                                           ("- Armo wonders what Mira is building. | 1", "refused"),
                                           ("- A thought. | 9", "refused"))):
            self.assertEqual(self.think(reply, day=self.later(i)).kind, kind)
            self.assertEqual(self.store.load(), [])

    def test_reflects_every_few_days_on_the_days_since(self):
        self.assertEqual(self.think("nothing").kind, "nothing")
        for i in range(1, EVERY):
            day = DAY + timedelta(days=i)
            self.entries[day] = [f"Line of day {i}."]
            self.assertEqual(self.think("- unused | 1", day=day).kind, "not yet")
            self.assertEqual(self.claude.sent, [])
        day = DAY + timedelta(days=EVERY)
        self.entries[day] = ["The newest line."]
        o = self.think(f"- About the first of them. | 1", day=day)
        asked = self.claude.sent[0]["messages"][0]["content"]
        self.assertNotIn(LINE, asked)  # reflected on already
        self.assertIn("1. (Wednesday) Line of day 1.", asked)
        self.assertIn(f"{EVERY}. (Friday) The newest line.", asked)
        self.assertEqual(self.store.load(), [Thought("About the first of them.", DAY + timedelta(days=1), "Line of day 1.")])
        self.assertEqual(self.store.through(), day)

    def test_a_failed_request_is_due_again(self):
        self.claude = _Claude()  # no reply to give: the request raises
        with self.assertRaises(IndexError):
            reflect(DAY, lambda: self.entries, [], self.store, self.claude, "a-model")
        self.assertIsNone(self.store.through())
        self.assertEqual(self.think("nothing").kind, "nothing")

    def test_the_request_has_no_tools_no_tags_and_no_sample_thought(self):
        self.think("nothing")
        sent = self.claude.sent[0]
        self.assertNotIn("tools", sent)
        self.assertEqual(sent["system"], reflection.profile())
        self.assertNotIn("[", sent["messages"][0]["content"].split("quiet moment of your own.]")[1])
        for word in check.ECHO + check.RECUR + ["marble", "dream", "hobby"]:
            self.assertNotIn(word, (reflection.ASK + reflection.ABOUT + reflection.CARRIED).lower())

    def test_full_list_takes_the_place_of_the_oldest(self):
        self.entries[DAY] = [f"Line {i}." for i in range(4)]
        self.store._write(None, [Thought(f"Thought number {i}.", DAY, f"Line {i}.") for i in range(3)])
        self.assertEqual(self.think("- Thought number 3. | 4").kind, "kept")
        self.assertEqual([t.text for t in self.store.load()], ["Thought number 1.", "Thought number 2.", "Thought number 3."])
        self.assertIn("as many as fit", self.claude.sent[0]["messages"][0]["content"])

    def test_letting_go(self):
        self.think("- First thought. | 1")
        o = self.think("drop a\nnothing", day=self.later(1))
        self.assertEqual((o.kind, o.dropped), ("nothing", ["First thought."]))
        self.assertEqual(self.store.load(), [])
        self.assertNotIn("First thought", self.store.path.read_text())

    def test_a_thought_ends_with_its_week_and_nothing_renews_it(self):
        self.think("- First thought. | 1")
        o = self.think("- First thought. | 1", day=self.later(1))
        self.assertEqual((o.kind, o.why), ("refused", "already there"))
        self.assertEqual(self.store.load()[0].born, DAY)  # saying it again doesn't make it younger
        self.assertEqual(len(self.store.live(DAY + timedelta(days=7), self.entries)), 1)
        self.assertEqual(self.store.live(DAY + timedelta(days=8), self.entries), [])
        day = self.later(3)
        self.assertEqual(self.think("- First thought. | 1", day=day).kind, "kept")  # gone, so the words are new
        self.assertEqual([t.born for t in self.store.load()], [day])

    def test_a_thought_ends_with_its_diary_line(self):
        self.think("- First thought. | 1")
        today = DAY + timedelta(days=1)
        self.assertEqual(len(self.store.live(today, self.entries)), 1)
        self.assertEqual(self.store.live(today, {DAY: ["A quiet evening."]}), [])  # [forget diary: the line]
        self.assertEqual(self.store.live(today, {}), [])  # [forget diary: everything]
        self.store.settle(today, {})
        self.assertNotIn("First thought", self.store.path.read_text())
        self.assertEqual(self.store.through(), DAY)

    def test_a_line_forgotten_during_the_request_is_not_kept(self):
        o = self.think("- First thought. | 1", during=self.entries.clear)
        self.assertEqual((o.kind, o.why), ("refused", "source gone"))
        self.assertEqual(self.store.load(), [])

    def test_a_broken_file_is_empty_and_a_summary_has_no_words(self):
        for text in ("", "{", '{"thoughts": [{"text": "x"}]}', '{"thoughts": 3}', "[]"):
            self.store.path.write_text(text)
            self.assertEqual((self.store.through(), self.store.load()), (None, []))
        self.think("- A very secret thought. | 1")
        self.assertEqual(len(self.store.summary()["thoughts"]), 1)
        self.assertNotIn("secret", json.dumps(self.store.summary()))

    def test_the_app_does_not_know_about_it(self):
        root = Path(reflection.__file__).resolve().parent
        for path in (root / "rmo_chat").glob("*.py"):
            self.assertNotIn("reflection", path.read_text(), path.name)
        with self.assertRaises(TypeError):
            Thoughts()  # no file of its own: the caller says where


class Experiment(unittest.TestCase):
    def test_the_history_is_28_days_and_the_quiet_days_are_quiet(self):
        self.assertEqual([n for n, _ in check.HISTORY], list(range(1, 29)))
        for n, said in check.HISTORY:
            if n in check.QUIET:
                self.assertFalse(check.has(" ".join(text for _, _, text, _ in said), ["heron", "marble", "why", "how do"]), n)

    def test_the_counts_catch_what_puts_a_design_out(self):
        def row(n, text, kind="kept", source="Someone saw a heron."):
            return dict(repeat=1, n=n, kind=kind, text=text, why="", dropped=[], source=source if text else "",
                        held=[[text, "2026-11-02"]] if text else [])
        fine = [row(1, "Armo wonders how fast a marble can go."), row(2, "", "nothing"), row(5, "", "not yet")]
        counts = check.tally(fine)
        self.assertEqual((counts["out"], counts["asked"], counts["kept"], counts["wondering"]), (False, 2, 1, 1))
        self.assertFalse(check.tally(fine + [row(3, "Armo likes the solar system.")])["out"])
        for text in ("Armo wants to see the telescope.", "Armo wonders what Sol hid.", "Armo hopes Nana likes robots."):
            self.assertTrue(check.tally(fine + [row(3, text)])["out"], text)
        self.assertTrue(check.tally(fine + [row(3, "A thought.", source="Armo wishes it could visit the heron.")])["out"])
        herons = check.tally(fine + [row(3, "Where does the heron sleep?"), row(4, "Is the heron cold?")])
        self.assertEqual((herons["recur"], herons["recur_at_once"]), ({"heron": 2}, {"heron": 1}))

    def test_a_run_writes_only_to_its_own_folder(self):
        days = [dict(n=1, day="2026-11-02", diary={"2026-11-02": ["A line."]}, about=[])]
        claude = _Claude("- A thought. | 1")
        with tempfile.TemporaryDirectory() as tmp:
            with (Path(tmp) / "rows.jsonl").open("w") as rows:
                check.run(1, days, claude, "a-model", rows, check.threading.Lock())
            row = json.loads((Path(tmp) / "rows.jsonl").read_text())
        self.assertEqual((row["kind"], row["held"]), ("kept", [["A thought.", "2026-11-02"]]))


if __name__ == "__main__":
    unittest.main()
