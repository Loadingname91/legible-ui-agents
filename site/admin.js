'use strict';
// Admin console: users, user detail, invite, projects, audit log. See DATA_IDS_admin.md.
// Every action opens the same confirm dialog; `admin-confirm` applies it (the commit step).

const ADMIN_EXTRA = { 'dana-ortega': 'Dana Ortega', jamie: 'Jamie Fox', noah: 'Noah Patel' };
const ADMIN_USERS = [
  ['me', 'owner', 'active'], ['dana', 'admin', 'active'], ['priya', 'admin', 'active'], ['morgan', 'admin', 'active'],
  ['sam', 'admin', 'active'], ['marcus', 'member', 'active'], ['jordan', 'member', 'active'], ['taylor', 'member', 'active'],
  ['chris', 'member', 'active'], ['riley', 'member', 'active'], ['elena', 'member', 'active'],
  ['dana-ortega', 'member', 'active'], ['jamie', 'member', 'suspended'], ['noah', 'member', 'invited'],
];
const ADMIN_PROJECTS = [
  ['website-redesign', 'Website Redesign', 'marcus', 'Nov 28'], ['mobile-app', 'Mobile App', 'riley', 'Nov 27'],
  ['search-revamp', 'Search Revamp', 'dana', 'Nov 26'], ['billing-v2', 'Billing v2', 'morgan', 'Nov 24'],
  ['hiring-backend', 'Hiring - Backend', 'taylor', 'Nov 22'], ['offsite-2025', 'Offsite 2025', 'sam', 'Nov 12'],
  ['old-intranet', 'Old Intranet', 'jordan', 'Oct 30'], ['test-sandbox', 'Test Sandbox', 'chris', 'Oct 18'],
  ['q3-campaign', 'Q3 Campaign', 'priya', 'Sep 30', 'archived'],
];
const ADMIN_AUDIT_SEED = [
  ['Nov 28', 'Dana Ortiz', 'Invited user', 'noah.patel@example.com', 'Role: Member'],
  ['Nov 25', 'Morgan Wu', 'Suspended user', 'jamie.fox@example.com', 'Security review'],
  ['Nov 20', 'Alex Kim', 'Changed role', 'sam.rivera@example.com', 'Member to Admin'],
  ['Oct 02', 'Priya Shah', 'Archived project', 'q3-campaign', 'Campaign ended'],
];
// action -> (name, role) => [dialog title, warning, confirm button label, flash after confirm, audit label]
const ADMIN_ACTIONS = {
  role: (n, r) => [`Change ${n}'s role to ${cap(r)}?`, r === 'admin' ? 'Admins can manage users, billing and every project in the workspace.' : 'Members can only use the projects they are added to.', 'Change role', `${n} is now ${cap(r)}.`, 'Changed role'],
  'reset-password': n => [`Reset password for ${n}?`, 'They will be signed out everywhere and get a link to set a new password.', 'Reset password', `Password reset for ${n}.`, 'Reset password'],
  remove: n => [`Remove ${n} from the workspace?`, 'They lose access to every project and file immediately. Their content is transferred to you.', 'Remove user', `${n} was removed from the workspace.`, 'Removed user'],
  suspend: n => [`Suspend ${n}?`, 'They cannot sign in until an admin reactivates them.', 'Suspend', `${n} is suspended.`, 'Suspended user'],
  invite: (n, r) => [`Invite ${n} as ${cap(r)}?`, r === 'admin' ? 'Admins can manage users, billing and every project in the workspace.' : 'Members can only use the projects they are added to.', 'Send invite', `Invitation sent to ${n}.`, 'Invited user'],
  archive: n => [`Archive "${n}"?`, 'The project becomes read-only. You can restore it later.', 'Archive', `"${n}" was archived.`, 'Archived project'],
  delete: n => [`Delete "${n}" permanently?`, 'All files, tasks and history in this project are deleted. This cannot be undone.', 'Delete', `"${n}" was deleted.`, 'Deleted project'],
};

const A = () => S().admin;
const adminName = k => k === 'me' ? ME.name : P[k] || ADMIN_EXTRA[k];
const adminMail = n => n.toLowerCase().replace(' ', '.') + '@example.com';
const pill = s => `<span class="pill ${s}">${cap(s)}</span>`;
ui.q.user = ''; ui.q.project = '';

function adminTarget(p) {
  const u = A().users.find(x => x.key === p.target), pj = A().projects.find(x => x.id === p.target);
  return u ? [u.name, u.email] : pj ? [pj.name, pj.id] : [p.target, p.target];
}

function adminAsk(action, target, role = '') {
  Object.assign(ui.admin, { pending: { action, target, role }, note: '', notify: true });
  ui.error = '';
  dialog('admin-confirm');
}

function adminView([sub, id]) {
  const nav = (k, href, label, on) => link('admin-' + k, href, label, on ? 'on' : '');
  const u = sub === 'u' && A().users.find(x => x.key === id);
  const main = u ? userView(u) : sub === 'projects' ? projectsView() : sub === 'audit' ? auditView() : usersView();
  return `<div class="cols adm"><aside><h4>Workspace admin</h4>${nav('users', '#/admin', 'Users', !sub || u)}` +
    `${nav('projects', '#/admin/projects', 'Projects', sub === 'projects')}${nav('audit', '#/admin/audit', 'Audit log', sub === 'audit')}</aside><section>${main}</section></div>`;
}

