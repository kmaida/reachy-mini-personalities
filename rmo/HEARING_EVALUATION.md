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
