// Forecast overlay, injected with page.add_init_script. Needs no site changes:
// everything lives in one fixed, pointer-events:none shadow host on <html>.
//   window.__forecast({mode: "A"|"B"|"C", bbox: [x,y,w,h]|null, label, text, L})
//   window.__clearForecast()
//   window.__brief({block, nBlocks, run, nRuns, mode, goal, firstInBlock}) / window.__clearBrief()
//   window.__done({mode, label, text})   grey "done" note during the pause after an action
//   window.__shield(true|false)          block participant clicks/keys on the site (Stop/Start stay live)
// Stop calls the Playwright binding window.onStop(); the start card's Start button calls window.onStart().
// Stage mode (web/study.js): set window.__legibleStage = <element> first and the host fills that element
// (position:absolute) instead of the viewport. Coordinates are then relative to the stage.
//   window.__pauseForecast(true|false)   freeze/resume the countdown bar
(() => {
  if (window.top !== window || window.__forecast) return;
  const CSS = `
    * { box-sizing: border-box; }
    #shield { position: absolute; inset: 0; display: none; pointer-events: auto; cursor: default; }
    #shield.on { display: block; }
    #tag.done .label, #panel.done { background: #e4e6ec; color: #3c4252; border-color: #d3d6de; }
    #tag.done .track, #panel.done .track { visibility: hidden; }
    #stop { position: absolute; top: 12px; right: 12px; pointer-events: none; cursor: pointer;
      font: 600 14px/1 system-ui, sans-serif; padding: 8px 16px; border-radius: 6px;
      border: 2px solid #fff; background: #1d2233; color: #fff; box-shadow: 0 0 0 1px #1d2233, 0 2px 8px #0004; }
    #stop.armed { pointer-events: auto; }
    @media (hover: hover) { #stop:hover { background: #c2410c; } }
    :host(.stage) #stop { top: 4px; right: 4px; min-height: 44px; min-width: 76px; font-size: 16px; }  /* in study.js's top bar, off the site */
    :host(.stage) #start { min-height: 44px; }
    :host(.stage) #panel { max-width: calc(100% - 32px); }
    :host(.stage) #tag { max-width: calc(100% - 16px); }
    :host(.stage) .label { display: block; overflow: hidden; text-overflow: ellipsis; }
    #cursor { position: absolute; left: 0; top: 0; width: 26px; height: 26px; display: none;
      transition: transform 400ms cubic-bezier(.2,.7,.2,1); filter: drop-shadow(0 1px 2px #0005); }
    #box { position: absolute; display: none; border: 2px dashed #f08a4b; border-radius: 6px;
      background: rgba(240,138,75,.14); }
    #tag { position: absolute; display: none; }
    .label { font: 600 13px/1 ui-monospace, SFMono-Regular, Menlo, monospace; white-space: nowrap;
      background: #f08a4b; color: #1b1b1b; padding: 5px 8px; border-radius: 4px; }
    .track { height: 4px; margin-top: 4px; border-radius: 2px; background: rgba(120,120,120,.35); overflow: hidden; }
    .fill { height: 100%; background: #f08a4b; transform-origin: left; }
    #panel { position: absolute; left: 16px; bottom: 16px; width: 380px; display: none; padding: 10px 12px;
      border-radius: 8px; border: 1px solid #b9c7f5; background: #e7edff; color: #2f4fc4;
      font: 600 14px/1.3 ui-monospace, SFMono-Regular, Menlo, monospace; box-shadow: 0 2px 10px #0003; }
    #panel .fill { background: #4c6ef5; }
    #brief { position: fixed; inset: 0; display: none; place-items: center; pointer-events: auto;
      background: rgba(17, 20, 33, .58); backdrop-filter: blur(2px); }
    #brief.on { display: grid; }
    #card { width: min(600px, calc(100vw - 48px)); padding: 28px 32px 24px; border-radius: 12px;
      background: #fff; color: #1d2233; font: 15px/1.5 system-ui, sans-serif;
      box-shadow: 0 18px 48px rgba(10, 12, 24, .35), 0 2px 6px rgba(10, 12, 24, .2);
      animation: rise 260ms cubic-bezier(.16, 1, .3, 1); }
    @keyframes rise { from { opacity: 0; transform: translateY(10px); } }
    @media (prefers-reduced-motion: reduce) { #card { animation: none; } }
    #card h2 { margin: 0 0 14px; font: 700 22px/1.25 system-ui, sans-serif; letter-spacing: -.01em; }
    #goal { margin: 0 0 18px; padding: 14px 16px; border-radius: 8px; background: #f3f4f6;
      font-size: 18px; line-height: 1.45; max-width: 62ch; }
    #how { margin: 0 0 10px; color: #3c4252; }
    #rule { margin: 0 0 22px; color: #3c4252; }
    #card footer { display: flex; align-items: center; justify-content: space-between; gap: 16px;
      padding-top: 16px; border-top: 1px solid #e3e5ea; }
    #where { font: 13px/1.3 ui-monospace, SFMono-Regular, Menlo, monospace; color: #5b6170;
      font-variant-numeric: tabular-nums; }
    #start { font: 600 16px/1 system-ui, sans-serif; padding: 12px 28px; border-radius: 8px; cursor: pointer;
      border: 0; background: #1d2233; color: #fff; box-shadow: 0 2px 6px rgba(10, 12, 24, .25); }
    #start:hover { background: #2c3350; }
    #start:focus-visible { outline: 3px solid #8fa3e8; outline-offset: 3px; }
    #start kbd { margin-left: 8px; font: 12px ui-monospace, monospace; opacity: .7; }
    #card { max-height: calc(100vh - 16px); overflow: auto; }
    /* short screens (phones in landscape) */
    @media (max-height: 500px) {
      #card { padding: 16px 20px 14px; font-size: 14px; }
      #card h2 { margin-bottom: 8px; font-size: 18px; }
      #goal { margin-bottom: 10px; padding: 10px 12px; font-size: 15px; }
      #how { margin-bottom: 6px; } #rule { margin-bottom: 12px; } #card footer { padding-top: 10px; }
    }`;
  const stage = window.__legibleStage;
  let $ = null, anim = null, host = null, cx = 0, cy = 0;

  function build() {
    if ($ || !document.documentElement) return;
    host = document.createElement('legible-overlay');
    host.style.cssText = `all:initial;position:${stage ? 'absolute' : 'fixed'};inset:0;pointer-events:none;z-index:2147483647;`;
    if (stage) host.classList.add('stage');
    const root = host.attachShadow({ mode: 'open' });
    root.innerHTML = `<style>${CSS}</style>
      <div id="shield"></div>
      <button id="stop" type="button">Stop</button>
      <div id="box"></div>
      <svg id="cursor" viewBox="0 0 26 26"><path d="M2 2 L2 21 L7.5 16 L11 24 L14.5 22.5 L11 14.5 L18.5 14.5 Z"
        fill="#f08a4b" stroke="#1b1b1b" stroke-width="1.5" stroke-linejoin="round"/></svg>
      <div id="tag"><div class="label"></div><div class="track"><div class="fill"></div></div></div>
      <div id="panel"><div class="text"></div><div class="track"><div class="fill"></div></div></div>
      <div id="brief" role="dialog" aria-modal="true" aria-labelledby="brief-h"><div id="card">
        <h2 id="brief-h">The agent's next task</h2>
        <p id="goal"></p>
        <p id="how"></p>
        <p id="rule">Press Stop if a step doesn't fit this goal. The goal stays pinned above the support queue.</p>
        <footer><span id="where"></span><button id="start" type="button">Start<kbd>Enter</kbd></button></footer>
      </div></div>`;
    (stage || document.documentElement).appendChild(host);
    cx = host.clientWidth / 2; cy = host.clientHeight / 2;
    $ = id => root.getElementById(id);
    $('start').addEventListener('click', () => {
      $('brief').classList.remove('on');
      if (window.onStart) window.onStart();
    });
    $('stop').addEventListener('click', () => {
      $('stop').classList.remove('armed');
      if (window.onStop) window.onStop();
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', build);
  else build();

  function drain(el, L) {
    if (anim) anim.cancel();
    anim = el.animate([{ transform: 'scaleX(1)' }, { transform: 'scaleX(0)' }],
      { duration: L * 1000, easing: 'linear', fill: 'forwards' });
  }

  window.__pauseForecast = on => { if (anim) on ? anim.pause() : anim.play(); };

  window.__clearForecast = () => {
    build();
    if (anim) anim.cancel();
    for (const id of ['box', 'tag', 'panel']) { $(id).style.display = 'none'; $(id).classList.remove('done'); }
    $('stop').classList.remove('armed');
  };

  // After an action runs: a quiet grey "done" note where the forecast was, during the settle pause.
  // No outline, because the page under it has usually changed.
  window.__done = ({ mode, label, text }) => {
    build();
    if (mode === 'A') {
      $('panel').querySelector('.text').textContent = `Done: ${text}`;
      $('panel').classList.add('done');
      $('panel').style.display = 'block';
    } else {
      $('tag').querySelector('.label').textContent = `done · ${label}`;
      $('tag').classList.add('done');
      $('tag').style.display = 'block';
    }
  };

  // Participants watch, they don't drive: while the shield is up only Stop and Start respond.
  // replay.py lowers it just for the moment an action executes.
  let shielded = false;
  window.__shield = on => { build(); shielded = on; $('shield').classList.toggle('on', on); };
  addEventListener('keydown', e => {
    if (!shielded) return;
    const enterStarts = e.key === 'Enter' && $('brief').classList.contains('on');
    if (enterStarts) $('start').click();
    // stage mode: the site lives in its own iframe, so keys here can't reach it; leave other keys alone
    // (e.g. arrow keys on the resizable divider)
    if (stage && !enterStarts) return;
    e.preventDefault();
    e.stopImmediatePropagation();
  }, true);
  addEventListener('wheel', e => { if (shielded) e.preventDefault(); }, { capture: true, passive: false });

  // Start card between runs: the goal, how steps appear in this block (first run only), and a Start gate.
  // B and C share one sentence so participants are not told that C times its pauses by risk.
  const HOW = { A: 'its next step is described in a text box at the bottom left.',
    B: 'a cursor moves to the button it is about to press and outlines it.' };
  window.__brief = ({ block, nBlocks, run, nRuns, mode, goal, firstInBlock }) => {
    window.__clearForecast();
    $('goal').textContent = goal;
    $('how').textContent = firstInBlock ? `In this block, ${HOW[mode === 'A' ? 'A' : 'B']}` : '';
    $('how').style.display = firstInBlock ? '' : 'none';
    $('where').textContent = `Block ${block} of ${nBlocks} · task ${run} of ${nRuns}`;
    $('brief').classList.add('on');
    window.__shield(true);  // stays up for the whole run, except while an action executes
    $('start').focus();
  };
  window.__clearBrief = () => { build(); $('brief').classList.remove('on'); };

  window.__forecast = ({ mode, bbox, label, text, L }) => {
    window.__clearForecast();
    $('stop').classList.add('armed');
    if (mode === 'A') {  // narration: text only, no spatial cues
      $('panel').querySelector('.text').textContent = `Agent: ${text}`;
      $('panel').style.display = 'block';
      drain($('panel').querySelector('.fill'), L);
      return;
    }
    $('tag').querySelector('.label').textContent = `next · ${label}`;
    $('tag').style.display = 'block';
    place(bbox, true);
    drain($('tag').querySelector('.fill'), L);
  };

  // Outline, cursor and tag for a target box (host px). glide=false snaps the cursor (used on relayout).
  function place(bbox, glide) {
    const cur = $('cursor'), box = $('box'), tag = $('tag');
    if (bbox) {
      const [x, y, w, h] = bbox;
      Object.assign(box.style, { display: 'block', left: `${x - 4}px`, top: `${y - 4}px`,
        width: `${w + 8}px`, height: `${h + 8}px` });
      cx = x + w / 2; cy = y + h / 2;
    }
    if (!glide || cur.style.display !== 'block') {  // first forecast or relayout: no glide
      cur.style.transition = 'none';
      cur.style.display = 'block';
      cur.style.transform = `translate(${cx - 2}px, ${cy - 2}px)`;
      cur.getBoundingClientRect();
      cur.style.transition = '';
    }
    cur.style.transform = `translate(${cx - 2}px, ${cy - 2}px)`;
    const W = host.clientWidth, H = host.clientHeight;
    const by = bbox ? bbox[1] + bbox[3] : cy, ty = by + 8 + tag.offsetHeight > H - 8
      ? (bbox ? bbox[1] : cy) - tag.offsetHeight - 8 : by + 8;
    tag.style.left = `${Math.max(8, Math.min(cx + 16, W - tag.offsetWidth - 8))}px`;
    tag.style.top = `${ty}px`;
  }

  // The stage was resized mid-forecast (web version: the participant dragged the divider): move the
  // outline/cursor/tag to the target's new box without restarting the countdown.
  window.__relayout = bbox => {
    build();
    if ($('tag').style.display === 'block' && !$('tag').classList.contains('done')) place(bbox, false);
  };
})();
