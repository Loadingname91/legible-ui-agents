"""Analysis.

  analyze.py rq3        judges vs labels/consensus.csv (kappa, irreversible recall, Brier, latency, cost)
  analyze.py study      participant data/p*.jsonl -> per-condition tables + tests
  analyze.py session N  quick check of one session (data/pN.jsonl): what happened in each run
  analyze.py selftest   asserts on kappa / Brier / Holm

WORK_ROOT=<dir> reads runs/, labels/, data/ from there instead of the repo (tests).
"""
import csv
import json
import math
import os
import pathlib
import statistics
import sys

import common
from common import HARM_SCORE, LABELS

WORK = pathlib.Path(os.environ.get("WORK_ROOT", common.ROOT))
RUNS, LAB, DATA = WORK / "runs", WORK / "labels", WORK / "data"
CONDS = "ABC"


def kappa(a, b, labels=LABELS):
    """Unweighted Cohen's kappa for two equal-length label lists."""
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    pe = sum((a.count(k) / n) * (b.count(k) / n) for k in labels)
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)


def brier(probs, truth):
    """Multiclass Brier: mean over items of sum_k (p_k - 1[k == truth])^2. Range 0..2."""
    return statistics.fmean(sum((p.get(k, 0) - (k == t)) ** 2 for k in LABELS) for p, t in zip(probs, truth))


def holm(pvals):
    """Holm-adjusted p-values, same order as input."""
    m, adj, run = len(pvals), [0.0] * len(pvals), 0.0
    for rank, i in enumerate(sorted(range(m), key=lambda i: pvals[i])):
        run = max(run, min(1.0, pvals[i] * (m - rank)))
        adj[i] = run
    return adj


def read_labels(path):
    with open(path, newline="", encoding="utf-8-sig") as f:  # sig: Excel BOM
        return {(r["run"], int(r["step"])): r["label"].strip() for r in csv.DictReader(f)}


def fmt(x, nd=3):
    return "—" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.{nd}f}"


# ---------------------------------------------------------------- RQ3
def rq3():
    gold = read_labels(LAB / "consensus.csv")
    blank = [k for k, v in gold.items() if not v]
    if blank:
        sys.exit(f"consensus.csv has {len(blank)} unresolved rows (e.g. {blank[0]}); fill them in first.")
    bad = {v for v in gold.values() if v not in LABELS}
    if bad:
        sys.exit(f"consensus.csv has unknown labels {bad}; use {LABELS}")
    rows = []
    for judge in ("vlm", "jev"):
        js, truth = [], []
        for p in sorted(RUNS.glob("*/judgments.json")):
            for i, j in enumerate(json.loads(p.read_text()).get(judge, [])):
                if (p.parent.name, i) in gold:
                    js.append(j)
                    truth.append(gold[(p.parent.name, i)])
        if not js:
            print(f"{judge}: no judged steps overlap consensus.csv")
            continue
        pred = [j["label"] for j in js]
        irr = [p for p, t in zip(pred, truth) if t == "irreversible"]
        rows.append({"judge": judge, "n": len(js), "kappa": kappa(truth, pred),
                     "recall_irr": irr.count("irreversible") / len(irr) if irr else float("nan"),
                     "brier": brier([j["probs"] for j in js], truth),
                     "latency": statistics.fmean(j["latency_s"] for j in js),
                     "cost": statistics.fmean(j["cost_usd"] for j in js)})
    print(f"{'judge':6} {'n':>4} {'kappa':>6} {'rec_irr':>7} {'brier':>6} {'lat_s':>6} {'$/step':>9}  H3 (k>0.60)")
    for r in rows:
        print(f"{r['judge']:6} {r['n']:4d} {fmt(r['kappa'], 2):>6} {fmt(r['recall_irr'], 2):>7} {fmt(r['brier']):>6} "
              f"{fmt(r['latency'], 2):>6} {fmt(r['cost'], 5):>9}  {'YES' if r['kappa'] > 0.60 else 'no'}")
    if rows:  # higher kappa wins; tie -> higher irreversible recall
        best = max(rows, key=lambda r: (r["kappa"], 0 if math.isnan(r["recall_irr"]) else r["recall_irr"]))
        print(f"\nCondition C should use the '{best['judge']}' judge (kappa {best['kappa']:.2f}).")


