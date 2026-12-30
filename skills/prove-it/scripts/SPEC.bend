import Base
import ../../../docs/proofs/types.bend as T
import ../../../docs/proofs/reasoning/observation.bend as Obs
import ../../../docs/proofs/reasoning/history.bend as History
import ./deliverable.bend as D

# This file uses the types of the code under proof, but none of its functions.

def about(question: D.Question, artifact: D.Artifact) -> T.Source:
  match question artifact:
    case D.Asked{name, id} D.Contents{artifact_id}: T.TestSuite{id, artifact_id, name}

def prediction(question: D.Question, artifact: D.Artifact, value: Bool) -> T.Hypothesis<about(question, artifact)>:
  match question artifact:
    case D.Asked{_, _} D.Contents{_}: T.Predict{value}

# This answer is `value`, to this question, about this artifact.
def Says(value: Bool, answer: T.Fact, +question: D.Question, +artifact: D.Artifact) -> Bool:
  +source: T.Source = about(question, artifact)
  Obs.supported(Obs.check(source, prediction(question, artifact, value), History.from_fact(source, answer)))

# GNS-004's evidence: the recorded answer to this question is `value`.
def Observed(value: Bool, answers: List<&2, T.Fact>, +question: D.Question, +artifact: D.Artifact) -> Data:
  +source: T.Source = about(question, artifact)
  Obs.Evidence(source, prediction(question, artifact, value), History.answer_to(source, answers))

def Evidenced(promise: D.Promise, work: D.Work) -> Type:
  match promise work:
    case D.Promised{+question, near_miss} D.Handed{deliverable, +answers}:
      Observed(True{}, answers, question, deliverable) & Observed(False{}, answers, question, near_miss)

def EveryPromiseEvidenced(promises: List<&2, D.Promise>, +work: D.Work) -> Type:
  match promises:
    case Nil{}: Unit
    case promise <> rest: Evidenced(promise, work) & EveryPromiseEvidenced(rest, work)

# No promises, no evidence.
def Proven(promises: List<&2, D.Promise>, work: D.Work) -> Type:
  match promises:
    case Nil{}: Empty
    case promise <> rest: EveryPromiseEvidenced(promise <> rest, work)

def SomeAnswerSays(value: Bool, answers: List<&2, T.Fact>, +question: D.Question, +artifact: D.Artifact) -> Bool:
  match answers:
    case Nil{}: False{}
    case answer <> earlier:
      +wanted: Bool = value
      Bool.or(Says(wanted, answer, question, artifact), SomeAnswerSays(wanted, earlier, question, artifact))

# Somewhere in the record, a check said no to the deliverable or yes to a near miss.
def Refuted(promises: List<&2, D.Promise>, +work: D.Work) -> Bool:
  match promises work:
    case Nil{} _: False{}
    case (D.Promised{+question, near_miss} <> rest) D.Handed{+deliverable, +answers}:
      Bool.or(Bool.or(SomeAnswerSays(False{}, answers, question, deliverable), SomeAnswerSays(True{}, answers, question, near_miss)),
        Refuted(rest, D.Handed{deliverable, answers}))

# The answer is to a promised question, about the deliverable or its near miss.
def Relevant(+answer: T.Fact, promises: List<&2, D.Promise>, +deliverable: D.Artifact) -> Bool:
  match promises:
    case Nil{}: False{}
    case D.Promised{+question, near_miss} <> rest:
      Bool.or(Bool.or(History.answers(about(question, deliverable), answer), History.answers(about(question, near_miss), answer)),
        Relevant(answer, rest, deliverable))

def Irrelevant(+answer: T.Fact, promises: List<&2, D.Promise>, work: D.Work) -> Data:
  match work:
    case D.Handed{deliverable, _}: {Relevant(answer, promises, deliverable) == False{}: Bool}

def also(answer: T.Fact, work: D.Work) -> D.Work:
  match work:
    case D.Handed{deliverable, answers}: D.Handed{deliverable, answer <> answers}
