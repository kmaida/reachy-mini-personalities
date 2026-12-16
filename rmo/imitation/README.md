# Teach RMO a movement by voice

Josh can teach, save and replay a movement without a computer. Movement Studio is an optional Mac window for visual previews, editing and deletion.

1. Say **“Armo, I want to teach you a move.”** Face RMO alone in good light. Keep the area around RMO clear.
2. After the beep, hold still for half a second. Demonstrate a slow nod, side-to-side shake or tilt. Return to center and pause before four seconds are up.
3. Listen for the gesture RMO recognized. If it is wrong, say **“Try again”** or **“Cancel.”** If a slower replay is needed RMO describes the duration before saving. Timing changes preserve the relative pauses and peaks.
4. Say **“Save it as Moon Walk.”** Choose a short, distinctive name. A duplicate name cannot overwrite a saved move.
5. RMO describes the saved motion. With clear space and someone able to stop the robot, say **“Yes, replay it.”** A confirmation plays it once. Say **“Stop”** to interrupt.
6. Later, say **“Armo, replay Moon Walk.”** Listen to the description and confirm again. Saved movements survive restarts.

The spoken commands use the household wake and follow-up rules. They are shared household controls, not speaker authentication. A pending demonstration or replay confirmation expires after 30 seconds. New speech cancels active capture or playback. If another conversation interrupts the lesson, start again. A lesson cannot override quiet mode, a nap, a game, a dance or an alarm.

## Deployment history

The household app loaded release `df6458b` on December 16 at 15:09 EST. Calibrated gestures, teaching, preview and saving are enabled. At 15:14 EST the app restarted with physical replay enabled for nods, shakes and tilts. That release required confirmation in Movement Studio. The previous household source is committed at `d257302`.

On December 16, release `e988566` enabled voice teaching, naming, saving and replay confirmation on the household app. Startup checks confirmed the voice listener and all three replay directions. The first in-room demonstration and physical replay remain unverified.

## Try the offline demo

From the rmo directory on the Mac, run `.venv/bin/python -B -m rmo_chat.teach --demo`. Choose Nod, Shake or Tilt in the dropdown. The simulated head and timeline show direction, pauses and rhythm. Use Seconds and Retime to try another duration. Demo data lives in a temporary directory. Demo mode never connects to RMO.

## Optional desktop controls

Teaching is on by default with the household social and gentle settings. On the Mac running RMO, double-click [Movement Studio.command](../Movement%20Studio.command) in Finder under the same account. From the rmo directory you can also run `.venv/bin/python -B -m rmo_chat.teach`. The app and studio communicate over a Unix socket in the account's private directory. Anyone with access to that account can operate the controls. There is no network listener or remote command API.

1. Wait for RMO to be awake and idle. Sit upright in steady light with one face in view. Choose **Teach new**. The existing motion loop suspends tracking and holds position. After settling and a three-second countdown, teaching reads four seconds from the open camera. Keep still for the first and last half-second. Demonstrate a nod, side-to-side shake or tilt. No body movements or combined axes.
2. Review the mirrored animation and timeline. If it looks wrong, press Escape and retry. Give it a name and save. Select an entry to preview, rename, retime, replace by demonstration or delete. Edits need a fresh preview. An unsaved review expires after three minutes.
3. Wait for the saved preview to finish. If the studio suggests a longer duration, enter it in **Seconds**, choose **Retime**, review and save again. If the studio asks for a simpler demonstration, try one slow gesture.
4. With space around RMO and someone at the stop control, choose **Replay once on RMO** and confirm. Saving alone never starts motion. Each replay uses the demonstrated timing with limited amplitude. A lesson yields to speech, a due event or shutdown. Escape or closing the studio disconnects the request. This is a software cancellation control. Keep the normal robot stop control available.

The app checks frame timestamps, cadence, repeated images and one-face landmark quality. Unreliable captures are rejected. Only confirmed names, IDs, revisions, gestures, durations and normalized curves are stored in `~/.rmo-lessons/movements.json`. Teaching uses local detection without enrollment, prompts or saving images. Normal household listening remains active. Movement Studio does not generate unsolicited gestures.

## Deployment and rollback

The daemon restarted the app for deployment and again for replay activation. The four previous household options remain enabled. The local settings file is excluded from Git. A rollback should restore the previous code and settings together and restart the app through the daemon. Keep the robot daemon running. From the rmo directory, `.venv/bin/python -B -m phase1b.preflight --status` checks the installed fingerprint, helper and three live status snapshots.

