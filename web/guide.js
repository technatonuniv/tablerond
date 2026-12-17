/* Offline guide. The same source is readable outside the application. */
'use strict';

const folds = new Map();
function foldPanel(key, label, content, initial = false) {
  return h('details', { class: 'panel-fold', open: folds.get(key) ?? initial,
    ontoggle: e => { if (e.target.isConnected) folds.set(key, e.target.open); } },
    h('summary', {}, label), content);
}

const guideButton = section => h('button', { class: 'btn small ghost', type: 'button',
  onclick: () => openGuide(section) }, icon('doc'), t('guide'));

async function openGuide(section = 'start') {
  // Chapter names in file order; the desktop window uses the same list (desktop_widgets.GUIDE_CHAPTERS).
  const ids = ['start', 'window', 'providers', 'sharing', 'talk', 'files', 'costs', 'tasks', 'work', 'teams',
    'records', 'library', 'components', 'history', 'help'];
  const lang = LANG;
  try {
    const { text } = await api('/api/guide?lang=' + encodeURIComponent(lang));
    const chapters = text.split(/^## /m).slice(1).map(s => {
      const [title, ...lines] = s.trim().split('\n');
      return { title, body: lines.join('\n').trim() };
    });
    const main = h('article', { class: 'guide-main', tabindex: 0, lang });
    const choose = index => {
      main.replaceChildren(h('h3', {}, chapters[index].title), mdEl(chapters[index].body));
      main.scrollTop = 0;
      nav.querySelectorAll('button').forEach((b, n) => b.setAttribute('aria-current', String(index === n)));
      selector.selectedIndex = index;
    };
    const nav = h('nav', { class: 'guide-nav', 'aria-label': t('guide') }, chapters.map((c, i) =>
      h('button', { class: 'btn ghost', type: 'button', onclick: () => choose(i) }, c.title)));
    const selector = h('select', { class: 'guide-index', 'aria-label': t('guide'), onchange: e => choose(e.target.selectedIndex) },
      chapters.map(c => h('option', {}, c.title)));
    choose(Math.max(0, ids.indexOf(section)));
    modal(t('guide'), h('div', { class: 'guide-body' }, nav, selector, main));
  } catch (error) { fail(error); }
}
