// Magura UI — vanilla JS, no build step. Interface strings come from t() (i18n.js); paths,
// names and terms are data and are never translated.
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const base = f => String(f).split('/').pop();
const KINDS = ['definition', 'copy', 'transform', 'consume', 'output', 'unknown'];

async function api(path, body) {
  const res = await fetch(path, body === undefined ? {} : {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok || data.error) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}
const errHtml = e => `<span class="err">${esc(e.message)}</span>`;
const root = () => $('root').value.trim();
const fileLink = (f, line) =>
  `<a class="ent path" title="${esc(f)}" onclick='snippet(${JSON.stringify(f)}, ${line || 1})'>${esc(f)}</a>`;

// ── tabs, theme, language ─────────────────────────────
function showTab(name) {
  document.querySelectorAll('.tab').forEach(b => b.classList.toggle('active', b.dataset.tab === name));
  document.querySelectorAll('.panel').forEach(p => p.classList.toggle('active', p.id === 'tab-' + name));
  const u = new URL(location.href); u.searchParams.set('tab', name); history.replaceState(null, '', u);
  if (name === 'trace' && lastTrace) drawArrows();
}
document.querySelectorAll('.tab').forEach(b => b.onclick = () => showTab(b.dataset.tab));
const THEMES = ['magura', 'ocean', 'dark', 'light', 'soft', 'summer', 'beach', 'mono-dark', 'mono-light'];
const themeTitle = n => n === 'magura' ? t('theme_auto') : n.split('-').map(w => w[0].toUpperCase() + w.slice(1)).join(' ');
function setTheme(name) {
  const link = $('theme-link');
  if (name === 'magura') { link.disabled = true; link.removeAttribute('href'); document.documentElement.removeAttribute('data-theme'); }
  else { link.href = `/ui/themes/${name}.css`; link.disabled = false; document.documentElement.setAttribute('data-theme', name); }
  try { localStorage.setItem('magura-theme', name === 'magura' ? '' : name); } catch (e) {}
  $('theme').value = name;
  if (lastTrace) setTimeout(drawArrows, 50);
}
function fillThemes() {
  let cur = '';
  try { cur = localStorage.getItem('magura-theme') || ''; } catch (e) {}
  $('theme').innerHTML = THEMES.map(n => `<option value="${n}">${esc(themeTitle(n))}</option>`).join('');
  $('theme').value = THEMES.includes(cur) ? cur : 'magura';
}
$('theme').onchange = () => setTheme($('theme').value);
$('lang').innerHTML = LANGS.map(([c, l]) => `<option value="${c}">${esc(l)}</option>`).join('');
$('lang').value = LANG;
$('lang').onchange = () => setLang($('lang').value);
langHooks.push(fillThemes, showSources, () => { if (lastTrace) renderTrace(lastTrace); });

// ── the project folder and its sources ────────────────
let sources = null;
async function openRoot() {
  try {
    sources = await api('/api/sources', { root: root() });
    try { localStorage.setItem('magura-root', root()); } catch (e) {}
  } catch (e) { sources = null; $('sources').innerHTML = errHtml(e); return; }
  showSources();
}
function showSources() {
  if (!sources) return;
  const s = sources;
  const item = (on, label, title) => `<span class="${on ? 'on' : 'off'}" title="${esc(title || '')}">${on ? '●' : '○'} ${esc(label)}</span>`;
  if (s.remote) {                    // a remote project: which sources are saved, never where they are
    $('sources').innerHTML = `<span class="on">🌐 ${esc(s.remote)}</span>` + [
      item(s.store, 'simargl', t('src_remote')), item(s.gamayun, 'gamayun', t('src_remote')),
      item(s.map, 'svitovyd', t('src_remote')), item(s.glossary, t('src_glossary'), t('src_remote')),
      item(s.boyan, 'boyan', t('src_remote'))].join('');
    document.querySelectorAll('.src').forEach(c => {
      const have = { simargl: s.store, gamayun: s.gamayun, svitovyd: s.map, bm25: s.bm25, glossary: s.glossary && s.map, boyan: s.boyan }[c.value];
      c.disabled = !have; c.checked = !!have;
    });
    return;
  }
  $('sources').innerHTML = [
    item(s.store, 'simargl', s.store ? `${s.store} · ${s.project}` : t('src_missing')),
    item(s.gamayun, 'gamayun', s.gamayun || t('src_missing')),
    item(s.map, 'svitovyd', s.map || t('src_missing')),
    item(s.bm25, 'bm25', s.bm25 || t('bm25_missing')),
    item(s.map_d3, t('src_d3'), ''),
    item(s.glossary, t('src_glossary') + (s.glossaries && s.glossaries.length ? ': ' + s.glossaries.join(', ') : ''), s.glossary || t('src_missing')),
    item(s.vectors, t('src_vectors'), t('src_vectors_title')),
    item(s.boyan, 'boyan', s.boyan || t('src_missing')),
  ].join('') + (s.notes || []).map(n => `<span class="dim">${esc(n)}</span>`).join('');
  document.querySelectorAll('.src').forEach(c => {
    const have = { simargl: s.store, gamayun: s.gamayun, svitovyd: s.map, bm25: s.bm25, glossary: s.glossary && s.map, boyan: s.boyan }[c.value];
    c.disabled = !have; if (!have) c.checked = false;
  });
}
$('open').onclick = openRoot;
$('root').onkeydown = e => { if (e.key === 'Enter') openRoot(); };

async function snippet(path, line) {
  try {
    const s = await api('/api/snippet', { root: root(), path, line });
    $('snip').innerHTML = `<h2 class="path">${esc(path)}:${line}</h2><pre class="snip">${
      s.lines.map((l, i) => `<span class="${s.from + i === line ? 'hit' : ''}">${String(s.from + i).padStart(5)}  ${esc(l)}</span>`).join('\n')
    }</pre>`;
    $('snip').scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  } catch (e) { $('snip').innerHTML = errHtml(e); }
}

// ── consensus ───────────────────────────────────────
$('cons-go').onclick = async () => {
  const task = $('cons-task').value.trim();
  if (!task) return;
  const tools = [...document.querySelectorAll('.src')].filter(c => c.checked && !c.disabled).map(c => c.value);
  $('cons-status').textContent = t('working'); $('cons-out').innerHTML = '';
  try {
    const r = await api('/api/consensus', { root: root(), task, tools,
      top: +$('cons-top').value, singles: +$('cons-singles').value, expand: +$('cons-expand').value });
    const n = r.used.length;
    // why each source found a file (simargl: the nearest past tasks that changed it; gamayun: the terms; svitovyd: the names;
    // glossary: term -> name); a task's title may hold commas, so simargl's line is shown as it is
    const why = {};
    Object.entries(r.tools).forEach(([tl, xs]) => xs.forEach(x => {
      const f = x.now || x.file;
      if (x.why) (why[f] = why[f] || []).push(`${tl}: ${tl === 'simargl' ? x.why : [...new Set(String(x.why).split(',').map(s => s.trim()))].join(', ')}`);
    }));
    const marks = x => [x.share ? t('companion', { p: (x.share * 100).toFixed(1) }) : '',
                        x.was ? t('was', { p: x.was.join(', ') }) : '', x.gone ? t('gone') : ''].filter(Boolean);
    const fused = r.fused.filter(x => !x.gone).slice(0, r.top).map((x, i) => `<tr><td class="n">${i + 1}</td>
      <td>${fileLink(x.file)}${(why[x.file] || []).map(w => `<div class="dim mono">${esc(w.slice(0, w.startsWith('simargl: ') ? 170 : 140))}</div>`).join('')}</td>
      <td class="n">${x.tools}/${n}</td><td>${Object.entries(x.ranks).map(([tl, rk]) => `<span class="chip">${esc(tl)} #${rk}</span>`).join('')}</td>
      <td class="dim">${marks(x).map(esc).join('<br>')}</td></tr>`).join('');
    const words = (r.identifiers || []).map(w => typeof w === 'object' ? w.word : w);
    const gone = r.fused.slice(0, r.top).filter(x => x.gone).length;
    const by = r.boyan;                  // boyan: the project's names for the task, its words added to the query
    const boyanHtml = by ? `<p>${esc(t('boyan_names'))} ${(by.names || []).map(x => `<span class="chip">${esc(x.name)}</span>`).join('') || '—'}</p>
      ${(by.words || []).length ? `<p>${esc(by.used_words ? t('boyan_words') : t('boyan_words_off'))} ${by.words.map(w => `<span class="chip">${esc(w)}</span>`).join('')}</p>` : ''}` : '';
    const extra = `${boyanHtml}${words.length ? `<p>${esc(t('words'))} ${words.slice(0, 15).map(w => `<span class="chip">${esc(w)}</span>`).join('')}</p>` : ''}
      ${Object.keys(r.overlap || {}).length ? `<p class="dim">${esc(t('overlap'))} ${Object.entries(r.overlap).map(([k, v]) => `${esc(k.replace('|', ' ∩ '))} ${v}`).join(' · ')}</p>` : ''}
      <p class="dim">${esc(t('times'))} ${Object.entries(r.times || {}).map(([k, v]) => `${esc(k)} ${v} s`).join(' · ')}${gone ? ' · ' + esc(t('gone_n', { n: gone })) : ''}</p>`;
    const lone = Object.entries(r.singles).flatMap(([tl, fs]) => fs.map(f =>
      `<tr><td>${fileLink(f)}</td><td><span class="chip lone">${esc(tl)}</span></td></tr>`)).join('');
    const errs = Object.entries(r.errors || {}).map(([k, v]) => `<div class="dim">${esc(k)}: ${esc(v)}</div>`).join('');
    $('cons-out').innerHTML = `<h2>${esc(t('fused', { n, list: r.used.join(', ') }))}</h2>
      <table class="h"><tr><th class="n">#</th><th>${t('file')}</th><th class="n">${t('agree')}</th><th>${t('ranks')}</th><th></th></tr>${fused}</table>
      <h2>${esc(t('singles_h'))}</h2><p class="dim">${esc(t('singles_why'))}</p>
      <table class="h"><tr><th>${t('file')}</th><th>${t('source')}</th></tr>${lone || `<tr><td class="dim">—</td><td></td></tr>`}</table>${extra}${errs}`;
    $('cons-status').textContent = t('candidates', { n: r.candidates.length });
  } catch (e) { $('cons-status').textContent = ''; $('cons-out').innerHTML = errHtml(e); }
};

// ── trace: lanes of layers, file cards, arrows ────────
// pinned: files taken onto the picture from a lane's "… N more" list (with the files they
// share an arrow with); opened: lanes whose full list is unfolded
let lastTrace = null, selected = null, pinned = new Set(), opened = new Set();
$('tr-go').onclick = async () => {
  const field = $('tr-field').value.trim();
  if (!field) return;
  $('tr-status').textContent = t('working'); $('tr-out').innerHTML = ''; $('snip').innerHTML = '';
  try {
    lastTrace = await api('/api/trace', { root: root(), field, scope: $('tr-scope').value.trim(), tests: $('tr-tests').checked });
    selected = null; pinned = new Set(); opened = new Set();
    renderTrace(lastTrace);
    $('tr-status').textContent = '';
  } catch (e) { $('tr-status').textContent = ''; $('tr-out').innerHTML = errHtml(e); }
};
$('tr-n').onchange = () => lastTrace && drawArrows();
$('tr-history').onchange = () => lastTrace && drawArrows();

const PER_LANE = 14;
function renderTrace(r) {
  const used = r.order.filter(L => (r.lanes[L] || []).length);
  const legend = KINDS.map(k => `<span><i class="k ${k}"></i>${esc(t('kind_' + k))}</span>`).join('');
  const table = `<table class="h"><tr><th>${t('layer')}</th>${KINDS.map(k => `<th class="n">${esc(t('kind_' + k))}</th>`).join('')}</tr>${
    used.map(L => `<tr><td>${esc(t('layer_' + L))}</td>${KINDS.map(k => `<td class="n">${r.table[L][k] || ''}</td>`).join('')}</tr>`).join('')}</table>`;
  const dead = r.verdict.startsWith('written only');
  $('tr-out').innerHTML = `<div class="verdict ${dead ? 'dead' : ''}"><b>${esc(r.field)}</b> — ${esc(t('mentions_in', { n: r.mentions, f: r.files }))}. ${esc(r.verdict)}</div>
    <div class="legend">${legend}<span><svg width="30" height="8"><path d="M0 4 H30" stroke="currentColor"/></svg>${esc(t('arrow_code'))}</span>
      <span><svg width="30" height="8"><path d="M0 4 H30" stroke="currentColor" stroke-dasharray="5 4"/></svg>${esc(t('arrow_history'))}</span></div>
    <div class="picture" id="pic"><svg class="arrows" id="svg"></svg><div class="lanes" id="lanes"></div></div>
    <p class="dim">${esc(t('picture_hint'))}</p>
    <div id="sel"></div>
    <h2>${esc(t('by_layer'))}</h2>${table}
    ${r.inline.length ? `<h2>${esc(t('inline_h'))}</h2><table class="h">${r.inline.map(a =>
      `<tr><td class="mono">${esc(a.from)} → ${esc(a.to)}</td><td class="n">×${a.n}</td><td>${a.at.map(x => { const [f, l] = x.split(/:(?=\d+$)/); return fileLink(f, +l); }).join('<br>')}</td></tr>`).join('')}</table>` : ''}
    ${r.related.length ? `<h2>${esc(t('related_h'))}</h2><div>${r.related.map(([n, c]) => `<span class="chip">${esc(n)} ×${c}</span>`).join('')}</div>` : ''}`;
  renderLanes();
}

// the files a file shares an arrow with: code arrows and history bridges
function linkedTo(p) {
  const r = lastTrace, linked = new Set([p]);
  r.file_arrows.forEach(a => { if (a.from === p) linked.add(a.to); if (a.to === p) linked.add(a.from); });
  r.bridges.forEach(b => { if (b.a === p) linked.add(b.b); if (b.b === p) linked.add(b.a); });
  return linked;
}

// a lane shows its first PER_LANE cards and the pinned ones; the rest stay behind "… N more",
// which unfolds a compact list (a click there pins the file and its linked files)
function renderLanes() {
  const r = lastTrace;
  const linked = selected ? linkedTo(selected) : new Set();
  $('lanes').innerHTML = r.order.filter(L => (r.lanes[L] || []).length).map(L => {
    const cards = r.lanes[L];
    const shown = cards.filter((c, i) => i < PER_LANE || pinned.has(c.path));
    const rest = cards.filter((c, i) => i >= PER_LANE && !pinned.has(c.path));
    const list = opened.has(L) ? `<div class="morelist">${rest.map(c =>
      `<div class="mrow${linked.has(c.path) ? ' lk' : ''}" data-path="${esc(c.path)}" title="${esc(c.path)}">${esc(base(c.path))} <span class="dim">${c.n}</span></div>`).join('')}</div>` : '';
    return `<div class="lane"><h3>${esc(t('layer_' + L))} · ${cards.length}</h3>${shown.map(c => card(c)).join('')}${
      rest.length ? `<a class="more" data-lane="${esc(L)}">${esc(t(opened.has(L) ? 'less' : 'more', { n: rest.length }))}</a>${list}` : ''}</div>`;
  }).join('');
  document.querySelectorAll('#lanes .card').forEach(el => el.onclick = () => selectFile(el.dataset.path));
  document.querySelectorAll('#lanes a.more').forEach(el => el.onclick = () => {
    const L = el.dataset.lane;
    opened.has(L) ? opened.delete(L) : opened.add(L);
    renderLanes();
  });
  document.querySelectorAll('#lanes .mrow').forEach(el => el.onclick = () => {
    const p = el.dataset.path;
    linkedTo(p).forEach(x => pinned.add(x));
    selected = null;
    renderLanes();
    selectFile(p);
    const c = document.querySelector(`#lanes .card[data-path="${CSS.escape(p)}"]`);
    if (c) c.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'smooth' });
  });
  if (selected) markSelected(); else requestAnimationFrame(drawArrows);
}

