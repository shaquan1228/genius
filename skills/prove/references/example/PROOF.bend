import Base
import ./policy.bend as Policy
import ./LAWS.bend as Laws

def IsTrue(flag: Bool) -> Data:
  match flag:
    case True{}: Unit
    case False{}: Empty

def false_is_not_true(equal: {False{} == True{} : Bool}) -> Empty:
  %Equal.sym(Bool, False{}, True{}, equal) : IsTrue(_)
  Unit{}

def both(+a: Bool, +b: Bool, proof: {Bool.and(a, b) == True{} : Bool})
  -> {a == True{} : Bool} & {b == True{} : Bool}:
  match a:
    case True{}: ({==}, proof)
    case False{}: Empty.absurd({False{} == True{} : Bool} & {b == True{} : Bool}, false_is_not_true(proof))

def member_step(+here: Bool, +there: Bool, -Here: Type, -There: Type,
  head: {here == True{} : Bool} -> Here, tail: {there == True{} : Bool} -> There,
  proof: {Bool.or(here, there) == True{} : Bool}) -> Or(Here, There):
  match here:
    case True{}: Inl{head({==})}
    case False{}: Inr{tail(proof)}

def member_sound(+ps: List<&2, Policy.Participant>, +id: U32, +project: U32,
  proof: {Policy.member(ps, id, project) == True{} : Bool}) -> Laws.InProject(ps, id, project):
  match ps:
    case Nil{}: false_is_not_true(proof)
    case Con{Policy.Participant{+pid, +pp}, +rest}:
      member_step(Bool.and(U32.is_eq(pid, id), U32.is_eq(pp, project)), Policy.member(rest, id, project),
        {U32.is_eq(pid, id) == True{} : Bool} & {U32.is_eq(pp, project) == True{} : Bool},
        Laws.InProject(rest, id, project),
        equal => both(U32.is_eq(pid, id), U32.is_eq(pp, project), equal),
        equal => member_sound(rest, id, project, equal), proof)

def both_members(+ps: List<&2, Policy.Participant>, +sender: U32, +recipient: U32, +project: U32,
  proofs: {Policy.member(ps, sender, project) == True{} : Bool} & {Policy.member(ps, recipient, project) == True{} : Bool})
  -> Laws.InProject(ps, sender, project) & Laws.InProject(ps, recipient, project):
  (from, to) = proofs
  (member_sound(ps, sender, project, from), member_sound(ps, recipient, project, to))

def Laws.no_message_leaves_the_project(ps, sender, recipient, project, allowed):
  both_members(ps, sender, recipient, project,
    both(Policy.member(ps, sender, project), Policy.member(ps, recipient, project), allowed))
