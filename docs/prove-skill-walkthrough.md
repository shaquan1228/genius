# What should the prove skill prove?

> Superseded. #132 is now `prove-it`, which works on any deliverable. The note about postulate 001 still stands.

Written 2026-12-30 about the Bend stack: #131 (Genius proofs in Bend), #132 (prove skill, draft), #133 (CI). Nothing here has been applied to those PRs.

## Short version

- #132 does not use the Bend code in #131 or any postulate. It teaches an agent to write new Bend from nothing for one rule in someone's code.
- A skill that takes a postulate and builds a proof from the existing Bend code is a better fit for Genius. A first try on postulate 001 worked, and it found a real problem.
- **The problem: the Bend version of postulate 001 in #131 is empty.** It passes the checker, but it starts from a situation that can never happen, so anything follows from it.
- Recommendation: fix 001 in #131, then rewrite #132 around postulates.

## What #132 does now, and why

The idea was: "name a rule that must always hold in your code, and get a proof that covers every input." The example is a messaging rule: both people must be in the project.

That example came from #130 because the code was already there. It was not chosen because Genius needs it. The result works, but it is a general Bend tutorial that happens to live in this repo.

It would be used for permission checks, spending limits, and state machines. Those are real uses, but they are rare. In both trials, a short script that tried small inputs found the same bugs. The trials used small rules with bugs planted on purpose.

## What the postulate version does

Input: a postulate, such as "a premise only becomes knowledge by passing through the loop."

1. Say the postulate as "if these things hold, then this follows."
2. Write it with the words #131 already defines: source, prediction, observation, history, supported.
3. Prove it from the existing laws. Anything that cannot be proved stays listed as an assumption.
4. Show that the starting point can happen. Without this step, an empty proof looks the same as a good one.
5. Change one part so the claim should be false, and confirm the check fails.
6. Report: proved, proved only if you accept these assumptions, or not proved.

## The first try: postulate 001

All results below are from Bend 2.0.40 with `--verdict` (Lean 4.34.0).

### The current version is empty

It says: if there is no finding for a source, then nothing about that source is known. But a finding can be made up for any source without running anything. So "there is no finding" is never true. This passes the checker:

```bend
import Base
import ../proofs/types.bend as T
import ./P001.bend as Postulate

# Nobody ran anything: this finding is made up, for any source.
def invented(source: T.Source) -> Postulate.Finding<source>:
  match source:
    case T.CommittedFile{_, _}: Postulate.Recorded{T.Returned{None{}}, {==}}
    case T.TestSuite{_, _, _}: Postulate.Recorded{T.Returned{True{}}, {==}}
    case T.ParserCase{_, _}: Postulate.Recorded{T.Returned{T.Accepted{}}, {==}}

# So the postulate's starting point is impossible, and anything follows from it.
def anything(source: T.Source, -Claim: Type, no_finding: Postulate.Finding<source> -> Empty) -> Claim:
  Empty.absurd(Claim, no_finding(invented(source)))
```

`anything` proves any claim at all from the postulate's starting point. The cause is that `Finding` asks for an answer of the right shape. It does not ask for an answer that was recorded.

### A version that says something

Tie the claim to the recorded history. If Genius counts a claim as supported, then the history holds a reading of that claim's source:

```bend
import Base
import ../proofs/types.bend as T
import ../proofs/reasoning/observation.bend as Obs
import ../proofs/reasoning/history.bend as History
import ../proofs/reasoning/main.bend as Model

def Answered(+source: T.Source, history: List<&2, T.Fact>) -> Data:
  {T.received(source, History.answer_to(source, history)) == True{}: Bool}

def supported_was_received(+source: T.Source, +hypothesis: T.Hypothesis<source>, +observation: T.Observation<source>,
  supported: {Obs.supported(Obs.check(source, hypothesis, observation)) == True{}: Bool})
  -> {T.received(source, observation) == True{}: Bool}:
  match hypothesis observation:
    case T.Predict{_} T.NoResponse{}: supported
    case T.Predict{_} T.Returned{_}: {==}

# If Genius counts a claim as supported, this history holds a reading of its source.
def theorem(+source: T.Source, +hypothesis: T.Hypothesis<source>, +history: List<&2, T.Fact>,
  known: {Obs.supported(Model.verdict(source, hypothesis, history)) == True{}: Bool}) -> Answered(source, history):
  supported_was_received(source, hypothesis, History.answer_to(source, history), known)

def suite() -> T.Source: T.TestSuite{"run-1", ".", "test_a.py"}

# Both sides can really happen: no reading means no support; a reading can support.
def nothing_read() -> {Obs.supported(Model.verdict(suite, T.Predict{True{}}, Nil{})) == False{}: Bool}: {==}
def something_read() -> {Obs.supported(Model.verdict(suite, T.Predict{True{}}, T.Reading{suite, True{}} <> Nil{})) == True{}: Bool}: {==}
```

This passes too. `nothing_read` and `something_read` show that both situations can happen, so it is not empty.

### What that means for the postulate

- **Proved:** in Genius's own rules, reasoning alone never makes a claim supported. A reading has to be in the history.
- **Still open:** whether "supported" is the same as "known". That is the philosophical part, and Bend cannot settle it.

So 001 splits into a proved part and a smaller open question.

## What it would be used for

| Use | What you get |
|---|---|
| Settle a postulate | Which part is proved, and which part is still a belief |
| Add a new Genius proof | The `.bend` file that goes with the new `.md` file |
| Check the proofs you have | Empty ones get caught, as 001 was |

GNS-002 and GNS-003 are worth checking next. Their Bend versions take the main steps as assumptions about unnamed things, so they prove "if you accept the rules, the rules apply." That may be all they were meant to say.

## What it will not do

- **Tell you a claim is true.** It shows what follows from what. A made-up reading in the history counts the same as a real one.
- **Work on any topic yet.** #131 only knows three sources: a committed file, a test run, and a parser case. Other topics need new definitions first.
- **Make an agent more accurate.** In the paired poker runs, Bend scored 54 of 200 and Markdown 57, and Bend cost 36% more.
- **Get used often.** It is narrow too. The difference is that it is narrow on Genius's own subject. It is a tool for whoever writes the postulates, not for everyday coding.

## Options

| Option | For | Against |
|---|---|---|
| **A. Rewrite #132 around postulates** (recommended) | Uses #131. Already found one real problem | Mostly useful to people who write Genius proofs |
| B. Keep #132 as it is | Works on code in any repo | Not tied to Genius. Rare use. A test often does the job |
| C. No skill. Keep #131 and #133 | Least to maintain | The next empty proof has nothing looking for it |

With A, the messaging example leaves #132. It can move to #130, where that rule belongs.

## Next steps if you pick A

1. In #131, replace the empty 001 with the grounded version. Update `001-THE-LOOP-IS-EPISTEMOLOGY.md` to match.
2. In #132, rewrite the skill around the six steps above, with 001 as the worked example. Keep the notes on proofs that prove nothing.
3. In #133, test that the 001 example passes, and that `anything` cannot be written for it.
4. Try the skill on GNS-002 and GNS-003 with a fresh agent before calling it done.

## Decide

Is the skill for people writing Genius proofs (A), or for people checking rules in their own code (B)? The rest follows from that.
