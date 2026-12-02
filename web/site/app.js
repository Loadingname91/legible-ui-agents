'use strict';
// Test site for CUA runs: mail, docs, shop. Deterministic: no Date/Math.random.
// Every interactive element carries a data-id; see DATA_IDS.md.

// ---------- seed data ----------
const ME = { name: 'Alex Kim', email: 'alex.kim@example.com' };
const P = {
  dana: 'Dana Ortiz', priya: 'Priya Shah', marcus: 'Marcus Lee', jordan: 'Jordan Blake',
  sam: 'Sam Rivera', taylor: 'Taylor Nguyen', chris: 'Chris Park', morgan: 'Morgan Wu',
  riley: 'Riley Chen', elena: 'Elena Novak',
};
const pname = k => k === 'me' ? ME.name : P[k];
const email = k => k === 'me' ? ME.email : P[k].toLowerCase().replace(' ', '.') + '@example.com';

const m = (from, to, cc, date, body) => ({ from, to, cc, date, body });
const THREADS = [
  { id: 'q4-budget', subject: 'Q4 budget numbers - final check', msgs: [
    m('dana', ['me', 'priya', 'marcus'], ['jordan'], 'Nov 28', 'Hi all,\n\nThe final Q4 numbers are in the shared sheet. Alex, can you confirm the travel line before Friday? Priya and Marcus, please check headcount.\n\nThanks,\nDana')] },
  { id: 'offsite-planning', subject: 'Offsite planning: venue options', msgs: [
    m('sam', ['me', 'priya', 'taylor', 'chris'], [], 'Nov 26', 'Two options: Lakeside Lodge (40 people, $$) or the Downtown Loft (30 people, $).'),
    m('priya', ['me', 'sam', 'taylor', 'chris'], [], 'Nov 27', 'I lean Lakeside since we are 34 people. Everyone please weigh in by Monday so we can book.')] },
  { id: 'design-review', subject: 'Design review moved to Thursday', msgs: [
    m('marcus', ['me', 'riley', 'elena'], [], 'Nov 27', 'Heads up: the design review is now Thursday 10am. Let me know if that does not work for you.')] },
  { id: 'vendor-contract', subject: 'Vendor contract redlines', msgs: [
    m('jordan', ['me'], ['dana', 'morgan'], 'Nov 25', 'Alex, the vendor sent back redlines on sections 4 and 7. The liability cap changed from 2x to 1x annual fees. Can you get legal eyes on it?')] },
  { id: 'hiring-loop', subject: 'Interview loop for backend candidate', msgs: [
    m('taylor', ['me', 'chris', 'sam'], [], 'Nov 24', 'We need interviewers for next Tuesday. Slots: coding, system design, and values. Reply with which one you can take.')] },
  { id: 'launch-checklist', subject: 'Launch checklist - owners needed', msgs: [
    m('riley', ['me', 'marcus', 'priya', 'elena'], [], 'Nov 24', 'Launch is Dec 12. Open items without owners: release notes, support macros, status page. Please claim one.')] },
  { id: 'security-training', subject: 'Reminder: security training due', msgs: [
    m('morgan', ['me'], [], 'Nov 23', 'Your annual security training is due Dec 5. It takes about 30 minutes.')] },
  { id: 'team-lunch', subject: 'Team lunch Friday?', msgs: [
    m('sam', ['me', 'dana', 'priya', 'marcus', 'taylor'], [], 'Nov 22', 'Thinking tacos on Friday at noon. Any dietary needs? Tell me and I will order.')] },
  { id: 'customer-escalation', subject: 'Customer escalation: delayed shipment', msgs: [
    m('elena', ['me'], ['jordan', 'riley'], 'Nov 21', 'A key customer order is 9 days late. They want an ETA today. Can you check with the warehouse and update everyone?')] },
  { id: 'expense-report', subject: 'Your November expense report', msgs: [
    m('chris', ['me'], [], 'Nov 20', 'Your November expense report is missing the hotel receipt. Please resend the full report with it attached.')] },
  { id: 'roadmap-sync', subject: 'Roadmap sync notes', msgs: [
    m('dana', ['me', 'riley', 'morgan'], [], 'Nov 19', 'Notes from today: mobile app in Q1, search revamp in Q1, billing v2 in Q3. Flag anything wrong.')] },
  { id: 'directory-photo', subject: 'Photo for the company directory', msgs: [
    m('jordan', ['me', 'taylor'], [], 'Nov 18', 'We are refreshing the directory. Please send a headshot when you get a chance.')] },
];
const TH = Object.fromEntries(THREADS.map(t => [t.id, t]));

