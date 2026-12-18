"""RMO's conversation app: listen, think, speak, in RMO's own voice.

    listen  Silero VAD finds the end of the turn; Whisper turns it into text
            (a line that sounds unfinished gets longer to go on: listen.py)
    gate    on this Mac: a line with no name, outside the follow-up window,
            stops here; "Armo, go to sleep" starts a nap (gate.py). So does a
            line said twice while RMO was working on its answer: one answer
    think   Claude, with RMO's personality, streamed a sentence at a time
    speak   each sentence in RMO's voice (rmo_tts.py), queued on the robot's
            speaker while the next one is made. A sentence the speaker has
            run out waiting for (the first of a reply, a long one after a
            short one) plays while it is still being made, unless it is short
    move    the body follows along by itself (motion.py): antennas in an
            open V while a line needs RMO's name, up while it doesn't, one up
            and trembling while RMO thinks. Hearing its name as a line begins,
            RMO looks up and turns to the speaker (listen.py's `on_name`). A
            sentence that starts with a tag such as [laugh] also gets that
            move (moves.py), started as the sentence starts playing
    sounds  [sound: cow] in a reply plays that clip (sounds.py) where the tag
            stands, queued on the speaker between the sentences around it.
            Three of RMO's own beeps play by themselves: a ding before a due
            timer or reminder, power down after the nap line, power up
            before the wake line
    hum     when Claude has written nothing two seconds after it was asked,
            RMO says "hmm" once, in a clip of its own voice (hum.py), so that
            a slow answer isn't taken for a line RMO didn't hear. Only for a
            line with its name
    tone    when the ten seconds in which a line needs no name run out and
            nobody has spoken, RMO plays two soft falling notes, once
            (close_tone.py), as its antennas drop: in a dim room nobody sees
            them. Not when the listening ended some other way, and not
            while a guess is waited for
    notes   a reply that ends with [remember: ...] or [forget: ...] changes
            what RMO knows about the family from one conversation to the next
            (memory.py); the tags are never spoken
    words   the family's own words (words.py) are in Whisper's hint, go to
            Claude with each message, and are read by the voice from a
            spelling by sound where they have one. [word: ...] and [say: ...]
            in a reply teach RMO one, or how to say one
    riddles a reply that ends with [riddle: 12] tells one from RMO's bank
            (riddles.py). Until it is solved, a guess needs no name for two
            minutes after RMO speaks, not ten seconds (gate.py). RMO says so
            when it tells the riddle, and says by itself when that time has
            run out, so that a robot waiting for a guess isn't taken for one
            that has stopped working
    trivia  questions on a topic someone names are written ahead by a
            stronger model, on a thread of its own, and none is asked twice
            (trivia.py). RMO says that it is thinking some up, asks the first
            one by itself when they are ready, and listens for answers as for
            a riddle
    daily   one question that RMO's voice asks one person once a day, added
            by code as the last sentence of the first reply to a message in
            their voice (daily.py). Claude doesn't write it
    again   when RMO asks someone to say a line again, that line's sound is
            kept on this Mac (again.py), so that a change to the hearing can
            be tried on the lines that went wrong. Never a line that wasn't
            sent to Claude
    timers  a reply that ends with [timer: ...] or [remind: ...] sets one
            (timers.py). When it comes due RMO says so by itself, in the next
            moment nobody is speaking, napping or not, and once more half a
            minute later unless someone answers
    eyes    "Armo, what am I holding?": RMO holds its head still, takes one
            picture (camera.py) and sends it to Claude with the line. Only
            for a line that passed the gate and asked to look, so never during
            a nap, for a dropped line, or by itself
    weather the forecast for RMO's home is read on this Mac every half hour
            (weather.py) and goes to Claude with each message, so the weather
            there needs no web search
    faces   while awake RMO's head follows the nearest face (the daemon's own
            tracking, switched by motion.py). For a line that reaches Claude,
            faces.py checks on this Mac whether the camera sees someone who
            asked RMO to learn their face, and Claude is told the name.
            "Armo, this is Kim, remember my face" learns one. During a nap the
            camera isn't read at all
    voices  for a line that reaches Claude, voices.py checks on this Mac
            whether it is in the voice of someone who asked RMO to learn
            theirs, and Claude is told the name. "Armo, learn my voice": RMO
            asks the person to talk for about ten seconds, and the next lines
            that pass the gate are listened to for the voice only. Their words
            aren't sent to Claude or logged

    dancing "Armo, dance to the music": a reply that starts with [dance along]
            has RMO listen for the beat of music in the room (beat.py) and
            move in time to it while it listens (dance.py), for as long as
            the music plays. Meanwhile only a line with RMO's name goes
            anywhere, or one that follows its name said alone: the rest is
            the song. "Armo, stop dancing" ends it at
            the gate; so does a nap. When the music stops, or no beat is
            found, RMO says so by itself and stops

The listener (listen.py) runs on its own thread the whole time. When someone
talks over RMO it empties the speaker; this thread then sees `mic.stopped` and
waits for what the person said. If that was only a thinking sound ("hmm",
"um") or had no words, RMO goes on from the sentence that was cut (from the
last pause in it that was heard, or from its start). Otherwise
it drops the rest of the reply, keeps only the words that were heard as RMO's
reply in Claude's history (the sentence it was about to say is kept beside
them, marked as unheard), and what the person said is the next turn.

RMO's turn begins when it starts on its answer (`mic.answering`), so all of
that holds before its first sound too: someone who goes on talking while RMO
is thinking stops an answer nobody has heard yet, and their line is answered
with the one before it in Claude's history. And RMO never begins to speak
into a line someone has just begun (`_let_finish`).

Every turn logs its time to first word: from the moment the person stopped
talking to the moment RMO's first sentence starts playing, split into the
end-of-turn wait, speech-to-text, Claude and the voice.

The daemon starts this through the small launcher in ../launcher (see the
README). To run it by hand, with the daemon running:
    cd personalities/rmo && .venv/bin/python -m rmo_chat
"""

from __future__ import annotations

import logging
import math
import random
import threading
import time
from collections import deque
from typing import NamedTuple

import anthropic
import numpy as np
from reachy_mini import ReachyMini, ReachyMiniApp
from reachy_mini.reachy_mini import (INIT_ANTENNAS_JOINT_POSITIONS, INIT_HEAD_POSE, SLEEP_ANTENNAS_JOINT_POSITIONS,
                                     SLEEP_HEAD_POSE)
from reachy_mini.utils.interpolation import distance_between_poses

from rmo_tts import SAMPLE_RATE, SENTENCE_GAP_S, RMOVoice, pick_up, split_sentences

from .again import Again
from .ambient import Ambient
from .brain import CITY, Brain, Line
from .camera import Camera, slow_in_dim_light
from .close_tone import load as load_close_tone
from .daily import Daily
from .diary import Diarist, Days, Diary, Earlier, write_earlier, write_entry
from .dance import LINES as DANCE_LINES
from .dance import STOPPED as DANCE_STOPPED
from .dance import DanceAlong
from .ear import Ear
from .expression import Mood
from .faces import Faces
from .gate import (Gate, ambiguous_name, asks_to_look, has_name, nap_command, not_you, only_name, same_words, stop_dancing,
                   thinking_sound)
from .hearing import Hearing, HearingStats, incidental
from .hum import WAITS, Hum
from .hum import load as load_hums
from .likes import Likes
from .listen import Listener, Turn, hint
from .memory import MAX_SELF, SELF_HEADER, SELF_PATH, Notes
from .messages import PATH as MESSAGES_PATH, Messages
from .motion import SPEAKING, STILL, THINKING, Motion, daemon_sees_face
from .moves import ALONG, Moves
from .riddles import Riddles
from .robot_audio import RobotAudio
from .social import Social, intent
from .sounds import load as load_sounds
from .timers import Timers
from .trivia import SessionTrivia, Trivia
from .voices import Voices
from .weather import LAT, LON, Forecast
from .words import Words
from .yamnet import Yamnet

