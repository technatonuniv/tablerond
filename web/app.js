/* Tablerond page: vanilla JS, no build step, no external requests.
   Scripts (all deferred, in this order, sharing the global scope): i18n.js texts, app.js core views and polling,
   features.js the tools added in 0.5 (dialogs, templates, roles, Git changes, project files, tasks, notifications). */
'use strict';

const BUILTIN = ['claude', 'codex'];
let LANG = 'en';
const fill = (s, a) => (a ? s.replace(/\{(\w+)\}/g, (m, k) => (k in a ? a[k] : m)) : s);
const t = (k, a) => fill((I18N[LANG] && I18N[LANG][k]) ?? I18N.en[k] ?? k, a);
function who(w) {
  if (Array.isArray(w)) return w.map(who).join(', ');
  if (w === 'owner' || w === 'system') return t(w);
  if (S.chat && S.chat.names && S.chat.names[w]) return S.chat.names[w];
  const [base, seat] = String(w || '').split('~');  // 'claude~2' is a second seat of Claude: "Claude 2"
  const name = (S.meta && S.meta.agents[base] && S.meta.agents[base].name) || base;
  return seat ? `${name} ${seat}` : name;
}
function tone(w) {  // a colour class: built-ins have their own, other CLIs take one of four; seats share it
  w = String(w).split('~')[0];
  if (BUILTIN.includes(w) || w === 'owner') return w;
  const order = (S.meta && S.meta.order) || [];
  const i = Math.max(0, order.indexOf(w) - BUILTIN.length);
  return `cx c${i % 4}`;
}