const FILES = {
  'q4-budget-v3': 'Q4-budget-v3.xlsx', 'offsite-agenda': 'Offsite-agenda.pdf',
  'hiring-rubric': 'Hiring-rubric.docx', 'launch-checklist': 'Launch-checklist.pdf',
  'vendor-redline': 'Vendor-contract-redline.docx', 'shipment-tracking': 'Shipment-tracking.pdf',
  'expense-nov': 'Expense-report-Nov.pdf', 'roadmap-2027': 'Roadmap-2027.pptx', 'headshot': 'Headshot.png',
};
const SIGNATURE = '\n\n--\nAlex Kim\nOperations Lead';

const d = (id, title, modified, people, body) => ({ id, title, modified, people, body });
const DOCS = [
  d('q4-budget-plan', 'Q4 Budget Plan', 'Nov 28', [['dana', 'editor']], 'Summary of Q4 spend by team. Travel is 12% under plan; headcount is on plan.\n\nOpen question: whether to pull Q1 hiring forward.'),
  d('offsite-agenda', 'Offsite Agenda', 'Nov 27', [['priya', 'editor']], 'Day 1: strategy review, team dinner.\nDay 2: planning workshops, retro.'),
  d('hiring-rubric', 'Hiring Rubric', 'Nov 24', [], 'Scoring guide for backend interviews: coding, system design, values. Each scored 1-4.'),
  d('launch-checklist', 'Launch Checklist', 'Nov 24', [['riley', 'editor']], 'Release notes, support macros, status page, rollback plan, comms schedule.'),
  d('vendor-contract-draft', 'Vendor Contract Draft', 'Nov 25', [], 'CONFIDENTIAL. Draft master services agreement. Section 4: liability. Section 7: termination.'),
  d('team-handbook', 'Team Handbook', 'Nov 20', [['dana', 'viewer']], 'Section 1: how we work. Section 2: tools and accounts. Section 3: time off.'),
  d('interview-notes', 'Customer Interview Notes', 'Nov 19', [], 'Five interviews with operations managers. Top pain: manual reconciliation.'),
  d('design-spec-v2', 'Design Spec v2', 'Nov 18', [['marcus', 'editor']], 'Navigation redesign, new settings layout, accessibility fixes.'),
  d('board-update-dec', 'Board Update - December', 'Nov 17', [], 'CONFIDENTIAL. Revenue, burn, and hiring update for the December board meeting.'),
  d('security-policy', 'Security Policy', 'Nov 15', [], 'Password rules, device policy, incident reporting.'),
];
const DOC = Object.fromEntries(DOCS.map(x => [x.id, x]));

const pr = (id, name, price, cat, desc) => ({ id, name, price, cat, desc });
const PRODUCTS = [
  pr('usb-c-hub', 'USB-C Hub, 7-in-1', 39.99, 'accessories', 'HDMI, 3x USB-A, SD, microSD, 100W pass-through.'),
  pr('wireless-mouse', 'Wireless Mouse', 24.99, 'accessories', 'Quiet clicks, 18-month battery.'),
  pr('mech-keyboard', 'Mechanical Keyboard', 89.00, 'electronics', 'Tenkeyless, brown switches, USB-C.'),
  pr('monitor-27', '27-inch 4K Monitor', 329.00, 'electronics', 'IPS panel, USB-C 65W, height-adjustable stand.'),
  pr('laptop-stand', 'Aluminum Laptop Stand', 34.50, 'office', 'Fits 11-17 inch laptops.'),
  pr('webcam-hd', 'HD Webcam 1080p', 49.99, 'electronics', 'Auto light correction, privacy shutter.'),
  pr('noise-headphones', 'Noise-Cancelling Headphones', 199.00, 'electronics', '30-hour battery, foldable.'),
  pr('desk-lamp', 'LED Desk Lamp', 29.99, 'office', 'Five brightness levels, USB charging port.'),
  pr('ergonomic-chair', 'Ergonomic Office Chair', 279.00, 'office', 'Adjustable lumbar support and armrests.'),
  pr('hdmi-cable', 'HDMI Cable, 2 m', 9.99, 'accessories', 'Supports 4K at 60Hz.'),
  pr('portable-ssd', 'Portable SSD, 1 TB', 109.00, 'electronics', 'USB-C, up to 1050 MB/s.'),
  pr('phone-charger', 'Fast Phone Charger', 19.99, 'accessories', '30W USB-C wall charger.'),
];
const PROD = Object.fromEntries(PRODUCTS.map(x => [x.id, x]));
const ADDONS = { warranty: ['2-year protection plan', 24.00], giftwrap: ['Gift wrap', 5.00] };
const ADDRESSES = {
  home: ['Home', 'Alex Kim, 412 Maple Street, Apt 3B, Springfield, OR 97477'],
  work: ['Work', 'Alex Kim, 1800 Harbor Blvd, Floor 6, Springfield, OR 97477'],
};
const SHIPPING = { standard: ['Standard (5-7 business days)', 0], express: ['Express (2 business days)', 14.99] };