log = logging.getLogger("rmo")

# No sentences of one or two words: the pitch guard misreads them (see brain.py).
GREETINGS = [
    "Hello, hello, Armo is awake and ready to talk!",
    "Beep boop, Armo is here. What shall we talk about today?",
    "Ding, Armo is awake. Hello, my friends!",
]
ANNOUNCEMENTS = tuple(line for line in GREETINGS if "?" not in line)
TROUBLE = "Oh no. Armo's thinking cable is all tangled. Can you say that again?"
NAP_LINES = [
    "Okay, nap time for Armo. Say Armo, wake up, when you want me back!",
    "Good night, good night. Armo will sleep until someone says Armo, wake up.",
]
WAKE_LINES = [
    "Beep boop, Armo is awake again! What did I miss?",
    "Good morning, good morning! Armo had a very nice nap.",
]
# Said when the time for guessing a riddle runs out (gate.py's GUESS_S), so
# that people know RMO is still there, and that a guess needs its name now.
DONE_WAITING = [
    "Okay, Armo stops listening for answers now. Say Armo first when you have one!",
    "Armo is done waiting for now. The question is still open, so say Armo with your answer!",
]
# A due timer's line is made this long before its time, so it's said on time:
# the voice takes 1.3 to 2.5 seconds to make one.
PREPARE_S = 4.0
# Stopped by someone's voice, RMO waits this long for them to finish, to learn
# whether it was only a thinking sound. A "hmm" is over well before: about a
# second, counting the quiet that ends a turn. Still talking after this, they
# meant to interrupt. (Once the answer has begun, and in the household trial. Before it begins: `_more`.)
HOLD_S = 2.5
# Before the answer begins nothing has been heard, so the question RMO accepted stays open: speech that stops
# it then is waited out to its end, and its words are added to the same exchange for one answer to all of it
# (`_more`). At most this many times for one exchange: past that, what people go on to say is no longer sent
# to Claude. (It can still hold RMO back: the limit is on what is sent, not a promise that RMO gets to speak.)
MAX_MORE = 3
# Stopped, and at least this long later nobody is speaking and no line has come of it: it was only a noise.
SETTLE_S = 1.0
# A sound is heard about this long after it was queued, less the moment the
# speaker takes to go silent (robot_audio.py): what RMO had queued for the last
# tenth of a second before it was stopped, nobody heard.
SPEAKER_DELAY_S = 0.1
# RMO keeps back a sound that would break a silence while someone has just begun to make one, for no longer
# than this. Speech stops RMO within a third of a second (listen.py's BARGE_IN_S); a sound that still hasn't
# is a noise that goes on (a tap running, a TV), and waiting it out would leave RMO silent.
LET_FINISH_S = 1.0
DUE_MOVE = "excited"
# RMO's own beeps, which the app plays by itself (the clips are in sounds/).
DUE_SOUND, NAP_SOUND, WAKE_SOUND = "ding", "power down", "power up"


