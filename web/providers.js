/* API profile editor and participant cards. Credentials live only in the password field until submission. */
'use strict';

const apiInfo = seat => S.meta?.agents?.[baseOf(seat)]?.api ? S.meta.agents[baseOf(seat)] : null;
const apiLabel = p => [S.meta.providers[p.provider].name, p.resource, p.model].filter(Boolean).join(' · ');
const apiProfiles = members => [...new Set(members.map(baseOf))].map(apiInfo).filter(Boolean);
const currentProject = () => S.route.kind === 'chat' ? S.route.pid :
  S.route.kind === 'teams' ? S.teamProject || '' : S.newForm.project;
const apiRule = id => S.meta?.api_access?.[currentProject()]?.[baseOf(id)] ||
  { level: 'chat', attachments: false, git: false, revision: 'default' };
const apiScope = r => [t('apiText'), r.attachments && t('apiFiles'), r.git && t('apiGit')].filter(Boolean).join(' · ');
const apiConsent = members => Object.fromEntries([...new Set(members.map(baseOf))].filter(id => apiInfo(id) && apiRule(id).level === 'chat')
  .map(id => [id, apiRule(id).revision]));
const apiNotice = members => t('apiShare') + '\n\n' + [...new Set(members.map(baseOf))].map(id =>
  apiLabel(apiInfo(id)) + '\n' + apiScope(apiRule(id))).join('\n\n');
const profileError = e => /^api[A-Z]/.test(e.message) ? t(e.message) : e.message;
const apiButton = (label, run, cls = '') => h('button', { type: 'button', class: 'btn small ' + cls, onclick: run }, t(label));

async function changeProfile(body) {
  const result = await api('/api/agents/api', body);
  S.meta = await api('/api/meta');
  if (S.route.kind === 'new') renderNew();
  renderPanel(true);
  poll(true);
  if (result.warnings?.length) { toast(t(result.warnings[0]), 15000); return false; }
  return true;
}

