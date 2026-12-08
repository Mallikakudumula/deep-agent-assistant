/* Deep Agent Assistant - front end. Streams events from /api/ask and draws the flow live. */
const $ = (s, r = document) => r.querySelector(s);
const svg = (d, extra = '') => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" ${extra}>${d}</svg>`;
const ICON = {
  database: svg('<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v6c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 11v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6"/>'),
  documents: svg('<path d="M14 3H7a2 2 0 00-2 2v14a2 2 0 002 2h10a2 2 0 002-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h6"/>'),
  web: svg('<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 010 18M12 3a14 14 0 000 18"/>'),
  skill: svg('<path d="M4 5a2 2 0 012-2h12v16H6a2 2 0 00-2 2zM4 19a2 2 0 002 2h12"/>'),
  tool: svg('<path d="M14.7 6.3a4 4 0 005 5L12 19l-7-7 7.7-7.7z"/>'),
  agent: svg('<path d="M12 3l2.5 5.5L20 11l-5.5 2.5L12 19l-2.5-5.5L4 11l5.5-2.5z"/>'),
  question: svg('<path d="M21 12a8 8 0 01-11.5 7.2L4 20l1-4.5A8 8 0 1121 12z"/>'),
  answer: svg('<path d="M20 6L9 17l-5-5"/>'),
  check: svg('<path d="M20 6L9 17l-5-5"/>'),
  info: svg('<circle cx="12" cy="12" r="9"/><path d="M12 8h.01M11 12h1v5h1"/>'),
  warn: svg('<path d="M12 3l10 18H2z"/><path d="M12 10v4M12 17h.01"/>'),
  route: svg('<circle cx="6" cy="6" r="2"/><circle cx="18" cy="18" r="2"/><path d="M8 6h6a4 4 0 010 8h-4a4 4 0 000 8"/>'),
  list: svg('<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>'),
  chev: svg('<path d="M9 6l6 6-6 6"/>', 'width="14" height="14"'),
  layout: svg('<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9h18M9 21V9"/>'),
  chart: svg('<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>'),
};
const SRC = {
  database: { title: 'Database', color: 'db', icon: ICON.database },
  documents: { title: 'Documents', color: 'doc', icon: ICON.documents },
  web: { title: 'Web', color: 'web', icon: ICON.web },
};
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const secs = ms => (ms / 1000).toFixed(1) + 's';
const small = (icon, n = 18) => icon.replace('<svg', `<svg width="${n}" height="${n}"`);

/* ---------- tiny markdown renderer (bold, code, lists, tables, links) ---------- */
function md(src) {
  const inline = s => s.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>').replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/(https?:\/\/[^\s<)]+)/g, '<a href="$1" target="_blank" rel="noopener">$1</a>');
  const lines = esc(src).split('\n');
  let html = '', list = false, i = 0;
  const close = () => { if (list) { html += '</ul>'; list = false; } };
  while (i < lines.length) {
    const l = lines[i];
    if (/^\s*\|/.test(l)) {
      close();
      const rows = [];
      while (i < lines.length && /^\s*\|/.test(lines[i])) { rows.push(lines[i]); i++; }
      const cells = r => r.trim().replace(/^\||\|$/g, '').split('|').map(c => c.trim());
      const body = rows.filter(r => !/^\s*\|[\s:|-]+\|\s*$/.test(r));
      html += '<table>' + body.map((r, k) => '<tr>' + cells(r).map(c => `<${k ? 'td' : 'th'}>${inline(c)}</${k ? 'td' : 'th'}>`).join('') + '</tr>').join('') + '</table>';
      continue;
    }
    const li = l.match(/^\s*(?:[-*\u2022]|\d+\.)\s+(.*)/);
    if (li) { if (!list) { html += '<ul>'; list = true; } html += `<li>${inline(li[1])}</li>`; }
    else if (/^#{1,4}\s/.test(l)) { close(); html += `<p><strong>${inline(l.replace(/^#+\s/, ''))}</strong></p>`; }
    else if (!l.trim()) close();
    else { close(); html += `<p>${inline(l)}</p>`; }
    i++;
  }
  close();
  return html;
}

/* ---------- page state ---------- */
const chat = $('#chat'), qEl = $('#q'), sendBtn = $('#send');
let busy = false, STATUS = null, warmTimer = null, currentConversationId = (crypto.randomUUID ? crypto.randomUUID() : String(Date.now()));

function toast(msg) {
  const t = document.createElement('div');
  t.className = 'toast'; t.textContent = msg;
  document.body.appendChild(t);
  requestAnimationFrame(() => t.classList.add('show'));
  setTimeout(() => { t.classList.remove('show'); setTimeout(() => t.remove(), 300); }, 2200);
}
A2UI.hooks.notify = toast;
A2UI.hooks.onClientError = err => fetch('/api/a2ui/client-error', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ error: err }) }).catch(() => {});

