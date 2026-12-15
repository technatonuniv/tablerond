/* Read-only views use the latest already-fetched revision and never renew a controller. */
'use strict';
const statValue = n => n==null ? tt('unknown') : typeof n==='number'&&!Number.isInteger(n)?n.toFixed(3):String(n);
const statRange = (v,format=statValue) => v ? v.map(n=>n==null?tt('unknown'):format(n)).join(' – ') : tt('unknown');
const teamStats = rows => h('div',{class:'team-stats'},rows.map(([key,value])=>
  h('div',{},h('bdi',{},statValue(value)),h('small',{},tt(key)))));

function teamForecast(value) {
  if (!value) return teamNote(tt('needSamples'));
  return teamBox(teamStats([['usage',statRange(value.calls)],['cost',statRange(value.cost,teamCost)],
    ['tokens',statRange(value.tokens)],['seconds',statRange(value.seconds)],['waiting',statRange(value.waiting)]]),
    teamText(tt('samples')+' · '+value.samples+' · '+tt('mem_'+value.confidence)),
    teamNote(tt('forecastHint')),value.risks.map(k=>teamNote(tt(k),true)));
}

function usagePanel(data) {
  return teamStats([['usage',data.calls],['tokens',data.tokens],['unknownUsage',data.unknown],
    ['cost',teamCost(data.unpriced===data.calls?null:data.cost)],['unpriced',data.unpriced],
    ['personSeconds',data.participantSeconds],['activeSeconds',data.activeSeconds]]);
}

function teamInsights(state) {
  const {analytics,run} = state;
  const body = teamBox(teamText(state.name+' · '+run.id),usagePanel(analytics.actual),
    teamStats([['seconds',analytics.actual.elapsed],['waiting',analytics.actual.waiting],
      ['limit_returns',analytics.actual.returns],['firstPass',analytics.latest.firstPass+' / '+analytics.latest.samples]]),
    teamDetail(tt('forecastStart'),teamForecast(analytics.initial)),teamDetail(tt('forecastNow'),teamForecast(analytics.latest)),
    teamNote(tt('estimateHint')),analytics.recommendations.map(k=>teamText(tt(k))));
  for (const [dimension,groups] of Object.entries(analytics.groups))
    body.append(teamDetail(tt('by_'+dimension),Object.entries(groups).map(([name,value])=>teamBox(
      h('strong',{},dimension==='purpose'||dimension==='effort'?tt(name):name),usagePanel(value)))));
  if (run.optimization?.length) body.append(teamDetail(tt('optimize'),wsJSON(run.optimization)));
  if (run.staffingHistory?.length) body.append(teamDetail(tt('fallback'),wsJSON(run.staffingHistory)));
  for(const [id,cohort] of Object.entries(analytics.alternatives)) {
    body.append(teamDetail(tt('alternatives')+' · '+id,cohort.recommendation?wsJSON(cohort.recommendation):
      teamNote(tt('evidenceLimit')),cohort.rows.map(wsJSON)));
  }
  body.append(teamDetail(tt('policy_operations'),wsJSON(run.operations||[])));
  modal(tt('insights'),body);
}