function editProfile(p) {
  const options = S.meta.providers;
  const provider = h('select', { disabled: !!p }, Object.entries(options).map(([id, e]) =>
    h('option', { value: id, selected: p?.provider === id }, e.name)));
  const input = (value, attrs) => h('input', { type: 'text', value, autocomplete: 'off', spellcheck: 'false', ...attrs });
  const field = (label, el) => h('label', {}, h('span', {}, t(label)), el);
  const name = input(p?.name, { maxlength: 40 });
  const model = input(p?.model, { required: true, maxlength: 150, disabled: !!p, placeholder: t('apiModelHint') });
  const resource = input(p?.resource, { maxlength: 63, disabled: !!p });
  const resourceField = field('apiResource', resource);
  const key = input('', { type: 'password', autocomplete: 'new-password', maxlength: 8192, minlength: 8,
    autocapitalize: 'off', placeholder: p?.found ? t('apiKeep') : '' });
  const secret = field('apiKey', key);
  const hint = h('div', { class: 'small muted' });
  const endpoint = h('div', { class: 'api-endpoint small' });
  const remember = h('input', { type: 'checkbox', checked: !!p?.remembered });
  const rememberRow = h('label', { class: 'toggle' }, remember, h('span', {}, t('apiRemember')));
  const explainKey = () => {
    const storeName = {dpapi: 'Windows DPAPI', keychain: 'Keychain', 'secret-service': 'Secret Service'}[S.meta.key_store];
    hint.textContent = t(S.meta.demo ? 'apiDemo' : options[provider.value].local ? 'apiLocal' :
      !storeName ? 'apiNoStore' : remember.checked ? 'apiProtected' : 'apiMemory', { store: storeName });
  };
  remember.addEventListener('change', explainKey);
  const count = (value, min, max) => input(value, { type: 'number', min, max, required: true });
  const daily = count(p?.daily ?? 20, 1, 10000), maximum = count(p?.max_output ?? 2048, 64, 65536);
  const price = value => input(+value ? value : '', { type: 'number', min: 0, max: 999999, step: '0.000001', placeholder: '—' });
  const incoming = price(p?.input_price), outgoing = price(p?.output_price), cap = price(p?.cap);
  const pricing = h('div', { class: 'api-prices' },
    h('div', { class: 'api-grid' }, field('apiIn', incoming), field('apiOut', outgoing), field('apiCap', cap)),
    h('div', { class: 'muted small' }, t('apiEstimate')));
  const error = h('div', { role: 'alert', class: 'error', hidden: true });
  const showError = text => { error.hidden = false; error.textContent = text; return false; };
  const displayAddress = () => {
    const url = options[provider.value].url;
    endpoint.textContent = url.replace('{resource}', resource.value.trim() || '{…}').replace('{model}', model.value.trim() || '{…}');
  };
  const select = () => {
    const e = options[provider.value];
    // Switching provider or region must never carry a key to another host.
    key.value = '';
    if (!p) { resource.value = model.value = name.value = incoming.value = outgoing.value = cap.value = ''; }
    name.placeholder = e.name.split(' · ')[0];
    resourceField.hidden = !e.resource;
    resource.required = !!e.resource;
    resourceField.firstChild.textContent = e.resource ? t('apiResource_' + e.resource) : '';
    model.placeholder = ({ azure: t('apiDeployment'), yandex: 'gpt://…/…', openrouter: 'provider/model',
      perplexity: 'provider/model', cloudflare: '@cf/…', fireworks: 'accounts/…/models/…' })[provider.value] || t('apiModelHint');
    resource.placeholder = e.resource === 'region' ? 'us-east-1' : '';
    secret.hidden = key.disabled = e.local || S.meta.demo;
    secret.firstChild.textContent = t(provider.value === 'gigachat' ? 'apiAccessToken' : 'apiKey');
    key.required = !key.disabled && !p?.found;
    rememberRow.hidden = key.disabled || (!S.meta.key_store && !p?.remembered);
    remember.checked = !key.disabled && !!p?.remembered;
    explainKey();
    pricing.hidden = e.local;
    error.hidden = true;
    displayAddress();
  };
  provider.addEventListener('change', select);
  resource.addEventListener('input', () => { key.value = ''; displayAddress(); });
  model.addEventListener('input', displayAddress);
  select();
  const advanced = h('details', { class: 'fold' }, h('summary', {}, t('apiExtra')),
    h('div', { class: 'stack' }, field('cliName', name),
      h('div', { class: 'api-grid' }, field('apiDaily', daily), field('apiMax', maximum)), pricing));
  const limits = h('div', { class: 'small muted' });
  const refreshLimits = () => { limits.textContent = t('apiDefaults', { daily: daily.value, max: maximum.value }); };
  daily.addEventListener('input', refreshLimits);
  maximum.addEventListener('input', refreshLimits);
  refreshLimits();
  const body = h('div', { class: 'api-editor' }, h('div', { class: 'api-grid' }, field('apiProvider', provider),
    resourceField, field('model', model)), endpoint, secret, rememberRow, hint,
    limits, advanced, error, guideButton('providers'));
  const save = async dlg => {
    const bad = [...body.querySelectorAll('input,select')].find(el => !el.checkValidity());
    if (bad) { if (advanced.contains(bad)) advanced.open = true; bad.reportValidity(); return false; }
    if (!key.disabled && (key.value && !/^[!-~]{8,8192}$/.test(key.value))) return showError(t('apiBadKey'));
    if (!model.value.trim()) return showError(t('apiModelHint'));
    const rate = el => (+el.value || 0).toFixed(6);
    if ((+cap.value || +incoming.value || +outgoing.value) && !(+incoming.value && +outgoing.value))
      return showError(t('apiRatesNeeded'));
    if (p?.remembered && !remember.checked && !confirm(t('apiUnsaved'))) return false;
    const button = dlg.querySelector('.dialog-actions .primary');
    button.disabled = true;
    try {
      const saving = changeProfile({ op: p ? 'edit' : 'add', id: p?.id, name: name.value.trim(), provider: provider.value,
        resource: resource.value.trim(), model: model.value.trim(), key: key.disabled ? '' : key.value.trim(),
        remember: !key.disabled && remember.checked, daily: +daily.value, max_output: +maximum.value, input_price: rate(incoming), output_price: rate(outgoing), cap: rate(cap) });
      if (await saving) toast(t('apiSaved'));
      key.value = '';
    } catch (e) { return showError(t('apiSaveFailed') + ' ' + profileError(e)); }
    finally { button.disabled = false; }
  };
  const dlg = modal(t(p ? 'apiEdit' : 'apiAdd'), body, [{ label: t('apiSave'), cls: 'primary', run: save }]);
  dlg.addEventListener('close', () => { key.value = ''; });
}

