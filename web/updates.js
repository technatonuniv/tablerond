/* Advisory CLI release information. Never submit local paths or versions for a refresh. */
'use strict';

function releaseSummary(row) {
  if (!row) return '';
  // Before the first check the status is only "unknown": name the action instead of a bare word.
  const status = row.changed ? tt('changed') : row.busy ? tt('busy') :
    row.status === 'unknown' && !row.latest ? tt('updates') : tt(row.status);
  return [status, row.latest && !row.changed && 'v' + row.latest, row.stale && tt('stale')].filter(Boolean).join(' · ');
}

function openUpdates() {
  const box = h('div', { class: 'api-editor release-box' });
  const dialog = modal(tt('updates'), box);
  let timer, sequence = 0;
  dialog.addEventListener('close', () => clearTimeout(timer));
  const refresh = async (path = 'updates', body) => {
    clearTimeout(timer);
    const seq = ++sequence;
    try {
      const info = await api('/api/cli/' + path, body);
      if (!dialog.open || seq !== sequence) return;
      const check = id => refresh('check', {id});
      const all = h('button', { type:'button', class:'btn primary', onclick:() => check(''),
        disabled: !info.rows.some(row => row.channels.length && !row.changed && !row.busy && row.retry * 1000 <= Date.now()) },
        icon('refresh'), tt('checkAll'));
      box.replaceChildren(h('div', {class:'notice'}, info.demo ? tt('updateDemo') : tt('updateHint')),
        h('div', {class:'field-row wrap'}, toggle(tt('automatic'), info.automatic,
          automatic => refresh('preferences', {automatic})), all));
      for (const row of info.rows) {
        const channel = row.channels.length ? h('select', {class:'mini-select', 'aria-label':tt('channel') + ' · ' + who(row.agent),
          onchange:e => refresh('preferences', {product:row.distribution, channel:e.target.value})},
          row.channels.map(k => h('option', {value:k, selected:k === row.channel}, tt(k === 'preview' ? 'previewChannel' : k)))) : null;
        const line = (k, value) => h('div', {class:'team-kv'}, h('span', {class:'muted'}, tt(k)), h('bdi', {}, value));
        const retry = row.retry * 1000 > Date.now();
        const title = row.distribution === 'desktop' ? 'Codex Desktop' : row.distribution || tt('unknownSource');
        const section = h('section', {class:'agent'},
          h('div', {class:'field-row wrap'}, h('b', {}, who(row.agent)), title,
            row.selected && h('span', {class:'badge'}, tt('selected'))),
          row.exe && h('div', {class:'team-path', dir:'ltr'}, row.exe),
          h('strong', {class:row.stale ? 'error' : ''}, releaseSummary(row)),
          line('installed', row.installed || '—'), row.local && line('newer', row.local),
          channel && line('published', row.latest || '—'),
          row.checked > 0 && line('checked', new Date(row.checked * 1000).toLocaleString(LANG)),
          retry && line('retryAt', new Date(row.retry * 1000).toLocaleString(LANG)),
          row.source && h('small', {class:'team-path', dir:'ltr'}, row.source),
          h('div', {class:'field-row wrap'}, channel, channel && h('button', {type:'button', class:'btn small',
            disabled:row.busy || retry || row.changed, onclick:() => check(row.id)}, tt('check')),
            row.notes && h('a', {href:row.notes, target:'_blank', rel:'noopener noreferrer'}, tt('notes'))));
        box.append(section);
      }
      if (info.rows.some(row => row.busy)) timer = setTimeout(() => refresh(), 600);
      else if (info.rows.some(row => row.retry * 1000 > Date.now())) timer = setTimeout(() => refresh(), 10000);
    } catch (e) {
      if (dialog.open && seq === sequence) box.replaceChildren(h('div', {class:'error'}, tt('teamError')),
        h('button', {type:'button', class:'btn', onclick:() => refresh()}, tt('refresh')));
    }
  };
  refresh();
}
