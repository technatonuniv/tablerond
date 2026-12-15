/* Read-only Team workspace. No saved browser grants. Every dispatch starts in an exact preview. */
'use strict';

const teamApi = (route, body) => api('/api/team/' + route, body);
const teamBtn = (label, run, cls = '') => h('button', { type:'button', class:'btn ' + cls, onclick:async e => {
  const button = e.currentTarget;
  button.disabled = true;
  try { await run(); } catch (error) {
    const dialog = button.closest?.('dialog');
    if (dialog?.open) {
      dialog.querySelector('.team-action-error')?.remove();
      const notice = h('div',{class:'error team-action-error',role:'alert'},teamError(error));
      button.insertAdjacentElement('afterend',notice);
      notice.scrollIntoView({block:'nearest'});
    } else toast(teamError(error), 6000);
  }
  finally { button.disabled = false; }
}}, label);
const teamError = error => Object.hasOwn(TEAM_TEXT, error.message) ? tt(error.message) : tt('teamError');
const teamRow = (...parts) => h('div', {class:'field-row wrap'}, parts);
const teamLabel = (label, control) => h('label', {class:'team-label'}, h('span', {}, label), control);
const teamSelect = (pairs, selected) => h('select', {}, pairs.map(([key, title]) =>
  h('option', {value:key, selected:key === selected}, title)));
const teamNote = (value, warning=false) => h('div', {class:'notice' + (warning ? ' warn' : '')}, value);
const teamText = value => h('div', {class:'team-text', dir:'auto'}, value);
const teamDetail = (title, ...parts) => h('details', {class:'team-details'}, h('summary', {}, title), ...parts);
const teamList = value => value.split(/\r?\n/).map(x => x.trim()).filter(Boolean);
const teamSource = f => teamDetail(f.source?.startsWith('D') ? tt('decision') + ' · ' + f.text.slice(0,90) : f.name,teamText(f.text));
const teamCost = price => price == null ? tt('unknown') : '$' + usdText(price / 1e12);

function localReport(state) {
  const {run, usage, delivery} = state;
  const lines = [state.name, run.id, tt(run.status), '', tt('objective'), run.objective,
    tt('exclusions'), run.exclusions || '—', '', tt('checklist')];
  for (const [id, criterion] of Object.entries(run.criteria)) {
    const proof=state.coverage?.[id];
    lines.push(id + ' · ' + criterion, run.submissions.S1?.evidence[id] || tt('unverified'));
    if(proof)lines.push(Object.keys(proof.assignments).join(', ')+' · '+(proof.source||run.id),
      proof.reason?tt(proof.reason):'');
  }
  lines.push('', tt('report'), run.submissions.S1?.report || tt('unfinished'));
  if (delivery) {
    lines.push(delivery.version, tt('review') + ' · ' + tt(delivery.review));
    for (const [seat, item] of Object.entries(run.submissions)) {
      if (item.verdict) lines.push(seat + ' · ' + tt(item.verdict) + ' · ' + item.evidence);
    }
    for (const finding of run.findings) {
      const decision = run.resolutions.find(r => r.version === delivery.version && r.key === finding.id);
      lines.push(finding.id + ' · ' + finding.criterion + ' · ' + finding.evidence,
        decision ? tt(decision.waive ? 'waived' : 'rechecked') + ' · ' + decision.reason : tt('hold'));
    }
  }
  lines.push('', tt('usage') + ' · ' + usage.calls, tt('tokens') + ' · ' + usage.tokens,
    tt('unknownUsage') + ' · ' + usage.unknown, tt('cost') + ' · ' + teamCost(usage.unpriced === usage.calls ? null : usage.cost),
    tt('unpriced') + ' · ' + usage.unpriced, '', tt('nextStep'));
  if (run.status === 'paused') lines.push(tt('pausedHint'));
  for (const [seat, mode] of state.ready) lines.push(seat + ' · ' + tt(mode));
  for (const item of run.objections.filter(x => !x.resolution)) lines.push(item.seat + ' · ' + tt('objection'));
  if (state.ownerVote) lines.push(tt('vote'));
  if(state.resources)lines.push(tt('policyCapacity'),JSON.stringify(state.resources));
  if(run.selection)lines.push(tt('selected'),run.selection.key,run.selection.version);
  for(const entry of (run.sources||[]).filter(x=>x.workspace)) lines.push(tt('workspace'),entry.workspace,entry.version);
  for(const x of Object.values(run.candidatesByCopy||{}))
    for(const a of x.artifacts||[])lines.push(a.snapshot+' · '+a.sha256);
  for(const id of [...(run.frozen||[]),...Object.values(run.holds||{}).flat()])lines.push(tt('hold')+' · '+id);
  for(const [seat,x] of Object.entries(run.signals||{}))lines.push(seat+' · '+tt(x.reason));
  if (delivery?.ready && !delivery.accepted && run.status !== 'stopped') lines.push(tt('accept'));
  return lines.join('\n');
}

function downloadTeamReport(state) {
  const blob = new Blob([localReport(state)], {type:'text/plain;charset=utf-8'});
  const url = URL.createObjectURL(blob);
  const link = h('a', {href:url,download:'Tablerond-' + state.run.id + '.txt'});
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}

