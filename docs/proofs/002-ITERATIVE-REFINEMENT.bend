import Base
import ./ooda/iteration.bend as Loop

def theorem(
  -Holds: Loop.Term -> Type,
  premises: Loop.Refinement<Holds>,
  nontrivial: Holds(Loop.NonTrivial{}),
  unfinished: Holds(Loop.GoalAchieved{}) -> Empty
) -> Holds(Loop.FollowedByObservation{}):
  match premises:
    case Loop.RefinementPremises{enter_loop, continue_cycle, observe_again}:
      observe_again(continue_cycle(enter_loop(nontrivial)), unfinished)
