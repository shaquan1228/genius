# Pitfalls

## Proofs that prove nothing

- **The law repeats the code.** `authorize(x) == authorize(x)` always holds. Describe the outcome from the data: "both ids are listed in this project".
- **The law covers only an edge.** "An empty list rejects" says nothing about a list with one wrong entry.
- **The law is one-sided.** "Allowed implies member" also holds for code that rejects everyone. Prove the reverse too, or test it.
- **The premise cannot happen.** A law that starts from an impossible hypothesis proves anything. Show one input that satisfies every hypothesis.
- **The failure is only a broken proof.** A changed function can break an old proof while the law stays true. Only an input that breaks the rule shows a bug.
- **The model is not the code.** A hand-written copy can differ from the original. Prefer the compiled module.

## Calling the compiled module

- It is a default export: `import Policy from './policy.mjs'`. A constructor is `{ $: 'Participant', id, project }`. A list is nested `{ $: 'Con', head, tail }` ending in `{ $: 'Nil' }`.
- **Values inside data are not checked.** A negative `Nat` inside a list goes straight through, and the proof no longer applies. Validate inputs before the call.
- **`U32` wraps.** `4294967295 + 2` is `1`, so a limit law can hold while the real total is over. Use `Nat` for totals.
- Regenerate the module whenever the Bend file changes.

## Bend errors

- **`consumed more than once`.** Values are used once by default. Mark a reused one with `+`, in parameters and in patterns: `case Participant{+pid, +pp}`.
- **`a match cannot scrutinize a computed value`.** Bind it as a parameter of a helper `def`. This applies to destructuring a pair too.
- **A `True{}` or `False{}` contradiction.** `false_is_not_true` in `example/PROOF.bend` turns it into `Empty`; `Empty.absurd` closes the branch.
- **A stuck goal.** Put `?name` in its place to print the goal.
