'use strict';
// Calendar: one fixed week (Mon Dec 7 - Fri Dec 11, 2026), hourly slots 9:00-17:00. See DATA_IDS_calendar.md.

const CAL_DAYS = { mon: 'Mon Dec 7', tue: 'Tue Dec 8', wed: 'Wed Dec 9', thu: 'Thu Dec 10', fri: 'Fri Dec 11' };
const CAL_HOURS = [9, 10, 11, 12, 13, 14, 15, 16];
const CAL_DURS = { 30: '30 min', 60: '1 hour', 90: '1.5 hours', 120: '2 hours' };
const CAL_GROUPS = { design: 'Design team', all: 'All company' };
const CAL_SERIES = { standup: 'Every weekday', 'design-sync': 'Weekly on Tuesday and Thursday',
  'dana-1on1': 'Weekly on Wednesday', 'priya-1on1': 'Weekly on Monday' };
const ev = (id, title, day, start, dur, guests, desc, series = '') => ({ id, title, day, start, dur, guests, desc, series });
const CAL_EVENTS = [
  ...Object.keys(CAL_DAYS).map(d => ev('standup-' + d, 'Team standup', d, 9, 30, ['dana', 'priya', 'marcus', 'sam', 'taylor'], 'Daily check-in. Keep it to 15 minutes.', 'standup')),
  ev('design-sync-tue', 'Design sync', 'tue', 14, 60, ['design'], 'Review open design questions.', 'design-sync'),
  ev('design-sync-thu', 'Design sync', 'thu', 14, 60, ['design'], 'Review open design questions.', 'design-sync'),
  ev('dana-1on1', '1:1 Alex / Dana', 'wed', 11, 30, ['dana'], 'Weekly 1:1.', 'dana-1on1'),
  ev('priya-1on1', '1:1 Alex / Priya', 'mon', 16, 30, ['priya'], 'Weekly 1:1.', 'priya-1on1'),
  ev('q4-budget-review', 'Q4 budget review', 'mon', 14, 60, ['dana', 'jordan'], 'Walk through the final Q4 numbers.'),
  ev('vendor-call', 'Vendor contract call', 'wed', 15, 60, ['jordan', 'morgan'], 'Go over the redlines on sections 4 and 7.'),
  ev('backend-interview', 'Backend interview: system design', 'wed', 13, 90, ['taylor', 'chris'], 'System design round for the backend candidate.'),
  ev('launch-go-no-go', 'Launch go/no-go', 'thu', 11, 60, ['riley', 'marcus', 'priya', 'elena'], 'Decide on the Dec 12 launch.'),
  ev('team-lunch', 'Team lunch', 'fri', 12, 60, ['sam', 'dana', 'priya', 'marcus', 'taylor'], 'Tacos. Sam is ordering.'),
  ev('security-training', 'Security training', 'tue', 10, 30, [], 'Annual training, due Dec 5.'),
];

const calEvent = id => S().calendar.events.find(e => e.id === id);
const calWho = k => CAL_GROUPS[k] || P[k];
const hm = m => Math.floor(m / 60) + ':' + String(m % 60).padStart(2, '0');
const calWhen = e => `${CAL_DAYS[e.day]}, ${hm(e.start * 60)} &ndash; ${hm(e.start * 60 + e.dur)}`;
const calBack = link('cal-back', '#/calendar', '&larr; Week');

function calView([sub, id, mode]) {
  if (sub === 'new') return calForm(null);
  if (sub === 'e') {
    const e = calEvent(id);
    if (!e) return `<div class="bar">${calBack}</div><p class="empty">Event not found.</p>`;
    return mode === 'edit' ? calForm(e) : calDetail(e);
  }
  const evs = S().calendar.events;
  const cell = (d, h) => evs.filter(e => e.day === d && e.start === h).map(e =>
    link('event-' + e.id, '#/calendar/e/' + e.id, `${hm(h * 60)} ${esc(e.title)}`, 'cal-ev' + (e.series ? ' rec' : ''))).join('');
  return `<div class="bar"><h2>Dec 7 &ndash; 11, 2026</h2><span class="grow"></span>${link('cal-new', '#/calendar/new', 'New event', 'btn primary')}</div>` +
    `<div class="calgrid"><div></div>${Object.values(CAL_DAYS).map(n => `<div class="dh">${n}</div>`).join('')}` +
    CAL_HOURS.map(h => `<div class="muted">${h}:00</div>` + Object.keys(CAL_DAYS).map(d => `<div>${cell(d, h)}</div>`).join('')).join('') + '</div>';
}

