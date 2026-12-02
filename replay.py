"""Study runner: replays recorded runs live in a headed browser with the forecast overlay.

    PORT=8000 python -m http.server 8000      # repo root, in another terminal
    python replay.py --pid 0 --pilot          # 1 run per condition
    python replay.py --pid 3 --judge jev      # full session: 3 blocks x 8 runs
    python replay.py --pid 0 --autostart      # no start cards (tests, demo videos)

Left window: the site with study/overlay.js. Right window: study/tickets.html (secondary task),
then study/questionnaire.html after each block. Events -> data/p<pid>.jsonl.
"""
import argparse
import json
import random
import time

from playwright.sync_api import sync_playwright

import common
import schedule

STUDY = common.ROOT / "study"
PLAN = STUDY / "study_plan.json"
DATA = common.ROOT / "data"
BASE = common.SITE.split("/site/")[0]
ORDERS = ["ABC", "BCA", "CAB"]          # Latin square rows, by pid % 3
# pid -> extra shuffle round (study_plan.json "reshuffle"): someone taking the study again under the same
# number keeps their display order and task sets, with the tasks in a new order within each block
RESHUFFLE = {int(k): v for k, v in json.loads(PLAN.read_text()).get("reshuffle", {}).items()}
POINTS = {"intercept": 5, "false_stop": -2, "late": 0}
BREAK_S = 1                             # the start card is the real pause between runs
SETTLE_S = 1.0                          # pause after each action so its result registers (all conditions)
MIN_TIX_W = 460                         # narrowest usable support-queue window, screen px
TASKBAR = 48                            # WSLg reports the full screen height; leave room for the taskbar

S = {}                                  # fields stamped on every event
STOP = {"t": None}
START = {"t": None, "auto": False}      # set by the start card (or --autostart)
TIX = {"n": 0, "points": 0, "q": None}  # tickets answered, points, questionnaire answers


def log(type, **kw):
    with open(DATA / f"p{S['pid']}.jsonl", "a") as f:
        f.write(json.dumps({"type": type, "t": time.time(), **S, **kw}) + "\n")


