#!/usr/bin/env bash
# Record promises about a deliverable, then let Bend decide whether they were kept.
#
#   prove.sh predict FOLDER NAME "SENTENCE" CHECK COUNTEREXAMPLE
#   prove.sh settle  FOLDER DELIVERABLE
#
# CHECK is an executable that gets one path. Its last line of output is "true" or
# "false": whether the sentence holds for that path. A crash is not an answer.
set -euo pipefail

root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd -P)

fail() { echo "prove: $*" >&2; exit 2; }

# One short id for the contents of a file or folder.
digest() {
  if [[ -d $1 ]]; then
    (cd "$1" && find . -type f | LC_ALL=C sort | while IFS= read -r file; do
      printf '%s %s\n' "$(git hash-object --no-filters "$file")" "$file"
    done) | git hash-object --stdin
  else
    git hash-object --no-filters "$1"
  fi
}

answer() {
  local output
  output=$("$1" "$2") || output+=$'\ncrashed'
  printf '%s\n' "$output" >&2
  case ${output##*$'\n'} in true) echo True ;; false) echo False ;; *) echo None ;; esac
}

predict() {
  [[ $# -eq 5 ]] || fail "predict needs FOLDER NAME SENTENCE CHECK COUNTEREXAMPLE"
  local folder=$1 name=$2 sentence=$3 check=$4 counterexample=$5
  [[ $name =~ ^[a-z0-9-]+$ ]] || fail "NAME may use only a-z, 0-9 and -"
  [[ -x $check && -f $check ]] || fail "CHECK must be an executable file: $check"
  [[ -e $counterexample ]] || fail "COUNTEREXAMPLE does not exist: $counterexample"
  local promise=$folder/promises/$name
  [[ ! -e $promise ]] || fail "$name is already promised. Start a new folder to change it"
  [[ $(answer "$check" "$counterexample") == False ]] ||
    fail "the check did not reject the counterexample, so passing it would prove nothing"
  mkdir -p "$promise/asked"
  printf '%s\n' "$sentence" > "$promise/asked/sentence"
  cp "$check" "$promise/asked/check"
  cp -R "$counterexample" "$promise/counterexample"
  printf '%s %s\n' "$(digest "$promise/asked")" "$(digest "$promise/counterexample")" > "$folder/promises/$name.id"
  echo "promised: $sentence"
}

# Bend sees the ids of what actually ran, so a changed sentence, check, or artifact no longer matches its promise.
settle() {
  [[ $# -eq 2 ]] || fail "settle needs FOLDER DELIVERABLE"
  local folder=$1 deliverable=$2
  [[ -e $deliverable ]] || fail "DELIVERABLE does not exist: $deliverable"
  command -v bend > /dev/null || fail "bend is not installed, so nothing was proved"
  local delivered promises="" readings="" broken="" id name asked counterexample artifact result expected
  delivered=$(digest "$deliverable")
  for id in "$folder"/promises/*.id; do
    [[ -e $id ]] || fail "nothing was promised in $folder"
    name=$(basename "$id" .id)
    read -r asked counterexample < "$id"
    promises+="Lib.Promised{\"$name\", \"$asked\", \"$counterexample\"} <> "
    echo "$name: $(cat "$folder/promises/$name/asked/sentence")"
    expected=True
    for artifact in "$deliverable" "$folder/promises/$name/counterexample"; do
      result=$(answer "$folder/promises/$name/asked/check" "$artifact")
      echo "  $result for $artifact"
      [[ $result == "$expected" ]] || broken+=" $name"
      expected=False
      [[ $result == None ]] ||
        readings+="T.Reading{T.TestSuite{\"$(digest "$folder/promises/$name/asked")\", \"$(digest "$artifact")\", \"$name\"}, $result{}} <> "
    done
  done
  # Bend rejects imports through folders such as "1.2.0", so give it a copy with plain names.
  rm -rf "$folder/genius"
  mkdir -p "$folder/genius/docs" "$folder/genius/skills/prove-it/scripts"
  cp -R "$root/docs/proofs" "$folder/genius/docs/proofs"
  cp "$root/skills/prove-it/scripts/deliverable.bend" "$folder/genius/skills/prove-it/scripts/"
  cat > "$folder/proof.bend" <<BEND
import Base
import ./genius/docs/proofs/types.bend as T
import ./genius/skills/prove-it/scripts/deliverable.bend as Lib

def promises() -> List<&2, Lib.Promise>: ${promises}Nil{}
def readings() -> List<&2, T.Fact>: ${readings}Nil{}
def delivered() -> Lib.Delivered(promises, "$delivered", readings):
  Lib.theorem(promises, "$delivered", readings, {==})
BEND
  local verdict=()
  command -v lean > /dev/null && verdict=(--verdict)
  if BEND_NO_TELEMETRY=1 bend "$folder/proof.bend" ${verdict[@]+"${verdict[@]}"} > "$folder/bend.log" 2>&1; then
    echo "PROVED: the promises above hold for $deliverable. Nothing else in it was checked."
  else
    echo "NOT PROVED:${broken:- a promise or artifact changed}. See $folder/bend.log"
    return 1
  fi
}

case ${1:-} in
  predict) "$@" ;;
  # Keep every attempt, so asking again until the answer changes leaves a trace.
  settle) "$@" 2>&1 | tee -a "${2:-.}/attempts.log" ;;
  *) sed -n '2,8s/^# \{0,1\}//p' "${BASH_SOURCE[0]}"; exit 2 ;;
esac