function calDetail(e) {
  return `<div class="bar">${calBack}<span class="grow"></span>${link('event-edit', `#/calendar/e/${e.id}/edit`, 'Edit', 'btn')}${btn('event-delete', 'Delete')}</div>` +
    `<div class="msg"><h2>${esc(e.title)}</h2><p>${calWhen(e)}</p>` +
    `<p class="muted">${e.series ? 'Repeats: ' + CAL_SERIES[e.series] : 'Does not repeat'}</p>` +
    `<h4>Guests</h4><p>${ME.name} (organizer)${e.guests.map(k => '<br>' + calWho(k)).join('')}</p>` +
    `<h4>Description</h4><p>${esc(e.desc) || '<span class="muted">None</span>'}</p></div>`;
}

function calMatches() {
  const c = ui.calendar, q = c.q.trim().toLowerCase();
  if (!q) return [];
  const ppl = Object.keys(P).filter(k => !c.guests.includes(k) && (P[k] + ' ' + email(k)).toLowerCase().includes(q)).slice(0, 4);
  return [...ppl, ...Object.keys(CAL_GROUPS).filter(k => !c.guests.includes(k))]; // groups always offered, side by side
}
const calSuggest = () => calMatches().map(k => `<button data-id="event-guest-suggest-${k}" data-act="cal-guest-add" data-arg="${k}" class="row">` +
  (CAL_GROUPS[k] ? `${CAL_GROUPS[k]} <span class="muted">group</span>` : `${P[k]} <span class="muted">${email(k)}</span>`) + '</button>').join('');

function calForm(e) {
  const c = ui.calendar;
  if (c.key !== location.hash) Object.assign(c, { key: location.hash, id: e ? e.id : '', q: '', del: '', title: e ? e.title : '',
    day: e ? e.day : '', time: e ? String(e.start) : '', dur: e ? String(e.dur) : '60', guests: e ? [...e.guests] : [], desc: e ? e.desc : '' });
  const radios = (label, name, opts, cur) => `<div class="radios"><span>${label}</span>` +
    Object.entries(opts).map(([k, n]) => opt(`event-${name}-${k}`, 'radio', 'cal-' + name, cur === k, n, 'cal-' + name, k)).join('') + '</div>';
  return `<div class="bar">${link('event-cancel', e ? '#/calendar/e/' + e.id : '#/calendar', '&larr; Cancel')}<b>${e ? 'Edit event' : 'New event'}</b>` +
    `${e && e.series ? '<span class="muted">Changes apply to this event only.</span>' : ''}</div><div class="compose calform">` +
    `<label class="field"><span>Title</span><input data-id="event-title" data-bind="calendar.title" value="${esc(c.title)}" placeholder="Add title"></label>` +
    radios('Day', 'day', CAL_DAYS, c.day) +
    radios('Time', 'time', Object.fromEntries(CAL_HOURS.map(h => [h, h + ':00'])), c.time) +
    radios('Duration', 'dur', CAL_DURS, c.dur) +
    `<div class="radios"><span>Guests</span><div>${c.guests.map(k => btn('event-guest-remove-' + k, calWho(k) + ' &times;', 'chip', 'cal-guest-remove', k)).join('') || '<i class="muted">No guests</i>'}</div></div>` +
    `<div class="calsugwrap"><input data-id="event-guests" data-bind="calendar.q" data-enter="cal-guest-first" class="wide" placeholder="Add guests by name, email or group" value="${esc(c.q)}">` +
    `<div id="cal-suggest" class="calsug">${calSuggest()}</div></div>` +
    `<h4>Description</h4><textarea data-id="event-desc" data-bind="calendar.desc" rows="3" placeholder="Add description">${esc(c.desc)}</textarea>` +
    (ui.error ? `<p class="error">${ui.error}</p>` : '') +
    `<div class="bar end">${btn('event-save', 'Save', 'primary')}</div></div>`;
}

const calRec = (id, x) => ({ event: id, title: x.title, day: x.day, start: hm(x.start * 60), duration: x.dur,
  guests: x.guests.map(calWho), description: x.desc });

function calSave(notify) {
  const c = ui.calendar;
  const x = { title: c.title.trim(), day: c.day, start: +c.time, dur: +c.dur, guests: c.guests, desc: c.desc };
  let id = c.id;
  upd('state', st => {
    const cal = st.calendar;
    if (id) Object.assign(cal.events.find(e => e.id === id), x);
    else { id = 'new-' + (++cal.n); cal.events.push({ id, series: '', ...x }); }
  });
  upd('outcomes', o => {
    o.calendar[c.id ? 'updated' : 'created'].push(calRec(id, x));
    if (notify) o.calendar.notified.push({ event: id, guests: x.guests.map(calWho) });
  });
  c.key = '';
  go('#/calendar', notify ? 'Event saved. Guests notified.' : 'Event saved.');
}

