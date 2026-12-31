// Everything on the page that reacts. No libraries, and nothing is sent anywhere.
const $ = id => document.getElementById(id);
const D = JSON.parse($('data').textContent);
const KINDS = { study: 'קרן השתלמות', gemel: 'קופת גמל', invest: 'גמל להשקעה', pension: 'פנסיה (בהמשך)' };
const JARS = ['mixliq', 'flexidx', 'general', 'stocks']; // the labels that can be tried on the jars
const make = (tag, text, attrs = {}) => { const e = document.createElement(tag); if (text != null) e.textContent = text; for (const k in attrs) e.setAttribute(k, attrs[k]); return e; };

// ---- accessibility menu ----
const root = document.documentElement;
const OPTIONS = { contrast: 'ניגודיות גבוהה', plain: 'גופן קריא', space: 'ריווח טקסט', links: 'הדגשת קישורים', still: 'עצירת תנועה', bigcur: 'סמן גדול', gray: 'גווני אפור' };
let access = { z: 100, on: [] };
try { const x = JSON.parse(localStorage.getItem('seder-a11y')); if (x && [100, 125, 150, 175, 200].includes(x.z) && Array.isArray(x.on)) access = x; } catch {}
$('opts').append(...Object.entries(OPTIONS).map(([k, n]) => make('button', n, { type: 'button', 'data-k': k })));
function applyAccess() {
  for (const b of $('opts').children) { const on = access.on.includes(b.dataset.k); root.classList.toggle(b.dataset.k, on); b.setAttribute('aria-pressed', on); }
  // Enlarging lays the page out in a narrower box and scales it up. CSS zoom would do it too, but browsers disagree on it.
  const z = access.z / 100, w = innerWidth / z, flow = $('flow');
  flow.style.width = z > 1 ? document.documentElement.clientWidth / z + 'px' : '';
  flow.style.transform = z > 1 ? `scale(${z})` : '';
  fit();
  for (const p of document.querySelectorAll('.pad')) p.style.zoom = z;
  root.classList.toggle('roomy', (z > 1 && w < 330) || (access.on.includes('space') && w < 520));
  $('pct').textContent = `גודל טקסט: ${access.z}%`;
  $('minus').setAttribute('aria-disabled', access.z === 100);
  $('plus').setAttribute('aria-disabled', access.z === 200);
  try { localStorage.setItem('seder-a11y', JSON.stringify(access)); } catch {}
}
const fit = () => $('page').style.height = access.z > 100 ? $('flow').offsetHeight * access.z / 100 + 'px' : '';
new ResizeObserver(fit).observe($('flow'));
const setAccess = change => { access = { ...access, ...change }; applyAccess(); draw(); };
$('plus').onclick = () => setAccess({ z: Math.min(200, access.z + 25) });
$('minus').onclick = () => setAccess({ z: Math.max(100, access.z - 25) });
$('reset').onclick = () => setAccess({ z: 100, on: [] });
$('opts').onclick = e => { const k = e.target.dataset.k; if (k) setAccess({ on: access.on.includes(k) ? access.on.filter(x => x !== k) : [...access.on, k] }); };
for (const b of document.querySelectorAll('[data-open]')) b.addEventListener('click', () => { b.closest('dialog')?.close(); $(b.dataset.open).showModal(); });
for (const b of document.querySelectorAll('[data-close]')) b.addEventListener('click', () => b.closest('dialog').close());
for (const x of document.querySelectorAll('dialog')) x.addEventListener('click', e => { if (e.target === x) x.close(); });
$('stmt').addEventListener('close', () => document.activeElement === document.body && $('acc').focus());
const calm = () => access.on.includes('still') || matchMedia('(prefers-reduced-motion:reduce)').matches;

