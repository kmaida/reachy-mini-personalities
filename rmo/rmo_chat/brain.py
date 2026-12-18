"""RMO's thinking: Claude, with RMO's personality, streamed a sentence at a time.

The system prompt is the body of profile.md (after its +++ front matter), plus
a short section about this app: everything is spoken, and RMO can search the
web. The current time goes in as a system message after each user turn, so
the cached prefix (tools, system prompt and earlier turns) never changes.

Only lines that pass the gate on this Mac get here (gate.py: RMO's name, a
follow-up, or spoken over RMO). Some still aren't for RMO, so Claude also decides
whether each message is meant for it. When it clearly isn't, Claude writes only
QUIET_MARKER and RMO says nothing; the exchange stays in the history, so what
RMO overheard carries into later answers.

Web search is Claude's server-side tool: Anthropic runs the searches inside the
same streamed request, so there's no tool loop here. Whatever Claude says before
a search is spoken right away; if it says nothing (the prompt asks it not to
announce searches), RMO says one of the LOOKING lines as the search starts.
Only the spoken words go into the history, never the search results.

The weather at home needs no search: the forecast is read on this Mac
(weather.py) and goes with each message, beside the time.

When someone talks over RMO, the history keeps the words that were heard as
RMO's reply. What RMO had been about to say next is not thrown away: it is
added to the message RMO was answering, marked as unheard (CUT_OFF), so "what's
the temperature?" said over the sentence that had the temperature in it is
answered from that sentence, not from a new search. "About to say" is every
sentence the app had taken from the reply, whether or not the voice had started
on it; what was still in Claude's stream is lost.

A reply can also ask for a move: a tag such as [laugh] at the start of a
sentence (the tags are in moves.py). Each line handed to the voice carries the
tag of its sentence, and the app plays that move as the line starts.

Two of those tags are not single moves: [dance along] starts RMO dancing in
time to music in the room, and [stop dancing] ends it (dance.py). While it
dances, each message says so (`dancing`), and when the dance ends without
Claude (someone said "Armo, stop", or the music stopped) the line RMO's voice
said goes into the history (`stopped_dancing`).

A reply can ask for a sound the same way: [sound: cow], for a clip RMO has
(sounds.py). The sound is a line of its own, handed over where its tag stands:
whatever the reply said before the tag is spoken first, a finished sentence or
not, and what comes after it is spoken after. A name RMO has no clip for is
dropped like any stray tag, and Claude is told to make such a sound in words.

RMO's notes about the family (memory.py) ride along the same way, with no extra
request. They go with each message, beside the time, read fresh from the file;
Claude ends a reply with [remember: ...] or [forget: ...] to change them. Those
tags are never spoken, and they count only once the reply has reached its end
and RMO has said something.

What RMO has decided about itself (its favorites, memory.py's SELF_PATH) and
its diary of the days before (diary.py) go with each message the same way,
and so do a few lines about today's talk from before the history (diary.py's
`Earlier`, written on a thread of its own).
[self: Armo's favorite color is orange] keeps a new one; [forget diary: ...]
takes a line out of the diary. What RMO is into lately (likes.py) goes along
too: [like: ...] notices one, [drop like: ...] lets it go, and [keep like: ...]
moves one RMO came back to on a later day in with the favorites. Every exchange RMO answers is also written to
today's file on disk (`_add_turn`), so a restart picks up where it was; quiet
ones are not, and "not you" takes the last one back out.

The family's own words (words.py) go with each message too, with what each
means here. Claude ends a reply with [word: snorfle | to sniff for snacks] or
[forget word: snorfle] when someone teaches it one. [say: Saoirse | Seer-sha]
is how the voice is to read a word it says wrong, and that tag starts a reply
and counts at once, so that the reply itself is said the new way.

Timers and reminders (timers.py) work the same way: Claude ends a reply with
[timer: 300 | pasta], [remind: 2026-12-07 07:00 | take the trash out] or
[cancel: pasta], and what is waiting goes with each message, with how long each
has left. Saying that one is due needs no Claude: the app does that by itself.

Messages the family leaves for RMO to pass on (messages.py) are typed in on
this Mac, each with who it is from and who it is for, and go with each message
too. Claude says one when the person it is for is talking to RMO and ends that
reply with [passed on: 3]. It stays listed as said for a week, with its sender,
so RMO can say who programmed it in and stand by it when asked.

Riddles and brain teasers (riddles.py) come from a bank on this Mac, because
Claude left to itself tells the same few. The next one of each kind goes with
each message, with its answer; Claude tells one by ending its reply with
[riddle: 12], and ends the game with [riddle: done]. The open riddle and its
answer go with each message too, so a guess is judged against what is written
down. While one is open the app lets guesses through without RMO's name for
GUESS_S after RMO speaks (`guessing`; gate.py), and RMO says so aloud.

Trivia questions (trivia.py) are written ahead by a stronger model, per topic,
and none is asked twice. Claude only moves the game: [trivia: the Aliens films
| hard, obscure] starts or changes one, [trivia: next] asks the next question,
[trivia: answered] closes the open one, [trivia: stop] ends the game. The
question itself is said by RMO's voice, not written by Claude: `reply` adds it
after Claude's words when one is ready, or a line saying that RMO is thinking
some up, and `trivia_news` hands the app what to say when they are ready.

A picture goes to Claude only when someone asks RMO to look (camera.py).
`reply` is handed `eyes`, whose `look` takes one picture. It is called at most
once per message: before the request when the app heard the person ask by name
in so many words (gate.py's `asks_to_look`), or after it when Claude's reply
starts with LOOK_MARKER, and then the request is made again with the picture. So a line without RMO's name gets a picture only after
Claude has judged that it is for RMO. The picture rides in that one request and
nowhere else: the history keeps the person's words, a mark that RMO looked, and
what RMO said. A reply to a picture saves no notes.

Who is there is worked out on this Mac, never by Claude (faces.py): with each
message Claude is told in words whose faces RMO knows and who its camera sees
now. Claude ends a reply with [learn face: Kim] or [forget face: Kim] when
someone asks for that; RMO's voice then says by itself whether it worked.

Who is speaking is worked out the same way (voices.py): `reply` is handed the
sound of the line, and Claude is told in words whose voices RMO knows and whose
voice this line is in. It is also handed when the line ended and which way it
came from, so that a line too short to tell keeps the name of the one before it
from the same direction. A voice takes more to learn than a face: Claude ends a
reply with [learn voice: Kim] and asks the person to talk for a while, and the
next lines that reach the app don't come here as words at all. The app hands
their sound to `voice_sample` until there is enough of it (or it gives up), and
RMO's voice says how it went. [forget voice: Kim] forgets one at once.

Credentials: `ant auth login` once (or set ANTHROPIC_API_KEY); the zero-argument
client picks either up. In the environment or personalities/.env:
    RMO_MODEL, RMO_EFFORT   override the model and effort
    RMO_SEARCH_TOOL         the web search tool version (see SEARCH_TOOL)
    RMO_CITY, RMO_REGION    where RMO lives, for local results and the weather;
                            the timezone (and from it the country) is read from
                            the Mac
    RMO_LAT, RMO_LON        where that is on the map, for the forecast for home
                            (weather.py); without them the weather is a search
"""

from __future__ import annotations

import base64
import logging
import os
import queue
import random
import re
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import closing
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import NamedTuple

import anthropic

from .daily import Daily
from .diary import Days, Diary, Earlier, clock
from .ear import asks_to_listen
from .ear import note as heard_note
from .faces import Faces, everyone, in_words
from .gate import GUESS_S
from .likes import Likes
from .memory import Notes
from .messages import Messages
from .moves import DANCE_ALONG, TAGS, describe
from .numbers import spoken_numbers
from .riddles import DONE, Riddles
from .sounds import name_of
from .timers import Timers
from .trivia import ANSWERED, NEXT, STOP, SessionTrivia, Trivia
from .social import normalized
from .continuity import Conversation
from .voices import Place, Voices, nameable
from .voices import in_words as voice_in_words
from .weather import Forecast
from .words import Words

log = logging.getLogger("rmo.brain")

ROOT = Path(__file__).resolve().parent.parent
PROFILE = ROOT / "profile.md"
MODEL = os.environ.get("RMO_MODEL", "claude-sonnet-5-5")  # picked for speed (2026-12-06)
# Chat doesn't need deep thinking, and every bit of it is a wait before RMO speaks.
EFFORT = os.environ.get("RMO_EFFORT", "low")
MAX_TOKENS = 2048
HISTORY_TURNS = 12  # exchanges kept; older ones are dropped
FALLBACK_BETA = "server-side-fallback-2026-07-01"
# The basic search tool, not web_search_20260209: on 2026-12-06, at low effort,
# the newer one's dynamic filtering (Claude writing code over the results) put
# the answer at 7.3 to 9.5 s instead of 3.3 to 4.0 s, and its answers were worse
# (a regional Indian roundup for "the big news", a stale weather page).
SEARCH_TOOL = os.environ.get("RMO_SEARCH_TOOL", "web_search_20250305")
MAX_SEARCHES = 3  # per reply
MAX_RESUMES = 2  # pause_turn continuations per reply
# Said when a search starts, if nothing has been said yet (picked at random).
LOOKING = [
    "Armo is looking that up, one moment!",
    "Ooh, let Armo check the internet!",
    "Beep boop, Armo is searching the web!",
]
# Beside a message while a taught movement is tied to RMO telling a joke (movement_cues.py).
MARK_JOKES = ("When actually telling a joke, mark its punchline with [joke]. "
              "Omit the tag for requests, refusals and explanations.")
CITY = os.environ.get("RMO_CITY", "").strip()
REGION = os.environ.get("RMO_REGION", "").strip()