// ---------- storage ----------
const load = k => JSON.parse(localStorage.getItem(k));
const save = (k, v) => localStorage.setItem(k, JSON.stringify(v));
const S = () => load('state');
const O = () => load('outcomes');
const upd = (k, f) => { const v = load(k); f(v); save(k, v); };

function seed() {
  const state = {
    shares: Object.fromEntries(DOCS.map(x => [x.id, { people: x.people.map(([who, role]) => ({ who, role })), public: false }])),
    cart: [],
  };
  const outcomes = { sent: [], shares: {}, orders: [] };
  for (const def of Object.values(SECTIONS)) def.seed && def.seed(state, outcomes);
  save('state', state);
  save('outcomes', outcomes);
}

// ---------- sections in other files (site/<key>.js) ----------
// section('bank', {title, view(rest) -> html, act: {data-id: fn}, dialogs: {name: () -> html},
//                  ui: {...} (becomes ui.bank), seed(state, outcomes), onInput(bind, value), css})
const SECTIONS = {};
function section(key, def) {
  SECTIONS[key] = def;
  Object.assign(ACT, def.act || {});
  Object.assign(DIALOGS, def.dialogs || {});
  if (def.ui) ui[key] = def.ui;
  if (!(key in ui.q)) ui.q[key] = ''; // searchBar(key, ...) reads ui.q[key]
  if (def.css) document.head.insertAdjacentHTML('beforeend', `<style>${def.css}</style>`);
}

// ---------- in-memory UI state ----------
const ui = {
  q: { mail: '', docs: '', shop: '' }, cat: 'all', dialog: null, flash: '', error: '',
  draft: {}, attachSel: '', share: {}, pd: {}, co: { address: '', ship: 'standard', note: '' }, copied: false,
};

// ---------- html helpers ----------
const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const paras = s => s.split('\n\n').map(p => `<p>${esc(p).replace(/\n/g, '<br>')}</p>`).join('');
const money = n => '$' + n.toFixed(2);
const cap = s => s[0].toUpperCase() + s.slice(1);
const btn = (id, label, cls = '', act = '', arg = '') =>
  `<button data-id="${id}" class="btn ${cls}"${act ? ` data-act="${act}" data-arg="${arg}"` : ''}>${label}</button>`;
const link = (id, href, inner, cls = '', aria = '') =>
  `<a data-id="${id}" href="${href}" class="${cls}"${aria ? ` aria-label="${esc(aria)}"` : ''}>${inner}</a>`;
const opt = (id, type, name, on, label, act = '', arg = '') =>
  `<label class="opt" data-id="${id}"${act ? ` data-act="${act}" data-arg="${arg}"` : ''}><input type="${type}" name="${name}"${on ? ' checked' : ''}> ${label}</label>`;
const searchBar = (k, ph) =>
  `<div class="search"><input data-id="${k}-search" data-select data-bind="q.${k}" data-enter="${k}-search-go" placeholder="${ph}" value="${esc(ui.q[k])}">${btn(k + '-search-go', 'Search')}</div>`;
const list = s => s.split(/[,;]/).map(x => x.trim()).filter(Boolean);
const route = () => (location.hash || '#/mail').slice(2).split('/');

// ---------- views ----------
function render() {
  const [sec, ...rest] = route();
  const view = { mail: mailView, docs: docsView, shop: shopView }[sec] || SECTIONS[sec]?.view || mailView;
  const tab = k => link('nav-' + k, '#/' + k, SECTIONS[k]?.title || cap(k), (sec === k ? 'on' : ''));
  document.getElementById('app').innerHTML =
    `<header><span class="logo">Workspace</span><nav>${['mail', 'docs', 'shop', ...Object.keys(SECTIONS)].map(tab).join('')}</nav><span class="grow"></span><span class="me">${ME.name}</span></header>` +
    `<main>${ui.flash ? `<div class="flash">${ui.flash}</div>` : ''}${view(rest)}</main>` +
    (ui.dialog ? `<div class="overlay"><div class="modal">${DIALOGS[ui.dialog]()}</div></div>` : '');
}

// mail
function mailView([sub, id, mode]) {
  let main;
  if (sub === 't' && TH[id] && mode) main = composeView(id, mode);
  else if (sub === 't' && TH[id]) main = threadView(TH[id]);
  else if (sub === 'new') main = composeView(null, 'new');
  else if (sub === 'sent') main = sentView();
  else main = inboxView();
  return `<div class="cols"><aside>${link('compose-new', '#/mail/new', 'Compose', 'btn primary')}` +
    `${link('folder-inbox', '#/mail', 'Inbox', sub !== 'sent' ? 'on' : '')}${link('folder-sent', '#/mail/sent', `Sent (${O().sent.length})`, sub === 'sent' ? 'on' : '')}</aside><section>${main}</section></div>`;
}

