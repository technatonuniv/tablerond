/* CC-CHAT page: vanilla JS, no build step, no external requests. */
'use strict';

// --- i18n --------------------------------------------------------------------------------------------------
const I18N = {
  en: {
    newChat: 'New chat', addProject: 'Add project', addProjectHint: 'A folder Claude and Codex will read. Chat materials are saved inside it, in {dir}.',
    browse: 'Browse…', cancel: 'Cancel', add: 'Add', close: 'Close', language: 'Language', langAuto: 'Auto', menu: 'Menu',
    participants: 'Participants', forChat: 'For this chat — applies from the next reply', forNew: 'Defaults for new chats',
    model: 'Model', effort: 'Effort', cliDefault: 'CLI default', context: 'Context', notFound: 'CLI not found. Install it and press Rescan.',
    rescan: 'Rescan', scanning: 'Looking for CLIs…', answering: 'answering…', next: 'next',
    win300: '5 hours', win10080: 'Week', winH: '{h} hours', limitUnknown: 'Limits: known after the first reply',
    resetsIn: 'resets in {t}', resetsAt: 'resets {t}', noData: '—', plan: 'plan {p}',
    chatOptions: 'Chat', autoPause: 'Auto-pause after', replies: 'replies', firstSpeaker: 'Starts', nextSpeaker: 'Next',
    materials: 'Materials folder', copy: 'Copy', copied: 'Copied',
    newTitle: 'New discussion', newLead: 'Claude and Codex discuss the topic in turns, reading the project. You can step in, pause or stop at any time.',
    project: 'Project', topic: 'Topic', topicPh: 'What should they discuss? Name the files or documents to read and what has to be decided.',
    discussionLang: 'Discussion language', start: 'Start discussion', ctrlEnter: 'Ctrl+Enter',
    noProjects: 'Add a project folder to start', noProjectsLead: 'Pick a folder with code or documents. Participants only read it: they cannot edit, commit or push.',
    pathPh: 'Folder path, e.g. {ex}', noChats: 'No chats yet',
    remove: 'Remove from list', removeConfirm: 'Remove “{n}” from the list? Its files and chat materials stay on disk.',
    st_running: 'Running', st_busy: '{who} is answering', st_paused: 'Paused — your turn', st_idle: 'Stopped',
    pause: 'Pause', resume: 'Continue', stop: 'Stop', panel: 'Participants',
    msgPh: 'Message — Ctrl+Enter to send; also lifts the pause', msgPhIdle: 'Write to continue this chat — Ctrl+Enter',
    send: 'Send', thinking: '{who} is thinking… {t}', offline: 'The CC-CHAT server is not running. Start it again: {cmd}',
    owner: 'You', system: 'System', missing: 'Folder not found', errorPrefix: 'Error: {e}',
    hintSend: 'Ctrl+Enter — send', hintPause: 'After {n} replies in a row the chat pauses to save quota',
    signedOut: 'Not signed in', signIn: 'Sign in', signedIn: 'Signed in', checkAuth: 'Check again',
    authUnknown: 'Sign-in state unknown', loginWait: 'Finish signing in in the browser window that opened.',
    loginOpen: 'Open sign-in page', loginCode: 'Code from the page, if asked', loginSend: 'Send', loginFailed: 'Sign-in did not finish.',
    agentsMissing: 'Both Claude Code and Codex CLI are needed. Missing: {list}.', agentsSignedOut: 'Not signed in: {list}.',
    pickFailed: 'Folder dialog is not available here — type the path.', waitingDialog: 'Waiting for the folder dialog…',
  },
  ru: {
    newChat: 'Новый чат', addProject: 'Добавить проект', addProjectHint: 'Папка, которую читают Claude и Codex. Материалы чатов сохраняются внутри, в {dir}.',
    browse: 'Обзор…', cancel: 'Отмена', add: 'Добавить', close: 'Закрыть', language: 'Язык', langAuto: 'Авто', menu: 'Меню',
    participants: 'Участники', forChat: 'Для этого чата — со следующей реплики', forNew: 'По умолчанию для новых чатов',
    model: 'Модель', effort: 'Эфорт', cliDefault: 'как в CLI', context: 'Контекст', notFound: 'CLI не найдена. Установите и нажмите «Искать снова».',
    rescan: 'Искать снова', scanning: 'Ищу CLI…', answering: 'отвечает…', next: 'следующий',
    win300: '5 часов', win10080: 'Неделя', winH: '{h} ч', limitUnknown: 'Лимиты: станут известны после первой реплики',
    resetsIn: 'сброс через {t}', resetsAt: 'сброс {t}', noData: '—', plan: 'план {p}',
    chatOptions: 'Чат', autoPause: 'Пауза после', replies: 'реплик', firstSpeaker: 'Начинает', nextSpeaker: 'Следующий',
    materials: 'Папка материалов', copy: 'Копировать', copied: 'Скопировано',
    newTitle: 'Новое обсуждение', newLead: 'Claude и Codex обсуждают тему по очереди, читая проект. Вы можете вмешаться, поставить паузу или остановить в любой момент.',
    project: 'Проект', topic: 'Тема', topicPh: 'Что обсудить? Укажите, какие файлы и документы прочитать и что нужно решить.',
    discussionLang: 'Язык обсуждения', start: 'Начать обсуждение', ctrlEnter: 'Ctrl+Enter',
    noProjects: 'Добавьте папку проекта, чтобы начать', noProjectsLead: 'Выберите папку с кодом или документами. Участники её только читают: менять, коммитить и пушить не могут.',
    pathPh: 'Путь к папке, например {ex}', noChats: 'Чатов пока нет',
    remove: 'Убрать из списка', removeConfirm: 'Убрать «{n}» из списка? Файлы и материалы чатов останутся на диске.',
    st_running: 'Идёт', st_busy: 'Отвечает {who}', st_paused: 'Пауза — ваш ход', st_idle: 'Остановлен',
    pause: 'Пауза', resume: 'Продолжить', stop: 'Стоп', panel: 'Участники',
    msgPh: 'Сообщение — Ctrl+Enter отправить; снимает паузу', msgPhIdle: 'Напишите, чтобы продолжить чат — Ctrl+Enter',
    send: 'Отправить', thinking: '{who} думает… {t}', offline: 'Сервер CC-CHAT не запущен. Запустите снова: {cmd}',
    owner: 'Вы', system: 'Система', missing: 'Папка не найдена', errorPrefix: 'Ошибка: {e}',
    hintSend: 'Ctrl+Enter — отправить', hintPause: 'После {n} реплик подряд чат встаёт на паузу, чтобы беречь квоту',
    signedOut: 'Вход не выполнен', signIn: 'Войти', signedIn: 'Вход выполнен', checkAuth: 'Проверить',
    authUnknown: 'Состояние входа неизвестно', loginWait: 'Завершите вход в открывшемся окне браузера.',
    loginOpen: 'Открыть страницу входа', loginCode: 'Код со страницы, если попросят', loginSend: 'Отправить', loginFailed: 'Вход не завершён.',
    agentsMissing: 'Нужны обе CLI: Claude Code и Codex. Не найдены: {list}.', agentsSignedOut: 'Не выполнен вход: {list}.',
    pickFailed: 'Диалог выбора папки здесь недоступен — введите путь.', waitingDialog: 'Жду выбора папки в диалоге…',
  },
};
const SYS_KEYS = {
  en: { stopped: 'Chat stopped. Transcript saved.', resumed: 'Chat continued.',
        auto_pause: 'Paused after {n} replies in a row. Write a message or press Continue.', failed: '{who} did not answer: {error}' },
  ru: { stopped: 'Обсуждение остановлено. Журнал сохранён.', resumed: 'Обсуждение продолжено.',
        auto_pause: 'Пауза: {n} реплик подряд. Напишите сообщение или нажмите «Продолжить».', failed: '{who} не ответил: {error}' },
};
const NAMES = { claude: 'Claude', codex: 'Codex' };
let LANG = 'en';
const fill = (s, a) => (a ? s.replace(/\{(\w+)\}/g, (m, k) => (k in a ? a[k] : m)) : s);
const t = (k, a) => fill((I18N[LANG] && I18N[LANG][k]) ?? I18N.en[k] ?? k, a);
const who = w => NAMES[w] || t(w);

