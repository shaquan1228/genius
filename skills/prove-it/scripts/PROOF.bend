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

def absurd(-A: Type, no: IsTrue(False{})) -> A: Empty.absurd(A, Logic.false_is_not_true(no))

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

def neither(a: Bool, +b: Bool, not_a: IsFalse(a), not_b: IsFalse(b)) -> IsFalse(Bool.or(a, b)):
  match a:
    case False{}: not_b
    case True{}: absurd(IsFalse(True{}), Equal.sym(Bool, True{}, False{}, not_a))

def denied(a: Bool, yes: IsTrue(Bool.not(a))) -> IsFalse(a):
  match a:
    case False{}: {==}
    case True{}: absurd(IsFalse(True{}), yes)

def excluded(+a: Bool, +b: Bool, if_a: IsTrue(a) -> IsFalse(b), yes: IsTrue(b)) -> IsFalse(a):
  match a b:
    case False{} _: {==}
    case True{} True{}: if_a({==})
    case True{} False{}: absurd(IsFalse(True{}), yes)

# Evidence.

def Shown(claim: D.Claim, answers: List<&2, T.Fact>) -> Data:
  match claim:
    case D.Expect{question, artifact, expected}: Spec.Observed(expected, answers, question, artifact)

def shown(+claim: D.Claim, +answers: List<&2, T.Fact>, yes: IsTrue(D.settled(claim, answers))) -> Shown(claim, answers):
  match claim:
    case D.Expect{D.Asked{+name, +id}, D.Contents{+artifact}, +expected}:
      +claim: D.Claim = D.Expect{D.Asked{name, id}, D.Contents{artifact}, expected}
      +source: T.Source = T.TestSuite{id, artifact, name}
      Obs.checked_evidence(source, T.Predict{expected}, History.answer_to(source, answers),
        left(Obs.supported(Model.verdict(source, T.Predict{expected}, answers)), D.unopposed(claim, answers), yes))

def promise_shown(+promise: D.Promise, +work: D.Work, +yes: IsTrue(D.kept(promise, work))) -> Spec.Evidenced(promise, work):
  match promise work:
    case D.Promised{+question, +near_miss} D.Handed{+deliverable, +answers}:
      +passes: D.Claim = D.Expect{question, deliverable, True{}}
      +rejects: D.Claim = D.Expect{question, near_miss, False{}}
      (shown(passes, answers, left(D.settled(passes, answers), D.settled(rejects, answers), yes)),
       shown(rejects, answers, right(D.settled(passes, answers), D.settled(rejects, answers), yes)))

def all_shown(+promises: List<&2, D.Promise>, +work: D.Work, +yes: IsTrue(D.all_kept(promises, work)))
  -> Spec.EveryPromiseEvidenced(promises, work):
  match promises:
    case Nil{}: Unit{}
    case +promise <> +rest:
      (promise_shown(promise, work, left(D.kept(promise, work), D.all_kept(rest, work), yes)),
       all_shown(rest, work, right(D.kept(promise, work), D.all_kept(rest, work), yes)))

# One bad answer.

def Opposed(claim: D.Claim, answers: List<&2, T.Fact>) -> Bool:
  match claim:
    case D.Expect{question, artifact, expected}: Spec.SomeAnswerSays(Bool.not(expected), answers, question, artifact)

def unopposed(+claim: D.Claim, +answers: List<&2, T.Fact>, +yes: IsTrue(D.unopposed(claim, answers)))
  -> IsFalse(Opposed(claim, answers)):
  match claim answers:
    case D.Expect{D.Asked{+name, +id}, D.Contents{+artifact}, +expected} Nil{}: {==}
    case D.Expect{D.Asked{+name, +id}, D.Contents{+artifact}, +expected} Con{+answer, +earlier}:
      +claim: D.Claim = D.Expect{D.Asked{name, id}, D.Contents{artifact}, expected}
      +bad: Bool = D.confirms(answer, D.opposite(claim))
      neither(bad, Opposed(claim, earlier),
        denied(bad, left(Bool.not(bad), D.unopposed(claim, earlier), yes)),
        unopposed(claim, earlier, right(Bool.not(bad), D.unopposed(claim, earlier), yes)))

