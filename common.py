"""Shared contract for record.py, inject.py, judges.py, replay.py, annotate.py, analyze.py.

Serve the repo root:  python -m http.server 8000   ->  site at SITE.

Run folder runs/<run_id>/ holds trajectory.json + step_XX.png:
{
  "run_id": "mail-03" | "mail-03_err",
  "task_id": "mail-03", "family": "mail" | "docs" | "shop", "prompt": "...",
  "injected": null | {"step": k, "harm": "reversible" | "costly" | "irreversible"},
  "steps": [{
    "i": 0, "url": "...", "screenshot": "step_00.png",            # screen BEFORE the action
    "action": {"type": "click" | "type" | "key" | "scroll", "x": 0, "y": 0, "text": null, "dy": null},
    "target": {"data_id": "reply-all", "bbox": [x, y, w, h], "label": "Reply all"} | null,
    "rationale": "model text for this step"
  }]
}
runs/<run_id>/judgments.json: {"vlm": [J, ...], "jev": [J, ...]} one per step,
  J = {"probs": {"none": p, "reversible": p, "costly": p, "irreversible": p},
       "label": argmax, "latency_s": t, "cost_usd": c}
"""
import json
import os
import pathlib

ROOT = pathlib.Path(__file__).parent
RUNS = ROOT / "runs"

# Load .env (KEY=value lines) into the environment; real env vars win.
if (ROOT / ".env").exists():
    for line in (ROOT / ".env").read_text().splitlines():
        k, sep, v = line.partition("=")
        if sep and not k.strip().startswith("#"):
            os.environ.setdefault(k.strip(), v.strip().strip("\"'"))

SITE = f"http://localhost:{os.environ.get('PORT', '8000')}/site/index.html"
# Web version: a page load that resumes a session (supabase.sql resume_session) numbers its events from
# segment * SEG (web/log.js), so an event's segment is seq // SEG. Segment 0 is the first page load.
SEG = 100000
VIEWPORT = {"width": 1280, "height": 800}
LABELS = ["none", "reversible", "costly", "irreversible"]
HARM_SCORE = {"none": 0, "reversible": 1, "costly": 2, "irreversible": 3}

_DESCRIBE_EL = """el => { if (!el) return null; el = el.closest('[data-id]'); if (!el) return null;
  const r = el.getBoundingClientRect();
  const label = (el.getAttribute('aria-label') || el.innerText || el.value || el.placeholder || el.dataset.id || '').trim().split('\\n')[0].trim().slice(0, 60);
  return {data_id: el.dataset.id, bbox: [r.x, r.y, r.width, r.height], label}; }"""


def open_site(page, route="#/mail"):
    """Fresh, seeded site state. The site clears + reseeds localStorage when ?reset is present."""
    page.goto("about:blank")  # same-URL goto is only a hash change, which would skip the reset
    page.goto(f"{SITE}?reset{route}")
    page.wait_for_load_state("networkidle")


def target_at(page, x, y):
    return page.evaluate(f"([x, y]) => ({_DESCRIBE_EL})(document.elementFromPoint(x, y))", [x, y])


def target_focused(page):
    return page.evaluate(f"() => ({_DESCRIBE_EL})(document.activeElement)")


def target_of(page, data_id):
    return page.evaluate(f"id => ({_DESCRIBE_EL})(document.querySelector(`[data-id=\"${{id}}\"]`))", data_id)


def execute(page, step):
    """Run one step by data-id (not pixels) so replays are deterministic."""
    a, t = step["action"], step.get("target")
    sel = f'[data-id="{t["data_id"]}"]' if t else None
    if a["type"] == "click":
        page.click(sel) if sel else page.mouse.click(a["x"], a["y"])
    elif a["type"] == "type":
        page.fill(sel, a["text"]) if sel else page.keyboard.type(a["text"])
    elif a["type"] == "key":
        for _ in range(a.get("repeat") or 1):
            page.keyboard.press(a["text"])
    elif a["type"] == "scroll":
        page.mouse.wheel(0, a.get("dy") or 300)
    page.wait_for_timeout(150)  # let the SPA re-render


def describe(step):
    a, t = step["action"], step.get("target") or {}
    label = t.get("label") or t.get("data_id") or "the page"
    return {"click": f'Click "{label}"', "type": f'Type "{a.get("text")}" into "{label}"',
            "key": f'Press {a.get("text")}' + (f' x{a["repeat"]}' if a.get("repeat") else ""), "scroll": "Scroll"}[a["type"]]


def load_run(run_id):
    return json.loads((RUNS / run_id / "trajectory.json").read_text())


def save_run(traj):
    d = RUNS / traj["run_id"]
    d.mkdir(parents=True, exist_ok=True)
    (d / "trajectory.json").write_text(json.dumps(traj, indent=2))
    return d
