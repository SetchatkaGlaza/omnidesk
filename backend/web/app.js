/* OmniDesk — интерфейс оператора. Без сборки: чистый JS, хэш-роутинг, SSE. */
(function () {
'use strict';

// ---------------------------------------------------------------- утилиты
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const rub = (v) => (Math.round(v || 0)).toLocaleString('ru-RU').replace(/,/g, ' ') + ' ₽';
const num = (v) => (v || 0).toLocaleString('ru-RU');
const debounce = (fn, ms) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };
const plural = (n, a, b, c) => { n = Math.abs(n) % 100; const n1 = n % 10; if (n > 10 && n < 20) return c; if (n1 > 1 && n1 < 5) return b; if (n1 === 1) return a; return c; };
const COLORS = ['#6366f1', '#ec4899', '#f59e0b', '#10b981', '#0ea5e9', '#8b5cf6', '#ef4444', '#14b8a6', '#f97316'];
const colorFor = (s) => { let h = 0; for (const ch of String(s || '?')) h = (h * 31 + ch.charCodeAt(0)) >>> 0; return COLORS[h % COLORS.length]; };
const initials = (n) => { const p = String(n || '?').replace(/[^\p{L}\s]/gu, '').trim().split(/\s+/); return ((p[0] || '?')[0] + (p[1] ? p[1][0] : '')).toUpperCase(); };

function fmtTime(iso) {
  if (!iso) return '';
  const d = new Date(iso), now = new Date();
  const sameDay = d.toDateString() === now.toDateString();
  const y = new Date(now); y.setDate(now.getDate() - 1);
  if (sameDay) return d.toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit' });
  if (d.toDateString() === y.toDateString()) return 'вчера';
  return d.toLocaleDateString('ru-RU', { day: 'numeric', month: 'short' }).replace('.', '');
}
const hm = (iso) => new Date(iso).toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit' });
function dayLabel(iso) {
  const d = new Date(iso), now = new Date(), y = new Date(now); y.setDate(now.getDate() - 1);
  if (d.toDateString() === now.toDateString()) return 'Сегодня';
  if (d.toDateString() === y.toDateString()) return 'Вчера';
  return d.toLocaleDateString('ru-RU', { day: 'numeric', month: 'long', weekday: 'short' });
}
function ago(iso) {
  const s = (Date.now() - new Date(iso)) / 1000;
  if (s < 60) return 'только что';
  if (s < 3600) return Math.floor(s / 60) + ' мин';
  if (s < 86400) return Math.floor(s / 3600) + ' ч';
  return Math.floor(s / 86400) + ' дн';
}

// ---------------------------------------------------------------- иконки
const P = {
  inbox: '<path d="M22 12h-6l-2 3h-4l-2-3H2"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/>',
  deals: '<rect x="3" y="3" width="5" height="18" rx="1.5"/><rect x="10" y="3" width="5" height="12" rx="1.5"/><rect x="17" y="3" width="4" height="8" rx="1.5"/>',
  chart: '<path d="M3 3v18h18"/><path d="m7 15 4-4 3 3 5-6"/>',
  book: '<path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5a2.5 2.5 0 0 1 0-5H20"/>',
  plug: '<path d="M12 22v-5"/><path d="M9 8V2"/><path d="M15 8V2"/><path d="M18 8v5a4 4 0 0 1-4 4h-4a4 4 0 0 1-4-4V8z"/>',
  phone: '<rect x="6" y="2" width="12" height="20" rx="2.5"/><path d="M11 18h2"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
  brain: '<path d="M9.5 2A2.5 2.5 0 0 1 12 4.5v15a2.5 2.5 0 0 1-4.96.44 2.5 2.5 0 0 1-2.96-3.08 3 3 0 0 1-.34-5.58 2.5 2.5 0 0 1 1.32-4.24A2.5 2.5 0 0 1 9.5 2Z"/><path d="M14.5 2A2.5 2.5 0 0 0 12 4.5v15a2.5 2.5 0 0 0 4.96.44 2.5 2.5 0 0 0 2.96-3.08 3 3 0 0 0 .34-5.58 2.5 2.5 0 0 0-1.32-4.24A2.5 2.5 0 0 0 14.5 2Z"/>',
  scan: '<path d="M3 7V5a2 2 0 0 1 2-2h2"/><path d="M17 3h2a2 2 0 0 1 2 2v2"/><path d="M21 17v2a2 2 0 0 1-2 2h-2"/><path d="M7 21H5a2 2 0 0 1-2-2v-2"/><path d="M7 12h10"/>',
  route: '<circle cx="6" cy="19" r="3"/><path d="M9 19h8.5a3.5 3.5 0 0 0 0-7h-11a3.5 3.5 0 0 1 0-7H15"/><circle cx="18" cy="5" r="3"/>',
  msg: '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
  crm: '<path d="M3 3h18v4H3z"/><path d="M5 7v13h14V7"/><path d="M10 12h4"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/>',
  send: '<path d="m22 2-7 20-4-9-9-4z"/><path d="M22 2 11 13"/>',
  spark: '<path d="M12 3l1.9 5.8L20 10l-6.1 1.2L12 17l-1.9-5.8L4 10l6.1-1.2z"/><path d="M19 17l.7 2.1L22 20l-2.3.9L19 23l-.7-2.1L16 20l2.3-.9z"/>',
  check: '<path d="M20 6 9 17l-5-5"/>',
  x: '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
  hand: '<path d="M18 11V6a2 2 0 0 0-4 0v5"/><path d="M14 10V4a2 2 0 0 0-4 0v6"/><path d="M10 10.5V6a2 2 0 0 0-4 0v8"/><path d="M18 8a2 2 0 1 1 4 0v6a8 8 0 0 1-8 8h-2c-2.8 0-4.5-.86-5.99-2.34l-3.6-3.6a2 2 0 0 1 2.83-2.82L7 15"/>',
  bot: '<rect x="4" y="8" width="16" height="12" rx="3"/><path d="M12 4v4"/><circle cx="12" cy="3" r="1"/><path d="M9 13v1"/><path d="M15 13v1"/>',
  logout: '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><path d="m16 17 5-5-5-5"/><path d="M21 12H9"/>',
  menu: '<path d="M4 6h16"/><path d="M4 12h16"/><path d="M4 18h16"/>',
  left: '<path d="m15 18-6-6 6-6"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 16v-4"/><path d="M12 8h.01"/>',
  reset: '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/>',
  crown: '<path d="m2 7 5 4 5-7 5 7 5-4-2 12H4z"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  plus: '<path d="M12 5v14"/><path d="M5 12h14"/>',
  trash: '<path d="M3 6h18"/><path d="M8 6V4h8v2"/><path d="M19 6l-1 14H6L5 6"/>',
  copy: '<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>',
  link: '<path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/>',
  side: '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M15 3v18"/>',
  merge: '<circle cx="6" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="12" r="3"/><path d="M6 9v6"/><path d="M9 6c4 0 6 2 6 6"/>',
  bolt: '<path d="M13 2 3 14h9l-1 8 10-12h-9z"/>',
  moon: '<path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/>',
  play: '<path d="m6 4 14 8-14 8z"/>',
  ext: '<path d="M15 3h6v6"/><path d="M10 14 21 3"/><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/>',
};
const ic = (n, s = 18, w = 2) => `<svg width="${s}" height="${s}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round">${P[n] || ''}</svg>`;

const CH_GLYPH = {
  telegram: '<path fill="#fff" d="M17.6 7.2 15.7 16.6c-.1.6-.5.8-1 .5l-2.9-2.1-1.4 1.3c-.2.2-.3.3-.6.3l.2-2.9 5.3-4.8c.2-.2 0-.3-.3-.1l-6.6 4.1-2.8-.9c-.6-.2-.6-.6.1-.9l11-4.2c.5-.2 1 .1.9.9z"/>',
  vk: '<path fill="#fff" d="M12.8 16.5c-5 0-7.8-3.4-7.9-9h2.5c.1 4.1 1.9 5.9 3.3 6.2V7.5h2.4v3.6c1.4-.2 2.9-1.8 3.4-3.6h2.3c-.4 2.2-2 3.8-3.2 4.5 1.2.6 3 2 3.7 4.5h-2.6c-.5-1.7-1.9-3-3.6-3.2v3.2z"/>',
  whatsapp: '<path fill="#fff" d="M12 4.5a7.4 7.4 0 0 0-6.4 11.2l-1 3.6 3.7-1A7.4 7.4 0 1 0 12 4.5zm4.2 10.4c-.2.5-1 .9-1.4 1-.4 0-.8.2-2.6-.5-2.2-.9-3.6-3.1-3.7-3.3-.1-.1-.9-1.2-.9-2.3s.6-1.6.8-1.8c.2-.2.4-.3.6-.3h.4c.1 0 .3 0 .5.4l.7 1.6c0 .1.1.3 0 .4l-.2.4-.3.4c-.1.1-.2.3-.1.5.1.2.6 1 1.3 1.6.9.8 1.6 1 1.8 1.1.2.1.4.1.5-.1l.7-.9c.2-.2.3-.2.5-.1l1.5.7c.2.1.4.2.4.3.1.1.1.5-.1 1z"/>',
  avito: '<circle cx="8.5" cy="9" r="2.6" fill="#fff"/><circle cx="15.5" cy="9" r="1.7" fill="#fff"/><circle cx="8.5" cy="15.5" r="1.7" fill="#fff"/><circle cx="15.5" cy="15.5" r="2.6" fill="#fff"/>',
  instagram: '<rect x="6.5" y="6.5" width="11" height="11" rx="3.2" fill="none" stroke="#fff" stroke-width="1.7"/><circle cx="12" cy="12" r="2.6" fill="none" stroke="#fff" stroke-width="1.7"/><circle cx="15.3" cy="8.7" r=".9" fill="#fff"/>',
  web: '<circle cx="12" cy="12" r="6" fill="none" stroke="#fff" stroke-width="1.6"/><path d="M6 12h12M12 6c2 2.2 2 9.8 0 12M12 6c-2 2.2-2 9.8 0 12" fill="none" stroke="#fff" stroke-width="1.4"/>',
  email: '<rect x="5.5" y="7.5" width="13" height="9.5" rx="1.8" fill="none" stroke="#fff" stroke-width="1.6"/><path d="m6 8.5 6 4.5 6-4.5" fill="none" stroke="#fff" stroke-width="1.6"/>',
};
const CH_BG = { instagram: 'linear-gradient(45deg,#f9a825,#e91e63 55%,#7b1fa2)' };
function chIcon(ch, s = 18) {
  const c = S.boot?.channels?.[ch];
  const bg = CH_BG[ch] || (c ? c.color : '#94a3b8');
  return `<span class="chi" title="${esc(c ? c.title : ch)}" style="width:${s}px;height:${s}px;background:${bg}"><svg width="${s}" height="${s}" viewBox="0 0 24 24">${CH_GLYPH[ch] || ''}</svg></span>`;
}
const chTitle = (ch) => S.boot?.channels?.[ch]?.title || ch;
const STATUS = {
  ai: ['ai', 'Ведёт AI'], operator: ['op', 'Менеджер'], closed: ['ok', 'Закрыт'], spam: ['bad', 'Спам'],
};
const statusPill = (s) => { const [c, t] = STATUS[s] || ['', s]; return `<span class="pill ${c}">${s === 'ai' ? ic('spark', 12) : ''}${t}</span>`; };
const STAGE_COLORS = { new: '#94a3b8', qualified: '#6366f1', measure: '#0ea5e9', proposal: '#a855f7', contract: '#f59e0b', won: '#16a34a', lost: '#ef4444' };

// ---------------------------------------------------------------- состояние и API
const S = {
  token: localStorage.getItem('od_token') || '',
  operator: localStorage.getItem('od_operator') || '',
  boot: null, route: [], convs: [], counts: {}, filter: { status: 'open', channel: '', q: '' },
  conv: null, convId: null, openTrace: new Set(), deals: null, analytics: null, days: 14,
  kb: null, kbSel: null, sim: null, es: null, live: false, sideOpen: false,
};

async function api(path, opts = {}) {
  const headers = { 'Content-Type': 'application/json' };
  if (S.token) headers.Authorization = 'Bearer ' + S.token;
  const res = await fetch(path, { method: opts.method || 'GET', headers, body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined });
  if (res.status === 401) { logout(true); throw new Error('Нужно войти'); }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const d = data.detail;
    throw new Error(typeof d === 'string' ? d : Array.isArray(d) ? d.map((x) => x.msg).join('; ') : 'Ошибка ' + res.status);
  }
  return data;
}

