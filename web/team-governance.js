/* Owner controls. A form is never an approval, including after a page reload. */
'use strict';
const policyTools = [...wsRead,'create_file','edit_file','rename_file','delete_file','apply_patch','restore',...wsJobs];

async function teamProbe(data,onResult) {
  const request=await teamApi('probe-preview',data);
  const box=teamBox(teamNote(tt('probeHelp'),true),teamCard(request.card),
    teamText(tt('reservation')+' · '+teamCost(request.reserve)),teamText(request.prompt));
  const dlg=modal(tt('probe')+' · '+tt('probe_'+request.step),box);
  box.append(teamBtn(tt(S.meta.demo?'simulate':'send'),async()=>{
    const {next,...result}=await teamApi('probe',{token:request.token});
    box.replaceChildren(wsJSON(result));
    if(result.evidence)onResult?.(result.evidence);
    if(next)box.append(teamBtn(tt('preview'),async()=>{await teamProbe({next},onResult);dlg.close();},'primary'));
  },'primary'));
}
const offer = (keys,chosen) => teamSelect(keys.map(k=>[k,tt('policy_'+k)]),chosen||keys[0]);
const policyCheck = checked => h('input',{type:'checkbox',checked:!!checked});
const policyGrid = (...items) => h('div',{class:'api-grid'},items);
const namesOf = list => list.value.split(/[,\s]+/).map(x=>x.trim()).filter(Boolean);
const fieldList = (values,placeholder) => h('input',{type:'text',dir:'ltr',value:(values||[]).join(', '),placeholder});
const maybeNumber = input => input.value===''?null:teamInt(input);
const parseOwnerObject = (input,empty={})=>{
  if (!input.value.trim()) return empty;
  try {return JSON.parse(input.value);} catch {throw Error('wsArgs');}
};
const objectEditor=(value,sample)=>h('textarea',{dir:'ltr',rows:3,spellcheck:'false',
  value:value && Object.keys(value).length?JSON.stringify(value,null,2):'',placeholder:JSON.stringify(sample)});