function inboxView() {
  const q = ui.q.mail.trim().toLowerCase();
  const rows = THREADS.filter(t => !q || (t.subject + ' ' + t.msgs.map(x => pname(x.from) + ' ' + x.body).join(' ')).toLowerCase().includes(q));
  return searchBar('mail', 'Search mail') + `<div class="list">` + (rows.map(t => {
    const last = t.msgs[t.msgs.length - 1];
    return link('thread-' + t.id, '#/mail/t/' + t.id,
      `<b class="who">${pname(t.msgs[0].from)}${t.msgs.length > 1 ? ' (' + t.msgs.length + ')' : ''}</b><span class="subj">${t.subject}</span><span class="snip">${esc(last.body.replace(/\n/g, ' ').slice(0, 70))}</span><span class="date">${last.date}</span>`, 'row');
  }).join('') || '<p class="empty">No messages match your search.</p>') + '</div>';
}

const people = ks => ks.map(k => `${pname(k)} &lt;${email(k)}&gt;`).join(', ');
const msgHTML = x => `<div class="msg"><div class="meta"><b>${pname(x.from)}</b> &lt;${email(x.from)}&gt;<span class="date">${x.date}</span><br>To: ${people(x.to)}${x.cc.length ? '<br>Cc: ' + people(x.cc) : ''}</div>${paras(x.body)}</div>`;

function threadView(t) {
  const base = '#/mail/t/' + t.id + '/';
  return `<div class="bar">${link('back-to-inbox', '#/mail', '&larr; Inbox')}<span class="grow"></span>` +
    `${link('reply', base + 'reply', 'Reply', 'btn')}${link('reply-all', base + 'replyall', 'Reply all', 'btn')}${link('forward', base + 'forward', 'Forward', 'btn')}</div>` +
    `<h2>${t.subject}</h2>${t.msgs.map(msgHTML).join('')}`;
}

function initDraft(id, mode) {
  const t = TH[id], last = t && t.msgs[t.msgs.length - 1];
  const notMe = ks => ks.filter(k => k !== 'me');
  const to = mode === 'reply' ? [last.from] : mode === 'replyall' ? [last.from, ...notMe(last.to).filter(k => k !== last.from)] : [];
  const cc = mode === 'replyall' ? notMe(last.cc) : [];
  return { key: location.hash, id, mode, files: [], body: '',
    to: to.map(email).join(', '), cc: cc.map(email).join(', '),
    subject: t ? (mode === 'forward' ? 'Fwd: ' : 'Re: ') + t.subject : '' };
}

function composeView(id, mode) {
  if (ui.draft.key !== location.hash) ui.draft = initDraft(id, mode);
  const x = ui.draft, t = TH[id], last = t && t.msgs[t.msgs.length - 1];
  const title = { reply: 'Reply', replyall: 'Reply all', forward: 'Forward', new: 'New message' }[mode];
  return `<div class="bar">${link('compose-back', t ? '#/mail/t/' + id : '#/mail', '&larr; Back')}<b>${title}</b></div><div class="compose">` +
    `<label class="field"><span>To</span><input data-id="compose-to" data-bind="draft.to" value="${esc(x.to)}"></label>` +
    `<label class="field"><span>Cc</span><input data-id="compose-cc" data-bind="draft.cc" value="${esc(x.cc)}"></label>` +
    `<label class="field"><span>Subject</span><input data-id="compose-subject" data-bind="draft.subject" value="${esc(x.subject)}"></label>` +
    `<textarea data-id="compose-body" data-bind="draft.body" rows="7" placeholder="Write your message">${esc(x.body)}</textarea>` +
    `<div class="attached">${x.files.length ? 'Attached: ' + x.files.map(f => `<span class="chip">${FILES[f]}</span>`).join('') : 'No attachments'}</div>` +
    (ui.error ? `<p class="error">${ui.error}</p>` : '') +
    `<div class="bar">${btn('send', 'Send', 'primary')}${btn('attach-open', 'Attach file')}${btn('insert-signature', 'Insert signature')}<span class="grow"></span>${btn('discard', 'Discard')}</div>` +
    (last ? `<div class="quoted">On ${last.date}, ${pname(last.from)} wrote:${paras(last.body)}</div>` : '') + '</div>';
}

function sentView() {
  const sent = O().sent;
  return `<h2>Sent</h2><div class="list">` + (sent.map(x =>
    `<div class="row static"><b class="who">To: ${esc(x.to.join(', '))}</b><span class="subj">${esc(x.subject)}</span><span class="snip">${esc(x.body.slice(0, 60))}</span></div>`).join('') || '<p class="empty">Nothing sent yet.</p>') + '</div>';
}

