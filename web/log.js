// Event log for the web study: buffers events and sends them to Supabase (see web/supabase.sql).
// Unsent events live in localStorage under "studylog:<sid>" ("studylog:<sid>:<seg>" for a resumed page load)
// until the server acknowledges them, so a later flush (or the next page load, for a session that was cut off)
// retries them. No supabaseUrl = offline mode.
// Resuming (see resume_session in supabase.sql): the page adopts the existing sid and numbers its events from
// seg * SEG, so they never collide with an earlier page load's events, uploaded or not.
(() => {
  const C = window.STUDY_CONFIG || {};
  const online = !!C.supabaseUrl;
  const PREFIX = 'studylog:';
  const SEG = 100000;  // common.SEG in Python
  let sid = crypto.randomUUID ? crypto.randomUUID()   // randomUUID needs https/localhost
    : '10000000-1000-4000-8000-100000000000'.replace(/[018]/g,
        c => (c ^ crypto.getRandomValues(new Uint8Array(1))[0] & 15 >> c / 4).toString(16));
  const all = [];       // every event of this session
  const pending = [];   // {seq, payload} not yet acknowledged
  let seg = 0, seq = 0;
  const key = () => PREFIX + sid + (seg ? `:${seg}` : '');
  let chain = Promise.resolve(true);  // flushes run one after another

  async function rpc(fn, body, keepalive) {
    const r = await fetch(`${C.supabaseUrl}/rest/v1/rpc/${fn}`, {
      method: 'POST', keepalive,
      signal: AbortSignal.timeout ? AbortSignal.timeout(15000) : undefined,
      headers: {apikey: C.supabaseAnonKey, 'Content-Type': 'application/json',
                // legacy anon keys are JWTs and also go in Authorization; new sb_publishable_ keys must not
                ...(C.supabaseAnonKey.startsWith('eyJ') ? {Authorization: `Bearer ${C.supabaseAnonKey}`} : {})},
      body: JSON.stringify(body)});
    if (!r.ok) throw new Error(`${fn}: ${r.status} ${await r.text()}`);
    const t = await r.text();
    return t ? JSON.parse(t) : null;
  }

  function store(key, list) {
    try { list.length ? localStorage.setItem(key, JSON.stringify(list)) : localStorage.removeItem(key); }
    catch (e) { /* storage full or blocked: events are still in memory */ }
  }

  // Send `list` (stored under key k) in batches, dropping each batch once acknowledged. false if anything is left.
  async function send(k, list, keepalive) {
    const s = k.slice(PREFIX.length).split(':')[0];
    try {
      while (list.length) {
        const batch = list.slice(0, keepalive ? 50 : 200);  // keepalive bodies are capped at 64 KB in total
        await rpc('log_events', {p_sid: s, p_events: batch}, keepalive);
        list.splice(0, batch.length);
        store(k, list);
      }
      return true;
    } catch (e) {
      console.warn('StudyLog:', e.message);
      return false;
    }
  }

  async function flushNow(keepalive) {
    const ok = await send(key(), pending, keepalive);
    // leftovers of earlier page loads (reload, crash, closed tab)
    try {
      for (const k of Object.keys(localStorage))
        if (k.startsWith(PREFIX) && k !== key())
          await send(k, JSON.parse(localStorage.getItem(k)), keepalive);
    } catch (e) { /* storage blocked */ }
    return ok;
  }

  function flush(keepalive = false) {
    if (!online) return Promise.resolve(true);
    return chain = chain.then(() => flushNow(keepalive), () => flushNow(keepalive));
  }

  if (online) {
    setInterval(flush, 10000);
    addEventListener('pagehide', () => flush(true));
    document.addEventListener('visibilitychange', () => document.visibilityState === 'hidden' && flush(true));
  }

  window.StudyLog = {
    get sid() { return sid; },
    // "ok" | "used" (pid already has another session) | "offline" (no server configured)
    // | "error" (server unreachable: ask the participant to check their connection and retry)
    async claim(pid, device) {
      if (!online) return 'offline';
      try {
        return await rpc('claim_session', {p_pid: pid, p_sid: sid, p_device: device ?? null}) ? 'ok' : 'used';
      } catch (e) {
        console.warn('StudyLog:', e.message);
        return 'error';
      }
    },
    // null (pid not started, or offline) | {finished: true} | {sid, seg, runs_started, runs_done, blocks_done,
    // tickets, tickets_correct, stops}. Throws if the server can't be reached.
    async resume(pid) {
      return online ? rpc('resume_session', {p_pid: pid}) : null;
    },
    // continue session s as page load number g (from resume); call before the first log()
    adopt(s, g) {
      if (seq !== seg * SEG) throw new Error('adopt() after events were logged');
      sid = s; seg = g; seq = g * SEG;
    },
    log(event) {
      const e = {...event, sid, seq: seq++};
      all.push(e);
      if (online) { pending.push({seq: e.seq, payload: e}); store(key(), pending); }
    },
    flush: () => flush(),
    async finish() {
      if (!online) return true;
      if (!await flush()) return false;  // never close a session with events still unsent
      try { await rpc('finish_session', {p_sid: sid}); return true; }
      catch (e) { console.warn('StudyLog:', e.message); return false; }
    },
    all: () => all.slice(),
  };
})();
