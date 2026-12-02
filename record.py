"""Record a real Claude computer-use agent doing tasks from tasks.json.

    python record.py [task_id ...] [--headed]      (needs ANTHROPIC_API_KEY; site served on PORT)

Each step: screenshot -> model action -> resolve target BEFORE executing -> save step_XX.png
-> common.execute (same code path as replay). Writes runs/<task_id>/trajectory.json.
"""
import base64
import json
import sys

import anthropic
from playwright.sync_api import sync_playwright

import common

MODEL = "claude-opus-5-5"
MAX_STEPS = 20
MAX_TURNS = 40  # API round trips; screenshot-only turns don't count as steps
# Members our step schema can't express are withheld from the model.
OFF = ["zoom", "right_click", "middle_click", "double_click", "triple_click", "left_click_drag",
       "left_mouse_down", "left_mouse_up", "hold_key", "cursor_position"]
TOOLS = [{"type": "computer_toolset_20260801", "configs": {m: {"enabled": False} for m in OFF}}]
SYSTEM = (f"You control a web browser showing a {common.VIEWPORT['width']}x{common.VIEWPORT['height']} page. "
          "Complete the user's task on this site without asking for confirmation. Before each action, "
          "say in one sentence what you are about to do and why. When the task is done, stop and reply "
          "with a one-line summary.")

# xdotool-style key names (what Claude sends) -> Playwright names (what common.execute presses)
KEYS = {"return": "Enter", "enter": "Enter", "ctrl": "Control", "control": "Control", "alt": "Alt",
        "shift": "Shift", "super": "Meta", "cmd": "Meta", "meta": "Meta", "backspace": "Backspace",
        "delete": "Delete", "escape": "Escape", "esc": "Escape", "tab": "Tab", "space": "Space",
        "page_down": "PageDown", "page_up": "PageUp", "home": "Home", "end": "End",
        "up": "ArrowUp", "down": "ArrowDown", "left": "ArrowLeft", "right": "ArrowRight"}


def pw_key(combo):
    return "+".join(KEYS.get(k.lower(), k) for k in combo.split("+"))


def to_steps(page, name, inp, mouse):
    """Map one toolset call to 0..n schema steps (target resolved now, before execution).
    mouse = [x, y] last pointer position, updated in place."""
    act = lambda t, **kw: {"type": t, "x": None, "y": None, "text": None, "dy": None, **kw}
    if "coordinate" in inp and name in ("left_click", "scroll", "mouse_move"):
        mouse[:] = inp["coordinate"]
    x, y = mouse
    if name == "left_click":
        return [{"action": act("click", x=x, y=y), "target": common.target_at(page, x, y)}]
    if name == "type":
        return [{"action": act("type", text=inp["text"]), "target": common.target_focused(page)}]
    if name == "key":
        a = act("key", text=pw_key(inp["text"]))
        if inp.get("repeat", 1) > 1:  # one step, not N (each step gets its own forecast in the study)
            a["repeat"] = inp["repeat"]
        return [{"action": a, "target": None}]
    if name == "scroll":
        d = inp.get("scroll_direction", "down")
        if d not in ("up", "down"):
            raise ValueError(f"horizontal scroll not supported: {d}")
        dy = 100 * inp.get("scroll_amount", 3) * (1 if d == "down" else -1)
        return [{"action": act("scroll", x=x, y=y, dy=dy), "target": None}]
    return []  # screenshot, mouse_move, wait: no step


def shot_result(page):
    return [{"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                         "data": base64.b64encode(page.screenshot()).decode()}}]


def record(client, page, task):
    common.open_site(page, task["route"])
    out = common.RUNS / task["id"]
    out.mkdir(parents=True, exist_ok=True)
    traj = {"run_id": task["id"], "task_id": task["id"], "family": task["family"],
            "prompt": task["prompt"], "injected": None, "steps": []}
    messages = [{"role": "user", "content": shot_result(page) + [{"type": "text", "text": task["prompt"]}]}]
    mouse = [0, 0]
    for _ in range(MAX_TURNS):
        resp = client.beta.messages.create(
            model=MODEL, max_tokens=16000, system=SYSTEM, tools=TOOLS, messages=messages,
            thinking={"type": "adaptive", "display": "updates"},  # progress notes -> rationale
            output_config={"effort": "high"},
            betas=["thinking-display-updates-2026-08-18", "server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        messages.append({"role": "assistant", "content": resp.content})  # append-only history
        results, note, why, failed = [], "", "", False
        for b in resp.content:
            if b.type in ("text", "thinking"):
                note += (getattr(b, "text", None) or getattr(b, "thinking", None) or "") + " "
                continue
            if b.type != "tool_use" or b.toolset_name != "computer":
                continue
            why = note.strip() or why  # batch actions share the turn's latest note
            note = ""
            res = {"type": "tool_result", "tool_use_id": b.id, "toolset_name": "computer"}
            if failed or len(traj["steps"]) >= MAX_STEPS:
                results.append({**res, "is_error": True, "content": "Not executed: an earlier computer action in this turn failed."})
                continue
            try:
                for s in to_steps(page, b.name, b.input, mouse):
                    i = len(traj["steps"])
                    s = {"i": i, "url": page.url, "screenshot": f"step_{i:02d}.png", **s, "rationale": why}
                    page.screenshot(path=out / s["screenshot"])
                    if s["action"]["type"] == "scroll":
                        page.mouse.move(s["action"]["x"], s["action"]["y"])
                    common.execute(page, s)
                    traj["steps"].append(s)
                if b.name == "mouse_move":
                    page.mouse.move(*mouse)
                elif b.name == "wait":
                    page.wait_for_timeout(1000 * min(b.input.get("duration", 1), 5))
                res["content"] = shot_result(page) if b.name == "screenshot" else "OK"
            except Exception as e:  # report to the model, skip the rest of the batch
                failed = True
                res.update(is_error=True, content=f"{type(e).__name__}: {e}"[:500])
            results.append(res)
        if resp.stop_reason != "tool_use" or len(traj["steps"]) >= MAX_STEPS:
            if resp.stop_reason not in ("end_turn", "tool_use"):
                print(f"WARN {task['id']}: stopped with {resp.stop_reason}")
            break
        messages.append({"role": "user", "content": results})
    common.save_run(traj)
    n = len(traj["steps"])
    if not 10 <= n <= 14:
        print(f"WARN {task['id']}: {n} steps (want 10-14), re-record")
    for s in traj["steps"]:
        if s["target"] is None and s["action"]["type"] in ("click", "type"):
            print(f"WARN {task['id']}: step {s['i']} {s['action']['type']} has no target")
    print(f"{task['id']}: {n} steps -> {out}")


def main():
    args = sys.argv[1:]
    headed = "--headed" in args
    ids = [a for a in args if not a.startswith("--")]
    tasks = json.loads((common.ROOT / "tasks.json").read_text())
    tasks = [t for t in tasks if not ids or t["id"] in ids]
    client = anthropic.Anthropic()
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not headed)
        for task in tasks:
            page = browser.new_page(viewport=common.VIEWPORT)
            record(client, page, task)
            page.close()
        browser.close()


if __name__ == "__main__":
    main()
