# RMO

RMO ("Ar-mo", for Reachy) is a BMO-style personality for Reachy Mini: a playful, helpful robot with a childlike, Korean-accented voice and a faint robotic edge.

## RMO's voice

Picked by ear on the robot. It runs entirely on this Mac with Qwen3-TTS.

| Part | Setting | Why |
| --- | --- | --- |
| Voice | Cloned from `voice/reference.wav`, a childlike clip of Qwen3-TTS's Korean voice, Sohee | Asking the model for a child's voice drifted from sentence to sentence; copying one clip stays steady |
| Language | Korean, while reading English text | Keeps the accent. With the English setting, Sohee sounds native |
| Randomness | 0.6 | Drifted least with cloning |
| Accent | `lr`: the L syllable of common words in Korean letters, R rarely and never at the start of a word | Korean's ㄹ sits between L and R. Words are in `lr_words.py` |
| Robot effect | 0.4: a faint metallic ring around 500 Hz and a quiet 110 Hz buzz | Just enough to not sound fully human. Tuned for the robot's small speaker |

To hear it:

```bash
uv run sohee_voice.py --rmo --robot --line "Hello, friends! Armo is here to help."
```

Leave off `--robot` to play on the Mac.

## Files

- `profile.md`: the personality, in the format Pollen's conversation app uses. The app reads its own copy from `~/Library/Application Support/reachy_mini/conversation_app/user_personalities/rmo/profile.md`, so copy changes there.
- `sohee_voice.py`: the voice test bench. `--rmo` applies the chosen voice; other options try alternatives (`--list` and `--help` show them).
- `voice/reference.wav` and `voice/reference.txt`: the clip the voice is cloned from, and its transcript.
- `accent.py` and `lr_words.py`: the Korean-letter respelling for the L/R accent. Every word in `lr_words.py` passed a check that the voice still says it clearly.
- `effects.py`: the robot effect, plus a digital-roughness effect that was rejected as harsh.
- `audio.py`: playback on the Mac's speakers or the robot's speaker.
- `rmo_voice.py`: an earlier test of OpenAI's speech voices. They ignored the accent request.

## Why not the conversation app's voice

The conversation app speaks through Pollen's hosted Qwen3-TTS service, which always sets the language to English. That erases Sohee's accent, and the service has no setting to change it. To talk in RMO's voice, RMO needs its own voice loop running Qwen3-TTS on this Mac.

## Setup

The Python environment installs with `uv sync`. The first run downloads two Qwen3-TTS models from Hugging Face, about 4 GB each: the CustomVoice model (Sohee, for making sample clips) and the Base model (for cloning).

`rmo_voice.py` needs an OpenAI key in `personalities/.env` (gitignored):

```
OPENAI_API_KEY=sk-...
```

Clips are saved to `voice_samples/` (gitignored) and reused, so replays are instant.
