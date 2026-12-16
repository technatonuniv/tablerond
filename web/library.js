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
  // Components, progress, safety prompts and the details pane.
  find: ['Search', 'Найти'],
  readable: ['readable', 'читается'], partial: ['partly readable', 'читается частично'], metadata: ['title and details only', 'только название и сведения'],
  unavailable: ['not available now', 'сейчас недоступен'], excluded: ['excluded', 'исключён'],
  components: ['Optional components', 'Дополнительные компоненты'],
  compLead: ['Tablerond downloads these only when you click Install, from the pinned sources, and checks every file by SHA-256.', 'Tablerond скачивает их только по кнопке «Установить» из закреплённых источников и сверяет каждый файл по SHA-256.'],
  encryption: ['Password-protected archives', 'Архивы с паролем'], desktop: ['Desktop window (Qt)', 'Настольное окно (Qt)'], semantic: ['Search by meaning (local model)', 'Поиск по смыслу (локальная модель)'],
  install: ['Install', 'Установить'], installFrom: ['Install from a folder…', 'Установить из папки…'], removeComp: ['Remove', 'Удалить'],
  rollbackComp: ['Previous version', 'Предыдущая версия'], installed: ['Installed', 'Установлено'], notInstalled: ['Not installed', 'Не установлено'],
  unsupported: ['Not available for this computer ({p}): its makers publish no build for it.', 'Недоступно для этого компьютера ({p}): сборки под него не выпускаются.'],
  restartNeeded: ['Restart Tablerond to finish.', 'Перезапустите Tablerond, чтобы завершить.'],
  downloadOf: ['Downloading {file}: {done} of {total}', 'Загрузка {file}: {done} из {total}'], stop: ['Stop', 'Остановить'],
  cancelledDl: ['Stopped. The next Install continues where it stopped.', 'Остановлено. Следующая установка продолжит с того же места.'],
  licenses: ['Licenses', 'Лицензии'], size: ['Download', 'Загрузка'],
  needEncryption: ['Install password protection ({size})', 'Установить защиту паролем ({size})'],
  needSemantic: ['Install search by meaning ({size})', 'Установить поиск по смыслу ({size})'],
  meaningMissing: ['Search by meaning needs the local model.', 'Для поиска по смыслу нужна локальная модель.'],
  'no semantic package': ['search by meaning is not installed', 'поиск по смыслу не установлен'],
  'semantic index is still being built': ['the meaning index is still being built', 'индекс по смыслу ещё строится'],
  'Hybrid used text only: no semantic package': ['Only text matching was used: search by meaning is not installed.', 'Использован только поиск по тексту: поиск по смыслу не установлен.'],
  'Hybrid used text only: semantic index is still being built': ['Only text matching was used: the meaning index is still being built.', 'Использован только поиск по тексту: индекс по смыслу ещё строится.'],
  'Quoted phrases need Exact or Hybrid': ['Quoted phrases need Exact or Both.', 'Фразы в кавычках ищутся в режимах «Точно» и «Оба».'],
  'Some chats matched by title only: their messages are not indexed': ['Some chats matched by title only: their messages are not indexed.', 'Некоторые чаты найдены только по названию: их сообщения не проиндексированы.'],
  indexing: ['Indexing for search…', 'Индексация для поиска…'], syncing: ['Adding chats…', 'Добавление чатов…'], exporting: ['Exporting…', 'Экспорт…'],
  indexStarted: ['Indexing started. Results appear as it goes.', 'Индексация запущена. Результаты появятся по ходу.'],
  disconnectAsk: ['Disconnect {name}? Tablerond stops reading it. Copies, mirrors and your folders stay; chats kept as index only become unreadable until you connect again.', 'Отключить {name}? Tablerond перестанет его читать. Копии, зеркала и ваши папки останутся; чаты, хранимые только указателем, станут недоступны до повторного подключения.'],
  reconnect: ['Connect again', 'Подключить снова'], disconnected: ['disconnected', 'отключён'], connected: ['connected', 'подключён'],
  profileHint: ['Only for Antigravity.', 'Только для Antigravity.'], takeoutPath: ['Takeout file or folder (required)', 'Файл или папка Takeout (обязательно)'],
  needPath: ['Choose the Takeout file or folder first.', 'Сначала выберите файл или папку Takeout.'],
  problemList: ['What could not be read', 'Что не удалось прочитать'], chatsWord: ['chats', 'чатов'],
  details: ['Details', 'Подробности'], created: ['Created', 'Создан'], lastActivity: ['Last activity', 'Последняя активность'],
  sourceWord: ['Source', 'Источник'], model: ['Model', 'Модель'], branchWord: ['Branch', 'Ветка'], lastRefresh: ['Last refresh', 'Последнее обновление'],
  related: ['Related chats', 'Связанные чаты'], roots: ['Folders', 'Папки проекта'], noProject: ['No project', 'Без проекта'],
  move: ['Move to…', 'Переместить…'], moveTo: ['Move', 'Переместить'], newFolder: ['New folder…', 'Новая папка…'], folderName: ['Folder name', 'Имя папки'],
  noFolder: ['(no folder)', '(без папки)'], trashed: ['Moved to Trash.', 'Перемещено в корзину.'], undo: ['Undo', 'Отменить'],
  forget: ['Remove and don\'t re-import…', 'Убрать и не импортировать снова…'],
  forgetAsk: ['Remove this chat from the library and skip it on future refreshes? The source is not changed. You can restore it from Trash.', 'Убрать этот чат из библиотеки и пропускать его при обновлениях? Источник не меняется. Вернуть можно из корзины.'],
  restoreItem: ['Restore', 'Вернуть'], restoreAll: ['Restore all', 'Вернуть все'], emptyTrash: ['Empty Trash…', 'Очистить корзину…'],
  emptyAsk: ['Permanently remove {n} chats from the library? Sources are not changed and these chats will not be imported again. This cannot be undone.', 'Окончательно убрать из библиотеки чатов: {n}? Источники не меняются, и эти чаты не будут импортированы снова. Отменить нельзя.'],
  showEarlier: ['Show earlier messages', 'Показать более ранние'], toolOutput: ['Tool output', 'Вывод инструмента'],
  copyFailed: ['Not copied: {names}', 'Не скопированы: {names}'],
  version: ['Version {n}', 'Версия {n}'], current: ['current', 'текущая'],
  suggestions: ['Project suggestions', 'Предложения по проектам'], sameProject: ['{a} and {b} look like the same project ({why}).', '{a} и {b} похожи на один проект ({why}).'],
  accept: ['Accept', 'Принять'], decline: ['Decline', 'Отклонить'], later: ['Later', 'Позже'],
  reviewLinks: ['Suggested links to review', 'Предложенные связи на проверку'],
  exportAll: ['Export the whole library…', 'Экспортировать всю библиотеку…'], exportResults: ['Export these results…', 'Экспортировать результаты…'],
  exportThis: ['Export…', 'Экспорт…'], willExport: ['Will export {n} chats', 'Будет экспортировано чатов: {n}'], noFolderChosen: ['Choose a folder to save to.', 'Выберите папку для сохранения.'],
  mapTo: ['Restore into', 'Восстановить в'], asNew: ['a new project', 'новый проект'], protectedArchive: ['This archive is protected. Enter its password and check again.', 'Архив защищён паролем. Введите пароль и проверьте снова.'],
  count_projects: ['Projects', 'Проекты'], count_folders: ['Folders', 'Папки'], count_chats: ['Chats', 'Чаты'], count_messages: ['Messages', 'Сообщения'], count_relations: ['Links', 'Связи'], count_files: ['Files', 'Файлы'], count_bytes: ['Bytes', 'Байт'], count_nodes: ['Knowledge items', 'Элементы знаний'], count_edges: ['Knowledge links', 'Связи знаний'], count_attachments: ['Attachments', 'Вложения'], count_blobs: ['Copied files', 'Скопированные файлы'],
  pickParticipants: ['Choose at least one participant.', 'Выберите хотя бы одного участника.'],
  openRemove: ['Open the archive', 'Открыть архив'],
};
const lt = (key, args) => fill(LIBRARY_TEXT[key]?.[LANG === 'ru' ? 1 : 0] || key, args);
const libError = e => toast(lt(e.message) !== e.message ? lt(e.message) : t('errorPrefix', { e: e.message || e }), 6000);
const libGet = (name, query = {}) => api('/api/library/' + name + '?' + new URLSearchParams(query));
const libPost = (name, body) => api('/api/library/' + name, body || {});
const libBtn = (label, run, cls = '') => h('button', { type: 'button', class: 'btn small ' + cls, onclick: async e => {
  const button = e.currentTarget; button.disabled = true;
  try { await run(e); } catch (error) { libError(error); } finally { button.disabled = false; }
} }, label);
const libField = (label, input) => h('div', { class: 'field' }, h('label', {}, label), input);
const libSelect = (options, value) => h('select', {}, options.map(([v, label]) => h('option', { value: v, selected: v === value }, label)));
const libCheck = (label, checked = false) => { const box = h('input', { type: 'checkbox', checked }); return [box, h('label', { class: 'check' }, box, ' ', label)]; };
const libSize = n => n >= 1 << 30 ? (n / (1 << 30)).toFixed(1) + ' GiB' : n >= 1 << 20 ? Math.round(n / (1 << 20)) + ' MiB' : Math.max(1, Math.round(n / 1024)) + ' KiB';
const libDate = ts => ts ? new Date(ts * 1000).toLocaleString() : '—';
const libJobText = kind => lt({ index: 'indexing', sync: 'syncing', export: 'exporting' }[kind] || 'running');
let libPage = 0;
const LIB = { view: 'project', open: new Set(), selected: '', focus: null, status: null, watch: 0 };