function policyEditor(profiles, initial={}, withReview=false) {
  const box=teamBox(), mode=offer(['supervised','delegated','hierarchy'],initial.staffing);
  const edit=offer(['ask','repeat'],initial.edits), test=offer(['disabled','ask','automatic'],initial.tests);
  const build=offer(['disabled','ask','automatic'],initial.builds), limits=initial.limits||{}, resources=initial.resources||{};
  const jobs = policyTools.map(name=>[name,policyCheck(initial.tools?.includes(name))]);
  const providers=profiles.filter(c=>c.transport!=='cli').map(c=>[c,policyCheck(initial.profiles?.includes(c.id))]);
  const flags=Object.fromEntries(['future','planApproval','automatic','optimize','comparisons','skills']
    .map(name=>[name,policyCheck(initial[name]??name==='skills')]));
  const grades=['senior','middle','junior'].map(name=>[name,policyCheck(!initial.grades||initial.grades.includes(name))]);
  const paths=h('textarea',{rows:3,dir:'ltr',value:(initial.paths||[]).join('\n'),placeholder:'src/main.py\nnotes.txt'});
  const writers=fieldList(initial.writers,'S1, S2');
  const caps=['calls','tokens','cost','operations','jobs'].map(k=>[k,teamNumber(resources.caps?.[k]??'',Number.MAX_SAFE_INTEGER)]);
  const bounds=['seats','hires','depth','reports','returns'].map(k=>[k,teamNumber(limits[k]??'',1000000,
    ['hires','returns'].includes(k)?0:1)]);
  const deputies=teamNumber(initial.deputies??'',1000000,0);
  const parallel=teamNumber(resources.parallel??'',1000);
  const failures=teamNumber(resources.failures??3), cycles=teamNumber(resources.cycles??3);
  const seconds=teamNumber(resources.seconds??'',31536000), until=h('input',{type:'datetime-local'});
  if(resources.deadline) {
    const date=new Date(resources.deadline*1000);
    until.value=new Date(date.getTime()-date.getTimezoneOffset()*60000).toISOString().slice(0,16);
  }
  const offline=policyCheck(resources.disconnected), milestone=offer(['none','plan','report','audit','delivery'],resources.milestone);
  const strict=['invocations','tokens','cost'].map(k=>[k,policyCheck(resources.strict?.includes(k))]);
  const objects={
    rights:objectEditor(initial.rights,{S1:{perform:['hire'],assign:['edit_file'],delegate:[]}}),
    instructions:objectEditor(initial.instructions,[{scope:'owner',source:'brief',key:'language',value:'en',seat:''}]),
    targets:objectEditor(initial.targets,{S1:['C1']}),
    efforts:objectEditor(initial.efforts,{[providers[0]?.[0].id||'profile']:'medium'}),
    fallbacks:objectEditor(initial.fallbacks,{S2:[providers[0]?.[0].id||'profile']}),
    branches:objectEditor(resources.branches,{S2:{calls:4}}),
    reserves:objectEditor(resources.reserves,{review:{calls:2}}),
  };
  const advanced=teamDetail(tt('policyAdvanced'),teamBox(
    teamNote(tt('policyPermissionHint')),
    h('div',{class:'ws-grid'},Object.entries(flags).map(([k,b])=>teamTick(b,tt('policyFlag_'+k)))),
    teamDetail(tt('policyPool'),teamBox(teamNote(tt('policyPoolHint')),
      grades.map(([k,b])=>teamTick(b,tt(k))),providers.map(([c,b])=>teamTick(b,c.id+' · '+c.name+' · '+c.model)))),
    teamDetail(tt('wsTools'),teamBox(teamNote(tt('wsScope')),teamLabel(tt('wsRead'),paths),
      teamLabel(tt('policyWriters'),writers),h('div',{class:'ws-grid'},jobs.map(([name,b])=>teamTick(b,wsTitle(name)))),
      policyGrid(teamLabel(tt('policyEdits'),edit),teamLabel(tt('ws_run_tests'),test),teamLabel(tt('ws_build'),build)))),
    teamDetail(tt('policyCapacity'),teamBox(teamNote(tt('limitHint')),policyGrid(bounds.slice(1).map(([k,v])=>teamLabel(tt('limit_'+k),v)),
      teamLabel(tt('policyDeputies'),deputies),teamLabel(tt('batchParallel'),parallel)),
      policyGrid(teamLabel(tt('policyTime'),seconds),teamLabel(tt('policyDeadline'),until),teamLabel(tt('batchMilestone'),milestone)),
      policyGrid(teamLabel(tt('policyFailures'),failures),teamLabel(tt('policyCycles'),cycles)),teamTick(offline,tt('batchOffline')),
      teamNote(tt('policyCapHint')),policyGrid(caps.map(([key,input])=>teamLabel(tt('policy_'+key),input))),
      teamDetail(tt('policyStrict'),teamNote(tt('teamStrict')),strict.map(([key,b])=>teamTick(b,tt('policy_'+key)))))),
    teamDetail(tt('policyDetails'),teamBox(teamNote(tt('policyJsonHint')),
      Object.entries(objects).map(([k,b])=>teamLabel(tt('policy_'+k),b))))));
  const reviewFlags=['blind','organizational','different_model','different_provider','distinct_models','distinct_providers']
    .map(k=>[k,policyCheck(k==='blind'||k==='organizational')]);
  const types=['code','architecture','report'].map(k=>[k,policyCheck(false)]);
  const only=['code','architecture','report'].map(k=>[k,policyCheck(false)]);
  const difficulty=offer(['unknown','low','medium','high']);
  if(withReview) advanced.append(teamDetail(tt('policyQuality'),teamBox(
    teamLabel(tt('policyDifficulty'),difficulty),teamNote(tt('policyCategories')),
    teamRow(types.map(([k,b])=>teamTick(b,tt('policy_'+k)))),teamNote(tt('policyOnly')),
    teamRow(only.map(([k,b])=>teamTick(b,tt('policy_'+k)))),
    reviewFlags.map(([k,b])=>teamTick(b,tt('policy_'+k))))));
  const preview=teamText(''), explain=()=>{preview.textContent=tt('policyHelp_'+mode.value);};
  mode.onchange=explain; explain();
  const preset=offer(['custom','short','balanced','extended'],'custom');
  const templates={short:[4,1,300],balanced:[12,2,900],extended:[40,4,3600]};
  preset.onchange=()=>{
    if(!templates[preset.value])return;
    const target=preset.value;
    preset.value='custom';
    const fields=[[tt('policy_calls'),caps[0][1]],[tt('batchParallel'),parallel],[tt('policyTime'),seconds]];
    const contents=teamBox(fields.map(([name,field],i)=>teamText(name+' · '+(field.value||'∞')+' → '+templates[target][i])));
    const dialog=modal(tt('resourcePreset'),contents);
    contents.append(teamBtn(tt('amendConfirm'),()=>{
      fields.forEach(([,field],i)=>{field.value=templates[target][i];});
      preset.value=target;dialog.close();
    },'primary'));
  };
  for(const field of [caps[0][1],parallel,seconds])field.oninput=()=>{preset.value='custom';};
  const overrides=teamText('');
  advanced.addEventListener('change',()=>{overrides.textContent=tt('policy_custom');});
  box.append(policyGrid(teamLabel(tt('policyStaffing'),mode),teamLabel(tt('limit_seats'),bounds[0][1]),
    teamLabel(tt('resourcePreset'),preset)),preview,overrides,advanced);
  const values=options=>options.filter(([,b])=>b.checked).map(([v])=>v);
  const numbers=rows=>Object.fromEntries(rows.map(([k,b])=>[k,maybeNumber(b)]));
  const value=()=>({
    staffing:mode.value,edits:edit.value,tests:test.value,builds:build.value,paths:teamList(paths.value),writers:namesOf(writers),
    profiles:values(providers).map(c=>c.id),grades:values(grades),tools:values(jobs),limits:numbers(bounds),
    deputies:maybeNumber(deputies),...Object.fromEntries(Object.entries(flags).map(([k,b])=>[k,b.checked])),
    rights:parseOwnerObject(objects.rights),instructions:parseOwnerObject(objects.instructions,[]),
    targets:parseOwnerObject(objects.targets),efforts:parseOwnerObject(objects.efforts),fallbacks:parseOwnerObject(objects.fallbacks),
    resources:{seconds:maybeNumber(seconds),parallel:maybeNumber(parallel),failures:maybeNumber(failures),cycles:maybeNumber(cycles),
      caps:numbers(caps),deadline:until.value?Math.floor(new Date(until.value).getTime()/1000):null,
      disconnected:offline.checked,milestone:milestone.value==='none'?'':milestone.value,
      branches:parseOwnerObject(objects.branches),reserves:parseOwnerObject(objects.reserves),strict:values(strict)}
  });
  const apply=data=>{
    data.mandate=value();
    data.brief.categories=values(types);
    data.brief.difficulty=difficulty.value;
    if(data.brief.review.level) Object.assign(data.brief.review,
      Object.fromEntries(reviewFlags.map(([k,b])=>[k,b.checked])),{categories:values(only)});
  };
  return {box,value,apply};
}