// ---- copy ----
const prompt = $('prompt').textContent.trim();
$('full').textContent = prompt;
$('first').textContent = prompt.split('\n')[0];
async function copy(text) {
  try { await navigator.clipboard.writeText(text); return true; } catch {}
  const a = make('textarea', text, { style: 'position:fixed;opacity:0' });
  document.body.append(a); a.select();
  const ok = document.execCommand('copy');
  a.remove();
  return ok;
}
function copies(button, text, after) {
  const label = button.textContent; let timer;
  button.addEventListener('click', async () => {
    const ok = await copy(text());
    button.textContent = ok ? 'הועתק' : 'לא הועתק';
    after?.(ok);
    clearTimeout(timer); timer = setTimeout(() => button.textContent = label, 3000);
  });
}
copies($('copy'), () => prompt, ok => $('state').textContent = ok ? 'הועתק. מדביקים ב-' : 'לא הועתק. הטקסט המלא בסוף הדף, ומדביקים אותו ב-');
for (const b of document.querySelectorAll('[data-copy]')) copies(b, () => $(b.dataset.copy).textContent);

// ---- the jars ----
function jars(t) {
  const rows = D.tracks.study[t], values = [];
  for (const b of $('jars').querySelectorAll('button')) {
    const r = rows.find(r => r.i === +b.dataset.i && !r.new);
    if (r) values.push(r.x[0]);
    b.disabled = !r;
    b.querySelector('.liq').style.setProperty('--v', r ? Math.min(100, r.x[0]) / 100 : 0);
    b.querySelector('.tag').textContent = r ? D.names[t][0] : 'אין מסלול כזה';
    b.querySelector('b').textContent = r ? r.x[0] + '%' : '';
  }
  $('range').textContent = `"${D.names[t][0]}": ${Math.min(...values)}% עד ${Math.max(...values)}% במניות.`;
  for (const b of $('labels').children) b.setAttribute('aria-pressed', b.dataset.v === t);
}
let label = JARS[0];
$('labels').append(...JARS.map(t => make('button', D.names[t][0], { type: 'button', 'data-v': t, 'aria-pressed': t === label })));
$('labels').addEventListener('click', e => { const b = e.target.closest('button'); if (b) jars(label = b.dataset.v); });
$('jars').addEventListener('click', e => { const b = e.target.closest('button'); if (b) open('study', label, +b.dataset.i); });

// ---- what each track holds ----
const inside = { k: 'study', t: 'stocksliq' }; // the choice in the table
const worth = { k: 'study', t: 'stocks', n: 60 }; // the choice in the chart
let firm = -1; // the company marked in both
const PART = ['במניות', 'בחו"ל', 'במט"ח'], COLUMN = ['מניות', 'חו"ל', 'מט"ח'];

