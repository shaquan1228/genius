import Base

# The terms GNS-002 and GNS-003 use. A theorem holds whatever `Holds` says they mean.
type Term is Data:
  NonTrivial{}
  GoalAchieved{}
  InOODALoop{}
  Cycle{}
  ActThenObserve{}
  FollowedByObservation{}
  DecidePhase{}
  SmallestStep{}
  Reversible{}

type Refinement<-Holds: Term -> Type> is Type:
  RefinementPremises{
    enter_loop: Holds(NonTrivial{}) -> Holds(InOODALoop{}),
    continue_cycle: Holds(InOODALoop{}) -> (Holds(Cycle{}) & Holds(ActThenObserve{})),
    observe_again: (Holds(Cycle{}) & Holds(ActThenObserve{})) -> (Holds(GoalAchieved{}) -> Empty)
      -> Holds(FollowedByObservation{})
  }

type Stepping<-Holds: Term -> Type> is Type:
  SteppingPremises{
    enter_decide_phase: Holds(InOODALoop{}) -> Holds(DecidePhase{}),
    choose_step: Holds(DecidePhase{}) -> (Holds(GoalAchieved{}) -> Empty) -> (Holds(SmallestStep{}) & Holds(Reversible{}))
  }

# A step inside the loop, toward a goal not yet reached.
type OpenStep<-Holds: Term -> Type> is Type:
  Open{
    nontrivial: Holds(NonTrivial{}),
    in_loop: Holds(InOODALoop{}),
    unfinished: Holds(GoalAchieved{}) -> Empty
  }
