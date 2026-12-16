# Local hearing evaluation

## December 16, 2026

Keep the current Whisper large-v3-turbo settings. Four offline variants produced no eligible edits on the eight existing repeat requests, including three interruptions. Disabling timestamps improved the reported score most frequently. Five of the eight clips changed whether a wake name appeared under each variant, so a better score alone would be a poor reason to replace the original.

| Variant | Higher score | Passed decoder checks | Wake name presence changed | Eligible edits | Median decode |
|---|---:|---:|---:|---:|---:|
| Greedy without hint | 4/8 | 5/8 | 5/8 | 0/8 | 280 ms |
| Same, timestamps off | 6/8 | 4/8 | 5/8 | 0/8 | 265 ms |
| Peak level 0.85, gain capped at 8× | 4/8 | 4/8 | 5/8 | 0/8 | 273 ms |
| 100 Hz high-pass filter | 4/8 | 5/8 | 5/8 | 0/8 | 281 ms |

All 32 decodes were nonempty. The comparison uses each original saved score, rounded to two decimals in the existing record. Records with missing or multiple scores are excluded from score and edit comparisons. All eight had a single score. A clean decode passed the confidence and repetition checks. Eligible edits use the normal 0.20 score margin and the existing word, command and name protections. The replay has no live direction or classifier context. None of the three interruption clips qualified for an edit in any variant.

These clips were selected because RMO asked for repetition. No verified human reference text exists in this evaluation, so these counts cannot measure word accuracy. Timing covers decoding after warm-up and excludes file access and preprocessing. Small timing differences from one pass should not determine model selection.

## Replay

Run from the RMO source directory with Python from the installed RMO environment. Supply the existing clip directory and a local Whisper snapshot containing config.json and weights.safetensors.

    python -B hearing_replay.py /path/to/existing/logs/say_again /path/to/local/whisper/snapshot

The script reads each existing WAV and its matching JSON in place. It uses in-memory arrays, forces offline model loading and prints only aggregate statistics. It does not run the robot, conversation loop, microphone, gate or cloud clients. No candidate text is returned to the app. Do not enable verbose decoding.

## Live metrics

The existing local app log gets cumulative numeric hearing totals every ten admitted conversation turns and a final partial batch at normal exit. Read the latest snapshot for a session. Adding snapshots together double counts earlier turns. There is no separate telemetry file or network exporter.

- **turns** counts lines reaching conversation review after all existing admission and local command checks. Rejected speech and naps are excluded.
- **mean_transcript_ms** measures the time from the last voiced frame until the final reviewed text is available to the reply path. This includes endpoint silence, queueing and any optional review.
- **spoken** counts replies with a queued speech segment. **mean_first_voice_ms** uses the scheduled start of the first speech segment, skipping sound effects and silent replies. This is a playback estimate. Speaker hardware delay and leading silence are unmeasured. NA means no speech has been queued.
- **retries** counts general second listens, including reused name checks. **higher_score** and **edits** count score gains and accepted changes separately. Failed retries remain in the denominator.
- **comparisons** counts only cases where Apple and YAMNet both returned a definite speech or background verdict during a borderline correction. **disagreements** counts conflicting verdicts among these. A missing, late or uncertain result contributes neither. No extra classifier calls are made.
- **interruptions** counts reply stops evaluated for resumption, including while an answer is being prepared. **resumed** counts decisions to continue that answer. These are decisions, not proof the speaker finished playback.

The counters keep only integer totals. No additional audio, text, identities, labels, directions or per-turn traces are stored. Existing conversation logging and repeat-request capture are unchanged. The new metrics do not alter admission, retries, playback or response selection.

## Shared SoundAnalysis worker, December 16, 2026

Keep the shared worker. It removes a blocking process launch from two rare
decisions. The ordinary path showed no clear speedup. The tradeoff is about
16 ms of helper CPU per eligible pause even when no decision needs the result.
At ten pauses a minute that would average about 0.27% of one core. Actual
pause frequency and session CPU were not measured.

