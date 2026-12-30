import Base
import ./policy.bend as Policy

# The participant list names this id in this project.
def InProject(ps: List<&2, Policy.Participant>, +id: U32, +project: U32) -> Type:
  match ps:
    case Nil{}: Empty
    case Con{Policy.Participant{pid, pp}, rest}:
      Or({U32.is_eq(pid, id) == True{} : Bool} & {U32.is_eq(pp, project) == True{} : Bool},
        InProject(rest, id, project))

law no_message_leaves_the_project:
  for +ps: List<&2, Policy.Participant>
  for +sender: U32
  for +recipient: U32
  for +project: U32
  for allowed: {Policy.authorize(ps, sender, recipient, project) == True{} : Bool}
  InProject(ps, sender, project) & InProject(ps, recipient, project)
