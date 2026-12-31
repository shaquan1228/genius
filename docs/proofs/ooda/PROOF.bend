import Base
import ../logic.bend as Logic
import ../types.bend as T
import ./main.bend as Loop
import ./SPEC.bend as Spec
import ./LAWS.bend as Laws
import ./trace.bend as Trace

def phase_agrees(+phase: T.Phase)
  -> Logic.SubjectAgrees(T.Phase, Loop.is_recorded_observation, Spec.RecordedObservation, phase):
  match phase:
    case T.Observed{_, T.Returned{_}}: (_ => Unit{}, _ => {==})
    case T.Observed{_, T.NoResponse{}}: Logic.false_agrees_with_empty()
    case T.Oriented{}: Logic.false_agrees_with_empty()
    case T.Decided{}: Logic.false_agrees_with_empty()
    case T.Acted{}: Logic.false_agrees_with_empty()

def required_from_spec(+a: Bool, +b: Bool, witness: Either<&2, &2, {a == True{} : Bool}, {b == True{} : Bool}>)
  -> {Bool.or(a, b) == True{} : Bool}:
  match a:
    case True{}:
      {==}
    case False{}:
      match witness:
        case Inl{equal}:
          Empty.absurd({b == True{} : Bool}, Logic.false_is_not_true(equal))
        case Inr{equal}:
          equal

def observation_rule() -> Trace.Rule:
  Trace.Decides{Loop.is_recorded_observation, Spec.RecordedObservation, phase_agrees}

def gate_agrees(+step: T.Step, +history: T.History<T.TraceEvent>, nontrivial: T.NonTrivialStep(step))
  -> Logic.Agreement(Loop.observation_allows_act(step, history), Spec.ObservedFirst(step, history)):
  match step:
    case T.AboutToAct{+attempt, +viable_approaches, +uncertain}:
      +multiple: Bool = Nat.is_lt(1n, viable_approaches)
      %Equal.sym(Bool, Bool.or(multiple, uncertain), True{}, required_from_spec(multiple, uncertain, nontrivial)):
        Logic.Agreement(Loop.allow_act(_, _ => Loop.observed_first(attempt, history)),
          Spec.ObservedFirst(T.AboutToAct{attempt, viable_approaches, uncertain}, history))
      Trace.first_agrees(~observation_rule, attempt, T.oldest_first(T.TraceEvent, history))

def Laws.gns001_observation_precedence(step, history, nontrivial, allowed):
  Logic.agreement_sound(Loop.observation_allows_act(step, history), Spec.ObservedFirst(step, history),
    gate_agrees(step, history, nontrivial), allowed)

def Laws.gns001_observation_gate_complete(step, history, nontrivial, observed):
  Logic.agreement_complete(Loop.observation_allows_act(step, history), Spec.ObservedFirst(step, history),
    gate_agrees(step, history, nontrivial), observed)
