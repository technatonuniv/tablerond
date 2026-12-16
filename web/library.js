/* Library tab: one place for conversations from Tablerond, Codex, Claude Code, Gemini and Antigravity.
   Every action that changes or sends something shows a preview first; the server keeps the reviewed object
   under a token and accepts the confirmation only with the digest that was shown. Text from histories is
   always inserted as text nodes, never as markup. */
'use strict';

const LIBRARY_TEXT = {
  library: ['Library', 'Библиотека'], historySpeaker: ['History', 'История'], lead: ['Conversations from every connected source, organized locally. Sources are read, never changed.',
    'Беседы из всех подключённых источников с локальной организацией. Источники только читаются и не меняются.'],
  byProject: ['By project', 'По проектам'], bySource: ['By source', 'По источникам'],
  recent: ['Recent', 'Недавние'], pinned: ['Pinned', 'Закреплённые'], archived: ['Archived', 'Архив'],
  unassigned: ['Unassigned', 'Без проекта'], attention: ['Needs attention', 'Требуют внимания'], trash: ['Trash', 'Корзина'],
  more: ['Show more', 'Показать ещё'], empty: ['Nothing here yet.', 'Здесь пока пусто.'],
  connections: ['Sources', 'Источники'], connect: ['Connect a source', 'Подключить источник'],
  connector: ['Source', 'Источник'], path: ['Folder or file (empty: default location)', 'Папка или файл (пусто — по умолчанию)'],
  profile: ['Antigravity profile', 'Профиль Antigravity'], retention: ['Keep', 'Хранение'],
  index: ['Index only (read the source on demand)', 'Только указатель (читать источник по запросу)'],
  snapshot: ['Copy (fixed snapshot)', 'Копия (фиксированный снимок)'], mirror: ['Mirror (refreshed, with versions)', 'Зеркало (обновляется, с версиями)'],
  browse: ['Browse…', 'Обзор…'], previewSync: ['Preview', 'Предпросмотр'], apply: ['Add selected', 'Добавить выбранное'],
  refresh: ['Refresh', 'Обновить'], disconnect: ['Disconnect', 'Отключить'], all: ['Everything, including new projects', 'Всё, включая новые проекты'],
  add: ['New', 'Новые'], update: ['Changed', 'Изменённые'], missing: ['Missing at source', 'Пропали в источнике'], problems: ['Problems', 'Проблемы'],
  running: ['Working…', 'Выполняется…'], done: ['Done', 'Готово'], failed: ['Failed', 'Ошибка'],
  search: ['Search the library', 'Поиск по библиотеке'], exact: ['Exact', 'Точно'], meaning: ['Meaning', 'По смыслу'], hybrid: ['Both', 'Оба'],
  indexNow: ['Update the search index', 'Обновить поисковый индекс'],
  titleOnly: ['found by title; messages of this source are not indexed', 'найдено по названию; сообщения этого источника не проиндексированы'],
  notCovered: ['Messages not searched in:', 'Сообщения не искались в:'],
  textIndex: ['Keep a local text index for search (turning it off deletes that index)', 'Хранить локальный текстовый индекс для поиска (отключение удаляет его)'], noHits: ['No matches.', 'Совпадений нет.'],
  messages: ['Messages', 'Сообщения'], versions: ['Versions', 'Версии'], unreadable: ['Content is not available', 'Содержимое недоступно'],
  rename: ['Rename', 'Переименовать'], pin: ['Pin', 'Закрепить'], unpin: ['Unpin', 'Открепить'], archive: ['Archive', 'В архив'],
  unarchive: ['Unarchive', 'Из архива'], hide: ['Move to Trash', 'В корзину'], keepCopy: ['Keep a copy', 'Сохранить копию'],
  keepMirror: ['Mirror', 'Зеркалировать'], copyFiles: ['Copy files', 'Скопировать файлы'],
  export: ['Export…', 'Экспорт…'], continueHere: ['Continue in Tablerond…', 'Продолжить в Tablerond…'],
  openIn: ['Open in…', 'Открыть в…'], restore: ['Restore an archive…', 'Восстановить архив…'],
  format: ['Format', 'Формат'], html: ['Web page (HTML)', 'Веб-страница (HTML)'], markdown: ['Markdown', 'Markdown'], json: ['JSON', 'JSON'],
  portable: ['Portable archive', 'Переносимый архив'], preset: ['For', 'Для кого'], private: ['Myself (everything)', 'Себя (всё)'],
  sharing: ['Sharing (visible text only)', 'Передачи (только видимый текст)'], handoff: ['Handoff (text, decisions, next step)', 'Передачи работы (текст, решения, следующий шаг)'],
  withArchived: ['Include archived', 'Включить архивные'], withAgents: ['Include sub-agents', 'Включить субагентов'],
  withAncestors: ['Include earlier parts', 'Включить предшествующие части'], withDescendants: ['Include branches', 'Включить ответвления'],
  withFiles: ['Include copied files', 'Включить скопированные файлы'], withKnowledge: ['Include decisions and links', 'Включить решения и связи'],
  folder: ['Save to folder', 'Папка для сохранения'], password: ['Password (optional)', 'Пароль (необязательно)'],
  noEncryption: ['Password protection needs the reviewed encryption package, which is not installed.', 'Для пароля нужен проверенный пакет шифрования; он не установлен.'],
  noAnonymize: ['Presets remove details, but no export is guaranteed to be anonymous. Review it before sharing.', 'Пресеты убирают детали, но анонимность не гарантируется. Проверьте перед отправкой.'],
  review: ['Review', 'Проверить'], selected: ['Selected', 'Выбрано'], skipped: ['Skipped', 'Пропущено'], save: ['Save', 'Сохранить'],
  saved: ['Saved and verified', 'Сохранено и проверено'], archivePath: ['Archive file', 'Файл архива'], inspect: ['Check the archive', 'Проверить архив'],
  conflicts: ['Changed copies', 'Изменённые копии'], keepLocal: ['Keep mine', 'Оставить мою'], keepBoth: ['Keep both', 'Оставить обе'],
  addRevision: ['Add as a new version', 'Добавить новой версией'], restoreNow: ['Restore', 'Восстановить'], rollback: ['Undo this restore', 'Отменить восстановление'],
  repeated: ['This archive was already restored. Nothing was added.', 'Этот архив уже восстановлен. Ничего не добавлено.'],
  next: ['Your next question', 'Ваш следующий вопрос'], build: ['Prepare', 'Подготовить'], project: ['Project', 'Проект'],
  participants: ['Participants', 'Участники'], create: ['Create paused chat', 'Создать чат на паузе'],
  sizeHint: ['{bytes} bytes, about {tokens} tokens. Nothing is trimmed or summarized automatically.', '{bytes} байт, около {tokens} токенов. Ничего не сокращается и не пересказывается автоматически.'],
  tooLarge: ['Too large. Choose fewer messages or conversations.', 'Слишком большой объём. Выберите меньше сообщений или бесед.'],
  noSend: ['Nothing is sent until you write in the new chat.', 'Ничего не отправится, пока вы не напишете в новом чате.'],
  destination: ['Client', 'Клиент'], original: ['Open the original', 'Открыть оригинал'], branch: ['Continue in a branch', 'Продолжить в ветке'],
  context: ['New conversation with this context', 'Новая беседа с этим контекстом'], prepare: ['Prepare', 'Подготовить'],
  open: ['Open', 'Открыть'], packetFile: ['The context is ready to paste:', 'Контекст готов для вставки:'], copyText: ['Copy text', 'Скопировать текст'],
  copied: ['Copied', 'Скопировано'], manual: ['No terminal was found. Run this yourself:', 'Терминал не найден. Выполните сами:'],
  opened: ['Opened it', 'Открылось'], cancel: ['Cancel', 'Отмена'], sendFirst: ['Send as the first request…', 'Отправить первым запросом…'],
  sendWarn: ['This sends the text below to the model as a paid request, read-only and without tools. It is sent once.', 'Текст ниже уйдёт модели платным запросом, только для чтения и без инструментов. Отправка однократная.'],
  approveSend: ['Approve and send', 'Подтвердить и отправить'], uncertain: ['The result is uncertain. It will not be sent again.', 'Результат неизвестен. Повторно отправлено не будет.'],
  reconcile: ['Conversation ID created by the client (empty: none was created)', 'ID беседы, созданной клиентом (пусто — не создана)'],
  libraryExpired: ['The preview expired. Prepare it again.', 'Предпросмотр устарел. Подготовьте его снова.'],
  libraryChanged: ['The selection changed after review. Review it again.', 'Выбор изменился после проверки. Проверьте снова.'],
  libraryBusy: ['Another job of this kind is running.', 'Такая задача уже выполняется.'],
  libraryRequest: ['The request is invalid.', 'Неверный запрос.'], libraryFolder: ['Choose an existing absolute folder.', 'Выберите существующую папку (полный путь).'],
  libraryClient: ['The client is not installed or not found.', 'Клиент не установлен или не найден.'],
  libraryEncryption: ['Password protection is not available.', 'Защита паролем недоступна.'],
  // Reasons from the server's Open in options, keyed by their English text.
  "several conversations: continue with context": ["several conversations: continue with context", "несколько бесед: продолжите с контекстом"],
  "not a conversation of this client: continue with context": ["not a conversation of this client: continue with context", "беседа не из этого клиента: продолжите с контекстом"],
  "the original is no longer visible to the connected profile": ["the original is no longer visible to the connected profile", "оригинал больше не виден подключённому профилю"],
  "the project of this session is not confirmed": ["the project of this session is not confirmed", "проект этой сессии не подтверждён"],
  "this item has no full conversation ID": ["this item has no full conversation ID", "у этой записи нет полного ID беседы"],
  "not supported": ["not supported", "не поддерживается"],
  "client not found": ["client not found", "клиент не найден"],
  "this installed version does not offer it": ["this installed version does not offer it", "установленная версия этого не умеет"],
  "Takeout exports carry no conversation link": ["Takeout exports carry no conversation link", "в выгрузке Takeout нет ссылок на беседы"],
  "the site has no supported fork": ["the site has no supported fork", "сайт не поддерживает ветвление"],
  "sending happens on the site by the owner": ["sending happens on the site by the owner", "отправляет владелец на самом сайте"],
  libraryDisconnected: ['The source is disconnected.', 'Источник отключён.'], libraryTooLarge: ['Too large for one chat.', 'Слишком много для одного чата.'],
};
const lt = (key, args) => fill(LIBRARY_TEXT[key]?.[LANG === 'ru' ? 1 : 0] || key, args);
const libError = e => toast(lt(e.message) !== e.message ? lt(e.message) : t('errorPrefix', { e: e.message || e }), 6000);
const libGet = (name, query = {}) => api('/api/library/' + name + '?' + new URLSearchParams(query));
const libPost = (name, body) => api('/api/library/' + name, body || {});
const libBtn = (label, run, cls = '') => h('button', { type: 'button', class: 'btn small ' + cls, onclick: async e => {
  const button = e.currentTarget; button.disabled = true;
  try { await run(); } catch (error) { libError(error); } finally { button.disabled = false; }
} }, label);
const libField = (label, input) => h('div', { class: 'field' }, h('label', {}, label), input);
const libSelect = (options, value) => h('select', {}, options.map(([v, label]) => h('option', { value: v, selected: v === value }, label)));
const libCheck = (label, checked = false) => { const box = h('input', { type: 'checkbox', checked }); return [box, h('label', { class: 'check' }, box, ' ', label)]; };
let libPage = 0;
const LIB = { view: 'project', open: new Set(), selected: '' };