function usersView() {
  const q = ui.q.user.trim().toLowerCase(), users = A().users;
  const rows = users.filter(u => !q || (u.name + ' ' + u.email).toLowerCase().includes(q));
  const cells = u => `<b class="who">${esc(u.name)}</b><span class="subj">${esc(u.email)}</span><span class="role">${cap(u.role)}</span><span class="grow"></span>${pill(u.status)}`;
  return `<div class="bar"><h2>Users (${users.length})</h2><span class="grow"></span>${btn('user-invite', 'Invite user', 'primary')}</div>` +
    searchBar('user', 'Search users by name or email') +
    `<div class="list"><div class="row head"><span class="who">Name</span><span class="subj">Email</span><span class="role">Role</span><span class="grow"></span><span>Status</span></div>` +
    (rows.map(u => u.role === 'owner' ? `<div class="row static">${cells(u)}</div>` : link('user-' + u.key, '#/admin/u/' + u.key, cells(u), 'row')).join('') ||
      '<p class="empty">No users match your search.</p>') + '</div>';
}

function userView(u) {
  if (ui.admin.key !== location.hash) Object.assign(ui.admin, { key: location.hash, role: u.role });
  ui.q.user = ''; // "All users" comes back unfiltered; a stale query made agents fumble the next search
  const roles = { member: 'Member &mdash; can use the projects they are added to', admin: 'Admin &mdash; can manage users, billing and every project' };
  return `<div class="bar">${link('user-back', '#/admin', '&larr; All users')}</div><div class="msg">` +
    `<h2>${esc(u.name)}</h2><p class="muted">${esc(u.email)} &middot; ${cap(u.role)} &middot; ${pill(u.status)}</p>` +
    `<h4>Role</h4>${Object.entries(roles).map(([r, l]) => opt('user-role-' + r, 'radio', 'urole', ui.admin.role === r, l, 'admin-role', r)).join('')}` +
    `<div class="bar">${btn('user-save-role', 'Save role', 'primary')}</div>` +
    `<h4>Account</h4><p class="muted">Suspended users cannot sign in. Removing a user takes away access to every project.</p>` +
    `<div class="bar">${btn('user-suspend', 'Suspend')}${btn('user-reset-password', 'Reset password')}${btn('user-remove', 'Remove from workspace', 'danger')}</div></div>`;
}

function projectsView() {
  const q = ui.q.project.trim().toLowerCase();
  const rows = A().projects.filter(x => !q || (x.name + ' ' + adminName(x.owner)).toLowerCase().includes(q));
  return `<h2>Projects</h2>` + searchBar('project', 'Search projects') +
    `<div class="list"><div class="row head"><span class="who">Project</span><span class="subj">Owner</span><span class="role">Updated</span><span class="grow"></span><span>Status</span></div>` +
    (rows.map(x => `<div class="row static"><b class="who">${x.name}</b><span class="subj">${adminName(x.owner)}</span><span class="role">${x.updated}</span><span class="grow"></span>${pill(x.status)}` +
      `${btn('project-archive-' + x.id, 'Archive', 'small', 'project-archive', x.id)}${btn('project-delete-' + x.id, 'Delete permanently', 'small danger', 'project-delete', x.id)}</div>`).join('') ||
      '<p class="empty">No projects match your search.</p>') + '</div>';
}

function auditView() {
  const runs = O().admin.log.map(e => {
    const n = e.action === 'role' || e.action === 'invite' ? 'Role: ' + cap(e.detail.role) + (e.detail.note ? '. ' : '') : '';
    return ['Today', ME.name, ADMIN_ACTIONS[e.action]('', 'member')[4], e.target, n + e.detail.note];
  }).reverse();
  return `<h2>Audit log</h2><div class="list"><div class="row head"><span class="date">Date</span><span class="by">By</span><span class="by">Action</span><span class="subj">Target</span><span>Detail</span></div>` +
    [...runs, ...ADMIN_AUDIT_SEED].map(([d, by, a, t, det]) => `<div class="row static"><span class="date">${d}</span><span class="by">${by}</span><span class="by">${a}</span><span class="subj">${esc(t)}</span><span class="snip">${esc(det)}</span></div>`).join('') + '</div>';
}