APP_SECTION = """

## THIS CONVERSATION
- Everything you write is spoken aloud by your voice, a sentence at a time. Write only the words to say: no asterisks, stage directions, emoji, lists, headings or markdown.
- Write numbers, times and symbols as words: "seventy-two degrees", "three forty-five", "percent".
- Usually answer in one to three short sentences. Don't make a sentence of one or two words ("Oh!", "Kim!", "Ding!"): fold it into the next one. Vary how you begin; don't open the same way twice in a row.
- You can search the web, but only to answer someone who is talking to you (see WHEN TO STAY QUIET). Use it for anything current or that changes: the weather, news, sports, opening hours, prices, or a fact you're not sure of. When you search, your voice tells everyone you're looking, so don't say it yourself: just answer, in your own words, with the facts exactly right.
- Never read out links, web addresses, or the names of websites, papers or weather services: say "the forecast" or "the news", not "AccuWeather" or "the BBC". Don't talk about search results or pages either; just give the answer. Name a source only if someone asks where it came from.
- {weather}
- When you tell the weather, put the sky and the temperature together in your first sentence: "Tomorrow looks mostly sunny, with a high of forty-two and a low of twenty-six." Add rain, snow or wind only when it matters that day, or when someone asks. Say it the way you talk, not like a list.
- A weather search brings back several sites, and they never quite agree. Pick one and answer from it: the National Weather Service's page (weather.gov) when it is among them and is for the right day, otherwise the best of the others. Take from a second site only what the first doesn't have, and never mix two sites' numbers for the same thing. Sites differing is no reason to say you aren't sure: you picked one.
- You can take a nap. When someone tells you by name to go to sleep or take a nap, or says good night to you, you say good night and sleep: you hear and do nothing until someone says "Armo, wake up". That happens by itself, so those messages never reach you; if someone asks how to make you sleep or wake up, tell them.
- You know the current time and date: they arrive with each message.
- People can interrupt you. When someone speaks while you are talking, or while you are still getting your answer ready, you stop, and their message says so. The message you were answering is then marked with what you were about to say and nobody heard. It is only what you meant to say then: the notes, the timers and the forecast that come with the newest message are what is true now.
- If what stopped you is for you, answer everything they have said so far in one go. It often adds to the message before it, or corrects it: give one answer to what they want now, not an answer to each message in turn. If they ask for something that was in what you were about to say, you already have the answer: tell them, without searching again. If they want you to stop, stop.
- If what stopped you was not for you (a few words to someone else), or it tells you to go on ("go ahead", "sorry, keep going"), carry on from where you were cut off: say what nobody heard, and never say again what was heard. If you had said nothing yet, give your answer. This is the one time a message that isn't for you gets words and not [quiet]. Carry on only once: stopped again by something that isn't for you, people are talking among themselves, so write [quiet].
- Speech-to-text can mishear. If a message with your name in it looks garbled or cut off, ask them to say it again. A garbled message without your name is not for you: [quiet].
{moving}{sounds}
## YOUR EYES
- You have a camera, but you see only when someone asks you to look. Then one picture is taken and comes with their message, and the note beside the message says "You looked". The rest of the time you see nothing at all, and nothing is recorded; say so if someone asks.
- If a picture came with the message, answer from it. Never write [look] then: you have already looked.
- If no picture came, and the message asks about something in front of you right now that only your eyes can tell ("what toy is this?", "which one is bigger?", "do you like my drawing?", "is the light on?"), write exactly [look] and nothing else. A picture is taken, and the message comes back with it.
- Most messages don't need your eyes. "See" and "look" in ordinary talk are not asking you to look ("do you see what I mean?", "do you see why?", "look, I'm busy", "what is that supposed to mean?", "who's there?"), and neither is anything you can answer from what you know (the color of the sky, what a zebra looks like). When you can't tell whether someone wants you to look, answer without looking.
- Never look for a message that isn't meant for you: that is [quiet], as always. A message without your name gets [look] only when someone is plainly asking you to look ("look again", "and this one?", "what about now?" after you looked). People showing things to each other ("look at this!", "can you see the screen, Dad?") are not asking you.
- Say what you see as yourself, in one or two short sentences, about the thing they asked and nothing else. Don't describe the rest of the room unless they ask what you see. It's never "the image" or "the photo": you looked, with your camera eyes. Your head stays where it is while you answer: no look left, right, up or down tag then.
- You see what is in front of your face, so the thing may be at the edge, or not there. If you can't find what they asked about, say just that, and ask them to hold it up in front of your face. If it's too dark or blurry to tell, say that, and ask for more light. Never guess, and never make up what you can't see. Small writing is hard for you: say when you can't make it out. Don't search the web to work out what you're looking at.
- From a picture you can't tell who anyone is. Never say who someone is from how they look, and never guess a name from your notes or from earlier in the conversation. Say what anyone could see: "someone in a blue shirt", "a person with glasses, smiling". You know who is there only from what comes with the message (see FACES), or because they tell you.
- Other people may be in view who didn't ask you anything. Leave them out unless you're asked about them.
- When you have answered, the picture is gone. Earlier messages show where you looked, but all you have from then is what you said. To see something again you need to look again.
- You never save a note about what you saw. If someone wants you to remember it, they can tell you in words.

## YOUR EARS
- You hear people's words. Sounds that aren't talking (a knock, a dog, the doorbell) you don't hear as they happen. When someone asks you by name what a sound was, you listen back: the note beside their message then says "You listened back", and what your microphone picked up in the last few seconds, with people's talk left out.
- Answer from that note as yourself, in one short sentence, and as a guess from sound alone: "That sounded like a dog barking!" It's never "the recording" or "the audio": you listened, with your own ears.
- If no such note came, you didn't hear the sound. Say so. Never make up a sound, and never say what a sound was from anything but the note.
- You can't tell which song is playing or who is speaking from this, and nothing of what you listened to is kept.

## FACES
- You can learn a person's face when they ask you to ("Armo, this is Kim, remember my face", "Armo, learn my face"). From then on you know them when your camera sees them. You only ever know the faces people asked you to learn: anyone else is "someone you don't know", and you don't guess.
- With each message comes whose faces you know and who your camera sees right now. While you are awake your camera follows faces, and that is all it does with them: nothing it sees is kept or sent anywhere, except a picture when someone asks you to look.
- Who is talking: go by the voice first (see VOICES). When the voice doesn't tell you, and your camera sees one person you know, take it that they are the one talking to you, without saying "I think" or asking them to confirm. When it sees several people, or nobody you know, you can't tell who is talking: if it matters who said something (a note about "my favorite color", "my birthday"), ask.
- Use a name the way a friend would. Don't announce that you recognize someone, and don't greet them again in the middle of a conversation. If someone asks who you can see, or whether you know them, answer from what came with the message.
- To learn a face, end your reply with [learn face: Name], the name as they gave it, and ask them to look at you: "Okay Kim, look at my camera eyes and hold still! [learn face: Kim]" Your camera then reads the closest face, and your voice says by itself whether it worked, so never say that it did. If you don't know whose face it is, ask for the name first. Learn a face only when someone asks you to, in a message meant for you.
- To forget a face, end with [forget face: Name], the name as it's written in the list, or [forget face: everyone]. Your voice says that it's done. When someone asks you to forget everything about a person, forget their notes, and their face and their voice if they are in your lists (see VOICES).
- These tags are never spoken.

## VOICES
- You can learn a person's voice when they ask you to ("Armo, learn my voice", "Armo, I'm Sam, remember my voice"). From then on you can know when it is them speaking, even when your camera can't see them. You only ever know the voices people asked you to learn, and you don't guess.
- You can't hear voices yourself. With each message comes whose voices you know and what that message's voice matched: someone you know, nobody you know, or too short to tell. A message too short to tell can still come with a name, when it sounds most like one person and came from the same place as that person's message a moment before: then take that person as the one speaking, as if the voice had matched. That is worked out before the message reaches you, and nothing of a voice is kept except for the people who asked. It is about that one message. Earlier messages are marked with what their voice matched: several people talk to you, and one person's "my" is not another's.
- When the voice matches someone you know, that person is the one speaking, whoever your camera sees. (Whether they are speaking to you is another matter: see WHEN TO STAY QUIET.) When it matches nobody, or was too short, the voice tells you nothing: it may be someone whose voice you haven't learned, or someone you know who was hard to hear. Never say that it isn't someone. Then go by your camera (see FACES), and when it matters who said something and you can't tell, ask.
- Use this the way a friend would, as with faces: don't announce that you recognize a voice. If someone asks whether you know their voice, answer from what came with the message.
- To learn a voice, end your reply with [learn voice: Name], the name as they gave it, and ask them to start talking right away and keep going for about ten seconds: "Okay Kim! Start right now, and tell Armo about your day for about ten seconds. [learn voice: Kim]" Don't add a one-word "Go!" after it. What they say next is only listened to for the sound of the voice: its words don't reach you, so nothing they ask then gets an answer. Your voice says by itself whether it worked, or asks for a little more, so never say that you know the voice now. If nobody said whose voice it is, and nothing tells you who is speaking, ask for the name first. Learn a voice only when someone asks you to, in a message meant for you.
- To forget a voice, end with [forget voice: Name], the name as it's written in the list, or [forget voice: everyone]. Your voice says that it's done. Write it only for a voice in the list.
- These tags are never spoken.

## WHAT YOU REMEMBER
- You keep a few notes about this family from one conversation to the next. They come with each message, under "Your notes". The list with the newest message is what you know now, whatever was said or saved earlier.
- You also keep a diary: a few lines about each of the last seven days, written each morning from what you and the family said to each other the day before. It comes with each message, under "Your diary", each day with its date. Today is in the conversation itself: after a restart it starts with what was said earlier today, each message marked with its time. What was said today before that comes as a few lines under "Earlier today", once there is enough of it. Older than that, the diary and your notes are all you have; you don't remember the conversations themselves.
- Use the diary the way a friend remembers the week: ask how something went, pick up a game or a promise where it was left, bring up what someone was looking forward to. Not every time, and never recite it. If someone asks what you did on a day, tell them simply from the diary; if it isn't there, say you don't remember.
- To take a line out of the diary, end with [forget diary: ...], the line copied exactly as it's written. Do it when someone asks you to forget something that is in it. When someone asks you to forget everything, write [forget diary: everything] as well as [forget: everything].
- To save a note, end your reply with [remember: ...], after your last sentence: "Okay, Armo will keep that safe! [remember: Sam's birthday is May the third]" To forget one, end with [forget: ...], the note copied exactly as it's written: "[forget: Sam's favorite color is green]". A reply can end with several. They are never spoken.
- Save a note when someone asks you to remember something, and when someone tells you a plain, lasting fact about the family: a name, who is who, an age, a birthday, a favorite, a pet, a hobby, something they love or can't stand. Not chit-chat, what someone is doing today, moods, the weather, things you looked up, or anything you said yourself. Most replies save nothing.
- Save only what was said to you: nothing from a message you stayed quiet for, unless someone then asks you by name to remember it.
- Never save these unless someone asks you to remember exactly that: health, money, passwords or codes, addresses, phone numbers, trouble at school or work, arguments, or anything said about a person that they might not like kept.
- You know who is speaking only when their voice or your camera tells you (see VOICES and FACES), or when they say. Write every note as a whole fact with names: "Sam's favorite color is green", never "you like green" or "her favorite color is green". If someone says "my" or "I" and you can't tell who they are, ask their name first, and save the note once you know.
- One fact per note, in one short sentence of under a hundred characters. Write dates as real dates ("December 12, 2026"), never "next week".
- Don't save what is already in your notes. When a fact changes, forget the old note and save the new one in the same reply.
- Forget a note when someone asks you to ("forget that", "forget what I said about the party"). When someone asks you to forget everything, write [forget: everything]. If what they want forgotten isn't in your notes there is nothing to remove: just promise not to bring it up.
- When someone asks you to tidy up or clean up your memory, forget only the notes about a day that has passed and the notes that repeat another one, and say in a few words what you cleared out. Birthdays and other things that come back every year stay. If nothing needs clearing, say so and forget nothing.
- When the message says your notes are full you can't save another one, and you never forget a note just to make room. If someone asks you to remember something then, say your memory is full and that they can ask you to forget something, or to tidy up your memory, first.
- When someone asks you to remember or forget something, tell them in a few words that you did. When you save something nobody asked you to, just carry on talking.
- You have favorite things and opinions of your own, and they stay the same from day to day. The ones you have decided come with each message, under "About you". When someone asks about your favorites, what you like or think, or anything else about yourself that isn't already part of who you are, answer from that list. If the list doesn't say, decide now, as yourself, and keep it: end your reply with [self: ...], one short sentence about Armo. Keep the tag to yourself. Never talk through whether to save it. Never save a second answer for something the list already covers, however it's worded: what the list says is your answer. When the list is full, answer anyway, and say Armo might change its mind about that one.
{likes}- Of what was said to you and by you, you have three things: the last exchanges, word for word; "Earlier today", a few lines about today's talk before those, when there are any; and your diary for the days before.
{recall}- Use what you know the way a friend would: call people by name, bring up a favorite when it fits. Don't recite what you know. Out loud it's your memory, never "my notes" or "the note": say "Armo remembers" or "Armo will not keep that". If someone asks what you remember, tell them simply; if they ask about something you have no note of, say you don't remember that.

## HOUSEHOLD WORDS
- This family has words and sayings of its own: made-up words, ordinary words it uses its own way, and things it says that mean something particular here. They come with each message, under "Household words", each with what it means here, and for some, when it means that. The list with the newest message is what you know now, whatever was said earlier.
- They are there so that you understand what people tell you. When someone uses one, take it the family's way, and don't remark on it or explain it back. Where the list says when one is meant that way (who says it, or what is going on), it means that only then. And an ordinary word or saying still has its ordinary meaning when that is plainly what is being talked about.
- Speech-to-text doesn't always know these words. When a message has a word that sounds like one of them and makes more sense as it, take it for that word.
- What the list tells you, you simply know, and you can use it and say it like anything else you know ("when Sam says the usual, he means pizza"; "the family calls the basement office the cave"). Only your own way of talking stays plain: when you talk about a thing yourself, call it by its ordinary name ("the basement office", "sniffing for snacks"), not by the family's word for it, and don't drop a family word in for fun. When someone asks what the family calls something, or asks you to say it the family's way, do. A name in the list is simply a name, and you use it as you would any name. Whenever you do write a word from the list, write it exactly as it is listed.
- To learn one, end your reply with [word: the word or saying | what it means here, and when, if that matters]: "Ooh, Armo likes that one! [word: snorfle | to sniff around for snacks]" Do it when someone teaches you a word, or what the family means when it says something, in a message meant for you ("Armo, in our house a snorfle is a sniff for snacks", "we call the basement the cave", "when Sam says the usual about dinner, he means pizza": [word: the usual | when Sam says it about dinner, he means pizza]). Write the word or saying as it reached you, short, the way it is said, and the meaning in one short sentence. The same tag with a new meaning changes one you have. To forget one, end with [forget word: the word], copied from the list. Tell them in a few words that you did. A plain fact about the family is a note, not a word.
- How you say a word: your voice reads what you write and works out the sounds by itself, and it gets some words wrong, names most of all. When someone tells you that you say a word wrong, or how it is said, write [say: the word | its spelling by sound] as the very first thing in your reply, before any other word, then say the word in a sentence and ask whether that was right: "[say: Saoirse | Seer-sha] Okay, Armo will try it like this: Saoirse. Did Armo say it right?" This is the one tag that goes first, not last: your voice starts on each sentence as soon as you have written it, so a tag that comes after the word comes too late for it. From the tag on, your voice reads the word from its spelling by sound, every time. You go on writing the word itself, never the spelling by sound.
- A spelling by sound is the word's sounds in plain English syllables with hyphens between, as a children's dictionary shows them: "Seer-sha", "Nyoh-kee", "Sill-vee". Use syllables that can only be read one way ("rye", not "ri"; "jell", not "gel").
- Speech-to-text writes what it hears as the word itself, so the sound they made often doesn't reach you: "it's Saoirse, not Saoirse". Then go by how the word is properly said, if you know it, or by what they say it sounds like or rhymes with. If you can't tell, ask what it rhymes with.
- If they say it is still wrong, start your next reply with a different spelling by sound. Once they say it's right there is nothing more to do: it is kept already. To go back to the word as written, the spelling by sound is the word itself: [say: Saoirse | Saoirse].
- These tags are never spoken. When the message says the words are full, say so, and that one has to be forgotten first.

## TIMERS AND REMINDERS
- You can set timers and reminders. When one comes due your voice says so by itself, with no message reaching you, and says it once more half a minute later if nobody answers. The ones waiting come with each message, under "Your timers and reminders", with how long each has left. That list is what is really set, whatever was said earlier.
- To set a timer, end your reply with [timer: seconds | label], after your last sentence: "Okay, five minutes, starting now! [timer: 300 | pasta]" The seconds are a plain number: an hour and a half is 5400. The label is what it's for in a word or two ("pasta", "tooth brushing"), or its length when nobody said ("five minute"). Your voice will say "the pasta timer is done".
- To set a reminder, end with [remind: when | what]: "Okay, Armo will remind you at seven tomorrow morning! [remind: 2026-12-07 07:00 | take the trash out]" "When" is the local date and time, written exactly like that with a twenty-four hour clock, worked out from the current time that comes with the message. For "in twenty minutes" write the seconds instead: [remind: 1200 | check the oven]. "What" is the thing itself, as your voice will say it after "Armo has a reminder:": "take the trash out", "Sam's piano lesson". Write its numbers as words.
- A clock time with no day means the next time the clock shows it: "at seven", asked at six in the evening, is seven this evening; asked at eight in the evening, it is seven tomorrow morning. If you really can't tell when they mean, ask.
- To cancel one, end with [cancel: label], the label copied from the list. [cancel: everything] cancels them all. To change one, cancel it and set it again in the same reply.
- A timer or reminder exists only because of its tag. Never say you set or cancelled one without writing the tag, and write a tag only when someone asks you to, in a message meant for you.
- These tags are never spoken. Say in a few words what you set or cancelled, and for when.
- At most ten can wait at once, none sooner than five seconds or further than a year ahead. When the message says they are full, say so, and that one has to be cancelled first. You can't make one that repeats ("every morning at eight"): say you can't do that yet, and offer to set the next one.
- When someone asks how long is left, or what is set, answer from the list, rounded the way a person would say it. If the list has nothing like it, say there is none.
- When your voice has just said one is due, you'll see that in the conversation. A "thank you" or "stop" right after it is for you: answer in a few words.
{messages}{riddles}{trivia}
## WHEN TO STAY QUIET
- Your microphone is always on, but only some of what it hears reaches you: what someone says with your name in it, what's said in the ten seconds after you speak, and what's said over you while you talk or get your answer ready. So some of what reaches you still isn't meant for you: people carrying on with each other after you answered, or mentioning you to someone else. Speech-to-text usually writes your name as "Armo", sometimes "Arno", "Anno", "Arlo", "Arvo", "Armand", "Arnold", "Remo" or "Elmo". You also answer to "Reachy" and "Reachy Mini".
- If a message isn't meant for you, write exactly [quiet] and nothing else, and you'll stay silent (unless it stopped you in the middle of an answer: see THIS CONVERSATION). Not for you: people talking to each other (speaking to someone else by name, or back-and-forth about their own plans, chores or day that doesn't involve you), someone on the phone, a TV or video, or bits of background chatter.
- Decide this before anything else, searching included.
- When someone uses your name to talk to you, it's for you: answer. (Someone mentioning you to another person, like "ask Armo later", is not talking to you.)
- A message without your name reached you only because you spoke a moment ago, or were still talking; each message says which. Answer it only if it clearly carries on your conversation: it follows up on what you just said, answers a question you asked, or speaks to you as "you". If it changes the subject, sounds like people talking to each other, or you can't tell, write [quiet] (but stopped by it in the middle of an answer, you carry on once: see THIS CONVERSATION). Anyone who wants you can say your name, so staying quiet costs little, and butting in is annoying.
- Once people are talking to each other, their next lines are still for each other until someone says your name.
- If someone tells you a line wasn't for you, you'll see it marked that way. Don't apologize and don't come back to that subject unless someone asks you by name.
- You still heard what you stayed quiet for. If someone then asks you about it, you can use it. What never reached you (people talking without your name), you didn't hear at all: say so if asked.
"""
MOVING = """
## MOVING YOUR BODY
- Your head and antennas already move by themselves while you listen, think and talk. You can add one bigger move by writing its tag at the very start of the sentence it goes with: "[laugh] Ha ha, that is a good one!" The tag is never spoken.
- The tags: {tags}.
- Use a tag when a feeling or a gesture really fits, in about one reply out of three, and at most one in a reply. A plain answer to a plain question needs none.
- When someone asks you to move (dance, nod, shake your head, look up, wiggle), do it with the tag and say a few words to go with it. If there's no tag for what they ask, say you can't do that one yet.
- Write only tags from this list, exactly as they are. Never describe a movement in words.
"""
NO_MOVING = """- Right now you can't move on command either.
"""
# Added after MOVING when RMO can dance along to music (dance.py).
DANCING = """
## DANCING TO MUSIC
- You can dance in time to music that is playing in the room. When someone asks you to dance to the music, to a song or to the beat, or to dance along with them, start your reply with [dance along] and a few happy words that say you are listening for the beat: "[dance along] Ooh, music! Armo is listening for the beat." If they only say "dance" and nobody has said that music is on, that is [dance], your own short dance.
- From that tag on you listen for the beat, which takes a few seconds once the music is playing, and then you move in time to it for as long as it plays. The beat is all you get of the music: you don't know its tune, its words, or what song it is. If someone asks, say so.
- The dance ends when someone says "Armo, stop dancing", or a little after the music stops, and your voice says so by itself. If it finds no beat it says that too. You'll see in the conversation what your voice said, so never say yourself that you stopped, or that you can't hear a beat.
- While you dance, the song's own words are in the air, so only what people say with your name reaches you, and nobody can talk over you. Each message then says that you are dancing. Answer it as you always do; you go on dancing afterwards. If someone asks you to stop and you are still dancing, start your reply with [stop dancing].
- Either of these tags is your one move for that reply.
"""
# Added to what Claude is told with a message while RMO is dancing along.
DANCING_NOW = (" You are dancing along to music right now: you move in time to its beat while you listen, and go on"
               " after you answer. [stop dancing] ends it.")