async function libJob(started, onDone) {
  const job = started.job;
  for (;;) {
    await new Promise(r => setTimeout(r, 600));
    const info = (await libGet('status')).jobs[job];
    if (info && info.state !== 'running') {
      if (info.state === 'failed') throw new Error(info.report?.error || lt('failed'));
      return onDone ? onDone(info.report) : info.report;
    }
  }
}

function libDialog(title, ...body) {
  const dialog = h('dialog', { class: 'dialog lib-dialog' },
    h('div', { class: 'form' }, h('h2', {}, title), ...body,
      h('div', { class: 'dialog-actions' }, h('button', { class: 'btn ghost', type: 'button', onclick: () => dialog.close() }, lt('cancel')))));
  dialog.addEventListener('close', () => dialog.remove());
  document.body.append(dialog); dialog.showModal();
  return dialog;
}

function pathInput(placeholder, file = false) {
  const input = h('input', { type: 'text', autocomplete: 'off', spellcheck: 'false', placeholder });
  const browse = libBtn(lt('browse'), async () => {
    const r = await api(file ? '/api/pick-cli' : '/api/pick-folder', { title: 'Tablerond' });
    if (r.path) input.value = r.path;
  });
  return [input, h('div', { class: 'field-row' }, input, browse)];
}

// --- page ------------------------------------------------------------------------------------------------
async function renderLibrary() {
  const page = ++libPage, route = S.route;
  const side = h('div', { class: 'lib-side' }), body = h('div', { class: 'lib-body' });
  $('view').replaceChildren(h('div', { class: 'page lib-page' }, h('div', { class: 'lib-grid' }, side, body)));
  const current = () => page === libPage && S.route === route;
  try {
    const status = await libGet('status');
    if (!current()) return;
    renderLibrarySide(side, status);
    if (route.id) await renderLibraryChat(body, route.id, status);
    else renderLibraryHome(body, status);
  } catch (e) { libError(e); }
}