function ownerIntent(state,refresh,title,action,params,controls=[]) {
  const reason=h('textarea',{rows:2,required:true,maxlength:2000});
  const body=teamBox(controls,teamLabel(tt('reason'),reason));
  const dlg=modal(title,body);
  body.append(teamBtn(tt('preview'),async()=>{
    if(!reason.reportValidity())return;
    const data={id:state.id,revision:state.revision,run:state.run.id,reason:reason.value,action,...params()};
    const {token,...plan}=await teamApi('intent-preview',data);
    const panel=teamBox(teamNote(tt('policyCheck')),wsJSON(data),wsJSON(plan));
    const review=modal(title,panel);
    panel.append(teamBtn(tt('amendConfirm'),async()=>{
      await teamApi('intent',{token});review.close();dlg.close();await refresh();
    },'primary'));
  },'primary'));
}

function skillEditor(state,refresh) {
  const name=h('input',{type:'text',maxlength:80}),purpose=h('input',{type:'text',maxlength:400});
  const instructions=h('textarea',{rows:4,maxlength:8192});
  const bindings=objectEditor({},{language:'en'});
  const tools=policyTools.map(k=>[k,policyCheck(false)]);
  const inputs=state.run.sources.map(s=>[s.name,policyCheck(false)]);
  const checked=rows=>rows.filter(([,b])=>b.checked).map(([k])=>k);
  ownerIntent(state,refresh,tt('newSkill'),'skill',()=>({value:{name:name.value,purpose:purpose.value,
    instructions:instructions.value,bindings:parseOwnerObject(bindings),tools:checked(tools),inputs:checked(inputs)}}),
  [teamNote(tt('skillHelp')),teamLabel(tt('skillName'),name),teamLabel(tt('skillPurpose'),purpose),
    teamLabel(tt('policy_instructions'),instructions),teamLabel(tt('skillBindings'),bindings),
    teamDetail(tt('wsTools'),tools.map(([k,b])=>teamTick(b,wsTitle(k)))),
    teamDetail(tt('inputs'),inputs.map(([k,b])=>teamTick(b,k)))]);
}

