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
- `scripts/deliverable.bend` defines done with the Genius proofs. Every promise needs a recorded answer from its own check: true for the deliverable, false for a counterexample. This is GNS-004.
- `../../docs/postulates/001-THE-LOOP-IS-EPISTEMOLOGY.md` is the stance: reasoning gives a hypothesis, and only an observation settles it.
- Bend proves that the recorded answers meet the promises. It cannot tell whether a promise is the right one, or whether its check really tests its sentence. The user judges both, so keep them readable.

## Rules

- Choose the deliverable yourself. Ask what the user could open and see for themselves, with the least trust in you. Pick the strongest one the session can produce.
- Look at the inputs first, then promise before you produce. A promise written after the result describes the result.
- Each promise is one plain sentence about the deliverable that could turn out false. Together they cover the request. Any claim in the deliverable that no promise covers is still a hypothesis, so mark it as one.
- Observe the deliverable itself. A check of your own summary, log, or claim proves nothing.
- The counterexample is a near miss: what a plausible but wrong attempt would hand over. An empty or unrelated file is not one.
- When only judgment can settle a sentence, the check asks someone who did not produce the deliverable, and you say who. A fresh agent that sees only the deliverable counts. If nobody can answer, leave it as a hypothesis and do not promise it.
- Do not settle the same deliverable again in the hope of a different answer. `attempts.log` in the folder keeps every try.
- Never edit the folder that `prove.sh` writes. To change a promise, start a new folder and report what changed and why.
- Without `PROVED` from `prove.sh`, the work is not proven. Say so.

## Evaluate

- `prove.sh settle` prints `PROVED` for the exact deliverable you hand over.
- The user can open the deliverable and follow it without this conversation.
- Someone who reads only the promises would agree that they answer the request.
- The report separates what was observed from what is still a hypothesis.

## Iterate

1. **Observe.** Read the request and the session. Find what is really being asked and what would settle it.
2. **Predict.** Name the deliverable. Write each promise, its check, and its counterexample, then record them with `prove.sh predict`. Show the user the promises, then continue.
3. **Produce.** Make the deliverable.
4. **Settle.** Open the deliverable and look at it as the user will. Then run `prove.sh settle`. On a refusal, find out whether the deliverable or the promise was wrong. Fix the deliverable and settle again.
5. **Hand over.** Give the deliverable, each promise with what its check does and what it answered, every refusal, any promise you changed, and what remains a hypothesis.
