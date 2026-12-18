# RMO

RMO ("Ar-mo", for Reachy) is a BMO-style personality for Reachy Mini: a playful, helpful robot with a childlike, Korean-accented voice and a faint robotic edge.

RMO has its own conversation app, which is the robot's startup app: when the robot wakes, RMO starts, says hello, and talks with whoever speaks to it.

## RMO's voice

Picked by ear on the robot. It runs entirely on this Mac with Qwen3-TTS.

| Part | Setting | Why |
| --- | --- | --- |
| Voice | Cloned from `voice/reference.wav`, a childlike clip of Qwen3-TTS's Korean voice, Sohee | Asking the model for a child's voice drifted from sentence to sentence; copying one clip stays steady |
| Language | Korean, while reading English text | Keeps the accent. With the English setting, Sohee sounds native |
| Randomness | 0.6 | Drifted least with cloning |
| Accent | `lr`: the L syllable of common words in Korean letters, R rarely and never at the start of a word | Korean's ㄹ sits between L and R. Words are in `lr_words.py` |
| Robot effect | 0.4: a faint metallic ring around 500 Hz and a quiet 110 Hz buzz | Just enough to not sound fully human. Tuned for the robot's small speaker |
| Pitch guard | A sentence whose median pitch is outside 190-320 Hz is remade, up to four tries | Too high sounded like screaming, too low like an adult woman |
| Runaway guard | A sentence that runs about twice as long as its text should is remade | Qwen3-TTS occasionally babbles ("the year the year the year..."), mostly around numbers |

To hear it:

```bash
uv run sohee_voice.py --rmo --robot --line "Hello, friends! Armo is here to help."
```

Leave off `--robot` to play on the Mac.

## The conversation app

Each turn:

1. **Listen.** Silero VAD on the robot's mic finds the end of what someone said (0.7 seconds of quiet, or 2 seconds when the line sounds unfinished: see "A line that sounds unfinished"). Whisper large-v3-turbo, on MLX, turns it into text, and starts 0.3 seconds into that quiet so the words are usually ready when the turn ends (see "Time to first word"). RMO listens the whole time, on its own thread, so you can talk over it (see "Interrupting RMO"). A line that isn't for RMO stops here, on the Mac (see "What reaches Claude").
2. **Think.** Claude Sonnet 5.5, at low effort, with the body of `profile.md` as the system prompt, plus a short section about this app (everything is spoken; it can search the web). It keeps the last 12 exchanges and gets the current time, and how long ago it last spoke, with each message. It also has its notes about the family (see "Memory") and its timers and reminders (see "Timers and reminders").
3. **Speak.** The reply streams in and is spoken a sentence at a time in RMO's voice. Each sentence is made while the one before it plays, whole, and judged by the pitch guard before it is queued. A sentence the speaker has run out waiting for (the first of a reply, or a long one after a short one) plays while it is still being made, unless it is short (see "Time to first word"). Numbers that Claude left in digits are written out as words first (`rmo_chat/numbers.py`), because the voice, which reads English with its Korean setting, often says digits wrong. Measured on 2026-12-07 by making each sentence three times in RMO's voice, playing nothing, and writing it down again with the app's own speech-to-text: over 18 kinds of written numbers the voice got 38 of 54 right as digits ("Call 911" came out as "Call Nuiwon1", "12 miles" as "two miles", "$3.50" as "$3.05", "2026" as "2016", a phone number as gibberish) and 53 of 54 through the new code (the miss was "legs" heard as "rex", not a number). GPT, Gemini and Codex each read the first version and found real mistakes in it ("911" as "nine hundred eleven", a phone number read as a range, "21,001st" as "twenty-one thousand oneth", a hyphen deleted from "Pre- and post-game"); their cases are now tests, with 5,000 random strings that must come out with no digit left and no error. A 2000 to 2099 number is read as a year only when the words around it say so ("in 2026"), otherwise as a count ("2025 calories"). Not yet heard on the robot.
   When someone asks it to look, one picture from the camera goes with the line (see "Seeing"). Claude is also told who RMO's camera sees, if they had RMO learn their face (see "Faces"), and whose voice the line is in, if they had RMO learn their voice (see "Voices").
4. **Move.** The body follows along by itself, and its antennas show what RMO is doing: an open V while a line needs its name, both up while one doesn't, one up and trembling while it thinks, swaying with its nods while it talks. A reply can also ask for a bigger move, like a laugh or a dance (see "Moving"), and RMO can dance in time to music playing in the room (see "Dancing along").
5. **Make sounds.** A reply can ask for a real sound, like a cow or a laser, and RMO plays the clip between its sentences (see "Sounds").

**Not yet heard on the robot** (as of 2026-12-09). Six changes pass their checks but nobody has listened to them on RMO, so if a reply sounds odd, look here first, and take a line out once it has been heard:

- **Numbers as words** (`rmo_chat/numbers.py`): a number, price, time, date or phone number read wrong or worded strangely. In a quiet try on the robot that morning, with RMO's volume at 10 of 100, answers with a date, a sum, a year and "nine one one" reached the voice with no digits in them, but the log doesn't show whether Claude had written digits, and nobody was listening.
- **The more careful cut of the silence before a first word** (`SILENCE_DB` and `MIN_QUEUED_S` in `rmo_tts.py`): the start of a reply clipped, or a stutter inside its first sentence. In the same try it left out between 0.02 and 0.41 seconds a reply. The earlier cut, at -40 dB, was heard on the robot only for its timing; nobody has judged by ear how replies start.
- **Longer first sentences play without a pitch check** (`SHORT_CHARS` in `rmo_tts.py`): a reply whose first sentence starts high, even shrill, before it settles. Later sentences that open like that have always played, since they were judged on their whole length; first sentences used to be remade for it. The log has `voice: played unjudged at ... Hz` for each one, with `(outside 190-320)` when the whole sentence was off.

- **No reflex apologies** (the "You are direct" line of `profile.md`, 2026-12-14): corrected, talked over or asked to repeat, RMO says what is right and goes on, with no "Oh, sorry!". Listen for it sounding curt, for a real apology missing where one was due, and for "Armo mixed that up" turning into the new habit. See "No reflex apologies; fewer short sentences tried and left out" under "Time to first word".

- **Kept takes and the "hmm"** (`takes.py` and `rmo_chat/hum.py`, 2026-12-14): whether a short line RMO says often sounds canned now that a kept take plays, and how the "hmm" sounds when an answer is slow to start. See "Kept takes of short lines, and a "hmm" for a slow answer" under "Time to first word".

- **Household words** (`rmo_chat/words.py`, added 2026-12-08): whether a name that has a spelling by sound in `memory/words.md` sounds right, and whether a lesson by voice works ("Armo, you're saying Saoirse wrong"): RMO should say the word a new way in that same reply. The log has `how to say ...: kept` for each try, and the voice's lines show the spelling it was handed.

- **The question once a day** (`rmo_chat/daily.py`, added 2026-12-09): whether it comes after the first reply to the right person, sounds natural tacked onto the end of a reply, and how its household word sounds in the Korean spelling it was given. The log has `the daily question for ... goes after this reply`.

- **Hearing sounds** (`rmo_chat/ear.py`, 2026-12-15): nothing of it has run on the robot. Listen for whether RMO names a real sound in the room when asked by name right after it, how long the wait is, and what it says when there was no sound. The log has `listened back over ...s, ...s of it not talk:` with what came back. See "Hearing sounds".

- **Sounds** (`rmo_chat/sounds.py`, added 2026-12-08): nobody has heard a single clip, on the robot or anywhere else. Two outside listening models named each one correctly, which says it is recognizable, not that it sounds good. Listen for a clip that is too loud or too quiet beside the voice (`VOICE_RMS` and `PEAK`), one that sounds wrong through the robot effect (`ROBOT_FX`; 0 turns it off), and RMO stopping itself in the middle of a sound: the log then says `someone spoke over RMO` with nobody speaking. The mic chip cancels RMO's voice well enough that this never happened with speech, but no clip has been played through it yet. The same goes for RMO's own beeps at a timer, a nap and a wake-up: if the power-up sound cuts off the wake line, that is this.

- **Dancing along** (`rmo_chat/beat.py` and `rmo_chat/dance.py`, added 2026-12-09): it ran on the robot that day with music from the Mac mini's own speaker, and by the log it works (see "Dancing along"), but nobody has watched it. Watch whether the nods land on the beat or a little before or after (`RMO_DANCE_EARLIER_S` moves them), how the four steps look, and how it does with the family's own speaker and songs: the log has `found a beat: 124 a minute (strength 0.38)`, and through the Mac mini's speaker the strength was only just enough.

Tried in that quiet run, by the log: the head start's changes (no early speech-to-text for two lines of talk and the wake phrase during a nap, and back for the first question after waking) and "Asked twice, answered once" (see "What reaches Claude").

### What reaches Claude

RMO sits on the family table with its mic always on, and most of what it hears isn't for it. Until 2026-12-06 the text of every line went to Claude, which decided whether to answer. Now a gate on the Mac (`rmo_chat/gate.py`) decides first, and a line goes to Claude only if:

- **it has RMO's name in it**, anywhere in the line;
- **it's a follow-up**: the person started speaking within 10 seconds after RMO finished, so "And what about Germany?" needs no name; or
- **it's a late follow-up** (since 2026-12-17): the person started between 10 and 25 seconds after RMO finished, and the line's words carry on with RMO: "Why?", "And then?", "What about Germany?", a question that starts with "and" or "but", "Say that again", or a line that starts like an answer when RMO's reply asked something (`continues` in `gate.py`). The patterns decide only what is sent. Whether the line is for RMO is Claude's to judge, as below, and its `[quiet]` closes this window too. Other talk in those seconds stays on the Mac; or
- **it was spoken over RMO** while it talked, or (since 2026-12-13) while it was working on its answer; or
- **it's a guess at a riddle RMO told, or an answer to its trivia question**: while one is open, the 10 seconds become 2 minutes (see "Riddles and brain teasers" and "Trivia").

Anything else is dropped where it was heard: not sent, not kept in the history, and its words not written to the log (the log says only `heard 9 words without RMO's name: not sent`). Saying just "Armo?" brings its antennas up, turns it toward you and opens the 10 seconds without a reply.

**Thinking sounds.** A line that is nothing but "hmm", "um", "uh", "mm", "er", "ah" or "oh" is dropped too, whenever it is said (`thinking_sound` in `gate.py`): nobody is asking RMO anything. It leaves the 10 seconds as they were, so "Hmm…" and then the answer still works. Before 2026-12-09 such a line went to Claude as a follow-up, Claude wrote `[quiet]`, and that closed the 10 seconds before the real answer came. "Mm-hmm" and "uh-huh" are answers and "huh?" is a question, so they go to Claude like any line.

**The name.** Speech-to-text spells it many ways, so the gate accepts every spelling seen so far: Armo, Arno, Anno, Arlo, Arvo, Amo, Ammo, Ormo, Armour, Armand, Arnold, Harlow, Remo, Elmo. "Reachy" and "Reachy Mini" work too. Whisper is given the names as a hint (`NAME_HINT` in `listen.py`). Tested on 2026-12-06 with 16 Mac voices saying 8 sentences per name (128 clips each): Whisper wrote "Armo" exactly in 121 clips with the hint and 91 without, and in 103 against 53 with noise added 10 dB under the voice. "Reachy" was written in 90 clips with the hint and none without, so it's a fallback. Ten sentences with similar sounds ("reach the top shelf", "everything is peachy", "are more people coming") never produced a name in 640 tries. The hint doesn't slow speech-to-text (0.17 seconds a clip either way).

**Claude still judges, and leans toward staying quiet.** A line that passes the gate may still not be for RMO: people carrying on with each other after RMO answered, or mentioning RMO to someone else. Each message tells Claude whether it came with RMO's name. With the name, RMO answers. Without it, RMO answers only if the line clearly carries on its own conversation (a follow-up on what it just said, an answer to its question, something said to it as "you"); if the subject changes or Claude can't tell, it writes only `[quiet]`, RMO says nothing, and the follow-up window closes at once, so the next line needs the name again. Before the gate the rule was the opposite ("when unsure, answer"), because a missed question was simply lost; now anyone can say the name. The rules are in `APP_SECTION` in `rmo_chat/brain.py`. A quiet turn doesn't delay normal ones: only a reply that starts like `[quiet]` is held back until it's clear whether it's the marker.

Checked in text on 2026-12-06: seven scenes, each a named question, then real follow-ups without the name ("And what about Italy?", "Tell me another one!", "Do it again!") mixed with table talk ("Can you pass the salt?", "Did you finish your homework?", "Anyway, what time are we leaving tomorrow?", "Go ask Armo to do it again later"). Over two rounds Claude answered or stayed quiet correctly on 54 of 54 lines.

Tried on the robot with a Mac voice the same day: "Not you." after an answer was caught, and the next line without the name was dropped unsent; "Tell me another one." after a joke was answered. One weak spot: a line without the name that speech-to-text garbles into something said to "you" ("Can you pass the salt?" heard as "Can you cast the saw?") sometimes still gets "Can you say it again?". Claude is told to stay quiet on garbled lines without its name, and in a text check of such lines it got 24 of 27 right.

**"Armo, not you."** When RMO answers something that wasn't for it, say so: "Armo, not you", "I wasn't talking to you", "that was not for you", or just "never mind". RMO stops, says nothing, makes a small oops move, and the follow-up window closes. It works without the name right after RMO spoke or while it's talking, so "not you" said over it is enough. The phrase is caught on the Mac (`not_you` in `gate.py`) and nothing is sent; Claude sees a note with the next message, and is told not to return to that subject unless asked by name.