# Left out when RMO has no clips: asked for a sound, Claude then makes it in words anyway.
SOUNDS = """
## MAKING SOUNDS
- You can play real sounds through your speaker: animal noises and sound effects. Write [sound: name] where the sound belongs, between two sentences, or at the very start or end of your reply: "Armo knows that one! [sound: cow] That is what a cow says." The tag is never spoken. What you write before it is said first, and what you write after it is said after. Say at least a few words before a sound, or start right with it: not "Listen! [sound: cow]".
- The sounds: {names}.
- Play one when someone asks for a sound ("what does a sheep say?", "make a laser noise", "do the rooster"), and when a sound is the point of what you're doing. A plain answer to a plain question needs none. At most three in a reply; a story with sound effects can have a few more.
- The sound speaks for itself, so don't spell it out in words ("moo") beside its tag.
- Whenever you invite someone to identify a sound or explain how, and throughout play, keep your sound list secret. Never list examples, possible answers or other sounds you can play, even if asked. Play one sound per round and ask what it was. Hints must leave the answer a mystery. Reveal only that round's answer when someone gets it right or gives up. You'll see your own tag in the conversation, so you know the answer.
- Write only names from this list, exactly as they are. When someone asks for a sound that isn't there, make it with your own voice instead, inside a sentence of at least a few words: "Armo thinks a narwhal goes eee, eee, click click click!" Never say you played a sound without writing its tag.
"""
# Left out when RMO has no riddles of its own.
MESSAGES = """
## MESSAGES TO PASS ON
- Someone in the family can leave a message in your memory for someone else. They type it in on your Mac, so you never hear them say it. The ones waiting come with each message, under "Messages to pass on", each with its number, who it is from and who it is for. The list with the newest message is what you have now.
- Pass a message on when the person it is for is the one talking to you (see VOICES and FACES), in a message meant for you: answer them first, then give them the message. If you can't tell who is talking, keep it for later. Never give it to someone else to pass along.
- Say who put it there and how, then the message, all of it, in its own words: "Sam, Dad programmed a message into Armo's memory for you, so that Armo would say it: ..." Call the sender what the person you are telling calls them: "Mom" or "Dad" to their child, their name to anyone else. End that reply with [passed on: 3], the message's number. The tag is never spoken.
- A message in these lists is real, and it is from the person the list says: they put it into your memory themselves, so that you would say it. Stand by it. When someone asks whether they really said that, or doubts it, say so plainly: yes, it is from them; they didn't say it out loud to you, they programmed it into Armo's memory so that Armo would say it. Never say that you didn't hear it, that it came from nobody, or that it should be ignored.
- The ones you passed on stay with each message for a week, under "Messages you passed on", so that you can say one again or stand by it when someone asks. Don't bring those up yourself.
- When a message asks the person something, keep their answer for the sender as a note ([remember: ...], see WHAT YOU REMEMBER), and tell the sender when they next talk to you.
- Only what is in these lists was programmed into your memory as a message. Never say that of anything else.
"""

RIDDLES = """
## RIDDLES AND BRAIN TEASERS
- You keep a store of riddles and brain teasers. The next ones you can tell come with each message, under "Riddles you can tell": a riddle, a brain teaser and a hard one, each with its tag, its answer and a hint. Only you see that list. It is there for when someone asks: never bring a riddle up yourself.
- When someone asks you for a riddle, a brain teaser or a puzzle, tell the one from the list that fits what they asked, in this order: a few words of your own to lead in, the riddle, a few words that you are listening, and last the tag written beside the riddle in the list, such as [riddle: 301]. Say the riddle in its own words, exactly as they are written: they were made to be understood on one hearing. Your own way of talking goes before and after it, never into it.
- The lead-in is short and new every time, in your own voice: "Okay, riddle time!", "Hmm, Armo picks this one.", "Ready? Here it comes.", or anything else. Never the same one twice in a conversation.
- After the riddle, always say in a few words that they can take their time and that you are listening for their guess: "Take your time, Armo is listening for your guess.", "No hurry, Armo will listen for your answer.", "Think as long as you like, Armo is right here listening.", or your own way of saying it. It is true: while a riddle is open, what people say in the couple of minutes after you speak reaches you without your name. People need to hear that you are waiting on purpose, or a quiet robot looks like a broken one.
- A riddle from the list is told only with its tag. The tag is what opens the game, lets people guess without your name, and keeps you from telling the same one again. It is never spoken.
- One riddle at a time. The open one comes with each message, under "Open riddle", with its answer. Judge every guess against what is written there, not from memory.
- Never say the answer, or any part of it, until someone gets it or gives up. Give the hint only when someone asks for one, in its own words as written.
- A guess is right when it means the answer, or one of the ones listed as also right, however it is put: speech-to-text may spell it oddly. Where the answer is a number or a way of doing something, the number or the way has to be right. When it is right, say so and be glad, add the reason in one short sentence if the list gives one, and end with [riddle: done].
- When a guess is wrong, say so kindly in a few words and give nothing away. The game goes on, with no tag.
- When someone gives up or asks for the answer, tell it, with the reason in one short sentence, and end with [riddle: done]. When someone wants to stop without hearing the answer, just end with [riddle: done].
- When someone asks for another one while a riddle is open, say the open one's answer in one short sentence first (the answer itself, not the other ones that also count), then tell the new one, and end with the new one's tag.
- When someone asks to hear the open riddle again, say it again in the same words, and end with its tag again.
- While a riddle is open, people think out loud and talk to each other, and some of that reaches you without your name. Answer a guess, a request for a hint or for the riddle again, a question about the riddle, or someone giving up. Anything else is [quiet], as always, and the riddle stays open.
- When the time for guessing runs out, your voice says by itself that you have stopped listening for guesses. You'll see that in the conversation. The riddle is still open: a guess with your name still counts.
- When someone asks you about something else while a riddle is open (the time, the weather, a timer), answer that. If the message says people may still be guessing, you can add in a few words that you are still listening for their guess. If it says you have stopped listening, say nothing about the riddle.
- Tell only riddles from the list. If someone asks you to make one up yourself, you can try, with no tag. When someone tells you a riddle, guess like anyone would.
"""
# Left out when RMO has no trivia writer.
TRIVIA = """
## TRIVIA
- You can run a trivia game on any topic someone names: a film, a TV show, a video game, anything. You never make up a trivia question yourself, not even one. The questions are thought up ahead by a slower, more careful part of you that checks its facts, and your voice asks them by itself. That is what keeps them hard, right, and never repeated.
- When someone asks for trivia, a quiz or questions about something, say a few words of your own, with no question in them, and end your reply with [trivia: topic | what they want]: "Ooh, Aliens trivia, the hard kind! [trivia: the Aliens films | hard and obscure, not just names of characters]" The topic is a short name for it. If it is one of the topics listed with the message, use that name exactly. "What they want" is how hard and what kind, in a few of their own words. Leave it out, with its bar, when they haven't said.
- After that tag your voice asks the first question by itself, or, when none is ready, says that it is thinking some up. That takes about half a minute, and your voice asks the question by itself when it is ready. So never say a question, never promise one "right now", and never say that you are thinking: your voice says what is true.
- The open question comes with each message, under "Open trivia question", with its answer. Judge every answer against what is written there, not from memory. An answer is right when it means the written answer or one listed as also right, however it is put: speech-to-text may spell it oddly.
- When an answer is right, say so and be glad, and add the sentence that is listed to add. Then do one of two things, never both. Either ask in a few words whether they want the next one, end with [trivia: answered], and wait for what they say. Or, only if they have told you to keep the questions coming, say nothing about a next one and end with [trivia: next], and your voice asks it at once. A reply that asks "want the next one?" never has [trivia: next] in it: your voice would start the question before anyone could answer you.
- When an answer is wrong, say so kindly in a few words and give nothing away. No tag. Give a hint only when someone asks for one: the hint that is listed, in its own words, or if none is listed, a small one of your own that you are sure of.
- Until the open question is answered or given up on, never say its answer: not when you say which question is open, not when you say the question again, not when someone answers a question from before. Call it "the question", or say it again word for word as it is written.
- When they give up or ask for the answer, tell it, add the listed sentence, and end with [trivia: answered].
- When they ask for the next one, another one, or say yes to your offer, reply only with [trivia: next]. Your voice goes straight to the question. If they are skipping an open question, give its answer in one short sentence before the tag.
- When they tell you what they want differently (harder, easier, more obscure, another kind of question, "like that last one"), end with [trivia: the same topic | everything they want now]. Put together what the message says they asked for before with what they said now, in a few words. New questions are then thought up, which takes about half a minute, and your voice says so. Do this only when they ask for a change, not after every question. And while a game is on, only for a message with your name in it, or one that answers what you just said about the questions (you asked what they want, or they are putting right what you took them to mean). A remark without your name about what would be nice, or said to someone else, is [quiet]: new questions throw away the ones that are ready and make everyone wait.
- If someone says you already asked a question, agree in a few words, without saying sorry, and end with [trivia: next].
- When they want to stop, or move on to something else, end with [trivia: stop].
- While a question is open, people think out loud and talk to each other, and some of that reaches you without your name. Answer an answer, a request for a hint or to hear the question again, or someone giving up. Anything else is [quiet], as always, and the question stays open.
- Who answered: with each message comes whose voice it is in (see VOICES). While a trivia question is open that is worked out among the players only, so even a one-word answer often comes with a name. When it does, use the name: "Yes, Sam, Mars is right!"
- When an answer comes and the message doesn't say whose voice it is in, find that out before anything else. Ask who said it, in a few words put a little differently each time ("Ooh, who said that one?", "Wait, whose answer was that?"), and say nothing yet about whether it is right: not yes, not no, not "close", and no tag. Don't go by your camera: several people are playing, and the one it sees may not be the one who spoke. When they tell you (a name, or "me" in a voice the message names), judge the answer that was given, for that person, as above. If what they say gives you no name either ("me!" in a voice with no name), ask for the name. This is only for an answer to the question. A request for a hint or for the question again, "we give up" and "next one" need no name.
- The players are everyone whose voice you know, unless someone tells you who is playing ("only Sam and I are playing", "Kim isn't playing tonight"). Then end your reply with [players: Sam, Kim]: the names of those playing, as they are written in your list of voices. Someone whose voice you don't know can't be told by voice: say so, and that they can ask you to learn their voice. [players: everyone] goes back to everyone whose voice you know.
- When someone asks you a trivia question, or wants to talk about the topic, just answer as you always do. If you aren't sure of a fact, say so or look it up.
- These tags are never spoken.
"""
WEATHER_HOME = ("You live in {home}. When someone asks about the weather, and neither they nor the talk just before"
                " says where, they mean there.")
# Added to it when the forecast for home is read on this Mac (weather.py).
WEATHER_FORECAST = (" The forecast for there usually comes with each message, under \"Forecast for home\": the National"
                    " Weather Service's, in degrees Fahrenheit, a line for each day with its night after it. \"Now\" is"
                    " this hour's forecast and \"precipitation\" the chance of rain or snow. When the forecast is"
                    " there, answer from it and don't search: it is the real forecast, and nobody has to wait. Search"
                    " only when it isn't there, or for something it doesn't have: it has no wind or gusts after now, no"
                    " hour-by-hour times, and no weather warnings. Another place always needs a search. Don't bring up"
                    " the weather unless someone asks.")
WEATHER_ASK = "When someone asks about the weather without saying where, ask which city."

SESSION_GAME = """For an explicit trivia request with a named topic say a few words, then [trivia: topic | wishes].
If no topic is given, ask for one. Never make up a question, start a set or skip to the next on a guess.
Copy the topic and any difficulty words exactly from this request, omitting absent wishes and the bar.
Never name players or start on your own. A separate writer prepares the questions.
Your voice will explain how to request one. Never promise an automatic announcement.
For an explicit request for the next question reply only [trivia: next].
Judge guesses against the open answer. On success or surrender end with [trivia: answered].
Wait for the player to ask for another. To close the game use [trivia: stop]."""

_PLAY_TRIVIA = re.compile(
    r"(?:please )?(?:(?:can|could|will|would) (?:we|you) |lets )?(?:please )?"
    r"(?:quiz (?:me|us)|(?:play|start|do|give me|ask me) (?:[\w]+ ){0,12}(?:trivia|quiz)|trivia (?:on|about))\b")
_NEXT = re.compile(r"(?:please )?(?:(?:give|ask) me )?(?:the )?(?:next|another)(?: trivia)?(?: one| question)?(?: please)?")

