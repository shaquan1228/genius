import Base
import ../../../docs/proofs/types.bend as T
import ../../../docs/proofs/logic.bend as Logic
import ../../../docs/proofs/reasoning/observation.bend as Obs
import ../../../docs/proofs/reasoning/history.bend as History
import ../../../docs/proofs/reasoning/main.bend as Model

# Made before the work: a check, and something the check must reject.
type Promise is Data:
  Promised{name: String, +check: String, +counterexample: String}

def ran(+name: String, +check: String, +artifact: String) -> T.Source:
  T.TestSuite{check, artifact, name}

def holds(+name: String, +check: String, +artifact: String, +expected: Bool, +history: List<&2, T.Fact>) -> Bool:
  Obs.supported(Model.verdict(ran(name, check, artifact), T.Predict{expected}, history))

# GNS-004's evidence: a recorded answer from this check on this artifact.
def Observed(+name: String, +check: String, +artifact: String, +expected: Bool, +history: List<&2, T.Fact>) -> Data:
  Obs.Evidence(ran(name, check, artifact), T.Predict{expected}, History.answer_to(ran(name, check, artifact), history))

def kept(+promise: Promise, +deliverable: String, +history: List<&2, T.Fact>) -> Bool:
  match promise:
    case Promised{+name, +check, +counterexample}:
      Bool.and(holds(name, check, deliverable, True{}, history), holds(name, check, counterexample, False{}, history))

def Kept(+promise: Promise, +deliverable: String, +history: List<&2, T.Fact>) -> Type:
  match promise:
    case Promised{+name, +check, +counterexample}:
      Observed(name, check, deliverable, True{}, history) & Observed(name, check, counterexample, False{}, history)

def all_kept(+promises: List<&2, Promise>, +deliverable: String, +history: List<&2, T.Fact>) -> Bool:
  match promises:
    case Nil{}: True{}
    case +head <> +tail: Bool.and(kept(head, deliverable, history), all_kept(tail, deliverable, history))

def AllKept(+promises: List<&2, Promise>, +deliverable: String, +history: List<&2, T.Fact>) -> Type:
  match promises:
    case Nil{}: Unit
    case +head <> +tail: Kept(head, deliverable, history) & AllKept(tail, deliverable, history)

# No promises means nothing was proved.
def accepts(+promises: List<&2, Promise>, +deliverable: String, +history: List<&2, T.Fact>) -> Bool:
  match promises:
    case Nil{}: False{}
    case +head <> +tail: all_kept(head <> tail, deliverable, history)

def Delivered(+promises: List<&2, Promise>, +deliverable: String, +history: List<&2, T.Fact>) -> Type:
  match promises:
    case Nil{}: Empty
    case +head <> +tail: AllKept(head <> tail, deliverable, history)

def both(a: Bool, +b: Bool, yes: {Bool.and(a, b) == True{}: Bool}) -> {a == True{}: Bool} & {b == True{}: Bool}:
  match a:
    case True{}: ({==}, yes)
    case False{}: Empty.absurd({False{} == True{}: Bool} & {b == True{}: Bool}, Logic.false_is_not_true(yes))

def observed(+name: String, +check: String, +artifact: String, +expected: Bool, +history: List<&2, T.Fact>,
  yes: {holds(name, check, artifact, expected, history) == True{}: Bool}) -> Observed(name, check, artifact, expected, history):
  Obs.checked_evidence(ran(name, check, artifact), T.Predict{expected},
    History.answer_to(ran(name, check, artifact), history), yes)

def kept_pair(+name: String, +check: String, +counterexample: String, +deliverable: String, +history: List<&2, T.Fact>,
  yes: {holds(name, check, deliverable, True{}, history) == True{}: Bool} &
    {holds(name, check, counterexample, False{}, history) == True{}: Bool})
  -> Observed(name, check, deliverable, True{}, history) & Observed(name, check, counterexample, False{}, history):
  match yes:
    case (passed, rejected):
      (observed(name, check, deliverable, True{}, history, passed),
        observed(name, check, counterexample, False{}, history, rejected))

def kept_sound(+promise: Promise, +deliverable: String, +history: List<&2, T.Fact>,
  yes: {kept(promise, deliverable, history) == True{}: Bool}) -> Kept(promise, deliverable, history):
  match promise:
    case Promised{+name, +check, +counterexample}:
      kept_pair(name, check, counterexample, deliverable, history,
        both(holds(name, check, deliverable, True{}, history), holds(name, check, counterexample, False{}, history), yes))

def join(+head: Promise, +tail: List<&2, Promise>, +deliverable: String, +history: List<&2, T.Fact>,
  rest: {all_kept(tail, deliverable, history) == True{}: Bool} -> AllKept(tail, deliverable, history),
  yes: {kept(head, deliverable, history) == True{}: Bool} & {all_kept(tail, deliverable, history) == True{}: Bool})
  -> Kept(head, deliverable, history) & AllKept(tail, deliverable, history):
  match yes:
    case (first, others): (kept_sound(head, deliverable, history, first), rest(others))

def all_sound(+promises: List<&2, Promise>, +deliverable: String, +history: List<&2, T.Fact>,
  yes: {all_kept(promises, deliverable, history) == True{}: Bool}) -> AllKept(promises, deliverable, history):
  match promises:
    case Nil{}: Unit{}
    case +head <> +tail:
      join(head, tail, deliverable, history, y => all_sound(tail, deliverable, history, y),
        both(kept(head, deliverable, history), all_kept(tail, deliverable, history), yes))

# Accepting a deliverable proves that every promise about it was observed.
def theorem(+promises: List<&2, Promise>, +deliverable: String, +history: List<&2, T.Fact>,
  yes: {accepts(promises, deliverable, history) == True{}: Bool}) -> Delivered(promises, deliverable, history):
  match promises:
    case Nil{}: Logic.false_is_not_true(yes)
    case +head <> +tail: all_sound(head <> tail, deliverable, history, yes)
