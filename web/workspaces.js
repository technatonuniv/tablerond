/* One modal per owner action. All grants live on the server and expire on restart. */
'use strict';
const wsApi = (route, body) => api('/api/workspace/' + route, body);
const wsVisible = text => String(text).replace(/[\u0000-\u0008\u000b-\u001f\u007f-\u009f\u00ad\u061c\u200b-\u200f\u2028-\u202e\u2060-\u206f\u27e6\ufeff]/g,
  c=>'⟦U+'+c.charCodeAt(0).toString(16).padStart(4,'0')+'⟧');
const wsJSON = value => h('pre', {class:'team-prompt', dir:'ltr'}, wsVisible(JSON.stringify(value,null,2)));
const wsRead = ['list_files','read_file','search_code','get_diff'];
const wsJobs = ['run_tests','build'];
const wsKey = () => Array.from(crypto.getRandomValues(new Uint8Array(12)), n=>n.toString(16).padStart(2,'0')).join('');
const wsTitle = key => tt('ws_' + key);
const wsTick = (box, label) => h('label', {class:'ws-tick'}, box, h('span',{},label));

function wsSetup(binding, catalog, show, back) {
  const paths = h('textarea',{dir:'ltr',rows:3,placeholder:'notes.txt\nsrc/example.py'});
  const write = h('textarea',{dir:'ltr',rows:2,placeholder:'src/example.py'});
  const tests = h('div',{class:'form'});
  const entries = new Set();
  const picks = new Map();
  const box = h('div',{class:'form'});
  if(catalog.policy) {
    paths.value = catalog.policy.paths.join('\n');
    if(!catalog.policy.tools.length)box.append(teamNote(tt('wsNeedPolicy'),true));
  }
  const groups = [wsRead,catalog.tools.filter(k=>!wsRead.includes(k) && !wsJobs.includes(k)),wsJobs];
  for (const group of groups) {
    const list = h('div',{class:'ws-grid'});
    for (const name of group) {
      const field = h('input',{type:'checkbox',checked:group===wsRead && (!catalog.policy || catalog.policy.tools.includes(name))});
      picks.set(name,field);
      list.append(wsTick(field,wsTitle(name)));
    }
    box.append(list);
  }
  const add = teamBtn(tt('wsAddTest'),()=>{
    const check = teamSelect(['exists','absent','contains','exact','json'].map(k=>[k,wsTitle(k)]),'exists');
    const path = h('input',{type:'text',dir:'ltr',placeholder:'notes.txt'});
    const expected = h('textarea',{rows:2,dir:'ltr'});
    const value = teamLabel(tt('wsExpected'),expected);
    const get = () => ({check:check.value,path:path.value.trim(),...(!value.hidden ? {expected:expected.value} : {})});
    const row = h('div',{class:'form'},teamRow(teamLabel(tt('wsPath'),path),teamLabel(tt('check'),check),
      teamBtn(t('remove'),()=>{ entries.delete(get); row.remove(); },'small ghost')),value);
    check.onchange = () => { value.hidden = !['contains','exact'].includes(check.value); };
    check.onchange();
    entries.add(get);
    tests.append(row);
    picks.get('run_tests').checked = true;
  },'small');
  const preview = teamBtn(tt('preview'),async()=>{
    const plan = await wsApi('preflight',{binding,paths:teamList(paths.value),write:teamList(write.value),
      tools:[...picks].filter(([,v])=>v.checked).map(([k])=>k),tests:[...entries].map(fn=>fn())});
    const body = h('div',{class:'form ws-form'}, teamNote(tt('wsIsolation')),
      teamText(plan.source + '\n→ ' + plan.destination),teamText(tt('wsBase') + ' · ' + plan.base),
      teamText(plan.tools.map(wsTitle).join(' · ')),teamText(tt('wsRead') + '\n' + plan.paths.join('\n')),
      teamText(tt('wsWrite') + '\n' + (plan.write.join('\n') || '—')),
      plan.excluded.length ? teamNote(tt('wsExcluded') + '\n' + plan.excluded.join('\n'),true) : '',
      plan.crlf.length ? teamNote(tt('wsEndings') + '\n' + plan.crlf.join('\n')) : '',
      teamDetail(tt('wsManifest'),wsJSON(plan.manifest)),plan.tests.length ? wsJSON(plan.tests) : '',
      teamNote(tt('wsConsent')),catalog.cards.map(teamCard));
    const dlg = modal(tt('wsCreate') + ' · ' + wsTitle(plan.kind),body);
    body.append(teamBtn(tt('wsCreate') + ' · ' + wsTitle(plan.kind),async()=>{
      const out = await wsApi('create',{token:plan.token,kind:plan.kind});
      dlg.close();
      await show(out.id);
    },'primary'));
  },'primary');
  return h('div',{class:'form'},teamRow(back(),h('strong',{},tt('wsCreate'))),teamNote(tt('wsScope')),
    teamLabel(tt('wsRead'),paths),teamLabel(tt('wsWrite'),write),h('strong',{},tt('wsTools')),box,
    teamNote(tt('wsChecks')),tests,teamRow(add,preview));
}

