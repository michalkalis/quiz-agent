"""Comment-on-anything layer shared by the founder-facing page templates.

`decision_page.py` and `md2report.py` inline COMMENTS_CSS and COMMENTS_JS, then
call `PageComments.init({...})`. The founder can comment on every block (a
bubble on hover), on any selected text, and in an always-open field under the
summary. Comments stay in localStorage and come back through the page's copy
button as lines that quote what each one refers to. Nothing leaves the Mac.
"""

COMMENTS_CSS = """
.cm{position:relative}
.cm-btn{position:absolute;top:0;left:100%;padding:0 0 0 .35rem;margin:0;border:0;border-radius:0;
background:none;color:var(--dim);cursor:pointer;opacity:0;line-height:1;font-size:0;z-index:2}
.cm-btn svg{display:block;width:1.1rem;height:1.1rem;padding:.2rem;box-sizing:content-box;
background:var(--panel);border:1px solid var(--border);border-radius:7px}
.cm-in>.cm-btn{left:auto;right:.3rem;top:.3rem;padding:0}
.cm:hover:not(:has(.cm:hover))>.cm-btn,tr:hover>.cm>.cm-btn,.cm-btn:focus-visible,.cm-btn.cm-has{opacity:1}
.cm-btn:hover,.cm-btn.cm-has{color:var(--accent)}
.cm-btn.cm-has svg{border-color:var(--accent)}
.cm-box{margin:.4rem 0 .7rem;max-width:80ch;font-weight:400;font-size:.95rem;cursor:auto}
.cm-box textarea{display:block;width:100%;background:var(--panel);color:var(--fg);
border:1px solid var(--border);border-left:3px solid var(--accent);border-radius:8px;
padding:.5rem .7rem;font:inherit;resize:none;overflow:hidden}
.cm-box textarea::placeholder{color:#5d6577}
.cm-quote{color:var(--dim);font-size:.85rem;margin-bottom:.25rem}
.cm-pin{margin:.8rem 0 1.4rem}
.cm-row td{background:none!important;border:0!important;padding:.1rem 0!important}
#cm-float{position:absolute;z-index:8;font:inherit;font-size:.85rem;font-weight:700;border:0;
border-radius:8px;padding:.3rem .7rem;background:var(--accent);color:#0b1220;cursor:pointer;
box-shadow:0 4px 14px #0008}
"""

