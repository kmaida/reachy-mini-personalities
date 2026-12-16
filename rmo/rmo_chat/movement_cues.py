"""Voice-defined household cues. Only fixed event types can select a saved revision."""
import json
import logging
import os
import re
import tempfile
import time
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from pathlib import Path

from .beat import UPDATE_S
from .imitation import Cancelled, fingerprint
from .imitation_engine import compile_move
from .numbers import cardinal
from .social import intent

log = logging.getLogger("rmo.cues")
PHRASE = "when i say "
FACE = "when you see "
MUSIC = "when you hear music"
JOKE = "when you tell a joke"
WIN = "when i win trivia"
DAILY = "every day at "
FEEL = "when you are "
HOURS = {cardinal(i): i for i in range(1, 13)}
MINUTES = {cardinal(i).replace("-", ""): i for i in range(60)}
EMOTIONS = {"happy", "excited", "proud", "curious", "sad", "surprised", "confused", "shy", "sleepy"}


def cue_name(text):
    """Canonical key from a normalized voice instruction."""
    text = text.replace("whenever ", "when ", 1)
    if text in (MUSIC, "when music starts", "when music plays"):
        return MUSIC
    if text in (JOKE, WIN):
        return text
    if m := re.fullmatch(r"when (?:youre|you are|you feel) (\w+)", text):
        if m[1] in EMOTIONS:
            return FEEL + m[1]
    if m := re.fullmatch(r"when (?:you see (\w+(?: \w+)?)|(\w+) (?:gets home|arrives|comes home))", text):
        return FACE + (m[1] or m[2])
    if text.startswith(PHRASE):
        phrase = text[len(PHRASE):]
        if (1 <= len(phrase) <= 48 and len(phrase.split()) <= 6 and intent(phrase) == "answer"
                and not re.search(r"\b(no|yes|cancel|stop|sleep|replay|save|delete|forget|quiet|dont|never)\b", phrase)):
            return text
    if m := re.fullmatch(r"every (day|morning|evening|night) at (\w+)(?: (\w+))?(?: ([ap]) ?m)?", text):
        period, hour, minute, suffix = m.groups()
        if minute in {"am", "pm"}:
            suffix, minute = minute[0], None
        h = HOURS.get(hour)
        mins = MINUTES.get(minute) if minute and minute != "oclock" else 0
        if h and mins is not None and (suffix or period != "day"):
            pm = suffix == "p" if suffix else period != "morning"
            return DAILY + f"{h % 12 + 12 * pm:02}:{mins:02}"
    raise ValueError("Try, when I say touchdown, do the Josh Shuffle. For a daily time include A M or P M.")


def describe(key):
    if key.startswith(PHRASE):
        return "when anyone says " + key[len(PHRASE):]
    if key.startswith(DAILY):
        h, m = map(int, key[len(DAILY):].split(":"))
        return DAILY + cardinal(h % 12 or 12) + (" " + cardinal(m) if m else "") + (" P M" if h >= 12 else " A M")
    if key == WIN:
        return "when I announce a trivia win"
    if key.startswith(FACE):
        return "when I recognize " + key[len(FACE):] + " coming into view"
    return key.replace("when you are", "when I'm").replace("when you", "when I")


@dataclass(frozen=True)
class Binding:
    id: str
    revision: int
    digest: str
    name: str
    day: str = ""


