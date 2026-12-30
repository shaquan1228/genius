#!/usr/bin/env bash
# Record promises about a deliverable, then let Bend decide whether they were kept.
#
#   prove.sh predict FOLDER NAME "SENTENCE" CHECK COUNTEREXAMPLE
#   prove.sh cover   FOLDER "PART OF THE REQUEST" promised NAME
#   prove.sh cover   FOLDER "PART OF THE REQUEST" impossible|left-out "REASON"
#   prove.sh try     FOLDER FAKE
#   prove.sh settle  FOLDER DELIVERABLE
#
# CHECK is an executable that gets one path. Its last line of output is "true" or
# "false": whether the sentence holds for that path. A crash is not an answer.
set -euo pipefail

root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd -P)

fail() { echo "prove: $*" >&2; exit 2; }

# One short id for the contents of a file or folder.
digest() {
  local file hash
  if [[ -d $1 ]]; then
    (cd "$1" && find . -type f -print0 | LC_ALL=C sort -z | while IFS= read -r -d '' file; do
      [[ $file != *$'\n'* ]] || fail "cannot hash a filename containing a newline"
      hash=$(git hash-object --no-filters "$file") || exit 1
      printf '%s %s\n' "$hash" "$file"
    done) | git hash-object --stdin
  else
    git hash-object --no-filters -- "$1"
  fi
}

append_record() {
  local log=$1 promise=$2 artifact=$3 result=${4:-} asked contents
  asked=$(digest "$promise/asked") || fail "cannot hash $promise/asked"
  contents=$(digest "$artifact") || fail "cannot hash $artifact"
  printf '%s %s %s%s\n' "${promise##*/}" "$asked" "$contents" "${result:+ $result}" | tee -a "$log" ||
    fail "cannot append to $log"
}

