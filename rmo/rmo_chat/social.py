"""Session-local policy for already gated turns. No sensors, storage or background work."""
import math
import os
import re
import time

from .gate import GUESS_S, _words

# Explicit requests, never guesses about a person's mood. Match whole openings
# so "why is it quiet?" and "don't stop" are still questions/ordinary speech.
_QUIET = re.compile(
    r"(?:please )?(?:(?:can|could|would|will) (?:you|we) )?(?:please )?(?:just )?"
    r"(?:(?:i|we) (?:need|want) you to |(?:can|could) (?:i|we) have (?:some )?|give (?:me|us) (?:some )?)?"
    r"(?:(?:be|stay|keep|sit|remain) (?:very |really |a little )?(?:quiet|silent)|"
    r"quiet(?: time| companionship)?|silence(?= please$| now$|$)|shh+|stop (?:talking|speaking|asking (?:me |us )?questions)|"
    r"(?:dont|do not) (?:talk|speak|say anything|ask)|no (?:more )?(?:talking|questions)|"
    r"leave me alone|(?:sit|stay|be|work|keep me company|hang out)(?: here)?(?: with me)? (?:quietly|in silence|without (?:talking|speaking))|"
    r"(?:i|we) (?:dont|do not) want to (?:talk|chat)|"
    r"(?:i|we) (?:(?:just|really) )?(?:need|want|would like) (?:to sit quietly|(?:a little |some |you to be )?(?:peace and )?(?:quiet|silence)))\b")
_DECLINE = re.compile(r"(?:no (?:thank you|thanks|more (?:games|riddles|trivia))|not (?:now|today|right now)|"
                      r"maybe later|(?:no )?(?:i |we )?(?:dont|do not) want to (?:play|do that)|"
                      r"(?:please |lets )?stop (?:the )?(?:game|playing|riddles|trivia|quiz)|im done playing)\b")
_LEAVE = re.compile(r"(?:(?:im|i am|were|we are) (?:busy|leaving|going out|heading out|unavailable)|"
                    r"(?:i|we) (?:have|need) to go|goodbye|bye|see you later)\b")
_RESUME = re.compile(
    r"(?:(?:im|i am) back )?(?:please )?"
    r"(?:(?:lets|can we) (?:play|talk|chat)(?: (?:the |our )?(?:game|riddles|trivia))?|"
    r"you can (?:talk|speak)|(?:lets |can we )?(?:resume|continue|start) (?:the |our )?"
    r"(?:game|riddle|riddles|trivia|conversation|dance))(?: again)?(?: now)?(?: please)?")
_ACTIVITY = re.compile(
    r"(?:please )?(?:(?:can|could|will|would) you (?:like to |like )?|(?:can|could) (?:i|we) have |"
    r"(?:what|how) about |want to )?(?:please )?"
    r"(?:dance|play|quiz me|(?:start )?(?:a |the |another )?(?:game|riddle|trivia)|(?:tell|give|ask) (?:me |us )?(?:a |another )?(?:riddle|trivia))\b")


_DIRECT = re.compile(
    r"(?:please )?(?:what|whats|where|when|who|whos|why|how|which|is|are|do|does|did|"
    r"tell me|answer|explain|calculate|look|listen|remind|set|start|cancel|stop|"
    r"timer|alarm|reminder|(?:can|could|would|will) you)\b")


def normalized(text):
    words = " ".join(_words(text.replace("’", "'")))
    return re.sub(r"^(?:(?:hey|hi|hello|ok|okay|oh|yo|rmo) )+", "", words)


def intent(text, invited=False):
    words = normalized(text)
    if _QUIET.match(words):
        return "quiet"
    if _DECLINE.match(words) or (invited and words in (
            "no", "nope", "nah", "please dont", "please dont play", "yes but not now",
            "lets do it later", "yes please stop")):
        return "decline"
    if _LEAVE.match(words):
        return "depart"
    if re.fullmatch(r"(?:(?:can|could|would|will) you )?(?:please )?(?:stop(?: it| now| that)?|thats enough)(?: please)?", words):
        return "stop"
    if _RESUME.fullmatch(words):
        return "resume"
    return "answer"


# Relative qualities of RMO's own optional gesture choices. Never input labels.
_TONE = {
    "excited": (.95, .6), "happy": (.52, .72), "proud": (.36, .58),
    "love": (-.18, .95), "laugh": (.82, .63), "thanks": (.12, .65),
    "curious": (.44, .14), "think": (-.4, .03), "surprised": (.85, .02),
    "oops": (.25, -.42), "confused": (-.23, -.28), "sad": (-.68, -.6),
    "shy": (-.38, .28), "sleepy": (-.9, .12), "peekaboo": (.72, .38),
}