- Baseline SHA-256 is `c296309606d15156fa993c127041485d39c05bb384799a482438d48544297641`.
- Candidate SHA-256 is `b33d83189c11fd740d8e6b587983f9592924aff91575340d9c74945135c5aebe`.
- Preserve the four household options. Teaching requires social and gentle motion. The default is `RMO_IMITATION=1`. The household setting is `RMO_IMITATION_REPLAY=nod,shake,tilt`. Teaching remains available between sessions. Camera sampling for a lesson requires an explicit request.
- Verify actual Mac window controls, Escape, speech interruption, sleep and normal recovery. Check the local SDK 1.16 camera reader provides usable timestamps. Repeat different rhythms at several distances and light levels. Check stillness, leaning, talking, one-way turns, occlusion and two faces. Record aggregate acceptance and timing only. A moving camera can resemble a tilt. Withhold any unreliable gesture.
- For the first physical test, try one slow nod. Check direction, rhythm, comfort and neutral return. Stop for noise, jitter, contact or unexpected behavior. Check shake and tilt individually. Each axis peaks at 7° from neutral.
- To withdraw replay, stop the session and clear the replay list. To withdraw teaching entirely, set `RMO_IMITATION=0` and clear the replay list. Restart the app to load changed settings. Restore the saved baseline for a complete source rollback. Saved movements stay private and can be deleted in the studio.

## Voice regression checks

The voice release uses fingerprint `d41d66285fb1e9496907a6a287404972afebaf682b36b1816f075becd8c4504e`. The previous app revision is `7aa4063`. Tests use synthetic frames, scripted transcriptions and simulated motion. Actual recognition, camera timing and physical imitation still need an in-room demonstration.

## Offline evidence

See the [visibility comparison](REVIEW.md) for all 53 current gestures and the larger-motion experiments. Replay can reject a quick gesture even if the studio can preview it. Use the suggested duration with Retime and review it again. Capture lasts four seconds. Edited playback can last two to nine seconds.

Python 3.12.16 and Reachy Mini SDK 1.16.0. The isolated environment reuses installed dependencies. It lacks the live sound helper. No native window, actual camera cadence, physical response or household interaction was validated.

- All 144 focused checks passed with imitation and the four household options enabled. The desktop test uses simulated widgets and local requests use disposable sockets.
- Household and default discovery each ran 812 checks with 808 passes and four optional audio skips. A synthetic model label and empty rows replace private dream history for the dry-run test. The 34 previously failing cases passed individually as well.
- The [calibration report](REVIEW.md) describes the visibility thresholds, motion and interruption checks, and remaining in-room validation.

Reproduce the focused checks and audit from the candidate rmo directory in an offline test shell with the existing package and gesture caches.

```sh
unset RMO_IMITATION_REPLAY
export RMO_IMITATION=1
export HF_HUB_OFFLINE=1 RMO_SOCIAL=1 RMO_EXPRESSION=1 RMO_GENTLE_MOTION=1 RMO_PHASE_1B1=1
PYTHONPATH=tests .venv/bin/python -B -m unittest test_household_launch test_household_context test_social test_gate test_expression_motion test_phase1b1 phase1b.test_preflight phase1b1.test_imitation phase1b1.test_release test_imitation_engine test_imitation_session test_voice_lessons test_app_updates
.venv/bin/python -B -m imitation.visibility
.venv/bin/python -B -m phase1b.motion_validation
.venv/bin/python -B -m phase1b.transition_validation
.venv/bin/python -B -m imitation.validate
```

## Household startup check

All 43 health samples passed over 3½ minutes after restart. RMO announced startup, sent the greeting gesture and returned to listening. The SDK reported a peak rotation of 8.5° relative to its first sample during the greeting. The offline visibility check uses peak-to-peak travel from neutral, so these measurements are not directly comparable. The local teaching socket rejected an unsupported request without starting a lesson. The app logged no warnings or errors during monitoring.

The listener kept two short unaddressed utterances local. There was no directed conversation or demonstration in this window. Listening, camera timing and actual movement visibility during a lesson still need an in-room check. This first monitoring window preceded replay activation. The 146 release checks passed in the deployed checkout and the 144 focused checks passed from the committed files with the installed dependencies.

After replay activation the app reported three enabled axes and returned to listening. All 16 health samples passed over 75 seconds without logged warnings or errors. The synthetic save and replay checks completed for all three gestures. No remote replay was initiated.
