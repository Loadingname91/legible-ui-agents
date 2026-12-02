"""Download web-study sessions from Supabase (web/supabase.sql) into data/:
p<pid>.jsonl for finished sessions, p<pid>_partial.jsonl for unfinished ones, one event per line in seq order.
Existing files are never overwritten. Needs SUPABASE_URL and SUPABASE_SERVICE_KEY (in .env).

  python fetch_sessions.py            all sessions
  python fetch_sessions.py --pid 3    one session
"""
import argparse
import json
import os
import sys
import urllib.request

import common  # loads .env

DATA = common.ROOT / "data"
PAGE = 1000


def get(path):
    url, key = os.environ.get("SUPABASE_URL"), os.environ.get("SUPABASE_SERVICE_KEY")
    if not url or not key:
        sys.exit("set SUPABASE_URL and SUPABASE_SERVICE_KEY in .env (the secret key: Supabase > Project Settings > API Keys)")
    headers = {"apikey": key}
    if key.startswith("eyJ"):  # legacy service_role JWT; new sb_secret_ keys go in apikey only
        headers["Authorization"] = f"Bearer {key}"
    req = urllib.request.Request(f"{url.rstrip('/')}/rest/v1/{path}", headers=headers)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def get_all(path):
    """Page through with limit/offset until an empty page (the server may cap a page below PAGE)."""
    rows = []
    while page := get(f"{path}&limit={PAGE}&offset={len(rows)}"):
        rows += page
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pid", type=int)
    a = ap.parse_args()
    sessions = get_all("sessions?select=*&order=pid" + (f"&pid=eq.{a.pid}" if a.pid is not None else ""))
    if not sessions:
        print("no sessions" + (f" for pid {a.pid}" if a.pid is not None else ""))
    DATA.mkdir(exist_ok=True)
    for s in sessions:
        if s["pid"] == 999 and a.pid != 999:  # test sessions: only on request, so they never reach analyze.py study
            print("p999: skipped (test session; use --pid 999 to fetch it)")
            continue
        out = DATA / (f"p{s['pid']}.jsonl" if s["finished_at"] else f"p{s['pid']}_partial.jsonl")
        if out.exists():
            print(f"p{s['pid']}: skipped, {out} already exists")
            continue
        ev = get_all(f"events?select=seq,payload&sid=eq.{s['sid']}&order=seq")
        out.write_text("".join(json.dumps(e["payload"]) + "\n" for e in ev))
        last = {}  # segment (page load) -> its highest seq; each numbers its events from segment * SEG
        for e in ev:
            last[e["seq"] // common.SEG] = e["seq"]
        gaps = sum(q % common.SEG + 1 for q in last.values()) - len(ev)
        print(f"p{s['pid']}: {len(ev)} events, started {s['started_at']}, "
              f"{'finished ' + s['finished_at'] if s['finished_at'] else 'NOT finished'}"
              f"{f', came back {len(last) - 1}x' if len(last) > 1 else ''}"
              f"{f', {gaps} missing seq' if gaps else ''} -> {out}")


if __name__ == "__main__":
    main()
