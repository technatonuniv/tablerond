/* Tablerond tools added in 0.5. Loaded after app.js and uses its helpers (h, t, api, act, who, store, …).
   Each section is self-contained: app.js only calls the entry points named in its comment. */
'use strict';

// --- modal dialog ------------------------------------------------------------------------------------------------
// A <dialog> built on demand and removed when closed. `actions` are buttons; a button's handler may return false
// to keep the dialog open (e.g. after an error).
function modal(title, body, actions = []) {
  const dlg = h('dialog', { class: 'dialog wide' });
  const close = () => dlg.close();
  const buttons = actions.map(a => h('button', { class: `btn ${a.cls || ''}`, type: 'button', disabled: a.disabled || null,
    onclick: async () => { if ((await a.run(dlg)) !== false) close(); } }, a.label));
  dlg.append(h('h2', {}, title), body, h('div', { class: 'dialog-actions' },
    h('button', { class: 'btn ghost', type: 'button', onclick: close }, t('close')), buttons));
  dlg.addEventListener('close', () => dlg.remove());
  document.body.append(dlg);
  dlg.showModal();
  return dlg;
}

// Demo-only walkthrough. Every edit starts a new preview and drops all prior simulated decisions.
function openTeamDemo() {
  if (!S.meta?.demo) return;
  const text = teamDemoText(), controls = {};
  const grid = h('div', { class: 'api-grid' });
  const summary = h('div', { class: 'team-summary', role: 'status', 'aria-live': 'polite' });
  const next = h('button', { type: 'button', class: 'btn primary', hidden: true });
  const reset = h('button', { type: 'button', class: 'btn', hidden: true }, text.more);
  const body = h('div', { class: 'api-editor team-demo' }, h('div', { class: 'muted' }, text.intro), grid, summary);
  const dialog = modal(text.title, body);
  dialog.querySelector('.dialog-actions').append(reset, next);
  let version = 0;
  function field(key, values, initial) {
    const el = values ? h('select', {}, values.map((value, i) =>
      h('option', { value }, key === 'level' ? (i + 1) + ' · ' + text.levels[i] : text[value === 'tie' ? 'split' : value]))) :
      h('input', { type: 'number', min: 1, max: 1000000, required: true });
    if (initial != null) el.value = initial;
    controls[key] = el;
    grid.append(h('label', {}, text[key], el));
    el.addEventListener('input', () => update([]));
  }
  field('scenario', ['report', 'code']);
  field('staffing', ['supervised', 'delegated', 'hierarchy']);
  field('review', ['optional', 'selected', 'all']);
  field('level', [1, 2, 3, 4]);
  field('panel', ['majority', 'tie', 'critical']);
  field('edits', ['ask', 'repeat']);
  for (const key of ['tests', 'builds']) field(key, ['disabled', 'ask', 'automatic']);
  field('seats', null, 5);
  field('allowance', null, S.meta.defaults.max_run || 10);
  reset.onclick = () => { update([]); controls.scenario.focus(); };
  async function update(choices) {
    const seq = ++version;
    const data = Object.fromEntries(Object.entries(controls).map(([k, el]) => [k, el.value]));
    const code = data.scenario === 'code';
    const active = choices.length > 0;
    data.seats = Number(data.seats);
    data.allowance = Number(data.allowance);
    data.level = data.review === 'optional' ? 0 : Number(data.level);
    controls.panel.parentElement.hidden = data.level !== 4 || (!code && data.review === 'selected');
    for (const [k, el] of Object.entries(controls)) {
      el.disabled = active || (!code && ['staffing', 'edits', 'tests', 'builds'].includes(k)) ||
        (k === 'level' && !data.level);
    }
    reset.hidden = !active;
    grid.hidden = active;
    next.disabled = true;
    if (!controls.seats.checkValidity() || !controls.allowance.checkValidity()) {
      summary.replaceChildren();
      return;
    }
    try {
      const state = await api('/api/team/simulate', { ...data, decisions: choices });
      if (seq !== version || !dialog.open) return;
      const { preview, usage, steps } = state;
      const prompts = preview.prompts;
      const status = { blocked: fill(text.blocked, { n: preview.seats }), continue: text.paused,
        done: text.done, accept: text.ready, tie: text.dispute, waive: text.risk }[state.next];
      summary.replaceChildren(h('div', { class: 'field-row' },
        h('strong', {}, active ? fill(text.occupied, { n: state.seats }) : fill(text.preview, { n: preview.seats })),
        h('span', {}, fill(text.callCount, { n: usage.counts.dispatches || 0 })),
        h('span', {}, fill(text.left, { n: usage.remaining }))));
      if (!active && !preview.blocked) summary.append(h('div', {}, h('strong', {}, text.prompts),
        h('ol', {}, prompts.map(k => h('li', {}, text[k])))));
      if (active) {
        const staffed = steps.includes('staffed'), auditors = state.seats - 1 - Number(staffed);
        summary.prepend(h('div', { class: 'team-roster' }, h('strong', {}, text[data.scenario]),
          h('div', {}, text.architect, staffed && ' → ' + text.senior,
            auditors > 0 && ' · ' + fill(text.audit, { n: auditors }))));
      }
      if (steps.length) summary.append(h('div', { class: 'team-steps' },
        steps.map(k => h('span', { class: 'badge' }, text.steps[k]))));
      if (state.diff) summary.append(h('pre', { dir: 'ltr' }, state.diff));
      if (!code && steps.includes('submit')) summary.append(h('strong', {}, text.answer));
      if (state.delivery?.waived.length) summary.append(h('div', { class: 'notice warn' }, text.waived));
      if (status) summary.append(h('div', { class: 'notice' +
        (preview.blocked || ['continue', 'waive', 'tie'].includes(state.next) ? ' warn' : '') }, status));
      next.hidden = ['blocked', 'done'].includes(state.next);
      next.textContent = next.hidden ? '' : fill(text[state.next], { n: data.allowance });
      next.onclick = () => update([...choices, state.next]);
      next.disabled = false;
      if (active) (next.hidden ? reset : next).focus();
    } catch {
      if (seq !== version || !dialog.open) return;
      summary.textContent = text.error;
      next.hidden = false;
      next.textContent = text.retry;
      next.onclick = () => update(choices);
    } finally {
      if (seq === version) next.disabled = false;
    }
  }
  update([]);
  controls.scenario.focus();
}

