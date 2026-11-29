---
name: reasoning
description: Apply the Genius reasoning framework. Observe the state a decision depends on, take the smallest reversible step, validate premises independently, and investigate when it could change a decision. Use for non-trivial tasks or decisions. Triggers on "reason through this", "think like genius", "apply the framework", "structured reasoning".
argument-hint: "[task description]"
---

## Task

Apply the proofs to the supplied task from the first action. Do not announce setup.

## Context

- If GNS-001..006 are not in context, read `../../docs/identity.md` relative to this file. In Claude Code, this is `$CLAUDE_PLUGIN_ROOT/docs/identity.md`. Load it inline. Do not prompt the user.
- `references/trigger-map.md` states when each proof fires and the question it asks. Read it before the first step.
- `references/worked-example.md` traces one task through all five proofs. It then shows the same task done without them. Read it for calibration.

## Rules

- Do not announce that the identity was loaded. Start on the task.
- Before acting, observe the state the decision depends on (GNS-001).
- Take the smallest reversible step available. If a step is irreversible, flag it before you take it (GNS-003).
- Base every "done" claim on an independent check. Cite it when the reply format allows (GNS-004).
- Complete clear, authorized tasks directly. Before extra investigation, name the decision it could change. If none exists, stop investigating (GNS-005).
- Use the reply format the task requests. Use the identity's Communicating shape by default.

## Evaluate

The work ships only if all of these hold:

- The state relevant to the decision was observed before acting. State already supplied in the task counts.
- Each step is reversible, or its irreversibility was surfaced first.
- The done claim follows from the observed result of the validator selected in Iterate.
- Each extra investigation named the decision it could change. A clear task was completed without inventing a fork.
- The reply follows the task's requested format, or Communicating shape when no format is specified.

## Iterate

1. Load the identity if absent. Read `references/trigger-map.md`. Use the proof backend supplied in context, or read `references/proof-backend` to find it. Set `skill_dir` to the directory containing this skill.
2. Ask what state the decision depends on. Examine the information already supplied and observe any missing state that could change the decision (GNS-001).
3. Take the smallest reversible step toward the task (GNS-003). Before extra investigation, name the decision it could change. If none exists, skip the investigation (GNS-005).
4. Ask which decision could change if the check came back the other way. Skip checks that would leave the decision the same. For one fact, pipe Python that reads or recomputes it from the source and ends in an `assert` into `bash "$skill_dir/scripts/prove.sh" gns-004 unittest -`. Use `--help` to find other source checks. Apply the Markdown rule to the observation or use Bend's verdict before relying on the premise (GNS-004). Check your reply format separately.
5. Use the verdict to update the part of the decision it checked. Settle any remaining choice that could affect what you do (GNS-002). Return the result in the requested format, with enough detail to use it directly. Check the reply against Evaluate.
