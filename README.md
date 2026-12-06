# Reachy Mini personalities

Personalities for Reachy Mini, one folder each. Each folder has its own README, its own Python environment if it needs one, and a `profile.md` in the format Pollen's conversation app uses.

| Folder | Personality |
| --- | --- |
| [`rmo/`](rmo/) | RMO ("Ar-mo"): a playful, helpful Reachy with BMO-style speech mannerisms and a Korean-accented voice |

## Using a personality in the conversation app

The app reads custom personalities from `~/Library/Application Support/reachy_mini/conversation_app/user_personalities/<name>/profile.md`. Copy a personality's `profile.md` there, then pick it from the app's personality menu.

## API keys

Put shared keys in `.env` at the top of this repo, such as `OPENAI_API_KEY=sk-...`. Every personality reads it. A `.env` inside a personality's folder wins over the shared one, and a key set in the shell wins over both.

## Ignored files

The top-level `.gitignore` applies to every folder: Python environments, `.env` files with API keys, and generated voice clips stay out of git.