// An installation belongs to a CLI, not a particular seat, chat or role.
function canChooseCli(id) {
  const info = S.meta?.agents?.[baseOf(id)];
  return !!info && !S.meta.demo && !info.api && !info.needs_stdin && (info.custom || BUILTIN.includes(baseOf(id)));
}

async function browseCli() {
  const result = await api('/api/pick-cli', {title: t('cliPath')});
  return result.path;
}

function withProgram(command, path) {
  const args = command.trimStart().replace(/^(?:"[^"]*"|\S+)/, '');
  return '"' + path + '"' + args;
}

function cliPathButton(id, label = false) {
  if (!canChooseCli(id)) return null;
  const open = () => editCliPath(baseOf(id));
  return label ? h('button', { type: 'button', class: 'btn small ghost', onclick: open }, icon('folder'), t('cliPath'))
    : iconBtn('folder', t('cliPath') + ' · ' + who(id), open, 'tool-control');
}

function editCliPath(id, changed) {
  const info = S.meta.agents[id];
  const field = h('input', {type:'text', dir:'ltr', spellcheck:'false', autocomplete:'off',
    value: info.exe || info.candidates?.[0]?.exe || '', 'aria-label': t('cliPath')});
  const error = h('p', {class:'missing-cli', role:'alert', hidden:true});
  function warn(message) { error.hidden = false; error.textContent = message; return false; }
  const browse = iconBtn('folder', t('browse'), async () => {
    browse.disabled = true;
    try {
      const path = await browseCli();
      if (path) { field.value = path; error.hidden = true; field.focus(); }
    } catch { warn(t('cliInvalid')); }
    finally { browse.disabled = false; }
  }, 'tool-control');
  const alternatives = (info.candidates || []).filter(p => p.version);
  const copies = alternatives.length > 1 ? h('select', {dir:'ltr', 'aria-label':t('cliPath'),
    onchange: e => { field.value = e.target.value; error.hidden = true; }},
    alternatives.map(p => h('option', {value:p.exe, selected:p.exe === field.value}, 'v' + p.version + ' · ' + p.exe))) : null;
  const body = h('div', {class:'stack'}, h('p', {class:'muted'}, t('cliHint')), copies,
    h('div', {class:'cli-file'}, field, browse), error);
  const apply = async (dlg, automatic) => {
    if (!automatic && !field.value.trim()) return warn(t('cliInvalid'));
    const controls = dlg.querySelectorAll('button,input,select');
    controls.forEach(el => { el.disabled = true; });
    try {
      const result = await api('/api/agents/path', {agent:id, path:automatic ? '' : field.value.trim()});
      if (result.invalid) return warn(t('cliInvalid'));
      S.meta = await api('/api/meta');
      S.auth[id] = S.meta.agents[id]?.auth;
      if (S.route.kind === 'new') renderNew();
      renderPanel(true);
      if (changed) changed();
      poll(true);
      if (!result.found) toast(t('notFound'));
    } catch (e) { return warn(t('errorPrefix', {e:e.message})); }
    finally { controls.forEach(el => { el.disabled = false; }); }
  };
  const dlg = modal(who(id) + ' · ' + t('cliPath'), body, [
    {label:t('cliAuto'), run: d => apply(d, true)},
    {label:t('cliUse'), cls:'primary', run: d => apply(d, false)}
  ]);
  field.focus();
  field.select();
  field.onkeydown = e => { if (e.key === 'Enter') { e.preventDefault(); dlg.querySelector('.primary').click(); } };
}

function cliSelect(label, sel) {
  const button = iconBtn('folder', t('cliPath'), () => editCliPath(baseOf(sel.value), update), 'tool-control');
  const update = () => { button.hidden = !canChooseCli(sel.value); };
  sel.setAttribute('aria-label', label);
  sel.addEventListener('change', update);
  update();
  return h('div', {class:'kv'}, h('span', {}, label), h('div', {class:'cli-file'}, sel, button));
}

// A datalist filters by the current value and hides the other models. Keep every choice visible.
function modelOptions(info, current) {
  const options = new Map([['', info.default_model ? t('cliDefault') + ' · ' + info.default_model : t('cliDefault')]]);
  for (const m of info.models || []) if (m.id) options.set(m.id, m.name || m.id);
  if (current && !options.has(current)) options.set(current, current);
  return options;
}

function modelPatch(info, cfg, model) {
  const next = (info.models || []).find(m => m.id === (model || info.default_model));
  return next?.efforts?.length && cfg.effort && !next.efforts.includes(cfg.effort)
    ? {model, effort: ''} : {model};
}

function modelSelect(info, cfg, save) {
  const current = cfg.model || '';
  const pick = h('select', {'aria-label': t('model'), dir:'auto'},
    Array.from(modelOptions(info, current), ([id, label]) => h('option', {value:id, selected:id === current}, label)),
    h('option', {value:'@manual'}, t('manualModel')));
  pick.title = pick.selectedOptions[0].textContent;
  pick.onchange = async () => {
    if (pick.value !== '@manual') {
      pick.disabled = true;
      try { await save(modelPatch(info, cfg, pick.value)); }
      finally { pick.disabled = false; }
      return;
    }
    pick.value = current;
    const field = h('input', {type:'text', dir:'ltr', 'aria-label':t('model'), value:current, maxlength:80,
      spellcheck:'false', autocomplete:'off', required:true, pattern:'[A-Za-z0-9][A-Za-z0-9_.\\-\\[\\]:\\/@]{0,79}'});
    const dlg = modal(t('manualModel'), field, [{label:t('applyModel'), cls:'primary', run: async () => {
      field.value = field.value.trim();
      if (!field.reportValidity()) return false;
      return save(modelPatch(info, cfg, field.value));
    }}]);
    field.onkeydown = e => { if (e.key === 'Enter') { e.preventDefault(); dlg.querySelector('.primary').click(); } };
    field.focus();
    field.select();
  };
  return pick;
}

// --- seats and roles (new-chat form) -----------------------------------------------------------------------------
// A chat may seat one CLI twice: the second seat is "claude~2". The server gives every seat its own session.
const ROLE_IDS = ['critic', 'architect', 'tester', 'pragmatist', 'security'];
const baseOf = w => String(w).split('~')[0];
function nextSeat(base, members) {
  for (let n = 2; n <= 9; n++) if (!members.includes(`${base}~${n}`)) return `${base}~${n}`;
  return null;
}
function roleLabel(role) { return ROLE_IDS.includes(role) ? t('role_' + role) : role; }
// A select of preset roles plus "own role…"; `set` gets '' (no role), a preset id or the user's text.
function roleSelect(value, set) {
  const own = value && !ROLE_IDS.includes(value);
  const sel = h('select', { class: 'mini-select', 'aria-label': t('role') },
    h('option', { value: '' }, t('noRole')),
    ROLE_IDS.map(r => h('option', { value: r, selected: r === value }, t('role_' + r))),
    own ? h('option', { value: value, selected: true }, value.slice(0, 30) + (value.length > 30 ? '…' : '')) : null,
    h('option', { value: '\u0000own' }, t('ownRole')));
  sel.addEventListener('change', () => {
    if (sel.value !== '\u0000own') return set(sel.value);
    const text = prompt(t('rolePrompt'), own ? value : '');
    set(text && text.trim() ? text.trim().slice(0, 300) : value || '');
  });
  return sel;
}
// The participant list of the new-chat form: a checkbox per CLI, a role per seat, "+" for a second seat.
function seatsEditor(f, order, rerender) {
  f.roles = f.roles || {};
  for (const id of Object.keys(f.seatChoices || {})) if (!f.members.includes(id)) delete f.seatChoices[id];
  const setRole = w => r => { if (r) f.roles[w] = r; else delete f.roles[w]; rerender(); };
  const rows = [];
  for (const a of order) {
    const info = (S.meta && S.meta.agents[a]) || {};
    const on = f.members.includes(a);
    rows.push(h('div', { class: `seat ${tone(a)}${found(a) ? '' : ' off'}` },
      h('label', { class: 'member' },
        h('input', { type: 'checkbox', checked: on, disabled: !on && !found(a) && !S.scanning,
          onchange: e => { f.selected = true; f.members = e.target.checked ? [...f.members, a] : f.members.filter(x => x !== a && baseOf(x) !== a); rerender(); } }),
        h('span', { class: 'swatch' }), h('span', {}, who(a)), info.api ? h('span', { class: 'faint' }, 'API · ' + info.model) : null, info.custom && !info.verified ? h('span', { class: 'faint' }, t('unverified')) : null),
      !info.api && !info.found && !S.scanning ? cliPathButton(a) : null,
      info.api && !info.found ? apiButton('apiUnlock', () => editProfile(info)) : null,
      on && (f.moreSeats || f.roles[a]) ? roleSelect(f.roles[a] || '', setRole(a)) : null,
      on && f.moreSeats && nextSeat(a, f.members) ? iconBtn('plus', t('addSeat', { who: who(a) }), () => { f.members.push(nextSeat(a, f.members)); rerender(); }) : null));
    for (const seat of f.members.filter(m => m !== a && baseOf(m) === a)) {
      rows.push(h('div', { class: `seat sub ${tone(a)}` }, h('span', { class: 'member' }, h('span', { class: 'swatch' }), h('span', {}, who(seat))),
        roleSelect(f.roles[seat] || '', setRole(seat)),
        iconBtn('x', t('removeSeat'), () => {
          f.members = f.members.filter(x => x !== seat); delete f.roles[seat];
          if (f.seatChoices) delete f.seatChoices[seat];
          rerender();
        }),
        !info.api && info.has_model ? h('label', {class:'kv seat-model'}, h('span', {}, t('model')),
          modelSelect(info, seatAgents([seat])[seat], patch => {
            f.seatChoices ||= {};
            f.seatChoices[seat] = {...f.seatChoices[seat], ...patch};
            rerender();
          })) : null));
    }
  }
  return h('div', { class: 'seats' }, rows);
}

// --- topic templates ---------------------------------------------------------------------------------------------
// A template fills the topic, picks a mode and hands out roles in turn; everything stays editable.
const TEMPLATES = {
  review: { mode: 'blind', roles: ['critic', 'tester'] },
  arch: { mode: 'discuss', roles: ['architect', 'pragmatist'] },
  bug: { mode: 'blind', roles: ['tester', 'critic'] },
  feature: { mode: 'discuss', roles: ['architect', 'pragmatist'] },
  security: { mode: 'blind', roles: ['security', 'critic'] },
};
function templateSelect(f, rerender) {
  const sel = h('select', { class: 'mini-select', 'aria-label': t('template') }, h('option', { value: '' }, t('tplNone')),
    Object.keys(TEMPLATES).map(id => h('option', { value: id }, t('tpl_' + id))));
  sel.addEventListener('change', () => {
    const tpl = TEMPLATES[sel.value]; if (!tpl) return;
    if (!f.topic.trim() || confirm(t('tplReplace'))) { f.topic = t('tplTopic_' + sel.value); setDraft(newKey(f.project), f.topic); }
    f.mode = tpl.mode; f.modeChosen = true;
    f.roles = {};
    f.members.forEach((m, i) => (f.roles[m] = tpl.roles[i % tpl.roles.length]));
    rerender();
  });
  return h('label', { class: 'inline-field' }, h('span', { class: 'faint' }, t('template')), sel);
}

// --- budget ------------------------------------------------------------------------------------------------------
function budgetFields(value, set) {
  const b = Object.assign({ tokens: 0, usd: 0 }, value || {});
  const tokensIn = h('input', { class: 'num wide', type: 'number', min: 0, step: 10000, value: b.tokens || '', placeholder: '∞', 'aria-label': t('tokensShort') });
  const usdIn = h('input', { class: 'num', type: 'number', min: 0, step: 0.000001, value: b.usd || '', placeholder: '∞', 'aria-label': '$' });
  const changed = () => set({ tokens: +tokensIn.value || 0, usd: +usdIn.value || 0 });
  tokensIn.addEventListener('change', changed); usdIn.addEventListener('change', changed);
  return h('div', { class: 'field-row', title: t('budgetHelp') }, tokensIn, h('span', { class: 'muted' }, t('tokensShort')), h('span', { class: 'muted' }, '$'), usdIn);
}
function usdText(value) {
  return Number(value || 0).toFixed(12).replace(/(\.\d{2,}?)0+$/, '$1');
}
function spentText(spent) {
  const s = spent || {};
  return t('spentVal', { tokens: tokens(s.tokens || 0), usd: usdText(s.usd) });
}

// --- "discuss changes": pick a Git range for the new chat ----------------------------------------------------------
function changesLabel(c) { return c.base ? `${c.base} → ${c.head || t('workingTree')}` : t('uncommitted'); }
async function pickChanges(f, rerender) {
  const project = f.project;
  let info;
  try { info = await api('/api/git?project=' + encodeURIComponent(project)); } catch (e) { return fail(e); }
  if (f.project !== project || S.route.kind !== 'new') return;
  if (!info.repo) return toast(t('notRepo'));
  const refs = [...info.branches.map(b => [b, b]), ...info.commits.map(c => [c.sha, `${c.sha} ${c.subject}`.slice(0, 70)])];
  const base = h('select', {}, h('option', { value: '' }, t('uncommitted')), refs.map(([v, l]) => h('option', { value: v }, l)));
  const head = h('select', { disabled: true }, h('option', { value: '' }, t('workingTree')), info.branches.map(b => h('option', { value: b }, b)));
  base.addEventListener('change', () => { head.disabled = !base.value; if (!base.value) head.value = ''; });
  modal(t('changes'), h('div', { class: 'stack' }, h('p', { class: 'muted' }, t('changesLead')),
    h('label', { class: 'kv' }, h('span', {}, t('base')), base), h('label', { class: 'kv' }, h('span', {}, t('head')), head)),
  [{ label: t('use'), cls: 'primary', run: () => {
    if (f.project === project && S.route.kind === 'new') { f.changes = { base: base.value, head: head.value }; rerender(); }
  } }]);
}

// --- project files as attachments ----------------------------------------------------------------------------------
// Entry point for app.js attachBar(): opens a filterable list; each click attaches one file to `list`.
function pickProjectFile(pid, list, onchange) {
  if (!pid) return;
  const input = h('input', { type: 'search', placeholder: t('filesPh'), spellcheck: 'false', autocomplete: 'off' });
  const out = h('ul', { class: 'file-list' });
  let timer = 0, seq = 0;
  const load = async () => {
    const mine = ++seq;
    try {
      const r = await api(`/api/files?project=${encodeURIComponent(pid)}&q=${encodeURIComponent(input.value)}`);
      if (mine !== seq) return;  // a newer filter is already on its way
      out.replaceChildren(...(r.files.length ? r.files.map(p => h('li', {}, h('button', { type: 'button', class: 'link',
        onclick: () => { if (!list.some(a => a.path === p)) list.push({ kind: 'file', project: pid, name: p, path: p }); onchange(); toast(t('fileAdded', { p })); } }, p)))
        : [h('li', { class: 'muted' }, t('filesNone'))]));
    } catch (e) { fail(e); }
  };
  input.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(load, 200); });
  modal(t('filesTitle'), h('div', { class: 'stack' }, input, out));
  load(); input.focus();
}

