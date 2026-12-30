import Base
import ../../../docs/proofs/types.bend as T
import ./deliverable.bend as D
import ./SPEC.bend as Spec

# Done means every promise has evidence, for the deliverable and its near miss.
law done_needs_evidence:
  for +promises: List<&2, D.Promise>
  for +deliverable: String
  for +history: List<&2, T.Fact>
  for done: {D.done(promises, deliverable, history) == True{}: Bool}
  for +promise: D.Promise
  for promised: Spec.Among(promise, promises)
  Spec.Evidenced(promise, deliverable, history)

# One bad answer is final. Asking again cannot outvote it.
law one_bad_answer_is_final:
  for +promises: List<&2, D.Promise>
  for +deliverable: String
  for +history: List<&2, T.Fact>
  for done: {D.done(promises, deliverable, history) == True{}: Bool}
  for +promise: D.Promise
  for promised: Spec.Among(promise, promises)
  for +fact: T.Fact
  for recorded: Spec.Recorded(fact, history)
  for bad: {Spec.breaks(promise, deliverable, fact) == True{}: Bool}
  Empty

# An answer about anything else changes nothing: another sentence, check, or artifact.
law nothing_else_counts:
  for +promise: D.Promise
  for +deliverable: String
  for +history: List<&2, T.Fact>
  for +fact: T.Fact
  for unrelated: {Spec.concerns(promise, deliverable, fact) == False{}: Bool}
  {D.kept(promise, deliverable, fact <> history) == D.kept(promise, deliverable, history): Bool}
