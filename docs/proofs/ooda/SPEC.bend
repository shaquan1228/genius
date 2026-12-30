import Base
import ../types.bend as T
import ./trace.bend as Trace

def RecordedObservation(phase: T.Phase) -> Type:
  match phase:
    case T.Observed{_, T.Returned{_}}: Unit
    case _: Empty

def ObservedFirst(step: T.Step, history: T.History<T.TraceEvent>) -> Type:
  match step:
    case T.AboutToAct{attempt, _, _}: Trace.AtFirst(~RecordedObservation, attempt, T.oldest_first(T.TraceEvent, history))