async function loadStatus() {
  STATUS = await (await fetch('/api/status')).json();
  A2UI.configure({ mediaHosts: STATUS.a2ui.mediaHosts });
  const ready = STATUS.live.ready, warming = STATUS.warm && STATUS.warm.state === 'warming';
  $('#modePill').classList.toggle('live', ready);
  $('#modePill').classList.toggle('off', !ready);
  $('#modeText').textContent = ready ? (warming ? 'Warming up...' : `Live agent \u00b7 ${STATUS.live.model.split(':').pop()}`) : 'No LLM configured';
  $('#modePill').title = ready ? `The Deep Agent (LLM) is answering with ${STATUS.live.model}` : STATUS.live.reason;
  clearTimeout(warmTimer);
  if (warming) warmTimer = setTimeout(() => loadStatus().catch(() => {}), 1500);
  $('#verPill').textContent = 'v' + STATUS.version.app;
  document.title = `${STATUS.version.name} v${STATUS.version.app}`;

  const banner = $('#banner');
  if (banner) {
    if (!ready) {
      banner.hidden = false;
      banner.innerHTML = `<div>${ICON.warn.replace('<svg', '<svg width="22" height="22" style="color:var(--web)"')}</div><div><b>The Deep Agent needs an LLM</b>${esc(STATUS.live.reason)}</div><button type="button" id="bannerBtn">Open settings</button>`;
      $('#bannerBtn').onclick = openSettings;
    } else banner.hidden = true;
  }

  const db = STATUS.database, docs = STATUS.documents;
  const rows = db.tables.reduce((a, t) => a + t.rows, 0);
  const types = [...new Set(docs.map(d => d.type.toUpperCase()))].join(', ');
  $('#sourceCards').innerHTML = [
    ['database', 'Database', `${db.tables.length} tables \u00b7 ${rows} rows`, db.ready],
    ['documents', 'Documents', `${docs.length} files \u00b7 ${types}`, docs.length > 0],
    ['web', 'Web', 'web_search \u00b7 fetch_webpage', true],
  ].map(([k, t, s, ok]) => `<div class="src-card"><div class="src-ico" style="background:var(--${SRC[k].color}-bg);color:var(--${SRC[k].color})">${small(SRC[k].icon)}</div>
      <div><b>${t}</b><small>${esc(s)}</small></div><span class="st ${ok ? '' : 'off'}"></span></div>`).join('') +
    `<div class="src-card"><div class="src-ico" style="background:var(--brand-soft);color:var(--brand)">${small(ICON.layout)}</div>
      <div><b>Interface (A2UI)</b><small>${STATUS.a2ui.counts.total} components \u00b7 v${esc(STATUS.a2ui.specVersion)}</small></div><span class="st"></span></div>`;

  $('#skillCount').textContent = STATUS.skills.length;
  $('#skillList').innerHTML = STATUS.skills.map(s => {
    const k = s.source;
    const tag = k ? `<span class="tag" style="background:var(--${SRC[k].color}-bg);color:var(--${SRC[k].color})">${SRC[k].title}</span>`
      : `<span class="tag" style="background:var(--brand-soft);color:var(--brand)">${s.name === 'a2ui-interface' ? 'A2UI' : s.name === 'data-visualization' ? 'Charts' : 'Combine'}</span>`;
    return `<div class="skill" title="${esc(s.description)}">${small(ICON.skill, 14)}<code>${esc(s.name)}</code>${tag}</div>`;
  }).join('');

  $('#docCount').textContent = docs.length;
  $('#docList').innerHTML = docs.map(d => `<div class="doc" title="${d.sections} searchable sections"><span class="badge b-${d.type}">${d.type.toUpperCase()}</span><span class="n">${esc(d.name)}</span></div>`).join('');

  const g = { database: [], chart: [], documents: [], web: [], multi: [], none: [] };
  STATUS.samples.forEach(s => g[s.source] && g[s.source].push(s.text));
  const card = (k, title, sub, items, icon, col) => `<div class="ex-card"><div class="ex-head"><div class="src-ico" style="background:var(--${col}-bg);color:var(--${col})">${small(icon)}</div><div><b>${title}</b><small>${sub}</small></div></div>${items.slice(0, 4).map(t => `<button type="button" data-q="${esc(t)}">${esc(t)}</button>`).join('')}</div>`;
  const exBox = $('#exampleCards');
  if (exBox) exBox.innerHTML =
    card('database', 'Database questions', 'Employees, products, orders', g.database, SRC.database.icon, 'db') +
    card('chart', 'Charts & dashboards', 'Bar, column, line, pie', g.chart, ICON.chart, 'brand') +
    card('documents', 'Document questions', 'PDF, Word and text policies', g.documents, SRC.documents.icon, 'doc') +
    card('web', 'Web & mixed questions', 'Public info or several sources', [...g.web, ...g.multi], SRC.web.icon, 'web') +
    (g.none.length ? card('none', 'Edge cases', 'Nothing to find, and a blocked request', g.none, ICON.info, 'soft') : '');

}