// --- arbiter verdict -----------------------------------------------------------------------------------------------
function openVerdict() {
  const c = S.chat, chat = S.route.key; if (!c) return;
  const ids = [...new Set([...c.members, ...((S.meta && S.meta.order) || []).filter(a => found(a) || canChooseCli(a))])];
  const sel = h('select', {}, ids.map(a => h('option', { value: a }, who(a) + (c.members.includes(a) ? '' : ' ★'))));
  const outsider = ids.find(a => !c.members.includes(a) && !apiInfo(a) && found(a));  // an outsider is the most neutral default
  if (outsider) sel.value = outsider;
  modal(t('verdictTitle'), h('div', { class: 'stack' }, h('p', { class: 'muted' }, t('verdictLead')),
    cliSelect(t('arbiter'), sel)),
  [{ label: t('askArbiter'), cls: 'primary', run: () => {
    const id = baseOf(sel.value), rule = apiRule(id);
    if (canChooseCli(id) && !found(id)) { editCliPath(id); return false; }
    const needs = apiInfo(id) && !S.meta.demo && rule.level === 'chat' && c.api_approved?.[id] !== rule.revision;
    if (needs && !confirm(apiNotice([sel.value]) + '\n\n' + t('apiVerdict'))) return false;
    return chat === S.route.key && act('verdict', { chat, agent: sel.value, consent: needs ? rule.revision : '' });
  } }]);
}

