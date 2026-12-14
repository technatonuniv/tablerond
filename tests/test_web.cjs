/* Offline tests for the actual client scripts. No browser profile, server, models or npm packages. */
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const crypto = require('node:crypto');

function fixture() {
  const calls = [], handlers = {}, saved = {};
  const key = crypto.randomBytes(32).toString('base64url');
  const sign = message => crypto.createHmac('sha256', key).update(message).digest('hex');
  const location = {hash: '#key=' + key};
  const textarea = {value: 'test', focus() {}, isConnected: true};
  const storage = () => Object.create({
    getItem(k) { return this[k] || null; },
    setItem(k, v) { this[k] = v; },
    removeItem(k) { delete this[k]; },
  });
  const sandbox = vm.createContext({
    crypto: crypto.webcrypto, TextEncoder, setTimeout, clearTimeout, queueMicrotask,
    localStorage: storage(), sessionStorage: storage(), location,
    history: {replaceState() { location.hash = ''; }},
    addEventListener(name, fn) { handlers[name] = fn; },
    document: { getElementById(id) { return id === 'msg' ? textarea : {}; } },
    serverOK: true, rejectSave: false,
    fetch: async (url, opts) => {
      assert.equal(opts.mode, 'same-origin');
      assert.equal(opts.redirect, 'error');
      if (url.startsWith('/api/hello?')) {
        const challenge = url.split('=')[1];
        return {ok: true, json: async () => ({demo: false,
          proof: sandbox.serverOK ? sign('instance:' + challenge + ':0') : 'wrong'})};
      }
      assert.equal(opts.headers['X-Tablerond-Key'], sign('private-api'));
      assert.ok(!url.includes(key));
      const body = opts.body && JSON.parse(opts.body);
      calls.push({url, body});
      if (url === '/api/drafts' && body) {
        if (sandbox.rejectSave) throw Error('temporary error');
        if (body.text) saved[body.key] = body.text;
        else delete saved[body.key];
      }
      return {ok: true, json: async () => url === '/api/drafts' && !body ? {...saved} : {saved: true}};
    }
  });
  const run = script => vm.runInContext(script, sandbox);
  for (const name of ['i18n.js', 'session.js', 'app.js', 'features.js', 'providers.js', 'guide.js']) {
    run(fs.readFileSync(path.join(__dirname, '../web', name), 'utf8'));
  }
  for (const id of ['en', 'ru']) {
    sandbox.pack = JSON.parse(fs.readFileSync(path.join(__dirname, '../web/locales', id + '.json'), 'utf8'));
    run("I18N['" + id + "']=pack.ui; SYS_KEYS['" + id + "']=pack.text");
  }
  assert.equal(location.hash, '');
  assert.equal(sandbox.sessionStorage.getItem('tablerond.key'), key);
  run('const noop=()=>{}; closeDrawers=renderChatShell=renderComposerAttach=renderBar=renderTree=renderPanel=poll=autosize=toast=noop;');
  return {calls, run, saved, sandbox, textarea, handlers};
}

async function testDrafts() {
  const {run, saved, sandbox, calls, handlers} = fixture();
  const original = 'tablerond.draft.aaaaaaaaaa/one';
  sandbox.localStorage.setItem(original, JSON.stringify('old text'));
  sandbox.rejectSave = true;
  await run('loadDrafts()');
  assert.ok(sandbox.localStorage.getItem(original));
  sandbox.rejectSave = false;
  await run('loadDrafts()');
  assert.equal(sandbox.localStorage.getItem(original), null);
  assert.equal(saved['aaaaaaaaaa/one'], 'old text');
  await run("setDraft('aaaaaaaaaa/one','new text'); flushDraft('aaaaaaaaaa/one')");
  assert.equal(saved['aaaaaaaaaa/one'], 'new text');
  assert.ok(!JSON.stringify(sandbox.localStorage).includes('new text'));
  await run("setDraft('aaaaaaaaaa/one','')");
  assert.equal(saved['aaaaaaaaaa/one'], undefined);
  run("setDraft('aaaaaaaaaa/one','last edit')");
  sandbox.document.hidden = true;
  handlers.visibilitychange();
  await run("draftWrites.get('aaaaaaaaaa/one')");
  assert.equal(saved['aaaaaaaaaa/one'], 'last edit');
  const count = calls.length;
  sandbox.serverOK = false;
  await assert.rejects(run("api('/api/drafts', {key:'new',text:'private'})"), /locked/);
  await assert.rejects(run("api('/api/search?q=synthetic')"), /locked/);
  await assert.rejects(run("request('/api/export?fmt=html')"), /locked/);
  await assert.rejects(run("request('/api/file?f=sample')"), /locked/);
  await assert.rejects(run("api('http://127.0.0.1:1/api/test')"), /locked/);
  assert.equal(calls.length, count);
}