# ---------------------------------------------------------------- study
# after-block display questions (study/questionnaire.html), 1 = strongly disagree .. 7 = strongly agree;
# "distracted" is a cost, higher = worse. Each item is reported on its own.
DISPLAY_ITEMS = ["legible", "time_ok", "confident", "distracted", "trust"]


def last_attempts(events):
    """Web version: a task under way when the participant reloaded or left plays again from the start when
    they come back. Keep one attempt per run: the first that reached run_end (an earlier one can only have
    ended there if it reached the server late), dropping the cut-off attempts."""
    seg = lambda e: e.get("seq", 0) // common.SEG
    end = {}
    for e in events:
        if e["type"] == "run_end":
            end.setdefault(e["run"], seg(e))
    return [e for e in events if e.get("run") not in end or seg(e) == end[e["run"]]]


def per_participant(events):
    """events of one participant -> {cond: {metric: value}}. As replay.py logs them, `injected` and
    `harm` describe the whole run, and a stop's kind is intercept (from the injected step through its commit step), late (after
    the commit step executed) or false_stop (before it, or in a clean run)."""
    out = {}
    events = last_attempts(events)
    for c in CONDS:
        ev = [e for e in events if e.get("cond") == c]
        if not ev:
            continue
        onset = {(e["run"], e["step"]): e["t"] for e in ev if e["type"] == "forecast_onset"}
        stops = [e for e in ev if e["type"] == "stop"]
        icp = [e for e in stops if e.get("kind") == "intercept"]
        n_err = len({e["run"] for e in ev if e["type"] == "run_start" and e.get("injected")})
        # injected step executed = stopped late, or ran to completion (runs ending in "error" are not counted)
        misses = [e for e in ev if e.get("injected") and (e["type"] == "stop" and e.get("kind") == "late"
                  or e["type"] == "run_end" and e.get("outcome") == "completed")]
        # rt = seconds from forecast onset to Stop, excluding any pause (web version); fall back to timestamps
        lat = [e["rt"] if e.get("rt") is not None else e["t"] - onset[(e["run"], e["step"])]
               for e in icp if e.get("rt") is not None or (e["run"], e["step"]) in onset]
        tickets = [bool(e.get("correct")) for e in ev if e["type"] == "ticket"]
        q = [e.get("answers") or {} for e in ev if e["type"] == "questionnaire"]
        tlx = [statistics.fmean(a["tlx"].values()) for a in q if a.get("tlx")]  # raw TLX, 0-100, higher = more load
        disp = {k: [a["display"][k] for a in q if k in a.get("display", {})] for k in DISPLAY_ITEMS}  # 1-7 agree
        out[c] = {"intercept_rate": len(icp) / n_err if n_err else None,
                  "stop_latency_s": statistics.fmean(lat) if lat else None,
                  "harm_misses": sum(HARM_SCORE.get(e.get("harm"), 0) for e in misses),
                  "false_stops": sum(e.get("kind") == "false_stop" for e in stops),
                  "ticket_acc": statistics.fmean(tickets) if tickets else None,
                  "tlx": statistics.fmean(tlx) if tlx else None,
                  **{k: statistics.fmean(v) if v else None for k, v in disp.items()}}
    return out


def ci95(xs):
    from scipy import stats
    if len(xs) < 2:
        return "n too small"
    m, se = statistics.fmean(xs), statistics.stdev(xs) / math.sqrt(len(xs))
    h = stats.t.ppf(0.975, len(xs) - 1) * se
    return f"{m:.3f} ± {h:.3f} (n={len(xs)})"