// --- tasks from the summary: PLAN.md or GitHub issues ---------------------------------------------------------------
async function openTasks() {
  const chat = S.route.key;
  let r;
  try { r = await api('/api/tasks?chat=' + encodeURIComponent(chat)); } catch (e) { return fail(e); }
  if (S.route.key !== chat) return;
  if (!r.tasks.length) return toast(t('noTasks'));
  const boxes = r.tasks.map(task => ({ task, box: h('input', { type: 'checkbox', checked: true }) }));
  const picked = () => boxes.filter(b => b.box.checked).map(b => b.task);
  const savePlan = async () => {
    const overwrite = r.plan_exists && confirm(t('planExists'));
    if (r.plan_exists && !overwrite) return false;
    try { const x = await api('/api/chat/plan', { chat, tasks: picked(), overwrite }); toast(t('planSaved', { p: x.path }), 6000); }
    catch (e) { fail(e); return false; }
  };
  const issues = async () => {
    const tasks = picked();
    if (!confirm(t('issuesConfirm', { n: tasks.length }))) return false;
    try {
      const x = await api('/api/chat/issues', { chat, tasks });
      const ok = x.issues.filter(i => i.url);
      toast(t('issuesDone', { n: ok.length, all: tasks.length }) + (ok.length < tasks.length ? ' ' + (x.issues.find(i => i.error) || {}).error : ''), 9000);
    } catch (e) { fail(e); return false; }
  };
  modal(t('tasksTitle'), h('div', { class: 'stack' }, h('p', { class: 'muted' }, t('tasksLead')),
    h('ul', { class: 'task-list' }, boxes.map(b => h('li', {}, h('label', {}, b.box, h('span', {}, b.task))))),
    r.gh ? null : h('p', { class: 'faint' }, t('noGh'))),
  [{ label: t('savePlan'), run: savePlan }, { label: t('createIssues'), cls: 'primary', disabled: !r.gh, run: issues }]);
}

