'use strict';
const $ = id => document.getElementById(id);
const token = document.querySelector('meta[name=dashboard-token]').content;
let state, selected, reviewed, serial = 0, busy = false;
const cache = new Map();
function changed(key, value, render) {
  const stamp = JSON.stringify(value);
  if (stamp !== cache.get(key)) { render(); cache.set(key, stamp); }
}
function node(tag, text, cls) {
  const e = document.createElement(tag); e.textContent = text; if (cls) e.className = cls; return e;
}
async function api(path, method = 'GET', data) {
  const headers = method === 'GET' ? {} : {'X-Dashboard-Token': token};
  let body = data;
  if (data && !(data instanceof FormData)) { headers['Content-Type'] = 'application/json'; body = JSON.stringify(data); }
  const r = await fetch(path, {method, headers, body});
  const json = await r.json(); if (!r.ok) throw Error(json.error || 'Request failed'); return json;
}
function endpoint(id, action) { return `/api/tools/${encodeURIComponent(id)}/${action}`; }
async function refresh() {
  const seq = ++serial;
  const next = await api('/api/state');
  if (seq !== serial) return;
  state = next;
  if (!state.tools.some(t => t.id === selected)) selected = state.tools.find(t => t.id === 'markdown_merge')?.id || state.tools[0]?.id;
  render();
}
function action(fn) {
  return async () => {
    $('message').textContent = '';
    try { await fn(); await refresh(); } catch (e) { $('message').textContent = e.message; }
  };
}
function render() {
  const t = state.tools.find(t => t.id === selected), j = state.job;
  changed('nav', [selected, state.tools], () => $('scripts').replaceChildren(...state.tools.map(item => {
    const b = node('button', item.name || item.id); b.append(node('small', item.status));
    b.setAttribute('aria-pressed', item.id === selected);
    b.onclick = () => { selected = item.id; $('message').textContent = ''; render(); }; return b;
  })));
  $('title').textContent = t?.name || t?.id || 'No scripts found';
  $('reason').textContent = t?.reason || (t?.status === 'needs approval' ? 'Review the source and approve this version to enable Run.' : '');
  $('source').disabled = !t;
  const priv = t?.private_input_env;
  const accepts = name => !priv && t?.extensions?.some(ext => name.toLowerCase().endsWith(ext));
  $('hint').textContent = priv ? `Private preview only. Configure ${priv} on the server; do not upload credentials.` : `Accepted: ${t?.extensions?.join(', ') || 'none'}. Bold files will be processed.`;
  $('uploadLabel').hidden = !t || !!priv || !t.extensions;
  $('upload').accept = t?.extensions?.join(',') || ''; $('upload').disabled = busy;
  changed('inputs', [t?.digest, state.inputs], () => $('inputs').replaceChildren(...state.inputs.map(s => node('li', s, accepts(s) ? 'compatible' : 'muted'))));
  changed('outputs', [state.outputs, j.outputs], () => $('outputs').replaceChildren(...state.outputs.map(s => {
    const fresh = j.outputs.includes(s); const li = node('li', '', fresh ? 'latest' : '');
    const a = node('a', s); a.href = '/output/' + encodeURIComponent(s); li.append(a);
    if (fresh) li.append(' · latest run'); return li;
  })));
  changed('options', [selected, t?.options], () => $('options').replaceChildren(...Object.entries(t?.options || {}).map(([key, values]) => {
    const label = node('label', key + ' '), select = document.createElement('select'); select.name = key;
    for (const value of values) select.append(node('option', value)); label.append(select); return label;
  })));
  $('run').disabled = busy || t?.status !== 'ready' || j.status === 'running' || (!priv && !state.inputs.some(accepts));
  $('progress').hidden = j.status === 'idle';
  if (j.total) { $('progress').max = j.total; $('progress').value = j.done; }
  else if (j.status === 'running') $('progress').removeAttribute('value');
  else { $('progress').max = 1; $('progress').value = 1; }
  $('status').textContent = j.status === 'idle' ? 'Idle' : `${j.tool}: ${j.status}${j.total ? ` (${j.done}/${j.total})` : ''} · ${j.outputs.length} written · ${j.skipped.length} skipped`;
  changed('details', [j.skipped, j.errors], () => $('details').replaceChildren(...[...j.skipped.map(s => 'Already exists: ' + s), ...j.errors].map(s => node('li', s))));
}
$('rescan').onclick = action(() => api('/api/rescan', 'POST'));
$('source').onclick = action(async () => {
  const tool = state.tools.find(t => t.id === selected);
  const r = await api(endpoint(tool.id, 'source')); reviewed = {id:tool.id, digest:r.digest};
  $('filename').textContent = `scripts/${tool.id}.py`; $('code').textContent = r.source || 'No readable UTF-8 source';
  $('approve').disabled = ['invalid','ready','needs configuration'].includes(tool.status); $('review').showModal();
});
$('close').onclick = () => $('review').close();
$('approve').onclick = action(async () => {
  $('review').close(); await api(endpoint(reviewed.id, 'approve'), 'POST', {digest:reviewed.digest});
});
$('run').onclick = action(async () => {
  const t = state.tools.find(t => t.id === selected);
  const options = Object.fromEntries([...$('options').querySelectorAll('select')].map(s => [s.name,s.value]));
  $('run').disabled = true; await api(endpoint(t.id, 'run'), 'POST', {digest:t.digest, options});
});
$('upload').onchange = action(async () => {
  const id = selected, files = Array.from($('upload').files); busy = true; render();
  try { for (const f of files) { const fd = new FormData(); fd.append('file', f); await api(endpoint(id,'upload'), 'POST', fd); } }
  finally { busy = false; $('upload').value = ''; render(); }
});
async function poll() {
  try { await refresh(); } catch (e) { $('message').textContent = e.message; }
  setTimeout(poll, 1000);
}
poll();