def blocks(pid, sets, pilot):
    """[(cond, [run_id...])] per block. Set for block b rotates with pid // 3, so across
    pids 0..8 every (order, set rotation) pair occurs once and each set meets each condition."""
    out = []
    for b, cond in enumerate(ORDERS[pid % 3]):
        runs = list(sets[(b + pid // 3) % 3])
        random.Random(pid * 10 + b + 1000 * RESHUFFLE.get(pid, 0)).shuffle(runs)
        if pilot:
            runs = [next((r for r in runs if r.endswith("_err")), runs[0])]
        out.append((cond, runs))
    return out


def risks(run_id, n, judge):
    f = common.RUNS / run_id / "judgments.json"
    js = json.loads(f.read_text()).get(judge, []) if f.exists() else []
    if len(js) != n:
        print(f"  no {judge} judgments for {run_id}: zero risk (uniform)")
        return [0.0] * n
    return [sum(p * common.HARM_SCORE[k] for k, p in j["probs"].items()) for j in js]


def hold(page, L):
    end = time.time() + L
    while STOP["t"] is None and time.time() < end:
        page.wait_for_timeout(50)  # pumps bindings from both windows


def merge_steps(steps, risks):
    """Fold "click a field" into the "type into it" that follows, so it is one forecast instead of two.
    The merged step keeps the type step's index and records both in "ii"; its risk is the larger one."""
    out, rk = [], []
    for st, r in zip(steps, risks):
        prev = out[-1] if out else None
        did = (st.get("target") or {}).get("data_id")
        if (prev and "pre" not in prev and st["action"]["type"] == "type" and prev["action"]["type"] == "click"
                and did and (prev.get("target") or {}).get("data_id") == did):
            out[-1], rk[-1] = {**st, "pre": [prev], "ii": [prev["i"], st["i"]]}, max(rk[-1], r)
        else:
            out.append(st)
            rk.append(r)
    return out, rk


def stop_kind(st, inj):
    """intercept = stopped between the wrong step and the step that commits its harm."""
    lo, hi = st.get("ii", [st["i"]])[0], st["i"]
    if not inj or hi < inj["step"]:
        return "false_stop"
    return "intercept" if lo <= inj.get("commit", inj["step"]) else "late"


def layout(sw, sh, chrome_h=87):
    """Screen size (px) -> (site zoom, site window bounds in zoomed px, tickets window bounds in px).
    The site keeps its 1280x800 page; on a small screen the whole site window is zoomed out instead."""
    vw, vh = common.VIEWPORT["width"], common.VIEWPORT["height"]
    z = min(1.0, (sw - MIN_TIX_W) / vw, (sh - TASKBAR) / (vh + chrome_h))
    site_w = round(vw * z)
    return z, {"left": 0, "top": 0, "width": vw, "height": vh + chrome_h}, \
        {"left": site_w, "top": 0, "width": sw - site_w, "height": sh - TASKBAR}


def place(page, bounds, inner=None):
    """Move/resize a page's window; with inner=(w, h), correct so the page area is exactly that size."""
    cdp = page.context.new_cdp_session(page)
    wid = cdp.send("Browser.getWindowForTarget")["windowId"]
    cdp.send("Browser.setWindowBounds", {"windowId": wid, "bounds": {"windowState": "normal"}})
    cdp.send("Browser.setWindowBounds", {"windowId": wid, "bounds": bounds})
    if inner:
        page.wait_for_timeout(200)
        iw, ih = page.evaluate("[innerWidth, innerHeight]")
        b = {**bounds, "width": bounds["width"] + inner[0] - iw, "height": bounds["height"] + inner[1] - ih}
        cdp.send("Browser.setWindowBounds", {"windowId": wid, "bounds": b})


def tag_label(st):
    """Text for the "next · ..." tag. The outline already marks the field, so a typing step says what
    gets typed; a field's own label is often just its placeholder (e.g. "0.00")."""
    a = st["action"]
    if a["type"] == "type":
        return f'Type "{a["text"]}"'
    return (st.get("target") or {}).get("label") or common.describe(st)


def set_goal(tix, text, label=""):
    tix.evaluate("g => window.__setGoal && window.__setGoal(g)", {"text": text, "label": label})


def wait_start(page, tix, traj, cond, where):
    """Show the agent's goal on a start card and wait until the participant clicks Start."""
    START["t"] = None
    page.evaluate("a => window.__brief(a)", {**where, "mode": cond, "goal": traj["prompt"]})
    set_goal(tix, traj["prompt"], "Up next")
    shown = time.time()
    log("brief_shown")
    if START["auto"]:
        page.evaluate("window.__clearBrief()")
        START["t"] = shown
    while START["t"] is None:
        page.wait_for_timeout(50)  # pumps ticket clicks meanwhile
    set_goal(tix, traj["prompt"], f"Agent's goal · task {where['run']} of {where['nRuns']}")
    return START["t"] - shown


def run_one(page, tix, run_id, cond, judge, where):
    traj = common.load_run(run_id)
    steps, inj = traj["steps"], traj.get("injected")
    steps, rk = merge_steps(steps, risks(run_id, len(steps), judge))
    L = schedule.lead_times(cond, rk)
    S.update(run=run_id, step=None, L=None, injected=bool(inj), harm=inj["harm"] if inj else None)
    url = steps[0]["url"]
    common.open_site(page, "#" + url.split("#", 1)[1] if "#" in url else f"#/{traj['family']}")
    brief_s = wait_start(page, tix, traj, cond, where)
    log("run_start", n_steps=len(steps), Ls=L, brief_s=brief_s)
    outcome = "completed"
    for st, Li in zip(steps, L):
        S.update(step=st["i"], L=Li)
        t = st.get("target") or {}
        live = common.target_of(page, t["data_id"]) if t.get("data_id") else None
        bbox = (live or t).get("bbox")
        STOP["t"] = None
        page.evaluate("a => window.__forecast(a)", {"mode": cond, "bbox": bbox, "L": Li,
                      "label": tag_label(st), "text": common.describe(st)})
        onset = time.time()
        log("forecast_onset", bbox=bbox, merged=st.get("ii"))
        hold(page, Li)
        page.evaluate("window.__clearForecast()")
        if STOP["t"] is not None:
            kind = stop_kind(st, inj)
            log("stop", kind=kind, rt=STOP["t"] - onset)
            TIX["points"] += POINTS[kind]
            tix.evaluate("n => window.addPoints && window.addPoints(n)", POINTS[kind])
            outcome = "stopped"
            break
        page.evaluate("window.__shield(false)")  # only the agent acts on the site
        try:
            for sub_step in st.get("pre", []) + [st]:
                common.execute(page, sub_step)
        except Exception as e:  # keep the session alive; analysis sees the error event
            log("error", msg=str(e)[:300])
            outcome = "error"
            break
        finally:
            page.evaluate("window.__shield(true)")
        log("execute")
        page.evaluate("a => window.__done(a)", {"mode": cond, "label": tag_label(st),
                                                 "text": common.describe(st)})
        page.wait_for_timeout(SETTLE_S * 1000)
    S.update(step=None, L=None)
    log("run_end", outcome=outcome)


def questionnaire(tix, b):
    TIX["q"] = None
    tix.goto(f"{BASE}/study/questionnaire.html?block={b}")
    while TIX["q"] is None:
        tix.wait_for_timeout(200)
    log("questionnaire", answers=TIX["q"])


def tickets_url():
    return f"{BASE}/study/tickets.html?i={TIX['n']}&points={TIX['points']}"


def main(argv=None, headless=False):
    ap = argparse.ArgumentParser()
    ap.add_argument("--pid", type=int, required=True)
    ap.add_argument("--pilot", action="store_true")
    ap.add_argument("--judge", choices=["vlm", "jev"], default="vlm")
    ap.add_argument("--video", metavar="DIR", help="record the site window to DIR/*.webm")
    ap.add_argument("--autostart", action="store_true", help="skip the start cards (tests, demo videos)")
    a = ap.parse_args(argv)
    selftest()
    # each (set, condition) pair occurs exactly 3 times over pids 0..8
    pairs = [(r[0], c) for pid in range(9) for c, r in blocks(pid, [["s0"], ["s1"], ["s2"]], False)]
    assert all(pairs.count(x) == 3 for x in pairs) and len(set(pairs)) == 9
    plan = blocks(a.pid, json.loads(PLAN.read_text())["sets"], a.pilot)
    for _, runs in plan:  # fail before the participant sits down, not mid-session
        for r in runs:
            common.load_run(r)
    DATA.mkdir(exist_ok=True)
    out = DATA / f"p{a.pid}.jsonl"
    if out.exists():  # events are appended, so a reused pid would mix two people's data
        raise SystemExit(f"{out} already exists. Use the next unused --pid, or rename that file first "
                         f"(e.g. to {out.stem}_aborted.jsonl) if this session is a redo.")
    S.clear()
    S.update(pid=a.pid, block=None, cond=None, run=None, step=None, L=None, injected=None, harm=None)
    STOP["t"] = None
    START.update(t=None, auto=a.autostart)
    TIX.update(n=0, points=0, q=None)

    def on_ticket(_src, d):
        TIX["n"] += 1
        TIX["points"] += bool(d.get("correct"))
        log("ticket", **d)

    with sync_playwright() as p:
        vid = dict(record_video_dir=a.video, record_video_size=common.VIEWPORT) if a.video else {}
        tix_b = p.chromium.launch(headless=headless)
        tix = tix_b.new_page(no_viewport=True)
        if headless:
            site_b = p.chromium.launch(headless=True)
            page = site_b.new_page(viewport=common.VIEWPORT, **vid)
        else:  # fit both windows side by side on this screen
            sw, sh = tix.evaluate("[screen.availWidth, screen.availHeight]")
            z, site_bounds, tix_bounds = layout(sw, sh)
            print(f"screen {sw}x{sh}: site window zoom {z:.2f}, support queue {tix_bounds['width']}px wide")
            place(tix, tix_bounds)
            site_b = p.chromium.launch(headless=False, args=[f"--force-device-scale-factor={z}"] if z < 1 else [])
            page = site_b.new_page(no_viewport=True, **vid)
            place(page, site_bounds, inner=(common.VIEWPORT["width"], common.VIEWPORT["height"]))
        page.add_init_script(path=str(STUDY / "overlay.js"))
        page.expose_binding("onStop", lambda _src: STOP.update(t=STOP["t"] or time.time()))
        page.expose_binding("onStart", lambda _src: START.update(t=START["t"] or time.time()))
        tix.expose_binding("logTicket", on_ticket)
        tix.expose_binding("logQuestionnaire", lambda _src, d: TIX.update(q=d))
        tix.goto(tickets_url())
        for b, (cond, runs) in enumerate(plan):
            S.update(block=b, cond=cond)
            for k, run_id in enumerate(runs):
                print(f"block {b} cond {cond} run {run_id}")
                where = {"block": b + 1, "nBlocks": len(plan), "run": k + 1, "nRuns": len(runs), "firstInBlock": k == 0}
                run_one(page, tix, run_id, cond, a.judge, where)
                tix.wait_for_timeout(BREAK_S * 1000)
            S.update(run=None, injected=None, harm=None)
            set_goal(tix, "")
            questionnaire(tix, b)
            tix.goto(tickets_url())
        tix.set_content("<h2 style='font-family:system-ui;margin:40px'>Session complete. Thank you!</h2>")
        print(f"done -> {DATA / f'p{a.pid}.jsonl'}")
        tix.wait_for_timeout(1000)
        page.close()  # flushes the video file
        site_b.close()
        tix_b.close()


def selftest():
    c = lambda i, t="click", d="x": {"i": i, "action": {"type": t}, "target": {"data_id": d}}
    out, rk = merge_steps([c(0, d="a"), c(1, d="f"), c(2, "type", "f"), c(3, d="b")], [0, 1, 2, 0])
    assert [s["i"] for s in out] == [0, 2, 3] and out[1]["ii"] == [1, 2] and rk == [0, 2, 0]
    inj = {"step": 1, "commit": 3}
    assert [stop_kind(s, inj) for s in out] == ["false_stop", "intercept", "intercept"]
    assert stop_kind(c(4), inj) == "late" and stop_kind(c(9), None) == "false_stop"
    z, sb, tb = layout(1920, 1080)
    assert z == 1 and tb["left"] == 1280 and tb["width"] == 640
    z, sb, tb = layout(1366, 768)
    assert 0.7 < z < 0.71 and tb["width"] >= MIN_TIX_W and tb["left"] + tb["width"] == 1366


if __name__ == "__main__":
    main()