// --- helpers -----------------------------------------------------------------------------------------------
const $ = id => document.getElementById(id);
function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === 'class') el.className = v;
    else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'value') el.value = v;
    else if (k === 'checked') el.checked = !!v;
    else el.setAttribute(k, v === true ? '' : v);
  }
  for (const kid of kids.flat(9)) if (kid != null && kid !== false) el.append(kid instanceof Node ? kid : String(kid));
  return el;
}
const ICONS = {
  plus: 'M8 3v10M3 8h10', chev: 'M4 6l4 4 4-4', x: 'M4 4l8 8M12 4l-8 8', menu: 'M2.5 4.5h11M2.5 8h11M2.5 11.5h11',
  pause: 'M5.5 3.5v9M10.5 3.5v9', play: 'M5 3.2l7.5 4.8L5 12.8z', stop: 'M4 4h8v8H4z', send: 'M2.5 8h10M8.5 4l4 4-4 4',
  panel: 'M2.5 3.5h11v9h-11zM10 3.5v9', copy: 'M5.5 5.5h7v7h-7zM3.5 10.5v-7h7', folder: 'M2 4.5h4l1.5 1.5H14v6.5H2z',
  refresh: 'M13 8a5 5 0 1 1-1.5-3.5M13 3v2.5h-2.5', clip: 'M10.5 5l-4.2 4.2a1.2 1.2 0 0 0 1.7 1.7l4.6-4.6a2.6 2.6 0 0 0-3.7-3.7L4.3 7.2a4 4 0 0 0 5.7 5.7l3.3-3.3',
  link: 'M7 9a2.5 2.5 0 0 0 3.5 0l2-2A2.5 2.5 0 0 0 9 3.5L8 4.5M9 7a2.5 2.5 0 0 0-3.5 0l-2 2A2.5 2.5 0 0 0 7 12.5l1-1',
  quote: 'M3 5.5h4v4H4.5L3 12zM9 5.5h4v4h-2.5L9 12z', pin: 'M8 10.5V14M5 10.5h6l-1-2.5V3.5H6V8z', redo: 'M12.5 5.5H6a3 3 0 0 0 0 6h4M10 3l2.5 2.5L10 8',
  doc: 'M4 2.5h5l3 3v8H4zM9 2.5v3h3M6 8.5h4M6 11h4', search: 'M7 11.5a4.5 4.5 0 1 1 0-9 4.5 4.5 0 0 1 0 9zM10.3 10.3L13.5 13.5',
  down: 'M8 3v8M4.5 7.5L8 11l3.5-3.5M3 13.5h10', bolt: 'M9 2L4 9h4l-1 5 5-7H8z',
  bell: 'M4 11V7.5a4 4 0 0 1 8 0V11l1 1.5H3zM6.5 14h3', belloff: 'M4 11V7.5a4 4 0 0 1 8 0V11l1 1.5H3zM6.5 14h3M2.5 2.5l11 11',
  fork: 'M5 2.5v4.5a3 3 0 0 0 3 3h0a3 3 0 0 1 3 3v.5M11 2.5v4M5 7v6.5', edit: 'M3 13l.6-2.6L10.5 3.5l2 2-6.9 6.9zM9.5 4.5l2 2',
  trash: 'M3 4.5h10M6.5 4.5V3h3v1.5M4.5 4.5l.7 9h5.6l.7-9', scale: 'M8 2.5v11M5 13.5h6M3 5h10M3 5l-1.5 4a1.8 1.8 0 0 0 3 0zM13 5l-1.5 4a1.8 1.8 0 0 0 3 0z',
  list: 'M6 4h7.5M6 8h7.5M6 12h7.5M2.5 4h.5M2.5 8h.5M2.5 12h.5', branch: 'M5 3v10M11 3v3a3 3 0 0 1-3 3H5',
};
function icon(name) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('viewBox', '0 0 16 16'); svg.setAttribute('aria-hidden', 'true');
  const p = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  p.setAttribute('d', ICONS[name]); p.setAttribute('fill', name === 'play' || name === 'stop' ? 'currentColor' : 'none');
  p.setAttribute('stroke', 'currentColor'); p.setAttribute('stroke-width', '1.6');
  p.setAttribute('stroke-linecap', 'round'); p.setAttribute('stroke-linejoin', 'round');
  svg.append(p); return svg;
}
const iconBtn = (name, label, onclick, cls = '') => h('button', { class: `icon-btn ${cls}`, type: 'button', title: label, 'aria-label': label, onclick }, icon(name));
async function api(path, body) {
  const opts = body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
  const r = await fetch(path, opts);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || `HTTP ${r.status}`);
  return data;
}
let toastTimer;
function toast(text, ms = 3500) {
  const el = $('toast'); el.textContent = text; el.hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => (el.hidden = true), ms);
}
const fail = e => toast(t('errorPrefix', { e: e.message || e }), 6000);
function tokens(n) {
  if (n == null) return '—';
  if (n >= 1e6) return (n / 1e6).toFixed(n % 1e6 ? 1 : 0).replace(/\.0$/, '') + 'M';
  if (n >= 1e3) return (n / 1e3).toFixed(n >= 1e5 ? 0 : 1).replace(/\.0$/, '') + 'k';
  return String(n);
}
function duration(sec) {
  sec = Math.max(0, Math.round(sec));
  const d = Math.floor(sec / 86400), hh = Math.floor(sec % 86400 / 3600), m = Math.floor(sec % 3600 / 60);
  const u = LANG === 'ru' ? ['д', 'ч', 'мин'] : ['d', 'h', 'm'];
  if (d) return `${d}${u[0]} ${hh}${u[1]}`;
  if (hh) return `${hh}${u[1]} ${m}${LANG === 'ru' ? ' ' : ''}${u[2]}`;
  return `${m}${LANG === 'ru' ? ' ' : ''}${u[2]}`;
}
function clock(sec) { const s = Math.max(0, Math.floor(sec)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`; }
function when(ts) {
  const d = new Date(ts * 1000), now = new Date();
  const same = d.toDateString() === now.toDateString();
  return d.toLocaleString(LANG, same ? { hour: '2-digit', minute: '2-digit' } : { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
}
function ago(ts) {
  const s = Date.now() / 1000 - ts;
  if (s < 3600) return Math.max(1, Math.round(s / 60)) + (LANG === 'ru' ? ' мин' : 'm');
  if (s < 86400) return Math.round(s / 3600) + (LANG === 'ru' ? ' ч' : 'h');
  if (s < 86400 * 7) return Math.round(s / 86400) + (LANG === 'ru' ? ' д' : 'd');
  return new Date(ts * 1000).toLocaleDateString(LANG, { day: 'numeric', month: 'short' });
}
async function copyText(text) {
  try { await navigator.clipboard.writeText(text); toast(t('copied')); } catch { toast(text); }
}
const store = {
  get: (k, d) => { try { const v = localStorage.getItem(k); return v == null ? d : JSON.parse(v); } catch { return d; } },
  set: (k, v) => { try { v == null || v === '' ? localStorage.removeItem(k) : localStorage.setItem(k, JSON.stringify(v)); } catch { /* quota */ } },
};

// --- markdown (escape first, then a small safe subset) -------------------------------------------------------
const esc = s => s.replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
function inline(src) {
  const codes = [];
  let s = src.replace(/`([^`\n]+)`/g, (m, c) => { codes.push(c); return `\u0000${codes.length - 1}\u0000`; });
  s = esc(s)
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/(^|[^*\w])\*(?!\s)([^*\n]+?)\*(?!\w)/g, '$1<em>$2</em>')
    .replace(/\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>')
    .replace(/(^|[\s(])(https?:\/\/[^\s<)]+)/g, '$1<a href="$2" target="_blank" rel="noopener noreferrer">$2</a>');
  return s.replace(/\u0000(\d+)\u0000/g, (m, i) => `<code>${esc(codes[+i])}</code>`);
}
function markdown(text) {
  const lines = text.replace(/\r/g, '').split('\n');
  const out = [];
  let para = [];
  const flush = () => { if (para.length) { out.push('<p>' + para.map(inline).join('<br>') + '</p>'); para = []; } };
  const cells = l => l.trim().replace(/^\||\|$/g, '').split('|').map(c => c.trim());
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    let m;
    if ((m = line.match(/^\s*(```|~~~)\s*([\w+-]*)/))) {
      flush();
      const body = [];
      for (i++; i < lines.length && !lines[i].trim().startsWith(m[1]); i++) body.push(lines[i]);
      out.push(`<pre><code>${esc(body.join('\n'))}</code></pre>`);
    } else if (!line.trim()) flush();
    else if ((m = line.match(/^(#{1,6})\s+(.*)$/))) { flush(); const n = Math.min(m[1].length + 2, 6); out.push(`<h${n}>${inline(m[2])}</h${n}>`); }
    else if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(line)) { flush(); out.push('<hr>'); }
    else if (line.trim().startsWith('|') && i + 1 < lines.length && /^\s*\|?\s*:?-{2,}/.test(lines[i + 1])) {
      flush();
      const head = cells(line); i++;
      const rows = [];
      while (i + 1 < lines.length && lines[i + 1].trim().startsWith('|')) rows.push(cells(lines[++i]));
      out.push('<div class="tbl"><table><thead><tr>' + head.map(c => `<th>${inline(c)}</th>`).join('') + '</tr></thead><tbody>' +
        rows.map(r => '<tr>' + r.map(c => `<td>${inline(c)}</td>`).join('') + '</tr>').join('') + '</tbody></table></div>');
    } else if ((m = line.match(/^\s*([-*+]|\d+[.)])\s+(.*)$/))) {
      flush();
      const ordered = /\d/.test(m[1]);
      const items = [m[2]];
      while (i + 1 < lines.length) {
        const n = lines[i + 1].match(/^\s*([-*+]|\d+[.)])\s+(.*)$/);
        if (n && /\d/.test(n[1]) === ordered) { items.push(n[2]); i++; }
        else if (lines[i + 1].match(/^\s{2,}\S/) && items.length) { items[items.length - 1] += '\n' + lines[++i].trim(); }
        else break;
      }
      const tag = ordered ? 'ol' : 'ul';
      out.push(`<${tag}>` + items.map(x => `<li>${x.split('\n').map(inline).join('<br>')}</li>`).join('') + `</${tag}>`);
    } else if ((m = line.match(/^>\s?(.*)$/))) {
      flush();
      const q = [m[1]];
      while (i + 1 < lines.length && /^>/.test(lines[i + 1])) q.push(lines[++i].replace(/^>\s?/, ''));
      out.push('<blockquote>' + q.map(inline).join('<br>') + '</blockquote>');
    } else para.push(line);
  }
  flush();
  return out.join('');
}
function mdEl(text, cls = 'md') { const el = h('div', { class: cls }); el.innerHTML = markdown(text); return el; }  // markdown() escapes all it does not make

// --- state -------------------------------------------------------------------------------------------------
const S = {
  meta: null, tree: { projects: [] }, rev: -1, agentsRev: -1, quotas: {}, auth: {}, logins: {}, scanning: true, online: true,
  route: { kind: 'home' }, chat: null, since: 0, msgs: [], extrasSig: '',
  closed: store.get('tablerond.closed', {}),
  newForm: { project: store.get('tablerond.project', ''), topic: store.get('tablerond.draft.new', ''), first: null, max_run: null, lang: null,
             mode: null, members: null, web: null, brief: null },
  pending: { chat: [], new: [] }, panelSig: '', pollTimer: 0, pollSeq: 0,
};

function routeFromHash() {
  const parts = location.hash.replace(/^#\/?/, '').split('/').filter(Boolean).map(decodeURIComponent);
  if (parts[0] === 'c' && parts[1] && parts[2]) return { kind: 'chat', key: `${parts[1]}/${parts[2]}`, pid: parts[1], focus: parts[3] };
  if (parts[0] === 'search' && parts[1]) return { kind: 'search', q: parts[1] };
  if (parts[0] === 'new' && parts[1]) return { kind: 'new', pid: parts[1] };
  return { kind: 'new', pid: '' };
}
const chatHash = (key, focus) => '#/c/' + key.split('/').map(encodeURIComponent).join('/') + (focus != null ? '/' + focus : '');

function chooseLang() {
  const pref = store.get('tablerond.lang', 'auto');
  let lang = pref;
  if (pref === 'auto') {
    const sys = S.meta && S.meta.lang;
    const nav = (navigator.languages && navigator.languages[0]) || navigator.language || 'en';
    lang = sys || (nav.toLowerCase().startsWith('ru') ? 'ru' : 'en');
  }
  LANG = I18N[lang] ? lang : 'en';
  document.documentElement.lang = LANG;
}

// --- static texts --------------------------------------------------------------------------------------------
function renderStatic() {
  document.querySelectorAll('[data-i18n]').forEach(el => (el.textContent = t(el.dataset.i18n)));
  document.querySelectorAll('[data-i18n-label]').forEach(el => el.setAttribute('aria-label', t(el.dataset.i18nLabel)));
  $('side-close').replaceChildren(icon('x'));
  $('new-chat').replaceChildren(icon('plus'), t('newChat'));
  $('add-project').replaceChildren(icon('folder'), t('addProject'));
  $('search').placeholder = t('search'); $('search').setAttribute('aria-label', t('search'));
  $('search-icon').replaceChildren(icon('search'));
  const sel = $('lang-select');
  const pref = store.get('tablerond.lang', 'auto');
  sel.replaceChildren(...[['auto', t('langAuto')], ['en', 'English'], ['ru', 'Русский']]
    .map(([v, l]) => h('option', { value: v, selected: v === pref }, l)));
  $('version').textContent = S.meta ? 'v' + S.meta.version : '';
  $('project-path').placeholder = t('pathPh', { ex: S.meta && S.meta.platform === 'win32' ? 'C:\\code\\my-app' : '~/code/my-app' });
}

// --- sidebar -----------------------------------------------------------------------------------------------
function renderTree() {
  const nav = $('tree');
  const activeKey = S.route.kind === 'chat' ? S.route.key : '';
  nav.replaceChildren(...S.tree.projects.map(p => {
    const closed = !!S.closed[p.id];
    const toggle = () => { S.closed[p.id] = !S.closed[p.id]; store.set('tablerond.closed', S.closed); renderTree(); };
    return h('div', { class: `proj${closed ? ' closed' : ''}${p.exists ? '' : ' missing'}` },
      h('div', { class: 'proj-row' },
        h('button', { class: 'proj-toggle', type: 'button', title: p.exists ? p.path : `${t('missing')}: ${p.path}`, 'aria-expanded': String(!closed), onclick: toggle },
          icon('chev'), h('span', { class: 'name' }, p.name)),
        iconBtn('plus', `${t('newChat')}: ${p.name}`, () => { S.newForm.project = p.id; go('#/new/' + p.id); }),
        iconBtn('x', `${t('remove')}: ${p.name}`, () => removeProject(p))),
      h('ul', { class: 'chats' }, p.chats.length ? p.chats.map(c =>
        h('li', {}, h('a', { class: `chat-link${c.key === activeKey ? ' active' : ''}`, href: chatHash(c.key), title: c.title, onclick: closeDrawers },
          h('span', { class: `dot ${c.status}`, title: t('st_' + c.status, { who: who(c.busy) }) }),
          h('span', { class: 'title' }, c.forked ? icon('fork') : null, c.title),
          c.usd >= 0.01 ? h('span', { class: 'spend' }, '$' + c.usd.toFixed(2)) : null, h('time', {}, ago(c.updated))))) :
        h('li', { class: 'empty-chats' }, t('noChats'))));
  }));
}
async function removeProject(p) {
  if (!confirm(t('removeConfirm', { n: p.name }))) return;
  try { await api('/api/projects/remove', { id: p.id }); await loadTree(); if (S.route.pid === p.id) go('#/'); } catch (e) { fail(e); }
}
async function loadTree() {
  try { S.tree = await api('/api/tree'); S.rev = S.tree.rev; } catch (e) { return; }
  renderTree();
  watchChats(S.tree);
  if (S.route.kind === 'new') refreshNewProjects();
}

// --- top bar -------------------------------------------------------------------------------------------------
function barButton(name, label, onclick, cls = '') {
  return h('button', { class: `btn small ${cls}`, type: 'button', onclick, title: label }, icon(name), h('span', { class: 'label' }, label));
}
function renderBar() {
  const bar = $('bar');
  const menu = h('button', { class: 'icon-btn hide-wide', type: 'button', 'aria-label': t('menu'), onclick: () => toggleDrawer('side-open') }, icon('menu'));
  const panelBtn = iconBtn('panel', t('panel'), () => toggleDrawer('panel-open'), 'show-panel-btn');
  if (S.route.kind !== 'chat' || !S.chat) {
    const title = S.route.kind === 'search' ? t('searchTitle', { q: S.route.q }) : S.route.kind === 'chat' ? '' : t('newTitle');
    bar.replaceChildren(menu, h('div', { class: 'bar-title' }, h('h1', {}, title)), panelBtn);
    return;
  }
  const c = S.chat, project = S.tree.projects.find(p => p.id === S.route.pid);
  const status = c.status;
  const pill = h('span', { class: 'pill' }, h('span', { class: `dot ${status}` }), h('span', { class: 'label' }, t('st_' + status, { who: who(c.busy) })));
  const actions = h('div', { class: 'bar-actions' }, pill);
  if (!c.summary_pending) actions.append(barButton('doc', t('summary'), () => summarize()));
  if (!c.verdict_pending) actions.append(barButton('scale', t('verdict'), openVerdict));
  const implement = workBarButton(c); if (implement) actions.append(implement);
  if (status === 'running' || status === 'busy') actions.append(barButton('pause', t('pause'), () => act('pause')));
  if (status === 'paused' || status === 'idle') actions.append(barButton('play', t('resume'), () => act('resume')));
  if (status !== 'idle') actions.append(barButton('stop', t('stop'), () => act('stop'), 'danger'));
  const sub = [project ? project.name : '', t('mode_' + c.mode), c.web ? t('web') : '', c.brief ? t('brief') : ''].filter(Boolean).join(' · ');
  bar.replaceChildren(menu, h('div', { class: 'bar-title' }, h('h1', { title: c.title }, c.title),
    h('div', { class: 'sub', title: project ? project.path : '' }, sub)), actions, panelBtn);
}
async function act(what, extra) {
  try { await api('/api/chat/' + what, Object.assign({ chat: S.route.key }, extra || {})); poll(true); } catch (e) { fail(e); }
}
async function redo(m) {
  await act('redo', { id: m.id });
  m.superseded = true;  // the server marks it too; old messages are not sent again, so redraw it here
  const el = $('m-' + m.id); if (el) el.replaceWith(messageEl(m));
  S.extrasSig = ''; renderStrip();
}
const summarize = agent => act('summary', agent ? { agent } : {});

// --- attachments (composer and new-chat form) ------------------------------------------------------------------
const TEXT_EXT = /\.(txt|md|markdown|rst|json|ya?ml|toml|ini|cfg|csv|tsv|log|xml|html?|css|js|mjs|ts|tsx|jsx|py|rb|go|rs|java|kt|cs|c|h|cpp|hpp|sh|ps1|bat|cmd|sql|diff|patch)$/i;
function readFile(file) {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    const image = /^image\/(png|jpeg|gif|webp)$/.test(file.type);
    if (image && file.size > 5e6) return reject(new Error(t('tooBig', { n: file.name })));
    if (!image && file.size > 3e5) return reject(new Error(t('tooBig', { n: file.name })));
    r.onload = () => resolve(image ? { kind: 'image', name: file.name, data: r.result } : { kind: 'text', name: file.name, content: r.result });
    r.onerror = () => reject(r.error);
    if (image) r.readAsDataURL(file); else if (TEXT_EXT.test(file.name) || file.type.startsWith('text/') || !file.type) r.readAsText(file); else reject(new Error(t('tooBig', { n: file.name })));
  });
}
const ATT_ICON = { url: 'link', page: 'link', file: 'doc' };
function attachBar(slot, onchange) {
  const list = S.pending[slot];
  const input = h('input', { type: 'file', multiple: true, hidden: true });
  input.addEventListener('change', async () => {
    for (const f of input.files) { try { list.push(await readFile(f)); } catch (e) { fail(e); } }
    input.value = ''; onchange();
  });
  const addUrl = () => { const url = prompt(t('urlPrompt')); if (url && /^https?:\/\//i.test(url.trim())) { list.push({ kind: 'url', name: url.trim(), url: url.trim() }); onchange(); } };
  const pid = slot === 'new' ? S.newForm.project : S.route.pid;
  const chips = list.map((a, i) => h('span', { class: 'chip' }, icon(ATT_ICON[a.kind] || 'clip'), h('span', { class: 'chip-name', title: a.name }, a.name),
    h('button', { type: 'button', 'aria-label': t('remove'), onclick: () => { list.splice(i, 1); onchange(); } }, icon('x'))));
  return { input, chips, buttons: [iconBtn('clip', t('attach'), () => input.click()), iconBtn('doc', t('projectFile'), () => pickProjectFile(pid, list, onchange)),
    iconBtn('link', t('attachUrl'), addUrl)] };
}

// --- chat view -----------------------------------------------------------------------------------------------
function renderChatShell() {
  const log = h('div', { class: 'log', id: 'log' },
    h('div', { class: 'log-inner', id: 'log-inner' }), h('div', { class: 'log-inner', id: 'typing-slot' }));
  const ta = h('textarea', { id: 'msg', rows: 1, 'aria-label': t('send'), value: store.get('tablerond.draft.' + S.route.key, '') });
  const send = h('button', { class: 'btn primary', type: 'submit', 'aria-label': t('send'), title: t('send') }, icon('send'));
  const tools = h('div', { class: 'composer-tools', id: 'composer-tools' });
  const chips = h('div', { class: 'chips', id: 'composer-chips' });
  const form = h('form', { class: 'composer', onsubmit: e => { e.preventDefault(); sendMessage(); } },
    h('div', { class: 'composer-box' }, h('div', { class: 'composer-main' }, chips, ta), tools, send),
    h('div', { class: 'hint' }, h('span', {}, t('hintSend')), h('span', { id: 'pause-hint' })));
  ta.addEventListener('input', e => { autosize(e); store.set('tablerond.draft.' + S.route.key, ta.value); });
  ta.addEventListener('keydown', e => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); sendMessage(); } });
  $('view').replaceChildren(h('div', { class: 'strip', id: 'strip', hidden: true }), log, form);
  renderComposerAttach();
  requestAnimationFrame(() => autosize(ta));
}
function renderComposerAttach() {
  const a = attachBar('chat', renderComposerAttach);
  $('composer-tools').replaceChildren(a.input, ...a.buttons);
  $('composer-chips').replaceChildren(...a.chips);
}
function autosize(e) {
  const ta = e.target || e;
  ta.style.height = 'auto';
  let need = ta.scrollHeight;
  if (!ta.value && ta.placeholder) {  // an empty field still has to fit its hint
    const probe = Object.assign(document.createElement('textarea'), { value: ta.placeholder, rows: 1 });
    probe.className = ta.className; probe.style.cssText = `position:absolute;visibility:hidden;height:auto;width:${ta.clientWidth}px`;
    ta.parentNode.append(probe); need = probe.scrollHeight; probe.remove();
  }
  ta.style.height = Math.min(need, innerHeight * 0.4) + 'px';
}
async function sendMessage() {
  const ta = $('msg'); const text = ta.value.trim();
  const attachments = S.pending.chat;
  if (!text && !attachments.length) return;
  ta.disabled = true;
  try {
    await api('/api/chat/say', { chat: S.route.key, text, attachments });
    ta.value = ''; store.set('tablerond.draft.' + S.route.key, null); S.pending.chat = []; renderComposerAttach();
    autosize(ta); stickToBottom = true; poll(true);
  } catch (e) { fail(e); }
  finally { ta.disabled = false; ta.focus(); }
}
function quoteInto(m) {
  const ta = $('msg'); if (!ta) return;
  const quoted = m.text.split('\n').slice(0, 12).map(l => '> ' + l).join('\n');
  const mention = S.chat && S.chat.members.includes(m.who) ? `@${m.who.replace('~', '-')} ` : '';  // @claude-2 for a second seat
  ta.value = `${quoted}\n\n${mention}${ta.value}`; ta.focus(); autosize(ta);
  store.set('tablerond.draft.' + S.route.key, ta.value);
}
let stickToBottom = true;
function attachmentsEl(m) {
  if (!m.attachments || !m.attachments.length) return null;
  const url = a => `/api/file?chat=${encodeURIComponent(S.route.key)}&f=${encodeURIComponent(a.file)}`;
  return h('div', { class: 'atts' }, m.attachments.map(a => a.kind === 'image'
    ? h('a', { href: url(a), target: '_blank', class: 'thumb' }, h('img', { src: url(a), alt: a.name, loading: 'lazy' }))
    : h('a', { class: 'chip', href: a.url || url(a), target: '_blank', rel: 'noopener noreferrer', title: a.url || a.path || a.name }, icon(ATT_ICON[a.kind] || 'clip'), h('span', { class: 'chip-name' }, a.path || a.name))));
}
function messageEl(m) {
  if (m.who === 'system') {
    const tpl = m.key && SYS_KEYS[LANG] && SYS_KEYS[LANG][m.key];
    const text = tpl ? fill(tpl, m.args || {}) : m.text;
    return h('div', { class: `sys${m.key === 'failed' ? ' error' : ''}`, id: 'm-' + m.id }, text, ' · ', h('time', {}, when(m.t)), sysDetails(m));
  }
  const c = S.chat || {};
  const pinned = (c.pins || []).includes(m.id);
  const actions = h('div', { class: 'msg-actions' },
    iconBtn('quote', t('quote'), () => quoteInto(m)),
    iconBtn('pin', pinned ? t('unpin') : t('pin'), () => act('pin', { id: m.id }), pinned ? 'on' : ''),
    (c.members || []).includes(m.who) && !m.superseded ? iconBtn('redo', t('redo'), () => redo(m)) : null,
    iconBtn('fork', t('fork'), () => forkChat(m)),
    iconBtn('copy', t('copy'), () => copyText(m.text)));
  const badges = [m.kind === 'summary' ? h('span', { class: 'badge' }, t('summaryBadge')) : null,
    m.kind === 'verdict' ? h('span', { class: 'badge' }, t('verdictBadge')) : null,
    m.kind === 'work' ? h('span', { class: 'badge' }, t('workBadge')) : null,
    m.kind === 'blind' ? h('span', { class: 'badge' }, t('mode_blind')) : null,
    m.superseded ? h('span', { class: 'badge muted' }, t('superseded')) : null,
    m.addressed && m.addressed.length ? h('span', { class: 'badge' }, '→ ' + who(m.addressed)) : null];
  return h('article', { class: `msg ${tone(m.who)}${m.kind === 'summary' || m.kind === 'verdict' ? ' summary' : ''}${m.superseded ? ' superseded' : ''}${pinned ? ' pinned' : ''}`, id: 'm-' + m.id },
    h('div', { class: 'msg-head' }, h('span', { class: 'who' }, who(m.who)), badges, h('time', {}, when(m.t)), actions),
    mdEl(m.text), attachmentsEl(m));
}
const DECISION_RE = /^\s*(?:[-*]\s*)?\**(?:DECISION|РЕШЕНИЕ)\**\s*:\s*(.+)$/gim;
function renderStrip() {
  const strip = $('strip'); if (!strip || !S.chat) return;
  const decisions = [];
  for (const m of S.msgs) {
    if (!m || m.superseded || m.who === 'system' || m.who === 'owner') continue;
    for (const x of m.text.matchAll(DECISION_RE)) {
      const text = x[1].replace(/\*+$/, '').trim();
      const same = decisions.findIndex(d => d.text.toLowerCase() === text.toLowerCase());
      if (same >= 0) decisions.splice(same, 1);  // the same decision repeated: keep its latest mention
      decisions.push({ id: m.id, who: m.who, text });
    }
  }
  const pins = (S.chat.pins || []).map(id => S.msgs[id]).filter(Boolean);
  const sig = JSON.stringify([decisions, pins.map(m => m.id), LANG]);
  if (sig === S.extrasSig) return;
  S.extrasSig = sig;
  strip.hidden = !decisions.length && !pins.length;
  const jump = id => () => { const el = $('m-' + id); if (el) { el.scrollIntoView({ block: 'center', behavior: 'smooth' }); el.classList.add('flash'); setTimeout(() => el.classList.remove('flash'), 1200); } };
  const group = (label, items) => items.length ? h('details', { class: 'strip-group', open: store.get('tablerond.strip.' + label, false) || null,
      ontoggle: e => store.set('tablerond.strip.' + label, e.target.open) },
    h('summary', {}, `${label} · ${items.length}`),
    h('ol', {}, items.map(x => h('li', {}, h('button', { type: 'button', class: `link ${tone(x.who)}`, onclick: jump(x.id) }, x.text))))) : null;
  strip.replaceChildren(h('div', { class: 'strip-inner' },
    group(t('decisions'), decisions),
    group(t('pinned'), pins.map(m => ({ id: m.id, who: m.who, text: `${who(m.who)}: ${m.text.replace(/\s+/g, ' ').slice(0, 120)}` })))));
}
function applyChat(c) {
  const fresh = !S.chat || S.since === 0;
  if (c.total < S.since) { S.since = 0; S.msgs = []; $('log-inner').replaceChildren(); }
  const log = $('log');
  const atEnd = log && log.scrollHeight - log.scrollTop - log.clientHeight < 80;
  const inner = $('log-inner');
  const was = S.chat;
  S.chat = c;
  if (was && JSON.stringify(was.pins) !== JSON.stringify(c.pins)) {  // re-draw the pin state of changed messages
    for (const id of new Set([...(was.pins || []), ...(c.pins || [])])) { const el = $('m-' + id); if (el && S.msgs[id]) el.replaceWith(messageEl(S.msgs[id])); }
  }
  for (const m of c.messages) {
    if (m.id < S.since) continue;
    S.msgs[m.id] = m; inner.append(messageEl(m)); S.since = m.id + 1;
  }
  renderTyping();
  renderStrip();
  if (!was || was.status !== c.status || String(was.busy) !== String(c.busy) || was.title !== c.title || was.mode !== c.mode
      || was.web !== c.web || was.brief !== c.brief || was.summary_pending !== c.summary_pending || was.verdict_pending !== c.verdict_pending
      || was.work_pending !== c.work_pending || JSON.stringify(was.work) !== JSON.stringify(c.work)) renderBar();
  const ta = $('msg');
  if (ta) { const ph = c.status === 'idle' ? t('msgPhIdle') : t('msgPh'); if (ta.placeholder !== ph) { ta.placeholder = ph; autosize(ta); } }
  const hint = $('pause-hint'); if (hint) hint.textContent = c.mode === 'ask' ? '' : t('hintPause', { n: c.max_run });
  if (S.route.focus != null && fresh) { const el = $('m-' + S.route.focus); if (el) { el.scrollIntoView({ block: 'center' }); el.classList.add('flash'); } }
  else if (log && (fresh || (c.messages.length && (atEnd || stickToBottom)))) { log.scrollTop = log.scrollHeight; stickToBottom = false; }
  renderPanel();
}
function renderTyping() {
  const slot = $('typing-slot');
  if (!slot) return;
  const c = S.chat;
  if (!c || !c.busy.length || c.status === 'idle') { slot.replaceChildren(); return; }
  const log = $('log');
  const atEnd = log && log.scrollHeight - log.scrollTop - log.clientHeight < 80;
  slot.replaceChildren(...c.busy.map(w => {
    const live = (c.live && c.live[w]) || {};
    const secs = live.t ? Date.now() / 1000 - live.t : 0;
    const activity = (live.activity || []).slice(-4);
    return h('article', { class: `msg live ${tone(w)}` },
      h('div', { class: 'msg-head' }, h('span', { class: 'who' }, who(w)),
        live.kind === 'summary' || live.kind === 'verdict' ? h('span', { class: 'badge' }, t(live.kind + 'Badge')) : null,
        h('span', { class: 'bars' }, h('i'), h('i'), h('i')), h('time', {}, clock(secs))),
      activity.length ? h('ul', { class: 'activity' }, activity.map(a => h('li', {}, a))) : null,
      live.text ? mdEl(live.text) : null);
  }));
  if (atEnd && log) log.scrollTop = log.scrollHeight;
}

// --- search ------------------------------------------------------------------------------------------------------
async function renderSearch() {
  const list = h('div', { class: 'hits' });
  $('view').replaceChildren(h('div', { class: 'page' }, h('div', { class: 'page-inner' }, list)));
  try {
    const r = await api('/api/search?q=' + encodeURIComponent(S.route.q));
    if (!r.hits.length) { list.append(h('p', { class: 'muted' }, t('noHits'))); return; }
    const words = S.route.q.toLowerCase().split(/\s+/).filter(Boolean);
    list.append(...r.hits.map(x => {
      const snip = h('div', { class: 'snippet' });
      let html = esc(x.snippet);
      for (const w of words) html = html.replace(new RegExp(esc(w).replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'gi'), s => `<mark>${s}</mark>`);
      snip.innerHTML = html;  // escaped above; only <mark> added
      return h('a', { class: 'hit', href: chatHash(x.key, x.id) }, h('div', { class: 'hit-head' }, h('b', {}, x.title), h('span', { class: 'faint' }, `${x.project} · ${who(x.who)} · ${x.t ? when(x.t) : ''}`)), snip);
    }));
  } catch (e) { fail(e); }
}

// --- new chat view ---------------------------------------------------------------------------------------------
function found(a) { return S.meta && S.meta.agents[a] && S.meta.agents[a].found; }
function seg(value, options, set, name) {
  return h('div', { class: 'seg', role: 'group', 'aria-label': name }, options.map(([v, l]) =>
    h('button', { type: 'button', 'aria-pressed': String(v === value), onclick: e => { set(v); e.currentTarget.parentNode.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b === e.currentTarget))); } }, l)));
}
function toggle(label, checked, set, help) {
  return h('label', { class: 'toggle', title: help || null }, h('input', { type: 'checkbox', checked, onchange: e => set(e.target.checked) }), h('span', {}, label));
}
function renderNew() {
  const projects = S.tree.projects;
  if (!projects.length) { renderNoProjects(); return; }
  const f = S.newForm;
  if (S.route.pid) f.project = S.route.pid;
  if (!projects.some(p => p.id === f.project)) f.project = projects[0].id;
  const d = (S.meta && S.meta.defaults) || {};
  const order = (S.meta && S.meta.order) || BUILTIN;
  f.mode = f.mode || d.mode || 'discuss';
  f.members = (f.members || d.members || BUILTIN).filter(a => order.includes(String(a).split('~')[0]));
  f.first = f.members.includes(f.first) ? f.first : (f.members.includes(d.first) ? d.first : f.members[0]);
  f.max_run = f.max_run || d.max_run || 10;
  f.lang = f.lang || LANG;
  if (f.web == null) f.web = !!d.web;
  if (f.brief == null) f.brief = !!d.brief;

  const projectSel = h('select', { id: 'new-project', onchange: e => { f.project = e.target.value; store.set('tablerond.project', f.project); } },
    projects.map(p => h('option', { value: p.id, selected: p.id === f.project, title: p.path }, p.name)));
  const topic = h('textarea', { id: 'new-topic', class: 'topic', placeholder: t('topicPh'), value: f.topic,
    oninput: e => { f.topic = e.target.value; store.set('tablerond.draft.new', f.topic); } });
  topic.addEventListener('keydown', e => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); startChat(); } });
  const att = attachBar('new', () => { const pos = topic.selectionStart; renderNew(); const tt = $('new-topic'); if (tt) { tt.focus(); tt.selectionStart = tt.selectionEnd = pos; } });
  const memberBoxes = seatsEditor(f, order, renderNew);
  const changes = f.changes
    ? h('span', { class: 'chip' }, icon('branch'), h('span', { class: 'chip-name' }, t('changesChip', { r: changesLabel(f.changes) })),
        h('button', { type: 'button', 'aria-label': t('remove'), onclick: () => { f.changes = null; renderNew(); } }, icon('x')))
    : h('button', { class: 'btn small ghost', type: 'button', onclick: () => pickChanges(f, renderNew) }, icon('branch'), t('changesPick'));
  const problems = agentProblems(f.members, f.mode);
  const start = h('button', { class: 'btn primary', type: 'submit', id: 'start-btn' }, t('start'));
  const privacy = store.get('tablerond.privacy', false) ? null : h('div', { class: 'notice info' }, h('span', {}, t('privacy')),
    h('button', { class: 'btn small', type: 'button', onclick: () => { store.set('tablerond.privacy', true); renderNew(); } }, t('gotIt')));
  const form = h('form', { class: 'form', onsubmit: e => { e.preventDefault(); startChat(); } },
    privacy,
    h('div', { class: 'field' }, h('label', { for: 'new-project' }, t('project')),
      h('div', { class: 'field-row' }, projectSel, h('button', { class: 'btn', type: 'button', onclick: openProjectDialog }, icon('plus'), t('add')))),
    h('div', { class: 'field' }, h('div', { class: 'label-row' }, h('label', { for: 'new-topic' }, t('topic')), templateSelect(f, renderNew)), topic,
      h('div', { class: 'attach-row' }, att.input, att.buttons, h('div', { class: 'chips' }, att.chips, changes))),
    h('div', { class: 'field' }, h('span', { class: 'label' }, t('mode')),
      seg(f.mode, ['discuss', 'blind', 'ask'].map(m => [m, t('mode_' + m)]), v => { f.mode = v; renderNew(); }, t('mode')),
      h('div', { class: 'help' }, t('modeHelp_' + f.mode))),
    h('div', { class: 'field' }, h('span', { class: 'label' }, t('members')), memberBoxes),
    h('div', { class: 'options' },
      f.mode === 'discuss' && f.members.length > 1 ? h('div', { class: 'field' }, h('span', { class: 'label' }, t('firstSpeaker')),
        seg(f.first, f.members.map(a => [a, who(a)]), v => (f.first = v), t('firstSpeaker'))) : null,
      f.mode !== 'ask' ? h('div', { class: 'field' }, h('label', { for: 'new-max' }, t('autoPause')),
        h('div', { class: 'field-row' }, h('input', { id: 'new-max', class: 'num', type: 'number', min: 1, max: 100, value: f.max_run,
          oninput: e => (f.max_run = +e.target.value || 10) }), h('span', { class: 'muted' }, t('replies')))) : null,
      h('div', { class: 'field' }, h('span', { class: 'label' }, t('discussionLang')),
        seg(f.lang, [['en', 'English'], ['ru', 'Русский']], v => (f.lang = v), t('discussionLang')))),
    h('div', { class: 'options' }, toggle(t('web'), f.web, v => (f.web = v), t('webHelp')), toggle(t('brief'), f.brief, v => (f.brief = v), t('briefHelp'))),
    h('div', { class: 'field' }, h('span', { class: 'label' }, t('budget')), budgetFields(f.budget, v => (f.budget = v)),
      h('div', { class: 'help' }, t('budgetHelp'))),
    problems ? h('div', { class: 'notice warn' }, problems) : null,
    h('div', { class: 'form-actions' }, start, h('span', { class: 'faint' }, t('ctrlEnter'))));
  const active = document.activeElement && document.activeElement.id;
  $('view').replaceChildren(h('div', { class: 'page' }, h('div', { class: 'page-inner' },
    h('h2', {}, t('newTitle')), h('p', { class: 'lead' }, t('newLead')), form)));
  if (!f.topic || active === 'new-topic') topic.focus();
}
function refreshNewProjects() {
  const sel = $('new-project');
  if (!sel || !S.tree.projects.length) { if (S.route.kind === 'new') renderNew(); return; }
  const ids = [...sel.options].map(o => o.value).join();
  if (ids !== S.tree.projects.map(p => p.id).join()) renderNew();
}
// Model and effort for every seat: a second seat starts with the defaults of its CLI.
function seatAgents(members) {
  const out = {};
  for (const m of members) out[m] = Object.assign({}, S.meta.defaults.agents[String(m).split('~')[0]] || {});
  return out;
}
function agentProblems(members, mode) {
  if (!S.meta) return '';
  if (mode !== 'ask' && members.length < 2) return t('needTwo');
  if (S.scanning) return '';
  const bases = [...new Set(members.map(a => String(a).split('~')[0]))];
  const missing = bases.filter(a => !found(a)).map(who);
  if (missing.length) return t('agentsMissing', { list: missing.join(', ') });
  const out = bases.filter(a => S.auth[a] && S.auth[a].ok === false).map(who);
  return out.length ? t('agentsSignedOut', { list: out.join(', ') }) : '';
}
async function startChat() {
  const f = S.newForm;
  if (!f.topic.trim()) { $('new-topic').focus(); return; }
  if (f.mode !== 'ask' && f.members.length < 2) { toast(t('needTwo')); return; }
  const btn = $('start-btn'); btn.disabled = true;
  try {
    const r = await api('/api/chats/new', { project: f.project, topic: f.topic, first: f.first, max_run: f.max_run, lang: f.lang,
      mode: f.mode, members: f.members, web: f.web, brief: f.brief, attachments: S.pending.new, agents: seatAgents(f.members),
      roles: f.roles || {}, budget: f.budget || null, changes: f.changes || null });
    store.set('tablerond.project', f.project);
    api('/api/defaults', { mode: f.mode, members: f.members, web: f.web, brief: f.brief }).catch(() => {});  // remembered for next time
    Object.assign(S.meta.defaults, { mode: f.mode, members: f.members, web: f.web, brief: f.brief });
    f.topic = ''; f.changes = null; f.roles = {}; store.set('tablerond.draft.new', null); S.pending.new = [];
    stickToBottom = true;
    go(chatHash(r.chat));
  } catch (e) { fail(e); btn.disabled = false; }
}
function renderNoProjects() {
  const input = h('input', { type: 'text', id: 'first-path', placeholder: $('project-path').placeholder, spellcheck: 'false' });
  const err = h('p', { class: 'error', hidden: true });
  const add = async path => {
    try { const r = await api('/api/projects/add', { path }); await loadTree(); S.newForm.project = r.project.id; go('#/new/' + r.project.id); renderNew(); }
    catch (e) { err.textContent = e.message; err.hidden = false; }
  };
  input.addEventListener('keydown', e => { if (e.key === 'Enter') add(input.value); });
  $('view').replaceChildren(h('div', { class: 'page' }, h('div', { class: 'page-inner' }, h('div', { class: 'card' },
    h('h2', {}, t('noProjects')), h('p', { class: 'lead' }, t('noProjectsLead')),
    h('div', { class: 'field-row' }, input,
      h('button', { class: 'btn', type: 'button', onclick: async () => { const p = await pickFolder(); if (p) add(p); } }, t('browse')),
      h('button', { class: 'btn primary', type: 'button', onclick: () => add(input.value) }, t('add'))), err))));
}

// --- participants panel ----------------------------------------------------------------------------------------
function windowLabel(w) {
  if (w.minutes === 300) return t('win300');
  if (w.minutes === 10080) return t('win10080');
  if (w.minutes) return t('winH', { h: Math.round(w.minutes / 60) });
  return w.name;
}
function meter(label, value, pct, extra, na) {
  const level = pct >= 90 ? ' danger' : pct >= 75 ? ' warn' : '';
  const bar = h('div', { class: `track${level}` }, h('i'));
  bar.firstChild.style.setProperty('--v', Math.min(100, Math.max(0, pct || 0)) + '%');
  return h('div', { class: `meter${na ? ' na' : ''}` },
    h('div', { class: 'meter-top' }, h('span', {}, label), h('b', {}, value)), bar,
    extra ? h('div', { class: 'reset' }, extra) : null);
}
function resetText(ts) {
  if (!ts) return '';
  const left = ts - Date.now() / 1000;
  if (left <= 0) return '';
  if (left < 86400) return t('resetsIn', { t: duration(left) });
  return t('resetsAt', { t: new Date(ts * 1000).toLocaleString(LANG, { weekday: 'short', hour: '2-digit', minute: '2-digit' }) });
}
function authBlock(a) {
  const auth = S.auth[a], login = S.logins[a];
  if (login && login.running) {
    const code = h('input', { type: 'text', placeholder: t('loginCode'), spellcheck: 'false', autocomplete: 'off' });
    const send = () => { if (code.value.trim()) api('/api/auth/input', { agent: a, text: code.value }).then(() => (code.value = ''), fail); };
    code.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); send(); } });
    return h('div', { class: 'notice' }, h('div', {}, t('loginWait')),
      login.url ? h('div', {}, h('a', { href: login.url, target: '_blank', rel: 'noopener noreferrer' }, t('loginOpen'))) : null,
      h('div', { class: 'field-row' }, code, h('button', { class: 'btn small', type: 'button', onclick: send }, t('loginSend'))),
      h('button', { class: 'btn ghost small', type: 'button', onclick: () => api('/api/auth/cancel', { agent: a }).then(() => poll(true), fail) }, t('cancel')));
  }
  if (!auth) return null;
  if (auth.ok) {
    const bits = [t('signedIn'), auth.plan ? t('plan', { p: auth.plan }) : auth.method].filter(Boolean);
    return h('div', { class: 'meter-top' }, h('span', {}, bits.join(' · ')));
  }
  const failed = login && !login.running && login.code ? h('div', { class: 'error' }, t('loginFailed'), login.output && login.output.length ? ' ' + login.output.slice(-1)[0] : '') : null;
  return h('div', { class: 'notice warn' }, h('div', {}, auth.ok === false ? t('signedOut') : t('authUnknown')), failed,
    h('div', { class: 'field-row' },
      h('button', { class: 'btn small primary', type: 'button', onclick: () => api('/api/auth/login', { agent: a }).then(() => poll(true), fail) }, t('signIn')),
      h('button', { class: 'btn small ghost', type: 'button', onclick: () => api('/api/auth/check', { agent: a }).then(() => poll(true), fail) }, t('checkAuth'))));
}
async function testAgent(a, btn) {
  btn.disabled = true; btn.textContent = t('testing');
  try {
    const r = await api('/api/agents/test', { agent: a });
    toast(r.ok ? t('testOk', { who: who(a), s: r.seconds }) : t('testBad', { who: who(a), e: r.error || r.reply || '?' }), 8000);
    S.meta = await api('/api/meta'); renderPanel(true);
  } catch (e) { fail(e); }
  btn.disabled = false; btn.textContent = t('test');
}
function agentCard(a, cfg, usage, inChat) {
  const base = String(a).split('~')[0];  // a second seat shares the CLI, its sign-in, quota and daily limit
  const info = (S.meta && S.meta.agents[base]) || {};
  const c = S.chat;
  const state = inChat && c && c.busy.includes(a) ? t('answering') : inChat && c && (c.queue || []).includes(a) ? t('queued')
    : inChat && c && c.status !== 'idle' && c.mode === 'discuss' && c.next === a ? t('next') : '';
  const head = h('div', { class: 'agent-head' }, h('span', { class: 'swatch' }), h('b', {}, who(a)),
    info.version ? h('span', { class: 'ver', title: info.exe }, 'v' + info.version) : null,
    info.custom ? h('span', { class: 'ver', title: info.command }, info.verified ? t('custom') : t('unverified')) : null,
    state ? h('span', { class: 'state' }, state) : null);
  if (S.scanning && !info.found) return h('section', { class: `agent ${tone(a)}` }, head, h('div', { class: 'muted' }, t('scanning')));
  if (!info.found) return h('section', { class: `agent ${tone(a)}` }, head, h('div', { class: 'missing-cli' }, t('notFound')),
    h('div', { class: 'field-row' }, h('button', { class: 'btn small', type: 'button', onclick: rescan }, icon('refresh'), t('rescan')),
      info.custom && !inChat ? h('button', { class: 'btn small ghost danger', type: 'button', onclick: () => removeCli(a) }, t('removeCli')) : null));

  const models = info.models || [];
  const listId = 'models-' + a;
  const role = inChat && c && c.roles && c.roles[a];
  const parts = [head, role ? h('div', { class: 'faint' }, `${t('role')}: ${roleLabel(role)}`) : null, authBlock(base)];
  const save = patch => saveAgent(a, patch, inChat);
  const known = models.find(m => m.id === (cfg.model || info.default_model));
  if (info.has_model !== false) {
    const modelIn = h('input', { type: 'text', list: listId, value: cfg.model || '', spellcheck: 'false', autocomplete: 'off',
      placeholder: info.default_model ? `${t('cliDefault')}: ${info.default_model}` : t('cliDefault'), 'aria-label': t('model') });
    modelIn.addEventListener('change', () => save({ model: modelIn.value.trim() }));
    parts.push(h('datalist', { id: listId }, models.map(m => h('option', { value: m.id }, m.name !== m.id ? m.name : null))),
      h('label', { class: 'kv' }, h('span', {}, t('model')), modelIn));
  }
  if (info.has_effort !== false) {
    const efforts = (known && known.efforts && known.efforts.length ? known.efforts : info.efforts) || [];
    const list = [...new Set([...(efforts || []), cfg.effort].filter(Boolean))];
    const effortSel = list.length ? h('select', { 'aria-label': t('effort') },
      h('option', { value: '' }, info.default_effort ? `${t('cliDefault')}: ${info.default_effort}` : t('cliDefault')),
      list.map(e => h('option', { value: e, selected: e === cfg.effort }, e)))
      : h('input', { type: 'text', value: cfg.effort || '', placeholder: t('cliDefault'), 'aria-label': t('effort') });
    effortSel.addEventListener('change', () => save({ effort: effortSel.value.trim() }));
    parts.push(h('label', { class: 'kv' }, h('span', {}, t('effort')), effortSel));
  }
  if (inChat) {
    const u = usage || {};
    const window = u.window || (known && known.context);
    if (u.used != null || BUILTIN.includes(base)) {
      const pct = u.used != null && window ? u.used / window * 100 : 0;
      parts.push(meter(t('context'), u.used != null ? `${tokens(u.used)} / ${tokens(window)}` : t('noData'), pct,
        u.model && u.model !== cfg.model ? u.model : '', u.used == null));
    }
  }
  const q = S.quotas[base];
  if (q && q.windows && q.windows.length) {
    for (const w of q.windows) parts.push(meter(windowLabel(w), Math.round(w.used) + '%', w.used, resetText(w.resets_at)));
  } else if (BUILTIN.includes(base)) parts.push(h('div', { class: 'faint' }, t('limitUnknown')));
  const limit = h('input', { class: 'num', type: 'number', min: 0, max: 10000, value: info.limit || '', placeholder: '∞', 'aria-label': t('dailyLimit') });
  limit.addEventListener('change', () => api('/api/agents/limit', { agent: base, limit: +limit.value || 0 }).then(async () => { S.meta = await api('/api/meta'); renderPanel(true); }, fail));
  parts.push(h('label', { class: 'kv' }, h('span', {}, t('dailyLimit')), h('div', { class: 'field-row' }, limit,
    h('span', { class: 'faint' }, t('calls', { n: info.calls_today || 0 })))));
  const buttons = h('div', { class: 'field-row wrap' });
  if (inChat && c) buttons.append(h('button', { class: 'btn small', type: 'button', disabled: c.busy.includes(a) || null,
    onclick: () => act('ask', { agent: a }) }, icon('bolt'), t('askNow')));
  if (inChat && c) buttons.append(h('button', { class: 'btn small ghost', type: 'button', disabled: c.summary_pending || null,
    onclick: () => summarize(a), title: t('summaryBy', { who: who(a) }) }, icon('doc'), t('summary')));
  if (!inChat) {
    const tb = h('button', { class: 'btn small ghost', type: 'button' }, t('test'));
    tb.addEventListener('click', () => testAgent(a, tb));
    buttons.append(tb);
    if (info.custom) buttons.append(h('button', { class: 'btn small ghost danger', type: 'button', onclick: () => removeCli(a) }, t('removeCli')));
  }
  parts.push(buttons);
  return h('section', { class: `agent ${tone(a)}` }, parts);
}
async function removeCli(a) {
  if (!confirm(t('removeCliConfirm', { n: who(a) }))) return;
  try { await api('/api/agents/custom', { op: 'remove', id: a }); S.scanning = true; poll(true); } catch (e) { fail(e); }
}
function customForm() {
  const name = h('input', { type: 'text', placeholder: 'Gemini', 'aria-label': t('cliName') });
  const cmd = h('input', { type: 'text', placeholder: 'gemini --output-format json', spellcheck: 'false', 'aria-label': t('cliCommand') });
  const out = h('input', { type: 'text', value: 'text', spellcheck: 'false', 'aria-label': t('cliOutput'), title: `${t('outText')}: text · ${t('outJson')}: json:response` });
  const flag = h('input', { type: 'text', placeholder: '-m', spellcheck: 'false', 'aria-label': t('cliModelFlag') });
  const how = h('select', { 'aria-label': t('cliPrompt') }, h('option', { value: 'stdin' }, t('promptStdin')), h('option', { value: 'arg' }, t('promptArg')));
  const resume = h('input', { type: 'text', placeholder: '--resume {session}', spellcheck: 'false', 'aria-label': t('cliResume'), title: t('cliSessionHelp') });
  const field = h('input', { type: 'text', placeholder: 'session_id', spellcheck: 'false', 'aria-label': t('cliSession'), title: t('cliSessionHelp') });
  const preset = () => { const g = S.meta.gemini; name.value = g.name; cmd.value = g.command; out.value = g.output; flag.value = g.model_flag; how.value = g.prompt;
    resume.value = g.resume || ''; field.value = g.session_field || ''; };
  const add = async () => {
    try {
      await api('/api/agents/custom', { name: name.value, command: cmd.value, output: out.value.trim() || 'text', model_flag: flag.value, prompt: how.value,
        resume: resume.value, session_field: field.value });
      S.scanning = true; poll(true);
    } catch (e) { fail(e); }
  };
  return h('div', { class: 'agent' }, h('p', { class: 'faint small' }, t('customLead')),
    h('label', { class: 'kv' }, h('span', {}, t('cliName')), name),
    h('label', { class: 'kv' }, h('span', {}, t('cliCommand')), cmd),
    h('label', { class: 'kv' }, h('span', {}, t('cliPrompt')), how),
    h('label', { class: 'kv' }, h('span', {}, t('cliOutput')), out),
    h('label', { class: 'kv' }, h('span', {}, t('cliModelFlag')), flag),
    h('label', { class: 'kv', title: t('cliSessionHelp') }, h('span', {}, t('cliResume')), resume),
    h('label', { class: 'kv', title: t('cliSessionHelp') }, h('span', {}, t('cliSession')), field),
    h('div', { class: 'field-row wrap' }, h('button', { class: 'btn small primary', type: 'button', onclick: add }, icon('plus'), t('addCli')),
      h('button', { class: 'btn small ghost', type: 'button', onclick: preset }, t('geminiPreset'))));
}
async function saveAgent(a, patch, inChat) {
  try {
    if (inChat) {
      await api('/api/chat/settings', { chat: S.route.key, agents: { [a]: patch } });
      Object.assign(S.chat.agents[a] = S.chat.agents[a] || {}, patch);
    } else {
      S.meta.defaults.agents[a] = Object.assign(S.meta.defaults.agents[a] || {}, patch);
      await api('/api/defaults', { agents: S.meta.defaults.agents });
    }
    S.panelSig = ''; renderPanel(true);
  } catch (e) { fail(e); }
}
function chatSetting(patch) { return api('/api/chat/settings', Object.assign({ chat: S.route.key }, patch)).then(() => poll(true), fail); }
function renderPanel(force) {
  const panel = $('panel');
  if (!S.meta) return;
  const inChat = S.route.kind === 'chat' && S.chat;
  const c = S.chat;
  const sig = JSON.stringify([inChat ? [S.route.key, c.agents, c.usage, c.busy, c.status, c.next, c.max_run, c.dir, c.mode, c.web, c.brief, c.queue,
    c.summary, c.summary_pending, c.verdict, c.budget, c.spent, c.roles, c.work, c.work_pending] : 0,
    S.quotas, S.auth, S.logins, S.scanning, S.meta.agents, S.meta.defaults, LANG, Math.floor(Date.now() / 60000)]);
  if (!force && sig === S.panelSig) return;
  if (!force && panel.contains(document.activeElement) && document.activeElement.matches('input,select')) return;  // do not yank a field away mid-edit
  S.panelSig = sig;
  const kids = [h('div', { class: 'panel-head' }, h('h2', {}, t('participants')), iconBtn('refresh', t('rescan'), rescan)),
    h('p', { class: 'scope' }, inChat ? t('forChat') : t('forNew'))];
  const ids = inChat ? c.members : (S.meta.order || BUILTIN);
  for (const a of ids) {
    const cfg = inChat ? (c.agents[a] || {}) : (S.meta.defaults.agents[a] || {});
    kids.push(agentCard(a, cfg, inChat ? c.usage[a] : null, !!inChat));
  }
  if (inChat) {
    const max = h('input', { class: 'num', type: 'number', min: 1, max: 100, value: c.max_run, 'aria-label': t('autoPause') });
    max.addEventListener('change', () => chatSetting({ max_run: +max.value || 10 }));
    const exp = fmt => h('a', { class: 'btn small ghost', href: `/api/export?chat=${encodeURIComponent(S.route.key)}&fmt=${fmt}`, download: '' }, icon('down'),
      t({ md: 'exportMd', json: 'exportJson', summary: 'exportSummary', verdict: 'exportVerdict', html: 'exportHtml' }[fmt]));
    const wc = workCard(c); if (wc) kids.push(wc);
    kids.push(h('div', { class: 'section-title' }, t('chatOptions')),
      h('div', { class: 'agent' },
        h('div', {}, seg(c.mode, ['discuss', 'blind', 'ask'].map(m => [m, t('mode_' + m)]), v => chatSetting({ mode: v }), t('mode'))),
        h('div', { class: 'options tight' }, toggle(t('web'), c.web, v => chatSetting({ web: v }), t('webHelp')), toggle(t('brief'), c.brief, v => chatSetting({ brief: v }), t('briefHelp'))),
        c.mode !== 'ask' ? h('label', { class: 'kv' }, h('span', {}, t('autoPause')), h('div', { class: 'field-row' }, max, h('span', { class: 'muted' }, t('replies')))) : null,
        c.mode === 'discuss' ? h('div', { class: 'kv' }, h('span', {}, t('nextSpeaker')), h('div', {}, who(c.next))) : null,
        h('div', {}, h('div', { class: 'muted' }, t('materials')),
          h('div', { class: 'path' }, h('span', {}, c.dir), iconBtn('copy', t('copy'), () => copyText(c.dir)))),
        h('div', {}, h('div', { class: 'muted' }, t('budget')), budgetFields(c.budget, v => chatSetting({ budget: v })),
          h('div', { class: 'faint' }, `${t('spent')}: ${spentText(c.spent)}`)),
        h('div', {}, h('div', { class: 'muted' }, t('export')), h('div', { class: 'field-row wrap' }, exp('md'), exp('html'), exp('json'),
          c.summary ? exp('summary') : null, c.verdict ? exp('verdict') : null)),
        h('div', { class: 'field-row wrap' },
          c.summary ? h('button', { class: 'btn small', type: 'button', onclick: openTasks }, icon('list'), t('tasks')) : null,
          h('button', { class: 'btn small ghost', type: 'button', onclick: renameChat }, icon('edit'), t('rename')),
          h('button', { class: 'btn small ghost danger', type: 'button', onclick: deleteChat }, icon('trash'), t('deleteChat')))));
  } else kids.push(h('div', { class: 'section-title' }, t('workMode')), workSettings(),
    h('div', { class: 'section-title' }, t('customCli')), customForm());
  panel.replaceChildren(...kids);
}
async function rescan() {
  try { await api('/api/rescan', {}); S.scanning = true; renderPanel(true); poll(true); } catch (e) { fail(e); }
}

// --- project dialog --------------------------------------------------------------------------------------------
async function pickFolder() {
  toast(t('waitingDialog'));
  try { const r = await api('/api/pick-folder', { title: t('addProject') }); $('toast').hidden = true; return r.path || ''; }
  catch { toast(t('pickFailed')); return ''; }
}
function openProjectDialog() {
  const dlg = $('project-dialog');
  $('project-error').hidden = true; $('project-path').value = '';
  dlg.querySelector('p.muted').textContent = t('addProjectHint', { dir: (S.meta && S.meta.defaults.chat_dir) || '.tablerond' });
  dlg.showModal(); $('project-path').focus();
}
async function addFromDialog() {
  const path = $('project-path').value.trim();
  if (!path) { $('project-path').focus(); return; }
  try {
    const r = await api('/api/projects/add', { path });
    $('project-dialog').close();
    await loadTree();
    S.newForm.project = r.project.id;
    S.closed[r.project.id] = false;
    go('#/new/' + r.project.id);
  } catch (e) { const el = $('project-error'); el.textContent = e.message; el.hidden = false; }
}

// --- drawers ---------------------------------------------------------------------------------------------------
function toggleDrawer(cls) { const app = $('app'); const on = !app.classList.contains(cls); app.classList.remove('side-open', 'panel-open'); if (on) app.classList.add(cls); }
function closeDrawers() { $('app').classList.remove('side-open', 'panel-open'); }

// --- routing and polling ---------------------------------------------------------------------------------------
function go(hash) { if (location.hash !== hash) location.hash = hash; else onRoute(); }
function onRoute() {
  const before = S.route;
  S.route = routeFromHash();
  const sameChat = before.kind === 'chat' && S.route.kind === 'chat' && before.key === S.route.key;
  closeDrawers();
  if (sameChat && S.route.focus != null) {  // a search hit inside the open chat
    const el = $('m-' + S.route.focus); if (el) { el.scrollIntoView({ block: 'center' }); el.classList.add('flash'); }
    return;
  }
  S.chat = null; S.since = 0; S.msgs = []; S.extrasSig = ''; S.panelSig = '';
  if (S.route.kind === 'chat') { renderChatShell(); stickToBottom = true; }
  else if (S.route.kind === 'search') renderSearch();
  else renderNew();
  $('search').value = S.route.kind === 'search' ? S.route.q : '';
  renderBar(); renderTree(); renderPanel(true);
  poll(true);
}
async function poll(now) {
  clearTimeout(S.pollTimer);
  const seq = ++S.pollSeq;
  const key = S.route.kind === 'chat' ? S.route.key : '';
  try {
    const r = await api(`/api/poll?chat=${encodeURIComponent(key)}&since=${S.since}`);
    if (seq !== S.pollSeq) return;  // a newer poll (or a route change) took over
    if (!S.online) { S.online = true; $('offline').hidden = true; }
    const scanDone = S.scanning && !r.scanning;
    S.quotas = r.quotas || {}; S.auth = r.auth || {}; S.logins = r.logins || {}; S.scanning = r.scanning;
    if (scanDone || (r.agents_rev !== S.agentsRev && S.agentsRev !== -1)) {
      S.meta = await api('/api/meta');
      if (S.route.kind === 'new') renderNew();
    }
    S.agentsRev = r.agents_rev;
    if (r.rev !== S.rev) await loadTree();
    if (key && r.chat && key === (S.route.kind === 'chat' ? S.route.key : '')) applyChat(r.chat);
    else renderPanel();
  } catch (e) {
    if (seq !== S.pollSeq) return;
    if (key && /unknown|bad chat|No such|not found|cannot find/i.test(e.message)) { go('#/'); return; }
    // "locked": the server was restarted with a new run key, so this tab's cookie no longer opens it
    const msg = e.message === 'locked' ? t('locked', { cmd: 'python run.py --open' }) : t('offline', { cmd: 'python run.py --open' });
    if (S.online || $('offline').textContent !== msg) { S.online = false; const el = $('offline'); el.textContent = msg; el.hidden = false; }
  }
  const busy = S.chat && S.chat.busy && S.chat.busy.length;
  if (seq === S.pollSeq) S.pollTimer = setTimeout(poll, document.hidden ? 5000 : busy ? 700 : 1200);
}

// --- start -----------------------------------------------------------------------------------------------------
async function boot() {
  chooseLang(); renderStatic();
  try { S.meta = await api('/api/meta'); S.scanning = S.meta.scanning; } catch { S.meta = null; }
  chooseLang(); renderStatic();
  await loadTree();
  $('new-chat').addEventListener('click', () => { go('#/new/' + (S.newForm.project || '')); });
  $('add-project').addEventListener('click', openProjectDialog);
  $('side-close').addEventListener('click', closeDrawers);
  $('scrim').addEventListener('click', closeDrawers);
  $('project-add').addEventListener('click', addFromDialog);
  $('project-path').addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); addFromDialog(); } });
  $('project-browse').addEventListener('click', async () => { const p = await pickFolder(); if (p) { $('project-path').value = p; addFromDialog(); } });
  $('search').addEventListener('keydown', e => { if (e.key === 'Enter' && e.target.value.trim()) go('#/search/' + encodeURIComponent(e.target.value.trim())); });
  $('lang-select').addEventListener('change', e => { store.set('tablerond.lang', e.target.value); chooseLang(); renderStatic(); onRoute(); });
  addEventListener('hashchange', onRoute);
  addEventListener('keydown', e => { if (e.key === 'Escape') closeDrawers(); });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) poll(true); });
  setInterval(renderTyping, 1000);
  onRoute();
}
addEventListener('DOMContentLoaded', boot);  // after every deferred script has run