// --- helpers -----------------------------------------------------------------------------------------------
const $ = id => document.getElementById(id);
function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === 'class') el.className = v;
    else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'value') el.value = v;
    else el.setAttribute(k, v === true ? '' : v);
  }
  for (const kid of kids.flat(9)) if (kid != null && kid !== false) el.append(kid instanceof Node ? kid : String(kid));
  return el;
}
const ICONS = {
  plus: 'M8 3v10M3 8h10', chev: 'M4 6l4 4 4-4', x: 'M4 4l8 8M12 4l-8 8', menu: 'M2.5 4.5h11M2.5 8h11M2.5 11.5h11',
  pause: 'M5.5 3.5v9M10.5 3.5v9', play: 'M5 3.2l7.5 4.8L5 12.8z', stop: 'M4 4h8v8H4z', send: 'M2.5 8h10M8.5 4l4 4-4 4',
  panel: 'M2.5 3.5h11v9h-11zM10 3.5v9', copy: 'M5.5 5.5h7v7h-7zM3.5 10.5v-7h7', folder: 'M2 4.5h4l1.5 1.5H14v6.5H2z',
  refresh: 'M13 8a5 5 0 1 1-1.5-3.5M13 3v2.5h-2.5',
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
async function api(path, body) {
  const opts = body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
  const r = await fetch(path, opts);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || `HTTP ${r.status}`);
  return data;
}
let toastTimer;
function toast(text) {
  const el = $('toast'); el.textContent = text; el.hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => (el.hidden = true), 3500);
}
const fail = e => toast(t('errorPrefix', { e: e.message || e }));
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