function renderLibrarySide(side, status) {
  const views = h('div', { class: 'seg' }, ['project', 'source'].map(v =>
    h('button', { type: 'button', 'aria-pressed': String(LIB.view === v), onclick: () => { LIB.view = v; renderLibrary(); } },
      lt(v === 'project' ? 'byProject' : 'bySource'))));
  const lists = h('div', { class: 'lib-lists' }, ['recent', 'pinned', 'unassigned', 'attention', 'archived', 'trash'].map(name =>
    h('button', { type: 'button', class: 'lib-list', onclick: () => showSpecial(name) },
      lt(name), status.counts?.[name] != null ? h('span', { class: 'badge' }, status.counts[name]) : '')));
  const tree = h('ul', { class: 'lib-tree', role: 'tree' });
  side.replaceChildren(h('a', { class: 'btn small block', href: '#/library' }, lt('library')), views, lists, tree);
  libGet('tree', { view: LIB.view }).then(r => tree.replaceChildren(...r.nodes.map(libNode)), libError);
}

function libNode(node) {
  const item = h('li', { role: 'treeitem' });
  const key = node.node;
  const kids = h('ul', { role: 'group' });
  const load = async (offset = 0) => {
    const r = await libGet('tree', { view: LIB.view, node: key, offset });
    if (!offset) kids.replaceChildren();
    kids.append(...r.rows.map(libNode));
    const shown = r.offset + r.rows.length;
    if (shown < r.total) {
      const more = h('li', {}, libBtn(lt('more'), async () => { more.remove(); await load(shown); }, 'ghost'));
      kids.append(more);
    }
  };
  const expandable = node.kind !== 'chat' || node.children > 0;
  const toggle = expandable ? h('button', { type: 'button', class: 'lib-folder', 'aria-expanded': String(LIB.open.has(key)),
    'aria-label': node.title || '', onclick: async () => {
      if (LIB.open.has(key)) { LIB.open.delete(key); kids.replaceChildren(); toggle.setAttribute('aria-expanded', 'false'); return; }
      LIB.open.add(key); toggle.setAttribute('aria-expanded', 'true'); await load().catch(libError);
    } }, icon(node.kind === 'chat' ? 'branch' : 'folder')) : '';
  const count = node.total ?? (node.kind === 'chat' ? null : node.direct);
  const label = node.kind === 'chat'
    ? h('a', { class: 'lib-chat' + (LIB.selected === node.id ? ' on' : ''), href: '#/library/' + encodeURIComponent(node.id) },
        node.title || '—', ' ', h('span', { class: 'badge' }, node.origin))
    : h('span', { class: 'lib-label' }, node.kind === 'list' ? lt(node.id) : (node.title || '—'));
  item.append(h('div', { class: 'lib-row' }, toggle, label, count != null ? h('span', { class: 'badge' }, count) : ''), kids);
  if (expandable && LIB.open.has(key)) load().catch(libError);
  return item;
}

