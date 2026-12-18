"""What RMO does with a line it heard, decided on this Mac before anything is sent.

RMO's mic is always on, and most of what it hears at the family table isn't for
it. Two things keep that on the Mac:

  the name gate   a line goes to Claude only if it has RMO's name in it, starts
                  within FOLLOW_UP_S after RMO last spoke (so "And tomorrow?"
                  needs no name), or was spoken over RMO. Anything else is
                  dropped: not sent, not kept, its words not logged.
  late follow-up  from FOLLOW_UP_S to LATE_S after RMO last spoke, a line with
                  no name goes to Claude only if its words look like someone
                  carrying on with RMO (`continues`): "Why?", "And then?", "What
                  about Germany?", "But how do you know?", "say that again",
                  a yes or no to a question RMO asked. The patterns decide
                  only what is sent. Whether
                  it is for RMO is Claude's to judge, as for any line without
                  the name, and its [quiet] closes this window too. Other talk
                  in that time stays on the Mac.
  nap mode        "Armo, go to sleep" and RMO stops reacting to anything except
                  "Armo, wake up". Both phrases are matched here, with the name
                  required, so "Sarah, go to sleep" does nothing.

  "not you"       "Armo, not you" (or "I wasn't talking to you", "never mind")
                  when RMO answers something that wasn't for it: it stops, says
                  nothing, and the follow-up window closes.

  looking         "Armo, what am I holding?": a line said to RMO by name that
                  plainly asks it to look gets one picture from the camera,
                  sent with it (`asks_to_look`).
                  The phrases are few and exact on purpose: a line that asks
                  some other way reaches Claude without a picture, and Claude
                  can ask for one (brain.py's [look]).

  guessing        while a riddle RMO told is open, a line with no name goes
                  to Claude if it starts within GUESS_S after RMO last spoke,
                  not FOLLOW_UP_S: people need time to think, and a guess
                  shouldn't need the name. Table talk in that time is sent
                  too, and Claude stays quiet for it. When the time runs out
                  RMO says so aloud (app.py), and guesses need the name again.

  said twice      someone who asks again while RMO is still working on its
                  answer gets one answer: the second line, the same word for
                  word and finished before RMO began to speak, goes nowhere
                  (`same_words`; the app keeps the time).

  stop dancing    while RMO dances along to music (dance.py) the song's own
                  words are in the air, so only a line with RMO's name goes
                  anywhere, or one that follows its name said alone (the app
                  sees to that). "Armo, stop dancing", or just "Armo, stop",
                  ends the dance here, without Claude (`stop_dancing`).

Claude still decides whether a line that passes the gate is really for RMO
(brain.py's [quiet]); when it isn't, the follow-up window closes at once.

Speech-to-text spells the name many ways. NAMES is every spelling seen in the
logs and in a test of 16 Mac voices (2026-12-06, see the README). "Reachy" is
there as a fallback; Whisper only writes it with the hint in listen.py.
"""

from __future__ import annotations

import os
import re

from .numbers import spoken_numbers

# 20 was tried first (2026-12-06): long enough that the table had moved on and RMO
# answered lines that weren't for it. A later follow-up just needs the name.
FOLLOW_UP_S = 10.0
# From FOLLOW_UP_S until this long after RMO spoke, a line that plainly carries on (`continues`) needs no name.
LATE_S = 25.0
# How long after RMO speaks a guess at its open riddle needs no name. Long
# enough to think one through; RMO says aloud when it is over.
GUESS_S = 120.0
# How long after the follow-up window runs out RMO may still mark it with its tone (close_tone.py). Later
# than this, someone was speaking when it ran out, and the moment has passed.
RAN_OUT_FRESH_S = 1.0

NAMES = ["armo", "arno", "anno", "arlo", "arvo", "amo", "ammo", "ormo", "armour", "armor", "armand", "arnold",
         "harlow", "remo", "elmo", "reachy mini", "reachy"]
_NAME = r"(?:" + "|".join(NAMES) + r")"
_HAS_NAME = re.compile(rf"\b{_NAME}\b", re.I)
_ONLY_NAME = re.compile(rf"\W*(?:(?:hey|hi|hello|ok|okay|oh|yo)\W+)?{_NAME}\W*", re.I)

_SLEEP = re.compile(r"\b(?:go (?:back )?to sleep|go to bed|take a nap|nap ?time|time (?:for|to) (?:a nap|nap|sleep|bed)"
                    r"|good ?night|night night)\b", re.I)
_WAKE = re.compile(r"\b(?:wake up|wakey|good morning|rise and shine|time to (?:wake|get) up)\b", re.I)
# Words that make it talk about sleep, not an order: "I need to go to sleep
# soon", "when do you go to sleep?". ("Can you go to sleep" is still an order.)
# Nor is a reminder or timer about bedtime: "remind me at nine to go to bed".
_NOT_AN_ORDER = re.compile(r"\b(?:i|i'm|i'll|we|we're|he|she|they|when|why|how|what|if|did|does|didn't|doesn't"
                           r"|remind|reminder|timer|alarm)\b", re.I)