function card(c) {
  const total = c.n || 1;
  const bar = KINDS.filter(k => c.kinds[k]).map(k => `<span class="k-${k}" style="width:${100 * c.kinds[k] / total}%;background:var(--k-${k})"></span>`).join('');
  return `<div class="card" data-path="${esc(c.path)}" title="${esc(c.path)}"><div class="name">${esc(base(c.path))}</div>
    <div class="dim">${c.n} · ${KINDS.filter(k => c.kinds[k]).map(k => `${esc(t('kind_' + k))} ${c.kinds[k]}`).join(', ')}</div>
    <div class="bar">${bar}</div></div>`;
}

function drawArrows() {
  const r = lastTrace, pic = $('pic'), svg = $('svg');
  if (!r || !pic || !svg) return;
  const box = pic.getBoundingClientRect();
  const pos = {};
  document.querySelectorAll('#lanes .card').forEach(el => {
    const b = el.getBoundingClientRect();
    pos[el.dataset.path] = { l: b.left - box.left + pic.scrollLeft, r: b.right - box.left + pic.scrollLeft,
                             y: b.top - box.top + pic.scrollTop + b.height / 2 };
  });
  svg.setAttribute('width', pic.scrollWidth); svg.setAttribute('height', pic.scrollHeight);
  const n = +$('tr-n').value;
  const shown = r.file_arrows.filter(a => pos[a.from] && pos[a.to]).slice(0, n);
  const hist = $('tr-history').checked ? r.bridges.filter(b => pos[b.a] && pos[b.b]).slice(0, n) : [];
  const path = (a, b) => {
    const A = pos[a], B = pos[b];
    const x1 = A.r <= B.l ? A.r : A.l, x2 = A.r <= B.l ? B.l : B.r;
    const dx = Math.max(40, Math.abs(x2 - x1) / 2) * (x2 >= x1 ? 1 : -1);
    return `M${x1} ${A.y} C ${x1 + dx} ${A.y}, ${x2 - dx} ${B.y}, ${x2} ${B.y}`;
  };
  // with a file selected, its arrows stand out and the rest fade
  const cls = (a, b) => !selected ? '' : (a === selected || b === selected ? 'hot' : 'faint');
  svg.innerHTML = `<defs><marker id="ah" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="6" markerHeight="6" orient="auto">
      <path d="M0 0 L8 4 L0 8 z" fill="var(--accent)"/></marker></defs>` +
    shown.map(a => `<path class="${cls(a.from, a.to)}" marker-end="url(#ah)" d="${path(a.from, a.to)}"><title>${esc(a.how)}</title></path>`).join('') +
    hist.map(b => `<path class="history ${cls(b.a, b.b)}" d="${path(b.a, b.b)}"></path>`).join('');
}
window.addEventListener('resize', () => lastTrace && drawArrows());