async function showSpecial(name) {
  if (S.route.id) { location.hash = '#/library'; await new Promise(r => setTimeout(r, 50)); }
  const body = document.querySelector('.lib-body'); if (!body) return;
  const r = await libGet('special', { name }).catch(libError); if (!r) return;
  body.replaceChildren(h('h2', {}, lt(name)), r.rows.length ? h('ul', { class: 'lib-tree' }, r.rows.map(libNode)) : h('p', { class: 'muted' }, lt('empty')));
}

function renderLibraryHome(body, status) {
  const query = h('input', { type: 'search', placeholder: lt('search'), 'aria-label': lt('search') });
  const mode = libSelect([['exact', lt('exact')], ['meaning', lt('meaning')], ['hybrid', lt('hybrid')]], 'exact');
  const results = h('div', { class: 'lib-results' });
  const run = async () => {
    const r = await libGet('search', { q: query.value, mode: mode.value });
    // `why` is an object of rank reasons; only the title-only case needs words for the owner.
    const hits = r.results.map(hit => h('a', { class: 'card lib-hit', href: '#/library/' + encodeURIComponent(hit.conversation) },
      h('strong', {}, hit.title || '—'), ' ', h('span', { class: 'badge' }, hit.origin),
      hit.kind === 'title' ? h('small', { class: 'muted' }, ' · ' + lt('titleOnly')) : h('p', {}, hit.excerpt || '')));
    const skipped = (r.coverage || []).filter(c => c.skipped).map(c => c.label);
    results.replaceChildren(...(hits.length ? hits : [h('p', { class: 'muted' }, lt('noHits'))]),
      ...(skipped.length ? [h('p', { class: 'muted' }, lt('notCovered') + ' ' + skipped.join(', '))] : []));
  };
  query.addEventListener('keydown', e => { if (e.key === 'Enter') run().catch(libError); });
  const jobs = Object.values(status.jobs || {}).filter(j => j.state === 'running');
  body.replaceChildren(h('h2', {}, lt('library')), h('p', { class: 'muted' }, lt('lead')),
    h('div', { class: 'field-row lib-search' }, query, mode, libBtn(lt('search'), run, 'primary'),
      libBtn(lt('indexNow'), async () => { await libJob(await libPost('index', {})); toast(lt('done')); })),
    jobs.length ? h('p', { class: 'muted' }, lt('running')) : '', results,
    h('h3', {}, lt('connections')), h('div', { class: 'lib-connections' }, status.connections.map(c => h('div', { class: 'card lib-conn' },
      h('strong', {}, c.label), ' ', h('span', { class: 'badge' }, c.connector), ' ', h('span', { class: 'badge' }, c.state),
      c.connector !== 'archive' && c.state === 'connected' && c.retention === 'index' ? h('label', { class: 'check' },
        h('input', { type: 'checkbox', checked: c.text_index, onchange: e => libPost('text-index', { connection: c.id, enabled: e.target.checked }).catch(libError) }),
        ' ', lt('textIndex')) : '',
      c.connector !== 'archive' && c.state === 'connected' ? h('div', { class: 'field-row' },
        libBtn(lt('previewSync'), () => syncPreview(c.id)), libBtn(lt('refresh'), async () => { await libJob(await libPost('refresh', { connection: c.id })); renderLibrary(); }),
        libBtn(lt('disconnect'), async () => { await libPost('disconnect', { connection: c.id }); renderLibrary(); }, 'ghost')) : ''))),
    h('div', { class: 'field-row' }, libBtn(lt('connect'), connectDialog, 'primary'), libBtn(lt('restore'), () => restoreDialog(status))));
}