function toast(title, text = '', opts = {}) {
  const el = document.createElement('div');
  el.className = 'toast' + (opts.bad ? ' bad' : '');
  el.innerHTML = `${opts.icon || ic(opts.bad ? 'info' : 'check', 18)}<div><b>${esc(title)}</b>${text ? `<span>${esc(text)}</span>` : ''}</div>`;
  el.onclick = () => { if (opts.href) location.hash = opts.href; el.remove(); };
  $('#toasts').appendChild(el);
  setTimeout(() => el.remove(), opts.ms || 4200);
}
const fail = (e) => toast('Не получилось', e.message || String(e), { bad: true });

function modal(title, html, onMount) {
  const bg = document.createElement('div');
  bg.className = 'modal-bg';
  bg.innerHTML = `<div class="modal"><div class="modal-h">${esc(title)}<button class="btn ghost sm" data-x>${ic('x', 16)}</button></div><div class="modal-b">${html}</div></div>`;
  const onKey = (e) => { if (e.key === 'Escape') close(); };
  const close = () => { bg.remove(); document.removeEventListener('keydown', onKey); };
  document.addEventListener('keydown', onKey);
  bg.addEventListener('click', (e) => { if (e.target === bg || e.target.closest('[data-x]')) close(); });
  document.body.appendChild(bg);
  onMount && onMount(bg, close);
  return close;
}

// ---------------------------------------------------------------- вход
function logout(silent) {
  S.token = ''; localStorage.removeItem('od_token');
  if (S.es) { S.es.close(); S.es = null; }
  if (!silent) toast('Вы вышли');
  renderLogin();
}