// --- chat management -----------------------------------------------------------------------------------------------
async function forkChat(m) {
  try { const r = await api('/api/chat/fork', { chat: S.route.key, id: m.id }); await loadTree(); go(chatHash(r.chat)); } catch (e) { fail(e); }
}
async function renameChat() {
  const title = prompt(t('renamePrompt'), S.chat ? S.chat.title : '');
  if (!title || !title.trim()) return;
  await act('rename', { title: title.trim() }); loadTree();
}
async function deleteChat() {
  const chat = S.route.key, w = S.chat && S.chat.work;
  const dir = (S.meta && S.meta.defaults.chat_dir) || '.tablerond';
  const warning = w && w.status === 'ready' ? '\n' + t('workDropConfirm', { b: w.branch }) : '';
  if (!confirm(t('deleteConfirm', { n: S.chat ? S.chat.title : '', dir }) + warning)) return;
  try {
    await api('/api/chat/delete', { chat, review: w && w.review });
    setDraft(chat, ''); S.pending.delete(chat);
    await loadTree(); if (S.route.key === chat) go('#/');
  } catch (e) { fail(e); }
}

// --- notifications ---------------------------------------------------------------------------------------------------
// Entry point watchChats(tree) runs on every sidebar refresh. A chat that stops working (running/busy → paused/idle)
// is announced while the tab is hidden: a system notification if allowed, and a short beep if sound is on.
const NOTE = { on: store.get('tablerond.notify', false), last: null };
function notifyButton() {
  const btn = $('notify-btn'); if (!btn) return;
  btn.replaceChildren(icon(NOTE.on ? 'bell' : 'belloff'));
  btn.title = NOTE.on ? t('notifyOn') : t('notifyOff'); btn.setAttribute('aria-label', btn.title);
  btn.setAttribute('aria-pressed', String(NOTE.on));
}
async function toggleNotify() {
  NOTE.on = !NOTE.on; store.set('tablerond.notify', NOTE.on); notifyButton();
  if (NOTE.on && 'Notification' in window && Notification.permission === 'default') {
    if ((await Notification.requestPermission()) !== 'granted') toast(t('notifyDenied'));
  }
  if (NOTE.on) beep();  // also unlocks audio: browsers allow sound only after a click
}
let audio;
function beep() {
  try {
    audio = audio || new AudioContext();
    const osc = audio.createOscillator(), gain = audio.createGain();
    osc.frequency.value = 880; gain.gain.setValueAtTime(0.08, audio.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.0001, audio.currentTime + 0.35);
    osc.connect(gain).connect(audio.destination); osc.start(); osc.stop(audio.currentTime + 0.35);
  } catch { /* no audio here */ }
}
function watchChats(tree) {
  const now = {};
  for (const p of tree.projects) for (const c of p.chats) now[c.key] = { status: c.waiting ? 'waiting' : c.status, title: c.title, project: p.name };
  const before = NOTE.last; NOTE.last = now;
  if (!before || !NOTE.on) return;
  for (const [key, c] of Object.entries(now)) {
    const was = before[key] && before[key].status;
    if (c.status === 'waiting' ? was === 'waiting' :
      !(was === 'running' || was === 'busy') || !(c.status === 'paused' || c.status === 'idle')) continue;
    if (!document.hidden && S.route.key === key) continue;  // the user is looking at it
    beep();
    if ('Notification' in window && Notification.permission === 'granted') {
      const n = new Notification(`${c.title}`, { body: `${c.project} · ${t(c.status === 'waiting' ? 'requestPending' : c.status === 'paused' ? 'notifyPaused' : 'notifyStopped')}`, tag: key, icon: '/icon.svg' });
      n.onclick = () => { focus(); go(chatHash(key)); n.close(); };
    }
  }
}