// Waits for a background job; `bar` (optional) receives its progress and the job ID (for Stop).
async function libJob(started, bar) {
  const job = started.job;
  for (;;) {
    await new Promise(r => setTimeout(r, 500));
    const info = (await libGet('status')).jobs[job];
    if (bar && info?.progress) bar(info.progress, job);
    if (info && info.state !== 'running') {
      if (info.state === 'failed') throw new Error(info.report?.error || lt('failed'));
      return info.report;
    }
  }
}

function libProgress() {
  const text = h('span', { class: 'muted' }), meter = h('progress', { max: 1, value: 0 });
  let stop = null;
  const el = h('div', { class: 'lib-progress' }, meter, ' ', text);
  const update = (p, job) => {
    meter.max = p.total || 1; meter.value = p.done;
    text.textContent = lt('downloadOf', { file: p.label, done: libSize(p.done), total: libSize(p.total) });
    if (!stop) { stop = libBtn(lt('stop'), () => libPost('job-cancel', { job }), 'ghost'); el.append(' ', stop); }
  };
  return [el, update];
}

function libDialog(title, ...body) {
  const dialog = h('dialog', { class: 'dialog lib-dialog' },
    h('div', { class: 'form' }, h('h2', {}, title.replace(/…$/, '')), ...body,
      h('div', { class: 'dialog-actions' }, h('button', { class: 'btn ghost', type: 'button', onclick: () => dialog.close() }, lt('cancel')))));
  dialog.addEventListener('close', () => dialog.remove());
  document.body.append(dialog); dialog.showModal();
  return dialog;
}

