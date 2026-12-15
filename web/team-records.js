/* Checkpoints are local. Only authenticated ciphertext can leave via the backup button. */
'use strict';
const backupMagic = 'TablerondBackup1';
const backupLimit = 16*1024*1024;
async function backupKey(password, salt) {
  if (!globalThis.crypto?.subtle || !globalThis.isSecureContext) throw Error('archiveCrypto');
  if (password.length<12) throw Error('archivePassword');
  const raw = new TextEncoder().encode(password);
  const base = await crypto.subtle.importKey('raw',raw,'PBKDF2',false,['deriveKey']);
  raw.fill(0);
  return crypto.subtle.deriveKey({name:'PBKDF2',salt,iterations:600000,hash:'SHA-256'},base,
    {name:'AES-GCM',length:256},false,['encrypt','decrypt']);
}

async function encryptRecord(content, password) {
  const magic = new TextEncoder().encode(backupMagic);
  const salt = crypto.getRandomValues(new Uint8Array(16));
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const key = await backupKey(password,salt);
  const message = new TextEncoder().encode(content);
  if (message.length>backupLimit) throw Error('wsSize');
  const encrypted = await crypto.subtle.encrypt({name:'AES-GCM',iv,additionalData:magic},key,message);
  return new Blob([magic,salt,iv,encrypted],{type:'application/octet-stream'});
}

async function decryptRecord(file, password) {
  if (!file || file.size>backupLimit+60 || file.size<=60) throw Error('archiveInvalid');
  const source = new Uint8Array(await file.arrayBuffer());
  const magic = source.slice(0,16);
  if (new TextDecoder().decode(magic)!==backupMagic) throw Error('archiveInvalid');
  const key = await backupKey(password,source.slice(16,32));
  try {
    const bytes = await crypto.subtle.decrypt({name:'AES-GCM',iv:source.slice(32,44),additionalData:magic},
      key,source.slice(44));
    const hash = new Uint8Array(await crypto.subtle.digest('SHA-256',bytes));
    const content = new TextDecoder('utf-8',{fatal:true}).decode(bytes);
    if (JSON.parse(content).format!==1) throw Error('archiveInvalid');
    return {content,fingerprint:Array.from(hash,x=>x.toString(16).padStart(2,'0')).join('')};
  } catch { throw Error('archiveInvalid'); }
}

function archiveExport(content) {
  const password = h('input',{type:'password',minlength:12,autocomplete:'new-password'});
  const repeat = h('input',{type:'password',minlength:12,autocomplete:'new-password'});
  const panel = teamBox(teamNote(tt('archiveCryptoHint')),teamLabel(tt('archivePassword'),password),
    teamLabel(tt('archiveRepeat'),repeat));
  const dialog = modal(tt('archiveBackup'),panel);
  panel.append(teamBtn(tt('archiveBackup'),async()=>{
    if (password.value!==repeat.value) throw Error('archiveMismatch');
    const blob = await encryptRecord(content,password.value);
    password.value = repeat.value = '';
    const url = URL.createObjectURL(blob);
    h('a',{href:url,download:'Tablerond-'+Date.now()+'.trbackup'}).click();
    setTimeout(()=>URL.revokeObjectURL(url),60000);
    dialog.close();
  },'primary'));
}

function archiveSummary(record) {
  const data = JSON.parse(record.content);
  return teamBox(teamText(data.name+' · '+data.run),teamText(record.fingerprint),
    Object.entries(data.sections).map(([k,v])=>teamDetail(tt('archive_'+k),
      wsJSON(k==='artifacts' && Array.isArray(v)?v.map(({data:ignored,...item})=>item):v))));
}