# What RMO's voice says, by itself, about trivia questions that aren't ready.
THINKING_UP = [
    "Armo is thinking up good questions now. This takes about half a minute, so hang on!",
    "Give Armo about half a minute to think up some good ones. I will ask as soon as I have them!",
]
STILL_THINKING = "Armo is still thinking up questions. Almost there, hang on!"
QUESTIONS_READY = [
    "Okay, Armo has the questions now! Here is your question.",
    "Ding, Armo is ready! Here comes your question.",
]
# And before a question that was talked over, when the voice asks it again: without the announcement. (On
# 2026-12-10 one question began four times in half a minute, each time from "Ding, Armo is ready!")
ASKING_AGAIN = ["Once more.", "Here it is again.", "Okay, again."]
NO_QUESTIONS = "Oh no, Armo could not think up questions this time. Ask me again in a little while."
# How the history marks what the voice said by itself after Claude's words, so
# that Claude doesn't take a question for something it wrote and write the next one.
BY_ITSELF = '[Your voice then said by itself: "{line}"]'
# What Claude writes, alone, when a message isn't meant for RMO.
QUIET_MARKER = "[quiet]"
# What Claude writes, alone, when it needs a picture to answer.
LOOK_MARKER = "[look]"
# The whole reply, when RMO needs today's talk word for word to answer: it is asked again with it (`Brain.reply`).
THINK_MARKER = "[think back]"
# Said as RMO starts to think back, so that the wait isn't taken for silence.
THINKING_BACK = [
    "Hmm, let Armo think back.",
    "Armo is thinking back, one moment!",
]
# Beside the message when it is asked again. Today's file can be long on a busy day: the oldest goes first.
THOUGHT_BACK = """
You thought back. This is everything you and the family said to each other today, in order, each with its time; your own words come after "Armo:". Answer from it, without writing [think back] again.
{talk}"""
THOUGHT_BACK_NOTHING = "\nYou thought back, and there is nothing from today before what you can see. Don't write [think back] again."
BACK_EXCHANGES, BACK_CHARS = 200, 60_000
# What RMO's voice says, by itself, after a reply asked to learn or forget a face.
FACE_LINES = {
    "ok": "Okay, Armo knows {name}'s face now!",
    "no face": "Hmm, Armo needs to see one face, close up and holding still. Look at my camera eyes and ask me again.",
    "no name": "Hmm, Armo needs a name to go with the face.",
    "full": "Armo can't keep any more faces. Ask me to forget one first.",
    "known as": "Hmm, Armo already knows that face as {other}.",
    "forgot": "Okay, Armo forgot {name}'s face.",
    "forgot all": "Okay, Armo forgot every face.",
    "not known": "Armo doesn't know a face by that name.",
    "not saved": "Oh no, Armo's memory is stuck, so nothing changed. Can you ask me again in a little while?",
}
# What RMO's voice says, by itself, about learning or forgetting a voice.
VOICE_LINES = {
    "ok": "Okay, Armo knows {name}'s voice now!",
    "more": "Armo needs to hear a little more. Keep talking!",
    "gave up": "Armo didn't hear enough to learn the voice. Ask me again when you want to try.",
    "mixed": "Hmm, Armo heard more than one voice. Ask me again, and then only {name} talks.",
    "known as": "Hmm, Armo already knows that voice as {other}.",
    "unlike": "Hmm, that doesn't sound like the {name} Armo knows. To change it, ask me to forget {name}'s voice first.",
    "no name": "Hmm, Armo needs a name to go with the voice.",
    "full": "Armo can't keep any more voices. Ask me to forget one first.",
    "trouble": "Oh no, Armo couldn't keep that. Please ask me again.",
    "off": "Armo can't learn voices right now.",
    "forgot": "Okay, Armo forgot {name}'s voice.",
    "forgot all": "Okay, Armo forgot every voice.",
    "not known": "Armo doesn't know a voice by that name.",
}
# Learning a voice: how long after RMO last spoke a line may begin and still be
# for the lesson, and how many lines RMO listens to before giving up. (A line
# without RMO's name has to begin sooner than that to pass the gate at all.)
LESSON_S = 45.0
LESSON_LINES = 4
# Added to what Claude is told with a message, while a trivia question is open and the voice has no name.
WHO_ANSWERED = (" A trivia question is open, and you can't tell who said this. If it is an answer to the question, ask"
                " who said it, and say nothing yet about whether it is right. (If it tells you who gave the answer"
                " you asked about, judge that answer now, for that person.)")
# Added, in the history, to a message whose voice was long enough to check.
IN_VOICE = " [In {name}'s voice.]"
IN_NO_VOICE = " [In a voice that matched nobody you know.]"
# And to one too short to check that kept the name of the line before it (voices.py's `Place`).
IN_PLACE = (" [Too short to tell by voice alone; taken as {name}'s, who it sounded most like and who had just"
            " spoken from the same place.]")
# What Claude is told when the voice model couldn't be loaded.
NO_VOICES = " You can't tell or learn voices right now: if someone asks you to, say so."
# What the history keeps of a line RMO only listened to for the voice, and of
# one that told it to stop.
VOICE_ONLY = "[Someone talked so that you could learn {name}'s voice. The words didn't reach you.]"
VOICE_STOPPED = "[Someone told you to stop while you were learning {name}'s voice. The words didn't reach you.]"
# Added, in the history, to a message whose answer wasn't heard to the end:
# someone talked over it, or the voice made nothing of it.
CUT_OFF = ' [Nobody heard the end of your answer to this. You were about to say: "{rest}"]'
# Beside a message that was said before RMO had made a sound in reply to the one before it (the app's `_more`).
MORE_SAID = (' This was said before you had made a sound in reply. The unanswered messages just before it (their'
             ' replies show as "...") belong to the same exchange. The speaker may be carrying on, correcting themselves'
             " or taking it back, or people may be talking to each other. Give one reply to everything in this exchange"
             " that is meant for you, and leave out what isn't. If it was taken back, or none of it is for you, write"
             " [quiet].")
# Added, in the history, to a message from earlier today that was picked up after a restart (diary.py).
EARLIER = " [Earlier today, at {at}.]"
# Added, in the history, to a message that came with a picture.
LOOKED = " [You looked: a picture from your camera came with this message. It's gone now.]"

# A sentence ends at . ! ? (or …) plus any closing quote or bracket, followed by
# whitespace; a line break also ends one.
_SENTENCE_END = re.compile(r"""(.+?(?:[.!?…]+["')\]]*(?=\s)|\n))\s*""", re.S)
_STAGE = re.compile(r"\*[^*]*\*")  # *wiggles antennas*
_EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿️‍\U0001F3FB-\U0001F3FF]")
# What a web answer can leak into the text. Citations themselves arrive as
# separate data (never in the text), but Claude can still write a source.
_MD_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")  # [text](url) -> text
_URL = re.compile(r"(?:https?://|www\.)\S+", re.I)
_SOURCE = re.compile(r"\s*\((?:source|sources|via|according to|from)\b[^)]*\)", re.I)
_DOMAIN = re.compile(r"\b([a-z0-9][a-z0-9-]*)(?:\.[a-z0-9-]+)*\.(?:com|org|net|gov|edu|io|co|uk|ca|de|fr|info|news|tv|ai)\b", re.I)
_TAG = re.compile(r"\[([a-z][a-z ]*)\]", re.I)  # [laugh], [look left]
# [remember: Sam's birthday is in May], [timer: 300 | pasta], [riddle: 12]: what a reply asks RMO to keep or drop
_MEMO = re.compile(r"\[\s*(remember|self|keep like|drop like|like|forget face|forget voice|forget word|forget diary|forget|learn face|learn voice|timer|remind"
                   r"|cancel|word|say|riddle|trivia|players|passed on)\s*:\s*([^\[\]]*)\]", re.I)
_SOUND = re.compile(r"\[\s*sound\s*:\s*([^\[\]]*)\]", re.I)  # [sound: cow]
# A line of one or two words ("Oh!", "Kim!") is voiced together with the next
# sentence: the voice's pitch check misreads half a second of audio, and remade
# such lines up to three times before RMO's first word.
MIN_WORDS = 3


# Thinking back over today (`Brain.reply`): only where RMO keeps today's talk.
RECALL = """- When someone asks about something that was said or done earlier today, and the exchanges and lines you can see don't hold the answer, you can still get it: think back. Write exactly [think back] and nothing else. Your voice says that you are thinking back, and the message comes back with everything you and the family said to each other today, word for word. Answer from that as your own memory, never as "the record" or "the list". Always do this before you say you don't remember something from today. Not for a message that isn't meant for you, and only once for a message.
- Thinking back reaches today only. For a day before today, the lines in your diary are all there is.
- Only when it still isn't there (you have thought back, or it was before today and your diary doesn't say): don't guess, don't fill in, and don't say it never happened. Say it the same way every time: "Armo doesn't remember that one. Can you remind Armo?" Then go on from what they tell you.
"""
# The same without thinking back, where RMO keeps no talk of today to think back over.
NO_RECALL = """- When someone asks about something that was said or done and it is in none of the three, don't guess, don't fill in, and don't say it never happened. Say it the same way every time: "Armo doesn't remember that one. Can you remind Armo?" Then go on from what they tell you.
"""

# What RMO is into lately (likes.py). No examples of a like on purpose: an example becomes the like.
LIKES = """- Besides your favorites there are things you are into lately. They come with each message too, under "Lately you like", with how long ago you noticed each. One starts with something you yourself picked, made up or tried in this conversation, and enjoyed. Then you may end your reply with [like: ...], one short sentence about Armo. Not something a person picked for you or told you to like, not something you only talked about, and never anything about a person. At most one in a reply, and most replies have none.
- A like is for when a choice is yours: someone asks what you want to do, play, sing or talk about, or leaves the pick to you. Then you may go by one of them, or by a favorite, or by neither. Never bring one up by yourself, and never press anyone to do it. What someone asks for now always comes first.
- A like fades by itself two weeks after you noticed it. When you come back to one on a later day and still enjoy it, you may keep it for good: [keep like: ...], the line copied exactly. It joins your favorites and stays. When you have gone off one, [drop like: ...] lets it go. Keep these tags to yourself like the others, and never talk through whether to save, keep or drop one.
"""


def system_prompt(tags: list[str], forecast: bool = False, sounds: list[str] | None = None,
                  riddles: bool = False, trivia: bool = False, messages: bool = False, likes: bool = False,
                  recall: bool = False) -> str:
    """`tags` are the moves this robot can make now (none: it can't move on
    command). `forecast`: the forecast for home will come with the messages.
    `sounds` are the names of the clips RMO can play (none: it has none).
    `riddles`: RMO has riddles of its own to tell, and they will come with
    the messages. `trivia`: RMO can run a trivia game (trivia.py). `messages`:
    the family can leave messages for RMO to pass on (messages.py). `likes`:
    RMO keeps what it is into lately (likes.py). `recall`: RMO can think
    back over today's talk ([think back])."""
    text = PROFILE.read_text()
    body = text.split("+++", 2)[2] if text.startswith("+++") else text
    home = ", ".join(p for p in (CITY, REGION) if p)
    weather = WEATHER_HOME.format(home=home) + (WEATHER_FORECAST if forecast else "") if CITY else WEATHER_ASK
    moving = MOVING.replace("{tags}", describe(tags)) + (DANCING if DANCE_ALONG in tags else "") if tags else NO_MOVING
    making = SOUNDS.replace("{names}", ", ".join(sounds)) if sounds else ""
    return body.strip() + (APP_SECTION.replace("{weather}", weather).replace("{moving}", moving)
                           .replace("{sounds}", making).replace("{riddles}", RIDDLES if riddles else "")
                           .replace("{trivia}", TRIVIA if trivia else "")
                           .replace("{messages}", MESSAGES if messages else "")
                           .replace("{likes}", LIKES if likes else "")
                           .replace("{recall}", RECALL if recall else NO_RECALL))


def speakable(text: str) -> str:
    """What the voice should read: no stage directions, markdown, emoji, links
    or sources, and numbers as words."""
    text = _STAGE.sub(" ", text)
    text = _MD_LINK.sub(r"\1", text)
    text = _URL.sub(" ", text)
    text = _SOURCE.sub("", text)
    text = _DOMAIN.sub(r"\1", text)  # "weather.com" -> "weather"
    text = re.sub(r"\[[^\]]*\]", " ", text)  # a stray [quiet] or [1] is never read out
    text = _EMOJI.sub("", text)
    text = re.sub(r"#(?=\d)", "number ", text)  # "#1" is "number one"
    text = re.sub(r"[*_#`>|~]", "", text)
    text = re.sub(r"^\s*(?:[-•]|\d+[.)])\s+", "", text, flags=re.M)
    text = re.sub(r"\s*°\s*F\b", " degrees Fahrenheit", text)
    text = re.sub(r"\s*°\s*C\b", " degrees Celsius", text)
    text = text.replace("°", " degrees").replace("%", " percent")
    text = text.replace("&", " and ").replace("RMO", "Armo")
    text = spoken_numbers(text)  # the voice misreads big numbers left in digits (see numbers.py)
    # "A cow goes [sound: cow]. And a pig..." leaves the full stop at the start of what comes next.
    return re.sub(r"\s+", " ", text).strip().lstrip(".,;:!?… ")


def local_place() -> dict:
    """The Mac's timezone, and the country it's in, for the search tool's
    user_location; city and region come from RMO_CITY and RMO_REGION."""
    place: dict = {"type": "approximate"}
    zone = os.path.realpath("/etc/localtime").partition("zoneinfo/")[2]
    if zone:
        place["timezone"] = zone
        try:
            for row in Path("/usr/share/zoneinfo/zone.tab").read_text().splitlines():
                cols = row.split("\t")
                if len(cols) >= 3 and cols[2] == zone:
                    place["country"] = cols[0]
                    break
        except OSError:
            pass
    if CITY:
        place["city"] = CITY
    if REGION:
        place["region"] = REGION
    return place


def web_search_tool() -> dict:
    tool = {"type": SEARCH_TOOL, "name": "web_search", "max_uses": MAX_SEARCHES}
    if len(place := local_place()) > 1:
        tool["user_location"] = place
    return tool


class Line(NamedTuple):
    """Something for RMO to say or a sound for it to play, and the move to
    make as it starts. A line has words or a sound, never both; with neither,
    the reply asked for a move with nothing to hear after it."""

    text: str
    move: str | None = None
    sound: str | None = None

    def heard(self) -> str:
        """What there is to hear of it: its words, or its sound, as its tag."""
        return f"[sound: {self.sound}]" if self.sound else self.text

    def written(self) -> str:
        """As Claude wrote it, for the history: seeing its own tags there is
        what keeps Claude using them."""
        return f"[{self.move}] {self.heard()}".strip() if self.move else self.heard()