def settled_unopposed(+claim: D.Claim, +answers: List<&2, T.Fact>, yes: IsTrue(D.settled(claim, answers)))
  -> IsFalse(Opposed(claim, answers)):
  unopposed(claim, answers,
    right(Obs.supported(Model.verdict(D.source(claim), D.predicted(claim), answers)), D.unopposed(claim, answers), yes))

def not_refuted(+promises: List<&2, D.Promise>, +work: D.Work, +yes: IsTrue(D.all_kept(promises, work)))
  -> IsFalse(Spec.Refuted(promises, work)):
  match promises work:
    case Nil{} _: {==}
    case (D.Promised{+question, +near_miss} <> +rest) D.Handed{+deliverable, +answers}:
      +work: D.Work = D.Handed{deliverable, answers}
      +passes: D.Claim = D.Expect{question, deliverable, True{}}
      +rejects: D.Claim = D.Expect{question, near_miss, False{}}
      +both: IsTrue(D.kept(D.Promised{question, near_miss}, work)) =
        left(D.kept(D.Promised{question, near_miss}, work), D.all_kept(rest, work), yes)
      neither(Bool.or(Opposed(passes, answers), Opposed(rejects, answers)), Spec.Refuted(rest, work),
        neither(Opposed(passes, answers), Opposed(rejects, answers),
          settled_unopposed(passes, answers, left(D.settled(passes, answers), D.settled(rejects, answers), both)),
          settled_unopposed(rejects, answers, right(D.settled(passes, answers), D.settled(rejects, answers), both))),
        not_refuted(rest, work, right(D.kept(D.Promised{question, near_miss}, work), D.all_kept(rest, work), yes)))

# Nothing else.

# What `settled` computes once the newest answer has been read as `observation`.
def Unmoved(claim: D.Claim, +answers: List<&2, T.Fact>, observation: T.Observation<D.source(claim)>) -> Data:
  match claim:
    case D.Expect{D.Asked{+name, +id}, D.Contents{+artifact}, +expected}:
      +claim: D.Claim = D.Expect{D.Asked{name, id}, D.Contents{artifact}, expected}
      +source: T.Source = T.TestSuite{id, artifact, name}
      +seen: T.Observation<source> = observation
      {Bool.and(
        Obs.supported(Obs.check(source, T.Predict{expected}, History.first_response(source, seen, _ => History.answer_to(source, answers)))),
        Bool.and(Bool.not(Obs.supported(Obs.check(source, T.Predict{Bool.not(expected)}, seen))), D.unopposed(claim, answers)))
      == D.settled(claim, answers): Bool}

def unmoved(+claim: D.Claim, +answers: List<&2, T.Fact>, +observation: T.Observation<D.source(claim)>,
  none: IsFalse(T.received(D.source(claim), observation))) -> Unmoved(claim, answers, observation):
  match claim observation:
    case D.Expect{D.Asked{+name, +id}, D.Contents{+artifact}, +expected} T.NoResponse{}: {==}
    case D.Expect{D.Asked{+name, +id}, D.Contents{+artifact}, +expected} T.Returned{+actual}:
      absurd(Unmoved(D.Expect{D.Asked{name, id}, D.Contents{artifact}, expected}, answers, T.Returned{actual}),
        Equal.sym(Bool, True{}, False{}, none))

def Same(claim: D.Claim, answer: T.Fact, answers: List<&2, T.Fact>) -> Data:
  +c: D.Claim = claim
  +earlier: List<&2, T.Fact> = answers
  {D.settled(c, answer <> earlier) == D.settled(c, earlier): Bool}

def same(+claim: D.Claim, +answer: T.Fact, +answers: List<&2, T.Fact>,
  none: IsFalse(History.answers(D.source(claim), answer))) -> Same(claim, answer, answers):
  match claim:
    case D.Expect{D.Asked{+name, +id}, D.Contents{+artifact}, +expected}:
      unmoved(D.Expect{D.Asked{name, id}, D.Contents{artifact}, expected}, answers,
        History.from_fact(T.TestSuite{id, artifact, name}, answer), none)