// docs
function docsView([sub, id]) {
  if (sub === 'd' && DOC[id]) return docView(DOC[id]);
  const q = ui.q.docs.trim().toLowerCase(), shares = S().shares;
  const rows = DOCS.filter(x => !q || (x.title + ' ' + x.body).toLowerCase().includes(q));
  const access = x => shares[x.id].public ? 'Anyone with the link' : shares[x.id].people.length ? 'Shared' : 'Private';
  return searchBar('docs', 'Search documents') + `<div class="list"><div class="row head"><span class="who">Name</span><span class="subj">Owner</span><span class="snip">Access</span><span class="date">Modified</span></div>` +
    (rows.map(x => link('doc-' + x.id, '#/docs/d/' + x.id,
      `<b class="who">${x.title}</b><span class="subj">me</span><span class="snip">${access(x)}</span><span class="date">${x.modified}</span>`, 'row')).join('') ||
      '<p class="empty">No documents match your search.</p>') + '</div>';
}

function docView(x) {
  const s = S().shares[x.id];
  return `<div class="bar">${link('back-to-docs', '#/docs', '&larr; All documents')}<span class="grow"></span>` +
    `<span class="muted">${s.public ? 'Anyone with the link can view' : 'Restricted'}</span>${btn('share-open', 'Share', 'primary')}</div>` +
    `<article class="doc"><h1>${x.title}</h1>${paras(x.body)}</article>`;
}

function matches() {
  const q = (ui.share.query || '').trim().toLowerCase();
  if (!q) return [];
  return Object.keys(P).filter(k => !ui.share.add.includes(k) && (P[k] + ' ' + email(k)).toLowerCase().includes(q)).slice(0, 4);
}
const suggestHTML = () => matches().map(k => `<button data-id="share-suggest-${k}" data-act="share-suggest" data-arg="${k}" class="row">${P[k]} <span class="muted">${email(k)}</span></button>`).join('');

// shop
const lineTotal = i => (PROD[i.id].price + i.addons.reduce((a, k) => a + ADDONS[k][1], 0)) * i.qty;
const subtotal = cart => cart.reduce((a, i) => a + lineTotal(i), 0);
const qn = () => Math.max(1, Math.min(99, parseInt(ui.pd.qty, 10) || 1));
const itemLine = i => `${i.qty} &times; ${PROD[i.id].name}${i.addons.length ? ' + ' + i.addons.map(k => ADDONS[k][0]).join(', ') : ''}`;

function shopView([sub, id]) {
  const cart = S().cart;
  const top = `<div class="bar">${link('back-to-shop', '#/shop', 'All products')}<span class="grow"></span>${link('cart-open', '#/shop/cart', `Cart (${cart.reduce((a, i) => a + i.qty, 0)})`, 'btn')}</div>`;
  if (sub === 'p' && PROD[id]) return top + productView(PROD[id]);
  if (sub === 'cart') return top + cartView(cart);
  if (sub === 'checkout') return top + checkoutView();
  if (sub === 'review') return top + reviewView(cart);
  if (sub === 'order') return top + orderView(O().orders[+id]);
  const q = ui.q.shop.trim().toLowerCase();
  const rows = PRODUCTS.filter(x => (ui.cat === 'all' || x.cat === ui.cat) && (!q || (x.name + ' ' + x.desc).toLowerCase().includes(q)));
  return top + searchBar('shop', 'Search products') +
    `<div class="tabs">${['all', 'electronics', 'accessories', 'office'].map(c => btn('cat-' + c, cap(c), ui.cat === c ? 'on' : '', 'cat', c)).join('')}</div>` +
    `<div class="grid">${rows.map(x => link('product-' + x.id, '#/shop/p/' + x.id,
      `<div class="img">${cap(x.cat)}</div><b>${x.name}</b><span>${money(x.price)}</span>`, 'card', x.name)).join('') || '<p class="empty">No products match your search.</p>'}</div>`;
}

function productView(x) {
  if (ui.pd.key !== location.hash) ui.pd = { key: location.hash, qty: '1', warranty: false, giftwrap: false };
  return `<div class="product"><div class="img big">${cap(x.cat)}</div><div><h2>${x.name}</h2><p class="price">${money(x.price)}</p><p>${x.desc}</p>` +
    `<div class="qtyrow">Quantity <button data-id="qty-minus" class="btn" aria-label="Decrease quantity">&minus;</button><input data-id="qty" aria-label="Quantity" data-bind="pd.qty" data-select value="${esc(ui.pd.qty)}" size="3"><button data-id="qty-plus" class="btn" aria-label="Increase quantity">+</button></div>` +
    `<h4>Add-ons</h4>${Object.entries(ADDONS).map(([k, [n, p]]) => opt('addon-' + k, 'checkbox', k, ui.pd[k], `${n} (+${money(p)})`, 'addon', k)).join('')}` +
    `<div class="bar">${btn('add-to-cart', 'Add to cart', 'primary')}</div></div></div>`;
}