class Social:
    def __init__(self, clock=time.monotonic, expressive=True):
        self.clock, self.expressive = clock, expressive
        self.person = None
        self._invite_until = self._decline_until = -math.inf
        self._game_offer = self.requested_activity = False
        self.restrictions = {}  # one entry per recognized speaker, None lasts this session
        self.reason = "idle"
        self.optional = self.silent = self.continuing = False
        self.asleep = False
        self._last = -math.inf
        self.clear()

    @classmethod
    def configured(cls):
        if os.getenv("RMO_SOCIAL") == "1":
            return cls(expressive=os.getenv("RMO_EXPRESSION") == "1")
        return None

    @property
    def restrained(self):
        return (self.asleep or self.quiet or self.person in self.restrictions
                or (not self.person and bool(self.restrictions)))

    @property
    def quiet(self):
        return "quiet" in self.restrictions.values()

    def interrupt(self):
        self.clear()
        self._invite_until = -math.inf
        self.optional = False
        self.reason = "interrupted"

    def nap(self):
        self.interrupt()
        self._decline_until = -math.inf
        self.asleep = self.silent = True
        self.person = None
        self.reason = "nap"

    def wake(self):
        self.asleep = self.silent = False
        self.reason = "wake"

    def turn(self, text, person=None, alone=False, interrupted=False, *, familiar=False):
        accepting = self.invited and self._game_offer
        kind = intent(text, self.may_decline)
        self._invite_until = self._decline_until = -math.inf
        words = normalized(text)
        self.requested_activity = bool(_ACTIVITY.match(words) or
                                       kind == "resume" and re.search(r"\b(play|game|riddles?|trivia|dance)\b", words))
        now = self.clock()
        previous = self.person
        self.person = person if person and alone else None
        self.continuing = bool(self.person and previous == self.person and now - self._last < GUESS_S)
        if accepting and self.continuing and re.fullmatch(
                r"(?:yes|sure|okay|yeah|please|lets do it|id love to)(?: please| i would love that| id love that)?", words):
            self.requested_activity = True
        self._last = now
        # A conversational match can carry the tone, never access to private state.
        if interrupted or not (self.continuing or familiar) or kind != "answer":
            self.clear()
        self.silent = kind in {"quiet", "decline", "depart", "stop"}
        if kind == "decline" and words in ("no", "nope", "nah") and not self.continuing:
            # Cancel the outstanding offer, without attributing a refusal across speakers.
            kind = "stop"
        elif self.silent:
            if self.restrictions.get(self.person) != "quiet":
                self.restrictions[self.person] = kind
        elif kind == "resume":
            if self.person:
                self.restrictions.pop(self.person, None)
            self.silent = self.restrained
        elif self.quiet:
            self.silent = self.requested_activity or not _DIRECT.match(words)
        changed = previous and previous != self.person
        self.reason = (kind if self.silent and kind not in ("resume", "answer") else
                       "quiet" if self.quiet else "unavailable" if self.restrained else
                       "interrupted" if interrupted else "uncertain audience" if not self.person else
                       "speaker changed" if changed else kind)
        if self.reason == "answer" and None in self.restrictions:
            self.reason = "earlier anonymous boundary"
        self.optional = self.reason == "answer"
        return kind

    def clear(self):
        self._tone = (0., 0.)
        self._at = self.clock()

    def affect(self):
        age = self.clock() - self._at
        scale = math.exp(-max(age, 0) / 14) if age < 60 else 0
        return tuple(v * scale for v in self._tone)

    def feel(self, tag):
        if self.expressive and not self.restrained and tag in _TONE:
            self._tone = tuple(.32 * old + .68 * new for old, new in zip(self.affect(), _TONE[tag]))
            self._at = self.clock()

    def guidance(self):
        note = (" Your own reactions are yours. Never infer others' feelings from silence or appearance,"
                " seek reassurance or make someone responsible for your mood. Don't save passing feelings.")
        note += (" No changes to saved facts, voices, faces or messages are available this session."
                 " Never claim to save, forget or deliver one. Timers and reminders remain available.")
        if not self.optional:
            note += (" Answer only the current request. No unsolicited question, callback, message,"
                     " invitation or new activity. Don't assume a shared past.")
        if self.restrained:
            note += " Keep it to one short statement. No games, sound effects or gestures."
        energy, warmth = self.affect()
        if abs(energy) + abs(warmth) > .12:
            pace = "lively" if energy > .15 else "unhurried" if energy < -.15 else "steady"
            tone = "warm" if warmth > .15 else "subdued" if warmth < -.15 else "neutral"
            note += (f" Your last delivery still feels a little {pace} and {tone}."
                     " Let that color phrasing and punctuation if it fits, or let it pass.")
        return note

    @property
    def invited(self):
        return self.clock() < self._invite_until

    @property
    def may_decline(self):
        # A cut-off invitation can still be refused, never accepted.
        return self.clock() < self._decline_until

    def offered(self, text):
        # This only gates a subsequent refusal. It is no proof of delivery.
        if "?" in text and re.search(r"\b(?:want|like|shall|should|how about|ready for|another|play)\b", text, re.I):
            self._invite_until = self._decline_until = self.clock() + 15
            self._game_offer = bool(re.search(r"\b(?:play|game|riddles?|quiz|trivia)\b", text, re.I))

    def allow_daily(self, person, said):
        return (self.optional and not self.requested_activity and self.person == person
                and not any(line.move in _TONE for line in said)
                and sum(map(abs, self.affect())) < .2)

    def allow_memo(self, kind, active=False):
        if kind in ("timer", "remind", "cancel"):
            return True
        # No biometric, long-term identity or household edits in this trial.
        return (kind == "riddle" and not self.restrained and bool(self.person)
                and (self.requested_activity or active and self.continuing and self.optional))

    def filter_lines(self, lines, said):
        """Filter before playback AND history. Restricted turns get one direct answer."""
        for line in lines:
            if self.restrained:
                if said or not line.text:
                    continue
                text = re.split(r"(?<=[.!])\s+", line.text, maxsplit=1)[0]
                if "?" in text:
                    continue
                line = line._replace(text=text, move=None)
            elif not self.optional:
                if line.move in ("dance", "dance along") and not self.requested_activity:
                    continue
                if "?" in line.text and not self.requested_activity:
                    prefix = re.split(r"(?<=[.!])\s+", line.text.split("?")[0])[:-1]
                    if not prefix:
                        continue
                    line = line._replace(text=" ".join(prefix))
            yield line