class RMOChat(ReachyMiniApp):
    custom_app_url: str | None = None

    def run(self, reachy_mini: ReachyMini, stop_event: threading.Event) -> None:
        t0 = time.monotonic()
        camera = Camera(reachy_mini.media)  # first: the SDK has been reading the camera since it connected
        # Early, so the forecast is there by the time someone can ask.
        forecast = Forecast(LAT, LON).start() if CITY and LAT and LON else None
        if forecast is None:
            log.info("no forecast for home (it needs RMO_CITY, RMO_LAT and RMO_LON): RMO searches for the weather")
        words = Words()
        voice = RMOVoice()
        voice.say_as = words.say_as
        voice.warm_up()
        listener = Listener(words)
        listener.warm_up()
        moves = Moves()
        sounds = load_sounds()
        notes = Notes()
        timers = Timers()
        faces = Faces()
        try:
            faces.reader.warm_up()
        except Exception as e:  # the models aren't on this Mac and can't be fetched: RMO works without
            log.warning("can't load the face models (%s): RMO will know nobody by sight", e)
            faces = None
        try:
            voices = Voices()
            voices.reader.warm_up()
        except Exception as e:  # the same for the voice model
            log.warning("can't load the voice model (%s): RMO will know nobody by voice", e)
            voices = None
        riddles = Riddles()
        # The writer's persistent cache includes previous players' wishes.
        trial = Social.configured()
        # Separate public release announcements from the private family mailbox.
        self.updates = Messages(MESSAGES_PATH.with_name("app_updates.json")) if trial else None
        trivia = SessionTrivia(stopping=stop_event.is_set) if trial else Trivia()
        dance = DanceAlong()
        days, diary = Days(), Diary()
        brain = Brain(notes, timers, faces, voices, tags=moves.tags + list(ALONG), forecast=forecast,
                      sounds=list(sounds), words=words, riddles=riddles, trivia=trivia, daily=Daily(),
                      me=Notes(SELF_PATH, MAX_SELF, SELF_HEADER), days=days, diary=diary,
                      messages=None if trial else Messages(), social=trial,
                      likes=None if trial else Likes(),  # the trial lets no reply change what RMO keeps
                      earlier=None if trial else Earlier(days))  # and is shown nothing of earlier talk
        brain.dancing = lambda: dance.on
        # Expression by itself (RMO_EXPRESSION=1). In the household trial, the trial has its own.
        brain.mood = None if trial else Mood.configured()
        log.info("ready in %.1fs (model %s, effort %s, %d moves, %d sounds, %d notes, %d words, %d timers and"
                 " reminders, %d faces, %d voices, %d riddles with %d told, %d trivia topics)",
                 time.monotonic() - t0, brain.model, brain.effort, len(moves.tags), len(sounds),
                 len(notes.load()), len(words.load()), len(timers.items), len(faces.names()) if faces else 0,
                 len(voices.names()) if voices else 0, len(riddles.bank), len(riddles.told()), len(trivia.topics) if trivia else 0)

        wake_up_if_sleeping(reachy_mini)
        # Open the mic+speaker pipeline once for the whole session (see robot_audio.py).
        mic = RobotAudio(reachy_mini).open()
        motion = Motion(reachy_mini, moves, sees_face=daemon_sees_face, hearing=lambda: listener.hearing,
                        dance=dance).start()
        if brain.conversation:
            brain.conversation.started_at(t0)
            brain.conversation.motion = motion.feedback
            brain.conversation.can_demo = motion.refined
            log.info("Phase 1B.1 continuity active, gesture refinement=%s", motion.refined)
        listener.on_name, listener.wants_name = motion.attend, lambda: not motion.ready
        listener.on_sound, listener.music = dance.heard, lambda: dance.on
        ear = Ear.from_env()  # what a sound was, when asked by name (ear.py); None without an OpenAI key
        if ear is not None:
            listener.on_sound, brain.ear = ear.along(dance.heard), ear
        eyes = Eyes(camera, motion, mic)
        camera.open()
        slow_in_dim_light()
        voice.cancel = lambda: mic.stopped  # stop making a sentence nobody will hear
        hum = Hum(load_hums(voice.robot_fx), lines=load_hums(voice.robot_fx, WAITS))
        log.info("%d hums for a slow answer%s; %d waiting lines for a long silence%s", len(hum.clips),
                 f", after {hum.after:.1f}s" if hum.hums else ": off", len(hum.lines),
                 f", after {hum.long:.1f}s" if hum.waits else ": off")
        listener.ambient = Ambient.start(motion)
        teaching = None
        try:
            listener.yamnet = Yamnet.start()
            listener.start(mic, stop_event)
            log.info("listener started social=%s expression=%s gentle_motion=%s",
                     trial is not None, bool(trial.expressive if trial else brain.mood), motion.gentle)
            Diarist(days, diary, lambda day, talk: write_entry(
                day, talk, brain.client, brain.model, stopping=stop_event.is_set)).start(stop_event)
            if brain.earlier is not None:  # today's talk from before the history, a few lines, as the day goes on
                brain.earlier.writer = lambda before, talk: write_earlier(
                    before, talk, brain.client, brain.model, stopping=stop_event.is_set)
                brain.earlier.start(stop_event)
            # Movement teaching (imitation.py) is its own switch, in either profile:
            # RMO_IMITATION, and gentle motion, which its replays need.
            try:
                from .imitation import Teaching
                teaching = Teaching.configured(motion, camera, faces)
                if teaching:
                    log.info("local teaching available, replay axes=%d", len(teaching.allowed))
            except Exception:
                log.warning("local teaching unavailable")
            self._converse(reachy_mini, mic, motion, voice, listener, brain, Gate(), timers, eyes, stop_event, sounds,
                           dance, Again(told=lambda: hint(words.hint())), hum, teaching=teaching,
                           close_tone=load_close_tone())
        finally:
            stop_event.set()  # a listener failure can end the loop before the SDK requests a stop
            if teaching is not None:
                try:
                    teaching.close()
                except OSError:
                    log.warning("local teaching cleanup failed")
            if trial:
                trivia.stop()
            if listener.yamnet is not None:
                listener.yamnet.close()
            if listener.ambient is not None:
                listener.ambient.close()
            dance.stop()
            motion.stop()
            camera.close()
            mic.close()

    def _converse(self, reachy_mini, mic, motion, voice, listener, brain, gate, timers, eyes, stop_event,
                  sounds: dict[str, np.ndarray] | None = None, dance: DanceAlong | None = None,
                  again: Again | None = None, hum: Hum | None = None, teaching=None,
                  close_tone: np.ndarray | None = None) -> None:
        """Greet, then take turns until stopped. (Apart from `run` so that
        the tests can drive it with stand-ins and no robot.) `eyes` is used
        in `_respond`, for a line that got this far: awake, past the gate,
        and on its way to Claude. Otherwise it is only closed for a nap and
        opened again after. `sounds` are the clips a reply can ask for, the
        ones `brain` was told of, and the ones RMO's own beeps come from.
        `dance` is RMO's dancing along to music, which a reply's tag starts
        (in `motion`): here it is ended, and while it is on only a line with
        RMO's name gets past the gate. `again` is told each sentence RMO
        says in reply to a line, and keeps the line's sound if RMO asked to
        hear it again. `hum` is RMO's "hmm" for an answer Claude is slow to
        start on. `close_tone` is what RMO plays when the time for a
        follow-up runs out (None: nothing)."""
        beeps = sounds or {}
        # run() chooses the profile once, along with the matching trivia and memory stores.
        social = brain.social if isinstance(getattr(brain, "social", None), Social) else None
        if social:

            def coordinate(state):
                motion.restrained(state.restrained or state.silent)
                if state.expressive:
                    motion.expression(*state.affect())
                if state.restrained or state.silent:
                    gate.close()
                    hearing.places.clear()

            brain.on_social = coordinate
        # RMO's passing mood outside the trial (expression.py). It ends with a nap, and when RMO is told
        # its answer wasn't for it; `_respond` feeds it and ends it when someone talks over RMO.
        mood = brain.mood if isinstance(getattr(brain, "mood", None), Mood) else None
        lessons = None
        if teaching is not None:
            from .voice_lessons import VoiceLessons
            lessons = VoiceLessons(teaching)
            log.info("voice movement lessons available")
        self._movement_cues = lessons.cues if lessons else None
        hearing = Hearing()
        stats = hearing.stats
        napping = False
        called_until = 0.0  # someone said RMO's name alone: a line that starts before this is for RMO, even over music
        answered: tuple[str, float] | None = None  # the last line RMO answered, and when its answer began
        waiting: deque[Turn] = deque()  # lines `_respond` took from the listener while RMO was stopped: next, in order
        # When someone last stopped an answer RMO turned out not to have: Claude was deciding that the line
        # wasn't for RMO. What they were saying then stopped nothing, and needs RMO's name like any line, so
        # that talk RMO stays quiet for sends no more talk to Claude.
        unstopped = 0.0
        # Announce startup without treating nearby speech as an invited reply in social mode.
        self._say(mic, motion, voice, random.choice(ANNOUNCEMENTS if social else GREETINGS), move="hello")
        if not social:
            brain.spoke_at = time.monotonic()
            gate.spoke(brain.spoke_at)
        while not stop_event.is_set():
            if not napping:
                motion.listen(gate.open_until)  # antennas up for as long as a line needs no name
                log.info("listening")
            # Waits for someone to speak, or, in a moment when nobody is
            # speaking, for a timer to come due, the time for guessing a
            # riddle to run out, trivia questions to be ready, the music
            # RMO was dancing to to be over, or the time for a follow-up to
            # run out.
            available = not social or not (social.restrained or social.silent)

            def due():
                return (bool(timers.due(PREPARE_S)) or (available and gate.waited_out(time.monotonic()))
                        or (available and not napping and brain.has_trivia_news)
                        or (available and dance is not None and dance.news(time.monotonic()) is not None)
                        or (available and close_tone is not None and gate.ran_out(time.monotonic())))

            def lesson_busy():
                return (stop_event.is_set() or napping or not available or listener.dead or listener.busy
                        or bool(waiting) or brain.guessing or (dance is not None and dance.on) or due())

            def busy():
                return lesson_busy() or mic.speaking or gate.open_until > time.monotonic() or lessons.pending()

            def while_idle():
                if teaching is not None:
                    lessons.pending()  # expire abandoned demonstrations even in silence
                    teaching.poll(busy)
                    if lessons.cues.events and not mic.speaking:
                        lessons.cues.react(motion, lesson_busy, gate.open_until)
                    if lessons.cues.rules and motion.idle and not busy():
                        lessons.cues.idle(busy, eyes, brain.faces, dance)
                return due()

            turn = waiting.popleft() if waiting else listener.next_turn(stop_event, or_when=while_idle)
            if lessons:
                lessons.cues.events.clear()  # another turn or alarm supersedes a reaction
            if turn is None:
                if lessons:
                    lessons.reset()
                if stop_event.is_set() or listener.dead:
                    break
                if timers.due(PREPARE_S):
                    self._announce(mic, motion, voice, listener, brain, gate, timers, napping, stop_event,
                                   beeps.get(DUE_SOUND))
                    if social and (social.restrained or social.silent):
                        gate.close()
                elif not available:
                    continue
                elif gate.waited_out(time.monotonic()):
                    line = random.choice(DONE_WAITING)
                    log.info("nobody guessed for %.0fs: no longer listening for guesses. Saying: %s",
                             gate.guess_s, line)
                    self._say(mic, motion, voice, line)
                    brain.stopped_waiting(line)
                    brain.spoke_at = time.monotonic()
                    gate.spoke(brain.spoke_at)  # "it's a towel!" right after still needs no name
                elif not napping and (line := brain.trivia_news()) is not None:
                    log.info("trivia, by itself: %s", line)
                    self._say(mic, motion, voice, line)
                    if mic.stopped:  # someone talked over it
                        brain.trivia_cut_off()
                    brain.spoke_at = time.monotonic()
                    gate.spoke(brain.spoke_at, brain.guessing)  # with a question asked, answers need no name
                elif dance is not None and (news := dance.news(time.monotonic())) is not None:
                    dance.stop()
                    line = DANCE_LINES[news]
                    log.info("dancing along is over by itself (%s). Saying: %s", news, line)
                    self._say(mic, motion, voice, line)
                    brain.stopped_dancing(line)
                    brain.spoke_at = time.monotonic()
                    gate.spoke(brain.spoke_at, brain.guessing)  # "it was on!" right after needs no name
                elif close_tone is not None and gate.ran_out(time.monotonic()):
                    gate.marked()
                    log.info("no follow-up came: a line needs RMO's name again (tone)")
                    # Held, so that a voice over it is no interruption: that line needs the name like any other.
                    self._play(mic, None, close_tone, hold=True)
                continue
            heard_at = time.monotonic()
            # Someone made a sound: no tone for this follow-up window, whatever becomes of the line (a "hmm"
            # is dropped, and the tone would come right after it). RMO speaking again starts a new one.
            gate.marked()
            # Said before RMO's first sound in reply to the line before, and added to that exchange (`_more`):
            # how many times that has happened for it. Such a line needs no name.
            more = getattr(turn, "more", 0)
            if turn.interrupted and turn.started <= unstopped and not more:
                turn.interrupted = False
            text = listener.words(turn)  # often written down already, during the quiet that ended the turn
            stt_s = time.monotonic() - heard_at
            order = nap_command(text)
            if (getattr(text, "doubtful_name", False)
                    and (order or not gate.passes("", turn.started, turn.interrupted))):
                log.info("unconfirmed name on a doubtful line: not sent")
                continue
            # Someone who says RMO's name has heard the timer it just said,
            # napping or not: it isn't said again.
            if has_name(text):
                self._settled(timers)
            # What follows never logs the words of a line that stays on this Mac.
            if napping:
                if order != "wake":
                    log.info("napping: heard %.1fs of speech, not the wake phrase", turn.voiced_s)
                    continue
                log.info("heard the wake phrase: waking up")
                napping = False
                listener.head_start = True
                wake(reachy_mini, motion)
                eyes.camera.open()
                if social:
                    social.wake()
                    if brain.conversation:
                        brain.conversation.wake()
                    coordinate(social)
                    if social.restrained:
                        continue
                self._say(mic, motion, voice, random.choice(WAKE_LINES), move="hello", before=beeps.get(WAKE_SOUND))
                brain.spoke_at = time.monotonic()
                gate.spoke(brain.spoke_at)
                continue
            if not text:
                log.info("heard %.1fs of speech but no words", turn.voiced_s)
                continue
            if order == "sleep":
                if lessons:
                    lessons.reset()
                log.info("told to nap: sleeping until the wake phrase")
                if social and intent(text) == "quiet":
                    brain.boundary(text, turn.audio, eyes)
                if not social or not social.restrained:
                    self._say(mic, motion, voice, random.choice(NAP_LINES), move="sleepy", after=beeps.get(NAP_SOUND))
                if social:
                    social.nap()
                    if brain.conversation:
                        brain.conversation.reset()
                        brain.history.clear()
                elif mood:
                    mood.clear()
                if dance is not None:
                    dance.stop()  # nor dances in its sleep
                eyes.camera.close()  # a napping RMO reads no camera
                brain.stop_learning()  # and is done listening for a voice to learn
                brain.rest()  # or for a guess at its riddle, and nobody is waiting for trivia questions
                gate.close()
                hearing.places.clear()
                nap(reachy_mini, motion)
                napping = True
                listener.head_start = False  # asleep, nothing waits for a line's words: no early speech-to-text
                continue
            # Someone thinking aloud ("hmm") asks nothing: not sent, and it
            # neither opens nor closes the wait for a follow-up or a guess.
            if thinking_sound(text):
                log.info("heard a thinking sound (%.1fs of speech): not sent", turn.voiced_s)
                continue
            if ambiguous_name(text) and not (turn.interrupted or gate.passes("", turn.started)):
                log.info("ambiguous wake word in conversation: not sent")
                continue
            why = gate.passes(text, turn.started, turn.interrupted)
            if more and why != "name":
                why = "more"
            if why is None and not social and gate.late(text, turn.started):
                # Past the follow-up window, but its words carry on with RMO: Claude judges whether it is for it.
                why = "late follow-up"
            elif (why is None and social and brain.conversation and not social.restrained
                    and gate.recent_reply(turn.started) and brain.conversation.late_reply(text)):
                why = "follow-up"
            # Over music RMO is dancing to, most of what it hears is the song: only a line with its name is
            # for it, or one that follows its name said alone ("Armo?" and then "stop dancing").
            dancing = dance is not None and dance.on
            if dancing and why != "name" and turn.started >= called_until:
                why = None
            # RMO looked up at its name as this line began, but the whole line was written down without it.
            if why is None and not ambiguous_name(text) and listener.name_began(turn):
                why = "name"
            command = None
            if lessons and not dancing:
                # Literal RMO is sometimes transcribed as initials. Keep this
                # extra spelling local to explicit movement commands.
                initials = text.lower().lstrip().startswith(("rmo ", "rmo,", "r.m.o.", "hey rmo ", "hey rmo,"))
                addressed = why == "name" or turn.started < called_until or initials
                command = lessons.command(text, addressed)
                if command and command[0] == "automatic" and (turn.interrupted or not available
                        or brain.guessing or (not addressed and gate.open_until > turn.started)):
                    command = None
                if command and not getattr(text, "doubtful_name", False):
                    why = "movement lesson"
                else:
                    command = None
                    if not only_name(text):
                        lessons.reset()
            if why is None:
                log.info("heard %d words without RMO's name: not sent", len(text.split()))
                continue
            if social:
                kind = intent(text, social.may_decline)
                if kind in ("quiet", "decline", "depart", "stop") and not (
                        kind == "stop" and dancing and stop_dancing(text)):
                    if lessons:
                        lessons.reset()
                    motion.cancel()
                    motion.attend(turn.started)
                    brain.boundary(text, turn.audio, eyes)
                    answered = None
                    continue
            # Said while RMO was asking a trivia question, and over before the question was, without stopping
            # RMO: a late "yes, next one" to its offer before, or people talking. It can't be about a question
            # nobody had heard to its end. (On 2026-12-10 such a line was taken as "skip this one".)
            if (why != "name" and not turn.interrupted and brain.asking and brain.spoke_at is not None
                    and turn.speech_end < brain.spoke_at):
                log.info("heard %d words without RMO's name, over before RMO had asked its trivia question: not sent",
                         len(text.split()))
                continue
            if dancing and stop_dancing(text):
                log.info("heard (%s): %s", why, text)
                log.info("told to stop dancing along")
                dance.stop()
                motion.attend(turn.started)
                self._say(mic, motion, voice, DANCE_STOPPED)
                brain.stopped_dancing(DANCE_STOPPED, text)
                brain.spoke_at = time.monotonic()
                gate.spoke(brain.spoke_at, brain.guessing)
                continue
            if only_name(text):  # "Armo?" and a pause: listen for what comes next
                log.info("heard RMO's name alone: listening for a follow-up")
                motion.attend(turn.started)
                gate.called(time.monotonic())
                called_until = time.monotonic() + gate.follow_up_s
                continue
            if not_you(text):  # RMO answered something that wasn't for it
                log.info("told that wasn't for RMO: quiet until its name")
                motion.cancel()
                if social:
                    social.interrupt()
                    brain.rest()
                else:
                    if mood:
                        mood.clear()
                    motion.play("oops")
                brain.told_not_you(text)
                brain.stop_guessing()  # and no guesses without the name either
                gate.close()
                hearing.places.clear()
                continue
            # Asked again while RMO was still working on its answer: the same
            # words, finished before RMO made a sound (it may have kept RMO's
            # answer back for a moment: `_thinking_sound`). The person was
            # waiting, not asking twice, and has their answer now. (Said over
            # the answer, or after hearing any of it, a line is a new one.)
            if answered is not None and turn.speech_end < answered[1] and same_words(text, answered[0]):
                log.info("heard the line RMO just answered a second time, said before its answer began: one answer")
                continue
            # If RMO has asked someone to talk so that it can learn their voice, this is them.
            if (line := brain.voice_sample(turn.audio, turn.started)) is not None:
                log.info("heard %.1fs of speech for a voice to learn: its words not sent", turn.voiced_s)
                self._say(mic, motion, voice, line)
                brain.spoke_at = time.monotonic()
                gate.spoke(brain.spoke_at, brain.guessing)
                continue
            if command:
                # Keep lesson words and names out of conversation logs and model requests.
                if lesson_busy():
                    lessons.reset()
                    if available and brain.guessing:
                        self._say(mic, motion, voice, "Let's finish the game first.")
                    continue
                gate.close()
                called_until = 0.
                answered = None
                lessons.turn(command, lambda line: self._say(mic, motion, voice, line),
                             mic, motion, lesson_busy, SAMPLE_RATE)
                log.info("voice movement command handled")
                continue
            # Only review words after the original passed every gate and local command check.
            where = motion.direction(turn.started, turn.speech_end)
            review_start = time.monotonic()
            reviewed = hearing.review(turn, text, where)
            # Local authorization to resume must come from the gated original.
            if not social or (kind == intent(reviewed, social.may_decline) == "answer"):
                text = reviewed
            ready = time.monotonic()
            stt_s += ready - review_start
            stats.turns += 1
            stats.transcript_ms += round(1000 * (ready - turn.speech_end))
            log.info("heard (%s): %s", why, text)
            degrees = where[0] if isinstance(where, tuple) else None
            if degrees is not None:
                log.info("voice came from %+.0f degrees (%d readings)", *where)
            motion.attend(turn.started)  # turned to whoever asked, if it isn't already
            motion.set(THINKING)
            began = self._respond(mic, motion, voice, listener, brain, eyes, text, turn, heard_at, stt_s, waiting,
                                  stop_event, named=why == "name", sounds=sounds, degrees=degrees, again=again,
                                  hum=hum, stats=stats, more=more)
            if social and (social.silent or social.restrained):
                gate.close()
                answered = None
                continue
            if began is not None:
                hearing.answered(turn, where)
                answered = (text, began)
                # With a riddle open, guesses may come for longer than follow-ups. A reply that asked
                # something lets a short answer through a little later too (the gate's late follow-up).
                gate.spoke(time.monotonic(), brain.guessing, asked=brain.asked_something is True)
                self._settled(timers)  # RMO answered someone: they are there, and heard
            else:
                if social and not brain.guessing:
                    gate.close()  # a change of audience can also have closed the game
                else:
                    gate.quiet()  # a guess at an open riddle may still need no name
                if mic.stopped:
                    unstopped = mic.stopped_at
            if stats.turns % 10 == 0:
                stats.report()

        if stats.turns % 10:
            stats.report()

    _made: tuple[str, np.ndarray] | None = None  # a due line, voiced and waiting for its moment

    def _announce(self, mic, motion, voice, listener, brain, gate, timers, napping: bool, stop_event,
                  ding: np.ndarray | None = None) -> None:
        """Say the timer or reminder that is due (or will be within PREPARE_S),
        in a moment when nobody is speaking, with the `ding` before it. If
        someone starts before its time, nothing is said now: the line keeps,
        and the loop comes back here in the next quiet moment. Once begun the
        line is said to the end, whoever talks over it: it's short, and it is
        there to be heard. During a nap RMO says it lying down, without
        moving, and stays asleep."""
        due = timers.due(PREPARE_S)
        if not due:  # dropped as too late since the loop looked
            return
        item, line = due[0], timers.line(due[0])
        if self._made is None or self._made[0] != line:
            mic.resume()
            audio = voice.line(line)
            if mic.stopped:  # someone spoke as RMO's last words faded, and the voice gave up on the line
                return
            self._made = (line, audio)
        while timers.now() < item.next:
            if stop_event.is_set() or listener.busy:
                return
            time.sleep(0.05)
        # Still due, in these words? (Not if the Mac slept through its time.)
        if stop_event.is_set() or listener.busy or item not in timers.due() or timers.line(item) != line:
            return
        audio, self._made = self._made[1], None
        if audio.size == 0:
            log.warning("the voice couldn't make this line; counting it as said: %s", line)
        log.info("%s%s: %s", "napping, but saying it: " if napping else "", item.name, line)
        self._play(mic, None if napping else motion, ding, audio, move=DUE_MOVE, hold=True)
        timers.said(item)
        brain.announced(item.name, line)
        brain.spoke_at = time.monotonic()
        if not napping:
            gate.spoke(brain.spoke_at, brain.guessing)  # "thanks!" needs no name

    @staticmethod
    def _settled(timers) -> None:
        for item in timers.answered():
            log.info("%s: someone answered, so it isn't said again", item.name)

    def _respond(self, mic, motion, voice, listener, brain, eyes, text, turn, heard_at, stt_s, waiting, stop_event,
                 named: bool = True, sounds: dict[str, np.ndarray] | None = None,
                 degrees: float | None = None, again: Again | None = None, hum: Hum | None = None,
                 stats: HearingStats | None = None, more: int = 0) -> float | None:
        """Answer a line. Returns when RMO began to (time.monotonic()), or
        None if it said nothing: the line wasn't for RMO, or more was said
        before the answer began and the answer comes with that (`_more`;
        `more` is how often that has happened for this exchange). RMO looks when the
        line asks it to, by the rules in `Brain.reply`. Stopped by a thinking
        sound, RMO goes on from the sentence that was cut; stopped by anything
        else, it leaves the rest unsaid (see `_thinking_sound`). All of that
        from here on, not from RMO's first sound: its turn has begun. If
        Claude is slow to start on a line with RMO's name, RMO says "hmm"
        meanwhile (hum.py); that is no part of the reply."""
        mic.resume()
        mic.answering = True
        speech_end = turn.speech_end
        timing: dict = {}
        chosen: set[str] = set()  # the accent's R-word picks, kept across the reply
        gap = np.zeros(int(SAMPLE_RATE * SENTENCE_GAP_S), dtype=np.float32)
        played: list[Said] = []  # each line on the speaker, in order
        began: float | None = None  # RMO's first sound
        answer_logged = False
        claude_start = got_sentence = time.monotonic()
        social = brain.social if isinstance(getattr(brain, "social", None), Social) else None
        # Whose gestures leave a mood behind (expression.py): the trial's, when it is expressive, or RMO's own.
        mood = ((social if social.expressive else None) if social
                else brain.mood if isinstance(getattr(brain, "mood", None), Mood) else None)
        # (The room has been quiet since the person stopped, or since RMO's own voice did, if the line was said
        # over it: an answer to a question RMO was still asking.)
        slow = (hum.wait(mic, listener, named, waited=time.monotonic() - max(speech_end, mic.quiet_since))
                if hum and not social else None)
        line: Line | None = None  # taken from the reply and still to be said
        stopped_by_words = False
        added = None  # the line that was said before RMO's first sound and added to this exchange (`_more`)
        voice_counted = False

        def stopping() -> bool:
            return stop_event.is_set() or listener.dead

        def interrupted() -> bool:
            # Also called on this thread while Claude is silent. A real
            # interruption is consumed once, even if [quiet] is still possible.
            nonlocal stopped_by_words, added
            if mic.stopped and not stopped_by_words:
                if stats is not None:
                    stats.interruptions += 1
                if began is None and not social:
                    # The answer hasn't begun: the exchange is still open, and what is being said may belong to it.
                    added = self._more(mic, motion, listener, waiting, stop_event, text, more)
                    go_on = added is None and not stopping()
                else:
                    go_on = self._thinking_sound(mic, motion, listener, waiting, stop_event,
                                                 asked=text if began is None else None)
                if go_on:
                    self._say_again(mic, motion, played, gap, making=line)
                    if stats is not None:
                        stats.resumed += 1
                else:
                    stopped_by_words = True
                    if social:
                        social.interrupt()
                        motion.cancel()
                        brain.rest()
                    elif mood:  # talked over: no mood carries into the next line
                        mood.clear()
                        motion.expression(0., 0.)
            return stopped_by_words

        cues = getattr(self, "_movement_cues", None)
        if cues:
            brain.mark_jokes = cues.mark_jokes
        trivia_active = bool(cues and cues.rules and brain.trivia and brain.trivia.game)
        reply = brain.reply(text, timing, interrupting=turn.interrupted, named=named, eyes=eyes,
                            see=asks_to_look(text), audio=turn.audio, ended=turn.speech_end, degrees=degrees,
                            interrupted=interrupted, stopping=stopping, more=bool(more))
        try:
            while True:
                if stopping() or interrupted():
                    break
                if line is None:
                    line = next(reply, None)
                    got_sentence = time.monotonic()
                    if slow is not None:
                        slow.began() if line is not None else slow.off()  # Claude has begun, or has nothing to say
                    if stopping():
                        break
                    if line is None:  # the whole reply is on the speaker
                        while mic.speaking:  # not from the moment someone talks over it
                            time.sleep(0.05)
                        if mic.stopped:
                            continue
                        break
                    if mic.stopped:  # while Claude was writing
                        continue
                    if mood and line.move:
                        mood.feel(line.move)
                        motion.expression(*mood.affect())
                if not (line.text or line.sound):  # a move with nothing to hear with it
                    motion.play(line.move)
                    line = None
                    continue
                # The voice is told how long the speaker still has to play, and
                # makes the sentence to fit: whole and judged while the one
                # before it plays; sooner when everyone is waiting (the first
                # sentence, the first after a search, a long one after a short
                # one). See `RMOVoice.say`. A sound is a clip, ready as it is.
                first = began is None
                answer = "answer" in timing and not answer_logged
                # (After a waiting line that is still playing, too: the answer is not part of that sentence.)
                if (played or (slow is not None and slow.said is not None)) and mic.speaking:
                    mic.play(gap, SAMPLE_RATE)  # a gap after silence would hide it from _speak's wait
                if slow is not None and first:
                    slow.voicing()
                said = self._speak(mic, motion, voice, line, chosen, sounds,
                                   wait=lambda: self._let_finish(mic, listener, stop_event),
                                   before=slow.off if slow is not None and first else None)
                if said is not None:
                    if played and said.start - played[-1].end > SENTENCE_GAP_S + 0.05:
                        log.info("%.2fs of silence before the next sentence, beyond the pause",
                                 said.start - played[-1].end - SENTENCE_GAP_S)
                    played.append(said)
                    if stats is not None and not voice_counted and line.text and not line.sound:
                        stats.spoken += 1
                        stats.first_voice_ms += round(1000 * (said.start - speech_end))
                        voice_counted = True
                    if first:
                        began = said.start
                if mic.stopped:  # the voice may not have finished this sentence: to go on, it is made again
                    continue
                line, spoken = None, line
                if said is None:
                    continue
                if spoken.sound:
                    log.info("played the sound: %s (%.1fs)", spoken.sound, said.end - said.start)
                else:
                    log.info("said: %s", spoken.text)
                    if again is not None:
                        again.heard(turn, text, spoken.text)
                if first:
                    # On a search turn the first line is said as the search
                    # starts, before Claude has written anything.
                    lead = (f"first token {timing['first_token']:.2f}" if "first_token" in timing
                            else f"search started {timing['search']:.2f}" if "search" in timing
                            else "no text")
                    # Claude's time here includes checking who is there, and the look.
                    if "looking" in timing:
                        lead = (f"asked to look at {timing['asked_to_look']:.2f}, " if "asked_to_look" in timing
                                else "") + f"looking {timing['looking']:.2f}, {lead}"
                    if "voice" in timing:
                        lead = f"voice {timing['voice']:.2f}, {lead}"
                    if "faces" in timing:
                        lead = f"faces {timing['faces']:.2f}, {lead}"
                    if slow is not None and slow.hummed:
                        lead = f"hummed at {hum.after:.2f}, {lead}"
                    if slow is not None and slow.said is not None:
                        lead = f"waiting line at {slow.said:.2f} of quiet, {lead}"
                    log.info("time to first word %.2fs = end of turn %.2f + speech-to-text %.2f"
                             " + Claude %.2f (%s) + voice %.2f",
                             said.start - speech_end, heard_at - speech_end, stt_s,
                             got_sentence - claude_start, lead, said.start - got_sentence)
                elif answer:
                    log.info("time to answer %.2fs after a search: Claude %.2f (search started %.2f) + voice %.2f",
                             said.start - speech_end, got_sentence - claude_start, timing["search"],
                             said.start - got_sentence)
                    answer_logged = True
        except anthropic.APIError as e:
            log.error("Claude call failed: %s", e)
            if slow is not None:
                slow.off()  # no cue on top of the line that says so
            mic.answering = False
            if not mic.stopped:  # never talk over the person who just interrupted
                began = time.monotonic()
                self._say(mic, motion, voice, TROUBLE)
                brain.spoke_at = time.monotonic()
                return began
        finally:
            mic.answering = False
            if slow is not None:
                slow.off()
            reply.close()  # discard any remaining output if RMO was interrupted
        if added is not None and timing.get("quiet"):
            # Claude had judged the line before not to be for RMO: what was said after it belongs to no exchange
            # of RMO's. An ordinary line, in its ordinary place.
            added.more, added.interrupted = 0, False
            waiting.append(added)
            log.info("the line before wasn't for RMO: what was said after it gets no standing")
        elif added is not None:
            if "answered" not in timing:
                # Stopped before Claude was even asked (the generator was never started, so it kept nothing): the
                # line goes into the history as it is, unanswered, for the reply to what was said next.
                brain.unanswered(text)
            waiting.appendleft(added)  # next: nothing comes between the parts of one exchange
        # A stop before the generator's first pull has no history entry
        # to cut short. A failed or undecided request grants no follow-up.
        if stopping() or (not played and mic.stopped and not timing.get("answered")):
            return None
        if not played and (timing.get("quiet") or not mic.stopped):
            # Nothing played (usually Claude stayed quiet: not for RMO).
            if not timing.get("quiet"):
                brain.cut_short("")  # there was a reply, and the voice made nothing of it
            log.info("stayed quiet (%s): decided in %.2fs",
                     "not for RMO" if timing.get("quiet") else "nothing to say", time.monotonic() - heard_at)
            return None
        if mic.stopped:
            # Someone talked over RMO, perhaps over its last sentence, when
            # the reply had already ended: stop mid-move too, and listen.
            motion.cancel()
            heard = heard_before(played, mic.stopped_at)
            brain.cut_short(heard, unanswered=added is not None)
            log.info("interrupted; got as far as: %s", heard or "(nothing)")
            if added is not None:
                return None  # RMO hasn't answered anyone yet: the answer comes with what was added
        elif played and not waiting and timing.get("update_recipient") and getattr(self, "updates", None):
            self._app_update(timing["update_recipient"], mic, motion, voice, listener, stopping)
        if cues and not mic.stopped and not waiting and not stopping():
            cues.after_reply(played, trivia_active, joke=timing.get("told_joke", False))
        brain.spoke_at = time.monotonic()
        # Its first sound, or the moment it was cut off before making one.
        return mic.stopped_at if began is None else began

    def _app_update(self, recipient, mic, motion, voice, listener, stopping):
        """Speak one local update after the answer. Interruptions leave it pending."""
        try:
            note = next((m for m in self.updates.waiting() if m.to.casefold() == recipient.casefold()), None)
            if not note or stopping() or listener.busy or mic.stopped:
                return
            # Start with the first sentence instead of waiting for the entire update.
            sentences = split_sentences(note.text)
            if not sentences:
                return
            for i, sentence in enumerate(sentences):
                if stopping() or listener.busy or mic.stopped:
                    return
                audio = voice.line(sentence)
                if not audio.size or stopping() or listener.busy or mic.stopped:
                    return
                if i and mic.speaking:
                    mic.play(np.zeros(int(SAMPLE_RATE * SENTENCE_GAP_S), dtype=np.float32), SAMPLE_RATE)
                motion.set(SPEAKING)
                if mic.play(audio, SAMPLE_RATE) is None:
                    return
            while mic.speaking:
                if stopping() or mic.stopped:
                    return
                time.sleep(.05)
            if not stopping() and not mic.stopped:
                self.updates.pass_on(str(note.id))
                log.info("local app update played")
        except Exception:
            log.warning("local app update unavailable")

    @staticmethod
    def _thinking_sound(mic, motion, listener, waiting: deque, stop_event, asked: str | None = None) -> bool:
        """Someone's voice has stopped RMO. Whether it was only a thinking
        sound ("hmm"), or a sound with no words in it: nothing was asked of
        RMO, and it can go on. That is known once the person has finished; if
        they are still at it HOLD_S after RMO stopped, they meant to
        interrupt. A line that had ended before RMO was stopped goes with the
        lines `waiting` their turn, and so does the one that stopped RMO when
        it has words. A thinking sound goes nowhere.

        `asked` is the line RMO is answering, while nobody has heard a sound
        of its answer. The same words again are someone waiting, not a new
        line: RMO goes on, and the line waits its turn only so that the loop
        can settle it (one answer, unless RMO then says nothing)."""
        motion.listen(math.inf)  # all ears for whoever stopped it: that line needs no name
        while (turn := listener.next_turn(stop_event, until=mic.stopped_at + HOLD_S)) is not None:
            # The one that stopped RMO was still being said then. (One that
            # cut off something RMO said earlier may still be on its way here.)
            if turn.interrupted and turn.speech_end > mic.stopped_at - 0.1:
                break
            waiting.append(turn)
        if turn is None:
            log.info("stopped, and no line had ended %.1fs later: leaving the rest unsaid", HOLD_S)
            return False
        text = listener.words(turn)
        again = asked is not None and same_words(text, asked)
        if text and not thinking_sound(text) and (again or not incidental(turn, text)):
            if again:
                turn.interrupted = False  # the answer resumed, and may still be [quiet]
            waiting.append(turn)
            if not again:
                return False
        what = "the line it is answering, said again" if again else "a thinking sound" if text else "a sound with no words"
        log.info("stopped by %s (%.1fs of speech): going on %.1fs later from the sentence that was cut",
                 what, turn.voiced_s, time.monotonic() - mic.stopped_at)
        return True

    @staticmethod
    def _more(mic, motion, listener, waiting: deque, stop_event, asked: str, more: int):
        """Someone spoke before RMO's answer to `asked` had begun. Wait for
        them to finish, however long they go on. Returns the line they said,
        marked as one more part of this exchange (it needs no name), for the
        caller to put next in `waiting` and to give up the answer it was
        working on. Returns None to go on with the answer RMO has: it was a
        noise, a thinking sound, the same words again, or the exchange has
        been added to `more` = MAX_MORE times already."""
        stopped_at = mic.stopped_at
        motion.listen(math.inf)  # all ears for whoever stopped it
        turn = None
        while not stop_event.is_set() and not listener.dead:
            ended = listener.next_turn(stop_event, until=time.monotonic() + 0.5)
            if ended is None:
                if listener.busy or time.monotonic() - stopped_at < SETTLE_S:
                    continue  # still being said
                # Quiet. The listener stops counting as busy a moment before it hands a line over: look once more.
                ended = listener.next_turn(stop_event, until=time.monotonic() + 0.1)
                if ended is None:
                    break  # it came to no line
            # The one that stopped RMO was still being said then (the same test as in `_thinking_sound`).
            if ended.interrupted and ended.speech_end > stopped_at - 0.1:
                turn = ended
                break
            waiting.append(ended)  # it had ended before RMO was stopped: a line of its own
        waited = time.monotonic() - stopped_at
        text = listener.words(turn) if turn is not None else ""
        what = None
        if not text:
            what = "a sound with no words"
        elif thinking_sound(text):
            what = "a thinking sound"
        elif same_words(text, asked):
            what = "the line it is answering, said again"
            turn.interrupted = False  # the answer goes on, and may still be [quiet]
            waiting.append(turn)  # so that the loop can settle it: one answer
        elif incidental(turn, text):
            what = "a sound taken for a word"
        if what is not None:
            log.info("stopped by %s before its answer began: going on %.1fs later", what, waited)
            return None
        if more >= MAX_MORE:
            log.info("people went on talking before RMO could answer (%d times): going on with the answer it has %.1fs"
                     " later, and %.1fs of speech stays here", more + 1, waited, turn.voiced_s)
            return None
        turn.interrupted, turn.more = True, more + 1
        log.info("more was said before RMO's answer began (%.1fs of speech, waited %.1fs): thinking again about all of it",
                 turn.voiced_s, waited)
        return turn

    @staticmethod
    def _say_again(mic, motion, played: list[Said], gap: np.ndarray, making: Line | None) -> None:
        """Go on after a thinking sound: every sentence that hadn't finished
        playing when RMO stopped goes back on the speaker. The cut one is
        picked up at the last pause in it that had been heard (`pick_up` in
        rmo_tts.py), or said from its start if there was none; a sound is
        played whole. Not the one the voice was still `making` then, which
        the caller makes again, from its start."""
        if played and played[-1].line is making:
            played.pop()  # as much of it as was queued
        cut = mic.stopped_at
        again = [said for said in played if said.end > cut]
        del played[len(played) - len(again):]
        mic.resume()
        motion.set(SPEAKING if again else THINKING)  # stopped before its first sound, it is still working on it
        for said in again:
            skip = said.skip
            if said.start < cut and not said.line.sound:
                # Heard of it: all but what was still to play, and what the speaker's delay held back.
                whole = np.concatenate(said.audio)
                heard_s = whole.size / SAMPLE_RATE - (said.end - cut) - SPEAKER_DELAY_S
                skip = max(skip, int(pick_up(whole, SAMPLE_RATE, heard_s) * SAMPLE_RATE))
                # (Under half a second in, that is the silence it starts with: the whole sentence again.)
                log.info("the cut sentence: %s", f"picked up {skip / SAMPLE_RATE:.1f}s into it" if skip
                         else "said again from its start")
            if played:
                mic.play(gap, SAMPLE_RATE)
            spans = [mic.play(chunk, SAMPLE_RATE)
                     for chunk in ([np.concatenate(said.audio)[skip:]] if skip else said.audio)]
            # Stopped again before it was back on the speaker: still not heard.
            start, end = (math.inf, math.inf) if None in spans else (spans[0][0], spans[-1][1])
            played.append(said._replace(start=start, end=end, skip=skip))

    @staticmethod
    def _let_finish(mic, listener, stop_event) -> None:
        """RMO doesn't begin to speak into a line someone has just begun. Its
        sound, already made, waits until that line has stopped RMO (listen.py:
        BARGE_IN_S of speech in a row) or come to nothing (a cough, a bump),
        and no longer than LET_FINISH_S."""
        until = time.monotonic() + LET_FINISH_S
        while listener.talking and not mic.stopped and not stop_event.is_set() and time.monotonic() < until:
            time.sleep(0.02)

    @staticmethod
    def _speak(mic, motion, voice, line, chosen, sounds=None, wait=None, before=None) -> Said | None:
        """Voice a line, or take its sound's clip, and queue it on the
        speaker; its move, if it has one, starts when its first sound does.
        Returns what was queued, and when it starts and ends, or None if none
        of it was (RMO had been interrupted). `wait` is called before a
        first sound that would break a silence (the speaker has played all
        it had by the time the sound is made), and returns when RMO may
        make it. `before` is called once, before the line's first piece is
        queued: a sentence is queued in pieces and this returns only when
        all of it is, so whoever must not put a sound between the pieces
        (hum.py's waiting line) is told here."""
        queued: list[np.ndarray] = []
        start = end = None
        # A line has a sound only if `brain` was told RMO has that clip.
        pieces = [sounds[line.sound]] if line.sound else voice.say(line.text, chosen, mic.quiet_in)
        for chunk in pieces:
            if chunk.size == 0:
                continue
            if start is None and before is not None:
                before()
                before = None
            if start is None and wait is not None and not mic.speaking:
                wait()
            span = mic.play(chunk, SAMPLE_RATE)
            if span is None:
                break
            queued.append(chunk)
            if start is None:
                start = span[0]
                motion.set(SPEAKING)
                if line.move:
                    motion.play(line.move, at=start)
            end = span[1]
        return None if start is None else Said(line, start, end, queued)

    def _say(self, mic: RobotAudio, motion: Motion, voice: RMOVoice, line: str, move: str | None = None,
             before: np.ndarray | None = None, after: np.ndarray | None = None) -> None:
        """Say a fixed line, with a move if one is named and a beep before or
        after it if one is given, and wait for it to finish (or be interrupted)."""
        mic.resume()
        self._play(mic, motion, before, voice.line(line), after, move=move)

    @staticmethod
    def _play(mic: RobotAudio, motion: Motion | None, *pieces: np.ndarray | None, move: str | None = None,
              hold: bool = False) -> None:
        """Play a line that is already voiced, and any beep with it, a
        sentence's pause apart, and wait for them to finish (or be
        interrupted). A piece that is None is a beep RMO has no clip for.
        With no `motion` (a nap) the body stays as it is. With `hold`,
        talking over it doesn't stop it (see robot_audio.py)."""
        mic.resume()
        if motion is not None:
            motion.set(SPEAKING)
            if move:
                motion.play(move)
        gap = np.zeros(int(SAMPLE_RATE * SENTENCE_GAP_S), dtype=np.float32)
        try:
            for i, audio in enumerate(piece for piece in pieces if piece is not None and piece.size):
                if i:
                    mic.play(gap, SAMPLE_RATE, hold=hold)
                mic.play(audio, SAMPLE_RATE, hold=hold)
            # A held line is held until its sound has left the room too.
            while mic.echoing if hold else mic.speaking:
                time.sleep(0.05)
        finally:
            mic.release()