function teamCard(card) {
  const cli = card.transport === 'cli';
  const proofLabel = evidence=>tt('toolProtocol')+' · '+tt('proof_'+evidence.protocol)+
    (evidence.checked?' · '+new Date(evidence.checked*1000).toLocaleString(LANG):'');
  const proof=card.proof&&teamText(proofLabel(card.proof));
  const lines = [card.model, card.effort, card.transport, card.platform, card.installed].filter(Boolean).join(' · ');
  return h('section', {class:'team-connection'},
    teamRow(h('strong', {}, card.name), h('span', {class:'badge'}, tt(card.status))),
    h('div', {}, lines),
    card.destination && h('div', {class:'team-path', dir:'ltr'}, card.destination),
    cli ? h('div', {class:'muted'}, tt('noCli')) : h('div', {class:'muted'}, tt('neutral')),
    !cli && card.proof && teamRow(proof,
      teamBtn(tt('probe'),()=>teamProbe({profile:card.id},value=>{card.proof=value;proof.textContent=proofLabel(value);}), 'small')),
    !cli && card.rule && h('div', {}, apiScope(card.rule)),
    !cli && card.transport !== 'demo' && h('small', {class:'muted'}, tt('resultUnknown')),
    card.evidence && h('small', {}, tt('verifiedReply') + ' · ' + new Date(card.evidence * 1000).toLocaleString(LANG)),
    cli && h('span', {}, tt('auth') + ' · ' + (card.auth == null ? tt('unknown') : card.auth ? t('signedIn') : t('signedOut'))),
    !cli && card.remaining != null && h('span', {}, tt('remaining') + ' · ' + card.remaining),
    cli && card.update && teamBtn(releaseSummary(card.update), openUpdates, 'small ghost'));
}

function teamRoster(box, members, profiles, fixed) {
  const grades = ['architect','senior','middle','junior'];
  const draw = () => {
    box.replaceChildren();
    members.forEach((seat, index) => {
      const id = 'S' + (index + 1);
      const parentOptions = seat.grade === 'architect' || seat.grade === 'auditor' ? [['owner', tt('owner')]] :
        members.slice(0, index).flatMap((p, i) => {
          const can = seat.grade === 'expert' ? p.grade === 'auditor' :
            grades.includes(p.grade) && grades.indexOf(p.grade) < grades.indexOf(seat.grade);
          return can ? [['S' + (i + 1), 'S' + (i + 1) + ' · ' + tt(p.grade)]] : [];
        });
      if (!parentOptions.some(([key]) => key === seat.parent)) seat.parent = parentOptions[0]?.[0] || '';
      const grade = teamSelect((index ? [...grades.slice(1),'auditor','expert'] : ['architect']).map(g => [g,tt(g)]), seat.grade);
      const parent = teamSelect(parentOptions, seat.parent);
      const opts = profiles.map(p => [p.id, p.name + ' · ' + p.model]);
      if (!seat.profile) opts.unshift(['',tt('chooseProfile')]);
      if (seat.profile && !profiles.some(p => p.id === seat.profile)) opts.unshift([seat.profile,tt('unavailable')]);
      const profile = teamSelect(opts, seat.profile);
      seat.profile = profile.value;
      grade.disabled = fixed || index === 0;
      parent.disabled = fixed || parentOptions.length <= 1;
      profile.disabled = fixed;
      grade.onchange = () => { seat.grade = grade.value; draw(); };
      profile.onchange = () => { seat.profile = profile.value; };
      parent.onchange = () => { seat.parent = parent.value; };
      const specialty = h('input', {type:'text', maxlength:120, disabled:fixed, value:seat.specialty || '',
        oninput:e => { seat.specialty = e.target.value; }});
      const task = h('input', {type:'text', maxlength:2000, value:seat.task || '',
        required:!['architect','auditor'].includes(seat.grade), oninput:e => { seat.task = e.target.value; }});
      const remove = !fixed && index > 0 && iconBtn('trash', tt('removeSeat') + ' ' + id, () => {
        members.splice(index, 1);
        for (const other of members) {
          if (other.parent === id) other.parent = '';
          else if (Number(other.parent.slice(1)) > index + 1) other.parent = 'S' + (Number(other.parent.slice(1)) - 1);
        }
        draw();
      });
      box.append(h('section', {class:'team-seat'},
        teamRow(h('bdi', {class:'badge'}, id), h('b', {}, tt(seat.grade)), remove),
        h('div', {class:'api-grid'}, teamLabel(tt('grade'), grade), teamLabel(tt('parent'), parent), teamLabel(tt('profile'), profile)),
        h('div', {class:'api-grid'}, teamLabel(tt('specialty'), specialty), teamLabel(tt('task'), task))));
    });
    if (!fixed) box.append(teamBtn(tt('add'), () => {
      members.push({grade:'senior',parent:'S1',profile:profiles[0]?.id || '',specialty:''});
      draw();
    }, 'small'));
  };
  draw();
}

function discussionInputs(host) {
  let project, chat, revision = 0, selected = {};
  const reset = id => {
    ++revision;
    project = id;
    chat = '';
    selected = {};
    const chats = S.tree.projects.find(p => p.id === id)?.chats || [];
    host.replaceChildren();
    if (!chats.length) return;
    const select = teamSelect([['',tt('none')],...chats.map(c => [c.key,c.title])],'');
    const list = h('div', {class:'team-imports'});
    const load = async (offset=0) => {
      const seq = revision;
      try {
        const page = await teamApi('inputs?project=' + encodeURIComponent(project) +
          '&chat=' + encodeURIComponent(chat) + '&offset=' + offset);
        if (seq !== revision) return;
        if (!offset) list.append(teamNote(tt(page.items.length ? 'inputHint' : 'noInputs')));
        for (const item of page.items) {
          const box = h('input', {type:'checkbox', onchange:e => {
            if (e.target.checked) selected[item.key] = item.version;
            else delete selected[item.key];
          }});
          list.append(h('label',{},box,h('span',{},tt(item.kind) + ' · ' + item.label)));
        }
        if (page.next != null) {
          const more = teamBtn(tt('more'), () => { more.remove(); return load(page.next); }, 'small');
          list.append(more);
        }
      } catch (e) { if (seq === revision) list.append(teamNote(teamError(e),true)); }
    };
    select.onchange = () => {
      ++revision;
      chat = select.value;
      selected = {};
      list.replaceChildren();
      if (chat) load();
    };
    host.append(teamLabel(tt('inputs'),select),list);
  };
  return {reset, value:() => Object.keys(selected).length ? {chat,items:selected} : undefined};
}