function wsArgs(name, path, state) {
  const file = state.files[path];
  const version = file?.sha256 || '';
  if (name==='list_files') return {};
  if (name==='read_file') return {path};
  if (name==='get_diff') return {base:'V1'};
  if (name==='search_code') return {query:''};
  if (name==='build') return {profile:'source'};
  if (name==='run_tests') return {profile:'checks'};
  if (name==='restore') return {checkpoint:'V1',paths:[path]};
  if (name==='create_file') return {path,text:''};
  if (name==='rename_file') return {path,version,destination:''};
  if (name==='delete_file') return {path,version};
  if (name==='edit_file') return {path,version,match:'',text:''};
  const operation = file ? 'edit_file' : 'create_file';
  return {changes:[{operation,arguments:wsArgs(operation,path,state)}]};
}

function wsManual(state, reload) {
  const operation = teamSelect(state.tools.map(k=>[k,wsTitle(k)]),state.tools.includes('read_file') ? 'read_file' : state.tools[0]);
  const path = teamSelect(state.paths.map(p=>[p,p]),Object.keys(state.files)[0]);
  const args = h('textarea',{dir:'ltr',rows:5,spellcheck:'false'});
  const refresh = () => { args.value = JSON.stringify(wsArgs(operation.value,path.value,state),null,2); };
  operation.onchange = path.onchange = refresh;
  refresh();
  return teamDetail(tt('wsManual'),h('div',{class:'form'},teamRow(teamLabel(tt('wsTools'),operation),teamLabel(tt('wsPath'),path)),
    teamLabel(tt('wsArgs'),args),teamBtn(tt('wsExecute'),async()=>{
      let values;
      try { values = JSON.parse(args.value); } catch { throw Error('wsArgs'); }
      const result = await wsApi('execute',{id:state.id,revision:state.revision,
        request:{request_id:wsKey(),snapshot:state.current,tool:operation.value,arguments:values}});
      await reload(result);
    })));
}

function wsModel(state, cards, reload) {
  if (!cards.length) return teamNote(tt('wsNoModel'));
  const profile = teamSelect(cards.map(c=>[c.id,c.name + ' · ' + c.model]),cards[0].id);
  const note = h('textarea',{rows:2,maxlength:4000});
  const native=h('input',{type:'checkbox'});
  const preview = teamBtn(tt('exact'),async()=>{
    const ctx = await wsApi('preview',{id:state.id,revision:state.revision,profile:profile.value,note:note.value,native:native.checked});
    const body = h('div',{class:'form ws-form'},teamCard(ctx.card),
      teamText(tt('reservation') + ' · ' + teamCost(ctx.reserve)),teamNote(tt('wsConsent')),
      ctx.functions?.length?wsJSON(ctx.functions):'',h('pre',{class:'team-prompt',dir:'auto'},wsVisible(ctx.prompt)));
    const dlg = modal(tt('exact'),body);
    const stop = teamBtn(t('stop'),()=>wsApi('stop',{id:state.id}),'danger');
    const send = teamBtn(tt(S.meta.demo?'simulate':'send'),async()=>{
      send.replaceWith(stop);
      const result = await wsApi('dispatch',{token:ctx.token});
      dlg.close();
      await reload();
      if (result.token) {
        const panel = h('div',{class:'form ws-form'},teamNote(tt('wsApproval')),wsJSON(result.request));
        const confirm = modal(wsTitle(result.request.tool) + ' · ' + state.current,panel);
        panel.append(teamBtn(tt('wsExecute'),async()=>{
          const receipt = await wsApi('confirm',{token:result.token});
          confirm.close();
          await reload(receipt);
        },'primary'));
      }
    },'primary');
    body.append(send);
  },'primary');
  return h('div',{class:'form'},teamLabel(tt('profile'),profile),teamLabel(tt('wsTask'),note),wsTick(native,tt('wsNative')),teamRow(preview,
    state.binding.team && teamBtn(tt('wsRepeat'),()=>wsRepeat(state,profile.value,note.value,reload,native.checked))));
}

