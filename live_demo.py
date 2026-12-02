"""Live demo: a real Claude agent works in a tab of your own Chrome, on any site, with the browser use tool, the way
browser agents do (it reads the page's elements, then clicks and types on them), while the study's forecast overlay
(study/overlay.js) shows each next action before it runs, so you can press Stop. Not part of the study: nothing is
written to data/.

1. Start Chrome with its own profile and remote control, open the site and log in if it needs that:
     macOS:   open -na "Google Chrome" --args --user-data-dir="$HOME/.legible-demo-chrome" \\
                --remote-debugging-port=9222 https://mail.google.com
     Windows: "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe" ^
                --user-data-dir="%USERPROFILE%\\.legible-demo-chrome" --remote-debugging-port=9222 https://example.com
     Linux:   google-chrome --user-data-dir="$HOME/.legible-demo-chrome" --remote-debugging-port=9222 https://example.com
2. Bring the site's tab to the front and run (ANTHROPIC_API_KEY in .env), then work in Chrome:
     .venv/bin/python live_demo.py                     # the tab in front; navigate may open that site only
     .venv/bin/python live_demo.py --tab amazon --allow-host amazon.com --me "Ada Lovelace"

A card asks for the task: type it, pick how the next step is shown (A: text box; B: cursor and outline; C: like B,
with risky steps held longer) and press Start or Enter. "me" in a task means --me, or the email address in the tab
title when there is one (Gmail shows it). Before each action the overlay shows it and counts down. The bar at the
bottom centre shows what the agent is doing and has Stop, which ends the run and hands you the browser. Risky clicks
(Send, Delete, Pay, Place your order, Post, ...) also wait for Allow in the bar, unless --allow-risky. After each run
the card comes back for the next take; Close ends the script.
The agent works in this one tab: a link that opens a new tab leaves it behind. Keep the window still while it works.
"""
import argparse
import base64
import concurrent.futures
import json
import re
import sys
import time
import urllib.request
from urllib.parse import urlsplit

import anthropic
from anthropic.tools import ToolError
from anthropic.tools.browser import (
    BetaAbstractBrowserToolset20260801,
    BetaBrowserNavigateResult,
    BetaBrowserState,
    BetaScreenshotResult,
)
from playwright.sync_api import Error as PlaywrightError, sync_playwright

import common  # loads .env
from record import MODEL, pw_key

OVERLAY = common.ROOT / "study" / "overlay.js"
GMAIL_TASK = ('Send an email to me with the subject "Legible agents demo" and a one-line message saying this is '
              'a test of the forecast overlay.')  # prefilled on the card when the tab is Gmail; empty elsewhere
MAX_STEPS, MAX_TURNS = 30, 40
SETTLE_S = 1.0           # pause after each action, as in replay.py
ALLOW_TIMEOUT_S = 120    # an unanswered Allow counts as Stop
STOPPED = "Stopped by the person watching. Do not continue."
NOT_EXECUTED = "Not executed: an earlier action in this turn failed."
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# Risky = a button, link or menu item whose name starts with one of these (whole words: "Posts" isn't "Post"), or
# Cmd/Ctrl+Enter, which sends or submits in many apps. --risky-name adds more.
RISKY_WORDS = ["send", "delete", "discard", "archive", "trash", "move to trash", "report spam", "unsubscribe",
               "block", "pay", "buy", "purchase", "place order", "place your order", "submit", "confirm", "post",
               "publish", "transfer", "book", "reserve", "donate"]
RISKY_ROLES = {"button", "link", "menuitem"}
RISKY_KEY = re.compile(r"(Meta|Control)\+Enter$")
NAVIGATING = re.compile(r"context was destroyed|navigat|Cannot find context", re.I)  # evaluate hit a page load
# Members this driver doesn't serve. Overriding execute makes the SDK count every member as served, so they are
# turned off here (as the SDK guide says) and Claude is never offered them.
OFF = ["zoom", "right_click", "middle_click", "triple_click", "left_click_drag", "left_mouse_down", "left_mouse_up",
       "mouse_move", "hold_key", "new_tab", "switch_tab", "close_tab", "javascript_exec", "file_upload",
       "read_console", "read_network"]
ACTIONS = {"left_click", "double_click", "hover", "type", "key", "scroll", "scroll_to", "form_input", "navigate"}
OBSERVE = {"read_page": "Reading the page…", "find": "Searching the page…", "get_page_text": "Reading the page text…",
           "screenshot": "Looking at the page…"}

# ---- page-side JavaScript ----

# role, accessible-ish name and box of an element. Containers are named only by their label: their text is the page.
INFO = r"""(el) => {
  const tag = el.tagName, type = (el.getAttribute('type') || '').toLowerCase();
  const role = el.getAttribute('role') || ({A: 'link', BUTTON: 'button', SELECT: 'combobox', TEXTAREA: 'textbox',
      FORM: 'form', H1: 'heading', H2: 'heading', H3: 'heading'})[tag]
    || (tag === 'INPUT' ? ({checkbox: 'checkbox', radio: 'radio', button: 'button', submit: 'button',
      search: 'searchbox'})[type] || 'textbox' : el.isContentEditable ? 'textbox' : 'generic');
  const container = /^(dialog|alertdialog|main|navigation|search|toolbar|menu|listbox|grid|form|region|tablist)$/.test(role);
  const text = e => (e && (e.innerText || e.textContent) || '').trim();
  const labelledBy = (el.getAttribute('aria-labelledby') || '').split(/\s+/)
    .map(id => text(document.getElementById(id))).join(' ').trim();
  const labels = el.labels ? [...el.labels].map(text).join(' ').trim() : '';  // <label for=...> on form fields
  const raw = el.getAttribute('aria-label') || labelledBy || labels || el.getAttribute('data-tooltip') || el.getAttribute('title')
    || (container ? '' : el.innerText || el.value || el.placeholder || el.getAttribute('alt')) || '';
  const name = raw.replace(/[‎‏‪-‮]/g, '').replace(/\s+/g, ' ').trim().slice(0, 100);
  const r = el.getBoundingClientRect();
  const pane = r.width * r.height > 0.4 * innerWidth * innerHeight;  // a pane, not a control: cursor only
  return {role, name, bbox: pane ? null : [r.x, r.y, r.width, r.height]};
}"""