_NOT_YOU = re.compile(r"\b(?:not you|not (?:talking|speaking) to you|not for you|not meant for you"
                      r"|(?:wasn't|weren't|was not|were not|isn't|aren't|am not|i'm not|we're not) (?:talking|speaking) to you"
                      r"|stay out of (?:it|this)|mind your own business)\b", re.I)
# "Never mind" only when it's the whole line: "never mind the weather, what
# time is it?" is a question.
_NEVER_MIND = re.compile(rf"\W*(?:(?:no|oh|ok|okay|sorry)\W+)*(?:{_NAME}\W+)?never ?mind(?:\W+{_NAME})?\W*", re.I)

# Asking RMO to use its eyes. Only phrases that can hardly mean anything else:
# "look left" is a move, "look up the weather" a search, "do you see my point?"
# and "did you see the game?" just talk, and "what color is the sky?" or "how
# many fingers does a sloth have?" need no camera.
_THING = r"(?:this|that|these|those|me|us|here)"
_LOOK = re.compile(
    r"\b(?:"
    rf"(?:look|looking|peek) at {_THING}\b(?! way)"
    rf"|(?:take|have) a (?:look|peek|picture|photo)(?:\W*$| at {_THING}\b)"
    r"|use your (?:camera|eyes)"
    rf"|(?:can|could|do) you see {_THING}\b"
    r"|can you see\W*$"
    r"|what (?:do|can) you see\b|(?:tell me|describe|say) what you(?: can)? see\b|\bsee (?:this|these)\W*$"
    r"|what (?:am i|are we|is (?:he|she)|are they) (?:holding|wearing|showing|pointing)"
    r"|what (?:am i|are we) doing(?: right)?(?: now)?\W*$"
    rf"|what(?:'s| is) (?:this|that)(?: thing| called)?(?:\W+{_NAME})?\W*$"
    r"|what(?:'s| is| do i have) in (?:my|his|her|our|their) hands?"
    r"|what(?:'s| is) (?:in front of (?:you|me)|behind me|next to (?:you|me)|beside (?:you|me))"
    r"|who(?:'s| is) (?:in front of you|in the room)"
    r"|what colou?r (?:is|are) (?:this|that|these|those|my)\b"
    r"|how (?:do (?:i|we)|does (?:this|my \w+)) look\b(?! (?:up|for|after|into|at|to you)\b)"
    r"|how many (?:\w+ ){0,3}(?:am i holding|do you see|can you see)"
    r"|how many fingers(?: am i| are we|\W*$)"
    r"|what does (?:this|that) say|read (?:this|that)(?: to me| for me| out loud)?\W*$"
    r")", re.I)
# Said to RMO, not about it: the name comes first (or after one word, "hey Armo"), or last.
_TO_RMO = re.compile(rf"^\W*(?:\w+\W+)?{_NAME}\b|\b{_NAME}\W*$", re.I)
_NOT = re.compile(r"\b(?:don't|do not|doesn't|didn't|never|not|stop|no need)\b", re.I)


# Ending the dance (while RMO dances along to music: dance.py). Either the
# line names the dancing, or stopping is all it says: "Armo, stop the pasta
# timer" is for Claude.
_STOP_DANCING = re.compile(r"\b(?:stop|quit|no more|enough|done) (?:dancing|the dance|the dancing|moving|wiggling)\b", re.I)
_JUST_STOP = re.compile(rf"\W*(?:(?:ok|okay|hey|and|now|please)\W+)*(?:{_NAME}\W+)?"
                        r"(?:(?:ok|okay|now|please|you can|you may|can you|could you|will you|that's|that is|that was)\W+)*"
                        r"(?:stop(?: it| that)?|enough|freeze|(?:hold|sit|be|stand) still)"
                        rf"(?:\W+(?:now|please|thanks|thank you|{_NAME}))*\W*", re.I)


_AMBIGUOUS = re.compile(r"\b(?:ammo|armou?r)\b", re.I)
_CALL = re.compile(r"^\W*(?:(?:hey|hi|hello|yo)\W+(?:ammo|armou?r)\b|(?:ammo|armou?r)[,!]\s+"
                   r"(?:can|could|please|would|what|how|are|do|wake|go|tell|look|stop)\b)", re.I)


def ambiguous_name(text: str) -> bool:
    """Don't mistake ordinary game vocabulary for an address, even on partial STT."""
    return (os.getenv("RMO_PHASE_1B1") == "1" and bool(_AMBIGUOUS.search(text))
            and not _CALL.match(text) and not _HAS_NAME.search(_AMBIGUOUS.sub(" ", text)))


