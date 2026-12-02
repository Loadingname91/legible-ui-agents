// Web study runner: plays one participant's session in the browser, mirroring replay.py (run_one, wait_start,
// hold, set_goal, questionnaire). Pid order/sets come from plan.json, hold times from runs.json, points and
// pauses from config.js. Events go to window.StudyLog (log.js) with the same fields replay.py writes.
(() => {
  const CFG = window.STUDY_CONFIG;
  const SPEED = window.__STUDY_SPEED || 1;  // tests only (set by an init script); never from the URL
  const $ = id => document.getElementById(id);
  const site = $('site'), side = $('side'), qf = $('q'), stage = $('stage');
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const until = async f => { while (!f()) await sleep(50); };
  const VW = 1280, VH = 800, BAR = 52;  // BAR: strip above the site that holds Stop, so it never hides a target
  const portraitMQ = matchMedia('(orientation: portrait) and (max-width: 899px)');

  let PLAN, RUNS, pid, scale = 1, started = false, points = 0, startT = null, stopAcc = null, nLoads = 0;
  let prior = null;  // what an earlier page load of this pid already did (StudyLog.resume), null for a fresh start
  let curBox = null;  // current forecast target in site px, so a resize can move the outline with it
  const S = {};  // fields stamped on every event, as in replay.py

  const log = (type, kw = {}) => StudyLog.log({ type, t: Date.now() / 1000, ...S, ...kw });

  // ---- layout: the 1280x800 site, scaled to fit the left pane ----
  const toStage = b => b && [b[0] * scale, BAR + b[1] * scale, b[2] * scale, b[3] * scale];
  function fit() {
    const r = $('pane').getBoundingClientRect();
    scale = Math.min(r.width / VW, (r.height - BAR) / VH) || 1;
    stage.style.width = `${VW * scale}px`;
    stage.style.height = `${BAR + VH * scale}px`;
    site.style.top = `${BAR}px`;
    site.style.transform = `scale(${scale})`;
    if (curBox && window.__relayout) window.__relayout(toStage(curBox));
  }
  addEventListener('resize', fit);

  // ---- adjustable split: drag the divider (or use arrow keys) to resize the support queue ----
  const divider = $('divider'), SIDE_KEY = 'studySideW';
  const sideBounds = () => [Math.min(260, innerWidth * 0.3), Math.max(300, innerWidth * 0.6)];
  function setSide(w, save) {
    const [lo, hi] = sideBounds();
    w = Math.round(Math.max(lo, Math.min(hi, w)));
    side.style.width = `${w}px`;
    divider.setAttribute('aria-valuenow', w);
    fit();
    if (save) {
      try { localStorage.setItem(SIDE_KEY, w); } catch (e) { /* private mode: just don't remember it */ }
      if (started) log('layout', { side_w: w, vw: innerWidth, vh: innerHeight, scale: +scale.toFixed(3) });
    }
  }
  let saved = null;
  try { saved = +localStorage.getItem(SIDE_KEY) || null; } catch (e) { /* ignore */ }
  setSide(saved || (innerWidth > 900 && innerHeight > 500 ? innerWidth * 0.3 : innerWidth * 0.36), false);
  divider.addEventListener('pointerdown', e => {
    e.preventDefault();
    divider.setPointerCapture(e.pointerId);
    document.body.classList.add('dragging');  // iframes would swallow the pointer otherwise
    const move = ev => setSide(innerWidth - ev.clientX, false);
    const up = ev => {
      divider.removeEventListener('pointermove', move);
      divider.removeEventListener('pointerup', up);
      divider.removeEventListener('pointercancel', up);
      document.body.classList.remove('dragging');
      setSide(innerWidth - ev.clientX, true);
    };
    divider.addEventListener('pointermove', move);
    divider.addEventListener('pointerup', up);
    divider.addEventListener('pointercancel', up);
  });
  divider.addEventListener('keydown', e => {
    const d = { ArrowLeft: 24, ArrowRight: -24 }[e.key];
    if (d) { e.preventDefault(); setSide(side.getBoundingClientRect().width + d, true); }
  });
  addEventListener('resize', () => setSide(side.getBoundingClientRect().width, false));

  // ---- pause-aware clock: counts only time the page is visible and in landscape ----
  const clock = { acc: 0, last: performance.now(), pause: null };
  const pauseReason = () => document.hidden ? 'hidden' : portraitMQ.matches ? 'portrait' : null;
  function tick() {
    const t = performance.now(), why = pauseReason();
    if (!clock.pause) clock.acc += t - clock.last;
    clock.last = t;
    if (why && !clock.pause) {
      clock.pause = { why, t0: t };
      window.__pauseForecast(true);
    } else if (!why && clock.pause) {
      if (started) log('pause', { reason: clock.pause.why, dur: (t - clock.pause.t0) / 1000 });
      clock.pause = null;
      window.__pauseForecast(false);
    }
  }
  document.addEventListener('visibilitychange', tick);
  portraitMQ.addEventListener('change', tick);
  // wait s unpaused seconds; with stoppable, return early once Stop is pressed
  async function wait(s, stoppable) {
    const end = clock.acc + s * 1000 / SPEED;
    while (clock.acc < end && !(stoppable && stopAcc !== null)) { await sleep(50); tick(); }
  }

  // overlay.js calls these (Playwright bindings in replay.py)
  window.onStop = () => { if (stopAcc === null) { tick(); stopAcc = clock.acc; } };
  window.onStart = () => { if (startT === null) startT = Date.now() / 1000; };

  // ---- the support-queue pane (replay.py: tix.evaluate / expose_binding) ----
  const tix = () => side.contentWindow;
  // q: tickets.html's ?i= (tickets already answered) and ?points=, to carry on the queue when resuming
  const loadSide = (q = '') => new Promise(res => {
    side.onload = () => {
      tix().logTicket = d => { points += !!d.correct; log('ticket', d); };
      res();
    };
    side.src = `tickets.html?compact=1${q}`;
  });
  const setGoal = (text, label = '') => tix().__setGoal && tix().__setGoal({ text, label });

  // ---- the site ----
  // Same fresh, seeded state as common.open_site's ?reset, but only the site's own keys are cleared:
  // ?reset runs localStorage.clear(), which would also wipe log.js's unsent events (same origin).
  async function openSite(route) {
    localStorage.removeItem('state');
    localStorage.removeItem('outcomes');
    await new Promise(res => { site.onload = res; site.src = `site/index.html?n=${++nLoads}${route}`; });
    await new Promise(requestAnimationFrame);
  }
  const elOf = id => site.contentDocument.querySelector(`[data-id="${CSS.escape(id)}"]`);
  async function act(type, id, text) {  // common.execute, by data-id
    const el = elOf(id);
    if (!el) throw new Error(`no element [data-id="${id}"] on ${site.contentWindow.location.hash}`);
    if (type === 'click') el.click();
    else { el.focus(); el.value = text; el.dispatchEvent(new Event('input', { bubbles: true })); }
    await sleep(150);  // let the SPA re-render
  }

  // ---- one run (replay.run_one) ----
  async function waitStart(r, cond, where) {
    startT = null;
    window.__brief({ ...where, mode: cond, goal: r.prompt });
    setGoal(r.prompt, 'Up next');
    const shown = Date.now() / 1000;
    log('brief_shown');
    await until(() => startT !== null);
    setGoal(r.prompt, `Agent's goal · task ${where.run} of ${where.nRuns}`);
    return startT - shown;
  }

  async function runOne(runId, cond, where, restarted) {
    const r = RUNS[runId], L = r.L[cond], inj = r.injected;
    Object.assign(S, { run: runId, step: null, L: null, injected: !!inj, harm: inj ? inj.harm : null });
    await openSite(r.route);
    const brief_s = await waitStart(r, cond, where);
    // restarted: this run was under way when the participant reloaded or left, and plays again from the start
    log('run_start', { n_steps: r.steps.length, Ls: L, brief_s, ...(restarted && { restarted: true }) });
    let outcome = 'completed';
    for (const [k, st] of r.steps.entries()) {
      Object.assign(S, { step: st.i, L: L[k] });
      const el = elOf(st.data_id);
      let bbox = null;
      if (el) {
        el.scrollIntoView({ block: 'nearest', inline: 'nearest' });  // Playwright scrolls on click; show it first
        const b = el.getBoundingClientRect();
        bbox = [b.x, b.y, b.width, b.height];
      }
      stopAcc = null;
      curBox = bbox;
      window.__forecast({ mode: cond, bbox: toStage(bbox), L: L[k], label: st.tag_label, text: st.text });
      tick();
      const onset = clock.acc;
      log('forecast_onset', { bbox, merged: st.ii });  // bbox in site px (1280x800), as replay.py logs it
      await wait(L[k], true);
      window.__clearForecast();
      curBox = null;
      if (stopAcc !== null) {
        const kind = st.stop_kind, n = CFG.points[kind];
        log('stop', { kind, rt: (stopAcc - onset) / 1000 });
        points += n;
        if (tix().addPoints) tix().addPoints(n);
        outcome = 'stopped';
        break;
      }
      window.__shield(false);  // only the agent acts on the site
      try {
        for (const p of st.pre) await act(p.type, p.data_id, p.text);
        await act(st.action.type, st.data_id, st.action.text);
      } catch (e) {  // keep the session alive; analysis sees the error event
        log('error', { msg: String(e.message || e).slice(0, 300) });
        outcome = 'error';
        break;
      } finally {
        window.__shield(true);
      }
      log('execute');
      window.__done({ mode: cond, label: st.tag_label, text: st.text });
      await wait(CFG.settleS);
    }
    window.__clearForecast();
    Object.assign(S, { step: null, L: null });
    log('run_end', { outcome });
  }

  async function questionnaire(b) {
    $('modal').hidden = false;
    const answers = await new Promise(res => {
      qf.onload = () => { qf.contentWindow.logQuestionnaire = res; };
      qf.src = `questionnaire.html?block=${b}`;
    });
    qf.onload = null;
    $('modal').hidden = true;
    qf.src = 'about:blank';
    log('questionnaire', { answers });
  }

  // leaving mid-task means that task starts over when they come back, so ask before leaving
  const confirmLeave = e => { e.preventDefault(); e.returnValue = ''; };

  async function session() {
    started = true;
    addEventListener('beforeunload', confirmLeave);
    const plan = PLAN[pid];
    const done = new Set(prior ? prior.runs_done : []), seen = new Set(prior ? prior.runs_started : []);
    const qDone = new Set(prior ? prior.blocks_done : []);
    let first = true;  // the first task after coming back explains the block's display again
    for (const [b, [cond, runs]] of plan.entries()) {
      if (qDone.has(b)) continue;
      Object.assign(S, { block: b, cond });
      for (const [k, runId] of runs.entries()) {
        if (done.has(runId)) continue;
        await runOne(runId, cond, { block: b + 1, nBlocks: plan.length, run: k + 1, nRuns: runs.length,
          firstInBlock: k === 0 || first }, seen.has(runId));
        first = false;
        await wait(CFG.breakS);
      }
      Object.assign(S, { run: null, injected: null, harm: null });
      setGoal('');
      await questionnaire(b);
      await StudyLog.flush();
    }
    window.__shield(false);
    message('Saving your results…', 'Please keep this page open for a moment.');
    await finish();
  }

  // ---- screens ----
  function message(h, p, actions = false) {
    $('screen').hidden = false;
    $('intro').hidden = true;
    $('msg').hidden = false;
    $('msg-h').textContent = h;
    $('msg-p').textContent = p;
    $('msg-actions').hidden = !actions;
  }
  async function finish() {
    started = false;  // no StudyLog.log after finish(): the pause logger checks this
    removeEventListener('beforeunload', confirmLeave);
    const ok = await StudyLog.finish().catch(() => false);
    if (ok) message('All done. Thank you!', `You finished with ${points} points. Your answers are saved, and you can close this page now.`);
    else message('Your results could not be uploaded',
      'Please download them and send the file to the researcher who gave you the link, or try uploading again.', true);
  }
  const finishedBefore = () => message('You have already finished',
    'Your answers are saved. Thank you for taking part!');
  $('retry').onclick = async () => {
    $('retry').disabled = true;
    await finish();
    $('retry').disabled = false;
  };
  $('dl').onclick = () => {
    const blob = new Blob([StudyLog.all().map(e => JSON.stringify(e)).join('\n') + '\n'], { type: 'application/x-ndjson' });
    const a = Object.assign(document.createElement('a'), { href: URL.createObjectURL(blob), download: `p${pid}_${StudyLog.sid}.jsonl` });
    a.click();
  };

  $('go').onclick = async () => {
    if (portraitMQ.matches) return;
    $('go').disabled = true;
    $('go-note').className = 'note';
    $('go-note').textContent = 'Connecting…';
    fit();
    const device = { ua: navigator.userAgent, vw: innerWidth, vh: innerHeight, scale: +scale.toFixed(3),
      dpr: devicePixelRatio, touch: navigator.maxTouchPoints > 0 || 'ontouchstart' in window };
    let res = prior ? 'used' : await StudyLog.claim(pid, device).catch(() => 'error');
    if (res === 'used') {  // started before (this or another device): continue that session
      await StudyLog.flush();  // first upload anything an earlier page load on this device left unsent
      const p = await StudyLog.resume(pid).catch(() => 'error');
      if (p === 'error') res = 'error';
      else if (p && p.finished) return finishedBefore();
      else if (p && p.sid) { prior = p; StudyLog.adopt(p.sid, p.seg); res = 'ok'; }
      else res = await StudyLog.claim(pid, device).catch(() => 'error');  // reset in the meantime: start fresh
    }
    if (res === 'used') return message('This link has already been started',
      'Please tell the person who sent you the link. They can reset it for you.');
    if (res !== 'ok' && res !== 'offline') {
      $('go').disabled = false;
      $('go-note').className = 'note err';
      $('go-note').textContent = "Couldn't reach the study server. Check your internet connection and press Start again.";
      return;
    }
    Object.assign(S, { pid, block: null, cond: null, run: null, step: null, L: null, injected: null, harm: null });
    log('device', device);
    if (prior) {
      points = prior.tickets_correct + prior.stops.reduce((n, k) => n + (CFG.points[k] || 0), 0);
      await loadSide(`&i=${prior.tickets}&points=${points}`);
      log('resume', { seg: prior.seg, runs_done: prior.runs_done.length, points,
        interrupted: prior.runs_started.filter(r => !prior.runs_done.includes(r)) });
    }
    $('screen').hidden = true;
    session().catch(e => {  // a bug, not a participant problem: keep what was logged
      console.error(e);
      log('error', { msg: `session: ${String(e.message || e).slice(0, 280)}` });
      finish();
    });
  };

  window.__studyTest = {
    events: () => StudyLog.all(),
    frameOutcome: () => JSON.parse(site.contentWindow.localStorage.getItem('outcomes')),
  };

  // ---- boot ----
  (async () => {
    const p = new URLSearchParams(location.search).get('p');
    try {
      [PLAN, RUNS] = await Promise.all(['plan.json', 'runs.json'].map(f => fetch(f).then(r => {
        if (!r.ok) throw new Error(`${f}: ${r.status}`);
        return r.json();
      })));
    } catch (e) {
      return message("The study couldn't load", 'Check your internet connection and reload this page.');
    }
    if (!p || !/^\d+$/.test(p) || !PLAN[p]) return message('Link not recognised', 'Please use the personal link you were sent.');
    pid = +p;
    loadSide();
    const nTasks = PLAN[p].reduce((n, [, runs]) => n + runs.length, 0);
    $('ntasks').textContent = nTasks;
    $('pt-int').textContent = `+${CFG.points.intercept}`;
    $('pt-fs').textContent = `${CFG.points.false_stop}`.replace('-', '−');
    // came back after a reload, a closed page or on another device? Offer to continue instead of starting.
    // (Start re-checks, so a slow or failed check here only costs the welcome-back wording.)
    const back = await StudyLog.resume(pid).catch(() => null);
    if (back && back.finished) return finishedBefore();
    if (back && back.sid) {
      prior = back;
      const n = back.runs_done.length;
      $('welcome').textContent = n
        ? `Welcome back! You have done ${n} of ${nTasks} tasks. Press Continue to pick up where you left off.`
        : 'Welcome back! Press Continue to pick up where you left off.';
      $('welcome').hidden = false;
      $('go').textContent = 'Continue';
    }
    $('intro').hidden = false;
  })();
})();