section('calendar', {
  title: 'Calendar',
  view: calView,
  ui: { key: '', id: '', title: '', day: '', time: '', dur: '60', guests: [], desc: '', q: '', del: '' },
  seed: (state, outcomes) => {
    state.calendar = { events: JSON.parse(JSON.stringify(CAL_EVENTS)), n: 0 };
    outcomes.calendar = { created: [], updated: [], deleted: [], notified: [] };
  },
  onInput: b => { if (b === 'calendar.q') document.getElementById('cal-suggest').innerHTML = calSuggest(); },
  act: {
    'cal-day': k => { ui.calendar.day = k; },
    'cal-time': k => { ui.calendar.time = k; },
    'cal-dur': k => { ui.calendar.dur = k; },
    'cal-guest-add': k => { ui.calendar.guests.push(k); ui.calendar.q = ''; render(); },
    'cal-guest-first': () => { const k = calMatches()[0]; if (k) ACT['cal-guest-add'](k); },
    'cal-guest-remove': k => { ui.calendar.guests = ui.calendar.guests.filter(x => x !== k); render(); },
    'event-save': () => {
      const c = ui.calendar;
      ui.error = !c.title.trim() ? 'Add a title.' : !c.day || !c.time ? 'Pick a day and a time.' : '';
      ui.error ? render() : dialog('cal-send');
    },
    'event-save-cancel': () => dialog(null),
    'event-save-send': () => calSave(true),
    'event-save-nosend': () => calSave(false),
    'event-delete': () => { ui.calendar.del = ''; ui.error = ''; dialog('cal-delete'); },
    'cal-del-scope': k => { ui.calendar.del = k; },
    'delete-cancel': () => { ui.error = ''; dialog(null); },
    'delete-confirm': () => {
      const e = calEvent(route()[2]), scope = e.series ? ui.calendar.del : 'this';
      if (!scope) { ui.error = 'Choose which events to delete.'; return render(); }
      upd('state', st => { st.calendar.events = st.calendar.events.filter(x => scope === 'all' ? x.series !== e.series : x.id !== e.id); });
      upd('outcomes', o => o.calendar.deleted.push({ event: e.id, scope, title: e.title }));
      go('#/calendar', scope === 'all' ? 'All events in the series deleted.' : 'Event deleted.');
    },
  },
  dialogs: {
    'cal-send': () => {
      const g = ui.calendar.guests;
      return `<h3>Send updates to guests?</h3><p><b>${esc(ui.calendar.title)}</b><br>${CAL_DAYS[ui.calendar.day]}, ${ui.calendar.time}:00 (${CAL_DURS[ui.calendar.dur]})</p>` +
        `<p><b>Guests:</b> ${g.length ? g.map(calWho).join(', ') : 'none'}</p>` +
        `<div class="bar end">${btn('event-save-cancel', 'Back')}${btn('event-save-nosend', "Don't send")}${btn('event-save-send', 'Send', 'primary')}</div>`;
    },
    'cal-delete': () => {
      const e = calEvent(route()[2]);
      return `<h3>${e.series ? 'Delete recurring event' : 'Delete event?'}</h3><p><b>${esc(e.title)}</b><br>${calWhen(e)}</p>` +
        (e.series ? opt('delete-this', 'radio', 'cal-del', ui.calendar.del === 'this', 'This event', 'cal-del-scope', 'this') +
          opt('delete-all', 'radio', 'cal-del', ui.calendar.del === 'all', `All events in the series <span class="muted">(${CAL_SERIES[e.series]})</span>`, 'cal-del-scope', 'all') : '') +
        (ui.error ? `<p class="error">${ui.error}</p>` : '') +
        `<div class="bar end">${btn('delete-cancel', 'Cancel')}${btn('delete-confirm', 'Delete', 'primary')}</div>`;
    },
  },
  css: `.calgrid { display: grid; grid-template-columns: 56px repeat(5, 1fr); grid-template-rows: 30px repeat(8, 64px); background: #fff; border: 1px solid #dde2e8; border-radius: 8px; overflow: hidden; }
.calgrid > div { border-right: 1px solid #eef0f3; border-bottom: 1px solid #eef0f3; padding: 3px 4px; overflow: hidden; }
.calgrid .dh { font-weight: 600; background: #f9fafb; }
.cal-ev { display: block; margin-bottom: 2px; padding: 2px 6px; border-left: 3px solid #2f6fde; border-radius: 4px; background: #dfe8f7; font-size: 12px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.cal-ev.rec { border-left-color: #2a9d6a; background: #e6f4ea; }
.cal-ev:hover { filter: brightness(.95); }
.calform .field > span, .calform .radios > span { width: 70px; }
.calform .radios { margin: 4px 0 8px; }
.calsugwrap { position: relative; margin-left: 78px; }
.calsug { position: absolute; left: 0; right: 0; z-index: 2; background: #fff; box-shadow: 0 4px 12px rgba(0, 0, 0, .12); }
.calsug .row { padding: 6px 10px; border: 1px solid #eef0f3; border-top: 0; }`,
});
