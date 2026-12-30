import Base
import ../../../docs/proofs/types.bend as T
import ../../../docs/proofs/reasoning/observation.bend as Obs
import ../../../docs/proofs/reasoning/history.bend as History
import ../../../docs/proofs/reasoning/main.bend as Model

# A sentence and its check, under one id of their contents.
type Question is Data:
  Asked{name: String, id: String}

type Artifact is Data:
  Contents{id: String}

# Made before the work: a question, and something the check must say no to.
type Promise is Data:
  Promised{question: Question, near_miss: Artifact}

# What was handed over, and every answer recorded so far.
type Work is Data:
  Handed{deliverable: Artifact, answers: List<&2, T.Fact>}

type Claim is Data:
  Expect{question: Question, artifact: Artifact, expected: Bool}

def opposite(claim: Claim) -> Claim:
  match claim:
    case Expect{question, artifact, expected}: Expect{question, artifact, Bool.not(expected)}

def source(claim: Claim) -> T.Source:
  match claim:
    case Expect{Asked{name, id}, Contents{artifact}, _}: T.TestSuite{id, artifact, name}

def predicted(claim: Claim) -> T.Hypothesis<source(claim)>:
  match claim:
    case Expect{Asked{name, id}, Contents{artifact}, expected}: T.Predict{expected}

def confirms(fact: T.Fact, +claim: Claim) -> Bool:
  Obs.supported(Obs.check(source(claim), predicted(claim), History.from_fact(source(claim), fact)))

def unopposed(+claim: Claim, answers: List<&2, T.Fact>) -> Bool:
  match answers:
    case Nil{}: True{}
    case +answer <> +earlier: Bool.and(Bool.not(confirms(answer, opposite(claim))), unopposed(claim, earlier))

# GNS-004 needs a supporting answer. No recorded answer may say the opposite.
def settled(+claim: Claim, +answers: List<&2, T.Fact>) -> Bool:
  Bool.and(Obs.supported(Model.verdict(source(claim), predicted(claim), answers)), unopposed(claim, answers))

def kept(promise: Promise, work: Work) -> Bool:
  match promise work:
    case Promised{+question, near_miss} Handed{deliverable, +answers}:
      Bool.and(settled(Expect{question, deliverable, True{}}, answers), settled(Expect{question, near_miss, False{}}, answers))

def all_kept(promises: List<&2, Promise>, +work: Work) -> Bool:
  match promises:
    case Nil{}: True{}
    case promise <> rest: Bool.and(kept(promise, work), all_kept(rest, work))

# Promising nothing proves nothing.
def done(promises: List<&2, Promise>, work: Work) -> Bool:
  match promises:
    case Nil{}: False{}
    case promise <> rest: all_kept(promise <> rest, work)
