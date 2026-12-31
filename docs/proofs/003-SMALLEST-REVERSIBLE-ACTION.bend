import Base
import ./ooda/iteration.bend as Loop

def theorem(
  -Holds: Loop.Term -> Type,
  premises: Loop.Stepping<Holds>,
  step: Loop.OpenStep<Holds>
) -> (Holds(Loop.SmallestStep{}) & Holds(Loop.Reversible{})):
  match premises step:
    case Loop.SteppingPremises{enter_decide_phase, choose_step} Loop.Open{_, in_loop, unfinished}:
      choose_step(enter_decide_phase(in_loop), unfinished)
