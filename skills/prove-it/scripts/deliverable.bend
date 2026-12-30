import Base
import ../../../docs/proofs/types.bend as T
import ../../../docs/proofs/reasoning/observation.bend as Obs
import ../../../docs/proofs/reasoning/history.bend as History
import ../../../docs/proofs/reasoning/main.bend as Model

# Made before the work. `asked` is the sentence and its check; `near_miss` is
# something the check must reject. Both are ids of the contents.
type Promise is Data:
  Promised{name: String, asked: String, near_miss: String}

def ran(name: String, asked: String, artifact: String) -> T.Source:
  T.TestSuite{asked, artifact, name}

# A recorded answer that goes against what was expected of this source.
def against(+source: T.Source, expected: T.Answer(source), observation: T.Observation<source>) -> Bool:
  match observation:
    case T.NoResponse{}: False{}
    case T.Returned{actual}: Bool.not(Obs.agrees(source, expected, actual))

def never_against(+source: T.Source, +expected: T.Answer(source), history: List<&2, T.Fact>) -> Bool:
  match history:
    case Nil{}: True{}
    case +fact <> +earlier:
      Bool.and(Bool.not(against(source, expected, History.from_fact(source, fact))), never_against(source, expected, earlier))

# GNS-004 needs a supporting answer. No other answer to the same question may disagree.
def settled(+source: T.Source, +expected: T.Answer(source), +history: List<&2, T.Fact>) -> Bool:
  Bool.and(Obs.supported(Model.verdict(source, T.Predict{expected}, history)), never_against(source, expected, history))

def kept(promise: Promise, +deliverable: String, +history: List<&2, T.Fact>) -> Bool:
  match promise:
    case Promised{+name, +asked, +near_miss}:
      Bool.and(settled(ran(name, asked, deliverable), True{}, history), settled(ran(name, asked, near_miss), False{}, history))

def all_kept(promises: List<&2, Promise>, +deliverable: String, +history: List<&2, T.Fact>) -> Bool:
  match promises:
    case Nil{}: True{}
    case +promise <> +rest: Bool.and(kept(promise, deliverable, history), all_kept(rest, deliverable, history))

# Promising nothing proves nothing.
def done(promises: List<&2, Promise>, deliverable: String, history: List<&2, T.Fact>) -> Bool:
  match promises:
    case Nil{}: False{}
    case +promise <> +rest: all_kept(promise <> rest, deliverable, history)