async function wsReview(state, action, reload, paths) {
  const body = h('div',{class:'form ws-form'});
  const data = {id:state.id,revision:state.revision,action,paths};
  const dlg = modal(wsTitle(action),body);
  async function load(query) {
    const out = await wsApi('review',query);
    const page = out.page;
    const reason=h('textarea',{rows:3,maxlength:2000,required:true});
    const target = out.branch && action==='keep' ? out.branch : out.destination;
    body.replaceChildren(teamNote(wsTitle(action) + ' · ' + out.current),teamText(target),
      teamText(out.paths.join('\n')),out.ownerChanges.length ? teamNote(tt('wsOwnerChanges') + '\n' + out.ownerChanges.join('\n'),true) : '',
      out.conflicts.length ? teamNote(tt('wsConflict') + '\n' + out.conflicts.join('\n'),true) : '',
      out.harness?.length?teamDetail(tt('wsSuiteChanges'),wsJSON(out.harness)):'',
      out.matches===false ? teamNote(tt('wsProjected'),true) : '',out.checks ? wsJSON(out.checks) : '',
      h('bdi',{},page.offset + ' – ' + (page.offset + [...page.content].length) + ' / ' + page.total),
      h('pre',{class:'team-prompt',dir:'ltr'},wsVisible(page.content || tt('wsUnchanged'))));
    if (out.cursor) body.append(teamBtn(tt('more'),()=>load({cursor:out.cursor})));
    if (out.token && action==='verifySuite')body.append(teamLabel(tt('reason'),reason));
    if (out.token) body.append(teamNote(tt('wsFinal'),true),
      teamBtn(wsTitle(action),async()=>{
        if(action==='verifySuite'&&!reason.reportValidity())return;
        const result = await wsApi('decide',{token:out.token,reason:reason.value||undefined});
        dlg.close();
        await reload(result);
      },action==='drop'?'danger':'primary'));
  }
  try { await load(data); } catch (e) { dlg.close(); throw e; }
}

