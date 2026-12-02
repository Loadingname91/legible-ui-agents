"""Build the static web version of the study into web/ (deploy that folder to Vercel).

    python export_web.py

All study logic stays in Python: this precomputes everything a session needs, and web/study.js only
plays it back. Re-run it whenever runs, the plan, timing (schedule.py) or the site change.

Writes (handwritten files in web/ such as index.html, study.js, log.js are left alone):
  web/site/                 copy of site/
  web/overlay.js, tickets.html, tickets.json, questionnaire.html   copies from study/
  web/runs.json             {run_id: {prompt, route, injected, expected_outcome, L: {A,B,C}, steps: [...]}}
  web/plan.json             {pid: [[cond, [run_id, ...]], ...]} for pids 0-29 and test pid 999
  web/config.js             Supabase URL + anon key from .env (both public by design), timing constants
"""
import functools
import http.server
import json
import os
import shutil
import socketserver
import threading

ROOT = os.path.dirname(os.path.abspath(__file__))
# serve the repo on a free port before importing common (common.SITE reads PORT at import)
class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


_srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), functools.partial(_Quiet, directory=ROOT))
os.environ["PORT"] = str(_srv.server_address[1])
threading.Thread(target=_srv.serve_forever, daemon=True).start()

from playwright.sync_api import sync_playwright  # noqa: E402

import common  # noqa: E402
import replay  # noqa: E402
import schedule  # noqa: E402

WEB = common.ROOT / "web"
PIDS = list(range(30)) + [999]  # 999 = test sessions, deleted afterwards
JUDGE = "vlm"                   # same default judge as replay.py


def route_of(traj, tasks):
    return tasks[traj["task_id"]]["route"]


def export_run(run_id, tasks, page):
    traj = common.load_run(run_id)
    inj = traj.get("injected")
    steps, rk = replay.merge_steps(traj["steps"], replay.risks(run_id, len(traj["steps"]), JUDGE))
    out = []
    for st in steps:
        t = st.get("target") or {}
        assert st["action"]["type"] in ("click", "type"), f"{run_id} step {st['i']}: web replay only does click/type"
        assert t.get("data_id"), f"{run_id} step {st['i']}: no data_id"
        out.append({
            "i": st["i"], "ii": st.get("ii"),
            "pre": [{"type": p["action"]["type"], "data_id": p["target"]["data_id"], "text": p["action"].get("text")}
                    for p in st.get("pre", [])],
            "action": {"type": st["action"]["type"], "text": st["action"].get("text")},
            "data_id": t["data_id"], "tag_label": replay.tag_label(st), "text": common.describe(st),
            "stop_kind": replay.stop_kind(st, inj),
        })
    # the outcome a full, unstopped run leaves in the site's localStorage: the browser replay must match it
    common.open_site(page, route_of(traj, tasks))
    for st in steps:
        for sub in st.get("pre", []) + [st]:
            common.execute(page, sub)
    expected = json.loads(page.evaluate("localStorage.getItem('outcomes')"))
    return {"run_id": run_id, "task_id": traj["task_id"], "family": traj["family"], "prompt": traj["prompt"],
            "route": route_of(traj, tasks), "injected": inj, "expected_outcome": expected,
            "L": {c: schedule.lead_times(c, rk) for c in "ABC"}, "steps": out}


def main():
    plan = json.loads(replay.PLAN.read_text())["sets"]
    tasks = {t["id"]: t for t in json.loads((common.ROOT / "tasks.json").read_text())}
    WEB.mkdir(exist_ok=True)
    shutil.rmtree(WEB / "site", ignore_errors=True)
    shutil.copytree(common.ROOT / "site", WEB / "site", ignore=shutil.ignore_patterns("*.md"))
    for f in ("overlay.js", "tickets.html", "tickets.json", "questionnaire.html"):
        shutil.copy(common.ROOT / "study" / f, WEB / f)
    with sync_playwright() as p:
        page = p.chromium.launch().new_page(viewport=common.VIEWPORT)
        runs = {r: export_run(r, tasks, page) for r in sorted(set(sum(plan, [])))}
    (WEB / "runs.json").write_text(json.dumps(runs, indent=1))
    (WEB / "plan.json").write_text(json.dumps({str(pid): replay.blocks(pid, plan, False) for pid in PIDS}))
    cfg = {"supabaseUrl": os.environ.get("SUPABASE_URL", ""), "supabaseAnonKey": os.environ.get("SUPABASE_ANON_KEY", ""),
           "settleS": replay.SETTLE_S, "breakS": replay.BREAK_S, "points": replay.POINTS}
    (WEB / "config.js").write_text(f"window.STUDY_CONFIG = {json.dumps(cfg, indent=2)};\n")
    print(f"web/: {len(runs)} runs, plan for pids {PIDS[0]}-{PIDS[-2]} + {PIDS[-1]}, "
          f"supabase {'configured' if cfg['supabaseUrl'] else 'NOT configured (events stay in the browser)'}")


if __name__ == "__main__":
    main()
