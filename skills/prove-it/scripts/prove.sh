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

# Old evidence must remain comparable. Live checks always use the current format.
current_format=v3
identity_format() {
  local name question artifact
  if [[ -s $1/promised ]]; then
    read -r name question artifact < "$1/promised" || fail "cannot read $1/promised"
    case $question in
      v2-*) echo v2 ;;
      "$current_format"-*) echo "$current_format" ;;
      *) echo legacy ;;
    esac
  else
    echo "$current_format"
  fi
}

case $(uname -s) in
  Darwin | *BSD) mode_command=(stat -L -f '%Lp') ;;
  *) mode_command=(stat -L -c '%a' --) ;;
esac

file_id() {
  local file=$1 hash mode
  hash=$(git hash-object --no-filters -- "$file") || return 1
  case $format in
    legacy) echo "$hash" ;;
    v2)
      if [[ -x $file ]]; then echo "v2-x-$hash"; else echo "v2-f-$hash"; fi
      ;;
    "$current_format")
      mode=$("${mode_command[@]}" "$file") || return 1
      echo "$format-f-$mode-$hash"
      ;;
  esac
}

link_id() {
  {
    readlink "$1" || exit 1
    if [[ $# == 2 ]]; then printf '\0%s' "$2"; fi
  } | git hash-object --stdin
}

tree_entries() {
  local file hash target mode
  find . -mindepth 1 -print0 | LC_ALL=C sort -z | while IFS= read -r -d '' file; do
    [[ $file != *$'\n'* ]] || fail "cannot hash a filename containing a newline"
    if [[ -L $file ]]; then
      [[ $format == legacy ]] && continue
      # A link may pass through an alias outside the tree before returning to it.
      target=$(realpath -- "$file") || fail "cannot resolve link $file"
      [[ -e $file && ( $target == "$PWD/"* || $target == "$PWD" ) ]] ||
        fail "link must resolve inside the checked directory: $file"
      if [[ $format == "$current_format" ]]; then
        hash=$(link_id "$file" "${target#"$PWD"}") || exit 1
      else
        hash=$(link_id "$file") || exit 1
      fi
      hash="$format-link-$hash"
    elif [[ -d $file ]]; then
      [[ $format == legacy ]] && continue
      hash=v2-directory
      if [[ $format == "$current_format" ]]; then
        mode=$("${mode_command[@]}" "$file") || exit 1
        hash="$format-directory-$mode"
      fi
    elif [[ -f $file ]]; then
      hash=$(file_id "$file") || exit 1
    else
      fail "cannot hash special file $file"
    fi
    printf '%s %s\n' "$hash" "$file"
  done
}

digest() {
  local path=$1 hash link mode
  if [[ -d $path ]]; then
    # A trailing slash or /. hides the final symlink from test -L.
    while [[ $path != / && ( $path == */ || $path == */. ) ]]; do
      path=${path%/}
      path=${path%/.}
      path=${path:-/}
    done
    hash=$(CDPATH='' cd -P -- "$path" && tree_entries | git hash-object --stdin) || return 1
    case $format in
      legacy) ;;
      v2) hash="v2-d-$hash" ;;
      "$current_format")
        mode=$("${mode_command[@]}" "$path") || return 1
        hash="$format-d-$mode-$hash"
        ;;
    esac
  elif [[ -f $path ]]; then
    hash=$(file_id "$path") || return 1
  else
    return 1
  fi
  if [[ $format != legacy && -L $path ]]; then
    link=$(link_id "$path") || return 1
    hash="$format-link-$link-$hash"
  fi
  echo "$hash"
}

record_key() {
  local promise=$1 artifact=$2 asked contents
  asked=$(digest "$promise/asked") || fail "cannot hash $promise/asked"
  contents=$(digest "$artifact") || fail "cannot hash $artifact"
  printf '%s %s %s\n' "${promise##*/}" "$asked" "$contents"
}

append_record() {
  local log=$1 key=$2 result=${3:-}
  require_private_file "$log"
  printf '%s%s\n' "$key" "${result:+ $result}" | tee -a "$log" ||
    fail "cannot append to $log"
}

