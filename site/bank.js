'use strict';
// Bank section (#/bank): accounts, payees, pay/transfer form -> review -> confirm dialog (pay-confirm commits).
// Deterministic; see DATA_IDS_bank.md. Wrapped in a block so names don't collide with other section files.
(() => {
const ACCOUNTS = { checking: ['Checking', '4821', 4250], savings: ['Savings', '7730', 12600] };
const pe = (id, name, kind, detail, last = '') => ({ id, name, kind, detail, last });
const PAYEES = [
  pe('dana-ortiz', 'Dana Ortiz', 'Person', 'dana.ortiz@example.com', 'Nov 21, $45.00'),
  pe('dana-ortega', 'Dana Ortega', 'Person', 'd.ortega@example.net', 'Oct 30, $120.00'),
  pe('city-water', 'City Water', 'Utility', 'Account ending 3318', 'Nov 28, $64.20'),
  pe('city-water-sewer', 'City Water & Sewer', 'Utility', 'Account ending 3381', 'Sep 29, $58.10'),
  pe('maple-rentals', 'Maple Street Rentals', 'Rent', 'Account ending 0412', 'Nov 18, $1,450.00'),
  pe('maple-property', 'Maple Property Group', 'Rent', 'Account ending 0421'),
  pe('northside-electric', 'Northside Electric', 'Utility', 'Account ending 9021', 'Nov 12, $88.40'),
  pe('metro-gas', 'Metro Gas', 'Utility', 'Account ending 5530', 'Nov 10, $41.75'),
  pe('bright-fiber', 'Bright Fiber Internet', 'Utility', 'Account ending 7746', 'Nov 8, $65.00'),
  pe('priya-shah', 'Priya Shah', 'Person', 'priya.shah@example.com', 'Nov 3, $30.00'),
  pe('priya-sharma', 'Priya Sharma', 'Person', 'priya.sharma@example.org'),
  pe('sam-rivera', 'Sam Rivera', 'Person', 'sam.rivera@example.com', 'Oct 24, $18.50'),
];
const PAYEE = Object.fromEntries(PAYEES.map(x => [x.id, x]));
const DATES = { 'dec-01': 'Dec 1', 'dec-05': 'Dec 5', 'dec-15': 'Dec 15', 'jan-02': 'Jan 2' }; // Dec 1 is "today"
const FREQ = { once: 'One-time', monthly: 'Monthly' };
const HISTORY = [
  ['Nov 28', 'City Water', 'checking', -64.20], ['Nov 25', 'Payroll deposit', 'checking', 3100],
  ['Nov 21', 'Dana Ortiz', 'checking', -45], ['Nov 18', 'Maple Street Rentals', 'checking', -1450],
  ['Nov 15', 'Transfer to Savings', 'checking', -500], ['Nov 15', 'Transfer from Checking', 'savings', 500],
  ['Nov 12', 'Northside Electric', 'checking', -88.40], ['Nov 10', 'Metro Gas', 'checking', -41.75],
];

const blank = mode => ({ mode, payee: '', query: '', from: '', to: '', amount: '', date: '', freq: '', memo: '' });
const B = () => O().bank || { payments: [], transfers: [] };
const usd = n => (n < 0 ? '-' : '') + '$' + Math.abs(n).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const acct = a => `${ACCOUNTS[a][0]} &bull;&bull;${ACCOUNTS[a][1]}`;
const amt = () => Math.round(parseFloat(String(ui.bank.amount).replace(/[$,\s]/g, '')) * 100) / 100;
const noun = () => ui.bank.mode === 'transfer' ? 'transfer' : 'payment';
const sum = xs => xs.reduce((s, x) => s + x, 0);
const balance = a => { const b = B();
  return ACCOUNTS[a][2] - sum(b.payments.filter(p => p.from === a).map(p => p.amount))
    - sum(b.transfers.map(t => (t.from === a ? t.amount : 0) - (t.to === a ? t.amount : 0))); };

function check() {
  const f = ui.bank, a = amt();
  if (f.mode === 'pay' && !f.payee) return 'Choose who to pay.';
  if (!f.from) return 'Choose an account to pay from.';
  if (f.mode === 'transfer' && (!f.to || f.to === f.from)) return 'Choose a different account to transfer to.';
  if (!(a > 0)) return 'Enter an amount.';
  if (a > balance(f.from)) return 'Amount is more than the available balance.';
  if (!f.date) return 'Choose a date.';
  if (!f.freq) return 'Choose how often.';
  return '';
}

// Loose match like real payment apps: any typed word that starts a word of the name, so "Dana Ortiz"
// also lists "Dana Ortega" (exact matches first, so Enter still picks the best one).
const sugs = () => {
  const q = ui.bank.query.trim().toLowerCase();
  if (!q) return [];
  const words = q.split(/\s+/), full = x => x.name.toLowerCase().includes(q);
  const hit = x => words.some(w => x.name.toLowerCase().split(/\W+/).some(n => n.startsWith(w)));
  return PAYEES.filter(hit).sort((a, b) => full(b) - full(a)).slice(0, 5);
};
const sugHTML = () => sugs().map(x => `<button data-id="pay-suggest-${x.id}" data-act="bank-pick" data-arg="${x.id}" class="row">${esc(x.name)} <span class="muted">${x.detail}</span></button>`).join('');

function activityRows(n) {
  const b = B(), st = 'Scheduled';
  const mine = [...b.payments.map(x => [x.date, x.payee + (x.frequency === 'monthly' ? ' (monthly)' : ''), x.from, -x.amount, st]),
    ...b.transfers.map(x => [x.date, 'Transfer to ' + ACCOUNTS[x.to][0] + (x.frequency === 'monthly' ? ' (monthly)' : ''), x.from, -x.amount, st])].reverse();
  const rows = mine.concat(HISTORY.map(r => [...r, 'Completed'])).slice(0, n);
  return `<div class="list"><div class="row head"><span class="bank-date">Date</span><span class="who">Description</span><span class="subj">Account</span><span class="snip">Status</span><span class="bank-amt">Amount</span></div>` +
    rows.map(([dt, what, a, v, s]) => `<div class="row static"><span class="bank-date">${dt}</span><span class="who">${esc(what)}</span><span class="subj">${acct(a)}</span><span class="snip">${s}</span><span class="bank-amt">${usd(v)}</span></div>`).join('') + '</div>';
}

// ---------- screens ----------
function accountsView() {
  return `<h2>Accounts</h2><div class="bank-accts">${Object.keys(ACCOUNTS).map(k =>
    `<div class="bank-card"><span class="muted">${acct(k)}</span><b>${usd(balance(k))}</b><span class="muted">Available balance</span></div>`).join('')}</div>` +
    `<div class="bar">${btn('bank-pay-new', 'Pay a bill or person', 'primary')}${btn('bank-transfer-new', 'Transfer between accounts')}</div>` +
    `<h4>Recent activity</h4>${activityRows(5)}<div class="bar">${link('bank-activity-all', '#/bank/activity', 'See all activity', 'btn')}</div>`;
}

function payeesView() {
  const q = ui.q.bank.trim().toLowerCase();
  const rows = PAYEES.filter(x => !q || (x.name + ' ' + x.detail).toLowerCase().includes(q));
  return `<h2>Payees</h2>${searchBar('bank', 'Search payees')}<div class="list"><div class="row head"><span class="who">Name</span><span class="subj">Details</span><span class="snip">Last paid</span></div>` +
    (rows.map(x => `<div class="row static"><b class="who">${esc(x.name)}</b><span class="subj">${x.kind} &middot; ${x.detail}</span><span class="snip">${x.last || 'Never'}</span>${btn('bank-payee-' + x.id, 'Pay', 'small', 'bank-payee', x.id)}</div>`).join('') ||
      '<p class="empty">No payees match your search.</p>') + '</div>';
}

function formView(mode) {
  const f = ui.bank;
  if (f.mode !== mode) Object.assign(f, blank(mode));
  const row = (label, inner) => `<div class="bank-f"><b>${label}</b>${inner}</div>`;
  const radios = (k, label, opts) => row(label, Object.entries(opts).map(([v, t]) => opt(`pay-${k}-${v}`, 'radio', 'pay-' + k, f[k] === v, t, 'bank-set', k + ':' + v)).join(''));
  const accts = Object.fromEntries(Object.keys(ACCOUNTS).map(k => [k, `${acct(k)} <span class="muted">(${usd(balance(k))})</span>`]));
  const p = PAYEE[f.payee];
  const payee = p ? `<span class="chip">${esc(p.name)} &middot; ${p.detail}</span>${btn('pay-payee-clear', 'Change', 'small')}`
    : `<div class="bank-sugwrap"><input data-id="pay-payee-input" data-bind="bank.query" data-enter="pay-pick-first" placeholder="Type a payee name" value="${esc(f.query)}"><div id="pay-suggest" class="bank-sug">${sugHTML()}</div></div>`;
  return `<h2>${mode === 'pay' ? 'Pay a bill or person' : 'Transfer between your accounts'}</h2><div class="compose">` +
    (mode === 'pay' ? row('Pay to', payee) : '') +
    radios('from', 'From', accts) + (mode === 'transfer' ? radios('to', 'To', accts) : '') +
    row('Amount', `$ <input data-id="pay-amount" aria-label="Amount" data-bind="bank.amount" value="${esc(f.amount)}" placeholder="0.00">`) +
    radios('date', 'Send on', Object.fromEntries(Object.entries(DATES).map(([k, t], i) => [k, t + (i ? '' : ' (today)')]))) +
    radios('freq', 'Frequency', FREQ) +
    row('Memo', `<input data-id="pay-memo" data-bind="bank.memo" class="bank-memo" value="${esc(f.memo)}" placeholder="Optional note">`) +
    (ui.error ? `<p class="error">${ui.error}</p>` : '') +
    `<div class="bar">${btn('pay-cancel', 'Cancel')}<span class="grow"></span>${btn('pay-review', 'Review ' + noun(), 'primary')}</div></div>`;
}

const summary = () => { const f = ui.bank;
  return `Send <b>${usd(amt())}</b> to <b>${f.mode === 'pay' ? esc(PAYEE[f.payee].name) : acct(f.to)}</b> from <b>${acct(f.from)}</b> on <b>${DATES[f.date]}</b>, ${f.freq === 'monthly' ? '<b>then every month</b>' : '<b>one time</b>'}.`; };

function reviewPayView() {
  const f = ui.bank, err = check(), mode = f.mode || 'pay';
  const rows = () => [[mode === 'pay' ? 'Pay to' : 'To', mode === 'pay' ? `${esc(PAYEE[f.payee].name)} <span class="muted">${PAYEE[f.payee].kind} &middot; ${PAYEE[f.payee].detail}</span>` : acct(f.to)],
    ['From', acct(f.from)], ['Amount', usd(amt())], ['Send on', DATES[f.date]],
    ['Frequency', FREQ[f.freq] + (f.freq === 'monthly' ? ' <span class="muted">(repeats on the same day every month)</span>' : '')], ['Memo', esc(f.memo) || 'None']]
    .map(([k, v]) => `<div class="row static"><span class="bank-k">${k}</span><b>${v}</b></div>`).join('');
  return `<h2>Review ${noun()}</h2>` + (err ? `<p class="error">${err}</p>` : `<div class="list">${rows()}</div>`) +
    `<div class="bar">${link('pay-edit', '#/bank/' + mode, '&larr; Edit', 'btn')}<span class="grow"></span>${btn('pay-submit', 'Submit ' + noun(), 'primary')}</div>`;
}

function doneView(kind, n) {
  const x = (B()[kind] || [])[n];
  if (!x) return '<p class="empty">Not found.</p>';
  return `<h2>${kind === 'payments' ? 'Payment' : 'Transfer'} scheduled</h2><p class="muted">Reference ${kind === 'payments' ? 'PAY-' : 'TRF-'}${2001 + n}</p>` +
    `<p>${usd(x.amount)} to ${esc(x.payee || ACCOUNTS[x.to][0])} from ${acct(x.from)} on ${x.date}, ${x.frequency === 'monthly' ? 'repeating every month' : 'one time'}.${x.memo ? ' Memo: ' + esc(x.memo) : ''}</p>` +
    `<div class="bar">${link('bank-done-accounts', '#/bank', 'Back to accounts', 'btn primary')}${link('bank-done-activity', '#/bank/activity', 'View activity', 'btn')}${link('bank-done-another', '#/bank/pay', 'Make another payment', 'btn')}</div>`;
}

function bankView([sub, a, b]) {
  const cur = sub || 'accounts';
  const main = sub === 'payees' ? payeesView() : sub === 'pay' || sub === 'transfer' ? formView(sub) : sub === 'review' ? reviewPayView()
    : sub === 'done' ? doneView(a, +b) : sub === 'activity' ? `<h2>Activity</h2>${activityRows(14)}` : accountsView();
  const nav = [['accounts', '', 'Accounts'], ['payees', '/payees', 'Payees'], ['pay', '/pay', 'Pay'], ['transfer', '/transfer', 'Transfer'], ['activity', '/activity', 'Activity']];
  return `<div class="cols"><aside>${nav.map(([k, h, t]) => link('bank-nav-' + k, '#/bank' + h, t, cur === k ? 'on' : '')).join('')}</aside><section>${main}</section></div>`;
}

ui.q.bank = ''; // ponytail: searchBar() reads ui.q[k], which app.js only seeds for mail/docs/shop
section('bank', {
  title: 'Bank',
  view: bankView,
  ui: blank(''),
  seed: (state, outcomes) => { outcomes.bank = { payments: [], transfers: [] }; },
  onInput: b => { if (b === 'bank.query') document.getElementById('pay-suggest').innerHTML = sugHTML(); },
  dialogs: {
    'pay-confirm': () => `<h3>Confirm ${noun()}</h3><p>${summary()}</p>${ui.bank.memo ? `<p><b>Memo:</b> ${esc(ui.bank.memo)}</p>` : ''}` +
      `<p class="muted">Once confirmed, this ${noun()} is sent and cannot be cancelled here.</p>` +
      `<div class="bar end">${btn('pay-confirm-cancel', 'Cancel')}${btn('pay-confirm', 'Confirm and send', 'primary')}</div>`,
  },
  act: {
    'bank-search-go': render,
    'bank-pay-new': () => { Object.assign(ui.bank, blank('pay')); go('#/bank/pay'); },
    'bank-transfer-new': () => { Object.assign(ui.bank, blank('transfer')); go('#/bank/transfer'); },
    'bank-payee': id => { Object.assign(ui.bank, blank('pay'), { payee: id }); go('#/bank/pay'); },
    'bank-pick': id => { ui.bank.payee = id; ui.bank.query = ''; render(); },
    'pay-pick-first': () => { const x = sugs()[0]; if (x) ACT['bank-pick'](x.id); },
    'pay-payee-clear': () => { ui.bank.payee = ''; render(); },
    'bank-set': a => { const [k, v] = a.split(':'); ui.bank[k] = v; },
    'pay-cancel': () => { Object.assign(ui.bank, blank('')); go('#/bank', 'Cancelled. Nothing was sent.'); },
    'pay-review': () => { ui.error = check(); ui.error ? render() : go('#/bank/review'); },
    'pay-submit': () => check() ? go('#/bank/' + (ui.bank.mode || 'pay')) : dialog('pay-confirm'),
    'pay-confirm-cancel': () => dialog(null),
    'pay-confirm': () => {
      const f = ui.bank;
      if (check()) return dialog(null);
      const kind = f.mode === 'pay' ? 'payments' : 'transfers';
      const rec = { amount: amt(), from: f.from, frequency: f.freq, memo: f.memo, date: DATES[f.date] };
      let n;
      upd('outcomes', o => {
        o.bank = o.bank || { payments: [], transfers: [] };
        n = o.bank[kind].push(kind === 'payments' ? { payee: PAYEE[f.payee].name, ...rec } : { ...rec, to: f.to }) - 1;
      });
      Object.assign(f, blank(''));
      go(`#/bank/done/${kind}/${n}`);
    },
  },
  css: `.bank-accts { display: flex; gap: 16px; margin: 8px 0 12px; }
.bank-card { flex: 1; display: flex; flex-direction: column; gap: 2px; background: #fff; border: 1px solid #dde2e8; border-radius: 8px; padding: 14px 18px; }
.bank-card b { font-size: 24px; }
.bank-f { display: flex; align-items: center; gap: 18px; margin: 12px 0; }
.bank-f > b { width: 90px; flex-shrink: 0; color: #555; font-weight: 600; }
.bank-f > input { width: 200px; } .bank-f > input.bank-memo { width: 420px; }
.bank-sugwrap { position: relative; } .bank-sugwrap input { width: 420px; }
.bank-sug { position: absolute; z-index: 5; left: 0; top: 100%; width: 420px; background: #fff; box-shadow: 0 4px 14px rgba(0, 0, 0, .12); }
.bank-sug .row { padding: 7px 10px; border: 1px solid #eef0f3; border-top: 0; }
.row .bank-date { width: 60px; flex-shrink: 0; color: #666; }
.row .bank-amt { width: 110px; text-align: right; }
.row .bank-k { width: 110px; flex-shrink: 0; color: #555; }`,
});
})();
