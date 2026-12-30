import Base
import ../../../docs/proofs/list.bend as Lists
import ../../../docs/proofs/reasoning/history.bend as History
import ../../../docs/proofs/types.bend as T

type Priority is Data:
  Direct{}
  Reported{}

def same_priority(a: Priority, b: Priority) -> Bool:
  match a b:
    case Direct{} Direct{}: True{}
    case Reported{} Reported{}: True{}
    case _ _: False{}

type SuiteReading is Data:
  SuiteResult{run: Nat, priority: Priority, passed: Bool}

type SuiteKey is Data:
  Suite{run: Nat, priority: Priority}

def suite_matches(key: SuiteKey, reading: SuiteReading) -> Bool:
  Suite{run, priority} = key
  SuiteResult{recorded_run, recorded_priority, _} = reading
  Bool.and(Nat.is_eq(run, recorded_run), same_priority(priority, recorded_priority))

def suite_readings(+run: Nat, +history: List<&2, SuiteReading>) -> List<&2, List<&2, SuiteReading>>:
  [Lists.filter_by(~SuiteKey, ~SuiteReading, ~suite_matches, Lists.Find{Suite{run, Direct{}}, history}),
   Lists.filter_by(~SuiteKey, ~SuiteReading, ~suite_matches, Lists.Find{Suite{run, Reported{}}, history})]

def best_suite_readings(+run: Nat, +history: List<&2, SuiteReading>) -> List<&2, SuiteReading>:
  Lists.first_group(SuiteReading, suite_readings(run, history))

def suite_history() -> List<&2, SuiteReading>:
  [SuiteResult{17n, Reported{}, False{}},
   SuiteResult{18n, Direct{}, True{}},
   SuiteResult{17n, Direct{}, True{}}]

def suite_lookup_contract(+run: Nat, +history: List<&2, SuiteReading>)
  -> Lists.FirstGroup(SuiteReading, suite_readings(run, history), best_suite_readings(run, history)):
  Lists.first_group_correct(SuiteReading, suite_readings(run, history))

def suite_prefers_direct_evidence() -> {
  best_suite_readings(17n, suite_history()) ==
    [SuiteResult{17n, Direct{}, True{}}] : List<&2, SuiteReading>
}:
  {==}

def suite_can_fall_back() -> {
  best_suite_readings(17n,
    [SuiteResult{17n, Reported{}, False{}}]) ==
    [SuiteResult{17n, Reported{}, False{}}] : List<&2, SuiteReading>
}:
  {==}

type RowKey is Data:
  Row{revision: String, split: String, number: Nat}

type Action is Data:
  Call{}
  Fold{}

type Reference is Data:
  Label{row: RowKey, priority: Priority, action: Action}

def same_row(a: RowKey, b: RowKey) -> Bool:
  Row{revision, split, number} = a
  Row{recorded_revision, recorded_split, recorded_number} = b
  Bool.and(String.eq(revision, recorded_revision),
    Bool.and(String.eq(split, recorded_split), Nat.is_eq(number, recorded_number)))

type ReferenceKey is Data:
  Wanted{row: RowKey, priority: Priority}

def row_matches(key: ReferenceKey, reference: Reference) -> Bool:
  Wanted{row, priority} = key
  Label{recorded_row, recorded_priority, _} = reference
  Bool.and(same_row(row, recorded_row), same_priority(priority, recorded_priority))

def references(+key: RowKey, +history: List<&2, Reference>) -> List<&2, List<&2, Reference>>:
  [Lists.filter_by(~ReferenceKey, ~Reference, ~row_matches, Lists.Find{Wanted{key, Direct{}}, history}),
   Lists.filter_by(~ReferenceKey, ~Reference, ~row_matches, Lists.Find{Wanted{key, Reported{}}, history})]

def best_references(+key: RowKey, +history: List<&2, Reference>) -> List<&2, Reference>:
  Lists.first_group(Reference, references(key, history))

def row() -> RowKey:
  Row{"fixture-revision", "postflop", 42n}

def poker_lookup_contract(+key: RowKey, +history: List<&2, Reference>)
  -> Lists.FirstGroup(Reference, references(key, history), best_references(key, history)):
  Lists.first_group_correct(Reference, references(key, history))

def poker_wrong_row_is_unanswered() -> {
  best_references(row(),
    [Label{Row{"fixture-revision", "postflop", 43n}, Direct{}, Call{}}]) ==
    Nil{} : List<&2, Reference>
}:
  {==}

def poker_disagreements_at_the_best_priority_remain_visible() -> {
  best_references(row(),
    [Label{row(), Direct{}, Call{}}, Label{row(), Reported{}, Call{}}, Label{row(), Direct{}, Fold{}}]) ==
    [Label{row(), Direct{}, Call{}}, Label{row(), Direct{}, Fold{}}] : List<&2, Reference>
}:
  {==}

def requested_run() -> T.Source:
  T.TestSuite{"asked", ".", "test*.py"}

def recorded_answer_uses_only_the_requested_run() -> {
  History.recorded_answer(requested_run(), [
    T.Reading{T.TestSuite{"other", ".", "test*.py"}, False{}},
    T.Reading{requested_run(), True{}},
    T.Reading{requested_run(), True{}}
  ]) == T.Returned{True{}} : T.Observation<requested_run()>
}:
  {==}

def conflicting_recorded_answers_are_undecided() -> {
  History.recorded_answer(requested_run(), [
    T.Reading{requested_run(), True{}}, T.Reading{requested_run(), False{}}
  ]) == T.NoResponse{} : T.Observation<requested_run()>
}:
  {==}