def has_name(text: str) -> bool:
    return bool(_HAS_NAME.search(text)) and not ambiguous_name(text)


def only_name(text: str) -> bool:
    """Just the name, perhaps after "hey": someone getting RMO's attention."""
    return bool(_ONLY_NAME.fullmatch(text)) and not ambiguous_name(text)


def nap_command(text: str) -> str | None:
    """"sleep" or "wake" if the line orders RMO, by name, to nap or wake up."""
    if not has_name(text):
        return None
    for order, pattern in (("wake", _WAKE), ("sleep", _SLEEP)):
        m = pattern.search(text)
        if m and not _NOT_AN_ORDER.search(text[: m.start()]):
            return order
    return None


def not_you(text: str) -> bool:
    """The line tells RMO that what it answered wasn't meant for it. The app
    acts on it only when the line has RMO's name, is a follow-up, or was spoken
    over RMO: the same lines that would otherwise go to Claude."""
    return bool(_NOT_YOU.search(text) or _NEVER_MIND.fullmatch(text))


def stop_dancing(text: str) -> bool:
    """The line tells RMO to stop dancing. The app asks only while RMO is
    dancing along, and only about a line that is for RMO: one with its name,
    or one that follows its name said alone. "Armo, don't stop dancing!"
    doesn't, and neither does talk about stopping ("why did you stop
    dancing?"): that goes to Claude, like any other line."""
    order = _STOP_DANCING.search(text)
    before = text[: order.start()] if order else ""
    return bool(_JUST_STOP.fullmatch(text) or (order and not _NOT.search(before) and not _NOT_AN_ORDER.search(before)))


# Someone thinking aloud: "hmm", "um", "mm", "oh". A word joined by a hyphen
# is left whole, so "mm-hmm" and "uh-huh" stay what they are: a yes or a no.
_THINKING = re.compile(r"h+m+|m{2,}|u+[hm]+|e+r+m*|a+h+|o+h+")


def thinking_sound(text: str) -> bool:
    """The line is nothing but the sounds people make while they think or
    take something in. Nobody is asking RMO anything, so it neither stops
    what RMO is saying nor goes to Claude."""
    words = [word.strip(".,!?…\"'") for word in text.lower().split()]
    return bool(words) and all(_THINKING.fullmatch(word) for word in words)


def _words(text: str) -> list[str]:
    return re.sub(r"[^\w\s]", "", _HAS_NAME.sub(" ", spoken_numbers(text).lower())).split()


def normalized(text: str) -> str:
    """A line's words without capitals, punctuation, RMO's name or a greeting in front."""
    words = " ".join(_words(text.replace("’", "'")))
    return re.sub(r"^(?:(?:hey|hi|hello|ok|okay|oh|yo|rmo) )+", "", words)


# How a line that asks something begins; a line that asks RMO to say it again; one that starts with somebody else.
_QUESTION = re.compile(
    r"(?:(?:and|but|so|then|well|now|wait|yeah|also) )*(?:what|whats|whatd|when|where|why|"
    r"who|whos|how|which|whose|will|could|would|do|does|did|didnt|can|is|isnt|are|was|were|"
    r"should|have|has|tell me|explain|show me|try again|repeat|say that again)\b")
_REPEAT = re.compile(
    r"(?:(?:sorry|please|wait) )?(?:(?:can|could|would|will) you )?(?:please )?"
    r"(?:what(?: did|d) you (?:just )?say|what were you (?:just )?saying|"
    r"do you remember what you (?:just )?said|repeat(?: that| it| yourself)?|"
    r"say (?:that|it) again|come again|finish (?:that|your thought))(?: please)?")
_OTHER = re.compile(r"^(?:hey )?(?:mom|dad|mama|papa|alexa|siri|google|guys|everybody)\b")
_GO_ON = ("why", "why not", "how so", "and then", "what next")
_ANSWER = re.compile(r"(?:yes|yeah|no|nope|it|that|i think)\b")
_AND = re.compile(r"(?:and|but) (.+)")
_WHAT_ABOUT = re.compile(r"(?:(?:and|but) )?(?:what|how) about \S")


def continues(text: str, asked: bool = False) -> bool:
    """The line's words look like someone carrying on with RMO a little after
    it spoke:

      - asking it to say that again ("What did you say?", "Say that again")
      - "Why?", "Why not?", "How so?", "And then?", "What next?", and nothing more
      - "What about ...", "How about ..."
      - a question that starts with "and" or "but" ("And tomorrow?", "But how do you know?")
      - when RMO's last reply `asked` something, a line that starts like an answer ("Yes", "No", "I think", "It", "That")

    and never one that starts with somebody else ("Mom, ..."). This only picks
    what may be sent: Claude judges whether it is for RMO.

    The household trial's list (continuity.py's `late_reply`) was wider: any
    question starting with "so", "then", "did you", "can you", "are you" and
    the like, and remarks such as "it didn't". Those are how people at a table
    talk to each other ("Did you feed the cat?", "So how was school today?"),
    and a line that says "you" is the kind Claude answers, so they are left
    out here: such a line needs the name."""
    words = normalized(text)
    if not words or _OTHER.search(words):
        return False
    if _REPEAT.fullmatch(words) or words in _GO_ON or _WHAT_ABOUT.match(words) or (asked and _ANSWER.match(words)):
        return True
    rest = _AND.fullmatch(words)
    return bool(rest and (text.rstrip().endswith("?") or _QUESTION.match(rest[1])))