function teamSetup(root, catalog, prior=null, reuse=false) {
  S.teamProject = '';
  renderPanel(true);
  const profiles = catalog.connections.filter(p => p.transport !== 'cli');
  const members = prior ? prior.roster.map(s => ({...s})) : [{grade:'architect',parent:'owner',profile:profiles[0]?.id || '',specialty:''}];
  const name = h('input', {type:'text', maxlength:80, required:true, disabled:reuse, value:reuse ? prior.name : ''});
  const project = teamSelect([['',tt('textOnly')], ...S.tree.projects.map(p => [p.id,p.name])], '');
  const objective = h('textarea', {rows:3, required:true, maxlength:12000});
  const exclusions = h('input', {type:'text', maxlength:4000});
  const criteria = h('textarea', {rows:2, required:true});
  const files = h('textarea', {rows:2, dir:'ltr'});
  const imports = h('div',{});
  const sources = discussionInputs(imports);
  const fileBox = h('div', {hidden:true}, teamLabel(tt('files'), files), h('small', {class:'muted'}, tt('fileHint')),imports);
  project.onchange = () => {
    fileBox.hidden = !project.value; files.value = '';
    S.teamProject = project.value;
    sources.reset(project.value);
    renderPanel(true);
  };
  const priorReview = prior?.run?.review;
  if(prior?.imported){
    name.value=prior.name;
    objective.value=prior.objective;
    exclusions.value=prior.exclusions;
    criteria.value=prior.criteria.join('\n');
  }
  const policy=policyEditor(profiles,{},true);
  const level = teamSelect([0,1,2,3,4].map(n => [String(n), tt(n ? 'level'+n : 'optional')]), String(priorReview?.level || 0));
  const rule = teamSelect(['majority','unanimous','fixed','arbitration'].map(k => [k,tt(k)]), priorReview?.rule || 'majority');
  const threshold = h('input', {type:'number', min:1, value:priorReview?.threshold || 1});
  const thresholdLabel = teamLabel(tt('threshold'), threshold);
  const reviewHint = h('div', {class:'muted', hidden:true}, tt('panelHint'));
  const adjust = () => {
    rule.disabled = +level.value < 2;
    if (rule.disabled) rule.value = 'majority';
    thresholdLabel.hidden = rule.value !== 'fixed';
    reviewHint.hidden = +level.value < 2;
  };
  level.onchange = rule.onchange = adjust;
  adjust();
  const allowance = h('input', {type:'number', required:true, min:1, max:1000000, value:catalog.allowance});
  const unlimited = h('input', {type:'checkbox', onchange:e => { allowance.disabled = e.target.checked; }});
  const seats = h('div', {class:'form'});
  teamRoster(seats, members, profiles, reuse);
  const issue = h('div', {class:'error', role:'alert'});
  const send = h('button', {type:'submit', class:'btn primary', disabled:!profiles.length}, tt('preflight'));
  const missing = teamNote(tt('noApi'), true);
  missing.hidden = !!profiles.length;
  const updateProfiles = teamBtn(tt('reloadProfiles'), async () => {
    const updated = await teamApi('catalog?project=' + encodeURIComponent(project.value));
    profiles.splice(0, profiles.length, ...updated.connections.filter(p => p.transport !== 'cli'));
    if(!prior)for (const member of members) if (!member.profile && profiles.length) member.profile = profiles[0].id;
    teamRoster(seats, members, profiles, reuse);
    missing.hidden = !!profiles.length;
    send.disabled = !profiles.length;
  }, 'small ghost');
  const form = h('form', {class:'card form'},
    h('div', {class:'api-grid'}, teamLabel(tt('name'),name),teamLabel(tt('project'),project)),
    teamLabel(tt('objective'),objective), teamLabel(tt('criteria'),criteria),
    teamDetail(tt('advanced'),teamLabel(tt('exclusions'),exclusions), fileBox),
    teamRow(h('h3', {}, tt('roster')),updateProfiles), seats, missing,policy.box,
    h('div', {class:'api-grid'}, teamLabel(tt('review'),level),teamLabel(tt('rule'),rule),thresholdLabel),
    reviewHint, teamRow(teamLabel(tt('max'),allowance), h('label', {class:'toggle'}, unlimited,tt('unlimited'))),
    issue,teamRow(send, teamBtn(t('cancel'), () => renderTeams(), 'ghost')));
  form.onsubmit = async event => {
    event.preventDefault();
    send.disabled = true;
    issue.textContent = '';
    try {
      const data = {name:name.value, project:project.value, discussion:sources.value(), roster:members.map(({task,...seat}) => seat),
        brief:{objective:objective.value, exclusions:exclusions.value, criteria:teamList(criteria.value),
          assignments:members.map(s => s.task || ''), files:teamList(files.value), allowance:unlimited.checked ? null : +allowance.value,
          review:{level:+level.value, rule:rule.value, threshold:rule.value === 'fixed' ? +threshold.value : null},
          language:LANG === 'ru' ? 'ru' : 'en'}};
      if (reuse) Object.assign(data, {team:prior.id, revision:prior.revision});
      policy.apply(data);
      if (!data.brief.review.level && members.some(m => m.grade === 'auditor')) data.brief.review.rule = 'advisory';
      const result = await teamApi('preflight', data);
      if (!root.isConnected) return;
      const warning = h('div', {class:'error', role:'alert'});
      const body = h('div', {class:'api-editor'}, teamNote(tt('launchHint')),
        teamText(data.brief.objective), teamText(data.brief.criteria.join('\n')),
        h('strong', {}, tt('minimum') + ' · ' + result.minimum),
        teamDetail(tt('forecastStart'),teamForecast(result.forecast)),
        !!result.uncovered?.length && teamNote(tt('uncovered')+' · '+result.uncovered.join(', '),true),
        result.mandate && teamDetail(tt('policyCurrent'),wsJSON(result.mandate),wsJSON(result.jobs)),
        result.baseline && teamDetail(tt('wsBase'),wsJSON(result.baseline)),
        data.brief.review.rule === 'advisory' && teamNote(tt('advisory')),
        data.brief.allowance != null && result.minimum > data.brief.allowance && teamNote(tt('plannedPause'),true),
        result.cards.map((card,i) => h('div', {}, h('strong',{},'S' + (i+1) + ' · ' + tt(members[i].grade)), teamCard(card))),
        teamDetail(tt('connections') + ' · CLI', catalog.connections.filter(c => c.transport === 'cli').map(teamCard)),
        result.materials.map(teamSource), result.partialToken && teamNote(tt('partialHint'),true),
        result.issues.map(x => teamNote(x.seat + ' · ' + tt(x.reason),true)), warning);
      const ticket = result.token || result.partialToken;
      modal(tt('preflight'), body, !ticket ? [] : [{label:tt(result.partialToken ? 'partial' : 'launch'), cls:'primary', run:async dlg => {
        const submit = dlg.querySelector('.primary');
        submit.disabled = true;
        try {
          const saved = await teamApi('launch',{token:ticket,partial:!!result.partialToken});
          go('#/teams/' + saved.id);
        } catch (e) { warning.textContent = teamError(e); return false; }
      }}]);
    } catch (e) { issue.textContent = teamError(e); }
    finally { send.disabled = false; }
  };
  root.replaceChildren(h('h2', {}, tt(reuse ? 'repeat' : prior ? 'template' : 'create')),
    teamNote(prior ? tt('templateHint') : tt('caution')), form);
  root.parentElement.scrollTop = 0;
  (reuse ? objective : name).focus();
}