/* ---------- flow diagram ---------- */
const node = (cls, label, icon, state, extra = '') => `<div class="node ${cls} ${state} ${extra}">${icon}<span>${esc(label)}</span></div>`;
function makeFlow() {
  const el = document.createElement('div');
  el.className = 'flow';
  el.innerHTML = `<div class="flow-row">
    ${node('n-q', 'Question', ICON.question, 'done')}<span class="conn done"></span>
    ${node('n-agent', 'Deep Agent', ICON.agent, 'active')}<span class="conn c-br"></span>
    <div class="branches"><div class="branch-hint">Choosing the right source...</div></div>
    <span class="conn c-ui" hidden></span>${node('n-ui', 'A2UI interface', ICON.layout, '').replace('class="node', 'hidden class="node')}
    <span class="conn c-ans"></span>${node('n-ans', 'Answer', ICON.answer, '')}
  </div>`;
  return el;
}
function ensureBranch(flow, src) {
  const box = $('.branches', flow);
  const hint = $('.branch-hint', box); if (hint) hint.remove();
  let b = $(`.branch[data-src="${src}"]`, box);
  if (!b) {
    b = document.createElement('div');
    b.className = 'branch'; b.dataset.src = src; b.dataset.calls = '0';
    b.innerHTML = node('n-skill', 'Skill', ICON.skill, '', `s-${src}`) + '<span class="conn"></span>' +
      node('n-tool', 'Tool', ICON.tool, '', `s-${src}`) + '<span class="conn"></span>' +
      node('n-src', SRC[src].title, SRC[src].icon, '', `s-${src}`);
    box.appendChild(b);
  }
  return b;
}
const setState = (el, st) => { if (!el) return; el.classList.remove('done', 'active', 'empty', 'error'); if (st) el.classList.add(st); };
const setConn = (el, on) => { if (el) el.classList.toggle('done', on); };
const conns = b => [...b.querySelectorAll(':scope > .conn')];

/* ---------- one conversation turn ---------- */
function addTurn(question) {
  $('#empty')?.remove();
  const turn = document.createElement('div');
  turn.className = 'turn';
  turn.innerHTML = `
    <div class="user-msg"><div class="bubble">${esc(question)}</div></div>
    <div class="assistant">
      <div class="a-head"><div class="avatar">AI</div>
        <div class="route"><span class="lbl">Question relates to:</span>
          ${Object.keys(SRC).map(k => `<span class="chip ${k}" data-src="${k}">${SRC[k].icon}${SRC[k].title}</span>`).join('')}
        </div><span class="elapsed"><span class="pulse"></span>Working...</span></div>
      <div class="reason"></div>
      <div class="flow-slot"></div>
      <div class="panel"><div class="panel-title">Processing steps <span class="chev">${ICON.chev}</span></div><ol class="timeline"></ol></div>
      <div class="answer" hidden></div>
      <div class="a2ui-area" hidden></div>
      <div class="sources" hidden></div>
    </div>`;
  chat.appendChild(turn);
  const flow = makeFlow();
  $('.flow-slot', turn).replaceWith(flow);
  $('.panel-title', turn).addEventListener('click', () => $('.panel', turn).classList.toggle('collapsed'));
  const ctx = { turn, flow, tl: $('.timeline', turn), results: {}, active: null, t0: Date.now() };
  const limit = STATUS && STATUS.timeout ? ` of ${Math.round(STATUS.timeout)}s limit` : '';
  ctx.timer = setInterval(() => { const e = $('.elapsed', turn); if (e) e.innerHTML = `<span class="pulse"></span>Working... ${secs(Date.now() - ctx.t0)}${limit}`; }, 200);
  return ctx;
}

function addStep(ctx, { title, detail = '', icon = ICON.info, kind = '', t = 0 }) {
  if (ctx.active) { ctx.active.classList.remove('active'); ctx.active.classList.add('done'); $('.s-dot', ctx.active).innerHTML = ICON.check; }
  const li = document.createElement('li');
  li.className = 'step ' + (kind || 'active');
  li.innerHTML = `<span class="s-dot">${kind ? icon : ''}</span><div class="s-body"><div class="s-title">${title}</div>${detail ? `<div class="s-detail">${detail}</div>` : ''}</div><span class="s-time">${secs(t)}</span>`;
  ctx.tl.appendChild(li);
  ctx.active = kind ? null : li;
  return li;
}

const isEmpty = d => d.error || (d.kind === 'sql' && !d.rows.length) || (d.kind === 'search' && !d.results.length) || (d.kind === 'websearch' && !d.results.length);

