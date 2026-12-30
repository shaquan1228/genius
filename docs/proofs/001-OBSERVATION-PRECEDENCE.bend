import Base
import ./types.bend as T
import ./ooda/main.bend as Loop
import ./ooda/SPEC.bend as Spec
import ./ooda/LAWS.bend as Laws
import ./ooda/PROOF.bend as Proof

def theorem(
  +step: T.Step,
  +history: T.History<T.TraceEvent>,
  nontrivial: T.NonTrivialStep(step),
  allowed: {Loop.observation_allows_act(step, history) == True{} : Bool}
) -> Spec.ObservedFirst(step, history):
  Laws.gns001_observation_precedence(step, history, nontrivial, allowed)