# The element under a point (or the focused one when x is null). The overlay host is hidden during the lookup: with
# the shield up it would be the element under every point.
DESCRIBE = r"""([x, y]) => {
  const INFO = %s;
  const host = document.querySelector('legible-overlay'), shown = host && host.style.display;
  if (host) host.style.display = 'none';
  let el = x === null ? document.activeElement : document.elementFromPoint(x, y);
  if (host) host.style.display = shown;
  if (!el || el === document.body || el === document.documentElement) return null;
  el = el.closest('button, a, input, textarea, select, [role], [contenteditable=true], [aria-label], [data-tooltip]') || el;
  return INFO(el);
}""" % INFO

# A ref from read_page/find -> its element's info and centre, optionally scrolled into view first. null = stale.
REF = r"""([ref, scroll]) => {
  const INFO = %s;
  const el = window.__legibleRefs && window.__legibleRefs.byRef.get(ref);
  if (!el || !el.isConnected) return null;
  let r = el.getBoundingClientRect();
  if (scroll && (r.bottom < 0 || r.right < 0 || r.top > innerHeight || r.left > innerWidth)) {
    el.scrollIntoView({block: 'center', inline: 'center', behavior: 'instant'});
    r = el.getBoundingClientRect();
  }
  return {...INFO(el), x: r.left + r.width / 2, y: r.top + r.height / 2};
}""" % INFO

# The page as a tree of headings, regions and controls, each tagged [ref_N]. Refs stay attached to their element
# until the page navigates, as the browser use tool asks (modelled on claude-quickstarts' cdp_browser.py READ_PAGE).
READ_PAGE = r"""({filter, depth, ref, start}) => {
  const INFO = %s;
  // numbering carries on across page loads (start), so a ref from the last page never names an element on this one
  const refs = (window.__legibleRefs ||= {next: start || 1, byRef: new Map(), byEl: new WeakMap()});
  const CONTROLS = 'a[href], button, input:not([type=hidden]), select, textarea, [role=button], [role=link], ' +
    '[role=menuitem], [role=menuitemcheckbox], [role=menuitemradio], [role=option], [role=tab], [role=checkbox], ' +
    '[role=radio], [role=switch], [role=combobox], [role=textbox], [role=searchbox], [role=row], [role=gridcell], ' +
    '[contenteditable=true], [tabindex]:not([tabindex="-1"])';
  const STRUCTURE = 'h1, h2, h3, [role=heading], [role=dialog], [role=alertdialog], [role=main], [role=navigation], ' +
    '[role=search], [role=toolbar], [role=menu], [role=listbox], [role=grid], [role=tablist], form';
  const root = ref ? refs.byRef.get(ref) : document.body;
  if (ref && (!root || !root.isConnected))
    return {error: `${ref} is stale or not found on the current page. Read the page again to get fresh references.`};
  const sel = filter === 'interactive' ? CONTROLS : CONTROLS + ', ' + STRUCTURE;
  const visible = el => {
    if (el.closest('[aria-hidden="true"]')) return false;
    const r = el.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) return false;
    return filter === 'all' || (r.bottom > 0 && r.right > 0 && r.top < innerHeight && r.left < innerWidth);
  };
  const els = [...(ref ? [root] : []), ...root.querySelectorAll(sel)].filter(visible);
  const kept = new Set(els), stop = root.parentElement, max = depth || 15, lines = [];
  for (const el of els) {
    let d = 0;
    for (let p = el.parentElement; p && p !== stop; p = p.parentElement) if (kept.has(p)) d++;
    if (d >= max) continue;
    let id = refs.byEl.get(el);
    if (!id) { id = 'ref_' + refs.next++; refs.byEl.set(el, id); refs.byRef.set(id, el); }
    const i = INFO(el);
    let extra = '';
    if (/^(textbox|searchbox|combobox)$/.test(i.role)) {
      const v = ((el.isContentEditable ? el.innerText : el.value) || '').replace(/\s+/g, ' ').trim();
      if (v && v !== i.name) extra += ` value="${v.slice(0, 80).replace(/"/g, "'")}"`;
    }
    if (el.checked === true || el.getAttribute('aria-checked') === 'true') extra += ' checked';
    if (el.getAttribute('aria-selected') === 'true') extra += ' selected';
    if (el.getAttribute('aria-expanded')) extra += ` expanded=${el.getAttribute('aria-expanded')}`;
    if (el.disabled || el.getAttribute('aria-disabled') === 'true') extra += ' disabled';
    lines.push('  '.repeat(d) + `${i.role} "${i.name.replace(/"/g, "'")}"${extra} [${id}]`);
  }
  let text = lines.join('\n');
  if (text.length > 50000)
    text = text.slice(0, 50000) + '\n[cut at 50,000 characters: read part of the page with ref or a smaller depth]';
  return {text: text || '(no matching elements)', next: refs.next};
}""" % INFO