async function teamArchives(state) {
  const list = teamBox();
  const file = h('input',{type:'file',accept:'.trbackup'});
  const password = h('input',{type:'password',autocomplete:'off'});
  async function load() {
    const records = await teamApi('archives');
    list.replaceChildren();
    for (const row of records.items) {
      if (row.status==='damaged') { list.append(teamNote(tt('damaged')+' · '+row.id,true)); continue; }
      list.append(teamBtn(row.name+' · '+new Date(row.created*1000).toLocaleString(LANG)+' · '+row.size+' B',async()=>{
        const record = await teamApi('inspect',{id:row.id,test:true});
        const panel = teamBox(teamNote(tt('archivePaused')),teamText(tt('archiveVerified')+' · '+record.verified),
          archiveSummary(record),teamBtn(tt('archiveBackup'),()=>archiveExport(record.content)));
        const detail=modal(tt('archiveInspect'),panel);
        if(row.sections.includes('roster') && row.sections.includes('brief') && !S.route.id) {
          panel.append(teamBtn(tt('archiveUse'),async()=>{
            const draft=await teamApi('archive-template',{id:row.id});
            const catalog=await teamApi('catalog');
            detail.close();dialog.close();
            teamSetup($('view').querySelector('.team-page'),catalog,{...draft,imported:true});
          }));
        }
        panel.append(teamRow(teamBtn(tt('archiveMigrate'),async()=>{
          await teamApi('migrate',{id:row.id,fingerprint:record.fingerprint});detail.close();await load();
        }),teamBtn(tt('archiveDelete'),async()=>{
          const {token,...plan}=await teamApi('purge-preview',{id:row.id});
          const content=teamBox(teamNote(tt('archiveRemoveHint'),true),wsJSON(plan));
          const confirm=modal(tt('archiveDelete'),content);
          content.append(teamBtn(tt('archiveDelete'),async()=>{
            await teamApi('purge',{token});confirm.close();detail.close();await load();
          },'danger'));
        },'danger')));
      }));
    }
  }
  const main = teamBox();
  if (state && !state.run.active) {
    const sections = ['roster','brief','memory','skills','history','snapshots','artifacts'].map(k=>[k,h('input',{type:'checkbox',checked:true})]);
    const preview = teamBtn(tt('preview'), async()=>{
      const data = {id:state.id,revision:state.revision,run:state.run.id,sections:sections.filter(([,b])=>b.checked).map(([k])=>k)};
      const record = await teamApi('capture',data);
      const box = teamBox(teamNote(tt('archiveHint'),true),teamText(record.size+' B'),archiveSummary(record));
      const dlg = modal(tt('archiveCapture'),box);
      box.append(teamRow(teamBtn(tt('archiveSave'),async()=>{
        await teamApi('checkpoint',{...data,fingerprint:record.fingerprint});dlg.close();await load();
      },'primary'),teamBtn(tt('archiveBackup'),()=>archiveExport(record.content))));
    });
    main.append(h('strong',{},tt('archiveCapture')),h('div',{class:'ws-grid'},
      sections.map(([k,b])=>teamTick(b,tt('archive_'+k)))),preview);
  }
  const restore = teamBtn(tt('preview'),async()=>{
    const record = await decryptRecord(file.files[0],password.value);
    password.value = '';
    const panel = teamBox(teamNote(tt('archivePaused'),true),archiveSummary(record));
    const review = modal(tt('archiveRestore'),panel);
    panel.append(teamBtn(tt('archiveRestore'),async()=>{
      await teamApi('restore',record);review.close();await load();
    },'primary'));
  });
  main.append(teamDetail(tt('archiveRestore'),teamBox(file,teamLabel(tt('archivePassword'),password),restore)),
    h('strong',{},tt('archiveInspect')),list);
  await load();
  const dialog=modal(tt('archiveTitle'),main);
}

