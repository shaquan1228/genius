import Base
import ../../../docs/proofs/types.bend as T
import ../../../docs/proofs/logic.bend as Logic
import ../../../docs/proofs/reasoning/observation.bend as Obs
import ../../../docs/proofs/reasoning/history.bend as History
import ../../../docs/proofs/reasoning/main.bend as Model
import ./deliverable.bend as D
import ./SPEC.bend as Spec
import ./LAWS.bend as Laws

def IsTrue(b: Bool) -> Data: {b == True{}: Bool}
def IsFalse(b: Bool) -> Data: {b == False{}: Bool}

def absurd(-A: Type, no: {False{} == True{}: Bool}) -> A: Empty.absurd(A, Logic.false_is_not_true(no))

def left(a: Bool, -b: Bool, yes: IsTrue(Bool.and(a, b))) -> IsTrue(a):
  match a:
    case True{}: {==}
    case False{}: yes

def right(a: Bool, +b: Bool, yes: IsTrue(Bool.and(a, b))) -> IsTrue(b):
  match a:
    case True{}: yes
    case False{}: absurd(IsTrue(b), yes)

def neither_left(a: Bool, -b: Bool, no: IsFalse(Bool.or(a, b))) -> IsFalse(a):
  match a:
    case False{}: {==}
    case True{}: no

def neither_right(a: Bool, +b: Bool, no: IsFalse(Bool.or(a, b))) -> IsFalse(b):
  match a:
    case False{}: no
    case True{}: absurd(IsFalse(b), Equal.sym(Bool, True{}, False{}, no))

def clash(a: Bool, yes: IsTrue(a), no: IsTrue(Bool.not(a))) -> Empty:
  match a:
    case True{}: Logic.false_is_not_true(no)
    case False{}: Logic.false_is_not_true(yes)

def either(+a: Bool, b: Bool, yes: IsTrue(Bool.or(a, b)), not_a: IsTrue(a) -> Empty, not_b: IsTrue(b) -> Empty) -> Empty:
  match a:
    case True{}: not_a({==})
    case False{}: not_b(yes)

# Settled.

def seen(+source: T.Source, +expected: T.Answer(source), +history: List<&2, T.Fact>,
  yes: IsTrue(D.settled(source, expected, history))) -> Spec.Seen(source, expected, history):
  Obs.checked_evidence(source, T.Predict{expected}, History.answer_to(source, history),
    left(Obs.supported(Model.verdict(source, T.Predict{expected}, history)), D.never_against(source, expected, history), yes))

def never_step(+source: T.Source, +expected: T.Answer(source), +head: T.Fact, +tail: List<&2, T.Fact>, +fact: T.Fact,
  +yes: IsTrue(D.never_against(source, expected, head <> tail)), recorded: Spec.Recorded(fact, head <> tail),
  bad: IsTrue(D.against(source, expected, History.from_fact(source, fact))),
  again: IsTrue(D.never_against(source, expected, tail)) -> Spec.Recorded(fact, tail)
    -> IsTrue(D.against(source, expected, History.from_fact(source, fact))) -> Empty) -> Empty:
  match recorded:
    case Inl{same}:
      clash(D.against(source, expected, History.from_fact(source, head)),
        (%same: IsTrue(D.against(source, expected, History.from_fact(source, _))) bad),
        left(Bool.not(D.against(source, expected, History.from_fact(source, head))), D.never_against(source, expected, tail), yes))
    case Inr{later}:
      again(right(Bool.not(D.against(source, expected, History.from_fact(source, head))), D.never_against(source, expected, tail), yes),
        later, bad)

def never(+source: T.Source, +expected: T.Answer(source), +history: List<&2, T.Fact>, +fact: T.Fact,
  yes: IsTrue(D.never_against(source, expected, history)), recorded: Spec.Recorded(fact, history),
  bad: IsTrue(D.against(source, expected, History.from_fact(source, fact)))) -> Empty:
  match history:
    case Nil{}: recorded
    case +head <> +tail:
      never_step(source, expected, head, tail, fact, yes, recorded, bad,
        y => r => b => never(source, expected, tail, fact, y, r, b))

def settled_never(+source: T.Source, +expected: T.Answer(source), +history: List<&2, T.Fact>, +fact: T.Fact,
  yes: IsTrue(D.settled(source, expected, history)), recorded: Spec.Recorded(fact, history),
  bad: IsTrue(D.against(source, expected, History.from_fact(source, fact)))) -> Empty:
  never(source, expected, history, fact,
    right(Obs.supported(Model.verdict(source, T.Predict{expected}, history)), D.never_against(source, expected, history), yes),
    recorded, bad)

# An answer to a different question leaves the verdict where it was.
def skip(+source: T.Source, +expected: T.Answer(source), +history: List<&2, T.Fact>, +observation: T.Observation<source>,
  none: IsFalse(T.received(source, observation))) -> {
    Bool.and(
      Obs.supported(Obs.check(source, T.Predict{expected},
        History.first_response(source, observation, _ => History.answer_to(source, history)))),
      Bool.and(Bool.not(D.against(source, expected, observation)), D.never_against(source, expected, history)))
    == D.settled(source, expected, history): Bool}:
  match observation:
    case T.NoResponse{}: {==}
    case T.Returned{+actual}: absurd({
      Bool.and(
        Obs.supported(Obs.check(source, T.Predict{expected},
          History.first_response(source, T.Returned{actual}, _ => History.answer_to(source, history)))),
        Bool.and(Bool.not(D.against(source, expected, T.Returned{actual})), D.never_against(source, expected, history)))
      == D.settled(source, expected, history): Bool}, Equal.sym(Bool, True{}, False{}, none))

# Lists of promises.

