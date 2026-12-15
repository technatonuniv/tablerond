/* Exact previews and bounded grants for the controlling tab only. */
'use strict';
const teamNumber = (value,max=100,min=1) => h('input',{type:'number',min,max,value});
const teamTick = (field,label) => h('label',{class:'ws-tick'},field,h('span',{},label));
const teamInt = field => {
  if (!field.reportValidity() || field.value==='') throw Error('teamAllowance');
  return +field.value;
};
const teamBox = (...parts) => h('div',{class:'form ws-form'},parts);

function teamBatch(state, refresh) {
  const count = teamNumber(Math.min(4,state.run.remaining ?? 4));
  const parallel = teamNumber(2,8);
  const reserve = teamNumber(0,100,0);
  const seconds = teamNumber(300,3600);
  const auto = h('input',{type:'checkbox'});
  const managers = policyCheck(false);
  const disconnect = h('input',{type:'checkbox'});
  const optimize = h('input',{type:'checkbox'});
  const until = teamSelect(['','plan','report','audit'].map(k=>[k,k?tt(k):tt('batchEnd')]),'');
  const box = teamBox(teamNote(tt('batchHelp')),teamRow(teamLabel(tt('max'),count),teamLabel(tt('batchParallel'),parallel)),
    teamRow(teamLabel(tt('batchSeconds'),seconds),teamLabel(tt('batchReserve'),reserve)),
    teamLabel(tt('batchMilestone'),until),teamTick(auto,tt('batchAuto')),teamTick(disconnect,tt('batchOffline')),
    teamTick(optimize,tt('optimize')),teamTick(managers,tt('batchManagers')));
  if(state.run.mandate) {
    auto.disabled=!state.run.mandate.automatic;
    disconnect.disabled=!state.run.resources.disconnected;
    if(auto.disabled)box.append(teamNote(tt('batchManual')));
  }
  managers.disabled=true;
  auto.onchange=()=>{managers.disabled=!auto.checked||!state.run.mandate;if(managers.disabled)managers.checked=false;};
  const dlg = modal(tt('batch'),box);
  box.append(teamBtn(tt('preview'),async()=>{
    const options = {id:state.id,revision:state.revision,calls:teamInt(count),parallel:teamInt(parallel),seconds:teamInt(seconds),
      reserve:teamInt(reserve),unattended:auto.checked,disconnect:disconnect.checked,until:until.value,
      optimize:optimize.checked,managers:managers.checked};
    const plan = await teamApi('batch-preview',options);
    const panel = teamBox(teamNote(tt(options.unattended?'batchMandate':'batchOnce'),options.unattended),
      wsJSON(plan.options),plan.switches.length?wsJSON(plan.switches):'',Object.values(plan.cards).map(teamCard),
      plan.contexts.map(ctx=>teamBox(teamText(ctx.seat+' · '+tt(ctx.mode)+' · '+teamCost(ctx.reserve)),
        teamCard(ctx.card),h('pre',{class:'team-prompt'},wsVisible(ctx.prompt)))));
    const check = modal(tt('batch'),panel);
    panel.append(teamBtn(tt('batchStart'),async()=>{
      const out = await teamApi('batch',{token:plan.token});
      const route = S.route;
      if (!options.disconnect) {
        const timer = setInterval(async()=>{
          if (S.route!==route) { clearInterval(timer); return; }
          try {
            if (!(await teamApi('heartbeat',{heartbeat:out.heartbeat})).active) clearInterval(timer);
          } catch { clearInterval(timer); }
        },12000);
      }
      check.close(); dlg.close(); await refresh();
    },'primary'));
  },'primary'));
}