answer() {
  local output
  output=$("$1" "$2") || output+=$'\ncrashed'
  printf '%s\n' "$output" >&2
  case ${output##*$'\n'} in true) echo True ;; false) echo False ;; *) echo None ;; esac
}

bend_readings() {
  local name asked artifact result
  while read -r name asked artifact result; do
    printf 'T.Reading{T.TestSuite{"%s", "%s", "%s"}, %s{}} <> ' "$asked" "$artifact" "$name" "$result"
  done
  printf 'Nil{}'
}

require_name() {
  [[ $1 =~ ^[a-z0-9-]+$ ]] || fail "NAME may use only a-z, 0-9 and -"
}

predict() {
  [[ $# -eq 5 ]] || fail "predict needs FOLDER NAME SENTENCE CHECK COUNTEREXAMPLE"
  local folder=$1 name=$2 sentence=$3 check=$4 counterexample=$5
  require_name "$name"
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
  append_record "$folder/promised" "$promise" "$promise/counterexample" > /dev/null
  echo "promised: $sentence"
}

# Say what became of one part of the request. `settle` repeats it beside the verdict.
cover() {
  [[ $# -eq 4 ]] || fail "cover needs FOLDER PART STATUS NAME-OR-REASON"
  local folder=$1 part=$2 status=$3 detail=$4
  [[ -n $part && -n $detail && $part$detail != *$'\n'* ]] || fail "PART and NAME-OR-REASON must each be one line"
  case $status in
    promised)
      require_name "$detail"
      if [[ ! -d $folder/promises/$detail ]] || ! grep -q "^$detail " "$folder/promised"; then
        fail "no promise is named $detail"
      fi
      ;;
    impossible | left-out) ;;
    *) fail "STATUS must be promised, impossible or left-out" ;;
  esac
  mkdir -p "$folder"
  echo "  $status: $part ($detail)" | tee -a "$folder/request"
}

# Run every promise's check on a tester's fake. One "no" is enough to stop it.
try() {
  [[ $# -eq 2 ]] || fail "try needs FOLDER FAKE"
  local folder=$1 fake=$2 name rest stopped="" unanswered=""
  [[ -e $fake ]] || fail "FAKE does not exist: $fake"
  [[ -s $folder/promised ]] || fail "nothing was promised in $folder"
  while read -r name rest <&3; do
    case $(answer "$folder/promises/$name/asked/check" "$fake") in
      True) ;;
      False) stopped+=" $name" ;;
      None) unanswered+=" $name" ;;
    esac
  done 3< "$folder/promised"
  if [[ -n $unanswered ]]; then
    echo "prove: no answer for $fake from:$unanswered" >&2
    [[ -n $stopped ]] || return 2
  fi
  local outcome="GOT THROUGH"
  [[ -z $stopped ]] || outcome="stopped by$stopped"
  echo "  $fake: $outcome" | tee -a "$folder/fakes"
}

# Bend rejects imports through versioned plugin paths, so use a managed copy.
prepare_imports() (
  local library=$1 marker=.prove-it-imports owner='genius prove-it imports v1'
  local refusal="refusing to overwrite unowned $library"
  if [[ ! -e $library && ! -L $library ]]; then
    mkdir -- "$library" || fail "cannot create $library"
    printf '%s\n' "$owner" > "$library/$marker" || fail "cannot mark $library"
  fi
  [[ -d $library && ! -L $library ]] || fail "$refusal"
  CDPATH='' cd -P -- "$library" || fail "cannot enter $library"
  [[ -f $marker && ! -L $marker ]] || fail "$refusal"
  printf '%s\n' "$owner" | cmp -s - "$marker" || fail "$refusal"

  rm -rf -- docs skills || fail "cannot refresh $library"
  mkdir -p docs skills/prove-it/scripts || fail "cannot prepare $library"
  cp -R "$root/docs/proofs" docs/proofs || fail "cannot copy proofs to $library"
  cp "$root"/skills/prove-it/scripts/*.bend skills/prove-it/scripts/ || fail "cannot copy laws to $library"
)

# Bend sees every answer so far, each under the ids of what actually ran. LAWS.bend says what counts.
settle() {
  [[ $# -eq 2 ]] || fail "settle needs FOLDER DELIVERABLE"
  local folder=$1 deliverable=$2
  [[ -e $deliverable ]] || fail "DELIVERABLE does not exist: $deliverable"
  command -v bend > /dev/null || fail "bend is not installed, so nothing was proved"
  local delivered promises="" broken="" name asked near_miss artifact result expected
  local promise record current="" answers
  delivered=$(digest "$deliverable") || fail "cannot hash $deliverable"
  [[ -s $folder/promised ]] || fail "nothing was promised in $folder"
  [[ -s $folder/request ]] || fail "say what became of each part of the request with cover first"
  prepare_imports "$folder/genius" || return $?
  while read -r name asked near_miss <&3; do
    promises+="D.Promised{D.Asked{\"$name\", \"$asked\"}, D.Contents{\"$near_miss\"}} <> "
    promise=$folder/promises/$name
    echo "$name: $(cat "$promise/asked/sentence")"
    expected=True
    for artifact in "$deliverable" "$promise/counterexample"; do
      result=$(answer "$promise/asked/check" "$artifact")
      if [[ $result != None ]]; then
        record=$(append_record "$folder/answers" "$promise" "$artifact" "$result") || return $?
        current+="$record"$'\n'
      fi
      echo "  $result for $artifact"
      [[ $result == "$expected" ]] || broken+=" $name"
      expected=False
    done
  done 3< "$folder/promised"
  answers=Nil{}
  if [[ -e $folder/answers ]]; then
    answers=$(bend_readings < "$folder/answers") || fail "cannot read $folder/answers"
  fi
  cat > "$folder/proof.bend" <<BEND
import Base
import ./genius/docs/proofs/types.bend as T
import ./genius/skills/prove-it/scripts/deliverable.bend as D
import ./genius/skills/prove-it/scripts/PROOF.bend as Laws

def promises() -> List<&2, D.Promise>: ${promises}Nil{}
def fresh() -> List<&2, T.Fact>: $(printf '%s' "$current" | bend_readings)
def answers() -> List<&2, T.Fact>: $answers
def kept(readings: List<&2, T.Fact>) -> Bool: D.done(promises, D.Handed{D.Contents{"$delivered"}, readings})
def done() -> {Bool.and(kept(fresh), kept(answers)) == True{}: Bool}: {==}
BEND
  echo "The request:"
  cat "$folder/request"
  if [[ -s $folder/fakes ]]; then
    echo "Fakes tried against these promises:"
    cat "$folder/fakes"
  else
    echo "NOT TESTED: nobody tried to get a fake past these promises."
  fi
  local missing
  missing=$(grep -cv '^  promised: ' "$folder/request" || true)
  local verdict=()
  command -v lean > /dev/null && verdict=(--verdict)
  if BEND_NO_TELEMETRY=1 bend "$folder/proof.bend" ${verdict[@]+"${verdict[@]}"} > "$folder/bend.log" 2>&1; then
    echo "PROVED: the promises above hold for $deliverable. Nothing else in it was checked."
    [[ $missing -eq 0 ]] || echo "BUT NOT EVERYTHING ASKED FOR: $missing part(s) of the request are impossible or left out, listed above."
  else
    echo "NOT PROVED:${broken:- something promised has changed, or an earlier answer disagrees}. See $folder/bend.log"
    return 1
  fi
}

case ${1:-} in
  predict | cover | try) "$@" ;;
  # Keep every attempt, so asking again until the answer changes leaves a trace.
  settle) "$@" 2>&1 | tee -a "${2:-.}/attempts.log" ;;
  *) sed -n '2,11s/^# \{0,1\}//p' "${BASH_SOURCE[0]}"; exit 2 ;;
esac