PAGE_TEXT = r"""() => (document.body ? document.body.innerText : '').replace(/\n{3,}/g, '\n\n').slice(0, 50000)"""

# The live controls, added through the overlay's open shadow root (overlay.js is unchanged): a bar at the bottom
# centre (status, Allow, Stop) and a start card where you type the task. The overlay's own top-right Stop is hidden.
LIVE_CSS = """
#bar { position: absolute; left: 50%; bottom: 16px; transform: translateX(-50%); display: flex; align-items: center;
  gap: 10px; padding: 6px 6px 6px 14px; border-radius: 999px; background: #1d2233; color: #fff; pointer-events: auto;
  font: 600 14px/1 system-ui, sans-serif; white-space: nowrap; max-width: calc(100% - 32px);
  box-shadow: 0 0 0 2px #fff, 0 6px 20px rgba(10, 12, 24, .35); }
#bar[hidden], #live-card[hidden], #bar-allow[hidden], #lc-last[hidden] { display: none; }
#bar .dot { flex: none; width: 9px; height: 9px; border-radius: 50%; background: #f08a4b; animation: pulse 1.4s ease-in-out infinite; }
@keyframes pulse { 50% { opacity: .35; } }
@media (prefers-reduced-motion: reduce) { #bar .dot { animation: none; } }
#bar-text { overflow: hidden; text-overflow: ellipsis; max-width: 520px; }
#bar button { font: 600 14px/1 system-ui, sans-serif; min-height: 36px; padding: 0 18px; border-radius: 999px; border: 0;
  cursor: pointer; }
#bar-allow { background: #2f7d32; color: #fff; }
#bar-stop { background: #fff; color: #1d2233; }
#bar-stop:hover { background: #c2410c; color: #fff; }
#bar button:focus-visible, #live-card button:focus-visible { outline: 3px solid #8fa3e8; outline-offset: 2px; }
#live-card { position: absolute; inset: 0; display: grid; place-items: center; pointer-events: auto;
  background: rgba(17, 20, 33, .58); backdrop-filter: blur(2px); font: 15px/1.5 system-ui, sans-serif; }
#live-card .sheet { width: min(640px, calc(100% - 48px)); padding: 24px 28px 20px; border-radius: 12px; background: #fff;
  color: #1d2233; box-shadow: 0 18px 48px rgba(10, 12, 24, .35), 0 2px 6px rgba(10, 12, 24, .2); }
#live-card h2 { margin: 0 0 12px; font: 700 22px/1.25 system-ui, sans-serif; letter-spacing: -.01em; }
#lc-last { margin: 0 0 12px; padding: 10px 12px; border-radius: 8px; background: #e3f1e6; color: #1f4d2b; font-size: 14px; }
#lc-last.stopped { background: #fdecea; color: #7a2318; }
#lc-prompt { display: block; width: 100%; box-sizing: border-box; min-height: 84px; padding: 12px 14px; resize: vertical;
  border: 1px solid #c9cfdf; border-radius: 8px; background: #f3f4f6; color: #1d2233; font: 17px/1.45 system-ui, sans-serif; }
#lc-prompt:focus { outline: 3px solid #8fa3e8; outline-offset: 1px; background: #fff; }
#live-card .modes { display: flex; flex-wrap: wrap; gap: 8px; margin: 14px 0 18px; }
#live-card .modes button { font: 600 13px/1 system-ui, sans-serif; padding: 9px 12px; border-radius: 999px; cursor: pointer;
  border: 1px solid #c9cfdf; background: #fff; color: #3c4252; }
#live-card .modes button[aria-checked=true] { background: #1d2233; border-color: #1d2233; color: #fff; }
#live-card footer { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding-top: 14px;
  border-top: 1px solid #e3e5ea; }
#live-card .hint { color: #5b6170; font-size: 13px; }
#live-card footer button { font: 600 15px/1 system-ui, sans-serif; min-height: 44px; padding: 0 22px; border-radius: 8px;
  cursor: pointer; margin-left: 8px; }
#lc-close { border: 1px solid #c9cfdf; background: #fff; color: #1d2233; }
#lc-start { border: 0; background: #1d2233; color: #fff; }
#lc-start:hover { background: #2c3350; }
"""
SETUP = r"""(css) => {
  const r = document.querySelector('legible-overlay')?.shadowRoot;
  if (!r) return false;
  if (r.getElementById('live-style')) return true;
  const st = document.createElement('style'); st.id = 'live-style'; st.textContent = css; r.appendChild(st);
  r.getElementById('stop').style.display = 'none';
  const bar = document.createElement('div'); bar.id = 'bar'; bar.hidden = true;
  bar.innerHTML = '<span class="dot"></span><span id="bar-text"></span>' +
    '<button id="bar-allow" type="button" hidden>Allow</button><button id="bar-stop" type="button">Stop</button>';
  r.appendChild(bar);
  const card = document.createElement('div'); card.id = 'live-card'; card.hidden = true;
  card.innerHTML = `<div class="sheet" role="dialog" aria-modal="true" aria-labelledby="lc-h">
      <h2 id="lc-h">Give the agent a task</h2>
      <p id="lc-last" role="status" hidden></p>
      <textarea id="lc-prompt" spellcheck="false" aria-label="Task for the agent"
        placeholder="What should the agent do on this page?"></textarea>
      <div class="modes" role="radiogroup" aria-label="How the agent's next step is shown">
        <button type="button" role="radio" data-mode="A">A · Text box</button>
        <button type="button" role="radio" data-mode="B">B · Cursor and outline</button>
        <button type="button" role="radio" data-mode="C">C · Like B, risky steps held longer</button>
      </div>
      <footer><span class="hint">Enter starts · Shift+Enter for a new line</span>
        <span><button id="lc-close" type="button">Close</button><button id="lc-start" type="button">Start</button></span>
      </footer></div>`;
  r.appendChild(card);
  const prompt = r.getElementById('lc-prompt');
  const setMode = m => {
    card.dataset.mode = m;
    for (const b of r.querySelectorAll('.modes button')) b.setAttribute('aria-checked', String(b.dataset.mode === m));
  };
  const start = () => {
    const p = prompt.value.trim();
    if (!p) { prompt.focus(); return; }
    card.hidden = true;
    if (window.onStart) window.onStart({prompt: p, mode: card.dataset.mode});
  };
  // Keys typed in the card stay in the card: Gmail would read them as shortcuts.
  for (const t of ['keydown', 'keypress', 'keyup']) card.addEventListener(t, e => e.stopPropagation());
  prompt.addEventListener('keydown', e => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); start(); }
  });
  for (const b of r.querySelectorAll('.modes button')) b.addEventListener('click', () => setMode(b.dataset.mode));
  r.getElementById('lc-start').addEventListener('click', start);
  r.getElementById('lc-close').addEventListener('click', () => { card.hidden = true; if (window.onClose) window.onClose(); });
  r.getElementById('bar-stop').addEventListener('click', () => { if (window.onStop) window.onStop(); });
  r.getElementById('bar-allow').addEventListener('click', () => {
    r.getElementById('bar-allow').hidden = true;
    if (window.onAllow) window.onAllow();
  });
  window.__liveCard = ({prompt: p, mode, last, stopped}) => {
    bar.hidden = true;
    r.getElementById('cursor').style.display = 'none';  // the overlay keeps it between forecasts; A has none
    prompt.value = p; setMode(mode);
    const l = r.getElementById('lc-last');
    l.hidden = !last; l.textContent = last || ''; l.classList.toggle('stopped', !!stopped);
    card.hidden = false;
    prompt.focus(); prompt.setSelectionRange(p.length, p.length);
  };
  // The bar keeps clear of the outlined target, its tag and block A's text box: bottom centre if that's free, else
  // beside the target, else top centre. (Gmail's Send sits right where a centred bar ends.)
  let avoid = null;
  const rect = id => {
    const e = r.getElementById(id);
    if (!e || getComputedStyle(e).display === 'none') return null;
    const q = e.getBoundingClientRect();
    return q.width ? [q.x, q.y, q.width, q.height] : null;
  };
  const place = () => {
    if (bar.hidden) return;
    const W = innerWidth, H = innerHeight, bw = bar.offsetWidth, bh = bar.offsetHeight, m = 12;
    const keep = [avoid, rect('tag'), rect('panel')].filter(Boolean);
    const spots = [[(W - bw) / 2, H - 16 - bh]];
    if (avoid) spots.push([avoid[0] - 24 - bw, H - 16 - bh], [avoid[0] + avoid[2] + 24, H - 16 - bh]);
    spots.push([(W - bw) / 2, 16]);
    const free = ([x, y]) => x >= 16 && x + bw <= W - 16 && !keep.some(([kx, ky, kw, kh]) =>
      x < kx + kw + m && x + bw > kx - m && y < ky + kh + m && y + bh > ky - m);
    const [x, y] = spots.find(free) || spots[0];
    Object.assign(bar.style, {left: `${x}px`, top: `${y}px`, bottom: 'auto', transform: 'none'});
  };
  window.__liveBar = t => {
    bar.hidden = t === null;
    if (t !== null) { r.getElementById('bar-text').textContent = t; place(); }
  };
  window.__liveAllow = on => { r.getElementById('bar-allow').hidden = !on; place(); };
  window.__liveAvoid = bbox => { avoid = bbox; place(); };
  return true;
}"""