function teamObserver(state) {
  const {run,analytics} = state;
  const events = [...run.events].reverse();
  const person = seat=>{
    const inputs = Object.values(run.seats).filter(s=>s.parent===seat.id).map(s=>s.id);
    const outcome = run.submissions[seat.id];
    const held = run.frozen.includes(seat.id) || Object.values(run.holds||{}).some(scope=>scope.includes(seat.id));
    const status = held?'frozen':outcome?'submitted':run.attempts.some(a=>a.seat===seat.id && a.status==='active')?'active':
      state.ready.some(([id])=>id===seat.id)?'ready':'unfinished';
    return teamDetail([seat.id,tt(seat.grade),seat.profile,tt(status)].join(' · '),
      teamText(tt('manager')+' · '+seat.parent+'\n'+seat.task),
      teamText(tt('after')+' · '+[...new Set([...inputs,...(seat.after||[])])].join(', ')),
      analytics.groups.member[seat.id] && usagePanel(analytics.groups.member[seat.id]),
      wsJSON(run.attempts.filter(a=>a.seat===seat.id)),outcome && wsJSON(outcome));
  };
  const reasons = events.map(e=>{
    const attempt = run.attempts.find(a=>a.id===e.attempt);
    const detail = Number.isInteger(e.decision)?run.decisions[e.decision]:null;
    return teamDetail([new Date(e.time*1000).toLocaleString(LANG),e.actor,tt(e.action)].join(' · '),
      teamText(tt('reason')+' · '+(e.reason||detail?.reason||attempt?.error||tt('unknown'))),
      wsJSON({event:e,decision:detail,usage:attempt?.usage,evidence:attempt?.reply}));
  });
  const body = teamBox(teamText(state.name+' · '+run.id),teamNote(tt('observeHint')),
    teamStats(Object.entries(analytics.inbox)),teamText(run.objective),Object.values(run.seats).map(person),
    teamDetail(tt('memoryTitle'),wsJSON(run.memory||[])),teamDetail(tt('review'),wsJSON(run.candidates),wsJSON(run.findings)),
    teamDetail(tt('meetings'),wsJSON(run.meetings)),teamDetail(tt('ws_compare'),wsJSON(run.comparisonHistory||[])),
    teamDetail(tt('coverage'),wsJSON(state.coverage)),teamDetail(tt('policy_operations'),wsJSON(run.operations||[])),
    teamDetail(tt('decisions'),wsJSON(run.decisions)),teamDetail(tt('why'),reasons));
  modal(tt('observe'),body);
}

function teamInbox(state) {
  const {analytics,run} = state;
  const entries = Object.entries(analytics.inbox);
  const preference = key=>'team-notify-'+key;
  const display = entries.map(([key,value])=>{
    const options = teamSelect(['now','group','log'].map(k=>[k,tt('notify_'+k)]),store.get(preference(key),'group'));
    options.onchange = ()=>store.set(preference(key),options.value);
    return teamLabel(tt(key)+' · '+value,options);
  });
  const open = run.findings.filter(f=>!run.resolutions.some(r=>r.version===state.delivery?.version && r.key===f.id));
  const pending = run.objections.filter(o=>!o.resolution);
  const focus=seat=>teamBtn(seat,()=>{
    dialog.close();
    const card=document.getElementById('team-seat-'+seat);
    if(card){card.scrollIntoView({block:'center'});card.querySelector('button')?.focus({preventScroll:true});}
  },'small');
  const grouped=new Map();
  for(const row of Object.values(run.receipts||{}))if(row.outcome.status==='needsOwner'){
    const name=JSON.stringify([row.request.action,row.request.arguments]);
    if(!grouped.has(name))grouped.set(name,[]);
    grouped.get(name).push(row);
  }
  const box = teamBox(teamNote(tt('inboxHint')),h('div',{class:'api-grid'},display),
    [...grouped.values()].map(rows=>teamDetail(rows[0].request.action+' × '+rows.length,wsJSON(rows[0].request.arguments),
      teamRow([...new Set(rows.map(r=>r.actor))].map(focus)))),
    Object.entries(run.signals||{}).map(([id,s])=>teamRow(focus(id),teamNote(tt(s.reason),true))),
    open.map(f=>teamRow(focus(f.seat),teamNote(f.criterion+' · '+f.evidence,true))),
    pending.map(o=>teamNote(o.seat+' · '+o.conflict,true)),teamDetail(tt('history'),wsJSON(run.events)));
  const dialog=modal(tt('inbox'),box);
}

const inboxSeen = new Map();
function inboxSummary(state) {
  const items = state.analytics.inbox;
  const rows = [];
  for (const [key,count] of Object.entries(items)) {
    const mode = store.get('team-notify-'+key,'group');
    const marker = state.run.id+'/'+key;
    if (count && mode==='now' && (inboxSeen.get(marker)??0)<count) toast(tt(key)+' · '+count);
    inboxSeen.set(marker,count);
    if (count && (mode!=='log'||['decision','critical'].includes(key))) rows.push(tt(key)+' '+count);
  }
  return teamBtn(tt('inbox')+(rows.length?' · '+rows.join(' / '):''),()=>teamInbox(state),'small');
}
