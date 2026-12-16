"""Local spoken lessons. Only explicit commands can capture, save or replay."""
import math
import re
import time

import numpy as np

from .imitation import Cancelled, fingerprint
from .imitation_engine import compile_move, retime
from .social import normalized
from .movement_cues import Cues, PHRASE, cue_name, describe

_TEACH = re.compile(
    r"(?:(?:can i|may i|i want to|i would like to|id like to|let me|im going to) teach you (?:a |this |my )(?:new |little )?"
    r"(?:move|movement|gesture|dance|routine|nod|shake|tilt)|(?:i want you to )?learn (?:this|a|a new|my) (?:move|movement|gesture|dance|routine)|"
    r"(?:copy|imitate|watch) (?:this (?:move|movement|gesture|dance|routine)|my (?:move|movement|gesture|dance|routine|head movements?))|"
    r"copy me|imitate me|watch me and (?:copy|imitate) me|start (?:a )?movement lesson)")
_SAVE = re.compile(r"(?:save|remember|keep|call|name) (?:it|that|this|(?:this |that |the )?(?:move|movement|gesture|dance|routine))"
                   r"(?: (?:as |under |called )?(.+))?")
_REPLAY = re.compile(r"(?:replay|perform|show me|do|play back) (?:(?:my |the )?(?:saved |learned )?"
                     r"(?:move|movement|gesture|dance|routine) (?:called |named )?)?(.+)")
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
        self.cues = Cues(teaching)
        self.teaching = teaching
        self.reset()

    def reset(self):
        self.curve = self.entry = self.change = None
        self.dance = False
        self.expires = 0.

    def pending(self):
        if self.entry is None and self.curve is None and self.change is None:
            return False
        if time.monotonic() >= self.expires:
            self.reset()
            return False
        return True

    def command(self, text, addressed):
        """Unnamed turns require a pending lesson or a registered whole phrase."""
        line = words(text)
        pending = self.pending()
        if pending and line in _CANCEL:
            return "cancel", ""
        if pending and self.change:
            action, _ = self.change
            if line in {"yes " + action + " it", action + " it", "yes confirm", "confirm it"}:
                return "apply", ""
            return None
        if addressed or (pending and self.entry):
            setup = re.fullmatch(r"((?:whenever|when|every) .+?) (?:do|perform|replay) (?!you |we |i )(.+)", line)
            reverse = re.fullmatch(r"(?:do|perform|replay) (?!you |we |i )(.+?) ((?:whenever|when|every) .+)", line)
            if setup or reverse:
                trigger, target = setup.groups() if setup else reverse.groups()[::-1]
                try:
                    cue_name(trigger)
                except ValueError:
                    if not trigger.startswith(("every day at ", "when i say ", "whenever i say ")):
                        return None
                return "bind", (trigger, target)
            if m := re.fullmatch(r"(?:forget|delete|remove) (?:the )?(?:cue|trigger) (.+)", line):
                return "remove", m[1]
            if line in {"disable automatic replay", "remove all cues", "delete all triggers"}:
                return "clear", ""
            if line in {"list cues", "list triggers", "list movement cues", "what cues do you know"}:
                return "cues", ""
            if line in {"list movements", "list moves", "list dances", "what moves do you know"}:
                return "list", ""
            if m := re.fullmatch(r"(?:delete|forget) (?:the )?(?:move|movement|dance|routine) (.+)", line):
                return "delete", m[1]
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
                return "teach", "dance" if self.dance else ""
        if addressed and normalized(text) in _HELP:
            return "help", ""
        if addressed and _TEACH.fullmatch(line):
            return "teach", "dance" if re.search(r"\b(dance|routine)\b", line) else ""
        if self.cues.rules and not pending and PHRASE + normalized(text) in self.cues.rules:
            return "automatic", PHRASE + normalized(text)
        if line.startswith(("replay what ", "replay the last ", "replay your ", "replay my message")):
            return None
        match = _REPLAY.fullmatch(line)
        if match and (addressed or pending):
            target = match[1]
            if pending and target in {"it", "that", "it again", "it now"}:
                return "review", ""
            if line.startswith(("replay ", "play back ")) or re.match(
                    r"(?:do|perform|show me) (?:my |the )?(?:saved |learned )?(?:movement|move|gesture|dance|routine) ", line):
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
            if self.entry or self.curve or self.change:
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

    def find(self, name):
        entries = self.teaching.store.list()
        matches = [e for e in entries if words(e.name) == name]
        if not matches:
            matches = [e for e in entries if words(e.name) == name.removeprefix("the ")]
        if len(matches) != 1:
            raise ValueError("I couldn't find a unique saved movement with that name.")
        return matches[0]

    def _handle(self, command, speak, busy, cue):
        action, name = command
        service = self.teaching
        if action == "automatic":
            if not self.cues.fire(name, busy) and not busy():
                speak("I can't do that move right now.")
            return
        if action in {"cues", "list"}:
            self.reset()
            if action == "list":
                names = [e.name for e in service.store.list()]
                return speak("I know " + ", ".join(names) + "." if names else "I have no saved moves.")
            rules = [describe(k) + ", do " + v.name for k, v in self.cues.rules.items()]
            return speak(". ".join(rules) + "." if rules else "I have no saved cues.")
        if action in {"bind", "remove", "delete", "clear"}:
            current = self.entry
            self.reset()
            key = ""
            if action == "bind":
                trigger, target = name
                key = cue_name(trigger)
                self.entry = current if current and target in {"it", "that"} else self.find(target)
                if not self.entry.curve.axes <= service.allowed:
                    raise ValueError("Replay is off for that movement.")
                compile_move(self.entry.curve, replay=True)
                verb = "replace my old cue and " if key in self.cues.rules else ""
                prompt = f"I'll {verb}do {self.entry.name} automatically {describe(key)}."
                action = "save"
            elif action == "remove":
                key = cue_name(name if name.startswith(("when", "every")) else PHRASE + name)
                if key not in self.cues.rules:
                    raise ValueError("I don't know that cue.")
                prompt = f"Remove the cue, {describe(key)}?"
            elif action == "delete":
                self.entry = self.find(name)
                prompt = f"Delete {self.entry.name} and all its cues?"
            else:
                prompt = "Remove all automatic movement cues?"
            self.change = action, key
            return speak(f"{prompt} Say yes, {action} it, or cancel.")
        if action == "apply" and self.pending() and self.change:
            verb, key = self.change
            entry = self.entry
            self.reset()
            if busy():
                raise Cancelled
            if verb == "save":
                self.cues.bind(key, entry)
                return speak("Saved. I'll do it automatically.")
            if verb == "delete":
                service.store.delete(entry.id, entry.revision)
                self.cues.write({k: v for k, v in self.cues.rules.items() if v.id != entry.id})
                return speak("Deleted the movement and its cues.")
            self.cues.write({k: v for k, v in self.cues.rules.items() if k != key} if verb == "remove" else {})
            return speak("Removed.")
        if action == "cancel":
            self.reset()
            return speak("Okay, canceled.")
        if action == "help":
            return speak("Say, Armo, I want to teach you a dance. To set a cue, say, when I say touchdown, do the Josh Shuffle.")
        if action == "teach":
            self.reset()
            self.dance = name == "dance"
            seconds = "five and a half" if self.dance else "four"
            speak("Face me alone. After the beep, wait a beat, then combine slow nods, turns or tilts. "
                  f"Finish facing forward within {seconds} seconds.")
            curve = service.perform({"action": "capture", "dance": self.dance}, busy, cue=cue)
            move = compile_move(curve)
            if move.minimum_seconds > curve.limit:
                return speak("That was too quick for me. Try teaching me one slower movement.")
            slower = f" I can play it in {curve.duration:.1f} seconds." if curve.gesture == "dance" else ""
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
                self.entry = self.find(name)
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
        if not curve.axes <= self.teaching.allowed:
            self.reset()
            return speak(prefix + "Replay is off for that movement.")
        move = compile_move(curve)
        if move.retime_hint:
            self.reset()
            return speak(prefix + "That movement is too fast. Teach me a slower version.")
        seconds = round(curve.duration)
        if curve.gesture == "dance":
            axes = ", ".join(sorted(curve.axes))
            return speak(f"{prefix}The dance combines {axes}, about {seconds} seconds. "
                         "If the space is clear, say yes, replay it. Say stop anytime.")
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