def all_of(+promises: List<&2, D.Promise>, +deliverable: String, +history: List<&2, T.Fact>,
  yes: IsTrue(D.done(promises, deliverable, history))) -> IsTrue(D.all_kept(promises, deliverable, history)):
  match promises:
    case Nil{}: {==}
    case +promise <> +rest: yes

def pick(+head: D.Promise, +tail: List<&2, D.Promise>, +deliverable: String, +history: List<&2, T.Fact>, +promise: D.Promise,
  +yes: IsTrue(D.all_kept(head <> tail, deliverable, history)), promised: Spec.Among(promise, head <> tail),
  again: IsTrue(D.all_kept(tail, deliverable, history)) -> Spec.Among(promise, tail)
    -> IsTrue(D.kept(promise, deliverable, history))) -> IsTrue(D.kept(promise, deliverable, history)):
  match promised:
    case Inl{same}:
      %Equal.sym(D.Promise, promise, head, same): IsTrue(D.kept(_, deliverable, history))
      left(D.kept(head, deliverable, history), D.all_kept(tail, deliverable, history), yes)
    case Inr{later}:
      again(right(D.kept(head, deliverable, history), D.all_kept(tail, deliverable, history), yes), later)

def one_of(+promises: List<&2, D.Promise>, +deliverable: String, +history: List<&2, T.Fact>, +promise: D.Promise,
  yes: IsTrue(D.all_kept(promises, deliverable, history)), promised: Spec.Among(promise, promises))
  -> IsTrue(D.kept(promise, deliverable, history)):
  match promises:
    case Nil{}: Empty.absurd(IsTrue(D.kept(promise, deliverable, history)), promised)
    case +head <> +tail:
      pick(head, tail, deliverable, history, promise, yes, promised,
        y => p => one_of(tail, deliverable, history, promise, y, p))

def evidenced(+promise: D.Promise, +deliverable: String, +history: List<&2, T.Fact>,
  +yes: IsTrue(D.kept(promise, deliverable, history))) -> Spec.Evidenced(promise, deliverable, history):
  match promise:
    case D.Promised{+name, +asked, +near_miss}:
      (seen(D.ran(name, asked, deliverable), True{}, history,
        left(D.settled(D.ran(name, asked, deliverable), True{}, history), D.settled(D.ran(name, asked, near_miss), False{}, history), yes)),
       seen(D.ran(name, asked, near_miss), False{}, history,
        right(D.settled(D.ran(name, asked, deliverable), True{}, history), D.settled(D.ran(name, asked, near_miss), False{}, history), yes)))

def unbroken(+promise: D.Promise, +deliverable: String, +history: List<&2, T.Fact>, +fact: T.Fact,
  +yes: IsTrue(D.kept(promise, deliverable, history)), +recorded: Spec.Recorded(fact, history),
  bad: IsTrue(Spec.breaks(promise, deliverable, fact))) -> Empty:
  match promise:
    case D.Promised{+name, +asked, +near_miss}:
      either(
        D.against(D.ran(name, asked, deliverable), True{}, History.from_fact(D.ran(name, asked, deliverable), fact)),
        D.against(D.ran(name, asked, near_miss), False{}, History.from_fact(D.ran(name, asked, near_miss), fact)),
        bad,
        b => settled_never(D.ran(name, asked, deliverable), True{}, history, fact,
          left(D.settled(D.ran(name, asked, deliverable), True{}, history), D.settled(D.ran(name, asked, near_miss), False{}, history), yes),
          recorded, b),
        b => settled_never(D.ran(name, asked, near_miss), False{}, history, fact,
          right(D.settled(D.ran(name, asked, deliverable), True{}, history), D.settled(D.ran(name, asked, near_miss), False{}, history), yes),
          recorded, b))

# The laws.

def Laws.done_needs_evidence(promises, deliverable, history, done, promise, promised):
  evidenced(promise, deliverable, history,
    one_of(promises, deliverable, history, promise, all_of(promises, deliverable, history, done), promised))

def Laws.one_bad_answer_is_final(promises, deliverable, history, done, promise, promised, fact, recorded, bad):
  unbroken(promise, deliverable, history, fact,
    one_of(promises, deliverable, history, promise, all_of(promises, deliverable, history, done), promised), recorded, bad)

def Laws.nothing_else_counts(promise, deliverable, history, fact, unrelated):
  match promise:
    case D.Promised{+name, +asked, +near_miss}:
      +made: T.Source = D.ran(name, asked, deliverable)
      +miss: T.Source = D.ran(name, asked, near_miss)
      +no: IsFalse(Bool.or(History.answers(made, fact), History.answers(miss, fact))) = unrelated
      %Equal.sym(Bool, D.settled(made, True{}, fact <> history), D.settled(made, True{}, history),
        skip(made, True{}, history, History.from_fact(made, fact), neither_left(History.answers(made, fact), History.answers(miss, fact), no))):
        {Bool.and(_, D.settled(miss, False{}, fact <> history)) == D.kept(D.Promised{name, asked, near_miss}, deliverable, history): Bool}
      %Equal.sym(Bool, D.settled(miss, False{}, fact <> history), D.settled(miss, False{}, history),
        skip(miss, False{}, history, History.from_fact(miss, fact), neither_right(History.answers(made, fact), History.answers(miss, fact), no))):
        {Bool.and(D.settled(made, True{}, history), _) == D.kept(D.Promised{name, asked, near_miss}, deliverable, history): Bool}
      {==}

# The laws would also hold if nothing were ever done. Honest work is.
def honest_work_is_done() -> {D.done(D.Promised{"total", "asked", "near miss"} <> Nil{}, "work",
  T.Reading{D.ran("total", "asked", "work"), True{}} <> T.Reading{D.ran("total", "asked", "near miss"), False{}} <> Nil{})
  == True{}: Bool}: {==}
