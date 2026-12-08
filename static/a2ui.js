/* A2UI renderer - v0.8 message format, COMPLETE standard catalog (18 components) + 8 custom components (charts, tables, stats).
 *
 * The agent only sends DATA (messages). This file owns ALL rendering, so the agent can only use the components listed in
 * SUPPORTED and can never inject HTML or scripts: text is always set with textContent / DOM nodes, never innerHTML.
 * Media (Image, Video, AudioPlayer) is limited by a host allow-list so interface data cannot leak through URLs.
 *
 *   server -> client:  beginRendering | surfaceUpdate | dataModelUpdate | deleteSurface
 *   client -> server:  userAction (Button press, sent through options.onAction), error (hooks.onClientError)
 */
(function (global) {
  'use strict';

  const SUPPORTED = [
    // standard v0.8 catalog
    'Text', 'Image', 'Icon', 'Video', 'AudioPlayer', 'Row', 'Column', 'List', 'Card', 'Tabs', 'Divider', 'Modal', 'Button',
    'CheckBox', 'TextField', 'DateTimeInput', 'MultipleChoice', 'Slider',
    // custom components of this client
    'DataTable', 'BarChart', 'ColumnChart', 'LineChart', 'PieChart', 'Stat', 'Badge', 'Callout'];

  const surfaces = new Map();
  const MAX_DEPTH = 16;
  const hooks = { notify: () => {}, onClientError: () => {} };
  const policy = { mediaHosts: ['upload.wikimedia.org'] };

  const SVG_NS = 'http://www.w3.org/2000/svg';
  const IC = {
    accountCircle: 'M12 22a10 10 0 100-20 10 10 0 000 20zM12 13a3 3 0 100-6 3 3 0 000 6zM6.2 19a6.5 6.5 0 0111.6 0',
    add: 'M12 5v14M5 12h14', arrowBack: 'M19 12H5M11 6l-6 6 6 6', arrowForward: 'M5 12h14M13 6l6 6-6 6',
    attachFile: 'M21 11l-9 9a5 5 0 01-7-7l9-9a3.5 3.5 0 015 5l-9 9a2 2 0 01-3-3l8-8',
    calendarToday: 'M5 4h14a1 1 0 011 1v15a1 1 0 01-1 1H5a1 1 0 01-1-1V5a1 1 0 011-1zM4 9h16M8 2v4M16 2v4',
    call: 'M22 16.9v3a2 2 0 01-2.2 2 19.8 19.8 0 01-8.6-3.1 19.5 19.5 0 01-6-6A19.8 19.8 0 012.1 4.2 2 2 0 014.1 2h3a2 2 0 012 1.7c.1 1 .4 1.9.7 2.8a2 2 0 01-.5 2.1L8.1 9.9a16 16 0 006 6l1.3-1.2a2 2 0 012.1-.4c.9.3 1.8.6 2.8.7a2 2 0 011.7 2z',
    camera: 'M23 19a2 2 0 01-2 2H3a2 2 0 01-2-2V8a2 2 0 012-2h4l2-3h6l2 3h4a2 2 0 012 2zM12 17a4 4 0 100-8 4 4 0 000 8z',
    check: 'M20 6L9 17l-5-5', close: 'M18 6L6 18M6 6l12 12', delete: 'M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6M10 11v6M14 11v6',
    download: 'M12 3v12M7 10l5 5 5-5M4 21h16', edit: 'M12 20h9M16.5 3.5a2.1 2.1 0 013 3L7 19l-4 1 1-4z',
    event: 'M5 4h14a1 1 0 011 1v15a1 1 0 01-1 1H5a1 1 0 01-1-1V5a1 1 0 011-1zM4 9h16M8 2v4M16 2v4M9 15l2 2 4-4',
    error: 'M12 22a10 10 0 100-20 10 10 0 000 20zM12 7v6M12 17h.01', fastForward: 'M13 6l8 6-8 6zM3 6l8 6-8 6z',
    favorite: 'M20.8 4.6a5.5 5.5 0 00-7.8 0L12 5.7l-1-1.1a5.5 5.5 0 00-7.8 7.8l1 1.1L12 21l7.8-7.5 1-1.1a5.5 5.5 0 000-7.8z',
    favoriteOff: 'M20.8 4.6a5.5 5.5 0 00-7.8 0L12 5.7l-1-1.1a5.5 5.5 0 00-7.8 7.8l1 1.1L12 21l7.8-7.5 1-1.1a5.5 5.5 0 000-7.8zM3 3l18 18',
    folder: 'M3 7a2 2 0 012-2h4l2 2h8a2 2 0 012 2v9a2 2 0 01-2 2H5a2 2 0 01-2-2z',
    help: 'M12 22a10 10 0 100-20 10 10 0 000 20zM9.1 9a3 3 0 015.8 1c0 2-3 2.5-3 4M12 17h.01', home: 'M3 11l9-8 9 8M5 10v10h5v-6h4v6h5V10',
    info: 'M12 22a10 10 0 100-20 10 10 0 000 20zM12 16v-5M12 8h.01',
    locationOn: 'M12 22s7-6.2 7-12a7 7 0 10-14 0c0 5.8 7 12 7 12zM12 12a2.5 2.5 0 100-5 2.5 2.5 0 000 5z',
    lock: 'M6 11h12a1 1 0 011 1v8a1 1 0 01-1 1H6a1 1 0 01-1-1v-8a1 1 0 011-1zM8 11V7a4 4 0 018 0v4',
    lockOpen: 'M6 11h12a1 1 0 011 1v8a1 1 0 01-1 1H6a1 1 0 01-1-1v-8a1 1 0 011-1zM8 11V7a4 4 0 017.5-2',
    mail: 'M4 5h16a1 1 0 011 1v12a1 1 0 01-1 1H4a1 1 0 01-1-1V6a1 1 0 011-1zM3 7l9 7 9-7', menu: 'M3 6h18M3 12h18M3 18h18',
    moreVert: 'M12 5h.01M12 12h.01M12 19h.01', moreHoriz: 'M5 12h.01M12 12h.01M19 12h.01',
    notificationsOff: 'M18 8a6 6 0 00-9.3-5M6 8c0 7-3 9-3 9h14M13.7 21a2 2 0 01-3.4 0M3 3l18 18',
    notifications: 'M18 8a6 6 0 10-12 0c0 7-3 9-3 9h18s-3-2-3-9M13.7 21a2 2 0 01-3.4 0', pause: 'M8 5v14M16 5v14',
    payment: 'M3 6h18a1 1 0 011 1v10a1 1 0 01-1 1H3a1 1 0 01-1-1V7a1 1 0 011-1zM2 10h20', person: 'M12 12a4 4 0 100-8 4 4 0 000 8zM4 21a8 8 0 0116 0',
    phone: 'M7 2h10a1 1 0 011 1v18a1 1 0 01-1 1H7a1 1 0 01-1-1V3a1 1 0 011-1zM11 18h2',
    photo: 'M4 4h16a1 1 0 011 1v14a1 1 0 01-1 1H4a1 1 0 01-1-1V5a1 1 0 011-1zM8.5 10a1.5 1.5 0 100-3 1.5 1.5 0 000 3zM21 16l-5-5-9 9',
    play: 'M6 4l14 8-14 8z', print: 'M6 9V3h12v6M6 18H4a1 1 0 01-1-1v-6a1 1 0 011-1h16a1 1 0 011 1v6a1 1 0 01-1 1h-2M6 14h12v7H6z',
    refresh: 'M3 12a9 9 0 0115.5-6.3L21 8M21 3v5h-5M21 12a9 9 0 01-15.5 6.3L3 16M3 21v-5h5', rewind: 'M11 6l-8 6 8 6zM21 6l-8 6 8 6z',
    search: 'M11 19a8 8 0 100-16 8 8 0 000 16zM21 21l-4.3-4.3', send: 'M22 2L11 13M22 2l-7 20-4-9-9-4z',
    settings: 'M12 15a3 3 0 100-6 3 3 0 000 6zM19.4 15a1.7 1.7 0 00.3 1.8l.1.1a2 2 0 11-2.8 2.8l-.1-.1a1.7 1.7 0 00-1.8-.3 1.7 1.7 0 00-1 1.5V21a2 2 0 11-4 0v-.1a1.7 1.7 0 00-1.1-1.5 1.7 1.7 0 00-1.8.3l-.1.1a2 2 0 11-2.8-2.8l.1-.1a1.7 1.7 0 00.3-1.8 1.7 1.7 0 00-1.5-1H3a2 2 0 110-4h.1a1.7 1.7 0 001.5-1.1 1.7 1.7 0 00-.3-1.8l-.1-.1a2 2 0 112.8-2.8l.1.1a1.7 1.7 0 001.8.3H9a1.7 1.7 0 001-1.5V3a2 2 0 114 0v.1a1.7 1.7 0 001 1.5 1.7 1.7 0 001.8-.3l.1-.1a2 2 0 112.8 2.8l-.1.1a1.7 1.7 0 00-.3 1.8V9a1.7 1.7 0 001.5 1H21a2 2 0 110 4h-.1a1.7 1.7 0 00-1.5 1z',
    share: 'M18 8a3 3 0 100-6 3 3 0 000 6zM6 15a3 3 0 100-6 3 3 0 000 6zM18 22a3 3 0 100-6 3 3 0 000 6zM8.6 13.5l6.8 4M15.4 6.5l-6.8 4',
    shoppingCart: 'M6 6h15l-2 9H8zM6 6L5 2H2M9 20a1 1 0 100-2 1 1 0 000 2zM18 20a1 1 0 100-2 1 1 0 000 2z', skipNext: 'M5 4l10 8-10 8zM19 5v14',
    skipPrevious: 'M19 4L9 12l10 8zM5 5v14', star: 'M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9z',
    starHalf: 'M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9zM12 3v14',
    starOff: 'M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9zM3 3l18 18', stop: 'M6 6h12v12H6z',
    upload: 'M12 21V9M7 14l5-5 5 5M4 3h16', visibility: 'M1 12s4-7 11-7 11 7 11 7-4 7-11 7S1 12 1 12zM12 15a3 3 0 100-6 3 3 0 000 6z',
    visibilityOff: 'M17.9 17.9A10.9 10.9 0 0112 19c-7 0-11-7-11-7a19.8 19.8 0 015.1-5.9M9.9 5.1A10.9 10.9 0 0112 5c7 0 11 7 11 7a19.8 19.8 0 01-3.2 4.2M1 1l22 22',
    volumeDown: 'M11 5L6 9H2v6h4l5 4zM15.5 8.5a5 5 0 010 7', volumeMute: 'M11 5L6 9H2v6h4l5 4z', volumeOff: 'M11 5L6 9H2v6h4l5 4zM22 9l-6 6M16 9l6 6',
    volumeUp: 'M11 5L6 9H2v6h4l5 4zM15.5 8.5a5 5 0 010 7M19 5a10 10 0 010 14', warning: 'M12 3l10 18H2zM12 10v4M12 17h.01',
  };
  const JUSTIFY = { start: 'flex-start', center: 'center', end: 'flex-end', spaceBetween: 'space-between', spaceAround: 'space-around', spaceEvenly: 'space-evenly' };
  const ALIGN = { start: 'flex-start', center: 'center', end: 'flex-end', stretch: 'stretch' };
  const LIGHT = { ink: '#0F172A', muted: '#64748B', line: '#E2E8F0', bg: '#FFFFFF',
    pal: ['#4F46E5', '#0EA5E9', '#10B981', '#F59E0B', '#EF4444', '#8B5CF6', '#14B8A6', '#EC4899'] };

  /* ------------------------------------------------------------------ small helpers */
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
  const seg = p => String(p).split('/').filter(Boolean).map(s => s.replace(/~1/g, '/').replace(/~0/g, '~'));
  const absPath = (path, base) => path.startsWith('/') ? path : (base ? base.replace(/\/$/, '') + '/' + path : '/' + path);
  function S(tag, attrs, parent) {
    const n = document.createElementNS(SVG_NS, tag);
    for (const k in (attrs || {})) n.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(n);
    return n;
  }
  function getPath(data, path) {
    let n = data;
    for (const k of seg(path)) { if (n == null || typeof n !== 'object') return undefined; n = n[k]; }
    return n;
  }
  function setPath(data, path, value) {
    const parts = seg(path);
    if (!parts.length) return;
    let n = data;
    for (const k of parts.slice(0, -1)) { if (typeof n[k] !== 'object' || n[k] === null) n[k] = {}; n = n[k]; }
    n[parts[parts.length - 1]] = value;
  }
  function entriesToObj(entries) {
    const o = {};
    for (const e of entries) o[e.key] = 'valueMap' in e ? entriesToObj(e.valueMap) : (e.valueString ?? e.valueNumber ?? e.valueBoolean);
    return o;
  }
  const fmtNum = n => typeof n === 'number' ? (Math.abs(n) >= 10000 ? n.toLocaleString('en-IN', { maximumFractionDigits: 2 }) : String(Math.round(n * 100) / 100)) : String(n);
  function fmtAxis(v) {
    const a = Math.abs(v);
    if (a >= 1e7) return +(v / 1e7).toFixed(1) + ' Cr';
    if (a >= 1e5) return +(v / 1e5).toFixed(1) + ' L';
    if (a >= 1e3) return +(v / 1e3).toFixed(1) + 'k';
    return String(+v.toFixed(2));
  }
  const cut = (s, n) => (String(s).length > n ? String(s).slice(0, n - 1) + '\u2026' : String(s));

  /* A bound value is {literalString|literalNumber|literalBoolean|literalArray} and/or {path}. Both = initialise + bind. */
  function resolve(s, bv, base) {
    if (!bv) return undefined;
    const lit = bv.literalString ?? bv.literalNumber ?? bv.literalBoolean ?? bv.literalArray;
    if (bv.path !== undefined) {
      const p = absPath(bv.path, base);
      let v = getPath(s.data, p);
      if (v === undefined && lit !== undefined) { setPath(s.data, p, lit); v = lit; }
      return v;
    }
    return lit;
  }

  /* media policy (same rule as the server): https + allowed host, or a small data: image */
  function mediaCheck(url, allowData) {
    if (typeof url !== 'string' || !url) return 'no address';
    if (allowData && /^data:image\/(png|jpeg|gif|webp);base64,[A-Za-z0-9+/=]+$/.test(url) && url.length <= 150000) return null;
    let u; try { u = new URL(url); } catch (e) { return 'invalid address'; }
    if (u.protocol !== 'https:') return 'only https is allowed';
    if (!policy.mediaHosts.includes(u.hostname.toLowerCase())) return `host ${u.hostname} is not allowed`;
    return null;
  }

  class Surface {
    constructor(id) {
      Object.assign(this, { id, components: new Map(), data: {}, root: null, began: false, styles: {}, catalog: 'custom', container: null,
        onAction: null, updaters: [], tab: new Map(), reported: new Set() });
    }
  }
  function report(s, message) {
    const key = message.slice(0, 80);
    if (s.reported.has(key)) return;
    s.reported.add(key);
    hooks.onClientError({ surfaceId: s.id, message });
  }

  /* ------------------------------------------------------------------ applying messages */
  function apply(msg) {
    if (msg.deleteSurface) {
      const id = msg.deleteSurface.surfaceId, s = surfaces.get(id);
      if (s && s.container) s.container.remove();
      surfaces.delete(id);
      return { id, deleted: true };
    }
    const body = msg.beginRendering || msg.surfaceUpdate || msg.dataModelUpdate;
    if (!body) return null;
    const id = body.surfaceId;
    let s = surfaces.get(id);
    if (!s) { s = new Surface(id); surfaces.set(id, s); }
    if (msg.beginRendering) {
      s.root = body.root; s.styles = body.styles || {}; s.began = true; s.catalog = body.catalogId || 'custom';
    } else if (msg.surfaceUpdate) {
      for (const c of body.components) s.components.set(c.id, c);
    } else {
      let node = s.data;
      for (const k of seg(body.path || '/')) { if (typeof node[k] !== 'object' || node[k] === null) node[k] = {}; node = node[k]; }
      Object.assign(node, entriesToObj(body.contents));
    }
    return { id };
  }

  /* options: { makeContainer(surfaceId) -> element, onAction(userAction) } */
  function applyMessages(messages, options) {
    options = options || {};
    const touched = new Map();
    for (const m of messages) { const r = apply(m); if (r) touched.set(r.id, r); }
    for (const [id, r] of touched) {
      if (r.deleted) continue;
      const s = surfaces.get(id);
      if (!s) continue;
      if (options.onAction) s.onAction = options.onAction;
      if (!s.container && s.began && options.makeContainer) s.container = options.makeContainer(id);
      render(s);
    }
    return [...touched.keys()];
  }

  /* ------------------------------------------------------------------ rendering */
  function render(s) {
    if (!s.container || !s.began || !s.components.has(s.root)) return;
    s.updaters = [];
    const pc = s.styles && s.styles.primaryColor;
    if (pc && /^#[0-9a-fA-F]{6}$/.test(pc)) s.container.style.setProperty('--a2-primary', pc); else s.container.style.removeProperty('--a2-primary');
    s.container.replaceChildren(build(s, s.root, null, 0));
  }
  const refresh = s => s.updaters.forEach(u => u());

  function build(s, id, base, depth) {
    const comp = s.components.get(id);
    if (!comp || depth > MAX_DEPTH) { report(s, `component '${id}' is missing`); return el('div', 'a2-missing', `[missing component ${id}]`); }
    const type = Object.keys(comp.component)[0];
    const fn = R[type];
    if (!fn || !SUPPORTED.includes(type)) { report(s, `component type '${type}' is not supported by this client`); return el('div', 'a2-missing', `[unsupported component ${type}]`); }
    const node = fn(s, comp.component[type], base, id, depth);
    if (comp.weight) { node.style.flex = `${comp.weight} 1 0%`; node.style.minWidth = '0'; }
    return node;
  }

  function kids(s, ch, base, depth) {
    const out = [];
    if (!ch) return out;
    if (ch.explicitList) for (const cid of ch.explicitList) out.push(build(s, cid, base, depth + 1));
    else if (ch.template) {
      const t = ch.template, p = absPath(t.dataBinding, base), coll = getPath(s.data, p);
      if (coll && typeof coll === 'object') {
        const keys = Array.isArray(coll) ? coll.map((_, i) => String(i)) : Object.keys(coll);
        for (const k of keys) out.push(build(s, t.componentId, p.replace(/\/$/, '') + '/' + k, depth + 1));
      }
    }
    return out;
  }

  const plain = v => (v == null ? '' : typeof v === 'number' ? fmtNum(v) : String(v));
  function bindText(s, node, bv, base, format) {
    const f = format || plain;
    const set = () => { node.textContent = f(resolve(s, bv, base)); };
    set();
    s.updaters.push(set);
    return node;
  }
  /* Text supports a safe mini-markdown: **bold**, *italic*, `code`, line breaks. Built from DOM nodes, never HTML. */
  function setRich(node, str) {
    node.replaceChildren();
    String(str).split('\n').forEach((line, li) => {
      if (li) node.appendChild(document.createElement('br'));
      line.split(/(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)/).forEach(tok => {
        if (!tok) return;
        if (tok.startsWith('**') && tok.endsWith('**') && tok.length > 4) node.appendChild(el('strong', '', tok.slice(2, -2)));
        else if (tok.startsWith('`') && tok.endsWith('`') && tok.length > 2) node.appendChild(el('code', '', tok.slice(1, -1)));
        else if (tok.startsWith('*') && tok.endsWith('*') && tok.length > 2) node.appendChild(el('em', '', tok.slice(1, -1)));
        else node.appendChild(document.createTextNode(tok));
      });
    });
  }
  function labelOf(s, childId) {
    const c = s.components.get(childId);
    const t = c && c.component.Text;
    return (t && t.text && t.text.literalString) || '';
  }
  function flex(div, p, dir) {
    div.style.flexDirection = dir;
    if (p.distribution && JUSTIFY[p.distribution]) div.style.justifyContent = JUSTIFY[p.distribution];
    if (p.alignment && ALIGN[p.alignment]) div.style.alignItems = ALIGN[p.alignment];
    return div;
  }
  function icon(name, size) {
    const svg = S('svg', { viewBox: '0 0 24 24', width: size || 18, height: size || 18, fill: 'none', stroke: 'currentColor', 'stroke-width': 2,
      'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'aria-hidden': 'true' });
    S('path', { d: IC[name] || IC.info }, svg);
    return svg;
  }

  /* ------------------------------------------------------------------ export helpers */
  function downloadBlob(blob, name) {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob); a.download = name;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  }
  function toCSV(rows) {
    return rows.map(r => r.map(c => {
      let v = c == null ? '' : String(c);
      if (/^[=+\-@]/.test(v)) v = "'" + v;                       // spreadsheet formula injection guard
      return /[",\n]/.test(v) ? '"' + v.replace(/"/g, '""') + '"' : v;
    }).join(',')).join('\r\n');
  }
  function exportSVG(svgEl, name) {
    const c = svgEl.cloneNode(true);
    c.setAttribute('xmlns', SVG_NS);
    const vb = svgEl.viewBox.baseVal; c.setAttribute('width', vb.width); c.setAttribute('height', vb.height);
    downloadBlob(new Blob([new XMLSerializer().serializeToString(c)], { type: 'image/svg+xml;charset=utf-8' }), name + '.svg');
  }
  function exportPNG(svgEl, name) {
    const c = svgEl.cloneNode(true), vb = svgEl.viewBox.baseVal, scale = 2;
    c.setAttribute('xmlns', SVG_NS); c.setAttribute('width', vb.width); c.setAttribute('height', vb.height);
    const url = URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(c)], { type: 'image/svg+xml;charset=utf-8' }));
    const img = new Image();
    img.onload = () => {
      const cv = document.createElement('canvas'); cv.width = vb.width * scale; cv.height = vb.height * scale;
      const g = cv.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, cv.width, cv.height); g.drawImage(img, 0, 0, cv.width, cv.height);
      URL.revokeObjectURL(url);
      cv.toBlob(b => b && downloadBlob(b, name + '.png'));
    };
    img.src = url;
  }
  const slug = t => (String(t || 'chart').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'chart').slice(0, 40);
  function toolbar(buttons) {
    const bar = el('div', 'a2-tools');
    buttons.forEach(([label, title, fn]) => {
      const b = el('button', 'a2-tool', label); b.type = 'button'; b.title = title;
      b.addEventListener('click', () => { try { fn(); hooks.notify(title + ' - done'); } catch (e) { hooks.notify('Export failed'); } });
      bar.appendChild(b);
    });
    return bar;
  }

  /* ------------------------------------------------------------------ charts (accessible SVG, no libraries) */
  function theme(primary) {
    const cs = getComputedStyle(document.documentElement), g = n => cs.getPropertyValue(n).trim();
    const t = { ink: g('--ink') || LIGHT.ink, muted: g('--muted') || LIGHT.muted, line: g('--line') || LIGHT.line, bg: g('--card') || LIGHT.bg,
      pal: LIGHT.pal.map((d, i) => g('--c' + (i + 1)) || d) };
    if (primary) t.pal[0] = primary;
    return t;
  }
  function niceScale(lo, hi, n) {
    n = n || 5;
    if (lo === hi) { hi = lo + 1; }
    const raw = (hi - lo) / n, mag = Math.pow(10, Math.floor(Math.log10(raw))), norm = raw / mag;
    const step = (norm <= 1 ? 1 : norm <= 2 ? 2 : norm <= 5 ? 5 : 10) * mag;
    const min = Math.floor(lo / step + 1e-9) * step, max = Math.ceil(hi / step - 1e-9) * step, ticks = [];
    for (let v = min; v <= max + step / 2; v += step) ticks.push(+v.toFixed(10));
    return { min, max, step, ticks };
  }
  const CUR = /^(rs\.?|inr|usd|eur|gbp|\u20b9|\$|\u20ac|\u00a3)$/i;
  const unitText = (v, u) => !u ? fmtNum(v) : CUR.test(u) ? (u.length > 1 ? u + ' ' : u) + fmtNum(v) : fmtNum(v) + ' ' + u;

  function baseSVG(W, H, th, label) {
    const svg = S('svg', { viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': label, class: 'a2-svg', 'font-family': 'system-ui, -apple-system, Segoe UI, Roboto, Arial, sans-serif' });
    S('rect', { x: 0, y: 0, width: W, height: H, fill: th.bg }, svg);
    return svg;
  }
  function txt(parent, x, y, str, size, fill, anchor, extra) {
    const t = S('text', Object.assign({ x, y, 'font-size': size, fill, 'text-anchor': anchor || 'start' }, extra || {}), parent);
    t.textContent = str;
    return t;
  }

  function columnSVG(o, th) {
    const W = 640, many = o.labels.length > 6, m = { l: 62, r: 14, t: 20, b: many ? 84 : 46 }, H = 340;
    const svg = baseSVG(W, H, th, `${o.title || 'Column chart'}: ${o.labels.map((l, i) => l + ' ' + o.values[i]).join(', ')}`);
    const iw = W - m.l - m.r, ih = H - m.t - m.b, sc = niceScale(Math.min(0, ...o.values), Math.max(0, ...o.values));
    const y = v => m.t + ih - (v - sc.min) / (sc.max - sc.min) * ih;
    sc.ticks.forEach(t => {
      S('line', { x1: m.l, x2: W - m.r, y1: y(t), y2: y(t), stroke: th.line, 'stroke-width': 1 }, svg);
      txt(svg, m.l - 8, y(t) + 4, fmtAxis(t), 11, th.muted, 'end');
    });
    const band = iw / o.values.length, bw = Math.min(56, band * 0.66);
    o.values.forEach((v, i) => {
      const x = m.l + band * i + (band - bw) / 2, top = y(Math.max(v, 0)), bot = y(Math.min(v, 0));
      const r = S('rect', { x, y: top, width: bw, height: Math.max(1, bot - top), rx: 3, fill: th.pal[0], class: 'a2-colbar' }, svg);
      S('title', {}, r).textContent = `${o.labels[i]}: ${unitText(v, o.unit)}`;
      if (o.values.length <= 12) txt(svg, x + bw / 2, top - 5, fmtAxis(v), 10.5, th.ink, 'middle', { 'font-weight': 600 });
      const lx = x + bw / 2, ly = H - m.b + 16;
      txt(svg, lx, ly, cut(o.labels[i], many ? 16 : 14), 11, th.muted, many ? 'end' : 'middle', many ? { transform: `rotate(-35 ${lx} ${ly})` } : {});
    });
    S('line', { x1: m.l, x2: W - m.r, y1: y(0), y2: y(0), stroke: th.muted, 'stroke-width': 1.2 }, svg);
    if (o.unit) txt(svg, W - 14, 13, o.unit, 11, th.muted, 'end');
    return svg;
  }

  function lineSVG(o, th) {
    const W = 640, H = 340, n = o.labels.length, multi = o.series.length > 1, m = { l: 62, r: 20, t: multi ? 36 : 20, b: 58 };
    const svg = baseSVG(W, H, th, `${o.title || 'Line chart'} with ${o.series.map(s => s.name).join(', ')}`);
    const all = o.series.flatMap(s => s.values);
    let lo = Math.min(...all), hi = Math.max(...all);
    if (lo > 0 && lo < hi * 0.5) lo = 0;
    if (o.area) lo = Math.min(lo, 0);
    const sc = niceScale(lo, hi), iw = W - m.l - m.r, ih = H - m.t - m.b;
    const y = v => m.t + ih - (v - sc.min) / (sc.max - sc.min) * ih, x = i => m.l + (n === 1 ? iw / 2 : iw * i / (n - 1));
    sc.ticks.forEach(t => {
      S('line', { x1: m.l, x2: W - m.r, y1: y(t), y2: y(t), stroke: th.line, 'stroke-width': 1 }, svg);
      txt(svg, m.l - 8, y(t) + 4, fmtAxis(t), 11, th.muted, 'end');
    });
    const stepL = Math.max(1, Math.ceil(n / 8));
    o.labels.forEach((l, i) => {
      if (i % stepL && i !== n - 1) return;
      const lx = x(i), ly = H - m.b + 18;
      txt(svg, lx, ly, cut(l, 12), 11, th.muted, 'end', { transform: `rotate(-30 ${lx} ${ly})` });
    });
    o.series.forEach((se, si) => {
      const col = th.pal[si % th.pal.length];
      const pts = se.values.map((v, i) => [x(i), y(v)]);
      const d = pts.map((p, i) => (i ? 'L' : 'M') + p[0].toFixed(1) + ' ' + p[1].toFixed(1)).join(' ');
      if (o.area && n > 1) S('path', { d: d + ` L${x(n - 1)} ${y(Math.max(sc.min, 0))} L${x(0)} ${y(Math.max(sc.min, 0))} Z`, fill: col, 'fill-opacity': 0.14 }, svg);
      S('path', { d, fill: 'none', stroke: col, 'stroke-width': 2.4, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' }, svg);
      if (n <= 30) pts.forEach((p, i) => {
        const c = S('circle', { cx: p[0], cy: p[1], r: 3.6, fill: th.bg, stroke: col, 'stroke-width': 2, class: 'a2-dot' }, svg);
        S('title', {}, c).textContent = `${se.name} - ${o.labels[i]}: ${unitText(se.values[i], o.unit)}`;
      });
      if (multi) {
        const lx = m.l + si * 150;
        S('rect', { x: lx, y: 12, width: 12, height: 12, rx: 3, fill: col }, svg);
        txt(svg, lx + 18, 22, cut(se.name, 18), 11.5, th.ink, 'start');
      }
    });
    if (o.unit) txt(svg, W - 14, 13, o.unit, 11, th.muted, 'end');
    return svg;
  }

  function pieSVG(o, th) {
    const W = 640, H = 270, cx = 135, cy = 135, R = 112, r0 = o.donut ? 66 : 0;
    const svg = baseSVG(W, H, th, `${o.title || 'Pie chart'}: ${o.labels.map((l, i) => l + ' ' + o.values[i]).join(', ')}`);
    const total = o.values.reduce((a, b) => a + b, 0);
    let a0 = -Math.PI / 2;
    const pt = (rad, ang) => [cx + rad * Math.cos(ang), cy + rad * Math.sin(ang)];
    o.values.forEach((v, i) => {
      const frac = v / total, a1 = a0 + frac * 2 * Math.PI, col = th.pal[i % th.pal.length];
      if (frac <= 0) return;
      let node;
      if (frac > 0.9999) {
        node = S('circle', { cx, cy, r: R, fill: col }, svg);
        if (o.donut) S('circle', { cx, cy, r: r0, fill: th.bg }, svg);
      } else {
        const [x1, y1] = pt(R, a0), [x2, y2] = pt(R, a1), big = frac > 0.5 ? 1 : 0;
        let d = `M${x1.toFixed(2)} ${y1.toFixed(2)} A${R} ${R} 0 ${big} 1 ${x2.toFixed(2)} ${y2.toFixed(2)}`;
        if (o.donut) { const [x3, y3] = pt(r0, a1), [x4, y4] = pt(r0, a0); d += ` L${x3.toFixed(2)} ${y3.toFixed(2)} A${r0} ${r0} 0 ${big} 0 ${x4.toFixed(2)} ${y4.toFixed(2)} Z`; }
        else d += ` L${cx} ${cy} Z`;
        node = S('path', { d, fill: col, stroke: th.bg, 'stroke-width': 2, class: 'a2-slice' }, svg);
      }
      S('title', {}, node).textContent = `${o.labels[i]}: ${unitText(v, o.unit)} (${(frac * 100).toFixed(1)}%)`;
      a0 = a1;
    });
    if (o.donut) { txt(svg, cx, cy + 2, fmtAxis(total), 20, th.ink, 'middle', { 'font-weight': 700 }); txt(svg, cx, cy + 20, 'Total', 11, th.muted, 'middle'); }
    const rowH = Math.min(22, 230 / o.labels.length), y0 = 135 - (o.labels.length * rowH) / 2 + 12;
    o.labels.forEach((l, i) => {
      const yy = y0 + i * rowH;
      S('rect', { x: 290, y: yy - 11, width: 12, height: 12, rx: 3, fill: th.pal[i % th.pal.length] }, svg);
      txt(svg, 310, yy, cut(l, 24), 12, th.ink, 'start');
      txt(svg, W - 14, yy, `${unitText(o.values[i], o.unit)}  \u00b7  ${(o.values[i] / total * 100).toFixed(1)}%`, 12, th.muted, 'end');
    });
    return svg;
  }

  const CHARTS = { column: columnSVG, line: lineSVG, pie: pieSVG };
  /* host-app API: draw a chart from plain data (used by the "View as" switcher on SQL results) */
  function chartSVG(kind, o, th) { return CHARTS[kind](o, th || theme()); }

  const lightTheme = pc => Object.assign({}, LIGHT, { pal: LIGHT.pal.map((d, i) => (i === 0 && pc ? pc : d)) });
  /* getSvg: function returning a fresh light-themed SVG for export (or null for CSV only) */
  function exportButtons(getSvg, csvRows, name) {
    const buttons = [['CSV', 'Download data as CSV', () => downloadBlob(new Blob([toCSV(csvRows)], { type: 'text/csv' }), name + '.csv')]];
    if (getSvg) buttons.push(['SVG', 'Download chart as SVG', () => exportSVG(getSvg(), name)], ['PNG', 'Download chart as PNG', () => exportPNG(getSvg(), name)]);
    return toolbar(buttons);
  }

  function chartBox(s, p, base, kind, csv) {
    const w = el('div', 'a2-chart'), head = el('div', 'a2-charthead');
    const title = p.title ? resolve(s, p.title, base) : '';
    if (p.title) head.appendChild(bindText(s, el('div', 'a2-tabletitle'), p.title, base)); else head.appendChild(el('div'));
    const o = { title, labels: p.labels, values: p.values, series: p.series, unit: p.unit, area: p.area, donut: p.donut };
    const pc = s.styles && /^#[0-9a-fA-F]{6}$/.test(s.styles.primaryColor || '') ? s.styles.primaryColor : null;
    head.appendChild(exportButtons(() => chartSVG(kind, o, lightTheme(pc)), csv, slug(title)));
    w.append(head, chartSVG(kind, o, theme(pc)));
    return w;
  }

  /* ------------------------------------------------------------------ component renderers */
  const R = {
    /* ===== standard v0.8 catalog ===== */
    Text(s, p, base) {
      const hint = p.usageHint || 'body';
      const d = el('div', 'a2-text a2-' + hint);
      if (/^h[1-5]$/.test(hint)) { d.setAttribute('role', 'heading'); d.setAttribute('aria-level', hint[1]); }
      const set = () => setRich(d, plain(resolve(s, p.text, base)));
      set(); s.updaters.push(set);
      return d;
    },
    Image(s, p, base) {
      const url = resolve(s, p.url, base), wrap = el('div', 'a2-image a2-img-' + (p.usageHint || 'mediumFeature'));
      const why = mediaCheck(url, true);
      if (why) { wrap.appendChild(el('div', 'a2-blocked', 'Image not shown: ' + why)); report(s, 'image blocked: ' + why); return wrap; }
      const img = document.createElement('img');
      img.loading = 'lazy'; img.decoding = 'async'; img.referrerPolicy = 'no-referrer'; img.alt = ''; img.src = url;
      img.style.objectFit = p.fit || 'contain';
      img.addEventListener('error', () => wrap.replaceChildren(el('div', 'a2-blocked', 'Image could not be loaded')));
      wrap.appendChild(img);
      return wrap;
    },
    Icon(s, p, base) { const d = el('span', 'a2-icon'); d.appendChild(icon(resolve(s, p.name, base), 20)); return d; },
    Video(s, p, base) {
      const url = resolve(s, p.url, base), why = mediaCheck(url, false), wrap = el('div', 'a2-video');
      if (why) { wrap.appendChild(el('div', 'a2-blocked', 'Video not shown: ' + why)); report(s, 'video blocked: ' + why); return wrap; }
      const v = document.createElement('video'); v.controls = true; v.preload = 'none'; v.playsInline = true; v.src = url;
      v.referrerPolicy = 'no-referrer';
      wrap.appendChild(v);
      return wrap;
    },
    AudioPlayer(s, p, base) {
      const url = resolve(s, p.url, base), why = mediaCheck(url, false), wrap = el('div', 'a2-audio');
      if (p.description) wrap.appendChild(bindText(s, el('div', 'a2-caption'), p.description, base));
      if (why) { wrap.appendChild(el('div', 'a2-blocked', 'Audio not shown: ' + why)); report(s, 'audio blocked: ' + why); return wrap; }
      const a = document.createElement('audio'); a.controls = true; a.preload = 'none'; a.src = url;
      wrap.appendChild(a);
      return wrap;
    },
    Row(s, p, base, id, depth) { const d = flex(el('div', 'a2-row'), p, 'row'); kids(s, p.children, base, depth).forEach(k => d.appendChild(k)); return d; },
    Column(s, p, base, id, depth) { const d = flex(el('div', 'a2-col'), p, 'column'); kids(s, p.children, base, depth).forEach(k => d.appendChild(k)); return d; },
    List(s, p, base, id, depth) {
      const d = flex(el('div', 'a2-list'), p, p.direction === 'horizontal' ? 'row' : 'column');
      kids(s, p.children, base, depth).forEach(k => d.appendChild(k));
      return d;
    },
    Card(s, p, base, id, depth) { const d = el('div', 'a2-card'); d.appendChild(build(s, p.child, base, depth + 1)); return d; },
    Tabs(s, p, base, id, depth) {
      const wrap = el('div', 'a2-tabs'), head = el('div', 'a2-tabhead'), body = el('div', 'a2-tabbody');
      head.setAttribute('role', 'tablist');
      const cur = Math.min(s.tab.get(id) || 0, p.tabItems.length - 1);
      p.tabItems.forEach((t, i) => {
        const b = el('button', 'a2-tab' + (i === cur ? ' active' : '')); b.type = 'button';
        b.setAttribute('role', 'tab'); b.setAttribute('aria-selected', i === cur ? 'true' : 'false');
        bindText(s, b, t.title, base);
        b.addEventListener('click', () => { s.tab.set(id, i); render(s); });
        head.appendChild(b);
      });
      body.appendChild(build(s, p.tabItems[cur].child, base, depth + 1));
      wrap.append(head, body);
      return wrap;
    },
    Divider(s, p) { return el('div', 'a2-divider' + (p.axis === 'vertical' ? ' vertical' : '')); },
    Modal(s, p, base, id, depth) {
      const wrap = el('div', 'a2-modal-entry'), dlg = el('dialog', 'a2-modal'), box = el('div', 'a2-modal-body');
      const close = el('button', 'a2-modal-close', '\u00d7'); close.type = 'button'; close.setAttribute('aria-label', 'Close');
      close.addEventListener('click', () => dlg.close());
      box.append(close, build(s, p.contentChild, base, depth + 1)); dlg.appendChild(box);
      dlg.addEventListener('click', e => { if (e.target === dlg) dlg.close(); });
      const entry = el('div', 'a2-modal-trigger'); entry.tabIndex = 0; entry.setAttribute('role', 'button');
      entry.appendChild(build(s, p.entryPointChild, base, depth + 1));
      const open = () => { if (!dlg.open) dlg.showModal(); };
      entry.addEventListener('click', open);
      entry.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); open(); } });
      wrap.append(entry, dlg);
      return wrap;
    },
    Button(s, p, base, id, depth) {
      const b = el('button', 'a2-btn' + (p.primary ? ' primary' : '')); b.type = 'button';
      b.appendChild(build(s, p.child, base, depth + 1));
      b.addEventListener('click', () => {
        if (!s.onAction) return;
        const ctx = {};
        for (const it of (p.action.context || [])) { const v = resolve(s, it.value, base); ctx[it.key] = v === undefined ? '' : v; }
        s.onAction({ surfaceId: s.id, sourceComponentId: id, name: p.action.name, context: ctx, timestamp: new Date().toISOString(), label: labelOf(s, p.child) || p.action.name });
      });
      return b;
    },
    CheckBox(s, p, base) {
      const w = el('label', 'a2-check'), cb = el('input'); cb.type = 'checkbox';
      const sync = () => { cb.checked = !!resolve(s, p.value, base); };
      sync(); s.updaters.push(sync);
      cb.addEventListener('change', () => { if (p.value && p.value.path !== undefined) { setPath(s.data, absPath(p.value.path, base), cb.checked); refresh(s); } });
      w.append(cb, bindText(s, el('span'), p.label, base));
      return w;
    },
    TextField(s, p, base) {
      const w = el('label', 'a2-field');
      w.appendChild(bindText(s, el('span', 'a2-label'), p.label, base));
      const type = p.textFieldType || 'shortText', multi = type === 'longText';
      const inp = el(multi ? 'textarea' : 'input', 'a2-input');
      if (!multi) inp.type = type === 'number' ? 'number' : type === 'date' ? 'date' : type === 'obscured' ? 'password' : 'text'; else inp.rows = 3;
      const msg = el('span', 'a2-fielderr');
      const check = () => {
        let ok = true;
        if (p.validationRegexp && inp.value && inp.value.length <= 300) { try { ok = new RegExp(p.validationRegexp).test(inp.value); } catch (e) { ok = true; } }
        inp.classList.toggle('invalid', !ok); msg.textContent = ok ? '' : 'This value does not match the expected format.';
      };
      const sync = () => { const v = p.text ? resolve(s, p.text, base) : ''; if (document.activeElement !== inp) inp.value = v == null ? '' : v; };
      sync(); s.updaters.push(sync);
      inp.addEventListener('input', () => { check(); if (p.text && p.text.path !== undefined) { setPath(s.data, absPath(p.text.path, base), inp.value); refresh(s); } });
      w.append(inp, msg);
      return w;
    },
    DateTimeInput(s, p, base) {
      const w = el('label', 'a2-field'), d = p.enableDate !== false, t = !!p.enableTime;
      const inp = el('input', 'a2-input'); inp.type = d && t ? 'datetime-local' : t ? 'time' : 'date';
      const sync = () => { const v = resolve(s, p.value, base); if (document.activeElement !== inp) inp.value = v ? String(v).slice(0, inp.type === 'datetime-local' ? 16 : inp.type === 'time' ? 5 : 10) : ''; };
      sync(); s.updaters.push(sync);
      inp.addEventListener('change', () => { if (p.value && p.value.path !== undefined) { setPath(s.data, absPath(p.value.path, base), inp.value); refresh(s); } });
      w.appendChild(inp);
      return w;
    },
    MultipleChoice(s, p, base) {
      const w = el('div', 'a2-choice'), max = p.maxAllowedSelections, single = max === 1;
      const cur = () => { const v = resolve(s, p.selections, base); return Array.isArray(v) ? v.slice() : []; };
      const boxes = [];
      p.options.forEach(o => {
        const row = el('label', 'a2-check'), inp = el('input'); inp.type = single ? 'radio' : 'checkbox'; inp.name = 'mc-' + Math.random().toString(36).slice(2);
        inp.value = o.value;
        inp.addEventListener('change', () => {
          let v = cur();
          if (single) v = inp.checked ? [o.value] : [];
          else { v = v.filter(x => x !== o.value); if (inp.checked) v.push(o.value); }
          if (p.selections.path !== undefined) setPath(s.data, absPath(p.selections.path, base), v);
          refresh(s);
        });
        row.append(inp, bindText(s, el('span'), o.label, base));
        w.appendChild(row); boxes.push(inp);
      });
      const sync = () => { const v = cur(); boxes.forEach(b => { b.checked = v.includes(b.value); b.disabled = !single && max && v.length >= max && !b.checked; }); };
      sync(); s.updaters.push(sync);
      return w;
    },
    Slider(s, p, base) {
      const w = el('div', 'a2-slider'), inp = el('input'), out = el('span', 'a2-sliderval');
      inp.type = 'range'; inp.min = p.minValue ?? 0; inp.max = p.maxValue ?? 100; inp.step = 'any';
      const sync = () => { const v = resolve(s, p.value, base); if (v !== undefined) inp.value = v; out.textContent = fmtNum(Number(inp.value)); };
      sync(); s.updaters.push(sync);
      inp.addEventListener('input', () => { if (p.value && p.value.path !== undefined) setPath(s.data, absPath(p.value.path, base), Number(inp.value)); out.textContent = fmtNum(Number(inp.value)); refresh(s); });
      w.append(inp, out);
      return w;
    },

    /* ===== custom components of this client ===== */
    DataTable(s, p, base) {
      const w = el('div', 'a2-tablewrap'), head = el('div', 'a2-charthead'), title = p.title ? resolve(s, p.title, base) : '';
      if (p.title) head.appendChild(bindText(s, el('div', 'a2-tabletitle'), p.title, base)); else head.appendChild(el('div'));
      head.appendChild(toolbar([['CSV', 'Download table as CSV', () => downloadBlob(new Blob([toCSV([p.columns, ...p.rows])], { type: 'text/csv' }), slug(title || 'table') + '.csv')]]));
      const scroll = el('div', 'a2-tablescroll'), t = el('table', 'a2-table'), thead = el('thead'), trh = el('tr'), tb = el('tbody');
      let rows = p.rows.slice(), sortCol = -1, asc = true;
      const draw = () => {
        tb.replaceChildren();
        rows.forEach(r => {
          const tr = el('tr');
          r.forEach(c => tr.appendChild(el('td', typeof c === 'number' ? 'num' : '', c == null ? '' : plain(c))));
          tb.appendChild(tr);
        });
        [...trh.children].forEach((th, i) => th.setAttribute('aria-sort', i === sortCol ? (asc ? 'ascending' : 'descending') : 'none'));
      };
      p.columns.forEach((c, i) => {
        const th = el('th', 'sortable', c); th.tabIndex = 0; th.title = 'Click to sort';
        const sort = () => {
          asc = sortCol === i ? !asc : true; sortCol = i;
          rows = p.rows.slice().sort((a, b) => {
            const x = a[i], y = b[i];
            if (x == null) return 1; if (y == null) return -1;
            const r = typeof x === 'number' && typeof y === 'number' ? x - y : String(x).localeCompare(String(y), undefined, { numeric: true });
            return asc ? r : -r;
          });
          draw();
        };
        th.addEventListener('click', sort); th.addEventListener('keydown', e => { if (e.key === 'Enter') sort(); });
        trh.appendChild(th);
      });
      thead.appendChild(trh); t.append(thead, tb); scroll.appendChild(t);
      w.append(head, scroll, el('div', 'a2-caption a2-rowcount', `${p.rows.length} row${p.rows.length === 1 ? '' : 's'}`));
      draw();
      return w;
    },
    BarChart(s, p, base) {
      const w = el('div', 'a2-chart'), head = el('div', 'a2-charthead'), title = p.title ? resolve(s, p.title, base) : '';
      if (p.title) head.appendChild(bindText(s, el('div', 'a2-tabletitle'), p.title, base)); else head.appendChild(el('div'));
      head.appendChild(toolbar([['CSV', 'Download data as CSV', () => downloadBlob(new Blob([toCSV([['Label', p.unit || 'Value'], ...p.labels.map((l, i) => [l, p.values[i]])])], { type: 'text/csv' }), slug(title) + '.csv')]]));
      w.appendChild(head);
      const max = Math.max(...p.values.map(Math.abs), 1);
      p.labels.forEach((l, i) => {
        const row = el('div', 'a2-bar'), track = el('div', 'a2-track'), fill = el('div', 'a2-fill');
        fill.style.width = Math.max(2, (Math.abs(p.values[i]) / max) * 100) + '%';
        fill.style.background = 'var(--a2-primary)';
        track.appendChild(fill);
        row.append(el('div', 'a2-barlabel', l), track, el('div', 'a2-barvalue', unitText(p.values[i], p.unit)));
        row.title = `${l}: ${unitText(p.values[i], p.unit)}`;
        row.setAttribute('role', 'img'); row.setAttribute('aria-label', row.title);
        w.appendChild(row);
      });
      return w;
    },
    ColumnChart(s, p, base) { return chartBox(s, p, base, 'column', [['Label', p.unit || 'Value'], ...p.labels.map((l, i) => [l, p.values[i]])]); },
    LineChart(s, p, base) { return chartBox(s, p, base, 'line', [['Label', ...p.series.map(x => x.name)], ...p.labels.map((l, i) => [l, ...p.series.map(x => x.values[i])])]); },
    PieChart(s, p, base) { return chartBox(s, p, base, 'pie', [['Label', p.unit || 'Value'], ...p.labels.map((l, i) => [l, p.values[i]])]); },
    Stat(s, p, base) {
      const d = el('div', 'a2-stat');
      d.appendChild(bindText(s, el('div', 'a2-statvalue'), p.value, base));
      d.appendChild(bindText(s, el('div', 'a2-statlabel'), p.label, base));
      if (p.hint) d.appendChild(bindText(s, el('div', 'a2-stathint'), p.hint, base));
      return d;
    },
    Badge(s, p, base) { return bindText(s, el('span', 'a2-badge tone-' + (p.tone || 'neutral')), p.text, base); },
    Callout(s, p, base) {
      const d = el('div', 'a2-callout tone-' + (p.tone || 'info'));
      if (p.title) d.appendChild(bindText(s, el('div', 'a2-callouttitle'), p.title, base));
      d.appendChild(bindText(s, el('div'), p.text, base));
      return d;
    },
  };

  global.A2UI = {
    SUPPORTED, applyMessages, surfaces, hooks,
    configure(opts) { if (opts && Array.isArray(opts.mediaHosts)) policy.mediaHosts = opts.mediaHosts.map(h => String(h).toLowerCase()); },
    resetAll() { surfaces.forEach(s => s.container && s.container.remove()); surfaces.clear(); },
    // used by the host application (e.g. the "View as chart" switcher on SQL results)
    draw: { chartSVG, theme, lightTheme, exportButtons, toCSV, downloadBlob, exportSVG, exportPNG, slug, fmtNum, fmtAxis },
    _test: { getPath, setPath, entriesToObj, resolve, absPath, toCSV, niceScale, mediaCheck, chartSVG, fmtAxis },
  };
})(window);