function workspaceButton(binding, refresh, canCreate=true) {
  return teamBtn(tt('workspace'),async()=>{
    const body = h('div',{class:'form ws-form'});
    let catalog;
    const back = () => teamBtn('← ' + tt('workspace'),home,'small ghost');
    const home = async()=>{
      catalog = await wsApi('index',{binding});
      body.replaceChildren(teamNote(tt('wsIntro')),catalog.enabled ? teamText(tt('wsConsent')) : teamNote(tt('wsDisabled'),true));
      if (catalog.enabled && canCreate) body.append(teamBtn(tt('wsCreate'),()=>{
        body.replaceChildren(wsSetup(binding,catalog,show,back));
      },'primary'),teamBtn(tt('wsMerge'),()=>wsCombine(binding,catalog.copies,show)),
      teamBtn(tt('archiveBind'),()=>rebindArchive(binding,show)));
      for (const copy of catalog.copies) body.append(teamBtn([wsTitle(copy.kind),copy.current,wsTitle(copy.status),
        new Date(copy.created*1000).toLocaleString(LANG)].join(' · '),()=>show(copy.id)));
    };
    const show = async(id, receipt)=>{
      const state = await wsApi('view?id=' + encodeURIComponent(id));
      const reload = result => show(id,result);
      const review = action => teamBtn(wsTitle(action),()=>wsReview(state,action,reload),action==='drop'?'danger small':'small');
      body.replaceChildren(teamRow(back(),h('strong',{},wsTitle(state.kind) + ' · ' + state.current),
        h('span',{class:'badge'},wsTitle(state.status)),teamBtn(tt('refresh'),()=>reload(),'small ghost')),
        teamText(state.branch || state.source),teamText(tt('wsCopyID')+' · '+state.id),
        teamDetail(tt('wsManifest'),teamText(state.destination),state.integration && wsJSON(state.integration),
          teamText(state.tools.map(wsTitle).join(' · ')),teamText(tt('wsWrite') + '\n' + state.write.join('\n')),
          wsJSON(state.files),wsJSON(state.tests)),teamDetail(tt('wsHistory') + ' · ' + state.events.length,wsJSON(state.events)),
        teamDetail(tt('wsBase') + ' · ' + tt(state.baseline.status),wsJSON(state.baseline),state.checks.map(wsJSON)));
      if (state.problem) body.append(teamNote(tt(state.problem),true));
      if (receipt) body.append(wsJSON(receipt));
      if (state.exchange) body.append(state.exchange.error ? teamNote(tt(state.exchange.error),true) :
        teamText(state.exchange.report || ''),teamDetail(tt('wsExchange'),wsJSON(state.exchange)));
      if (state.approval && state.enabled && canCreate) body.append(teamNote(tt('wsApproval')),
        wsJSON(state.exchange.request),teamBtn(tt('wsExecute'),async()=>{
          await reload(await wsApi('confirm',{token:state.approval}));
        }),teamBtn(t('stop'),async()=>{ await wsApi('stop',{id});await reload(); },'danger small'));
      if (state.pending) body.append(teamNote(tt('wsPending'),true),teamRow(
        teamBtn(t('stop'),()=>wsApi('stop',{id}),'danger'),teamBtn(tt('recover'),async()=>{
          await wsApi('recover',{id,revision:state.revision}); await reload();
        })));
      else if (state.status==='applied') body.append(teamRow(review('compare'),review('export'),review('drop')));
      else if (state.status==='open' && !state.problem) {
        if (state.enabled && canCreate) body.append(wsModel(state,catalog.cards,reload),wsManual(state,reload));
        if(state.harnessChanges?.length) body.append(teamNote(tt('wsSuiteChanges'),true),
          teamDetail(tt('wsHistory'),wsJSON(state.harnessChanges),wsJSON(state.harnessReview||{})),review('verifySuite'));
        if (binding.team) body.append(teamNote(tt('wsTeamHelp')),teamRow(review('offer'),review('handback'),
          review('submit'),review('withdraw')));
        const actions = teamRow(review('compare'),review('export'),state.kind==='git' && review('keep'),review('drop'));
        const options = Object.keys({...state.manifest,...state.files})
          .filter(p=>state.manifest[p]?.sha256 !== state.files[p]?.sha256)
          .map(p=>[p,h('input',{type:'checkbox',checked:true,disabled:!!binding.team})]);
        body.append(actions);
        const selected = ()=>options.filter(([,b])=>b.checked).map(([p])=>p);
        if (options.length) body.append(teamDetail(tt('ws_apply'),options.map(([p,box])=>wsTick(box,p)),teamRow(
          state.enabled && state.tools.includes('run_tests') && teamBtn(tt('ws_check'),()=>wsReview(state,'check',reload,selected())),
          teamBtn(tt('preview'),()=>wsReview(state,'apply',reload,selected())))));
      }
      if (state.transfers.length) body.append(teamDetail(tt('wsTransfers'),wsJSON(state.transfers)));
      for (const item of state.artifacts) body.append(teamDetail('ZIP · ' + item.snapshot + ' · ' + item.size + ' B',
        wsJSON(item),teamBtn(tt('wsInspect'),()=>inspectArtifact(state,item,reload)),teamBtn(tt('wsDownload'),()=>downloadFile('/api/workspace/artifact?id='+id+'&artifact='+item.id))));
    };
    await home();
    const dlg = modal(tt('workspace'),body);
    if (refresh) dlg.addEventListener('close',refresh);
  },'small');
}

async function inspectArtifact(state,item,reload){
  const body=teamBox(), dialog=modal(tt('wsInspect'),body);
  const other=teamSelect([['','—'],...state.artifacts.filter(a=>a.id!==item.id)
    .map(a=>[a.id,a.snapshot+' · '+a.sha256.slice(0,12)])],'');
  const reason=h('textarea',{required:true,rows:2,maxlength:2000});
  async function render(){
    const {token,...result}=await wsApi('inspect',{id:state.id,revision:state.revision,artifact:item.id,other:other.value});
    body.replaceChildren(teamNote(tt('wsArtifactHint')),teamLabel(tt('ws_compare'),other),wsJSON(result));
    if(token) body.append(teamLabel(tt('reason'),reason),teamRow(['folder','accept','reject'].map(action=>
      teamBtn(tt('artifact_'+action),async()=>{
        if(action!=='folder'&&!reason.reportValidity())return;
        const receipt=await wsApi('artifact-decision',{token,action,reason:reason.value});
        dialog.close();await reload(receipt);
      },action==='accept'?'primary':'small'))));
  }
  other.onchange=()=>render().catch(e=>toast(e.message));
  try {await render();} catch(e){dialog.close();throw e;}
}
