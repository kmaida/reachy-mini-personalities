"""The people RMO knows by sight or by sound: one small file on this Mac,
memory/people.json (gitignored), with one record per person.

    {"Kim": {"faces": [[...], [...]], "voices": [[...]]}}

A record holds signatures (numbers), never a picture or a recording, and only
for someone who asked RMO to learn them. Each kind of signature has its own
keeper (faces.py keeps "faces") and reads and writes only its own part through
`People`. So a person is one record however RMO knows them: one name, and one
place to look when they ask to be forgotten.
"""

from __future__ import annotations

import json
import logging
import os
import re
from pathlib import Path

log = logging.getLogger("rmo.people")

PATH = Path(__file__).resolve().parent.parent / "memory" / "people.json"


def key(name: str) -> str:
    """A name without capitals or punctuation, for comparing: "Kim" is "kim."."""
    return " ".join(re.sub(r"[\W_]+", " ", name.casefold()).split())


class People:
    def __init__(self, kind: str, path: Path = PATH):
        """`kind` is the part of each record this keeper owns ("faces")."""
        self.kind, self.path = kind, Path(path)

    def _records(self) -> dict[str, dict]:
        try:
            records = json.loads(self.path.read_text())
            return {str(name): dict(record) for name, record in records.items()}
        except FileNotFoundError:
            return {}
        except (OSError, ValueError, TypeError, AttributeError) as e:
            log.error("couldn't read the people file, starting with nobody: %s", e)
            return {}

    def load(self) -> dict[str, list]:
        """This keeper's part of every record that has one."""
        return {name: record[self.kind] for name, record in self._records().items() if record.get(self.kind)}

    def save(self, mine: dict[str, list]) -> bool:
        """Make this keeper's part of the file `mine`, and leave every other
        part as the file has it now. Someone with nothing left in their record
        is gone from the file. A name spelled another way ("kim") goes into
        the record that is already there ("Kim"). False if the file couldn't
        be written: it still holds what it did."""
        records = self._records()
        for record in records.values():
            record.pop(self.kind, None)
        for name, part in mine.items():
            known = next((n for n in records if key(n) == key(name)), name)
            records.setdefault(known, {})[self.kind] = part
        records = {name: record for name, record in records.items() if record}
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(records) + "\n")
            os.replace(tmp, self.path)  # the file is never half-written
            return True
        except OSError as e:  # still known until RMO stops; lost by a restart
            log.error("couldn't save the people file: %s", e)
            return False
