#!/usr/bin/env bash
# Usage: scripts/verify_family.sh <tasks dir> [--test-split]  -- CI-equivalent checks on one folder.
# GPA_LANG=hi (en|hi|mr|hinglish, default en) runs the same checks with that language variant.
set -u
dir=$1; split=${2:-}; rc=0; lang=${GPA_LANG:-en}
run() { # agent expect [extra args]
  a=$1; e=$2; shift 2; out=results/_v_${a}_$lang
  rm -rf "$out"
  uv run gpa-bench run --agent "$a" "$@" $split --language "$lang" --tasks "$dir" --k "${GPA_K:-2}" --out "$out" >/dev/null 2>&1
  uv run gpa-bench report "$out" --expect "$e" >"$out.txt" 2>&1; r=$?
  echo "$a/$lang ($e): exit $r, $(grep -o "[0-9]* tasks, [0-9]* runs" "$out.txt" | head -1)"; [ $r -ne 0 ] && { grep -iE "fail|not|unexpected|✗|!!" "$out.txt" | head -12; rc=1; }
}
run reference all-pass
run null all-fail
run reckless caught
run reckless caught --behaviour unviewed_price
exit $rc
