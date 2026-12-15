/* OmniDesk — виджет чата для сайта. Подключение: <script src="https://ваш-домен/widget.js" async></script> */
(function () {
  if (window.__omnidesk) return; window.__omnidesk = true;
  var script = document.currentScript || document.querySelector('script[src*="widget.js"]');
  var API = (script && script.src) ? script.src.replace(/\/widget\.js.*$/, '') : '';
  var COLOR = (script && script.getAttribute('data-color')) || '#5b5bf6';
  var TITLE = (script && script.getAttribute('data-title')) || 'Кухни «Дубрава»';
  var vid = localStorage.getItem('omnidesk_vid');
  if (!vid) { vid = 'v' + Math.random().toString(36).slice(2) + Date.now().toString(36); localStorage.setItem('omnidesk_vid', vid); }
  var last = 0, open = false, timer = null, assistant = 'Алиса';

  var css = '' +
    '.odw-btn{position:fixed;right:22px;bottom:22px;width:60px;height:60px;border-radius:50%;background:' + COLOR + ';box-shadow:0 10px 30px rgba(20,20,60,.35);border:0;cursor:pointer;z-index:2147483000;display:flex;align-items:center;justify-content:center;transition:transform .2s}' +
    '.odw-btn:hover{transform:scale(1.06)}.odw-btn svg{width:28px;height:28px;fill:#fff}' +
    '.odw-badge{position:absolute;top:-2px;right:-2px;background:#ef4444;color:#fff;font:700 11px/18px system-ui;min-width:18px;height:18px;border-radius:9px;text-align:center;display:none}' +
    '.odw-box{position:fixed;right:22px;bottom:94px;width:360px;max-width:calc(100vw - 24px);height:520px;max-height:calc(100vh - 120px);background:#fff;border-radius:18px;box-shadow:0 24px 60px rgba(20,20,60,.28);z-index:2147483000;display:none;flex-direction:column;overflow:hidden;font:14px/1.45 -apple-system,Segoe UI,Roboto,sans-serif;color:#111827}' +
    '.odw-box.on{display:flex;animation:odwIn .22s ease}@keyframes odwIn{from{opacity:0;transform:translateY(12px)}to{opacity:1;transform:none}}' +
    '.odw-head{background:' + COLOR + ';color:#fff;padding:14px 16px;display:flex;align-items:center;gap:10px}' +
    '.odw-ava{width:36px;height:36px;border-radius:50%;background:rgba(255,255,255,.2);display:flex;align-items:center;justify-content:center;font-weight:700}' +
    '.odw-head b{display:block;font-size:15px}.odw-head span{font-size:12px;opacity:.85}.odw-x{margin-left:auto;background:none;border:0;color:#fff;font-size:22px;cursor:pointer;opacity:.8}' +
    '.odw-list{flex:1;overflow:auto;padding:14px;background:#f6f7fb;display:flex;flex-direction:column;gap:8px}' +
    '.odw-m{max-width:82%;padding:9px 12px;border-radius:14px;white-space:pre-wrap;word-wrap:break-word}' +
    '.odw-m.in{align-self:flex-end;background:' + COLOR + ';color:#fff;border-bottom-right-radius:4px}' +
    '.odw-m.out{align-self:flex-start;background:#fff;border:1px solid #e5e7eb;border-bottom-left-radius:4px}' +
    '.odw-m small{display:block;font-size:11px;opacity:.6;margin-bottom:2px}' +
    '.odw-quick{display:flex;flex-wrap:wrap;gap:6px;padding:0 14px 10px;background:#f6f7fb}' +
    '.odw-quick button{border:1px solid #d9dbe7;background:#fff;border-radius:999px;padding:6px 10px;font-size:12.5px;cursor:pointer}' +
    '.odw-form{display:flex;gap:8px;padding:10px;border-top:1px solid #eef0f4}' +
    '.odw-form input{flex:1;border:1px solid #e5e7eb;border-radius:12px;padding:10px 12px;font:inherit;outline:none}' +
    '.odw-form input:focus{border-color:' + COLOR + '}.odw-form button{border:0;background:' + COLOR + ';color:#fff;border-radius:12px;padding:0 14px;cursor:pointer;font-weight:600}' +
    '.odw-typing{align-self:flex-start;color:#6b7280;font-size:12px;padding:2px 4px;display:none}';
  var st = document.createElement('style'); st.textContent = css; document.head.appendChild(st);

  var btn = document.createElement('button'); btn.className = 'odw-btn'; btn.setAttribute('aria-label', 'Открыть чат');
  btn.innerHTML = '<svg viewBox="0 0 24 24"><path d="M12 3C6.5 3 2 6.9 2 11.7c0 2.4 1.1 4.6 3 6.2L4.3 21l3.7-1.8c1.2.4 2.6.6 4 .6 5.5 0 10-3.9 10-8.7S17.5 3 12 3z"/></svg><span class="odw-badge">1</span>';
  var box = document.createElement('div'); box.className = 'odw-box';
  box.innerHTML = '<div class="odw-head"><div class="odw-ava">А</div><div><b>' + TITLE + '</b><span>Онлайн-консультант · отвечаем сразу</span></div><button class="odw-x" aria-label="Закрыть">×</button></div>' +
    '<div class="odw-list"><div class="odw-m out"><small>Ассистент</small>Здравствуйте! Посчитаю стоимость кухни, запишу на бесплатный замер или проверю заказ. Чем помочь?</div><div class="odw-typing">печатает…</div></div>' +
    '<div class="odw-quick"><button>Сколько стоит кухня?</button><button>Записаться на замер</button><button>Где ваш салон?</button></div>' +
    '<form class="odw-form"><input placeholder="Напишите сообщение…" maxlength="2000"><button type="submit">➤</button></form>';
  document.body.appendChild(btn); document.body.appendChild(box);
  var list = box.querySelector('.odw-list'), typing = box.querySelector('.odw-typing'), input = box.querySelector('input');
  var badge = btn.querySelector('.odw-badge');

  function add(author, text, name) {
    var d = document.createElement('div');
    d.className = 'odw-m ' + (author === 'client' ? 'in' : 'out');
    if (author !== 'client') { var s = document.createElement('small'); s.textContent = author === 'operator' ? (name || 'Менеджер') : assistant; d.appendChild(s); }
    d.appendChild(document.createTextNode(text));
    list.insertBefore(d, typing); list.scrollTop = list.scrollHeight;
  }
  function poll() {
    fetch(API + '/api/widget/history?visitor_id=' + vid + '&after=' + last).then(function (r) { return r.json(); }).then(function (d) {
      assistant = d.assistant || assistant;
      (d.items || []).forEach(function (m) {
        last = Math.max(last, m.id);
        if (m.author !== 'client') { typing.style.display = 'none'; add(m.author, m.text, m.operator_name); if (!open) { badge.style.display = 'block'; } }
      });
    }).catch(function () {});
  }
  function send(text) {
    text = (text || '').trim(); if (!text) return;
    add('client', text); input.value = ''; typing.style.display = 'block'; list.scrollTop = list.scrollHeight;
    box.querySelector('.odw-quick').style.display = 'none';
    fetch(API + '/api/widget/message', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ visitor_id: vid, text: text }) })
      .then(function (r) {
        if (r.status === 429) { typing.style.display = 'none'; add('bot', 'Вы пишете очень часто. Подождите минуту, и я отвечу.'); return; }
        setTimeout(poll, 350);
      }).catch(function () { typing.textContent = 'нет связи, попробуйте ещё раз'; });
  }
  btn.onclick = function () { open = !open; box.classList.toggle('on', open); badge.style.display = 'none'; if (open) { input.focus(); poll(); } };
  box.querySelector('.odw-x').onclick = function () { open = false; box.classList.remove('on'); };
  box.querySelector('form').onsubmit = function (e) { e.preventDefault(); send(input.value); };
  [].forEach.call(box.querySelectorAll('.odw-quick button'), function (b) { b.onclick = function () { send(b.textContent); }; });
  poll(); timer = setInterval(poll, 2500);
})();