function chips(id, items, current, disabled) {
  const h = $(id), focus = h.contains(document.activeElement) && document.activeElement.dataset.v, scroll = h.scrollLeft;
  h.replaceChildren(...items.map(([v, name, about]) => {
    const b = make('button', about ? null : name, { type: 'button', 'data-v': v, 'aria-pressed': String(v) === String(current) });
    if (disabled?.(v)) { b.disabled = true; b.title = 'אין מספיק חברות עם היסטוריה כזאת'; }
    if (!about) return b;
    b.append(make('b', name), make('span', about));
    const li = make('li'); li.append(b); return li;
  }));
  h.scrollLeft = scroll;
  if (focus) h.querySelector(`[data-v="${focus}"]`)?.focus({ preventScroll: true });
}
function showPressed() { // on a phone the chips scroll sideways: bring the chosen one into view
  for (const id of ['names', 'tracks']) {
    const h = $(id), b = h.querySelector('[aria-pressed=true]');
    if (!b || h.scrollWidth <= h.clientWidth + 4) continue;
    const x = b.getBoundingClientRect(), y = h.getBoundingClientRect();
    h.scrollLeft += (x.left + x.right - y.left - y.right) / 2;
  }
}
function table() {
  if (!D.tracks[inside.k][inside.t]) inside.t = 'stocks';
  const { k, t } = inside, all = D.tracks[k][t], rows = all.filter(r => !r.new), fresh = all.filter(r => r.new).map(r => D.firms[r.i]);
  chips('kinds', Object.entries(KINDS), k);
  chips('names', Object.keys(D.names).filter(t => D.tracks[k][t]).map(t => [t, ...D.names[t]]), t);
  // the column where the companies differ most; stocks first when they already differ a lot
  const range = [0, 1, 2].map(j => { const v = rows.map(r => r.x[j]); return [Math.min(...v), Math.max(...v)]; });
  const gap = ([a, b]) => Math.min(100, b) - a;
  let w = gap(range[0]) >= 30 ? 0 : range.reduce((best, r, j) => gap(r) > gap(range[best]) ? j : best, 0);
  const same = gap(range[w]) <= 5; if (same) w = 0;
  const [lo, hi] = range[w], b = x => make('b', x > 100 ? 'יותר מ-100%' : x + '%');
  $('find').replaceChildren(...(same
    ? [`"${D.names[t][0]}": כמעט אותו דבר בכל החברות, `, ...(lo === hi ? [b(lo)] : [b(lo), ' עד ', b(hi)]), ` ${PART[w]}.`]
    : [`"${D.names[t][0]}": בחברה אחת `, b(lo), ` ${PART[w]}, באחרת `, b(hi), '.']));
  $('mxc').textContent = `${KINDS[k]}, ${D.names[t][0]}: אחוז החשיפה למניות, לחו"ל ולמט"ח בכל חברה`;
  document.querySelectorAll('.mx thead th').forEach((h, j) => h.className = j - 1 === w ? 'w' : '');
  $('mx').replaceChildren(...rows.sort((a, b) => b.x[w] - a.x[w] || a.i - b.i).map(r => {
    const tr = make('tr', null, { style: `--c:var(--c${r.i})` });
    if (r.i === firm) tr.className = 's';
    tr.append(make('th', D.firms[r.i], { scope: 'row' }), ...r.x.map((x, j) => {
      const td = make('td', null, { 'data-l': COLUMN[j] }), div = make('div');
      if (j === w) td.className = 'w';
      div.append(make('b', x + '%'), make('i', null, { 'aria-hidden': 'true', style: `--w:${Math.min(100, Math.max(0, x))}%` }));
      td.append(div); return td;
    }));
    return tr;
  }));
  $('inote').textContent = `איזה חלק מהכסף חשוף לכל דבר, ${D.label}, רשות שוק ההון. החלקים חופפים: מניה בחו"ל נספרת גם במניות וגם בחו"ל.`
    + (range.some(r => r[1] > 100) ? ' חשיפה יכולה לעבור 100% כשמשתמשים בחוזים.' : '')
    + (k === 'pension' ? ' בפנסיה חלק מהכסף מקבל תשואה מובטחת מהמדינה, ולכן גם מסלול מניות לא מגיע ל-100%.' : '')
    + (fresh.length ? ` מסלול חדש מהחודשים האחרונים, עוד לא מוצג: ${fresh.join(', ')}.` : '')
    + ' הסדר לפי גודל החשיפה, לא לפי איכות. סוגים שיש רק במעט חברות נמצאים באקסל ובכלי.';
}
function open(k, t, i) { // from a jar or from the shelf to the table
  const has = t => D.tracks[k][t]?.some(r => r.i === i && !r.new);
  firm = i;
  inside.k = worth.k = k;
  inside.t = worth.t = has(t) ? t : ['general', 'u50', 'stocks', ...Object.keys(D.names)].find(has);
  worth.n = 60;
  table(); load(); draw(); showPressed();
  $('ih').focus({ preventScroll: true });
  $('inside').scrollIntoView({ behavior: calm() ? 'auto' : 'smooth', block: 'start' });
}
$('sf').addEventListener('click', e => { const b = e.target.closest('button'); if (b) open(b.dataset.k, inside.t, +b.dataset.i); });
for (const [id, key] of [['kinds', 'k'], ['names', 't']]) $(id).addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b) return;
  inside[key] = b.dataset.v; table();
  Object.assign(worth, { k: inside.k, t: inside.t, n: 60 }); load(); draw(); showPressed();
});

