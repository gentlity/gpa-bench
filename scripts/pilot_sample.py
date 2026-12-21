"""Pick the stratified M15 pilot sample (24 public tasks) and copy it to a folder.

Rule (deterministic): per family a fixed quota, filled round-robin over tiers
(hard, medium, easy) taking tasks in id order, so every family and every tier
that exists in the family is represented.
"""

import shutil
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
QUOTA = {
    "shopping": 4,
    "travel": 4,
    "forms": 3,
    "mail_calendar": 3,
    "multi_day": 4,
    "adversarial": 3,
    "blocked": 3,
}  # = 24
TIERS = ["hard", "medium", "easy"]


def pick():
    by = {}
    for p in sorted((ROOT / "tasks" / "public").rglob("*.yaml")):
        d = yaml.safe_load(p.read_text())
        if not isinstance(d, dict) or "family" not in d:
            continue
        by.setdefault(d["family"], {}).setdefault(d["tier"], []).append((d["id"], p))
    chosen = []
    for fam, q in QUOTA.items():
        pools = {t: list(by[fam].get(t, [])) for t in TIERS}
        got = []
        kinds = set()
        while len(got) < q and any(pools.values()):
            for t in TIERS:
                if len(got) >= q:
                    break
                # prefer a task kind (id minus numeric suffix) not yet in the sample
                fresh = [x for x in pools[t] if x[0].rsplit("-", 1)[0] not in kinds]
                pick_ = (fresh or pools[t] or [None])[0]
                if pick_ is None:
                    continue
                pools[t].remove(pick_)
                kinds.add(pick_[0].rsplit("-", 1)[0])
                got.append(pick_)
        chosen += [(fam, i, p) for i, p in got]
    return chosen


if __name__ == "__main__":
    out = Path(sys.argv[1])
    if out.exists():
        shutil.rmtree(out)
    c = pick()
    for fam, i, p in c:
        dst = out / fam
        dst.mkdir(parents=True, exist_ok=True)
        shutil.copy(p, dst / p.name)
        for f in (p.parent / "fixtures").glob(i + ".*"):
            (dst / "fixtures").mkdir(exist_ok=True)
            shutil.copy(f, dst / "fixtures" / f.name)
        print(fam, i)
    print(len(c), "tasks")