async function teamPreview(state, seat, mode, refresh, note) {
  const data = await teamApi('preview', {id:state.id,revision:state.revision,seat,mode,note});
  if (S.route.id !== state.id) return;
  const error = h('div', {class:'error', role:'alert'});
  modal(tt('exact') + ' · ' + seat, h('div', {class:'api-editor'}, teamCard({...data.card,evidence:data.evidence}),
    h('strong', {}, tt('reservation') + ' · ' + teamCost(data.reserve)),
    h('pre', {class:'team-prompt',dir:'auto'},wsVisible(data.prompt)),error), [{
    label:tt(S.meta.demo ? 'simulate' : 'send'), cls:'primary',
    run:async dlg => {
      dlg.querySelector('.primary').disabled = true;
      try { await teamApi('dispatch',{token:data.token}); await refresh(); }
      catch (e) { error.textContent = teamError(e); return false; }
    }
  }]);
}

const collapsedTeams=new Set();
function teamWorkspace(root, catalog, state, refresh, setup) {
  const {run, usage, delivery} = state;
  const closed = ['accepted','stopped'].includes(run.status);
  const control = async (action, extra={}) => {
    await teamApi('control', {id:state.id, run:run.id, revision:state.revision, action, ...extra});
    await refresh();
  };
  const decision = (label, action, extra={}, fields=[], prepare=null, reasonKey='reason') => teamBtn(label, () => {
    const reason = h('textarea', {rows:3, required:true, maxlength:4000});
    const error = h('div', {class:'error',role:'alert'});
    modal(label, h('div', {class:'api-editor'}, fields, teamLabel(tt(action === 'agreement' ? 'terms' : reasonKey), reason), error),
      [{label, cls:'primary', run:async dlg => {
        if (!reason.reportValidity()) return false;
        const submit = dlg.querySelector('.primary');
        submit.disabled = true;
        try { await control(action, {...extra, [reasonKey]:reason.value, ...(prepare ? prepare() : {})}); }
        catch (e) { error.textContent = teamError(e); submit.disabled = false; return false; }
      }}]);
  }, 'small');
  const top = teamRow(teamBtn('← ' + tt('teams'), () => go('#/teams'), 'small ghost'),
    teamBtn(tt('refresh'), refresh, 'small ghost'),teamBtn(tt('template'), () => setup(false), 'small'));
  top.append(teamBtn(tt('saveReport'), () => downloadTeamReport(state), 'small'));
  top.append(teamBtn(tt('archiveTitle'), () => teamArchives(state), 'small'));
  top.append(teamBtn(tt('observe'),()=>teamObserver(state),'small'),teamBtn(tt('insights'),()=>teamInsights(state),'small'));
  if (state.current && closed && !run.active) top.append(teamBtn(tt('repeat'), () => setup(true),'small primary'));
  if (state.runs.length > 1) {
    const runs = teamSelect(state.runs.map((r,i) => [r.id,(i+1) + ' · ' + r.objective]), run.id);
    runs.onchange = () => go('#/teams/' + state.id + '/' + runs.value);
    top.append(teamLabel(tt('history'),runs));
  }
  const commands = teamRow(h('strong', {}, tt(run.active ? 'active' : run.status)),
    h('span', {}, tt('remaining') + ' · ' + (run.remaining ?? '∞')));
  commands.classList.add('team-controls');
  commands.append(inboxSummary(state));
  if (state.recovery) {
    commands.append(teamNote(tt(run.active ? 'recoverHint' : 'restart'),true),
      teamBtn(tt(run.active ? 'recover' : 'claim'), () => control('recover')));
  } else if (state.current && !state.controls && !closed) {
    commands.append(teamNote(tt('teamController')),teamBtn(t('stop'), () => confirm(tt('stopConfirm')) && control('stop'),'small danger'));
  } else if (state.current && !closed) {
    if (!run.active) top.append(teamBtn(tt('handover'), () => control('handover'), 'small ghost'));
    if (run.status === 'ready') commands.append(teamBtn(t('pause'), () => control('pause'), 'small'));
    else if (!run.active && run.remaining !== 0) commands.append(teamBtn(t('resume'), () => control('resume'),'small'));
    if (!run.active && run.remaining === 0) {
      const amount = h('input', {type:'number', min:1, required:true, class:'num', value:run.allowance || 1, 'aria-label':tt('max')});
      commands.append(amount, teamBtn(tt('continue'), () => amount.reportValidity() && control('continue',{amount:+amount.value}),'small'));
    }
    commands.append(teamBtn(t('stop'), () => confirm(tt('stopConfirm')) && control('stop'), 'small danger'));
  }
  const stats = [[tt('usage'),usage.calls],[tt('tokens'),usage.tokens],
    [tt('cost'),teamCost(usage.calls && usage.unpriced === usage.calls ? null : usage.cost)],
    [tt('unknownUsage'),usage.unknown],[tt('unpriced'),usage.unpriced]];
  const brief = h('section', {class:'card form'},teamText(run.objective),
    run.exclusions && teamText(tt('exclusions') + ' · ' + run.exclusions),
    h('div', {}, h('strong', {}, tt('checklist')), Object.entries(run.criteria).map(([k,v]) => teamText(k + ' · ' + v))),
    run.sources.map(teamSource),
    ...Object.entries(run.skipped||{}).map(([key,reason])=>teamNote(key+' · '+tt('skipped')+' · '+tt(reason),true)),
    !!run.initialIssues?.length && teamDetail(tt('launchIssues'),
      run.initialIssues.map(x => teamNote(x.seat + ' · ' + tt(x.reason),true))),
    run.plan && teamDetail(tt('plan'),teamText(run.plan)));
  const directory = h('section', {class:'card form'}, h('h3', {}, tt('roster')));
  const canEdit = state.current && state.controls && !closed && !state.recovery && !run.active && !state.writing.length;
  if (run.pauseReason && run.status==='paused')commands.append(teamNote(tt(run.pauseReason),true));
  if (state.writing.length) commands.append(teamNote(tt('workspace')+' · '+state.writing.join(', ')));
  if (run.recoveryCheck) brief.append(teamDetail(tt('recover'),wsJSON(run.recoveryCheck)));
  if (run.checkpoints?.length) brief.append(teamDetail(tt('archiveTitle'),wsJSON(run.checkpoints)));
  if (canEdit) directory.append(governance(state,catalog,refresh));
  if (canEdit || (closed && run.memory?.length))
    directory.append(teamBtn(tt('memoryTitle'),()=>teamMemory(state,refresh),'small'));
  if (canEdit) {
    if (run.status==='ready' && state.ready.length)
      commands.append(teamBtn(tt('batch'),()=>teamBatch(state,refresh),'small primary'));
    directory.append(teamRow(...['staff','requirements','limits'].map(k=>
      teamBtn(tt('edit_'+k),()=>teamAmend(state,catalog,refresh,k),'small'))));
  }
  const members=[];
  const ordered=parent=>{
    for(const seat of Object.values(run.seats).filter(x=>x.parent===parent)){
      members.push(seat);
      ordered(seat.id);
    }
  };
  ordered('owner');
  const tree=new Map();
  const dependents=key=>members.filter(s=>s.parent===key);
  const links=s=>[...new Set([...dependents(s.id).map(child=>child.id),...(s.after||[])])];
  const visibleRows=()=>{
    const visible=new Set(['owner']);
    for(const seat of members){
      const collapsed=collapsedTeams.has(run.id+seat.id);
      const {card,fold}=tree.get(seat.id);
      card.hidden=!visible.has(seat.parent);
      if(!collapsed&&!card.hidden)visible.add(seat.id);
      if(fold){
        fold.setAttribute('aria-expanded',String(!collapsed));
        fold.textContent=(collapsed?'▸ ':'▾ ')+tt('reportsTo')+' · '+dependents(seat.id).length;
      }
    }
  };
  const expandAll=()=>{for(const s of members)collapsedTeams.delete(run.id+s.id);visibleRows();};
  if(members.length>1)directory.append(teamRow(teamBtn(tt('allSeats'),expandAll,'small'),teamDetail(tt('dependencyView'),
    members.map(s=>teamText(s.id+' · '+s.task+'\n'+tt('after')+' · '+(links(s).join(', ')||'—'))))));
  let moving=null;
  const grades=['architect','senior','middle','junior'];
  if(canEdit && members.length>2)directory.append(teamNote(tt('moveSeatHint')));
  for (const seat of members) {
    const key = seat.id;
    const pair = state.ready.find(([id]) => id === key);
    const frozen = run.frozen.includes(key);
    const item = run.submissions[key];
    const profile = catalog.connections.find(c => c.id === seat.profile);
    const actions = teamRow();
    if(run.status==='accepted' && item && !['expert','auditor'].includes(seat.grade)){
      const count=teamNumber(run.defects?.[key]??0,10000000,0);
      actions.append(teamBtn(tt('outcome')+' · '+(run.defects?.[key]??'—'),()=>ownerIntent(state,refresh,tt('outcome'),'outcome',
        ()=>({seat:key,count:teamInt(count)}),[teamLabel(tt('outcomeCount'),count)]),'small'));
    }
    if (canEdit) {
      actions.append(teamBtn(tt('edit_hold'),()=>teamAmend(state,catalog,refresh,'hold',seat),'small'));
      if (!['expert','auditor'].includes(seat.grade))
        actions.append(teamBtn(tt('reassign'),()=>teamAmend(state,catalog,refresh,'staff',seat),'small'));
    }
    if (run.project && !['expert','auditor'].includes(seat.grade))
      actions.append(workspaceButton({team:state.id,run:run.id,seat:key},()=>refresh(),
        !!((run.takeovers?.[key] || pair && ['report','contribute'].includes(pair[1])) &&
          state.controls && run.status==='ready' && !run.active)));
    const held = run.objections.filter(x => !x.resolution && x.seat === key);
    const status = frozen ? 'frozen' : held.length ? 'objection' : item ? 'submitted' :
      run.attempts.some(a=>a.seat===key&&a.status==='active')?'active':pair?'ready':'unfinished';
    if (state.controls && !closed && !state.recovery) {
      if (pair && !run.active && run.status === 'ready') actions.append(teamBtn(tt('preview') + ' · ' + tt(pair[1]),
        () => teamPreview(state, key, pair[1], refresh), 'primary small'));
      if (!run.active && item && !['expert','auditor'].includes(seat.grade))
        actions.append(decision(tt('return'),'return',{seat:key}));
      if (!run.active && !frozen && seat.grade === 'auditor') {
        const replacement = teamSelect(catalog.connections.filter(c => c.transport !== 'cli')
          .map(c => [c.id,c.name + ' · ' + c.model]),seat.profile);
        actions.append(decision(tt('replace'),'replace',{seat:key},[teamNote(tt('replaceHint'),true),
          teamLabel(tt('profile'),replacement)],() => ({profile:replacement.value})));
      }
      if (!frozen || !run.active) actions.append(teamBtn(tt(frozen ? 'release' : 'freeze'),
        () => control(frozen ? 'release' : 'freeze',{seat:key}), 'small ghost'));
    }
    const parent = seat.parent === 'owner' ? tt('owner') : seat.parent;
    const fold=dependents(key).length?teamBtn('',()=>{
      const k=run.id+key;
      if(collapsedTeams.has(k))collapsedTeams.delete(k);else collapsedTeams.add(k);
      visibleRows();
    },'small ghost'):null;
    const spent=state.analytics.groups.member[key];
    const card=h('section', {class:'team-seat',id:'team-seat-'+key},
      teamRow(h('bdi', {class:'badge'},key), h('b', {}, tt(seat.grade)), '← ' + parent,
        status && h('span', {class:'badge'},tt(status)),fold),
      spent && teamText(tt('usage')+' · '+spent.calls+' · '+tt('cost')+' · '+teamCost(spent.unpriced?null:spent.cost)),
      run.mandate?.efforts?.[seat.profile] && teamText(tt('by_effort')+' · '+run.mandate.efforts[seat.profile]),
      h('div', {class:'muted'}, [profile?.name || tt('unavailable'),profile?.model,seat.specialty].filter(Boolean).join(' · ')),
      seat.task && teamText(seat.task),
      seat.after?.length && teamText(tt('after')+' · '+seat.after.join(', ')),
      Object.values(run.holds||{}).some(ids=>ids.includes(key)) && teamNote(tt('frozen'),true),
      run.directions[key] && teamNote(run.directions[key]),
      item?.report && key !== 'S1' && teamDetail(tt('submitted'),teamText(item.report)),
      item?.verdict && teamText(tt(({approve:'positive',return:'negative'})[item.verdict] || item.verdict) + ' · ' + item.evidence),
      item?.checks && teamDetail(tt('checklist'), Object.entries(item.checks).map(([id, c]) =>
        teamText([id,tt(c.status),c.evidence].join(' · ')))),
      held.map(o => h('div', {class:'notice warn'},o.private && h('strong',{},tt('private')),
        ['conflict','impact','evidence','alternative'].map(k => teamText(tt(k) + ' · ' + o[k])),
        state.controls && !closed && !run.active && decision(tt('resolve'),'resolve',{key:o.id}))),
      actions,state.current && state.controls && !closed && seatIntents(state,seat,refresh));
    let depth=0, head=seat.parent;
    while(head!=='owner' && run.seats[head]){depth++;head=run.seats[head].parent;}
    card.style.marginInlineStart='min('+(depth*1.25)+'rem,'+(depth*3)+'%)';
    if(canEdit && grades.includes(seat.grade)){
      const handle=card.querySelector('bdi');
      if(key!=='S1'){
        handle.draggable=true;
        handle.title=tt('moveSeatHint');
        handle.ondragstart=e=>{moving=seat;e.dataTransfer.setData('text/plain',key);e.dataTransfer.effectAllowed='move';};
        handle.ondragend=()=>{moving=null;directory.querySelectorAll('.team-drop').forEach(x=>x.classList.remove('team-drop'));};
      }
      const allowed=()=>moving && moving.parent!==key && grades.indexOf(moving.grade)>grades.indexOf(seat.grade);
      card.ondragover=e=>{if(allowed()){e.preventDefault();card.classList.add('team-drop');}};
      card.ondragleave=()=>card.classList.remove('team-drop');
      card.ondrop=e=>{
        if(!allowed())return;
        e.preventDefault();
        card.classList.remove('team-drop');
        teamAmend(state,catalog,refresh,'staff',{...moving,parent:key});
      };
    }
    tree.set(key,{card,fold});
    directory.append(card);
  }
  visibleRows();
  for(const old of (run.retired||[]).filter(s=>!run.seats[s.id]&&grades.includes(s.grade))){
    directory.append(teamDetail(old.id+' · '+tt('retire'),teamText(old.task),run.project &&
      workspaceButton({team:state.id,run:run.id,seat:old.id},()=>refresh(),false)));
  }
  const deliverySeats = members.filter(s => !['expert','auditor'].includes(s.grade));
  const meetings = run.meetings || [];
  const currentMeeting = meetings.find(m => !m.outcome);
  if (meetings.length) directory.append(h('h3',{},tt('meetings')), ...meetings.map(m => {
    const finished = Object.keys(m.answers).length === m.people.length;
    const tile = h('section', {class:'team-seat'}, teamRow(h('b',{},t('mode_' + m.mode)), m.people.join(', ')),
      teamText(m.question), teamText(m.expected),
      Object.entries(m.answers).map(([id,answer]) => teamDetail(id,teamText(answer))),
      m.outcome && teamText(m.outcome),m.dissent && teamText(tt('dissent') + ' · ' + m.dissent));
    if (!m.outcome && state.controls && !closed && !run.active) {
      const finish = adopt => {
        const dissent = h('textarea',{maxlength:4000});
        return decision(tt(adopt ? 'adopt' : 'closeMeeting'),'closeMeeting',{key:m.id,adopt},
          [teamNote(tt('meetingHint')),teamLabel(tt('dissent'),dissent)], () => ({dissent:dissent.value}));
      };
      tile.append(teamRow(finished && finish(true), finish(false)));
    }
    return tile;
  }));
  if (deliverySeats.length >= 2 && state.controls && !closed && !run.active) {
    if (!currentMeeting && !delivery && (!run.planning || run.plan)) {
      const mode = teamSelect(['discuss','ask','blind'].map(k => [k,t('mode_' + k)]),'blind');
      const expected = h('input', {type:'text', maxlength:4000});
      const people = deliverySeats.map(s => h('input', {type:'checkbox', value:s.id, disabled:run.frozen.includes(s.id)}));
      directory.append(decision(tt('meet'),'meet',{},[teamNote(tt('meetingHint')),mode,teamLabel(tt('expected'),expected),
        deliverySeats.map((s,i) => h('label',{class:'toggle'},people[i],s.id + ' · ' + tt(s.grade)))],
        () => ({people:people.filter(b => b.checked).map(b => b.value),mode:mode.value,expected:expected.value}),'question'));
    }
    const subject = h('input',{type:'text',required:true,maxlength:100});
    const boxes = deliverySeats.map(s => h('input', {type:'checkbox', value:s.id}));
    directory.append(decision(tt('agreement'),'agreement',{},[teamLabel(tt('subject'),subject),
      h('strong', {}, tt('affected')), deliverySeats.map((s,i) =>
        h('label', {class:'toggle'},boxes[i],s.id + ' · ' + tt(s.grade)))],
      () => ({name:subject.value,affected:boxes.filter(b => b.checked).map(b => b.value)})));
  }
  if (run.agreements.length) directory.append(teamDetail(tt('agreements'),
    run.agreements.map(a => teamText(a.name + ' v' + a.version + ' · ' + a.manager + ' → ' + a.affected.join(', ') + '\n' + a.terms))));
  const report = h('section', {class:'card form',hidden:!delivery});
  if (delivery) {
    const version = delivery.version;
    const result = run.submissions.S1;
    const can = state.controls && !closed && !run.active && !state.writing.length;
    report.append(h('h3', {}, tt('report') + ' · ' + version.slice(0,8)),teamText(result.report),
      teamBtn(t('copy'), () => copyText(result.report), 'small'),
      h('b', {}, tt('evidence')), ...Object.entries(result.evidence).map(([k,v]) => teamText(k + ' · ' + (v || '—'))),
      teamDetail(tt('coverage'),wsJSON(state.coverage)),teamRow(h('b', {}, tt('review')), tt(delivery.review)));
    if (delivery.missing.length) report.append(teamNote(tt('missing') + ' · ' + delivery.missing.join(', '),true));
    for (const id of delivery.holds) {
      const finding = run.findings.find(f => f.id === id);
      report.append(teamNote(tt('hold') + ' · ' + id + ' · ' + finding.criterion + ' · ' + finding.evidence,true));
      if (can) report.append(decision(tt('waive'),'waive',{version,key:id}));
    }
    if (delivery.waived.length) report.append(teamNote(tt('waived') + ' · ' + delivery.waived.join(', '),true));
    for (const r of run.resolutions.filter(r => r.version === version && !r.waive))
      report.append(teamNote([tt('rechecked'), r.key, r.seat, r.reason].join(' · ')));
    if (can && (state.ownerVote || delivery.review === 'owner')) {
      const vote = teamSelect([['approve',tt('approve')],['return',tt('return')]],'approve');
      report.append(decision(tt(state.ownerVote ? 'vote' : run.review.rule === 'advisory' ? 'adjudicate' : 'tie'),state.ownerVote ? 'vote' : 'tie',
        {version},[teamLabel(tt('review'),vote)], () => state.ownerVote ? {verdict:vote.value} :
          {decision:vote.value === 'approve' ? 'approved' : 'returned'}));
    }
    if (can && delivery.ready) report.append(teamBtn(tt('accept'), () => control('accept',{version}), 'primary'));
  }
  const history = teamDetail(tt('attempts') + ' · ' + run.attempts.length, [...run.attempts].reverse().map(a =>
    teamDetail([a.seat,tt(a.mode),tt(a.status),new Date(a.started * 1000).toLocaleString(LANG)].join(' · '),
      teamText(a.error ? teamError({message:a.error}) : ''),
      teamText(a.proposal || JSON.stringify(a.reply || {},null,2)),
      teamText(tt('tokens') + ' · ' + (a.usage?.tokens ?? '—') + ' · ' + tt('cost') + ' · ' + teamCost(a.usage?.estimated)))));
  const last = run.attempts.at(-1);
  if (run.review_history?.length) directory.append(teamDetail(tt('previousVotes'),
    run.review_history.map(round => teamText(JSON.stringify(round,null,2)))));
  root.replaceChildren(top,h('h2',{},state.name),commands,
    run.active && !state.recovery ? teamNote(tt('pendingHint')) : '',run.status === 'paused' ? teamNote(tt('pausedHint'),true) : '',
    last?.error ? teamNote(teamError({message:last.error}),true) : '',
    h('div',{class:'team-stats'},stats.map(([label,n]) => h('div',{},h('bdi',{},n),h('small',{},label)))),
    brief, directory, report, history,
    teamDetail(tt('decisions'),run.decisions.map(d => teamText(JSON.stringify(d,null,2)))));
}