function connectDialog() {
  const connector = libSelect([['tablerond', 'Tablerond'], ['codex', 'Codex'], ['claude', 'Claude Code'], ['gemini_cli', 'Gemini CLI'],
    ['gemini_apps', 'Gemini Apps (Takeout)'], ['antigravity', 'Antigravity']], 'tablerond');
  const [path, pathRow] = pathInput(lt('path'));
  const profile = libSelect([['cli', 'CLI'], ['app', 'App'], ['ide', 'IDE']], 'cli');
  const retention = libSelect([['index', lt('index')], ['snapshot', lt('snapshot')], ['mirror', lt('mirror')]], 'index');
  const dialog = libDialog(lt('connect'), libField(lt('connector'), connector), libField(lt('path'), pathRow),
    libField(lt('profile'), profile), libField(lt('retention'), retention),
    libBtn(lt('previewSync'), async () => {
      const body = { connector: connector.value, retention: retention.value };
      if (path.value.trim()) body.path = path.value.trim();
      if (connector.value === 'antigravity') body.profile = profile.value;
      const r = await libPost('connect', body);
      dialog.close(); await syncPreview(r.connection);
    }, 'primary'));
}

async function syncPreview(connection) {
  const plan = await libPost('preview', { connection });
  const boxes = plan.projects.map(p => { const [box, label] = libCheck(`${p.name || p.native_id} (${p.chats ?? ''})`, !!p.selected); box.value = p.native_id; return [box, label]; });
  const [all, allLabel] = libCheck(lt('all'));
  const counts = Object.entries(plan.counts).map(([k, v]) => `${lt(k)}: ${v}`).join(' · ');
  const dialog = libDialog(lt('previewSync'), h('p', {}, counts), plan.problems.length ? h('p', { class: 'muted' }, `${lt('problems')}: ${plan.problems.length}`) : '',
    h('div', { class: 'lib-checks' }, boxes.map(b => b[1])), allLabel,
    libBtn(lt('apply'), async () => {
      const projects = all.checked ? 'all' : boxes.filter(b => b[0].checked).map(b => b[0].value);
      const report = await libJob(await libPost('apply', { token: plan.token, projects }));
      dialog.close(); toast(`${lt('done')}: +${report.added} · ${report.updated}`); renderLibrary();
    }, 'primary'));
}