function teamMemory(state,refresh) {
  const run = state.run;
  const closed = ['accepted','stopped'].includes(run.status);
  const items = (run.memory||[]).filter(m=>!m.deleted);
  const body = teamBox(teamNote(tt(closed?'memoryClosed':'memoryHint'),true));
  const dialog = modal(tt('memoryTitle'),body);
  const preview = async data=>{
    const {token,...plan} = await teamApi('memory-preview',{id:state.id,target:run.id,revision:state.revision,...data});
    const panel = teamBox(teamNote(tt(closed?'memoryClosed':'memoryHint'),true),wsJSON(plan));
    const dlg = modal(tt('preview'),panel);
    if(plan.remove?.length)panel.append(teamNote(tt('memoryRetained'),true));
    panel.append(teamBtn(tt('amendConfirm'),async()=>{
      await teamApi('memory',{token});dlg.close();dialog.close();await refresh();
    },'primary'));
  };
  const choices = (names,value) => teamSelect(names.map(k=>[k,tt('mem_'+k)]),value||names[0]);
  const scope = choices(['team','project','group','participant']);
  const editor = item=>{
    const kind = choices(['decision','fact','hypothesis','failure','skill','issue'],item?.kind);
    const target = choices(['team','project','group','participant'],item?.scope);
    const seat = teamSelect(Object.keys(run.seats).map(k=>[k,k]),item?.seat);
    const confidence = choices(['low','medium','high'],item?.confidence);
    const text = h('textarea',{rows:3,value:item?.text||''});
    const evidence = h('textarea',{rows:2,value:item?.evidence||''});
    const conditions = h('textarea',{rows:2,value:item?.conditions||''});
    const days = teamNumber('',36500);
    const update = ()=>{seat.disabled=['team','project'].includes(target.value);};
    target.onchange = update; update();
    const box = teamBox(teamRow(teamLabel(tt('memoryKind'),kind),teamLabel(tt('memoryScope'),target),
      teamLabel(tt('roster'),seat)),teamLabel(tt('memoryText'),text),teamLabel(tt('memorySource'),evidence),
      teamLabel(tt('memoryConditions'),conditions),teamRow(teamLabel(tt('memoryConfidence'),confidence),
        teamLabel(tt('memoryDays'),days)));
    const dlg = modal(tt('memoryTitle'),box);
    box.append(teamBtn(tt('preview'),async()=>{
      const entry = {kind:kind.value,scope:target.value,seat:seat.disabled?'':seat.value,confidence:confidence.value,
        text:text.value,evidence:evidence.value,conditions:conditions.value,
        expires:days.value ? Math.floor(Date.now()/1000)+teamInt(days)*86400 : item?.expires||null};
      await preview({action:item?'replace':'add',key:item?.id,entry});dlg.close();
    },'primary'));
  };
  body.append(teamText(state.id+' / '+run.id));
  if (!closed) body.append(teamBtn(tt('add'),()=>editor(null),'primary'));
  for (const item of items) body.append(teamDetail(tt('mem_'+item.kind)+' · '+item.text.slice(0,90),wsJSON(item),
    teamRow(!closed && teamBtn(tt('memoryEdit'),()=>editor(item)),teamBtn(tt('memoryDelete'),()=>preview({action:'delete',key:item.id}),'danger'))));
  for(const entry of run.disputes||[])if(!entry.resolved)body.append(teamNote(tt('memoryDisputeHelp'),true),wsJSON(entry));
  if (closed) return;
  if(items.length>1){
    const labels=items.map(m=>[m.id,m.text.slice(0,70)+' · '+m.id.slice(-6)]);
    const left=teamSelect(labels,items[0].id),right=teamSelect(labels,items[1].id);
    body.append(teamDetail(tt('memoryDispute'),teamNote(tt('memoryDisputeHelp')),
      teamRow(left,right,teamBtn(tt('preview'),()=>preview({action:'dispute',key:left.value,other:right.value})))));
  }
  const source = h('input',{type:'text'}), other = h('input',{type:'text'}), key = h('input',{type:'text'});
  body.append(teamDetail(tt('memoryImport'),teamBox(teamLabel(tt('teams')+' ID',source),
    teamLabel(tt('runs')+' ID',other),teamLabel('ID',key),teamBtn(tt('preview'),()=>preview({
      action:'import',source:source.value.trim(),run:other.value.trim(),key:key.value.trim()})))),
    teamRow(teamLabel(tt('memoryScope'),scope),teamBtn(tt('memoryClear'),()=>preview({action:'clear',scope:scope.value}),'danger')));
}


async function rebindArchive(binding,show) {
  const box = teamBox(teamNote(tt('archiveRebindHint'),true));
  const dialog = modal(tt('archiveBind'),box);
  async function preview(data) {
    const plan = await teamApi('rebind-preview',data);
    const panel = teamBox(teamNote(tt('archiveRebindHint'),true),teamText(plan.plan.source),
      plan.changed.length ? teamNote(tt('wsOwnerChanges')+' · '+plan.changed.join(', '),true) : '',
      teamDetail(tt('wsManifest'),wsJSON(plan.plan)),h('pre',{class:'team-prompt'},wsVisible(plan.page.content||tt('wsUnchanged'))));
    const check = modal(tt('archiveBind'),panel);
    if (plan.cursor) panel.append(teamBtn(tt('more'),async()=>{ await preview({cursor:plan.cursor});check.close(); }));
    if (plan.token) panel.append(teamBtn(tt('wsCreate'),async()=>{
      const out = await teamApi('rebind',{token:plan.token});check.close();dialog.close();await show(out.id);
    },'primary'));
  }
  const records = await teamApi('archives');
  const matches = records.items.filter(r=>r.sections?.includes('snapshots'));
  if (!matches.length) box.append(teamNote(tt('archiveEmpty')));
  for (const item of matches) box.append(teamBtn(item.name+' · '+item.id,async()=>{
    const archive = await teamApi('inspect',{id:item.id});
    const rows = JSON.parse(archive.content).sections.snapshots;
    box.replaceChildren(teamNote(tt('archiveRebindHint'),true));
    if (!rows.length) box.append(teamNote(tt('archiveEmpty')));
    for (const row of rows) box.append(teamBtn(row.id+' · '+row.version,()=>preview({
      binding,id:item.id,workspace:row.id,version:row.version})));
  }));
}