COMMENTS_JS = """
window.PageComments = (function () {
  const ICON = '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5">' +
    '<path d="M2.5 3.5h11v7h-6l-3 2.5v-2.5h-2z" stroke-linejoin="round"/></svg>';
  let KEY, onChange = () => {}, pending = null;
  let st = {b: {}, s: []};
  const blocks = new Map();
  const clean = t => t.replace(/\\s+/g, ' ').trim();
  const short = (t, n) => t.length > n ? t.slice(0, n - 1) + '…' : t;
  function hash(t) {
    let h = 5381;
    for (let i = 0; i < t.length; i++) h = ((h << 5) + h + t.charCodeAt(i)) >>> 0;
    return h.toString(36);
  }
  function changed() {
    localStorage.setItem(KEY, JSON.stringify({b: st.b, s: st.s.filter(s => s.t.trim())}));
    onChange(lines().length);
  }
  function makeBox(placeholder, value, set, quote) {
    const box = document.createElement('div');
    box.className = 'cm-ui cm-box';
    if (quote) {
      const q = document.createElement('div');
      q.className = 'cm-quote';
      q.textContent = '„' + quote + '“';
      box.append(q);
    }
    const ta = document.createElement('textarea');
    ta.rows = 1;
    ta.placeholder = placeholder;
    ta.value = value || '';
    const grow = () => { ta.style.height = 'auto'; ta.style.height = ta.scrollHeight + 2 + 'px'; };
    ta.addEventListener('input', () => { set(ta.value); grow(); changed(); });
    box.append(ta);
    requestAnimationFrame(grow);
    return box;
  }
  function place(el, box) {
    if (el.tagName === 'TR') {
      const tr = document.createElement('tr'), td = document.createElement('td');
      tr.className = 'cm-ui cm-row';
      td.colSpan = el.cells.length;
      td.append(box);
      tr.append(td);
      let last = el;
      while (last.nextElementSibling && last.nextElementSibling.classList.contains('cm-row')) last = last.nextElementSibling;
      last.after(tr);
    } else if (el.tagName === 'LI' || el.classList.contains('cm-in')) {
      const nested = el.querySelector(':scope > ul, :scope > ol');
      if (nested) nested.before(box); else el.append(box);
    } else {
      if (el.tagName === 'SUMMARY') el.parentElement.open = true;
      let last = el;
      while (last.nextElementSibling && last.nextElementSibling.classList.contains('cm-box')) last = last.nextElementSibling;
      last.after(box);
    }
  }
  function openBlock(b, focus) {
    if (!b.box) {
      b.box = makeBox('Komentár', st.b[b.id], v => {
        if (v.trim()) st.b[b.id] = v; else delete st.b[b.id];
        b.btn.classList.toggle('cm-has', !!v.trim());
      });
      place(b.el, b.box);
    } else if (focus && !b.box.querySelector('textarea').value.trim()) {
      (b.box.closest('.cm-row') || b.box).remove();
      b.box = null;
      return;
    }
    if (focus) b.box.querySelector('textarea').focus();
  }
  function openSelection(s, focus) {
    const b = blocks.get(s.b);
    if (!b || !b.el) return;
    const box = makeBox('Komentár k označenému textu', s.t, v => { s.t = v; }, s.q);
    place(b.el, box);
    if (focus) box.querySelector('textarea').focus();
  }
  function lines() {
    const out = [];
    blocks.forEach(b => {
      const t = (st.b[b.id] || '').trim();
      if (t) out.push('- k „' + b.label + '“: ' + t);
    });
    st.s.forEach(s => {
      if (s.t.trim() && blocks.has(s.b)) out.push('- k výberu „' + s.q + '“: ' + s.t.trim());
    });
    return out;
  }
  function init(o) {
    KEY = o.key;
    onChange = o.onChange || onChange;
    try { st = Object.assign(st, JSON.parse(localStorage.getItem(KEY) || '{}')); } catch {}
    if (o.pinned) {
      const box = makeBox(o.pinned.placeholder, st.b.pin, v => {
        if (v.trim()) st.b.pin = v; else delete st.b.pin;
      });
      box.classList.add('cm-pin');
      blocks.set('pin', {id: 'pin', label: o.pinned.label});
      o.pinned.place(box);
    }
    const seen = {};
    const found = [...document.querySelectorAll(o.blocks)]
      .filter(el => !el.matches('li p, td p, th p, blockquote p') && !el.closest('.cm-ui'))
      .map(el => {
        const text = el.tagName === 'TR' ? [...el.cells].map(c => clean(c.textContent)).join(' | ') : clean(el.textContent);
        const label = el.dataset.cmLabel || short(text, 90) || (el.querySelector('img, svg, video') ? 'obrázok' : '');
        return {el, text, label};
      })
      .filter(b => b.label);
    for (const b of found) {
      const h = hash(b.label + '|' + b.text);
      seen[h] = (seen[h] || 0) + 1;
      b.id = 'b' + h + (seen[h] > 1 ? '#' + seen[h] : '');
      blocks.set(b.id, b);
      b.el.dataset.cmId = b.id;
      const host = b.el.tagName === 'TR' ? b.el.lastElementChild : b.el;
      host.classList.add('cm');
      if (host !== b.el || (o.inside && b.el.matches(o.inside))) host.classList.add('cm-in');
      b.btn = document.createElement('button');
      b.btn.type = 'button';
      b.btn.className = 'cm-ui cm-btn';
      b.btn.title = 'Komentovať';
      b.btn.innerHTML = ICON;
      b.btn.addEventListener('click', e => { e.preventDefault(); e.stopPropagation(); openBlock(b, true); });
      host.append(b.btn);
      if (st.b[b.id]) { b.btn.classList.add('cm-has'); openBlock(b, false); }
    }
    st.s.forEach(s => openSelection(s, false));
    const float = document.createElement('button');
    float.type = 'button';
    float.id = 'cm-float';
    float.className = 'cm-ui';
    float.textContent = 'Komentovať';
    float.hidden = true;
    document.body.append(float);
    float.addEventListener('mousedown', e => e.preventDefault());
    float.addEventListener('click', () => {
      float.hidden = true;
      if (!pending) return;
      st.s.push(pending);
      openSelection(pending, true);
      pending = null;
      getSelection().removeAllRanges();
    });
    document.addEventListener('mouseup', e => {
      if (e.target === float) return;
      setTimeout(() => {
        const sel = getSelection();
        const text = sel.isCollapsed ? '' : clean(sel.toString());
        const node = text && (sel.anchorNode.nodeType === 1 ? sel.anchorNode : sel.anchorNode.parentElement);
        const el = node && !node.closest('.cm-ui, textarea, input') && node.closest('[data-cm-id]');
        if (!el) { float.hidden = true; pending = null; return; }
        const r = sel.getRangeAt(0).getBoundingClientRect();
        float.style.left = r.left + scrollX + 'px';
        float.style.top = r.bottom + scrollY + 6 + 'px';
        float.hidden = false;
        pending = {b: el.dataset.cmId, q: short(text, 160), t: ''};
      });
    });
    onChange(lines().length);
  }
  async function copy(text) {
    try { await navigator.clipboard.writeText(text); }
    catch {
      const ta = document.createElement('textarea');
      ta.value = text;
      document.body.append(ta);
      ta.select();
      document.execCommand('copy');
      ta.remove();
    }
  }
  return {init, lines, copy};
})();
"""