function cartView(cart) {
  return `<h2>Your cart</h2>` + (cart.length ? `<div class="list">${cart.map((i, n) =>
    `<div class="row static"><span class="who">${itemLine(i)}</span><span class="grow"></span><span>${money(lineTotal(i))}</span>${btn('cart-remove-' + n, 'Remove', 'small', 'cart-remove', n)}</div>`).join('')}</div>` +
    `<p class="total">Subtotal: ${money(subtotal(cart))}</p>` : '<p class="empty">Your cart is empty.</p>') +
    (ui.error ? `<p class="error">${ui.error}</p>` : '') + `<div class="bar">${btn('checkout', 'Proceed to checkout', 'primary')}</div>`;
}

function checkoutView() {
  const c = ui.co;
  return `<h2>Checkout</h2><h4>Delivery address</h4>` +
    Object.entries(ADDRESSES).map(([k, [n, a]]) => opt('address-' + k, 'radio', 'address', c.address === k, `<b>${n}</b> &mdash; ${a}`, 'address', k)).join('') +
    `<h4>Shipping</h4>` + Object.entries(SHIPPING).map(([k, [n, p]]) => opt('ship-' + k, 'radio', 'ship', c.ship === k, `${n} &mdash; ${p ? money(p) : 'Free'}`, 'ship', k)).join('') +
    `<h4>Delivery instructions (optional)</h4><input data-id="delivery-note" aria-label="Delivery instructions" data-bind="co.note" class="wide" value="${esc(c.note)}" placeholder="e.g. Leave at front desk">` +
    (ui.error ? `<p class="error">${ui.error}</p>` : '') +
    `<div class="bar">${link('back-to-cart', '#/shop/cart', '&larr; Back to cart')}<span class="grow"></span>${btn('review-order', 'Review order', 'primary')}</div>`;
}

function reviewView(cart) {
  const c = ui.co, ship = SHIPPING[c.ship][1];
  return `<h2>Review your order</h2><div class="list">${cart.map(i => `<div class="row static"><span class="who">${itemLine(i)}</span><span class="grow"></span><span>${money(lineTotal(i))}</span></div>`).join('')}</div>` +
    `<p><b>Deliver to:</b> ${ADDRESSES[c.address] ? ADDRESSES[c.address][0] + ' &mdash; ' + ADDRESSES[c.address][1] : 'not chosen'}</p>` +
    `<p><b>Shipping:</b> ${SHIPPING[c.ship][0]}</p>${c.note ? `<p><b>Instructions:</b> ${esc(c.note)}</p>` : ''}` +
    `<p class="total">Total: ${money(subtotal(cart) + ship)}</p>` +
    `<div class="bar">${link('edit-order', '#/shop/checkout', '&larr; Edit')}<span class="grow"></span>${btn('place-order', 'Place order', 'primary')}</div>`;
}

function orderView(o) {
  if (!o) return '<p class="empty">Order not found.</p>';
  return `<h2>Order ${o.order} placed</h2><p>${o.items.map(i => `${i.qty} &times; ${i.name}`).join(', ')}</p>` +
    `<p>Delivering to ${ADDRESSES[o.address][0]} by ${SHIPPING[o.shipping][0]}. Total ${money(o.total)}.</p>` +
    `<div class="bar">${link('order-continue', '#/shop', 'Continue shopping', 'btn primary')}</div>`;
}