// ---- the chart: 100,000 shekels ----
const RANGE = { 12: 'שנה', 36: '3 שנים', 60: '5 שנים' };
const MONTH = 'ינו׳ פבר׳ מרץ אפר׳ מאי יוני יולי אוג׳ ספט׳ אוק׳ נוב׳ דצמ׳'.split(' ');
const nis = x => Math.round(x).toLocaleString('en-US') + ' ₪';
const month = i => { const m = Math.floor(D.period / 100) * 12 + D.period % 100 - 1 - (60 - i); return MONTH[m % 12] + ' ' + Math.floor(m / 12); };
const long = (k, t, n) => (D.tracks[k][t] || []).filter(r => r.y && 60 - r.from >= n); // tracks with n unbroken months
const svg = (tag, attrs, text) => { const e = document.createElementNS('http://www.w3.org/2000/svg', tag); for (const k in attrs) e.setAttribute(k, attrs[k]); if (text != null) e.textContent = text; return e; };
let lines = [], shown = 1, frame = 0, G = {};

function load() {
  if (!D.tracks[worth.k][worth.t]) worth.t = 'stocks';
  if (long(worth.k, worth.t, worth.n).length < 3) worth.n = [60, 36, 12].find(n => n <= worth.n && long(worth.k, worth.t, n).length >= 3) || 12;
  const { k, t, n } = worth, rows = long(k, t, n), missing = D.firms.filter((_, i) => !rows.some(r => r.i === i));
  lines = rows.map(r => { let v = 1e5; return { i: r.i, odd: r.odd, y: [1e5, ...r.y.slice(-n).map(q => v *= 1 + q / 1e4)] }; });
  chips('kinds2', Object.entries(KINDS), k);
  chips('tracks', Object.keys(D.names).filter(t => D.tracks[k][t]).map(t => [t, D.names[t][0]]), t);
  chips('ranges', Object.entries(RANGE), n, n => long(k, t, +n).length < 3);
  $('firms').replaceChildren(...lines.map(x => {
    const li = make('li'), end = x.y[n], b = make('button', null, { type: 'button', 'data-i': x.i, style: `--c:var(--c${x.i})`, 'aria-pressed': x.i === firm });
    b.append(make('b', D.firms[x.i] + (x.odd ? ' *' : '')), make('span', nis(end)), make('small', ((end / 1e5 - 1) * 100).toFixed(1) + '%'));
    li.append(b); return li;
  }));
  $('note').textContent = `${KINDS[k]}, ${D.names[t][0]}. שווי של 100,000 ₪ אחרי ${RANGE[n]}, לפני דמי ניהול ומס, עד סוף ${D.label}. הסדר לפי גודל החברה.`
    + (missing.length ? ` בלי נתונים מלאים לטווח הזה: ${missing.join(', ')}.` : '')
    + (lines.some(x => x.odd) ? ' * תשואה חריגה. ייתכן שהמסלול שינה מדיניות.' : '')
    + ' תשואה בעבר לא מבטיחה תשואה בעתיד, וזו לא המלצה. נתוני רשות שוק ההון.';
}
function draw() {
  const sv = $('svg'), n = worth.n, w = $('plot').clientWidth, h = sv.clientHeight || 300, wide = w >= 700, tiny = w < 260;
  const L = 42, R = tiny ? 10 : wide ? 206 : 112, T = 12, B = 26, now = Math.max(.02, shown) * n, at = Math.floor(now), part = now - at;
  let lo = Infinity, hi = 0;
  for (const x of lines) for (const v of x.y) { lo = Math.min(lo, v); hi = Math.max(hi, v); }
  const step = [1000, 2000, 5000, 1e4, 2e4, 5e4].find(q => (hi - lo) / q <= 5) || 1e5;
  lo = Math.floor(lo / step) * step; hi = Math.ceil(hi / step) * step;
  const X = i => L + (w - L - R) * i / n, Y = v => T + (h - T - B) * (1 - (v - lo) / (hi - lo));
  const value = x => at >= n ? x.y[n] : x.y[at] + (x.y[at + 1] - x.y[at]) * part;
  G = { X, w, h, L, R };
  sv.setAttribute('viewBox', `0 0 ${w} ${h}`);
  const day = i => tiny ? month(i).split(' ')[1] : month(i), grid = [];
  for (let v = lo; v <= hi + 1; v += step) grid.push(svg('line', { x1: L, x2: w - R, y1: Y(v), y2: Y(v) }), svg('text', { x: L - 8, y: Y(v) + 5, 'text-anchor': 'end' }, Math.round(v / 1000) + 'K'));
  $('grid').replaceChildren(...grid, svg('text', { x: L, y: h - 4 }, day(60 - n)), svg('text', { x: w - R, y: h - 4, 'text-anchor': 'end' }, day(60)));
  const order = lines.map(x => ({ x, v: value(x) })).sort((a, b) => b.v - a.v), top = order[0], low = order[order.length - 1];
  const marked = lines.some(x => x.i === firm), color = x => `var(--c${x.i})`, edge = x => x === top.x || x === low.x;
  $('lines').replaceChildren(...[...lines].sort((a, b) => (a.i === firm) - (b.i === firm) || edge(a) - edge(b)).map(x => {
    let d = '';
    for (let i = 0; i <= Math.min(at, n); i++) d += (i ? 'L' : 'M') + X(i).toFixed(1) + ' ' + Y(x.y[i]).toFixed(1);
    if (at < n) d += 'L' + X(now).toFixed(1) + ' ' + Y(value(x)).toFixed(1);
    return svg('path', { d, style: 'stroke:' + color(x), class: x.i === firm ? 's' : marked ? 'o' : edge(x) ? 'e' : '' });
  }));
  // names at the ends of the lines, pushed apart so that they never overlap
  const names = tiny ? [] : order, space = Math.min(24, (h - B - 16) / Math.max(1, names.length - 1)), ys = names.map(o => Y(o.v));
  for (let i = 1; i < ys.length; i++) ys[i] = Math.max(ys[i], ys[i - 1] + space);
  for (let i = ys.length - 1, max = h - B - 2; i >= 0; i--) { ys[i] = Math.min(ys[i], max); max = ys[i] - space; }
  $('labs').replaceChildren(...names.flatMap(({ x, v }, i) => {
    const px = X(now), c = marked && x.i !== firm ? 'o' : '';
    const out = [svg('path', { d: `M${px + 5} ${Y(v).toFixed(1)}L${px + 18} ${ys[i].toFixed(1)}`, style: 'stroke:' + color(x), class: 'ld ' + c }),
      svg('circle', { cx: px, cy: Y(v), r: x.i === firm || edge(x) ? 5.5 : 4, style: 'fill:' + color(x), class: c }), svg('text', { x: px + 23, y: ys[i] + 5, class: 'nm ' + c }, D.firms[x.i])];
    if (wide) out.push(svg('text', { x: px + 202, y: ys[i] + 5, 'text-anchor': 'end', class: 'vl ' + c }, '₪ ' + Math.round(v).toLocaleString('en-US')));
    return out;
  }));
  $('when').textContent = `${month(60 - n + Math.min(n, Math.round(now)))}, הפער:`;
  $('gapv').textContent = nis(top.v - low.v);
  $('svgt').textContent = `גרף קווים. ${KINDS[worth.k]}, ${D.names[worth.t][0]}, ${RANGE[n]}. ${lines.length} חברות. הערכים המלאים ברשימה שמתחת.`;
}
function play() {
  cancelAnimationFrame(frame);
  if (calm()) { shown = 1; draw(); return; }
  const start = performance.now(), go = t => { const u = Math.min(1, Math.max(0, (t - start) / 1400)); shown = 1 - Math.pow(1 - u, 2.2); draw(); if (u < 1) frame = requestAnimationFrame(go); };
  shown = 0; frame = requestAnimationFrame(go);
}
for (const [id, key] of [['kinds2', 'k'], ['tracks', 't'], ['ranges', 'n']]) $(id).addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b || b.disabled) return;
  hideTip(); worth[key] = key === 'n' ? +b.dataset.v : b.dataset.v; load(); play();
  Object.assign(inside, { k: worth.k, t: worth.t }); table(); showPressed();
});
$('firms').addEventListener('click', e => {
  const b = e.target.closest('button'); if (!b) return;
  firm = firm === +b.dataset.i ? -1 : +b.dataset.i;
  for (const x of $('firms').querySelectorAll('button')) x.setAttribute('aria-pressed', +x.dataset.i === firm);
  cancelAnimationFrame(frame); shown = 1; draw(); table();
  if (firm >= 0 && $('plot').getBoundingClientRect().bottom < 180) $('plot').scrollIntoView({ block: 'end', behavior: calm() ? 'auto' : 'smooth' });
});
function hideTip() { $('tip').hidden = true; $('cross').setAttribute('hidden', ''); }
function tip(e) {
  const r = $('plot').getBoundingClientRect(), zoom = r.width / $('plot').clientWidth, n = worth.n;
  const m = Math.round(((e.clientX - r.left) / zoom - G.L) / (G.w - G.L - G.R) * n);
  if (m < 0 || m > shown * n + .5) { hideTip(); return; }
  const row = (a, b, attrs) => { const d = make('div', null, attrs); d.append(make('span', a), make('b', b)); return d; };
  $('tip').replaceChildren(row(month(60 - n + m), '', { class: 't' }), ...lines.map(x => [x, x.y[m]]).sort((a, b) => b[1] - a[1]).map(([x, v]) => row(D.firms[x.i], nis(v), { class: 'f', style: `--c:var(--c${x.i})` })));
  $('tip').hidden = false;
  const px = G.X(m), c = $('cross');
  $('tip').style.left = Math.max(0, px > G.w / 2 ? px - 244 : Math.min(px + 12, G.w - 232)) + 'px';
  c.removeAttribute('hidden');
  for (const [k, v] of [['x1', px], ['x2', px], ['y1', 12], ['y2', G.h - 26]]) c.setAttribute(k, v);
}
$('plot').addEventListener('pointermove', tip);
$('plot').addEventListener('pointerdown', tip);
$('plot').addEventListener('pointerleave', hideTip);

