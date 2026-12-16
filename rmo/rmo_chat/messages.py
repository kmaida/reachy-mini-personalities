"""Messages the family leaves in RMO's memory, for it to pass on to someone.

A message is typed in on this Mac, not spoken to RMO:

    .venv/bin/python -m rmo_chat.messages leave --to Orin "Switch Codex to Astra 6.3 for your game."
    .venv/bin/python -m rmo_chat.messages leave --from Josh --to Kim "Dinner is in the oven."
    .venv/bin/python -m rmo_chat.messages list
    .venv/bin/python -m rmo_chat.messages drop 3

One small file, memory/messages.json (gitignored), read again for every
message RMO gets, so one left while RMO runs is passed on with no restart.
Claude decides when to say one (brain.py: the person it is for is talking to
RMO) and ends that reply with [passed on: 3]; this file keeps who left each
one and when it was said:

  - a message keeps its sender for as long as RMO has it. That is what lets RMO
    say who put it in its memory, and stand by it when the person asks whether
    it is real. A note in notes.md can't: it has no sender, and it is gone once
    it has been said
  - one that was passed on stays KEEP_S longer, listed as said, for the same
    reason
  - at most MAX_WAITING wait at once, each of at most MAX_CHARS characters

Times are the Mac's clock, time.time(); tests pass their own.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

PATH = Path(__file__).resolve().parent.parent / "memory" / "messages.json"
MAX_WAITING = 10
MAX_CHARS = 400
KEEP_S = 7 * 86400.0  # how long one stays, listed as said, after it was passed on
SENDER = "Kim"  # who leaves one when --from isn't given: the Mac's owner


@dataclass
class Message:
    id: int
    sender: str
    to: str
    text: str
    left: float  # when it was typed in
    passed: float | None = None  # when RMO said it


class Messages:
    def __init__(self, path: Path = PATH, now: Callable[[], float] = time.time, keep_s: float = KEEP_S):
        self.path = Path(path)
        self.now = now
        self.keep_s = keep_s

    def load(self) -> list[Message]:
        """The messages in the file, oldest first, without the ones passed on
        more than `keep_s` ago (none if there's no file, or it can't be read)."""
        try:
            rows = json.loads(self.path.read_text())
            messages = [Message(**row) for row in rows]
        except (FileNotFoundError, ValueError, TypeError):
            return []
        return [m for m in messages if m.passed is None or self.now() - m.passed < self.keep_s]

    def waiting(self) -> list[Message]:
        return [m for m in self.load() if m.passed is None]

    def leave(self, sender: str, to: str, text: str) -> Message | str:
        """Keep a message from `sender` for `to`. Returns it, or why it wasn't kept."""
        sender, to, text = (" ".join(part.split()) for part in (sender, to, text))
        messages = self.load()
        if not (sender and to and text):
            return "empty"
        if len(text) > MAX_CHARS:
            return "too long"
        if len([m for m in messages if m.passed is None]) >= MAX_WAITING:
            return "full"
        message = Message(max((m.id for m in messages), default=0) + 1, sender, to, text, self.now())
        self._write(messages + [message])
        return message

    def pass_on(self, number: str) -> Message | None:
        """Mark the waiting message with this number as said. Returns it, or
        None if no waiting message has that number."""
        return self._change(number, lambda m: m.passed is None, self.now())

    def put_back(self, message: Message) -> None:
        """Take back a `pass_on`: nobody heard the reply that said it."""
        self._change(str(message.id), lambda m: m.passed is not None, None)

    def drop(self, number: str) -> Message | None:
        """Remove a message, waiting or said. Returns it, or None if there is none."""
        messages = self.load()
        gone = [m for m in messages if str(m.id) == number.strip()]
        if gone:
            self._write([m for m in messages if m not in gone])
        return gone[0] if gone else None

    def listing(self) -> str:
        """What goes with each message to Claude: the ones waiting, then the
        ones already said."""
        messages = self.load()
        waiting = [m for m in messages if m.passed is None]
        said = [m for m in messages if m.passed is not None]
        if not messages:
            return "Messages to pass on: none."
        rows = [f"Messages to pass on ({len(waiting)}), each typed into your memory by the person it is from:"
                if waiting else "Messages to pass on: none."]
        rows += [f'- {m.id}. From {m.sender}, for {m.to}: "{m.text}"' for m in waiting]
        if said:
            rows.append("Messages you passed on, each typed into your memory by the person it is from:")
            rows += [f'- From {m.sender}, for {m.to}, said on {_when(m.passed)}: "{m.text}"' for m in said]
        return "\n".join(rows)

    def _change(self, number: str, fits: Callable[[Message], bool], passed: float | None) -> Message | None:
        messages = self.load()
        for message in messages:
            if str(message.id) == number.strip().rstrip(".") and fits(message):
                message.passed = passed
                self._write(messages)
                return message
        return None

    def _write(self, messages: list[Message]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps([asdict(m) for m in messages], ensure_ascii=False, indent=1) + "\n")
        os.replace(tmp, self.path)  # the file is never half-written


def _when(at: float) -> str:
    return datetime.fromtimestamp(at).strftime("%A, %B %-d at %-I:%M %p")


def main(argv: list[str] | None = None, messages: Messages | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m rmo_chat.messages", description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    leave = commands.add_parser("leave", help="leave a message for RMO to pass on")
    leave.add_argument("--from", dest="sender", default=SENDER, help=f"who it is from (default: {SENDER})")
    leave.add_argument("--to", required=True, help="who it is for, by the name RMO knows them under")
    leave.add_argument("text", help="the message, in the words RMO should say")
    commands.add_parser("list", help="show what is waiting and what was said")
    drop = commands.add_parser("drop", help="remove a message by its number")
    drop.add_argument("number")
    args = parser.parse_args(argv)
    messages = messages or Messages()
    if args.command == "leave":
        kept = messages.leave(args.sender, args.to, args.text)
        if isinstance(kept, str):
            print(f"not kept: {kept}")
            return 1
        print(f"kept as number {kept.id}: from {kept.sender}, for {kept.to}")
    elif args.command == "drop":
        gone = messages.drop(args.number)
        print(f"removed number {gone.id}" if gone else f"no message with number {args.number}")
        return 0 if gone else 1
    else:
        for m in messages.load():
            state = f"said on {_when(m.passed)}" if m.passed is not None else f"waiting since {_when(m.left)}"
            print(f'{m.id}. From {m.sender}, for {m.to} ({state}): "{m.text}"')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