function apiCard(seat, p, head, usage, inChat) {
  const buttons = h('div', { class: 'field-row wrap' });
  const change = op => {
    if (op === 'remove' && !confirm(t('apiRemove', { name: apiLabel(p) }))) return;
    if (op === 'lock' && p.remembered && !confirm(t('apiForget'))) return;
    changeProfile({ op, id: p.id }).catch(e => fail(profileError(e)));
  };
  buttons.append(p.found ? iconBtn('edit', t('apiEdit'), () => editProfile(p), 'tool-control') :
    apiButton('apiUnlock', () => editProfile(p), 'primary'));
  if (!inChat) {
    if (p.found) buttons.append(apiButton('test', e => {
      if (p.local || S.meta.demo || confirm(t('apiTest', { name: apiLabel(p) }))) testAgent(p.id, e.currentTarget);
    }, 'ghost'));
    buttons.append(apiButton('removeCli', () => change('remove'), 'ghost danger'));
  } else if (p.found) {
    buttons.append(apiButton('askNow', () => act('ask', { agent: seat })), apiButton('summary', () => summarize(seat), 'ghost'));
  }
  if (p.found || p.remembered) {
    if (currentProject()) buttons.append(apiButton('access', () => editAccess(p), 'ghost'));
  }
  if ((p.found || p.remembered) && !p.local && !S.meta.demo) buttons.append(apiButton('apiLock', () => change('lock'), 'ghost'));
  const value = n => '$' + usdText(n);
  return h('section', { class: 'agent api-card ' + tone(seat) }, head, h('div', { class: 'muted small' }, apiLabel(p)),
    !p.found ? h('div', { class: 'notice warn' }, t(p.remembered ? 'apiRestoreFailed' : 'apiNeedKey')) :
      p.remembered ? h('span', { class: 'small muted' }, t('apiStored')) : null,
    currentProject() ? h('div', { class: 'small' }, t('level_' + apiRule(p.id).level) + ' · ' + apiScope(apiRule(p.id))) : null,
    h('div', { class: 'small' }, t('apiToday', { n: p.calls_today, max: p.daily })),
    !p.local && !S.meta.demo ? h('div', { class: 'small muted' }, +p.input_price ?
      t('apiCost', { sum: value(p.cost_today) + (+p.cap ? ' / ' + value(p.cap) : '') }) : t('apiNoPrice')) : null,
    usage?.used != null ? h('div', { class: 'small' }, t('apiTokens', { n: (usage.estimated ? '≈ ' : '') + usage.used })) : null,
    buttons);
}

async function allowApi() {
  const ids = S.chat?.api_pending, chat = S.route.key;
  if (!ids?.length) return true;
  if (ids.some(a => !found(a))) { toast(t('apiNeedKey')); return false; }
  if (!confirm(apiNotice(ids) + '\n\n' + t('apiConfirm'))) return false;
  await api('/api/chat/allow-api', { chat, ids, consent: apiConsent(ids) });
  if (chat !== S.route.key || !S.chat) return false;
  S.chat.api_pending = [];
  poll(true);
  return true;
}