// A yes/no question in a dialog; resolves true only on the confirming button.
function libConfirm(text, yes) {
  return new Promise(resolve => {
    let answer = false;
    const dialog = libDialog(yes, h('p', {}, text), h('button', { type: 'button', class: 'btn danger', onclick: () => { answer = true; dialog.close(); } }, yes));
    dialog.addEventListener('close', () => resolve(answer));
  });
}

function libAsk(title, value = '') {
  return new Promise(resolve => {
    const input = h('input', { type: 'text', value });
    let answer = null;
    const done = () => { answer = input.value.trim(); dialog.close(); };
    const dialog = libDialog(title, input, h('button', { type: 'button', class: 'btn primary', onclick: done }, lt('save')));
    input.addEventListener('keydown', e => { if (e.key === 'Enter') done(); });
    dialog.addEventListener('close', () => resolve(answer));
    input.focus(); input.select();
  });
}

function libUndo(text) {
  document.querySelector('.lib-undo')?.remove();
  const bar = h('div', { class: 'lib-undo', role: 'status' }, text, ' ',
    libBtn(lt('undo'), async () => { await libPost('organize', { op: 'undo' }); bar.remove(); renderLibrary(); }));
  document.body.append(bar);
  setTimeout(() => bar.remove(), 10000);
}

function pathInput(placeholder, file = false) {
  const input = h('input', { type: 'text', autocomplete: 'off', spellcheck: 'false', placeholder });
  const browse = libBtn(lt('browse'), async () => {
    const r = await api(file ? '/api/pick-cli' : '/api/pick-folder', { title: 'Tablerond' });
    if (r.path) input.value = r.path;
  });
  return [input, h('div', { class: 'field-row' }, input, browse)];
}

// --- optional components -----------------------------------------------------------------------------
function componentInfo(name) { return (LIB.status?.components || []).find(c => c.group === name); }

// Installs a component with progress; `done` runs after success. Used by the list and the inline offers.
async function installComponent(name, slot, done, folder) {
  const [el, bar] = libProgress();
  slot.replaceChildren(el);
  try {
    const r = await libJob(await libPost('component', folder ? { op: 'install', group: name, folder } : { op: 'install', group: name }), bar);
    if (r.cancelled) { slot.replaceChildren(h('p', { class: 'muted' }, lt('cancelledDl'))); return; }
    slot.replaceChildren(h('p', {}, lt('installed') + (r.restart ? ' · ' + lt('restartNeeded') : '')));
    LIB.status = await libGet('status');
    if (done) done(r);
  } catch (e) { slot.replaceChildren(); throw e; }
}

// The offer shown where a missing component is needed, such as "Install password protection (4 MiB)".
function componentOffer(name, label, done) {
  const info = componentInfo(name);
  if (!info || info.installed) return '';
  if (!info.supported) return h('p', { class: 'muted' }, lt('unsupported', { p: info.platform || '?' }));
  const slot = h('div', {});
  slot.append(libBtn(lt(label, { size: libSize(info.download_size) }), () => installComponent(name, slot, done), 'primary'));
  return slot;
}

function renderComponents() {
  const list = (LIB.status?.components || []).map(c => {
    const slot = h('div', {});
    const licenses = Object.entries(c.packages).map(([n, p]) => `${n} ${p.version} (${p.license})`)
      .concat(c.model?.name ? [`${c.model.name} (${c.model.license})`] : []).join('; ');
    const actions = !c.supported ? h('p', { class: 'muted' }, lt('unsupported', { p: c.platform || '?' })) : h('div', { class: 'field-row wrap' },
      c.installed ? '' : libBtn(lt('install') + ` (${libSize(c.download_size)})`, () => installComponent(c.group, slot, refreshComponents), 'primary'),
      c.installed ? '' : libBtn(lt('installFrom'), async () => {
        const r = await api('/api/pick-folder', { title: 'Tablerond' });
        if (r.path) await installComponent(c.group, slot, refreshComponents, r.path);
      }),
      c.rollback ? libBtn(lt('rollbackComp'), async () => { await libPost('component', { op: 'rollback', group: c.group }); toast(lt('restartNeeded')); }) : '',
      c.installed ? libBtn(lt('removeComp'), async () => { const r = await libPost('component', { op: 'remove', group: c.group }); toast(r.restart ? lt('restartNeeded') : lt('done')); refreshComponents(); }, 'ghost') : '');
    return h('div', { class: 'card lib-conn' }, h('strong', {}, lt(c.group)), ' ',
      h('span', { class: 'badge' }, c.installed ? lt('installed') : lt('notInstalled')),
      h('p', { class: 'muted' }, `${lt('size')}: ${libSize(c.download_size)} · ${lt('licenses')}: ${licenses}`), actions, slot);
  });
  return h('div', { class: 'lib-components' }, h('h3', {}, lt('components')), h('p', { class: 'muted' }, lt('compLead')), ...list);
}

// Redraws only the component list (after an install the result stays where the owner is looking).
async function refreshComponents(result) {
  LIB.status = await libGet('status');
  const old = document.querySelector('.lib-components');
  if (!old) return;
  const fresh = renderComponents();
  old.replaceWith(fresh);
  const group = result?.group;
  const card = group && [...fresh.querySelectorAll('.lib-conn')].find(c => c.firstChild.textContent === lt(group));
  if (card) card.append(h('p', {}, lt('installed') + (result.restart ? ' · ' + lt('restartNeeded') : '')));
}

