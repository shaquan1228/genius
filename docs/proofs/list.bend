import Base

def filter_by(~Key: Data, ~Entry: Data, ~matches: Key -> Entry -> Bool,
  +key: Key, entries: List<&2, Entry>) -> List<&2, Entry>:
  match entries:
    case Nil{}: Nil{}
    case +entry <> rest:
      List.filter.put(Entry, entry, filter_by(~Key, ~Entry, ~matches, key, rest), matches(key, entry))

def KeyAtPriority(-Key: Data, -Priority: Data) -> Data:
  Sigma<&2, &2, Key, _ => Priority>

def matches_pair(~Key: Data, ~Priority: Data, ~Entry: Data,
  ~matches: Key -> Priority -> Entry -> Bool, pair: KeyAtPriority(Key, Priority), entry: Entry) -> Bool:
  (key, priority) = pair
  matches(key, priority, entry)

def at_priority(~Key: Data, ~Priority: Data, ~Entry: Data,
  ~matches: Key -> Priority -> Entry -> Bool,
  +key: Key, +priority: Priority, entries: List<&2, Entry>) -> List<&2, Entry>:
  filter_by(~KeyAtPriority(Key, Priority), ~Entry,
    ~matches_pair(~Key, ~Priority, ~Entry, ~matches),
    (key, priority), entries)

def first_nonempty(-Entry: Data, current: List<&2, Entry>, lower: Unit -> List<&2, Entry>) -> List<&2, Entry>:
  match current:
    case Nil{}: lower(Unit{})
    case entry <> rest: entry <> rest

# Return every match at the first priority with matches, in input order.
def matches_at_first_priority(~Key: Data, ~Priority: Data, ~Entry: Data,
  ~matches: Key -> Priority -> Entry -> Bool,
  priorities: List<&2, Priority>, +key: Key, +entries: List<&2, Entry>) -> List<&2, Entry>:
  match priorities:
    case Nil{}: Nil{}
    case priority <> lower:
      first_nonempty(Entry, at_priority(~Key, ~Priority, ~Entry, ~matches, key, priority, entries),
        _ => matches_at_first_priority(~Key, ~Priority, ~Entry, ~matches, lower, key, entries))

def Nonempty(-Entry: Data, entries: List<&2, Entry>) -> Data:
  match entries:
    case Nil{}: Empty
    case _ <> _: Unit

def AtPriority(-Entry: Data, +current: List<&2, Entry>, -Lower: Type, +result: List<&2, Entry>) -> Type:
  Or(
    Nonempty(Entry, current) & {result == current : List<&2, Entry>},
    {current == Nil{} : List<&2, Entry>} & Lower
  )

def MatchesAtFirstPriority(~Key: Data, ~Priority: Data, ~Entry: Data,
  ~matches: Key -> Priority -> Entry -> Bool,
  priorities: List<&2, Priority>, +key: Key, +entries: List<&2, Entry>, +result: List<&2, Entry>) -> Type:
  match priorities:
    case Nil{}: {result == Nil{} : List<&2, Entry>}
    case priority <> lower:
      AtPriority(Entry, at_priority(~Key, ~Priority, ~Entry, ~matches, key, priority, entries),
        MatchesAtFirstPriority(~Key, ~Priority, ~Entry, ~matches, lower, key, entries, result), result)

def first_nonempty_correct(-Entry: Data, +current: List<&2, Entry>, -lower: List<&2, Entry>,
  -Lower: List<&2, Entry> -> Type, prove_lower: Unit -> Lower(lower))
  -> AtPriority(Entry, current, Lower(first_nonempty(Entry, current, _ => lower)), first_nonempty(Entry, current, _ => lower)):
  match current:
    case Nil{}: Inr{({==}, prove_lower(Unit{}))}
    case _ <> _: Inl{(Unit{}, {==})}

def first_priority_correct(~Key: Data, ~Priority: Data, ~Entry: Data,
  ~matches: Key -> Priority -> Entry -> Bool,
  +priorities: List<&2, Priority>, +key: Key, +entries: List<&2, Entry>)
  -> MatchesAtFirstPriority(~Key, ~Priority, ~Entry, ~matches, priorities, key, entries,
    matches_at_first_priority(~Key, ~Priority, ~Entry, ~matches, priorities, key, entries)):
  match priorities:
    case Nil{}: {==}
    case priority <> lower:
      first_nonempty_correct(Entry, at_priority(~Key, ~Priority, ~Entry, ~matches, key, priority, entries),
        matches_at_first_priority(~Key, ~Priority, ~Entry, ~matches, lower, key, entries),
        result => MatchesAtFirstPriority(~Key, ~Priority, ~Entry, ~matches, lower, key, entries, result),
        _ => first_priority_correct(~Key, ~Priority, ~Entry, ~matches, lower, key, entries))
