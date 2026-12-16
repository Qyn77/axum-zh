/* axum 中文学习站 — 交互脚本（离线运行，无外部依赖） */
(function () {
  'use strict';

  var root = document.documentElement;

  /* ---------- 主题切换 ---------- */
  function currentTheme() {
    if (root.dataset.theme) return root.dataset.theme;
    return window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
  }
  var themeBtn = document.getElementById('themeBtn');
  if (themeBtn) {
    themeBtn.addEventListener('click', function () {
      var next = currentTheme() === 'dark' ? 'light' : 'dark';
      root.dataset.theme = next;
      try { localStorage.setItem('axum-zh-theme', next); } catch (e) {}
    });
  }

  /* ---------- 移动端侧边栏 ---------- */
  var sidebar = document.getElementById('sidebar');
  var overlay = document.getElementById('overlay');
  var menuBtn = document.getElementById('menuBtn');
  function setNav(open) {
    if (!sidebar) return;
    sidebar.classList.toggle('open', open);
    if (overlay) overlay.classList.toggle('show', open);
    document.body.classList.toggle('nav-open', open);
    if (menuBtn) menuBtn.setAttribute('aria-expanded', String(open));
  }
  if (menuBtn) menuBtn.addEventListener('click', function () { setNav(!sidebar.classList.contains('open')); });
  if (overlay) overlay.addEventListener('click', function () { setNav(false); });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') setNav(false); });
  if (sidebar) {
    sidebar.addEventListener('click', function (e) {
      var a = e.target.closest && e.target.closest('a');
      if (a && !a.closest('.search-results')) setNav(false);
    });
  }

  /* ---------- 复制代码 ---------- */
  document.querySelectorAll('.copy-btn').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var fig = btn.closest('.code');
      var code = fig ? fig.querySelector('code') : null;
      if (!code) return;
      var text = code.innerText;
      function done() {
        btn.textContent = '已复制';
        btn.classList.add('done');
        setTimeout(function () { btn.textContent = '复制'; btn.classList.remove('done'); }, 1400);
      }
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(done, function () { fallbackCopy(text); done(); });
      } else {
        fallbackCopy(text);
        done();
      }
    });
  });
  function fallbackCopy(text) {
    var ta = document.createElement('textarea');
    ta.value = text;
    ta.setAttribute('readonly', '');
    ta.style.position = 'fixed';
    ta.style.top = '-1000px';
    document.body.appendChild(ta);
    ta.select();
    try { document.execCommand('copy'); } catch (e) {}
    document.body.removeChild(ta);
  }

  /* ---------- Rust 语法高亮 ---------- */
  var KEYWORDS = new Set([
    'as', 'async', 'await', 'break', 'const', 'continue', 'crate', 'dyn', 'else', 'enum',
    'extern', 'false', 'fn', 'for', 'if', 'impl', 'in', 'let', 'loop', 'match', 'mod',
    'move', 'mut', 'pub', 'ref', 'return', 'self', 'Self', 'static', 'struct', 'super',
    'trait', 'true', 'type', 'unsafe', 'use', 'where', 'while', 'macro_rules', 'union', 'yield'
  ]);

  function escHtml(s) {
    return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  }

  function highlightRust(src) {
    var out = [];
    var i = 0;
    var n = src.length;
    while (i < n) {
      var c = src[i];

      if (c === '/' && src[i + 1] === '/') {
        var j = src.indexOf('\n', i);
        if (j === -1) j = n;
        out.push('<span class="tok-com">' + escHtml(src.slice(i, j)) + '</span>');
        i = j;
        continue;
      }
      if (c === '/' && src[i + 1] === '*') {
        var k = src.indexOf('*/', i + 2);
        k = k === -1 ? n : k + 2;
        out.push('<span class="tok-com">' + escHtml(src.slice(i, k)) + '</span>');
        i = k;
        continue;
      }
      if (c === 'r' && (src[i + 1] === '"' || src[i + 1] === '#')) {
        var p = i + 1;
        var hashes = 0;
        while (src[p] === '#') { hashes++; p++; }
        if (src[p] === '"') {
          var close = '"' + '#'.repeat(hashes);
          var q = src.indexOf(close, p + 1);
          q = q === -1 ? n : q + close.length;
          out.push('<span class="tok-str">' + escHtml(src.slice(i, q)) + '</span>');
          i = q;
          continue;
        }
      }
      if (c === '"') {
        var s = i + 1;
        while (s < n && src[s] !== '"') {
          if (src[s] === '\\') s++;
          s++;
        }
        s = Math.min(n, s + 1);
        out.push('<span class="tok-str">' + escHtml(src.slice(i, s)) + '</span>');
        i = s;
        continue;
      }
      if (c === "'") {
        var cm = /^'(\\.|[^'\\])'/.exec(src.slice(i));
        if (cm) {
          out.push('<span class="tok-str">' + escHtml(cm[0]) + '</span>');
          i += cm[0].length;
          continue;
        }
        var lm = /^'[A-Za-z_][A-Za-z0-9_]*/.exec(src.slice(i));
        if (lm) {
          out.push('<span class="tok-life">' + escHtml(lm[0]) + '</span>');
          i += lm[0].length;
          continue;
        }
      }
      if (c >= '0' && c <= '9') {
        var nm = /^[0-9][0-9_]*(?:\.[0-9_]+)?(?:[a-zA-Z_][a-zA-Z0-9_]*)?/.exec(src.slice(i));
        out.push('<span class="tok-num">' + escHtml(nm[0]) + '</span>');
        i += nm[0].length;
        continue;
      }
      if (/[A-Za-z_]/.test(c)) {
        var t = i + 1;
        while (t < n && /[A-Za-z0-9_]/.test(src[t])) t++;
        var word = src.slice(i, t);
        if (src[t] === '!') {
          out.push('<span class="tok-mac">' + escHtml(word) + '</span>');
          i = t;
          continue;
        }
        var cls = null;
        if (KEYWORDS.has(word)) cls = 'tok-kw';
        else if (/^[A-Z][A-Za-z0-9_]*$/.test(word)) cls = 'tok-type';
        else {
          var u = t;
          while (src[u] === ' ') u++;
          if (src[u] === '(') cls = 'tok-fn';
        }
        out.push(cls ? '<span class="' + cls + '">' + escHtml(word) + '</span>' : escHtml(word));
        i = t;
        continue;
      }
      out.push(escHtml(c));
      i++;
    }
    return out.join('');
  }

  document.querySelectorAll('.code code.language-rust').forEach(function (el) {
    try { el.innerHTML = highlightRust(el.textContent); } catch (e) {}
  });

  /* ---------- 本页目录 & 滚动高亮 ---------- */
  var tocNav = document.getElementById('toc');
  var headings = Array.prototype.slice.call(document.querySelectorAll('.prose h2, .prose h3'));
  var tocLinks = [];

  function headingText(h) {
    var t = h.querySelector('.h-text');
    return (t ? t.textContent : h.textContent).trim();
  }

  if (tocNav) {
    if (!headings.length) {
      var tocAside = tocNav.closest('.toc');
      if (tocAside) tocAside.style.display = 'none';
    } else {
      tocNav.innerHTML = headings.map(function (h) {
        var lvl = h.tagName.toLowerCase();
        return '<a class="toc-link toc-' + lvl + '" href="#' + h.id + '">' + escHtml(headingText(h)) + '</a>';
      }).join('');
      tocLinks = Array.prototype.slice.call(tocNav.querySelectorAll('.toc-link'));
    }
  }

  var progress = document.getElementById('progress');
  var ticking = false;
  function onScroll() {
    if (ticking) return;
    ticking = true;
    window.requestAnimationFrame(function () {
      var doc = document.documentElement;
      var max = doc.scrollHeight - window.innerHeight;
      var ratio = max > 0 ? Math.min(1, window.scrollY / max) : 0;
      if (progress) progress.style.width = (ratio * 100).toFixed(2) + '%';

      if (tocLinks.length) {
        var activeId = null;
        for (var i = 0; i < headings.length; i++) {
          if (headings[i].getBoundingClientRect().top <= 120) activeId = headings[i].id;
          else break;
        }
        if (!activeId && headings.length) activeId = headings[0].id;
        tocLinks.forEach(function (a) {
          a.classList.toggle('active', a.getAttribute('href') === '#' + activeId);
        });
      }
      ticking = false;
    });
  }
  window.addEventListener('scroll', onScroll, { passive: true });
  window.addEventListener('resize', onScroll);
  onScroll();

  /* ---------- 站内搜索 ---------- */
  var input = document.getElementById('searchInput');
  var box = document.getElementById('searchResults');
  var wrap = document.getElementById('searchWrap');
  var data = window.AXUM_SEARCH_INDEX || [];

  function escapeReg(s) { return s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }

  function markTerms(text, terms) {
    var safe = escHtml(text);
    terms.forEach(function (t) {
      if (!t) return;
      try {
        safe = safe.replace(new RegExp('(' + escapeReg(escHtml(t)) + ')', 'gi'), '<mark>$1</mark>');
      } catch (e) {}
    });
    return safe;
  }

  function snippetFor(text, terms) {
    var lower = text.toLowerCase();
    var pos = -1;
    for (var i = 0; i < terms.length; i++) {
      var p = lower.indexOf(terms[i]);
      if (p !== -1 && (pos === -1 || p < pos)) pos = p;
    }
    if (pos === -1) return markTerms(text.slice(0, 110) + (text.length > 110 ? '…' : ''), terms);
    var start = Math.max(0, pos - 38);
    var end = Math.min(text.length, pos + 96);
    return (start > 0 ? '…' : '') + markTerms(text.slice(start, end), terms) + (end < text.length ? '…' : '');
  }

  function runSearch(q) {
    if (!box) return;
    var terms = q.trim().toLowerCase().split(/\s+/).filter(Boolean);
    if (!terms.length) {
      box.hidden = true;
      box.innerHTML = '';
      return;
    }
    var hits = [];
    for (var i = 0; i < data.length; i++) {
      var sec = data[i];
      var hay = (sec.h + ' ' + sec.text + ' ' + sec.pageTitle).toLowerCase();
      var ok = true;
      for (var t = 0; t < terms.length; t++) {
        if (hay.indexOf(terms[t]) === -1) { ok = false; break; }
      }
      if (!ok) continue;
      var score = 0;
      for (var u = 0; u < terms.length; u++) {
        if (sec.h.toLowerCase().indexOf(terms[u]) !== -1) score += 8;
        var count = hay.split(terms[u]).length - 1;
        score += Math.min(4, count);
      }
      hits.push({ sec: sec, score: score });
    }
    hits.sort(function (a, b) { return b.score - a.score; });
    var top = hits.slice(0, 8);
    if (!top.length) {
      box.innerHTML = '<div class="sr-empty">没有找到相关内容，换个关键词试试。</div>';
      box.hidden = false;
      return;
    }
    box.innerHTML = top.map(function (item) {
      var sec = item.sec;
      return '<a class="sr-item" href="' + sec.page + '#' + sec.id + '">' +
        '<div class="sr-page">' + escHtml(sec.pageTitle) + '</div>' +
        '<div class="sr-title">' + markTerms(sec.h, terms) + '</div>' +
        '<div class="sr-snippet">' + snippetFor(sec.text, terms) + '</div></a>';
    }).join('');
    box.hidden = false;
  }

  if (input && box) {
    var timer = null;
    input.addEventListener('input', function () {
      clearTimeout(timer);
      timer = setTimeout(function () { runSearch(input.value); }, 90);
    });
    input.addEventListener('focus', function () {
      if (input.value.trim()) runSearch(input.value);
    });
    input.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') {
        box.hidden = true;
        input.blur();
      }
    });
    document.addEventListener('click', function (e) {
      if (wrap && !wrap.contains(e.target)) box.hidden = true;
    });
    document.addEventListener('keydown', function (e) {
      var tag = (e.target && e.target.tagName || '').toLowerCase();
      if (tag === 'input' || tag === 'textarea' || (e.target && e.target.isContentEditable)) return;
      if (e.key === '/') {
        e.preventDefault();
        if (window.innerWidth <= 960) setNav(true);
        input.focus();
        input.select();
      }
    });
  }
})();
