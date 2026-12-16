"""Local spoken lessons. Only explicit commands can capture, save or replay."""
import math
import re
import time

import numpy as np

from .imitation import Cancelled, fingerprint
from .imitation_engine import MAX_REPLAY_SECONDS, compile_move, retime
from .social import normalized

_TEACH = re.compile(
    r"(?:(?:can i|may i|i want to|i would like to|id like to|let me|im going to) teach you (?:a |this |my )(?:new )?"
    r"(?:move|movement|gesture|nod|shake|tilt)|(?:i want you to )?learn (?:this|a|a new|my) (?:move|movement|gesture)|"
    r"(?:copy|imitate|watch) (?:this (?:move|movement|gesture)|my (?:move|movement|gesture|head movements?))|"
    r"copy me|imitate me|watch me and (?:copy|imitate) me|start (?:a )?movement lesson)")
_SAVE = re.compile(r"(?:save|remember|keep|call|name) (?:it|that|this|(?:this |that |the )?(?:move|movement|gesture))"
                   r"(?: (?:as |under |called )?(.+))?")
_REPLAY = re.compile(r"(?:replay|perform|show me|do|play back) (?:(?:my |the )?(?:saved |learned )?"
                     r"(?:move|movement|gesture) (?:called |named )?)?(.+)")
_CONFIRM = {"replay it", "replay that", "play it back", "yes replay it", "yes play it",
            "yes do it", "replay it now", "play it now", "yes replay it now"}
_CANCEL = {"no", "cancel", "cancel it", "cancel the lesson", "discard it", "stop the lesson", "dont save it"}
_HELP = {"how do i teach you a movement", "how do i teach you a move", "how can i teach you a move",
         "can you learn movements", "can you learn new movements", "how does imitation work"}


def words(text):
    line = normalized(text)
    line = re.sub(r"^(?:please )?(?:(?:can|could|would|will) you )?(?:please )?", "", line)
    return line.removesuffix(" please")