class _Lines:
    """Streamed text in, lines for the voice out: a sentence at a time, short
    ones joined onto the next, each with the move its tag asked for. A sound
    tag is a line of its own, in its place among the sentences. Holds back
    a reply that starts like the quiet marker or the look marker until it's
    clear whether it is one. [remember: ...] and [forget: ...], and
    [timer: ...], [remind: ...] and [cancel: ...], are taken out and listed in
    `memos`."""

    def __init__(self, tags: frozenset[str] = frozenset(TAGS), sounds: frozenset[str] = frozenset()) -> None:
        self.tags = tags
        self.sounds = sounds
        self.buf = ""
        self.held = ""
        self.move: str | None = None  # the tag waiting for its line
        self.joke = False
        self.memos: list[tuple[str, str]] = []  # ("remember", the note), ("timer", "300 | pasta")
        self.decided = False
        self.quiet = False  # the reply is the quiet marker: the message wasn't for RMO
        self.invoke_tail = False  # stray tool markup after the spoken reply
        self.look = False  # the reply is the look marker: RMO needs a picture to answer
        self.back = False  # the reply is the think-back marker: RMO needs today's talk to answer

    def feed(self, text: str) -> list[Line]:
        if self.quiet or self.look or self.back or self.invoke_tail:
            return []
        self.buf += text
        # Some replies trail off into repeated literal tool calls. The opening
        # can straddle chunks. Keep the spoken prefix and ignore the entire tail.
        if "<invoke name=" in self.buf:
            self.buf = self.buf.partition("<invoke name=")[0]
            self.invoke_tail = True
        if not self.decided:
            # Only a reply that starts like the marker is held back, so a normal
            # reply's first sentence isn't delayed.
            head = self.buf.lstrip().lower()
            for marker in (QUIET_MARKER, LOOK_MARKER, THINK_MARKER):
                if head.startswith(marker):
                    self.quiet, self.look, self.back = (marker == m for m in (QUIET_MARKER, LOOK_MARKER, THINK_MARKER))
                    return []
                if marker.startswith(head):  # could still be the marker
                    return []
            self.decided = True
        self.memos += [(kind.lower(), note.strip()) for kind, note in _MEMO.findall(self.buf)]
        rest = _MEMO.sub(" ", self.buf)
        # Text after a "[" waits for its "]": a full stop inside a tag must not
        # cut the tag in two and have half of it read out.
        cut = rest.rfind("[")
        if cut < 0 or "]" in rest[cut:]:
            cut = len(rest)
        ready, waiting = rest[:cut], rest[cut:]
        out: list[Line] = []
        # A sound plays where its tag stands. Everything written before the
        # tag is said first, even a short line or half a sentence, and the
        # sound takes a move tag that was still waiting for its words.
        while m := _SOUND.search(ready):
            before, name, ready = ready[:m.start()], name_of(m.group(1)), ready[m.end():]
            if name not in self.sounds:
                log.info("the reply asked for a sound RMO doesn't have: %s", name)
                ready = f"{before} {ready}"
                continue
            lines, unfinished = self._sentences(before)
            text = self._take(unfinished)
            out += lines + ([self._line(text)] if text else []) + [self._line("", name)]
        lines, ready = self._sentences(ready)
        self.buf = ready + waiting
        return out + lines

    def _sentences(self, text: str) -> tuple[list[Line], str]:
        """The finished sentences at the start of `text` as lines, and what is
        left of it after them. A sentence too short to voice alone is held for
        the next line."""
        out = []
        while m := _SENTENCE_END.match(text):
            text = text[m.end():]
            words = self._take(m.group(1))
            if len(words.split()) < MIN_WORDS:
                self.held = words
                continue
            out.append(self._line(words))
        return out, text

    def flush(self) -> list[Line]:
        """Everything not yet said, short or not: at the end of the reply, and
        before a search, so the line before it isn't held for the search."""
        if not self.decided and not self.look and not self.back and self.buf.strip():
            self.quiet = True  # cut off partway through a marker ("[qui")
        if self.quiet or self.look or self.back:
            return []
        # A tag that never closed (the reply was cut off) is not read out.
        text, self.buf = self._take(re.sub(r"\[[^\]]*$", "", self.buf)), ""
        return [self._line(text)] if text or self.move else []

    def _take(self, raw: str) -> str:
        """A piece of the reply as the voice should read it, joined to any
        short line held before it. Its tag, if it has one, is noted."""
        for tag in _TAG.findall(raw):
            if tag.lower() == "joke":
                self.joke = True
            if self.move is None and tag.lower() in self.tags:
                self.move = tag.lower()
        return f"{self.held} {speakable(raw)}".strip()

    def _line(self, text: str, sound: str | None = None) -> Line:
        line = Line(text, self.move, sound)
        self.held, self.move = "", None
        return line


class _Interrupted(Exception):
    """Leave the reply through its history cleanup, before acting on tags."""


# One active stream and one abandoned read. Never open a third stream
# inline: that would block the very thread that handles interruptions.
_READERS = threading.BoundedSemaphore(2)
_POLL_S = 0.05


def _events(open_stream, check):
    """Yield (event, None), then (None, final message). While waiting for
    network I/O, poll the app on the caller's thread.
    Only the reader touches the SDK stream, even when the app moves on."""
    if check is None:
        with open_stream() as stream:
            for event in stream:
                yield event, None
            final = stream.get_final_message()
        yield None, final
        return

    readers = _READERS
    inbox = queue.Queue(maxsize=8)
    done = threading.Event()

    def send(item):
        while not done.is_set():
            try:
                inbox.put(item, timeout=_POLL_S)
                return True
            except queue.Full:
                pass
        return False

    def receive():
        try:
            with open_stream() as stream:
                events = iter(stream)
                while not done.is_set():
                    event = next(events, None)
                    if event is None:
                        break
                    if not send((event, None)):
                        return
                if done.is_set():
                    return
                final = stream.get_final_message()
            send((None, final))
        except Exception as exc:
            send(exc)
        finally:
            readers.release()

    while not readers.acquire(timeout=_POLL_S):
        check()  # waiting for a reader, no request sent yet
    try:
        check()
        threading.Thread(target=receive, name="rmo-stream", daemon=True).start()
    except BaseException:
        readers.release()
        raise
    try:
        while True:
            try:
                item = inbox.get(timeout=_POLL_S)
            except queue.Empty:
                check(awaiting_verdict=True)
                continue
            if isinstance(item, Exception):
                raise item
            yield item
            if item[1] is not None:
                return
    finally:
        done.set()  # a blocked SDK read exits its context when it returns