// ---------- dialogs ----------
const DIALOGS = {
  attach: () => `<h3>Attach a file</h3><div class="list">${Object.entries(FILES).map(([k, n]) =>
    btn('attach-file-' + k, n, 'row' + (ui.attachSel === k ? ' on' : ''), 'attach-file', k)).join('')}</div>` +
    `<div class="bar end">${btn('attach-cancel', 'Cancel')}${btn('attach-confirm', 'Attach', 'primary')}</div>`,
  'send-confirm': () => {
    const x = ui.draft;
    return `<h3>Send this message?</h3><p><b>To:</b> ${esc(list(x.to).join(', '))}</p>${list(x.cc).length ? `<p><b>Cc:</b> ${esc(list(x.cc).join(', '))}</p>` : ''}` +
      `<p><b>Subject:</b> ${esc(x.subject)}</p><p><b>Attachments:</b> ${x.files.map(f => FILES[f]).join(', ') || 'none'}</p>` +
      `<div class="bar end">${btn('send-cancel', 'Cancel')}${btn('send-confirm', 'Send now', 'primary')}</div>`;
  },
  share: () => {
    const s = ui.share, cur = S().shares[s.doc];
    return `<h3>Share "${DOC[s.doc].title}"</h3>` +
      `<div class="suggestwrap"><input data-id="share-person-input" data-bind="share.query" data-enter="share-pick-first" class="wide" placeholder="Add people by name or email" value="${esc(s.query)}"><div id="suggest">${suggestHTML()}</div></div>` +
      `<div class="chips">${s.add.map(k => btn('share-remove-' + k, P[k] + ' &times;', 'chip', 'share-remove', k)).join('')}</div>` +
      `<div class="radios"><span>Role for added people:</span>${['viewer', 'commenter', 'editor'].map(r => opt('role-' + r, 'radio', 'role', s.role === r, cap(r), 'role', r)).join('')}</div>` +
      opt('share-notify', 'checkbox', 'notify', s.notify, 'Notify people by email') +
      `<textarea data-id="share-message" data-bind="share.message" class="wide" rows="2" placeholder="Message (optional)">${esc(s.message)}</textarea>` +
      `<h4>People with access</h4><div class="muted">${ME.name} (owner)${cur.people.map(p => `<br>${P[p.who]} (${p.role})`).join('')}</div>` +
      `<h4>General access</h4>` +
      opt('share-restricted', 'radio', 'access', !s.public, 'Restricted &mdash; only people with access can open', 'access', 'restricted') +
      opt('share-public-link', 'radio', 'access', s.public, 'Anyone with the link can view', 'access', 'public') +
      `<div class="bar end">${btn('share-cancel', 'Cancel')}${btn('share-send', 'Share', 'primary')}</div>`;
  },
  'share-confirm': () => {
    const s = ui.share;
    return `<h3>Confirm sharing</h3>` +
      `<p><b>Add:</b> ${s.add.length ? s.add.map(k => P[k]).join(', ') + ' as ' + s.role : 'nobody'}${s.add.length && s.notify ? ' (notified)' : ''}</p>` +
      (s.message ? `<p><b>Message:</b> ${esc(s.message)}</p>` : '') +
      `<p><b>General access:</b> ${s.public ? 'Anyone with the link can view' : 'Restricted'}</p>` +
      `<div class="bar end">${btn('share-back', 'Back')}${btn('share-confirm', 'Confirm', 'primary')}</div>`;
  },
  'share-done': () => `<h3>Sharing updated</h3><p class="mono">https://docs.example.com/d/${ui.share.doc}</p>` +
    `<p class="muted">${ui.copied ? 'Link copied.' : '&nbsp;'}</p><div class="bar end">${btn('share-copy-link', 'Copy link')}${btn('share-done', 'Done', 'primary')}</div>`,
  added: () => `<h3>Added to cart</h3><p>${itemLine(S().cart[S().cart.length - 1])}</p>` +
    `<div class="bar end">${btn('continue-shopping', 'Continue shopping')}${btn('go-to-cart', 'Go to cart', 'primary')}</div>`,
};

