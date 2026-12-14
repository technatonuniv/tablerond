/* Per-tab authentication and private data transfers. Loaded before app.js. */
'use strict';

// Cookies can be sent to another port. This second proof stays scoped to the current origin and tab.
// sessionStorage survives a reload, but a new server always invalidates the previous key.
const request = (() => {
  const match = location.hash.match(/^#key=([A-Za-z0-9_-]{43})$/);
  let key = match ? match[1] : '';
  if (match) history.replaceState(null, '', '/');
  try {
    if (match) sessionStorage.setItem('tablerond.key', key);
    else key = sessionStorage.getItem('tablerond.key') || '';
  } catch { /* The launch fragment still works with storage disabled. */ }
  const bytes = text => new TextEncoder().encode(text);
  const hex = buffer => Array.from(new Uint8Array(buffer), b => b.toString(16).padStart(2, '0')).join('');
  const signingKey = key && crypto.subtle.importKey('raw', bytes(key), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
  const sign = async text => hex(await crypto.subtle.sign('HMAC', await signingKey, bytes(text)));
  const token = key && sign('private-api');
  // An old tab may still be open after another service has taken over the port. Never send the master key.
  async function checkInstance(keepalive) {
    const nonce = hex(crypto.getRandomValues(new Uint8Array(16)));
    const response = await fetch('/api/hello?challenge=' + nonce, { mode: 'same-origin', redirect: 'error', keepalive });
    const info = await response.json();
    if (!response.ok || typeof info.demo !== 'boolean' || info.proof !== await sign('instance:' + nonce + ':' + Number(info.demo))) {
      throw new Error('locked');
    }
  }
  let verifying;
  return async (path, body, keepalive = false) => {
    if (!key || !path.startsWith('/api/')) throw new Error('locked');
    // Concurrent preview requests can share a challenge. Never cache a completed one.
    if (keepalive) await checkInstance(true);
    else await (verifying ||= checkInstance(false).finally(() => { verifying = null; }));
    const opts = { mode: 'same-origin', credentials: 'same-origin', redirect: 'error', keepalive,
      headers: { 'X-Tablerond-Key': await token } };
    if (body !== undefined) {
      opts.method = 'POST';
      opts.headers['Content-Type'] = 'application/json';
      opts.body = JSON.stringify(body);
    }
    const r = await fetch(path, opts);
    if (!r.ok) {
      const data = await r.json().catch(() => ({}));
      throw new Error(data.error || 'HTTP ' + r.status);
    }
    return r;
  };
})();

async function api(path, body, keepalive) {
  return (await request(path, body, keepalive)).json();
}

async function downloadFile(path) {
  try {
    const response = await request(path);
    const name = (response.headers.get('Content-Disposition') || '').match(/filename\*=UTF-8''(.*)/i);
    // Always force a download. In particular, never navigate to exported HTML under the application origin.
    const url = URL.createObjectURL(new Blob([await response.blob()], { type: 'application/octet-stream' }));
    const link = document.createElement('a');
    link.download = name ? decodeURIComponent(name[1]) : 'attachment';
    link.href = url;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  } catch (e) { fail(e); }
}

const attachmentUrls = new Map(), attachmentSources = new WeakMap();
const previews = typeof IntersectionObserver === 'undefined' ? null : new IntersectionObserver(entries => {
  for (const entry of entries) {
    const link = entry.target;
    if (!link.isConnected) previews.unobserve(link);
    if (entry.isIntersecting && link.isConnected) showAttachment(link);
    else hideAttachment(link);
  }
}, { rootMargin: '320px' });

function releaseAttachments() {
  previews?.disconnect();
  for (const item of attachmentUrls.values()) if (item.url) URL.revokeObjectURL(item.url);
  attachmentUrls.clear();
}

function loadAttachment(link, path, image) {
  attachmentSources.set(link, { path, image });
  if (previews) previews.observe(link);
  else queueMicrotask(() => showAttachment(link));
}

function hideAttachment(link) {
  const { path, image } = attachmentSources.get(link);
  const item = attachmentUrls.get(path);
  if (!item || !item.links.delete(link)) return;
  link.removeAttribute('href');
  image?.removeAttribute('src');
  if (!item.links.size) {
    if (item.url) URL.revokeObjectURL(item.url);
    attachmentUrls.delete(path);
  }
}

async function showAttachment(link) {
  if (!link.isConnected) return;
  const { path, image } = attachmentSources.get(link);
  let item = attachmentUrls.get(path);
  if (!item) {
    item = { links: new Set(), blob: request(path).then(r => r.blob()) };
    attachmentUrls.set(path, item);
  }
  item.links.add(link);
  try {
    const blob = await item.blob;
    if (!link.isConnected || attachmentUrls.get(path) !== item || !item.links.has(link)) return;
    if (image && !/^image\/(png|jpeg|gif|webp)$/.test(blob.type)) throw new Error('Invalid image');
    item.url ||= URL.createObjectURL(image ? blob : new Blob([blob], { type: 'text/plain; charset=utf-8' }));
    link.href = item.url;
    if (image) image.src = item.url;
  } catch (e) { if (link.isConnected) link.title = e.message; }
}

// Text is persisted by the authenticated server. Only harmless preferences remain in localStorage.
const drafts = new Map(), draftTimers = new Map(), draftWrites = new Map();
const newKey = pid => 'new/' + pid;
async function loadDrafts() {
  const saved = await api('/api/drafts');
  for (const [k, text] of Object.entries(saved)) drafts.set(k, text);
  let keys;
  try { keys = Object.keys(localStorage).filter(k => k.startsWith('tablerond.draft.')); } catch { return; }
  for (const legacy of keys) {
    const text = store.get(legacy, null);
    if (typeof text !== 'string') continue;
    const oldKey = legacy.slice('tablerond.draft.'.length);
    const key = oldKey === 'new' && S.newForm.project ? newKey(S.newForm.project) : oldKey;
    try {
      const result = await api('/api/drafts', { key, text, migrate: true });
      if (result.recovered) toast(t('draftRecovered'), 10000);
      else drafts.set(key, text);
      if (result.saved && store.get(legacy, null) === text) localStorage.removeItem(legacy);
    } catch { toast(t('draftMigration'), 10000); }
  }
}

function flushDraft(key, keepalive = false) {
  clearTimeout(draftTimers.get(key));
  draftTimers.delete(key);
  const text = drafts.get(key) || '';
  // Serialize saves for a single draft, so a delayed update cannot resurrect a sent message.
  const write = () => api('/api/drafts', { key, text }, keepalive && text.length < 12000);
  const previous = draftWrites.get(key);
  const current = (previous ? previous.then(write) : write()).catch(fail).finally(() => {
    if (draftWrites.get(key) === current) draftWrites.delete(key);
  });
  draftWrites.set(key, current);
  return current;
}

function setDraft(key, text) {
  drafts.set(key, text);
  clearTimeout(draftTimers.get(key));
  if (!text) return flushDraft(key);
  draftTimers.set(key, setTimeout(() => flushDraft(key), 250));
}

function savePendingDrafts() {
  for (const key of draftTimers.keys()) flushDraft(key, true);
}
addEventListener('visibilitychange', () => { if (document.hidden) savePendingDrafts(); });
addEventListener('pagehide', savePendingDrafts);
