"""End-to-end test of picking up where you left off in the web study, against the live Supabase project.

    .venv/bin/python test_web_resume.py

Uses the test number 999 and DELETES its session first (as web/supabase.sql describes), then serves web/ locally
and plays a session in headless Chromium at 8x speed:
  device A: start, press Stop on the first task, tag tickets, reload in the middle of task 3;
            Continue: task 3 restarts (marked restarted), points carry over; play until block 2 has started;
  device B: fresh browser storage, same link: Continue, play to the end;
  then reopening the link says "already finished", and the server data is checked (no seq collisions, every
  task ended once, one questionnaire per block). Needs SUPABASE_URL and SUPABASE_SERVICE_KEY in .env.
"""
import functools
import http.server
import json
import os
import socketserver
import sys
import threading
import time
import urllib.request

from playwright.sync_api import sync_playwright

import common  # loads .env

PID = 999
SB, KEY = os.environ["SUPABASE_URL"].rstrip("/"), os.environ["SUPABASE_SERVICE_KEY"]
PLAN = json.loads((common.ROOT / "web/plan.json").read_text())[str(PID)]
POINTS = json.loads((common.ROOT / "web/config.js").read_text().split("=", 1)[1].rstrip().rstrip(";"))["points"]
ORDER = [r for _, runs in PLAN for r in runs]