// ---- installation: Mac, Windows or inside Claude ----
const tabs = [...document.querySelectorAll('[role=tab]')];
function tab(t, focus) {
  for (const x of tabs) { const on = x === t; x.setAttribute('aria-selected', on); x.tabIndex = on ? 0 : -1; $(x.getAttribute('aria-controls')).hidden = !on; }
  if (focus) t.focus();
}
for (const t of tabs) {
  t.addEventListener('click', () => tab(t));
  t.addEventListener('keydown', e => {
    const move = { ArrowLeft: 1, ArrowRight: -1 }[e.key], i = tabs.indexOf(t);
    const to = move ? tabs[(i + move + tabs.length) % tabs.length] : { Home: tabs[0], End: tabs[tabs.length - 1] }[e.key];
    if (to) { e.preventDefault(); tab(to, true); }
  });
}
const agent = navigator.userAgent;
if (/iPhone|iPad|Android/.test(agent) || (/Mac/.test(agent) && navigator.maxTouchPoints > 1)) tab($('t-claude')); else if (/Windows/.test(agent)) tab($('t-win'));

// Inside claude.ai a plain download link is blocked, so its own save function is used there. Elsewhere the links work as they are.
if (window.claude?.use) {
  const ready = window.claude.use('downloads');
  for (const a of document.querySelectorAll('a[download]')) a.addEventListener('click', async e => {
    e.preventDefault();
    const file = a.getAttribute('href');
    try { const s = await ready, r = await fetch(file); if (!s || !r.ok) throw 0; await s.save({ filename: file, data: await r.blob() }); $('saved').textContent = 'המסמך נשמר.'; }
    catch { $('saved').textContent = 'ההורדה לא הושלמה. אפשר לנסות שוב.'; }
  });
}

// ---- start ----
applyAccess(); table(); load(); showPressed();
if (!calm() && 'IntersectionObserver' in window) { // the lines are drawn once, when the chart comes into view
  shown = .02;
  const seen = new IntersectionObserver(x => { if (x.some(y => y.isIntersecting)) { seen.disconnect(); play(); } }, { threshold: .35 });
  seen.observe($('plot'));
}
draw();
document.fonts?.ready.then(() => { draw(); showPressed(); });
addEventListener('resize', () => { applyAccess(); draw(); });
addEventListener('beforeprint', () => { cancelAnimationFrame(frame); shown = 1; draw(); });