// --- page ------------------------------------------------------------------------------------------------
async function renderLibrary() {
  const page = ++libPage, route = S.route;
  const side = h('div', { class: 'lib-side' }), body = h('div', { class: 'lib-body' });
  $('view').replaceChildren(h('div', { class: 'page lib-page' }, h('div', { class: 'lib-grid' }, side, body)));
  const current = () => page === libPage && S.route === route;
  try {
    const status = LIB.status = await libGet('status');
    if (!current()) return;
    renderLibrarySide(side, status);
    if (route.id) await renderLibraryChat(body, route.id, status);
    else await renderLibraryHome(body, status);
    libWatch();
  } catch (e) { libError(e); }
}

// While background jobs run, keep the job line and the counts current without redrawing open work.
function libWatch() {
  clearInterval(LIB.watch);
  LIB.watch = setInterval(async () => {
    if (S.route.kind !== 'library') { clearInterval(LIB.watch); return; }
    const status = await libGet('status').catch(() => null);
    if (!status) return;
    const before = Object.values(LIB.status?.jobs || {}).filter(j => j.state === 'running').length;
    const running = Object.values(status.jobs || {}).filter(j => j.state === 'running');
    LIB.status = status;
    const line = document.querySelector('.lib-jobs');
    if (line) line.textContent = running.map(j => libJobText(j.kind)).join(' · ');
    if (before && !running.length) {
      const side = document.querySelector('.lib-side');
      if (side) renderLibrarySide(side, status);
    }
  }, 1500);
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
  // Unassigned is already one of the lists above; the tree shows projects (or sources) only.
  libGet('tree', { view: LIB.view }).then(r => tree.replaceChildren(...r.nodes.filter(n => n.kind !== 'list').map(n => libNode(n))), libError);
}

