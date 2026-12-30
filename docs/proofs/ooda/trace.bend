import Base
import ../logic.bend as Logic
import ../types.bend as T

def first_phase(+attempt: T.Attempt, oldest_first: List<&2, T.TraceEvent>) -> Maybe<&2, T.Phase>:
  match oldest_first:
    case Nil{}: None{}
    case T.Entry{key, phase} <> tail:
      List.find.if(T.Phase, phase, _ => first_phase(attempt, tail), T.same_attempt(attempt, key))

def check_phase(check: T.Phase -> Bool, first: Maybe<&2, T.Phase>) -> Bool:
  match first:
    case None{}: False{}
    case Some{phase}: check(phase)

def OnMatch(matches: Bool, here: Type, later: Type) -> Type:
  match matches:
    case True{}: here
    case False{}: later

# The first entry for this attempt must satisfy Claim. An empty history has no witness.
def AtFirst(~Claim: T.Phase -> Type, +attempt: T.Attempt, oldest_first: List<&2, T.TraceEvent>) -> Type:
  match oldest_first:
    case Nil{}: Empty
    case T.Entry{key, phase} <> tail:
      OnMatch(T.same_attempt(attempt, key), Claim(phase), AtFirst(~Claim, attempt, tail))

# A check on a phase, the claim it decides, and why the two always agree.
type Rule is Type:
  Decides{
    check: T.Phase -> Bool,
    Claim: T.Phase -> Type,
    agrees: @+phase: T.Phase -> Logic.SubjectAgrees(T.Phase, check, Claim, phase)
  }

def check(rule: Rule) -> T.Phase -> Bool:
  match rule:
    case Decides{check, _, _}: check

def Claim(rule: Rule) -> T.Phase -> Type:
  match rule:
    case Decides{_, Claim, _}: Claim

def agrees(rule: Rule) -> @+phase: T.Phase -> Logic.Agreement(check(rule)(phase), Claim(rule)(phase)):
  match rule:
    case Decides{_, _, agrees}: agrees

def first_agrees(~rule: Rule, +attempt: T.Attempt, +oldest_first: List<&2, T.TraceEvent>)
  -> Logic.Agreement(check_phase(check(rule), first_phase(attempt, oldest_first)), AtFirst(~(Claim(rule)), attempt, oldest_first)):
  match oldest_first:
    case Nil{}: Logic.false_agrees_with_empty()
    case T.Entry{+key, +phase} <> +tail:
      Logic.by_cases(T.same_attempt(attempt, key),
        matches => Logic.Agreement(
          check_phase(check(rule), List.find.if(T.Phase, phase, _ => first_phase(attempt, tail), matches)),
          OnMatch(matches, Claim(rule)(phase), AtFirst(~(Claim(rule)), attempt, tail))),
        agrees(rule)(phase),
        first_agrees(~rule, attempt, tail))