class Eyes:
    """RMO's camera as brain.py uses it, in step with the body and the voice."""

    LEARN_FRAMES, LEARN_EVERY_S = 6, 0.2

    def __init__(self, camera: Camera, motion: Motion, mic: RobotAudio):
        self.camera, self.motion, self.mic = camera, motion, mic

    def frame(self) -> np.ndarray | None:
        """What the camera sees now, to check on this Mac who is there."""
        return self.camera.frame()

    def look(self) -> bytes | None:
        """Hold still, take one picture, and go back to thinking."""
        self.motion.hold_to_look()
        try:
            return self.camera.picture()
        finally:
            self.motion.set(THINKING)

    def frames(self) -> list[np.ndarray]:
        """About a second of frames to learn a face from, taken once RMO has
        finished saying "hold still", with its own head still. None at all
        if someone talked over RMO first."""
        while self.mic.speaking and not self.mic.stopped:
            time.sleep(0.05)
        if self.mic.stopped:
            return []
        self.motion.hold_to_look()
        out = []
        for i in range(self.LEARN_FRAMES):
            if i:
                time.sleep(self.LEARN_EVERY_S)
            frame = self.camera.frame()
            if frame is not None:
                out.append(frame.copy())
        return out


class Said(NamedTuple):
    """A line of a reply on the speaker."""

    line: Line
    start: float  # time.monotonic()
    end: float
    audio: list[np.ndarray]  # as it was first queued, whole, to queue again if RMO is stopped by a thinking sound
    skip: int = 0  # samples of `audio` not played this time: heard before a thinking sound, and RMO went on from there


