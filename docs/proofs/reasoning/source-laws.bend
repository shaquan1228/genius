import Base
import ../types.bend as T
import ./history.bend as History

# A reading answers a question only when every part of its source is the same.
type FileSource is Data:
  At{commit: String, path: String}

type SuiteSource is Data:
  Run{id: String, directory: String, pattern: String}

type CaseSource is Data:
  Given{parser_version: String, input: String}

def FileReading(asked: FileSource, recorded: FileSource, +blob: Maybe<&2, String>) -> Data:
  match asked recorded:
    case At{+commit, +path} At{+other_commit, +other_path}:
      {History.from_fact(T.CommittedFile{commit, path}, T.Reading{T.CommittedFile{other_commit, other_path}, blob}) ==
        Bool.pick(T.Observation<T.CommittedFile{commit, path}>,
          Bool.and(String.eq(commit, other_commit), String.eq(path, other_path)),
          T.Returned{blob}, T.NoResponse{})
        : T.Observation<T.CommittedFile{commit, path}>}

def file_reading(+asked: FileSource, +recorded: FileSource, +blob: Maybe<&2, String>) -> FileReading(asked, recorded, blob):
  match asked recorded:
    case At{+commit, +path} At{+other_commit, +other_path}: {==}

def SuiteReading(asked: SuiteSource, recorded: SuiteSource, +passed: Bool) -> Data:
  match asked recorded:
    case Run{+id, +directory, +pattern} Run{+other_id, +other_directory, +other_pattern}:
      {History.from_fact(T.TestSuite{id, directory, pattern}, T.Reading{T.TestSuite{other_id, other_directory, other_pattern}, passed}) ==
        Bool.pick(T.Observation<T.TestSuite{id, directory, pattern}>,
          Bool.and(String.eq(id, other_id), Bool.and(String.eq(directory, other_directory), String.eq(pattern, other_pattern))),
          T.Returned{passed}, T.NoResponse{})
        : T.Observation<T.TestSuite{id, directory, pattern}>}

def suite_reading(+asked: SuiteSource, +recorded: SuiteSource, +passed: Bool) -> SuiteReading(asked, recorded, passed):
  match asked recorded:
    case Run{+id, +directory, +pattern} Run{+other_id, +other_directory, +other_pattern}: {==}

def CaseReading(asked: CaseSource, recorded: CaseSource, +outcome: T.ParseOutcome) -> Data:
  match asked recorded:
    case Given{+parser_version, +input} Given{+other_parser_version, +other_input}:
      {History.from_fact(T.ParserCase{parser_version, input}, T.Reading{T.ParserCase{other_parser_version, other_input}, outcome}) ==
        Bool.pick(T.Observation<T.ParserCase{parser_version, input}>,
          Bool.and(String.eq(parser_version, other_parser_version), String.eq(input, other_input)),
          T.Returned{outcome}, T.NoResponse{})
        : T.Observation<T.ParserCase{parser_version, input}>}

def case_reading(+asked: CaseSource, +recorded: CaseSource, +outcome: T.ParseOutcome) -> CaseReading(asked, recorded, outcome):
  match asked recorded:
    case Given{+parser_version, +input} Given{+other_parser_version, +other_input}: {==}

def DifferentKind(asked: T.Source, recorded: T.Source) -> Data:
  match asked recorded:
    case T.ParserCase{_, _} T.ParserCase{_, _}: Empty
    case T.TestSuite{_, _, _} T.TestSuite{_, _, _}: Empty
    case T.CommittedFile{_, _} T.CommittedFile{_, _}: Empty
    case _ _: Unit

def unrelated_sources(+asked: T.Source, +recorded: T.Source, +actual: T.Answer(recorded),
  different: DifferentKind(asked, recorded))
  -> {History.from_fact(asked, T.Reading{recorded, actual}) == T.NoResponse{} : T.Observation<asked>}:
  match asked recorded:
    case T.ParserCase{_, _} T.ParserCase{_, _}: match different:
    case T.TestSuite{_, _, _} T.TestSuite{_, _, _}: match different:
    case T.CommittedFile{_, _} T.CommittedFile{_, _}: match different:
    case T.ParserCase{_, _} T.TestSuite{_, _, _}: {==}
    case T.ParserCase{_, _} T.CommittedFile{_, _}: {==}
    case T.TestSuite{_, _, _} T.ParserCase{_, _}: {==}
    case T.TestSuite{_, _, _} T.CommittedFile{_, _}: {==}
    case T.CommittedFile{_, _} T.ParserCase{_, _}: {==}
    case T.CommittedFile{_, _} T.TestSuite{_, _, _}: {==}