// --- system messages with details ------------------------------------------------------------------------------------
// Entry point sysDetails(m) for app.js messageEl(): extra content shown under a system line.
function sysDetails(m) {
  if (m.key !== 'changes_since' || !m.args) return null;
  return h('details', { class: 'sys-details' }, h('summary', {}, t('changes')),
    h('pre', {}, [m.args.log, m.args.stat].filter(Boolean).join('\n\n')));
}

addEventListener('DOMContentLoaded', () => {
  const btn = $('notify-btn');
  if (btn) btn.addEventListener('click', toggleNotify);
  notifyButton();
});

// --- work mode (optional, off by default) ----------------------------------------------------------------------------
// Entry points: workSettings() in the defaults panel, workBarButton(c) in the top bar, workCard(c) in the chat panel.
// The server does the real work and re-checks everything (work.py); the page only offers the choices.
const workOn = () => !!(S.meta && S.meta.defaults.work_mode);
const workWaiting = c => !!(c && c.work && c.work.review && c.work.status === 'ready' && !c.work_pending && !c.busy.length);
function workSettings() {
  const set = async on => {
    if (on && !confirm(t('workModeConfirm'))) { renderPanel(true); return; }
    try { await api('/api/defaults', { work_mode: on }); S.meta.defaults.work_mode = on; renderPanel(true); } catch (e) { fail(e); }
  };
  return h('div', { class: 'agent' }, toggle(t('workMode'), workOn(), set), h('p', { class: 'faint small' }, t('workModeHelp')));
}
function workBarButton(c) {
  if (!workOn() || !c.members.some(m => BUILTIN.includes(String(m).split('~')[0]))) return null;
  if (c.work_pending || (c.work && ['running', 'ready', 'interrupted', 'error'].includes(c.work.status))) return null;
  return barButton('edit', t('implement'), openImplement);
}
function openImplement() {
  const c = S.chat, chat = S.route.key; if (!c) return;
  const workers = c.members.filter(m => BUILTIN.includes(String(m).split('~')[0]));
  const sel = h('select', {}, workers.map(a => h('option', { value: a }, who(a))));
  const note = h('textarea', { rows: 3, placeholder: t('workNote') });
  modal(t('implementTitle'), h('div', { class: 'stack' }, h('p', { class: 'muted' }, t('implementLead')),
    cliSelect(t('implementer'), sel), note),
  [{ label: t('implementStart'), cls: 'primary', run: async () => {
    if (canChooseCli(sel.value) && !found(baseOf(sel.value))) { editCliPath(baseOf(sel.value)); return false; }
    try { await api('/api/chat/work', { chat, agent: sel.value, note: note.value }); poll(true); } catch (e) { fail(e); return false; }
  } }]);
}
async function resolveWork(chat, work, action) {
  if (action === 'drop' && !confirm(t('workDropConfirm', { b: work.branch }))) return false;
  try {
    await api('/api/chat/work/resolve', { chat, action, review: work.review || work.discard });
    poll(true);
  } catch (e) { fail(e); poll(true); return false; }
}