function teamAmend(state, catalog, refresh, action, seat=null) {
  const {run} = state;
  const reason = h('textarea',{rows:2,required:true});
  const body = teamBox();
  let prepare;
  if (action==='staff') {
    const people = Object.values(run.seats).filter(s=>!['expert','auditor'].includes(s.grade));
    const grade = teamSelect((seat?[seat.grade]:['senior','middle','junior']).map(k=>[k,tt(k)]),seat?.grade||'junior');
    const parent = teamSelect(seat?.id==='S1'?[['owner',tt('owner')]]:people.filter(s=>s.id!==seat?.id)
      .map(s=>[s.id,s.id+' · '+tt(s.grade)]),seat?.parent||'S1');
    const profile = teamSelect(catalog.connections.filter(c=>c.transport!=='cli').map(c=>[c.id,c.name+' · '+c.model]),seat?.profile);
    const task = h('textarea',{rows:2,value:seat?.task||''});
    const after = h('input',{type:'text',value:seat?.after?.join(', ')||'',placeholder:'S2, S3'});
    body.append(teamNote(tt('staffHint'),true),teamRow(teamLabel(tt('roster'),grade),teamLabel(tt('manager'),parent)),
      teamLabel(tt('profile'),profile),teamLabel(tt('task'),task),teamLabel(tt('after'),after));
    prepare = ()=>({seat:seat?.id||'',grade:grade.value,parent:parent.value,task:task.value,profile:profile.value,
      after:after.value.split(',').map(s=>s.trim()).filter(Boolean)});
  } else if (action==='requirements') {
    const objective = h('textarea',{rows:3,value:run.objective});
    const exclusions = h('textarea',{rows:2,value:run.exclusions});
    const criteria = h('textarea',{rows:3,value:Object.values(run.criteria).join('\n')});
    body.append(teamNote(tt('staffHint'),true),teamLabel(tt('objective'),objective),
      teamLabel(tt('exclusions'),exclusions),teamLabel(tt('criteria'),criteria));
    prepare = ()=>({objective:objective.value,exclusions:exclusions.value,criteria:teamList(criteria.value)});
  } else if (action==='hold') {
    const scope = teamSelect(['seat','task','subtree'].map(k=>[k,tt('hold_'+k)]),'subtree');
    const status = teamText('');
    const release = ()=>!!run.holds?.[seat.id+'-'+scope.value];
    scope.onchange = ()=>{status.textContent = tt(release()?'release':'freeze');};
    scope.onchange();
    body.append(teamLabel(seat.id,scope),status);
    prepare = ()=>({seat:seat.id,scope:scope.value,release:release()});
  } else {
    const limits = ['seats','hires','depth','reports','returns'].map(k=>[k,
      teamNumber(run.limits?.[k]??'',1000000,['returns','hires'].includes(k)?0:1)]);
    body.append(teamNote(tt('limitHint')),h('div',{class:'api-grid'},limits.map(([key,field])=>teamLabel(tt('limit_'+key),field))));
    prepare = ()=>Object.fromEntries(limits.map(([key,field])=>[key,field.value===''?null:teamInt(field)]));
  }
  const dlg = modal(tt('edit_'+action),body);
  body.append(teamLabel(tt('reason'),reason),teamBtn(tt('preview'),async()=>{
    if (!reason.reportValidity()) return;
    const plan = await teamApi('amend-preview',{id:state.id,revision:state.revision,action,reason:reason.value,...prepare()});
    const {token,...summary} = plan;
    const panel = teamBox(wsJSON(summary));
    const review = modal(tt('edit_'+action),panel);
    panel.append(teamBtn(tt('amendConfirm'),async()=>{
      await teamApi('amend',{token}); review.close(); dlg.close(); await refresh();
    },'primary'));
  },'primary'));
}