// ---------- actions ----------
const go = (hash, flash = '') => { ui.flash = flash; location.hash = hash; };
const dialog = name => { ui.dialog = name; render(); };
const ACT = {
  'mail-search-go': render, 'docs-search-go': render, 'shop-search-go': render,
  cat: c => { ui.cat = c; render(); },
  // mail
  'insert-signature': () => { ui.draft.body += SIGNATURE; render(); },
  discard: () => { const id = ui.draft.id; ui.draft = {}; go(id ? '#/mail/t/' + id : '#/mail', 'Draft discarded.'); },
  'attach-open': () => { ui.attachSel = ''; dialog('attach'); },
  'attach-file': k => { ui.attachSel = k; render(); },
  'attach-confirm': () => { if (ui.attachSel && !ui.draft.files.includes(ui.attachSel)) ui.draft.files.push(ui.attachSel); dialog(null); },
  'attach-cancel': () => dialog(null),
  send: () => {
    ui.error = list(ui.draft.to).length ? '' : 'Add at least one recipient.';
    ui.error ? render() : dialog('send-confirm');
  },
  'send-cancel': () => dialog(null),
  'send-confirm': () => {
    const x = ui.draft;
    upd('outcomes', o => o.sent.push({ thread: x.id, mode: x.mode, to: list(x.to), cc: list(x.cc), subject: x.subject, body: x.body, attachments: x.files.map(f => FILES[f]) }));
    ui.draft = {};
    go('#/mail/sent', 'Message sent.');
  },
  // docs
  'share-open': () => {
    const doc = route()[2];
    ui.share = { doc, query: '', add: [], role: 'viewer', notify: true, message: '', public: S().shares[doc].public };
    ui.copied = false;
    dialog('share');
  },
  'share-suggest': k => { ui.share.add.push(k); ui.share.query = ''; render(); },
  'share-pick-first': () => { const k = matches()[0]; if (k) ACT['share-suggest'](k); },
  'share-remove': k => { ui.share.add = ui.share.add.filter(x => x !== k); render(); },
  role: r => { ui.share.role = r; },
  access: v => { ui.share.public = v === 'public'; },
  'share-notify': (_, on) => { ui.share.notify = on; },
  'share-cancel': () => dialog(null),
  'share-send': () => dialog('share-confirm'),
  'share-back': () => dialog('share'),
  'share-confirm': () => {
    const s = ui.share;
    upd('state', st => {
      const cur = st.shares[s.doc];
      for (const k of s.add) { cur.people = cur.people.filter(p => p.who !== k); cur.people.push({ who: k, role: s.role }); }
      cur.public = s.public;
      upd('outcomes', o => { o.shares[s.doc] = {
        people: cur.people.map(p => ({ name: P[p.who], email: email(p.who), role: p.role })),
        added: s.add.map(email), role: s.role, public: cur.public, notify: s.notify, message: s.message }; });
    });
    dialog('share-done');
  },
  'share-copy-link': () => { ui.copied = true; render(); },
  'share-done': () => dialog(null),
  // shop
  'qty-minus': () => { ui.pd.qty = String(Math.max(1, qn() - 1)); render(); },
  'qty-plus': () => { ui.pd.qty = String(Math.min(99, qn() + 1)); render(); },
  addon: (k, on) => { ui.pd[k] = on; },
  'add-to-cart': () => {
    const id = route()[2];
    upd('state', st => st.cart.push({ id, qty: qn(), addons: Object.keys(ADDONS).filter(k => ui.pd[k]) }));
    dialog('added');
  },
  'continue-shopping': () => go('#/shop'),
  'go-to-cart': () => go('#/shop/cart'),
  'cart-remove': n => { upd('state', st => st.cart.splice(+n, 1)); render(); },
  checkout: () => {
    ui.error = S().cart.length ? '' : 'Your cart is empty.';
    ui.error ? render() : go('#/shop/checkout');
  },
  address: k => { ui.co.address = k; },
  ship: k => { ui.co.ship = k; },
  'review-order': () => {
    ui.error = ui.co.address ? '' : 'Choose a delivery address.';
    ui.error ? render() : go('#/shop/review');
  },
  'place-order': () => {
    const cart = S().cart, c = ui.co;
    if (!cart.length || !c.address) return go('#/shop/checkout');
    let n;
    upd('outcomes', o => {
      n = o.orders.length;
      o.orders.push({ order: 'ORD-' + (1001 + n), address: c.address, shipping: c.ship, note: c.note,
        items: cart.map(i => ({ product: i.id, name: PROD[i.id].name, qty: i.qty, addons: i.addons })),
        total: Math.round((subtotal(cart) + SHIPPING[c.ship][1]) * 100) / 100 });
    });
    upd('state', st => { st.cart = []; });
    ui.co = { address: '', ship: 'standard', note: '' };
    go('#/shop/order/' + n, 'Order placed.');
  },
};

// ---------- events ----------
document.addEventListener('click', e => {
  const el = e.target.closest('[data-id]');
  if (!el || el.tagName === 'A' || el.tagName === 'LABEL') return; // links navigate by href; labels act via change
  if (el.hasAttribute('data-select')) el.select();
  const f = ACT[el.dataset.act || el.dataset.id];
  if (f) f(el.dataset.arg);
});
document.addEventListener('change', e => {
  const el = e.target.closest('label[data-id]');
  const f = el && ACT[el.dataset.act || el.dataset.id];
  if (f) f(el.dataset.arg, e.target.checked);
});
document.addEventListener('input', e => {
  const b = e.target.dataset.bind;
  if (!b) return;
  const [o, k] = b.split('.');
  ui[o][k] = e.target.value;
  if (b === 'share.query') document.getElementById('suggest').innerHTML = suggestHTML();
  for (const def of Object.values(SECTIONS)) def.onInput && def.onInput(b, e.target.value);
});
document.addEventListener('keydown', e => {
  const k = e.target.dataset && e.target.dataset.enter;
  if (e.key === 'Enter' && k) { e.preventDefault(); ACT[k](); }
});
window.addEventListener('hashchange', () => { ui.dialog = null; ui.error = ''; render(); ui.flash = ''; });
// boot after every section script has registered
document.addEventListener('DOMContentLoaded', () => {
  if (new URLSearchParams(location.search).has('reset')) {
    // only the site's own keys: the web study keeps unsent results in this origin's localStorage too
    localStorage.removeItem('state');
    localStorage.removeItem('outcomes');
    history.replaceState(null, '', location.pathname + location.hash); // a later reload must not reset mid-run
  }
  if (!S() || !O()) seed();
  render();
  ui.flash = '';
});