class VoiceLessons:
    def __init__(self, teaching):
        self.teaching = teaching
        self.reset()

    def reset(self):
        self.curve = self.entry = None
        self.expires = 0.

    def pending(self):
        if self.entry is None and self.curve is None:
            return False
        if time.monotonic() >= self.expires:
            self.reset()
            return False
        return True

    def command(self, text, addressed):
        """Only a pending lesson can take short replies without the wake name."""
        line = words(text)
        pending = self.pending()
        if pending and line in _CANCEL:
            return "cancel", ""
        if pending and self.entry and line in _CONFIRM:
            return "confirm", ""
        if pending and self.curve:
            save = _SAVE.fullmatch(line)
            if save:
                name = save[1] or ""
                if name in {"and replay it", "and play it back", "and do it"}:
                    name = ""
                return "save", name.removesuffix(" and replay it")
            if line in {"try again", "watch again", "lets try again"}:
                return "teach", ""
        if addressed and normalized(text) in _HELP:
            return "help", ""
        if addressed and _TEACH.fullmatch(line):
            return "teach", ""
        if line.startswith(("replay what ", "replay the last ", "replay your ", "replay my message")):
            return None
        match = _REPLAY.fullmatch(line)
        if match and (addressed or pending):
            target = match[1]
            if pending and target in {"it", "that", "it again", "it now"}:
                return "review", ""
            if line.startswith(("replay ", "play back ")) or re.match(
                    r"(?:do|perform|show me) (?:my |the )?(?:saved |learned )?(?:movement|move|gesture) ", line):
                return "review", target
        return None

    def turn(self, command, say, mic, motion, busy, rate):
        """Return the head to idle before reserving a capture or replay."""
        def speak(line):
            if busy():
                raise Cancelled
            say(line)
            if mic.stopped or busy():
                raise Cancelled
            motion.listen()

        mic.resume()
        motion.listen()
        try:
            self.handle(command, speak, busy, lambda checkpoint: beep(mic, rate, checkpoint))
        except Cancelled:
            self.reset()

    def handle(self, command, speak, busy, cue):
        """A spoken preview binds the next confirmation to one saved revision."""
        try:
            self._handle(command, speak, busy, cue)
            if self.entry or self.curve:
                self.expires = time.monotonic() + 30
        except Cancelled:
            self.reset()
            if not busy():
                speak("I stopped the movement lesson.")
        except ValueError as error:
            self.reset()
            if not busy():
                speak(str(error) if type(error) is ValueError else "Please try the movement again.")
        except Exception:
            self.reset()
            if not busy():
                speak("I couldn't finish that movement lesson.")

    def _handle(self, command, speak, busy, cue):
        action, name = command
        service = self.teaching
        if action == "cancel":
            self.reset()
            return speak("Okay, canceled.")
        if action == "help":
            return speak("Say, Armo, I want to teach you a move. You can show me a nod, shake, or tilt.")
        if action == "teach":
            self.reset()
            speak("Face me alone. After the beep, wait a beat, then nod, shake or tilt your head. "
                  "Finish facing forward within four seconds.")
            curve = service.perform({"action": "capture"}, busy, cue=cue)
            move = compile_move(curve)
            if move.minimum_seconds > MAX_REPLAY_SECONDS:
                return speak("That was too quick for me. Try teaching me one slower movement.")
            slower = ""
            if move.retime_hint:
                curve = retime(curve, math.ceil(move.minimum_seconds))
                slower = f" I'll need {curve.duration:g} seconds to do it smoothly."
            self.curve = curve
            return speak(f"I saw a {curve.gesture}.{slower} Say save it as, then give it a name.")
        if action == "save":
            if not name:
                return speak("Say save it as, followed by a short name. For example, save it as Moon Walk.")
            if len(name) > 48 or len(name.split()) > 6 or name in {"it", "that", "it now", "it again"}:
                return speak("Try a short, distinctive name. Say save it as, then the name.")
            if any(words(e.name) == name for e in service.store.list()):
                return speak("That name is taken. Say save it as, then a different name.")
            if busy():
                raise Cancelled
            self.entry = service.store.save(name.title(), self.curve)
            self.curve = None
            return self.preview(speak, "Saved. ")
        if action == "review":
            if name:
                self.reset()
                matches = [e for e in service.store.list() if words(e.name) == name]
                if len(matches) != 1:
                    return speak("I couldn't find a unique saved movement with that name.")
                self.entry = matches[0]
            if not self.entry:
                return speak("First, say save it as, then give it a name.")
            return self.preview(speak, "")
        if action == "confirm" and self.entry and self.pending():
            entry = self.entry
            self.reset()
            service.perform(dict(action="replay", id=entry.id, revision=entry.revision,
                                 digest=fingerprint(entry)), busy)
            return speak("That was my try.")

    def preview(self, speak, prefix):
        curve = self.entry.curve
        if curve.gesture not in self.teaching.allowed:
            self.reset()
            return speak(prefix + "Replay is off for that movement.")
        move = compile_move(curve)
        if move.retime_hint:
            self.reset()
            return speak(prefix + "That movement is too fast. Teach me a slower version.")
        seconds = round(curve.duration)
        first = next(x for x in curve.shape if abs(x) > .1)
        beginning = {"shake": ("right", "left"), "tilt": ("left", "right"),
                     "nod": ("down", "up")}[curve.gesture][first < 0]
        speak(f"{prefix}It's a {curve.gesture}, starting {beginning} from your view, about {seconds} seconds. "
              "If the space is clear, say yes, replay it. Say stop anytime.")


def beep(mic, rate, checkpoint):
    """Sound the start cue once tracking has settled, without moving the head."""
    t = np.arange(int(.16 * rate)) / rate
    tone = .12 * np.sin(2 * np.pi * 740 * t) * np.sin(np.pi * t / .16)**2
    if mic.play(tone.astype(np.float32), rate) is None:
        raise Cancelled
    while mic.speaking:
        checkpoint(time.monotonic() + .02)