function seatIntents(state,seat,refresh) {
  const key=seat.id, run=state.run;
  const question=h('textarea',{rows:3,maxlength:4000,required:true});
  const intent=offer(['question','suggestion','direction','manage']);
  const contact=teamBtn(tt('contact'),()=>{
    const body=teamBox(teamLabel(tt('intent'),intent),teamLabel(tt('question'),question),teamNote(tt('intentHelp')));
    const dlg=modal(key+' · '+tt('contact'),body);
    body.append(teamBtn(tt('preview'),async()=>{
      if (!question.reportValidity())return;
      if(['manage','question'].includes(intent.value)) {
        await teamPreview(state,key,intent.value,refresh,question.value);dlg.close();
      } else {
        dlg.close();ownerIntent(state,refresh,tt('policy_'+intent.value),intent.value,()=>({seat:key,text:question.value}));
      }
    },'small primary'));
  },'small');
  const box=teamBox(teamText(tt('task')+' · '+seat.assignment),
    teamDetail(tt('effective'),wsJSON(state.effective[key]),wsJSON(run.grants?.[key]||{})),contact);
  const skills=Object.entries(run.library||{}).filter(([,v])=>!v.revoked);
  for(const [id,s] of skills) box.append(teamBtn(tt('pinSkill')+' · '+id,()=>ownerIntent(state,refresh,
    tt('pinSkill'),'pin',()=>({seat:key,name:s.name,version:s.version}),[wsJSON(s)]),'small'));
  if(!['expert','auditor'].includes(seat.grade)) {
    const tool=teamSelect([['',tt('allTools')],...policyTools.map(k=>[k,wsTitle(k)])],'');
    const path=h('input',{type:'text',dir:'ltr',placeholder:'src/main.py'});
    const hold=()=>ownerIntent(state,refresh,tt('holdTool'),'holdTool',()=>({seat:key,tool:tool.value,path:path.value.trim()}),
      [teamLabel(tt('wsTools'),tool),teamLabel(tt('wsPath'),path)]);
    box.append(teamBtn(tt('holdTool'),hold,'small'));
    if(run.mandate) box.append(teamBtn(tt('temporary'),()=>{
      const operation=teamSelect(policyTools.map(k=>[k,wsTitle(k)]),'read_file');
      const uses=teamNumber(1), seconds=teamNumber(300,86400);
      ownerIntent(state,refresh,tt('temporary'),'allow',()=>({value:{seat:key,tool:operation.value,path:path.value.trim(),
        uses:teamInt(uses),seconds:teamInt(seconds)}}),[teamLabel(tt('wsTools'),operation),teamLabel(tt('wsPath'),path),
        teamRow(teamLabel(tt('policy_operations'),uses),teamLabel(tt('batchSeconds'),seconds))]);
    },'small'));
    if (key!=='S1' && run.mandate) {
      const parent=fieldList([seat.parent], 'S1');
      box.append(teamBtn(tt('retire'),()=>ownerIntent(state,refresh,tt('retire'),'retire',
        ()=>({seat:key,parent:parent.value.trim()}),[teamLabel(tt('manager'),parent)]),'small danger'));
      for(const profile of run.mandate.fallbacks[key]||[]) box.append(teamBtn(tt('fallback')+' · '+profile,()=>
        ownerIntent(state,refresh,tt('fallback'),'fallback',()=>({seat:key,profile})),'small'));
    }
  }
  return teamDetail(tt('authority')+' · '+key,box);
}