| Offline measurement | Original | Shared |
|---|---:|---:|
| Apple result, median / p95 | 51.8 / 53.6 ms | 17.4 / 18.5 ms |
| With simultaneous Whisper and voice synthesis | 57.5 / 62.0 ms | 18.9 / 19.9 ms |
| Helper CPU per request, unloaded / loaded | 36.3 / 40.1 ms | 16.3 / 17.6 ms |
| Peak helper RSS, unloaded | 42.5 MiB per launch | 44.0 MiB persistent |
| Ordinary replay to transcript, median / p95 | 576 / 619 ms | 561 / 613 ms |
| Ordinary replay to first voice chunk | 818 / 861 ms | 808 / 863 ms |
| Forced Apple check to transcript, same replay origin | 627 / 687 ms | 561 / 613 ms |
| Forced Apple check to first voice chunk | 888 / 928 ms | 808 / 863 ms |

Before editing b8d73dd, the one-shot helper measured 46.6 / 47.8 ms and
55.9 / 58.3 ms under load. Machine load varied, so the table uses a final
paired run alternating the original and revised implementations. Each ran
twice over 53 repository WAVs and eight existing repeat requests per
condition. Windows used a fixed speech end of 0.9 s (3.4 s for applause),
clipped to available samples. Only the benchmark waited for socket readiness.
The shared worker was warm. First use can still take a full launch. In the
listener, polling normally adds up to one 32 ms frame of observation delay.

Under load, separate local processes continuously decoded with Whisper
large-v3-turbo and synthesized with Qwen3-TTS Base 6-bit. Child resource
usage includes user and system CPU and peak RSS, excluding the still-running
load processes. The original idle worker separately peaked at 44.2 MiB on
122 silent windows. The shared worker replaces that process and avoids the
temporary turn process. RSS includes shared pages and should not be added.

All 244 paired verdicts matched. One pass yielded 53 unknown, three music
and five event results. No sample in these fixed windows produced confident
speech. This checks parity on identical PCM, not real-world accuracy.
The listener now uses frame positions instead of approximate wall-clock
offsets and excludes playback prefixes, so actual windows can differ.
A missed result can forgo a stricter correction margin or a corroborated
resumption. Offline tests covered interruption timing and resumption,
resumed speech, late replies, worker death and stalls, idle reactions,
naps, echo, held playback, both classifiers and the original privacy gate.

The conversation proxy alternated three paths over the eight repeat clips
twice each. Timing began at the pause submission point, included six 32 ms
frame intervals before a warmed greedy Whisper decode, and ended at text
availability or the first generated chunk of a fixed seeded local reply.
The original paths skipped or forced the old synchronous evidence call.
Both revised paths use the same cached result measurement. There was no
second decode, network, Claude, speaker, microphone or robot. This isolates
the classifier cost and does not measure live end-to-end latency. Small
samples and machine load limit the precision of tail estimates.

### Pause scheduling and interrupted playback follow-up

Apple now submits at 256 ms. YAMNet stays at 128 ms. The table counts
Apple requests for one synthetic turn containing four equal internal pauses
and one closing pause. Each voiced segment lasted 480 ms.

| Internal pause | 128 ms submission | 224 ms submission | 256 ms submission |
|---|---:|---:|---:|
| 96 ms | 1 | 1 | 1 |
| 128 or 192 ms | 5 | 1 | 1 |
| 224 ms | 5 | 5 | 1 |
| 256 or 288 ms | 5 | 5 | 5 |

At 256 ms the listener can poll once before issuing its earliest Whisper
draft at 288 ms. The draft never waits. The previous 320 ms comment in
YAMNet was inaccurate. The listener rounds 300 ms to nine 32 ms frames.
The earlier conversation proxy used a fixed six-frame interval and remains
a proxy. We did not measure a new end-to-end conversation speedup.

Replaying the same 61 local clips twice with frame-aligned endpoints gave
identical Apple verdict sequences at all three schedules. With simultaneous
local Whisper and Qwen generation, warm median / p95 request latency was
19.8 / 21.1 ms before and 20.1 / 22.0 ms after. Helper CPU per request was
18.3 and 18.6 ms respectively. All 121 warm results in the final run arrived
within 32 ms. First use took 73 ms. Slow results can still miss the draft
or expire. The savings depend on the frequency of short pauses in practice.

Across 2,210 synthetic combinations of turn length and clean suffix length,
the new timing preserved the prior 120 ms audio endpoint and padding or
abstained when no clean speech remained. A playback interruption now excludes
the next 13 frames from both classifiers, which can remove evidence for short
interruptions. Tests verified the interruption still stops playback and the
listener retains the voiced frames. Actual room echo was not measured.