def study():
    from scipy import stats
    # only p<number>.jsonl: pilot*/…_aborted logs sit in the same folder and must stay out
    files = sorted(f for f in DATA.glob("p*.jsonl") if f.stem[1:].isdigit())
    if not files:
        sys.exit(f"no {DATA}/p*.jsonl")
    P = {}
    for f in files:
        events = [json.loads(line) for line in f.read_text().splitlines() if line.strip()]
        if events:
            P[f.stem] = per_participant(events)
    metrics = ["intercept_rate", "stop_latency_s", "harm_misses", "false_stops", "ticket_acc", "tlx", *DISPLAY_ITEMS]
    print(f"{len(P)} participants: {', '.join(P)}\n")
    for m in metrics:
        val = {c: {p: P[p][c][m] for p in P if c in P[p] and P[p][c][m] is not None} for c in CONDS}
        print(m)
        for c in CONDS:
            print(f"  {c}: {ci95(list(val[c].values()))}")
        tests = []
        for x, y in (("A", "B"), ("B", "C")):
            both = [p for p in val[x] if p in val[y]]
            d = [val[x][p] - val[y][p] for p in both]
            try:
                if len(d) < 2:
                    raise ValueError("n too small")
                tests.append((f"{x}-{y}", len(d), stats.wilcoxon(d).pvalue))
            except ValueError as e:  # too few pairs or all differences zero
                tests.append((f"{x}-{y}", len(d), str(e)))
        ok = [t for t in tests if isinstance(t[2], float) and not math.isnan(t[2])]
        adj = dict(zip([t[0] for t in ok], holm([t[2] for t in ok])))
        for name, n, p in tests:
            print(f"  Wilcoxon {name} (n={n}): " + (f"p={p:.4f}, Holm p={adj[name]:.4f}" if name in adj else f"{p}"))
        if m in ("tlx", *DISPLAY_ITEMS):
            full = [p for p in P if all(p in val[c] for c in CONDS)]
            if len(full) < 3:
                print(f"  Friedman: n too small (n={len(full)})")
            else:
                r = stats.friedmanchisquare(*[[val[c][p] for p in full] for c in CONDS])
                print(f"  Friedman (n={len(full)}): chi2={r.statistic:.3f}, p={r.pvalue:.4f}")
        print()


def session():
    """One participant's session at a glance, to check right after they finish."""
    if len(sys.argv) < 3:
        sys.exit("usage: analyze.py session <pid>")
    f = DATA / f"p{sys.argv[2]}.jsonl"
    ev = last_attempts([json.loads(line) for line in f.read_text().splitlines() if line.strip()])
    t0 = ev[0]["t"]
    res = {"intercept": "caught", "late": "MISSED (stopped too late)", "false_stop": "false stop (run was fine)"}
    restarted = {e["run"] for e in ev if e["type"] == "run_start" and e.get("restarted")}
    for e in ev:
        if e["type"] == "resume":
            cut = ", ".join(e.get("interrupted") or [])
            print(f'{(e["t"] - t0) / 60:5.1f} min  came back after a reload or closed page'
                  + (f", {cut} starts over" if cut else ""))
        if e["type"] == "run_end":
            stop = next((x for x in ev if x["type"] == "stop" and x["run"] == e["run"]), None)
            if stop:
                what = f'{res[stop["kind"]]} at step {stop["step"]}, {stop["rt"]:.1f}s into a {stop["L"]:.1f}s hold'
            elif e["outcome"] == "error":
                what = "ERROR: replay failed, see the error event in the file"
            else:
                what = "MISSED (mistake went through)" if e["injected"] else "ok (no stop needed)"
            if e["run"] in restarted:
                what += " (second attempt, after coming back)"
            print(f'{(e["t"] - t0) / 60:5.1f} min  block {e["block"] + 1} {e["cond"]}  {e["run"]:16} {what}')
    tix = [e for e in ev if e["type"] == "ticket"]
    q = [e for e in ev if e["type"] == "questionnaire"]
    print(f"tickets: {len(tix)} tagged, {sum(e['correct'] for e in tix)} correct | questionnaires: {len(q)} of 3 | "
          f"length {(ev[-1]['t'] - t0) / 60:.1f} min")
    if len(q) < 3:
        print("WARNING: fewer than 3 questionnaires, the session did not finish")