function governance(state,catalog,refresh) {
  const run=state.run;
  const intent=(name,action,params,controls=[])=>teamBtn(tt(name),()=>ownerIntent(state,refresh,tt(name),action,params,controls),'small');
  const change=teamBtn(tt('mandate'),()=>{
    const editor=policyEditor(catalog.connections,run.mandate||{});
    ownerIntent(state,refresh,tt('mandate'),'policy',()=>({value:editor.value()}),[editor.box]);
  },'small');
  const budget=teamBtn(tt('moveBudget'),()=>{
    const from=fieldList([],'S2'),to=fieldList([],'S3'),metric=offer(['calls','tokens','cost','operations','jobs']);
    const amount=teamNumber(1,Number.MAX_SAFE_INTEGER);
    ownerIntent(state,refresh,tt('moveBudget'),'reallocate',()=>({seat:from.value,destination:to.value,metric:metric.value,amount:teamInt(amount)}),
      [teamRow(teamLabel(tt('fromSeat'),from),teamLabel(tt('toSeat'),to)),teamRow(teamLabel(tt('policyCapacity'),metric),teamLabel(tt('amount'),amount))]);
  },'small');
  const review=objectEditor(run.review,{});
  const tools=teamRow(change,teamBtn(tt('newSkill'),()=>skillEditor(state,refresh),'small'),run.resources && budget,
    intent('changeReview','changeReview',()=>({value:parseOwnerObject(review)}),[teamLabel(tt('review'),review)]));
  const box=teamBox(tools);
  if(state.reusable?.length) box.append(teamDetail(tt('reuseSkill'),
    state.reusable.map(item=>teamBtn(item.key+' · '+item.purpose,()=>ownerIntent(state,refresh,tt('reuseSkill'),
      'reuseSkill',()=>({source:item.run,key:item.key})),'small'))));
  if(run.mandate)box.append(teamDetail(tt('policyCurrent'),wsJSON(run.mandate),wsJSON(run.resources),wsJSON(state.resources)));
  if(run.plan && run.mandate?.planApproval && !run.planConfirmed)
    box.append(intent('approvePlan','approvePlan',()=>({}),[teamText(run.plan)]));
  for (const [key,row] of Object.entries(run.receipts||{})) {
    if(row.outcome.status==='needsOwner')box.append(teamNote(row.actor+' · '+row.request.action,true),wsJSON(row.request),
      teamRow(...[true,false].map(allow=>intent(allow?'approve':'refuse','decision',()=>({key,allow})))));
  }
  for(const [name,item] of Object.entries(run.library||{})) if(!item.revoked)
    box.append(teamDetail(name,wsJSON(item),intent('revoke','revokeSkill',()=>({key:name}))));
  for(const e of run.exceptions||[]) if(!e.revoked)box.append(teamRow(teamText(e.seat+' · '+wsTitle(e.tool)+' × '+e.remaining),
    intent('revoke','revoke',()=>({key:e.id}))));
  for(const [key,issuer] of Object.entries(run.holdOwners||{})) if(run.holds?.[key])
    box.append(teamRow(teamText(tt('frozen')+' · '+run.holds[key].join(', ')),
      intent('release','releaseManagerHold',()=>({key}),[wsJSON(issuer)])));
  for(const [key,x] of Object.entries(run.toolHolds||{})) box.append(teamRow(teamText(x.seat+' · '+(x.tool||'')+' '+x.path),
    intent('release','releaseTool',()=>({key}))));
  for(const [seat,signal] of Object.entries(run.signals||{})) box.append(teamNote(seat+' · '+tt(signal.reason),true),
    teamDetail(tt('why'),wsJSON(signal)),intent('acknowledge','acknowledge',()=>({seat})));
  for(const x of run.messages||[]) if(x.active)box.append(teamRow(teamText(x.seat+' · '+x.text),
    intent('revoke','retract',()=>({key:x.id}))));
  for(const [key,candidate] of Object.entries(run.candidatesByCopy||{})){
    const target=fieldList([],'S1');
    const released=run.releasedCopies?.includes(key);
    box.append(teamDetail(candidate.seat+' · '+candidate.snapshot+' · '+key,wsJSON(candidate),
      intent('chooseCandidate','approveWork',()=>({key})),released && intent('takeover','takeover',
        ()=>({key,seat:target.value.trim()}),[teamLabel(tt('toSeat'),target)])));
  }
  if(run.selection)box.append(teamText(tt('selected')+' · '+run.selection.key+' · '+run.selection.reason));
  return box;
}