// highlight the selected card and its linked files (cards and rows of the open lists)
function markSelected() {
  const linked = selected ? linkedTo(selected) : new Set();
  document.querySelectorAll('#lanes .card').forEach(el => {
    el.classList.toggle('sel', !!selected && el.dataset.path === selected);
    el.classList.toggle('dim', !!selected && !linked.has(el.dataset.path));
  });
  document.querySelectorAll('#lanes .mrow').forEach(el => el.classList.toggle('lk', !!selected && linked.has(el.dataset.path)));
  drawArrows();
}

function selectFile(p) {
  const r = lastTrace;
  selected = selected === p ? null : p;
  markSelected();
  if (!selected) { $('sel').innerHTML = ''; return; }
  const ins = r.file_arrows.filter(a => a.to === p), outs = r.file_arrows.filter(a => a.from === p);
  const br = r.bridges.filter(b => b.a === p || b.b === p);
  const lines = (r.lines[p] || []).map(l => `<div class="ln" onclick='snippet(${JSON.stringify(p)}, ${l.line})'><i class="k ${l.kind}"></i>${l.line}: ${esc(l.text)}</div>`).join('');
  const lst = (as, key, word) => as.map(a => `<div>${word} ${fileLink(a[key])} <span class="dim">— ${esc(a.how)}, ${a.at.length}</span></div>`).join('');
  $('sel').innerHTML = `<h2 class="path">${esc(p)}</h2>
    ${ins.length ? `<h3>${esc(t('comes_from'))}</h3>${lst(ins, 'from', '←')}` : ''}
    ${outs.length ? `<h3>${esc(t('goes_to'))}</h3>${lst(outs, 'to', '→')}` : ''}
    ${br.length ? `<h3>${esc(t('together'))}</h3>${br.map(b => `<div>~ ${fileLink(b.a === p ? b.b : b.a)} <span class="dim">n=${b.n}, G²=${b.g2}</span></div>`).join('')}` : ''}
    <h3>${esc(t('mentions_h'))}</h3><div class="lines">${lines}</div>`;
}