async function testRouting() {
  const {calls, run, textarea} = fixture();
  run("location.hash='#/c/aaaaaaaaaa/one'; onRoute(); pendingFor(S.route.key).push({kind:'text',name:'A',content:'A'});");
  run("location.hash='#/c/bbbbbbbbbb/two'; onRoute();");
  await run('sendMessage()');
  assert.deepEqual(calls.find(c => c.url.endsWith('/say')).body,
    {chat: 'bbbbbbbbbb/two', text: 'test', attachments: []});
  assert.equal(run("pendingFor('aaaaaaaaaa/one').length"), 1);
  assert.equal(run("pendingFor(newKey('aaaaaaaaaa')).length"), 0);
  run("pendingFor(newKey('aaaaaaaaaa')).push({kind:'file',path:'x',project:'aaaaaaaaaa'});");
  assert.equal(run("pendingFor(newKey('bbbbbbbbbb')).length"), 0);

  // The actual FileReader callback belongs to the project selected when the file dialog opened.
  run("let doneRead; readFile = () => new Promise(resolve => {doneRead=resolve});" +
    "h = () => ({files:[{}],addEventListener(_,fn){this.select=fn}}); icon=noop;" +
    "const latePicker=attachBar('chat', noop).input; const pending=latePicker.select();" +
    "location.hash='#/c/aaaaaaaaaa/one'; onRoute(); doneRead({kind:'text',name:'late'});");
  await run('pending');
  assert.equal(run("pendingFor('bbbbbbbbbb/two')[0].name"), 'late');
  assert.equal(run("pendingFor('aaaaaaaaaa/one').length"), 1);
  textarea.value = 'first';
  run("const pendingSend = sendMessage(); location.hash='#/c/bbbbbbbbbb/two'; onRoute();");
  await run('pendingSend');
  assert.equal(run("pendingFor('aaaaaaaaaa/one').length"), 0);
  assert.equal(run("pendingFor('bbbbbbbbbb/two').length"), 1);
}

function testLanguages() {
  const {run, sandbox} = fixture();
  const catalogs = {};
  for (const file of fs.readdirSync(path.join(__dirname, '../web/locales'))) {
    const code = file.replace('.json', '');
    catalogs[code] = JSON.parse(fs.readFileSync(path.join(__dirname, '../web/locales', file), 'utf8'));
  }
  sandbox.packs = catalogs;
  run("S.meta={languages:packs,decisions:Object.values(packs).map(d=>d.marks.decision)}");
  for (const [id, data] of Object.entries(catalogs)) {
    sandbox.tag = id;
    assert.equal(run("preferredLanguage(tag)"), id);
    assert.deepEqual(Object.keys(data.ui).sort(), Object.keys(catalogs.en.ui).sort());
    assert.equal(run("decisionPattern().exec(packs[tag].marks.decision + '：example')[1]"), 'example');
  }
  assert.equal(run("preferredLanguage('zh-TW')"), 'zh-Hant');
  assert.equal(run("preferredLanguage('zh-CN')"), 'zh-Hans');
  assert.equal(run("preferredLanguage('iw-IL')"), 'he');
  assert.equal(run("preferredLanguage('fr-CA')"), 'fr');
  assert.equal(run("preferredLanguage('__proto__')"), 'en');
}

