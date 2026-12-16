"""Short-lived conversational cues. No files, audio, model calls or profile edits."""
import re
import time
from datetime import datetime, timedelta

from .gate import ambiguous_name
from .numbers import spoken_numbers
from .social import normalized

# Topic labels are deliberately drawn from a closed vocabulary. Never put a
# previous person's text or a free-form answer in an uncertain audience prompt.
_TOPICS = {
    "head movement": r"head|nod|nodding|shaking|tilt|neck|motors",
    "antennas": r"antenna|antennas|wiggle",
    "dance": r"dance|dancing",
    "exploring": r"explorer|exploring|explore",
    "weather": r"rain|snow|snowflakes|weather|forecast",
    "sleep and waking": r"wake|woke|awake|nap|sleep",
    "story": r"story|pretend|imaginary|character",
    "space": r"space|stars|planets|moon|mars",
    "music": r"song|sing|music|melody|rhythm",
    "colors": r"colors?|colours?",
    "jokes": r"joke|punchline|pun",
    "animals": r"pets?|cats?|dogs?|animals?",
    "food": r"food|cooking|recipe|baking",
    "games": r"game|play|riddle|quiz|trivia",
}
_QUESTION = re.compile(
    r"(?:(?:and|but|so|then|well|now|wait|yeah|also) )*(?:what|whats|whatd|when|where|why|"
    r"who|whos|how|which|whose|will|could|would|do|does|did|didnt|can|is|isnt|are|was|were|"
    r"should|have|has|tell me|explain|show me|try again|repeat|say that again)\b")
_REPEAT = re.compile(
    r"(?:(?:sorry|please|wait) )?(?:(?:can|could|would|will) you )?(?:please )?"
    r"(?:what(?: did|d) you (?:just )?say|what were you (?:just )?saying|"
    r"do you remember what you (?:just )?said|repeat(?: that| it| yourself)?|"
    r"say (?:that|it) again|come again|finish (?:that|your thought))(?: please)?")
_FEEDBACK = re.compile(r"\b(?:it|that|you|your head|your antennas?) (?:did|didnt|doesnt|moved|never|worked|still|stayed|was|is|are)\b|"
                       r"\b(?:i like|i love|nice|good|great) (?:how |your |that |job|one)")
_OTHER = re.compile(r"^(?:hey )?(?:mom|dad|mama|papa|alexa|siri|google|guys|everybody)\b")
_DEMO = re.compile(
    r"(?:please )?(?:(?:can|could|would|will) you )?(?:please )?(?:show me )?"
    r"(?:(?P<nod>nod(?:ding)?(?: your head)?|(?:move|tilt) your head up and down)|"
    r"(?P<shake>shak(?:e|ing)(?: your head)?|(?:move|turn)(?: your head)? (?:from )?side to side)|"
    r"(?P<look>look (?:up|down|left|right)))(?: again)?(?: please)?")
# A fictional object may be recalled by its explicit name later. Require an
# object and naming in one sentence or two adjacent sentences. Store no prose.
_CHARACTER = re.compile(
    r"\b(?:my|the|a|an) (lamp|robot|spaceship|cloud|star|toy|teddy bear|penguin|dragon|snowflake|teapot|"
    r"moon|chair|dinosaur|owl|rock|tree|toaster|sock|book|comet|unicorn|bunny|duck|clock|pillow)"
    r"(?:[.!?,]? (?:and )?(?:(her|his|its|their) name is|called|named|I (?:call|named) (?:it|her|him|them))) "
    r"([A-Z][a-zA-Z]{1,20})\b", re.I)


_DIAGNOSIS = re.compile(
    r"\b(?:my|the|armos|armo's) (?:head |neck )?(?:motors?|neck|head|servo|cable|joints?)\b.{0,55}"
    r"\b(?:stuck|jammed|broken|unplugged|faulty|not working|not getting the message)\b|"
    r"\bmove tags?\b|\b(?:check|unplug|reconnect|plug in)\b.{0,28}\b(?:my|the) cable\b|"
    r"\brestart\b.{0,35}\b(?:head|motor|neck)\b", re.I)
_CLAIM = re.compile(
    r"\b(?:armo is|i am|i'm|i just|armo just) (?:nodding|nodded|shaking|shook|tilting|turning|looking (?:up|down))\b|"
    r"\b(?:my|armo's) (?:head|motors?) (?:did not move|didn't move|moved|stayed still)\b", re.I)


