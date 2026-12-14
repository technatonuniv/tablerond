/* Locale packs are shared with the Python server and loaded from the authenticated local API.
   Keep the offline message usable even before the first authenticated response. */
'use strict';
const I18N = {
  en: { locked: 'Open Tablerond from its launcher ({cmd}).', offline: 'Start Tablerond again ({cmd}).' },
  ru: { locked: 'Откройте Tablerond через ярлык запуска ({cmd}).', offline: 'Запустите Tablerond снова ({cmd}).' },
};
const SYS_KEYS = Object.create(null);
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
  return new RegExp('^\\s*(?:[-*]\\s*)?\\**(?:' + terms.join('|') + ')\\**\\s*[:：]\\s*(.+)$', 'gimu');
}
function unit(n, type) {
  return new Intl.NumberFormat(LANG, { style: 'unit', unit: type, unitDisplay: 'short' }).format(n);
}