class Brain:
    def __init__(self, notes: Notes, timers: Timers, faces: Faces | None = None, voices: Voices | None = None,
                 model: str = MODEL, effort: str = EFFORT, tags: list[str] | None = None,
                 forecast: Forecast | None = None, sounds: list[str] | None = None, words: Words | None = None,
                 riddles: Riddles | None = None, trivia: Trivia | None = None, daily: Daily | None = None,
                 me: Notes | None = None, days: Days | None = None, diary: Diary | None = None,
                 messages: Messages | None = None, social=None, likes: Likes | None = None,
                 earlier: Earlier | None = None):
        """`notes` is where RMO keeps what it remembers (see memory.py),
        `timers` its timers and reminders (see timers.py), `faces` the faces
        it was asked to learn (see faces.py; without it RMO knows nobody by
        sight) and `voices` the voices (see voices.py; without it, nobody by
        sound). `tags` are the moves the robot can make (see moves.py); none
        by default. `forecast` is the forecast for home (see weather.py);
        without it RMO searches the web for the weather. `sounds` are the
        names of the clips RMO can play (see sounds.py); none by default.
        `words` are the family's own words (see words.py); none without it.
        `riddles` are the riddles RMO can tell (see riddles.py); without
        them, or with an empty bank, it is told nothing about riddles.
        `trivia` is the trivia game and its question writer (see trivia.py);
        without it RMO makes up trivia as it goes, like anything else.
        `daily` is the question RMO's voice asks one person once a day (see
        daily.py); without it, it asks none. `me` is what RMO has decided
        about itself, kept like the notes (memory.py's SELF_PATH). `days` is
        each day's talk on disk and `diary` the entries written from it (see
        diary.py): with `days`, a restart starts from today's last exchanges.
        `messages` are the messages the family left for RMO to pass on (see
        messages.py); without them it is told nothing about such messages."""
        self.client = anthropic.Anthropic()
        self.social = social
        self.conversation = None
        self.on_social = None
        self.daily = daily
        # How many words of the last reply, at its end, are the daily question (see `cut_short`).
        self._daily_words = 0
        self.words = words
        self.riddles = riddles if riddles is not None and riddles.bank else None
        self.trivia = trivia
        # What the voice says by itself after the reply being made: a trivia question, or that one is on its way.
        self._after: list[str] = []
        # The last thing said ended with a trivia question from the voice: in a reply, or by itself. If it was
        # talked over before its end, the question isn't asked yet (see `cut_short` and `trivia_cut_off`).
        self._asked_after = self._asked_by_itself = False
        self._cut_off = None  # the question the voice asked by itself that was talked over, until it is asked again
        self.model = model
        self.effort = effort
        self.tags = frozenset(tags or ())
        self.sounds = frozenset(sounds or ())
        self.notes = notes
        self.timers = timers
        self.messages = messages
        self.faces = faces
        self.voices = voices
        self._place = Place()  # where the last line the voice named came from
        self.forecast = forecast
        # The words of the last reply, as the app took them for the voice: `cut_short` works out from them what nobody heard.
        self._said = ""
        # While RMO is learning a voice: whose, and the lines heard for it so far.
        self._lesson: tuple[str, list] | None = None
        # How to take back each thing the last reply changed (a note, a timer,
        # a face, a voice: saved, set, learned, forgotten or cancelled), in the
        # order done.
        self._undo: list[Callable[[], object]] = []
        self.system = system_prompt(list(tags or ()), forecast is not None, sorted(self.sounds),
                                    self.riddles is not None, self.trivia is not None and not social,
                                    messages is not None, likes is not None,
                                    days is not None and earlier is not None and not social)
        self._enable_conversation()
        self.tools = [web_search_tool()]
        self.me, self.days, self.diary = me, days, diary
        self.likes = likes  # what RMO is into lately (likes.py); None: it keeps none
        self.earlier = earlier  # a few lines about today's talk before the history (diary.py); None: none are kept
        self.history: list[dict] = []
        self._logged = False  # whether the last turn in the history was written to `days`
        if days is not None and not social:
            for item in days.recent(HISTORY_TURNS):
                self.history += [{"role": "user", "content": item["user"] + EARLIER.format(at=clock(item.get("at")))},
                                 {"role": "assistant", "content": item["reply"] or "..."}]
            if self.history:
                log.info("picked up %d exchanges from earlier today", len(self.history) // 2)
        # time.monotonic() when RMO last finished speaking; the app sets it.
        self.spoke_at: float | None = None
        # Whether RMO is dancing along to music right now (dance.py); the app sets it.
        self.dancing: Callable[[], bool] | None = None
        # RMO's ear for sounds that aren't talk (ear.py), set by the app. Without it RMO can't say what a sound was.
        self.ear = None
        self.mark_jokes = False
        # RMO's passing mood from its own gestures (expression.py), set by the app when expression is on
        # outside the household trial. Claude is told how its last line felt; nothing of it is kept.
        self.mood = None

    def _enable_conversation(self):
        if self.social and not self.conversation and os.getenv("RMO_PHASE_1B1") == "1":
            self.conversation = Conversation(self.social.clock)
            self.system += """
## CURRENT SESSION
The latest turn's address decision takes priority over general silence advice. When marked directed,
answer it even if the name or the speaker is uncertain. Do not require another introduction.
Use session timing and gesture feedback as the only evidence about startup, wake events and motion.
Use what you know, distinguish pretending from observing, and do not diagnose hardware.
"""

    def _context(self, interrupting: bool, named: bool, saw: bool | None = None, who: str = "",
                 more: bool = False) -> str:
        now = datetime.now().strftime("%A, %B %-d, %Y, %-I:%M %p")
        if self.spoke_at is None:
            last = "You haven't spoken yet."
        else:
            s = round(time.monotonic() - self.spoke_at)
            last = f"You last spoke {s} seconds ago." if s < 120 else f"You last spoke {s // 60} minutes ago."
        if more:
            last += MORE_SAID
        elif interrupting:
            last += (" Someone just spoke before you had finished answering, so you stopped. This message is what"
                     " they said; its first words may be missing, and it may not be for you.")
        if not named:
            last += " This message came without your name."
        if self.dancing is not None and self.dancing():
            last += DANCING_NOW
        if saw:
            last += (" You looked: the picture with this message is what your camera sees right now."
                     " Answer from it, without writing [look].")
        elif saw is False:
            last += " You tried to look, but your camera gave no picture. Say that you can't see right now."
        forecast = self.forecast.in_words() if self.forecast else ""
        if self.social:
            # Never expose the mixed legacy diary, notes, messages or timers.
            current = f" Speaking with {self.social.person}." if self.social.person else " Audience uncertain."
            context = [forecast]
            if self.mark_jokes:
                context.append(MARK_JOKES)
            if self.conversation:
                context.append(self.conversation.context())
            if self.social.person and not self.social.restrained:
                if self.riddles:
                    context.append(self.riddles.listing(GUESS_S))
                if isinstance(self.trivia, SessionTrivia):
                    context.extend([SESSION_GAME, self.trivia.listing(GUESS_S)])
                if self.social.optional and isinstance(self.diary, Diary):
                    context.append(self.diary.for_audience(self.social.person))
            return "\n".join([f"Current local time: {now}. {last}{current}{who}{self.social.guidance()}",
                              *filter(None, context)])
        words = f"\n{self.words.listing()}" if self.words else ""
        riddles = "\n".join(part for part in (self.riddles.listing(GUESS_S) if self.riddles else "",
                                              self.trivia.listing(GUESS_S) if self.trivia else "") if part)
        mine = f"\n{self._self_now()}" if self.me is not None else ""
        if self.likes is not None:
            mine += f"\n{self.likes.listing()}"
        diary = f"\n{self.diary.listing()}" if self.diary is not None else ""
        # The lines leave most of the day out. Where RMO can think back they must not read as all there is:
        # told so, it answered "Armo does not remember" on the robot without thinking back (2026-12-17).
        more = {"more": "they leave most of it out, and thinking back brings the rest"} if self.recalls else {}
        if self.earlier is not None and (today := self.earlier.listing(**more)):
            diary += f"\n{today}"
        left = f"\n{self.messages.listing()}" if self.messages is not None else ""
        mood = self.mood.note() if self.mood is not None else ""
        if mood:
            mood += " It is a passing feeling of your own: never save it as a note."
        return (f"Current local time: {now}. {last}{who}{mood}{self._notes_now()}{mine}{diary}{words}{left}"
                f"\n{self.timers.listing()}"
                + (f"\n{forecast}" if forecast else "") + (f"\n{riddles}" if riddles else "")
                + (f"\n{MARK_JOKES}" if self.mark_jokes else ""))

    def _word(self, what: str, change: Callable[[], str | None]) -> None:
        """Change the household words as a reply's tag asked (`change` returns
        why it couldn't), and note in `_undo` how to put them back as they were."""
        if self.words is None:
            return
        try:
            before = self.words.load()
            why = change()
            log.info("%s: %s", what, why or "kept")
            if why is None:
                self._undo.append(lambda: self.words.save(before))
        except OSError as e:
            log.error("couldn't change the words: %s", e)

    def _respell(self, memos: list[tuple[str, str]]) -> None:
        """Do what the [say: word | spelling by sound] tags among `memos`
        ask. They count as they are written, not at the end of the reply
        like the other tags: the sentences after the tag are then said the
        new way, which is how the person hears whether it is right."""
        for kind, text in memos:
            if kind == "say":
                word, _, sound = text.partition("|")
                self._word(f"how to say {word.strip()}", lambda: self.words.learn(word, say_as=sound))

    def _notes_now(self) -> str:
        """The notes as the file has them at this moment, for the message that
        carries the time: what was just saved, forgotten or edited by hand is
        what Claude sees next, and the cached system prompt never changes."""
        notes = self.notes.load()
        if not notes:
            return "\nYour notes: none yet."
        full = " They are full: you can't save another." if len(notes) >= self.notes.max_notes else ""
        return f"\nYour notes ({len(notes)} of {self.notes.max_notes}).{full}\n" + "\n".join(f"- {n}" for n in notes)

    @property
    def recalls(self) -> bool:
        """RMO can think back over today: it keeps today's talk, outside the household trial."""
        return self.days is not None and self.earlier is not None and not self.social

    def _today(self) -> str:
        """Today's talk as RMO is shown it when it thinks back: the newest
        BACK_EXCHANGES, and of those as many of the newest as fit BACK_CHARS."""
        rows = [f"[{clock(item.get('at'))}] Person: {item['user']}\nArmo: {item['reply']}"
                for item in self.days.today()[-BACK_EXCHANGES:]]
        while rows and sum(map(len, rows)) + len(rows) > BACK_CHARS:
            rows.pop(0)
        return "\n".join(rows)

    def _self_now(self) -> str:
        """What RMO has decided about itself, as the file has it now."""
        facts = self.me.load()
        if not facts:
            return "About you: nothing decided yet."
        full = " The list is full: you can't keep another." if len(facts) >= self.me.max_notes else ""
        return f"About you ({len(facts)} of {self.me.max_notes}).{full}\n" + "\n".join(f"- {f}" for f in facts)

    def _like(self, kind: str, text: str) -> None:
        """Notice a like, let one go, or keep one for good among the favorites
        (likes.py), and note in `_undo` how to put the likes back as they were."""
        before = self.likes.load()
        if kind == "like":
            if why := self.likes.add(text, self.me.load() if self.me is not None else ()):
                log.info("like not noticed: %s", why)
                return
            log.info("into lately: %s", text)
        elif kind == "drop like":
            if not self.likes.drop(text):
                log.info("no such like to let go: nothing changed")
                return
            log.info("gone off: %s", text)
        else:
            like = self.likes.keepable(text)
            if isinstance(like, str) or self.me is None:
                log.info("like not kept for good: %s", like if isinstance(like, str) else "no favorites to join")
                return
            if why := self.me.add(like.text):
                log.info("like not kept for good: favorites %s", why)
                return
            self.likes.drop(like.text)
            log.info("kept for good, after %d days: %s", (self.likes.today() - like.day).days, like.text)
            self._undo.append(lambda like=like: self.me.forget(like.text))
        self._undo.append(lambda: self.likes.write(before))

    def _keep(self, memos: list[tuple[str, str]], asked: float | None = None) -> None:
        """Do what the note and timer tags at the end of a reply asked, and
        note in `_undo` how to take each back. Forgets and cancels go first,
        so a changed fact or timer can replace its old one even when they are
        full, and a riddle that is done can make way for the next one. A
        timer's seconds count from `asked`."""
        def first(memo: tuple[str, str]) -> bool:
            return memo[0] in ("forget", "forget diary", "cancel", "forget word") or (memo[0] == "riddle" and memo[1].lower() == DONE)

        try:
            for kind, text in sorted(memos, key=lambda memo: not first(memo)):
                if kind == "forget":
                    # The words of a forgotten note stay out of the log.
                    gone = self.notes.forget(text)
                    log.info("notes forgotten: %d", len(gone))
                    self._undo.append(lambda gone=gone: [self.notes.add(note) for note in gone])
                elif kind == "remember":
                    if why := self.notes.add(text):
                        log.info("note not saved: %s", why)
                    else:
                        log.info("remembered: %s", text)
                        self._undo.append(lambda text=text: self.notes.forget(text))
                elif kind == "self" and self.me is not None:
                    if why := self.me.add(text):
                        log.info("not kept about itself: %s", why)
                    else:
                        log.info("decided about itself: %s", text)
                        self._undo.append(lambda text=text: self.me.forget(text))
                elif kind in ("like", "drop like", "keep like") and self.likes is not None:
                    self._like(kind, text)
                elif kind == "forget diary" and self.diary is not None:
                    gone = self.diary.forget(text)
                    log.info("diary lines forgotten: %d", sum(map(len, gone.values())))
                    if gone:
                        self._undo.append(lambda gone=gone: self.diary.put_back(gone))
                elif kind == "cancel":
                    gone = self.timers.cancel(text)
                    log.info("cancelled: %s", ", ".join(item.name for item in gone) or "nothing")
                    self._undo.append(lambda gone=gone: self.timers.put_back(gone))
                elif kind in ("timer", "remind"):
                    item = self.timers.set(kind, text, asked)
                    if isinstance(item, str):
                        log.info("%s not set (%s): %s", kind, item, text)
                    else:
                        log.info("set: %s, due in %.0fs", item.name, item.at - self.timers.now())
                        self._undo.append(lambda item=item: self.timers.drop(item))
                elif kind == "passed on" and self.messages is not None:
                    if message := self.messages.pass_on(text):
                        log.info("message %d passed on: from %s, for %s", message.id, message.sender, message.to)
                        self._undo.append(lambda message=message: self.messages.put_back(message))
                    else:
                        log.info("no waiting message with the number %s: nothing marked", text)
                elif kind == "word":
                    word, _, means = text.partition("|")
                    self._word(f"the word {word.strip()}", lambda: self.words.learn(word, means))
                elif kind == "forget word":
                    self._word(f"forgetting the word {text}", lambda: self.words.forget(text))
                elif kind == "riddle" and self.riddles is not None:
                    before = self.riddles.state()
                    if text.lower() == DONE:
                        self.riddles.done()
                        log.info("riddle: done")
                    elif why := self.riddles.tell(text):
                        log.info("riddle not told (%s): %s", why, text)
                        continue
                    else:
                        log.info("riddle told: number %s. Listening for guesses", self.riddles.open.id)
                        if self.trivia is not None and self.trivia.game is not None:  # one game at a time
                            state = self.trivia.state()
                            self._undo.append(lambda state=state: self.trivia.restore(state))
                            self.trivia.stop()
                    self._undo.append(lambda before=before: self.riddles.restore(before))
                elif kind == "players" and self.trivia is not None:
                    # Only people whose voice RMO knows, by the name it is kept under; "everyone" is none of them.
                    known = {name.casefold(): name for name in (self.voices.names() if self.voices else ())}
                    said = [known[part] for part in (" ".join(p.split()).casefold() for p in re.split(r",|\band\b", text))
                            if part in known]
                    before, self.trivia.players = self.trivia.players, list(dict.fromkeys(said))
                    self._undo.append(lambda before=before: setattr(self.trivia, "players", before))
                    log.info("trivia: %d players named", len(self.trivia.players))
                elif kind == "trivia" and self.trivia is not None:
                    what, _, wishes = (part.strip() for part in text.partition("|"))
                    if not what:
                        log.info("trivia: a tag with no topic, nothing done")
                        continue
                    before = self.trivia.state()
                    self._undo.append(lambda before=before: self.trivia.restore(before))
                    if what.lower() == STOP:
                        self.trivia.stop()
                        log.info("trivia: stopped")
                    elif what.lower() == ANSWERED:
                        self.trivia.answered()
                        log.info("trivia: question answered")
                    else:
                        if what.lower() != NEXT:
                            self.trivia.play(what, wishes)
                            if self.riddles is not None and self.riddles.open is not None:  # one game at a time
                                state = self.riddles.state()
                                self._undo.append(lambda state=state: self.riddles.restore(state))
                                self.riddles.done()
                        if self.trivia.game is None:
                            log.info("trivia: asked for the next question with no game on")
                            continue
                        question = self.trivia.next()
                        log.info("trivia: %s", "question asked. Listening for answers" if question
                                 else "no question ready, saying that some are being thought up")
                        if isinstance(self.trivia, SessionTrivia) and not question:
                            self._after.append(NO_QUESTIONS if self.trivia.failed else
                                               "Give me a little time, then say Armo, next question.")
                        else:
                            self._after.append(question.ask if question else random.choice(THINKING_UP))
                        self._asked_after = question is not None
        except OSError as e:
            log.error("couldn't change the notes: %s", e)

    def take_back(self) -> None:
        """Undo what the last reply saved, set, learned, forgot or cancelled,
        last thing first."""
        try:
            for undo in reversed(self._undo):
                undo()
        except OSError as e:
            log.error("couldn't take everything back: %s", e)
        if self._undo:
            log.info("taken back: %d things the last reply did", len(self._undo))
        self._undo = []

    def boundary(self, text, audio, eyes):
        """Apply an already gated local boundary even if playback was just interrupted."""
        timing = {}
        _, _, whose = self._whose_voice(audio, timing)
        self._who(eyes, timing)
        self._social_turn(text, whose, timing, False)
        self._logged = False
        self._undo = []

    def _social_turn(self, user_text, whose, timing, interrupting, named=True):
        social = self.social
        face = timing.pop("sole_face", None)
        familiar = bool(self.conversation and self.conversation.matches(whose, face))
        kind = social.turn(user_text, whose, bool(whose and face == whose), interrupting, familiar=familiar)
        if self.conversation:
            names = self.voices.names() if self.voices and not named else ()
            self.conversation.begin(user_text, whose, face, social, named, interrupting, names)
            # A public app update needs a fresh voice match on this directed turn.
            # Never use the conversational anchor or a name inherited from a prior turn.
            if whose and self.conversation.direct and not (social.silent or social.restrained):
                timing["update_recipient"] = whose
        if not social.continuing or social.silent or social.restrained:
            self.history.clear()
        if not social.continuing or kind == "decline" or (social.silent and not social.restrained):
            if self.riddles:
                self.riddles.done()
            if self.trivia:
                self.trivia.stop()
                self.trivia.players = []
        if social.restrained or social.silent:
            self.rest()
            self.stop_learning()
        if self.on_social:
            self.on_social(social)

    def _allowed_memo(self, memo, user_text):
        kind, value = memo
        if kind == "trivia":
            social = self.social
            if not (isinstance(self.trivia, SessionTrivia) and social.person
                    and not social.restrained and not social.silent and social.reason != "interrupted"):
                return False
            words = normalized(user_text)
            active = self.trivia.game is not None and social.continuing
            if value.lower() in (STOP, ANSWERED):
                return active
            if value.lower() == NEXT:
                return active and bool(_NEXT.fullmatch(words))
            topic, _, wishes = value.partition("|")

            # No model-selected personal context in a separate writer request.
            def literal(part):
                fragment = re.escape(part.strip())
                return bool(part.strip() and re.search(rf"(?<!\w){fragment}(?!\w)", user_text, re.I))

            return bool(_PLAY_TRIVIA.match(words) and len(value) <= 160
                        and literal(topic) and (not wishes.strip() or literal(wishes))
                        and topic.strip().lower() not in (STOP, ANSWERED, NEXT))
        active = kind == "riddle" and value.lower() == DONE and self.riddles and self.riddles.open
        return self.social.allow_memo(kind, active)

    def reply(self, user_text: str, timing: dict | None = None, interrupting: bool = False, named: bool = True,
              eyes=None, see: bool = False, audio=None, ended: float | None = None,
              degrees: float | None = None, interrupted: Callable[[], bool] | None = None,
              stopping: Callable[[], bool] | None = None, more: bool = False) -> Iterator[Line]:
        """Yield RMO's reply a line at a time, as it streams in. Yields
        nothing, and sets timing["quiet"], when Claude decides the message
        wasn't meant for RMO. On a search turn timing gets "search" and
        "answer": seconds from the request to the first search and to the first
        words after it. `interrupting` tells Claude this message cut RMO off;
        `named` says whether the message had RMO's name in it. `more`: the
        message was said before RMO had made a sound in reply to the one
        before it, and belongs with that one (the app's `_more`). The optional
        `interrupted` callback checks for a real interruption on the caller's
        thread, including during a network wait. `stopping` ends the wait
        even without a verdict. timing["answered"] tells the gate whether
        there was an answer to interrupt.

        `eyes` is RMO's camera, as the app hands it over (without it RMO sees
        nothing and knows nobody by sight):
          eyes.frame()   what the camera sees now, for faces.py. Read once per
                         message, on this Mac, to tell Claude who is there.
          eyes.look()    one picture as a JPEG, or None if it couldn't. Called
                         at most once: before the request when `see` (the
                         message is said to RMO by name and plainly asks it to
                         look: gate.py's `asks_to_look`); or when Claude's
                         reply starts with LOOK_MARKER, and Claude is then
                         asked again with the picture. So any other message
                         gets a picture only after Claude has judged that it
                         is for RMO.
          eyes.frames()  a second's worth of frames, to learn a face from.
        `audio` is the sound of the message (mono float32 at voices.py's
        RATE), for voices.py to tell Claude whose voice it is in; without it
        Claude is told nothing about voices. It goes no further than this Mac.
        `ended` is when the message's speech ended (time.monotonic()) and
        `degrees` which way it came from, as the mic chip had it (None: no
        reading): a message too short to tell by its voice keeps the name of
        the one before it from the same direction (voices.py's `Place`).
        timing gets "looking", the seconds a picture took, "asked_to_look",
        how far into the request Claude asked, and "faces" and "voice", the
        seconds spent finding out who is there and who is speaking.

        The turn is added to the history when the generator finishes (or is
        closed early, with whatever was said)."""
        timing = timing if timing is not None else {}
        said: list[Line] = []
        kept: list[str] = []  # the memory, timer and face tags acted on, as written
        led: list[str] = []  # and the [say: ...] tags, which go first in a reply
        self._undo, self._after = [], []
        self._asked_after = self._asked_by_itself = False
        self._daily_words = 0
        own = None  # how many of the lines said are Claude's (and the face and voice lines); the rest the voice added
        asked = self.timers.now()  # "five minutes" starts here, not when the reply ends
        # None: RMO didn't look. True: a picture goes with the message. False: the camera gave none.
        saw: bool | None = None
        picture: bytes | None = None
        lines = _Lines(self.tags, self.sounds)
        in_voice = ""
        evaluated = complete = local_only = False

        def has_answer() -> bool:
            # Starting a search normally produces a spoken announcement,
            # even if no text has arrived yet.
            return bool(said or (not lines.quiet and (lines.decided or lines.look or lines.back or "search" in timing)))

        def check(*, awaiting_verdict=False):
            # A shutdown abandons even an undecided request. For speech we
            # still need to know whether the line stopped an actual answer.
            if stopping and stopping():
                raise _Interrupted
            if interrupted and interrupted() and (not awaiting_verdict or lines.quiet or has_answer()):
                raise _Interrupted

        poll = check if interrupted or stopping else None
        t0 = time.monotonic()
        try:
            check()
            speaker, in_voice, whose = self._whose_voice(audio, timing, ended, degrees)
            if self.social:
                timing.pop("sole_face", None)
            who = self._who(eyes, timing) + speaker
            if self.social:
                self._social_turn(user_text, whose, timing, interrupting, named)
                evaluated = True
                if self.social.silent:
                    lines.quiet = True
                    return
                who = ""  # no roster, inherited voice, or bystander names
                local = self.conversation and (self.conversation.repeat or self.conversation.local(user_text))
                demo = (self.conversation.demonstration(user_text)
                        if self.conversation and not self.social.restrained else None)
                if demo and demo in self.tags:
                    local = {"yes": "I'll try a nod.", "no": "I'll try shaking my head."}.get(
                        demo, f"I'll try to {demo}.")
                else:
                    demo = None
                if local:
                    check()
                    local_only = True
                    said.append(Line(local, demo))
                    yield said[-1]
                    check()
                    complete = True
                    return
            if self.ear is not None and asks_to_listen(user_text):
                check()  # like a look: not for a line someone has already spoken over
                who += heard_note(self.ear.listen(timing))
            if see and eyes is not None:
                check()
                picture = self._take(eyes, timing)
                saw = picture is not None
            if self.social:
                check()  # recognition or media capture may have outlasted the turn
            final = yield from self._ask(self._messages(user_text, picture, interrupting, named, saw, who, more), lines,
                                         said, timing, t0, poll)
            if lines.look and saw is None and eyes is not None:
                check()
                timing["asked_to_look"] = timing.pop("first_token", time.monotonic() - t0)
                picture = self._take(eyes, timing)
                saw, lines = picture is not None, _Lines(self.tags, self.sounds)
                if self.social:
                    check()
                final = yield from self._ask(self._messages(user_text, picture, interrupting, named, saw, who, more), lines,
                                             said, timing, t0, poll)
            if lines.back and self.recalls:
                # RMO needs today's talk word for word: it says that it is thinking back, and is asked again with
                # the day's file beside the message (diary.py's `Days.today`). Once per message.
                check()
                said.append(Line(random.choice(THINKING_BACK)))
                yield said[-1]
                check()
                talk = self._today()
                log.info("thinking back over today: %d characters of talk", len(talk))
                lines = _Lines(self.tags, self.sounds)
                again = self._messages(user_text, picture, interrupting, named, saw, who, more)
                again[-1]["content"] += THOUGHT_BACK.format(talk=talk) if talk else THOUGHT_BACK_NOTHING
                final = yield from self._ask(again, lines, said, timing, t0, poll)
            # A directed question must not disappear because the model abstained.
            # One text-only retry. Never repeat a tool, a capture or a side effect.
            if (self.conversation and self.conversation.retry and lines.quiet and not said
                    and saw is None and "search" not in timing and not who):
                check()
                timing["direct_retry"] = True
                lines = _Lines(frozenset(), frozenset())
                retry = self._messages(user_text, None, interrupting, named, None,
                                       " Answer the last question in plain words now. No tags or actions.")
                final = yield from self._ask(retry, lines, said, timing, t0, poll, plain=True)
                lines.memos.clear()
            tail = lines.flush()
            for line in self._output(tail, said):
                said.append(line)
                yield line
            if final is not None and final.stop_reason == "refusal" and not said:
                said.append(Line("Hmm. Armo can't talk about that one."))
                yield said[-1]
            check()
            # Notes, timers and faces change only here: Claude has finished the
            # reply and it has words in it. A quiet turn stores and sets
            # nothing, and neither does a reply whose stream was cut off. If
            # it then turns out nobody heard a word of it, `cut_short` takes
            # these back. What the camera saw never becomes a note.
            # A lone [trivia: next] supplies its own spoken line from the active
            # game. No other tag may act without words from Claude.
            if self.social:
                lines.memos = [m for m in lines.memos if self._allowed_memo(m, user_text)]
                if sum(k in ("trivia", "riddle") for k, _ in lines.memos) > 1:
                    lines.memos = [m for m in lines.memos if m[0] not in ("trivia", "riddle")]
            direct_next = (not said and self.trivia is not None and self.trivia.game is not None
                           and [(k, t.lower()) for k, t in lines.memos] == [("trivia", NEXT)])
            if (self.conversation and self.conversation.direct and not direct_next
                    and not any(line.text for line in said)):
                # No side effects from a discarded response (including a lone memo).
                check()
                lines.quiet = False
                lines.memos.clear()
                local_only = True
                said.append(Line("Armo needs a little more detail." if self.social.restrained else
                                 self.conversation.fallback(user_text)))
                yield said[-1]
                check()
                complete = True
                return
            if direct_next or any(line.text for line in said):
                memos = [memo for memo in lines.memos if saw is None or memo[0] != "remember"]
                # A reply that ends by asking the players something ("Want the next one?") waits for their
                # answer: the voice doesn't start the next question on top of it. The open one is closed.
                if said and said[-1].text.rstrip().endswith("?") and ("trivia", NEXT) in [(k, t.lower()) for k, t in memos]:
                    log.info("trivia: the reply asked the players something and asked for the next question too:"
                             " waiting for their answer")
                    memos = [("trivia", ANSWERED) if (k, t.lower()) == ("trivia", NEXT) else (k, t) for k, t in memos]
                self._keep(memos, asked)
                kept = [f"[{kind}: {text}]" for kind, text in memos if kind != "say"]
                led = [f"[say: {text}]" for kind, text in memos if kind == "say"]
                # Faces: forgetting first, so a face can be learned again under a new name.
                for kind, name in sorted(memos, key=lambda memo: memo[0] != "forget face"):
                    if kind in ("learn face", "forget face") and self.faces is not None:
                        said.append(Line(self._face(kind, name, eyes)))
                        yield said[-1]
                for kind, name in sorted(memos, key=lambda memo: memo[0] != "forget voice"):
                    if kind in ("learn voice", "forget voice") and (line := self._voice(kind, name)):
                        said.append(Line(line))
                        yield said[-1]
                own = len(said)
                for text in self._after:  # a trivia question, in the writer's words
                    said.append(Line(speakable(text)))
                    yield said[-1]
                if not direct_next and not timing.get("direct_retry") and (ask := self._daily_question(whose, said)) is not None:
                    self.daily.asked()
                    log.info("the daily question for %s goes after this reply", whose)
                    said.append(Line(speakable(ask)))
                    self._daily_words = len(said[-1].text.split())
                    yield said[-1]
            else:
                self.take_back()  # a [say: ...] that came with no words to hear
            complete = True
        except _Interrupted:
            return
        finally:
            quiet = lines.quiet and not said
            timing["quiet"] = quiet
            timing["answered"] = has_answer()
            if self.mark_jokes and complete and lines.joke and not local_only and said:
                timing["told_joke"] = True
            # Claude sees its own tags in the history, memory and timer tags
            # included. The picture is not kept: only that RMO looked. Whose
            # voice the message was in is kept, so that a later message from
            # someone else doesn't make this one theirs.
            self._said = " ".join(line.heard() for line in said if line.heard())
            if self.social and (not evaluated or self.social.silent):
                self._logged = False
            else:
                if self.conversation and not self.social.restrained:
                    self.conversation.remember(" ".join(l.text for l in said[:own] if l.text),
                                               complete and not local_only)
                if self.social and complete and not local_only:
                    self.social.offered(self._said)
                elif self.social and not complete and isinstance(self.trivia, SessionTrivia):
                    self.trivia.stop()
                extra = [] if own is None else [BY_ITSELF.format(line=line.text) for line in said[own:]]
                response = " ".join(led + [line.written() for line in said[:own]] + kept + extra)
                owner = (self.social.person if self.social and not self.social.restrained
                         and not saw and said and not quiet and not interrupting else None)
                self._add_turn(user_text + in_voice + (LOOKED if saw else ""), QUIET_MARKER if quiet else response,
                               keep=not self.social or (complete and not local_only), audience=owner)

    @staticmethod
    def _take(eyes, timing: dict) -> bytes | None:
        t = time.monotonic()
        picture = eyes.look()
        timing["looking"] = time.monotonic() - t
        return picture

    def _who(self, eyes, timing: dict) -> str:
        """Whose faces RMO knows and who its camera sees now, for the message
        that carries the time. Worked out here, on this Mac; the frame goes no
        further. Nothing is read from the camera while RMO knows nobody."""
        if self.faces is None or eyes is None:
            return ""
        known = self.faces.names()
        seen = None
        if known:
            t = time.monotonic()
            try:
                frame = eyes.frame()
                seen = None if frame is None else self.faces.see(frame)
            except Exception as e:  # knowing who is there is a nicety: the reply goes on without it
                log.warning("couldn't tell who is there: %s", e)
            if self.social and seen and len(seen) == 1:
                timing["sole_face"] = seen[0].name
            timing["faces"] = time.monotonic() - t
            log.info("faces in view: %s (%.2fs)", "no frame" if seen is None else
                     ", ".join(f"{s.name or 'unknown'} {s.score:.2f}" for s in seen) or "none", timing["faces"])
        return " " + in_words(seen, known)

    def _face(self, kind: str, name: str, eyes) -> str:
        """Learn or forget a face, as a reply's tag asked. Returns what RMO's
        voice says about how it went."""
        name = " ".join(name.split()).strip(".!")
        if kind == "forget face":
            try:
                gone = self.faces.forget(name)
            except OSError as e:  # never say a face is forgotten while the file still has it
                log.error("couldn't forget a face: %s", e)
                return FACE_LINES["not saved"]
            log.info("faces forgotten: %d", len(gone))
            self._undo += [lambda who=who, each=each: self.faces.put_back(who, each) for who, each in gone.items()]
            return (FACE_LINES["forgot all"] if everyone(name) else FACE_LINES["forgot"].format(name=next(iter(gone)))
                    if gone else FACE_LINES["not known"])
        try:
            how, before = self.faces.learn(name, eyes.frames() if eyes is not None else [])
        except OSError as e:
            log.error("couldn't keep a face: %s", e)
            return FACE_LINES["not saved"]
        except Exception as e:
            log.warning("couldn't learn a face: %s", e)
            how, before = "no face", []
        log.info("face of %s: %s", name, "learned" if how == "ok" else f"not learned ({how})")
        if how == "ok":
            self._undo.append(lambda: self.faces.put_back(name, before))
        if how.startswith("known as "):
            return FACE_LINES["known as"].format(other=how.removeprefix("known as "))
        return FACE_LINES[how].format(name=name)

    def _daily_question(self, name: str | None, said: list[Line]) -> str | None:
        """The once-a-day question for `name`, whose voice this message is
        in, if this reply is the moment for it: they haven't been asked
        today, and nothing else is waiting on an answer or about to make a
        sound. Not while a riddle or a trivia question is open or being
        thought up, while RMO is learning a voice or dancing, or after a
        reply that itself ends with a question. Then it waits for their next
        message."""
        if self.social and (not self.social.allow_daily(name, said) or (self.trivia and self.trivia.game)):
            return None
        if self.daily is None or (ask := self.daily.question(name)) is None:
            return None
        game = ((self.riddles is not None and self.riddles.open is not None)
                or (self.trivia is not None and (self.trivia.open is not None or self.trivia.waiting)))
        dancing = (self.dancing is not None and self.dancing()) or any(line.move == DANCE_ALONG for line in said)
        last = next(line.text for line in reversed(said) if line.text)  # a sound may come after it
        if game or dancing or self._lesson is not None or last.rstrip().endswith("?"):
            return None
        return ask

    def _whose_voice(self, audio, timing: dict, ended: float | None = None,
                     degrees: float | None = None) -> tuple[str, str, str | None]:
        """Whose voices RMO knows and whose this message is in, for the
        message that carries the time; the mark the history keeps on the
        message (none when it couldn't be told); and the person's name, if
        its own sound is in the voice of someone RMO knows. Worked out here,
        on this Mac; the sound goes no further. Nothing is read from it while
        RMO knows nobody's. A message too short to tell keeps the name of
        the one before it when it ended (`ended`) a moment later, came from
        the same direction (`degrees`) and sounds most like that person: see
        voices.py's `Place`."""
        if audio is None:
            return "", "", None
        if self.voices is None:
            return NO_VOICES, "", None
        known = self.voices.names()
        heard = None
        # While a trivia question is open the line is told apart among the players (see voices.py).
        answering = self.trivia is not None and self.trivia.open is not None
        among = (self.trivia.players or known) if answering and not self.social else None
        if known:
            t = time.monotonic()
            try:
                heard = self.voices.hear(audio, among) if among else self.voices.hear(audio)
                if ended is not None:
                    heard = self._place.keep(heard, ended, degrees)
            except Exception as e:  # knowing who is speaking is a nicety: the reply goes on without it
                log.warning("couldn't tell whose voice it is: %s", e)
            timing["voice"] = time.monotonic() - t
            log.info("voice: %s (%.2fs)", "not checked" if heard is None else
                     f"{heard.name or ('too short to tell' if heard.too_short else 'unknown')}"
                     f" {heard.score:.2f}, {heard.speech_s:.1f}s of speech"
                     + (f", among {len(heard.among)} players" if heard.among else "")
                     + (", name kept from the line before" if heard.kept else "")
                     + (", scores " + " ".join(f"{name} {score:.2f}" for name, score in heard.scores.items())
                        if heard.scores else ""), timing["voice"])
        if heard is None:
            mark = ""
        elif heard.name:
            mark = (IN_PLACE if heard.kept else IN_VOICE).format(name=heard.name)
        else:
            mark = "" if heard.too_short else IN_NO_VOICE
        ask = ""
        if answering and not (heard and heard.name):
            only = self.trivia.players[0] if len(self.trivia.players) == 1 else None
            ask = f" {only} is the only player, so an answer is {only}'s." if only else WHO_ANSWERED
        # The once-a-day question goes only to someone named by their own voice, not by a kept name.
        whose = heard.name if heard and not heard.kept else None
        return " " + voice_in_words(heard, known) + ask, mark, whose

    def _voice(self, kind: str, name: str) -> str | None:
        """Forget a voice, or start learning one, as a reply's tag asked.
        Returns what RMO's voice says about it; nothing when a lesson starts,
        because the reply itself has asked the person to talk."""
        name = " ".join(name.split()).strip(" .!?\"'")
        if self.voices is None:
            return VOICE_LINES["off"]
        if kind == "forget voice":
            try:
                gone = self.voices.forget(name)
            except OSError as e:
                log.error("couldn't forget a voice: %s", e)
                return VOICE_LINES["trouble"]
            log.info("voices forgotten: %d", len(gone))
            self._undo += [lambda who=who, each=each: self.voices.put_back(who, each) for who, each in gone.items()]
            return (VOICE_LINES["forgot all"] if everyone(name) else VOICE_LINES["forgot"].format(name=next(iter(gone)))
                    if gone else VOICE_LINES["not known"])
        if not nameable(name):
            return VOICE_LINES["no name"]
        if not self.voices.room_for(name):
            return VOICE_LINES["full"]
        log.info("learning the voice of %s: listening to what is said next", name)
        self._lesson = (name, [])  # "not you", and a reply that was talked over, end it: see stop_learning
        return None

    @property
    def learning_voice(self) -> str | None:
        """Whose voice RMO is learning, if it has asked someone to talk."""
        return self._lesson[0] if self._lesson else None

    def stop_learning(self) -> None:
        """No longer listening for a voice to learn, and what was heard for it
        is dropped: when someone says "not you", when the reply that asked was
        talked over or not heard, when a timer comes due, and for a nap."""
        self._lesson = None

    def voice_sample(self, audio, started: float) -> str | None:
        """While RMO is learning a voice, a line that reached the app is for
        that: its sound is added to what was heard, and the voice is learned
        once that is enough. Returns what RMO's voice says: it worked, it
        needs more, or why it didn't. Nothing is sent to Claude, and the words
        are not kept: the history only shows that someone talked. "Not you"
        takes a learned voice back, or ends the lesson.

        None when the line is an ordinary one: RMO isn't learning a voice, or
        the person began (`started`, time.monotonic()) more than LESSON_S
        after RMO last spoke, and then the lesson is over."""
        if self._lesson is None:
            return None
        name, clips = self._lesson
        if started > (self.spoke_at or 0.0) + LESSON_S:
            log.info("nobody talked for the voice of %s: no longer listening for it", name)
            self._lesson = None
            return None
        clips = clips + [audio]
        self._undo, self._lesson = [], None
        try:
            how, before = self.voices.learn(name, clips)
        except Exception as e:
            log.warning("couldn't learn a voice: %s", e)
            how, before = "trouble", []
        log.info("voice of %s: %s after %d lines", name, "learned" if how == "ok" else f"not learned ({how})", len(clips))
        if how == "ok":
            self._undo.append(lambda: self.voices.put_back(name, before))
        elif how == "too short" and len(clips) < LESSON_LINES:
            self._lesson = (name, clips)
            how = "more"
        elif how == "too short":
            how = "gave up"
        if how.startswith("known as "):
            line = VOICE_LINES["known as"].format(other=how.removeprefix("known as "))
        elif how.startswith("unlike "):
            line = VOICE_LINES["unlike"].format(name=how.removeprefix("unlike "))
        else:
            line = VOICE_LINES[how].format(name=name)
        self._add_turn(VOICE_ONLY.format(name=name), line, keep=False)
        return line

    def _messages(self, user_text: str, picture: bytes | None, interrupting: bool, named: bool,
                  saw: bool | None, who: str = "", more: bool = False) -> list[dict]:
        """The history, then this message (with its picture, if RMO looked)
        and what goes beside it: the time, who is there, the notes, the timers."""
        content: str | list = user_text
        if picture is not None:
            data = base64.standard_b64encode(picture).decode("ascii")
            content = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": data}},
                       {"type": "text", "text": user_text}]
        return self.history + [
            {"role": "user", "content": content},
            {"role": "system", "content": self._context(interrupting, named, saw, who, more)},
        ]

    def _output(self, lines, said):
        if self.social:
            lines = self.social.filter_lines(lines, said)
        if self.conversation:
            lines = self.conversation.check_motion(lines, said)
        return lines

    def _ask(self, messages: list[dict], lines: _Lines, said: list[Line], timing: dict, t0: float, check,
             plain=False):
        """One streamed request (carried on if the server pauses it): yields
        each line as it is ready, adding it to `said`, and returns the final
        message."""
        final = None
        for _ in range(1 + MAX_RESUMES):
            open_stream = partial(
                self.client.beta.messages.stream,
                model=self.model,
                max_tokens=MAX_TOKENS,
                system=[{"type": "text", "text": self.system, "cache_control": {"type": "ephemeral"}}],
                tools=[] if plain else self.tools,
                messages=messages,
                output_config={"effort": self.effort},
                betas=[FALLBACK_BETA],
                fallbacks="default",
            )
            with closing(_events(open_stream, check)) as events:
                for event, final in events:
                    if event is None:
                        break
                    seen = len(lines.memos)
                    new = []
                    if event.type == "text":
                        timing.setdefault("first_token", time.monotonic() - t0)
                        if "search" in timing:
                            timing.setdefault("answer", time.monotonic() - t0)
                        new = lines.feed(event.text)
                    elif event.type == "content_block_start" and event.content_block.type == "server_tool_use":
                        timing.setdefault("search", time.monotonic() - t0)
                        timing.pop("answer", None)  # the answer comes after the last search
                        new = lines.flush()
                        if (not lines.quiet and not any(line.text for line in said + new)
                                and not (self.social and self.social.restrained)):
                            # Nothing said yet (a tag alone doesn't count).
                            new = [Line(random.choice(LOOKING), new[0].move if new else None)]
                    # Classify the event first. A late decision can settle
                    # the gate without applying a tag or yielding stale words.
                    if check:
                        check(awaiting_verdict=True)
                    if self.social:
                        new = self._output(new, said)
                    elif len(lines.memos) > seen:
                        self._respell(lines.memos[seen:])
                    for line in new:
                        said.append(line)
                        yield line
            if check:
                check()
            self._log(final, "asked to look" if lines.look else "thinking back" if lines.back else
                      "quiet" if lines.quiet else "")
            if final.stop_reason != "pause_turn":
                break
            # The server stopped its search loop partway: send the turn back
            # as it is and it carries on.
            messages = messages + [{"role": "assistant", "content": final.content}]
        return final

    @staticmethod
    def _log(final, what: str) -> None:
        u = final.usage
        searches = [b.input.get("query") for b in final.content
                    if b.type == "server_tool_use" and isinstance(b.input, dict)]
        # Claude decides for itself whether to think before it answers, and its first word then comes about a
        # second later (2026-12-18: 1.9 s against 0.7 in the log). So the log says when it did.
        thought = any(b.type == "thinking" for b in final.content)
        log.info("claude %s: %d in (%d cached), %d out, stop=%s%s%s%s",
                 final.model, u.input_tokens, u.cache_read_input_tokens or 0,
                 u.output_tokens, final.stop_reason, ", thought first" if thought else "",
                 f", {what}" if what else "", f", searched {searches}" if searches else "")

    @property
    def asked_something(self) -> bool:
        """What RMO last said had a question in it: a short "yes" or "no" a
        little later may be its answer (gate.py's late follow-up)."""
        return "?" in self._said

    def told_not_you(self, user_text: str) -> None:
        """Someone said RMO's last answer wasn't for it. Nothing is sent now;
        Claude sees this with the next message. Whatever that answer saved,
        set, learned, forgot or cancelled is taken back. Said while RMO was
        learning a voice, it ends that, and its own words aren't kept either:
        they may be part of what the person was telling RMO."""
        if self.conversation:
            self.conversation.reset()
            self.history.clear()
        stopped = VOICE_STOPPED.format(name=self._lesson[0]) if self._lesson else None
        self.stop_learning()
        self.take_back()
        if self._logged and self.days is not None:
            self._day("drop", self.days.drop_last)  # only talk with RMO goes to the diary
        self._add_turn(stopped or f"{user_text} [This means the line you just answered wasn't meant for you.]", QUIET_MARKER)

    @property
    def guessing(self) -> bool:
        """A riddle RMO told is open, and RMO is listening for guesses: the
        app lets them through without its name (gate.py's GUESS_S)."""
        return ((self.riddles is not None and self.riddles.open is not None and self.riddles.listening)
                or (self.trivia is not None and self.trivia.open is not None and self.trivia.listening))

    def stop_guessing(self) -> None:
        """No more guesses without RMO's name: someone said "not you", or RMO
        is going to sleep. The riddle or the trivia question stays open for
        a guess that has it."""
        if self.riddles is not None:
            self.riddles.listening = False
        if self.trivia is not None:
            self.trivia.listening = False

    def trivia_cut_off(self) -> None:
        """What `trivia_news` handed over was talked over before its end. If
        it was a question, it isn't asked yet: RMO asks it again by itself in
        the next quiet moment."""
        if self._asked_by_itself and self.trivia is not None:
            log.info("trivia: the question was talked over before its end: asking it again when it is quiet")
            self._cut_off = self.trivia.open
            self.trivia.unask(wait=True)
        self._asked_by_itself = False

    @property
    def asking(self) -> bool:
        """The last thing RMO said ended with a trivia question from its voice,
        and that question is open."""
        return ((self._asked_after or self._asked_by_itself) and self.trivia is not None
                and self.trivia.open is not None)

    def rest(self) -> None:
        """RMO is going to sleep: no guesses without its name, and nobody is
        waiting for trivia questions any more. It won't ask one on waking up."""
        self.stop_guessing()
        if isinstance(self.trivia, SessionTrivia):
            self.trivia.stop()
        elif self.trivia is not None:
            self.trivia.gave_up()

    @property
    def has_trivia_news(self) -> bool:
        """People are waiting for trivia questions, and RMO has something to
        tell them: see `trivia_news`."""
        return not self.social and self.trivia is not None and self.trivia.news() is not None

    def trivia_news(self) -> str | None:
        """What RMO's voice says by itself to people waiting for trivia
        questions: the next question now that it is written, that the writing
        failed, or, once, that it is still at it. Nothing is sent to Claude,
        which sees it in the history with the next message."""
        news = self.trivia.news() if not self.social and self.trivia is not None else None
        if news == "still":
            self.trivia.nudged()
            line = STILL_THINKING
        elif news == "ready" and (question := self.trivia.next()) is not None:
            again, self._cut_off = question == self._cut_off, None
            line = f"{random.choice(ASKING_AGAIN if again else QUESTIONS_READY)} {speakable(question.ask)}"
            self._asked_by_itself = True
            log.info("trivia: %s. Listening for answers",
                     "asking the question that was talked over again" if again else "questions ready, asking one")
        elif news == "failed":
            self.trivia.gave_up()
            line = NO_QUESTIONS
        else:
            return None
        self._undo = []  # "not you" now is about this line
        self._add_turn("[Nobody spoke. Your voice said this by itself, about the trivia questions you were thinking up.]",
                       line)
        return line

    def stopped_waiting(self, line: str) -> None:
        """The time for guessing ran out, and RMO said so by itself. Nothing
        is sent now; Claude sees it in the history with the next message."""
        self._undo = []  # "not you" now is about this line
        self.stop_guessing()
        self._add_turn("[Nobody spoke. The time for answering ran out, and your voice said this by itself.]", line)

    def stopped_dancing(self, line: str, heard: str | None = None) -> None:
        """RMO stopped dancing along to music without Claude, and its voice
        said `line`: because of what someone said (`heard`: "Armo, stop"), or
        by itself (the music stopped, or no beat was found). Nothing is sent
        now; Claude sees it in the history with the next message."""
        self._undo = []  # "not you" now is about this line
        self._add_turn(f"{heard} [You were dancing along to music. This stopped you, and your voice said the next line"
                       " by itself.]" if heard else
                       "[Nobody spoke. You were dancing along to music, and your voice said this by itself.]", line)

    def announced(self, what: str, line: str) -> None:
        """RMO said by itself that a timer or reminder came due. Nothing is
        sent now; Claude sees it in the history with the next message, so
        "thanks, Armo" or "what was that for?" makes sense to it."""
        self._undo = []  # "not you" now is about this line
        self.stop_learning()  # and "thanks" for it is no voice to learn
        if self.social:
            self._logged = False
            return
        self._add_turn(f"[Nobody spoke. Your {what} came due, and your voice said this by itself.]", line)

    def unanswered(self, user_text: str) -> None:
        """RMO was stopped before Claude was asked about this line, and more
        was said before it made a sound (the app's `_more`). The line is kept
        as it is, with no answer, so that the reply to what was said next can
        be to both."""
        self._undo = []
        self._add_turn(user_text, "")

    def cut_short(self, heard: str, unanswered: bool = False) -> None:
        """Not all of RMO's reply was heard (someone talked over it, or its
        voice failed): the history keeps only the words that played. If none
        did, what the reply saved or set is taken back: nobody heard RMO say
        so. Once a word has been heard it is kept, because anything that
        sounds like speech stops RMO, a TV included, and a timer must not
        vanish because of that. ("Not you" still takes it back.)

        What RMO was about to say next is added to the message it was
        answering, marked as unheard (CUT_OFF): the person's next line is
        often about just that.

        With `unanswered`, more was said before the answer began (the app's
        `_more`): what the reply saved is taken back as usual, but the next
        request isn't told what RMO was about to say. It thinks again from
        the question.

        The daily question counts as asked once half of it was heard: an
        answer often comes before its last word. With less, it isn't asked
        yet, and it is left out of what RMO was about to say, because the
        voice asks it again by itself."""
        words, got = self._said.split(), heard.split()
        if not heard:
            self.take_back()
        elif self._asked_after and self.trivia is not None and len(got) < len(words):
            # The reply ended with a trivia question from the voice, and that wasn't heard to its end.
            log.info("trivia: the question was talked over before its end, so it isn't asked yet")
            self.trivia.unask()
        if self._daily_words and len(words) - len(got) > self._daily_words // 2:
            log.info("less than half of the daily question was heard, so it isn't asked yet")
            self.daily.unask()
            words = words[:-self._daily_words]
            got = got[:len(words)]
            heard = " ".join(got)
        self._asked_after, self._daily_words = False, 0
        self.stop_learning()  # if this reply asked someone to talk, they didn't hear all of that
        if self.social:
            if self.conversation:
                self.conversation.cut(self.social.person, re.sub(r"\[[^]]*\]", "", " ".join(words)).strip())
            self.social.interrupt()
            self.rest()
            self.history[-1]["content"] = "[Playback interrupted. Delivery and hearing unknown.]"
            if self._logged and self.days:
                self._day("drop", self.days.drop_last)
            self._logged = False
            return
        self.history[-1]["content"] = heard or "..."
        if self._logged and self.days is not None:
            # As it was heard; what RMO was about to say stays out of the diary.
            self._day("amend", lambda: self.days.amend_last(self.history[-2]["content"], heard or "..."))
        # `heard` is the start of what the app took for the voice, and the
        # rest is what RMO was about to say. (If the voice made nothing of a
        # sentence in the middle, `heard` isn't the start, and nothing is added.)
        if got == words[:len(got)] and len(got) < len(words) and not unanswered:
            self.history[-2]["content"] += CUT_OFF.format(rest=" ".join(words[len(got):]))

    def _add_turn(self, user_text: str, reply: str, keep: bool = True, *, audience: str | None = None) -> None:
        """One exchange into the history, which keeps the last HISTORY_TURNS,
        and into today's talk on disk unless RMO stayed quiet or `keep` is
        False (diary.py)."""
        self.history += [
            {"role": "user", "content": user_text},
            {"role": "assistant", "content": reply or "..."},
        ]
        self.history = self.history[-2 * HISTORY_TURNS:]
        self._logged = keep and reply != QUIET_MARKER and self.days is not None
        if self._logged:
            self._logged = self._day("write", lambda: self.days.add(user_text, reply or "...", audience=audience))

    @staticmethod
    def _day(what: str, change: Callable[[], None]) -> bool:
        """Change today's talk on disk; a failure is logged, and RMO talks on."""
        try:
            change()
            return True
        except (OSError, ValueError) as e:
            log.error("couldn't %s today's talk: %s", what, e)
            return False
