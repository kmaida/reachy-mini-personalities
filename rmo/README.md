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

1. **Listen.** Silero VAD on the robot's mic finds the end of what someone said (0.7 seconds of quiet). Whisper large-v3-turbo, on MLX, turns it into text. RMO doesn't listen while it's talking, so wait for it to finish.
2. **Think.** Claude Sonnet 5.5, at low effort, with the body of `profile.md` as the system prompt, plus a short section about this app (everything is spoken; no tools yet). It keeps the last 12 exchanges and gets the current time with each message.
3. **Speak.** The reply streams in and is spoken a sentence at a time in RMO's voice. The first sentence plays while it's still being made: the pitch guard judges its first second, and a bad start is remade before anything plays. Later sentences are made whole while the previous one plays.
4. **Move.** The head tilts while RMO thinks, and nods and sways its antennas while it talks.

### Time to first word

Measured on the robot on 2026-12-06, from when the person stopped talking to when RMO's first word played:

| Turn | Time to first word |
| --- | --- |
| Typical | 2.7 to 3.5 seconds |
| First sentence remade by the pitch guard | about 0.65 seconds more per remake (3.7 and 5.0 seconds seen) |

A typical turn: 0.7 seconds of quiet to know the person finished, 0.2 to 0.3 seconds of speech-to-text, 1.0 to 1.8 seconds for Claude's first sentence, and 0.7 seconds for the voice to make the first second of audio. Every turn logs its own breakdown.

With Claude Haiku 5.5, Claude's part was about half as long, but its answers were looser (it said its camera could see the sun). Opus 5.5 took about 1.5 seconds and sometimes up to 3.

### How it starts

The daemon runs every app in one shared Python environment (`apps_venv`). RMO's voice needs packages that would change what the other apps there run on (torch, transformers, a newer huggingface-hub), so RMO keeps its own environment (`.venv`), and the daemon gets a launcher:

- `launcher/` is a Reachy Mini app named `rmo` that depends only on `reachy-mini`, which `apps_venv` already has. When the daemon starts it, it replaces itself with `.venv/bin/python -m rmo_chat`, in the same process, so the daemon's stop button and log capture still work.
- It's installed in editable mode, so it can find `.venv`. If `personalities/` moves, install it again:

  ```bash
  uv pip install --python "$HOME/Library/Application Support/com.pollen-robotics.reachy-mini/apps_venv/bin/python" -e launcher
  ```

- `rmo` is the startup app. The daemon starts it after the first wake-up following a power-up (or a daemon restart). Later, touching an antenna while no app is running starts it again, and the Reachy Mini Control app can start it any time.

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

Claude credentials come from `ant auth login` (or set `ANTHROPIC_API_KEY`). In `personalities/.env`:

```
RMO_MODEL=claude-sonnet-5-5   # or claude-haiku-5-5 (faster), claude-opus-5-5
RMO_EFFORT=low
```

After changing `profile.md`, the voice or the app, restart the app (stop and start it in the Control app).

## Files

- `profile.md`: the personality. RMO's app reads it directly. Pollen's conversation app reads its own copy from `~/Library/Application Support/reachy_mini/conversation_app/user_personalities/rmo/profile.md`.
- `rmo_tts.py`: RMO's voice as a library, used by the app and by `sohee_voice.py`.
- `rmo_chat/`: the conversation app. `app.py` runs the loop; `listen.py` hears a turn; `brain.py` talks to Claude; `motion.py` moves the head and antennas; `robot_audio.py` keeps the robot's mic and speaker open for the whole session (copied from Mystery Night: restarting it sends sound to the Mac's speakers).
- `launcher/`: the app the daemon sees (see "How it starts").
- `sohee_voice.py`: the voice test bench. `--rmo` applies the chosen voice; other options try alternatives (`--list` and `--help` show them).
- `voice/reference.wav` and `voice/reference.txt`: the clip the voice is cloned from, and its transcript.
- `accent.py` and `lr_words.py`: the Korean-letter respelling for the L/R accent. Every word in `lr_words.py` passed a check that the voice still says it clearly.
- `effects.py`: the robot effect (whole clips, or chunk by chunk while a sentence plays), plus a digital-roughness effect that was rejected as harsh.
- `audio.py`: playback on the Mac's speakers or the robot's speaker.
- `rmo_voice.py`: an earlier test of OpenAI's speech voices. They ignored the accent request.

## Why not Pollen's conversation app

It speaks through Pollen's hosted Qwen3-TTS service, which always sets the language to English. That erases Sohee's accent, and the service has no setting to change it. So RMO has its own app, running Qwen3-TTS on this Mac.

## Setup

The Python environment installs with `uv sync`. The first run downloads two Qwen3-TTS models from Hugging Face, about 4 GB each: the CustomVoice model (Sohee, for making sample clips) and the Base model (for cloning). The app also uses Whisper large-v3-turbo (about 1.6 GB).

`rmo_voice.py` needs an OpenAI key in `personalities/.env` (gitignored):

```
OPENAI_API_KEY=sk-...
```

`sohee_voice.py` saves clips to `voice_samples/` (gitignored) and reuses them, so replays are instant. The app doesn't save what it says.
