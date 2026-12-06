# RMO

RMO (for Reachy) is a BMO-style personality for Reachy Mini, plus a script for finding a voice that keeps its accent.

## Files

- `profile.md`: the personality, in the format Pollen's conversation app uses. The app reads its own copy from `~/Library/Application Support/reachy_mini/conversation_app/user_personalities/rmo/profile.md`, so copy changes there.
- `rmo_voice.py`: plays BMO lines through OpenAI's speech model in several voices and styles, on the Mac or the robot.
- `audio.py`: playback on the Mac's speakers or the robot's speaker.

## Why not the conversation app's voices

The conversation app speaks through Pollen's hosted Qwen3-TTS service. It sends only the text, a voice name and the language, and the voices try to sound native in whatever language they speak. The Korean voice, Sohee, drops its accent in English, and there's no setting to keep it. OpenAI's speech model takes instructions on every line, so each line asks for the accent again.

## Run the voice test

1. Add a key to `.env` in this folder (it's gitignored):

   ```
   OPENAI_API_KEY=sk-...
   ```

2. From this folder:

   ```bash
   uv run rmo_voice.py            # Mac speakers
   uv run rmo_voice.py --robot    # robot speaker; the daemon must be running
   ```

Options: `--voices`, `--styles` (`accent`, `tiny`, `soft`), `--pitch 2` to raise the pitch afterward, `--line "..."` for your own text, `--list` to see everything. Clips are saved to `voice_samples/rmo/` and reused, so replays don't call the API again.
