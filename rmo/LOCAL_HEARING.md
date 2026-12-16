# Local second listening

The app uses the original transcript for the privacy gate and local commands.
After those checks, a weak reading can get a second pass through the same
loaded Whisper large-v3-turbo model without the name prompt or temperature
sampling. If the existing doubtful-name check already ran, its unprompted
result is reused. Revisions never go back through the gate. The normal
conversation service still receives the accepted text. Existing explicit
requests to identify a sound through Astra are unchanged.

The general retry skips lines shorter than three words. The separate wake
name and interruption checks still cover short sounds. Only a higher scoring,
clean reading with one changed word can supply a correction. The first word, wake name and
common control phrases are protected. The rules are conservative heuristics.
A quiet voice or a new direction alone never discards a line. Recent
directions from answered turns expire after 30 seconds. Multiple positions
can be familiar. No identity is assigned.

## Shared Apple SoundAnalysis worker

Build once on the Mac from this directory, before starting RMO.

    mkdir -p .build
    swiftc -O sound.swift -o .build/sound-shared

One persistent process handles both idle antenna reactions and turn evidence.
It reuses Apple's model request with a fresh analyzer per independent window.
The one-byte response carries the idle bit and a two-bit category. The listener
uses only the part it requested. Without this build, an existing `.build/sound`
still handles idle reactions only. RMO no longer launches `.build/turn-sound`.

For a turn with enough voiced audio, the listener submits once per pause
256 ms after the last voiced frame, one frame before the earliest Whisper
draft. Shorter pauses cost no Apple inference. It uses up to 16,384 mono Float32 samples
ending 120 ms past that frame and pads short windows on the right. This
tracks sample positions even if input chunks arrive in bursts. Naps, playback
and echo, protected announcements and gaps over 200 ms break the window.
After an interruption cuts playback short, both classifiers skip another
13 frames (416 ms, the 400 ms echo tail rounded up). If speech ends within
that interval, they abstain. Stopping a reply still in preparation adds no
echo guard when playback is quiet. VAD and Whisper keep the full turn.

The listener polls the nonblocking socket on subsequent frames. One request
can be in flight. Busy means skip, and a result 160 ms late or older is
unknown. Renewed speech or a window break invalidates pending and completed
turn evidence. Only the final pause's verdict travels with that turn. A short
write, disconnect, invalid reply or two-second stall disables the helper for
the session. There is no synchronous fallback. No audio or labels are saved.

A strong music or environmental label raises
the score improvement needed for a correction. RMO can also resume an
interrupted reply over a short failed laugh-like transcript if the helper
detects a nonverbal event and an unprompted decode returns no words.
A classifier result alone cannot start a conversation or discard speech.
No new audio files or labels are stored. There is no TV detector.

Run the offline checks with

    PYTHONPATH=tests HF_HUB_OFFLINE=1 .venv/bin/python -B -m unittest test_hearing

The thresholds need in-room validation. On the eight saved repeat requests
available December 15, none of the greedy unprompted readings qualified as
a replacement. This does not establish an accuracy improvement.

## YAMNet second opinion

The optional worker runs on this Mac in a separate Python process with one
LiteRT inference thread. It reuses the listener's mono 16 kHz audio. It has
no microphone client, network client, transcript, identity, cloud credentials
or audio log. The listener keeps rolling audio in memory and sends the last
975 ms once per pause, 128 ms after the last voiced frame. Apple submits
later but uses audio ending just 8 ms earlier. During naps,
playback and its echo, and protected announcements the listener clears the
window. A gap over 200 ms also resets it.

The listener uses a nonblocking local socket with at most one request
outstanding. A turn gets only a yes/no flag. The flag expires on new speech
or a reset. A result arriving 160 ms or more after submission is ignored. If a worker
stalls for two seconds while listening, disconnects or fails to start, the
existing Apple checks continue alone. No reply waits for the worker.

After the original gate, the correction check only consults the Apple verdict when
the proposed edit meets the normal margin but falls short of the stricter
0.40 margin. If Apple reports unknown and YAMNet's strongest
class is a listed background sound at 0.90 or higher, with all six speech
classes below 0.20, a replacement needs a 0.40 improvement in Whisper score.
Otherwise the usual rule stands. YAMNet cannot initiate a retry, change
the gate, identify a speaker, suppress a turn or make RMO resume speaking.
The existing Apple interruption check is unchanged. A high score does not
establish that no person is speaking.

The installed worker and model live under the ignored .build/yamnet folder.
They are separate from RMO's .venv and its lockfile. For a fresh checkout,
from personalities/rmo, install once with the following commands. This
setup step uses public downloads. RMO never fetches the model at runtime.

    uv venv --python .venv/bin/python .build/yamnet
    uv pip install --python .build/yamnet/bin/python ai-edge-litert==2.4.1 numpy==2.5.5
    curl -fLsS https://storage.googleapis.com/mediapipe-models/audio_classifier/yamnet/float32/1/yamnet.tflite -o .build/yamnet/yamnet.tflite

The worker verifies the model SHA-256 before loading it. Run the offline
checks from this folder with

    PYTHONPATH=tests HF_HUB_OFFLINE=1 .venv/bin/python -B -m unittest test_ambient test_yamnet test_hearing test_gate

The real model check skips if the optional installation is absent. To
disable YAMNet, move .build/yamnet out of that path before launching RMO.