// ── image ─────────────────────────────────────────────
$('im-go').onclick = async () => {
  const term = $('im-term').value.trim();
  if (!term) return;
  $('im-status').textContent = t('working'); $('im-out').innerHTML = '';
  try {
    const r = await api('/api/image', { root: root(), term });
    $('im-out').innerHTML = r.names.length ? `<table class="h"><tr><th>${t('name')}</th><th class="n">${t('covers')}</th><th>${t('defined_in')}</th><th>${t('used_in')}</th></tr>${
      r.names.map(m => `<tr><td class="mono">${esc(m.name)}${m.via !== term ? ` <span class="dim">(${esc(m.via)})</span>` : ''}</td><td class="n">${m.score.toFixed(2)}</td>
        <td>${m.defined_in.slice(0, 4).map(f => fileLink(f)).join('<br>')}</td>
        <td>${m.used_in.slice(0, 6).map(f => fileLink(f)).join('<br>')}${m.used_in.length > 6 ? `<div class="dim">+${m.used_in.length - 6}</div>` : ''}</td></tr>`).join('')}</table>`
      : `<p class="dim">${esc(t('no_names', { term }))}</p>`;
    $('im-status').textContent = '';
  } catch (e) { $('im-status').textContent = ''; $('im-out').innerHTML = errHtml(e); }
};

