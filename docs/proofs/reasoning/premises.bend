import Base
import ../logic.bend as Logic

# The terms GNS-004 and GNS-005 use. A theorem holds whatever `Holds` says they mean.
type Term is Data:
  NonTrivial{}
  PrecededByObservation{}
  DistinguishesKnownFromAssumed{}
  DependsOn{}
  ValidatedIndependently{}
  Assumption{}
  CascadeRisk{}
  Iteration{}
  LoadsFork{}
  Tinkering{}
  Justified{}

# GNS-001, then P1, P2, P3 and N from GNS-004.
type Validation<-Holds: Term -> Type> is Type:
  ValidationPremises{
    observed_first: Holds(NonTrivial{}) -> Holds(PrecededByObservation{}),
    observation_classifies: Holds(PrecededByObservation{}) -> Holds(DistinguishesKnownFromAssumed{}),
    unvalidated_is_assumed: Holds(DistinguishesKnownFromAssumed{}) -> (Holds(ValidatedIndependently{}) -> Empty)
      -> Holds(Assumption{}),
    assumed_dependency_creates_risk: Holds(DependsOn{}) -> Holds(Assumption{}) -> Holds(CascadeRisk{}),
    no_cascade_risk: Holds(CascadeRisk{}) -> Empty
  }

# Every iteration has a dwell state, which settles whether it loads a fork.
type ForkLoading<-Dwell: Data, -Holds: Term -> Type> is Type:
  ForkPremises{
    dwell_of: Holds(Iteration{}) -> Dwell,
    loading_or_tinkering: Dwell -> Logic.Xor(Holds(LoadsFork{}), Holds(Tinkering{})),
    loading_justifies: Dwell -> Holds(LoadsFork{}) -> Holds(Justified{}),
    only_loading_justifies: Dwell -> (Holds(LoadsFork{}) -> Empty) -> Holds(Justified{}) -> Empty
  }
