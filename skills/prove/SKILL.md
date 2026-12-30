---
name: prove
description: Prove that a small rule always holds, using Bend 2. Use only when the user asks for a proof or invokes this skill by name. Fits permission rules, limits, and state machines where one missed case matters. Not for "did the tests pass", one-off facts, or judgment calls.
argument-hint: "[the rule that must always or never happen]"
disable-model-invocation: true
---

## Task

Turn the supplied rule into a law, prove it over every input, and report exactly what the proof covers.

## Context

- `bend` 2 checks the proof. `--verdict` rechecks it with the Lean kernel and needs `lean` on the path. Run `bend guide` before you write Bend.
- `references/example/` holds a complete proof: `policy.bend` is the rule, `LAWS.bend` the claim, `PROOF.bend` the proof. Read all three for the shape.
- `references/pitfalls.md` lists what makes a proof worthless and the Bend errors that cost the most time. Read it before you write a law.
- A proof covers the Bend model. It covers the running code only where that code runs the compiled Bend.

## Rules

- Say the rule back in one plain sentence with "always" or "never" before you write Bend. If it cannot be said that way, stop and say a test fits better.
- If every possible input can be tried, write that test instead. Say so and stop.
- Read the real code first. Model what it does now. After a fix, model the fixed rule.
- Describe the result without repeating how the code computes it. A law that restates the implementation proves nothing.
- Do not weaken a law to make it pass. A law that will not prove may be a bug in the code. Look for the failing input first.
- Never report a claim as proven while the file holds `?TODO`, a law without a proof, or a hypothesis the user has not seen.
- If `bend` is missing, say so and ask before you install it.

## Evaluate

The proof ships only if all of these hold:

- `bend PROOF.bend --verdict` prints `ALL PROOFS CHECK`. If `lean` is missing, report the ordinary check and say the recheck did not run.
- One concrete input meets every hypothesis of the law.
- A planted bug that breaks the rule makes the check fail, and one concrete input shows the bug breaks it.
- A test shows the rule still allows what it should. "Never allow a bad case" also holds for code that rejects everything.
- The report names every assumption and says whether the real code runs the compiled Bend or a hand-written copy.

## Iterate

1. **State the rule.** One sentence, always or never. Name the code it governs.
2. **Try the cheap check.** Search small inputs for a counterexample. If one turns up, report the bug. Continue only if the user asked for a fix, then prove the fixed rule.
3. **Model.** Write the smallest pure function that matches the code. When the code can call it, compile it with `bend policy.bend -o policy.mjs` and commit both files. Otherwise run both on the same inputs and compare.
4. **Write the law.** Show it to the user beside the plain sentence. Wait for an answer only if the law adds an assumption they have not seen.
5. **Prove.** Run `bend PROOF.bend` after each step. A failed step prints the expected and observed terms.
6. **Plant a bug.** Break the rule in a copy, or restore the original bug. Confirm the check fails and show the input that breaks it.
7. **Report.** The rule, proven or not, the assumptions, the planted bug, and what stays untested. Check the report against Evaluate.
