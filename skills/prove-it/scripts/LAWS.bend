import Base
import ../../../docs/proofs/types.bend as T
import ./deliverable.bend as D
import ./SPEC.bend as Spec

# Done means something was promised, and every promise has evidence: a yes for
# the deliverable and a no for its near miss.
law done_needs_evidence:
  for +promises: List<&2, D.Promise>
  for +work: D.Work
  for done: {D.done(promises, work) == True{}: Bool}
  Spec.Proven(promises, work)

# One bad answer is final. Asking again cannot outvote it.
law one_bad_answer_is_final:
  for +promises: List<&2, D.Promise>
  for +work: D.Work
  for refuted: {Spec.Refuted(promises, work) == True{}: Bool}
  {D.done(promises, work) == False{}: Bool}

# An answer about anything else changes nothing: another sentence, check, or artifact.
law nothing_else_counts:
  for +promises: List<&2, D.Promise>
  for +work: D.Work
  for +answer: T.Fact
  for irrelevant: Spec.Irrelevant(answer, promises, work)
  {D.done(promises, Spec.also(answer, work)) == D.done(promises, work): Bool}
