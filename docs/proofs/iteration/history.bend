import Base
import ../types.bend as T
import ../logic.bend as Logic

type Decision<-Claim: Type> is Type:
  Found{evidence: Claim}
  Missing{refute: Claim -> Empty}

def Somewhere(~Q: Data, ~Claim: Q -> T.AttemptEvent<T.Fact> -> T.IterationHistory -> Type,
  +query: Q, history: T.IterationHistory) -> Type:
  match history:
    case T.Start{}: Empty
    case T.Record{event, earlier}: Or(Claim(query, event, earlier), Somewhere(~Q, ~Claim, query, earlier))

def search_earlier(-Here: Type, -Earlier: Type, no_here: Here -> Empty, result: Decision<Earlier>)
  -> Decision<Or(Here, Earlier)>:
  match result:
    case Found{evidence}: Found{Inr{evidence}}
    case Missing{no_earlier}: Missing{Logic.neither(Here, Earlier, no_here, no_earlier)}

def first_match(-Here: Type, -Earlier: Type, here: Decision<Here>, earlier: Unit -> Decision<Earlier>)
  -> Decision<Or(Here, Earlier)>:
  match here:
    case Found{evidence}: Found{Inl{evidence}}
    case Missing{no_here}: search_earlier(Here, Earlier, no_here, earlier(Unit{}))

# A claim about an event and what came before it, and a way to decide it.
type Rule<-Q: Data> is Type:
  Decides{
    Claim: Q -> T.AttemptEvent<T.Fact> -> T.IterationHistory -> Type,
    decide: @+query: Q -> @+event: T.AttemptEvent<T.Fact> -> @+earlier: T.IterationHistory
      -> Decision<Claim(query, event, earlier)>
  }

def Claim(-Q: Data, rule: Rule<Q>) -> Q -> T.AttemptEvent<T.Fact> -> T.IterationHistory -> Type:
  match rule:
    case Decides{Claim, _}: Claim

def decide(-Q: Data, rule: Rule<Q>) -> @+query: Q -> @+event: T.AttemptEvent<T.Fact> -> @+earlier: T.IterationHistory
  -> Decision<Claim(Q, rule)(query, event, earlier)>:
  match rule:
    case Decides{_, decide}: decide

def find(~Q: Data, ~rule: Rule<Q>, +query: Q, +history: T.IterationHistory)
  -> Decision<Somewhere(~Q, ~(Claim(Q, rule)), query, history)>:
  match history:
    case T.Start{}: Missing{impossible => impossible}
    case T.Record{+event, +earlier}:
      first_match(Claim(Q, rule)(query, event, earlier), Somewhere(~Q, ~(Claim(Q, rule)), query, earlier),
        decide(Q, rule)(query, event, earlier), _ => find(~Q, ~rule, query, earlier))

def truth(+value: Bool) -> Decision<{value == True{} : Bool}>:
  match value:
    case True{}: Found{{==}}
    case False{}: Missing{Logic.false_is_not_true}
