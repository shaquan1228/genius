import Base
import ../../../docs/proofs/types.bend as T
import ../../../docs/proofs/reasoning/observation.bend as Obs
import ../../../docs/proofs/reasoning/history.bend as History
import ../../../docs/proofs/reasoning/SPEC.bend as Genius
import ./deliverable.bend as D

# Written out here, not borrowed from the code under proof: an answer belongs to
# one sentence and check, one artifact, and one name.
def question(name: String, asked: String, artifact: String) -> T.Source:
  T.TestSuite{asked, artifact, name}

# GNS-004's evidence: this history holds an answer that agrees with the prediction.
def Seen(+source: T.Source, expected: T.Answer(source), history: List<&2, T.Fact>) -> Data:
  Obs.Evidence(source, T.Predict{expected}, History.answer_to(source, history))

def Evidenced(promise: D.Promise, +deliverable: String, +history: List<&2, T.Fact>) -> Type:
  match promise:
    case D.Promised{+name, +asked, +near_miss}:
      Seen(question(name, asked, deliverable), True{}, history) & Seen(question(name, asked, near_miss), False{}, history)

# The check said no to the deliverable, or yes to the near miss.
def breaks(promise: D.Promise, +deliverable: String, +fact: T.Fact) -> Bool:
  match promise:
    case D.Promised{+name, +asked, +near_miss}:
      Bool.or(D.against(question(name, asked, deliverable), True{}, History.from_fact(question(name, asked, deliverable), fact)),
        D.against(question(name, asked, near_miss), False{}, History.from_fact(question(name, asked, near_miss), fact)))

# The answer is about exactly what was promised: same sentence, check, and artifact.
def concerns(promise: D.Promise, +deliverable: String, +fact: T.Fact) -> Bool:
  match promise:
    case D.Promised{+name, +asked, +near_miss}:
      Bool.or(History.answers(question(name, asked, deliverable), fact), History.answers(question(name, asked, near_miss), fact))

def Among(+promise: D.Promise, promises: List<&2, D.Promise>) -> Data:
  Genius.Member(D.Promise, promise, promises)

def Recorded(+fact: T.Fact, history: List<&2, T.Fact>) -> Data:
  Genius.Member(T.Fact, fact, history)
