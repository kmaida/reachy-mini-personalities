# Household motion calibration

All 53 choices met the offline target. I increased rotation for 29 recordings at the characteristic point in each gesture. Each has its own timing, direction and size. A smooth rise and fall preserves the recorded transitions. The other 24 keep their previous trajectories, including the explicit nod, shake and directional looks.

## Visibility check

For a complete deliberate gesture, require 11° of rotation on at least one axis or 20 mm of travel on at least one axis. These are engineering targets chosen for the review. Physical visibility depends on viewing distance, camera angle and how closely the motors track. Confirm the subtle movements from a typical seat before accepting household visibility.

The [automated check](visibility.py) starts at neutral with gentle motion and Phase 1B.1 enabled. It measures peak-to-peak range in the commands after easing at 50 Hz. The comparison disables just the added rotation. The minimum never forces extra movement during a stop, quiet mode, conversation, tracking or a partial gesture. Breathing, thinking posture and listening remain unaffected.

The [household audit](household.json) recorded no gentle warnings. Its other profiles are comparison runs and still report warnings. The [transition audit](transitions.json) covered 47,927 ticks and 106 interruptions with no warnings. The per-tick limits remain 1.5° for head and base rotation, 1 mm for translation and 0.15 radians per antenna. These audits check command and joint limits. They cannot establish comfort or bound every physical acceleration.

## Imitation

Real demonstrations require a clear single-axis signal with steady endpoints. Tiny movements and weak or ambiguous tracks are rejected before normalization. The signed curve preserves direction, pauses, relative peak sizes and rhythm. The largest excursion from neutral maps to 7°. An evenly balanced shake covers 14° and an asymmetric shake keeps the smaller side proportional. The studio shows the range and current angle. It never amplifies a small tracking error just to meet a target after rejection.

This mapping is deliberately separate from the recorded-gesture threshold. A 7° one-sided movement and a 14° two-sided movement can be demonstrated over the same session with different speeds. Doubling the original mapping at the original durations caused eight warnings at abrupt stops. Replay now requires the full spline to fit the one-tick stop budget. When necessary the preview suggests a longer duration, rounded upward to the next tenth. Only an explicit Retime changes the timing. A new preview and save are required. If nine seconds is insufficient, teach a simpler motion.

The [imitation audit](validation.json) measured the final commands for three synthetic rhythms at 6, 7.5 and 9 seconds, from four starting poses. All 36 complete runs and 216 interruptions passed. Minimum full spans were 6.998° for nod and tilt and 13.997° for shake. The simulation assumes ideal position feedback. The 650°/s² imitation screen is an engineering check, not a hardware guarantee.

## Regression findings

All 34 previously failing cases passed individually with household options enabled. Of these, 32 involved a second social configuration decision inside the conversation loop. Launch now supplies the chosen profile to the brain alongside its stores. The loop uses that profile consistently. Legacy fixtures keep the profile they constructed. Social and continuity rehearsals construct the household profile explicitly. Two movement tests assumed full-size recordings regardless of configuration. They now request the original profile for their original bounds. Separate tests exercise gentle dance scaling and gentle scheduled turns. No case was skipped to resolve these failures.

## All recorded choices

| Gesture | Recording | Previous ° | Calibrated ° | Travel mm |
| --- | --- | ---: | ---: | ---: |
| wiggle | side_to_side_sway + side_to_side_sway | 0.00 | 0.00 | 25.91 |
| thanks | grateful1 | 2.15 | 13.07 | 5.10 |
| grumpy | impatient1 | 3.42 | 13.38 | 6.40 |
| wiggle | dance1 | 3.84 | 13.78 | 6.23 |
| proud | success1 | 4.03 | 13.53 | 13.12 |
| excited | enthusiastic1 | 4.29 | 12.82 | 8.58 |
| laugh | laughing2 | 5.25 | 13.42 | 5.12 |
| oops | oops1 | 5.37 | 13.27 | 9.65 |
| oops | oops2 | 5.85 | 15.67 | 7.95 |
| surprised | surprised1 | 6.06 | 13.99 | 11.87 |
| confused | uncertain1 | 6.11 | 13.59 | 7.77 |
| love | loving1 | 6.86 | 12.83 | 4.85 |
| curious | inquiring2 | 7.20 | 13.57 | 6.44 |
| shy | uncomfortable1 | 8.56 | 13.53 | 7.54 |
| excited | success2 | 8.60 | 12.59 | 7.15 |
| think | thoughtful1 | 8.82 | 12.80 | 7.54 |
| hello | welcoming2 | 8.98 | 13.97 | 15.36 |
| curious | inquiring1 | 8.99 | 12.88 | 4.79 |
| grumpy | displeased1 | 9.00 | 12.98 | 6.15 |
| think | thoughtful2 | 9.03 | 13.01 | 4.24 |
| sad | sad2 | 9.07 | 13.05 | 14.64 |
| sad | downcast1 | 9.08 | 13.07 | 9.07 |
| sleepy | tired1 | 9.31 | 13.29 | 9.70 |
| curious | inquiring3 | 9.32 | 13.31 | 4.14 |
| laugh | laughing1 | 9.36 | 13.33 | 10.75 |
| proud | proud2 | 9.42 | 13.22 | 3.41 |
| scared | scared1 | 10.37 | 13.38 | 12.88 |
| surprised | surprised2 | 10.47 | 13.32 | 6.74 |
| grumpy | irritated1 | 10.48 | 13.44 | 7.30 |
| surprised | amazed1 | 10.61 | 13.58 | 3.00 |
| thanks | helpful2 | 11.33 | 11.33 | 5.78 |
| wiggle | uh_huh_tilt + yeah_nod | 11.55 | 11.55 | 0.00 |
| scared | fear1 | 11.58 | 11.58 | 12.43 |
| confused | incomprehensible2 | 11.60 | 11.60 | 7.40 |
| look down | look + 0 + 18 | 12.60 | 12.60 | 0.00 |
| proud | proud3 | 14.08 | 14.08 | 10.30 |
| hello | welcoming1 | 14.45 | 14.45 | 7.92 |
| look up | look + 0 + -22 | 15.40 | 15.40 | 0.00 |
| peekaboo | side_peekaboo | 15.85 | 15.85 | 23.87 |
| shy | shy1 | 16.96 | 16.96 | 10.99 |
| happy | enthusiastic2 | 18.25 | 18.25 | 8.19 |
| dance | jackson_square + side_to_side_sway + side_to_side_sway + stumble_and_recover + yeah_nod + yeah_nod + uh_huh_tilt + uh_huh_tilt | 19.79 | 19.79 | 27.90 |
| dance | side_to_side_sway + side_to_side_sway + uh_huh_tilt + uh_huh_tilt + interwoven_spirals + yeah_nod + yeah_nod + dizzy_spin + dizzy_spin | 19.93 | 19.93 | 25.91 |
| happy | cheerful1 | 20.54 | 20.54 | 8.00 |
| yes | understanding2 | 21.79 | 21.79 | 0.00 |
| yes | yes1 | 21.87 | 21.87 | 0.00 |
| look left | look + 40 + 0 | 22.00 | 22.00 | 0.00 |
| look right | look + -40 + 0 | 22.00 | 22.00 | 0.00 |
| dance | dance2 | 23.58 | 23.58 | 21.33 |
| fierce | grid_snap + side_glance_flick + yeah_nod | 25.92 | 25.92 | 0.00 |
| fierce | furious1 | 33.29 | 33.29 | 7.01 |
| no | no1 | 33.69 | 33.69 | 0.00 |
| no | no_excited1 | 33.88 | 33.88 | 0.00 |