answer() {
  local output
  # Keep the promise stream private. Bash strips NULs and trailing newlines
  # in command substitution, so escape NULs and preserve the last line.
  if output=$("$1" "$2" 3<&- | LC_ALL=C tr '\000' '?' && printf .); then
    output=${output%.}
    output=${output%$'\n'}
  else
    output+=$'\ncrashed'
  fi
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
  cp -pR "$counterexample" "$promise/counterexample"
  local key
  key=$(record_key "$promise" "$promise/counterexample") || return $?
  append_record "$folder/promised" "$key" > /dev/null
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
  require_private_file "$folder/fakes"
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
  local folder=$1 deliverable=$2
  command -v bend > /dev/null || fail "bend is not installed, so nothing was proved"
  local delivered promises="" broken="" name asked near_miss artifact result expected
  local promise record current="" answers before after initial key
  local condition='Bool.and(kept(fresh), kept(answers))'
  # Live checks always include modes, even for folders with older evidence.
  initial=$(format=$current_format digest "$deliverable") || fail "cannot hash $deliverable"
  delivered=$initial
  if [[ $format != "$current_format" ]]; then
    delivered=$(digest "$deliverable") || fail "cannot hash $deliverable"
  fi
  [[ -s $folder/promised ]] || fail "nothing was promised in $folder"
  [[ -s $folder/request ]] || fail "say what became of each part of the request with cover first"
  prepare_imports "$folder/genius" || return $?
  while read -r name asked near_miss <&3; do
    promises+="D.Promised{D.Asked{\"$name\", \"$asked\"}, D.Contents{\"$near_miss\"}} <> "
    # v2 recorded a directory link with a trailing slash under the target ID.
    # Check that ID for earlier refusals without relabelling any evidence.
    if [[ $delivered == v2-link-*-v2-d-* ]]; then
      condition="Bool.and(D.unopposed(D.Expect{D.Asked{\"$name\", \"$asked\"}, D.Contents{\"${delivered#v2-link-*-}\"}, True{}}, answers), $condition)"
    fi
    promise=$folder/promises/$name
    echo "$name: $(cat "$promise/asked/sentence")"
    expected=True
    for artifact in "$deliverable" "$promise/counterexample"; do
      before=$(format=$current_format record_key "$promise" "$artifact") || return $?
      result=$(answer "$promise/asked/check" "$artifact")
      after=$(format=$current_format record_key "$promise" "$artifact") || return $?
      [[ $before == "$after" ]] || fail "$artifact or its check changed during observation"
      if [[ $result != None ]]; then
        key=$before
        if [[ $format != "$current_format" ]]; then
          key=$(record_key "$promise" "$artifact") || return $?
        fi
        record=$(append_record "$folder/answers" "$key" "$result") || return $?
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
  # A check may have created an output path since the initial inspection.
  require_private_file "$folder/proof.bend"
  require_private_file "$folder/bend.log"
  cat > "$folder/proof.bend" <<BEND
import Base
import ./genius/docs/proofs/types.bend as T
import ./genius/skills/prove-it/scripts/deliverable.bend as D
import ./genius/skills/prove-it/scripts/PROOF.bend as Laws

def promises() -> List<&2, D.Promise>: ${promises}Nil{}
def fresh() -> List<&2, T.Fact>: $(printf '%s' "$current" | bend_readings)
def answers() -> List<&2, T.Fact>: $answers
def kept(readings: List<&2, T.Fact>) -> Bool: D.done(promises, D.Handed{D.Contents{"$delivered"}, readings})
def done() -> {$condition == True{}: Bool}: {==}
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
    after=$(format=$current_format digest "$deliverable") || fail "cannot hash $deliverable"
    [[ $after == "$initial" ]] || fail "deliverable changed during settlement: $deliverable"
    echo "PROVED: the promises above hold for $deliverable. Nothing else in it was checked."
    [[ $missing -eq 0 ]] || echo "BUT NOT EVERYTHING ASKED FOR: $missing part(s) of the request are impossible or left out, listed above."
  else
    echo "NOT PROVED:${broken:- something promised has changed, or an earlier answer disagrees}. See $folder/bend.log"
    return 1
  fi
}

require_private_file() {
  local output=$1 shared
  [[ ! -L $output ]] || fail "refusing linked proof file: $output"
  if [[ -f $output ]]; then
    shared=$(find "$output" -links +1 -print) || fail "cannot inspect $output"
    [[ -z $shared ]] || fail "refusing linked proof file: $output"
  elif [[ -e $output && ! -d $output ]]; then
    fail "not a regular proof file: $output"
  fi
}

require_private_outputs() (
  local output
  CDPATH='' cd -P -- "$1" || fail "cannot enter $1"
  for output in attempts.log answers proof.bend bend.log promised request fakes; do
    require_private_file "$output"
  done
  # read ignores an unterminated last row. Never lose a promise or a refusal.
  for output in promised answers; do
    if [[ -f $output && -s $output ]]; then
      tail -c 1 "$output" | IFS= read -r || fail "incomplete record in $1/$output"
    fi
  done
)

require_separate_paths() {
  local folder deliverable
  folder=$(realpath -- "$1") || fail "cannot resolve $1"
  deliverable=$(realpath -- "$2") || fail "cannot resolve $2"
  folder=${folder%/}/
  deliverable=${deliverable%/}/
  if [[ $folder == "$deliverable"* || $deliverable == "$folder"* ]]; then
    fail "keep the proof folder outside the deliverable and the deliverable outside the proof folder"
  fi
}

case ${1:-} in
  predict | cover | try) ;;
  settle)
    [[ $# -eq 3 ]] || fail "settle needs FOLDER DELIVERABLE"
    [[ -e $3 ]] || fail "DELIVERABLE does not exist: $3"
    require_separate_paths "$2" "$3"
    ;;
  *) sed -n '2,11s/^# \{0,1\}//p' "${BASH_SOURCE[0]}"; exit 2 ;;
esac

# All commands share the same evidence and generated proof. Acquire the
# directory exclusively before opening even the attempt log.
[[ -n ${2:-} ]] || fail "a proof folder is required"
if [[ $1 == predict || $1 == cover ]]; then
  mkdir -p -- "$2"
fi
lock=$2/.prove-it-lock
mkdir -- "$lock" || fail "proof folder busy or unavailable: $2"
trap 'rmdir -- "$lock"' EXIT
require_private_outputs "$2"
format=$(identity_format "$2")
if [[ $1 == settle ]]; then
  # The pipeline worker can outlive a cancelled parent. It owns the lock
  # until Bend has finished reading its proof.
  trap - EXIT
  (trap 'rmdir -- "$lock"' EXIT; "$@") 2>&1 | tee -a -- "$2/attempts.log"
else
  "$@"
fi
