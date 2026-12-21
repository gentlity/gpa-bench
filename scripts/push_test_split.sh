#!/usr/bin/env bash
# Push the held-out test split to its SEPARATE PRIVATE repository. Nothing here runs by itself.
#
#   scripts/push_test_split.sh [-m "message"] [split-dir]
#
# The split is a real clone of the private repository (default ~/code/gpa-bench-test-split, with
# its own repo-local credentials). The script checks that it is that private repository and not this
# one, that every task is marked `split: test`, then shows what changed, commits it (a normal
# commit on top of the existing history) and pushes. It never runs `git init`, never force-pushes,
# and never touches this repository.
set -euo pipefail

msg="Update test split"
if [ "${1:-}" = "-m" ]; then msg="${2:?-m needs a message}"; shift 2; fi
split="${1:-$HOME/code/gpa-bench-test-split}"
here="$(cd "$(dirname "$0")/.." && pwd)"

[ -d "$split/tasks" ] || { echo "no test split at $split" >&2; exit 1; }
git -C "$split" rev-parse --is-inside-work-tree >/dev/null 2>&1 \
  || { echo "$split is not a git clone: clone the private repository there first" >&2; exit 1; }
case "$(cd "$split" && pwd)/" in "$here"/*) echo "the split must live outside the public repository" >&2; exit 1 ;; esac
top="$(git -C "$split" rev-parse --show-toplevel)"
[ "$top" = "$(cd "$split" && pwd)" ] || { echo "$split is inside another repository ($top)" >&2; exit 1; }
target="$(git -C "$split" remote get-url origin 2>/dev/null || true)"
[ -n "$target" ] || { echo "the clone has no origin remote" >&2; exit 1; }
this_remote="$(git -C "$here" remote get-url origin 2>/dev/null || true)"
if [ -n "$this_remote" ] && [ "${target%.git}" = "${this_remote%.git}" ]; then
  echo "refusing: the origin of the split is the public repository" >&2; exit 1
fi
if grep -rL '^split: test' "$split/tasks" --include='*.yaml' | grep -v '/fixtures/' | grep -q .; then
  echo "refusing: a task file in the split is not marked 'split: test'" >&2; exit 1
fi

cd "$split"
if [ -z "$(git status --porcelain)" ]; then echo "nothing to commit in $split"; exit 0; fi
git status --short
echo "About to commit and push $(git status --porcelain | wc -l | tr -d ' ') changed path(s) to: $target"
read -r -p "Type 'push' to continue: " ok
[ "$ok" = "push" ] || { echo "cancelled"; exit 1; }
git add -A
git commit -q -m "$msg"
git push origin HEAD
git log -1 --format='pushed %H'