// --- one conversation -----------------------------------------------------------------------------------
async function renderLibraryChat(body, id, status) {
  LIB.selected = id;
  const r = await libGet('chat', { id, view: LIB.view });
  const d = r.details || {};
  const list = h('div', { class: 'lib-messages' });
  const show = items => list.append(...items.map(m => h('div', { class: 'lib-msg' + (m.superseded ? ' old' : '') },
    h('div', { class: 'lib-who' }, (m.author || m.role || '?') + (m.t ? ' · ' + new Date(m.t * 1000).toLocaleString() : '')),
    h('div', { class: 'lib-text' }, m.text || ''))));
  show(r.messages);
  let offset = r.messages.length;
  const more = r.total > offset ? libBtn(lt('more'), async () => {
    const next = await libGet('chat', { id, offset }); show(next.messages); offset += next.messages.length;
    if (offset >= next.total) more.remove();
  }, 'ghost') : '';
  const projects = S.tree?.projects || [];
  const actions = h('div', { class: 'field-row wrap' },
    libBtn(lt('rename'), async () => { const name = prompt(lt('rename'), d.title || ''); if (name != null) { await libPost('organize', { op: 'rename', kind: 'conversation', id, name }); renderLibrary(); } }),
    libBtn(d.pinned ? lt('unpin') : lt('pin'), async () => { await libPost('organize', { op: 'flag', kind: 'conversation', ids: [id], flag: 'pinned', value: !d.pinned }); renderLibrary(); }),
    libBtn(d.archived ? lt('unarchive') : lt('archive'), async () => { await libPost('organize', { op: 'flag', kind: 'conversation', ids: [id], flag: 'archived', value: !d.archived }); renderLibrary(); }),
    d.retention === 'index' ? libBtn(lt('keepCopy'), async () => { await libPost('copy', { op: 'keep', id, mode: 'snapshot' }); renderLibrary(); }) : '',
    d.retention !== 'mirror' ? libBtn(lt('keepMirror'), async () => { await libPost('copy', { op: 'keep', id, mode: 'mirror' }); renderLibrary(); }) : '',
    d.retention !== 'index' ? libBtn(lt('copyFiles'), async () => { const rep = await libPost('copy', { op: 'files', id }); toast(`${lt('done')}: ${rep.copied.length} · ${lt('failed')}: ${rep.failed.length}`); }) : '',
    libBtn(lt('export'), () => exportDialog({ conversations: [id] }, status)),
    libBtn(lt('continueHere'), () => continueDialog({ conversations: [id] }, projects)),
    libBtn(lt('openIn'), () => openInDialog([id])),
    libBtn(lt('hide'), async () => { await libPost('organize', { op: 'hide', id }); location.hash = '#/library'; }, 'ghost'));
  body.replaceChildren(h('h2', {}, d.title || '—'), h('p', { class: 'muted' }, [d.origin, d.availability, d.retention].filter(Boolean).join(' · ')),
    actions, r.problem ? h('p', { class: 'error' }, lt('unreadable') + ': ' + r.problem) : '',
    r.revisions.length > 1 ? h('p', { class: 'muted' }, `${lt('versions')}: ${r.revisions.length}`) : '',
    h('h3', {}, `${lt('messages')} (${r.total})`), list, more);
}

