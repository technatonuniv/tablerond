/* Locale packs are shared with the Python server and loaded from the authenticated local API.
   Keep the offline message usable even before the first authenticated response. */
'use strict';
const I18N = {
  en: { locked: 'Open Tablerond from its launcher ({cmd}).', offline: 'Start Tablerond again ({cmd}).' },
  ru: { locked: 'Откройте Tablerond через ярлык запуска ({cmd}).', offline: 'Запустите Tablerond снова ({cmd}).' },
};
const SYS_KEYS = Object.create(null);
// Library, Teams and team-demo labels come with the same locale pack. Dotted team-demo keys become nested
// objects (levels.0, steps.build) because the pack holds strings only.
const PACKS = Object.create(null);
function nest(flat) {
  const out = {};
  for (const [key, value] of Object.entries(flat || {})) {
    const path = key.split('.');
    let node = out;
    path.slice(0, -1).forEach((part, i) => { node = node[part] ??= /^\d+$/.test(path[i + 1]) ? [] : {}; });
    node[path.at(-1)] = value;
  }
  return out;
}
const teamDemoText = () => PACKS[LANG]?.teamDemo || PACKS.en?.teamDemo || {};
const languageOptions = () => Object.entries(S.meta?.languages || {en: 'English', ru: 'Русский'});
const languageKey = tag => {
  const parts = String(tag || '').toLowerCase().replaceAll('_', '-').split('-');
  if (parts[0] === 'zh') return !parts.includes('hans') && parts.some(v => ['hant', 'hk', 'tw', 'mo'].includes(v)) ? 'zh-Hant' : 'zh-Hans';
  return parts[0] === 'iw' ? 'he' : parts[0];
};
function preferredLanguage(pref) {
  const available = new Set(languageOptions().map(([id]) => id));
  const candidates = pref === 'auto' ? [S.meta?.lang, ...(navigator.languages || []), navigator.language] : [pref];
  return candidates.map(languageKey).find(id => available.has(id)) || 'en';
}

let languageRequest = 0;
async function switchLanguage(pref) {
  const seq = ++languageRequest, lang = preferredLanguage(pref);
  if (!SYS_KEYS[lang]) {
    const result = await api('/api/locale?lang=' + encodeURIComponent(lang));
    I18N[lang] = result.ui;
    PACKS[lang] = { library: result.library, team: result.team, teamDemo: nest(result.teamDemo) };
    SYS_KEYS[lang] = result.text;
  }
  if (seq !== languageRequest) return false;
  LANG = lang;
  document.documentElement.lang = lang;
  document.documentElement.dir = S.meta.rtl.includes(lang) ? 'rtl' : 'ltr';
  return true;
}

function decisionPattern() {
  const terms = (S.meta?.decisions || ['DECISION', 'РЕШЕНИЕ']).map(v => v.replace(/[.*+?^\$\{\}()|[\]\\]/g, '\\$&'));
  const pad = '[^\\S\\r\\n\\u2028\\u2029]*';
  return new RegExp('^' + pad + '(?:[-*]' + pad + ')?\\**(?:' + terms.join('|') + ')\\**' + pad +
    '[:：]' + pad + '(\\S.*)$', 'gimu');
}
function unit(n, type) {
  return new Intl.NumberFormat(LANG, { style: 'unit', unit: type, unitDisplay: 'short' }).format(n);
}

// Teams, read-only Team views and advisory updates share connection labels.
const tt = key => PACKS[LANG]?.team?.[key] || key;