/* ---------- event handling ---------- */
function handle(ctx, ev) {
  const { turn, flow } = ctx;
  const chip = s => $(`.chip.${s}`, turn);
  switch (ev.type) {
    case 'start':
      addStep(ctx, { title: ev.via_action ? 'Button pressed in the interface' : 'Question received', detail: ev.model ? `Model: <code>${esc(ev.model)}</code>` : '', t: ev.t, kind: 'done', icon: ICON.check });
      break;
    case 'step':
      addStep(ctx, { title: esc(ev.title), detail: esc(ev.detail), t: ev.t });
      break;
    case 'route':
      ev.sources.forEach(s => { chip(s)?.classList.add('on'); ensureBranch(flow, s); });
      setConn($('.c-br', flow), true);
      addStep(ctx, { title: `Routing: this question relates to <b>${ev.sources.map(s => SRC[s].title).join(' + ')}</b>`, detail: esc(ev.reason), t: ev.t, kind: 'done', icon: ICON.route });
      break;
    case 'plan':
      addStep(ctx, { title: 'Plan', detail: '<ol>' + ev.items.map(i => `<li>${esc(i)}</li>`).join('') + '</ol>', t: ev.t, kind: 'done', icon: ICON.list });
      break;
    case 'skill': {
      const b = ev.source && ensureBranch(flow, ev.source);
      if (b) { const n = $('.n-skill', b); $('span', n).textContent = ev.name; setState(n, 'done'); chip(ev.source)?.classList.add('on'); setConn($('.c-br', flow), true); }
      addStep(ctx, { title: `Skill loaded: <code>${esc(ev.name)}</code>`, detail: esc((ev.description || '').length > 170 ? ev.description.slice(0, 170).trimEnd() + '...' : (ev.description || '')) + (ev.path ? `<br><small>${esc(ev.path)}</small>` : ''), t: ev.t, kind: 'done', icon: ICON.skill });
      break;
    }
    case 'tool_call': {
      const b = ensureBranch(flow, ev.source);
      chip(ev.source)?.classList.add('on'); setConn($('.c-br', flow), true);
      b.dataset.calls = String(+b.dataset.calls + 1);
      const n = $('.n-tool', b); $('span', n).textContent = ev.tool + (+b.dataset.calls > 1 ? ` \u00d7${b.dataset.calls}` : '');
      setState(n, 'active'); setConn(conns(b)[0], true);
      addStep(ctx, { title: `Calling tool <code>${esc(ev.tool)}</code>`, detail: `<pre>${esc(ev.input)}</pre>`, t: ev.t });
      break;
    }
    case 'tool_result': {
      const b = ensureBranch(flow, ev.source);
      const d = ev.data || {};
      const bad = isEmpty(d);
      setState($('.n-tool', b), 'done'); setConn(conns(b)[1], true);
      setState($('.n-src', b), d.error ? 'error' : bad ? 'empty' : 'done');
      (ctx.results[ev.source] ||= []).push(ev);
      addStep(ctx, { title: `Result from <b>${SRC[ev.source].title}</b> (<code>${esc(ev.tool)}</code>)`, detail: esc(ev.summary), t: ev.t, kind: d.error ? 'error' : bad ? 'warn' : 'done', icon: bad ? ICON.warn : ICON.check });
      break;
    }
    case 'a2ui_call': {
      const n = $('.n-ui', flow); n.hidden = false; $('.c-ui', flow).hidden = false; setState(n, 'active');
      const chart = ev.tool === 'show_data';
      addStep(ctx, { title: chart ? 'Building a chart / dashboard from the SQL result' : 'Agent is composing an interface (A2UI)',
        detail: chart ? `<pre>${esc(ev.detail || '')}</pre>` : `Sending ${ev.chars} characters of interface description. It is data, not code.`, t: ev.t });
      break;
    }
    case 'a2ui': {
      const n = $('.n-ui', flow); n.hidden = false; $('.c-ui', flow).hidden = false; setState(n, 'done'); setConn($('.c-ui', flow), true);
      renderSurfaces(ctx, ev);
      addStep(ctx, { title: `Interface rendered (A2UI): <code>${esc(ev.surfaces.join(', ') || 'removed')}</code>`, detail: esc(ev.summary), t: ev.t, kind: 'done', icon: ICON.layout });
      break;
    }
    case 'a2ui_error': {
      const n = $('.n-ui', flow); n.hidden = false; $('.c-ui', flow).hidden = false; setState(n, 'empty');
      addStep(ctx, { title: 'Interface not shown', detail: esc(ev.message) + '<br><small>The agent receives this message and can fix it.</small>', t: ev.t, kind: 'warn', icon: ICON.warn });
      break;
    }
    case 'notice':
      addStep(ctx, { title: 'Notice', detail: esc(ev.message), t: ev.t, kind: 'warn', icon: ICON.warn });
      break;
    case 'answer':
      addStep(ctx, { title: 'Answer ready', t: ev.t, kind: 'done', icon: ICON.check });
      setState($('.n-agent', flow), 'done'); setState($('.n-ans', flow), 'done'); setConn($('.c-ans', flow), true);
      renderAnswer(ctx, ev);
      break;
    case 'error': {
      addStep(ctx, { title: 'Could not answer', detail: esc(ev.message), t: ev.t, kind: 'error', icon: ICON.warn });
      setState($('.n-agent', flow), 'error');
      const box = $('.answer', turn); box.hidden = false;
      box.innerHTML = `<div class="answer-body"><div class="err-box">${esc(ev.message)}</div></div>`;
      loadStatus();
      break;
    }
    case 'done':
      clearInterval(ctx.timer);
      if (ctx.active) { ctx.active.classList.remove('active'); ctx.active.classList.add('done'); $('.s-dot', ctx.active).innerHTML = ICON.check; ctx.active = null; }
      $('.elapsed', turn).textContent = `Completed in ${secs(ev.t)}`;
      $('.panel', turn).classList.add('collapsed');
      setTimeout(() => turn.scrollIntoView({ behavior: 'smooth', block: 'start' }), 60);
      return;
  }
  chat.scrollTop = chat.scrollHeight;
}