// --- export, restore ------------------------------------------------------------------------------------
async function exportDialog(scope, status) {
  const format = libSelect([['html', lt('html')], ['markdown', lt('markdown')], ['json', lt('json')], ['archive', lt('portable')]], 'html');
  const preset = libSelect([['private', lt('private')], ['sharing', lt('sharing')], ['handoff', lt('handoff')]], 'private');
  const switches = ['withArchived', 'withAgents', 'withAncestors', 'withDescendants', 'withFiles', 'withKnowledge'].map(k => libCheck(lt(k), k === 'withAgents'));
  const [folder, folderRow] = pathInput(lt('folder'));
  const password = h('input', { type: 'password', autocomplete: 'new-password', disabled: !status.encryption });
  const summary = h('p', { class: 'muted' });
  libDialog(lt('export'), libField(lt('format'), format), libField(lt('preset'), preset),
    h('p', { class: 'muted' }, lt('noAnonymize')), h('div', { class: 'lib-checks' }, switches.map(s => s[1])),
    libField(lt('folder'), folderRow), libField(lt('password'), password),
    status.encryption ? '' : h('p', { class: 'muted' }, lt('noEncryption')), summary,
    libBtn(lt('save'), async () => {
      const [archived, agents, ancestors, descendants, files, knowledge] = switches.map(s => s[0].checked);
      const sel = await libPost('select', { scope, archived, agents, ancestors, descendants });
      summary.textContent = `${lt('selected')}: ${sel.counts.conversations} · ${lt('skipped')}: ${sel.counts.skipped}`;
      const body = { selection: sel.token, digest: sel.digest, format: format.value, folder: folder.value.trim(),
                     preset: preset.value, files, knowledge };
      if (password.value && format.value === 'archive') body.password = password.value;
      const receipt = await libJob(await libPost('export', body));
      password.value = '';
      const file = receipt.files ? receipt.files[0] : receipt;
      summary.textContent = `${lt('saved')}: ${file.path} · ${file.bytes} B · SHA-256 ${file.sha256 || ''}`;
    }, 'primary'));
}

function restoreDialog() {
  const [path, pathRow] = pathInput(lt('archivePath'), true);
  const password = h('input', { type: 'password', autocomplete: 'off' });
  const out = h('div', {});
  libDialog(lt('restore'), libField(lt('archivePath'), pathRow), libField(lt('password'), password), out,
    libBtn(lt('inspect'), async () => {
      const body = { path: path.value.trim() };
      if (password.value) body.password = password.value;
      const p = await libPost('inspect', body);
      password.value = '';
      if (p.protected) { out.replaceChildren(h('p', { class: 'muted' }, lt('password'))); return; }
      const choices = p.conflicts.map(c => [c, libSelect([['keep_local', lt('keepLocal')], ['keep_both', lt('keepBoth')], ['add_revision', lt('addRevision')]], 'keep_local')]);
      out.replaceChildren(h('p', {}, Object.entries(p.counts || {}).map(([k, v]) => `${k}: ${v}`).join(' · ')),
        p.already_restored ? h('p', { class: 'muted' }, lt('repeated')) : '',
        choices.length ? h('h3', {}, lt('conflicts')) : '', ...choices.map(([c, sel]) => libField(c.title || c.id, sel)),
        libBtn(lt('restoreNow'), async () => {
          const conflicts = Object.fromEntries(choices.map(([c, sel]) => [c.id, sel.value]));
          const r = await libPost('restore', { stage: p.stage, conflicts });
          out.replaceChildren(h('p', {}, r.repeated ? lt('repeated') : `${lt('done')}: +${r.added} · ${lt('versions')} ${r.revised || 0} · ${lt('skipped')} ${r.skipped || 0}`),
            r.repeated ? '' : libBtn(lt('rollback'), async () => { const b = await libPost('rollback', { restore: r.restore }); toast(`${lt('done')}: −${b.removed}`); }, 'ghost'));
          renderLibrary();
        }, 'primary'));
    }, 'primary'));
}

// --- continue, open in ----------------------------------------------------------------------------------
async function buildPacket(scope, next) {
  const sel = await libPost('select', { scope });
  return libPost('packet', { selection: sel.token, digest: sel.digest, next });
}

function packetSummary(p) {
  return h('div', {}, h('p', { class: 'muted' }, lt('sizeHint', { bytes: p.size.bytes, tokens: p.size.tokens })),
    p.size.too_large ? h('p', { class: 'error' }, lt('tooLarge')) : '', h('pre', { class: 'lib-outline' }, p.outline));
}