class Cues:
    """App thread only. No background action queue or replay from conversation history."""
    def __init__(self, service):
        self.service = service
        self.path = service.store.path.with_name("movement-cues.json")
        self.rules = {}
        self.invalid = False
        self.next_check = self.cooldown = self.next_face = self.next_beat = 0.
        self.visible = {}
        self.music = False
        self.events = []
        try:
            with self.path.open("rb") as stream:
                data = json.loads(stream.read(65537))
            if data["version"] != 1 or len(data["rules"]) > 32:
                raise ValueError
            for key, row in data["rules"].items():
                if not re.fullmatch(DAILY + r"(?:[01]\d|2[0-3]):[0-5]\d", key) and key != cue_name(key):
                    raise ValueError
                rule = Binding(**row)
                if (not re.fullmatch("[a-f0-9]{32}", rule.id) or type(rule.revision) is not int
                        or not re.fullmatch("[a-f0-9]{64}", rule.digest)
                        or not isinstance(rule.name, str) or not isinstance(rule.day, str)):
                    raise ValueError
                self.rules[key] = rule
        except FileNotFoundError:
            pass
        except Exception:
            self.rules.clear()
            self.invalid = True
            log.warning("Movement cues unavailable. Check the local cue file.")

    def write(self, rules):
        if self.invalid:
            raise ValueError("I couldn't read my saved cues.")
        if len(rules) > 32:
            raise ValueError("Please remove an old cue first.")
        data = {"version": 1, "rules": {key: asdict(rule) for key, rule in rules.items()}}
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        temp = tempfile.NamedTemporaryFile(dir=self.path.parent, delete=False, mode="w")
        try:
            with temp:
                json.dump(data, temp)
                temp.flush()
                os.fsync(temp.fileno())
            os.replace(temp.name, self.path)
        finally:
            Path(temp.name).unlink(missing_ok=True)
        self.rules = rules
        self.events.clear()

    def bind(self, key, entry):
        if self.service.store.get(entry.id) != entry or not entry.curve.axes <= self.service.allowed:
            raise ValueError("Movement changed or replay is off. Please check again.")
        compile_move(entry.curve, replay=True)
        self.write({**self.rules, key: Binding(entry.id, entry.revision, fingerprint(entry), entry.name)})

    def fire(self, key, busy):
        rule = self.rules.get(key)
        if not rule or time.monotonic() < self.cooldown or busy():
            return False
        self.cooldown = time.monotonic() + 30
        try:
            self.service.perform(dict(action="replay", id=rule.id, revision=rule.revision,
                                      digest=rule.digest), busy)
            log.info("Learned movement completed")
            return True
        except Cancelled:
            return False
        except Exception:
            log.warning("Skipped an unavailable learned movement")
            return False

    @property
    def mark_jokes(self):
        return JOKE in self.rules

    def after_reply(self, played, trivia, *, joke=False):
        """Only completed spoken replies supply events. No model-provided movement names."""
        if not self.rules:
            return
        events = [FEEL + item.line.move for item in played if item.line.move in EMOTIONS]
        if joke and any(item.line.text for item in played):
            events.insert(0, JOKE)
        if trivia and any(re.search(
                r"(?:^|[.!]\s+)(?:you (?:win|won)|you['’]re the winner|the winner is \w+|"
                r"\w+ wins (?:the game|trivia))\s*(?:[!.]|$)", item.line.text, re.I) for item in played):
            events.insert(0, WIN)
        self.events = [(key, time.monotonic() + 5) for key in events if key in self.rules]

    def react(self, motion, busy, ready_until):
        """Use the gap after a reply. Keep the listener's follow-up gate open."""
        if not self.events or busy():
            return
        key, expiry = self.events[0]
        if time.monotonic() >= expiry:
            self.events.clear()
            return
        motion.listen()
        try:
            if motion.idle:
                self.events.clear()
                self.fire(key, busy)
        finally:
            motion.listen(ready_until)

    def arrivals(self, names, now):
        # Two successive detections, rearmed only after a sustained absence.
        for key in self.rules:
            if key.startswith(FACE):
                last, count, fired = self.visible.get(key, (-float("inf"), 0, False))
                if key[len(FACE):] in names:
                    count = count + 1 if now - last <= 8 else 1
                    self.visible[key] = now, count, fired or count >= 2
                    if not fired and count == 2:
                        yield key
                elif now - last > 60:
                    self.visible.pop(key, None)

    def idle(self, busy, eyes, faces, dance):
        if not self.rules or busy():
            return
        now = time.monotonic()
        if now < self.next_check:
            return
        try:
            keys = []
            wall = datetime.now()
            daily = DAILY + wall.strftime("%H:%M")
            rule = self.rules.get(daily)
            if rule and rule.day != wall.date().isoformat():
                # Claim the minute before moving, including across restarts or DST fallback.
                self.write({**self.rules, daily: replace(rule, day=wall.date().isoformat())})
                keys.append(daily)
            if MUSIC in self.rules and dance and not dance.on and now >= self.next_beat:
                self.next_beat = now + UPDATE_S
                dance.beat.look(now)
                if dance.beat.locked and not self.music:
                    keys.append(MUSIC)
                self.music = dance.beat.locked
            if faces and now >= self.next_face and any(k.startswith(FACE) for k in self.rules):
                self.next_face = now + 3
                frame = eyes.frame()
                if frame is not None:
                    names = {f.name.casefold() for f in faces.see(frame) if f.name}
                    keys.extend(self.arrivals(names, now))
            if keys:
                self.fire(keys[0], busy)
        except Exception:
            log.warning("Movement cue check failed")
            self.next_check = now + 30