/* ---------- A2UI: agent-generated interfaces ---------- */
function renderSurfaces(ctx, ev) {
  const area = $('.a2ui-area', ctx.turn);
  A2UI.applyMessages(ev.messages, {
    makeContainer: id => {
      area.hidden = false;
      if (!$('.a2-head', area)) { const h = document.createElement('div'); h.className = 'a2-head'; h.innerHTML = `${small(ICON.layout, 15)}<span>Interface generated by the agent</span><em>A2UI v${esc(STATUS.a2ui.specVersion)}</em>`; area.appendChild(h); }
      const c = document.createElement('div'); c.className = 'a2-surface'; c.dataset.surface = id; area.appendChild(c);
      return c;
    },
    // a pressed button becomes a userAction that goes back to the agent
    onAction: act => { if (!busy) ask(act.label, { surfaceId: act.surfaceId, sourceComponentId: act.sourceComponentId, name: act.name, context: act.context, timestamp: act.timestamp }); },
  });
  area.hidden = !area.querySelector('.a2-surface');
}

/* ---------- answer + sources ---------- */
function renderAnswer(ctx, ev) {
  const box = $('.answer', ctx.turn);
  box.hidden = false;
  box.innerHTML = `<div class="answer-head">${small(ICON.answer, 16)} Answer<button class="copy" type="button">Copy</button></div>
    <div class="answer-body">${md(ev.text)}</div>
    <div class="mode-note">Written by the Deep Agent (${esc(ev.model || 'LLM')}) from the tool results shown below.</div>`;
  $('.copy', box).onclick = e => { navigator.clipboard?.writeText(ev.text); e.target.textContent = 'Copied'; setTimeout(() => e.target.textContent = 'Copy', 1200); };
  const srcs = Object.keys(ctx.results);
  const sbox = $('.sources', ctx.turn);
  if (!srcs.length) return;
  sbox.hidden = false;
  sbox.innerHTML = '<h4>Sources used</h4>' + srcs.map((s, i) => sourceBlock(s, ctx.results[s], i === 0)).join('');
  sbox.querySelectorAll('.rv').forEach(hydrateViewer);
}