def rest(path, method="GET"):
    req = urllib.request.Request(f"{SB}/rest/v1/{path}", method=method,
                                 headers={"apikey": KEY, "Prefer": "return=representation"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def server_events():
    s = rest(f"sessions?select=sid,finished_at,resumes&pid=eq.{PID}")
    if not s:
        return None, []
    ev = rest(f"events?select=seq,payload&sid=eq.{s[0]['sid']}&order=seq&limit=5000")
    return s[0], [{**e["payload"], "_seq": e["seq"]} for e in ev]


def reset_test_session():
    for s in rest(f"sessions?select=sid&pid=eq.{PID}"):
        rest(f"events?sid=eq.{s['sid']}&select=seq", "DELETE")
    rest(f"sessions?pid=eq.{PID}&select=pid", "DELETE")


failed = []


def check(ok, msg):
    print(("PASS " if ok else "FAIL ") + msg)
    if not ok:
        failed.append(msg)


STATE = """() => {
  const ov = document.querySelector('legible-overlay')?.shadowRoot;
  return {brief: !!ov && ov.getElementById('brief').classList.contains('on'),
          modal: !document.getElementById('modal').hidden,
          msg: document.getElementById('msg').hidden ? null : document.getElementById('msg-h').textContent,
          ev: window.__studyTest.events().map(e => ({type: e.type, run: e.run, seq: e.seq,
                                                     restarted: e.restarted || false}))};
}"""


def answer_questionnaire(page):
    fl = page.frame_locator("#q")
    fl.locator("#f button[type=submit]").wait_for()
    fl.locator("input[type=range]").evaluate_all(
        "rs => rs.forEach(r => { r.value = 60; r.dispatchEvent(new Event('input', {bubbles: true})); })")
    for k in ["legible", "time_ok", "confident", "distracted", "trust"]:
        fl.locator(f'input[name="{k}"][value="5"]').check()
    fl.locator("#f button[type=submit]").click()


def drive(page, until, stop_first=False, timeout=400):
    """Play on (Start each task, tag one ticket per task, answer questionnaires) until until(state)."""
    t0, stopped, tagged = time.time(), not stop_first, set()
    while time.time() - t0 < timeout:
        st = page.evaluate(STATE)
        if until(st):
            return st
        if st["modal"]:
            answer_questionnaire(page)
        elif st["brief"]:
            page.locator("#start").click()
        elif not stopped and any(e["type"] == "forecast_onset" for e in st["ev"]):
            page.evaluate("window.onStop()")
            stopped = True
        elif (n := sum(e["type"] == "run_start" for e in st["ev"])) and n not in tagged:
            tagged.add(n)  # one ticket per task, while it plays (the start card covers the queue)
            try:
                page.frame_locator("#side").locator("#tags button").first.click(timeout=2000)
            except Exception:
                pass  # a start card or questionnaire came up meanwhile
        time.sleep(0.1)
    raise TimeoutError("the session did not reach the expected point")


def expected_points():
    _, ev = server_events()
    return (sum(bool(e.get("correct")) for e in ev if e["type"] == "ticket")
            + sum(POINTS[e["kind"]] for e in ev if e["type"] == "stop"))


def open_link(browser, url):
    ctx = browser.new_context(viewport={"width": 1280, "height": 800})  # new context = fresh storage (device)
    ctx.add_init_script("window.__STUDY_SPEED = 8")
    page = ctx.new_page()
    page.on("dialog", lambda d: d.accept())  # beforeunload "leave this page?"
    page.on("pageerror", lambda e: failed.append(f"page error: {e}") or print("PAGE ERROR", e))
    page.goto(url)
    page.locator("#intro:visible, #msg:visible").first.wait_for()
    return ctx, page


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def main():
    reset_test_session()
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=common.ROOT / "web"))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://localhost:{srv.server_address[1]}/?p={PID}"
    third, first_b2 = ORDER[2], PLAN[1][1][0]

    with sync_playwright() as p:
        browser = p.chromium.launch()

        ctx, page = open_link(browser, url)  # device A
        check(page.locator("#go").inner_text() == "Start" and page.locator("#welcome").is_hidden(),
              "a fresh link shows Start")
        page.locator("#go").click()
        drive(page, lambda st: sum(e["type"] == "run_end" for e in st["ev"]) == 2
              and sum(e["type"] == "forecast_onset" and e["run"] == third for e in st["ev"]) >= 2, stop_first=True)
        page.reload()
        page.locator("#intro").wait_for(state="visible")
        page.wait_for_function("document.getElementById('go').textContent === 'Continue'", timeout=10000)
        check(True, "after a reload the button says Continue")
        welcome = page.locator("#welcome").inner_text()
        check(f"2 of {len(ORDER)}" in welcome, f"welcome text: {welcome!r}")
        page.locator("#go").click()
        st = drive(page, lambda st: any(e["type"] == "run_start" for e in st["ev"]))
        rs = next(e for e in st["ev"] if e["type"] == "run_start")
        check(rs["run"] == third and rs["restarted"], f"the interrupted task ({third}) starts over, marked restarted")
        check(all(e["seq"] >= common.SEG for e in st["ev"]), f"the resumed page numbers its events from {common.SEG}")
        shown = int(page.frame_locator("#side").locator("#points").inner_text())
        check(shown == expected_points(), f"points carry over: queue shows {shown}, server has {expected_points()}")
        drive(page, lambda st: any(e["type"] == "forecast_onset" and e["run"] == first_b2 for e in st["ev"]))
        ctx.close()  # tab closed mid-task

        ctx, page = open_link(browser, url)  # device B
        page.wait_for_function("document.getElementById('go').textContent === 'Continue'", timeout=10000)
        check(True, f"another device offers Continue too: {page.locator('#welcome').inner_text()!r}")
        page.locator("#go").click()
        st = drive(page, lambda st: st["msg"] not in (None, "Saving your results…"))
        check(st["msg"] == "All done. Thank you!", f"final screen: {st['msg']!r} / {page.locator('#msg-p').inner_text()!r}")
        ctx.close()

        ctx, page = open_link(browser, url)
        check(page.locator("#msg-h").inner_text() == "You have already finished", "reopening after the end: already finished")
        browser.close()

    s, ev = server_events()
    print(f"     server: {len(ev)} events, resume counter {s['resumes']}")
    check(bool(s["finished_at"]), "the session is finished on the server")
    seqs = [e["_seq"] for e in ev]
    segs = sorted({q // common.SEG for q in seqs})
    check(len(seqs) == len(set(seqs)), "no seq used twice")
    check(len(segs) == 3 and segs[0] == 0, f"three page loads wrote events, segments {segs}")
    check({e["run"] for e in ev if e["type"] == "run_end"} == set(ORDER), "every task in the plan reached its end")
    twice = [r for r in ORDER if sum(e["type"] == "run_end" and e["run"] == r for e in ev) != 1]
    check(not twice, f"each task ended exactly once {twice or ''}")
    q = [e["block"] for e in ev if e["type"] == "questionnaire"]
    check(sorted(q) == [0, 1, 2], f"one questionnaire per block: {q}")
    check(sum(e["type"] == "resume" for e in ev) == 2, "two resume events")
    if failed:
        sys.exit(f"{len(failed)} check(s) failed")
    print("all checks passed")


if __name__ == "__main__":
    main()
