---
name: prove-it
description: Commit to a deliverable before the work, produce it, and let Bend decide whether it is done. Works on any request in the session, from a feature to an audit to an open question. Use when the user invokes it by name or says "prove it".
argument-hint: "[what to prove, or empty for the current work]"
disable-model-invocation: true
---

## Task

Take the request, or the current work if none is given. Predict the deliverable that would settle it, produce that deliverable, and finish only when Bend accepts it.

## Context

- `scripts/prove.sh` records promises, runs their checks, and asks Bend for the verdict. Run it without arguments for usage. It needs `bend` 2, and rechecks with `lean` if that is installed.
- `scripts/LAWS.bend` says what done means, for every possible record. Every promise needs evidence, as GNS-004 requires. One bad answer is final. An answer about anything else changes nothing.
- `../../docs/postulates/001-THE-LOOP-IS-EPISTEMOLOGY.md` is the stance: reasoning gives a hypothesis, and only an observation settles it.
- Bend proves that the recorded answers meet the promises. It cannot tell whether a promise is the right one, or whether its check really tests its sentence. The user judges both, so keep them readable.

## Rules

- Choose the deliverable yourself. Ask what the user could open and see for themselves, with the least trust in you. Pick the strongest one the session can produce.
- Look at the inputs first, then promise before you produce. A promise written after the result describes the result.
- Each promise is one plain sentence about the deliverable that could turn out false. Any claim in the deliverable that no promise covers is still a hypothesis, so mark it as one.
- Account for every part of the request with `prove.sh cover`: promised, impossible, or left out. Start with what the user most needs. If they cannot have it, that is the first thing you tell them.
- Observe the deliverable itself. A check of your own summary, log, or claim proves nothing.
- The counterexample is a near miss: what a plausible but wrong attempt would hand over. An empty or unrelated file is not one.
- When only judgment can settle a sentence, the check asks someone who did not produce the deliverable, and you say who. A fresh agent that sees only the deliverable counts. If nobody can answer, leave it as a hypothesis and do not promise it.
- Every settlement needs fresh answers for the deliverable and every counterexample. A "no" about a deliverable is permanent. Change the deliverable, or report the refusal.
- Use a dedicated proof folder outside the deliverable. Keep the deliverable outside that folder. Run one command at a time in each folder. If the folder is busy, wait for the active command to finish.
- `settle` refreshes only its marked copy of the Bend imports in `FOLDER/genius`. If an older copy or other files are already there without a marker, preserve them by moving that path aside before retrying. Keep the promise and answer records in place.
- Checks must leave their inputs unchanged. Symbolic links inside a checked directory must resolve within that directory. Otherwise a change outside the delivery could invalidate an answer.
- New proof folders record file and directory permission bits. Existing folders retain their original IDs so earlier rejections still count. Start a new folder for a permission-sensitive promise and keep the old record.
- Never edit the folder that `prove.sh` writes. To change a promise, start a new folder and report what changed and why.
- The tester is a fresh agent that did not write the promises. If you cannot start one, say that nobody tested them.
- Without `PROVED` from `prove.sh`, the work is not proven. Say so.

## Evaluate

- `prove.sh settle` prints `PROVED` for the exact deliverable you hand over.
- The user can open the deliverable and follow it without this conversation.
- Someone who reads only the promises and what `cover` recorded would agree that nothing in the request is missing.
- The report separates what was observed from what is still a hypothesis.

## Iterate

1. **Observe.** Read the request and the session. Find what is really being asked and what would settle it.
2. **Predict.** Name the deliverable. Write each promise, its check, and its counterexample, then record them with `prove.sh predict`. Account for the request with `prove.sh cover`. Show the user the promises, then continue.
3. **Test the promises.** Give a tester the request and the folder, nothing else. It tries to make something that does not answer the request but gets a yes from every `promises/NAME/asked/check`. Record each fake with `prove.sh try`. If one gets through, start a new folder whose promises reject it, with the fake as a near miss, and try every earlier fake again there. Stop when the tester fails, or after three rounds. A fake that still passes then is a known gap. If you strengthened the promises after the last round, say that nobody has tested them since.
4. **Produce.** Make the deliverable.
5. **Settle.** Open the deliverable and look at it as the user will. Then run `prove.sh settle`. On a refusal, find out whether the deliverable or the promise was wrong. Fix the deliverable and settle again.
6. **Hand over.** Lead with any part of the request that is impossible or left out. Then give the deliverable, what the tester tried, any known gap, each promise with what its check does and what it answered, every refusal, any promise you changed, and what remains a hypothesis.
