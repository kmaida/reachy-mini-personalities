#!/bin/zsh
# Finder can start the studio from any working directory.
cd -- "${0:A:h}" || exit 1
exec .venv/bin/python -B -m rmo_chat.teach "$@"