function patchPreview(bytes) {
  // A lossy decoder could give two different byte sequences the same displayed diff.
  const text = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(bytes);
  return wsVisible(text);
}

function reviewChanges(chat, work, action) {
  const path = '/api/export?fmt=work&chat=' + encodeURIComponent(chat) + '&review=' + encodeURIComponent(work.review);
  const submit = async () => {
    if (action === 'apply' && !confirm(t('workApplyConfirm'))) return false;
    return resolveWork(chat, work, action);
  };
  request(path).then(r => r.arrayBuffer()).then(bytes => {
    if (chat !== S.route.key || S.chat?.work?.review !== work.review) return toast(t('previewExpired'));
    const download = { label: t('downloadDiff'), run: () => { downloadFile(path); return false; } };
    let text;
    try { text = patchPreview(bytes); }
    catch { return modal(t('reviewChanges'), h('p', { class: 'error' }, tt('invalidPatch')), [download]); }
    modal(t('reviewChanges'), h('div', { class: 'stack' }, h('p', {}, t('workBranch', { b: work.branch })),
      h('pre', { class: 'review-patch', dir: 'ltr', tabindex: 0 }, text)), [
      download,
      { label: t(action === 'apply' ? 'workApply' : 'workKeep'), cls: 'primary', run: submit },
    ]);
  }).catch(fail);
}