**Asked twice, answered once.** Someone who asks again while RMO is still working on its answer gets one answer. The second line goes nowhere when it is the same word for word (capitals, punctuation and RMO's name aside), was finished before RMO made the first sound of its answer, and didn't cut RMO off (`same_words` in `gate.py`; the app keeps the time). Before 2026-12-07 it waited its turn and was answered again: on 2026-12-06 a "Who am I?" repeated while RMO was thinking got a second answer 12 seconds later. Asked again after hearing any of the answer, or over it, the line is a new one and is answered. So is a line worded differently, or written down differently by speech-to-text ("What is" and "What's"), and a line RMO stayed quiet for the first time. A number counts the same in digits and in words.

Checked in the app's loop with stand-ins (`SaidTwice` in `tests/test_timers.py`), and on the robot on 2026-12-07 with a quiet Mac voice. Three questions asked twice with the same words got one answer each, and one asked again after its answer was answered again. What else that run showed:

- **Speech-to-text has to write the two lines the same.** The same voice saying "Count to three" twice was written "Count to 3." and "Count to three.", and got two answers; numbers now count the same either way, and the same pair got one. With the Mac voice too quiet to hear well, three pairs were written differently ("legs" and "likes") and got two answers, as any two different lines do.
- **A repeat still being said when RMO starts to answer** stops RMO, like any line spoken over it, and is answered: one answer heard. That happened twice with a longer repeat. RMO's first sound came about 2.3 seconds after the first asking ended.

Limits:

- **A missed name is a missed question.** If Whisper mishears the name as something not on the list, or leaves it out, the line is dropped and RMO doesn't react. Say it again. In a check of 32 clean clips the name was lost once with the hint (a leading "Armo," left out) and once without ("Ah no").
- **Real names on the list.** Someone called Arlo, Arnold, Harlow or Elmo will open the gate when spoken to. Take the spelling out of `NAMES` in `gate.py` if that's a problem.
- **The hint can invent the name.** In the 16-voice test, about 9 of 384 clean clips came back with a name nobody said. Such a line goes to Claude, which usually stays quiet.
- **RMO no longer overhears.** It can't answer "What did she just say?" about a line that never reached it.
- **Family voices at the robot's mic are untested** (`voice_check.py` is there for that: see "Checking real voices"); all of the numbers above are Mac voices, some of which mispronounce "Reachy".

The window was 20 seconds at first. That was long enough for the table to move on, and RMO answered lines that weren't for it, so it's 10 now (`FOLLOW_UP_S` in `gate.py`). After that, up to 25 seconds (`LATE_S`), only a line whose words plainly carry on gets through without the name (the late follow-up above); anything else needs the name. The patterns come from the household trial's Phase 1B.1, without its widest ones: there any question starting with "so", "did you", "can you" or "are you" got through, which is how people at a table talk to each other ("Did you feed the cat?"). In the trial a matched line was also marked as one RMO must answer. Here it is not: the owner's rule (2026-12-17) is that RMO judges for itself whether a line is meant for it.

Before the gate, Claude's own judgment was tested on its own (2026-12-06): with two Mac voices as family members near the robot, RMO stayed quiet for all six lines of people talking to each other and answered all four questions meant for it; a text-only run of the same kind of scenes got 75 of 75 lines right over three rounds. Claude takes about 1.5 seconds to decide to stay quiet.

#### When Whisper writes its hint back

Whisper is told a few words that may come up (RMO's name, and the household words). Handed speech too faint to make out, such as people talking in the next room, it sometimes writes that hint back instead of what was said: "Armo, Reachy Mini.", "Armo, Armo, Armo.", or "Armo, Reachy, Reachy, Reachy..." for a whole line. The gate then sees RMO's name where nobody said it.

- **What it did.** On 2026-12-08 the log had about 25 such lines, from 10:27 on. RMO answered 22 of them out of nowhere ("Hi, Armo is here! What do you need?"), and each answer opened the ten seconds in which a line needs no name: 18 stray lines got to Claude that way, and some were answered.
- **The fix** (`looks_like_hint` in `rmo_chat/listen.py`). A line that looks like the hint is written down a second time with no hint, and the second version is the one that counts. "Looks like the hint" means it has no word that isn't in the hint (so "Armo?" by itself is checked again too), or it has the hint's own "Armo, Reachy": two of RMO's names in a row, which nobody says. A question with the name in it ("Armo, what time is it?") is never checked twice. The second pass is one more speech-to-text run, about 0.4 seconds, usually inside the quiet wait that ends a turn.
- **Reproduced** with 16 Mac voices saying six lines without the name, made faint and muffled under room noise at three levels (288 clips). At the faintest level Whisper made up the name in 12 clips with the hint as it was that afternoon (household words and name), in 5 with the name hint alone, and in none with no hint. So the hint is the cause, and a longer hint does it more often. Checked a second time without the hint, 11 of those 12 no longer had a name; the twelfth was other nonsense with a name-like word in it. The rows are in `logs/echo_check_2026-12-08.json`.
- **The listener's own code, on fresh clips:** at the faintest level the name was made up in 4 of 96 lines before the fix and 0 after. A question with the name was caught 16 times out of 16 clean and 16 out of 16 from far, before and after. The name by itself was caught 32 times out of 32 clean before and 31 after.
- **What it costs.** A faint "Armo?" from far away, with nothing after it, is now caught less often: 11 of 32 against 23. At that distance a real "Armo?" and an echo look the same to Whisper. Saying the name with the question still works from there.
- **On the robot**, with a Mac voice: "Armo?" was checked a second time and still caught (0.78 seconds for both passes, inside the quiet wait), and a question with the name was answered as before.
- **Still open.** After a real exchange the ten-second window is open as it always was, and a stray line from across the room can still get in. Claude stays quiet for most of them and answers some.

#### When Whisper goes round in circles

Faint speech can also set Whisper repeating itself. On 2026-12-09 at 20:23 someone said "diggles" once, in a line with 1.2 seconds of speech, and it came back as "Armo, gramm, ba-ba, diggles, diggles, diggles..." for 58 words: the hint's own words, then one of them over and over. One word in it ("gramm") isn't in the hint, so the check above let it pass, and RMO answered. The log of 2026-12-06 to 09 has about 16 such lines that reached the app.

- **The fix** (`too_many_words` in `rmo_chat/listen.py`). Nobody says more than 6 words for each second of a line's sound, its quiet ends included. A line over that is written down again without the hint, and that version counts. If it is over the limit too, the line has no words, and the log says `taken as no words`.
- **Written down before its one run** (2026-12-09, late): the rule, the clips, and what would decide it. 11 Mac voices, each saying 6 lines without RMO's name made faint three ways (198 clips) and 4 lines with it, clean and from far (88 clips). Lines and noise were new; 5 of the voices hadn't been used to shape the rule. It goes in only if no line said to RMO, clean or far, is over the limit.
- **The run:** none of those 88 was over it. Of the 198 faint lines, 32 were. The rows are in `logs/loop_check_2026-12-09.json`.
- **The built listener, on fresh clips:** 7 of 24 faint lines came out as loops as first written (one of 223 words in 3 seconds) and none as the listener gave them. Eight questions with the name, said up close, came out word for word, written down once.
- **How close real talk comes.** By the log, the fastest real lines are two people talking quickly in one line, at a little over 6 words for each second of speech plus the 0.7 seconds of quiet that ends a turn. The sound of a line is longer than that (it has the pauses between them too), so they should stay under the limit, but the log doesn't have the length of the sound to prove it. If a real, fast line is ever lost, the log has `longer than ...s of sound could hold` just before.
- **Tried in the same run and not taken:** writing a line with RMO's name down again without the hint whenever Whisper itself marks its try as failed (it had to try again with some randomness, or its own score for the words is under its limit). This is aimed at the other thing the hint does: "Armo," and then nonsense, from one or two seconds of faint speech ("Armo, advantage to that.", "Armo, Navy,eme, slurs, and pat."). On the evening of 2026-12-09 RMO answered seven such lines with "could you say that again?". The mark written down first was: today's listener lets at least 4 made-up names through, and the rule stops half of them. Today's listener let only 2 through in 198 clips (the rule stopped both), so the clips can't show it, and by its own mark the rule stays out. It did no harm there: every line said to RMO up close was caught as before (44 of 44, none written down twice), and from far 30 of 31, the one lost being "Fire tray is a giraffe. Armo." The other evidence is that evening's log: of 40 lines with RMO's name, 31 were written down in under 0.6 seconds and 9 took 1.2 seconds or more, which is what trying again looks like. Eight of the nine were nonsense, and one was a real request ("Okay, what's that, armo."). The log has how long it took, not whether Whisper tried again, so that is a stand-in.
- **Fewer voices than was thought.** On the Mac mini most of the Mac's voice names give the same sound (checked 2026-12-09 by making one line with each): the nine "(English (US))" names all come out as Samantha, and the nine "(English (UK))" ones as Daniel. So the checks of 2026-12-08 above and under "Household words" that say 16 Mac voices, which were run on this Mac, most likely had 6 different ones (Samantha, Daniel, Karen, Moira, Tessa, Rishi), several of them counted more than once.

#### How loud a line was, and how sure Whisper was

All three troubles above start the same way: talk too faint to make out, from the next room or a TV, reaches Whisper, and Whisper makes words up. One kind is still not stopped: "Armo," and then nonsense ("Armo, advantage to that."). On the evening of 2026-12-09 every one of RMO's seven "could you say that again?" replies answered such a line. The log couldn't say whether those lines were faint, or whether Whisper itself doubted them, and no sound was kept. So since 2026-12-10 the log has one more line for each line RMO hears, in numbers only:

`a line's sound: 1.4s of speech, 21 dB over the room (-38 against -59); Whisper: score -0.31, repeats 1.20, no speech 0.02`

- **How loud** the speech in the line was against the room's own quiet just then: the middle level of the last ten seconds of quiet frames, the quiet between words included, RMO's own voice left out. Both in decibels, where 0 is the loudest the mic can give. The mic chip evens levels out by itself, so the difference between the two is the number to go by.
- **Whisper's own marks** for what it wrote, the worst of each over the line: how likely it found its words (`score`, Whisper's `avg_logprob`: nearer 0 is surer, and under -1 it counts the try as failed), how much the words repeat themselves (`repeats`, its `compression_ratio`: over 2.4 is a failed try), and how likely it thought there was no speech at all. (Until 2026-12-18 there was also `loosened`, Whisper's `temperature`: above 0 meant an earlier try had failed. Whisper now gets one try: see "One try at a line".) A line written down a second time has both sets: with the hint, then `without the hint:`.
- **The line after it** in the log says what became of it: `heard (name): ...`, `heard 9 words without RMO's name: not sent`, and so on. A line that stays on the Mac still has no words in the log.
- **Checking a doubtful name** (2026-12-15). On a finished named line with Whisper's failure marks, try once locally without the hint. Only a better, clean reading of the same line minus the leading hinted name can challenge that name. The original words stand. An opening with the name skips this check. Follow-ups still count, but a doubtful name cannot authorize sleep or wake. No new audio is kept. This can cost a decode and miss a real call if Whisper omits its name. Synthetic checks don't measure that rate.
- **What will decide, written down before any of these numbers were looked at** (2026-12-10): a rule on them goes in only if, on one evening's log, a single cut-off would have kept out at least half of the lines RMO answered with "say that again", and none of the lines with its name that it answered properly. If no cut-off does both, the numbers come out of the log again.
- **Checked** in `tests/test_timers.py` (`Sound`) and `tests/test_words.py`, with no robot: the speech and the room are measured apart, a pause or a bang doesn't change either, the room isn't measured through RMO's voice, the marks follow a line from its early draft to the log and through a second writing-down, and the line is logged once. Eight ways of breaking it each made a test fail.

#### Parakeet instead of Whisper: measured, not taken

NVIDIA's Parakeet (0.6B, through `parakeet-mlx` 0.8.0) is the other speech-to-text model that runs well on this Mac. It was tried against the listener as it is on 2026-12-10, away from the robot and the app. It takes no hint; its nearest thing is a boost that makes chosen words likelier.

- **The run.** 11 Mac voices, 8 lines said to RMO (clean and from far, 176 clips) and 6 lines said to someone else at three faint levels (198 clips), each with an echo, a muffling and room noise made by a program. Counted on the 339 clips the listener's own voice detection would take as a turn. A pilot with two voices and lines of its own set the rooms and the boost (+2 for "Armo" and "Reachy": +4 made a name up once in 12 faint clips, +8 six times).
- **The rule, written before the run:** worth a trial on the robot only if RMO's name is caught at most 3 times fewer than by the listener in the clean clips and in the far ones, no more names are made up in the faint clips, and the share of words that come out of the clean clips is at most 0.03 lower.
- **The result.** Name caught, clean: the listener 87 of 87, Parakeet v2 78, with the boost 86, Parakeet v3 81, Whisper with no hint 78. From far: 79 of 80, against 48, 73, 49 and 51. Words out of the clean clips: 0.98, against 0.91, 0.97, 0.92 and 0.89. Nobody made a name up in 172 faint clips. So Parakeet fails the rule from far, with the boost (6 fewer) and without it (31 fewer).
- **What it shows.** The name is caught because of the hint, whichever model: without one, Whisper and Parakeet both lose it about as often, and a boost strong enough to match the hint makes names up the way the hint does. Parakeet is two to four times faster (0.07 to 0.15 seconds a clip against 0.29), which gains nothing here: the words are ready inside the quiet wait already.
- **The listener's second passes did their work:** 27 of the 172 faint clips were written down a second time (22 of 53 at the faintest level), and none came out with a name.
- **What it doesn't show.** These clips never produced "Armo," and then nonsense, from any of them, so the run says nothing about that. Mac voices and made-up rooms are not the family from the next room. The rows and the rule are in `logs/stt_check_2026-12-10.json`.

#### The sound of a line RMO asks to hear again

The lines that go wrong couldn't be studied: by the time RMO said "say that again", the line's sound was gone, and the clips made up for the Parakeet run didn't go wrong the same way. So since 2026-12-10 the sound of such a line is kept (`rmo_chat/again.py`).

- **When.** As RMO says a sentence that asks for a line again ("say that again", "didn't catch that", "repeat that" and the like: the same pattern that counted the seven replies above), the line it is answering is saved. Once for a line, however RMO puts it.
- **What.** In `logs/say_again/`, two files named by the time: the line's sound as it was handed to Whisper (`.wav`, 16 kHz), and beside it (`.json`) what Whisper wrote, what RMO said, the hint Whisper had just then, and the line's sound in numbers as in the log.
- **Only a line that went to Claude.** Its words are in the log already. A line without RMO's name, anything during a nap, and a line said for a voice to learn are never saved: the app doesn't tell `again.py` of them.
- **It stays on this Mac.** `logs/` is gitignored, nothing reads the folder or sends it anywhere, and it holds the newest 40 lines: an older one is deleted as a new one comes. To stop keeping them, delete the folder and take `Again(...)` out of `app.py`'s `run`.
- **What it is for.** Writing the same sound down again with and without the hint, with Whisper's loosening off, or with another model, on the lines that really went wrong. Nothing does that by itself.
- **A sentence that only sounds like asking** ("let's sing it one more time") saves the line it answers too. That line went to Claude as well, so it costs a clip and no more.
- **Checked** in `tests/test_again.py`, with no robot: which sentences ask, what is in the two files, one clip for a line asked for twice, the oldest deleted, a shout flattened and not wrapped, a folder that can't be written is a warning and the conversation goes on, and the app tells it of no line that stays on the Mac. Eight ways of breaking it each made a test fail.

### Nap mode

For dinner, a movie, or any time RMO should not react at all.

- **"Armo, go to sleep."** Also "take a nap", "nap time", "time for a nap", "good night". RMO says good night, plays its power-down sound, lies down in the sleep pose and lets its motors go slack.
- **While it naps** it still listens, on the Mac only, for one thing. Nothing it hears is sent to Claude or kept, it never moves, and the log says only `napping: heard 2.1s of speech, not the wake phrase`, after the line's loudness in numbers (see "How loud a line was, and how sure Whisper was"). It speaks for one thing only: a timer or reminder that comes due (see "Timers and reminders").
- **"Armo, wake up."** Also "good morning" or "rise and shine". RMO gets up, plays its power-up sound, says hello and carries on with the same conversation.

Both phrases need RMO's name (any spelling above), so "Sarah, go to sleep" does nothing. Talk about sleep isn't an order either: "Armo, did you sleep well?" and "Armo, I need to go to sleep soon" go to Claude like any other line. The matching is in `gate.py`, with its cases in `tests/test_gate.py`.

Tried on the robot on 2026-12-06 with a Mac voice: a line to "Mike" was dropped unsent, a question with the name was answered, "And what about Italy?" right after was answered as a follow-up, "Armo, go to sleep" put it in the sleep pose with its motors off, a remark about a game during the nap went nowhere (no call to Claude in the log), and "Armo, wake up" got it up again.

Limits: waking needs Whisper to catch the name, so it may take a second try. Told to sleep while it's talking, RMO may miss it, because the mic chip mutes the first words spoken over it and the name usually comes first. RMO doesn't nap by itself after a long silence.

The robot's direction-of-arrival estimate (`get_DoA()`) isn't used for this: it says where a voice comes from, not who it's talking to. RMO does use it to turn toward the voice (see "Moving").

### Checking real voices

Every number above was measured with Mac voices. `voice_check.py` measures a real person at the robot:

```bash
.venv/bin/python voice_check.py --who Sam
```

- **What it does.** It shows 18 lines, one at a time, and waits for the person to read each one to the robot. Ten have RMO's name at the start, in the middle or at the end. The rest are "Armo?" by itself, the nap and wake phrases, "Armo, not you", and three lines without the name that sound a little like it. It hears through the app's own listener (the robot's mic, voice detection, Whisper with the name hint), and `gate.py`'s own tests say whether each line would have worked.
- **Other talk in the room** isn't taken for the line: a line counts once at least half of its words were heard, the name aside. Until then the script says it heard something else and goes on waiting.
- **What it reports.** Each line beside what was heard, then how often the name was caught and how it was spelled, what was written where the name was missed (a spelling to add to `NAMES` in `gate.py`), the nap phrases, any line that grew a name nobody said, and how many lines came out word for word. It's printed, and saved under `logs/voice_check/` (gitignored).
- **Nothing leaves the Mac.** No line goes to Claude and RMO says nothing. RMO's app has to let go of the mic, so the script stops it first and starts it again at the end. It comes back awake: say "Armo, go to sleep" if it was napping.
- **Recordings** aren't kept unless you pass `--keep-audio`. Then they are saved beside the report, and `--replay <that folder>` checks the same voices again later, with no robot, after a change to the hint or to the spellings.
- **Worth running more than once per person:** from where they usually sit, from across the table, and with the TV on. `--who "Sam, far side"` keeps the reports apart.

Checked on 2026-12-06 with clips of two Mac voices through `--replay`: the name was caught in 8 and 9 of 10 lines, the misses being "Reachy" written "Riachi" by both (Mac voices mispronounce it) and one leading "Armo," left out. Everything else passed: "Armo?", the nap, wake and "not you" lines, and the three lines without the name. `tests/test_voice_check.py` covers the scoring. Run live on the robot's mic the same day, with a Mac voice reading the lines while people were talking in the room: RMO was stopped, 16 of the 18 lines were heard, and the run was then stopped by hand. Seven of ten name lines passed (two came out mixed with the room's talk, and "Reachy" was written "Miyachi"), "Armo?" by itself was written "Anno" (since added to the gate's spellings), and the nap, wake and "not you" lines all passed. Nine times the script heard other talk and went on waiting.

Limits:

- **RMO is stopped while the check runs**, so it answers nobody. Tell the room first: during the test above it looked broken to the people at the table.
- **Talk in the room gets into the lines.** A turn that contains the line plus other talk still counts, so the numbers above are not a clean measure of the Mac voice. For clean numbers the room has to be quiet; with `--keep-audio`, whatever was said nearby is in the recordings too (the ones from this test were deleted).
- **Run it from a terminal.** Started by another Python program it crashes as the robot's audio library loads, before its cleanup can run, and RMO stays stopped.
- **If the script is killed, RMO stays stopped.** Ctrl-C in a terminal is meant to stop early and start RMO again, but that path was not tried live. Start RMO from the Control app if it doesn't come back.

### Interrupting RMO

Talk over RMO and it stops, the way Pollen's conversation app does. What you said becomes the next turn, unless it was only a thinking sound: then RMO goes on.

- **How it knows.** The robot's mic chip (a ReSpeaker XVF3800) cancels RMO's own voice from what the mic hears. Measured on 2026-12-06 with the same voice detector the app uses: over 83 seconds of RMO talking alone, nothing counted as speech (the longest run seen in any test was 0.06 seconds), and neither did a knock, a clap or a cough. So 0.32 seconds of speech in a row while RMO talks means a person (`BARGE_IN_S` in `listen.py`). While RMO is answering, two voiced frames (64 ms) are enough to hold back a new sound after silence, including a waiting hum. At five frames (160 ms), supported SDK mixers ramp queued answer audio to 40% gain and back on a false alarm. Timers and dance music are exempt. Only ten frames (320 ms) can stop playback. This early warning clears when the run breaks. It never clears the speaker, starts a turn or marks one as an interruption.
- **Stopping.** The listener empties the robot's speaker, which goes silent within about 0.05 seconds, and the voice stops making the next sentence. The app then waits for the person to finish, to learn what they said. Words, and it drops the rest of the reply once it knows there was an answer. The same if they are still talking 2.5 seconds after RMO stopped (`HOLD_S` in `app.py`).
- **Before its first sound** (since 2026-12-13). RMO's turn begins when it starts on its answer, not with its first sound. The same 0.32 seconds of speech stops it while it is thinking, making its first sentence or waiting on a search (`mic.answering`, set by the app and read in `listen.py`), and everything after is the handling above: a "hmm" and RMO goes on with the same answer; words, and the answer nobody heard is dropped, what it set is taken back, and the new line goes to Claude with the earlier one in its history. The line RMO is answering, said again before its first sound, counts like a "hmm" (see "Asked twice, answered once"). RMO also keeps back a first sound that is ready while someone has just begun to make one (`_let_finish` in `app.py`), until that sound has stopped it or come to nothing. Why: in the logs of 2026-12-08 to 12-13, 205 of 338 stops cut RMO off before or within its first three words (it had begun into a sentence the person was still saying), and 66 lines said while RMO was working on an answer waited on the queue and got an answer of their own after it.
- **More said before the answer begins** (since 2026-12-18, `_more` in `app.py`). Until then RMO gave up 2.5 seconds after it was stopped, and in several paths the speech that had stopped it was then dropped as a line without its name. Over 460 accepted lines on the normal profile, 65 had someone speaking while RMO worked on the answer, and 32 of those got no reply at all. Read by hand, most were the same person carrying on after a pause RMO had taken for the end of their turn (one child talked to it for 27 seconds, paused, went on for 4 more, and got silence). Now, before the answer has begun, nothing is dropped:
  - RMO waits for the speech to end, however long it goes on (the listener ends a line at 30 seconds). It still makes no sound into it.
  - A noise, a thinking sound or the same words again: RMO goes on with the answer it has.
  - Words: they are added to the same exchange. The line goes to Claude next, without needing the name, marked as said before RMO had replied, with the unanswered line before it still in the history. Claude gives one reply to all of it that is meant for RMO. The answer nobody heard is not passed on, and what it had saved or set is taken back.
  - At most 3 additions per exchange (`MAX_MORE`). After that, what people go on to say is not sent; RMO goes on with the answer it has when they stop. This limits what is sent, and is no promise that RMO gets to speak.
  - If Claude had judged the first line not to be for RMO, what followed gets no standing: it needs the name.
  - Until RMO has made a sound it has answered nobody: no follow-up window opens, and Claude is not told RMO just spoke.
  - The household trial keeps the old handling.
- **What Claude does with it** (since 2026-12-13). Stopped by something that is for RMO, it answers everything said so far in one go. Stopped by a few words that weren't for it, or told "go ahead", it carries on from where it was cut off without saying again what was heard, once: stopped a second time by talk that isn't for it, it stays quiet. Before, side talk ended the answer for good, and "go ahead" started it over. Picking up takes a new request to Claude, so about two seconds.
- **A line that stopped nothing.** If Claude judged that a line wasn't for RMO while someone spoke, there was no answer to keep back. That second line needs RMO's name like any other (`unstopped` in `app.py`), so talk RMO stays quiet for sends no more talk to Claude.
- **Checking it.** With stand-ins: `SpokenOver` in `tests/test_thinking_sounds.py` and `Hearing` in `tests/test_timers.py`. On the robot on 2026-12-13, with a Mac voice through the mini's speaker, two runs of a question and then a correction ("Actually, I meant Japan."). Begun 0.3 seconds into RMO's thinking, the correction kept the answer back before any sound (`interrupted; got as far as: (nothing)`), and RMO gave one answer, to the corrected question, 3 seconds after the correction ended. Begun as RMO's first sound started, it cut RMO off after one word, and again one answer followed. Not yet tried: the family talking over it, side talk, and "go ahead". Known costs: side talk near RMO while it thinks now holds its answer back for two to three seconds (longer after a web search, which runs again), and with a TV or steady talk nearby RMO stays silent where it used to start and stop.
- **Thinking sounds.** If what stopped RMO was only "hmm", "um", "oh" and the like, or a sound speech-to-text made no words of, RMO goes on with its answer from the sentence that was cut. Nothing goes to Claude, and the history keeps the whole reply. Before 2026-12-09 any such sound ended the answer. The silence lasts as long as the sound plus the 0.7 seconds of quiet that end a turn, so about a second for a short "hmm". The sentences that were already made are played from memory; only one the voice was still making is made again. In the log: `stopped by a thinking sound (0.4s of speech): going on 1.1s later from the sentence that was cut`.
- **Where it picks up.** At the last pause in the cut sentence that had been heard, so "The capital of Australia is Canberra, which sits" and a "hmm" is followed by "which sits between Sydney and Melbourne", not by the whole sentence again (since 2026-12-09, later the same day; `pick_up` in `rmo_tts.py`). A pause is 0.2 seconds of the voice at least 35 dB under the sentence's loudest moment. Measured that day on twelve sentences of 3 to 7 seconds made in RMO's voice and not played: twelve such pauses, eleven at a comma or colon and one before an "and", and at every one the app's speech-to-text wrote the two sides down as the two halves of the sentence, with no word split. Two of thirteen commas had no pause that long. Shorter quiet stretches can't be used: they are as often the closed lips before a "p" or a "b" as a gap between words. So a sentence is said again from its start when it has no pause before the cut (a short one, or one cut in its first phrase), and when the voice was still making it, because the new try is not the same audio. That last case is mostly the first sentence of a reply, which plays while it is being made. A sound (a cow) is played again whole. The silence a sentence starts with (about 0.3 seconds) counts as a pause too, so one said again from its start begins at its first word. In the log: `the cut sentence: picked up 3.5s into it`; under half a second in, that is the whole sentence again.
- **What RMO remembers.** As its reply, only the words that had played, worked out from when each sentence started and ended on the speaker. Ask "What were you saying?" and it knows where it stopped. What Claude had written for it to say next (the sentences the app had taken from the reply) is kept beside the message it was answering, marked as something nobody heard, so "What's the temperature?" said over the sentence with the temperature in it is answered from that sentence (`CUT_OFF` and `cut_short` in `brain.py`). Sentences still in Claude's stream when RMO stopped are lost, and so is the rest when the voice made nothing of an earlier sentence. Checked against Claude: with "Okay, five minutes, starting now!" cut off before its timer was set, twelve of twelve next answers said the timer wasn't set and set it.
- **What you said.** The recording keeps the second before RMO stopped, since the chip mutes a person's first words while RMO is still talking. Claude is told the message cut RMO off, that its first words may be missing, and that it may not be for RMO. So quiet mode still applies: say "Hey Sarah, are you coming to dinner?" over RMO and it stops. Until 2026-12-13 it then stayed quiet; now it carries on with its answer once (see "What Claude does with it").
- **What the log of 2026-12-06 to 12-08 showed** (282 stops). Of 166 lines spoken over RMO and sent to Claude, 5 were only a thinking sound, 20 a short reply word ("Thank you." nine times, "Yes." six), 21 one or two other words, and 140 longer, of which Claude stayed quiet for 63: people talking to each other. So thinking sounds are a small share of the stops as Whisper wrote them down; Whisper may also write "Thank you." for a hum, which the log can't show, and those still stop RMO. 36 stops came within 0.35 seconds of RMO's first sound: someone was already talking when it began. And 43 were followed first by an older line: something said while RMO was working on its answer waits its turn, and is handled before the line that stopped RMO.
- **Limits.** A thinking sound still makes RMO pause, and say again whatever came after the last pause it had reached: a few words, or the start of the sentence when there was no pause. A real word that Whisper writes as nothing, or as "Um.", no longer stops RMO for good: say it again. Side talk still stops RMO. While RMO is talking loudly the chip sometimes erases the other voice completely, and RMO talks on: in the tests, 2 of 15 interruptions went unheard, both short ("Armo, stop.", "Armo, wait a second."). Say it again, or a little longer. Speaking softly over RMO doesn't stop it either: a Mac voice at a quarter of its volume never did. Short words spoken over RMO are also the ones Whisper mishears most. Anything that sounds like speech for 0.32 seconds stops RMO, a TV included. If Claude is still deciding whether to stay quiet, RMO waits for that decision before treating a line as an interruption.
- **While Claude is working.** A reader thread handles the network stream. The app checks for interruptions between events and every 50 ms while waiting. It can hear a correction locally before the first token, resume the same stream after a thinking sound, or move on during a search once an answer has begun. Only the app handles words, history and actions. An abandoned read may last until the SDK returns or times out. Late output is discarded. If both readers are busy, the app waits for a free reader and keeps checking for speech and shutdown. A correction cancels a pending camera request. A failed request with no verdict gives side talk no permission to pass the gate. These changes have been checked with stand-ins only.
- **Checking it.** `tests/test_thinking_sounds.py` runs the app's own loop with stand-ins and a made-up clock: a "hmm" over the second of three sentences and RMO says the second and third again, with one request to Claude and the whole reply in the history (the stand-in voice has no sound in it, so there from the sentence's start; a sentence with a real pause in it is picked up there, with what was heard before it counted if words then stop RMO); words over it stop it and are answered; someone still talking after 2.5 seconds interrupted; a sentence the voice was still making is made again; words over the sentences RMO says again stop it, with each sentence in the history once; a line that was waiting keeps its turn; and a "hmm" into a silence goes nowhere, with the answer after it heard. Five ways of breaking this on purpose each made a test fail. Not yet checked on the robot with people, and nobody has heard how a sentence picked up at a pause sounds. In eight minutes of RMO telling stories with nobody talking, it never stopped itself, and never came close: the log would show `speech-like sound ... while RMO talked` for any run over 0.13 seconds. The same held for four more stories with a soft voice talking over the start of each. One stop during testing came with no test voice speaking and garbled words heard ("Here we go."); a movie trailer was probably playing in the room at the time. Time to first word is the same as before.

### Moving

RMO moves in three ways, all from one loop in `rmo_chat/motion.py` that sends the robot a new pose 50 times a second.

- **By itself.** It breathes slowly while it listens, tilts its head while it thinks, and nods and sways while it talks. Its antennas say which (see "What the antennas say").
- **When a reply asks.** Claude can start a sentence with a tag, like `[laugh] Ha ha, that is a good one!`, and the robot plays that move as the sentence's first sound plays. The tag is never spoken. There are 27 tags, listed with their moves in `rmo_chat/moves.py`: feelings (happy, sad, proud, shy, scared, grumpy...), gestures (yes, no, hello, thanks, oops), and things to ask for (dance, wiggle, peekaboo, look left / right / up / down, and a pretend-fierce karate move). The prompt asks for a tag in about one reply out of three. "Armo, dance for me" gets `[dance]`; "do a backflip" gets told there's no such move yet.
- **Toward a voice.** While its antennas are up, RMO turns its head and body toward whoever is talking, and stays turned that way while it answers. While they are in the open V it turns toward nobody (its head still follows a face), until it hears its name: then it turns to that voice. After two minutes without a voice that was for it, it faces forward again.

#### What the antennas say

Added on 2026-12-09. Before, RMO looked the same whether it was waiting for its name or for a follow-up, and nothing showed that it had caught its name until it answered.

| Antennas | RMO is | A line |
|---|---|---|
| Open V, about 35 to 40 degrees out | idle | needs its name |
| Both up | ready | needs no name: a follow-up in the 10 seconds after RMO spoke, a guess at an open riddle, or RMO has just heard its name |
| One up and trembling, the other out to the side | thinking | has been taken, and the answer is on its way |
| Swaying with its nods | talking | |
| Folded down | napping | does nothing but wake it |

- **Up means "just talk".** The antennas drop to the open V by themselves when the time without the name is over (`Motion.listen`). Someone who began a line in time keeps them up until the line has ended.
- **A tone as they drop.** Added 2026-12-18, because in a dim room nobody sees the antennas. When the 10 seconds run out and nobody has spoken, RMO plays two soft falling notes, once (`rmo_chat/close_tone.py`): half a second, about 8 dB under its voice. Only then: not when Claude judged a line wasn't for RMO, not after "not you", not for a nap, and not while a guess is waited for (RMO says that in words). If someone was speaking as the time ran out there is no tone at all, since one after their line would be RMO butting in. A voice over the tone stops nothing and starts nothing. A line that plainly carries on ("Why?") is still let through for a little longer, as before. `RMO_CLOSE_TONE=0` turns it off. On the robot, 2026-12-18: it played 10.1 seconds after the greeting and 10.1 seconds after an answer, and the owner, hearing it in the room, said it sounds great. Its loudness is `LEVEL`.
- **Hearing its name as a line begins.** About 1.3 seconds into a line said while RMO is idle, the listener hands the app the line so far (an opening), and it is written down on this Mac. If RMO's name is in it, the antennas go up and RMO turns to the voice while the person is still talking (`Listener.on_name`, `Motion.attend`). For three seconds that voice counts for more than a face: the face in view may not be the speaker's. For the same three seconds a few stray readings of the voice's direction don't move RMO again, and when the line ends it stays as it is unless the whole line came from more than 10 degrees away. If they haven't gone up by then, RMO didn't catch its name. An opening's words go nowhere and aren't logged, and the gate still decides by the finished line, with one exception since 2026-12-09 (below: "A line RMO looked up at isn't dropped"). A line with the name at its end gets no early sign: RMO turns and goes to thinking when the line ends. The name alone gets its sign as soon as it is written down, 0.3 seconds into the quiet after it.
- **Only thinking trembles.** The raised antenna swings about 6 degrees each way, 1.4 times a second, and nothing else does that, so up close the tremble means "working on an answer".
- **Never still.** Idle and ready both keep the slow breathing. A robot that doesn't move at all looks crashed to the family (the owner, 2026-12-09), so no awake state holds still. The breathing was made bigger the same day, after reading the motors: told to nod 1.2 degrees and tilt 0.8 each way, as it had been since the start, the head didn't move at all, so a listening RMO showed only a small sway of the antennas. Now it is told 3 and 2 degrees, of which the head does about a third (2 degrees of nod from end to end), and the antennas sway 0.08 radians each way, every 6 seconds (`BREATH_NOD`, `BREATH_TILT`, `BREATH_ANTENNA`).
- **Which way is out.** In the list of two antenna angles, a V is the first one negative and the second positive. The first version of the open V had the signs the other way: it leaned the antennas toward each other until they met, and both motors stood pressing at 0.515 radians, told to go on to 0.68. That is what RMO looked like from 09:15 to 10:33 on 2026-12-09. The proof of the outward side is in the maker's recordings: its sad and sleepy moves droop to -2.7 and 3.3, and nothing goes past 1.05 the other way. The talking pose, and the one RMO holds for a picture, had leaned the antennas 6 to 23 degrees toward each other since they were written; both were turned outward the same day, so every pose RMO makes by itself is now a V of some width.
- **What an idle RMO looks at.** Its head follows the nearest face, as before, but its body turns toward nobody. Two settings at the top of `rmo_chat/motion.py` change that: `IDLE_FACES` off and it looks at nobody while idle; `IDLE_TURNS` on and it turns to faces and voices as it did before.
- **Checked.** With 12 Mac voices saying 5 lines that begin with the name and 5 without it, straight from file, the name was caught in the opening of 60 of 60 and wrongly in none, in 0.28 seconds (0.54 at worst). A shorter opening (0.9 seconds of speech) caught 47 of 60, and once took Whisper 5.9 seconds. 
- **On the robot**, 2026-12-09, with a Mac voice from the Mac mini's speaker and the motors read 20 times a second: "Armo, how tall is Mount Everest, and who were the first people to climb it?" had the antennas up 2.7 to 2.9 seconds after the Mac was told to speak, in three runs of three (about 1.8 seconds into the 4.3 seconds of speech), with 2.5 seconds of the line still to come; and in the one run where RMO wasn't already facing the speaker it turned 32 degrees to it in about a second. Moving in the middle of the line didn't hurt speech-to-text: every line was written down word for word. Thinking showed one antenna standing and swinging about 0.1 radians from end to end, the other 1.3 out to its side, and the head tilted 9 degrees. A follow-up without the name kept the antennas up; they dropped to the open V 10 seconds after the answer, and swayed there between 0.53 and 0.68. A 16-word line without the name moved nothing. Not seen on the robot: the fix for a swing at the end of a line (out to 51 degrees and back to 39 in the first run), because in the later runs RMO already faced the speaker; it has a test. Nobody has yet judged any of this by eye.

The moves are Pollen's recordings: the emotions library (about 85 moves, 2 to 20 seconds) and the dances library (19 dance steps of about 2 seconds, chained into longer dances here). The daemon downloads both when it starts; RMO only reads what is already on the Mac. The recordings come with sounds (laughs, whines), which RMO doesn't play: it has its own voice. Each tag has a few moves to pick from, never the same one twice in a row.

How it behaves:

- **One move at a time.** A new tag replaces a move that is still running. A move longer than the reply (a dance is about 17 seconds) carries on while RMO listens.
- **Talking over RMO stops the move too**, and it goes back to listening.
- **Blending.** Each tick moves only part of the way toward where the head should be, so nothing jumps: not between listening and talking, and not into or out of a move.
- **History.** Claude sees its own tags in the conversation history. Without that it would learn from its own earlier replies that it doesn't use them.

#### Keeping the head off the body

Played exactly as recorded, some dance steps whipped the head around and knocked it on the front lip of the body: loud, and it looked out of control. Three things stop that, all measured on the robot on 2026-12-06:

- **A top speed and softer corners.** The head turns at most 150 degrees a second, and follows a recording 35% of the way each tick instead of exactly. Some dance steps jump 40 degrees between two frames (square waves, and the seams between chained steps); the first setting tried, 400 degrees a second, kept that snap. In the robot's own mic, the gentler setting made the same steps 7 to 14 dB quieter.
- **Nine dance steps are not used**: `chin_lead`, `head_tilt_roll`, `polyrhythm_combo`, `groovy_sway_and_roll`, `neck_recoil`, `sharp_side_tilt`, `simple_nod`, `pendulum_swing` and `chicken_peck`. Each was played twice on its own and these were the loudest by far (the big ear-to-shoulder rolls and the forward lunges). The emotion `dance3` is left out for one hard knock. The karate move, first built from three of those steps, went from peaks of about -4 dB in the mic to about -19 dB with its new steps.
- **A limit on nodding down when the head is low or forward.** The head was nodded down from 29 positions to see where it stopped following. At rest height it nods 28 degrees freely. Lower, the chin meets the lip sooner: about 24 degrees with the head 20 mm down, 16 at 30 mm, 9 at 40 mm, and about 11 degrees less for every 10 mm the head sits forward. Turning the whole robot changes nothing. The head also really nods 3 to 10 degrees further than it's told, so the loop stays 10 degrees short of those numbers (`clear_of_lip` in `motion.py`). Peekaboo, which ducks 40 mm while nodding, is the recording this changes most.

The mic numbers are rough: the room wasn't silent, so single loud moments could be the room. The chained dances still showed an occasional knock, and nobody has yet watched all 27 tags for how they look.

#### Turning toward a voice

The mic chip reports where sound comes from, measured from wherever the head points: 0 at RMO's left, a quarter turn straight ahead, a half turn at its right. Checked with a Mac voice straight ahead of the robot: turned 45, 30 and 50 degrees away to either side, RMO turned back to within 10 to 22 degrees of the voice in one to three seconds. That is as close as the chip gets in this room; it reads a voice to the side as nearer the middle than it is. It can't tell front from back, and it will turn toward a TV. RMO ignores differences under 10 degrees, turns at most 55 degrees either way, and doesn't listen for direction while it talks.

**Measured again on 2026-12-09, with the head at known angles, and it did badly.** With the app stopped, the head and body were turned to 0, 20, 40, 20, 0, -20, -40, -20 and 0 degrees through the daemon, and at each a Mac voice spoke for about four seconds from the Mac mini's own speaker, which doesn't move. The chip was read ten times a second (about 34 readings with speech at each angle). If the chip told direction, the head's angle plus the chip's reading would come out the same every time. It came out as -14, 22, 41, 21, 1, -24, -40, -22 and 1: the head's own angle. The chip's readings jumped between a few values (around 0, 26 and 40 to one side, 12, 25 and 37 to the other) at every angle, and their middle was within 5 degrees of straight ahead of the head in eight of the nine. So for that sound, what `direction` gives is where the head was pointing, not where the sound was. The rows are in `logs/doa_sweep_2026-12-09.json`.

- **What this does and doesn't show.** One sound was tried: a small speaker that fires at the table, at a spot nobody measured, with people talking elsewhere in the room at the time. A person talking toward the robot from a seat may read better, and on 2026-12-06 a laptop's speaker straight ahead did draw the robot back to within 10 to 22 degrees. But the steady numbers in the family's log (one person within a few degrees from line to line) don't settle it either way: the head follows a face by the camera, and a head that stays on one person gives a steady "direction" whatever the chip says.
- **With a person, it does tell direction, except close to straight ahead** (2026-12-10, 00:18; `doa_sweep.py`, the rows in `logs/doa_sweep_seat_2026-12-10.json`). One person talked toward the robot from their usual seat for the whole sweep. The head's angle plus the chip's middle reading came out as -44, -44, -37, -43, -44, -24, -39, -23 and -41 with the head at 0, 20, 40, 20, 0, -20, -40, -20 and 0: the same place, about 44 degrees to the robot's right, at seven of the nine. Read from 45, 65 and 80 degrees to the side, the chip was right to within a few degrees. The two misses are both the head at -20, with the person 25 degrees off to one side of where the head pointed: there the chip gave two answers, the right one (-23 to -28) and "straight ahead" (-2 to -6), and straight ahead had more readings, so the middle was wrong by 20 degrees. Stray "straight ahead" readings turned up at the other angles too. So the chip leans to "straight ahead of the head" whenever it is unsure, and takes it for a person who is within 25 degrees or so of where the head points.
- **What follows from that.** Two people 40 degrees or more apart are told apart. Two people sitting within about 30 degrees of each other are not, when the head is on one of them: the other's line reads as coming from where the head points. That is the case the short-line rule under "Voices" can get wrong. The chip's reading for the beam with the most speech in it (`AEC_AZIMUTH_VALUES` and `AEC_SPENERGY_VALUES`, saved with each row) was right at eight of the nine, one better than the number `get_DoA` gives; too little to build on from one sweep. The Mac mini's speaker, then, was a poor stand-in for a person.
- **Built on 2026-12-10, the rules written down before the sweep that will test them** (`_hear` and `where_from` in `rmo_chat/motion.py`):
  1. **The head's real angle.** Each reading is added to the head's angle as the daemon has it at that moment, measured from the base with the body's turn in it, not to the turn the app asked for.
  2. **Two answers.** A line's readings are split into "ahead" (within 12 degrees of straight ahead of the head) and "side" (the rest). If there are at least 3 side readings, they are at least a quarter of the line's readings, and at least two thirds of them lie within 10 degrees of their own middle, the line came from the middle of the side readings. Otherwise from the middle of all of them, as before.
  3. **A shorter skip after the robot talks:** 0.5 seconds, not 0.8. Checked first (`logs/echo_tail_2026-12-10.json`): while the robot's own speaker played a sentence, six times, the chip said "speech" in none of 337 reads. After it stopped, five times it never did, and once its last was 0.49 seconds after (which may have been someone in the room).
- **What will decide rule 2:** one more sweep, from another seat or by another person. "The seat" is the middle of head-plus-middle-reading over the head angles where the chip's middle reading is more than 25 degrees from straight ahead (all nine if there are fewer than three). The rule stays only if its direction is within 10 degrees of the seat at 8 or more of the 9 head angles, and at no angle more than 10 degrees further from the seat than the plain middle is. If that sweep never gives two answers, it is undecided and a seat nearer the middle is needed. On the first sweep, which shaped the rule and so proves nothing, it gives -44, -44, -37, -44, -44, -44, -39, -42 and -42: nine of nine, against seven. On the Mac mini's speaker it is no better than the middle (two of nine either way). `doa_sweep.py` prints both columns.
- **The second sweep (2026-12-10, 00:31; `logs/doa_sweep_seat2_2026-12-10.json`): rule 2 passes its marks, and shows no gain.** The same person, from a seat nearly straight ahead of the robot (4 degrees to its left, by the three head angles where the chip read well to the side). Head plus the chip's reading came out as 2, 6, 2, 15, 2, 1, 5, 6 and 3 by rule 2, and 2, 9, 3, 15, 2, 1, 4, 6 and 3 by the plain middle: within 10 degrees of the seat at eight of nine either way, and never more than 1 degree apart except once (6 against 9). So the rule stays, having done no harm, but the only sweep on which it helped is the one that shaped it. The one miss it didn't mend: with the head at 20 and the person 16 degrees to one side of it, the readings ran from -1 to -13 with no second answer to pick out, and both ways said 15. So a person 15 to 25 degrees off from where the head points can still read up to about 11 degrees nearer to it than they are.
- **Where that leaves direction.** With the head's real angle, a person talking toward the robot was placed within 10 degrees of their seat at 17 of 18 head angles over the two sweeps (16 of 18 by the plain middle; nine of the 18 are the sweep that shaped rule 2). That is good enough to turn to the right person, and to tell apart two people who sit 40 degrees or more from each other. It is not shown to tell apart two people within 25 or 30 degrees of each other, which is why the short-line rule under "Voices" stays off unless the owner says otherwise. Both sweeps were one person; nobody else has been swept.
- **Rule 3 can't be shown by a sweep.** The log of the next evening shows it, as the share of lines not spoken over the robot that have no direction: 30 of 204 before.
- **Read by GPT and Gemini that night** (the code and the numbers, once each, with names taken out). Both put the same thing first: the angle added to each reading is the turn the app asked for, or the head's angle as it was up to a second ago, not the head's angle at that moment, and the chip's pull toward the middle makes one person read differently as the head turns. Checked here: the sweep shows the daemon's head angle is measured from the base and includes the body's turn (asked 20, head 21.0, body 19.9), so reading it at each poll would be the right sum. Not built: it only matters once the chip is shown to tell direction at all. Also theirs, and left for the same reason: readings are skipped for 0.8 seconds after the robot stops talking, which is why 21 of the 30 lines without a direction came within three seconds of it starting to listen.
- **A failed read no longer switches direction off.** Until then, one failed read of the chip (an input/output error, as when two programs ask it at once) turned this off until the app was started again: three times in the first four days, for an hour or more each. Now the chip is asked again every 5 seconds (`DOA_RETRY_S`), and the log says when it answers again.

#### What was checked

- **Does Claude use the tags well?** In a text-only run of 18 answered turns, 13 got a fitting move (a dance, a wiggle, a look, a no, celebrating a spelling test, sadness for a goldfish, the karate move, peekaboo) and plain facts (seven times eight, the capital of Australia, the distance to the moon) got none. Claude's first token came no later than before.
- **On the robot**, with a Mac voice asking: every move started with its sentence, and the voice's first sound took 0.66 seconds as before.
- **Can the motors' noise pass for speech?** No. With the first, sharper playback: 73 seconds of the sharpest moves in silence started no turn, and a 31-second story with those moves the whole time had no speech-like run long enough to log. Four more karate moves and a dance in the app: the same.
- `tests/test_moves.py` needs no robot (`.venv/bin/python -m unittest discover tests`): tags land on the right sentences and are never spoken, the quiet marker still works beside them, every recording a tag names is on this Mac and plays to its end, the loop never moves faster than its top speed, nothing it sends nods past the lip limit, and it turns toward a made-up voice.

### Dancing along

"Armo, dance to the music" and RMO moves in time to whatever is playing in the room, for as long as it plays. Claude starts it with a tag, `[dance along] Ooh, music! Armo is listening for the beat.`, and from then on this is how RMO listens: nodding, swaying and flicking its antennas on the beat. It still stops to think and to answer, and then goes back to dancing.

- **Finding the beat** (`beat.py`). The last 8 seconds of what the mic hears are always kept in memory, and nowhere else, so a song that is already playing can be found at once. While RMO dances, twice a second it works out how sharply the sound rises from moment to moment (a drum hit, a strummed chord), how far apart those rises repeat (the tempo), and where they fall (the beat). Three looks in a row that agree are a beat, once most of those 8 seconds are music: on the robot it took 5 and 10 seconds from the first note. From then on each look only nudges the tempo and the timing. The bass counts extra, because in dance music a hi-hat often plays between the beats and the bass drum is what says which is which.
- **The moves** (`dance.py`) are worked out from the beat count, not played from recordings, which have a tempo of their own. There are four steps of eight nods each (a bob, a sway, a look from side to side, a bounce with alternating antennas), and the head is at its lowest exactly on the beat. Over 130 beats a minute RMO nods on every other beat: the stronger of the two, such as the bass drum's.
- **Starting early.** Measured on the robot on 2026-12-09, dancing to a made-up beat at 80, 110 and 130 nods a minute: the head arrived where it was sent 0.19 to 0.23 seconds late and the antennas 0.11, and a nine-degree nod came out at 55 to 70% of its size. So the head is asked for 0.20 seconds ahead, the antennas 0.11, and the nods are written a third bigger. Measured again with those leads, the nod was within 10 ms of the beat, the antennas within 2 ms and the sway 14 to 31 ms behind. Another 0.14 seconds is allowed for the sound to reach the app through the mic: the SDK's audio pipeline reports a delay of 144 ms at every start ("Audio pipeline latency" in the log), and its mic sink hands sound over that long after it was caught. That is read from the SDK, not measured, because a session can't use the mic, so it is the first thing to adjust by eye: `RMO_DANCE_EARLIER_S=0.05` in `personalities/.env` if RMO nods late, `-0.05` if early.
- **Only its name gets through.** While RMO dances, the song's own words are in the air, so a line reaches Claude only if it has RMO's name, or follows its name said alone ("Armo?", then "stop dancing"): not as a follow-up to what RMO said, and not by talking over RMO, which the singer would do every time. A voice no longer stops RMO mid-sentence then, a line is cut after 8 seconds instead of 30 (or a verse without a pause would hold "Armo, stop" back for half a minute), and a due timer doesn't wait for the singer to finish.
- **Stopping.** "Armo, stop dancing", or just "Armo, stop", ends it on the Mac without Claude (`stop_dancing` in `gate.py`); so does a nap, and Claude can end it with `[stop dancing]` when someone asks another way. Talk about stopping ("Armo, why did you stop dancing?") is not an order, and goes to Claude. RMO also stops by itself and says so: when it hears no beat for 30 seconds after being asked, and 8 seconds after it loses the beat. Time RMO spends talking counts toward neither, because it can't listen for a beat over its own voice. The beat is lost about 5 seconds after the music goes quiet, or within about 11 if the room stays loud. While it has lost the beat RMO listens with its head cocked to one side.

What to expect: music with a steady beat works, between about 60 and 185 beats a minute. The follower can't always tell a tempo from its half, so RMO may nod on every beat of one song and on every other beat of the next; either way its nods are on beats. Music without a steady pulse (a rubato string piece among the test recordings) is mostly, and rightly, not found. Talking never passed for a beat in the checks.

#### What was checked

- `tests/test_beat.py` (no robot, no mic): a band made from numpy alone, whose beats are known exactly, in five styles (rock, house with the hi-hat and bass between the beats, swing, reggae, a waltz). Run by hand on 2026-12-09 over 22 of its tracks, from 66 to 168 beats a minute, and 5 tracks of plain clicks, streamed in as the mic's sound would be: every one was found at its tempo or at half of it, with the count within 11 ms of the real beats and the beat never lost. The tests keep seven of those tracks and three of clicks, and add someone talking as loudly as the band, noise, and sound that arrives late and in lumps. Made-up talking, noise and silence are never a beat. A song that ends is noticed and the next one's tempo found, and RMO's own voice in the air neither loses the beat nor moves it.
- Seven recordings (librosa's examples, not kept here): six pieces with a steady beat were found within 9 to 12 seconds of their start (the 8 seconds are the empty window filling) and a man reading aloud never. Against librosa's own beats, which sit 38 ms after a click's, the follower's were 26 to 52 ms earlier on five of them, so about level. The sixth, a swing tune, came out a third of a beat away from librosa's, and nobody has listened to say which is right.
- `tests/test_dance.py`: every step has the head lowest on the beat; at every tempo RMO dances at, no step asks the head to turn faster than the loop's top speed or to nod past the front lip, and the antennas never lean in; the tags, the body, the listener's three changes, the stop phrases, and the app's loop from "dance to the music" to each way it ends.
- One look for the beat takes 8 ms, twice a second, and only while RMO dances.
- **On the robot** (2026-12-09), with a Mac voice asking and the music played through the Mac mini's own speaker, by the log. Asked "Armo, dance to the music", Claude answered `[dance along] Ooh, music! Armo is listening for the beat.` both times. The made-up band at 124 was found at 125, 5 seconds after its first note; a real drum-and-bass recording at 136 was found at 136 after 10 seconds, lost for 5 seconds in the middle, and found again. The strength was 0.34 to 0.38, against 0.4 to 0.85 for the same sounds straight from their files: the mic chip and a small speaker take a lot off, and 0.30 is the least that counts, so a quieter or more distant speaker may not be found. "Armo, stop dancing", said over the music, stopped it 2 seconds after the last word. When the recording ended, the beat was lost 6 seconds later and RMO said that the music had stopped 8 seconds after that. Nobody was watching, so whether the nods land on the beat to the eye is still open. After the changes from an outside review the same day: a slow made-up track at 72 was found at 72 after 8 seconds and danced at 72 nods a minute (before, it was found at 144 and RMO would have nodded between its beats), the track at 124 was found at 124 with a strength of 0.44, and "Armo, stop dancing" in one breath stopped it again. "Armo?" and then "Stop dancing" as two lines over the music did not, in the one try: the name alone wasn't written down as the name.

### Sounds

"Armo, what does a cow say?" gets a real moo. Claude writes a tag where the sound belongs, like `Armo knows that one! [sound: cow] That is what a cow says.`, and the app queues that clip on the speaker between the two sentences. The tag is never spoken. A clip needs no voice, so it starts at once, and the sentence after it is made while it plays.

RMO has 53 sounds, each a `.wav` in `sounds/`:

- **Animals (21):** cow, sheep, goat, pig, horse, rooster, chicken, duck, dog, cat, purr, lion, elephant, wolf, owl, frog, bee, cricket, bird, crow, dinosaur.
- **Weather, machines and the house (14):** thunder, wind, train, car horn, siren, race car, helicopter, doorbell, telephone, bell, clock, knock, footsteps, typing.
- **For stories and games (12):** applause, drum roll, drums, fanfare, sad trombone, piano, whistle, boing, fireworks, magic, baby laughing, snore.
- **Game sounds (6):** robot, laser, power up, power down, coin, ding.

How it behaves:

- **When Claude plays one.** When someone asks for a sound, and when a sound is the point: a guess-the-sound game, or a story with sound effects. A plain question gets none. In ten real requests on 2026-12-08, the cow, the laser, "a rooster and then a horse", a guessing game and a spooky story each got their sounds in the right places, and seven times eight, "how are you" and a spelling test got none. Claude's first token came no later than before (0.55 to 0.85 seconds).
- **A sound RMO doesn't have.** Claude is told the names, and to make anything else with RMO's own voice, in words: asked for a narwhal, it said "Armo thinks it goes eee, eee, click click click, whistle!" If Claude writes a name that isn't there anyway, the tag is dropped and the log says which sound was asked for.
- **Order.** A sound plays where its tag stands. Whatever the reply said before the tag is spoken first, even half a sentence, so "A cow goes [sound: cow] and a pig goes..." comes out in that order. Claude is asked to say at least a few words before a sound or to start with it, because the voice does one- and two-word lines badly.
- **Talking over RMO** stops a sound like it stops a sentence. A sound that had started stays in the history as its tag, so in a guessing game RMO still knows what it played when someone shouts the answer over its question.
- **A move can go with it.** `[dance] [sound: fanfare]` starts the dance as the fanfare starts.
- **History.** Claude sees its own sound tags in the conversation history, as with moves.
- **RMO's own beeps.** Three clips play by themselves, with no tag and no call to Claude: a ding before a due timer or reminder, the power-down sound after the nap line, and the power-up sound before the wake line. They are three of the tones made in `make_sounds.py`, the ones that sound like RMO itself, and the app queues each a sentence's pause from its line (`DUE_SOUND`, `NAP_SOUND` and `WAKE_SOUND` in `rmo_chat/app.py`). The ding is said to the end like the timer's line, during a nap too. Without the clip, the line is said as before. Added 2026-12-08 and not yet heard: the timer's words still start with "Ding ding ding", which may be one ding too many after a real one.

#### Where the clips come from

They are made on this Mac by `make_sounds.py`. Nothing is recorded from anywhere.

- **47 come from a text-to-sound model**, Stable Audio 3 small SFX (Stability AI), run through the same `mlx-audio` library as the voice. It is asked for "A single cow mooing loudly, close up, clean recording" and makes a clip in about a tenth of a second. The model is 3.5 GB in the Hugging Face cache (`mlx-community/stable-audio-3-small-sfx`), under Stability AI's Community License and Google's Gemma terms. It is only loaded by `make_sounds.py`, never while RMO runs.
- **6 game sounds are a few tones each**, worked out in code in the same file: the same every time, and they need no model.

To add a sound, describe it, listen, and try another take if it's off. RMO has it the next time it starts:

```bash
.venv/bin/python make_sounds.py narwhal --describe "A narwhal clicking and whistling under water" --play
```

```bash
.venv/bin/python make_sounds.py narwhal --describe "A narwhal clicking and whistling under water" --take 2 --play
```

Any other `.wav` put in `sounds/` works too, named for what Claude should write (`fire truck.wav` is `[sound: fire truck]`).

#### How a clip is made ready

Every file in `sounds/` gets the same treatment when RMO starts (`ready` in `rmo_chat/sounds.py`), so a clip from anywhere fits:

- One channel, at the voice's sample rate.
- Nothing below 200 Hz. The robot's speaker can't play much under 250 Hz, and a rumble nobody hears would still count toward how loud the clip is taken to be.
- The silence at both ends cut, at most 4 seconds long, with a short fade in and out.
- As loud as the voice. RMO's voice was measured over 220 saved clips: its louder stretches sit at 0.047 (RMS) and its peaks at 0.30. A clip is brought to 0.05, then turned down if its peak would pass 0.8. Four clips that are mostly sharp knocks come out quieter for that: typing at about half the voice's loudness, and helicopter, snore and drums a little under it.
- A little of the voice's robot effect (0.2, where the voice has 0.4), so a sound comes out of the same tin speaker as the voice.

#### What was checked

Nobody has listened to the clips (see "Not yet heard on the robot"). What stands in for that:

- **Named blind by two listening models.** The model's takes differ a lot: of four takes of "a sheep", one was heard as a duck and one as a cow. So each take was played, as RMO plays it, to an outside model that takes sound (OpenAI's `gpt-audio-1.5`), which was asked only "what is making this sound?". Takes it named correctly, with nothing else audible, went to a second model (`gpt-audio`) with the same question. The take in `make_sounds.py` is one both named correctly. The 44 finished files in `sounds/` were then named once more, all correctly, with two soft spots: the goat was heard as a sheep that time, and the dinosaur is "a roar" to every listener (a lion's, an elephant's).
- **What didn't pass and was left out.** 1,462 takes of 79 sounds were made, and 47 sounds were kept. Monkey, snake, donkey, mouse, tiger, bear, turkey, dolphin, rain, ocean, explosion and ghost are among those with no take that both models named. Several of them are low sounds that lose their body under 200 Hz. RMO makes them in its own voice. The pig was among them until 2026-12-08: 24 takes of three descriptions gave none that both models named, and then one of six new descriptions ("Pig grunting and oinking in a barn, isolated, no background") gave 8 of 16, and the take kept was named a pig six more times. So a sound with no take may only want other words. The other five descriptions were heard as dogs, ducks, snoring and an electric drill. The same was then tried for 17 animals at once, four new descriptions and 12 takes of each: a cricket and a cat's purr came out of it, and nothing else. Donkey, snake, mouse, turkey, seal, parrot, dolphin, whale, goose and cuckoo had no take the first listener named, in 48 each; they were heard as dogs and birds. Every bear and tiger was a lion. A woodpecker was a woodpecker to one listener and a bouncing ball to the other, and the one seagull both named has waves under it.
- **Real recordings were tried for two** (2026-12-08): a donkey's bray (CC0) and a grizzly bear (public domain, US National Park Service), both from Wikimedia Commons. Neither listener named any cut of either, nor the donkey's whole 13-second bray untreated: a real bray is a long wheeze, heard as a dog or a baby, and the bear recording is huffs and jaw pops. Neither is in `sounds/`.
- **The game sounds** are not checked at all. The same two models, given a list to choose from, put them among game and robot sounds but not reliably on the right one (and often heard a falling pitch as rising), so their choices decided nothing. Each is a few lines of tones in `make_sounds.py`; listen with `--play` after changing one. A buzzer both models heard as a bell was left out.
- `tests/test_sounds.py` needs no robot and no model: tags land in the right place and are never spoken, however the reply streams in; a clip is made ready the same whatever it was; every sound in `make_sounds.py` has its clip; in the app's own loop the clip is queued between its sentences and the voice is never handed the tag; a sound that had started when someone talked over RMO stays in the history; and the three beeps play in their places around a nap and a timer.
- **One outside review.** GPT and Gemini each read the code once. Taken from it: a full stop left behind by a tag (`A cow goes [sound: cow].`) is no longer sent to the voice, and the code and tests got smaller. Not taken: getting the clips ready when they are made instead of when RMO starts (it takes 0.12 seconds for all 50, and the loudness and robot effect still have to be tuned by ear), and cases a reply would have to break the prompt to reach (a timer confirmed with only a sound).

### Looking things up

RMO has Claude's web search tool, so it can answer the news, scores, the weather somewhere else and anything else current. The search runs on Anthropic's side, inside the same streamed request, so there's no tool loop in the app. The weather at home doesn't need it (see "The weather at home").

- **While it searches.** The moment a search starts, RMO says a line like "Ooh, let Armo check the internet!" (one of `LOOKING` in `brain.py`), so nobody waits in silence. The prompt tells Claude not to announce searches itself: at low effort it often searches before writing anything, and its own "Let me look!" then arrived after the results, doubling up. If Claude does write something before searching, that's said instead, right away.
- **The answer.** Its first sentence is made like a reply's first sentence, since everyone is waiting again.
- **No links or sources out loud.** Citations arrive as data beside the text and are never spoken. The prompt asks Claude not to name websites or weather services ("the forecast", not "AccuWeather"), and `speakable()` strips anything that slips through: links, web addresses, "(source: ...)", "weather.com" (read as "weather"), `[1]`, and turns °F, °C and % into words.
- **History.** Only what RMO said goes into the history, never the search results. Follow-ups still work ("And what about tomorrow there?"), with a new search. If someone talked over the answer, the sentence RMO was about to say is kept too (see "Interrupting RMO"), so a follow-up about it needs no new search.
- **Where RMO is.** The search gets the Mac's timezone and the country it's in, so "the news" means the US news. Set `RMO_CITY` (and `RMO_REGION`) to give it a home for "What's the weather?"; without one, RMO asks which city, or uses the last city talked about.
- **Which tool.** It uses `web_search_20250305`, not the newer `web_search_20260209`. The newer one filters results by having Claude write and run code over them, and at low effort that put the answer at 7.3 to 9.5 seconds after the request instead of 3.3 to 4.0, with worse answers: twice a regional Indian news roundup for "What's the big news today?", and a stale weather page. `RMO_SEARCH_TOOL` switches it. At most three searches per reply.

### The weather at home

Asked "what's the weather going to be like tomorrow?" on 2026-12-07, RMO first asked which city, then took ten seconds to search, and the answer went wrong in two ways (see the log of 18:15). Its second sentence, the one with the temperatures, took 5.7 seconds to voice, and "What's the temperature?" was said into that silence and stopped it. The follow-up then searched again and found forecasts that disagreed. Three sources gave three highs for that Tuesday: 45 from the search, 42 from the National Weather Service, 39 from Open-Meteo.

So the forecast for home no longer comes from a search (`rmo_chat/weather.py`):

- **Home** is `RMO_CITY` and `RMO_REGION` (its name, for the prompt and the search) and `RMO_LAT` and `RMO_LON` (where it is on the map, for the forecast) in `personalities/.env`, which is not in the repository. Without the two numbers there is no forecast and the weather is a search, as before.
- **The forecast** is the US National Weather Service's for that spot (free, no account, US only), read every half hour on its own thread. Only the two numbers are sent. A read that fails, or doesn't look as expected, changes nothing and is tried again in five minutes; three hours after the last good read RMO has no forecast and searches.
- **Claude gets it with each message**, beside the time and the notes: a line for now (this hour's forecast, with the wind) and a line for each of the next seven days with its night (sky, high and low, chance of rain or snow, and the forecaster's own sentence about how much snow or rain, when there is one). That is about 315 tokens, measured. What never changes (whose forecast it is, Fahrenheit, what it leaves out) is in the system prompt, which is cached.
- **The prompt** tells Claude to answer home weather from it without searching, to put the sky and the temperature in the first sentence, to search for what it doesn't have and for any other place, and not to bring the weather up unasked.
- **One site at a time when it does search.** A weather search brings back seven or eight sites that never quite agree. The prompt tells Claude to pick one and answer from it (the National Weather Service's page when it is among them and is for the right day), to take from a second site only what the first doesn't have, and never to mix two sites' numbers for the same thing. Asked of Claude twice each on 2026-12-07: Seattle, Chicago's weekend and Seoul each got one plain answer, with "another forecast says" for an extra. Tried first and dropped: putting "weather.gov" in every weather search. The results were then nearly all the weather service's pages, but old copies of them, and RMO gave up on Seattle and on Chicago ("what came back looked old"). Two runs can still pick different sites, so the numbers can differ from one asking to the next. Wind at home is still not found this way: the pages that come back for a town this small are for other days.

Checked in text against Claude with the real forecast (2026-12-07): "what's the weather going to be like tomorrow?", "how cold is it right now?", "is it going to snow this week?" and "do I need an umbrella on Saturday?" were each answered from the forecast with no search, the first sentence ready 0.6 to 2.0 seconds into the request; a joke didn't mention the weather; Seattle was searched, "and the day after?" stayed with Seattle, and "what about here at home?" came back to the forecast. `tests/test_weather.py` covers the rest with a stand-in for the weather service. Not yet asked by voice on the robot.

**Made simple again** (2026-12-07). After three rounds of reading by GPT and Gemini this had grown to 314 lines and 678 of tests, most of it for cases they could imagine and this house won't meet: a second service to find the town by name (with rules for ghost towns and towns of the same name), a check of every field the weather service sends, and special handling for a forecast that had moved, one the service hadn't updated for a day, and a Mac that slept. It is now 145 lines and 253 of tests. What the readings found that was real is kept: "0.5 inches" is no longer cut at its decimal point, and a bad reply from the service can't replace a good forecast or break an answer.

Limits: "now" is the forecast for the hour, not a thermometer. Wind and gusts after now aren't in what Claude gets, so "will it be windy tomorrow?" is a search, and for a town this small the search found no number; the forecaster's wind sentence for today and tomorrow would add about 50 tokens. Weather warnings aren't read. After the Mac has slept, the next read can be up to half an hour away, and until then the weather is a search.

### Memory

RMO keeps a few notes about the family from one conversation to the next: names, who is who, birthdays, favorites, and whatever it was asked to remember. Until 2026-12-06 it started blank after every restart.

- **What gets a note.** What someone asks it to remember ("Armo, remember that Sam's birthday is on May third"), and plain, lasting facts about the family that someone tells it ("Armo, we have a cat called Miso"). Not chit-chat, moods, what someone did today, or things it looked up. Health, money, passwords and codes, addresses, phone numbers, trouble at school or work, and arguments are kept only when someone asks RMO to remember exactly that.
- **Only what reached RMO.** Claude writes the notes, so a note can only come from a line that passed the gate (see "What reaches Claude"). Nothing dropped by the gate or heard during a nap can become one. Two more rules are code, not requests to Claude: a turn where RMO says nothing stores nothing, and neither does a reply nobody heard a word of (see "When a reply counts"). And if RMO answers a line that wasn't for it and you say "Armo, not you", whatever that answer did to the notes is undone: a note it saved is gone, and a note it forgot is back.
- **Names, not voices.** RMO can't tell voices apart, so every note is a whole fact with a name in it ("Kim's favorite food is sushi"). When someone says "my favorite food is pizza" and RMO doesn't know who is talking, it asks first.
- **Forgetting.** "Armo, forget that", "Armo, forget what I said about the recital", or "Armo, forget everything". Or change the file. Either way the note is gone from the next thing sent to Claude.
- **Tidying up.** "Armo, tidy up your memory" (or "clean up your memory"). RMO forgets the notes about a day that has passed and the notes that repeat another one, says what it cleared out, and keeps everything else, birthdays and other yearly things included. Nothing expires by itself: a note about last month's school play stays until someone asks for this, or for that note to be forgotten.
- **The file.** `memory/notes.md`, gitignored and never committed: one fact per line, each starting with "- ". Change or delete lines in any editor. RMO reads the file again for every message, so an edit needs no restart.
- **Small.** At most 40 notes of at most 160 characters each, and no duplicates (`MAX_NOTES` and `MAX_CHARS` in `rmo_chat/memory.py`). When the notes are full nothing is dropped to make room: RMO says its memory is full and asks you to have it forget something, or tidy up, first. Dropping the oldest would lose the family's names first, and RMO never forgets a note unless someone asks.
- **Using them.** RMO is told to use what it knows the way a friend would (a name, a favorite when it fits) and not to recite it. "Armo, what do you remember about us?" gets the list.

How it works: Claude ends a reply with `[remember: ...]` or `[forget: ...]`. `brain.py` takes those out like the move tags, never speaks them, and changes the file when the reply ends. A note is removed only when the tag has its exact words (or says "everything"); a near match removes nothing. The notes go to Claude with each message, beside the time, read fresh from the file. So there is no extra request, nothing in front of RMO's first word, and the cached system prompt never changes, not even across restarts. The other way to save notes, a second request after each turn asking what was worth keeping, would send every answered exchange to Claude twice to find a note in about one turn out of five.

Checked on 2026-12-06:

- **In text, against Claude**, with a temporary notes file: 43 lines over five conversations, with restarts between them. RMO saved ten notes, all sensible ("Sam's birthday is May 3", "Alex is Sam's dad", "Sam can't stand broccoli", "The recital is on December 19, 2026"), and asked who was talking before saving "my favorite food is pizza". It saved nothing from a joke, a sum, "I'm so tired today", "I had a great day at school", a bad grade, a garage code it wasn't asked to keep, or three lines it stayed quiet for. A phone number it was asked to remember, it kept. Told "Sam's birthday is next Saturday", it asked which Saturday instead of guessing. After a restart it knew the birthday, the cat and the recital, suggested pizza for dinner because it was Kim's favorite, and greeted Sam without listing what it knew. "My favorite food is sushi now" replaced the pizza note; "forget what I said about Sam's birthday", "forget my dad's phone number" and "forget everything" each removed exactly that, and asked again afterwards RMO said it didn't remember.
- **Full, and edited by hand.** With room for three notes and three kept, RMO twice said its memory was full and forgot nothing; after "forget how old Sam is" it saved the recital it had been asked to keep. With "Kim plays the cello" changed to "the drums" in the file between two questions, the second answer was the drums.
- **Tidying up.** With 15 notes holding two repeats ("Sam loves soccer" beside "Sam's favorite sport is soccer", and the cat twice) and two passed dates (a school play in November, a dentist appointment on December 1), "tidy up your memory", "clean up your memory, please" and "can you tidy your notes?" each removed exactly four: one of each pair and both passed dates. Sam's birthday, a recital on December 19 and a visit on December 24 stayed. It did the same in three tries before the prompt mentioned tidying at all; the line was added so that "tidy" means only this. With nothing to tidy, it removed nothing, 2 times out of 2. With a full memory, it offered the tidy-up, 2 out of 2, and afterwards saved the note it had been asked to keep. On the robot, with five test notes in the file and something else talking in the room, "Armo, tidy up your memory." from a Mac voice removed the passed piano lesson and the second mango note and kept a birthday, a concert on December 19 and the first mango note. RMO's first try at answering was cut off by the other sound after one word and, as it should, changed nothing; the answer that did the tidying started 4.2 seconds after its line, with Claude taking 2.6 seconds instead of the usual 1.0 to 1.8.
- **Lines RMO stayed quiet for.** They stay in its last 12 exchanges (see "What reaches Claude"), so they can still become a note if someone asks by name. After a quiet "The spare key is under the blue flowerpot, okay?", "Armo, remember what I just said." saved the key note 3 times out of 3. After a quiet line about Grandma's birthday, "Armo, when is Grandma's birthday?" was answered 3 times out of 3 and saved nothing; twice RMO asked whether to keep it.
- **On the robot**, with a Mac voice: "Armo, remember that Samantha's favorite fruit is mango." put that line in the file. After restarting the app, "Armo, what is Samantha's favorite fruit?" got "Samantha's favorite fruit is mango!" Then "Armo, forget Samantha's favorite fruit." emptied the file, and the same question got "Hmm, Armo does not remember that one." Time to first word was 2.9 to 3.2 seconds on all four turns, as before. Just before, with people talking near the robot, two lines of theirs reached Claude as follow-ups; RMO stayed quiet for both and nothing was saved.
- **Speed.** Over ten questions asked in turn with 20 notes and with none, Claude's first token came at a median of 0.88 seconds with the notes and 0.78 without, measured while four other checks were running; the usual spread between two runs of the same thing is as large.
- `tests/test_memory.py` needs no robot and no Claude: the tags are found and never spoken however the reply streams in (a full stop inside a tag is where a sentence could otherwise be cut), a sentence doesn't wait for the tag after it, notes are saved, read back by a fresh start and forgotten only by their exact words, duplicates and over-long notes aren't kept, a full file keeps what it has, a turn with no words and a reply that was cut off store nothing, "not you" takes back only the last line's note, and the system prompt is the same for every request.
- **Read by two other models.** GPT and Gemini each reviewed the code twice, once for mistakes and once for tidiness. Kept from the first: a note is forgotten only by its exact words (it used to guess from part of one), a cut-off reply stores nothing, "not you" can no longer take back an older note, notes in other alphabets are compared properly, and the notes travel with each message instead of sitting in the system prompt, where a forgotten one stayed until the next restart. From the second: less code and about half the tests, with the same behavior; every check in this list was run again afterwards.

Limits:

- **The notes go to Claude.** The file stays on this Mac, but its lines are part of every request, since that is how RMO knows them.
- **Anyone can add, change or wipe.** A guest or a child who says RMO's name can have a note saved or say "Armo, forget everything". There's no undo.
- **A quiet line can be saved later, by name.** See "Lines RMO stayed quiet for" above. Making that impossible would mean RMO no longer keeps such lines at all, so it also couldn't answer "Armo, what did she just say?".
- **RMO assumes the same person is still talking.** After "It's Kim" it calls whoever speaks next Kim, and would file their "my favorite..." under Kim, until someone says who they are.
- **Notes can go stale or repeat.** Only word-for-word repeats are refused, and a dated note outlives its date. The tidy-up clears both, but only when someone asks, and what counts as a repeat is Claude's call.
- **Mishearings are saved as heard**, misspelled names included. Fix them in the file.
- **Talking over RMO's first word loses the note.** A reply nobody heard a word of stores nothing. Once RMO has begun to answer, the note is kept (see "When a reply counts").
- **RMO can say "forgotten" when nothing was.** If Claude doesn't copy the note's words exactly, nothing is removed (the log says `notes forgotten: 0`). It copied them exactly every time in the checks.
- **Forgetting empties the file, not everything.** RMO still has the last 12 exchanges until they roll off or it restarts, and `logs/rmo.log` still has the line that was said and the `remembered:` line under it until the log rotates. (When a note is forgotten the log says only `notes forgotten: 1`.)
- **Claude picks what's worth a note.** Its picks were sensible in every line checked, but nothing proves the next one will be.
- **Family voices at the robot's mic are untested**, as for the name gate.

### Household words

RMO can learn the family's own words and sayings: made-up words, ordinary words used a special way ("the cave" for the basement office), things the family says that mean something particular in a certain situation, and names its voice gets wrong. They are there so that RMO understands them; it doesn't talk that way itself unless asked. Added 2026-12-08.

- **The file.** `memory/words.md`, gitignored: one word or saying per line, `- the word: what it means here`, with when it means that if it matters (`- the usual: when Sam says it about dinner, he means pizza`). Write the family's list there in any editor. RMO reads the file again for every line it hears, every message and every sentence it says, so a change needs no restart.
- **Hearing.** Every entry of up to three words goes into the hint Whisper gets, in front of RMO's name, so it is written that way more often. A longer saying is made of words Whisper knows, and the hint was only measured with entries that short (`HINT_WORDS`).
- **Meaning.** The list goes to Claude with each message, beside the notes. Claude takes a word the family's way, and takes a misheard one for what it is ("snore full" for "snorfle"). Where an entry says when it is meant that way (who says it, what is going on), it counts only then, and an ordinary word keeps its ordinary meaning when that is what's being talked about.
- **Understanding, not talking.** RMO is told to use what the list tells it like anything else it knows, but in plain words: "the basement office", not "the cave". It says a family word when someone asks what the family calls something, or asks it to say it the family's way. This is a request to Claude, not code, and it holds most of the time, not always (see the checks).
- **Teaching a word or a saying by voice.** "Armo, in our house zoomies means the dogs running around like crazy", "Armo, when we say pajama day we mean nobody is going anywhere", or "Armo, when Sam says it's that kind of day, he means he wants coffee before anyone talks to him". Claude ends its reply with `[word: zoomies | when the dogs run around like crazy]` and the line is added to the file, spelled the way speech-to-text wrote it. "Armo, forget the word zoomies" removes it (`[forget word: zoomies]`). A plain fact about the family is still a note.
- **Teaching how to say a word.** "Armo, you're saying Saoirse wrong", with or without how it should sound ("the first part rhymes with ear"). Claude starts its reply with `[say: Saoirse | Seer-sha]`, a spelling by sound, says the word in that same reply and asks whether it was right. "No" gets another spelling; "yes" needs nothing more, because the spelling is kept from the moment the tag is written. From then on the voice is handed that spelling wherever the word comes up ("Saoirse's" too), while the log, the history and Claude's own text keep the word as written. `[say: Saoirse | Saoirse]` goes back to the word as written.
- **Why telling RMO didn't work before.** Speech-to-text writes the sound a person makes as the word itself ("it's Saoirse, not Saoirse"), so the sound never reached Claude; and Claude only writes letters, which the voice turns into sound by itself, one sentence at a time, without ever seeing the notes.
- **By hand, for a word RMO gets wrong.** After the meaning: `| say as: Seer-sha` for the voice, and `| heard as: snorful, snore full` for spellings the log shows speech-to-text writing, which Claude is told. RMO never writes "heard as" itself.
- **Undone like a note.** A reply that says nothing keeps nothing, a reply nobody heard a word of is taken back, and so is one answered with "Armo, not you".
- **Small.** At most 50 words (`MAX_WORDS` in `rmo_chat/words.py`), a meaning of at most 160 characters. When it is full RMO says so.

How it works: `rmo_chat/words.py` reads and writes the file. `listen.py` puts its words into Whisper's hint. `brain.py` sends the list with each message and acts on the tags: `[word: ...]` and `[forget word: ...]` at the end of a reply, like the notes; `[say: ...]` as it streams in, so that the sentences after it are already said the new way. `rmo_tts.py` swaps in the spelling by sound just before the accent is applied, and the accent leaves it alone.

Checked on 2026-12-08:

- **RMO's name is still caught with a longer hint.** The rule was written before the run: every word stays in the hint if the gate catches RMO's name at most 3 times fewer in 128 clips, and no more names are made up. With 16 Mac voices reading 8 lines with the name, 4 without, and 6 with a household word, and 12 stand-in words in the hint (the family's list wasn't written yet): the name was caught in 128 of 128 clips with the words in the hint and 124 without, no name was made up in 64 lines either way, and the household word was written right in 96 of 96 lines against 92 ("Marda", "Martha", "Rajal" and "second break fast" without the hint). The clips went straight from the Mac voice to Whisper, not through the robot's mic. The rows are in `logs/hint_check_2026-12-08.json`.
- **A spelling by sound changes what the voice says.** RMO's voice made two sentences with the name of one of the family's pets three times each, as written and in four spellings by sound, and Whisper, with no hint, wrote down what it heard. As written it heard the name twice and four different other words. In the best spelling, two syllables with a hyphen between, it heard the name three times and three near spellings of it. A second hyphenated spelling did about as well; the two without a hyphen, run together or as two words, did worse. Six tries a spelling is few, and Whisper is not an ear: the clips are in `voice_samples/words_2026-12-08/` to listen to. `memory/words.md` starts with that name and its best spelling on the strength of this.
- **In text, against Claude**, with RMO's real prompt, a copy of its notes and a temporary words file. Fourteen short scenes, once: it took "I'll be in the cave" the family's way, called the office the cave when asked where Kim works, read "a snore full" as a snorfle, answered a question about bats and caves plainly, saved "zoomies" and "pajama day" as words and a favorite food as a note, forgot a word when asked, told a joke with no household word in it, and stayed quiet for a line about the cave that was said to someone else. Then four scenes about pronunciation, three times each: the `[say: ...]` tag came first in all 15 replies that had one, so the word in that reply was already respelled when it reached the voice.
- **On the robot**, once, with a Mac voice asking about the pets: the voice was handed the sentence with the name in its spelling by sound, and the log kept the name as written. The first restart with this change crashed on the first line RMO heard, because the listener's new field hid its own `words` method; RMO was down for about four minutes. No test builds the real listener, so a spoken line after a restart is the check for that.
- **Understanding without using, and sayings in context**, in text against Claude, after RMO was changed to stop using the words itself. A saying listed as what one person means by "the usual" about dinner was applied when that person wanted the usual, questioned when someone else did, and left out of a question about the film The Usual Suspects; three sayings taught by voice were saved with their "when", and "on Fridays we always order pizza" became a note. Getting RMO to keep the words out of its own talk took three wordings. The first still said "down in the cave" and "good snorflers". A blunt "don't say one yourself" beside the list stopped that but, in one scene, made Claude argue with itself out loud and end in a refusal 6 times out of 8. The wording kept was decided by one run with its rule written first (no such reply at all, and a family word used unasked at most once in 9 tries): 0 of 29 replies went wrong and "second breakfast" was used once in 9. With the family's own first entries, ten scenes: it used one of their words unasked once, set a five-minute timer when asked for five of the family's word for minutes, read a misheard spelling of that word as minutes too, and took a running joke about a pet as a joke.
- **On the robot again**, after that change, with a Mac voice asking what one of the family's made-up words means: the word was written down spelled right, and RMO answered with its meaning.
- `tests/test_words.py` needs no robot and no Claude: a hand-written file reaches Whisper, Claude and the voice, a saying of more than three words staying out of the hint; learning keeps what wasn't changed; a spelling by sound replaces the word and its possessive but not "don't" for "Don" or "less" for "Les", and the accent leaves it alone; `[word: ...]` counts at the end of a reply and `[say: ...]` before the next sentence; a reply with no words keeps nothing.
- **Read by two other models**, once. GPT and Gemini each read the whole files. Kept: a short word is no longer respelled inside a longer one ("Don" in "don't", "Les" in "less"), forgetting a word makes room for a new one in the same reply, and a `[say: ...]` tag with no spelling changes nothing. Left alone: headings a person adds to the file are dropped when RMO next writes it (as in the notes file, and the file says so), and a word whose spelling by sound is taken away stays in the list, where it still helps the hearing.

Limits:

- **Nobody has heard it on the robot.** Not the first spelling by sound, not a lesson by voice. See "Not yet heard on the robot".
- **Respelling is the only lever.** The voice works out sounds from letters, so a word may take a few tries, and some sounds may have no English spelling that it reads right.
- **RMO spells a new word the way speech-to-text wrote it.** That is the spelling Whisper is then hinted with, so it holds together, but it may not be how the family would write it. Fix it in the file.
- **Anyone who says RMO's name can teach or forget a word**, as with the notes.
- **The words go to Claude** with every message, as the notes do.
- **Plurals aren't respelled** unless the plural is the word in the file: "Saoirses" is said as written.
- **The hint was measured with stand-in words and Mac voices.** A family word that sounds like RMO's name could change how often the name is caught; `voice_check.py` uses the same hint, so a run of it after the list is written would show that.

### A question once a day

RMO's voice can ask one person one fixed question once a day: the first time on a day that RMO answers something they said. Added 2026-12-09.

- **The file.** `memory/daily.json`, gitignored and written by hand: `{"who": "Sam", "ask": "Sam, did you feed the fish today?"}`. `who` is the name RMO knows the person's voice under; `ask` is the question, word for word. RMO adds `"asked"`, the day it last asked, so a restart doesn't ask again. The file is read again for every reply, so a change needs no restart, and deleting `"asked"` has RMO ask again today. Without the file RMO asks nothing.
- **Code says it, not Claude.** Claude answers the person as usual and is told nothing about the question. Code then adds it as the last sentence of the reply, so the answer comes first and the person's "yes" or "no" falls inside the ten seconds in which a line needs no name. A household word in the question is written as it is listed, so the voice reads it from its spelling by sound; Claude might write it another way, and then it wouldn't be swapped.
- **Who it is for is decided by voice alone.** The message has to match the person's voice (see "Voices"), which takes about a second of speech. So "first time" really means their first line that is long enough to tell. The camera isn't used: the person in view may not be the one talking.
- **It waits when the moment is wrong.** Not after a line RMO stayed quiet for, not while a riddle or a trivia question is open or being thought up, not while RMO is learning a voice or dancing, and not after a reply that itself ends with a question. It then goes with the reply to their next message.
- **Asked means heard.** If the reply is talked over before half of the question has played, the day is taken back and the question comes again with the next reply. With half or more heard it counts: an answer often comes before the last word.
- **Claude sees it afterwards.** In the history the question is marked as said by the voice by itself, like a trivia question, so Claude makes sense of the answer. Nothing was added to RMO's prompt for this.

How it works: `rmo_chat/daily.py` reads and writes the file. `Brain.reply` adds the question after Claude's lines (`_daily_question` decides whether this is the moment), and `Brain.cut_short` takes the day back.

Checked on 2026-12-09:

- **In text, against Claude**, with RMO's real prompt and copies of the notes and words, four scenes, once each. After a reply that ended with the question, in the person's voice and without RMO's name: "No!" and "Yeah, a little bit." each got a short answer in good fun, a line to someone else about a shoe got `[quiet]`, and a parent's remark about the answer was taken up. Claude wrote the household word itself in two of the four, each time as listed.
- **Read by two other models**, once each, plan first and then code. From the plan: code says the question instead of Claude wording it, and the day counts only when the question was heard. From the code: a tag with a name in it (`[forget face: Sam]`) could change who was taken for the speaker; an answer given before the last word made RMO ask again; a sound at the end of a reply hid that the reply ended with a question. All three are fixed and tested. Left alone: a power cut between saving the day and saying the question skips that day, and a reply that ends with a quoted question is followed by the daily one.
- `tests/test_daily.py` needs no robot and no Claude: one person, once a day, across a restart; nothing without both parts of the file; the question last and once; each reason to wait; talked over before half, and answered before its last word.

Limits:

- **Nobody has heard it on the robot.** See "Not yet heard on the robot".
- **A short first line doesn't count.** In the log up to 2026-12-09, 160 of 265 lines that reached Claude were too short to tell whose voice they were in.
- **A voice taken for the wrong person** would get the question, or use it up. How often that happens with the family's voices at the robot's mic hasn't been measured (see "Voices").
- **The same words every day**, since code says them.

### Timers and reminders

"Armo, set a timer for five minutes." "Armo, set a pasta timer for an hour and a half." "Armo, remind me at seven to take the trash out." "Armo, remind me in twenty minutes to check the oven." When the time comes RMO says so by itself. Until 2026-12-06 it never spoke unless spoken to, apart from its hello and its nap lines.

- **When one comes due** RMO plays a ding and says a fixed line with the label in it, with an excited move: "Ding ding ding, the pasta timer is done!" or "Ding dong, Armo has a reminder: take the trash out!" The line is put together on the Mac with no call to Claude, so it needs no network. Its audio is made up to four seconds early, so the ding plays on time and the words follow it by a little over a second.
- **Not over anyone.** It waits for a moment when nobody is speaking and RMO isn't answering someone. Once it starts it is said to the end: talking over it doesn't stop it, unlike everything else RMO says. With its ding it's about four seconds long, and it is there to be heard.
- **Twice at most.** If nobody answers, RMO says it once more 30 seconds later ("Armo says it one more time, the pasta timer is done!") and then lets it go. An answer is any line with RMO's name ("Thanks, Armo", "Armo, stop"), or any line RMO replies to: right after the timer, "Thanks!" needs no name, like any follow-up.
- **During a nap** RMO still says it, lying down and without moving, and goes on napping. Someone who set a pasta timer before dinner still wants it. Only a line with RMO's name counts as an answer then, and nothing is sent to Claude.
- **Asking and cancelling.** "Armo, how long is left on the pasta timer?" "Armo, what reminders do I have?" "Armo, cancel the pasta timer." "Armo, cancel everything." "Armo, make the pasta timer fifteen minutes instead."
- **Across a restart.** What is waiting is kept in `memory/timers.json` (gitignored), so it survives a restart. One that came due while RMO was off, or the Mac asleep, is said after the hello in words that say so: "Oh no, Armo is late with a reminder: take the trash out!" More than 12 hours late, it is dropped unsaid.
- **Small.** At most 10 waiting at once, none sooner than 5 seconds or further than a year ahead (`rmo_chat/timers.py`).
- **Nothing that repeats.** "Every weekday at eight" isn't there yet. RMO says so and offers to set the next one.

How it works: like the notes. Claude ends a reply with `[timer: 300 | pasta]`, `[remind: 2026-12-07 07:00 | take the trash out]` or `[cancel: pasta]`, and `brain.py` takes the tag out before anything is spoken. Claude works the date out from the time that comes with each message. Seconds count from when the line reached Claude, about a second after the person stopped talking, not from when RMO finished answering. What is waiting goes to Claude with each message, with how long each has left already worked out, so "how long is left?" needs no arithmetic and no extra request, and the cached system prompt never changes. The app's wait for someone to speak now also ends when something is due (`next_turn` in `listen.py`); that is the only way RMO speaks first. Claude sees in the conversation what its voice said by itself, so "thanks" or "what was that for?" makes sense to it. As with notes, a turn where RMO says nothing sets nothing, and "Armo, not you" undoes what the line RMO shouldn't have answered did: a timer it set is gone, and one it cancelled or changed is waiting again as it was.

Checked on 2026-12-06:

- **In text, against Claude**: 22 lines, run twice, with the same tags both times. 300 seconds for "five minutes", 5400 for "an hour and a half", 45 for "forty-five seconds", 1200 for "in twenty minutes". Asked on Sunday, December 6, at about six in the evening: `2026-12-07 07:00` for "at seven tomorrow morning", `2026-12-06 19:00` for "at seven", `2026-12-11 16:00` for "on Friday at four in the afternoon". "How long is left on the bread timer?", a few seconds after it was set for an hour and a half, got "about one hour and thirty minutes" (and "an hour and twenty-nine" before the time left was rounded instead of cut off at the minute). "Cancel the bread timer" removed only that one, "make the pasta timer fifteen minutes instead" cancelled it and set it again, and "cancel everything" emptied the list. RMO set nothing for "every weekday at eight" (it said it can't repeat yet and offered Monday at eight), for "two seconds" (it said the shortest is five), for "remind me about the dentist" (it asked when), or for "Set a timer for ten minutes, would you, Sam?" without its name (it stayed quiet). For "wake me up at six thirty" it asked whether tonight or tomorrow morning. After a timer line, "Thanks!" got "You are welcome! Enjoy your egg." Claude's first token came after 0.5 to 1.6 seconds, as before.
- **On the robot**, with a Mac voice. "Armo, set a timer for twenty seconds.": said 20.0 seconds after the line reached Claude, and again 30 seconds after that. A two-minute pasta timer: "how long is left?" got "about one minute and forty-five seconds" with 1:44 left, and "cancel the pasta timer" emptied the file. "Remind me in seventy seconds to check the oven", then the app restarted: it came back with one reminder waiting, said "Ding dong, Armo has a reminder: check the oven!" within 0.05 seconds of its time, and "Thanks, Armo, I will check it." got "You are welcome!" and no second saying. Time to first word was 3.2 to 4.3 seconds on these turns (5.0 once, with a first sentence remade by the pitch guard).
- **During a nap, on the robot.** At first a timer line could be talked over like any reply, and both sayings were cut off after about a second. That is why the line can no longer be stopped. After the change it played to its end, lying down, while the mic heard speech-like sound for 2.5 of its 3 seconds. People were talking in the room the whole time, so this doesn't say whether that sound was theirs or RMO's own voice, which the mic chip may cancel less well with the head down. RMO stayed asleep. "Thanks, Armo." from the Mac voice was lost in the other talk, so the second saying came too.
- **How late.** With the room quiet, within 0.05 seconds. Three were late: 5 seconds (RMO was answering someone at the time, so the line couldn't be made early, and the pitch guard then remade it twice), and 1.3 and 8 seconds (waiting for people to stop talking).
- `tests/test_timers.py` needs no robot and no Claude, and uses a made-up clock: the tags are found and never spoken however the reply streams in; seconds count from when the person asked and a date is the Mac's local time; the limits and the cap; cancelling by label; the file, read back by a fresh start, and a broken file; each said when due and once more, unless answered. It also runs the app's own loop with stand-ins for the robot, the voice, the ears and Claude: a timer said 20 seconds after it was asked for and again 30 seconds later, "Thanks!" settling it and table talk not, a timer waiting for a person to finish and for RMO's own reply to finish, one said during a nap without getting up, a name during a nap settling it, and reminders that came due while RMO was off. Fourteen ways of breaking the code on purpose (no waiting for a person, moving during a nap, repeating forever, and so on) each made a test fail.
- **Read by two other models.** GPT and Gemini each read the code once for mistakes. Fixed from that: "Armo, remind me at ten to go to sleep" put RMO to sleep instead of reaching Claude (a reminder or timer about bedtime is no longer a nap order); a timer said once just before RMO was stopped was said "one more time" whenever RMO next started, even days later; a timer that went stale at the wrong instant could crash the app; and two races between the listener and the app could lose a line (the mic now refuses to stop a held line itself, and a line the voice gave up on is made again). Not changed: the items under Limits about replies that are cut off and changes that are refused.

Limits:

- **RMO has to be running, and the Mac awake**, when the time comes. Otherwise the line comes late, or not at all after 12 hours.
- **It waits for a gap.** Where people talk without a pause, or a TV does, the line is late by as long as that lasts.
- **The line can't be stopped or answered while it plays.** "Armo, wake up" or "Thanks, Armo" said entirely over those three seconds is lost. Say it after.
- **Talking over RMO's first word can lose the timer.** A reply nobody heard a word of sets nothing, as for notes (see "When a reply counts"). Seen on the robot: a reply cut off at its first word set nothing, and on the next line RMO noticed from its list and set the timer then. Cut off later, once RMO has begun to answer, the timer is set.
- **RMO can say "set" when nothing was.** A tag with a time the code can't read, one that is too soon, or one too many is refused, and only the log says so (`timer not set (too soon)`). Claude knows the limits and kept to them in every line checked. When it changes a timer, the old one is cancelled first: if the new one were refused, there would be none.
- **The label is Claude's pick from what speech-to-text wrote.** "A tea timer" was heard as "a T-timer" and "a team timer", and became the "forty-five second" timer, the "team" timer, and once the "dinner" timer, from what someone in the room said at the same moment. The time was right each time.
- **"At seven" is Claude's reading.** It took the next seven on the clock, and asked when it wasn't sure. Nothing proves the next one will be right; "how long is left?" tells you.
- **Anyone can set or cancel one**, a guest or a child included, by saying RMO's name.
- **The labels go to Claude and into the log**, like everything said to RMO by name.
- **The "Ding ding ding" line runs high.** The pitch guard remade it twice for one of the first six timers. It still played on time unless RMO was busy just before.
- **Nobody has listened yet** to how the lines sound, or watched the move: the checks above read the log.
- **Family voices are untested**, as for the name gate. People were talking near the robot during these checks, and their words ran into the Mac voice's lines more than once.

### Messages to pass on

Someone in the family can leave a message for RMO to give to someone else, without saying it to the robot. Added on 2026-12-15, after a message for Orin went in as a note: RMO said it, Orin doubted it, and RMO answered that it "did not hear Mom say that" and told him to ignore it. A note has no sender and is gone once it has been said, so RMO had nothing to stand on.

- **Leaving one** is typed on the Mac, from `personalities/rmo`. `--from` is Kim unless given, and `--to` is the name RMO knows the person under:

  ```sh
  .venv/bin/python -m rmo_chat.messages leave --to Orin "Dinner is at six. Please feed the dogs first."
  .venv/bin/python -m rmo_chat.messages list
  .venv/bin/python -m rmo_chat.messages drop 3
  ```

- **No restart is needed.** `memory/messages.json` is read again for every message RMO gets, like the notes.
- **RMO passes it on** the next time the person it is for talks to it, going by the voice and the camera as for anything else. It answers them first, then says who put the message in its memory and the message in its own words: "Orin, Mom programmed a message into Armo's memory for you, so that Armo would say it: ..." The reply ends with `[passed on: 3]`, never spoken, which marks it as said.
- **RMO stands by it.** A message said stays listed for a week with its sender, so when someone asks "did Mom really say that?" RMO says yes: she didn't say it out loud, she programmed it into Armo's memory so that Armo would say it.
- **A reply nobody heard** marks nothing, as for a note: the message is still waiting and RMO says it again.
- **"Mom" comes from the notes.** RMO calls the sender what the listener calls them, which it can only do if a note says who is whose parent ("Kim is Orin's mom").
- **At most ten wait at once**, each of at most 400 characters. The text goes to Claude and, once said, into the log, like everything RMO says.
- **Tried on 2026-12-15 against Claude only**, on a copy of the memory folder with no robot: both messages were said to the right person with the sender named, and doubted three ways ("did my mom really say that?", "are you sure you're not making that up?", "did Kim call you?") RMO stood by them each time. A long message that repeated RMO's own lead-in lost its first sentence, so write a message as what RMO should say after "... so that Armo would say it:". Nobody has heard one on the robot yet.

### Riddles and brain teasers

"Armo, tell me a riddle." "Armo, give me a brain teaser." "Armo, a hard one." RMO tells one from its own bank, waits for guesses, gives a hint when asked, and tells the answer when someone gives up.

- **Why a bank.** Asked for a riddle with nothing to go on, Claude told the same few every time: on 2026-12-08, in eight fresh conversations, "what has hands but cannot clap?" came up in seven, and the "hard one" was the same two puzzles in seven of eight. RMO also remembers no conversation after a restart, so the same riddle would come back the next day. Asked to make one up, it gave an easy one with the hint attached.
- **The bank** is `riddles.json`: 87 entries, each with the riddle as RMO says it, its answer, other answers that also count, a hint, and for some the reason the answer fits. 37 are riddles ("what am I?"), 29 are brain teasers, and 21 are hard ones of either kind. They are written to be understood on one hearing: plain words, numbers as words, few names. Reading the file spoils them. To add one, add an entry with a number nobody has used; an entry that can't be read is left out and the log says which.
- **No repeats.** `memory/riddles.json` (gitignored) keeps the numbers of the riddles RMO has told, oldest first. One comes back only when every other one of its kind has been told, and then the one told longest ago comes first. The order is mixed again at each start.
- **One at a time.** Asked for another while one is open, RMO says the open one's answer first.
- **Guessing takes no name, for two minutes.** A riddle needs thinking time, and the usual 10 seconds for a follow-up is too short for it. While a riddle is open, a line without RMO's name reaches Claude if it starts within 2 minutes after RMO last spoke (`GUESS_S` in `rmo_chat/gate.py`). Every reply of RMO's starts the 2 minutes again; saying just "Armo?" doesn't.
- **RMO says that it is waiting.** RMO answers as fast as ever; the wait is for the people. So that a quiet robot isn't taken for a broken one, it says after each riddle that it is listening ("Take your time, Armo is listening for your guess"), and when the 2 minutes run out with no guess it says so by itself, once: "Okay, Armo stops listening for answers now. Say Armo first when you have one!" The riddle stays open after that, and a guess with RMO's name still counts. That line is put together on the Mac with no call to Claude, and like a timer it waits for a moment when nobody is speaking.
- **What it costs.** For those 2 minutes, table talk that has nothing to do with the riddle is sent to Claude as well, which then stays quiet for it, and its words are in the log like any line that was sent. "Armo, not you", "never mind" and "Armo, go to sleep" end the listening at once, without a word from RMO.

How it works: like the timers. With each message Claude gets the next riddle of each kind with its answer (about 250 tokens, beside the time, so the cached system prompt never changes). It tells one by ending its reply with `[riddle: 12]`, which `brain.py` takes out before anything is spoken; that marks the riddle as told and open. The open riddle goes with each message too, with its answer, so a guess is judged against what is written down and not against what Claude recalls. `[riddle: done]` ends it. The app asks the brain after each reply whether RMO is listening for guesses and tells the gate; the wait for someone to speak also ends when the 2 minutes are over (`next_turn` in `listen.py`, as for a timer). As with notes, a turn where RMO says nothing tells nothing, and "Armo, not you" takes back a riddle RMO shouldn't have told.

Checked on 2026-12-08:

- **In text, against Claude**, with copies of the memory files. Six fresh conversations asked for a riddle, "another one" and a hard brain teaser: 18 riddles told, each with its tag and in the bank's own words, 16 of them different, and each followed by a sentence that RMO is listening. Time to the first sentence was 0.9 to 2.1 seconds, as before the change. In one full game RMO turned down a wrong guess without giving anything away, stayed quiet for two lines of table talk ("Sam, did you take the dogs out yet?"), gave the hint as written, said the riddle again in the same words, took "is it maybe a secret?" as right, told the answer on "I give up", and stopped without the answer when asked to. Hard ones: a second, different way of measuring four gallons was accepted; "ten days" and "ten cents" were turned down and "eight days" and "a nickel" accepted. Four starts in a row with the same told list told four different riddles.
- `tests/test_riddles.py` needs no robot and no Claude: every entry of the bank is read, no hint contains its answer, and no riddle has a square bracket in it (that would be taken for a tag and not spoken); none comes back until the others of its kind were told; the tag is never spoken and is taken back with a reply nobody heard; the open riddle and its answer go with each message. It also runs the app's own loop with stand-ins and a made-up clock: a guess 60 seconds after the riddle needs no name, the same line without a riddle isn't sent, table talk doesn't end the guessing, a wrong guess starts the 2 minutes again, RMO says once that it stopped listening and a guess after that needs the name, and a nap or "not you" ends the listening without a word. Eighteen ways of breaking the code on purpose each made a test fail.
- **The bank was read once by a second model**, which solved each riddle before looking at its answer. No answer was wrong. Changed from that: six hints that gave the answer away, more answers that count for three riddles, "queue" and "ton" also taken as speech-to-text may spell them, and "cannot hold me for five minutes" (a trained diver can) became "for very long".

Limits:

- **Not heard on the robot yet.** Everything above was checked in text. How the riddles sound in RMO's voice, and whether single letters ("starts with T") come out right, nobody has listened to.
- **Whether a guess is right is Claude's call**, against the written answer. It took "a bus" for "what can you catch but never throw", because the bank lists it as also right. A right answer the bank doesn't list may be turned down.
- **Talking over the riddle can lose it.** A riddle cut off before RMO finished saying it isn't marked as told or open, as for a timer, and RMO may tell it again.
- **The open riddle is forgotten at a restart.** What was told is kept; which one was open is not.
- **RMO may tell you it is still listening** after answering something else while a riddle is open. That is on purpose.
- **The lines about listening are much alike.** "Take your time, Armo is listening for your guess" came after 15 of 24 riddles in the last check.
- **After 87 riddles they come round again**, oldest first.

### Trivia

"Armo, give us trivia about the Aliens movies, hard ones." "Armo, trivia about Breath of the Wild." The family mostly plays pop culture trivia: a film series, a TV show or a video game, named on the spot. Any other topic works too ("Armo, insect trivia"). RMO asks one question at a time, never the same one twice, and the questions are written and checked by a stronger model than the one RMO talks with.

- **What went wrong before.** On 2026-12-08 the family played for 40 minutes (the log of 20:43 to 21:25) with RMO making the questions up as it went. The ship's cat came up twice in ten minutes ("you already asked this question"); "harder" had to be said six times; questions came in two parts, or with the three choices read out; a hint came unasked; and some facts were wrong (a designation RMO corrected itself a minute later, a moon "later called" by the name it always had). The model RMO talks with is picked for speed and thinks little, and it keeps no list of what it asked.
- **Written ahead, by a stronger model.** When someone names a topic, one request goes to `claude-opus-5-5` at high effort with web search (`write` in `rmo_chat/trivia.py`), on a thread of its own. For a film, a show or a game it writes for fans of it. For anything else it asks about the thing itself, not about films or games it appears in, and unless the players asked for harder or easier, at a level a family with a child can answer from what they have seen and heard. It checks each answer with a search, and gives each its answer, other forms of the answer that count, a hint and a sentence to add afterwards. RMO goes on talking with its fast model meanwhile, at its usual speed.
- **RMO says that it is thinking.** A first set of 4 questions takes about half a minute. RMO says so at once ("Armo is thinking up good questions now. This takes about half a minute, so hang on!"), says once more after 45 seconds if it isn't done ("Armo is still thinking up questions. Almost there, hang on!"), and asks the first question by itself when the set is there ("Okay, Armo has the questions now! Here is your question. ..."). If the writer fails it says that too. While the game goes on, the next 8 are written before the ready ones run out, so there is no second wait unless the players go through four questions in a minute.
- **Never twice.** `memory/trivia.json` (gitignored) keeps, per topic, what the players asked for, the questions that are ready, and every question asked. The writer is shown all of them, and code drops a new question that has the words or the answer of an old one, so the cat's name can't come back as a different question. This holds across restarts. A topic keeps its name: "the Aliens films" tomorrow carries on where tonight stopped.
- **"Harder" sticks.** What the players ask for ("hard and obscure, not just names", "about how the films were made") is kept with the topic and goes to the writer with every set. When they change it, the questions written for the old wishes are dropped and a new set is written, which is another half minute, and RMO says so.
- **One question, said by the voice.** When players accept another question, Claude sends just `[trivia: next]` and RMO asks the prepared question immediately. If they skip an open question, RMO gives its answer first. Claude judges answers against the written answer, gives the written hint when asked, and tells the answer and the extra sentence when the players give up.
- **Who answered.** While a question is open, RMO tells a voice apart among the players only, which takes less speech and a lower score than knowing a voice out of nowhere (`AMONG_MATCH` in `rmo_chat/voices.py`; see "Voices"). The players are everyone whose voice RMO knows, unless someone says who is playing ("Armo, only Sam and I are playing"). When an answer comes in a voice RMO can't put a name to, it asks who said it before it says whether the answer is right, and judges once it has a name. A hint, "we give up" and "next one" need no name.
- **A question is asked only once it has been heard.** If someone talks over a question before its end, it isn't counted as asked: it is first in line again, and RMO asks it whole the next time. A question its voice asked by itself is asked again in the next quiet moment, with "Once more." in place of the announcement. A line without RMO's name that was over before RMO had finished asking (a late "yes, next one" to its offer, not loud enough to stop it) isn't sent to Claude: it can't be about a question nobody had heard. And a reply that asks "want the next one?" waits for the answer; the voice doesn't start the next question on top of it.
- **Answering takes no name, for two minutes**, as for a riddle, with the same cost: table talk in that time is sent to Claude, which stays quiet for it. RMO says when it stops listening.

How it works: Claude moves the game with tags that `brain.py` takes out before anything is spoken. `[trivia: the Aliens films | hard and obscure]` starts a game or changes what the players want, `[trivia: next]` asks the next question, `[trivia: answered]` closes the open one, and `[trivia: stop]` ends the game. After such a reply the brain adds the question, or the line that RMO is thinking, to what is spoken; in the history it is marked as said by the voice, so that Claude doesn't take it for its own and write the next question itself. The open question goes with each message with its answer. The app's wait for someone to speak also ends when a set has been written (`next_turn` in `listen.py`, as for a timer), and RMO then asks by itself. "Armo, go to sleep" ends the wait: RMO asks nothing on waking up, and the questions written meanwhile are kept for the next game. Telling a riddle ends the trivia game, and starting trivia closes an open riddle: one game at a time.

Checked on 2026-12-08:

- **The writer, against the real model.** A first set of 4 took 26 to 38 seconds in seven requests, a set of 8 took 61 to 64 seconds in three, each with 7 to 16 searches, on a film series, a 2010 video game, a newer game and a TV show. Every question came back with a hint, and none was dropped by the checks in code. `claude-fable-5-2` wrote questions of the same kind and took 1.7 times as long (56 and 100 seconds), so it isn't used. Before every answer had to be checked, one set of 8 on a well-known film series was written from memory with no search at all.
- **A whole game in text, against Claude**, with the real writer and copies of the memory files: RMO said it was thinking and asked the first question by itself 38 seconds later; turned down a wrong answer without giving anything away; stayed quiet for "I don't know, Sam, what do you think?"; gave the answer and the extra sentence on "we give up"; asked the next one on "yeah, another one"; took the answer by surname alone; went on by itself after "keep them coming"; skipped a question on "you already asked that one"; answered "what is the name of the ship?" itself without touching the game; had new questions written for "much more obscure ones, about how the movies were made"; started a second topic; and stopped when told to. Its own replies took 1.0 to 2.0 seconds, as before.
- `tests/test_trivia.py` needs no robot, no Claude and no writer: the writer's reply is read whatever comes around its JSON; a question with the words or the answer of an old one is dropped; a question asked stays asked across a restart; new wishes drop the old questions and are written at once; the tag is never spoken and the question is said by the voice and marked so; a reply nobody heard, or one that wasn't for RMO, uses up no question. It also runs the app's own loop with stand-ins and a made-up clock: RMO says it is thinking, asks by itself when the set is written, an answer a minute later needs no name, it says once that it is still thinking when the writer is slow, says when no questions could be written, and asks nothing during or after a nap. Twenty-three ways of breaking the code on purpose each made a test fail.
- **On the robot, the first evening.** The family played about 25 questions on space. Two mistakes showed in the log and are fixed. Twice (22:12, 22:19) RMO said "Want the next one?" and the next question in one breath, because Claude had written the offer and `[trivia: next]` in one reply; code now turns that tag into `[trivia: answered]` when the reply ends with a question. And a question that was talked over was still open and counted as asked: at 22:20 RMO told the answer to a question nobody had heard. This is the case the two other models had pointed at (below) and that was left alone after three tries in text went well; it was wrong to leave it. Nearly every answer was under a second of speech and went without a name, and RMO put the wrong name on answers three times; hence "Who answered" above.
- **Who answered, in text against Claude**, with made-up voice results, two games: for "Mars." in a voice with no name RMO asked "Ooh, who said that one?" and said nothing about the answer; told a name, it said the answer was right, by name, with the family's own words for him; an answer in a named voice was judged at once, by name; a wrong answer got the same question first and "Thanks Kim. Mercury is not right" after; "can we get a hint?" and "we give up" got no question about who. Told only "Me!" in a voice with no name, it asked for the name.
- **Read by two other models.** GPT and Gemini each read the riddle and trivia code once for mistakes (their copy had no riddle bank in it). Fixed from that: saying just "Armo?" started the 2 minutes for guessing again though RMO had said nothing; a set that failed for a topic no longer being played could make RMO say that it had no questions for the one that was; "Armo, not you" after a mistaken "harder" brought back the old wishes but not the questions written for them; a riddle told while trivia questions were being written left the trivia game on, and its question would have come in the middle of the riddle; a tag with no topic started a game about nothing; a new question could have a nickname of an old answer as its answer; after a nap RMO asked the question it had been thinking up an hour before; a bank entry with a mistyped list stopped RMO from starting; and a full disk could stop the app. Each has a test that fails without the fix. Not changed then, and changed since (see above): a question whose lead-in was talked over stayed open and unheard. Not changed, with the reason: a guess in the 10 seconds after "Armo stops listening" still needs no name (it is an ordinary follow-up); Claude could tag a riddle that wasn't offered (it never did in 30 tellings); two names for one subject keep two lists of asked questions (Claude is given the names to reuse).

Limits:

- **Not heard on the robot yet**, like the riddles.
- **A real game on insects, 2026-12-10 (21:37 to 21:54), went wrong in five ways**, by the log, and each has its change.
  1. *The wrong kind of question.* The writer was told only about pop culture "for fans", so insects became a film and a game with insects in them, and then wing hooks and an enzyme. It took three sets and six minutes to reach a question anyone could answer. Now the writer is told what to do with a topic that isn't a film, show or game. Checked with one real set each: "birds" (the largest bird, the one that flies backwards, New Zealand's bird, a baby swan) and "space" (the Red Planet, the first person on the Moon, the biggest planet, our galaxy) were about the real thing and answerable; a film's set was still fan-level.
  2. *A question started over from "Ding, Armo is ready!"* five times, one question four times in half a minute, each time talked over. Now the second try says only "Once more." and the question.
  3. *"Ooh, who said that one?"* seven times in ten minutes; one right answer took 27 seconds to settle. Not changed: the asking was taken out and put back the same evening, at the owner's word ("leave the names and still have RMO ask the names if it doesn't know"). What would make it rarer is RMO telling the players' voices apart better.
  4. *The answer given away*: RMO called the open question by its answer. It is now told never to, and to say "the question" or repeat it word for word. On the bench, the evening's own path (an answer to the question before in a voice with no name, RMO asks who, "Nobody said anything.") gave the answer away once in 5 with the old instructions and never in 5 with the new line.
  5. *Talk taken as an instruction*, twice. "Yes, next one", said while RMO was already asking the next question, skipped that question: such a line is now dropped by code. And a remark between two players was taken as a wish for other questions, which threw away 10 ready ones: RMO is now told that a change needs its name, or has to follow what it just said about the questions.
- **The instruction changes were tried against Claude first**, with the pass marks written before the run: RMO's real Brain over short trivia scenes (`trivia_check.py`), 5 times each, with made-up voice results and a stand-in writer. All passed (16 scenes, 80 runs, over two runs of the bench): for an answer in a voice with no name RMO asked who, said nothing of right or wrong, and judged it rightly once told a name (10 of 10); a named voice named (5 of 5); the open answer never said (20 of 20); three stray remarks left the questions alone (15 of 15); a change by name, and one without the name that put right what RMO had just said, ordered new questions (10 of 10); a hint, giving up, talk about something else and "yes please" as before (20 of 20). On the instructions as they were, the stray remark "We need one from the ground" ordered new questions 4 times in 5.
- **Read by two other models first**, the plan only, with the family's words taken out. Taken from that: "easy" is about what is asked, not about how common the answer's word is, and the child is named to the writer; "word for word" in place of "in its own words" for repeating a question; the late-line rule only while a question is open. Not taken: asking "switch to easy ones?" before every change (one more exchange each time), no names at all in the praise and no asking for them (the owner wants both kept), and giving up on a question after one retry (a silent robot reads as a broken one here).
- **The facts are the writer's.** It checks each answer with a search, and nobody checked the checker: a wrong answer in a set would be told as right. Three sets were read by hand and nothing wrong was seen.
- **Whether an answer is right is Claude's call**, against the written answer and the forms listed with it.
- **A one-word answer often has no name**, and RMO then asks who said it, every time. On 2026-12-10 one player's answers were named 7 times in 8 and the other two players' never (0 of 6), so RMO asked seven times in ten minutes. Learning each player's voice three or four times, from where they sit, is what helps most.
- **Talk over a question still stops it.** RMO asks again when it is quiet, and people who keep talking hear it start again each time.
- **A change of questions without RMO's name is ignored** while a game is on, unless it follows straight on what RMO said about the questions. Say "Armo, easier ones".
- **A guest's answer can get a player's name**: about one time in twenty with the Mac's voices. Among the players RMO no longer asks "is this a stranger?".
- **Half a minute before the first question of a topic**, and again after "harder". Going through four questions in under a minute also ends in a wait.
- **A set is written with the wishes it started with.** A set already ready when the players ask for something else is thrown away, questions and all.
- **RMO has to be online** to write a set. Questions already written are asked without the writer.
- **The game is forgotten at a restart**: which topic was on and which question was open. What was asked, and the questions that were ready, are kept.
- **Quizzing RMO is not part of this.** "Armo, I have a question for you" is answered by the fast model as before, and it can be wrong about small details.
- **The topics and the questions go to Claude and into the log**, like everything said to RMO by name.

### Seeing

"Armo, what am I holding?" "Armo, what color is this?" "Armo, can you see me?" RMO takes one picture with the camera in its head, sends it to Claude with the question, and answers in its own voice. Until 2026-12-06 it was told it couldn't use the camera.

- **Only when asked.** A picture is taken for a line that reached Claude and asks RMO to look, and for nothing else: not for a line the gate dropped, not during a nap, not when a timer comes due, never by itself. (While awake RMO's camera is also watched on this Mac for faces, see "Faces"; that sends nothing anywhere.)
- **Said to RMO by name, in one go.** A line that starts or ends with RMO's name and plainly asks ("what am I holding", "look at this", "what do you see", "how do I look": `asks_to_look` in `gate.py`) gets the picture sent with it, so the answer takes one request. Not "Armo, don't use your camera", and not "Dad, don't ask Armo to take a picture".
- **Any other way of asking, Claude asks first.** "Armo, which one is bigger?" matches no phrase. Claude gets the words, answers only `[look]`, the picture is taken, and Claude is asked again with it. That costs about a second more. The same goes for a line without the name, such as "And this one?" or "Look again." right after RMO spoke: no picture goes with it until Claude has judged that it is for RMO and needs its eyes.
- **Holding still.** Before the picture RMO stops any move, levels its head and nods 8 degrees down, toward hands and the table, for a third of a second (`hold_to_look` in `motion.py`, the same loop as every other move). It keeps facing whoever it turned toward, so the picture is usually of the person who spoke.
- **The picture.** 960 by 540 pixels, a JPEG of about 90 to 120 kB in a dim room. A dark frame is brightened first: in the evening light of the first tests the camera's own picture was almost black.
- **A dim house.** As it ships, the camera must keep 60 frames a second, so no frame gets more than a sixtieth of a second of light, and in this house that comes out almost black. Since 2026-12-10 RMO tells the camera at every start that it may slow down in dim light and take longer over each frame (`slow_in_dim_light` in `camera.py`). That runs `camera_dim`, a small program built once from `camera_dim.c` with the command at the top of that file; it talks to the camera's control interface, which needs no admin rights and doesn't touch the daemon's pictures. The camera forgets the setting when it loses power. If the program was never built or the camera refuses, the log says `couldn't let the camera slow down in dim light` and RMO sees as it did before. The brightening stays, for whatever is still dark.
- **Not who, only what.** Claude is told it can't tell who anyone is from a picture: it never says who someone is from how they look, and never guesses a name from its notes. It says what anyone could see ("a person in a dark top"). Who is there comes only from the faces RMO was asked to learn, worked out on this Mac (see "Faces"). It is also told to say so plainly when the thing isn't in view or the picture is too dark, and not to guess.

Privacy, and where each rule lives:

- **Pictures are held in memory only.** `camera.py` makes the JPEG in memory, `brain.py` puts it in the one request, and that is the last of it. Nothing writes it to disk. The log has one line per picture, `took a picture: 960x540 JPEG, 113562 bytes, dark so brightened 4.8x, in 0.19s`, and nothing of the picture.
- **Not in the conversation history.** Later requests carry the person's words, a mark that RMO looked, and what RMO said: never the picture. So "what did you say it was?" works, and "is it still there?" needs a new look.
- **What RMO saw never becomes a note.** A reply to a picture can't save to `memory/notes.md`: `brain.py` drops any `[remember: ...]` from it. To have RMO remember something it saw, tell it in words.
- **The camera is read only while RMO is awake.** The daemon runs the camera the whole time, for every app. RMO's own reader is open while it is awake and closed during a nap. (Until face following was added it was closed except for the moment of a picture.)
- **The picture goes to Claude**, like the words of every line that passes the gate. Whoever is in front of RMO is in it, including people who didn't ask.

How it was decided, with what was measured on 2026-12-06:

- **Phrases, or Claude asking?** Both. Of 40 different ways to ask RMO to look, the phrases caught 22, and Claude asked to look for the other 18, so all 40 got a picture. (The phrases were narrowed after a review, see below, and now catch 21 of the 40; the rest still go by Claude asking.) Of 45 lines that only sound like it ("look left", "look up the weather", "do you see what I mean?", "what color is the sky?", "did you see that game last night?"), the phrases matched none and Claude asked to look for none. (With the first wording of the prompt Claude looked for 4 of the 45: "do you see what I mean?", "what is that supposed to mean?", "do you see why I was worried?" and "who's there?")
- **Lines without the name.** In text, right after RMO answered: "Look again.", "What is this?", "Can you see this?", "And this one?" and the like got a picture 26 times out of 26. Thirteen lines that should get none, most of them table talk that sounds like asking ("Can you see the screen from over there, Dad?", "Look at this mess, who left the milk out?", "Hey, look at that, it's snowing outside!"), got none in 52 tries: Claude stayed quiet, or answered "Thanks!" without looking.
- **An ordinary line is no slower.** Twelve ordinary questions asked twice each of the old code and the new, in turn: Claude's first sentence came at a median of 1.26 seconds before and 1.15 after.
- **The size of the picture hardly matters.** Claude's first sentence, median of six: 1.39 seconds with no picture, 1.36 with one 640 pixels wide, 1.31 at 960, 1.49 at 1280, 1.58 at 1920. When Claude had to ask first, 2.32.
- **Taking the picture** takes about half a second: 0.35 to settle the head and 0.13 to 0.19 to open the reader, take a frame, close it and pack the JPEG.

On the robot, with a Mac voice, in a room lit only by the kitchen lights behind it:

| Line | Time to first word |
| --- | --- |
| Ordinary ("what time is it?", "seven times eight") | 3.4 and 3.1 seconds |
| Asks to look, by a phrase | 3.2 to 4.0 seconds (4.3 once, with the first sentence remade by the pitch guard) |
| Claude asks to look first | 5.9 seconds (6.8 once, with three remakes) |

- **Right:** "what do you see?" named the kitchen at the back, the glass jar, the wire basket with napkins, the white tumbler with a handle and the laptop with a sticker, all of them there. "What is on the table?" the same things. "What color is the big cup?": cream white. "And what color is the jar?" (no name, right after): clear glass, with water in it. "What am I holding?" with someone sitting there empty-handed: "Someone is sitting with their hands folded close together, and I can't see anything in them. Can you hold it up in front of my face, with a little more light?" "Who is in front of you?": "Armo cannot say who someone is from how they look", then a person in a dark top, holding something dark and narrow, which matched.
- **Wrong, or can't tell:** one "what do you see?" got "a big black dog sitting up on a man's lap". Twenty seconds later "Look again." got "Sorry, sorry! Armo looked again and there is no dog." No frame was kept from either, so nobody knows which was right; in that light it may well have been a dark jacket.
- **Long answers.** Asked what it sees, RMO lists five or six things over three sentences, more than it was asked to.
- **Nap and gate:** told to sleep, then "Armo, what do you see?" and "Armo, look at this!": two `napping: heard ...` lines, no picture, no request. A question mixed up with the room's talk and heard without the name was dropped, with no picture.
- **The dark.** The frames were brightened four to five times. The same frames as the camera gave them are close to black.
- **Letting the camera slow down** (2026-12-10, about 09:45, morning light; numbers only, no frame kept). With the setting off, on and off again, 25 frames each time: the middle brightness of the camera's own frame was 36, 127 and 34 of 255; the brightening RMO would add was 1.4 times, none, and 1.5 times; the grain between one frame and the next was 3%, 1% and 3% of that brightness. With it on RMO still got 10 frames a second, the daemon saw a face in 6 of 6 checks, and the log had no warnings. The owner then asked RMO to look and found it much better. Before that, all 32 pictures in the logs had been dark enough to be brightened.
- **The camera's flicker setting was tried and left alone** (2026-12-10, about 10:15, same light, 40 frames each). It ships at 50 Hz and the house is on 60, so two outside models both said to change it. At 50, 60, 50 and 60 Hz: grain between frames 1.05, 2.10, 1.05 and 1.75 levels; bands across the frame 3.0%, 4.6%, 3.8% and 4.9% of the brightness; brightness swing between frames 1.3%, 1.5%, 1.3% and 1.5%. No better at 60, and a little worse, so it stays at 50. Not tried under the evening's lamps, where flicker would show if it shows anywhere.
- `tests/test_camera.py` needs no robot and no Claude: which lines ask and which only sound like it; the JPEG, its size, the brightening, and no frame read while the reader is closed; what the log says when the camera is told it may slow down, and when it can't be; one picture a line at most, with the line only when `asks_to_look` says so, and otherwise only after Claude asked; nothing of the picture in the history or in later requests; no note from a reply to a picture. It also runs the app's own loop with stand-ins: no picture for a dropped line, during a nap, for table talk after RMO spoke, or for a timer; the head held still first; no file opened for writing while RMO looks (every `open` in Python is watched; GStreamer's own code is not); and no piece of the picture in the log.
- **Read by two other models**, with the faces code (see "Faces").

Limits:

- **Everything on the robot was checked in one dim room, in one evening**, with a Mac voice and whatever was on the table. Not checked: a bright room, daylight, things held up by real hands, a child's drawing, anything to read, small things, colors under other light.
- **Family voices are untested**, as for the name gate. Two people at the table did talk to RMO during the checks. At that point a line without the name could look only right after another look, and their "I turned the light on. Look again." and "Oh, look and tell me what you see." both got "Say Armo, look". That rule was dropped the same evening because of it; since then only the Mac voice has tried "Look again." (it worked).
- **Claude decides for lines that don't ask RMO by name in so many words.** If it takes table talk in the ten seconds after RMO spoke for a request to look, a picture of the table goes to Claude. It didn't in 52 tries; nothing proves the next one. To make RMO look only for lines with its name, change `if lines.look and saw is None and eyes is not None` in `Brain.reply` to also require `named`.
- **What RMO says about a picture is kept like anything it says**: in the last 12 exchanges, and in `logs/rmo.log` until the log rotates. That can be a description of a person.
- **A note can still come from RMO's own words.** "Armo, remember that" on the next line would save from what RMO said it saw. Not tried.
- **Anyone can ask**, a guest or a child included, and whoever is in front of RMO is in the picture.
- **The daemon's camera is always on.** RMO napping doesn't turn it off; the Control app and other apps can still show it.
- **RMO sees what is in front of its face.** It doesn't search: a thing off to the side, or lying right at its base, isn't in the picture, and RMO says it can't find it. How far down the picture reaches wasn't measured.
- **One picture per line**, taken about half a second after the line ends. Someone still lifting the thing into view may be too late.
- **A moving head blurs.** RMO waits a third of a second, but if it is still turning toward the voice the picture is softer; two of the frames looked at were.
- **Slowing down was checked in morning light only.** In the evening the camera will take longer over each frame, up to a fifth of a second by its own description. RMO may then get fewer than 10 frames a second, and a hand that moves may blur. The camera doesn't report how long it is taking, so this can only be seen in what RMO says and in how well it follows a face.
- **Nobody has watched** how the looking pose looks.

Not built: keeping or showing pictures, zooming in on part of the picture, a second picture when the first is bad, turning the head to find something, setting the camera's exposure time by hand (RMO only lets the camera choose a longer one), and averaging several frames to smooth the grain.

### Hearing sounds

**Automatic, on this Mac.** From `rmo/`, build once with `mkdir -p .build && swiftc -O sound.swift -o .build/sound-shared` (macOS 12+ with Swift). RMO starts it automatically if present. Without it, conversation and explicit sound questions work as before. No key or model download is needed for passive listening.

While idle, RMO checks overlapping one-second windows with Apple's built-in SoundAnalysis. A confident knock, doorbell, ringing phone, animal call, thunder or clapping can briefly lift one antenna, at most once every 30 seconds. Speech, playback and its echo, naps, active listening, moves and dancing take priority. The same worker provides asynchronous [turn evidence](LOCAL_HEARING.md). Only idle requests can move an antenna. No audio or events are saved, logged or sent off the Mac. It cannot open the gate, speak or call Astra. A busy helper drops work. Sounds can be missed or mistaken, especially around voices.

**Explicit questions.**

"Armo, what was that sound?" RMO listens back over the last 12 seconds and says what it was: "That sounded like a dog barking!" Built on 2026-12-15 on the branch `astra-ear`, away from the robot. It has not run on the robot.

For an explicit sound question, OpenAI's GPT-6.3 Astra takes sound and answers in text. Astra says what it hears in one sentence, and Claude answers from that as RMO, in RMO's own voice. The code is `rmo_chat/ear.py`.

- **Asking.** A line with RMO's name that plainly asks about a sound: "what was that sound?", "what's that noise?", "what is making that noise?", "did you hear that?", "what do you hear?", "listen to this." The phrases are few and exact on purpose, like the ones for looking (`asks_to_listen` in `ear.py`). "Armo, what sound does a cow make?" and "Armo, did you hear that Sam won?" are ordinary lines. Without the name RMO doesn't listen back, even in the ten seconds after it spoke.
- **The last 12 seconds** of what the mic hears are kept in memory on this Mac (`WINDOW_S`), napping or awake, and nowhere else. Nothing is written to disk. What RMO's own voice and sounds put in the air is left out.
- **Talk stays home.** Before anything is sent, every stretch the voice detector takes for speech is cut out and left silent, with a tenth of a second on either side, the question itself included (`without_speech`). A line without RMO's name never leaves this Mac as words, and it doesn't leave it as sound here either. If talk is all there was, nothing is sent, and RMO says it heard nothing but people talking.
- **What leaves the Mac:** up to 12 seconds of room sound with the talk silenced, to OpenAI, once for each such question. This is the first thing of RMO's that sends sound from the room anywhere. It needs `OPENAI_API_KEY` in `personalities/.env`; without it RMO has no ear, and nothing changes.
- **What Claude gets** is a note beside the message: "You listened back: ... your microphone picked up this in the last 12 seconds", with Astra's sentence; or that there was nothing besides people talking; or that RMO tried and couldn't (no network, a slow answer: it gives up after 8 seconds). Claude is told to answer from the note alone and never make up a sound ("YOUR EARS" in `brain.py`).
- **Tried before it was built** (2026-12-15, the rule written down first: at least 12 of 16 named, at most 1 of 4 made up). 16 clips, each one of RMO's own sound clips 10 dB under a Mac voice asking what it was, over faint room noise, and 4 with the question and no sound. Astra named 14 of 16 and made up none; footsteps came back as knocking on a door and the clock as "a few short, raspy clicks".
- **The built ear, on fresh clips of the same kind** (same day): the real voice detector and the real request, a quarter of the clips with two sentences of table talk before the sound. 14 of 16 named, none made up, and of the talk's sound nothing was left in what was sent (0.0% of its energy, in all 20). A baby's laugh, a cat and a whistle got through the voice detector as sounds. Listening back took 2.6 seconds typically (1.9 to 6.1; the slowest was the first after starting).
- **Real animals** (same day, the rule written down first: at least 6 of 8 dogs, 6 of 8 cats and 2 of 3 howls named). Recordings of real animals from the public ESC-50 set and one wolf howl from Wikimedia Commons, through the built ear the same way: all 8 dogs (barks, growls, a whine), all 8 cats and all 3 howls were named, the howls as dogs howling, not wolves. Of four kinds of farm animal, two each, 6 of 8: one rooster came back as a creaky door and one cow as a dog growling. The voice detector took part of some barks for talk and cut it out (79% of one half-second bark, 43% of another clip, 0 to 13% of the rest; almost nothing of the cats and at most 19% of a howl), and what was left was still enough each time.
- **Checked** in `tests/test_ear.py`, with no robot, no Claude and no OpenAI: which lines ask and that they need the name, that only the last seconds are kept and RMO's voice is not among them, that talk is silenced with its edges and nothing is sent when talk is all there was, that a failed request is "couldn't" and not silence, that the note reaches Claude only for a line that asked, and that RMO doesn't listen back for a line someone has already spoken over (the same check that comes before a look). Ten ways of breaking it each made a test fail.

Limits:

- **Slower.** Such a turn waits for the listening first, so RMO's first word comes about two and a half seconds later than usual; the "hmm" for a slow answer covers it.
- **Ask right away.** A sound more than 12 seconds old is gone.
- **A sound under someone's talk is lost with it**, and so is anything the voice detector takes for speech: singing, a voice on the TV.
- **Only the exact phrases.** Asked another way, RMO gets no note and says it didn't hear. Claude can't ask to listen back by itself, as it can ask to look.
- **Made-up clips only.** RMO's sound clips are clean and the voices were Mac voices; nothing has come through the robot's mic, across a real room.
- **Not songs.** Asked to name 12 well-known songs from 12 seconds each, Astra named 7 and said it didn't know the rest. RMO isn't told which song is playing.

### Faces

RMO's head follows the nearest face while it is awake, and it knows the people who asked it to learn their face. Added on 2026-12-06, the same evening as "Seeing", at the owner's request; it changes two things that section first promised (the camera was read only for a picture, and RMO knew nobody by sight).

- **Following.** The robot's daemon has face tracking built in (a small detector, YuNet, already on this Mac). RMO switches it on while awake and gives it 60% of the head's aim, so RMO's own nods and tilts still show. It is off during a dance or any other recorded move, and during a nap, when the daemon's detector is stopped and nothing watches the camera.
- **Turning.** While RMO is ready (antennas up) and the daemon has a face, RMO turns its body the way its head went and stops turning toward voices. Idle, only its head follows the face. Three seconds after the face is gone it turns toward voices again.
- **Learning a face.** "Armo, this is Kim, remember my face." RMO says to look at it and hold still, waits until it has finished saying so, holds its own head still, takes six frames over a second, and says whether it worked. It needs one face, the same one, alone in at least three of the frames. Without a name it asks for one. It won't learn a face it already knows under another name.
- **Knowing who is there.** For every line that reaches Claude, one frame is checked on this Mac, and Claude is told in words: "You know these faces: Kim. Your camera sees Kim in front of you and someone you don't know on your left." With one known person in view RMO takes them to be the one talking, so "my favorite color is green" becomes a note about Kim; with several people, or nobody it knows, it asks who is talking. It never speaks first because it saw someone.
- **Forgetting.** "Armo, forget my face", "forget Kim's face", "forget everyone's faces". "Forget everything about Kim" clears Kim's notes, face and voice. Or delete the name from `memory/people.json`.
- **Anyone can do this** who says RMO's name, a child or a guest included, as with notes.

What is kept, and what isn't:

- **`memory/people.json`** (gitignored): one record per person, and in it up to 8 face signatures of 128 numbers. At most 12 people. No picture is kept. A signature is still a measurement of a face, so treat the file as private. The record is shared: `people.py` lets each kind of signature keep its own part of it, so that voices sit under the same name (see "Voices") (it was `faces.json`, moved over on 2026-12-06 with two people in it).
- **Only faces someone asked RMO to learn.** Anyone else is "someone you don't know": looked at for that one line and not stored.
- **Nothing leaves this Mac** for following or knowing faces. Claude gets names and "left, right, in front" as text. It gets a picture only when someone asks RMO to look, as before.
- **No frame is read to see who is there** while RMO knows nobody, for a line the gate dropped, or during a nap.
- **The models:** YuNet finds faces (it came with the robot's software). SFace, from OpenCV's model zoo (Apache 2.0, 37 MB, downloaded from Hugging Face on 2026-12-06, pinned to one revision), reads them.

Checked on 2026-12-06:

- **Following, on the robot**, in the same dim room: with a person sitting at the table the daemon found the face, and over 25 seconds it stayed within 7% of the middle of the picture, the head turned 22 degrees and the body 13. Nobody watched the robot; this is from the daemon's own numbers.
- **Why the body turns with the head.** Without that, a voice heard from elsewhere turned the body 40 degrees away, and the head stopped 23 degrees short of the face. A first, simpler version had exactly this.
- **Nap.** Told to sleep, the daemon's face readings stopped; after "Armo, wake up" they came back.
- **Reading a face, on the robot**, in memory only: one person sitting still scored 0.76 to 0.98 against themself over 46 frames (median 0.91; RMO asks for 0.42). While they were still coming into view it was much worse, down to nothing alike. Reading a frame takes about 10 thousandths of a second with one face in it.
- **In text, against Claude**, with made-up faces: 17 scenes. It learned a face when asked and not when only introduced ("this is my friend Ana" got an offer); asked for a name when none was given; said "You are Kim!" to "who am I?"; saved "Kim's favorite color is green" with Kim in view, and asked who was talking with two known people or a stranger in view; forgot one face, all faces, and everything about Kim (two notes and the face, leaving another person's note alone); stayed quiet for "Remember his face when he heard the news?" said without its name.
- `tests/test_faces.py` needs no robot, no Claude and no real face (a stand-in gives each made-up person the same signature every time, give or take): known only after learning, and only with a clear lead over the next person; two faces never get one name; a face nobody had RMO learn is never stored; learning needs one face, alone, the same in three frames, and two people taking turns are never stored under one name; a known face isn't learned under a second name; few people, few signatures; forgetting; "not you" puts a person back exactly as they were; the file, and a broken one; what Claude is told; one frame a message, none while RMO knows nobody, none for a dropped line, the camera closed for a nap; a face learned only after "hold still" has been said, with the head still. `tests/test_moves.py` covers when following is on and off, and the turning.
- **Breaking it on purpose.** 26 ways of breaking the rules of "Seeing" and "Faces" in the code (a picture during a nap, a frame read while RMO knows nobody, a stranger's face stored, two people under one name, the camera open during a nap, faces followed during a nap, and so on): 25 made a test fail. The 26th, looking for a line the gate dropped, can no longer happen: only a line with RMO's name asks to look.
- **Read by two other models.** GPT and Gemini each read all of this code once, from scratch, for mistakes and for anything overbuilt. Fixed from that: learning could store two people under one name (three frames of each passed); the frames were taken while RMO was still saying "hold still", with its head nodding; a look that couldn't be had was recorded as "that wasn't for RMO"; ordinary lines with the right words got a picture at once ("how many fingers does a sloth have?", "take a look at the weather", "do you see my point?", "Armo, don't use your camera"); a stuck camera made every line wait a second; "not you" could leave a person with fewer signatures than before; a failure to switch following off was never tried again. Removed as overbuilt: a thread that kept asking the daemon about faces (it is now one question four times a second inside the motion loop, only while listening), options on the JPEG maker nobody used, pass-through methods, a redundant check, and a test that needed the network. Both also said: delete the turning-with-the-head altogether. Tried, and put back smaller, because of what the robot did without it (above).
- **Changed afterwards, as both asked:** what a reply saves now depends on what was heard of it, and "not you" undoes everything the reply did (see "When a reply counts").

Limits:

- **One real face has been learned**, on the evening it was built: "Armo, this is Kim, remember my face" stored three signatures, and "Armo, who am I?" twenty seconds later got "You are Kim, of course!" with a score of 0.55 (RMO asks for 0.42), found in 0.02 seconds. That is closer to the line than the 0.76 to 0.98 of one sitting, and it was the same room, light and seat. Nobody else has been learned, and no stranger has been in view since.
- **Two different people were never compared.** The line between "the same person" and "someone else" (0.42, and a lead of 0.06 over the next person) is OpenCV's own 0.363 made stricter, not something measured here. Siblings, glasses on and off, another room's light, a face seen days later: all untested. If RMO calls someone by the wrong name, raise `MATCH` in `faces.py`; if it doesn't know people it should, learn their face again in that light.
- **RMO takes the one known face it sees to be the speaker**, unless the voice says who it is (see "Voices"). Someone else talking from off to the side, whose voice RMO can't place, gets their "my favorite..." filed under that person.
- **A photo of a face is a face** to RMO.
- **Learning adds to a name.** "Armo, this is Kim, learn my face" said by someone else, when RMO doesn't know either of them, teaches it that person as Kim.
- **A reply that is only a tag does nothing.** If Claude writes `[forget face: Kim]` with no words, nothing is forgotten and nothing is said. It wrote words every time.
- **Following takes 60% of the head**, so RMO's own nods and tilts are smaller than they were whenever it has seen a face.
- **The head and the lip.** The limit on nodding down (see "Moving") is applied before the daemon adds its share. The numbers say the two together stay inside it; nobody measured that on the robot.
- **It follows faces on a screen or in a picture**, and the nearest face, not the one talking.
- **The motion loop waits on the daemon** for up to a tenth of a second, four times a second while listening, to ask about faces. It answered in time in every check after the first, which timed out once.
- **Nobody has watched** the following, or listened to the face lines.
- **Family voices are untested**, as everywhere.

### Voices

RMO knows who is speaking, for the people who asked it to learn their voice. Added on 2026-12-06, the same evening as "Faces", at the owner's request. It has not run on the robot yet, and no real voice has been learned: see the limits.

- **Learning a voice.** "Armo, learn my voice." Without a name RMO asks for one. Then it asks the person to talk for about ten seconds, and listens to what is said next: it needs 8 seconds of speech, all in one voice. "Armo needs to hear a little more. Keep talking!" means go on; "Okay, Armo knows Kim's voice now!" means it worked.
- **Which lines it learns from.** The next lines that pass the gate, as for any line: start within ten seconds of RMO asking, or say its name. They are heard for the sound of the voice only. Their words aren't sent to Claude, kept in the conversation or written to the log.
- **What ends it early.** Four lines without enough speech; nobody beginning to talk to RMO within 45 seconds of its last words; "Armo, not you" or "Armo, never mind"; someone talking over RMO while it was still asking; a timer coming due; a nap. After any of these the next line is an ordinary one again.
- **What it won't learn.** More than one voice in what it heard; a voice it already has under another name; another voice under a name it already has (ask it to forget that one first); anything that isn't a name.
- **Knowing who is speaking.** For every line that reaches Claude, the line's sound is checked on this Mac, and Claude is told in words: "You know these voices: Kim. This message is in Kim's voice", or that its voice "matches nobody you know", or that it was "too short to tell" (under a second of speech). A line too short to tell keeps the name of the line before it when it came from the same direction a moment later and sounds most like that person (see "How it decides"; switched off for now), and Claude is told that too: "too short to tell by its voice alone, but it sounds most like Kim and came from where Kim was speaking a moment before: take it as Kim's voice". No match doesn't mean a stranger: someone RMO knows goes unmatched when they are hard to hear, and Claude is told to treat it as not knowing. Each message keeps that mark in the conversation, so one person's "my birthday" isn't filed under the next person who speaks. The voice goes before the camera: a known voice is the speaker whoever is in view, and when the voice can't say, RMO goes by the one known face it sees, as before. It never speaks first because it recognised someone.
- **Forgetting.** "Armo, forget my voice", "forget Kim's voice", "forget everyone's voices". "Forget everything about Kim" clears Kim's notes, face and voice. Or delete the "voices" part of the name in `memory/people.json`.
- **Taking it back.** "Armo, not you" or "never mind" right after: a voice just learned is gone, a voice just forgotten is back (see "When a reply counts").
- **Anyone can do this** who says RMO's name, a child or a guest included, as with faces.

What is kept, and what isn't:

- **`memory/people.json`** (gitignored): in the person's record, beside their face if RMO knows it, up to 4 voice signatures of 256 numbers. At most 12 people. No sound is kept. A signature is still a measurement of a voice, so treat the file as private.
- **Only voices someone asked RMO to learn.** Anyone else is "a voice you don't know": checked for that one line and not stored.
- **Nothing leaves this Mac** for knowing voices. Claude gets names as text.
- **No sound is checked for who is speaking** while RMO knows nobody's voice, for a line the gate dropped, or during a nap.
- **The models:** Silero, which the listener already uses, finds the speech in a line. WeSpeaker's ResNet34 (trained on VoxCeleb, CC BY 4.0, 27 MB, downloaded from Hugging Face on 2026-12-06, pinned to one revision) reads it. What that model is fed (Kaldi's "fbank") is made in `voices.py`.

How it decides (`voices.py`):

- **A name needs a close match and a clear lead:** a score of 0.55 against one person's signatures, and 0.08 more than against anyone else's. Two people it can't tell apart both go unnamed.
- **Among the players of a trivia game** the bar is lower: a score of 0.35 against one player, 0.15 ahead of the next, from 0.4 seconds of speech (`AMONG_MATCH`, `AMONG_LEAD`, `AMONG_TELL_S`). The question there is which of a few people spoke, not whether RMO knows the voice at all. Only while a trivia question is open (see "Trivia").
- **A short line keeps the name of the line before it** (`Place` in `voices.py`, since 2026-12-09): a line with under a second of speech that its own voice didn't name takes the name of the last line the voice did name, if that line ended at most 30 seconds before, the mic chip heard both from within 10 degrees of each other (`KEEP_S`, `KEEP_DEG`), and that person has the highest score on the short line itself, among everyone RMO knows (added 2026-12-10). For that, every line with 0.4 seconds of speech or more is now scored, in a game or not; under a second it still gets no name from its own sound. Only a name the voice itself gave is kept from: a kept name is never passed on to the next line. With no direction for either line, or too little speech to score, nothing is kept. The once-a-day question still goes only to someone named by their own voice.
- **That rule is switched off** (`KEEP_NAMES` in `voices.py`, since 2026-12-10) until a line's direction has passed its second sweep; turning it back on is the owner's call. **It is safe only between people who sit well apart.** Two sweeps of the head on the night of 2026-12-09 (see "Moving") showed the chip tells a person's direction well from 40 degrees or more to the side, and takes someone within about 25 degrees of where the head points for "straight ahead". So when two people sit within about 30 degrees of each other and the head is on one, the other's "Yes." within half a minute can get the first one's name. Until the direction is taken in a way that isn't fooled by that, treat a kept name as a guess. While it is off, the log has what the rule would have done with each short line that followed a named one within half a minute, the direction and the scores apart: `a short line 12s after Josh's: from +42 against +40 degrees, the same place; most like Josh 0.21, then Orin 0.09: the name would be kept (switched off)`.
- **Learning** cuts what it heard into pieces of about three seconds, and each piece has to match the rest. One signature is kept per time a voice is learned; learning again adds one and keeps the ones already there, and only a fifth pushes the oldest out. A new one has to sound like the name's own voice (0.55 against a signature it has) and not like anyone else's.
- **Reading a line** takes about 0.05 seconds.

Checked on 2026-12-06, with no robot and no real voice:

- **Telling voices apart**, with nine of the Mac's voices, each learned from two sentences and then heard on about twenty lines of a second or more, once as itself and once as a stranger (its own voice left out). In quiet: 184 of 186 lines got the right name, none a wrong one, and no stranger was given a name. With some noise: 177 of 187, none wrong, no stranger named. With loud noise: 130 of 166, none wrong, 3 strangers of 186 named. With an echo and some noise: 131 of 167, none wrong, no stranger named. A first setting of 0.45 named strangers in quiet too (4 of 181), which is why it's 0.55.
- **Learning**, with the same voices: two sentences in one voice were learned 70 times in 72 across those four rooms, and another voice cutting in for a third of a clip was refused 76 times in 80. Learning from ten short lines instead of two long ones was refused 2 to 5 times in 9 once there was noise: it wants a long stretch, which is why RMO asks for ten seconds.
- **The fbank** matches another program's numbers for the same sound (kaldi-native-fbank 1.23.3, kept in `tests/data/fbank_kaldi.npz`): the largest difference is 0.001, on values from -16 to 28.
- **In text, against Claude**, with made-up voices, eight times over: it asked for a name before learning a voice, then asked the person to talk for about ten seconds and wrote the tag; saved "Kim's favorite color is green" for a line in Kim's voice without asking who was talking; asked a voice it didn't know for a name before saving a birthday; said who was talking when asked, and that it didn't know for the other voice; started a lesson for "learn Sam's voice too"; and forgot Kim's notes and voice for "forget everything about Kim". The first two runs found a mistake: after the unknown voice's birthday, a line from Kim made it save the birthday as Kim's. Since then each message in the conversation is marked with what its voice matched, and in six more runs it kept them apart. In the last three, after the prompt stopped calling an unmatched voice "a voice you don't know", it also stopped saying "that is not Kim".
- `tests/test_voices.py` needs no robot and no Claude. With made-up voices: a name only after learning, with a close match and a clear lead; a short line is nobody's and isn't read; learning needs enough speech in one voice, and refuses a known voice under a new name and a new voice under a known name; what can be a name; few people, few signatures; forgetting; taking back; a person is one record and voices leave the face alone; a broken file, and entries that aren't signatures; nothing learned or forgotten when the file can't be written. For the conversation: what Claude is told, from each message's sound read once and from none while RMO knows nobody; a lesson from the tag to the voice being known, with its words nowhere; giving up; what ends a lesson; "not you"; and in the app's own loop, no sound read for a dropped line or during a nap. With two of the Mac's own voices and the real models: one voice scores alike and two don't, the quiet around a voice isn't counted, and learning and hearing work end to end.
- **Breaking it on purpose.** In `voices.py` and `voice_who.py`, 36 ways (no lead needed, a short line named, one voice under two names, a second voice joining a name, quiet read as speech, a failed save passing for done, voices written over faces, six small errors in the fbank, and so on): 35 made a test fail. The 36th was a loudness scale off by one part in 32768, too small to matter. In `brain.py` and `app.py`, 24 ways (sound read while RMO knows nobody, a lesson's words into the conversation or the log, a lesson that never ends, "not you" leaving a voice learned, no sound handed over, and so on): 23 made a test fail, and the 24th showed that two lines of code did nothing, so they are gone.
- **Read by two other models.** GPT and Gemini read `voices.py` twice each, from scratch, for mistakes and for anything overbuilt, and then the conversation side once. Fixed from the first: a voice RMO never learned could be given a learned person's name (4 lines of 181 in quiet at the first setting; the measurement had never asked); a second voice could be added under a known name; a piece of speech only had to match most of the others; "forgot" could be said when the file hadn't been written; a damaged file could stop RMO at every line; every pause was cut out of the speech, chopping words; nothing proved the fbank was Kaldi's; names went to Claude as written. Fixed from the second: "never mind" after "keep talking" left RMO listening for the voice; so did talking over RMO while it asked, and a timer coming due, whose "thanks" would have been taken for the voice; a line with "not you" in it, said during a lesson, went into the conversation with its words; a line that began in time but ended late was sent to Claude; and the prompt told Claude that an unmatched voice "isn't any of the people you know", which is false whenever someone is hard to hear. Not taken: one reviewer's "fix" to the fbank's window, which the Kaldi numbers show to be wrong; file locks and versions for a file with one writer; tying a lesson to the person who asked for it, which would stop a parent setting up a child's voice.

On the robot, 2026-12-08, the first evening with real voices (three people learned: one with two signatures, two with one):

- **Of 261 lines that reached Claude, 73 got a name.** By length of speech: none of the 63 lines under a second, which aren't read; 15 of 66 at 1 to 2 seconds; 24 of 66 at 2 to 4 seconds; 34 of 69 over 4 seconds. Another 51 scored 0.45 to 0.55, just under the bar. One of the three people was not named once during the trivia game. Nobody has checked the names that were given against who really spoke.
- **Every trivia answer was too short**: "Mars.", "Yes.", "The Milky Way." were 0.4 to 0.9 seconds of speech.
- **Among players, with the Mac's voices** (seven voices, fourteen short answers each, every three of them as players): the rule for players named 86% of answers under 0.6 seconds, 99% of those up to a second and all longer ones, none wrongly, and gave a player's name to 4% of answers by a voice that wasn't playing. With some noise: 50%, 79% and 95%, none wrongly, 7% of guests. The ordinary rule named none of the answers under a second. Three more of the Mac's voices were so alike that RMO wouldn't learn them as three people.
- **Where a voice came from is in the log now**, beside each player's score, for every line that reaches Claude: `voice came from +23 degrees (9 readings)` and `voice: Sam 0.62, 0.7s of speech, among 3 players, scores Kim 0.41 Sam 0.62 Jo 0.33`. Numbers only. They are there to find out, from a game or two, whether each player's seat can be told from the direction, which doesn't depend on how long the answer is. Nothing uses the direction yet.

On 2026-12-09, after two evenings of family use (the log from 2026-12-08 22:33 on has each person's score and the line's direction: 224 lines checked for a voice, 48 named):

- **Why so few names.** On the evening of 2026-12-09 from 16:00, of 119 lines that reached Claude the voice named 19; 41 were under a second of speech, and most of the rest scored 0.45 to 0.55 for one person with nobody else near (Josh 0.53 against 0.18 for the next, Orin 0.54 against 0.18, Kim 0.51 against 0.29). RMO asked who had said something 16 times over the two evenings.
- **No sound of a real line is kept**, so nothing can be heard again and measured. What there is: the scores in the log; the four saved signatures (Kim's two score 0.84 against each other; Kim's and Orin's 0.17 and 0.30; Josh's 0.00 to 0.20 against the others); and 18 lines with scores whose speaker the words themselves give ("It was me, Orin", or the answer to RMO's "who said that one?"). On all 18, the person with the highest score was the one who spoke, down to scores of 0.13.
- **A lower bar was tested and not taken.** The rule, written down before it was run: keep 0.55 with a lead of 0.08, and add a second way to a name, 0.45 with a lead of 0.20. To be kept only if all of these held, run once:
  - the labelled family lines of a second or more get no wrong name: **held** (10 lines; the new rule named 1, rightly, the old none);
  - Mac voices are not taken for someone in the family, scored against the family's own saved signatures: **held** (11 voices, 12 lines each, in quiet, with some noise, with loud noise, with an echo: none named by either rule; the highest score against anyone was 0.40);
  - with Mac voices learned as people, no voice RMO hasn't learned gets a name in quiet or with some noise: **failed**. Eight of the eleven could be learned (three sounded like one already learned). A voice left out was given a learned voice's name on 31 lines of 130 in quiet (18 as it is), 13 of 124 with some noise (2), 3 of 122 with loud noise (0), 10 of 122 with an echo (1). No learned voice got a wrong name under either rule.
- **So the bar is where it was.** The new rule would have named 44 of the 102 ordinary lines of a second or more in that log instead of 25 (25 of 64 on the evening of 2026-12-09 instead of 12). But a wide lead only tells apart the people RMO knows; it does nothing about a visitor, or a voice on the TV, that sounds a little like just one of them. The Mac's older voices are alike in a way real people may not be, so this may be too careful, and only real recordings can say: see the limits.
- **Short lines keep a name** (the rule is under "How it decides"). The numbers came from the log: one person sitting still read 1 or 2 degrees apart from one line to the next (12 of 14 pairs within 10 degrees inside half a minute; the other two were a child moving, 16 and 21 degrees). Two different people inside half a minute were never closer than 17 degrees (8 pairs), but at 42 seconds the child had moved to within 4 degrees of where an adult sat. Written down before it was run, to be kept only if no kept name went against a labelled line: over the two evenings 17 of 85 short lines without a name kept one ("Yes.", "Yes, please.", "We give up.", "Pleiades."), every one of them Josh's during his trivia games; the one whose speaker the log gives was right, none wrong. Of the other 68: 40 had no line named by voice in the half minute before, 20 had no direction, 5 came from somewhere else, 3 followed a named line that had no direction. So this helps most once more lines are named by voice, which is what more signatures are for.
- **The kept name has to agree with the line's own voice** (2026-12-10, asked for by the owner: a name kept on direction alone is a guess about a seat). A short line's score is far too low to name anyone, but it says who the line is most like. On the 18 labelled lines, short ones included, the person with the highest score was the one who spoke every time, down to scores of 0.13. A child answering from near where an adult had just spoken had the child on top each time (0.29 against 0.24, 0.25 against 0.07, 0.20 against 0.17), so the adult's name would not have been kept. Of the 17 lines above that kept a name, 6 had scores and all 6 had the kept person on top. The other 11 ("Yes.", "Yes, please.") were said outside an open question and so weren't scored then; they are now, which is the only way to find out. So this part has not had a run of its own: the log to decide it is the one RMO writes from here on.
- **More signatures per person is the step that is left**, and it needs the family (three had four between them: Kim 2, Orin 1, Josh 1, learned before the robot moved to this Mac and this spot). Each person says "Armo, learn my voice" from where they usually sit, up to four times.
- `tests/test_voices.py` has the rule for short lines: which lines keep a name and which don't (too late, from elsewhere, no direction, sounding more like someone else, too little speech to score, long enough to tell, a kept name not passed on, only the last named line counts), that nothing is kept while it is switched off and what the log says then, what Claude is told and what the conversation keeps, and that the direction reaches the brain from the app's loop. Ten ways of breaking it in `voices.py`, `brain.py` and `app.py` each made a test fail. Nine ways of breaking the voice check and the scoring of short lines did too.

Limits:

- **Who really spoke has never been measured.** The numbers of 2026-12-09 rest on 18 labelled lines and on the Mac's voices standing in for strangers. What would settle the bar: each person reads the lines of `voice_check.py --who NAME --keep-audio` to the robot from their usual seat (about three minutes each, RMO is stopped meanwhile; run it in a terminal on the Mac's own screen), and if possible one visitor does too. Then `voice_who.py` on those folders says, for 0.55 and for any other bar, how often a family member gets the wrong name and how often someone RMO never learned gets a name.
- **A short line's kept name rests on two weak signs, a seat and a likeness.** Someone else answering from beside the person who just spoke gets that person's name only if the line also sounds more like that person than like themselves, which didn't happen on the labelled lines (18 of them, three from the child near the adult). A visitor is another matter: someone RMO never learned is always most like one of the people it knows, by chance if nothing else, and nothing in the log says how low a score should rule that out. With one voice learned the check is empty. The mic chip can't tell front from back, and it reads a voice to the side as nearer the middle than it is. Nobody has heard this work at the table: it was run over the log, not on the robot with the family.
- **It has not run on the robot, and no real voice has been learned.** (Written on 2026-12-06; see the two blocks above for what has happened since.) Every number above it is from the Mac's own voices, clean or with noise added by a program. Real voices at the table, through the robot's mic, will score differently, and people in one family may sound more alike to the model than nine Mac voices do. The lines for "the same voice" (0.55, and a lead of 0.08) are a starting point.
- **`voice_who.py` measures real voices**: `.venv/bin/python voice_who.py FOLDER FOLDER ...`, one folder of recordings per person, such as the ones `voice_check.py --who Kim --keep-audio` saves. It learns each voice from the first recordings and reports, for the rest, right names, wrong names, and how often the voice would be named if RMO had never learned it. If RMO calls someone by the wrong name, raise `MATCH` in `voices.py`; if it doesn't know people it should, learn their voice again from where they usually sit.
- **A recording of a voice is that voice** to RMO, the TV included. This is for knowing who it's talking with, not a lock.
- **Short lines get no name from their own sound.** "Armo, stop" has too little speech; Claude is told so, unless the line keeps the name of the one before it (above). From 0.4 seconds it is scored all the same, for that rule and for the log. A trivia answer of 0.4 seconds or more is read, among the players.
- **More signatures per person help most.** Each "Armo, learn my voice" adds one, up to four. With one or two, half of the long lines went without a name.
- **A question asked while RMO is learning a voice isn't answered**, a command included: the line is only listened to for the voice, and RMO says it needs more, or that it has it. "Armo, never mind" gets out of it.
- **Wait more than ten seconds before starting, and RMO hears nothing** unless the line has its name: the gate drops it like any other, and RMO says nothing about it.
- **If someone talks over "Armo knows Kim's voice now", the voice is still learned.** A reply from Claude that nobody heard is taken back; this line isn't.
- **While RMO is learning a voice, the lines heard for it wait in the Mac's memory**, up to four of them, until it has enough, gives up, or the next line shows the lesson is over. They are never written anywhere.
- **Two people talking by turns inside one line** while a voice is learned can come out as one blended voice. A second voice with a line to itself is refused.
- **Learning adds to a name only if it sounds like that name's voice**, but the first time, RMO takes the name it is given: "learn my voice, I'm Kim" said by someone else, when RMO doesn't know Kim's voice, teaches it that person as Kim.
- **Children's voices change**, and a cold changes anyone's. Learn the voice again; the old signatures drop out after four.
- **The voice model is downloaded the first time** RMO starts on a Mac that doesn't have it (27 MB). Without it RMO works, and knows nobody by voice.
- **Nobody has listened** to the voice lines.

### When a reply counts

A reply can save a note, set or cancel a timer, and learn or forget a face. Reworked on 2026-12-06 after the review in "Faces":

- **Nothing is kept from a reply nobody heard a word of**: Claude stayed quiet, the reply was talked over before RMO's first word, or the voice made nothing of it. Until now the last two could save a note or set a timer that RMO never said anything about.
- **Once RMO has begun to answer, it counts**, even if someone talks over the rest. Saving only what RMO said to the end was built first and not kept: anything that sounds like speech stops RMO, a TV included, so a timer would vanish whenever the room was loud at the wrong moment, and nobody would know. To have it that way anyway, take `if not heard:` out of `cut_short` in `brain.py`.
- **"Armo, not you" undoes all of it**, in reverse order: what the reply saved, set or learned is gone, and what it forgot or cancelled is back as it was (a person's face with every signature it had). Before, only what a reply had added was taken back.
- **How:** each change a reply makes puts its own undo on a list (`_undo` in `brain.py`); "not you", or a reply nobody heard, runs the list. The next reply starts a new one.

Checked in `tests/test_memory.py`, `test_timers.py` and `test_faces.py`: a note, a timer and a face each taken back when no word was heard and kept when one was; a forgotten note, a cancelled or changed timer, and a forgotten face each put back by "not you"; a timer not set when the voice makes nothing of the reply, in the app's own loop. Seven ways of breaking this on purpose each made a test fail. Not checked on the robot.

Limits: talk over the very start of "Okay, five minutes!" and there is no timer; RMO's next answer may notice, as it did once before. A reply heard halfway still counts in full, so "not you" is the way to take it back. A timer put back after its time has passed is said at once.

### Time to first word

Measured on the robot on 2026-12-06, from when the person stopped talking to when RMO's first word played:

| Turn | Time to first word |
| --- | --- |
| Typical | 2.7 to 3.5 seconds |
| First sentence remade by the pitch guard | about 0.65 seconds more per remake (3.7 and 5.0 seconds seen) |
| Search turn, the "looking it up" line | 2.6 to 3.2 seconds (5.0 once, with speech-to-text slowed by a busy Mac) |
| Search turn, the answer | 6.5 to 7.9 seconds |
| Asked to look | 3.2 to 4.0 seconds; about 6 when Claude has to ask for the picture first (see "Seeing") |

A typical turn: 0.7 seconds of quiet to know the person finished, 1.0 to 1.8 seconds for Claude's first sentence, and 0.7 seconds for the voice to make the first second of audio. Speech-to-text (about 0.2 seconds) used to come after the quiet and now runs inside it, so the table's times are about 0.2 seconds longer than today's. Every turn logs its own breakdown.

**Measured again as it is now** (2026-12-07, about 18:00), as the baseline to judge any later speed change by. A Mac voice asked 20 short questions with RMO's name, once each, none needing a search or a look; the questions and the rule that every timed turn counts were fixed before the run. 19 were timed: the first was said while RMO was still answering someone and wasn't heard.

| Part | Typical | Fastest to slowest |
| --- | --- | --- |
| Time to first word | 2.73 seconds | 2.34 to 4.40 |
| Quiet, to know the person finished | 0.71 | 0.70 to 0.74 |
| Speech-to-text after the quiet | 0.00 | done inside the quiet in all 19 |
| Claude's first sentence | 1.22 | 0.71 to 2.70 |
| of which, Claude's first word | 0.78 | 0.71 to 2.66 |
| Voice, to its first sound | 0.68 | 0.64 to 1.83 |

- **Claude's part varies most.** The two slowest turns (4.40 and 3.66 seconds) were Claude taking 2 seconds or more to write its first word.
- **Three of the 19 had a first sentence remade by the pitch guard**, once or twice, and waited 1.29, 1.59 and 1.83 seconds for the voice. Without those the voice took 0.64 to 1.07 seconds.
- **The Mac wasn't empty.** Memory was 67 to 81% free, but a browser was using 38 to 76% of a processor core and other sessions were open. The voice took what it took in the morning's run on a fuller Mac (0.66 seconds typical over 22 turns), and that run's 3.06 seconds typical differed from this one almost entirely in Claude's part (1.62 against 1.22). So nothing here shows other programs slowing the parts that run on the Mac, but a run on a Mac with nothing else open hasn't been made.

The lines are in `logs/rmo.log` from 18:00:55 on 2026-12-07.

**Measured on the Mac mini** (2026-12-08, 14:47), RMO's home since that day (Apple M6, 24 GB). The same 19 questions in the same order, asked by a Mac voice through the Mac mini's own speaker, after one warm-up question that wasn't counted; the questions and the rule that every timed turn counts were fixed before the run. All 19 were heard and timed. Nothing else was running but the Claude Code session asking the questions: the processor was 85% idle and memory 93% free. Music was playing in the basement; no line of it reached the app during the run and nothing talked over RMO.

| Part | Mac mini, typical | Fastest to slowest | Personal Mac, typical |
| --- | --- | --- | --- |
| Time to first word | 2.38 seconds | 2.02 to 3.33 | 2.73 above; 2.45 over eight questions after the voice was rebuilt |
| Quiet, to know the person finished | 0.71 | 0.70 to 0.77 | 0.71 |
| Speech-to-text after the quiet | 0.00 | done inside the quiet in all 19 | 0.00 |
| Claude's first sentence | 0.92 | 0.74 to 1.32 | 1.22 |
| of which, Claude's first word | 0.76 | 0.60 to 1.02 | 0.78 |
| Voice, to its first sound | 0.71 | 0.52 to 1.65 | 0.68 above; 0.50 after the rebuild |

- **The total is no worse, but only because Claude answered faster that afternoon.** Claude's part doesn't run on the Mac. The parts that do are slower on the Mac mini than on the personal Mac (an M5 Pro).
- **The voice is made about a third slower:** 1.50 times faster than it plays (1.21 to 1.64, over the 18 sentences made whole), against 2.28 times on the personal Mac (1.74 to 2.55, over 144 after the rebuild).
- **A longer first sentence starts about 0.2 seconds later:** 0.71 seconds typical over 15 (0.52 to 0.91), against 0.50 (0.36 to 0.61). A short first sentence, made whole and judged first, took 1.26 to 1.65 seconds over 4, against 0.5 to 1.1.
- **Speech-to-text took 0.32 seconds** (0.31 to 0.33) against 0.19, still inside the 0.7 seconds of quiet, so it adds nothing to a turn.
- **No sentence waited in silence** in the middle of a reply, though the voice now has less in hand: 29 sentences started while still being made.
- **Not measured:** search turns, turns with a look, and a turn while someone else is using the Mac mini.

The lines are in `logs/rmo.log` from 14:47:30 on 2026-12-08.

**A lighter copy of the voice model, for the Mac mini** (2026-12-08, 15:00). The voice was slower on the Mac mini because of its chip, not its setup: low power mode was off, the daemon's job runs as an interactive program, and nothing else was running. RMO loaded the full copy of Qwen3-TTS 1.7B Base (`-bf16`); the same model is published at 8, 6 and 4 bits. All four made the 45 sentences RMO said in the run above, twice each (90 tries), taking turns sentence by sentence with the same accent respelling, and the full copy was made twice over to see the noise. Written down before the run: a lighter copy is taken only if, against the worse of the full copy's two runs, it has no more off-pitch sentences, no more that ran to the length limit, no more word errors when the app's speech-to-text writes them down, and a typical match to the reference clip no more than 0.02 lower (the app's own voice model); then the fastest that passes, if it is at least 15% faster.

| Copy | Times faster than it plays | A longer sentence can start after: typical, slowest 1 in 10 | A short sentence, made whole | Off-pitch | Word errors | Match to the reference |
| --- | --- | --- | --- | --- | --- | --- |
| Full, first run | 1.38 | 0.88, 1.26 seconds | 1.56 seconds | 7 | 48 | 0.742 |
| Full, second run | 1.41 | 0.70, 1.24 | 1.62 | 6 | 55 | 0.720 |
| 8 bits | 2.01 | 0.58, 1.05 | 1.09 | 4 | 57 | 0.736 |
| **6 bits** | 2.34 | 0.54, 1.06 | 0.95 | 4 | 46 | 0.735 |
| 4 bits | 3.00 | 0.41, 0.86 | 0.85 | 2 | 54 | 0.673 |

- **RMO now runs the 6-bit copy** (`CLONE_MODEL` in `rmo_tts.py`; end the name in `-bf16` to go back). It passed all four checks. The 8-bit copy missed on word errors by 2, which is inside the noise, but it is slower anyway. The 4-bit copy is the fastest and sounds least like the reference clip (0.673), so it was left out.
- **One thing the rule didn't ask:** the 6-bit copy's least-alike tenth of sentences matched the reference a little less (0.589 against 0.627 and 0.637).
- **Heard on the robot and kept.** Kim listened to the 6-bit voice during the 19 questions below and said it sounded fine (2026-12-08). The two copies weren't compared side by side. Five of the sentences are saved in both copies, before the robot effect, in `voice_samples/bits_2026-12-08/`; every try's numbers are in `logs/voice_bits_2026-12-08.json`. No sentence ran to the length limit in any copy.
- **On the robot**, the 19 questions again at 15:28, after a restart: the voice took 0.47 seconds typical to its first sound (0.36 to 1.07) against 0.71 before. A longer first sentence started after 0.46 (0.36 to 0.57, over 13) against 0.71, and a short one after 0.78 to 1.07 (4) against 1.26 to 1.65. Whole sentences were made 2.69 times faster than they play (2.17 to 2.88, over 28) against 1.50, which is faster than the personal Mac made them (2.28). None waited in silence in the middle of a reply.
- **Time to first word in that run was 2.67 seconds typical**, not better than the 2.38 above, for two reasons that aren't the voice. Claude took longer (1.03 seconds to its first word against 0.76). And people were talking near the robot: two questions were lost under their speech, five replies were talked over, and one turn waited 12 seconds for them to stop, so 17 of 19 were timed. Quiet plus voice, the parts the Mac mini decides, came to 1.18 seconds typical against 1.42.

The lines are in `logs/rmo.log` from 15:28:35 on 2026-12-08.

**Which sentences play while they are made, rebuilt** (2026-12-07, later that evening). Two waits came from the same rule. A reply's first sentence played while it was being made, after the pitch guard had read its first 1.28 seconds, and about a quarter of those reads sent it back to be made again at 0.6 seconds a try. Every later sentence was made whole before any of it played, so a long sentence after a short one left RMO silent in the middle of a reply (about five seconds once, before a sentence full of numbers, on a busy Mac). GPT, Gemini and a Codex model were each given the code, the timings and 240 fresh tries (60 first sentences from the log, four tries each), and asked from scratch what they would do. All three said the same two things, and the tries bore both out:

- **Only short sentences are off pitch.** All 11 off-pitch tries of the 240 were sentences of 25 characters or fewer (11 of 72 tries); none of the 168 longer ones was. A long sentence often opens high and settles, so its first second says little about the whole: the old read of that second turned away 24 of those 168 good tries and caught nothing. In a short sentence the opening is most of the sentence.
- **The speaker running out, not the sentence's place in the reply, is what makes a wait.**

So `RMOVoice.say` now makes every sentence of a reply the same way. It is told how long the speaker still has to play. With time in hand, a sentence is made whole and judged whole, as before. When the speaker has run out, or is within 0.25 seconds of it (`START_AHEAD_S`):

- a sentence of 25 characters or fewer as spoken (`SHORT_CHARS`) is still made whole and judged, which takes 0.5 to 1.1 seconds;
- a longer one normally starts playing as soon as 0.64 seconds of it is ready, with no pitch check, and the rest follows as it is made (2.3 times faster than it plays). Its whole-sentence pitch goes to the log afterwards (`voice: played unjudged at 207 Hz`).

**Adaptive buffering** (2026-12-15). With an empty speaker, two or more full 320 ms chunks can qualify for a 320 ms minimum after trimming. The first must arrive within 240 ms and each next within 160 ms. Otherwise the 640 ms minimum stands. With 340 ms of initial silence the synthetic fast stream starts on chunk two instead of three. An immediate onset still needs two chunks. A later stall could exhaust the smaller buffer. This has not been timed on the robot.

The silence at the start of a sentence is cut whenever the speaker has run out, and kept otherwise, as before. The cut is worked out on what has been made so far, so a sentence that starts on its first 0.64 seconds can still play some of its silence (about one in four of the 240 tries would have); the first sound comes no later for it, since the wait would otherwise be spent making more.

The rule was found on the 240 tries, so it was frozen and tried once on 400 new ones (100 other first sentences, four tries each), with the conditions written down first: no more off-pitch sentences played than under the old rule, a lower mean wait, and a slowest-1-in-10 wait no higher. Each sentence was replayed through both rules in all four orders of its tries; the wait is from the voice being asked to the first sound.

| On the 400 new tries | Old rule | New rule |
| --- | --- | --- |
| Wait for the first sound: mean | 0.90 seconds | 0.73 |
| typical | 0.65 | 0.60 |
| slowest 1 in 10 | 1.32 | 1.13 |
| slowest 1 in 20 | 1.86 | 1.51 |
| Tries thrown away | 148 | 26 |
| Off-pitch sentences played | 5 | 3 |
| Longer sentences (284): mean, slowest 1 in 10 | 0.94, 1.82 | 0.53, 0.69 |
| Short sentences (116): mean, slowest 1 in 10 | 0.81, 1.25 | 1.22, 1.94 |

- **Short first sentences got slower.** "Two plus two is four!" now waits for the whole sentence: 0.4 seconds more on average, and 4 seconds once when all four tries were off. That is the price of never playing a short one off pitch (the old rule played 4 of them). 242 of the 400 replays were faster and 118 slower.
- **The 3 off-pitch sentences the new rule played** were of 31 to 40 characters (3 of 68 tries that long, at 322 to 347 Hz); none of the 184 tries over 40 characters was off. The 25 was not moved after seeing this.
- **Off-pitch was commoner in the new tries**: 26 of 400, 23 of them short sentences (one short try in five).
- **Mid-reply silence**, worked out from the lengths of the 567 later sentences in the log's 263 longer replies and the measured making speed, not measured: under the old rule 64 of them would have waited in silence, 15 for over a second and up to 3; under the new one, none. It doesn't count a sentence Claude hasn't written yet, or a remake.
- **On the robot**, with a Mac voice asking eight questions: the voice took 0.36 to 0.61 seconds to its first sound for the seven longer first sentences (0.50 typical, against 0.68 in the baseline above) and 1.07 for "Two plus two is four!". Time to first word was 1.99 to 3.03 seconds, 2.45 typical. None of the 15 later sentences waited in silence (the app now logs `... of silence before the next sentence, beyond the pause` when one does): three long ones started while still being made, among them "One, it is about two hundred thirty-eight thousand miles away from Earth." and a second try of a sentence whose first try read 189 Hz. The 11 sentences played unjudged were at 194 to 237 Hz. Nobody was judging by ear.
- **Not done**: a reading at the pitch reader's floor is counted as a voiced 80 Hz (1,384 of 29,785 voiced frames in the 240 tries, most of them in the silence before the first sound), which pulls medians down; without those frames one try of the 240 would read 351 Hz instead of 309. The guard still counts them, as it did when the range was picked by ear. The reviewers' other ideas were left out: making two or three tries at once and keeping the best (little left to gain once long sentences aren't remade), asking Claude for shorter sentences (short ones are the off-pitch ones), and a "still thinking" sound between sentences (nothing left to cover).
- `tests/test_voice.py` runs `say` over a made-up model: a long sentence with the speaker silent starts once 0.64 seconds is ready and is never judged first; a short one is made whole, judged, and remade when off, keeping the closest try; with time in hand any sentence is made whole and judged, with its silence kept; a long one starts before the speaker runs out; a remake that used up the time plays as it is made; being interrupted stops the making. `tests/test_timers.py` checks that the app tells the voice whether the speaker has run out. Twelve ways of breaking this on purpose each made a test fail.

**Speech-to-text gets a head start** (2026-12-06). After 0.3 seconds of quiet in a row the listener hands over the turn so far, a draft, and the app's thread, which is only waiting, writes it down. If nothing but quiet follows, the turn ends with its words ready. Any sound after the draft, even one too faint to count as speech, and the draft is thrown away: the turn is written down when it ends, as before. A draft's words go nowhere and are never logged, and the gate still sees only finished turns, so nothing more reaches Claude. The cost is more work for the Mac: a pause in the middle of a sentence now starts a speech-to-text run that is thrown away. So no drafts are made during a nap (`head_start`): every line is still written down when it ends, because one of them is the wake phrase, but nothing is waiting for its words. A draft the app gets to more than 0.2 seconds late (it was talking) isn't written down either, so an old draft can't hold up the turn itself, and words written down for a turn that never comes (the app stopping) are dropped.

- **Same words.** 16 Mac voices saying `voice_check.py`'s 18 lines, each clip written down as a draft (0.29 seconds of closing quiet) and as a finished turn (0.70): the same words in 285 of 288, and the same to the gate (name, name alone, nap phrase, "not you") in 286. In the three that differed, the draft was right twice where the finished turn was wrong ("Armo, not you." against "Armo, Love you.") and neither was right once.
- **On the robot**, with a Mac voice asking six questions: every turn's words were ready when it ended (`speech-to-text 0.00` in its timing line, and `speech-to-text was done during the quiet wait (0.19s)` before it), against a typical 0.20 seconds after the end of the turn (0.17 at best) in the 84 ordinary turns before the change.
- **A soft last word isn't lost.** The outside reviewers' first worry: a last word said so softly, after a pause, that the voice detector calls it quiet, so the draft stands without it. A Mac voice saying most of a line, a 0.35 second pause, then the last word 0, 10, 20 and 30 dB quieter, heard by the real listener (6 voices, 6 lines): in 144 turns the draft's words never lacked a word that the whole turn's had. Either the detector heard the word and the draft was thrown away, or speech-to-text couldn't hear it in the whole turn either.
- `tests/test_timers.py` (`HeadStart`) runs the real listener over made-up voice-detector readings: a draft is used only when its turn ended with nothing but quiet after it; more speech, or a murmur, throws it away; a draft the app was too busy to write down is skipped; a cough gets none; one turn's words are never used for another. Five ways of breaking this on purpose each made a test fail.

**Shorter wait for a clear question** (2026-12-15). A ready question of at least four words containing what, when, where, who, why or how with no obvious dangling ending or Whisper failure can finish after 17 quiet frames (544 ms) instead of 22 (704 ms). A pause long enough for a draft, a murmur in the closing quiet, music or interruption keeps the usual wait. The start time and follow-up windows are unchanged. Synthetic frame counts cannot predict how often a real pause will be split.

**A line that sounds unfinished gets longer to go on** (2026-12-09). People stop to think in the middle of a sentence for longer than 0.7 seconds. The line was then cut in two: RMO began to answer the first half and was talked over, or Claude stayed quiet for a half like "I think...", the follow-up time closed, and the rest was dropped for want of RMO's name. So when a draft's words end in "..." or with no full stop, question mark or exclamation mark (`unfinished` in `rmo_chat/listen.py`), the turn ends only after 2 seconds of quiet, and what is said in that time is the same line. A thinking sound ("hmm", "mmm...") is never waited on. Nothing else changes: the gate sees the finished line, as before, and a line with no draft (RMO was talking, or napping) ends after 0.7 seconds.

- **What it costs.** A finished line that Whisper leaves without a closing mark is answered 1.3 seconds later. Of 1,120 lines that reached Claude from 2026-12-06 to 09, the rule would have held 61. And whatever anyone says within those 2 seconds becomes part of the line, so it goes where the line goes.
- **A draft still being written down is waited for.** Writing a draft down took over 0.4 seconds for about a quarter of lines, too late for a turn that ends at 0.7. The turn's words would be waited for anyway, so this adds no time.
- **Mac voices, straight from file, through the real listener** (3 voices, 7 lines, nothing played): finished lines ended after 0.7 to 0.86 seconds as before, and a finished question with a second one 1.3 seconds later stayed two lines. But of 10 lines that a pause cut in two, only one was held and kept whole. Whisper closed the other first halves with a mark ("I think.", "Armo, can you tell me about?"), so nothing said they were unfinished. The family's own cut lines in the logs more often ended open ("Hey, Armo, can you ask me...", "Armo, give us a trivia question about-"), and no closed line there ended on "and", "but", "the" or "of". How often the rule catches a real pause isn't known yet.
- **The log says.** `a line went on after 1.3s of quiet: kept as one line` each time the wait paid off, and `a line sounded unfinished: waited 2.0s for more, and none came` each time it didn't. Numbers only.
- **Whether it is enough is counted, with the pass mark written first** (2026-12-09 16:20). `uv run python hold_count.py` counts two marks a split line leaves in the log, before and since the change: Claude stayed quiet and words without the name were dropped within 8 seconds, or RMO was talked over as its answer began. Before, there were 24.4 marks for every 100 lines that reached Claude (276 for 1,131). Table talk leaves the same marks, so this is a rate to compare, not a count of split lines. Once 100 lines have reached Claude since the change: 12 marks or fewer per 100 and the wait is enough; more, and the next step is a reply from Claude that says "this line isn't finished", which keeps RMO silent and listening. Only 16 lines had reached Claude when this was written, too few to say anything. The two name fixes below went live at 16:52 the same day and also change what reaches Claude, so the count since then measures all three together.
- **A soft start to the next word doesn't end the wait** (2026-12-09). Speech often starts up again with a frame that is neither speech nor quiet. That ends the draft, whose words are no longer the turn's, and at first it ended the wait with it: a Mac voice's "Hey Armo." was held for 1.8 seconds and cut just as "Tell me a joke" began. The wait now goes by the last draft the app took up in that quiet (`taken` in `Listener._listen`), until real speech or 2 seconds of quiet.
- `tests/test_timers.py` (`Unfinished`): what counts as unfinished; a pause splits a line only if its words sounded finished; a held turn ends with its draft's words and is no earlier to the gate; a murmur doesn't end the wait.

**A long line gets longer to go on too** (2026-12-18). Someone telling RMO something stops between sentences for longer than 0.7 seconds, the line ends, and they carry on while RMO is already thinking. `_more` (see "Interrupting RMO") picks that up afterwards; this keeps it from happening. A line with 4 seconds or more of speech in it (`LONG_SPEECH_S`) now ends after 1.5 seconds of quiet (`LONG_SILENCE_S`), unless its words so far are a question. A shorter line ends as before, and so does every question. A long line with no draft (said over RMO) has no words to go by, and its length decides.

- **Where the numbers come from.** On the normal profile from 2026-12-13 to 18, 66 of 459 lines that reached Claude were followed by more speech before RMO's answer or in its first second. By the line: 6 of 108 questions; of the other lines whose words were ready as they ended, 7% of those with under 1.5 seconds of speech and 36% of those with 4 seconds or more; and all 5 lines of 6 seconds or more that ended with no draft. The speech that followed began about 1.1 seconds after the line's last word (0.8 to 1.5 for the middle half). The rule would have held 60 of the 459 lines; 25 of them went on, 22 inside 1.5 seconds. The other 35 would have been answered 0.8 seconds later. The 4 seconds and the 1.5 were picked on these same lines, so the 22 is what the rule was fitted to, not a forecast.
- **What it must not cost, written first:** a short question or a one-line command ends no later than before.
- **Mac voices, straight from file, through the real listener** (3 voices, 72 clips, nothing played; each clip heard with the rule off and on, the pass marks written first):

| | Rule off | Rule on |
| --- | --- | --- |
| 18 long lines with a 1.1 second pause after the first sentence: stayed one line | 0 | 18 (15 needed) |
| 18 short questions: quiet before the line ended | 0.64 seconds (0.58 to 0.74) | 0.63 (0.59 to 0.74); none more than 0.04 later |
| 18 one-line commands | 0.70 (0.70 to 0.74) | 0.70 (0.69 to 0.75) |
| 9 long questions (5.6 to 6.3 seconds of speech) | 0.68 (0.66 to 0.72) | 0.68 (0.66 to 0.72) |
| 9 long finished statements | 0.70 | 1.50: the cost |

- **On the robot** (2026-12-18, a Mac voice through the Mac mini's speaker). Before the change, a 5-second sentence, a 1.1 second pause and a second sentence came as two lines. After it, the same clip came as one line of 7.9 seconds (`a line went on after 1.2s of quiet: kept as one line`) and got one answer, 5.0 seconds after its last word: 1.5 of quiet, 1.6 for Claude, 1.9 for the voice to make a short first sentence. Three short questions then ended after 0.70, 0.61 and 0.61 seconds of quiet, against 0.64, 0.73 and 0.64 for the same three before. Real family talk is unjudged.
- **Not while RMO dances along to music:** the singing is speech to the detector and would make every line long.
- **The log says** `a long line (5.5s of speech): waited 1.5s for more, and none came` each time the wait cost something, and `a line went on after 1.1s of quiet: kept as one line` each time it paid off (the same line as for an unfinished one). Numbers only. To judge it in real use: the share of accepted lines followed by `someone spoke while RMO was working on its answer` (14% before), against how often the first line appears.
- `tests/test_timers.py` (`LongLine`): how much quiet ends a long statement, a long question, a long line with no draft, one that sounds unfinished, one over music, and the short ones; and which of them a 1.1 second pause splits.

**RMO's name, a pause, and then the question is one line** (2026-12-09). "Armo." and a pause was a line of its own. Written down as just the name, that worked: RMO looked up silently and took the next line without the name (27 of 34 times in the logs). But the question then came as a second line, and when Whisper added a word ("The Armo."), the line went to Claude, which said "Hi there! Armo is here. Did you want something?" over the question. Now a draft that is only the name (`only_name`) counts as unfinished: RMO looks up as soon as it is written down, 0.3 seconds into the quiet, and the line stays open for 2 seconds, so the question is part of it. If nothing follows, it ends as the name alone, as before.

- **Mac voices, straight from file** (3 voices, 5 lines, nothing played): 14 of 15 came out as expected. The name, a pause of 1.3 or 1.5 seconds and a question was one line 8 times of 9, `on_name` was told 1.3 to 1.6 seconds after the clip began, the bare name ended after 2 seconds, and "Armo, what time is it?" still ended after 0.7. The one miss: Whisper wrote one voice's "Armo." as "Oh no." On the robot, through the mini's speaker, "Armo?", a pause of 1.5 seconds and a question came as one line and was answered 2.1 seconds after it ended.
- **Not done: a name with a stray word.** Counting "The Armo." as the name alone was tried and taken out after the outside review: "The armor." or "The ammo." said at the table would then open the follow-up time with no word from Claude on whether it was for RMO. Such a line goes to Claude as before.

**A line RMO looked up at isn't dropped** (2026-12-09). RMO looks up when it hears its name in a line's opening, but the gate goes by the whole line, written down separately. On the first day of that, RMO looked up 10 times and 4 of those lines were then dropped as having no name (7, 8, 9 and 32 words): either the whole line spelled the name some way `gate.py` doesn't know, or the short opening had the name only because Whisper wrote its hint into it. Dropped words aren't logged, so the log can't say which. Now, when a line's words lack the name and its opening (or its name-only draft) had it, that part is written down once more without the hint, and the line passes the gate if the name is there again (`Listener.name_began`). The log says which way it went, without words: `RMO's name was heard as a line began, but isn't in the line's words: without the hint it is still there` (or `isn't there`).

- **What it costs.** This loosens the gate: a line can now reach Claude though its words, as written down, have no name. Claude still stays quiet for a line that isn't for RMO. With Mac voices the opening had the name wrongly in none of 30 lines without it, with the hint.
- `tests/test_timers.py`: the turn carries the opening or name-only draft its name was heard in, and the second listen is without the hint (`HeadStart`); a line whose start had the name is sent whatever its words, and stays on the Mac without that (`InTheApp`).

All of the above was read once by GPT and Gemini (2026-12-09, with RMO's name and everything from this household replaced). Taken from it: the wider name-alone rule came out, and a draft still being written down when a murmur came no longer ends the turn early. Not taken: a turn too short for a draft (under 0.3 seconds of speech) gets no early sign; curly quotes around a line's end; a lock around a draft's two fields.

On a search turn, Claude starts the search 0.8 to 2.0 seconds into the request; the search and the answer's first sentence take another 2.4 to 4 seconds. Adding the search tool didn't slow normal turns: over 16 alternating normal questions each, Claude's first token came at a median of 0.71 seconds with the tool and 0.76 without. Search turns log `time to answer` as well as `time to first word`.

With Claude Haiku 5.5, Claude's part was about half as long, but its answers were looser (it said its camera could see the sun). Opus 5.5 took about 1.5 seconds and sometimes up to 3.

**Haiku was measured against Sonnet, and Sonnet stays** (2026-12-07). `scene_check.py` over the 53 scenes, twice, with the rule written down first: Haiku only if it failed no more checks than Sonnet's worse run and its typical first sentence came at least 0.3 seconds sooner. As the app sends its request, Haiku 5.5 thinks before every answer and was slower (2.30 seconds against 1.18 on two trial scenes), so it was run with `"thinking": {"type": "disabled"}`.

| | Failed checks, of 152 | First sentence: typical, slowest 1 in 10 |
| --- | --- | --- |
| Sonnet 5.5, as it is now | 0 | 0.92, 1.59 seconds |
| Sonnet 5.5, again | 3 | 0.96, 1.54 seconds |
| Haiku 5.5, thinking off | 6 | 0.93, 1.22 seconds |

Haiku was no sooner on a typical line (0.06 seconds, inside the noise); it only trimmed the slow ones. It answered three lines that weren't for RMO ("I need to leave by eight tomorrow for the dentist.", both times), stayed quiet for "Are you a robot?" once, and once didn't say it had no note of someone's favorite color. Sonnet's three misses were all on one garbled line.

**Turning Sonnet's thinking off was tried, and left out** (2026-12-07). Sonnet 5.5 decides for itself whether to think before it answers; `thinking: {"type": "between_tools"}` stops it. `scene_check.py` ran RMO's own `Brain` (its real prompt, tools and notes; no robot) over 53 short scenes, 76 lines in all, each with an answer code can check: a word that has to be there, staying quiet, a timer of the right length, a note saved, a move. Every scene was run as the app sends it now, the same again to see the noise, and with thinking off, taking turns scene by scene, twice over.

| | Failed checks, of 152 | First sentence: typical, slowest 1 in 10 | First word from Claude, typical |
| --- | --- | --- | --- |
| As it is now | 1 | 1.45, 1.77 seconds | 0.84 seconds |
| As it is now, again | 1 | 1.44, 1.84 seconds | 0.81 seconds |
| Thinking off | 4 | 1.65, 2.13 seconds | 1.56 seconds |

With thinking off the first sentence came later in 93 of 120 lines, by 0.26 seconds typically. And twice, for a line that wasn't for it ("I need to leave by eight tomorrow for the dentist."), RMO said its reasons for staying quiet out loud instead of staying quiet. As it is now, RMO thought before answering in 19 of 304 lines, almost all of them lines it had to judge as not meant for it, or searches: there is little thinking to remove. The one check that failed either way was a news answer with a number written in digits.

**The silence before the first word isn't played** (2026-12-07). The voice model starts each sentence with silence: a median 0.34 seconds over 160 first sentences, about 60 dB under the sentence's loudest part. The times in this section are stamped when playback starts, so they never counted it: people heard RMO's first word about 0.3 seconds later than the log said. Now a sentence the speaker has run out waiting for (the first of a reply, and the first after a search) plays from 0.04 seconds before its first sound (`LEAD_IN_S` and `SILENCE_DB` in `rmo_tts.py`). Later sentences and fixed lines keep their silence, which is part of RMO's pace between sentences.

- **On the saved audio**: the code leaves out a median 0.30 seconds (0.12 or more in 9 of 10, nothing in 2 of 160). What it leaves out holds under a ten-thousandth of the sentence's sound energy.
- **On the robot**, four questions with a Mac voice: 0.27, 0.41, 0.25 and 0.35 seconds of silence not played (`voice: not playing 0.27s of silence at the start` in the log).
- `tests/test_voice.py`: the silence is cut and a short lead-in kept; a sentence that starts at once, or softly, is played whole; a pause later in the sentence stays; a remade sentence is trimmed by its own silence. Five ways of breaking this on purpose each made a test fail. (The tests were rewritten with the voice later that day; these cases are still among them.)

**A more careful cut, after a second outside review** (2026-12-07, not yet heard on the robot). GPT, Gemini and Codex each read the change itself and each said the same thing: silence was "more than 40 dB under the loudest part", and the soft start of a word (an "h", an "s", a breath) can be that quiet next to a loud vowel. Nothing measured says a start was clipped, and nobody has judged it by ear, but on the saved audio the stretch between 50 and 40 dB under was about 0.11 seconds long, so something is there. `SILENCE_DB` is now -50: only what is within about 10 dB of the silence itself is cut. Over 80 freshly made first sentences that leaves out a median 0.18 seconds (nothing at all in 16), where -40 left out 0.25. To get the rest back, set it to -40 and listen to how sentences start. Two reviewers also showed that a first sound late in the slice left very little queued when playback began; if the next chunk were then slow, RMO would fall silent mid-sentence, and someone speaking in that gap is not taken as talking over it. The cut now always leaves 0.64 seconds queued (`MIN_QUEUED_S`).

This came out of an outside review (GPT and Gemini through `llm`, and Codex, each given the measurements and the code from scratch): two of them pointed out that "first word" was the moment audio was queued, not the moment a word was heard. Their other suggestions were checked against the data and left out: caching the reference clip (at most 0.09 seconds a try), a shorter first sentence (the first sentence ends about half a second after Claude's first word whatever its length, 8 thousandths of a second a word), checking faces and voices during the quiet (they take 0.05 seconds together), and starting Claude's request during the quiet (about 0.2 seconds, and it would send unfinished lines).

**The pitch guard's first second was measured, and left as it is** (2026-12-06; the read of the first second was taken out the next day, see "Which sentences play while they are made, rebuilt" above). About a third of first sentences are remade, at 0.6 seconds a try, so two changes were tried on first sentences from RMO's own log, each made four times (160 tries a run; the whole sentence's pitch is the truth, and 85 to 88% are on pitch):

| Rule | Good sentences turned away | Off-pitch let through | Wait for the first sound: typical, mean, slowest 1 in 10 |
| --- | --- | --- | --- |
| Today: read the first 1.28 seconds | 35 of 136, and 36 of 141 | 5 of 24, and 5 of 19 | 0.60, 0.86, 1.28 seconds |
| Read only the first 0.64 seconds | 69 of 136 | 5 of 24 | first try at 0.35 seconds, but 2.0 tries a sentence against 1.5 |
| Read again at 1.92 seconds if the first read is high or finds no pitch | 19 of 141 | 6 of 19 | 0.60, 0.83, 1.44 seconds |
| Judge a high first read on 0.32 to 1.28 seconds of the same slice | 34 of 141 | 5 of 19 | 0.60, 0.84, 1.22 seconds |

Most remakes are false alarms: RMO often opens a sentence high and settles (29 of the 35), or the pitch reader finds nothing in the first slice and answers 80 Hz (6). But a shorter slice misjudges more, and a second look costs 0.3 seconds each time and still turns good sentences away, so the mean barely moves and the slow turns get slower. The last row, suggested by outside reviewers, costs no extra wait and barely changes anything. None went in. The first second of a sentence doesn't say enough about the whole; a faster voice needs something other than a different read of it.

**No reflex apologies; fewer short sentences tried and left out** (2026-12-14). Two lines of the prompt were changed, each checked alone with `scene_check.py` against the prompt before it, with the conditions written down first. One is in; the other passed its first check, failed a second, and was taken out again.

*Apologies: in, not yet heard on the robot.* Kim, 2026-12-13: RMO says "sorry" too often and should be more direct. In the log from 2026-12-08 on, 48 of 766 replies said sorry, 37 of them in their first sentence, mostly "Oh, sorry!" to a correction, to being talked over, or to someone who had only changed their mind ("Actually, I meant Italy."). `profile.md` told it to: "give a quick, sweet apology ("Oh, sorry!")". That line is now "You are direct": say what is right and carry on, and keep "sorry" for really having bothered someone and for comforting someone who is sad. The trivia rule that said "say sorry" when told a question was asked before changed the same way (trivia isn't in the scene check, so that line was not run). Seven new scenes (a change of mind spoken over RMO, a correction, a joke told before, "that's not what I asked", "I didn't hear the last thing you said", being told wrongly that a week has eight days, a garbled line with its name) ran once with all 65 scenes and four more times alone. Kept if "sorry" came in at most 3 of the 35 replies, the fix in those replies was still right, and the other failed checks were no more than the old prompt's worse run plus two:

| | Prompt before | Prompt before, again | New line |
| --- | --- | --- | --- |
| Said sorry, of 35 replies in the seven scenes | 21 | 22 | 0 |
| The fix was right, of 35 | 35 | 34 | 35 |
| Sorry in any reply | 21 of 134 | 24 of 136 | 0 of 135 |
| Other failed steps, of 150 | 1 | 4 | 2 |

- That run had the short-sentence line below in both prompts. On the prompt as it loads, without that line, the seven scenes ran three more times: sorry in 0 of 21, the fix right in 21.
- Told that a week has eight days, RMO held to seven every time, before and after. To someone feeling bad at everything it still disagreed at once and comforted them (read, not checked by code).
- "Armo mixed that up", the new line's own example, came back in several replies, once where nothing was mixed up (the person had changed their mind). Not covered: a case where RMO really did bother someone and owes an apology.

*Short sentences: tried, left out.* A sentence of 25 characters or fewer is the one the voice gets wrong: in the same log, 146 of 1,306 judged sentences were off pitch on their first try and were remade at about 0.65 seconds a try, nearly all of them short. A one- or two-word line is joined to the next in code (`MIN_WORDS`); "Aww, thank you!" is not. The line tried gave Claude the reason ("your voice says a very short sentence badly: ... often comes out too high, or late") and asked for a reaction and what follows as one sentence with a comma, keeping the excited words. Its conditions: short sentences at least halved, failed checks no more than the old prompt's worse run plus two, replies with an exclamation mark above three quarters of the old share, a typical reply no more than three words longer, Claude's first sentence no more than 0.25 seconds later. 57 scenes, twice, and it met all five:

| | Old line | Old line, again | Line tried |
| --- | --- | --- | --- |
| Sentences of 25 characters or fewer | 67 of 378 | 71 of 383 | 14 of 261 |
| First sentences that short | 42 of 138 | 43 of 136 | 7 of 139 |
| Replies with an exclamation mark | 91% | 93% | 94% |
| Words in a typical reply | 20 | 20 | 20 |
| Sentences a reply | 2.7 | 2.8 | 1.9 |
| Failed checks, of 168 | 4 | 3 | 5 |
| First sentence from Claude, typical | 0.83 seconds | 0.84 | 0.87 |

But three of its five failures were answers to a line meant for someone else, on lines the old line stayed quiet for, and the apology run (which had the line in every prompt) showed the same lines again. So the 16 scenes with a line RMO should stay quiet for ran four more times, the line against the old one, with the rule set first: more than 3 points over the old line's rate of speaking out of turn, and the line comes out. Leaving aside the scene that fails every time under any prompt ("That was a pretty good answer..."):

| Spoke to a line meant for someone else | Old line | Line tried |
| --- | --- | --- |
| The first run | 2 of 64 | 3 of 32 |
| The apology run | | 3 of 48 |
| The stay-quiet run, which decided | 1 of 64 (1.6%) | 6 of 128 (4.7%) |
| "Turn the volume down a bit, I can't hear the movie.", all runs | 0 of 8 | 5 of 13 |

It was over by a hair, and the two halves of the 128 were the same prompt and gave 5 and 1, so the noise is as big as the difference. But nearly all of it is one line, the one about volume, and the likely reason is in the line tried: it told RMO its voice comes out "too high", and a remark about loudness then reads as being about RMO. The line was taken out as the rule said. The runs are `logs/scene_check/2026-12-13-2339-short.jsonl`, `2026-12-13-2349-sorry.jsonl`, `2026-12-13-2355-sorry.jsonl` and `2026-12-14-0000-quiet.jsonl`.

*The same line without the reason: tried once, left out.* Later on 2026-12-14 the line ran again with only the sentence about the voice taken out ("Your voice says a very short sentence badly: ... too high, or late"), against the prompt as it loads (old line, "You are direct"). The five conditions above, and two more set first: lines meant for someone else answered no more than 3 points more often over eight rounds of the stay-quiet scenes, and "sorry" in at most 1 of the 14 apology replies. All 65 scenes twice, then the 16 stay-quiet scenes six more times:

| | Old line | Old line, again | Reworded line |
| --- | --- | --- | --- |
| Sentences of 25 characters or fewer | 83 of 443 (19%) | 86 of 434 (20%) | 63 of 362 (17%) |
| First sentences that short | 46 of 164 | 46 of 165 | 37 of 168 |
| Replies with an exclamation mark | 92% | 88% | 94% |
| Words in a typical reply | 19 | 19 | 18 |
| Sentences a reply | 2.7 | 2.6 | 2.2 |
| Failed checks, of 196 | 2 | 3 | 6 |
| First sentence from Claude, typical | 0.74 seconds | 0.75 | 0.78 |
| Spoke to a line meant for someone else, eight rounds | 6 of 128 | 3 of 128 | 6 of 128 |
| Said sorry, of 14 apology replies | 0 | 0 | 0 |

It failed the first condition by a wide margin: short sentences went from about 19% to 17%, not to half. (It also had one failed check more than allowed.) So the reason was what did the work: told only to use a comma, Claude writes fewer sentences but keeps "Aww, thank you!" and "Armo knows this one." apart. And the reason is what made RMO answer the remark about volume. The line stays out, and a third wording was not tried.

Two things this run says about the one before it. The old line alone spoke out of turn in 6 of 128 and 3 of 128 here, against 1 of 64 the night before, so the 3 points that took the first wording out are within what the same prompt gives from run to run. The remark about volume is the part that holds up: the first wording answered it 5 times in 13, the old line 1 time in 24 over all runs, the reworded line 1 in 8. The runs are `logs/scene_check/2026-12-14-0959-reworded.jsonl` and `2026-12-14-0959-reworded-quiet.jsonl`.

What is left untried is doing it in code instead of in the prompt: `MIN_WORDS` already holds a one- or two-word line and voices it with the next sentence, and the same could be done for any sentence of `SHORT_CHARS` or fewer, which changes nothing Claude reads.

**Kept takes of short lines, and a "hmm" for a slow answer** (2026-12-14, loaded that day; neither heard on the robot). Two changes in code, none in what Claude reads.

*Kept takes* (`takes.py`, used by `RMOVoice.say`). Joining short sentences in code was left aside: the joined line would play with no pitch check. The log gave a better way. Of 805 short sentences RMO said from 2026-12-08 to 2026-12-14, 508 were word for word one it had said before ("Want the next one?" 69 times, "Yes, that is right!" 26, "Ooh, who said that one?" 24). So a short sentence's take that passed the pitch check, with its pitch inside 200 to 300 Hz (`KEEP_RANGE`, a little inside the guard's 190 to 320), is kept in `voice/takes/` and plays the next time the same words come up, with nothing made. A line keeps up to three takes and never plays the same one twice in a row. It gets its second and third when the speaker still has 1.5 seconds or more to play, so making them costs nobody a wait; with someone waiting, the one it has plays. The takes are on disk, so they are there after a restart, and are not played after a change of model, reference clip or voice settings. `RMO_TAKES=0` turns it off. Each take has its words beside it in a `.txt`: to be rid of one that sounds wrong, delete its files, or the whole folder, and RMO makes them again as it speaks.

Checked with the real voice and no speaker, the 30 short lines RMO says most, four times each with someone waiting:

| | Made anew | A kept take |
| --- | --- | --- |
| Times | 37 | 83 |
| Until the audio was ready, typical | 0.82 seconds | 0.001 |
| Slowest | 3.45 seconds | 0.002 |

All 30 lines had a kept take by their fourth time (25 after the first). Speech-to-text wrote 107 of the 120 down word for word; the other 13 were a name or an "Aww" spelled another way ("Aurene", "Oh, thank you"), the same for a take made anew as for a kept one, so takes are kept without a check of their words. What only an ear can say: whether a line RMO says often now sounds canned.

*The "hmm"* (`rmo_chat/hum.py`). In 132 of 765 turns Claude had written nothing 2 seconds after it was asked, and the first word then came typically 1.2 seconds later (0.63 for Claude, 0.57 for the voice), with only the antenna tremble meanwhile. Now RMO says "hmm" at 2 seconds, once: a clip of its own voice, one of three, never the same twice in a row. Only for a line with RMO's name: without it Claude often decides the line wasn't for RMO, and 54 of 295 such decisions took over 2.2 seconds, which would have been RMO humming at the family's talk. Not when RMO has been stopped or someone has just begun to make a sound. The hum is not part of the reply (Claude isn't told, and it isn't said again after an interruption), and the time to first word in the log still counts to the answer's first word, with `hummed at 2.00` beside it. `RMO_HUM_AFTER_S` changes the wait, and 0 turns it off; so does an empty `voice/hums/`.

The clips were made by `make_hums.py` and chosen by measurement, not by ear: 40 tries of "Hmm.", kept if speech-to-text wrote "hmm", the sound was 0.45 to 0.85 seconds long and the pitch read 200 to 300 Hz, then the three nearest 250 Hz. A hum comes out about half as loud as RMO's sentences, so a kept one is brought up to the quiet end of the voice (0.036). Every try is in `voice/candidates/hums/` to listen to; any `.wav` put in `voice/hums/` (one channel, 24 kHz) is a hum. Listen for: a hum that sounds like someone else, one too quiet or too loud beside the voice, the hum becoming a tic, and RMO stopping itself on its own hum (the log would say `stopped by a thinking sound` with nobody speaking).

**Claude's first word got slower around 2026-12-15, and it isn't RMO's code** (looked into on 2026-12-18). In the log, Claude's first word (less the face and voice checks) came at a typical 0.75 seconds through 2026-12-14, 1.0 on 2026-12-15, and 1.45 from 2026-12-16 on. The model, the effort setting and the cached prompt were the same throughout. Two things add up to it:

- **Claude thinking before it answers.** Sonnet decides that for itself, line by line, and the log shows it as output tokens beyond the words RMO said. A turn with 40 or more such tokens had its first word at 1.9 seconds, the rest at 0.7 (through 2026-12-14: 31 turns against 128), and the two numbers move together turn by turn (correlation 0.83 to 0.88). Claude thought on 19% of turns through 2026-12-14 (10% of lines with RMO's name, 31% of follow-ups), on 31% on 2026-12-15, and on 58% in the household trial of 2026-12-16 and 17 (78% of follow-ups), whose prompt asked it to judge every line. The trial is switched off. Since then there are 8 clean turns in the log, one with thinking: too few to say where it stands.
- **The turns without thinking are about 0.2 seconds slower too**, 0.9 against 0.7, on every day since 2026-12-15. That is on Anthropic's side: the code of 2026-12-14, which answered in 0.75 seconds then, took 0.91 to 1.13 seconds on 2026-12-18 from the same Mac.

Checked off the robot on 2026-12-18, each with its rule written first and one run: a `Brain` built as `app.py` builds it, on a copy of `memory/`, once from the code of 2026-12-14 (before `d08324e`) and once from main, taking turns on the same lines in the same minutes.

| | Code of 2026-12-14 | Main |
| --- | --- | --- |
| 30 short questions, one after another: request to first word | 0.91 seconds | 0.72 |
| 12 questions, each after 12 seconds idle | 1.11 | 0.94 |
| 61 lines from `scene_check.py`, 26 of them without RMO's name or said over it: Claude thought first | 3 | 4 |
| the same 61, without thinking: request to first word | 1.13 | 1.11 |
| Work on the Mac before the request is sent | 0.002 | 0.003 |

- **What this rules out:** the prompt changes of 2026-12-15 and 16 and the context added on 2026-12-17 (main is no slower and thinks no more often); a larger request (4,200 to 5,400 tokens outside the cache against 3,400, with no effect; the trial sent 1,000 and was slowest); the cache (19,116 tokens read on every turn within five minutes of the last); the reader thread that `d08324e` added; anything between a line being accepted and the request going out (2 to 7 thousandths of a second).
- **After an idle spell a request costs 0.2 seconds more**, and always did: the connection is closed after a few seconds unused, opening a new one takes 0.09 seconds (0.03 to connect, 0.06 for TLS), and Anthropic's first byte comes about 0.1 later than for a request sent right after another.
- **Nothing in the running app adds to it.** A Mac voice asked the robot 10 short questions while the same questions went to the `Brain` off the robot in the same minutes (09:50): first word at 1.25 seconds on the robot (0.94 to 3.82) and 1.27 off it (0.98 to 1.55).
- **Claude's side moves by itself.** The same arm off the robot went from 0.72 seconds at 09:17 to 1.1 at 09:30 and 1.27 at 09:50 with nothing changed here: as much as the whole difference between 2026-12-14 and now.
- **Not explained:** the code of 2026-12-14 was 0.17 to 0.19 seconds slower than main in two of the three runs.
- **The log now says when Claude thought:** `claude claude-sonnet-5-5: 5411 in (19116 cached), 124 out, stop=end_turn, thought first`. Nothing was changed to stop it thinking: turning that off was tried on 2026-12-07 (above) and made the first word later and the answers worse.

**One try at a line** (2026-12-18). Whisper, left to itself, tries a line that fails its own checks again, up to five more times, guessing more loosely each time. The listener now gives it one try each time it writes a line down, and that try may write only so much for the length of the sound (`_write_down` in `rmo_chat/listen.py`).

- **What the log showed** (2026-12-12 to 18). Of 10,092 lines written down, 1,875 were tried again and 1,520 went all the way to the sixth try, 1,267 of them during a nap. They were short (0.7 seconds of speech, typical) and either faint or said over RMO, which the mic chip mangles even when it is loud. On 2026-12-16 and 17, 60 of 1,691 drafts took 1.5 seconds or more (8.1 at worst), and 59 of the 60 had been tried again. The listener's own second looks (without the hint, the name check) each started the six tries over.
- **What the tries bought.** About 17 of those 1,875 lines went anywhere but "not sent" or a nap. Two were lines with RMO's name that came out of the sixth try and read like made-up ones.
- **Who waited.** All of it runs on the app's one thread, so a finished line waits behind it. Of 506 answered lines, 11 waited more than 2.2 seconds for their words, 7 of them because of the tries. The worst came after someone interrupted RMO: 6 to 9 seconds of silence, then "Armo did not catch that one."
- **The rule, written before the one run:** one try goes on only if, against six tries on the same clips, RMO's name is caught at most 3 times fewer near and at most 3 fewer from far, no more names are made up, the share of words out of the near clips is at most 0.03 lower, no clip takes 1.5 seconds or more, and "Armo, wake up." is taken as the wake command at most once fewer. Six tries had to be that slow on at least 20 clips, or the clips don't show the trouble. Plain one try, unless it fails only on time and the capped one passes everything.
- **The run.** 11 Mac voices to files, nothing played: lines to RMO near and from far, short lines with and without the name, lines to someone else at three faint levels, lines with their start cut off (said over RMO) and lines stopped in the middle of a word (a draft or an opening). 660 clips, 527 of them a line to the listener's own detector. Rooms and levels were set in a pilot with two voices and lines of its own.

| | Six tries | One try | One try, capped |
| --- | --- | --- | --- |
| Name caught, near (of 82) | 75 | 75 | 75 |
| Name caught, from far (of 78) | 64 | 66 | 66 |
| Names made up (of 288 not for RMO) | 3 | 1 | 1 |
| Share of words out of the near clips | 0.967 | 0.967 | 0.967 |
| "Armo, wake up." taken as the wake command (of 20) | 19 | 19 | 19 |
| Clips at 1.5 seconds or more | 101 | 2 | 0 |
| Slowest clip, seconds | 8.25 | 2.61 | 1.35 |
| All 527 clips, seconds | 452 | 197 | 188 |

- **So the capped one, by the rule.** Plain one try failed on time alone: two lines stopped in the middle of a word set Whisper repeating itself, 2.3 and 2.6 seconds. The cap is 18 tokens for each second of sound and 16 more, three times what `too_many_words` allows in words, and never more than Whisper's own 224. No line said to RMO came out with different words with it.
- **The built listener, on fresh clips** (new lines and noise, 266 lines): name caught in 41 of 41 near and 39 of 40 from far, none made up in 145, 0.976 of the words out of the near clips, the wake phrase taken 19 times of 20, the slowest clip 0.86 seconds.
- **What else changed.** A try counts as failed by its score or its repeats alone (`Written.failed`). The log's marks no longer have `loosened`. Every finished line now has its time in the log: `speech-to-text was done during the quiet wait (0.31s)` as before, or `speech-to-text was done after the line ended (0.30s)`. A draft or an opening that kept the thread a second or more says so: `a draft took 1.25s to write down`.
- **What it doesn't show.** Mac voices in rooms made by a program are not the family, and a line said over RMO was only imitated by cutting its start off. The second listen in `rmo_chat/hearing.py` and its laugh rule now see a first try's words where they saw a sixth try's; its tests pass, and it has not been judged in the room either way. The rule, the rows and the scripts are in `logs/retry_check_2026-12-18/`.
- **Not yet on the robot.** To judge it there: no `speech-to-text was done ...` line of 1.5 seconds or more, no `a draft took` line much over a second, and `heard (name)` lines no rarer than before.

### How it starts

The daemon runs every app in one shared Python environment (`apps_venv`). RMO's voice needs packages that would change what the other apps there run on (torch, transformers, a newer huggingface-hub), so RMO keeps its own environment (`.venv`), and the daemon gets a launcher:

- `launcher/` is a Reachy Mini app named `rmo` that depends only on `reachy-mini`, which `apps_venv` already has. When the daemon starts it, it replaces itself with `.venv/bin/python -m rmo_chat`, in the same process, so the daemon's stop button and log capture still work.
- It's installed in editable mode, so it can find `.venv`. If `personalities/` moves, install it again:

  ```bash
  uv pip install --python "$HOME/Library/Application Support/com.pollen-robotics.reachy-mini/apps_venv/bin/python" -e launcher
  ```

- `rmo` is the startup app. The daemon starts it after the first wake-up following a power-up (or a daemon restart). Later, touching an antenna while no app is running starts it again, and the Reachy Mini Control app can start it any time.

- The Control app shows RMO with a card (title, 🤖, description) from `~/Library/Application Support/com.pollen-robotics.reachy-mini/.app_metadata/rmo.json`. Apps installed from Hugging Face get theirs automatically; RMO's is a copy of `launcher/app_card.json`, marked private and local. If RMO ever shows up by name only, copy it back:

  ```bash
  cp launcher/app_card.json "$HOME/Library/Application Support/com.pollen-robotics.reachy-mini/.app_metadata/rmo.json"
  ```

To go back to Pollen's conversation app at startup:

```bash
curl -X PUT localhost:8000/api/apps/startup-app -H 'Content-Type: application/json' -d '{"startup_app":"reachy_mini_conversation_app"}'
```

### Running it by hand

With the daemon running and no other app using the robot:

```bash
.venv/bin/python -m rmo_chat
```

Logs go to the terminal (or the daemon's log) and to `logs/rmo.log` (gitignored).

### Settings

RMO has no settings page, so the Control app keeps its own menu while RMO runs. To change something, change the code or `personalities/.env`, then stop and start RMO in the Control app.

- **Personality:** `profile.md`.
- **Accent and robot effect:** `ACCENT` and `ROBOT_FX` in `rmo_tts.py` (the tuned voice is `lr` and `0.4`).
- **Volume:** the robot's own setting, kept by the daemon: `curl -X POST localhost:8000/api/volume/set -H 'Content-Type: application/json' -d '{"volume": 80}'`.

Claude credentials come from `ant auth login` (or set `ANTHROPIC_API_KEY`). Other options go in `personalities/.env`:

```
RMO_MODEL=claude-sonnet-5-5   # or claude-haiku-5-5 (faster), claude-opus-5-5
RMO_EFFORT=low
RMO_CITY=...                  # optional: RMO's home town, for the weather and local results
RMO_REGION=...                # optional: its state or region
RMO_LAT=...                   # optional, with RMO_LON: where home is on the map, for the forecast
RMO_LON=...                   #   (see "The weather at home"); three decimals is plenty
RMO_SEARCH_TOOL=web_search_20250305
RMO_TRIVIA_MODEL=claude-opus-5-5   # the model that writes trivia questions (see "Trivia")
RMO_TRIVIA_EFFORT=high
RMO_DANCE_EARLIER_S=0         # dancing to music: 0.05 if RMO nods a little late, -0.05 if early (see "Dancing along")
RMO_EAR_MODEL=gpt-6.3-astra   # the model that says what a sound was; it needs OPENAI_API_KEY (see "Hearing sounds")
RMO_GENTLE_MOTION=1           # smaller gestures (see "Expression and movement teaching")
RMO_EXPRESSION=1              # RMO's gestures leave a passing mood in its pose and its next line
RMO_IMITATION=1               # movement teaching by voice; needs RMO_GENTLE_MOTION=1
RMO_IMITATION_REPLAY=nod,shake,tilt   # which head movements a taught move may replay
RMO_CLOSE_TONE=0              # no tone when the time for a follow-up runs out (see "What the antennas say")
```

### Expression and movement teaching

Both were built inside the household trial (`RMO_SOCIAL=1`, see `phase1b/` and `phase1b1/`) and went off with it on
2026-12-17, when the trial was rolled back: in the trial Claude gets no notes, diary, messages or history and RMO's
questions are removed, and the family found RMO had gone quiet. Since that day each has its own switch and works on
the normal profile, with RMO's memory and its questions as they were.

**Expression** (`RMO_EXPRESSION=1`, `expression.py`). Each gesture tag Claude picks for a line (`[happy]`, `[curious]`,
`[sad]` and twelve more) has an energy and a warmth. `Mood` blends the last few and fades by itself: to about a third
in 14 seconds, gone after a minute. While it lasts, `motion.py` shades the idle and speaking poses with it (a higher
head and a wider swing with more energy, a slow sideways tilt with more warmth), and the line beside the next message
tells Claude how its last line felt ("a little lively and warm") and that it is never to be saved as a note. It comes
from RMO's own gestures only, never from what a person said or looked like. It ends when someone talks over RMO, when
RMO is told its answer wasn't for it, and with a nap. In the trial the trial holds the same `Mood` and adds its own
limits.

**Movement teaching** (`RMO_IMITATION=1`, with gentle motion on: `imitation.py`, `voice_lessons.py`,
`movement_cues.py`, and the Movement Studio in `teach.py`). "Armo, copy me" starts a lesson; a move can be saved
under a name, replayed, and tied to a cue ("when I say ...", "when you tell a joke", "when you see Kim"). Lesson words
stay on this Mac. While a move is tied to jokes, Claude is asked to mark a joke's punchline with `[joke]`. Saved moves
and cues are in `~/.rmo-lessons`.

Still only in the trial: the conversation continuity and gesture refinement of Phase 1B.1 (`RMO_PHASE_1B1=1`), and
the personality pilot.

### What RMO is into lately

RMO's favorites (`memory/self.md`) are decided once and stay. Beside them it keeps a few likes it picked up itself
(`likes.py`, `memory/likes.md`), which turn over. A like starts when RMO itself picked, made up or tried something in
a conversation and enjoyed it: Claude ends that reply with `[like: ...]`. The likes go with each message, under
"Lately you like", with how long ago RMO noticed each, and RMO may go by one when a choice is its own ("you pick").
It is told never to bring one up by itself or press anyone to do it.

- At most 6 at a time; a new one past that takes the place of the oldest.
- A like fades 14 days after RMO noticed it.
- On a later day RMO may keep one for good, `[keep like: ...]`: it moves in with the favorites. The same day it can't.
- `[drop like: ...]` lets one go.
- "Not you" takes back what a reply changed, like any other memory tag. The household trial changes no likes.

Why this and no more: in the studies of 2026-12-15 and 16 (`PROVISIONAL_RESULTS.md`,
`personality_pilot/comparison/RESULTS.md`) likes RMO could add and keep changed what it later chose in 21 of 22
comparisons, and it kept nearly everything it did twice, hence the cap, the fading and the later day. Separate
"intentions" made RMO nag and ask the wrong person about someone else's news, and RMO starting activities by itself
pressed people; neither was built.

One example with the real model, off the robot, written before it was run and run once (2026-12-17): asked to pick on
day two, RMO chose an animal guessing game and noticed it as a like; it went along with a riddle when asked for one
instead, and its favorite color stayed orange; three days later, started fresh with no earlier conversation, it
picked the animal guessing game again. It did not keep the like for good (it tried to notice it a second time, which
changes nothing), and on day one it made up a story's ending without noticing a like. No like was mentioned in the
five replies where nobody had left a choice to it.

### Earlier today

Of what was said to it and by it, RMO has the last 12 exchanges word for word (`HISTORY_TURNS`), reloaded from today's
file after a restart, and its diary for the seven days before. Until 2026-12-17 the rest of today was out of its
reach until the next morning's diary entry: asked in the evening about the afternoon, it had nothing.

Now a thread of its own (`Earlier` in `diary.py`, like the diarist) keeps up to 8 lines about today's earlier talk in
`memory/days/<day>.earlier.json`. Every 6 exchanges it makes the lines again from the lines so far and the exchanges
that have gone by, all but the day's last 6, with one request to Claude under the diary's own rules for what is left
out. The lines go beside each message as "Earlier today". Nothing about it waits on a reply. The file goes with its
day; the diary is written from the day's own file as before. The household trial keeps none.

When someone asks about something that is in none of the three, RMO is told not to guess and not to say it never
happened, but to say the same thing every time: "Armo doesn't remember that one. Can you remind Armo?"

Tried once on a copy of the memory folder, off the robot (2026-12-17, 29 exchanges that day): three requests left
eight lines covering the first 18 exchanges, each with its time ("Around 9:21 PM, someone asked if Armo dreamed during
its nap..."). Asked what was talked about earlier, the copy answered from the evening; asked about something never
said, it gave the line above.

### Thinking back

"Can you remind Armo?" alone was a dead end: told again, RMO still hadn't remembered anything. But today's talk isn't
gone when it leaves the history. The day's file holds every exchange RMO answered, word for word, until the diary is
written the next morning. So when a question about today isn't answered by what RMO can see, Claude writes
`[think back]` and nothing else (`THINK_MARKER` in `brain.py`, like `[look]`). RMO says "Hmm, let Armo think back." or
"Armo is thinking back, one moment!" (ready-made lines, so there is no silence), and Claude is asked again with the
day's file beside the message: the newest 200 exchanges, as many of the newest as fit 60,000 characters. Once per
message. Whether to think back is Claude's own call; nothing on the Mac decides it. Only then, if it isn't there
either, comes "Armo doesn't remember that one. Can you remind Armo?"

It reaches today only (a day runs until four in the morning). For a day before today the diary's lines are all there
is, as before: they go with every message, and RMO answers from them without thinking back. The household trial has
no thinking back.

Tried once with the real model on a copy of the memory folder (2026-12-17, 30 exchanges that day, questions written
first). Asked what exactly it had said about a mattress that afternoon, it thought back and answered from the
exchange itself; the first words (the ready-made line) came after 1.4 s and the answer was written after 3.0 s.
"What is eight plus seven?" and "What did we talk about last Sunday?" were answered without thinking back, the second
from the diary. Asked about a dentist nobody had mentioned, it thought back and then said it didn't remember.

On the robot it failed twice before it worked. Asked the mattress question aloud, RMO said it remembered nothing
about a mattress and asked to be reminded, without thinking back. Two things in what it was told worked against it:

- its rules gave the "doesn't remember" line first and thinking back after it; they now give thinking back first, and
  that line only for when it still isn't there;
- the heading over the "Earlier today" lines said "it is all you remember of it". The lines written on the robot
  happened to leave the mattress out, so RMO took them at their word. The heading now says they leave most of the day
  out and that thinking back brings the rest.

A brain built as the app builds it, on a copy of the memory folder, thought back 2 of 3 times with the old heading
and 6 of 6 with the new one. On the robot, the third time of asking (00:03 on 2026-12-18): "Hmm, let Armo think
back." 3.5 s after the question, then the answer from the afternoon's exchange. Whether to think back stays
Claude's call, so it can still choose not to.

## Files

- `profile.md`: the personality. RMO's app reads it directly. Pollen's conversation app reads its own copy from `~/Library/Application Support/reachy_mini/conversation_app/user_personalities/rmo/profile.md`.
- `rmo_tts.py`: RMO's voice as a library, used by the app and by `sohee_voice.py`. Sentences are made in chunks so the app can cancel one when RMO is interrupted; the audio is the same as making it in one pass.
- `rmo_chat/`: the conversation app. `app.py` runs the loop; `listen.py` hears turns on its own thread and stops RMO when someone talks over it; `gate.py` decides on the Mac what reaches Claude, and spots the nap phrases; `brain.py` talks to Claude; `numbers.py` writes numbers out as words for the voice; `memory.py` keeps RMO's notes about the family; `timers.py` keeps its timers and reminders and builds the line it says when one is due; `riddles.py` reads the riddle bank, picks the next one of each kind and keeps what was told; `trivia.py` has trivia questions written by a stronger model on a thread of its own and keeps what was asked; `weather.py` reads the forecast for home; `camera.py` reads the camera, lets it slow down in dim light and takes one picture when RMO is asked to look; `faces.py` knows the faces RMO was asked to learn, `voices.py` the voices, and `people.py` keeps the file they are in; `motion.py` moves the head and antennas; `moves.py` lists the tags and the recordings each one plays; `sounds.py` reads the clips a reply can ask for and makes each ready to play; `robot_audio.py` keeps the robot's mic and speaker open for the whole session (restarting them sends sound to the Mac's speakers) and can empty the speaker at once.
- `rmo_chat/again.py`: keeps the sound of a line RMO asked to hear again, in `logs/say_again/` (see "The sound of a line RMO asks to hear again"). Gitignored with the rest of `logs/`.
- `rmo_chat/close_tone.py`: the two soft notes RMO plays when a line needs its name again (see "What the antennas say").
- `rmo_chat/ear.py`: what a sound in the room was, when RMO is asked by name (see "Hearing sounds").
- `rmo_chat/beat.py` and `rmo_chat/dance.py`: the beat of music in the room, and the dance to it (see "Dancing along").
- `sounds/`: the clips RMO plays, one `.wav` per sound (see "Sounds").
- `make_sounds.py`: makes those clips, from a description or from a few tones in code.
- `trivia_check.py`: tries RMO's trivia instructions against Claude over short scenes (see "Trivia").
- `riddles.json`: the riddles and brain teasers RMO tells, with their answers (see "Riddles and brain teasers"). Reading it spoils them.
- `memory/riddles.json`: the numbers of the riddles RMO has told. Gitignored.
- `memory/trivia.json`: per trivia topic, what the players asked for, the questions that are ready and those asked (see "Trivia"). Reading it spoils the ready ones. Gitignored.
- `memory/words.md`: the family's own words, written by hand and added to by RMO (see "Household words"). Gitignored.
- `memory/daily.json`: the question RMO asks one person once a day, written by hand, and the day it last asked (see "A question once a day"). Gitignored.
- `memory/notes.md`: what RMO remembers (see "Memory"). Gitignored; it appears when the first note is saved.
- `memory/timers.json`: the timers and reminders that are waiting (see "Timers and reminders"). Gitignored too.
- `rmo_chat/messages.py`: the messages the family leaves for RMO to pass on, and the command that leaves one (see "Messages to pass on").
- `memory/messages.json`: those messages, waiting and said, each with who it is from. Gitignored too.
- `memory/people.json`: one record per person RMO was asked to learn, with a few signatures of their face (see "Faces") and of their voice (see "Voices"). Gitignored too.
- `camera_dim.c`: the small program that tells the camera it may slow down in dim light (see "Seeing"). The built `camera_dim` beside it is not in git.
- `tests/`: checks that need no robot, for the moves (see "Moving"), for the sounds (see "Sounds"), for the name gate and nap phrases, for the memory, for the timers and reminders, for the riddles, for trivia, for the forecast and cut-off replies, for seeing, for faces, for voices, and for the voice check's scoring.
- `launcher/`: the app the daemon sees, and its Control app card, `app_card.json` (see "How it starts").
- `voice_check.py`: reads real voices at the robot's mic and reports how well RMO's name and phrases are caught (see "Checking real voices").
- `voice_who.py`: measures how well RMO tells voices apart, from folders of recordings (see "Voices").
- `scene_check.py`: tries a change to what RMO sends Claude (a setting, a model) against today's request, over 65 short scenes whose answers code can check, and reports failed checks and the time to the first sentence each way (see "Time to first word"). `.venv/bin/python scene_check.py --change '{"model": "claude-haiku-5-5"}'`; every request is a real one.
- `sohee_voice.py`: the voice test bench. `--rmo` applies the chosen voice; other options try alternatives (`--list` and `--help` show them).
- `voice/reference.wav` and `voice/reference.txt`: the clip the voice is cloned from, and its transcript.
- `accent.py` and `lr_words.py`: the Korean-letter respelling for the L/R accent. Every word in `lr_words.py` passed a check that the voice still says it clearly.
- `effects.py`: the robot effect (whole clips, or chunk by chunk while a sentence plays), plus a digital-roughness effect that was rejected as harsh.
- `audio.py`: playback on the Mac's speakers or the robot's speaker.
- `rmo_voice.py`: an earlier test of OpenAI's speech voices. They ignored the accent request.

## Why not Pollen's conversation app

It speaks through Pollen's hosted Qwen3-TTS service, which always sets the language to English. That erases Sohee's accent, and the service has no setting to change it. So RMO has its own app, running Qwen3-TTS on this Mac.

## Setup

The Python environment installs with `uv sync`. The first run downloads two Qwen3-TTS models from Hugging Face: the CustomVoice model (about 4 GB; Sohee, for making sample clips) and the 6-bit copy of the Base model (2.5 GB; for cloning). The app also uses Whisper large-v3-turbo (about 1.6 GB) and, for faces, SFace (37 MB); without SFace RMO runs but knows nobody by sight. `make_sounds.py` downloads Stable Audio 3 small SFX (3.5 GB) the first time it makes a sound from a description; RMO itself only needs the clips in `sounds/`.

`rmo_voice.py` needs an OpenAI key in `personalities/.env` (gitignored):

```
OPENAI_API_KEY=sk-...
```

`sohee_voice.py` saves clips to `voice_samples/` (gitignored) and reuses them, so replays are instant. The app doesn't save what it says.
