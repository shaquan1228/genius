import Base
import ../logic.bend as Logic
import ../types.bend as T
import ./history.bend as History
import ./observation.bend as Obs

def AtReading(+source: T.Source, hypothesis: T.Hypothesis<source>, response: T.Observation<source>,
  earlier: Data) -> Data:
  match response:
    case T.Returned{actual}: Obs.Evidence(source, hypothesis, T.Returned{actual})
    case T.NoResponse{}: earlier

def AtFact(+source: T.Source, hypothesis: T.Hypothesis<source>, fact: T.Fact, earlier: Data) -> Data:
  match fact:
    case T.Reading{recorded, actual}: AtReading(source, hypothesis, History.reading(source, recorded, actual), earlier)
    case _: earlier

def Evidence(+source: T.Source, +hypothesis: T.Hypothesis<source>, facts: List<&2, T.Fact>) -> Data:
  match facts:
    case Nil{}: Empty
    case head <> tail:
      AtFact(source, hypothesis, head, Evidence(source, hypothesis, tail))

# The answer found in `facts` supports the prediction exactly when there is evidence for it.
def Agrees(+source: T.Source, +hypothesis: T.Hypothesis<source>, +facts: List<&2, T.Fact>) -> Type:
  Logic.Agreement(Obs.supported(Obs.check(source, hypothesis, History.answer_to(source, facts))),
    Evidence(source, hypothesis, facts))

def response_agrees(+source: T.Source, +hypothesis: T.Hypothesis<source>, +response: T.Observation<source>,
  +earlier: List<&2, T.Fact>) -> Agrees(source, hypothesis, earlier)
  -> Logic.Agreement(Obs.supported(Obs.check(source, hypothesis,
      History.first_response(source, response, _ => History.answer_to(source, earlier)))),
    AtReading(source, hypothesis, response, Evidence(source, hypothesis, earlier))):
  match response:
    case T.NoResponse{}: agreement => agreement
    case T.Returned{+actual}:
      _ => (Obs.checked_evidence(source, hypothesis, T.Returned{actual}),
        Obs.evidence_supported(source, hypothesis, T.Returned{actual}))

def fact_agrees(+source: T.Source, +hypothesis: T.Hypothesis<source>, +fact: T.Fact, +earlier: List<&2, T.Fact>)
  -> Agrees(source, hypothesis, earlier) -> Agrees(source, hypothesis, fact <> earlier):
  match fact:
    case T.Reading{+recorded, +actual}:
      response_agrees(source, hypothesis, History.reading(source, recorded, actual), earlier)
    case T.Dependency{_, _}: agreement => agreement
    case T.ExternalLoop{_, _}: agreement => agreement
    case T.Observable{_, _}: agreement => agreement
    case T.DefaultEstablished{_}: agreement => agreement
    case T.CascadeOccurred{_, _}: agreement => agreement

def empty_agrees(+source: T.Source, hypothesis: T.Hypothesis<source>)
  -> Logic.Agreement(Obs.supported(Obs.check(source, hypothesis, T.NoResponse{})), Empty):
  match hypothesis:
    case T.Predict{_}: Logic.false_agrees_with_empty()

def lookup_agrees(+source: T.Source, +hypothesis: T.Hypothesis<source>, +facts: List<&2, T.Fact>)
  -> Agrees(source, hypothesis, facts):
  match facts:
    case Nil{}: empty_agrees(source, hypothesis)
    case +head <> +tail: fact_agrees(source, hypothesis, head, tail)(lookup_agrees(source, hypothesis, tail))
