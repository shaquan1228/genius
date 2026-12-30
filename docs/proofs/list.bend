import Base

# What to look for, and where.
type Search<-Key: Data, -Entry: Data> is Data:
  Find{key: Key, entries: List<&2, Entry>}

def filter_by(~Key: Data, ~Entry: Data, ~matches: Key -> Entry -> Bool, search: Search<Key, Entry>) -> List<&2, Entry>:
  match search:
    case Find{_, Nil{}}: Nil{}
    case Find{+key, +entry <> rest}:
      List.filter.put(Entry, entry, filter_by(~Key, ~Entry, ~matches, Find{key, rest}), matches(key, entry))

# Groups come in priority order. Return all of the first group that has an entry.
def first_group(-Entry: Data, groups: List<&2, List<&2, Entry>>) -> List<&2, Entry>:
  match groups:
    case Nil{}: Nil{}
    case Nil{} <> lower: first_group(Entry, lower)
    case (entry <> rest) <> _: entry <> rest

def FirstGroup(-Entry: Data, groups: List<&2, List<&2, Entry>>, result: List<&2, Entry>) -> Data:
  match groups:
    case Nil{}: {result == Nil{} : List<&2, Entry>}
    case Nil{} <> lower: FirstGroup(Entry, lower, result)
    case (entry <> rest) <> _: {result == entry <> rest : List<&2, Entry>}

def first_group_correct(-Entry: Data, +groups: List<&2, List<&2, Entry>>)
  -> FirstGroup(Entry, groups, first_group(Entry, groups)):
  match groups:
    case Nil{}: {==}
    case Nil{} <> +lower: first_group_correct(Entry, lower)
    case (+entry <> +rest) <> +lower: {==}