// --- state -------------------------------------------------------------------------------------------------
const S = {
  meta: null, tree: { projects: [] }, rev: -1, quotas: {}, auth: {}, logins: {}, scanning: true, online: true,
  route: { kind: 'home' }, chat: null, since: 0, busySince: 0,
  closed: JSON.parse(localStorage.getItem('cc.closed') || '{}'),
  newForm: { project: localStorage.getItem('cc.project') || '', topic: '', first: null, max_run: null, lang: null },
  panelSig: '', pollTimer: 0, pollSeq: 0,
};

function routeFromHash() {
  const parts = location.hash.replace(/^#\/?/, '').split('/').filter(Boolean).map(decodeURIComponent);
  if (parts[0] === 'c' && parts[1] && parts[2]) return { kind: 'chat', key: `${parts[1]}/${parts[2]}`, pid: parts[1] };
  if (parts[0] === 'new' && parts[1]) return { kind: 'new', pid: parts[1] };
  return { kind: 'new', pid: '' };
}
const chatHash = key => '#/c/' + key.split('/').map(encodeURIComponent).join('/');

function chooseLang() {
  const pref = localStorage.getItem('cc.lang') || 'auto';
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
  const sel = $('lang-select');
  const pref = localStorage.getItem('cc.lang') || 'auto';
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
    const toggle = () => { S.closed[p.id] = !S.closed[p.id]; localStorage.setItem('cc.closed', JSON.stringify(S.closed)); renderTree(); };
    return h('div', { class: `proj${closed ? ' closed' : ''}${p.exists ? '' : ' missing'}` },
      h('div', { class: 'proj-row' },
        h('button', { class: 'proj-toggle', type: 'button', title: p.exists ? p.path : `${t('missing')}: ${p.path}`, 'aria-expanded': String(!closed), onclick: toggle },
          icon('chev'), h('span', { class: 'name' }, p.name)),
        h('button', { class: 'icon-btn', type: 'button', title: t('newChat'), 'aria-label': `${t('newChat')}: ${p.name}`,
          onclick: () => { S.newForm.project = p.id; go('#/new/' + p.id); } }, icon('plus')),
        h('button', { class: 'icon-btn', type: 'button', title: t('remove'), 'aria-label': `${t('remove')}: ${p.name}`,
          onclick: () => removeProject(p) }, icon('x'))),
      h('ul', { class: 'chats' }, p.chats.length ? p.chats.map(c =>
        h('li', {}, h('a', { class: `chat-link${c.key === activeKey ? ' active' : ''}`, href: chatHash(c.key), title: c.title, onclick: closeDrawers },
          h('span', { class: `dot ${c.status}`, title: t('st_' + c.status, { who: who(c.busy) }) }),
          h('span', { class: 'title' }, c.title), h('time', {}, ago(c.updated))))) :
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
  if (S.route.kind === 'new') refreshNewProjects();
}

// --- top bar -------------------------------------------------------------------------------------------------
function barButton(name, label, onclick, cls = '') {
  return h('button', { class: `btn small ${cls}`, type: 'button', onclick, title: label }, icon(name), h('span', { class: 'label' }, label));
}
function renderBar() {
  const bar = $('bar');
  const menu = h('button', { class: 'icon-btn hide-wide', type: 'button', 'aria-label': t('menu'), onclick: () => toggleDrawer('side-open') }, icon('menu'));
  const panelBtn = h('button', { class: 'icon-btn show-panel-btn', type: 'button', 'aria-label': t('panel'), title: t('panel'),
    onclick: () => toggleDrawer('panel-open') }, icon('panel'));
  if (S.route.kind !== 'chat' || !S.chat) {
    bar.replaceChildren(menu, h('div', { class: 'bar-title' }, h('h1', {}, S.route.kind === 'chat' ? '' : t('newTitle'))), panelBtn);
    return;
  }
  const c = S.chat, project = S.tree.projects.find(p => p.id === S.route.pid);
  const status = c.status;
  const pill = h('span', { class: 'pill' }, h('span', { class: `dot ${status}` }), h('span', { class: 'label' }, t('st_' + status, { who: who(c.busy) })));
  const actions = h('div', { class: 'bar-actions' }, pill);
  if (status === 'running' || status === 'busy') actions.append(barButton('pause', t('pause'), () => act('pause')));
  if (status === 'paused' || status === 'idle') actions.append(barButton('play', t('resume'), () => act('resume')));
  if (status !== 'idle') actions.append(barButton('stop', t('stop'), () => act('stop'), 'danger'));
  bar.replaceChildren(menu, h('div', { class: 'bar-title' }, h('h1', { title: c.title }, c.title),
    h('div', { class: 'sub', title: project ? project.path : '' }, project ? project.name : '')), actions, panelBtn);
}
async function act(what) {
  try { await api('/api/chat/' + what, { chat: S.route.key }); poll(true); } catch (e) { fail(e); }
}

// --- chat view -----------------------------------------------------------------------------------------------
function renderChatShell() {
  const log = h('div', { class: 'log', id: 'log' }, h('div', { class: 'log-inner', id: 'log-inner' }), h('div', { class: 'log-inner', id: 'typing-slot' }));
  const ta = h('textarea', { id: 'msg', rows: 1, 'aria-label': t('send') });
  const send = h('button', { class: 'btn primary', type: 'submit', 'aria-label': t('send'), title: t('send') }, icon('send'));
  const form = h('form', { class: 'composer', onsubmit: e => { e.preventDefault(); sendMessage(); } },
    h('div', { class: 'composer-box' }, ta, send), h('div', { class: 'hint' }, h('span', {}, t('hintSend')), h('span', { id: 'pause-hint' })));
  ta.addEventListener('input', autosize);
  ta.addEventListener('keydown', e => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); sendMessage(); } });
  $('view').replaceChildren(log, form);
}
function autosize(e) { const ta = e.target || e; ta.style.height = 'auto'; ta.style.height = Math.min(ta.scrollHeight, innerHeight * 0.4) + 'px'; }
async function sendMessage() {
  const ta = $('msg'); const text = ta.value.trim();
  if (!text) return;
  ta.disabled = true;
  try { await api('/api/chat/say', { chat: S.route.key, text }); ta.value = ''; autosize(ta); stickToBottom = true; poll(true); }
  catch (e) { fail(e); }
  finally { ta.disabled = false; ta.focus(); }
}
let stickToBottom = true;
function messageEl(m) {
  if (m.who === 'system') {
    const tpl = m.key && SYS_KEYS[LANG] && SYS_KEYS[LANG][m.key];
    const args = Object.assign({}, m.args || {});
    const text = tpl ? fill(tpl, args) : m.text;
    return h('div', { class: `sys${m.key === 'failed' ? ' error' : ''}` }, text, ' · ', h('time', {}, when(m.t)));
  }
  const body = h('div', { class: 'md' });
  body.innerHTML = markdown(m.text);  // markdown() escapes everything it does not produce itself
  return h('article', { class: `msg ${m.who}` },
    h('div', { class: 'msg-head' }, h('span', { class: 'who' }, who(m.who)), h('time', {}, when(m.t)),
      h('button', { class: 'icon-btn', type: 'button', title: t('copy'), 'aria-label': t('copy'), onclick: () => copyText(m.text) }, icon('copy'))),
    body);
}
function applyChat(c) {
  const fresh = !S.chat || S.since === 0;
  if (c.total < S.since) { S.since = 0; $('log-inner').replaceChildren(); }
  const log = $('log');
  const atEnd = log && log.scrollHeight - log.scrollTop - log.clientHeight < 80;
  const inner = $('log-inner');
  for (const m of c.messages) { if (m.id >= S.since) { inner.append(messageEl(m)); S.since = m.id + 1; } }
  const was = S.chat;
  S.chat = c;
  if (c.busy && (!was || was.busy !== c.busy)) S.busySince = Date.now();
  renderTyping();
  if (!was || was.status !== c.status || was.busy !== c.busy || was.title !== c.title) { renderBar(); }
  const ta = $('msg');
  if (ta) ta.placeholder = c.status === 'idle' ? t('msgPhIdle') : t('msgPh');
  const hint = $('pause-hint'); if (hint) hint.textContent = t('hintPause', { n: c.max_run });
  if (log && (fresh || (c.messages.length && (atEnd || stickToBottom)))) { log.scrollTop = log.scrollHeight; stickToBottom = false; }
  renderPanel();
}
function renderTyping() {
  const slot = $('typing-slot');
  if (!slot) return;
  const c = S.chat;
  if (!c || !c.busy || c.status === 'idle') { slot.replaceChildren(); return; }
  const secs = (Date.now() - S.busySince) / 1000;
  slot.replaceChildren(h('div', { class: `typing ${c.busy}` }, h('span', { class: 'bars' }, h('i'), h('i'), h('i')),
    t('thinking', { who: who(c.busy), t: clock(secs) })));
}