// A profile is installation-wide. Sharing choices belong only to the project shown here.
function accessSummary(members) {
  const list = apiProfiles(members);
  if (!list.length) return null;
  return h('div', { class: 'share-box' }, h('strong', {}, t('sharing')),
    list.map(p => h('button', { type: 'button', class: 'share-line', onclick: () => editAccess(p) },
      h('span', {}, p.name, h('small', {}, apiScope(apiRule(p.id)))),
      h('span', { class: 'access-link' }, t('level_' + apiRule(p.id).level), icon('edit')))));
}

function editAccess(p) {
  const project = currentProject(), folder = S.tree.projects.find(x => x.id === project);
  if (!folder) return;
  const r = apiRule(p.id);
  let level = r.level, attachments = r.attachments, git = r.git;
  const error = h('div', { role: 'alert', class: 'error' });
  const body = h('div', { class: 'stack share-settings' },
    h('div', {}, h('strong', {}, apiLabel(p)), h('div', { class: 'small muted', dir: 'auto' }, folder.path)),
    h('fieldset', {}, h('legend', {}, t('accessWhen')), ['ask', 'chat', 'free'].map(v =>
      h('label', {}, h('input', { type: 'radio', name: 'access', checked: level === v, onchange: () => { level = v; } }),
        h('span', {}, h('b', {}, t('level_' + v)), h('small', {}, t('explain_' + v)))))),
    h('strong', {}, t('accessExtra')),
    toggle(t('accessFiles'), attachments, v => { attachments = v; }),
    toggle(t('accessGit'), git, v => { git = v; }),
    h('div', { class: 'small muted' }, t('accessCaution')),
    error, guideButton('sharing'));
  modal(t('access'), body, [{ label: t('accessSave'), cls: 'primary', run: async () => {
    try {
      if (project !== currentProject()) throw Error('apiProfileChanged');
      if (r.level === level && r.attachments === attachments && r.git === git) return;
      await api('/api/agents/access', { project, id: p.id, level, attachments, git, revision: r.revision });
      S.meta = await api('/api/meta');
      if (S.route.kind === 'new') renderNew();
      renderPanel(true);
      poll(true);
      toast(t('accessSaved'));
    } catch (e) { error.textContent = profileError(e); return false; }
  } }]);
}

function renderRequests(requests) {
  const host = $('requests');
  if (!host) return;
  host.hidden = !requests.length;
  host.replaceChildren(h('div', { class: 'strip-inner' }, requests.map(item =>
    h('div', { class: 'share-line' }, h('strong', {}, t('apiWaiting', { name: who(item.who) })),
      apiButton('apiPreview', () => reviewApi(item), 'primary')))));
}

async function reviewApi(item) {
  const chat = S.route.key;
  const run = action => api('/api/chat/review-api', { chat, token: item.token, action });
  try {
    const preview = await run('preview');
    if (chat !== S.route.key || item.who !== preview.who) return;
    const decide = async action => {
      if (chat !== S.route.key) return;
      try { await run(action); } catch (e) { fail(profileError(e)); }
      poll(true);
    };
    modal(t('apiPreview'), h('div', { class: 'stack' },
      h('strong', {}, apiLabel(apiInfo(item.who))), h('span', { class: 'muted small' }, t('apiReviewInfo')),
      h('pre', { class: 'review-patch', dir: 'auto', tabindex: 0 }, wsVisible(preview.prompt))),
    [{ label: t('apiDeny'), cls: 'ghost danger', run: () => decide('deny') },
      { label: t('apiOnce'), cls: 'primary', run: () => decide('approve') }]);
  } catch (e) { fail(profileError(e)); }
}