def same_words(a: str, b: str) -> bool:
    """The same line twice, word for word. Capitals and punctuation don't
    count, and neither does RMO's name: speech-to-text spells it many ways,
    and someone asking again often leaves it out. A number counts the same in
    digits and in words: on the robot the same voice saying "Count to three"
    twice was written "Count to 3." and "Count to three." (2026-12-07)."""
    return _words(a) == _words(b) != []


def asks_to_look(text: str) -> bool:
    """The line is said to RMO by name and plainly asks it to look, so a
    picture can go to Claude with it. "Dad, don't ask Armo to take a picture"
    is neither."""
    asked = _LOOK.search(text)
    return bool(asked and _TO_RMO.search(text) and not _NOT.search(text[: asked.start()]))


class Gate:
    """Whether a line may go to Claude. Times are time.monotonic()."""

    def __init__(self, follow_up_s: float = FOLLOW_UP_S, guess_s: float = GUESS_S):
        self.follow_up_s = follow_up_s
        self.guess_s = guess_s
        self._open_until = 0.0
        self._reply_until = 0.0
        self._asked = False  # RMO's last reply had a question in it
        self._guess_until = 0.0  # 0: nobody is being waited on for a guess
        self._unmarked = False  # a follow-up window was opened, and RMO hasn't marked its end (`ran_out`)

    def spoke(self, now: float, guessing: bool = False, asked: bool = False) -> None:
        """RMO finished speaking: follow-ups may come, and for a while after
        them lines that plainly carry on (`late`). With `guessing` (a riddle
        is open, and RMO is listening for guesses) so may guesses, for
        longer. `asked`: what RMO just said had a question in it."""
        self._open_until = now + self.follow_up_s
        self._guess_until = now + self.guess_s if guessing else 0.0
        self._reply_until = now + LATE_S
        self._asked = asked
        self._unmarked = True

    def recent_reply(self, started):
        return started < self._reply_until

    def late(self, text: str, started: float) -> bool:
        """A line with no name, begun after the follow-up window and within
        LATE_S of RMO speaking, whose words carry on (`continues`): it may go
        to Claude, which judges whether it is for RMO."""
        return started < self._reply_until and continues(text, self._asked)

    def called(self, now: float) -> None:
        """Someone said just RMO's name: follow-ups may come. The time for
        guessing isn't started again, because RMO said nothing."""
        self._open_until = now + self.follow_up_s
        self._unmarked = True

    def quiet(self) -> None:
        """Claude judged the last line wasn't for RMO: no more follow-ups.
        People thinking aloud over a riddle can still guess."""
        self._reply_until = self._open_until = 0.0
        self._unmarked = False

    def close(self) -> None:
        """Nothing more without the name: someone said "not you", or RMO is
        going to sleep."""
        self._reply_until = self._open_until = self._guess_until = 0.0
        self._unmarked = False

    def ran_out(self, now: float) -> bool:
        """The follow-up window has just run out by itself, and RMO hasn't
        marked it yet (`marked`). Not when it was closed (`quiet`, `close`),
        not while a guess is waited for (`waited_out` is for that), and not
        once RAN_OUT_FRESH_S have passed."""
        return self._unmarked and self._guess_until == 0.0 and 0.0 <= now - self._open_until <= RAN_OUT_FRESH_S

    def marked(self) -> None:
        """RMO has let the room know that the follow-up window ran out."""
        self._unmarked = False

    @property
    def open_until(self) -> float:
        """Until when a line needs no name: a follow-up, or a guess."""
        return max(self._open_until, self._guess_until)

    def waited_out(self, now: float) -> bool:
        """The time for guessing has run out, and RMO hasn't said so yet."""
        return 0.0 < self._guess_until <= now

    def passes(self, text: str, started: float, interrupted: bool = False) -> str | None:
        """Why the line may go to Claude ("name", "spoken over RMO",
        "follow-up", "guess"), or None if it stays here. `started` is when the
        person began speaking."""
        if has_name(text):
            return "name"
        if interrupted:
            return "spoken over RMO"
        if started < self._open_until:
            return "follow-up"
        if started < self._guess_until:
            return "guess"
        return None