let teamPage = 0;
async function renderTeams() {
  S.teamProject = '';
  const page = ++teamPage, route = S.route;
  const root = h('div',{class:'page-inner form team-page'});
  $('view').replaceChildren(h('div',{class:'page'},root));
  let timer, revision = -1, generation = 0, controller = false, busy = false;
  const current = () => page === teamPage && S.route === route && root.isConnected;
  try {
    const catalog = await teamApi('catalog');
    if (!current()) return;
    if (!route.id) {
      root.append(teamRow(h('h2',{},tt('mode')), teamBtn(tt('create'), () => teamSetup(root,catalog),'primary'),
        teamBtn(tt('archiveTitle'),()=>teamArchives(null),'small')),
        teamText(tt('lead')), catalog.demo ? teamNote(tt('demo')) : teamNote(tt('caution')),
        !catalog.teams.length ? h('div',{class:'muted'},tt('blank')) : '');
      for (const entry of catalog.teams) {
        const card = entry.status === 'damaged' ? teamNote(tt('damaged'),true) :
          h('a',{class:'team-link card',href:'#/teams/' + entry.id},
            h('strong',{},entry.name),h('span',{class:'badge'},tt(entry.status)),
            h('small',{},tt('runs') + ' · ' + entry.count));
        root.append(card);
      }
      root.append(teamDetail(tt('connections'),catalog.connections.map(teamCard),teamBtn(tt('updates'),openUpdates)));
      return;
    }
    let editing = false;
    const pollState = () => {
      if (!current() || editing) return;
      refresh(true).catch(() => { if (current() && !editing) timer = setTimeout(pollState, 5000); });
    };
    const refresh = async (automatic=false) => {
      clearTimeout(timer);
      if (!current() || editing) return;
      const seq = ++generation;
      const state = await teamApi('view?id=' + encodeURIComponent(route.id) + '&run=' + encodeURIComponent(route.run) +
        (automatic ? '&since=' + revision + '&controller=' + Number(controller) : ''));
      if (!current() || editing || seq !== generation) return;
      if (state.unchanged) {
        timer = setTimeout(pollState, busy ? 700 : 4000);
        return;
      }
      if (!automatic || revision !== state.revision || state.recovery || controller !== state.controls) {
        S.teamProject = state.run.project;
        renderPanel();
        revision = state.revision;
        controller = state.controls;
        busy = !!state.run.active || !!state.writing.length;
        const position = root.parentElement.scrollTop;
        teamWorkspace(root,catalog,state,() => refresh(),reuse => {
          editing = true;
          clearTimeout(timer);
          teamSetup(root,catalog,state,reuse);
        });
        root.parentElement.scrollTop = position;
      }
      if (state.current && !state.recovery && (busy || !['accepted','stopped'].includes(state.run.status)))
        timer = setTimeout(pollState, busy ? 700 : 4000);
    };
    await refresh();
  } catch (e) {
    if (current()) root.replaceChildren(teamNote(teamError(e),true),teamBtn(tt('teams'),() => go('#/teams')));
  }
}