const table = (cols, rows) => `<div class="tbl-wrap"><table><thead><tr>${cols.map(c => `<th>${esc(c)}</th>`).join('')}</tr></thead><tbody>${rows.map(r => `<tr>${r.map(v => `<td>${esc(v)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;

/* ----- "View as" switcher for SQL results: Table / Bar / Column / Line / Pie (host-app feature, works for every query) ----- */
const RV = new Map();
let rvId = 0;
const isNumCol = (rows, i) => rows.length > 0 && rows.every(r => r[i] === null || typeof r[i] === 'number') && rows.some(r => r[i] !== null);

function hbars(labels, values, unit) {
  const w = document.createElement('div'); w.className = 'a2-chart';
  const max = Math.max(...values.map(Math.abs), 1);
  labels.forEach((l, i) => {
    const row = document.createElement('div'); row.className = 'a2-bar';
    row.innerHTML = `<div class="a2-barlabel"></div><div class="a2-track"><div class="a2-fill" style="background:var(--a2-primary);width:${Math.max(2, Math.abs(values[i]) / max * 100)}%"></div></div><div class="a2-barvalue"></div>`;
    row.children[0].textContent = l; row.children[2].textContent = A2UI.draw.fmtNum(values[i]) + (unit ? ' ' + unit : '');
    row.title = `${l}: ${values[i]}`; w.appendChild(row);
  });
  return w;
}

function hydrateViewer(box) {
  const d = RV.get(box.dataset.rv), cols = d.columns, rows = d.rows;
  const numeric = cols.map((c, i) => isNumCol(rows, i) ? c : null).filter(Boolean);
  const canChart = rows.length >= 2 && numeric.length >= 1 && cols.length >= 2;
  const st = { mode: 'table', x: cols.find(c => !numeric.includes(c)) || cols[0], y: numeric.find(c => c.toLowerCase() !== 'id' && !c.toLowerCase().endsWith('_id')) || numeric[0] };
  const bar = document.createElement('div'); bar.className = 'rv-bar';
  const modes = [['table', 'Table']].concat(canChart ? [['bar', 'Bar'], ['column', 'Column'], ['line', 'Line'], ['pie', 'Pie']] : []);
  const seg = document.createElement('div'); seg.className = 'rv-seg'; seg.setAttribute('role', 'tablist');
  modes.forEach(([k, label]) => { const b = document.createElement('button'); b.type = 'button'; b.textContent = label; b.dataset.mode = k; b.setAttribute('role', 'tab'); seg.appendChild(b); });
  bar.appendChild(seg);
  const pick = (id, label, opts, key) => {
    const w = document.createElement('label'); w.className = 'rv-pick'; w.append(label + ' ');
    const s = document.createElement('select'); opts.forEach(o => s.add(new Option(o, o))); s.value = st[key];
    s.addEventListener('change', () => { st[key] = s.value; draw(); }); w.appendChild(s); return w;
  };
  const axes = document.createElement('span'); axes.className = 'rv-axes';
  if (canChart) { axes.append(pick('x', 'Labels', cols, 'x'), pick('y', 'Values', numeric, 'y')); bar.appendChild(axes); }
  const tools = document.createElement('span'); tools.className = 'rv-tools'; bar.appendChild(tools);
  const view = document.createElement('div'); view.className = 'rv-view';
  box.append(bar, view);
  function draw() {
    seg.querySelectorAll('button').forEach(b => { b.classList.toggle('active', b.dataset.mode === st.mode); b.setAttribute('aria-selected', b.dataset.mode === st.mode); });
    axes.style.display = st.mode === 'table' ? 'none' : '';
    view.replaceChildren(); tools.replaceChildren();
    if (st.mode === 'table') {
      view.innerHTML = table(cols, rows);
      tools.appendChild(A2UI.draw.exportButtons(null, [cols, ...rows], 'query-result'));
      return;
    }
    const xi = cols.indexOf(st.x), yi = cols.indexOf(st.y), unit = '';
    let labels = rows.map(r => String(r[xi])), vals = rows.map(r => r[yi] ?? 0);
    const title = `${st.y.replace(/_/g, ' ')} by ${st.x.replace(/_/g, ' ')}`;
    const head = document.createElement('div'); head.className = 'a2-tabletitle'; head.textContent = title;
    let node, getSvg = null, csvRows = [[st.x, st.y], ...labels.map((l, i) => [l, vals[i]])];
    if (st.mode === 'bar') node = hbars(labels.slice(0, 20), vals.slice(0, 20), unit);
    else {
      let kind = st.mode, o;
      if (kind === 'column') o = { title, labels: labels.slice(0, 20), values: vals.slice(0, 20), unit };
      else if (kind === 'line') o = { title, labels: labels.slice(0, 60), series: [{ name: st.y.replace(/_/g, ' '), values: vals.slice(0, 60) }], unit };
      else {
        let pairs = labels.map((l, i) => [l, Math.max(0, vals[i])]).sort((a, b) => b[1] - a[1]).filter(p => p[1] > 0);
        if (pairs.length > 12) pairs = pairs.slice(0, 11).concat([['Other', pairs.slice(11).reduce((a, p) => a + p[1], 0)]]);
        if (!pairs.length) { view.textContent = 'Nothing positive to show in a pie chart.'; return; }
        kind = 'pie'; o = { title, labels: pairs.map(p => p[0]), values: pairs.map(p => p[1]), unit, donut: false };
      }
      node = A2UI.draw.chartSVG(kind, o);
      getSvg = () => A2UI.draw.chartSVG(kind, o, A2UI.draw.lightTheme());
    }
    view.append(head, node);
    tools.appendChild(A2UI.draw.exportButtons(getSvg, csvRows, A2UI.draw.slug(title)));
  }
  seg.addEventListener('click', e => { const b = e.target.closest('button'); if (b) { st.mode = b.dataset.mode; draw(); } });
  draw();
}

function callBlock(ev) {
  const d = ev.data || {};
  let body = '';
  if (d.error) body = `<div class="err-box">${esc(d.error)}</div>`;
  else switch (d.kind) {
    case 'tables': body = table(['table', 'rows', 'columns'], d.tables.map(t => [t.name, t.rows, t.columns.join(', ')])); break;
    case 'schema': body = table(['column', 'type', 'key'], d.columns.map(c => [c.name, c.type, c.primary_key ? 'PRIMARY' : ''])) + '<div style="height:8px"></div>' + table(d.sample_columns, d.sample_rows); break;
    case 'sql': { const id = ++rvId; RV.set(String(id), d); body = `<pre class="sql">${esc(d.sql)}</pre>` + (d.rows.length ? `<div class="rv" data-rv="${id}"></div>` : '<div class="nores">No rows matched.</div>'); break; }
    case 'doclist': body = table(['file', 'type', 'sections', 'size (KB)'], d.documents.map(x => [x.name, x.type.toUpperCase(), x.sections, x.size_kb])); break;
    case 'search': body = d.results.map(r => {
      const re = r.matched?.length ? new RegExp('\\b(' + r.matched.map(m => m.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|') + ')\\w*', 'gi') : null;
      const txt = re ? esc(r.text).replace(re, '<mark>$&</mark>') : esc(r.text);
      const lvl = Math.max(1, Math.min(5, Math.round(r.score / 2)));
      return `<div class="passage"><div class="p-head"><span class="badge b-${r.type}">${r.type.toUpperCase()}</span><b>${esc(r.file)}</b><span class="loc">${esc(r.location)}</span>
        <span class="meter" title="BM25 relevance ${r.score}">${[1, 2, 3, 4, 5].map(n => `<i class="${n <= lvl ? 'on' : ''}"></i>`).join('')}</span></div><p>${txt}</p></div>`;
    }).join('') || '<div class="nores">No matching passages in the documents.</div>'; break;
    case 'document': body = `<div class="p-head"><span class="badge b-${d.type}">${d.type.toUpperCase()}</span><b>${esc(d.file)}</b><span class="loc">${d.chars} characters${d.truncated ? ' (truncated)' : ''}</span></div><div class="preview">${esc(d.text.slice(0, 1500))}${d.text.length > 1500 ? '\n...' : ''}</div>`; break;
    case 'websearch': body = `<div class="mini">via <code>${esc(d.provider)}</code>${d.cached ? ' (cached)' : ''}</div>` + (d.results.map(r => `<div class="web-item"><a href="${esc(r.url)}" target="_blank" rel="noopener">${esc(r.title)}</a><small>${esc(r.url)}</small><p>${esc(r.snippet)}</p></div>`).join('') || '<div class="nores">No web results.</div>'); break;
    case 'webpage': body = `<div class="web-item"><a href="${esc(d.url)}" target="_blank" rel="noopener">${esc(d.title || d.url)}</a><small>${esc(d.url)}</small></div><div class="preview">${esc(d.text.slice(0, 1500))}${d.text.length > 1500 ? '\n...' : ''}</div>`; break;
    default: body = `<pre class="sql">${esc(d.raw || '')}</pre>`;
  }
  return `<div class="call-block"><div class="mini"><code>${esc(ev.tool)}</code> ${esc(ev.summary)}</div>${body}</div>`;
}

function sourceBlock(s, evs, open) {
  const n = evs.length;
  return `<details class="src ${s}" ${open ? 'open' : ''}><summary>${small(SRC[s].icon, 17)}${SRC[s].title}<span class="sum">${n} tool call${n > 1 ? 's' : ''}</span><span class="chev">${ICON.chev}</span></summary><div class="src-body">${evs.map(callBlock).join('')}</div></details>`;
}

/* ---------- ask ---------- */
async function ask(question, action) {
  question = (question || '').trim();
  if ((!question && !action) || busy) return;
  busy = true; sendBtn.disabled = true; qEl.value = ''; autoGrow();
  const ctx = addTurn(action ? `Pressed: ${question}` : question);
  chat.scrollTop = chat.scrollHeight;
  try {
    const res = await fetch('/api/ask', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ question, action: action || undefined, conversation_id: currentConversationId }) });
    const reader = res.body.getReader(), dec = new TextDecoder();
    let buf = '';
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let i;
      while ((i = buf.indexOf('\n')) >= 0) {
        const line = buf.slice(0, i).trim(); buf = buf.slice(i + 1);
        if (line) {
          const event = JSON.parse(line);
          if (event.conversation_id) currentConversationId = event.conversation_id;
          handle(ctx, event);
        }
      }
    }
  } catch (e) {
    handle(ctx, { type: 'error', message: 'Could not reach the server: ' + e.message, t: 0 });
    handle(ctx, { type: 'done', t: 0 });
  }
  clearInterval(ctx.timer);
  busy = false; sendBtn.disabled = false; qEl.focus(); refreshHistory();
}

/* ---------- wiring ---------- */
function autoGrow() { qEl.style.height = 'auto'; qEl.style.height = Math.min(qEl.scrollHeight, 140) + 'px'; }
qEl.addEventListener('input', autoGrow);
qEl.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); ask(qEl.value); } });
document.addEventListener('keydown', e => { if (e.key === '/' && document.activeElement === document.body) { e.preventDefault(); qEl.focus(); } });
$('#composer').addEventListener('submit', e => { e.preventDefault(); ask(qEl.value); });
document.addEventListener('click', e => { const b = e.target.closest('[data-q]'); if (b) ask(b.dataset.q); });
async function refreshHistory() {
  const box = $('#historyList');
  try {
    const data = await (await fetch('/api/conversations')).json();
    box.innerHTML = data.conversations.map(c => `<div class="history-item ${c.id === currentConversationId ? 'active' : ''}" data-id="${esc(c.id)}"><button class="history-open" type="button" title="${esc(c.title)}">${esc(c.title)}</button><button class="history-more" type="button" title="Rename or delete" aria-label="Rename or delete">···</button></div>`).join('') || '<div class="history-empty">No saved chats yet</div>';
  } catch { box.innerHTML = '<div class="history-empty">History unavailable</div>'; }
}
async function openConversation(id) {
  if (busy) return;
  const r = await fetch(`/api/conversations/${encodeURIComponent(id)}`);
  if (!r.ok) return toast('Could not open this conversation.');
  const convo = await r.json(); currentConversationId = id;
  chat.innerHTML = '';
  // New-format conversations replay the exact saved UI/tool events, including A2UI charts and tables.
  if (Array.isArray(convo.turns) && convo.turns.length) {
    convo.turns.forEach(saved => {
      const ctx = addTurn(saved.question || 'Previous question');
      (saved.events || []).forEach(ev => handle(ctx, ev));
      handle(ctx, { type: 'done', t: (saved.events || []).at(-1)?.t || 0 });
    });
  } else {
    // Backward compatibility for older chat-history files that only stored text.
    (convo.messages || []).forEach((m, i, arr) => {
      if (m.role !== 'user') return;
      const answer = arr[i + 1]?.role === 'assistant' ? arr[i + 1].content : '';
      const turn = document.createElement('div'); turn.className = 'turn history-turn';
      turn.innerHTML = `<div class="user-msg"><div class="bubble">${esc(m.content)}</div></div><div class="assistant"><div class="a-head"><div class="avatar">AI</div><b>Previous answer</b></div><div class="answer" style="display:block"><div class="answer-body">${md(answer)}</div></div></div>`;
      chat.appendChild(turn);
    });
  }
  if (!convo.messages?.length && !convo.turns?.length) showEmptyState();
  chat.scrollTop = chat.scrollHeight; refreshHistory();
}
function showEmptyState() {
  chat.innerHTML = `<div class="empty"><div class="hero"><h3>What would you like to know?</h3><p>Ask in plain language. You will see how the agent understands your question, which skill and tool it uses, and exactly where the answer comes from.</p></div><div class="how"><div class="how-step"><b>1</b><span>You ask</span></div><i></i><div class="how-step"><b>2</b><span>Agent picks a skill</span></div><i></i><div class="how-step"><b>3</b><span>Tool fetches data</span></div><i></i><div class="how-step"><b>4</b><span>Answer + sources</span></div></div><div class="cards3" id="exampleCards"></div></div>`;
  if (STATUS) loadStatus().catch(() => {});
}
$('#historyList').addEventListener('click', async e => {
  const item = e.target.closest('.history-item'); if (!item) return;
  const id = item.dataset.id;
  if (e.target.closest('.history-more')) {
    const choice = prompt('Type R to rename this chat or D to delete it:');
    if (choice?.toLowerCase() === 'r') { const title = prompt('New conversation title:'); if (title?.trim()) await fetch(`/api/conversations/${encodeURIComponent(id)}`, {method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({title:title.trim()})}); }
    else if (choice?.toLowerCase() === 'd' && confirm('Delete this conversation?')) { await fetch(`/api/conversations/${encodeURIComponent(id)}`, {method:'DELETE'}); if (id === currentConversationId) { currentConversationId = crypto.randomUUID ? crypto.randomUUID() : String(Date.now()); showEmptyState(); } }
    refreshHistory(); return;
  }
  if (e.target.closest('.history-open')) openConversation(id);
});
$('#historyRefresh').onclick = refreshHistory;
$('#newChat').onclick = () => { if (!busy) { currentConversationId = crypto.randomUUID ? crypto.randomUUID() : String(Date.now()); showEmptyState(); refreshHistory(); qEl.focus(); } };

$('#fileInput').addEventListener('change', async e => {
  const f = e.target.files[0]; if (!f) return;
  const msg = $('#uploadMsg'); msg.className = 'upload-msg'; msg.textContent = 'Uploading...';
  const fd = new FormData(); fd.append('file', f);
  const r = await fetch('/api/upload', { method: 'POST', body: fd }); const j = await r.json();
  msg.className = 'upload-msg ' + (j.ok ? 'ok' : 'err'); msg.textContent = j.ok ? `Added ${j.name}. You can ask about it now.` : j.error;
  e.target.value = ''; if (j.ok) loadStatus();
});
const ub = $('#uploadBox');
['dragover', 'dragenter'].forEach(ev => ub.addEventListener(ev, e => { e.preventDefault(); ub.classList.add('drag'); }));
['dragleave', 'drop'].forEach(ev => ub.addEventListener(ev, e => { e.preventDefault(); ub.classList.remove('drag'); }));
ub.addEventListener('drop', e => { const f = e.dataTransfer.files[0]; if (f) { const dt = new DataTransfer(); dt.items.add(f); $('#fileInput').files = dt.files; $('#fileInput').dispatchEvent(new Event('change')); } });

/* settings: choose Groq cloud or local Ollama */
const dlg = $('#settings');
const openSettings = async () => {
  if (!STATUS) { try { await loadStatus(); } catch (e) { /* server not reachable */ } }
  $('#setTimeout').value = STATUS ? Math.round(STATUS.timeout) : '';
  $('#setProvider').value = STATUS?.provider || 'groq';
  $('#setOllamaModel').value = 'qwen2.5:7b';
  dlg.showModal();
};
$('#settingsBtn').onclick = openSettings;
$('#modePill').onclick = openSettings;
$('#saveSettings').addEventListener('click', async () => {
  const response = await fetch('/api/settings', {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ provider: $('#setProvider').value, api_key: $('#setKey').value, ollama_model: $('#setOllamaModel').value, timeout: $('#setTimeout').value })
  });
  const result = await response.json();
  $('#setKey').value = '';
  if (!response.ok) toast(result.error || 'Could not save settings.');
  else { dlg.close(); loadStatus(); }
});

/* about */
$('#aboutBtn').onclick = () => {
  const v = STATUS.version, a = STATUS.a2ui;
  $('#aboutBody').innerHTML = `<table class="about-table">
    <tr><td>Version</td><td><b>${esc(v.app)}</b> (released ${esc(v.released)})</td></tr>
    <tr><td>A2UI protocol</td><td>v${esc(a.specVersion)} &middot; ${a.counts.standard} standard + ${a.counts.custom} custom components</td></tr>
    <tr><td>Model</td><td>${esc(STATUS.live.model || 'not configured')}</td></tr>
    <tr><td>Tools / skills</td><td>10 custom tools &middot; ${STATUS.skills.length} skills</td></tr>
    <tr><td>Time limit per question</td><td>${STATUS.timeout} s</td></tr>
    <tr><td>Media hosts allowed</td><td>${a.mediaHosts.map(esc).join(', ') || 'none'}</td></tr>
    <tr><td>Start-up warm-up</td><td>${esc(STATUS.warm.state)}${STATUS.warm.seconds != null ? ` (${STATUS.warm.seconds} s)` : ''}</td></tr>
    <tr><td>Shortcuts</td><td><kbd>/</kbd> focus the message box &middot; <kbd>Enter</kbd> send &middot; <kbd>Shift</kbd>+<kbd>Enter</kbd> new line</td></tr></table>`;
  $('#about').showModal();
};

Promise.all([loadStatus(), refreshHistory()]).catch(() => { $('#modeText').textContent = 'Server not reachable'; });