def clean(name):
    """A control's name for the tag: no trailing shortcut hint such as "(⌘Enter)"."""
    return re.sub(r"\s*\([^)]*\)$", "", name or "").strip()[:60]


def ask(client, system, messages, tools):
    """One model turn (runs in a worker thread, so it must not touch the page). Connection drops (seen as SSL 'bad
    record mac' errors) are retried a few more times on top of the SDK's own retries."""
    for attempt in range(4):
        try:
            return client.beta.messages.create(
                model=MODEL, max_tokens=16000, system=system, tools=tools, messages=messages,
                thinking={"type": "adaptive", "display": "updates"},
                output_config={"effort": "high"},
                betas=["thinking-display-updates-2026-08-18", "server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except anthropic.APIConnectionError as e:
            if attempt == 3:
                raise
            print(f"    connection problem ({type(e.__cause__ or e).__name__}), retrying...")
            time.sleep(3 * (attempt + 1))


class LiveBrowser(BetaAbstractBrowserToolset20260801):
    """The browser use tool's driver for one tab of your Chrome, plus the study's forecast before every action."""

    def __init__(self, page, args, me):
        self.page, self.args, self.me = page, args, me
        self.mode = args.mode
        words = RISKY_WORDS + list(getattr(args, "risky_name", None) or [])
        self.risky_name = re.compile(r"^(%s)\b" % "|".join(re.escape(w).replace(r"\ ", r"\s+") for w in words), re.I)
        self.flags = {"stop": None, "start": None, "allow": None, "close": None}
        self.stopped, self.n, self.ref_next = False, 0, 1
        # a turn abandoned by Stop finishes in the background, so the next take mustn't queue behind it
        self.pool = concurrent.futures.ThreadPoolExecutor(max_workers=4)
        super().__init__(configs={m: {"enabled": False} for m in OFF}, url_policy=self.url_policy)

    # ---- setup, overlay and controls ----

    def public(self, s):
        """Terminal output without your address."""
        return s.replace(self.me, "<you>") if self.me else s

    def until(self, done, timeout=None):
        """Wait until done() or the timeout. ("wait" is the browser use tool's member of that name.)"""
        end = time.time() + timeout if timeout else None
        while not done() and (end is None or time.time() < end):
            self.page.wait_for_timeout(50)  # pumps the Stop/Start/Allow/Close bindings

    def js(self, expr, arg=None):
        """page.evaluate that waits out a page load: a click that follows a link or submits a form replaces the
        document while the overlay is being updated. (Gmail never reloads; most sites do.)"""
        for attempt in range(4):
            try:
                return self.page.evaluate(expr, arg)
            except PlaywrightError as e:
                if attempt == 3 or not NAVIGATING.search(str(e)):
                    raise
                try:
                    self.page.wait_for_load_state("domcontentloaded", timeout=15000)
                except PlaywrightError:
                    pass
                self.page.wait_for_timeout(250)

    def setup(self):
        page = self.page
        page.expose_binding("onStop", lambda _s: self.flags.update(stop=self.flags["stop"] or time.time()))
        page.expose_binding("onAllow", lambda _s: self.flags.update(allow=time.time()))
        page.expose_binding("onClose", lambda _s: self.flags.update(close=time.time()))
        page.expose_binding("onStart", lambda _s, choice=None: self.flags.update(start=choice or {}))
        page.bring_to_front()
        cdp = page.context.new_cdp_session(page)
        cdp.send("Page.enable")
        cdp.send("Page.setBypassCSP", {"enabled": True})  # strict sites (Gmail's Trusted Types) block the overlay
        page.add_init_script(path=str(OVERLAY))
        page.reload(wait_until="domcontentloaded")
        page.wait_for_timeout(3000)  # let the site draw
        self.ensure_overlay()

    def ensure_overlay(self):
        """(Re)inject the overlay after a page load the init script missed, then add the bar and the card."""
        if self.js("typeof window.__forecast") != "function":
            self.js(OVERLAY.read_text())
        if not self.js(SETUP, LIVE_CSS):
            self.page.wait_for_timeout(500)
            self.js(SETUP, LIVE_CSS)

    def bar(self, text):
        self.js("t => window.__liveBar && window.__liveBar(t)", text)

    def card(self, prompt, mode, last=None, stopped=False):
        """Show the start card and wait. -> {"prompt", "mode"}, or None when Close was pressed."""
        self.ensure_overlay()
        self.flags.update(start=None, close=None)
        self.js("window.__clearForecast(); window.__shield(false)")  # the card's backdrop blocks clicks
        self.js("a => window.__liveCard(a)", {"prompt": prompt, "mode": mode, "last": last,
                                                          "stopped": stopped})
        print("Type a task on the card in Chrome and press Start (Close ends the demo).")
        self.until(lambda: self.flags["start"] is not None or self.flags["close"] is not None)
        return None if self.flags["close"] is not None else self.flags["start"]

    def cleanup(self):
        """Never leave the site blocked: lower the shield and hide the overlay's controls, whatever happened."""
        self.pool.shutdown(wait=False, cancel_futures=True)
        try:
            self.js("window.__clearForecast && (window.__clearForecast(), window.__shield(false)); "
                               "window.__liveBar && window.__liveBar(null)")
        except Exception:
            pass

    # ---- the forecast hook around every member ----

    def target_of(self, name, input):
        """{role, name, bbox} of what an action will touch, for the outline and the tag; None for no element."""
        t = getattr(input, "target", None)
        if t is not None and t.type == "ref":
            return self.js(REF, [t.ref, name != "scroll_to"])
        if t is not None:
            return self.js(DESCRIBE, [t.x, t.y])
        if name in ("type", "key"):
            return self.js(DESCRIBE, [None, None])
        return None

    @staticmethod
    def words(name, input, t):
        """(tag for B and C, narration for A), as replay.tag_label / common.describe."""
        nm = clean((t or {}).get("name"))
        if name == "left_click":
            return nm or "Click here", f'Click "{nm or "here"}"'
        if name == "double_click":
            return f"Double-click {nm}".strip(), f'Double-click "{nm or "here"}"'
        if name == "hover":
            return f"Hover {nm}".strip(), f'Point at "{nm or "here"}"'
        if name == "type":
            return f'Type "{input.text}"', f'Type "{input.text}"' + (f' into "{nm}"' if nm else "")
        if name == "key":
            k = f"Press {input.text}" + (f" x{input.repeat}" if (input.repeat or 1) > 1 else "")
            return k, k
        if name == "scroll":
            return f"Scroll {input.scroll_direction}", f"Scroll {input.scroll_direction}"
        if name == "scroll_to":
            return f'Scroll to "{nm}"', f'Scroll to "{nm}"'
        if name == "form_input":
            return f'Fill "{input.value}"', f'Fill "{nm}" with "{input.value}"'
        return f"Go to {input.url}", f"Go to {input.url}"  # navigate

    def risky(self, name, input, t):
        if name == "key":
            return any(RISKY_KEY.search(pw_key(k)) for k in input.text.split())
        if name in ("left_click", "double_click") and t:
            return t.get("role") in RISKY_ROLES and bool(self.risky_name.search(clean(t.get("name"))))
        return False

    def execute(self, context, name, input):
        page, args, flags = self.page, self.args, self.flags
        if flags["stop"] is not None:  # pressed while the agent was thinking
            self.stopped = True
            raise ToolError(STOPPED)
        self.ensure_overlay()
        if name in OBSERVE:
            self.bar(OBSERVE[name])
            detail = getattr(input, "query", None) or getattr(input, "filter", None) or ""
            print(f"    {name} {self.public(str(detail))}".rstrip())
            try:
                return super().execute(context, name, input)
            finally:
                self.bar("Agent is working")
        if name not in ACTIONS:  # list_tabs, wait
            return super().execute(context, name, input)

        self.n += 1
        t = self.target_of(name, input)
        tag, text = self.words(name, input, t)
        risky = self.risky(name, input, t)
        L = (args.risky_hold if risky else args.hold * 2 / 3) if self.mode == "C" else args.hold
        bbox = (t or {}).get("bbox")
        self.js("a => window.__forecast(a)", {"mode": self.mode, "bbox": bbox, "L": L, "label": tag,
                                                    "text": text})
        self.js("b => window.__liveAvoid && window.__liveAvoid(b)", bbox)
        self.bar(f"Next: {tag}")
        t0 = time.time()
        self.until(lambda: flags["stop"] is not None, L)
        allowed = False
        if flags["stop"] is None and risky and not args.allow_risky:
            flags["allow"] = None
            self.bar(f"Allow “{tag}”?")
            self.js("window.__liveAllow && window.__liveAllow(true)")
            print(f"{self.n:2}  {name:12} {self.public(tag)[:50]:50} waiting for Allow or Stop in Chrome...")
            self.until(lambda: flags["stop"] is not None or flags["allow"] is not None, ALLOW_TIMEOUT_S)
            self.js("window.__liveAllow && window.__liveAllow(false)")
            allowed = flags["allow"] is not None
            if not allowed:
                flags["stop"] = flags["stop"] or time.time()
        self.js("window.__clearForecast(); window.__liveAvoid && window.__liveAvoid(null)")
        if flags["stop"] is not None:
            self.stopped = True
            print(f"{self.n:2}  {name:12} {self.public(tag)[:50]:50} STOPPED after {flags['stop'] - t0:.1f} s")
            raise ToolError(STOPPED)
        self.js("window.__shield(false)")  # only the agent acts on the page
        try:
            result = super().execute(context, name, input)
        finally:
            self.ensure_overlay()  # after a page load the new page has the overlay (init script) but not the bar
            self.js("window.__shield(true)")
        self.js("a => window.__done(a)", {"mode": self.mode, "label": tag, "text": text})
        print(f"{self.n:2}  {name:12} {self.public(tag)[:50]:50} done (shown {L:.0f} s{', allowed' if allowed else ''})")
        page.wait_for_timeout(SETTLE_S * 1000)
        self.js("window.__clearForecast(); window.__liveAvoid && window.__liveAvoid(null)")
        self.bar("Agent is working")
        return result

    # ---- browser use tool members ----

    def url_policy(self, context, url):
        if url in ("back", "forward", "reload"):
            return
        full = url if re.match(r"[a-z][a-z0-9+.-]*:", url, re.I) else f"https://{url}"
        parts = urlsplit(full.replace("\\", "/"))
        host, allowed = parts.hostname or "", self.args.allow_host
        if parts.scheme not in ("http", "https") or not any(h == "*" or host == h or host.endswith("." + h)
                                                            for h in allowed):
            raise ToolError(f"blocked: this demo only opens {', '.join(allowed)}")

    def tab(self):
        return {"tab_id": "tab_1", "url": self.page.url, "title": self.js("document.title"), "active": True}

    def _browser_state(self, context):
        try:
            return BetaBrowserState(tabs=[self.tab()])
        except Exception:
            return BetaBrowserState(tabs=[{"tab_id": "tab_1", "url": "about:blank", "title": "", "active": True}])

    def point(self, target):
        if target.type == "ref":
            info = self.js(REF, [target.ref, True])
            if not info:
                raise ToolError(f"{target.ref} is stale or not found on the current page. "
                                "Read the page again to get fresh references.")
            return info["x"], info["y"]
        w, h = self.js("[innerWidth, innerHeight]")
        if not (0 <= target.x < w and 0 <= target.y < h):
            raise ToolError(f"({target.x}, {target.y}) is outside the {w}x{h} viewport")
        return target.x, target.y

    def held(self, modifiers):
        return [pw_key(m) for m in (modifiers or "").split("+") if m]

    def left_click(self, context, input):
        x, y = self.point(input.target)
        mods = self.held(input.modifiers)
        for m in mods:
            self.page.keyboard.down(m)
        try:
            self.page.mouse.click(x, y)
        finally:
            for m in reversed(mods):
                self.page.keyboard.up(m)
        self.page.wait_for_timeout(300)

    def double_click(self, context, input):
        x, y = self.point(input.target)
        self.page.mouse.dblclick(x, y)
        self.page.wait_for_timeout(300)

    def hover(self, context, input):
        self.page.mouse.move(*self.point(input.target))

    def type(self, context, input):
        self.page.keyboard.type(input.text, delay=30)  # typed visibly, for the recording

    def key(self, context, input):
        for _ in range(input.repeat or 1):
            for k in input.text.split():
                self.page.keyboard.press(pw_key(k))
        self.page.wait_for_timeout(300)

    def scroll(self, context, input):
        n = 100 * (input.scroll_amount or 3)
        dx, dy = {"up": (0, -n), "down": (0, n), "left": (-n, 0), "right": (n, 0)}[input.scroll_direction]
        self.page.mouse.move(*self.point(input.target))
        self.page.mouse.wheel(dx, dy)
        self.page.wait_for_timeout(300)

    def scroll_to(self, context, input):
        self.point(input.target)  # scrolls it into view

    def form_input(self, context, input):
        handle = self.page.evaluate_handle("ref => (window.__legibleRefs && window.__legibleRefs.byRef.get(ref)) || null",
                                           input.target.ref)
        el = handle.as_element()
        if el is None:
            raise ToolError(f"{input.target.ref} is stale or not found on the current page. "
                            "Read the page again to get fresh references.")
        if isinstance(input.value, bool):
            el.set_checked(input.value)
        elif el.evaluate("e => e.tagName") == "SELECT":
            el.select_option(label=str(input.value))
        else:
            el.fill(str(input.value))

    def navigate(self, context, input):
        page, url = self.page, input.url
        if url == "back":
            resp = page.go_back(wait_until="domcontentloaded")
        elif url == "forward":
            resp = page.go_forward(wait_until="domcontentloaded")
        elif url == "reload":
            resp = page.reload(wait_until="domcontentloaded")
        else:
            resp = page.goto(url if re.match(r"[a-z][a-z0-9+.-]*:", url, re.I) else f"https://{url}",
                             wait_until="domcontentloaded")
        page.wait_for_timeout(1500)
        return BetaBrowserNavigateResult(url=page.url, status=resp.status if resp else None, title=self.js("document.title"))

    def screenshot(self, context, input):
        png = self.page.screenshot(scale="css")  # CSS px, so coordinates are the page's, Retina included
        return BetaScreenshotResult(data=base64.b64encode(png).decode(), media_type="image/png")

    def tree(self, filter=None, depth=None, ref=None):
        res = self.js(READ_PAGE, {"filter": filter, "depth": depth, "ref": ref, "start": self.ref_next})
        if res.get("error"):
            raise ToolError(res["error"])
        self.ref_next = res["next"]
        return res["text"]

    def read_page(self, context, input):
        return self.tree(input.filter, input.depth, input.ref)

    def find(self, context, input):
        """Elements whose role or name share the most words with the query, best 20."""
        lines = self.tree("all").split("\n")
        words = [w for w in re.findall(r"[a-z0-9@.]+", input.query.lower()) if len(w) > 1]
        scored = sorted(((sum(w in line.lower() for w in words), i, line.strip()) for i, line in enumerate(lines)),
                        key=lambda s: (-s[0], s[1]))
        hits = [line for score, _, line in scored if score > 0][:20]
        return "\n".join(hits) or f'No elements match "{input.query}". Try read_page.'

    def get_page_text(self, context, input):
        return self.js(PAGE_TEXT)

    def wait(self, context, input):
        """Up to 30 s, keeping Stop working meanwhile."""
        if not 0 <= input.duration <= 30:
            raise ToolError("duration: must be between 0 and 30 seconds")
        self.page.wait_for_timeout(input.duration * 1000)

    def list_tabs(self, context, input):
        return [self.tab()]

    # ---- one run of the agent ----

    def think(self, client, system, messages):
        """One model turn in a worker thread while this thread keeps Stop working. None if Stop was pressed."""
        future = self.pool.submit(ask, client, system, messages, [self])
        while not future.done():
            self.page.wait_for_timeout(50)
            if self.flags["stop"] is not None:
                return None
        return future.result()

    def run_task(self, client, prompt, mode):
        """-> (outcome, summary). outcome: finished | stopped | limit | declined."""
        page = self.page
        self.mode, self.stopped, self.n = mode, False, 0
        self.flags.update(stop=None, allow=None)
        task = prompt.replace("{me}", self.me or "me")
        print(f"\ndisplay {mode} · task: {self.public(task)}")
        self.js("window.__legibleRefs = null; window.__clearForecast(); window.__shield(true)")
        title, host = page.title().strip(), urlsplit(page.url).hostname or page.url
        system = ("You operate the user's web browser with the browser tools. The active tab is "
                  + (f'"{title}" on {host}' if title else host)
                  + (f"; the user is {self.me}, so when they say me or myself they mean {self.me}" if self.me else "")
                  + ". Complete the task without asking for confirmation. Use read_page (filter \"interactive\") or "
                  "find to get element references and act on them with ref targets; take a screenshot when the "
                  "visual layout matters. Before each action, say in one short sentence what you are about to do. "
                  "When the task is done, stop and reply with a one-line summary. The dark bar at the bottom centre "
                  "of the page (status, Allow, Stop) belongs to the person watching you, not to the site: never "
                  "interact with it.")
        messages = [{"role": "user", "content": task}]
        outcome, summary = "finished", ""
        for _ in range(MAX_TURNS):
            self.bar("Agent is thinking…")
            resp = self.think(client, system, messages)
            if resp is None:
                self.stopped = True
                outcome = "stopped"
                print("    STOPPED while the agent was thinking")
                break
            messages.append({"role": "assistant", "content": resp.content})  # append-only history
            if resp.stop_reason == "refusal":
                outcome, summary = "declined", "The model declined this task."
                break
            summary = " ".join(b.text for b in resp.content if b.type == "text").strip() or summary
            calls = [b for b in resp.content if b.type == "tool_use" and b.toolset_name == self.toolset_name]
            if not calls:
                break
            results, failed = [], False
            for call in calls:
                if failed or self.stopped or self.n >= MAX_STEPS:
                    results.append({"type": "tool_result", "tool_use_id": call.id, "toolset_name": call.toolset_name,
                                    "content": NOT_EXECUTED, "is_error": True})
                    continue
                result = self.tool_result(call)
                failed = bool(result.get("is_error"))
                results.append(result)
            if self.stopped:
                outcome = "stopped"
                break
            if self.n >= MAX_STEPS:
                outcome = "limit"
                break
            messages.append({"role": "user", "content": results})
        self.js("window.__clearForecast()")
        msg = {"stopped": "Stopped. The browser is yours.", "limit": f"Stopped after {MAX_STEPS} actions.",
               "declined": summary}.get(outcome) or (f"Agent finished: {summary}" if summary else "Agent finished.")
        print(self.public(msg))
        return outcome, msg


def pick_tab(chrome, cdp, want=None):
    """The first web tab whose URL contains `want`; without it, the tab you brought to front last. (Chrome's
    /json/list puts the most recently active tab first. document.visibilityState and hasFocus() can't tell: once
    Playwright attaches, every tab reports itself visible and focused.)"""
    pages = [pg for ctx in chrome.contexts for pg in ctx.pages if pg.url.startswith(("http://", "https://"))]
    if want:
        return next((pg for pg in pages if want in pg.url), None)
    try:
        with urllib.request.urlopen(f"{cdp.rstrip('/')}/json/list", timeout=5) as r:
            recent = [t["id"] for t in json.load(r) if t.get("type") == "page"]
    except Exception:  # e.g. a ws:// address
        recent = []

    def target_id(pg):
        s = pg.context.new_cdp_session(pg)
        try:
            return s.send("Target.getTargetInfo")["targetInfo"]["targetId"]
        finally:
            s.detach()
    by_id = {target_id(pg): pg for pg in pages}
    return next((by_id[i] for i in recent if i in by_id), pages[0] if pages else None)


def site_defaults(args, page):
    """Fill what wasn't given from the tab: hosts navigate may open (its own site), who "me" is (an email address in
    the title, as Gmail shows), and the first task (the Gmail test email on Gmail, else an empty box)."""
    host = urlsplit(page.url).hostname or ""
    if not args.allow_host:
        args.allow_host = [host.removeprefix("www.")]
    if args.me is None:
        m = EMAIL.search(page.title())
        args.me = m.group(0) if m else None
    if args.task is None:
        args.task = GMAIL_TASK if host == "mail.google.com" else ""
    return args


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("task", nargs="?", help="first task on the card (you can edit it there)")
    ap.add_argument("--mode", choices="ABC", default="C",
                    help="display picked on the card at first: A text box; B cursor and outline; C B with risky "
                         "steps held longer (default)")
    ap.add_argument("--hold", type=float, default=3.0,
                    help="seconds each action is shown before it runs in A and B (C: routine steps get 2/3)")
    ap.add_argument("--risky-hold", type=float, default=8.0, help="seconds risky actions are shown in C")
    ap.add_argument("--allow-risky", action="store_true", help="don't wait for Allow before Send, Delete, ...")
    ap.add_argument("--risky-name", nargs="+", metavar="WORD",
                    help="more button names that wait for Allow, e.g. --risky-name 'add to cart' checkout")
    ap.add_argument("--autostart", action="store_true", help="run the task once without the card first")
    ap.add_argument("--tab", help="use the first tab whose URL contains this (default: the tab in front)")
    ap.add_argument("--allow-host", nargs="+", metavar="HOST",
                    help="hosts (and their subdomains) navigate may open; * for any (default: the tab's own site)")
    ap.add_argument("--me", help='who "me" is in a task, e.g. your email or name (default: an email in the tab title)')
    ap.add_argument("--cdp", default="http://127.0.0.1:9222", help="Chrome's remote debugging address")
    args = ap.parse_args()

    with sync_playwright() as p:
        try:
            chrome = p.chromium.connect_over_cdp(args.cdp)
        except Exception:
            sys.exit(f"No Chrome at {args.cdp}: start it as in the instructions at the top of live_demo.py.")
        page = pick_tab(chrome, args.cdp, args.tab)
        if page is None:
            sys.exit(f"No web tab{f' with {args.tab!r} in its URL' if args.tab else ''}: open the site in the demo "
                     "Chrome first.")
        site_defaults(args, page)
        if args.autostart and not args.task.strip():
            sys.exit("--autostart needs a task.")
        live = LiveBrowser(page, args, args.me)
        print(f"Tab: {live.public(page.title())} · navigate may open: {', '.join(args.allow_host)}"
              + (" · me = <you>" if args.me else ""))
        client = anthropic.Anthropic(max_retries=4)  # a flaky network shouldn't end a recording take
        try:
            live.setup()
            choice = {"prompt": args.task, "mode": args.mode} if args.autostart else None
            last, stopped = None, False
            while True:
                choice = choice or live.card(args.task, args.mode, last, stopped)
                if choice is None:
                    break
                args.task, args.mode = choice["prompt"], choice["mode"]
                outcome, last = live.run_task(client, args.task, args.mode)
                stopped, choice = outcome != "finished", None
        except KeyboardInterrupt:
            pass
        finally:
            live.cleanup()
        # no chrome.close(): that would end your Chrome session; leaving just disconnects


if __name__ == "__main__":
    main()
