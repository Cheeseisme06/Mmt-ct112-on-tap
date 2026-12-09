(() => {
  'use strict';
  const KEY = 'ct112-progress-v1';
  const SLIDES_KEY = 'ct112-slides-only';
  const L = 'ABCDEF';
  const $ = (s) => document.querySelector(s);
  let DATA = null, TAGS = null, byId = {}, deckOf = {};
  let state = load();
  let slidesOnly = loadSlidesOnly();
  let curDeck = null, list = [], idx = 0, pending = [];
  const AUTO_NEXT_DELAY = 2000;
  let autoNextTimer = null;

  function clearAutoNext() {
    if (autoNextTimer !== null) {
      clearTimeout(autoNextTimer);
      autoNextTimer = null;
    }
  }
  function scheduleAutoNext() {
    clearAutoNext();
    if (idx >= list.length - 1) return;
    const deckAtSchedule = curDeck;
    const idxAtSchedule = idx;
    const qIdAtSchedule = list[idx]?.id;
    autoNextTimer = setTimeout(() => {
      autoNextTimer = null;
      if (curDeck !== deckAtSchedule || idx !== idxAtSchedule) return;
      if (list[idx]?.id !== qIdAtSchedule) return;
      const lb = $('#lightbox');
      if (lb && !lb.hidden) return;
      const sr = $('#searchResults');
      if (sr && !sr.hidden) return;
      if (idx < list.length - 1) {
        idx++;
        render();
        window.scrollTo({ top: 0 });
      }
    }, AUTO_NEXT_DELAY);
  }

  function load() {
    try { return Object.assign({ answers: {}, review: {}, wrong: {}, pos: {}, qOrder: {}, optOrder: {}, last: null, autoRemove: true }, JSON.parse(localStorage.getItem(KEY) || '{}')); }
    catch (e) { return { answers: {}, review: {}, wrong: {}, pos: {}, qOrder: {}, optOrder: {}, last: null, autoRemove: true }; }
  }
  function save() { try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) {} }
  function loadSlidesOnly() {
    try {
      const v = localStorage.getItem(SLIDES_KEY);
      if (v === null) return true;
      return v !== 'false' && v !== '0';
    } catch (e) { return true; }
  }
  function saveSlidesOnly() { try { localStorage.setItem(SLIDES_KEY, String(slidesOnly)); } catch (e) {} }
  function isInSlides(q) {
    if (!slidesOnly) return true;
    if (!q) return false;
    const id = typeof q === 'string' ? q : q.id;
    return TAGS?.byId?.[id]?.inSlides !== false;
  }
  const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

  function shuffle(arr) {
    const a = arr.slice();
    for (let i = a.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [a[i], a[j]] = [a[j], a[i]];
    }
    return a;
  }
  function getOptionOrder(q) {
    if (!q || q.type !== 'mcq' || !Array.isArray(q.options)) return [];
    const base = q.options.map((_, i) => i);
    if (q.optionsInImage) return base;
    const saved = state.optOrder && state.optOrder[q.id];
    if (Array.isArray(saved) && saved.length === base.length) return saved;
    return base;
  }
  function applyDeckOrder(id, baseList) {
    const order = state.qOrder && state.qOrder[id];
    if (!Array.isArray(order) || !order.length) return baseList;
    const map = new Map(baseList.map((q) => [q.id, q]));
    const out = [];
    order.forEach((qid) => {
      if (map.has(qid)) { out.push(map.get(qid)); map.delete(qid); }
    });
    map.forEach((q) => out.push(q));
    return out;
  }

  // Sidebar drawer (mobile)
  function setSidebarOpen(open) {
    const sb = $('#sidebar');
    const bd = $('#sidebarBackdrop');
    const btn = $('#menuBtn');
    const isOpen = Boolean(open);
    if (sb) sb.classList.toggle('open', isOpen);
    if (bd) {
      bd.classList.toggle('open', isOpen);
      bd.setAttribute('aria-hidden', String(!isOpen));
    }
    if (btn) btn.setAttribute('aria-expanded', String(isOpen));
  }
  setSidebarOpen(false);

  // Theme toggle
  function getTheme() {
    return document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light';
  }
  function syncThemeBtn() {
    const btn = $('#themeBtn');
    if (!btn) return;
    const isDark = getTheme() === 'dark';
    btn.textContent = isDark ? '☀ LIGHT' : '☾ DARK';
    btn.setAttribute('aria-label', isDark ? 'Chuyển sang giao diện sáng' : 'Chuyển sang giao diện tối');
    btn.setAttribute('title', isDark ? 'Chuyển sang giao diện sáng' : 'Chuyển sang giao diện tối');
    btn.setAttribute('aria-pressed', String(isDark));
  }
  syncThemeBtn();

  // Slides-only filter toggle
  function syncSlidesBtn() {
    const btn = $('#slidesOnlyBtn');
    if (!btn) return;
    btn.classList.toggle('active', slidesOnly);
    btn.setAttribute('aria-pressed', String(slidesOnly));
    btn.textContent = slidesOnly ? '✓ CHỈ SLIDE' : 'TẤT CẢ ĐỀ';
    btn.setAttribute(
      'title',
      slidesOnly
        ? 'Đang lọc: chỉ ôn các câu có trong Slide bài giảng (bấm để xem tất cả đề)'
        : 'Đang hiện tất cả đề kể cả ngoài Slide (bấm để lọc chỉ trong Slide)'
    );
  }
  syncSlidesBtn();

  function getDeckList(id) {
    if (!DATA) return [];
    if (id === '__wrong') {
      return Object.keys(state.wrong)
        .filter((x) => byId[x] && isInSlides(byId[x]))
        .map((x) => byId[x]);
    }
    const ex = DATA.find((x) => x.id === id);
    if (!ex) return [];
    return ex.questions.filter((q) => isInSlides(q));
  }

  function pickValidDeck(preferredId) {
    if (!DATA || !DATA.length) return null;
    if (preferredId === '__wrong') return '__wrong';
    if (preferredId && getDeckList(preferredId).length > 0) return preferredId;
    const firstNonEmpty = DATA.find((ex) => getDeckList(ex.id).length > 0);
    return firstNonEmpty ? firstNonEmpty.id : DATA[0].id;
  }

  Promise.all([
    fetch('data/exams.json').then((r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      return r.json();
    }),
    fetch('data/question-tags.json').then((r) => (r.ok ? r.json() : null)).catch(() => null),
  ]).then(([d, tags]) => {
    DATA = d.exams;
    TAGS = tags;
    DATA.forEach((ex) => ex.questions.forEach((q) => { byId[q.id] = q; deckOf[q.id] = ex; }));
    const autoRemove = $('#autoRemove');
    if (autoRemove) autoRemove.checked = state.autoRemove !== false;
    renderSidebar();
    const initialDeck = pickValidDeck(state.last);
    if (initialDeck) openDeck(initialDeck);
    window.dispatchEvent(new CustomEvent('ct112:data-ready'));
  }).catch(() => { const card = $('#card'); if (card) card.innerHTML = '<div class="empty">Không tải được data/exams.json. Hãy mở trang qua một web server (ví dụ Vercel hoặc <code>npx serve</code>).</div>'; });

  function deckProgress(ex) {
    const qs = getDeckList(ex.id);
    let done = 0, ok = 0;
    qs.forEach((q) => { const a = state.answers[q.id]; if (a) { done++; if (a.correct) ok++; } });
    return { done, ok, total: qs.length };
  }
  function renderSidebar() {
    if (!DATA) return;
    const html = DATA.map((ex) => {
      const p = deckProgress(ex);
      if (p.total === 0) return '';
      const pct = Math.round((p.done / p.total) * 100);
      const isCur = curDeck === ex.id;
      return `<button class="deck${isCur ? ' active' : ''}" data-deck="${ex.id}"${isCur ? ' aria-current="true"' : ''}>
        <span class="deck-title">${esc(ex.title)}</span><span class="badge">${p.total}</span>
        <span class="meta"><span>Đã làm ${p.done}/${p.total}</span><span>Đúng ${p.ok}</span></span>
        <span class="mini"><span style="width:${pct}%"></span></span></button>`;
    }).join('');
    const deckList = $('#deckList');
    if (deckList) deckList.innerHTML = html;
    const wrongCount = $('#wrongCount');
    if (wrongCount) wrongCount.textContent = getDeckList('__wrong').length;
    const wrongBtn = document.querySelector('[data-deck="__wrong"]');
    if (wrongBtn) {
      const isWrong = curDeck === '__wrong';
      wrongBtn.classList.toggle('active', isWrong);
      if (isWrong) wrongBtn.setAttribute('aria-current', 'true');
      else wrongBtn.removeAttribute('aria-current');
    }
  }

  function openDeck(id) {
    if (!DATA) return;
    clearAutoNext();
    if (id !== '__wrong') {
      const valid = pickValidDeck(id);
      if (!valid) return;
      id = valid;
    }
    curDeck = id; state.last = id; save();
    const resetDeck = $('#resetDeck');
    if (id === '__wrong') {
      state.review = {};
      const base = getDeckList('__wrong');
      list = applyDeckOrder('__wrong', base);
      $('#deckTitle').textContent = 'Ôn lại câu sai';
      if (resetDeck) { resetDeck.textContent = 'Làm lại lượt ôn'; resetDeck.hidden = false; }
    } else {
      const ex = DATA.find((x) => x.id === id);
      if (!ex) return;
      list = applyDeckOrder(id, getDeckList(id));
      $('#deckTitle').textContent = ex.title;
      if (resetDeck) { resetDeck.textContent = 'Làm lại đề này'; resetDeck.hidden = false; }
    }
    idx = Math.min(state.pos[id] || 0, Math.max(list.length - 1, 0));
    const sr = $('#searchResults'); if (sr) sr.hidden = true;
    const quiz = $('#quiz'); if (quiz) quiz.hidden = false;
    setSidebarOpen(false);
    renderSidebar(); render();
  }

  function render() {
    clearAutoNext();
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
    if (q.images && q.images.length) h += `<div class="q-imgs">${q.images.map((s) => `<img src="${esc(s)}" alt="Hình minh họa câu ${q.num}" loading="lazy" tabindex="0" role="button">`).join('')}</div>`;
    if (q.type === 'mcq') {
      const optOrder = getOptionOrder(q);
      h += '<div class="opts">' + optOrder.map((origIdx, pos) => {
        const o = q.options[origIdx];
        let cls = '';
        if (a) { if (q.answer.includes(origIdx)) cls = 'correct'; else if (a.sel.includes(origIdx)) cls = 'wrong'; }
        const pressed = q.multi && !a ? ' aria-pressed="false"' : '';
        return `<button class="opt ${cls}" data-i="${origIdx}" ${a ? 'disabled' : ''}${pressed}><span class="letter">${L[pos]}.</span><span>${esc(o)}</span></button>`;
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
    const optOrder = getOptionOrder(q);
    const dispLetters = q.answer
      .map((origIdx) => {
        const pos = optOrder.indexOf(origIdx);
        return pos >= 0 ? pos : origIdx;
      })
      .sort((a, b) => a - b)
      .map((pos) => L[pos])
      .join(', ');
    let h = `<div class="explain ${ok ? '' : 'bad'}"><strong>${ok ? 'Chính xác!' : 'Chưa đúng.'}</strong> Đáp án: <strong>${dispLetters}</strong>`;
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
  // inReview: ghi vào lượt ôn "Câu sai" (state.review). Mặc định theo deck đang mở;
  // phần "Thực hành nóng" (study.js) luôn truyền false vì nó đọc state.answers.
  function record(q, sel, correct, extra, inReview = curDeck === '__wrong') {
    const rec = Object.assign({ sel, correct, t: Date.now() }, extra || {});
    if (inReview) { state.review[q.id] = rec; if (correct) state.answers[q.id] = rec; } else state.answers[q.id] = rec;
    if (!correct) state.wrong[q.id] = true;
    else if (!inReview || $('#autoRemove')?.checked) delete state.wrong[q.id];
    save(); renderSidebar();
  }
  function bindCard(q) {
    document.querySelectorAll('.q-imgs img').forEach((img) => {
      img.addEventListener('click', () => openLightbox(img.src));
      img.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); openLightbox(img.src); }
      });
    });
    if (q.type === 'mcq' && !ans(q)) {
      document.querySelectorAll('.opt').forEach((b) => b.addEventListener('click', () => {
        const i = +b.dataset.i;
        if (q.multi) {
          pending = pending.includes(i) ? pending.filter((x) => x !== i) : pending.concat(i);
          const selected = b.classList.toggle('sel');
          b.setAttribute('aria-pressed', String(selected));
          return;
        }
        const ok = q.answer.length === 1 && q.answer[0] === i;
        record(q, [i], ok); render();
        if (ok) scheduleAutoNext();
      }));
      const cb = $('#checkBtn');
      if (cb) cb.addEventListener('click', () => {
        if (!pending.length) return;
        const s = pending.slice().sort((a, b) => a - b);
        const expected = q.answer.slice().sort((a, b) => a - b);
        const ok = s.length === expected.length && s.every((x, k) => x === expected[k]);
        record(q, s, ok); render();
        if (ok) scheduleAutoNext();
      });
    }
    const rv = $('#revealBtn');
    if (rv) rv.addEventListener('click', () => { (curDeck === '__wrong' ? state.review : state.answers)[q.id] = { sel: [], correct: false, self: null, t: Date.now() }; save(); render(); });
    const so = $('#selfOk'), sb = $('#selfBad');
    if (so) so.addEventListener('click', () => { record(q, [], true, { self: true }); render(); scheduleAutoNext(); });
    if (sb) sb.addEventListener('click', () => { record(q, [], false, { self: false }); render(); });
  }
  function renderNav() {
    const done = list.filter((q) => ans(q)).length;
    const progressBar = $('#progressBar');
    if (progressBar) progressBar.style.width = (list.length ? (done / list.length) * 100 : 0) + '%';
    const ok = list.filter((q) => ans(q) && ans(q).correct).length;
    const deckStats = $('#deckStats');
    if (deckStats) deckStats.textContent = `${list.length} câu · đã làm ${done} · đúng ${ok}`;
    const pos = $('#pos');
    if (pos) pos.textContent = `${idx + 1} / ${list.length}`;
    const qnav = $('#qnav');
    if (qnav) {
      qnav.innerHTML = list.map((q, i) => {
        const a = ans(q);
        const c = a ? (a.self === null ? '' : a.correct ? 'ok' : 'bad') : '';
        const isCur = i === idx;
        return `<button class="${c}${isCur ? ' cur' : ''}" data-j="${i}" aria-label="Câu ${i + 1}"${isCur ? ' aria-current="true"' : ''}>${i + 1}</button>`;
      }).join('');
      const curBtn = qnav.querySelector('button.cur');
      if (curBtn) curBtn.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    }
    const prevBtn = $('#prevBtn'), nextBtn = $('#nextBtn');
    if (prevBtn) prevBtn.disabled = idx === 0;
    if (nextBtn) nextBtn.disabled = idx >= list.length - 1;
    if (deckStats && curDeck === '__wrong' && list.length && done === list.length) deckStats.textContent += ' · Xong lượt! Bấm “Làm lại lượt ôn” để gỡ câu đúng và làm lại câu sai';
  }
  $('#qnav')?.addEventListener('click', (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    clearAutoNext();
    idx = +b.dataset.j;
    render();
    $(`#qnav button[data-j="${idx}"]`)?.focus({ preventScroll: true });
  });
  $('#prevBtn')?.addEventListener('click', () => { clearAutoNext(); if (idx > 0) { idx--; render(); window.scrollTo({ top: 0 }); } });
  $('#nextBtn')?.addEventListener('click', () => {
    clearAutoNext();
    if (idx < list.length - 1) { idx++; render(); window.scrollTo({ top: 0 }); } else render();
  });
  document.addEventListener('keydown', (e) => {
    const lb = $('#lightbox');
    if (e.key === 'Escape') {
      if (lb && !lb.hidden) { closeLightbox(); return; }
      if ($('#sidebar')?.classList.contains('open')) {
        setSidebarOpen(false);
        $('#menuBtn')?.focus();
      }
      return;
    }
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    const tag = e.target?.tagName;
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || e.target?.isContentEditable) return;
    if ((lb && !lb.hidden) || $('#sidebar')?.classList.contains('open') || !$('#searchResults')?.hidden) return;
    if (document.body.classList.contains('study-mode')) return;
    if (e.key === 'ArrowRight') $('#nextBtn')?.click();
    if (e.key === 'ArrowLeft') $('#prevBtn')?.click();
    const k = '1234abcd'.indexOf(e.key.toLowerCase());
    if (k >= 0) { const b = document.querySelectorAll('.opt')[k % 4]; if (b && !b.disabled) b.click(); }
  });
  document.querySelector('.sidebar')?.addEventListener('click', (e) => { const b = e.target.closest('[data-deck]'); if (b) openDeck(b.dataset.deck); });
  $('#sidebarBackdrop')?.addEventListener('click', () => {
    setSidebarOpen(false);
    $('#menuBtn')?.focus();
  });
  $('#resetDeck')?.addEventListener('click', () => {
    if (!DATA || !curDeck) return;
    clearAutoNext();
    state.qOrder = state.qOrder || {};
    state.optOrder = state.optOrder || {};
    if (curDeck === '__wrong') {
      const wrongIds = getDeckList('__wrong').map((q) => q.id);
      state.qOrder.__wrong = shuffle(wrongIds);
      wrongIds.forEach((qid) => {
        const q = byId[qid];
        if (q && q.type === 'mcq' && !q.optionsInImage && Array.isArray(q.options) && q.options.length > 1) {
          state.optOrder[q.id] = shuffle(q.options.map((_, i) => i));
        }
      });
      state.pos.__wrong = 0;
      save();
      openDeck('__wrong');
      return;
    }
    if (!confirm('Làm lại đề này? Tiến độ của đề sẽ bị xóa (danh sách câu sai vẫn giữ).')) return;
    list.forEach((q) => {
      delete state.answers[q.id];
      if (q.type === 'mcq' && !q.optionsInImage && Array.isArray(q.options) && q.options.length > 1) {
        state.optOrder[q.id] = shuffle(q.options.map((_, i) => i));
      }
    });
    state.qOrder[curDeck] = shuffle(list.map((q) => q.id));
    state.pos[curDeck] = 0;
    save();
    openDeck(curDeck);
  });
  $('#resetAll')?.addEventListener('click', () => {
    if (!DATA || !curDeck) return;
    clearAutoNext();
    if (!confirm('Xóa TOÀN BỘ tiến độ và danh sách câu sai?')) return;
    state = { answers: {}, review: {}, wrong: {}, pos: {}, qOrder: {}, optOrder: {}, last: curDeck, autoRemove: $('#autoRemove')?.checked ?? true }; save(); openDeck(curDeck);
  });
  $('#autoRemove')?.addEventListener('change', (e) => { state.autoRemove = e.target.checked; save(); });
  $('#menuBtn')?.addEventListener('click', () => setSidebarOpen(!$('#sidebar')?.classList.contains('open')));
  $('#themeBtn')?.addEventListener('click', () => {
    const t = getTheme() === 'dark' ? 'light' : 'dark';
    document.documentElement.dataset.theme = t;
    try { localStorage.setItem('ct112-theme', t); } catch (e) {}
    syncThemeBtn();
  });

  function applySlidesFilterChange() {
    syncSlidesBtn();
    if (!DATA) return;
    const sr = $('#searchResults');
    const searchActive = sr && !sr.hidden && ($('#search')?.value || '').trim().length >= 2;
    if (curDeck && curDeck !== '__wrong') {
      const valid = pickValidDeck(curDeck);
      if (valid && valid !== curDeck) {
        openDeck(valid);
      } else {
        const prevQId = list[idx]?.id;
        list = applyDeckOrder(curDeck, getDeckList(curDeck));
        const keepIdx = prevQId ? list.findIndex((q) => q.id === prevQId) : -1;
        idx = keepIdx >= 0 ? keepIdx : Math.min(idx, Math.max(list.length - 1, 0));
        renderSidebar();
        render();
      }
    } else if (curDeck === '__wrong') {
      const prevQId = list[idx]?.id;
      list = applyDeckOrder('__wrong', getDeckList('__wrong'));
      const keepIdx = prevQId ? list.findIndex((q) => q.id === prevQId) : -1;
      idx = keepIdx >= 0 ? keepIdx : Math.min(idx, Math.max(list.length - 1, 0));
      renderSidebar();
      render();
    } else {
      renderSidebar();
    }
    if (searchActive) doSearch();
  }

  $('#slidesOnlyBtn')?.addEventListener('click', () => {
    slidesOnly = !slidesOnly;
    saveSlidesOnly();
    applySlidesFilterChange();
    window.dispatchEvent(new CustomEvent('ct112:slides-filter-change', { detail: { slidesOnly } }));
  });

  // Search
  const strip = (s) => String(s || '').normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/đ/g, 'd').replace(/Đ/g, 'D').toLowerCase();
  let st;
  $('#search')?.addEventListener('input', () => { clearTimeout(st); st = setTimeout(doSearch, 180); });
  $('#searchScope')?.addEventListener('change', doSearch);
  function doSearch() {
    if (!DATA) return;
    const raw = ($('#search')?.value || '').trim();
    const box = $('#searchResults');
    if (!box) return;
    if (raw.length < 2) { box.hidden = true; const quiz = $('#quiz'); if (quiz) quiz.hidden = false; return; }
    const terms = strip(raw).split(/\s+/);
    const pool = $('#searchScope')?.value === 'current' && curDeck !== '__wrong' ? DATA.filter((x) => x.id === curDeck) : DATA;
    const hits = [];
    pool.forEach((ex) => ex.questions.forEach((q, i) => {
      if (!isInSlides(q)) return;
      const hay = strip(q.question + ' ' + (q.options || []).join(' ') + ' ' + (q.answerText || ''));
      if (terms.every((t) => hay.includes(t))) hits.push({ ex, q, i });
    }));
    const hl = (s) => { let r = esc(s); terms.forEach((t) => { if (t.length > 1) { const re = new RegExp('(' + [...t].map((c) => c.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '[\\u0300-\\u036f]*').join('') + ')', 'gi'); r = r.normalize('NFD').replace(re, '<mark>$1</mark>').normalize('NFC'); } }); return r; };
    box.innerHTML = `<p class="muted">${hits.length} kết quả cho “${esc(raw)}”${hits.length > 200 ? ' (hiển thị 200 đầu tiên)' : ''}</p>` +
      hits.slice(0, 200).map((h) => {
        const ans = h.q.type === 'mcq' ? h.q.answer.map((k) => L[k] + '. ' + h.q.options[k]).join(' | ') : h.q.answerText;
        return `<div class="hit" data-deck="${h.ex.id}" data-i="${h.i}" data-qid="${esc(h.q.id)}" tabindex="0" role="button"><div class="muted">${esc(h.ex.title)} · Câu ${h.q.num}</div><div>${hl(h.q.question.slice(0, 260))}</div><div class="muted">Đáp án: ${hl((ans || '').slice(0, 200))}</div></div>`;
      }).join('');
    clearAutoNext();
    box.hidden = false; const quiz = $('#quiz'); if (quiz) quiz.hidden = true;
  }
  function openSearchHit(h) {
    if (!h) return;
    const deckId = h.dataset.deck;
    const ex = DATA.find((x) => x.id === deckId);
    let targetIdx = +h.dataset.i;
    if (ex && h.dataset.qid) {
      const ordered = applyDeckOrder(deckId, getDeckList(deckId));
      const found = ordered.findIndex((q) => q.id === h.dataset.qid);
      if (found >= 0) targetIdx = found;
    }
    state.pos[deckId] = targetIdx;
    const search = $('#search'); if (search) search.value = '';
    openDeck(deckId);
  }
  $('#searchResults')?.addEventListener('click', (e) => openSearchHit(e.target.closest('.hit')));
  $('#searchResults')?.addEventListener('keydown', (e) => {
    if (e.key !== 'Enter' && e.key !== ' ') return;
    const h = e.target.closest('.hit');
    if (!h) return;
    e.preventDefault();
    openSearchHit(h);
  });

  // Lightbox
  let zoom = 1, lastFocus = null;
  function openLightbox(src) {
    const lb = $('#lightbox'), img = $('#lbImg');
    if (!lb || !img) return;
    clearAutoNext();
    lastFocus = document.activeElement;
    img.src = src; zoom = 1; applyZoom(); lb.hidden = false;
    $('#lbClose')?.focus();
  }
  function closeLightbox() {
    const lb = $('#lightbox');
    if (!lb || lb.hidden) return;
    lb.hidden = true;
    if (lastFocus && lastFocus.isConnected && typeof lastFocus.focus === 'function') lastFocus.focus();
    lastFocus = null;
  }
  function applyZoom() {
    const img = $('#lbImg'), zr = $('#zoomReset');
    if (img) img.style.width = img.naturalWidth ? img.naturalWidth * zoom + 'px' : '';
    if (zr) zr.textContent = Math.round(zoom * 100) + '%';
  }
  $('#lbImg')?.addEventListener('load', () => {
    const img = $('#lbImg');
    if (!img || !img.naturalWidth) return;
    const w = Math.min(window.innerWidth - 40, img.naturalWidth * 1.5);
    zoom = w / img.naturalWidth;
    applyZoom();
  });
  $('#zoomIn')?.addEventListener('click', () => { zoom = Math.min(zoom * 1.25, 6); applyZoom(); });
  $('#zoomOut')?.addEventListener('click', () => { zoom = Math.max(zoom / 1.25, 0.2); applyZoom(); });
  $('#zoomReset')?.addEventListener('click', () => { zoom = 1; applyZoom(); });
  $('#lbClose')?.addEventListener('click', closeLightbox);
  $('#lightbox')?.addEventListener('click', (e) => { if (e.target.id === 'lightbox' || e.target.id === 'lbStage') closeLightbox(); });

  window.CT112 = {
    getData: () => DATA,
    getTags: () => TAGS,
    getState: () => state,
    saveState: save,
    record,
    renderDecks: renderSidebar,
    render,
    openLightbox,
    AUTO_NEXT_DELAY,
    esc,
    getDeckOf: (id) => deckOf[id],
    isSlidesOnly: () => slidesOnly,
    isInSlides,
  };
})();