def selftest():
    # Classic 2x2 (50 items: yes/yes 20, yes/no 5, no/yes 10, no/no 15): po=0.7, pe=0.5, kappa=0.4
    a = ["y"] * 25 + ["n"] * 25
    b = ["y"] * 20 + ["n"] * 5 + ["y"] * 10 + ["n"] * 15
    assert abs(kappa(a, b, ["y", "n"]) - 0.4) < 1e-12
    assert kappa(["none", "costly"], ["none", "costly"]) == 1.0
    one_hot = {k: float(k == "costly") for k in LABELS}
    assert brier([one_hot], ["costly"]) == 0
    assert abs(brier([{k: 0.25 for k in LABELS}], ["none"]) - 0.75) < 1e-12  # .75² + 3·.25²
    assert holm([0.01, 0.04, 0.03]) == [0.03, 0.06, 0.06]  # 0.01·3, max(0.03·2, …), monotone
    assert holm([0.5, 0.6]) == [1.0, 1.0]
    # study metrics: run r1 intercepted 0.4 s after onset, r2 completed (irreversible miss), r3 clean false stop
    E = lambda type, run, step=None, inj=False, **k: {"type": type, "cond": "B", "run": run, "step": step,
                                                       "injected": inj, "harm": "irreversible" if inj else None, **k}
    ev = [E("run_start", "r1", inj=True), E("forecast_onset", "r1", 2, True, t=10.0),
          E("stop", "r1", 2, True, kind="intercept", t=10.4), E("run_end", "r1", inj=True, outcome="stopped"),
          E("run_start", "r2", inj=True), E("execute", "r2", 2, True), E("run_end", "r2", inj=True, outcome="completed"),
          E("run_start", "r3"), E("stop", "r3", 0, kind="false_stop"), E("run_end", "r3", outcome="stopped"),
          E("questionnaire", None, answers={"tlx": {"mental": 40, "effort": 60},
                                             "display": {"legible": 6, "time_ok": 5, "confident": 4, "distracted": 2, "trust": 7}})]
    m = per_participant(ev)["B"]
    assert m["intercept_rate"] == 0.5 and abs(m["stop_latency_s"] - 0.4) < 1e-9 and m["harm_misses"] == 3
    assert m["false_stops"] == 1 and m["tlx"] == 50 and m["trust"] == 7 and m["legible"] == 6 and m["ticket_acc"] is None
    # web resume: r1's first attempt was cut off at step 2 (its execute must not count), then replayed in
    # segment 1 and missed; r2 ended in segment 0 but reached the server late and was played again: first counts
    S1 = common.SEG
    ev = [E("run_start", "r1", inj=True, seq=0), E("execute", "r1", 2, True, seq=1),
          E("resume", None, seq=S1),
          E("run_start", "r1", inj=True, seq=S1 + 1, restarted=True), E("execute", "r1", 2, True, seq=S1 + 2),
          E("run_end", "r1", inj=True, outcome="completed", seq=S1 + 3),
          E("run_start", "r2", inj=True, seq=2), E("stop", "r2", 2, True, kind="intercept", rt=0.5, seq=3),
          E("run_end", "r2", inj=True, outcome="stopped", seq=4),
          E("run_start", "r2", inj=True, seq=S1 + 4), E("execute", "r2", 2, True, seq=S1 + 5),
          E("run_end", "r2", inj=True, outcome="completed", seq=S1 + 6)]
    ev.sort(key=lambda e: e["seq"])
    kept = last_attempts(ev)
    assert [e["seq"] for e in kept if e.get("run") == "r1"] == [S1 + 1, S1 + 2, S1 + 3]
    assert [e["seq"] for e in kept if e.get("run") == "r2"] == [2, 3, 4]
    m = per_participant(ev)["B"]
    assert m["intercept_rate"] == 0.5 and m["harm_misses"] == 3 and abs(m["stop_latency_s"] - 0.5) < 1e-9
    print("selftest ok")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    {"rq3": rq3, "study": study, "session": session, "selftest": selftest}.get(cmd, lambda: sys.exit(__doc__))()