function wsRepeat(state, profile, note, reload, native=false) {
  const calls = teamNumber(2,50), seconds = teamNumber(120,600,10);
  const tools = state.tools.map(k=>[k,h('input',{type:'checkbox',checked:wsRead.includes(k)})]);
  const body = teamBox(teamNote(tt('repeatHint'),true),teamRow(teamLabel(tt('max'),calls),teamLabel(tt('batchSeconds'),seconds)),
    h('div',{class:'ws-grid'},tools.map(([k,box])=>teamTick(box,wsTitle(k)))));
  const dlg = modal(tt('wsRepeat'),body);
  body.append(teamBtn(tt('preview'),async()=>{
    const data = {id:state.id,revision:state.revision,profile,note,native,calls:teamInt(calls),
      seconds:teamInt(seconds),tools:tools.filter(([,b])=>b.checked).map(([k])=>k)};
    const ctx = await wsApi('repeat-preview',data);
    const panel = teamBox(teamCard(ctx.card),teamNote(tt('repeatHint'),true),wsJSON(data),wsJSON(ctx.checks),ctx.functions?.length?wsJSON(ctx.functions):'',
      h('pre',{class:'team-prompt'},wsVisible(ctx.prompt)));
    const review = modal(tt('wsRepeat'),panel);
    let stopped = false;
    const stop = async()=>{ stopped=true; await wsApi('stop',{id:state.id}); };
    const start = teamBtn(tt('batchStart'),async()=>{
      review.addEventListener('close',stop,{once:true});
      const status = teamText('');
      panel.replaceChildren(teamBtn(t('stop'),stop,'danger'),status);
      let token = ctx.token, out;
      try {
        while (token && !stopped && review.open) {
          out = await wsApi('repeat',{token});
          token = out.next;
          const {next:unused,token:pending,...evidence} = out;
          status.append(wsJSON(evidence));
          if (pending && !out.held) {
            panel.append(teamBtn(tt('wsExecute'),async()=>{
              const result = await wsApi('confirm',{token:pending});
              review.close(); await reload(result);
            },'primary'));
          }
        }
      } catch (e) { status.append(teamNote(teamError(e),true)); }
      finally { dlg.close(); await reload(); }
    },'primary');
    panel.append(start);
  }));
}

function wsCombine(binding, copies, show) {
  const fields = h('div',{class:'form'});
  const rows = [];
  const add = ()=>{
    const id = h('input',{type:'text',dir:'ltr',value:copies[rows.length]?.id||''});
    const version = h('input',{type:'text',dir:'ltr',value:copies[rows.length]?.current||'V1'});
    rows.push(()=>({id:id.value.trim(),version:version.value.trim()}));
    fields.append(teamRow(teamLabel(tt('wsCopyID'),id),teamLabel(tt('wsVersionLabel'),version)));
  };
  add();
  const reason = h('textarea',{rows:2});
  const body = teamBox(teamNote(tt('wsMergeHint')),fields,teamBtn(tt('wsMoreInput'),add,'small'),
    teamLabel(tt('reason'),reason));
  const dlg = modal(tt('wsMerge'),body);
  async function preview(data) {
    const plan = await wsApi('merge-preview',data);
    const panel = teamBox(plan.conflicts.length?teamNote(tt('wsConflict')+' '+plan.conflicts.join(', '),true):'',
      !plan.equivalentChecks?teamNote(tt('wsDifferent'),true):'',teamDetail(tt('wsManifest'),wsJSON(plan.plan),wsJSON(plan.sources)),
      h('pre',{class:'team-prompt',dir:'ltr'},wsVisible(plan.page.content||tt('wsUnchanged'))));
    const review = modal(tt('wsMerge'),panel);
    if(plan.conflicts.length){
      panel.append(teamNote(tt('wsResolveHelp'),true));
      const decisions=plan.conflicts.map(path=>{
        const pick=teamSelect([['','—'],...Object.entries(plan.choices[path]).map(([id,v])=>
          [id,id+' · '+(v.deleted?wsTitle('delete_file'):v.digest.slice(0,12))])],'');
        pick.required=true;
        panel.append(teamLabel(path,pick));
        return [path,pick];
      });
      panel.append(teamBtn(tt('preview'),async()=>{
        if(!decisions.every(([,field])=>field.reportValidity()))return;
        const resolutions=Object.fromEntries(decisions.map(([path,pick])=>[path,
          {id:pick.value,digest:plan.choices[path][pick.value].digest}]));
        await preview({...data,resolutions});review.close();
      },'primary'));
    }
    if (plan.cursor) panel.append(teamBtn(tt('more'),async()=>{await preview({cursor:plan.cursor});review.close();}));
    if (plan.token) panel.append(teamBtn(tt('wsCreate'),async()=>{
      const result = await wsApi('merge',{token:plan.token});
      review.close(); dlg.close(); await show(result.id);
    },'primary'));
  }
  body.append(teamBtn(tt('preview'),()=>preview({binding,inputs:rows.map(fn=>fn()),reason:reason.value}),'primary'));
}
