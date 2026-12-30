import Base

def Iff(-A: Type, -B: Type) -> Type:
  (A -> B) & (B -> A)

def Xor(-A: Type, -B: Type) -> Type:
  Or(A & (B -> Empty), B & (A -> Empty))

def IsTrue(flag: Bool) -> Data:
  match flag:
    case True{}:
      Unit
    case False{}:
      Empty

def false_is_not_true(equal: {False{} == True{}: Bool}) -> Empty:
  %Equal.sym(Bool, False{}, True{}, equal): IsTrue(_)
  Unit{}

# A successful check gives a witness for Claim, and any witness makes the check pass.
def Agreement(+result: Bool, -Claim: Type) -> Type:
  Iff({result == True{} : Bool}, Claim)

def SubjectAgrees(-S: Data, check: S -> Bool, Claim: S -> Type, +subject: S) -> Type:
  Agreement(check(subject), Claim(subject))

def agreement_sound(-result: Bool, -Claim: Type, agreement: Agreement(result, Claim)) -> {result == True{} : Bool} -> Claim:
  (sound, _) = agreement
  sound

def agreement_complete(-result: Bool, -Claim: Type, agreement: Agreement(result, Claim)) -> Claim -> {result == True{} : Bool}:
  (_, complete) = agreement
  complete

def false_agrees_with_empty() -> Agreement(False{}, Empty):
  (false_is_not_true, impossible => Empty.absurd({False{} == True{} : Bool}, impossible))

# Bend cannot match on a computed Bool in place, so pass it here with a goal for each answer.
def by_cases(+flag: Bool, -Goal: Bool -> Type, yes: Goal(True{}), no: Goal(False{})) -> Goal(flag):
  match flag:
    case True{}: yes
    case False{}: no

def refute(-A: Type, -B: Type, no: (A -> Empty) & (B -> Empty), either: Or(A, B)) -> Empty:
  match no either:
    case (no_a, _) Inl{a}: no_a(a)
    case (_, no_b) Inr{b}: no_b(b)

def neither(-A: Type, -B: Type, no_a: A -> Empty, no_b: B -> Empty) -> Or(A, B) -> Empty:
  either => refute(A, B, (no_a, no_b), either)
