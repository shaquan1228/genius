import Base
import ../types.bend as T
import ./main.bend as Loop
import ./SPEC.bend as Spec

law gns001_observation_precedence:
  for +step: T.Step
  for +history: T.History<T.TraceEvent>
  for nontrivial: T.NonTrivialStep(step)
  for allowed: {Loop.observation_allows_act(step, history) == True{} : Bool}
  Spec.ObservedFirst(step, history)

law gns001_observation_gate_complete:
  for +step: T.Step
  for +history: T.History<T.TraceEvent>
  for nontrivial: T.NonTrivialStep(step)
  for observed: Spec.ObservedFirst(step, history)
  {Loop.observation_allows_act(step, history) == True{} : Bool}
