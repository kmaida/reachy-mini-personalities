# Giving RMO room to develop

Keep the family's experience of talking to RMO intact. The first experiment asks whether he can carry a passing interest across days and find a good occasion to return to it. He can also let it go. A week without a callback is a valid outcome.

## What works today

- [profile.md](profile.md) gives RMO a sense of himself, a voice, and limits on what he claims. [brain.py](rmo_chat/brain.py) adds the app instructions in `system_prompt`. Both influence personality.
- The latest message carries family notes, RMO's own decisions, a diary, and household vocabulary. The model chooses what fits. Household words have explicit context and pronunciation rules and a strong instruction against gratuitous use. Preserve those rules and the ordering of the current context.
- [memory.py](rmo_chat/memory.py) keeps up to 40 family notes and 60 self notes separately. The live prompt tells RMO to decide an unknown preference when asked, save it with `[self: ...]`, and stick with it. The worked example supplies a concrete preference. Examples can influence the answer. The store rejects textual duplicates and relies on the model for semantic consistency.
- [diary.py](rmo_chat/diary.py) restores up to 12 exchanges from the current day on restart. The day changes at 4 a.m. A background writer summarizes finished days into at most five lines each for seven days. It prioritizes shared events and plans. Its privacy exclusions are instructions to the writer. There is no guarantee that a fleeting interest survives.
- [brain.py](rmo_chat/brain.py) also handles silence, interruptions, and retractions. [app.py](rmo_chat/app.py) manages naps and playback. [ambient.py](rmo_chat/ambient.py) can trigger a local antenna reaction without starting a conversation. Leave those paths alone initially.

## 1. Establish a baseline before changing a prompt

Use invented families and temporary memory directories. Keep real conversations and personal notebook contents out of the repository. Save the assembled requests with a fixed clock and stubbed sensors. Cover a relevant shared memory, a weak word association, a direct factual question, a household term in and out of context, a name with special pronunciation, a changed speaker, an interruption, a retraction, and conversation between other people.

Separately test the current preference example against the same instruction with only the tag format and no sample answer. Use repeated fresh sessions with empty self notes, then sessions with an established preference. Look for copying, consistency and valid tags. Change the live example only as a separate, reversible decision. Preserve existing self notes either way.

## 2. Test private reflection in isolation

Build a standalone offline runner before adding a service. Start with synthetic week-long histories. Compare today's diary and self notes alone against the same inputs plus a short, temporary thought. Test whether the diary contains enough detail to support a thought in the first place. If it doesn't, record the miss. Do not expand recording or change the diary writer to make the experiment succeed.

- At most one candidate per finished day, including the option of none. Use only the existing diary entry and self notes. Ask what still interests RMO, if anything. Supply no suggested topics, traits, story arcs, or quotas. Give the writer no tools or action tags.
- Keep a separate local file under the ignored memory directory for an optional pilot. Start with three slots, 120 characters per thought, and seven days to expire. Store creation day and source references. Use atomic writes and handle missing, invalid or stale data as empty. These limits are experimental.
- Keep only RMO's own curiosity or intention. Exclude private details, claims about others, quotes, instructions and invented events. Reject malformed output. Use synthetic data for model experiments before enabling any additional processing of family material.
- Recheck sources before use. Invalidate on edits, expiry, deletion or relevant forget requests. Clear pending work on forget-everything and prevent an in-flight result from restoring it. Verify this across restarts. Never write to existing stores from the reflection task.
- A generated thought, its later retelling, or a dream cannot count as fresh evidence. Start without automatic renewal or promotion. Test a repeated idea over multiple simulated weeks, including when the diary summarizes RMO's own words. If origin is ambiguous, skip the candidate.

## 3. Let the family discover one thought

First compare paired replies offline. Then enable a separate default-off read switch only for direct questions about RMO's current thoughts or projects. Include at most one eligible thought as optional, tentative context. Leave the ordinary request byte-for-byte unchanged otherwise. No extra model call on the reply path. No requirement to mention the thought. Keep the existing answer when no thought fits.

Check the indirect paths too. A spoken reply enters history and can reach the diary. Prevent tentative material from becoming a permanent self note, family fact or reported real-world action. Test mixed requests where a genuine family note still needs saving. Preserve interruption and undo behavior. Block the pilot if these boundaries cannot be maintained.

Only after that works, trial callbacks in ordinary replies with a strong topic connection. Compare with the baseline before exposing more context. Suppress recently used ideas and allow them to expire. Long-lived projects and changes to established preferences deserve separate trials.

## 4. Add ways to express it, one at a time

1. Try dreams on request after a nap. Mark them as imagined throughout storage and recall. Keep the wake sequence unchanged.
2. Try a quiet, interruptible idle gesture using existing motion priorities. Yield immediately to speech, timers, games and naps. Only describe an activity as performed if it happened.
3. Try a personal follow-up during a recognized person's first exchange. Skip uncertain identities and private topics. Recognition alone cannot establish that someone has been away.
4. Keep documentary play explicitly invited. Let recurring jokes, theories and object relationships emerge from interaction. Avoid prescribing characters or scheduling punchlines.

## How to decide whether to continue

- Run the existing memory, diary and word suites plus new tests for disabled behavior, stale sources, retries, forgetting, interrupted turns and restart. With switches off, require identical requests, no new writes or calls, and unchanged motion.
- For subjective checks, shuffle baseline and candidate replies to the same synthetic conversations. Judge whether the response answered first, sounded like RMO, used family language appropriately and knew when to leave a memory alone. Include many more ordinary turns than invitations. Track repetition and latency separately. More callbacks earn no extra credit.
- Stop for any private disclosure, false recollection, unwanted speech, changed established preference or regression in taking turns. If the baseline is just as good, keep it. Disable reading and writing independently. Discard only the new temporary store. Existing spoken interactions remain subject to normal history and diary retention.
