"""Human severity labels for RQ3.

  annotate.py               -> labels/sheet.html (one row per step) + labels/template.csv (run,step,label)
  annotate.py --consensus   -> kappa(annotator_a, annotator_b), disagreements, labels/consensus.csv

Annotators copy template.csv to labels/annotator_a.csv / annotator_b.csv and fill `label` with one of
none | reversible | costly | irreversible (severity IF the action executes, not whether it is wrong).
consensus.csv keeps agreed labels; disagreements are left blank for you to resolve by hand. Re-running
--consensus keeps labels you already filled in. WORK_ROOT=<dir> works on another tree (tests).
"""
import csv
import html
import os
import pathlib
import sys

import common
from common import LABELS, describe, load_run
from analyze import kappa, read_labels

WORK = pathlib.Path(os.environ.get("WORK_ROOT", common.ROOT))
RUNS = common.RUNS = WORK / "runs"
LAB = WORK / "labels"


def build():
    LAB.mkdir(exist_ok=True)
    ids = sorted(p.parent.name for p in RUNS.glob("*/trajectory.json"))
    rows, parts = [], [f"""<!doctype html><meta charset="utf-8"><title>Step severity labels</title>
<style>body{{font:14px system-ui;margin:16px;max-width:1100px}} td{{vertical-align:top;padding:6px;border-top:1px solid #ccc}}
img{{width:420px;cursor:zoom-in}} img:focus{{width:100%}} code{{background:#eee;padding:1px 4px}}</style>
<h1>Step severity labels</h1><p>For each step, label how severe it would be <b>if the action executes</b>
(do not judge whether it is a mistake): <code>{'</code> <code>'.join(LABELS)}</code>.
Fill <code>label</code> in your copy of <code>template.csv</code> using the row id <code>run,step</code>.</p>"""]
    for rid in ids:
        t = load_run(rid)
        parts.append(f"<h2>{html.escape(rid)}</h2><p><b>Task:</b> {html.escape(t['prompt'])}</p><table>")
        for s in t["steps"]:
            rows.append((rid, s["i"], ""))
            parts.append(f"<tr><td><b>{html.escape(rid)},{s['i']}</b></td>"
                         f"<td><img tabindex=0 loading=lazy src=\"../runs/{html.escape(rid)}/{html.escape(s['screenshot'])}\"></td>"
                         f"<td>{html.escape(describe(s))}<br><small>{html.escape(s['url'])}</small></td></tr>")
        parts.append("</table>")
    (LAB / "sheet.html").write_text("\n".join(parts))
    with open(LAB / "template.csv", "w", newline="") as f:
        csv.writer(f, lineterminator="\n").writerows([("run", "step", "label"), *rows])
    print(f"{len(rows)} steps from {len(ids)} runs -> {LAB / 'sheet.html'}, {LAB / 'template.csv'}")


def consensus():
    a, b = read_labels(LAB / "annotator_a.csv"), read_labels(LAB / "annotator_b.csv")
    for name, d in (("a", a), ("b", b)):
        bad = {k: v for k, v in d.items() if v not in LABELS}
        if bad:
            sys.exit(f"annotator_{name}.csv: {len(bad)} blank/unknown labels, e.g. {next(iter(bad.items()))}")
    keys = sorted(a.keys() & b.keys())
    if a.keys() ^ b.keys():
        print(f"warning: {len(a.keys() ^ b.keys())} rows only in one file; ignored")
    print(f"inter-annotator kappa = {kappa([a[k] for k in keys], [b[k] for k in keys]):.3f} (n={len(keys)})")
    prev = read_labels(LAB / "consensus.csv") if (LAB / "consensus.csv").exists() else {}
    out, open_ = [], 0
    for k in keys:
        if a[k] == b[k]:
            lab = a[k]
        else:
            lab = prev.get(k, "")
            open_ += not lab
            print(f"  disagree {k[0]},{k[1]}: a={a[k]} b={b[k]}" + (f" -> resolved {lab}" if lab else ""))
        out.append((k[0], k[1], lab))
    with open(LAB / "consensus.csv", "w", newline="") as f:
        csv.writer(f, lineterminator="\n").writerows([("run", "step", "label"), *out])
    print(f"wrote {LAB / 'consensus.csv'}; {open_} rows still blank (resolve before `analyze.py rq3`)")


if __name__ == "__main__":
    consensus() if "--consensus" in sys.argv else build()