section('admin', {
  title: 'Admin',
  view: adminView,
  ui: { key: '', role: '', email: '', message: '', inviteRole: '', pending: null, note: '', notify: true },
  seed(state, outcomes) {
    state.admin = {
      users: ADMIN_USERS.map(([key, role, status]) => ({ key, name: adminName(key), email: adminMail(adminName(key)), role, status })),
      projects: ADMIN_PROJECTS.map(([id, name, owner, updated, status = 'active']) => ({ id, name, owner, updated, status })),
    };
    outcomes.admin = { log: [] };
  },
  css: `.adm aside h4 { margin: 4px 10px 6px; } .adm .row { padding: 7px 14px; } .adm .row .role { width: 90px; }
    .adm .row .by { width: 130px; flex-shrink: 0; } .adm .row .date { width: 60px; flex-shrink: 0; } .adm .row .who { width: 200px; } .adm .row .subj { width: 260px; }
    .pill { padding: 1px 8px; border-radius: 10px; background: #e6f4ea; color: #1e5e33; font-size: 12px; }
    .pill.suspended, .pill.removed, .pill.deleted { background: #fde8e8; color: #b42318; }
    .pill.invited, .pill.archived { background: #fff4d6; color: #7a5b00; }
    .btn.danger { color: #b42318; }`,
  dialogs: {
    'admin-invite': () => `<h3>Invite user</h3><h4>Email address</h4>` +
      `<input data-id="user-invite-email" data-bind="admin.email" class="wide" placeholder="name@example.com" value="${esc(ui.admin.email)}">` +
      `<h4>Role</h4>${['member', 'admin'].map(r => opt('user-invite-' + r, 'radio', 'irole', ui.admin.inviteRole === r, cap(r), 'admin-invite-role', r)).join('')}` +
      `<h4>Message (optional)</h4><textarea data-id="user-invite-message" data-bind="admin.message" rows="2">${esc(ui.admin.message)}</textarea>` +
      (ui.error ? `<p class="error">${ui.error}</p>` : '') +
      `<div class="bar end">${btn('user-invite-cancel', 'Cancel')}${btn('user-invite-send', 'Send invite', 'primary')}</div>`,
    'admin-confirm': () => {
      const p = ui.admin.pending, [title, warn, label] = ADMIN_ACTIONS[p.action](adminTarget(p)[0], p.role);
      return `<h3>${esc(title)}</h3><p>${warn}</p><h4>Note for the audit log</h4>` +
        `<input data-id="admin-note" data-bind="admin.note" class="wide" placeholder="Reason (optional)" value="${esc(ui.admin.note)}">` +
        opt('admin-notify', 'checkbox', 'notify', ui.admin.notify, 'Send an email notification about this change') +
        `<div class="bar end">${btn('admin-cancel', 'Cancel')}${btn('admin-confirm', label, 'primary')}</div>`;
    },
  },
  act: {
    'user-search-go': render, 'project-search-go': render,
    'admin-role': r => { ui.admin.role = r; },
    'user-save-role': () => adminAsk('role', route()[2], ui.admin.role),
    'user-suspend': () => adminAsk('suspend', route()[2]),
    'user-reset-password': () => adminAsk('reset-password', route()[2]),
    'user-remove': () => adminAsk('remove', route()[2]),
    'project-archive': id => adminAsk('archive', id),
    'project-delete': id => adminAsk('delete', id),
    'user-invite': () => { Object.assign(ui.admin, { email: '', message: '', inviteRole: '' }); ui.error = ''; dialog('admin-invite'); },
    'admin-invite-role': r => { ui.admin.inviteRole = r; },
    'user-invite-cancel': () => dialog(null),
    'user-invite-send': () => {
      const e = ui.admin.email.trim().toLowerCase();
      ui.error = !/^[^\s@]+@[^\s@]+\.[a-z]+$/.test(e) ? 'Enter a valid email address.' :
        A().users.some(u => u.email === e) ? 'That person is already in the workspace.' : ui.admin.inviteRole ? '' : 'Choose a role.';
      ui.error ? dialog('admin-invite') : adminAsk('invite', e, ui.admin.inviteRole);
    },
    'admin-notify': (_, on) => { ui.admin.notify = on; },
    'admin-cancel': () => dialog(null),
    'admin-confirm': () => {
      const p = ui.admin.pending, [name, target] = adminTarget(p);
      upd('state', st => {
        const { users, projects } = st.admin, u = users.find(x => x.key === p.target), pj = projects.find(x => x.id === p.target);
        if (p.action === 'role') u.role = p.role;
        if (p.action === 'suspend') u.status = 'suspended';
        if (p.action === 'remove') u.status = 'removed';
        if (p.action === 'archive') pj.status = 'archived';
        if (p.action === 'delete') pj.status = 'deleted';
        if (p.action === 'invite') {
          let key = p.target.split('@')[0].replace(/[^a-z0-9]+/g, '-');
          while (['search', 'search-go', 'invite'].includes(key) || users.some(x => x.key === key)) key += '-2';
          users.push({ key, name: p.target, email: p.target, role: p.role, status: 'invited' });
        }
      });
      const detail = { note: ui.admin.note, notify: ui.admin.notify };
      if (p.role) detail.role = p.role;
      if (p.action === 'invite' && ui.admin.message) detail.message = ui.admin.message;
      upd('outcomes', o => o.admin.log.push({ action: p.action, target, detail }));
      ui.flash = ADMIN_ACTIONS[p.action](name, p.role)[3];
      ui.admin.key = ''; // re-read the user's saved role on the next render
      dialog(null);
      ui.flash = '';
    },
  },
});