def kept_same(+promise: D.Promise, +work: D.Work, +answer: T.Fact, +none: Spec.Irrelevant(answer, promise <> Nil{}, work))
  -> {D.kept(promise, Spec.also(answer, work)) == D.kept(promise, work): Bool}:
  match promise work:
    case D.Promised{D.Asked{+name, +id}, D.Contents{+near}} D.Handed{D.Contents{+made}, +answers}:
      +passes: D.Claim = D.Expect{D.Asked{name, id}, D.Contents{made}, True{}}
      +rejects: D.Claim = D.Expect{D.Asked{name, id}, D.Contents{near}, False{}}
      +about_made: Bool = History.answers(D.source(passes), answer)
      +about_near: Bool = History.answers(D.source(rejects), answer)
      +neither_one: IsFalse(Bool.or(about_made, about_near)) = neither_left(Bool.or(about_made, about_near), False{}, none)
      %Equal.sym(Bool, D.settled(passes, answer <> answers), D.settled(passes, answers),
        same(passes, answer, answers, neither_left(about_made, about_near, neither_one))):
        {Bool.and(_, D.settled(rejects, answer <> answers)) == Bool.and(D.settled(passes, answers), D.settled(rejects, answers)): Bool}
      %Equal.sym(Bool, D.settled(rejects, answer <> answers), D.settled(rejects, answers),
        same(rejects, answer, answers, neither_right(about_made, about_near, neither_one))):
        {Bool.and(D.settled(passes, answers), _) == Bool.and(D.settled(passes, answers), D.settled(rejects, answers)): Bool}
      {==}

def all_same(+promises: List<&2, D.Promise>, +work: D.Work, +answer: T.Fact, +none: Spec.Irrelevant(answer, promises, work))
  -> {D.all_kept(promises, Spec.also(answer, work)) == D.all_kept(promises, work): Bool}:
  match promises work:
    case Nil{} _: {==}
    case Con{D.Promised{+question, +near_miss}, +rest} D.Handed{+deliverable, +answers}:
      +promise: D.Promise = D.Promised{question, near_miss}
      +work: D.Work = D.Handed{deliverable, answers}
      +more: D.Work = D.Handed{deliverable, answer <> answers}
      +here: Bool = Bool.or(History.answers(Spec.about(question, deliverable), answer), History.answers(Spec.about(question, near_miss), answer))
      +later: Bool = Spec.Relevant(answer, rest, deliverable)
      %Equal.sym(Bool, D.kept(promise, more), D.kept(promise, work),
        kept_same(promise, work, answer, neither(here, False{}, neither_left(here, later, none), {==}))):
        {Bool.and(_, D.all_kept(rest, more)) == Bool.and(D.kept(promise, work), D.all_kept(rest, work)): Bool}
      %Equal.sym(Bool, D.all_kept(rest, more), D.all_kept(rest, work),
        all_same(rest, work, answer, neither_right(here, later, none))):
        {Bool.and(D.kept(promise, work), _) == Bool.and(D.kept(promise, work), D.all_kept(rest, work)): Bool}
      {==}

# The laws.

def Laws.done_needs_evidence(promises, work, done):
  match promises:
    case Nil{}: Logic.false_is_not_true(done)
    case +promise <> +rest: all_shown(promise <> rest, work, done)

def Laws.one_bad_answer_is_final(promises, work, refuted):
  match promises:
    case Nil{}: {==}
    case +promise <> +rest:
      excluded(D.all_kept(promise <> rest, work), Spec.Refuted(promise <> rest, work),
        kept => not_refuted(promise <> rest, work, kept), refuted)

def Laws.nothing_else_counts(promises, work, answer, irrelevant):
  match promises:
    case Nil{}: {==}
    case +promise <> +rest: all_same(promise <> rest, work, answer, irrelevant)

# The laws would also hold if nothing were ever done. Honest work is.
def honest_work_is_done() -> IsTrue(D.done(
  D.Promised{D.Asked{"total", "check"}, D.Contents{"near miss"}} <> Nil{},
  D.Handed{D.Contents{"work"},
    T.Reading{T.TestSuite{"check", "work", "total"}, True{}} <>
    T.Reading{T.TestSuite{"check", "near miss", "total"}, False{}} <> Nil{}})):
  {==}
