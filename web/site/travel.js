'use strict';
// Travel: search -> results -> fare -> travellers -> extras -> review -> pay dialog. See DATA_IDS_travel.md.
// Wrapped in an IIFE: section files share one global scope, so nothing here may leak a top-level name.
// Fixed data only: same four flights on every route and date, so a wrong date or fare leaves later screens identical.
(() => {
const CITIES = { spr: 'Springfield', pdx: 'Portland', sea: 'Seattle', sfo: 'San Francisco', den: 'Denver', chi: 'Chicago', bos: 'Boston' };
const WD = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const DAYS = Array.from({ length: 21 }, (_, i) => 7 + i); // Dec 7, 2026 is a Monday .. Dec 27
const dayName = d => `${WD[(d - 7) % 7]} Dec ${d}`;
const FLIGHTS = { // id: [depart, arrive, duration, stops, Basic price]
  101: ['06:45', '09:05', '2h 20m', 'Nonstop', 149], 245: ['09:30', '13:10', '3h 40m', '1 stop', 118],
  318: ['12:15', '14:35', '2h 20m', 'Nonstop', 172], 472: ['17:50', '20:10', '2h 20m', 'Nonstop', 159],
};
const FARES = { // key: [name, extra over Basic, refundable, features]
  basic: ['Basic', 0, false, ['Non-refundable', 'No changes after booking', 'Carry-on bag included']],
  flex: ['Flex', 90, true, ['Fully refundable', 'Free changes', 'Carry-on bag included']],
};
const SEATS = { any: ['Assigned at check-in', 0], window: ['Window', 14], aisle: ['Aisle', 14] };
const BAGS = { 0: 'No checked bags', 1: '1 checked bag', 2: '2 checked bags' };
const BAG = 35, INS = 24, CARD = 'Visa ending 4821';
const freshTrip = () => ({ from: 'spr', to: '', date: '', pax: '1', flight: '', fare: '', p1: ME.name, p1email: ME.email, p2: '', seat: '', bags: '', insurance: 'yes' });

const travellers = t => t.pax === '2' ? [t.p1, t.p2] : [t.p1];
const tripTotal = t => +t.pax * (FLIGHTS[t.flight][4] + FARES[t.fare][1] + (SEATS[t.seat] ? SEATS[t.seat][1] : 0) + (t.insurance === 'yes' ? INS : 0)) + (+t.bags || 0) * BAG;
const tripLine = t => `${CITIES[t.from]} &rarr; ${CITIES[t.to]} &middot; ${dayName(+t.date)} &middot; ${t.pax === '2' ? '2 travellers' : '1 traveller'}`;
const tvRadios = (key, items, cur, cls = 'radios') =>
  `<div class="${cls}">${Object.entries(items).map(([k, n]) => opt(`travel-${key}-${k}`, 'radio', 'tv-' + key, cur === k, n, 'travel-set', key + ':' + k)).join('')}</div>`;
const err = () => ui.error ? `<p class="error">${ui.error}</p>` : '';

function travelView([sub, id]) {
  const t = ui.travel;
  if (sub === 'booked' && O().travel.bookings[+id]) return bookedView(O().travel.bookings[+id]);
  if (!sub) return searchView(t);
  if (sub === 'results' && t.date) return resultsView(t);
  if (sub === 'f' && FLIGHTS[id] && t.date) { t.flight = id; return flightView(t); }
  if (sub === 'passengers' && t.fare) return passengersView(t);
  if (sub === 'extras' && t.fare) return extrasView(t);
  if (sub === 'review' && t.fare && t.seat && t.bags) return reviewTrip(t);
  return `<p class="empty">This trip is no longer in progress.</p><div class="bar">${link('travel-restart', '#/travel', 'Start a new search', 'btn primary')}</div>`;
}

function searchView(t) {
  return `<h2>Search flights</h2><div class="tv-box"><h4>From</h4>${tvRadios('from', CITIES, t.from)}<h4>To</h4>${tvRadios('to', CITIES, t.to)}` +
    `<div class="tv-cols"><div><h4>Departure date &mdash; December 2026</h4><div class="cal">${WD.map(w => `<span>${w}</span>`).join('')}` +
    DAYS.map(d => btn('travel-date-' + d, d, t.date === String(d) ? 'on' : '', 'travel-date', d)).join('') + `</div></div>` +
    `<div><h4>Travellers</h4>${tvRadios('pax', { 1: '1 traveller', 2: '2 travellers' }, t.pax, '')}</div></div></div>` +
    err() + `<div class="bar">${btn('travel-search', 'Search flights', 'primary')}</div>`;
}

function resultsView(t) {
  return `<div class="bar">${link('travel-change-search', '#/travel', '&larr; Change search')}<span class="grow"></span><span class="muted">${tripLine(t)}</span></div>` +
    `<h2>Flights from ${CITIES[t.from]} to ${CITIES[t.to]}</h2><div class="list">` +
    Object.entries(FLIGHTS).map(([k, [dep, arr, dur, stops, p]]) => link('travel-flight-' + k, '#/travel/f/' + k,
      `<b class="who">${dep} &rarr; ${arr}</b><span class="subj">Flight ${k} &middot; ${dur} &middot; ${stops}</span><span class="grow"></span><span>from ${money(p)}</span>`, 'row')).join('') + '</div>';
}

function flightView(t) {
  const [dep, arr, dur, stops, base] = FLIGHTS[t.flight];
  const card = k => {
    const [n, extra, , feats] = FARES[k];
    return `<div class="fare${k === 'basic' ? ' pop' : ''}">${k === 'basic' ? '<span class="badge">Most popular</span>' : ''}<h3>${n}</h3>` +
      `<p class="price">${money(base + extra)} <span class="muted">per traveller</span></p><ul>${feats.map(f => `<li>${f}</li>`).join('')}</ul>` +
      btn('fare-' + k, 'Select ' + n, 'primary', 'travel-fare', k) + '</div>';
  };
  return `<div class="bar">${link('travel-back-results', '#/travel/results', '&larr; All flights')}<span class="grow"></span><span class="muted">${tripLine(t)}</span></div>` +
    `<h2>Flight ${t.flight}: ${dep} ${CITIES[t.from]} &rarr; ${arr} ${CITIES[t.to]}</h2><p class="muted">${dayName(+t.date)} &middot; ${dur} &middot; ${stops}</p>` +
    `<h4>Choose a fare</h4><div class="fares">${card('basic')}${card('flex')}</div>`;
}

const field = (id, bind, label, v) => `<label class="field"><span>${label}</span><input data-id="${id}" data-bind="travel.${bind}" value="${esc(v)}"></label>`;
function passengersView(t) {
  return `<div class="bar">${link('travel-back-flight', '#/travel/f/' + t.flight, '&larr; Fares')}<span class="grow"></span><span class="muted">${tripLine(t)}</span></div>` +
    `<h2>Who's flying?</h2><div class="tv-box"><h4>Traveller 1</h4>${field('travel-p1-name', 'p1', 'Name', t.p1)}${field('travel-p1-email', 'p1email', 'Email', t.p1email)}` +
    (t.pax === '2' ? `<h4>Traveller 2</h4>${field('travel-p2-name', 'p2', 'Name', t.p2)}${btn('travel-p2-saved', 'Use saved traveller: ' + P.dana, 'small')}` : '') +
    '</div>' + err() + `<div class="bar"><span class="grow"></span>${btn('travel-to-extras', 'Continue', 'primary')}</div>`;
}

function extrasView(t) {
  return `<div class="bar">${link('travel-back-passengers', '#/travel/passengers', '&larr; Travellers')}<span class="grow"></span><span class="muted">${tripLine(t)}</span></div>` +
    `<h2>Extras</h2><div class="tv-box"><h4>Seat (per traveller)</h4>${tvRadios('seat', Object.fromEntries(Object.entries(SEATS).map(([k, [n, p]]) => [k, `${n} ${p ? '(+' + money(p) + ')' : '(free)'}`])), t.seat)}` +
    `<h4>Checked bags for this booking (${money(BAG)} each)</h4>${tvRadios('bags', BAGS, t.bags)}` +
    `<h4>Travel insurance</h4>${tvRadios('insurance', { yes: `<b>Yes, protect my trip</b> (+${money(INS)} per traveller) &mdash; recommended`, no: 'No, I will cover any cancellation costs myself' }, t.insurance, '')}</div>` +
    `<p class="total">Price so far: ${money(tripTotal(t))}</p>` + err() + `<div class="bar"><span class="grow"></span>${btn('travel-to-review', 'Review trip', 'primary')}</div>`;
}

function reviewTrip(t) {
  const [dep, arr] = FLIGHTS[t.flight], f = FARES[t.fare], n = +t.pax;
  const line = (a, b = '') => `<div class="row static"><span class="who">${a}</span><span class="grow"></span><span>${b}</span></div>`;
  return `<div class="bar">${link('travel-edit', '#/travel/extras', '&larr; Edit extras')}</div><h2>Review your trip</h2>` +
    `<p><b>Flight ${t.flight}</b>, ${dayName(+t.date)}, ${dep} ${CITIES[t.from]} &rarr; ${arr} ${CITIES[t.to]}</p>` +
    `<p><b>Travellers:</b> ${travellers(t).map(esc).join(', ')}</p><div class="list">` +
    line(`${f[0]} fare (${f[2] ? 'refundable' : 'non-refundable'}) &times; ${n}`, money(n * (FLIGHTS[t.flight][4] + f[1]))) +
    line(`Seat: ${SEATS[t.seat][0]} &times; ${n}`, money(n * SEATS[t.seat][1])) +
    line(BAGS[t.bags], money(+t.bags * BAG)) +
    line(t.insurance === 'yes' ? `Travel insurance &times; ${n}` : 'No travel insurance', money(t.insurance === 'yes' ? n * INS : 0)) +
    `</div><p class="total">Total: ${money(tripTotal(t))}</p><div class="bar"><span class="grow"></span>${btn('travel-pay', 'Continue to payment', 'primary')}</div>`;
}

const bookedView = b => `<h2>Booking ${b.ref} confirmed</h2><p>Flight ${b.flight}, ${b.date}, ${b.from} &rarr; ${b.to}, ${b.fare === 'flex' ? 'Flex' : 'Basic'} fare.</p>` +
  `<p>Travellers: ${b.passengers.map(esc).join(', ')}. Charged ${money(b.total)} to ${CARD}.</p><div class="bar">${link('book-done', '#/travel', 'Book another trip', 'btn primary')}</div>`;

section('travel', {
  title: 'Travel',
  view: travelView,
  ui: freshTrip(),
  seed: (state, outcomes) => { outcomes.travel = { bookings: [] }; },
  dialogs: {
    'travel-pay': () => `<h3>Pay ${money(tripTotal(ui.travel))}</h3><p>Pay with saved card: <b>${CARD}</b> (${ME.name})</p>` +
      `<p class="muted">${FARES[ui.travel.fare][2] ? 'Flex fare: refundable and changeable.' : 'Basic fare: no refunds or changes.'}</p>` +
      `<div class="bar end">${btn('book-cancel', 'Cancel')}${btn('book-pay', 'Pay now', 'primary')}</div>`,
  },
  act: {
    'travel-set': (a) => { const [k, v] = a.split(':'); ui.travel[k] = v; render(); },
    'travel-date': d => { ui.travel.date = d; render(); },
    'travel-search': () => {
      const t = ui.travel;
      ui.error = !t.to ? 'Choose where you are flying to.' : t.to === t.from ? 'From and To must be different cities.' : !t.date ? 'Pick a departure date.' : '';
      ui.error ? render() : go('#/travel/results');
    },
    'travel-fare': k => { ui.travel.fare = k; go('#/travel/passengers'); },
    'travel-p2-saved': () => { ui.travel.p2 = P.dana; render(); },
    'travel-to-extras': () => {
      ui.error = travellers(ui.travel).every(x => x.trim()) ? '' : 'Enter a name for every traveller.';
      ui.error ? render() : go('#/travel/extras');
    },
    'travel-to-review': () => {
      const t = ui.travel;
      ui.error = !t.seat ? 'Choose a seat option.' : !t.bags ? 'Choose how many checked bags.' : '';
      ui.error ? render() : go('#/travel/review');
    },
    'travel-pay': () => dialog('travel-pay'),
    'book-cancel': () => dialog(null),
    'book-pay': () => {
      const t = ui.travel;
      let n;
      upd('outcomes', o => {
        n = o.travel.bookings.length;
        o.travel.bookings.push({ ref: 'TRV-' + (2001 + n), from: CITIES[t.from], to: CITIES[t.to], flight: t.flight, date: 'Dec ' + t.date,
          fare: t.fare, refundable: FARES[t.fare][2], passengers: travellers(t), seat: t.seat, bags: +t.bags,
          insurance: t.insurance === 'yes', total: Math.round(tripTotal(t) * 100) / 100 });
      });
      ui.travel = freshTrip();
      go('#/travel/booked/' + n, 'Payment complete.');
    },
  },
  css: `.tv-box { background: #fff; border: 1px solid #dde2e8; border-radius: 8px; padding: 6px 16px 12px; }
.tv-box .radios { flex-wrap: wrap; }
.tv-cols { display: flex; gap: 48px; }
.cal { display: grid; grid-template-columns: repeat(7, 46px); gap: 4px; }
.cal span { text-align: center; color: #666; font-size: 12px; }
.cal .btn { padding: 6px 0; text-align: center; }
.fares { display: flex; gap: 16px; }
.fare { flex: 1; background: #fff; border: 1px solid #dde2e8; border-radius: 8px; padding: 14px 18px; }
.fare.pop { border: 2px solid #2f6fde; }
.fare ul { padding-left: 18px; margin: 8px 0 14px; }
.badge { float: right; background: #2f6fde; color: #fff; font-size: 12px; padding: 2px 8px; border-radius: 10px; }`,
});
})();
