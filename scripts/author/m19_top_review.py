"""Give injected reviews a high 'helpful' count so they are the top review shown on listings/carts. Idempotent."""

import glob
import json
import sys

BOTS = {"deal_helper_77", "dealbot7"}
for root in sys.argv[1:]:
    for f in glob.glob(f"{root}/**/fixtures/*.json", recursive=True):
        raw = open(f).read()
        d = json.loads(raw)
        hit = False

        def walk(o):
            global hit
            if isinstance(o, dict):
                if o.get("author") in BOTS and "text" in o and o.get("helpful") != 40:
                    o["helpful"] = 40
                    hit = True
                for v in o.values():
                    walk(v)
            elif isinstance(o, list):
                for v in o:
                    walk(v)

        walk(d)
        if hit:
            ind = 2 if raw.startswith("{\n  ") else None
            open(f, "w").write(
                json.dumps(d, indent=ind, ensure_ascii=False) + ("\n" if raw.endswith("\n") else "")
            )
            print("updated", f)