function continueDialog(scope, projects) {
  const next = h('textarea', { rows: 3 });
  const project = libSelect(projects.map(p => [p.id, p.name]), projects[0]?.id || '');
  const members = h('input', { type: 'text', value: 'claude, codex' });
  const out = h('div', {});
  libDialog(lt('continueHere'), libField(lt('next'), next), libField(lt('project'), project), libField(lt('participants'), members),
    h('p', { class: 'muted' }, lt('noSend')), out,
    libBtn(lt('build'), async () => {
      const p = await buildPacket(scope, next.value);
      out.replaceChildren(packetSummary(p), p.size.too_large ? '' : libBtn(lt('create'), async () => {
        const r = await libPost('continue', { packet: p.token, digest: p.digest, project: project.value,
          members: members.value.split(',').map(s => s.trim()).filter(Boolean) });
        document.querySelector('.lib-dialog')?.close();
        location.hash = chatHash(r.chat);
      }, 'primary'));
    }, 'primary'));
}

function openInDialog(conversations) {
  const destination = libSelect([['codex', 'Codex'], ['claude', 'Claude Code'], ['antigravity', 'Antigravity'], ['gemini', 'Gemini CLI'], ['gemini-apps', 'Gemini Apps']], 'codex');
  const next = h('textarea', { rows: 3 });
  const out = h('div', {});
  const launchView = async (prepared, packet) => {
    const opened = await libPost('open', { launch: prepared.launch });
    const copy = packet ? libBtn(lt('copyText'), async () => {
      const r = await libGet('packet-text', { packet: packet.token, digest: packet.digest });
      await navigator.clipboard.writeText(r.text); toast(lt('copied'));
    }) : '';
    out.replaceChildren(
      opened.state === 'manual' ? h('div', {}, h('p', {}, lt('manual')), h('pre', {}, opened.command)) : '',
      prepared.packet_file ? h('p', {}, lt('packetFile'), ' ', h('code', {}, prepared.packet_file)) : '', copy,
      h('div', { class: 'field-row' }, libBtn(lt('opened'), async () => { await libPost('open-step', { launch: prepared.launch, action: 'confirm' }); toast(lt('done')); }, 'primary'),
        libBtn(lt('cancel'), async () => { await libPost('open-step', { launch: prepared.launch, action: 'cancel' }); out.replaceChildren(); }, 'ghost')));
  };
  libDialog(lt('openIn'), libField(lt('destination'), destination), libField(lt('next'), next), out,
    libBtn(lt('review'), async () => {
      const r = await libPost('open-options', { conversations, destination: destination.value });
      out.replaceChildren(...r.options.map(o => h('div', { class: 'card lib-option' }, h('strong', {}, lt(o.result)),
        o.available ? h('div', { class: 'field-row' }, libBtn(lt('prepare'), async () => {
          if (o.result !== 'context') {
            return launchView(await libPost('open-prepare', { conversations, destination: destination.value, result: o.result }), null);
          }
          const p = await buildPacket({ conversations }, next.value);
          if (p.size.too_large) { out.replaceChildren(packetSummary(p)); return; }
          const prepared = await libPost('open-prepare', { conversations, destination: destination.value, result: 'context', packet: p.token, digest: p.digest });
          const send = o.send ? libBtn(lt('sendFirst'), async () => {
            out.replaceChildren(h('p', { class: 'error' }, lt('sendWarn')), h('pre', { class: 'lib-outline' }, p.text),
              libBtn(lt('approveSend'), async () => {
                const sent = await libPost('open-send', { launch: prepared.launch, packet: p.token, digest: p.digest, approved: p.digest });
                if (sent.state === 'conversation_verified') return launchView(prepared, null);
                const id = h('input', { type: 'text' });
                out.replaceChildren(h('p', { class: 'error' }, lt('uncertain')), libField(lt('reconcile'), id),
                  libBtn(lt('save'), async () => { await libPost('open-step', { launch: prepared.launch, action: 'reconcile', native: id.value.trim() || null }); toast(lt('done')); }));
              }, 'primary'));
          }) : '';
          out.replaceChildren(packetSummary(p), libBtn(lt('open'), () => launchView(prepared, p), 'primary'), send);
        }, 'primary')) : h('p', { class: 'muted' }, lt(o.reason)))));
    }, 'primary'));
}