function libNode(node, actions = null) {
  const item = h('li', { role: 'treeitem' });
  const key = node.node;
  const kids = h('ul', { role: 'group' });
  const load = async (offset = 0) => {
    const r = await libGet('tree', { view: LIB.view, node: key, offset });
    if (!offset) kids.replaceChildren();
    kids.append(...r.rows.map(n => libNode(n)));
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
  // Projects, folders and sources can be exported as a whole; projects and folders take new folders.
  const scope = { project: { projects: [node.id] }, folder: { folders: [node.id] }, connection: { connections: [node.id] } }[node.kind];
  const extra = h('span', { class: 'lib-node-actions' },
    scope ? h('button', { type: 'button', class: 'btn small ghost', title: lt('exportThis'), onclick: () => exportDialog(scope).catch(libError) }, '⤓') : '',
    node.kind === 'project' || node.kind === 'folder' ? h('button', { type: 'button', class: 'btn small ghost', title: lt('newFolder'), onclick: async () => {
      const name = await libAsk(lt('folderName')); if (!name) return;
      await libPost('organize', node.kind === 'project' ? { op: 'folder', name, project: node.id } : { op: 'folder', name, parent: node.id }).catch(libError);
      LIB.open.add(key); renderLibrary();
    } }, '+') : '', actions || '');
  item.append(h('div', { class: 'lib-row' }, toggle, label, count != null ? h('span', { class: 'badge' }, count) : '', extra), kids);
  if (expandable && LIB.open.has(key)) load().catch(libError);
  return item;
}

async function showSpecial(name) {
  if (S.route.id) { location.hash = '#/library'; await new Promise(r => setTimeout(r, 50)); }
  const body = document.querySelector('.lib-body'); if (!body) return;
  const r = await libGet('special', { name }).catch(libError); if (!r) return;
  const ids = r.rows.filter(n => n.kind === 'chat').map(n => n.id);
  const again = () => renderLibrary().then(() => showSpecial(name));
  const restore = id => libBtn(lt('restoreItem'), async () => { await libPost('organize', { op: 'restore', conversations: [id] }); again(); }, 'ghost');
  const tools = name !== 'trash' || !r.rows.length ? '' : h('div', { class: 'field-row' },
    libBtn(lt('restoreAll'), async () => { await libPost('organize', { op: 'restore', conversations: ids }); again(); }),
    libBtn(lt('emptyTrash'), async () => {
      if (!await libConfirm(lt('emptyAsk', { n: r.total ?? ids.length }), lt('emptyTrash'))) return;
      await libPost('organize', { op: 'empty-trash' }); again();
    }, 'ghost'));
  body.replaceChildren(h('h2', {}, lt(name)), tools,
    r.rows.length ? h('ul', { class: 'lib-tree' }, r.rows.map(n => libNode(n, name === 'trash' && n.kind === 'chat' ? restore(n.id) : null)))
      : h('p', { class: 'muted' }, lt('empty')));
}

// Text with the matched ranges in <mark>, built from text nodes only.
function libMarked(text, spans) {
  const out = [];
  let at = 0;
  for (const [a, b] of [...spans].sort((x, y) => x[0] - y[0])) {
    if (a < at) continue;
    out.push(text.slice(at, a), h('mark', {}, text.slice(a, b)));
    at = b;
  }
  out.push(text.slice(at));
  return out;
}

async function renderLibraryHome(body, status) {
  let semantic = status.semantic;
  const query = h('input', { type: 'search', placeholder: lt('search'), 'aria-label': lt('search') });
  const mode = libSelect([['hybrid', lt('hybrid')], ['exact', lt('exact')], ['meaning', lt('meaning')]], semantic ? 'hybrid' : 'exact');
  const offer = h('div', {});
  const results = h('div', { class: 'lib-results' });
  const showOffer = () => offer.replaceChildren(!semantic && mode.value !== 'exact'
    ? h('div', {}, h('p', { class: 'muted' }, lt('meaningMissing')), componentOffer('semantic', 'needSemantic', r => { semantic = true; mode.value = 'hybrid'; showOffer(); refreshComponents(r); })) : '');
  mode.addEventListener('change', showOffer);
  const run = async () => {
    if (!query.value.trim()) return;
    const r = await libGet('search', { q: query.value, mode: mode.value });
    const hits = r.results.map(hit => h('a', { class: 'card lib-hit', href: '#/library/' + encodeURIComponent(hit.conversation),
      onclick: () => { LIB.focus = hit.message; } },
      h('strong', {}, hit.title || '—'), ' ', h('span', { class: 'badge' }, hit.origin),
      hit.kind === 'title' ? h('small', { class: 'muted' }, ' · ' + lt('titleOnly')) : h('p', {}, ...libMarked(hit.excerpt || '', hit.highlights || []))));
    const skipped = (r.coverage || []).filter(c => c.skipped).map(c => c.label);
    results.replaceChildren(...(r.notes || []).map(n => h('p', { class: 'muted' }, lt(n))),
      ...(hits.length ? hits : [h('p', { class: 'muted' }, lt('noHits'))]),
      ...(skipped.length ? [h('p', { class: 'muted' }, lt('notCovered') + ' ' + skipped.join(', '))] : []),
      hits.length ? libBtn(lt('exportResults'), () => exportDialog({ search: { query: query.value, mode: mode.value } })) : '');
  };
  query.addEventListener('keydown', e => { if (e.key === 'Enter') run().catch(libError); });
  const running = Object.values(status.jobs || {}).filter(j => j.state === 'running');
  const connections = status.connections.map(c => {
    const live = c.state === 'connected' && c.connector !== 'archive';
    return h('div', { class: 'card lib-conn' },
      h('strong', {}, c.label), ' ', h('span', { class: 'badge' }, c.connector), ' ', h('span', { class: 'badge' }, lt(c.state)),
      live && c.retention === 'index' ? h('label', { class: 'check lib-block' },
        h('input', { type: 'checkbox', checked: c.text_index, onchange: e => libPost('text-index', { connection: c.id, enabled: e.target.checked })
          .then(() => { if (e.target.checked) toast(lt('indexStarted')); }, libError) }),
        ' ', lt('textIndex')) : '',
      live ? h('div', { class: 'field-row wrap' },
        libBtn(lt('previewSync'), () => syncPreview(c.id)),
        libBtn(lt('refresh'), async () => { const r = await libJob(await libPost('refresh', { connection: c.id })); toast(`${lt('done')}: +${r.added} · ${r.updated}`); renderLibrary(); }),
        libBtn(lt('exportThis'), () => exportDialog({ connections: [c.id] })),
        libBtn(lt('disconnect'), async () => {
          if (!await libConfirm(lt('disconnectAsk', { name: c.label }), lt('disconnect'))) return;
          await libPost('disconnect', { connection: c.id }); renderLibrary();
        }, 'ghost'))
        : c.connector !== 'archive' ? h('div', { class: 'field-row' }, libBtn(lt('reconnect'), async () => {
          await libPost('reconnect', { connection: c.id }); await syncPreview(c.id);
        }, 'primary')) : '');
  });
  const extras = [];
  if (status.suggestions) extras.push(await projectSuggestions());
  if (status.review) extras.push(await linkReview());
  body.replaceChildren(h('h2', {}, lt('library')), h('p', { class: 'muted' }, lt('lead')),
    h('div', { class: 'field-row lib-search' }, query, mode, libBtn(lt('find'), run, 'primary')), offer,
    h('p', { class: 'muted lib-jobs' }, running.map(j => libJobText(j.kind)).join(' · ')),
    results, ...extras,
    h('h3', {}, lt('connections')), h('div', { class: 'lib-connections' }, connections),
    h('div', { class: 'field-row wrap' }, libBtn(lt('connect'), connectDialog, 'primary'), libBtn(lt('restore'), () => restoreDialog()),
      status.connections.length ? libBtn(lt('exportAll'), () => exportDialog({ library: true })) : '',
      libBtn(lt('indexNow'), async () => { await libPost('index', {}); toast(lt('indexStarted')); })),
    renderComponents());
  showOffer();
}

async function projectSuggestions() {
  const [{ suggestions }, roots] = await Promise.all([libGet('suggestions'), libGet('tree', { view: 'project' })]);
  const names = Object.fromEntries(roots.nodes.filter(n => n.kind === 'project').map(n => [n.id, n.title]));
  return h('div', {}, h('h3', {}, lt('suggestions')), ...suggestions.map(s => h('div', { class: 'card lib-conn' },
    h('p', {}, lt('sameProject', { a: names[s.project] || s.project, b: names[s.candidate] || s.candidate, why: s.reason })),
    h('div', { class: 'field-row' },
      libBtn(lt('accept'), async () => { await libPost('projects', { op: 'decide', id: s.id, accept: true }); renderLibrary(); }, 'primary'),
      libBtn(lt('decline'), async () => { await libPost('projects', { op: 'decide', id: s.id, accept: false }); renderLibrary(); }, 'ghost')))));
}

async function linkReview() {
  const { queue } = await libGet('review');
  return h('div', {}, h('h3', {}, lt('reviewLinks')), ...queue.slice(0, 20).map(e => h('div', { class: 'card lib-conn' },
    h('strong', {}, e.type), e.rationale ? h('p', {}, e.rationale) : '',
    ...e.evidence.slice(0, 3).map(ev => h('blockquote', {}, ev.quote || '')),
    h('div', { class: 'field-row' },
      ...[['accept', 'accept', 'primary'], ['reject', 'decline', 'ghost'], ['defer', 'later', 'ghost']].map(([action, label, cls]) =>
        libBtn(lt(label), async () => { await libPost('review', { edge: e.id, action }); renderLibrary(); }, cls))))));
}

function connectDialog() {
  const connector = libSelect([['tablerond', 'Tablerond'], ['codex', 'Codex'], ['claude', 'Claude Code'], ['gemini_cli', 'Gemini CLI'],
    ['gemini_apps', 'Gemini Apps (Takeout)'], ['antigravity', 'Antigravity']], 'tablerond');
  const [path, pathRow] = pathInput(lt('path'));
  const pathLabel = h('label', {}, lt('path'));
  const profile = libSelect([['cli', 'CLI'], ['app', 'App'], ['ide', 'IDE']], 'cli');
  const profileField = libField(lt('profile'), profile);
  const retention = libSelect([['index', lt('index')], ['snapshot', lt('snapshot')], ['mirror', lt('mirror')]], 'index');
  const sync = () => {
    profileField.hidden = connector.value !== 'antigravity';
    pathLabel.textContent = connector.value === 'gemini_apps' ? lt('takeoutPath') : lt('path');
    path.placeholder = pathLabel.textContent;
  };
  connector.addEventListener('change', sync);
  const dialog = libDialog(lt('connect'), libField(lt('connector'), connector), h('div', { class: 'field' }, pathLabel, pathRow),
    profileField, libField(lt('retention'), retention),
    libBtn(lt('previewSync'), async () => {
      if (connector.value === 'gemini_apps' && !path.value.trim()) { toast(lt('needPath')); return; }
      const body = { connector: connector.value, retention: retention.value, label: connector.selectedOptions[0].textContent };
      if (path.value.trim()) body.path = path.value.trim();
      if (connector.value === 'antigravity') body.profile = profile.value;
      const r = await libPost('connect', body);
      dialog.close(); await syncPreview(r.connection);
    }, 'primary'));
  sync();
}

async function syncPreview(connection) {
  const plan = await libPost('preview', { connection });
  const boxes = plan.projects.map(p => { const [box, label] = libCheck(`${p.name || p.native_id} (${p.chats ?? 0} ${lt('chatsWord')})`, !!p.selected); box.value = p.native_id; return [box, label]; });
  const [all, allLabel] = libCheck(lt('all'), !plan.projects.length);
  const counts = Object.entries(plan.counts).map(([k, v]) => `${lt(k)}: ${v}`).join(' · ');
  const problems = plan.problems.length ? h('details', {}, h('summary', {}, `${lt('problems')}: ${plan.problems.length}`),
    h('ul', {}, plan.problems.slice(0, 50).map(p => h('li', {}, typeof p === 'string' ? p
      : [p.item || p.path || p.kind, p.reason || p.problem || p.message].filter(Boolean).join(': '))))) : '';
  const dialog = libDialog(lt('previewSync'), h('p', {}, counts), problems,
    h('div', { class: 'lib-checks' }, boxes.map(b => b[1])), allLabel,
    libBtn(lt('apply'), async () => {
      const projects = all.checked ? 'all' : boxes.filter(b => b[0].checked).map(b => b[0].value);
      const report = await libJob(await libPost('apply', { token: plan.token, projects }));
      dialog.close(); toast(`${lt('done')}: +${report.added} · ${report.updated}`); renderLibrary();
    }, 'primary'));
}

// --- one conversation -----------------------------------------------------------------------------------
function libMessage(m) {
  const tool = (m.kind || '').startsWith('tool');
  const text = tool ? h('details', {}, h('summary', {}, lt('toolOutput')), h('pre', {}, m.text || '')) : mdEl(m.text || '', 'md lib-text');
  return h('div', { class: 'lib-msg' + (m.superseded ? ' old' : ''), id: 'lm-' + (m.id ?? m.seq) },
    h('div', { class: 'lib-who' }, (m.author || m.role || '?') + (m.t ? ' · ' + libDate(m.t) : '')), text);
}

function libDetails(d, revisions, id, list) {
  const row = (k, v) => v ? h('div', {}, h('strong', {}, lt(k) + ': '), v) : '';
  const rel = (d.relations || []).map(r => h('li', {}, h('a', { href: '#/library/' + encodeURIComponent(r.other) }, r.other_title || r.other), ` · ${r.kind}`));
  return h('details', { class: 'lib-details' }, h('summary', {}, lt('details')),
    row('project', d.project ? d.project.name : lt('noProject')),
    row('roots', (d.roots || []).map(r => r.path).join(', ')),
    row('sourceWord', d.source ? `${d.source.connection} · ${lt(d.source.connection_state)}` : ''),
    row('created', libDate(d.created)), row('lastActivity', libDate(d.last_activity)),
    row('model', d.model), row('branchWord', d.branch), row('lastRefresh', d.last_refresh ? libDate(d.last_refresh) : ''),
    revisions.length > 1 ? h('div', {}, h('strong', {}, lt('versions') + ': '),
      h('ol', {}, revisions.map((v, i) => h('li', {}, h('button', { type: 'button', class: 'btn small ghost', onclick: async () => {
        // Show that version in place of the message list; the current one is the default view.
        const r = await libGet('chat', { id, revision: v.revision }).catch(libError);
        if (r) list.replaceChildren(h('p', { class: 'muted' }, lt('version', { n: v.revision })), ...r.messages.map(libMessage));
      } }, `${lt('version', { n: v.revision })} · ${libDate(v.created)}${i === revisions.length - 1 ? ' · ' + lt('current') : ''}`))))) : '',
    rel.length ? h('div', {}, h('strong', {}, lt('related') + ':'), h('ul', {}, rel)) : '');
}

async function moveDialog(id, d) {
  const roots = (await libGet('tree', { view: 'project' })).nodes.filter(n => n.kind === 'project');
  const project = libSelect([['', lt('unassigned')], ...roots.map(p => [p.id, p.title])], d.project?.id || '');
  const folder = libSelect([['', lt('noFolder')]], '');
  const loadFolders = async () => {
    folder.replaceChildren(h('option', { value: '' }, lt('noFolder')));
    if (!project.value) return;
    const r = await libGet('tree', { view: 'project', node: 'project:' + project.value });
    r.rows.filter(n => n.kind === 'folder').forEach(f => folder.append(h('option', { value: f.id }, f.title)));
  };
  project.addEventListener('change', () => loadFolders().catch(libError));
  await loadFolders();
  const dialog = libDialog(lt('move'), libField(lt('project'), project), libField(lt('folder'), folder),
    libBtn(lt('moveTo'), async () => {
      await libPost('organize', { op: 'move', items: [['conversation', id]], project: project.value || null, folder: folder.value || null });
      dialog.close(); libUndo(lt('done')); renderLibrary();
    }, 'primary'));
}

async function renderLibraryChat(body, id) {
  LIB.selected = id;
  const focus = LIB.focus; LIB.focus = null;
  const r = await libGet('chat', focus ? { id, view: LIB.view, message: focus } : { id, view: LIB.view });
  const d = r.details || {};
  const list = h('div', { class: 'lib-messages' });
  list.append(...r.messages.map(libMessage));
  let first = r.offset || 0, last = first + r.messages.length;
  const earlier = first > 0 ? libBtn(lt('showEarlier'), async () => {
    const from = Math.max(0, first - 200);
    const prev = await libGet('chat', { id, offset: from });
    list.prepend(...prev.messages.slice(0, first - from).map(libMessage)); first = from;
    if (!first) earlier.remove();
  }, 'ghost') : '';
  const more = r.total > last ? libBtn(lt('more'), async () => {
    const next = await libGet('chat', { id, offset: last }); list.append(...next.messages.map(libMessage)); last += next.messages.length;
    if (last >= next.total) more.remove();
  }, 'ghost') : '';
  const projects = S.tree?.projects || [];
  const flag = (name, value) => libPost('organize', { op: 'flag', kind: 'conversation', ids: [id], flag: name, value }).then(() => renderLibrary());
  const actions = h('div', { class: 'field-row wrap' },
    libBtn(lt('rename'), async () => { const name = await libAsk(lt('rename'), d.title || ''); if (name != null) { await libPost('organize', { op: 'rename', kind: 'conversation', id, name: name || null }); renderLibrary(); } }),
    libBtn(d.pinned ? lt('unpin') : lt('pin'), () => flag('pinned', !d.pinned)),
    libBtn(d.archived ? lt('unarchive') : lt('archive'), () => flag('archived', !d.archived)),
    libBtn(lt('move'), () => moveDialog(id, d)),
    d.retention === 'index' ? libBtn(lt('keepCopy'), async () => { await libPost('copy', { op: 'keep', id, mode: 'snapshot' }); renderLibrary(); }) : '',
    d.retention !== 'mirror' ? libBtn(lt('keepMirror'), async () => { await libPost('copy', { op: 'keep', id, mode: 'mirror' }); renderLibrary(); }) : '',
    d.retention !== 'index' ? libBtn(lt('copyFiles'), async () => {
      const rep = await libPost('copy', { op: 'files', id });
      toast(`${lt('done')}: ${rep.copied.length}` + (rep.failed.length ? ' · ' + lt('copyFailed', { names: rep.failed.map(f => f.name || f).join(', ') }) : ''), 8000);
    }) : '',
    libBtn(lt('export'), () => exportDialog({ conversations: [id] })),
    libBtn(lt('continueHere'), () => continueDialog({ conversations: [id] }, projects)),
    libBtn(lt('openIn'), () => openInDialog([id])),
    libBtn(lt('hide'), async () => { await libPost('organize', { op: 'trash', conversations: [id] }); location.hash = '#/library'; libUndo(lt('trashed')); }, 'ghost'),
    d.source ? libBtn(lt('forget'), async () => {
      if (!await libConfirm(lt('forgetAsk'), lt('forget'))) return;
      await libPost('organize', { op: 'hide', id }); location.hash = '#/library';
    }, 'ghost') : '');
  body.replaceChildren(h('h2', {}, d.title || '—'), h('p', { class: 'muted' }, [d.origin, lt(d.availability), lt(d.retention)].filter(Boolean).join(' · ')),
    actions, libDetails(d, r.revisions || [], id, list), r.problem ? h('p', { class: 'error' }, lt('unreadable') + '. ' + lt(r.problem)) : '',
    h('h3', {}, `${lt('messages')} (${r.total})`), earlier, list, more);
  const target = focus && document.getElementById('lm-' + focus);
  if (target) { target.classList.add('focus'); target.scrollIntoView({ block: 'center' }); }
}

// --- export, restore ------------------------------------------------------------------------------------
async function exportDialog(scope) {
  const status = LIB.status || await libGet('status');
  const format = libSelect([['html', lt('html')], ['markdown', lt('markdown')], ['json', lt('json')], ['archive', lt('portable')]], 'html');
  const preset = libSelect([['private', lt('private')], ['sharing', lt('sharing')], ['handoff', lt('handoff')]], 'private');
  const switches = ['withArchived', 'withAgents', 'withAncestors', 'withDescendants', 'withFiles', 'withKnowledge'].map(k => libCheck(lt(k), k === 'withAgents'));
  const [folder, folderRow] = pathInput(lt('folder'));
  folder.value = localStorage.getItem('tablerond.libraryExportFolder') || '';  // the last folder used, a convenience only
  const password = h('input', { type: 'password', autocomplete: 'new-password', disabled: !status.encryption });
  const passwordField = libField(lt('password'), password);
  const encryption = h('div', {});
  if (!status.encryption) encryption.append(componentOffer('encryption', 'needEncryption', () => { password.disabled = false; encryption.replaceChildren(); }));
  const showPassword = () => { passwordField.hidden = encryption.hidden = format.value !== 'archive'; };
  format.addEventListener('change', showPassword);
  const summary = h('p', { class: 'muted' });
  let selection = null;
  const review = async () => {
    const [archived, agents, ancestors, descendants] = switches.map(s => s[0].checked);
    selection = await libPost('select', { scope, archived, agents, ancestors, descendants });
    summary.textContent = lt('willExport', { n: selection.counts.conversations }) + (selection.counts.skipped ? ` · ${lt('skipped')}: ${selection.counts.skipped}` : '');
  };
  switches.slice(0, 4).forEach(s => s[0].addEventListener('change', () => review().catch(libError)));
  libDialog(lt('export'), libField(lt('format'), format), libField(lt('preset'), preset),
    h('p', { class: 'muted' }, lt('noAnonymize')), h('div', { class: 'lib-checks' }, switches.map(s => s[1])),
    libField(lt('folder'), folderRow), passwordField, encryption, summary,
    libBtn(lt('save'), async () => {
      if (!folder.value.trim()) { toast(lt('noFolderChosen')); return; }
      if (!selection) await review();
      const [, , , , files, knowledge] = switches.map(s => s[0].checked);
      const body = { selection: selection.token, digest: selection.digest, format: format.value, folder: folder.value.trim(),
                     preset: preset.value, files, knowledge };
      if (password.value && format.value === 'archive') body.password = password.value;
      summary.textContent = lt('exporting');
      localStorage.setItem('tablerond.libraryExportFolder', folder.value.trim());
      const receipt = await libJob(await libPost('export', body));
      password.value = ''; selection = null;
      const file = receipt.files ? receipt.files[0] : receipt;
      summary.textContent = `${lt('saved')}: ${file.path} · ${libSize(file.bytes)} · SHA-256 ${file.sha256 || ''}`;
    }, 'primary'));
  showPassword();
  review().catch(libError);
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
      if (p.protected) { out.replaceChildren(h('p', { class: 'error' }, lt('protectedArchive'))); password.focus(); return; }
      const local = (await libGet('tree', { view: 'project' })).nodes.filter(n => n.kind === 'project');
      const maps = (p.tree?.projects || []).map(ap => [ap, libSelect([['', lt('asNew')], ...local.map(l => [l.id, l.title])],
        (local.find(l => l.title === ap.name) || {}).id || '')]);
      const choices = p.conflicts.map(c => [c, libSelect([['keep_local', lt('keepLocal')], ['keep_both', lt('keepBoth')], ['add_revision', lt('addRevision')]], 'keep_local')]);
      out.replaceChildren(h('p', {}, Object.entries(p.counts || {}).filter(([, v]) => v).map(([k, v]) => `${lt('count_' + k)}: ${v}`).join(' · ')),
        p.already_restored ? h('p', { class: 'muted' }, lt('repeated')) : '',
        ...maps.map(([ap, sel]) => libField(`${lt('mapTo')}: ${ap.name}`, sel)),
        choices.length ? h('h3', {}, lt('conflicts')) : '', ...choices.map(([c, sel]) => libField(c.title || c.id, sel)),
        libBtn(lt('restoreNow'), async () => {
          const conflicts = Object.fromEntries(choices.map(([c, sel]) => [c.id, sel.value]));
          const projects = Object.fromEntries(maps.filter(([, sel]) => sel.value).map(([ap, sel]) => [ap.id, sel.value]));
          const r = await libPost('restore', { stage: p.stage, conflicts, projects });
          out.replaceChildren(h('p', {}, r.repeated ? lt('repeated') : `${lt('done')}: +${r.added} · ${lt('versions')} ${r.revised || 0} · ${lt('skipped')} ${r.skipped || 0}`),
            r.repeated ? '' : libBtn(lt('rollback'), async () => { const b = await libPost('rollback', { restore: r.restore }); toast(`${lt('done')}: −${b.removed}`); renderLibrary(); }, 'ghost'));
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
  // Participants as in a new chat: the installed ones, the first two checked.
  const order = ((S.meta && S.meta.order) || ['claude', 'codex']).filter(a => !S.meta || found(a));
  const members = order.map((a, i) => { const [box, label] = libCheck(who(a), i < 2); box.value = a; return [box, label]; });
  const out = h('div', {});
  libDialog(lt('continueHere'), libField(lt('next'), next), libField(lt('project'), project),
    libField(lt('participants'), h('div', { class: 'lib-checks' }, members.map(m => m[1]))),
    h('p', { class: 'muted' }, lt('noSend')), out,
    libBtn(lt('build'), async () => {
      const p = await buildPacket(scope, next.value);
      out.replaceChildren(packetSummary(p), p.size.too_large ? '' : libBtn(lt('create'), async () => {
        const chosen = members.filter(m => m[0].checked).map(m => m[0].value);
        if (!chosen.length) { toast(lt('pickParticipants')); return; }
        const r = await libPost('continue', { packet: p.token, digest: p.digest, project: project.value, members: chosen });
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