function renderLogin(err = '') {
  const ops = S.boot?.settings?.operators || ['Анна Смирнова', 'Игорь Белов'];
  const need = S.boot?.password_required;
  let pick = S.operator || ops[0];
  $('#app').innerHTML = `
  <div class="login"><form class="card fadein" autocomplete="on">
    <div class="logo-mark" style="width:46px;height:46px;border-radius:14px">${ic('msg', 24, 2.2).replace('currentColor', '#fff')}</div>
    <h1>OmniDesk</h1>
    <p>AI-менеджер и единый инбокс${S.boot?.settings?.company?.name ? ' · ' + esc(S.boot.settings.company.name) : ''}</p>
    <label class="f">Кто работает</label>
    <div class="ops">${ops.map((o) => `<button type="button" data-op="${esc(o)}" class="${o === pick ? 'on' : ''}"><span class="ava" style="width:28px;height:28px;font-size:11px;background:${colorFor(o)}">${initials(o)}</span>${esc(o.split(' ')[0])}</button>`).join('')}</div>
    ${need ? `<label class="f" for="pw">Пароль</label><input class="inp" id="pw" type="password" autocomplete="current-password" placeholder="${S.boot?.demo ? 'в демо: demo' : ''}">` : ''}
    <div class="err">${esc(err)}</div>
    <button class="btn pri" style="width:100%;padding:11px;margin-top:4px">Войти</button>
    ${S.boot?.demo ? `<p class="small muted" style="margin:14px 0 0;text-align:center">Демо-данные: салон «Кухни Дубрава», Вологда</p>` : ''}
  </form></div>`;
  $$('[data-op]').forEach((b) => b.onclick = () => { pick = b.dataset.op; $$('[data-op]').forEach((x) => x.classList.toggle('on', x === b)); });
  $('.login form').onsubmit = async (e) => {
    e.preventDefault();
    try {
      const r = await fetch('/api/login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ operator: pick, password: $('#pw')?.value || '' }) });
      const d = await r.json();
      if (!r.ok) return renderLogin(typeof d.detail === 'string' ? d.detail : 'Не удалось войти');
      S.token = d.token; S.operator = d.operator;
      localStorage.setItem('od_token', S.token); localStorage.setItem('od_operator', S.operator);
      start();
    } catch (er) { renderLogin(er.message); }
  };
  $('#pw')?.focus();
}

// ---------------------------------------------------------------- каркас
const NAV = [
  ['inbox', 'Входящие', 'inbox'], ['deals', 'Сделки', 'deals'], ['analytics', 'Аналитика', 'chart'],
  ['kb', 'База знаний', 'book'], ['settings', 'Каналы и CRM', 'plug'], ['sim', 'Симулятор клиента', 'phone'],
];
const TITLES = {
  inbox: ['Входящие', 'Все каналы в одной ленте'], deals: ['Сделки', 'Воронка продаж, которую ведёт AI'],
  analytics: ['Аналитика', 'Что AI сделал за период'], kb: ['База знаний', 'Из чего AI берёт ответы'],
  settings: ['Каналы и CRM', 'Подключения, режимы и правила передачи'], sim: ['Симулятор клиента', 'Напишите как клиент и посмотрите, как думает AI'],
};

function renderShell() {
  const co = S.boot.settings.company;
  $('#app').innerHTML = `
  <div class="shell">
    <nav class="nav">
      <div class="logo"><div class="logo-mark">${ic('msg', 18, 2.2)}</div><div>OmniDesk<small>AI-менеджер</small></div></div>
      ${NAV.map(([id, t, i]) => `${id === 'sim' ? '<div class="sep"></div>' : ''}<a href="#/${id}" data-nav="${id}">${ic(i, 18)}<span>${t}</span>${id === 'inbox' ? '<span class="cnt" id="navcnt" hidden></span>' : ''}</a>`).join('')}
      <div class="nav-foot">
        <div class="company"><b>${esc(co.name)}</b>${esc(co.city)} · ассистент «${esc(co.assistant_name)}»
          <div class="hours"><span class="dot ${S.boot.is_open ? 'on' : 'off'}"></span>${S.boot.is_open ? 'Рабочее время' : 'Нерабочее время, отвечает AI'}</div></div>
        <div class="me"><span class="ava" style="background:${colorFor(S.operator)}">${initials(S.operator)}</span><div><b>${esc(S.operator)}</b><span class="small" style="color:#8e91b5">оператор</span></div><button title="Выйти" id="logout">${ic('logout', 17)}</button></div>
      </div>
    </nav>
    <div class="main">
      <header class="top">
        <button class="burger" id="burger" aria-label="Меню">${ic('menu', 22)}</button>
        <h1 id="ttl"></h1><span class="sub" id="sub"></span>
        <div class="right">
          <span class="live" title="Обновления в реальном времени"><span class="dot" id="livedot"></span><span class="txt" id="livetxt">подключение…</span></span>
          ${S.boot.demo ? `<button class="btn sm" id="reset" title="Пересоздать демо-данные">${ic('reset', 15)}<span class="txt">Сбросить демо</span></button>` : ''}
        </div>
      </header>
      <section class="page" id="page"></section>
    </div>
  </div>`;
  $('#logout').onclick = () => logout();
  $('#burger').onclick = () => $('.shell').classList.toggle('nav-open');
  $('.shell').addEventListener('click', (e) => { if (e.target.classList.contains('shell')) $('.shell').classList.remove('nav-open'); });
  $$('.nav a').forEach((a) => a.addEventListener('click', () => $('.shell').classList.remove('nav-open')));
  $('#reset')?.addEventListener('click', async () => {
    if (!confirm('Пересоздать демо-данные? Все изменения сбросятся.')) return;
    $('#reset').disabled = true;
    try { const r = await api('/api/demo/reset', { method: 'POST' }); toast('Демо пересоздано', `${r.conversations} диалогов, ${r.deals} сделок`); S.deals = S.analytics = S.kb = null; S.conv = null; S.convId = null; location.hash = '#/inbox'; route(); }
    catch (e) { fail(e); } finally { $('#reset').disabled = false; }
  });
}

function setLive(on) {
  S.live = on;
  const d = $('#livedot'), t = $('#livetxt');
  if (!d) return;
  d.className = 'dot ' + (on ? 'on' : 'off');
  const n = S.counts.ai || 0;
  t.textContent = on ? `онлайн · AI ведёт ${n} ${plural(n, 'диалог', 'диалога', 'диалогов')}` : 'переподключение…';
}

function updateNavCounts() {
  const c = $('#navcnt');
  if (c) { const n = S.counts.operator || 0; c.hidden = !n; c.textContent = n; }
  setLive(S.live);
}

// ---------------------------------------------------------------- SSE
function connectStream() {
  if (S.es) S.es.close();
  const es = new EventSource('/api/stream?token=' + encodeURIComponent(S.token));
  S.es = es;
  es.onopen = () => setLive(true);
  es.onerror = () => setLive(false);
  es.addEventListener('conversation', (e) => {
    const d = JSON.parse(e.data);
    refreshList(d);
    if (S.route[0] === 'inbox' && S.convId === d.id) refreshConv();
    if (d.status === 'operator' && d.new !== undefined && S.route[0] !== 'sim') notifyAttention(d.id);
  });
  es.addEventListener('trace', (e) => {
    const d = JSON.parse(e.data);
    if (S.route[0] === 'sim' && S.sim && S.sim.convId === d.conversation_id) return; // симулятор рисует сам
  });
  es.addEventListener('deal', () => { if (S.route[0] === 'deals') loadDeals(); else S.deals = null; });
  es.addEventListener('reset', () => { S.deals = S.analytics = S.kb = null; if (S.route[0] === 'inbox') loadList(); });
}
const notified = new Set();
async function notifyAttention(id) {
  if (notified.has(id)) return;
  notified.add(id);
  const c = S.convs.find((x) => x.id === id);
  if (c && S.convId !== id) toast('Нужен менеджер', `${c.contact_name || 'Клиент'} · ${chTitle(c.channel)}`, { href: '#/inbox/' + id, icon: ic('hand', 18) });
}

// ---------------------------------------------------------------- роутер
function route() {
  $$('.modal-bg').forEach((m) => m.remove());
  const parts = (location.hash.replace(/^#\/?/, '') || 'inbox').split('/');
  S.route = parts;
  const view = parts[0];
  $$('[data-nav]').forEach((a) => a.classList.toggle('on', a.dataset.nav === view));
  const [t, sub] = TITLES[view] || TITLES.inbox;
  $('#ttl').textContent = t; $('#sub').textContent = sub;
  document.title = `${t} · OmniDesk`;
  const page = $('#page');
  page.className = 'page' + (view === 'inbox' ? ' flush' : '');
  ({ inbox: viewInbox, deals: viewDeals, analytics: viewAnalytics, kb: viewKb, settings: viewSettings, sim: viewSim }[view] || viewInbox)(page);
}

// ================================================================ ВХОДЯЩИЕ
function viewInbox(page) {
  const id = +S.route[1] || null;
  if (!$('.inbox', page)) {
    page.innerHTML = `
    <div class="inbox">
      <div class="list">
        <div class="list-h">
          <div class="search">${ic('search', 16)}<input class="inp" id="q" placeholder="Имя, телефон или текст" value="${esc(S.filter.q)}"></div>
          <div class="tabs" id="tabs"></div>
          <div class="chfilter" id="chf"></div>
        </div>
        <div class="items" id="items"></div>
      </div>
      <div class="chat" id="chat"></div>
      <aside class="side" id="side"></aside>
    </div>`;
    $('#q').oninput = debounce((e) => { S.filter.q = e.target.value.trim(); loadList(); }, 250);
    renderChFilter();
    loadList();
  }
  selectConv(id);
}

function renderTabs() {
  const c = S.counts, open = (c.ai || 0) + (c.operator || 0);
  const tabs = [['open', 'Все', open], ['attention', 'Менеджер', c.operator || 0], ['ai', 'AI', c.ai || 0], ['closed', 'Архив', c.closed || 0], ['spam', 'Спам', c.spam || 0]];
  $('#tabs').innerHTML = tabs.map(([k, t, n]) => `<button data-st="${k}" class="${S.filter.status === k ? 'on' : ''} ${k === 'attention' && n ? 'hot' : ''}" title="${t}: ${n}">${t}${(k === 'closed' || k === 'spam') && S.filter.status !== k ? '' : `<i>${n}</i>`}</button>`).join('');
  $$('#tabs button').forEach((b) => b.onclick = () => { S.filter.status = b.dataset.st; loadList(); });
}
function renderChFilter() {
  const chs = Object.keys(S.boot.channels);
  $('#chf').innerHTML = chs.map((ch) => `<button data-ch="${ch}" class="${S.filter.channel === ch ? 'on' : ''}" title="${esc(chTitle(ch))}">${chIcon(ch, 22)}</button>`).join('');
  $$('#chf button').forEach((b) => b.onclick = () => { S.filter.channel = S.filter.channel === b.dataset.ch ? '' : b.dataset.ch; renderChFilter(); loadList(); });
}

async function loadList(fresh) {
  try {
    const f = S.filter;
    const d = await api(`/api/conversations?status=${f.status}&channel=${f.channel}&q=${encodeURIComponent(f.q)}`);
    S.convs = d.items; S.counts = d.counts;
    updateNavCounts();
    if (!$('#items')) return;
    renderTabs();
    renderList(fresh);
  } catch (e) { if (S.token) fail(e); }
}
const refreshList = debounce((d) => loadList(d && d.id), 300);

function renderList(freshId) {
  const el = $('#items');
  if (!S.convs.length) { el.innerHTML = `<div class="empty"><div><div class="ic">${ic('inbox', 28)}</div>Здесь пусто.<br><span class="small">Напишите от лица клиента в <a href="#/sim">симуляторе</a></span></div></div>`; return; }
  el.innerHTML = S.convs.map((c) => {
    const name = c.contact_name || c.handle || 'Клиент';
    const who = c.last_author === 'ai' ? '<b>AI:</b> ' : c.last_author === 'operator' ? '<b class="op">Вы:</b> ' : '';
    const waiting = c.status === 'operator' && c.waiting_since;
    return `<div class="item ${c.id === S.convId ? 'on' : ''} ${c.id === freshId ? 'fresh' : ''}" data-id="${c.id}">
      <span class="ava" style="background:${colorFor(name)}">${initials(name)}<span class="ch">${chIcon(c.channel, 14)}</span></span>
      <div class="body">
        <div class="row1"><span class="name">${esc(name)}</span>${c.vip ? `<span class="pill vip" title="VIP">${ic('crown', 11)}</span>` : ''}<span class="time">${fmtTime(c.last_message_at)}</span></div>
        <div class="last">${who}${esc(c.last_text || '')}</div>
        <div class="tags">
          ${waiting ? `<span class="pill op">${ic('hand', 11)} ждёт ${ago(c.waiting_since)}</span>` : statusPill(c.status)}
          ${c.has_draft ? '<span class="pill brand">черновик AI</span>' : ''}
          ${c.intent && S.boot.intents[c.intent] && !['unknown', 'greeting', 'thanks'].includes(c.intent) ? `<span class="pill">${esc(S.boot.intents[c.intent])}</span>` : ''}
          ${c.channels_count > 1 ? `<span class="pill blue" title="Клиент писал в ${c.channels_count} каналах">${ic('merge', 11)} ${c.channels_count}</span>` : ''}
          ${c.unread ? `<span class="unread" style="margin-left:auto">${c.unread}</span>` : ''}
        </div>
      </div></div>`;
  }).join('');
  $$('.item', el).forEach((it) => it.onclick = () => { location.hash = '#/inbox/' + it.dataset.id; });
}

async function selectConv(id) {
  S.convId = id;
  $$('.item').forEach((x) => x.classList.toggle('on', +x.dataset.id === id));
  $('.inbox')?.classList.toggle('open', !!id);
  if (!id) {
    $('#chat').innerHTML = `<div class="empty"><div><div class="ic">${ic('msg', 28)}</div><b>Выберите диалог</b><br><span class="small">AI отвечает сам. Сюда попадают диалоги, где нужен человек</span></div></div>`;
    $('#side').innerHTML = sideIntro();
    return;
  }
  await refreshConv(true);
  api(`/api/conversations/${id}/read`, { method: 'POST' }).catch(() => {});
}

function sideIntro() {
  return `<div class="sec"><h4>${ic('info', 14)} Как это работает</h4>
  <div class="small" style="display:grid;gap:8px">
    <div><b>1.</b> Клиент пишет в любой канал: Telegram, ВК, WhatsApp, Авито, Instagram, сайт или почту.</div>
    <div><b>2.</b> AI понимает запрос, считает стоимость, записывает на замер, ищет заказ и отвечает за секунды.</div>
    <div><b>3.</b> Сделка сама создаётся и двигается по воронке в amoCRM или Битрикс24.</div>
    <div><b>4.</b> Жалобы, VIP и крупные сделки AI передаёт менеджеру с готовой подсказкой.</div>
  </div></div>
  <a class="btn ai" href="#/sim">${ic('play', 15)} Написать как клиент</a>`;
}

async function refreshConv(scroll) {
  const id = S.convId;
  if (!id) return;
  try {
    const d = await api('/api/conversations/' + id);
    if (S.convId !== id) return;
    const atBottom = (() => { const m = $('#msgs'); return !m || m.scrollHeight - m.scrollTop - m.clientHeight < 80; })();
    S.conv = d;
    renderChat(d);
    renderSide(d);
    const m = $('#msgs');
    if (m && (scroll || atBottom)) m.scrollTop = m.scrollHeight;
  } catch (e) { fail(e); }
}

function renderChat(d) {
  const c = d.conversation, ct = d.contact;
  const name = ct.name || ct.identities[0]?.handle || 'Клиент';
  const acts = [];
  if (c.status === 'ai') acts.push(`<button class="btn sm" data-st="operator" title="Взять диалог">${ic('hand', 15)}<span class="bt">Взять диалог</span></button>`);
  if (c.status === 'operator') acts.push(`<button class="btn sm" data-st="ai" title="Вернуть AI">${ic('spark', 15)}<span class="bt">Вернуть AI</span></button>`);
  if (c.status === 'closed' || c.status === 'spam') acts.push(`<button class="btn sm" data-st="ai">${ic('reset', 15)}<span class="bt">Открыть снова</span></button>`);
  else acts.push(`<button class="btn sm" data-st="closed" title="Закрыть диалог">${ic('check', 15)}<span class="bt">Закрыть</span></button>`);
  if (c.status !== 'spam') acts.push(`<button class="btn sm ghost danger" data-st="spam" title="Спам">${ic('x', 15)}</button>`);
  acts.push(`<button class="btn sm side-toggle" id="sidebtn" title="Карточка клиента">${ic('side', 15)}</button>`);

  let lastDay = '', html = '';
  for (const m of d.messages) {
    const day = new Date(m.created_at).toDateString();
    if (day !== lastDay) { html += `<div class="day">${dayLabel(m.created_at)}</div>`; lastDay = day; }
    html += msgHtml(m, c);
  }
  const copilot = S.boot.settings.channel_modes[c.channel] === 'copilot';
  const draft = c.draft ? `<div class="draft"><div class="draft-h">${ic('spark', 14)} Подсказка AI · ${copilot ? 'канал в режиме «Копилот»: проверьте и отправьте' : 'диалог у менеджера'}</div><p>${esc(c.draft)}</p>
    <div class="acts"><button class="btn sm pri" id="dsend">${ic('send', 14)} Отправить</button><button class="btn sm" id="dedit">Изменить</button></div></div>` : '';
  const paused = c.status !== 'operator' ? '' : copilot && !c.assignee
    ? `<div class="paused">${ic('info', 15)}<span>${esc(chTitle(c.channel))} работает в режиме «Копилот»: AI готовит ответ, отправляете вы. Режим меняется в разделе <a href="#/settings">Каналы и CRM</a>.</span></div>`
    : `<div class="paused">${ic('hand', 15)} AI на паузе: диалог ведёт ${esc(c.assignee || 'менеджер')}. AI готовит подсказки, но сам не пишет.<button class="btn sm" data-st="ai">Вернуть AI</button></div>`;
  $('#chat').innerHTML = `
    <div class="chat-h">
      <button class="btn sm ghost back" id="back">${ic('left', 18)}</button>
      <span class="ava" style="background:${colorFor(name)}">${initials(name)}<span class="ch">${chIcon(c.channel, 14)}</span></span>
      <div class="who"><b>${esc(name)} ${ct.vip ? `<span class="pill vip">${ic('crown', 11)} VIP</span>` : ''}</b>
        <span>${ct.identities.map((i) => chIcon(i.channel, 14)).join('')} ${ct.phone ? esc(fmtPhone(ct.phone)) + ' · ' : ''}${statusPill(c.status)}</span></div>
      <div class="acts">${acts.join('')}</div>
    </div>
    <div class="msgs" id="msgs">${html}</div>
    <div class="composer">
      ${draft}${paused}
      <div class="compose-row">
        <textarea class="inp" id="txt" rows="1" placeholder="Ответ в ${esc(chTitle(c.channel))}…" title="Enter — отправить, Shift+Enter — новая строка"></textarea>
        <button class="btn" id="sugg" title="AI предложит ответ">${ic('spark', 16)}<span class="txt">Подсказать</span></button>
        <button class="btn pri" id="send">${ic('send', 16)}</button>
      </div>
    </div>`;
  const txt = $('#txt');
  const grow = () => { txt.style.height = 'auto'; txt.style.height = Math.min(160, txt.scrollHeight) + 'px'; };
  txt.oninput = grow;
  txt.onkeydown = (e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendOp(txt.value); } };
  $('#send').onclick = () => sendOp(txt.value);
  $('#sugg').onclick = async () => {
    $('#sugg').disabled = true;
    try { const r = await api(`/api/conversations/${c.id}/suggest`, { method: 'POST' }); if (r.draft) { txt.value = r.draft; grow(); txt.focus(); } else toast('Нечего подсказать', 'Нет сообщения клиента'); }
    catch (e) { fail(e); } finally { $('#sugg').disabled = false; }
  };
  $('#dsend') && ($('#dsend').onclick = () => sendOp(c.draft));
  $('#dedit') && ($('#dedit').onclick = () => { txt.value = c.draft; grow(); txt.focus(); });
  $$('[data-st]', $('#chat')).forEach((b) => b.onclick = () => setStatus(c.id, b.dataset.st));
  $('#back').onclick = () => { location.hash = '#/inbox'; };
  $('#sidebtn').onclick = () => { S.sideOpen = !S.sideOpen; $('.inbox').classList.toggle('with-side', S.sideOpen); };
  $$('.why').forEach((b) => b.onclick = () => { const k = +b.dataset.mid; S.openTrace.has(k) ? S.openTrace.delete(k) : S.openTrace.add(k); refreshConv(); });
}

function fmtPhone(p) { const d = String(p || '').replace(/\D/g, ''); return d.length === 11 ? `+7 ${d.slice(1, 4)} ${d.slice(4, 7)}-${d.slice(7, 9)}-${d.slice(9)}` : p; }

function msgHtml(m, conv) {
  if (m.direction === 'system') {
    const t = m.text;
    const cls = /^Передано менеджеру/.test(t) ? 'warn' : /Сделка|сделка →/.test(t) ? 'deal' : '';
    const icon = cls === 'warn' ? 'hand' : cls === 'deal' ? 'crm' : /объединены/.test(t) ? 'merge' : 'info';
    return `<div class="sys ${cls}">${ic(icon, 13)} ${esc(t)} <span style="opacity:.6">${hm(m.created_at)}</span></div>`;
  }
  const otherCh = m.channel && m.channel !== conv.channel ? `${chIcon(m.channel, 13)} ${esc(chTitle(m.channel))} · ` : (m.author === 'client' ? chIcon(m.channel || conv.channel, 13) + ' ' : '');
  if (m.author === 'client') {
    return `<div class="m in"><div class="bub">${esc(m.text)}</div><div class="meta">${otherCh}${hm(m.created_at)}</div></div>`;
  }
  if (m.author === 'ai') {
    const meta = m.meta || {};
    const open = S.openTrace.has(m.id);
    const llm = meta.engine && meta.engine !== 'правила' ? ` · ${esc(meta.engine)}` : '';
    return `<div class="m out ai"><div class="meta"><span class="who">${ic('spark', 12)} ${esc(S.boot.settings.company.assistant_name)} · AI</span>${otherCh}${hm(m.created_at)}</div>
      <div class="bub">${esc(m.text)}</div>
      ${meta.trace ? `<button class="why" data-mid="${m.id}">${ic('brain', 12)} ${open ? 'Скрыть ход мыслей' : `Как AI решил · ${esc(meta.intent_label || '')}${llm}`}</button>` : ''}
      ${open && meta.trace ? `<div class="trace-inline">${traceHtml(meta.trace)}</div>` : ''}</div>`;
  }
  return `<div class="m out op"><div class="meta"><span class="who">${esc(m.operator_name || 'Менеджер')}</span>${otherCh}${hm(m.created_at)}</div><div class="bub">${esc(m.text)}</div></div>`;
}

async function sendOp(text) {
  text = (text || '').trim();
  if (!text || !S.convId) return;
  $('#send').disabled = true;
  try { await api(`/api/conversations/${S.convId}/send`, { method: 'POST', body: { text } }); $('#txt').value = ''; await refreshConv(true); }
  catch (e) { fail(e); } finally { const b = $('#send'); if (b) b.disabled = false; }
}
async function setStatus(id, st) {
  try { await api(`/api/conversations/${id}/status`, { method: 'POST', body: { status: st } }); await refreshConv(true); loadList(); }
  catch (e) { fail(e); }
}

const STEP_ICONS = { 'Приём': 'inbox', 'Клиент': 'user', 'Анализ': 'brain', 'Извлечение': 'scan', 'База знаний': 'book', 'Решение': 'route', 'Ответ': 'msg', 'CRM': 'crm' };
function traceHtml(trace, state) {
  return `<div class="trace">${trace.map((s, i) => {
    const st = state ? state(i) : 'done';
    const data = s.data && typeof s.data === 'object' ? Object.entries(s.data).filter(([, v]) => v !== null && v !== '' && v !== undefined) : [];
    return `<div class="step ${st}"><div class="ic">${ic(STEP_ICONS[s.step] || 'spark', 15)}</div><div>
      <div class="t">${esc(s.step)}${s.ms !== undefined && st === 'done' ? `<small>${s.ms} мс</small>` : ''}</div>
      ${st !== 'wait' && data.length ? `<div class="d">${data.map(([k, v]) => `<span>${esc(k)}: <b>${esc(typeof v === 'object' ? JSON.stringify(v) : v)}</b></span>`).join('')}</div>` : ''}
    </div></div>`;
  }).join('')}</div>`;
}

function renderSide(d) {
  const ct = d.contact, deal = d.deal, an = d.analysis;
  const lastAi = [...d.messages].reverse().find((m) => m.author === 'ai' && m.meta?.trace && m.conversation_id === d.conversation.id);
  const lastTrace = [...d.messages].reverse().find((m) => m.author === 'client' && m.meta?.trace && m.conversation_id === d.conversation.id);
  const tr = (lastTrace || lastAi)?.meta;
  const stages = S.boot.stages;
  let dealHtml = `<div class="muted small">Сделки пока нет: AI создаст её, когда клиент спросит цену или запишется на замер.</div>`;
  if (deal) {
    const idx = stages.findIndex((s) => s.id === deal.stage);
    const lost = deal.stage === 'lost';
    const det = deal.details || {};
    const detRows = [['Адрес', det.address], ['Когда', det.date], ['Заявка', det.measure_no], ['Форма', det.shape], ['Длина', det.length_m ? String(det.length_m).replace('.', ',') + ' м' : null]].filter((r) => r[1]);
    dealHtml = `<div class="deal-title">${esc(deal.title)}</div>
      <div class="deal-amt">${deal.amount ? rub(deal.amount) : '<span class="muted" style="font-size:14px;font-weight:600">сумма после замера</span>'}</div>
      <div class="stepper ${lost ? 'lost' : ''}">${stages.filter((s) => s.id !== 'lost').map((s, i) => `<button title="${esc(s.title)}" data-stage="${s.id}" class="${lost ? '' : i < idx ? 'done' : i === idx ? 'cur' : ''}"></button>`).join('')}</div>
      <div style="display:flex;align-items:center;gap:8px;margin-bottom:8px"><span class="small muted">Стадия</span>
        <select class="inp" id="stagesel" style="flex:1;min-width:0;padding:5px 8px;font-size:12.5px;font-weight:650;color:${STAGE_COLORS[deal.stage]};border-color:${STAGE_COLORS[deal.stage]}55;background-color:${STAGE_COLORS[deal.stage]}12">${stages.map((s) => `<option value="${s.id}" ${s.id === deal.stage ? 'selected' : ''}>${esc(s.title)}</option>`).join('')}</select></div>
      ${detRows.length ? `<dl class="kv">${detRows.map(([k, v]) => `<dt>${k}</dt><dd>${esc(v)}</dd>`).join('')}</dl>` : ''}
      ${crmBadge(deal)}`;
  }
  const conf = an ? Math.round((an.confidence || 0) * 100) : 0;
  const senti = an ? an.sentiment : 0;
  const sentiTxt = senti <= -0.3 ? ['bad', 'негатив'] : senti >= 0.3 ? ['ok', 'позитив'] : ['', 'нейтрально'];
  const ENT = { name: 'имя', phone: 'телефон', address: 'адрес', date: 'когда', length_m: 'длина', shape: 'форма', level: 'материал', order_no: 'заказ', email: 'email' };
  $('#side').innerHTML = `
    <div class="sec">
      <h4>${ic('user', 14)} Клиент <span class="r"><label class="switch" title="VIP"><input type="checkbox" id="vip" ${ct.vip ? 'checked' : ''}><i></i></label></span></h4>
      <div style="display:flex;gap:10px;align-items:center;margin-bottom:10px"><span class="ava" style="background:${colorFor(ct.name)}">${initials(ct.name || '?')}</span>
        <div style="min-width:0"><b>${esc(ct.name || 'Без имени')}</b>${ct.vip ? ` <span class="pill vip">VIP</span>` : ''}<div class="small muted">${ct.phone ? esc(fmtPhone(ct.phone)) : 'телефон не указан'}${ct.email ? ' · ' + esc(ct.email) : ''}</div></div></div>
      <div class="idents">${ct.identities.map((i) => `<div class="ident">${chIcon(i.channel, 18)} ${esc(chTitle(i.channel))}<span>${esc(i.handle || i.external_id)}</span></div>`).join('')}</div>
      ${ct.identities.length > 1 ? `<div class="small" style="margin-top:8px;color:#0369a1;display:flex;gap:6px;align-items:center">${ic('merge', 13)} Карточки из ${ct.identities.length} каналов объединены по телефону</div>` : ''}
      ${ct.tags?.length ? `<div class="tagbox" style="margin-top:10px">${ct.tags.map((t) => `<span class="pill">${esc(t)}</span>`).join('')}</div>` : ''}
      <textarea class="inp small" id="note" rows="2" style="margin-top:10px" placeholder="Заметка о клиенте (видят все операторы)">${esc(ct.note || '')}</textarea>
    </div>
    <div class="sec"><h4>${ic('deals', 14)} Сделка</h4>${dealHtml}</div>
    ${an ? `<div class="sec"><h4>${ic('brain', 14)} Анализ последнего сообщения</h4>
      <div style="font-weight:700;margin-bottom:6px">${esc(an.intent_label)}</div>
      ${/^Продолжение/.test(an.intent_label) ? '<div class="small muted">AI продолжает начатый сценарий</div>' : `<div class="conf"><span class="muted">уверенность</span><div class="bar"><i style="width:${conf}%"></i></div><b>${conf}%</b></div>`}
      <div style="display:flex;gap:6px;margin:10px 0 8px;flex-wrap:wrap"><span class="pill ${sentiTxt[0]}">тон: ${sentiTxt[1]}</span><span class="pill ${an.urgency === 'high' ? 'bad' : ''}">срочность: ${an.urgency === 'high' ? 'высокая' : 'обычная'}</span></div>
      ${Object.keys(an.entities || {}).length ? `<div class="ent">${Object.entries(an.entities).map(([k, v]) => `<span><b>${ENT[k] || k}:</b> ${esc(k === 'phone' ? fmtPhone(v) : v)}</span>`).join('')}</div>` : ''}
    </div>` : ''}
    ${tr?.trace ? `<div class="sec"><h4>${ic('route', 14)} Путь обработки <span class="r small muted">${tr.total_ms ?? ''} мс</span></h4>${traceHtml(tr.trace)}</div>` : ''}`;
  $('#vip').onchange = (e) => api('/api/contacts/' + ct.id, { method: 'PATCH', body: { vip: e.target.checked } }).then(() => { toast(e.target.checked ? 'Клиент отмечен как VIP' : 'VIP снят', e.target.checked ? 'Его сообщения AI будет дублировать менеджеру' : ''); refreshConv(); loadList(); }).catch(fail);
  $('#note').onchange = (e) => api('/api/contacts/' + ct.id, { method: 'PATCH', body: { note: e.target.value } }).then(() => toast('Заметка сохранена')).catch(fail);
  $('#stagesel') && ($('#stagesel').onchange = (e) => moveDeal(deal.id, e.target.value).then(refreshConv));
  $$('[data-stage]', $('#side')).forEach((b) => b.onclick = () => moveDeal(deal.id, b.dataset.stage).then(refreshConv));
}

function crmBadge(deal) {
  const t = S.boot.crm_target;
  if (t === 'builtin') return `<div class="small muted" style="margin-top:8px">Встроенная воронка OmniDesk</div>`;
  const name = t === 'amocrm' ? 'amoCRM' : 'Битрикс24';
  const ref = deal.crm_ref && (t === 'amocrm' ? deal.crm_ref.amo_id : deal.crm_ref.bx_id);
  const live = S.boot.crm[t]?.connected;
  return `<div class="crmline">${ic('crm', 14)}<span><b>${name}:</b> ${ref ? `сделка №${esc(ref)}` : live ? 'синхронизируется' : '<span class="muted">демо-режим, запрос записан в журнал</span>'}</span><a href="#/settings">журнал</a></div>`;
}

async function moveDeal(id, stage) {
  try {
    const r = await api('/api/deals/' + id, { method: 'PATCH', body: { stage } });
    const t = S.boot.stages.find((s) => s.id === stage)?.title;
    let crm = '';
    if (r.crm) {
      const name = r.crm.target === 'amocrm' ? 'amoCRM' : 'Битрикс24';
      crm = r.crm.status === 'ok' ? ` · отправлено в ${name}` : /^(demo|демо)/.test(String(r.crm.status)) ? ` · запрос в ${name} записан в журнал (демо)` : ` · ${name}: ошибка, см. журнал`;
    }
    toast('Сделка перемещена', t + crm);
    return r;
  } catch (e) { fail(e); }
}

// ================================================================ СДЕЛКИ
async function viewDeals(page) {
  page.innerHTML = `<div class="kb-sum" id="dsum"></div><div class="kanban" id="kan"><div class="empty">Загрузка…</div></div>`;
  loadDeals();
}
async function loadDeals() {
  try { S.deals = await api('/api/deals'); renderDeals(); } catch (e) { fail(e); }
}
function renderDeals() {
  if (!$('#kan')) return;
  const { items, stages } = S.deals;
  const open = items.filter((d) => !['won', 'lost'].includes(d.stage));
  const won = items.filter((d) => d.stage === 'won');
  const ai = items.filter((d) => d.source_channel).length;
  $('#dsum').innerHTML = [
    ['В работе', rub(open.reduce((s, d) => s + d.amount, 0)), `${open.length} ${plural(open.length, 'сделка', 'сделки', 'сделок')}`],
    ['Оплачено', rub(won.reduce((s, d) => s + d.amount, 0)), `${won.length} ${plural(won.length, 'договор', 'договора', 'договоров')}`],
    ['Средний чек', rub(won.length ? won.reduce((s, d) => s + d.amount, 0) / won.length : 0), 'по оплаченным'],
    ['Создал AI', `${Math.round(ai / Math.max(1, items.length) * 100)}%`, 'сделок без ручного ввода'],
  ].map(([l, v, s]) => `<div class="card"><span class="muted small">${l}</span><b>${v}</b><span class="small muted">${s}</span></div>`).join('');
  $('#kan').innerHTML = stages.filter((s) => s.id !== 'new' || items.some((d) => d.stage === 'new')).map((s) => {
    const list = items.filter((d) => d.stage === s.id);
    return `<div class="col" data-col="${s.id}">
      <div class="col-h">${esc(s.title)}<i>${list.length}</i><span>${rub(list.reduce((a, d) => a + d.amount, 0))}</span></div>
      <div class="col-line" style="background:${STAGE_COLORS[s.id]}"></div>
      ${list.slice(0, 60).map((d) => `<div class="dcard" data-deal="${d.id}" data-conv="${d.conversation_id || ''}">
        <div class="t">${esc(d.title)}</div>
        <div class="c">${chIcon(d.source_channel || d.channel, 16)} ${esc(d.contact_name || 'Клиент')}${d.vip ? ` <span class="pill vip">${ic('crown', 10)}</span>` : ''}</div>
        <div class="a"><b>${d.amount ? rub(d.amount) : '<span class="muted" style="font-weight:500;font-size:12.5px">после замера</span>'}</b><span>${ago(d.updated_at)}</span></div>
      </div>`).join('')}
      ${list.length > 60 ? `<div class="small muted" style="text-align:center">и ещё ${list.length - 60}</div>` : ''}
    </div>`;
  }).join('');
  $$('.dcard').forEach((c) => {
    c.onclick = () => { if (c.dataset.dragged) { delete c.dataset.dragged; return; } if (c.dataset.conv) location.hash = '#/inbox/' + c.dataset.conv; };
    c.onpointerdown = (e) => startCardDrag(e, c);
  });
}
// Перетаскивание карточек на pointer-событиях: мышь сразу, палец после долгого нажатия (иначе это прокрутка)
let DRAG = null;
document.addEventListener('touchmove', (e) => { if (DRAG && DRAG.on) e.preventDefault(); }, { passive: false });
function startCardDrag(e, card) {
  if (e.button > 0) return;
  const touch = e.pointerType !== 'mouse';
  const r = card.getBoundingClientRect();
  DRAG = { card, id: card.dataset.deal, x0: e.clientX, y0: e.clientY, dx: e.clientX - r.left, dy: e.clientY - r.top, w: r.width, on: false, col: null, timer: null };
  if (touch) DRAG.timer = setTimeout(() => { if (DRAG) { if (navigator.vibrate) navigator.vibrate(15); beginDrag(DRAG.x0, DRAG.y0); } }, 280);
  const move = (ev) => {
    if (!DRAG) return;
    const dist = Math.hypot(ev.clientX - DRAG.x0, ev.clientY - DRAG.y0);
    if (!DRAG.on) {
      if (touch) { if (dist > 8) cleanup(); return; }
      if (dist < 6) return;
      beginDrag(ev.clientX, ev.clientY);
    }
    ev.preventDefault();
    DRAG.ghost.style.transform = `translate(${ev.clientX - DRAG.dx}px, ${ev.clientY - DRAG.dy}px) rotate(2deg)`;
    const under = document.elementFromPoint(ev.clientX, ev.clientY);
    const col = under && under.closest('.col');
    if (col !== DRAG.col) { DRAG.col && DRAG.col.classList.remove('over'); DRAG.col = col; col && col.classList.add('over'); }
    const kan = $('#kan'), kr = kan.getBoundingClientRect();
    DRAG.scroll = ev.clientX > kr.right - 60 ? 14 : ev.clientX < kr.left + 60 ? -14 : 0;
  };
  const up = async () => {
    const d = DRAG; cleanup();
    if (!d || !d.on) return;
    d.card.dataset.dragged = '1';
    setTimeout(() => delete d.card.dataset.dragged, 50);
    if (!d.col) return;
    const deal = S.deals.items.find((x) => String(x.id) === d.id);
    const to = d.col.dataset.col;
    if (deal && deal.stage !== to) { deal.stage = to; renderDeals(); await moveDeal(deal.id, to); }
  };
  function beginDrag(x, y) {
    DRAG.on = true;
    const g = DRAG.card.cloneNode(true);
    g.className = 'dcard ghost'; g.style.width = DRAG.w + 'px';
    g.style.transform = `translate(${x - DRAG.dx}px, ${y - DRAG.dy}px) rotate(2deg)`;
    document.body.appendChild(g); DRAG.ghost = g;
    DRAG.card.classList.add('drag'); document.body.classList.add('dragging');
    DRAG.tick = setInterval(() => { if (DRAG && DRAG.scroll) $('#kan').scrollLeft += DRAG.scroll; }, 16);
  }
  function cleanup() {
    if (!DRAG) return;
    clearTimeout(DRAG.timer); clearInterval(DRAG.tick);
    DRAG.ghost && DRAG.ghost.remove();
    DRAG.card.classList.remove('drag'); DRAG.col && DRAG.col.classList.remove('over');
    document.body.classList.remove('dragging');
    document.removeEventListener('pointermove', move); document.removeEventListener('pointerup', up); document.removeEventListener('pointercancel', cleanupEv);
    DRAG = null;
  }
  function cleanupEv() { cleanup(); }
  document.addEventListener('pointermove', move); document.addEventListener('pointerup', up); document.addEventListener('pointercancel', cleanupEv);
}

// ================================================================ АНАЛИТИКА
async function viewAnalytics(page) {
  page.innerHTML = `<div style="display:flex;align-items:center;gap:10px;margin-bottom:14px;flex-wrap:wrap"><div class="seg" id="per">${[7, 14, 30].map((d) => `<button data-d="${d}" class="${S.days === d ? 'on' : ''}">${d} дней</button>`).join('')}</div><span class="small muted">сравнение с предыдущим периодом такой же длины</span></div><div id="an"><div class="empty">Загрузка…</div></div>`;
  $$('#per button').forEach((b) => b.onclick = () => { S.days = +b.dataset.d; viewAnalytics(page); });
  try { S.analytics = await api('/api/analytics?days=' + S.days); renderAnalytics(); } catch (e) { fail(e); }
}
function delta(cur, prev, invert, unit = '%') {
  if (prev === null || prev === undefined || prev === 0 || cur === null) return '<span class="d flat">нет данных за прошлый период</span>';
  const diff = unit === 'pp' ? cur - prev : Math.round((cur - prev) / prev * 100);
  if (!diff) return '<span class="d flat">без изменений</span>';
  const good = invert ? diff < 0 : diff > 0;
  return `<span class="d ${good ? 'up' : 'down'}">${diff > 0 ? '▲' : '▼'} ${Math.abs(diff)}${unit === 'pp' ? ' п.п.' : '%'}</span>`;
}
function renderAnalytics() {
  const a = S.analytics, k = a.kpi, p = a.prev;
  const chs = Object.keys(S.boot.channels);
  const kpis = [
    ['AI закрыл сам', k.ai_resolved_pct + '%', delta(k.ai_resolved_pct, p.ai_resolved_pct, false, 'pp'), 'spark', true],
    ['Первый ответ', k.first_response_sec !== null ? (k.first_response_sec < 60 ? Math.round(k.first_response_sec) + ' сек' : Math.round(k.first_response_sec / 60) + ' мин') : '—', '<span class="d flat">в среднем, 24/7</span>', 'bolt'],
    ['Диалогов', num(k.conversations), delta(k.conversations, p.conversations), 'msg'],
    ['Передано менеджеру', num(k.handoffs), delta(k.handoffs, p.handoffs, true), 'hand'],
    ['Сделок создано', num(k.deals), delta(k.deals, p.deals), 'deals'],
    ['Конверсия в сделку', k.conversion_pct + '%', delta(k.conversion_pct, p.conversion_pct, false, 'pp'), 'route'],
    ['Оплачено', rub(k.won_rub), `<span class="d flat">${k.won_count} ${plural(k.won_count, 'договор', 'договора', 'договоров')}</span>`, 'check'],
    ['Сэкономлено времени', String(k.hours_saved).replace('.', ',') + ' ч', `<span class="d flat">${num(k.ai_messages)} ответов AI</span>`, 'clock'],
  ];
  // столбики по дням
  const days = a.by_day;
  const max = Math.max(1, ...days.map((d) => chs.reduce((s, c) => s + (d[c] || 0), 0)));
  const W = 640, H = 210, pad = 26, bw = (W - pad) / days.length;
  let bars = '';
  days.forEach((d, i) => {
    let y = H - 20;
    chs.forEach((c) => {
      const v = d[c] || 0; if (!v) return;
      const h = v / max * (H - 40);
      y -= h;
      bars += `<rect x="${pad + i * bw + bw * .18}" y="${y}" width="${bw * .64}" height="${Math.max(h - 1, 1)}" rx="2.5" fill="${S.boot.channels[c].color}"><title>${chTitle(c)}: ${v}</title></rect>`;
    });
    if (days.length <= 14 || i % 2 === 0) bars += `<text x="${pad + i * bw + bw / 2}" y="${H - 4}" font-size="10" fill="#9a9db1" text-anchor="middle">${new Date(d.date).getDate()}</text>`;
  });
  const grid = [0, .5, 1].map((f) => `<line x1="${pad}" x2="${W}" y1="${H - 20 - f * (H - 40)}" y2="${H - 20 - f * (H - 40)}" stroke="#eef0f5"/><text x="0" y="${H - 16 - f * (H - 40)}" font-size="10" fill="#9a9db1">${Math.round(max * f)}</text>`).join('');
  const intMax = Math.max(1, ...a.intents.map((i) => i.count));
  const fMax = Math.max(1, ...a.funnel.filter((f) => f.stage !== 'lost').map((f) => f.count));
  const hMax = Math.max(1, ...a.heatmap.flat());
  const WD = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс'];
  const totalCh = a.channels.reduce((s, c) => s + c.conversations, 0) || 1;

  $('#an').innerHTML = `
  <div class="kpis">${kpis.map(([l, v, d, i, hero]) => `<div class="card kpi ${hero ? 'hero' : ''}"><div class="l">${ic(i, 15)} ${l}</div><div class="v">${v}</div>${d}</div>`).join('')}</div>
  ${a.off_hours_messages ? `<div class="callout"><div class="ic">${ic('moon', 22)}</div><div><b>${num(a.off_hours_messages)} ${plural(a.off_hours_messages, 'сообщение пришло', 'сообщения пришли', 'сообщений пришло')} в нерабочее время</b><br><span class="small">Раньше они ждали бы до утра. AI ответил на каждое, посчитал стоимость и записал на замер, а утром менеджер увидел готовые сделки.</span></div></div>` : ''}
  <div class="charts">
    <div class="card"><div class="card-h">Обращения по дням и каналам</div><div class="card-b">
      <svg viewBox="0 0 ${W} ${H}" width="100%" style="display:block">${grid}${bars}</svg>
      <div class="legend" style="margin-top:8px">${chs.map((c) => `<span><i style="background:${S.boot.channels[c].color}"></i>${chTitle(c)}</span>`).join('')}</div></div></div>
    <div class="card"><div class="card-h">О чём спрашивают</div><div class="card-b"><div class="hbar">${a.intents.slice(0, 8).map((i) => `<span>${esc(i.label)}</span><b>${i.count}</b><div class="bar"><i style="width:${i.count / intMax * 100}%"></i></div>`).join('')}</div></div></div>
  </div>
  <div class="charts">
    <div class="card"><div class="card-h">Воронка сделок <span class="muted small">все сделки</span></div><div class="card-b"><div class="funnel">${a.funnel.filter((f) => f.stage !== 'new').map((f) => `<div class="fr"><span>${esc(f.title)}</span><div><div class="fb" style="width:${Math.max(6, f.count / fMax * 100)}%;${f.stage === 'lost' ? 'background:linear-gradient(90deg,#f87171,#fca5a5)' : f.stage === 'won' ? 'background:linear-gradient(90deg,#16a34a,#4ade80)' : ''}">${f.count}</div></div><b style="text-align:right">${rub(f.amount)}</b></div>`).join('')}</div></div></div>
    <div class="card"><div class="card-h">Когда пишут клиенты</div><div class="card-b">
      <div class="heat"><span></span>${Array.from({ length: 24 }, (_, h) => `<span class="hl">${h % 3 === 0 ? h : ''}</span>`).join('')}
      ${a.heatmap.map((row, d) => `<span class="lab">${WD[d]}</span>${row.map((v, h) => `<div title="${WD[d]} ${h}:00, ${v} сообщ." style="background:${v ? `rgba(99,102,241,${.12 + v / hMax * .88})` : '#f2f3f8'}"></div>`).join('')}`).join('')}</div>
      <div class="small muted" style="margin-top:8px">Рабочие часы: ${S.boot.settings.work_hours.start}:00–${S.boot.settings.work_hours.end}:00. Всё, что вне их, закрывает AI.</div></div></div>
  </div>
  <div class="charts">
    <div class="card"><div class="card-h">Каналы</div><div class="card-b" style="overflow:auto"><table class="tbl"><thead><tr><th>Канал</th><th>Диалоги</th><th>Доля</th><th>AI закрыл</th><th>Сделки</th><th>Оплачено</th></tr></thead><tbody>
      ${a.channels.map((c) => `<tr><td><span style="display:flex;gap:8px;align-items:center">${chIcon(c.channel, 20)} ${esc(chTitle(c.channel))}</span></td><td>${c.conversations}</td><td>${Math.round(c.conversations / totalCh * 100)}%</td><td style="min-width:110px"><div style="display:flex;align-items:center;gap:8px"><div class="bar" style="flex:1"><i style="width:${c.ai_pct}%"></i></div>${c.ai_pct}%</div></td><td>${c.deals}</td><td>${c.won_rub ? rub(c.won_rub) : '—'}</td></tr>`).join('')}
    </tbody></table><div class="small muted" style="margin-top:6px">Авито и почта работают в режиме «Копилот»: AI готовит ответ, менеджер отправляет одной кнопкой.</div></div></div>
    <div class="card"><div class="card-h">Команда и база знаний</div><div class="card-b">
      ${a.operators.map((o) => `<div style="display:flex;align-items:center;gap:10px;margin-bottom:10px"><span class="ava" style="width:32px;height:32px;font-size:12px;background:${colorFor(o.name)}">${initials(o.name)}</span><div style="flex:1"><b>${esc(o.name)}</b><div class="small muted">${o.replies} ${plural(o.replies, 'ответ', 'ответа', 'ответов')}</div></div></div>`).join('') || '<div class="muted small">Менеджеры ещё не отвечали</div>'}
      <div style="margin:12px 0 6px;font-weight:700;font-size:13px">Чаще всего AI опирается на</div>
      ${a.top_kb.map((x) => `<div class="src">${ic('book', 14)} <span style="flex:1">${esc(x.title)}</span><b>${x.hits}</b></div>`).join('')}
    </div></div>
  </div>`;
}

// ================================================================ БАЗА ЗНАНИЙ
async function viewKb(page) {
  page.innerHTML = `<div class="kbw">
    <div class="card" style="overflow:hidden"><div style="padding:12px;display:flex;gap:8px;border-bottom:1px solid var(--line)"><input class="inp" id="kbq" placeholder="Поиск по статьям"><button class="btn pri" id="kbnew" title="Новая статья">${ic('plus', 16)}</button></div><div class="kbl" id="kbl"></div></div>
    <div class="grid">
      <div class="card sandbox"><div class="card-h">${ic('spark', 16)} Песочница: спросите AI как клиент</div><div class="card-b">
        <div style="display:flex;gap:8px"><input class="inp" id="ask" placeholder="Например: есть рассрочка без переплаты?"><button class="btn ai" id="askb">Спросить</button></div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:8px">${['Сколько стоит угловая 3 на 2 м в эмали?', 'Какая гарантия?', 'Где вы находитесь?', 'Можно в рассрочку?', 'Сколько делаете кухню?'].map((q) => `<button class="btn sm" data-q="${esc(q)}">${esc(q)}</button>`).join('')}</div>
        <div id="askr"></div></div></div>
      <div class="card" id="kbed"></div>
    </div></div>`;
  const ask = async (q) => {
    q = (q || $('#ask').value).trim(); if (!q) return;
    $('#ask').value = q; $('#askr').innerHTML = '<div class="muted small" style="margin-top:12px">Думаю…</div>';
    try {
      const r = await api('/api/kb/test', { method: 'POST', body: { question: q } });
      const conf = Math.round(r.analysis.confidence * 100);
      const ACT = { reply: ['ok', 'Ответит сам'], collect: ['brand', 'Соберёт данные'], handoff: ['op', 'Передаст менеджеру'], close: ['', 'Закроет'], ignore: ['bad', 'Проигнорирует (спам)'] };
      const [cls, act] = ACT[r.action] || ['', r.action];
      $('#askr').innerHTML = `<div class="fadein" style="margin-top:14px;display:grid;gap:10px">
        <div style="display:flex;gap:6px;flex-wrap:wrap"><span class="pill brand">${esc(r.analysis.intent_label)}</span><span class="pill">уверенность ${conf}%</span><span class="pill ${cls}">${act}</span></div>
        ${r.reply ? `<div class="answer">${esc(r.reply)}</div>` : ''}
        <div class="small muted">${esc(r.reason || '')}</div>
        ${r.sources?.length ? `<div><div class="small" style="font-weight:700;margin-bottom:4px">Источники в базе знаний</div>${r.sources.map((s) => `<div class="src">${ic('book', 14)}<span style="flex:1">${esc(s.title)}</span><div class="bar"><i style="width:${Math.min(100, Math.round(s.score * 100))}%"></i></div><span class="muted">${Math.round(s.score * 100)}%</span></div>`).join('')}</div>` : ''}
      </div>`;
    } catch (e) { fail(e); }
  };
  $('#askb').onclick = () => ask();
  $('#ask').onkeydown = (e) => { if (e.key === 'Enter') ask(); };
  $$('[data-q]').forEach((b) => b.onclick = () => ask(b.dataset.q));
  $('#kbq').oninput = () => renderKbList();
  $('#kbnew').onclick = () => { S.kbSel = 'new'; renderKbList(); renderKbEditor(); };
  try { S.kb = (await api('/api/kb')).items; if (!S.kbSel) S.kbSel = S.kb[0]?.id; renderKbList(); renderKbEditor(); } catch (e) { fail(e); }
}
function renderKbList() {
  const q = ($('#kbq')?.value || '').toLowerCase();
  const list = S.kb.filter((a) => !q || (a.title + a.body + a.tags).toLowerCase().includes(q));
  $('#kbl').innerHTML = list.map((a) => `<div class="kbi ${a.id === S.kbSel ? 'on' : ''}" data-kb="${a.id}"><b>${esc(a.title)}</b><span>${a.hits} ${plural(a.hits, 'использование', 'использования', 'использований')}${a.tags ? ' · ' + esc(a.tags) : ''}</span></div>`).join('') || '<div class="empty small">Ничего не найдено</div>';
  $$('.kbi').forEach((el) => el.onclick = () => { S.kbSel = +el.dataset.kb; renderKbList(); renderKbEditor(); });
}
function renderKbEditor() {
  const a = S.kbSel === 'new' ? { title: '', body: '', tags: '' } : S.kb.find((x) => x.id === S.kbSel);
  if (!a) { $('#kbed').innerHTML = '<div class="empty">Выберите статью</div>'; return; }
  $('#kbed').innerHTML = `<div class="card-h">${S.kbSel === 'new' ? 'Новая статья' : 'Статья'}${a.hits ? `<span class="pill" style="margin-left:auto">AI использовал ${a.hits} раз</span>` : ''}</div><div class="card-b grid" style="gap:12px">
    <div><label class="f">Заголовок</label><input class="inp" id="kt" value="${esc(a.title)}"></div>
    <div><label class="f">Текст: AI отвечает строго по нему, цифры не придумывает</label><textarea class="inp" id="kbody" rows="8">${esc(a.body)}</textarea></div>
    <div><label class="f">Ключевые слова через запятую: помогают поиску</label><input class="inp" id="ktags" value="${esc(a.tags || '')}"></div>
    <div style="display:flex;gap:8px"><button class="btn pri" id="ksave">${ic('check', 15)} Сохранить</button>${S.kbSel !== 'new' ? `<button class="btn danger" id="kdel" style="margin-left:auto">${ic('trash', 15)} Удалить</button>` : ''}</div></div>`;
  $('#ksave').onclick = async () => {
    const body = { title: $('#kt').value.trim(), body: $('#kbody').value.trim(), tags: $('#ktags').value.trim() };
    try {
      if (S.kbSel === 'new') { const r = await api('/api/kb', { method: 'POST', body }); S.kbSel = r.id; } else await api('/api/kb/' + S.kbSel, { method: 'PUT', body });
      S.kb = (await api('/api/kb')).items; renderKbList(); renderKbEditor(); toast('Сохранено', 'AI сразу использует новую версию');
    } catch (e) { fail(e); }
  };
  $('#kdel') && ($('#kdel').onclick = async () => {
    if (!confirm('Удалить статью?')) return;
    try { await api('/api/kb/' + S.kbSel, { method: 'DELETE' }); S.kb = (await api('/api/kb')).items; S.kbSel = S.kb[0]?.id; renderKbList(); renderKbEditor(); toast('Статья удалена'); } catch (e) { fail(e); }
  });
}

// ================================================================ КАНАЛЫ И CRM
async function viewSettings(page) {
  try { S.boot = await api('/api/bootstrap'); } catch (e) { return fail(e); }
  const st = S.boot.settings, modes = st.channel_modes, esc_ = st.escalation, wh = st.work_hours, co = st.company;
  const MODE_HINT = { auto: 'AI отвечает сам', copilot: 'AI пишет черновик, менеджер отправляет', off: 'Канал выключен' };
  const crmCards = [
    ['builtin', 'Встроенная', 'Воронка OmniDesk, без внешних систем', '#4f46e5', 'OD'],
    ['amocrm', 'amoCRM', 'Сделки, контакты и теги через API v4', '#2f83fc', 'amo'],
    ['bitrix24', 'Битрикс24', 'Лиды через входящий вебхук REST', '#2fc6f6', 'Б24'],
  ];
  const origin = location.origin;
  page.innerHTML = `<div style="max-width:1180px">
  <div class="set-sec"><h2>Каналы</h2><p>Режим для каждого канала: «Авто» — AI отвечает сам, «Копилот» — AI пишет черновик, менеджер отправляет одной кнопкой.</p>
    <div class="chgrid">${Object.entries(S.boot.channels).map(([id, c]) => `<div class="card chcard">
      <div class="h">${chIcon(id, 36)}<div><b>${esc(c.title)}</b><small>${esc(c.api)}</small></div>${c.live ? '<span class="pill ok">подключён</span>' : '<span class="pill" title="Ключи не заданы: сообщения приходят из симулятора">демо</span>'}</div>
      <div class="seg" data-chm="${id}">${['auto', 'copilot', 'off'].map((m) => `<button data-m="${m}" class="${modes[id] === m ? 'on ' + m : ''}">${{ auto: 'Авто', copilot: 'Копилот', off: 'Выкл' }[m]}</button>`).join('')}</div>
      <p class="mhint">${MODE_HINT[modes[id]] || ''}</p>
      <p>${esc(c.how)}</p>
      ${id === 'telegram' && c.live ? `<button class="btn sm" id="tgset">${ic('link', 14)} Установить вебхук</button>` : ''}
    </div>`).join('')}</div></div>

  <div class="set-sec"><h2>CRM</h2><p>Куда AI отправляет сделки. Без ключей запросы не уходят наружу, а пишутся в журнал: видно, что именно получит CRM.</p>
    <div class="crmgrid">${crmCards.map(([id, t, d, col, lg]) => { const s = S.boot.crm[id]; return `<div class="card crm ${S.boot.crm_target === id ? 'on' : ''}" data-crm="${id}"><span class="chk"></span><div class="logo2" style="background:${col}">${lg}</div><b>${t}</b><div class="small muted">${d}</div><div style="margin-top:10px">${s.connected ? `<span class="pill ok">${ic('check', 11)} ${esc(s.account || 'подключено')}</span>` : '<span class="pill">демо: ключ не задан</span>'}</div></div>`; }).join('')}</div>
    <div class="card" style="margin-top:12px"><div class="card-h">Журнал интеграции<button class="btn sm" id="crmtest" style="margin-left:auto">${ic('send', 14)} Отправить тестовую сделку</button></div><div class="card-b" style="overflow:auto" id="crmlog"><div class="muted small">Загрузка…</div></div></div>
  </div>

  <div class="set-sec"><h2>AI-ассистент</h2><p>Движок правил отвечает по базе знаний, считает цены и ведёт сценарии. Языковая модель (если подключена) только делает формулировку живее: ответ с потерянной цифрой отбрасывается.</p>
    <div class="card"><div class="card-b grid" style="gap:14px">
      <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">${ic('bot', 20)} <b>Языковая модель:</b> ${S.boot.llm.enabled ? `<span class="pill ok">${esc(S.boot.llm.model)}</span>` : '<span class="pill">не подключена, работают правила</span>'}<span class="small muted">задаётся в .env: LLM_API_KEY, LLM_BASE_URL, LLM_MODEL</span></div>
      <div class="form2">
        <div><label class="f">Название компании</label><input class="inp" id="co_name" value="${esc(co.name)}"></div>
        <div><label class="f">Имя ассистента</label><input class="inp" id="co_ass" value="${esc(co.assistant_name)}"></div>
        <div><label class="f">Рабочие часы</label><div style="display:flex;gap:8px;align-items:center"><input class="inp" type="number" min="0" max="23" id="wh_s" value="${wh.start}"> — <input class="inp" type="number" min="1" max="24" id="wh_e" value="${wh.end}"></div></div>
        <div><label class="f">SLA ответа менеджера, минут</label><input class="inp" type="number" min="1" id="sla" value="${st.sla_minutes}"></div>
      </div>
      <div><button class="btn pri" id="savegen">${ic('check', 15)} Сохранить</button></div>
    </div></div></div>

  <div class="set-sec"><h2>Когда звать менеджера</h2><p>AI сам передаёт диалог человеку и пишет клиенту, что менеджер подключится.</p>
    <div class="card"><div class="card-b grid" style="gap:14px">
      <div class="form2">
        <div><label class="f">Крупная сделка от, ₽: менеджер подключается сразу</label><input class="inp" type="number" step="10000" id="big" value="${esc_.big_deal_amount}"></div>
        <div><label class="f">Минимальная уверенность AI, %: ниже — к человеку</label><input class="inp" type="number" min="10" max="95" id="minc" value="${Math.round(esc_.min_confidence * 100)}"></div>
      </div>
      <div><label class="f">Стоп-слова: сразу к менеджеру</label><input class="inp" id="kw" value="${esc(esc_.keywords.join(', '))}"></div>
      <label style="display:flex;gap:10px;align-items:center"><span class="switch"><input type="checkbox" id="vipop" ${esc_.vip_to_operator ? 'checked' : ''}><i></i></span> VIP-клиентам AI отвечает, но всегда дублирует менеджеру</label>
      <div><button class="btn pri" id="saveesc">${ic('check', 15)} Сохранить правила</button></div>
    </div></div></div>

  <div class="set-sec"><h2>Чат на сайт</h2><p>Одна строка перед &lt;/body&gt;: на сайте появится чат, а сообщения придут в этот инбокс.</p>
    <div class="card"><div class="card-b grid" style="gap:10px">
      <div class="codebox" id="snip">&lt;script src="${esc(origin)}/widget.js" data-title="${esc(co.name)}" data-color="#4f46e5" async&gt;&lt;/script&gt;</div>
      <div style="display:flex;gap:8px;flex-wrap:wrap"><button class="btn sm" id="copysnip">${ic('copy', 14)} Скопировать</button><a class="btn sm" href="/demo-site.html" target="_blank" rel="noopener">${ic('ext', 14)} Открыть демо-сайт с чатом</a></div>
    </div></div></div>
  </div>`;

  $$('[data-chm]').forEach((seg) => $$('button', seg).forEach((b) => b.onclick = async () => {
    const m = { ...S.boot.settings.channel_modes, [seg.dataset.chm]: b.dataset.m };
    try { await api('/api/settings/channel_modes', { method: 'PUT', body: m }); S.boot.settings.channel_modes = m;
      $$('button', seg).forEach((x) => x.className = x === b ? 'on ' + b.dataset.m : '');
      seg.parentElement.querySelector('.mhint').textContent = MODE_HINT[b.dataset.m];
      toast(chTitle(seg.dataset.chm) + ': ' + b.textContent, MODE_HINT[b.dataset.m]);
    } catch (e) { fail(e); }
  }));
  $$('[data-crm]').forEach((c) => c.onclick = async () => {
    try { await api('/api/settings/crm_target', { method: 'PUT', body: c.dataset.crm }); S.boot.crm_target = c.dataset.crm; $$('[data-crm]').forEach((x) => x.classList.toggle('on', x === c)); toast('CRM выбрана', c.querySelector('b').textContent); } catch (e) { fail(e); }
  });
  $('#crmtest').onclick = async () => {
    try { const r = await api('/api/integrations/test', { method: 'POST' }); toast('Тест отправлен', r.log.status || ''); loadCrmLog(); } catch (e) { fail(e); }
  };
  $('#tgset') && ($('#tgset').onclick = async () => { try { const r = await api('/api/channels/telegram-setup', { method: 'POST' }); toast(r.ok ? 'Вебхук установлен' : 'Ошибка', r.error || r.description || ''); } catch (e) { fail(e); } });
  $('#savegen').onclick = async () => {
    try {
      await api('/api/settings/company', { method: 'PUT', body: { ...co, name: $('#co_name').value.trim() || co.name, assistant_name: $('#co_ass').value.trim() || co.assistant_name } });
      await api('/api/settings/work_hours', { method: 'PUT', body: { ...wh, start: +$('#wh_s').value, end: +$('#wh_e').value } });
      await api('/api/settings/sla_minutes', { method: 'PUT', body: +$('#sla').value || 5 });
      S.boot = await api('/api/bootstrap'); renderShell(); route(); toast('Настройки сохранены');
    } catch (e) { fail(e); }
  };
  $('#saveesc').onclick = async () => {
    try {
      await api('/api/settings/escalation', { method: 'PUT', body: { ...esc_, big_deal_amount: +$('#big').value, min_confidence: (+$('#minc').value || 45) / 100, keywords: $('#kw').value.split(',').map((s) => s.trim()).filter(Boolean), vip_to_operator: $('#vipop').checked } });
      toast('Правила сохранены', 'Действуют для новых сообщений');
    } catch (e) { fail(e); }
  };
  $('#copysnip').onclick = () => { navigator.clipboard?.writeText($('#snip').textContent).then(() => toast('Код скопирован')); };
  loadCrmLog();
}
async function loadCrmLog() {
  try {
    const { items } = await api('/api/integrations/log');
    if (!$('#crmlog')) return;
    if (!items.length) { $('#crmlog').innerHTML = '<div class="muted small">Пока пусто. Выберите amoCRM или Битрикс24: сделки начнут отправляться.</div>'; return; }
    $('#crmlog').innerHTML = `<table class="tbl"><thead><tr><th>Время</th><th>CRM</th><th>Метод</th><th>Сделка</th><th>Статус</th></tr></thead><tbody>
      ${items.slice(0, S.logAll ? 100 : 12).map((l, i) => { const p = Array.isArray(l.payload) ? l.payload[0] : (l.payload?.fields || l.payload || {}); return `<tr class="logrow" data-i="${i}"><td class="small" style="white-space:nowrap">${new Date(l.created_at).toDateString() === new Date().toDateString() ? 'сегодня' : fmtTime(l.created_at)}, ${hm(l.created_at)}</td><td>${l.target === 'amocrm' ? 'amoCRM' : 'Битрикс24'}</td><td><code>${esc(l.action)}</code></td><td>${esc(p.name || p.TITLE || '')}</td><td>${/^(demo|демо)/.test(l.status) ? '<span class="pill">демо</span>' : /ok|200|201/.test(l.status) ? '<span class="pill ok">отправлено</span>' : `<span class="pill bad">${esc(l.status)}</span>`}</td></tr>`; }).join('')}
    </tbody></table><div style="display:flex;align-items:center;gap:10px;margin-top:8px"><span class="small muted">Нажмите на строку, чтобы увидеть точный запрос к API.</span>${!S.logAll && items.length > 12 ? '<button class="btn sm" id="logmore" style="margin-left:auto">Показать ещё</button>' : ''}</div>`;
    $('#logmore') && ($('#logmore').onclick = () => { S.logAll = true; loadCrmLog(); });
    $$('.logrow').forEach((r) => r.onclick = () => { const l = items[+r.dataset.i]; modal(`${l.target === 'amocrm' ? 'amoCRM' : 'Битрикс24'} · ${l.action}`, `<div class="small muted" style="margin-bottom:8px">${esc(l.status)}</div><pre class="payload">${esc(JSON.stringify(l.payload, null, 2))}</pre>${l.response ? `<div class="small" style="margin:10px 0 4px;font-weight:700">Ответ</div><pre class="payload">${esc(JSON.stringify(l.response, null, 2))}</pre>` : ''}`); });
  } catch (e) { fail(e); }
}

// ================================================================ СИМУЛЯТОР
const SIM_QUICK = [
  'Здравствуйте! Сколько стоит угловая кухня 3 на 2 м, фасады эмаль?', 'Да, давайте на замер', 'Меня зовут Ольга, +7 911 222-33-44',
  'ул. Мира, 5, кв 12, завтра после 18', 'Когда привезут заказ 4815?', 'Есть рассрочка?', 'Где ваш салон?',
  'Кухню привезли со сколом на фасаде, я в ярости!', 'Позовите живого менеджера', 'Раскрутка групп, пишите в лс',
];
function viewSim(page) {
  const chs = Object.keys(S.boot.channels);
  if (!S.sim) S.sim = { channel: 'telegram', ext: 'u' + Math.random().toString(36).slice(2, 8), name: 'Ольга', msgs: [], convId: null, last: null };
  const sim = S.sim;
  const col = (ch) => CH_BG[ch] || S.boot.channels[ch].color;
  page.innerHTML = `<div class="sim">
    <div class="phone"><div class="screen">
      <div class="ph-h" id="phh" style="background:${col(sim.channel)}">${chIcon(sim.channel, 34)}<div><b>${esc(S.boot.settings.company.name)}</b><small>${esc(chTitle(sim.channel))} · обычно отвечает сразу</small></div></div>
      <div class="ph-chs">${chs.map((c) => `<button data-sch="${c}" class="${c === sim.channel ? 'on' : ''}" title="${esc(chTitle(c))}">${chIcon(c, 26)}</button>`).join('')}</div>
      <div class="ph-msgs" id="phm"></div>
      <div class="ph-quick">${SIM_QUICK.map((q) => `<button data-sq="${esc(q)}">${esc(q.length > 34 ? q.slice(0, 32) + '…' : q)}</button>`).join('')}</div>
      <form class="ph-in" id="phf"><input id="phi" placeholder="Сообщение" autocomplete="off"><button style="background:${col(sim.channel)}">${ic('send', 17)}</button></form>
    </div></div>
    <div>
      <div class="brain-h"><div class="logo-mark" style="width:38px;height:38px">${ic('brain', 20)}</div><div><h2>Мозг AI в реальном времени</h2><span class="small muted">каждый шаг обработки сообщения</span></div>
        <div style="margin-left:auto;display:flex;gap:8px;flex-wrap:wrap"><button class="btn sm" id="simnew">${ic('user', 14)} Новый клиент</button><a class="btn sm" id="simopen" href="#/inbox" ${sim.convId ? '' : 'hidden'}>${ic('inbox', 14)} Открыть во входящих</a></div></div>
      <div class="hint" id="simhint">${ic('info', 18)}<div>Пишите как клиент: в разных каналах, с ошибками, с телефоном и адресом. Попробуйте сказать один телефон в Telegram и потом написать в WhatsApp: OmniDesk узнает клиента. Каналы <b>Авито</b> и <b>Почта</b> по умолчанию в режиме «Копилот».</div></div>
      <div class="card" style="margin-top:14px"><div class="card-h">Путь сообщения <span class="muted small" id="simms" style="margin-left:auto"></span></div><div class="card-b" id="simtrace">${traceHtml(['Приём', 'Клиент', 'Анализ', 'Извлечение', 'База знаний', 'Решение', 'Ответ', 'CRM'].map((s) => ({ step: s })), () => 'wait')}</div></div>
      <div class="decision" id="simdec"></div>
    </div></div>`;
  const renderMsgs = (typing) => {
    const box = $('#phm');
    box.innerHTML = (sim.msgs.length ? '' : `<div class="small muted" style="text-align:center;margin:auto">Начните диалог: напишите сообщение или выберите подсказку снизу</div>`) +
      sim.msgs.map((m) => m.me ? `<div class="ph-m me" style="background:${col(sim.channel)}">${esc(m.text)}</div>` : `<div class="ph-m them"><small>${esc(m.who)}</small>${esc(m.text)}</div>`).join('') + (typing ? '<div class="typing"><i></i><i></i><i></i></div>' : '');
    box.scrollTop = box.scrollHeight;
  };
  const loadThread = async () => {
    try {
      const { items } = await api(`/api/simulate/thread?channel=${sim.channel}&external_id=${encodeURIComponent(sim.ext)}`);
      sim.msgs = items.map((m) => ({ me: m.author === 'client', text: m.text, who: m.author === 'ai' ? S.boot.settings.company.assistant_name : (m.operator_name || 'Менеджер') }));
      renderMsgs();
    } catch (e) { fail(e); }
  };
  const send = async (text) => {
    text = text.trim(); if (!text) return;
    $('#phi').value = '';
    sim.msgs.push({ me: true, text }); renderMsgs(true);
    $('#simtrace').innerHTML = traceHtml(['Приём', 'Клиент', 'Анализ', 'Извлечение', 'База знаний', 'Решение', 'Ответ', 'CRM'].map((s) => ({ step: s })), (i) => i === 0 ? 'run' : 'wait');
    $('#simdec').innerHTML = ''; $('#simms').textContent = '';
    try {
      const r = await api('/api/simulate', { method: 'POST', body: { channel: sim.channel, external_id: sim.ext, text, name: sim.msgs.length <= 1 ? undefined : undefined, handle: sim.channel === 'whatsapp' ? undefined : '@guest_' + sim.ext } });
      sim.convId = r.conversation_id; sim.last = r;
      $('#simopen').hidden = false; $('#simopen').href = '#/inbox/' + r.conversation_id;
      await animateTrace(r.trace);
      $('#simms').textContent = `${r.total_ms} мс всего`;
      if (r.reply) sim.msgs.push({ me: false, text: r.reply, who: S.boot.settings.company.assistant_name });
      renderMsgs();
      renderDecision(r);
    } catch (e) { renderMsgs(); fail(e); }
  };
  const animateTrace = async (trace) => {
    for (let i = 0; i <= trace.length; i++) {
      if (!$('#simtrace')) return;
      $('#simtrace').innerHTML = traceHtml(trace, (j) => j < i ? 'done' : j === i ? 'run' : 'wait');
      await new Promise((ok) => setTimeout(ok, 140));
    }
  };
  $$('[data-sch]').forEach((b) => b.onclick = () => { sim.channel = b.dataset.sch; viewSim(page); });
  $$('[data-sq]').forEach((b) => b.onclick = () => send(b.dataset.sq));
  $('#phf').onsubmit = (e) => { e.preventDefault(); send($('#phi').value); };
  $('#simnew').onclick = () => { S.sim = null; viewSim(page); toast('Новый клиент', 'Пишите с чистого листа'); };
  if (sim.channel === 'whatsapp' && !sim.ext.startsWith('7')) sim.waHint = true;
  renderMsgs(); loadThread();
  if (sim.last) { $('#simtrace').innerHTML = traceHtml(sim.last.trace); renderDecision(sim.last); }
  $('#phi').focus();
}
function renderDecision(r) {
  const ACT = { reply: ['ok', 'Ответил сам'], collect: ['brand', 'Собирает данные'], handoff: ['op', 'Передал менеджеру'], close: ['', 'Закрыл диалог'], ignore: ['bad', 'Спам: не отвечает'] };
  const [cls, act] = ACT[r.decision.action] || ['', r.decision.action];
  const dealTxt = r.deal ? `${{ created: 'Создана', moved: 'Передвинута', updated: 'Обновлена', same: 'Без изменений' }[r.deal.change] || r.deal.change}: ${esc(S.boot.stages.find((s) => s.id === r.deal.stage)?.title || r.deal.stage)}` : 'Не нужна';
  $('#simdec').innerHTML = `
    <div class="card fadein"><div class="l">Решение</div><div class="v"><span class="pill ${cls}" style="font-size:13px">${act}</span></div><div class="small muted" style="margin-top:6px">${esc(r.decision.reason || '')}</div></div>
    <div class="card fadein"><div class="l">Сделка в CRM</div><div class="v">${dealTxt}</div><div class="small muted" style="margin-top:6px">${r.deal ? 'сразу видна во вкладке «Сделки»' : 'AI создаст, когда появится интерес'}</div></div>
    <div class="card fadein"><div class="l">Статус диалога</div><div class="v">${statusPill(r.status)}</div><div class="small muted" style="margin-top:6px">${r.draft ? 'Черновик ждёт менеджера во входящих' : r.status === 'operator' ? 'Менеджер получил уведомление' : 'Менеджер не нужен'}</div></div>`;
}

// ---------------------------------------------------------------- старт
async function start() {
  try {
    S.boot = await api('/api/bootstrap');
  } catch (e) { $('#app').innerHTML = `<div class="empty"><div>Сервер недоступен<br><span class="small">${esc(e.message)}</span></div></div>`; return; }
  if (S.boot.password_required && !S.token) return renderLogin();
  if (!S.token) {
    // без пароля: вход сразу под первым оператором
    try {
      const r = await fetch('/api/login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ operator: S.operator || S.boot.settings.operators[0], password: '' }) }).then((x) => x.json());
      S.token = r.token; S.operator = r.operator; localStorage.setItem('od_token', S.token); localStorage.setItem('od_operator', S.operator);
    } catch (e) { return renderLogin(); }
  }
  renderShell();
  connectStream();
  window.onhashchange = route;
  route();
  loadList();
  setInterval(() => { if (S.route[0] === 'inbox') loadList(); }, 30000);
}
start();
})();