function workCard(c) {
  const w = c.work, chat = S.route.key;
  if (!w || !['running', 'ready', 'interrupted', 'error', 'unverified'].includes(w.status)) return null;
  const button = (label, run, cls = '') => h('button', { type: 'button', class: 'btn small ' + cls, onclick: run }, t(label));
  const pending = ['error', 'interrupted'].includes(w.status);
  const choices = workWaiting(c) || (pending && !c.busy.length);
  return h('div', { class: 'agent work-card' },
    h('div', { class: 'agent-head' }, icon('branch'), h('b', {}, t('workTitle')), h('span', { class: 'ver' }, who(w.by))),
    h('div', { class: 'path' }, h('span', {}, t('workBranch', { b: w.branch }))),
    w.status === 'ready' && w.stat ? h('pre', { class: 'work-stat' }, wsVisible(w.stat)) : null,
    pending ? h('p', { class: 'muted' }, t('workInterrupted'), ' ', w.error || '') : null,
    w.status === 'unverified' ? h('p', { class: 'muted' }, t('workUnverified')) : null,
    choices ? h('div', { class: 'field-row wrap' },
      pending ? button('refreshDiff', () => resolveWork(chat, w, 'refresh'), 'primary') : [
        button('workKeep', () => reviewChanges(chat, w, 'keep'), 'primary'),
        button('workApply', () => reviewChanges(chat, w, 'apply'))],
      button('workDrop', () => resolveWork(chat, w, 'drop'), 'ghost danger'))
      : w.status === 'running' ? h('div', { class: 'faint' }, t('workRunningNote')) : null);
}
