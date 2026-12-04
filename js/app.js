(() => {
  'use strict';
  const KEY = 'ct112-progress-v1';
  const L = 'ABCDEF';
  const $ = (s) => document.querySelector(s);
  let DATA = null, byId = {}, deckOf = {};
  let state = load();
  let curDeck = null, list = [], idx = 0, pending = [];

  function load() {
    try { return Object.assign({ answers: {}, review: {}, wrong: {}, pos: {}, last: null, autoRemove: true }, JSON.parse(localStorage.getItem(KEY) || '{}')); }
    catch (e) { return { answers: {}, wrong: {}, pos: {}, last: null, autoRemove: true }; }
  }
  function save() { try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) {} }
  const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

  fetch('data/exams.json').then((r) => r.json()).then((d) => {
    DATA = d.exams;
    DATA.forEach((ex) => ex.questions.forEach((q) => { byId[q.id] = q; deckOf[q.id] = ex; }));
    $('#autoRemove').checked = state.autoRemove !== false;
    renderSidebar();
    openDeck(state.last && (state.last === '__wrong' || DATA.find((x) => x.id === state.last)) ? state.last : DATA[0].id);
  }).catch(() => { $('#card').innerHTML = '<div class="empty">Không tải được data/exams.json. Hãy mở trang qua một web server (ví dụ Vercel hoặc <code>npx serve</code>).</div>'; });

  function deckProgress(ex) {
    let done = 0, ok = 0;
    ex.questions.forEach((q) => { const a = state.answers[q.id]; if (a) { done++; if (a.correct) ok++; } });
    return { done, ok, total: ex.questions.length };
  }
  function renderSidebar() {
    const html = DATA.map((ex) => {
      const p = deckProgress(ex), pct = Math.round((p.done / p.total) * 100);
      return `<button class="deck${curDeck === ex.id ? ' active' : ''}" data-deck="${ex.id}">
        <span class="deck-title">${esc(ex.title)}</span><span class="badge">${p.total}</span>
        <span class="meta"><span>Đã làm ${p.done}/${p.total}</span><span>Đúng ${p.ok}</span></span>
        <span class="mini"><span style="width:${pct}%"></span></span></button>`;
    }).join('');
    $('#deckList').innerHTML = html;
    $('#wrongCount').textContent = Object.keys(state.wrong).filter((id) => byId[id]).length;
    document.querySelector('[data-deck="__wrong"]').classList.toggle('active', curDeck === '__wrong');
  }

  function openDeck(id) {
    curDeck = id; state.last = id; save();
    if (id === '__wrong') {
      state.review = {};
      list = Object.keys(state.wrong).filter((x) => byId[x]).map((x) => byId[x]);
      $('#deckTitle').textContent = 'Ôn lại câu sai';
      $('#resetDeck').textContent = 'Làm lại lượt ôn'; $('#resetDeck').hidden = false;
    } else {
      list = DATA.find((x) => x.id === id).questions;
      $('#deckTitle').textContent = DATA.find((x) => x.id === id).title;
      $('#resetDeck').textContent = 'Làm lại đề này'; $('#resetDeck').hidden = false;
    }
    idx = Math.min(state.pos[id] || 0, Math.max(list.length - 1, 0));
    $('#searchResults').hidden = true; $('#quiz').hidden = false;
    $('#sidebar').classList.remove('open');
    renderSidebar(); render();
  }

  function render() {
    pending = [];
    const card = $('#card');
    if (!list.length) {
      card.innerHTML = `<div class="empty">${curDeck === '__wrong' ? 'Chưa có câu sai nào. Làm bài ở các đề, câu sai sẽ tự gom về đây.' : 'Đề này chưa có câu hỏi.'}</div>`;
      $('#qnav').innerHTML = ''; $('#pos').textContent = ''; $('#deckStats').textContent = ''; $('#progressBar').style.width = '0';
      return;
    }
    const q = list[idx];
    state.pos[curDeck] = idx; save();
    const a = ans(q);
    const ex = deckOf[q.id];
    const tags = [];
    if (curDeck === '__wrong') tags.push(`<span class="tag">${esc(ex.title)} · Câu ${q.num}</span>`);
    else tags.push(`<span class="tag">Câu ${q.num}</span>`);
    if (q.multi) tags.push('<span class="tag multi">Chọn nhiều đáp án</span>');
    if (q.type === 'open') tags.push('<span class="tag">Thẻ hỏi–đáp</span>');
    if (q.ocr) tags.push('<span class="tag">Đề gốc dạng ảnh</span>');
    if (q.duplicates && q.duplicates.length) tags.push(`<span class="tag dup" title="${esc(q.duplicates.join(', '))}">Trùng với: ${esc(q.duplicates.slice(0, 4).join(', '))}${q.duplicates.length > 4 ? ` +${q.duplicates.length - 4}` : ''}</span>`);
    let h = `<div class="q-meta">${tags.join('')}</div>`;
    const qText = q.ocr && q.optionsInImage ? 'Đọc câu hỏi và các lựa chọn trong ảnh, rồi chọn đáp án:' : q.question;
    h += `<p class="q-text">${esc(qText)}</p>`;
    if (q.images && q.images.length) h += `<div class="q-imgs">${q.images.map((s) => `<img src="${esc(s)}" alt="Hình minh họa câu ${q.num}" loading="lazy">`).join('')}</div>`;
    if (q.type === 'mcq') {
      h += '<div class="opts">' + q.options.map((o, i) => {
        let cls = '';
        if (a) { if (q.answer.includes(i)) cls = 'correct'; else if (a.sel.includes(i)) cls = 'wrong'; }
        return `<button class="opt ${cls}" data-i="${i}" ${a ? 'disabled' : ''}><span class="letter">${L[i]}.</span><span>${esc(o)}</span></button>`;
      }).join('') + '</div>';
      if (q.multi && !a) h += '<div class="nav-row"><span class="muted">Chọn đủ các đáp án rồi bấm Kiểm tra</span><button id="checkBtn" class="primary">Kiểm tra</button></div>';
      if (a) h += explainBox(q, a.correct);
    } else {
      if (!a) h += '<button id="revealBtn" class="primary">Xem đáp án</button>';
      else h += openAnswer(q, a);
    }
    card.innerHTML = h;
    bindCard(q);
    renderNav();
  }
  function explainBox(q, ok) {
    let h = `<div class="explain ${ok ? '' : 'bad'}"><strong>${ok ? 'Chính xác!' : 'Chưa đúng.'}</strong> Đáp án: <strong>${q.answer.map((i) => L[i]).join(', ')}</strong>`;
    if (q.explanation) h += `<div>${esc(q.explanation)}</div>`;
    if (q.originalAnswer) h += `<div class="fixnote">⚠ Đáp án trong tài liệu gốc là ${esc(q.originalAnswer.join(', '))} — đã được sửa lại.</div>`;
    if (q.sourceNote) h += `<details><summary>Ghi chú trong tài liệu gốc</summary>${esc(q.sourceNote)}</details>`;
    return h + '</div>';
  }
  function openAnswer(q, a) {
    let h = `<div class="answer-box">${esc(q.answerText || '(Xem hình)')}</div>`;
    if (q.explanation || q.originalAnswer) {
      h += '<div class="explain">' + (q.explanation ? esc(q.explanation) : '');
      if (q.originalAnswer) h += `<div class="fixnote">⚠ Tài liệu gốc ghi: ${esc(q.originalAnswer.join(', '))} — đã được sửa lại.</div>`;
      h += '</div>';
    }
    if (a.self == null) h += '<div class="nav-row"><button id="selfBad">Chưa nhớ</button><button id="selfOk" class="primary">Mình nhớ đúng</button></div>';
    else h += `<p class="muted">Bạn tự đánh giá: ${a.correct ? 'nhớ đúng' : 'chưa nhớ'}.</p>`;
    return h;
  }
  function ans(q) { return curDeck === '__wrong' ? state.review[q.id] : state.answers[q.id]; }
  function record(q, sel, correct, extra) {
    const rec = Object.assign({ sel, correct, t: Date.now() }, extra || {});
    if (curDeck === '__wrong') { state.review[q.id] = rec; if (correct) state.answers[q.id] = rec; } else state.answers[q.id] = rec;
    if (!correct) state.wrong[q.id] = true;
    else if (curDeck !== '__wrong' || $('#autoRemove').checked) delete state.wrong[q.id];
    save(); renderSidebar();
  }
  function bindCard(q) {
    document.querySelectorAll('.q-imgs img').forEach((img) => img.addEventListener('click', () => openLightbox(img.src)));
    if (q.type === 'mcq' && !ans(q)) {
      document.querySelectorAll('.opt').forEach((b) => b.addEventListener('click', () => {
        const i = +b.dataset.i;
        if (q.multi) { pending = pending.includes(i) ? pending.filter((x) => x !== i) : pending.concat(i); b.classList.toggle('sel'); return; }
        record(q, [i], q.answer.length === 1 && q.answer[0] === i); render();
      }));
      const cb = $('#checkBtn');
      if (cb) cb.addEventListener('click', () => {
        if (!pending.length) return;
        const s = pending.slice().sort();
        record(q, s, s.length === q.answer.length && s.every((x, k) => x === q.answer.slice().sort()[k])); render();
      });
    }
    const rv = $('#revealBtn');
    if (rv) rv.addEventListener('click', () => { (curDeck === '__wrong' ? state.review : state.answers)[q.id] = { sel: [], correct: false, self: null, t: Date.now() }; save(); render(); });
    const so = $('#selfOk'), sb = $('#selfBad');
    if (so) so.addEventListener('click', () => { record(q, [], true, { self: true }); render(); });
    if (sb) sb.addEventListener('click', () => { record(q, [], false, { self: false }); render(); });
  }
  function renderNav() {
    const done = list.filter((q) => ans(q)).length;
    $('#progressBar').style.width = (list.length ? (done / list.length) * 100 : 0) + '%';
    const ok = list.filter((q) => ans(q) && ans(q).correct).length;
    $('#deckStats').textContent = `${list.length} câu · đã làm ${done} · đúng ${ok}`;
    $('#pos').textContent = `${idx + 1} / ${list.length}`;
    $('#qnav').innerHTML = list.map((q, i) => {
      const a = ans(q);
      const c = a ? (a.self === null ? '' : a.correct ? 'ok' : 'bad') : '';
      return `<button class="${c}${i === idx ? ' cur' : ''}" data-j="${i}">${i + 1}</button>`;
    }).join('');
    $('#prevBtn').disabled = idx === 0; $('#nextBtn').disabled = idx >= list.length - 1;
    if (curDeck === '__wrong' && list.length && done === list.length) $('#deckStats').textContent += ' · Xong lượt! Bấm “Làm lại lượt ôn” để gỡ câu đúng và làm lại câu sai';
  }
  $('#qnav').addEventListener('click', (e) => { const b = e.target.closest('button'); if (b) { idx = +b.dataset.j; render(); } });
  $('#prevBtn').addEventListener('click', () => { if (idx > 0) { idx--; render(); window.scrollTo({ top: 0 }); } });
  $('#nextBtn').addEventListener('click', () => {
    if (idx < list.length - 1) { idx++; render(); window.scrollTo({ top: 0 }); } else render();
  });
  document.addEventListener('keydown', (e) => {
    if (e.target.tagName === 'INPUT' || !$('#lightbox').hidden) return;
    if (e.key === 'ArrowRight') $('#nextBtn').click();
    if (e.key === 'ArrowLeft') $('#prevBtn').click();
    const k = '1234abcd'.indexOf(e.key.toLowerCase());
    if (k >= 0) { const b = document.querySelectorAll('.opt')[k % 4]; if (b && !b.disabled) b.click(); }
  });
  document.querySelector('.sidebar').addEventListener('click', (e) => { const b = e.target.closest('[data-deck]'); if (b) openDeck(b.dataset.deck); });
  $('#resetDeck').addEventListener('click', () => {
    if (curDeck === '__wrong') { state.pos.__wrong = 0; openDeck('__wrong'); return; }
    if (!confirm('Làm lại đề này? Tiến độ của đề sẽ bị xóa (danh sách câu sai vẫn giữ).')) return;
    list.forEach((q) => delete state.answers[q.id]); state.pos[curDeck] = 0; idx = 0; save(); renderSidebar(); render();
  });
  $('#resetAll').addEventListener('click', () => {
    if (!confirm('Xóa TOÀN BỘ tiến độ và danh sách câu sai?')) return;
    state = { answers: {}, review: {}, wrong: {}, pos: {}, last: curDeck, autoRemove: $('#autoRemove').checked }; save(); openDeck(curDeck);
  });
  $('#autoRemove').addEventListener('change', (e) => { state.autoRemove = e.target.checked; save(); });
  $('#menuBtn').addEventListener('click', () => $('#sidebar').classList.toggle('open'));
  $('#themeBtn').addEventListener('click', () => {
    const t = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
    document.documentElement.dataset.theme = t; try { localStorage.setItem('ct112-theme', t); } catch (e) {}
  });

  // Search
  const strip = (s) => String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/đ/g, 'd').replace(/Đ/g, 'D').toLowerCase();
  let st;
  $('#search').addEventListener('input', () => { clearTimeout(st); st = setTimeout(doSearch, 180); });
  $('#searchScope').addEventListener('change', doSearch);
  function doSearch() {
    const raw = $('#search').value.trim();
    const box = $('#searchResults');
    if (raw.length < 2) { box.hidden = true; $('#quiz').hidden = false; return; }
    const terms = strip(raw).split(/\s+/);
    const pool = $('#searchScope').value === 'current' && curDeck !== '__wrong' ? DATA.filter((x) => x.id === curDeck) : DATA;
    const hits = [];
    pool.forEach((ex) => ex.questions.forEach((q, i) => {
      const hay = strip(q.question + ' ' + (q.options || []).join(' ') + ' ' + (q.answerText || ''));
      if (terms.every((t) => hay.includes(t))) hits.push({ ex, q, i });
    }));
    const hl = (s) => { let r = esc(s); terms.forEach((t) => { if (t.length > 1) { const re = new RegExp('(' + [...t].map((c) => c.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '[\\u0300-\\u036f]*').join('') + ')', 'gi'); r = r.normalize('NFD').replace(re, '<mark>$1</mark>').normalize('NFC'); } }); return r; };
    box.innerHTML = `<p class="muted">${hits.length} kết quả cho “${esc(raw)}”${hits.length > 200 ? ' (hiển thị 200 đầu tiên)' : ''}</p>` +
      hits.slice(0, 200).map((h) => {
        const ans = h.q.type === 'mcq' ? h.q.answer.map((k) => L[k] + '. ' + h.q.options[k]).join(' | ') : h.q.answerText;
        return `<div class="hit" data-deck="${h.ex.id}" data-i="${h.i}"><div class="muted">${esc(h.ex.title)} · Câu ${h.q.num}</div><div>${hl(h.q.question.slice(0, 260))}</div><div class="muted">Đáp án: ${hl((ans || '').slice(0, 200))}</div></div>`;
      }).join('');
    box.hidden = false; $('#quiz').hidden = true;
  }
  $('#searchResults').addEventListener('click', (e) => {
    const h = e.target.closest('.hit'); if (!h) return;
    state.pos[h.dataset.deck] = +h.dataset.i; $('#search').value = ''; openDeck(h.dataset.deck);
  });

  // Lightbox
  let zoom = 1;
  function openLightbox(src) { $('#lbImg').src = src; zoom = 1; applyZoom(); $('#lightbox').hidden = false; }
  function applyZoom() { const img = $('#lbImg'); img.style.width = img.naturalWidth ? img.naturalWidth * zoom + 'px' : ''; $('#zoomReset').textContent = Math.round(zoom * 100) + '%'; }
  $('#lbImg').addEventListener('load', () => { const w = Math.min(window.innerWidth - 40, $('#lbImg').naturalWidth * 1.5); zoom = w / $('#lbImg').naturalWidth; applyZoom(); });
  $('#zoomIn').addEventListener('click', () => { zoom = Math.min(zoom * 1.25, 6); applyZoom(); });
  $('#zoomOut').addEventListener('click', () => { zoom = Math.max(zoom / 1.25, 0.2); applyZoom(); });
  $('#zoomReset').addEventListener('click', () => { zoom = 1; applyZoom(); });
  $('#lbClose').addEventListener('click', () => { $('#lightbox').hidden = true; });
  $('#lightbox').addEventListener('click', (e) => { if (e.target.id === 'lightbox' || e.target.id === 'lbStage') $('#lightbox').hidden = true; });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') $('#lightbox').hidden = true; });
})();