def heard_before(played: list[Said], cut: float) -> str:
    """Roughly what had been heard of a reply by `cut`: whole sentences, plus
    the same share of the interrupted one's words as of its time. A sound
    counts, as its tag, once it has started: a second of a cow is a cow."""
    words: list[str] = []
    for line, start, end, audio, skip in played:
        w = line.heard().split()
        if end <= cut or (line.sound and start < cut):
            words += w
        elif start < cut or skip:
            # With a `skip` (heard before a thinking sound) its time on the speaker isn't all of it.
            whole_s = sum(chunk.size for chunk in audio) / SAMPLE_RATE if skip else end - start
            words += w[: int(len(w) * (skip / SAMPLE_RATE + max(0.0, cut - start)) / whole_s)]
    return " ".join(words)


def nap(mini: ReachyMini, motion: Motion) -> None:
    """Lie down in the sleep pose and let the motors go slack."""
    motion.cancel()
    motion.set(STILL)
    time.sleep(0.1)  # the motion loop sends nothing more
    try:
        # Straighten up first, as the SDK's own goto_sleep does, so the head
        # doesn't swing down from wherever it was turned.
        mini.goto_target(INIT_HEAD_POSE, antennas=INIT_ANTENNAS_JOINT_POSITIONS, duration=1.0)
        mini.goto_target(SLEEP_HEAD_POSE, antennas=SLEEP_ANTENNAS_JOINT_POSITIONS, duration=2.0)
        mini.disable_motors()
    except Exception as e:  # asleep in the wrong pose is still asleep
        log.warning("couldn't lie down for the nap: %s", e)


def wake(mini: ReachyMini, motion: Motion) -> None:
    try:
        mini.enable_motors()
        mini.goto_target(INIT_HEAD_POSE, antennas=INIT_ANTENNAS_JOINT_POSITIONS, duration=1.5)
    except Exception as e:
        log.warning("couldn't get up from the nap: %s", e)
    motion.listen()


def wake_up_if_sleeping(mini: ReachyMini) -> None:
    """Run the SDK's wake-up move if the head is in the sleep pose (as Pollen's
    conversation app does). The daemon usually wakes the robot before starting
    the startup app, so this is for starting RMO by hand."""
    try:
        translation, rotation = distance_between_poses(np.asarray(mini.get_current_head_pose()), SLEEP_HEAD_POSE)[:2]
        if translation <= 0.05 and rotation <= 0.35:
            log.info("robot is asleep; waking it up")
            mini.enable_motors()
            mini.wake_up()
    except Exception as e:
        log.warning("wake-up check failed: %s", e)