// ── search ────────────────────────────────────────────
$('se-go').onclick = async () => {
  const task = $('se-task').value.trim();
  if (!task) return;
  $('se-status').textContent = t('working'); $('se-out').innerHTML = '';
  try {
    const r = await api('/api/search', { root: root(), task, expand: +$('se-expand').value });
    $('se-out').innerHTML = `<p>${esc(t('terms_in_task'))} ${r.terms.map(x => `<span class="chip">${esc(x)}</span>`).join('') || '—'}</p>
      ${r.near.length ? `<p>${esc(t('near'))} ${r.near.map(([x, s]) => `<span class="chip">${esc(x)} ${s.toFixed(2)}</span>`).join('')}</p>` : ''}
      <table class="h"><tr><th class="n">#</th><th>${t('file')}</th><th class="n">${t('score')}</th><th>${t('why')}</th></tr>${
        r.files.map((f, i) => `<tr><td class="n">${i + 1}</td><td>${fileLink(f.path)}</td><td class="n">${f.score.toFixed(2)}</td>
          <td class="mono">${f.why.map(w => `${esc(w.term)} → ${esc(w.name)} (${esc(w.how)})`).join('<br>')}</td></tr>`).join('')}</table>`;
    $('se-status').textContent = '';
  } catch (e) { $('se-status').textContent = ''; $('se-out').innerHTML = errHtml(e); }
};

