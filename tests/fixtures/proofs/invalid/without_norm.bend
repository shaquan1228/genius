import Base
import ./reasoning/PROOF.bend as Reasoning
import ./reasoning/premises.bend as Premises

# Everything holds except independent validation.
def Holds(term: Premises.Term) -> Type:
  match term:
    case Premises.ValidatedIndependently{}: Empty
    case _: Unit

def bad() -> (Empty -> Empty) -> Empty:
  Reasoning.validation_burden(Holds, Premises.ValidationPremises{
    n => n, o => o, classified => unvalidated => Unit{}, dependency => assumed => Unit{}, risk => risk},
    Unit{}, Unit{})
