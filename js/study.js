(() => {
  'use strict';

  const L = 'ABCDEF';
  const $ = (s) => document.querySelector(s);
  const OUTSIDE_SLIDE_TOPICS = {
    theory: new Set(['ch9']),
    calc: new Set(['c19']),
  };
  const DECK_SHORT_BY_ID = {
    De01: 'Đề 01',
    'De01-ver2': 'Đề 01 (ver2)',
    De02: 'Đề 02',
    De03: 'Đề 03',
    De04: 'Đề 04',
    De05: 'Đề 05',
    De06: 'Đề 06',
    de07: 'Đề 07',
    de08: 'Đề 08',
    De09: 'Đề 09',
    de10: 'Đề 10',
    ThapCam: 'Thập cẩm',
    'CT112-HTML': 'CT112-HTML',
    'CT112-HTML-P1': 'CT112-HTML P1',
    'CT112-HTML-P2': 'CT112-HTML P2',
  };

  const state = {
    mode: 'quiz', // 'quiz' | 'theory' | 'calc'
    loaded: false,
    loadingPromise: null,
    loadError: null,
    docs: { theory: null, calc: null },
    tagsById: {},
    topicByMode: { theory: null, calc: null },
    showAllByMode: { theory: false, calc: false },
    idxByKey: {},
    list: [],
    idx: 0,
    pending: [],
    practiceCollapsed: false,
    mobileTab: 'doc',
    pdfFlipped: false,
    pdfLoadedUrl: '',
  };

  let autoNextTimer = null;

  function api() {
    return window.CT112 || null;
  }

  function isSlidesOnly() {
    const a = api();
    return Boolean(a && typeof a.isSlidesOnly === 'function' && a.isSlidesOnly());
  }

  function isQuestionInSlides(q) {
    const a = api();
    if (a && typeof a.isInSlides === 'function') return a.isInSlides(q);
    return true;
  }

  function getVisibleTopics(doc, mode = state.mode) {
    const topics = Array.isArray(doc?.topics) ? doc.topics : [];
    if (!isSlidesOnly()) return topics;
    const hidden = OUTSIDE_SLIDE_TOPICS[mode];
    if (!hidden) return topics;
    return topics.filter((t) => !hidden.has(t.id));
  }

  function esc(s) {
    const a = api();
    if (a && typeof a.esc === 'function') return a.esc(s);
    return String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  }

  function getDeckShort(ex) {
    if (!ex) return '';
    if (ex.short) return ex.short;
    if (ex.id && DECK_SHORT_BY_ID[ex.id]) return DECK_SHORT_BY_ID[ex.id];
    const title = String(ex.title || '').trim();
    return title.replace(/\s*[–—-]\s+.*$/, '').replace(/\s*\([^)]*\)\s*$/, '').trim() || title;
  }

  function getExams() {
    const a = api();
    const raw = a && typeof a.getData === 'function' ? a.getData() : null;
    if (Array.isArray(raw)) return raw;
    if (raw && Array.isArray(raw.exams)) return raw.exams;
    return [];
  }

  function getProgressState() {
    const a = api();
    return a && typeof a.getState === 'function' ? a.getState() : { answers: {}, wrong: {}, optOrder: {} };
  }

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
    const st = getProgressState();
    const saved = st.optOrder && st.optOrder[q.id];
    if (Array.isArray(saved) && saved.length === base.length) return saved;
    return base;
  }

  function getAutoNextDelay() {
    const a = api();
    return a && typeof a.AUTO_NEXT_DELAY === 'number' ? a.AUTO_NEXT_DELAY : 2000;
  }

  function clearAutoNext() {
    if (autoNextTimer !== null) {
      clearTimeout(autoNextTimer);
      autoNextTimer = null;
    }
  }

  function scheduleAutoNext() {
    clearAutoNext();
    if (state.mode === 'quiz') return;
    if (state.idx >= state.list.length - 1) return;
    const modeAtSchedule = state.mode;
    const topicAtSchedule = state.topicByMode[modeAtSchedule];
    const idxAtSchedule = state.idx;
    const qIdAtSchedule = state.list[state.idx]?.id;
    autoNextTimer = setTimeout(() => {
      autoNextTimer = null;
      if (state.mode !== modeAtSchedule) return;
      if (state.topicByMode[modeAtSchedule] !== topicAtSchedule) return;
      if (state.idx !== idxAtSchedule) return;
      if (state.list[state.idx]?.id !== qIdAtSchedule) return;
      const lb = $('#lightbox');
      if (lb && !lb.hidden) return;
      if (state.idx < state.list.length - 1) {
        state.idx++;
        saveIdx();
        renderPractice();
      }
    }, getAutoNextDelay());
  }

  function currentListKey() {
    const topicId = state.topicByMode[state.mode] || '';
    const allFlag = state.showAllByMode[state.mode] ? 'all' : 'topic';
    return `${state.mode}:${topicId}:${allFlag}`;
  }

  function saveIdx() {
    state.idxByKey[currentListKey()] = state.idx;
  }

  function fetchStudyData() {
    if (state.loaded) return Promise.resolve();
    if (state.loadingPromise) return state.loadingPromise;
    state.loadError = null;
    const existingTags = api()?.getTags?.();
    const tagsPromise = existingTags
      ? Promise.resolve(existingTags)
      : fetch('data/question-tags.json').then((r) => {
          if (!r.ok) throw new Error(`HTTP ${r.status} (question-tags.json)`);
          return r.json();
        });
    state.loadingPromise = Promise.all([
      fetch('data/study-theory.json').then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status} (study-theory.json)`);
        return r.json();
      }),
      fetch('data/study-calc.json').then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status} (study-calc.json)`);
        return r.json();
      }),
      tagsPromise,
    ])
      .then(([theory, calc, tags]) => {
        state.docs.theory = theory;
        state.docs.calc = calc;
        state.tagsById = (tags && tags.byId) || {};
        const theoryTopics = getVisibleTopics(theory, 'theory');
        const calcTopics = getVisibleTopics(calc, 'calc');
        if (!state.topicByMode.theory && theoryTopics.length) {
          state.topicByMode.theory = theoryTopics[0].id;
        }
        if (!state.topicByMode.calc && calcTopics.length) {
          state.topicByMode.calc = calcTopics[0].id;
        }
        state.loaded = true;
        state.loadingPromise = null;
      })
      .catch((err) => {
        state.loadError = err?.message || 'Không thể tải dữ liệu học tập.';
        state.loadingPromise = null;
        throw err;
      });
    return state.loadingPromise;
  }

  function parseHashMode() {
    const h = (location.hash || '').replace(/^#/, '').trim().toLowerCase();
    if (h === 'theory' || h === 'calc' || h === 'quiz') return h;
    return 'quiz';
  }

  function syncNavButtons() {
    document.querySelectorAll('#floatingNav .fnav-btn').forEach((btn) => {
      const isActive = btn.dataset.mode === state.mode;
      btn.classList.toggle('active', isActive);
      btn.setAttribute('aria-pressed', String(isActive));
    });
  }

  function syncMobileTabs() {
    const split = $('#studySplit');
    if (split) {
      split.classList.toggle('mobile-show-practice', state.mobileTab === 'practice');
    }
    document.querySelectorAll('.study-mobile-tabs [data-study-tab]').forEach((btn) => {
      const isActive = btn.dataset.studyTab === state.mobileTab;
      btn.classList.toggle('active', isActive);
      btn.setAttribute('aria-pressed', String(isActive));
    });
  }

  function syncPracticeCollapsed() {
    const split = $('#studySplit');
    const btn = $('#togglePracticeBtn');
    if (split) split.classList.toggle('practice-collapsed', state.practiceCollapsed);
    if (btn) {
      btn.setAttribute('aria-expanded', String(!state.practiceCollapsed));
      btn.textContent = state.practiceCollapsed ? 'Hiện luyện nóng' : 'Ẩn luyện nóng';
    }
  }

  function setMode(mode, opts = {}) {
    const nextMode = mode === 'theory' || mode === 'calc' ? mode : 'quiz';
    const prevMode = state.mode;
    clearAutoNext();
    state.mode = nextMode;
    resetPdfFlip();

    const isStudy = nextMode !== 'quiz';
    document.body.classList.toggle('study-mode', isStudy);
    const studyView = $('#studyView');
    if (studyView) studyView.hidden = !isStudy;

    syncNavButtons();

    if (!opts.fromHash) {
      const targetHash = `#${nextMode}`;
      if (location.hash !== targetHash) {
        try {
          history.replaceState(null, '', targetHash);
        } catch (e) {
          location.hash = targetHash;
        }
      }
    }

    if (!isStudy) {
      if (prevMode !== 'quiz') {
        const a = api();
        if (a) {
          if (typeof a.renderDecks === 'function') a.renderDecks();
          if (typeof a.render === 'function') a.render();
        }
      }
      return;
    }

    syncMobileTabs();
    syncPracticeCollapsed();

    if (state.loaded) {
      renderStudyView();
      return;
    }

    renderLoadingState();
    fetchStudyData()
      .then(() => {
        if (state.mode !== 'quiz') renderStudyView();
      })
      .catch(() => {
        if (state.mode !== 'quiz') renderErrorState();
      });
  }

  function renderLoadingState() {
    const title = $('#studyTitle');
    const content = $('#studyContent');
    const toc = $('#studyToc');
    const card = $('#studyCard');
    const qnav = $('#studyQnav');
    if (title) title.textContent = state.mode === 'theory' ? 'Lý Thuyết' : 'Tính Toán';
    if (toc) toc.innerHTML = '';
    if (content) content.innerHTML = '<div class="empty">Đang tải nội dung ôn tập…</div>';
    if (qnav) qnav.innerHTML = '';
    if (card) card.innerHTML = '<div class="empty">Đang tải câu hỏi luyện nóng…</div>';
  }

  function renderErrorState() {
    const content = $('#studyContent');
    const card = $('#studyCard');
    const msg = esc(state.loadError || 'Không tải được dữ liệu.');
    if (content) {
      content.innerHTML = `<div class="empty">Lỗi tải tài liệu: ${msg} <div style="margin-top:12px"><button id="studyRetryBtn" class="primary">Thử lại</button></div></div>`;
      $('#studyRetryBtn')?.addEventListener('click', () => {
        renderLoadingState();
        fetchStudyData()
          .then(() => { if (state.mode !== 'quiz') renderStudyView(); })
          .catch(() => { if (state.mode !== 'quiz') renderErrorState(); });
      });
    }
    if (card) card.innerHTML = `<div class="empty">Không thể tải dữ liệu luyện nóng (${msg}).</div>`;
  }

  function getCurrentTopic(doc) {
    const topics = getVisibleTopics(doc);
    const curTopicId = state.topicByMode[state.mode];
    return topics.find((t) => t.id === curTopicId) || topics[0] || null;
  }

  function buildPdfUrl(doc, topic) {
    if (!doc || !doc.pdf) return '';
    const page = Number.isInteger(topic?.page) && topic.page > 0 ? topic.page : 1;
    return `${encodeURI(doc.pdf)}#page=${page}&view=FitH`;
  }

  function resetPdfFlip() {
    state.pdfFlipped = false;
    state.pdfLoadedUrl = '';
    const flipInner = $('#studyFlipInner');
    if (flipInner) flipInner.classList.remove('is-flipped');
    const host = $('#studyPdfHost');
    if (host) host.innerHTML = '';
    const pdfLink = $('#studyPdfLink');
    if (pdfLink) {
      pdfLink.setAttribute('aria-pressed', 'false');
      pdfLink.textContent = 'Mở PDF gốc ↻';
    }
  }

  function syncPdfViewer() {
    const doc = state.docs[state.mode];
    const topic = getCurrentTopic(doc);
    const url = buildPdfUrl(doc, topic);
    const page = Number.isInteger(topic?.page) && topic.page > 0 ? topic.page : 1;
    const topicLabel = topic ? (topic.short || topic.title || '') : '';
    const badgeText = topicLabel ? `Trang ${page} · ${topicLabel}` : `Trang ${page}`;

    const pdfLink = $('#studyPdfLink');
    if (pdfLink) {
      if (url) {
        pdfLink.href = url;
        pdfLink.hidden = false;
        pdfLink.setAttribute('aria-pressed', String(state.pdfFlipped));
        pdfLink.textContent = state.pdfFlipped ? '← Lật lại bài học' : 'Mở PDF gốc ↻';
      } else {
        pdfLink.hidden = true;
      }
    }

    const flipInner = $('#studyFlipInner');
    if (flipInner) {
      flipInner.classList.toggle('is-flipped', state.pdfFlipped && Boolean(url));
    }

    const badge = $('#studyPdfPageBadge');
    if (badge) badge.textContent = badgeText;

    const openTab = $('#studyPdfOpenTab');
    if (openTab) {
      if (url) {
        openTab.href = url;
        openTab.hidden = false;
      } else {
        openTab.hidden = true;
      }
    }

    const host = $('#studyPdfHost');
    if (host && state.pdfFlipped && url) {
      if (state.pdfLoadedUrl !== url || !host.querySelector('iframe.study-pdf-frame')) {
        host.innerHTML = '';
        const iframe = document.createElement('iframe');
        iframe.className = 'study-pdf-frame';
        iframe.src = url;
        iframe.title = badgeText;
        host.appendChild(iframe);
        state.pdfLoadedUrl = url;
      }
    }
  }

  function setPdfFlipped(next) {
    const doc = state.docs[state.mode];
    if (next && (!doc || !doc.pdf)) return;
    state.pdfFlipped = Boolean(next);
    syncPdfViewer();
  }

  function renderToc(topics, curTopic) {
    const tocEl = $('#studyToc');
    if (!tocEl) return;
    tocEl.innerHTML = topics
      .map((t) => {
        const isCur = curTopic && t.id === curTopic.id;
        return `<button type="button" class="toc-btn${isCur ? ' active' : ''}" data-topic="${esc(t.id)}"${isCur ? ' aria-current="true"' : ''}>${esc(t.short || t.title)}</button>`;
      })
      .join('');
  }

  function renderStudyView() {
    const doc = state.docs[state.mode];
    if (!doc) return;

    const titleEl = $('#studyTitle');
    if (titleEl) titleEl.textContent = doc.title || (state.mode === 'theory' ? 'Lý Thuyết' : 'Tính Toán');

    const topics = getVisibleTopics(doc);
    if (!state.topicByMode[state.mode] && topics.length) {
      state.topicByMode[state.mode] = topics[0].id;
    }
    const curTopicId = state.topicByMode[state.mode];
    const curTopic = topics.find((t) => t.id === curTopicId) || topics[0] || null;
    if (curTopic) state.topicByMode[state.mode] = curTopic.id;

    syncPdfViewer();
    renderToc(topics, curTopic);

    const contentEl = $('#studyContent');
    if (contentEl) {
      if (curTopic) {
        contentEl.innerHTML = curTopic.html || '<div class="empty">Chưa có nội dung cho mục này.</div>';
        contentEl.scrollTop = 0;
        contentEl.querySelectorAll('img').forEach((img) => {
          img.style.cursor = 'zoom-in';
          img.addEventListener('click', () => {
            clearAutoNext();
            api()?.openLightbox?.(img.src);
          });
        });
      } else {
        contentEl.innerHTML = '<div class="empty">Chưa có nội dung.</div>';
      }
    }

    rebuildPracticeList();
    renderPractice();
  }

  function collectCategoryQuestions(mode) {
    const exams = getExams();
    const out = [];
    exams.forEach((ex) => {
      (ex.questions || []).forEach((q) => {
        if (!isQuestionInSlides(q)) return;
        const tag = state.tagsById[q.id];
        if (!tag) return;
        if (tag.category !== mode) return;
        if (tag.dedupSkip === true) return; // loại bỏ bản trùng lặp trong luyện nóng
        out.push(q);
      });
    });
    return out;
  }

  function rebuildPracticeList() {
    const mode = state.mode;
    const allForMode = collectCategoryQuestions(mode);
    const topicId = state.topicByMode[mode];
    const topicKey = mode === 'theory' ? 'theoryTopics' : 'calcTopics';
    const topicMatches = topicId
      ? allForMode.filter((q) => {
          const arr = state.tagsById[q.id]?.[topicKey];
          return Array.isArray(arr) && arr.includes(topicId);
        })
      : [];

    const wantAll = Boolean(state.showAllByMode[mode]);
    state.list = wantAll ? allForMode : topicMatches;

    const savedIdx = state.idxByKey[currentListKey()] || 0;
    state.idx = Math.min(savedIdx, Math.max(state.list.length - 1, 0));

    const doc = state.docs[mode];
    const curTopic = doc?.topics?.find((t) => t.id === topicId);
    const titleEl = $('#studyPracticeTitle');
    if (titleEl) {
      if (wantAll) {
        titleEl.textContent = mode === 'theory' ? 'Tất cả câu Lý thuyết' : 'Tất cả câu Tính toán';
      } else {
        titleEl.textContent = curTopic ? `Luyện nóng: ${curTopic.short || curTopic.title}` : 'Luyện nóng';
      }
    }

    const allToggle = $('#studyAllToggle');
    if (allToggle) {
      allToggle.classList.toggle('active', wantAll);
      allToggle.setAttribute('aria-pressed', String(wantAll));
    }
  }

  function getAnswer(q) {
    const st = getProgressState();
    return st.answers ? st.answers[q.id] : null;
  }

  function recordAnswer(q, sel, correct, extra) {
    const a = api();
    if (a && typeof a.record === 'function') {
      // false: không ghi vào lượt ôn "Câu sai" kể cả khi deck đó đang mở,
      // nếu không câu trả lời sai sẽ không hiện ở đây (getAnswer đọc state.answers).
      a.record(q, sel, correct, extra, false);
      return;
    }
    const st = getProgressState();
    const rec = Object.assign({ sel, correct, t: Date.now() }, extra || {});
    st.answers[q.id] = rec;
    if (!correct) st.wrong[q.id] = true;
    else delete st.wrong[q.id];
    a?.saveState?.();
    a?.renderDecks?.();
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
    if (a.self == null) {
      h += '<div class="nav-row"><button id="studySelfBad">Chưa nhớ</button><button id="studySelfOk" class="primary">Mình nhớ đúng</button></div>';
    } else {
      h += `<p class="muted">Bạn tự đánh giá: ${a.correct ? 'nhớ đúng' : 'chưa nhớ'}.</p>`;
    }
    return h;
  }

  function renderPractice() {
    clearAutoNext();
    state.pending = [];

    const card = $('#studyCard');
    const qnav = $('#studyQnav');
    const pos = $('#studyPos');
    const countEl = $('#studyPracticeCount');
    const prevBtn = $('#studyPrevBtn');
    const nextBtn = $('#studyNextBtn');
    const resetBtn = $('#studyResetBtn');

    if (resetBtn) resetBtn.disabled = state.list.length === 0;

    if (!state.list.length) {
      const exams = getExams();
      if (card) {
        if (!exams.length) {
          card.innerHTML = '<div class="empty">Đang tải ngân hàng câu hỏi…</div>';
        } else if (!state.showAllByMode[state.mode]) {
          const curTopic = getCurrentTopic(state.docs[state.mode]);
          const topicLabel = curTopic ? (curTopic.short || curTopic.title || '') : '';
          const modeLabel = state.mode === 'theory' ? 'Lý Thuyết' : 'Tính Toán';
          const allCount = collectCategoryQuestions(state.mode).length;
          const msg = topicLabel
            ? `Chưa có câu hỏi riêng cho mục "${esc(topicLabel)}" trong ngân hàng đề.`
            : 'Chưa có câu hỏi luyện nóng phù hợp cho mục này.';
          const btnHtml = allCount > 0
            ? `<div style="margin-top:14px"><button type="button" class="btn primary" id="studyShowAllEmptyBtn">Làm tất cả câu ${modeLabel} (${allCount} câu)</button></div>`
            : '';
          card.innerHTML = `<div class="empty"><div>${msg}</div>${btnHtml}</div>`;
          $('#studyShowAllEmptyBtn')?.addEventListener('click', () => {
            clearAutoNext();
            state.showAllByMode[state.mode] = true;
            rebuildPracticeList();
            renderPractice();
          });
        } else {
          card.innerHTML = '<div class="empty">Chưa có câu hỏi luyện nóng phù hợp cho mục này.</div>';
        }
      }
      if (qnav) qnav.innerHTML = '';
      if (pos) pos.textContent = '';
      if (countEl) countEl.textContent = '0 câu';
      if (prevBtn) prevBtn.disabled = true;
      if (nextBtn) nextBtn.disabled = true;
      return;
    }

    const q = state.list[state.idx];
    const a = getAnswer(q);
    const ex = api()?.getDeckOf?.(q.id);

    const tags = [];
    if (ex) tags.push(`<span class="tag">${esc(ex.title)} · Câu ${q.num}</span>`);
    else tags.push(`<span class="tag">Câu ${q.num}</span>`);
    if (q.multi) tags.push('<span class="tag multi">Chọn nhiều đáp án</span>');
    if (q.type === 'open') tags.push('<span class="tag">Thẻ hỏi–đáp</span>');
    if (q.ocr) tags.push('<span class="tag">Đề gốc dạng ảnh</span>');

    const currentLabel = ex ? `${getDeckShort(ex)} · Câu ${q.num}` : `Câu ${q.num}`;
    const tagInfo = state.tagsById[q.id];
    const rawPeers = Array.isArray(tagInfo?.dupPeers) && tagInfo.dupPeers.length
      ? tagInfo.dupPeers
      : (Array.isArray(q.duplicates) ? q.duplicates : []);
    const peers = Array.from(
      new Set(
        rawPeers
          .map((p) => String(p ?? '').trim())
          .filter((p) => p && p !== currentLabel)
      )
    );
    if (peers.length > 0) {
      const fullText = `${currentLabel} ↔ ${peers.join(', ')}`;
      const shownPeers = peers.length > 3
        ? `${peers.slice(0, 3).join(', ')} +${peers.length - 3} khác`
        : peers.join(', ');
      tags.push(`<span class="tag dup" title="${esc(`Trùng: ${fullText}`)}">Trùng (${esc(`${currentLabel} ↔ ${shownPeers}`)})</span>`);
    }

    let h = `<div class="q-meta">${tags.join('')}</div>`;
    const qText = q.ocr && q.optionsInImage ? 'Đọc câu hỏi và các lựa chọn trong ảnh, rồi chọn đáp án:' : q.question;
    h += `<p class="q-text">${esc(qText)}</p>`;

    if (q.images && q.images.length) {
      h += `<div class="q-imgs">${q.images
        .map((s) => `<img src="${esc(s)}" alt="Hình minh họa câu ${q.num}" loading="lazy" tabindex="0" role="button">`)
        .join('')}</div>`;
    }

    if (q.type === 'mcq') {
      const optOrder = getOptionOrder(q);
      h +=
        '<div class="opts">' +
        optOrder
          .map((origIdx, pos) => {
            const o = q.options[origIdx];
            let cls = '';
            if (a) {
              if (q.answer.includes(origIdx)) cls = 'correct';
              else if (a.sel && a.sel.includes(origIdx)) cls = 'wrong';
            }
            const pressed = q.multi && !a ? ' aria-pressed="false"' : '';
            return `<button class="opt ${cls}" data-i="${origIdx}" ${a ? 'disabled' : ''}${pressed}><span class="letter">${L[pos]}.</span><span>${esc(o)}</span></button>`;
          })
          .join('') +
        '</div>';
      if (q.multi && !a) {
        h += '<div class="nav-row"><span class="muted">Chọn đủ các đáp án rồi bấm Kiểm tra</span><button id="studyCheckBtn" class="primary">Kiểm tra</button></div>';
      }
      if (a) h += explainBox(q, a.correct);
    } else {
      if (!a) h += '<button id="studyRevealBtn" class="primary">Xem đáp án</button>';
      else h += openAnswer(q, a);
    }

    if (card) {
      card.innerHTML = h;
      bindPracticeCard(q, card);
    }

    const done = state.list.filter((item) => getAnswer(item)).length;
    const ok = state.list.filter((item) => {
      const ans = getAnswer(item);
      return ans && ans.correct;
    }).length;
    if (countEl) countEl.textContent = `${state.list.length} câu · đã làm ${done} · đúng ${ok}`;
    if (pos) pos.textContent = `${state.idx + 1} / ${state.list.length}`;

    if (qnav) {
      qnav.innerHTML = state.list
        .map((item, i) => {
          const ans = getAnswer(item);
          const c = ans ? (ans.self === null ? '' : ans.correct ? 'ok' : 'bad') : '';
          const isCur = i === state.idx;
          return `<button class="${c}${isCur ? ' cur' : ''}" data-j="${i}" aria-label="Câu ${i + 1}"${isCur ? ' aria-current="true"' : ''}>${i + 1}</button>`;
        })
        .join('');
      const curBtn = qnav.querySelector('button.cur');
      if (curBtn) curBtn.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    }

    if (prevBtn) prevBtn.disabled = state.idx === 0;
    if (nextBtn) nextBtn.disabled = state.idx >= state.list.length - 1;
  }

  function bindPracticeCard(q, card) {
    card.querySelectorAll('.q-imgs img').forEach((img) => {
      const open = () => {
        clearAutoNext();
        api()?.openLightbox?.(img.src);
      };
      img.addEventListener('click', open);
      img.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault();
          open();
        }
      });
    });

    if (q.type === 'mcq' && !getAnswer(q)) {
      card.querySelectorAll('.opt').forEach((b) => {
        b.addEventListener('click', () => {
          const i = +b.dataset.i;
          if (q.multi) {
            state.pending = state.pending.includes(i)
              ? state.pending.filter((x) => x !== i)
              : state.pending.concat(i);
            const selected = b.classList.toggle('sel');
            b.setAttribute('aria-pressed', String(selected));
            return;
          }
          const ok = q.answer.length === 1 && q.answer[0] === i;
          recordAnswer(q, [i], ok);
          renderPractice();
          if (ok) scheduleAutoNext();
        });
      });

      const cb = $('#studyCheckBtn');
      if (cb) {
        cb.addEventListener('click', () => {
          if (!state.pending.length) return;
          const s = state.pending.slice().sort((a, b) => a - b);
          const expected = q.answer.slice().sort((a, b) => a - b);
          const ok = s.length === expected.length && s.every((x, k) => x === expected[k]);
          recordAnswer(q, s, ok);
          renderPractice();
          if (ok) scheduleAutoNext();
        });
      }
    }

    const rv = $('#studyRevealBtn');
    if (rv) {
      rv.addEventListener('click', () => {
        const st = getProgressState();
        if (!st.answers) st.answers = {};
        st.answers[q.id] = { sel: [], correct: false, self: null, t: Date.now() };
        api()?.saveState?.();
        renderPractice();
      });
    }

    const so = $('#studySelfOk');
    const sb = $('#studySelfBad');
    if (so) {
      so.addEventListener('click', () => {
        recordAnswer(q, [], true, { self: true });
        renderPractice();
        scheduleAutoNext();
      });
    }
    if (sb) {
      sb.addEventListener('click', () => {
        recordAnswer(q, [], false, { self: false });
        renderPractice();
      });
    }
  }

  // Event bindings
  $('#floatingNav')?.addEventListener('click', (e) => {
    const btn = e.target.closest('.fnav-btn[data-mode]');
    if (!btn) return;
    setMode(btn.dataset.mode);
  });

  $('#studyToc')?.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-topic]');
    if (!btn) return;
    clearAutoNext();
    state.topicByMode[state.mode] = btn.dataset.topic;
    renderStudyView();
  });

  $('#studyAllToggle')?.addEventListener('click', () => {
    clearAutoNext();
    state.showAllByMode[state.mode] = !state.showAllByMode[state.mode];
    rebuildPracticeList();
    renderPractice();
  });

  $('#studyResetBtn')?.addEventListener('click', () => {
    if (!state.list.length) return;
    clearAutoNext();
    const st = getProgressState();
    if (!st.answers) st.answers = {};
    if (!st.optOrder) st.optOrder = {};
    state.list.forEach((q) => {
      delete st.answers[q.id];
      if (q.type === 'mcq' && !q.optionsInImage && Array.isArray(q.options) && q.options.length > 1) {
        st.optOrder[q.id] = shuffle(q.options.map((_, i) => i));
      }
    });
    state.list = shuffle(state.list);
    state.idx = 0;
    saveIdx();
    api()?.saveState?.();
    api()?.renderDecks?.();
    renderPractice();
  });

  $('#togglePracticeBtn')?.addEventListener('click', () => {
    state.practiceCollapsed = !state.practiceCollapsed;
    syncPracticeCollapsed();
  });

  $('#studyPdfLink')?.addEventListener('click', (e) => {
    const doc = state.docs[state.mode];
    if (!doc || !doc.pdf) return;
    e.preventDefault();
    setPdfFlipped(!state.pdfFlipped);
  });

  $('#studyFlipBackBtn')?.addEventListener('click', () => {
    setPdfFlipped(false);
  });

  document.querySelector('.study-mobile-tabs')?.addEventListener('click', (e) => {
    const btn = e.target.closest('[data-study-tab]');
    if (!btn) return;
    state.mobileTab = btn.dataset.studyTab === 'practice' ? 'practice' : 'doc';
    syncMobileTabs();
  });

  $('#studyQnav')?.addEventListener('click', (e) => {
    const b = e.target.closest('button[data-j]');
    if (!b) return;
    clearAutoNext();
    state.idx = +b.dataset.j;
    saveIdx();
    renderPractice();
    $(`#studyQnav button[data-j="${state.idx}"]`)?.focus({ preventScroll: true });
  });

  $('#studyPrevBtn')?.addEventListener('click', () => {
    clearAutoNext();
    if (state.idx > 0) {
      state.idx--;
      saveIdx();
      renderPractice();
    }
  });

  $('#studyNextBtn')?.addEventListener('click', () => {
    clearAutoNext();
    if (state.idx < state.list.length - 1) {
      state.idx++;
      saveIdx();
      renderPractice();
    }
  });

  window.addEventListener('hashchange', () => {
    const m = parseHashMode();
    if (m !== state.mode) setMode(m, { fromHash: true });
  });

  window.addEventListener('ct112:data-ready', () => {
    const tags = api()?.getTags?.();
    if (tags && tags.byId && !Object.keys(state.tagsById).length) {
      state.tagsById = tags.byId;
    }
    if (state.mode !== 'quiz' && state.loaded) {
      renderStudyView();
    }
  });

  window.addEventListener('ct112:slides-filter-change', () => {
    clearAutoNext();
    if (state.mode !== 'quiz' && state.loaded) {
      const contentEl = $('#studyContent');
      const prevTopicId = state.topicByMode[state.mode];
      const prevScroll = contentEl ? contentEl.scrollTop : 0;
      renderStudyView();
      if (contentEl && state.topicByMode[state.mode] === prevTopicId) {
        contentEl.scrollTop = prevScroll;
      }
    }
  });

  // Initialize from URL hash
  setMode(parseHashMode(), { fromHash: true });
})();
