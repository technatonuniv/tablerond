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
    crypto: crypto.webcrypto, TextEncoder, TextDecoder, Blob, isSecureContext:true, setTimeout, clearTimeout, queueMicrotask,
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
  for (const name of ['i18n.js', 'session.js', 'app.js', 'features.js', 'updates.js', 'teams.js', 'library.js', 'workspaces.js', 'team-controls.js', 'team-records.js', 'team-insights.js', 'team-governance.js', 'providers.js', 'guide.js']) {
    run(fs.readFileSync(path.join(__dirname, '../web', name), 'utf8'));
  }
  for (const id of ['en', 'ru', 'fr']) {
    sandbox.pack = JSON.parse(fs.readFileSync(path.join(__dirname, '../web/locales', id + '.json'), 'utf8'));
    run("I18N['" + id + "']=pack.ui; SYS_KEYS['" + id + "']=pack.text; " +
      "PACKS['" + id + "']={library:pack.library, team:pack.team, teamDemo:nest(pack.teamDemo)}");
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

async function testDelayedChatCreation() {
  const {run, sandbox} = fixture();
  sandbox.button = {disabled: false};
  sandbox.document.getElementById = () => sandbox.button;
  run("S.route={kind:'new',pid:'aaaaaaaaaa'}; S.meta={demo:true,agents:{cloud:{api:true,found:true}},defaults:{agents:{}}};" +
    "S.newForm={project:S.route.pid,draftProject:S.route.pid,topic:'first',members:['cloud','codex'],mode:'ask'};" +
    "let finish, submitted; api=(_,body)=>new Promise(resolve=>{submitted=body;finish=resolve});" +
    "const lateChat=startChat(); S.newForm.members.splice(0,2,'claude'); S.newForm.topic='second'; finish({chat:'created'});");
  await run('lateChat');
  assert.equal(run("submitted.members.join()"), 'cloud,codex');
  assert.equal(run("S.newForm.members.join()"), 'claude');
  assert.equal(run("S.newForm.topic"), 'second');
  assert.equal(run("button.disabled"), false);
  assert.equal(run("S.meta.defaults.mode"), undefined);
  run("const second=startChat(); S.newForm={...S.newForm}; finish({chat:'created'});");
  await run('second');
  assert.equal(run("S.newForm.topic"), 'second');
  assert.equal(run("button.disabled"), false);
}

function testReviewAndRendering() {
  const {run} = fixture();
  assert.throws(() => run("patchPreview(Uint8Array.from([255]))"), /utf-8/i);
  assert.equal(run("patchPreview(new TextEncoder().encode('\\ufefftest\\u202e\\r\\n'))"),
    '⟦U+feff⟧test⟦U+202e⟧⟦U+000d⟧\n');
  assert.notEqual(run("wsVisible('⟦U+202e⟧')"), run("wsVisible('\\u202e')"));
  assert.equal(run("decisionPattern().test('DECISION:\\nnext line')"), false);
  assert.equal(run("inline('['.repeat(5000)).length"), 5000);
  assert.match(run("inline('[name](https://example.invalid)')"), /href="https:\/\/example.invalid"/);
  run("const pieces=[]; h=(tag,attrs,...text)=>({tag,text}); " +
    "highlightSnippet({append(...parts){pieces.push(...parts)}},'<mark> A+B',['mark','MARK','A+B']);");
  assert.equal(run("pieces.map(p=>p.text?.[0]??p).join('')"), '<mark> A+B');
  assert.equal(run("pieces.filter(p=>p.tag==='mark').length"), 2);
  assert.equal(run("messageEl({id:0,t:1,who:'system',key:'stopped',unverified:true,text:'original'}).text[0]"), 'original');
  run("document.getElementById=()=>({replaceChildren(){}}); S.chat={pins:[]}; S.meta={agents:{}};" +
    "S.msgs=[{id:1,who:'claude',text:'DECISION: Blue\\nDECISION: red\\nDECISION: blue'}]; renderStrip();");
  assert.equal(run("JSON.parse(S.extrasSig)[0].map(x=>x.text).join()"),'red,blue');
}

function testLanguages() {
  const {run, sandbox} = fixture();
  assert.equal(run("LANG='ru'; teamDemoText().title"), 'Симуляция команды');
  assert.equal(run("LANG='ru'; teamDemoText().levels.length"), 4);
  assert.equal(run("LANG='ru'; typeof teamDemoText().steps.build"), 'string');
  assert.equal(run("LANG='ru';tt('teams')"),'Команды');
  assert.notEqual(run("LANG='fr';tt('teams')"),'teams');
  assert.equal(run("LANG='ru';lt('library')"),'Библиотека');
  assert.equal(run("LANG='en'"),'en');
  assert.equal(run("releaseSummary({status:'update',latest:'1.0.0',stale:true})"),'Update available · v1.0.0 · Stale data');
  assert.equal(run("location.hash='#/teams/abc/123';routeFromHash().run"),'123');
  assert.equal(run("S.route=routeFromHash();S.newForm.project='unrelated';currentProject()"),'');
  assert.equal(run("S.teamProject='chosen';currentProject()"),'chosen');
  const report = run("localReport({name:'Demo',run:{id:'r',status:'paused',criteria:{C1:'source'},objective:'task',submissions:{},objections:[{seat:'S1',conflict:'private',private:true}]},usage:{calls:1,unknown:1,tokens:0,unpriced:1,cost:0},ready:[]})");
  assert.ok(report.includes('source') && report.includes('Unknown') && report.includes('Objection') && !report.includes('private'));
  run("LANG='en'; S.meta={demo:false}; openTeamDemo()");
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
    for (const group of ['ui', 'library', 'team', 'teamDemo', 'desktop']) {
      assert.deepEqual(Object.keys(data[group] || {}).sort(), Object.keys(catalogs.en[group]).sort(), id + ' ' + group);
    }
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
  sandbox.content = JSON.stringify({format:1, private:'тест архива'});
  sandbox.archive = await run("encryptRecord(content,'backup fixture 123')");
  const restored = await run("decryptRecord(archive,'backup fixture 123')");
  assert.equal(run("wsVisible('safe\\u202eabc\\r')"),'safe⟦U+202e⟧abc⟦U+000d⟧');
  assert.equal(restored.content,sandbox.content);
  assert.equal(restored.fingerprint,crypto.createHash('sha256').update(sandbox.content).digest('hex'));
  await assert.rejects(run("decryptRecord(archive,'incorrect password')"),/archiveInvalid/);
  const tampered = new Uint8Array(await sandbox.archive.arrayBuffer());
  tampered[tampered.length-1] ^= 1;
  sandbox.tampered = new Blob([tampered]);
  await assert.rejects(run("decryptRecord(tampered,'backup fixture 123')"),/archiveInvalid/);
  sandbox.isSecureContext = false;
  await assert.rejects(run("encryptRecord(content,'backup fixture 123')"),/archiveCrypto/);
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
  await testDelayedChatCreation();
  testReviewAndRendering();
  console.log('PASS: Markdown, 18 locales, API consent, request proofs, stale server, draft migration and isolation, delayed attachments and sends, recipient selection, previews and decision rendering');
})().catch(error => { console.error(error); process.exitCode = 1; });