async function testApiConsent() {
  const {run, calls, sandbox} = fixture();
  const id = 'api-123456789012345678';
  const chat = 'aaaaaaaaaa/one';
  assert.equal(run("usdText(0.00035)"), '0.00035');
  assert.equal(run("usdText(0.2)"), '0.20');
  sandbox.id = id;
  sandbox.chat = chat;
  run("S.route={kind:'chat',key:chat}; S.chat={api_pending:[id]}; S.meta={providers:{glm:{name:'GLM'}}, agents:{[id]:{provider:'glm',api:true,model:'fixture',found:true}}}");
  assert.match(run("apiNotice([id+'~2'])"), /GLM · fixture/);
  run("S.route.pid='aaaaaaaaaa'; S.meta.api_access={aaaaaaaaaa:{[id]:{level:'free',revision:'one'}}}");
  assert.equal(run("JSON.stringify(apiConsent([id]))"), '{}');
  run("S.meta.api_access.aaaaaaaaaa[id].level='ask'");
  assert.equal(run("JSON.stringify(apiConsent([id]))"), '{}');
  run("S.route.pid='bbbbbbbbbb'");
  assert.equal(run("apiConsent([id])[id]"), 'default');
  sandbox.confirm = () => false;
  assert.equal(await run("act('resume')"), false);
  assert.equal(calls.length, 0);
  sandbox.confirm = () => true;
  assert.equal(await run("act('resume')"), true);
  assert.deepEqual(calls, [{url:'/api/chat/allow-api',body:{chat,ids:[id],consent:{[id]:"default"}}}, {url:'/api/chat/resume',body:{chat}}]);
  run("S.chat.api_pending=[id]; S.meta.agents[id].found=false");
  assert.equal(await run("act('summary')"), false);
  assert.equal(calls.length, 2);
  assert.deepEqual(run("Object.keys(I18N.en).filter(k=>k.startsWith('api')&&!I18N.ru[k]).join(',')"), '');
}

(async () => {
  testLanguages();
  const {run, sandbox} = fixture();
  assert.equal(run("withProgram('gemini --output-format json', '/some folder/gemini')"), '"/some folder/gemini" --output-format json');
  assert.equal(run("withProgram('\\\"old file\\\" --resume', '/other/tool')"), '"/other/tool" --resume');
  run("S.meta={demo:false,agents:{codex:{found:false},other:{custom:true},cloud:{api:true},old:{custom:true,needs_stdin:true}}}");
  for (const id of ['codex', 'codex~2', 'other']) assert.equal(run("canChooseCli('" + id + "')"), true);
  for (const id of ['cloud', 'missing', 'old']) assert.equal(run("canChooseCli('" + id + "')"), false);
  assert.equal(run("S.meta.demo=true; canChooseCli('codex')"), false);
  run("S.meta={defaults:{agents:{claude:{model:'opus',effort:'high'}}}}; S.newForm.seatChoices={'claude~2':{model:'sonnet'}}");
  assert.equal(run("Object.values(seatAgents(['claude','claude~2'])).map(s=>s.model).join()"),'opus,sonnet');
  sandbox.choices = {models:['opus','sonnet','haiku'].map(id=>({id}))};
  assert.equal(run("Array.from(modelOptions(choices,'opus').keys()).join()"),',opus,sonnet,haiku');
  assert.equal(run("Array.from(modelOptions(choices,'private-1').keys()).join()"),',opus,sonnet,haiku,private-1');
  assert.equal(run("modelPatch({models:[{id:'m',efforts:['low']}]},{effort:'high'},'m').effort"),'');
  assert.equal(run("modelPatch({models:[{id:'m',efforts:['high']}]},{effort:'high'},'m').effort"),undefined);
  sandbox.sample = '`<one>` ' + String.fromCharCode(0) + '0' + String.fromCharCode(0) + ' **two**';
  assert.equal(run("inline(sample)"), '<code>&lt;one&gt;</code> �0� <strong>two</strong>');
  await testApiConsent();
  await testDrafts();
  await testRouting();
  console.log('PASS: Markdown, 18 locales, API consent, request proofs, stale server, draft migration and isolation, delayed attachments and sends');
})().catch(error => { console.error(error); process.exitCode = 1; });