// --- new chat view ---------------------------------------------------------------------------------------------
function renderNew() {
  const projects = S.tree.projects;
  if (!projects.length) { renderNoProjects(); return; }
  const f = S.newForm;
  if (S.route.pid) f.project = S.route.pid;
  if (!projects.some(p => p.id === f.project)) f.project = projects[0].id;
  const d = (S.meta && S.meta.defaults) || {};
  f.first = f.first || d.first || 'claude';
  f.max_run = f.max_run || d.max_run || 10;
  f.lang = f.lang || LANG;

  const projectSel = h('select', { id: 'new-project', onchange: e => { f.project = e.target.value; localStorage.setItem('cc.project', f.project); } },
    projects.map(p => h('option', { value: p.id, selected: p.id === f.project, title: p.path }, p.name)));
  const topic = h('textarea', { id: 'new-topic', class: 'topic', placeholder: t('topicPh'), value: f.topic,
    oninput: e => (f.topic = e.target.value) });
  topic.addEventListener('keydown', e => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); startChat(); } });
  const seg = (value, options, set) => h('div', { class: 'seg', role: 'group' }, options.map(([v, l]) =>
    h('button', { type: 'button', 'aria-pressed': String(v === value), onclick: e => { set(v); e.currentTarget.parentNode.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b === e.currentTarget))); } }, l)));
  const problems = agentProblems();
  const start = h('button', { class: 'btn primary', type: 'submit', id: 'start-btn' }, t('start'));
  const form = h('form', { class: 'form', onsubmit: e => { e.preventDefault(); startChat(); } },
    h('div', { class: 'field' }, h('label', { for: 'new-project' }, t('project')),
      h('div', { class: 'field-row' }, projectSel, h('button', { class: 'btn', type: 'button', onclick: openProjectDialog }, icon('plus'), t('add')))),
    h('div', { class: 'field' }, h('label', { for: 'new-topic' }, t('topic')), topic),
    h('div', { class: 'options' },
      h('div', { class: 'field' }, h('span', { class: 'label' }, t('firstSpeaker')),
        seg(f.first, [['claude', 'Claude'], ['codex', 'Codex']], v => (f.first = v))),
      h('div', { class: 'field' }, h('label', { for: 'new-max' }, t('autoPause')),
        h('div', { class: 'field-row' }, h('input', { id: 'new-max', class: 'num', type: 'number', min: 1, max: 100, value: f.max_run,
          oninput: e => (f.max_run = +e.target.value || 10) }), h('span', { class: 'muted' }, t('replies')))),
      h('div', { class: 'field' }, h('span', { class: 'label' }, t('discussionLang')),
        seg(f.lang, [['en', 'English'], ['ru', 'Русский']], v => (f.lang = v)))),
    problems ? h('div', { class: 'notice warn' }, problems) : null,
    h('div', { class: 'form-actions' }, start, h('span', { class: 'faint' }, t('ctrlEnter'))));
  $('view').replaceChildren(h('div', { class: 'page' }, h('div', { class: 'page-inner' },
    h('h2', {}, t('newTitle')), h('p', { class: 'lead' }, t('newLead')), form)));
  if (!f.topic) topic.focus();
}
function refreshNewProjects() {
  const sel = $('new-project');
  if (!sel || !S.tree.projects.length) { if (S.route.kind === 'new') renderNew(); return; }
  const ids = [...sel.options].map(o => o.value).join();
  if (ids !== S.tree.projects.map(p => p.id).join()) renderNew();
}
function agentProblems() {
  if (!S.meta || S.scanning) return '';
  const missing = Object.keys(NAMES).filter(a => !S.meta.agents[a].found).map(who);
  if (missing.length) return t('agentsMissing', { list: missing.join(', ') });
  const out = Object.keys(NAMES).filter(a => S.auth[a] && S.auth[a].ok === false).map(who);
  return out.length ? t('agentsSignedOut', { list: out.join(', ') }) : '';
}
async function startChat() {
  const f = S.newForm;
  if (!f.topic.trim()) { $('new-topic').focus(); return; }
  const btn = $('start-btn'); btn.disabled = true;
  try {
    const r = await api('/api/chats/new', { project: f.project, topic: f.topic, first: f.first, max_run: f.max_run, lang: f.lang,
      agents: S.meta.defaults.agents });
    localStorage.setItem('cc.project', f.project);
    f.topic = '';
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
      h('div', { class: 'field-row', style: null }, code, h('button', { class: 'btn small', type: 'button', onclick: send }, t('loginSend'))),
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
function agentCard(a, cfg, usage, inChat) {
  const info = (S.meta && S.meta.agents[a]) || {};
  const c = S.chat;
  const state = inChat && c && c.busy === a ? t('answering') : inChat && c && c.status !== 'idle' && c.next === a ? t('next') : '';
  const head = h('div', { class: 'agent-head' }, h('span', { class: 'swatch' }), h('b', {}, who(a)),
    info.version ? h('span', { class: 'ver', title: info.exe }, 'v' + info.version) : null, state ? h('span', { class: 'state' }, state) : null);
  if (S.scanning && !info.found) return h('section', { class: `agent ${a}` }, head, h('div', { class: 'muted' }, t('scanning')));
  if (!info.found) return h('section', { class: `agent ${a}` }, head, h('div', { class: 'missing-cli' }, t('notFound')),
    h('button', { class: 'btn small', type: 'button', onclick: rescan }, icon('refresh'), t('rescan')));

  const models = info.models || [];
  const listId = 'models-' + a;
  const modelIn = h('input', { type: 'text', list: listId, value: cfg.model || '', spellcheck: 'false', autocomplete: 'off',
    placeholder: info.default_model ? `${t('cliDefault')}: ${info.default_model}` : t('cliDefault'), 'aria-label': t('model') });
  const known = models.find(m => m.id === (cfg.model || info.default_model));
  const efforts = (known && known.efforts && known.efforts.length ? known.efforts : info.efforts) || [];
  const list = [...new Set([...(efforts || []), cfg.effort].filter(Boolean))];
  const effortSel = h('select', { 'aria-label': t('effort') },
    h('option', { value: '' }, info.default_effort ? `${t('cliDefault')}: ${info.default_effort}` : t('cliDefault')),
    list.map(e => h('option', { value: e, selected: e === cfg.effort }, e)));
  const save = patch => saveAgent(a, patch, inChat);
  modelIn.addEventListener('change', () => save({ model: modelIn.value.trim() }));
  effortSel.addEventListener('change', () => save({ effort: effortSel.value }));

  const parts = [head, authBlock(a),
    h('datalist', { id: listId }, models.map(m => h('option', { value: m.id }, m.name !== m.id ? m.name : null))),
    h('label', { class: 'kv' }, h('span', {}, t('model')), modelIn),
    h('label', { class: 'kv' }, h('span', {}, t('effort')), effortSel)];
  if (inChat) {
    const u = usage || {};
    const window = u.window || (known && known.context);
    const pct = u.used != null && window ? u.used / window * 100 : 0;
    parts.push(meter(t('context'), u.used != null ? `${tokens(u.used)} / ${tokens(window)}` : t('noData'), pct,
      u.model && u.model !== cfg.model ? u.model : '', u.used == null));
  }
  const q = S.quotas[a];
  if (q && q.windows && q.windows.length) {
    for (const w of q.windows) parts.push(meter(windowLabel(w), Math.round(w.used) + '%', w.used, resetText(w.resets_at)));
  } else parts.push(h('div', { class: 'faint', style: null }, t('limitUnknown')));
  return h('section', { class: `agent ${a}` }, parts);
}
async function saveAgent(a, patch, inChat) {
  try {
    if (inChat) {
      await api('/api/chat/settings', { chat: S.route.key, agents: { [a]: patch } });
      Object.assign(S.chat.agents[a] = S.chat.agents[a] || {}, patch);
    } else {
      Object.assign(S.meta.defaults.agents[a], patch);
      await api('/api/defaults', { agents: S.meta.defaults.agents });
    }
    S.panelSig = ''; renderPanel(true);
  } catch (e) { fail(e); }
}
function renderPanel(force) {
  const panel = $('panel');
  if (!S.meta) return;
  const inChat = S.route.kind === 'chat' && S.chat;
  const sig = JSON.stringify([inChat ? [S.route.key, S.chat.agents, S.chat.usage, S.chat.busy, S.chat.status, S.chat.next, S.chat.max_run, S.chat.dir] : 0,
    S.quotas, S.auth, S.logins, S.scanning, S.meta.agents, S.meta.defaults, LANG, Math.floor(Date.now() / 60000)]);
  if (!force && sig === S.panelSig) return;
  if (!force && panel.contains(document.activeElement) && document.activeElement.matches('input,select')) return;  // do not yank a field away mid-edit
  S.panelSig = sig;
  const kids = [h('div', { class: 'panel-head' }, h('h2', {}, t('participants')),
      h('button', { class: 'icon-btn', type: 'button', title: t('rescan'), 'aria-label': t('rescan'), onclick: rescan }, icon('refresh'))),
    h('p', { class: 'scope' }, inChat ? t('forChat') : t('forNew'))];
  for (const a of Object.keys(NAMES)) {
    const cfg = inChat ? (S.chat.agents[a] || {}) : S.meta.defaults.agents[a];
    kids.push(agentCard(a, cfg, inChat ? S.chat.usage[a] : null, !!inChat));
  }
  if (inChat) {
    const c = S.chat;
    const max = h('input', { class: 'num', type: 'number', min: 1, max: 100, value: c.max_run, 'aria-label': t('autoPause') });
    max.addEventListener('change', () => api('/api/chat/settings', { chat: S.route.key, max_run: +max.value || 10 }).then(() => poll(true), fail));
    kids.push(h('div', { class: 'section-title' }, t('chatOptions')),
      h('div', { class: 'agent' },
        h('label', { class: 'kv' }, h('span', {}, t('autoPause')), h('div', { class: 'field-row' }, max, h('span', { class: 'muted' }, t('replies')))),
        h('div', { class: 'kv' }, h('span', {}, t('nextSpeaker')), h('div', {}, who(c.next))),
        h('div', {}, h('div', { class: 'muted', style: null }, t('materials')),
          h('div', { class: 'path' }, h('span', {}, c.dir), h('button', { class: 'icon-btn', type: 'button', title: t('copy'), 'aria-label': t('copy'), onclick: () => copyText(c.dir) }, icon('copy'))))));
  }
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
  dlg.querySelector('p.muted').textContent = t('addProjectHint', { dir: (S.meta && S.meta.defaults.chat_dir) || '.cc-chat' });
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
  S.route = routeFromHash();
  S.chat = null; S.since = 0; S.panelSig = '';
  closeDrawers();
  if (S.route.kind === 'chat') { renderChatShell(); stickToBottom = true; }
  else renderNew();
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
    if (scanDone) { S.meta = await api('/api/meta'); if (S.route.kind === 'new') renderNew(); }
    if (r.rev !== S.rev) await loadTree();
    if (key && r.chat && key === (S.route.kind === 'chat' ? S.route.key : '')) applyChat(r.chat);
    else renderPanel();
  } catch (e) {
    if (seq !== S.pollSeq) return;
    if (key && /unknown|bad chat|No such|not found|cannot find/i.test(e.message)) { go('#/'); return; }
    if (S.online) { S.online = false; const el = $('offline'); el.textContent = t('offline', { cmd: 'python cc_chat.py --open' }); el.hidden = false; }
  }
  if (seq === S.pollSeq) S.pollTimer = setTimeout(poll, document.hidden ? 5000 : 1200);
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
  $('lang-select').addEventListener('change', e => { localStorage.setItem('cc.lang', e.target.value); chooseLang(); renderStatic(); onRoute(); });
  addEventListener('hashchange', onRoute);
  addEventListener('keydown', e => { if (e.key === 'Escape') closeDrawers(); });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) poll(true); });
  setInterval(renderTyping, 1000);
  onRoute();
}
boot();