class Conversation:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.started = self.awake = clock()
        self.start_time = datetime.now()
        self.woken = False
        self.wake_time = self.start_time
        self.motion = lambda: ""
        self.can_demo = False
        self.characters = {}
        self.reset()

    def reset(self):
        self.last = -float("inf")
        self.anchor = None
        self.topics = []
        self.own_color = None
        self.question = False
        self.pending = None
        self.direct = self.same = False
        self.note = ""
        self.repeat = None
        self.character = None
        self.retry = False

    def started_at(self, start):
        self.start_time -= timedelta(seconds=self.started - start)
        self.awake = self.started = start
        self.wake_time = self.start_time

    def wake(self):
        self.reset()
        self.woken = True
        self.awake = self.clock()
        self.wake_time = datetime.now()

    def matches(self, voice, face):
        return bool(self.anchor and self.anchor in (voice, face) and self.clock() - self.last < 120)

    def begin(self, text, voice, face, social, named, interrupting, names=()):
        now = self.clock()
        if now - self.last >= 120 or social.silent or social.restrained:
            self.reset()
        words = normalized(text)
        if social.silent:
            return
        if social.restrained:
            self.direct = bool(_QUESTION.match(words) or text.rstrip().endswith("?"))
            return
        self.same = self.matches(voice, face)
        if not self.same and (voice or face):
            self.anchor = voice or face
        recent = now - self.last < 45
        repeat = bool(_REPEAT.fullmatch(words))
        previous_character = self.character
        self.character = next((value for name, value in self.characters.items()
                               if name in words.split()), None)
        if (not self.character and recent and (self.same or not (voice or face))
                and re.search(r"\b(she|her|he|him|they|their)\b", words)):
            self.character = previous_character
        question = bool(_QUESTION.match(words) or text.rstrip().endswith("?"))
        # Identity helps interpret a reply. It cannot by itself turn a side
        # conversation into a request or override a model's silence verdict.
        short_answer = self.question and (len(words.split()) <= 3 or
                                          re.match(r"^(yes|no|yeah|nope|i think|it did|it didnt)\b", words))
        addressed = named or (recent and (question or short_answer or _FEEDBACK.search(words)
                                          or self.character or repeat or _DEMO.fullmatch(words)))
        # A question in the open gate is a reply unless explicitly addressed
        # elsewhere. Even a new or unrecognized person may join the subject.
        # Check local names only for direct address, never send the roster.
        other = _OTHER.search(words) or any(
            re.match(rf"^(?:hey )?{re.escape(name)}\s*,", text.strip(), re.I)
            or re.search(rf",\s*{re.escape(name)}[?!.]*$", text.strip(), re.I)
            for name in names)
        self.direct = bool(words and (named or not other) and not ambiguous_name(text) and
                           (addressed or (not named and not interrupting and question)))
        self.retry = self.direct and question and not (self.character or _FEEDBACK.search(words))
        self.repeat = None
        if self.pending:
            owner, line, deadline = self.pending
            if self.direct and now < deadline and repeat and owner and owner == social.person:
                self.repeat = line
            self.pending = None
        cues = []
        if other and not named:
            cues.append("This sounds addressed to someone else. Stay quiet.")
        elif self.same:
            cues.append("Assume the same conversational partner. Do not ask them to identify themselves.")
        elif recent:
            cues.append("Possibly another speaker. Continue the subject without attributing earlier words to them.")
        if recent and self.topics:
            cues.append("Recent subject: " + ", ".join(self.topics) + ".")
        if recent and self.own_color:
            cues.append(f"You just described your favorite color as {self.own_color}.")
        if recent and self.question:
            cues.append("You just asked a question. Treat a short reply as a possible answer.")
        if self.character:
            obj, name, pronoun = self.character
            cues.append(f"In your pretend story {name} is the {obj} ({pronoun}). Keep that fiction consistent.")
        if self.direct:
            cues.append("This turn is directed to you. Respond aloud even without a name or recognition. "
                        "Never use [quiet] here. If context is missing ask briefly for clarification.")
        if repeat and not self.repeat:
            cues.append("If you cannot repeat safely, ask for the topic. Do not say nobody heard you.")
        self.note = " ".join(cues)

    def check_motion(self, lines, said):
        """Block unsupported mechanical diagnoses before voice and history."""
        for line in lines:
            if _DIAGNOSIS.search(line.text):
                if not said:
                    yield line._replace(text="I can't tell what happened to the movement.", move=None)
                continue
            if _CLAIM.search(line.text) and not re.search(r"looking up (?:the|a|an|some) ", line.text, re.I):
                yield line._replace(text="I'll try that movement now." if line.move else
                                    "I can't tell exactly how far my head moved.")
            else:
                yield line

    def context(self):
        now = self.clock()
        cause = ("Last wake was a spoken wake command. Caller unknown." if self.woken else
                 "This was an app start, not a spoken wake command. Initiator unknown.")
        return (f"App started at {self.start_time:%H:%M} local time, {int(now-self.started)} seconds ago. "
                f"Awake this session for {int(now-self.awake)} seconds. {cause} "
                "Distinguish a requested gesture from measured motion. Pose changes can include tracking. "
                "Say you are trying. Never assert visible success, a hardware fault or a cause from a request. "
                "Accept corrections. Do not suggest repairs, disclose internal tags or invent diagnostics. "
                "Use [yes] for nodding, [no] for shaking and one directional look per gesture. "
                "Keep imaginary companions playful, not claims of actual events. "
                "You cannot learn by watching or store a new movement in this version. "
                + self.motion() + " " + self.note)

    def remember(self, answer, complete):
        if not answer:
            return
        self.last = self.clock()
        self.question = complete and "?" in answer
        self.topics = [label for label, pattern in _TOPICS.items()
                       if re.search(rf"\b(?:{pattern})\b", answer, re.I)][:3]
        self.own_color = None
        if complete:
            color = re.search(r"\b(?:my|armo's) favou?rite colou?r is "
                              r"(red|orange|yellow|green|blue|purple|pink|black|white|teal)\b", answer, re.I)
            if color:
                self.own_color = color[1].lower()
            match = _CHARACTER.search(answer)
            if match:
                obj, pronoun, name = match.groups()
                self.character = (obj.lower(), name, (pronoun or "unspecified").lower())
                self.characters[name.lower()] = self.character
                if len(self.characters) > 8:
                    self.characters.pop(next(iter(self.characters)))

    def cut(self, owner, answer):
        self.question = False
        self.own_color = None
        # Only an explicit repeat from the same fully verified audience can
        # retrieve free text. No tags, actions, replays into the daily diary.
        self.pending = (owner, answer[:500], self.clock() + 45) if owner and answer else None

    def late_reply(self, text):
        # Short extension only for clear continuations, not a second general
        # name-free listening window. Called after the normal gate expires.
        words = normalized(text)
        if _OTHER.search(words) or not words:
            return False
        return bool(_REPEAT.fullmatch(words) or words in ("why", "why not", "how so", "and then", "what next")
                    or re.match(r"(?:it|that|your head) (?:did not|didnt|did|never|still|worked|moved)\b", words)
                    or any(name in words.split() for name in self.characters)
                    or (self.question and re.match(r"^(?:yes|yeah|no|nope|it|that|i think)\b", words))
                    or re.match(r"^(?:and|but|so|then|what about|how about|why did you|who told you|"
                                r"what do you|can you|could you|would you|did you|are you)\b", words)
                    and (_QUESTION.match(words) or text.endswith("?")))

    def demonstration(self, text):
        if not self.can_demo or not self.direct:
            return None
        match = _DEMO.fullmatch(normalized(text))
        if match:
            return match["look"] or ("yes" if match["nod"] else "no")
        return None

    def local(self, text):
        """Respond directly to requests about this session without guessing a cause."""
        if not self.direct:
            return None
        words = normalized(text)
        if re.fullmatch(r"(?:so )?how long (?:have you been|are you|have you been up and) (?:awake|up|running|on)", words):
            seconds = int(self.clock() - (self.started if 'running' in words else self.awake))
            if seconds < 60:
                duration = "less than a minute"
            else:
                minutes = seconds // 60
                duration = f"about {minutes} minute" + ("s" if minutes != 1 else "")
            state = "running" if "running" in words else "awake"
            return spoken_numbers(f"Armo has been {state} for {duration}.")
        if re.fullmatch(r"(?:when|what time) did you (?:wake up|start up|start)", words):
            start = "start" in words
            at = self.start_time if start else self.wake_time
            event = "started" if start or not self.woken else "woke up"
            return spoken_numbers(f"Armo {event} at {at:%I:%M %p} on {at:%A}.")
        if re.fullmatch(r"(?:who (?:told|asked|commanded) you to wake up|who woke you(?: up)?|"
                        r"did you wake (?:yourself up|up (?:by yourself|on your own)))", words):
            if self.woken:
                return "I heard a wake-up request, but I don't know who said it."
            return "My app started up. Armo doesn't know who started it."
        return None

    def fallback(self, text):
        if self.character:
            obj, name, pronoun = self.character
            detail = {"her": "She's", "his": "He's"}.get(pronoun, "That's")
            return f"{name}? {detail} my imaginary {obj} friend!"
        if _FEEDBACK.search(normalized(text)) or self.question:
            return "Thanks for telling me. Armo heard you."
        return "Armo heard you. Could you say that another way?"