// ── start ─────────────────────────────────────────────
(async function start() {
  fillThemes(); applyLang();
  const q = new URLSearchParams(location.search);
  if (q.get('tab')) showTab(q.get('tab'));
  try {
    const p = await api('/api/projects');
    let saved = '', savedStart = '';
    try {
      saved = localStorage.getItem('magura-root') || '';
      savedStart = localStorage.getItem('magura-start') || '';
      localStorage.setItem('magura-start', p.start);
    } catch (e) {}
    // magura started in another folder opens that folder, not the one this browser saw last
    $('root').value = q.get('root') || (savedStart === p.start ? saved : '') || p.start;
    // a select, not a datalist: a datalist shows only the folders that match what the field holds
    fillRoots(p);
    $('roots').onchange = () => { $('root').value = $('roots').value; openRoot(); };
  } catch (e) {}
  openRoot();
  loadRemote();
})();

// ── remote projects: the tools' web UIs on other devices ──
// The page writes the values and never gets them back: the list says only which sources are saved.
let lastProjects = null, remoteProjects = [], remoteChecks = {};
function fillRoots(p) {
  if (p) lastProjects = p;
  p = lastProjects || { start: '', known: [] };
  const all = [...new Set([$('root').value, p.start, ...p.known])].filter(x => x && !x.startsWith('remote:'));
  $('roots').innerHTML = all.map(x => `<option value="${esc(x)}">${esc(x)}</option>`).join('') +
    remoteProjects.map(r => `<option value="${esc('remote:' + r.name)}">🌐 ${esc(r.name)}</option>`).join('');
  $('roots').value = $('root').value;
}
async function loadRemote() {
  try { remoteProjects = (await api('/api/remote')).projects; } catch (e) { remoteProjects = []; }
  drawRemote(); fillRoots();
}
function drawRemote() {
  const SRC = ['simargl', 'gamayun', 'svitovyd', 'glossary', 'boyan'];
  $('rm-projects').innerHTML = remoteProjects.map(r => `<option value="${esc(r.name)}">`).join('');
  if (!remoteProjects.length) { $('rm-list').innerHTML = `<p class="dim">${esc(t('rm_none'))}</p>`; return; }
  $('rm-list').innerHTML = `<table class="h"><tr><th>${esc(t('rm_project'))}</th>${SRC.map(s => `<th>${s}</th>`).join('')}<th></th></tr>` +
    remoteProjects.map((r, i) => `<tr><td><b>${esc(r.name)}</b></td>${SRC.map(s => {
      const c = (remoteChecks[r.name] || {})[s];
      const mark = !r.sources[s] ? '<span class="dim">—</span>'
        : c === undefined ? '●' : c === 'ok' ? `<span title="${esc(t('rm_ok'))}">✓</span>` : `<span class="err">✗</span>`;
      const forget = r.sources[s] ? ` <a class="ent dim" data-forget="${i}" data-src="${s}">${esc(t('rm_forget'))}</a>` : '';
      return `<td>${mark}${forget}${c && c !== 'ok' ? `<div class="dim" style="max-width:220px">${esc(c)}</div>` : ''}</td>`;
    }).join('')}<td><button class="small" data-check="${i}">${esc(t('rm_check'))}</button>
      <button class="small" data-del="${i}">${esc(t('rm_delete'))}</button></td></tr>`).join('') + '</table>';
  $('rm-list').querySelectorAll('[data-check]').forEach(b => b.onclick = async () => {
    const name = remoteProjects[+b.dataset.check].name;
    b.disabled = true; b.textContent = t('working');
    try { remoteChecks[name] = (await api('/api/remote/check', { project: name })).check; }
    catch (e) { $('rm-status').textContent = e.message; }
    drawRemote();
  });
  $('rm-list').querySelectorAll('[data-del]').forEach(b => b.onclick = async () => {
    const name = remoteProjects[+b.dataset.del].name;
    remoteProjects = (await api('/api/remote/delete', { project: name })).projects;
    delete remoteChecks[name]; drawRemote(); fillRoots();
  });
  $('rm-list').querySelectorAll('[data-forget]').forEach(a => a.onclick = async () => {
    const name = remoteProjects[+a.dataset.forget].name;
    remoteProjects = (await api('/api/remote/delete', { project: name, source: a.dataset.src })).projects;
    delete remoteChecks[name]; drawRemote(); fillRoots();
  });
}
const RM_PORTS = { simargl: 8099, gamayun: 8095, svitovyd: 8097, glossary: 8090, boyan: 8094 };
function rmSourceHints() {
  const s = $('rm-source').value;
  $('rm-port').placeholder = RM_PORTS[s];
  $('rm-name').placeholder = t('rm_ph_' + s);
}
$('rm-source').onchange = rmSourceHints;
langHooks.push(rmSourceHints, drawRemote);
rmSourceHints();
$('rm-save').onclick = async () => {
  const body = { project: $('rm-project').value.trim(), source: $('rm-source').value, host: $('rm-host').value.trim(),
                 port: $('rm-port').value || RM_PORTS[$('rm-source').value], user: $('rm-user').value.trim(),
                 password: $('rm-pass').value, name: $('rm-name').value.trim() };
  if (!body.project || !body.host || !body.name) { $('rm-status').textContent = t('rm_need'); return; }
  try {
    remoteProjects = (await api('/api/remote/save', body)).projects;
    // the values leave the page: nothing typed stays to be read back
    ['rm-host', 'rm-port', 'rm-user', 'rm-pass', 'rm-name'].forEach(id => { $(id).value = ''; });
    delete remoteChecks[body.project];
    $('rm-status').textContent = t('rm_saved');
    drawRemote(); fillRoots();
  } catch (e) { $('rm-status').textContent = e.message; }
};
