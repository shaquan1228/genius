import Base
import ../logic.bend as Logic
import ./premises.bend as Premises

def loads_fork(-LoadsFork: Type, -Tinkering: Type, alternatives: Logic.Xor(LoadsFork, Tinkering),
  not_without_loading: (LoadsFork -> Empty) -> Empty) -> LoadsFork:
  match alternatives:
    case Inl{(loading, _)}: loading
    case Inr{(_, no_loading)}: Empty.absurd(LoadsFork, not_without_loading(no_loading))

def fork_loaded_iteration(-Dwell: Data, -Holds: Premises.Term -> Type, premises: Premises.ForkLoading<Dwell, Holds>,
  iteration: Holds(Premises.Iteration{}))
  -> Logic.Iff(Holds(Premises.Justified{}), Holds(Premises.LoadsFork{})):
  match premises:
    case Premises.ForkPremises{dwell_of, loading_or_tinkering, loading_justifies, only_loading_justifies}:
      +dwell: Dwell = dwell_of(iteration)
      (justified => loads_fork(Holds(Premises.LoadsFork{}), Holds(Premises.Tinkering{}), loading_or_tinkering(dwell),
        no_loading => only_loading_justifies(dwell, no_loading, justified)),
       loading_justifies(dwell))

def tinkering_excludes_loading(-LoadsFork: Type, -Tinkering: Type, alternatives: Logic.Xor(LoadsFork, Tinkering),
  tinkering: Tinkering) -> LoadsFork -> Empty:
  match alternatives:
    case Inl{(_, excludes_tinkering)}: Empty.absurd(LoadsFork -> Empty, excludes_tinkering(tinkering))
    case Inr{(_, excludes_loading)}: excludes_loading

def tinkering_never_justified(-Dwell: Data, -Holds: Premises.Term -> Type, premises: Premises.ForkLoading<Dwell, Holds>,
  iteration: Holds(Premises.Iteration{}))
  -> Holds(Premises.Tinkering{}) -> Holds(Premises.Justified{}) -> Empty:
  match premises:
    case Premises.ForkPremises{dwell_of, loading_or_tinkering, _, only_loading_justifies}:
      +dwell: Dwell = dwell_of(iteration)
      tinkering => only_loading_justifies(dwell,
        tinkering_excludes_loading(Holds(Premises.LoadsFork{}), Holds(Premises.Tinkering{}), loading_or_tinkering(dwell), tinkering))
