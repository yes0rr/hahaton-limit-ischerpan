/* ===== ВИЗУАЛЬНЫЙ КОНСТРУКТОР САЙТОВ NOTAMEDIA ===== */
(function () {
  "use strict";

  const TOKEN = (window.crypto && typeof window.crypto.randomUUID === "function")
    ? window.crypto.randomUUID()
    : ("bd-" + Math.random().toString(36).slice(2) + Date.now().toString(36));

  function esc(str) {
    return String(str == null ? "" : str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function rgbToHex(color) {
    if (!color) return "#0f172a";
    const s = String(color).trim();
    if (/^#[0-9a-fA-F]{6}$/.test(s)) return s.toLowerCase();
    if (/^#[0-9a-fA-F]{3}$/.test(s)) {
      return "#" + s[1] + s[1] + s[2] + s[2] + s[3] + s[3];
    }
    const m = s.match(/rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)/i);
    if (!m) return "#0f172a";
    const toHex = function (n) {
      return Math.max(0, Math.min(255, parseInt(n, 10) || 0)).toString(16).padStart(2, "0");
    };
    return "#" + toHex(m[1]) + toHex(m[2]) + toHex(m[3]);
  }

  const PLACEHOLDER_SVG =
    "data:image/svg+xml,%3Csvg xmlns=%27http://www.w3.org/2000/svg%27 width=%27460%27 height=%27145%27 viewBox=%270 0 460 145%27%3E%3Crect width=%27460%27 height=%27145%27 fill=%27%23e2e8f0%27/%3E%3Ctext x=%2750%25%27 y=%2750%25%27 dominant-baseline=%27middle%27 text-anchor=%27middle%27 fill=%27%23475569%27 font-family=%27sans-serif%27 font-size=%2716%27%3E%D0%9C%D0%B5%D1%81%D1%82%D0%BE %D0%B4%D0%BB%D1%8F %D1%84%D0%BE%D1%82%D0%BE%3C/text%3E%3C/svg%3E";

  // Внутреннее состояние конструктора
  const bState = {
    active: false,
    iframeReady: false,
    tab: "block", // block | chat
    siteId: 1,
    pageFile: "index.html",
    sourceUrl: "",
    originalHtml: "",
    generatedPage: null,
    selected: null,
    selectedList: [],
    interactionMode: "drag", // "drag" | "select"
    changes: [],
    showDiff: false,
    undoCount: 0,
    hints: [],
    hintsNote: "",
    hintsCollapsed: null,
    hintsLoading: false,
    hintsAiLoading: false,
    dismissedHintIds: new Set(),
    blockHints: [],
    blockHintsNote: "",
    blockHintsLoading: false,
    blockHintsAiLoading: false,
    aiStatus: {
      checked: false,
      connected: false,
      model: "",
      mode: "template",
      label: "Проверяю ИИ...",
      reason: "",
    },
    chatMessages: [],
    chatInput: "",
    chatLoading: false,
    savedDraft: null,
    draftNoticeDismissed: false,
    blocksSummary: [],
  };

  let hostApi = null;
  let hintTimer = null;
  let fetchSeq = 0;
  let hintsSeq = 0;
  let blockHintsSeq = 0;
  let hintsAbort = null;
  let blockHintsAbort = null;
  let chatAbort = null;
  const builderHtmlCache = new Map();

  // Безопасный рендер сгенерированной страницы из списка блоков JSON
  function renderBlockHtml(b, idx) {
    const bid = "nm-gen-" + idx;
    const col = esc(b.color || "#0f172a");
    const bg = esc(b.bg_color || "#ffffff");
    if (b.type === "hero") {
      return (
        '<section data-nm-block="' + bid + '" style="background:' + bg + ';color:' + col + ';padding:28px 20px;border-radius:10px;margin-bottom:16px;">' +
        '<h1 data-nm-block="' + bid + '-h1" style="margin:0 0 10px;font-size:25px;line-height:1.25;color:' + col + ';">' + esc(b.title) + '</h1>' +
        '<p data-nm-block="' + bid + '-p" style="margin:0 0 16px;font-size:15px;line-height:1.5;color:#334155;">' + esc(b.subtitle) + '</p>' +
        '<button type="button" data-nm-block="' + bid + '-btn" class="nm-btn" style="background:#0b67f5;color:#ffffff;border:none;padding:10px 18px;border-radius:8px;font-size:15px;font-weight:600;cursor:pointer;">' + esc(b.button_text || "Записаться") + '</button>' +
        '</section>'
      );
    }
    if (b.type === "heading") {
      return '<h2 data-nm-block="' + bid + '" style="margin:20px 0 10px;font-size:22px;color:' + col + ';background:' + bg + ';padding:4px 0;">' + esc(b.text) + '</h2>';
    }
    if (b.type === "text") {
      return '<p data-nm-block="' + bid + '" style="margin:0 0 14px;font-size:15px;line-height:1.55;color:' + col + ';background:' + bg + ';padding:4px 0;">' + esc(b.text) + '</p>';
    }
    if (b.type === "button") {
      return (
        '<div data-nm-block="' + bid + '-wrap" style="margin:14px 0;">' +
        '<button type="button" data-nm-block="' + bid + '" class="nm-btn" style="background:' + bg + ';color:' + col + ';border:none;padding:10px 18px;border-radius:8px;font-size:15px;font-weight:600;cursor:pointer;">' + esc(b.text) + '</button>' +
        '</div>'
      );
    }
    if (b.type === "image") {
      const cap = esc(b.caption || "Фотография");
      const alt = esc(b.alt || "");
      return (
        '<figure data-nm-block="' + bid + '" style="margin:0 0 16px;background:' + bg + ';color:' + col + ';border:1px solid #cbd5e1;border-radius:10px;padding:16px;text-align:center;">' +
        '<img data-nm-block="' + bid + '-img" alt="' + alt + '" src="' + PLACEHOLDER_SVG + '" style="max-width:100%;height:auto;border-radius:6px;display:block;margin:0 auto 8px;" />' +
        '<figcaption data-nm-block="' + bid + '-cap" style="font-size:13px;color:' + col + ';">' + cap + '</figcaption>' +
        '</figure>'
      );
    }
    if (b.type === "cards") {
      const itemsHtml = (b.items || []).map(function (it, j) {
        return (
          '<div data-nm-block="' + bid + '-item-' + j + '" style="border:1px solid #dfe6f0;border-radius:8px;padding:14px;background:#ffffff;margin-bottom:10px;">' +
          '<h3 data-nm-block="' + bid + '-it-t-' + j + '" style="margin:0 0 6px;font-size:17px;color:#0f172a;">' + esc(it.title) + '</h3>' +
          '<p data-nm-block="' + bid + '-it-p-' + j + '" style="margin:0 0 8px;font-size:14px;color:#475569;">' + esc(it.text) + '</p>' +
          (it.meta ? '<div data-nm-block="' + bid + '-it-m-' + j + '" style="font-size:14px;font-weight:700;color:#0b67f5;">' + esc(it.meta) + '</div>' : '') +
          '</div>'
        );
      }).join("");
      return (
        '<section data-nm-block="' + bid + '" style="margin:0 0 18px;background:' + bg + ';color:' + col + ';">' +
        '<h2 data-nm-block="' + bid + '-title" style="margin:0 0 10px;font-size:20px;color:' + col + ';">' + esc(b.title || "Раздел") + '</h2>' +
        itemsHtml +
        '</section>'
      );
    }
    if (b.type === "form") {
      const fieldsHtml = (b.fields || ["Ваше имя", "Телефон"]).map(function (f) {
        return (
          '<div style="margin-bottom:10px;">' +
          '<label style="display:block;font-size:13px;margin-bottom:4px;color:#334155;">' + esc(f) + '</label>' +
          '<input type="text" placeholder="' + esc(f) + '" style="width:100%;box-sizing:border-box;padding:8px 10px;border:1px solid #cbd5e1;border-radius:6px;font-size:14px;" />' +
          '</div>'
        );
      }).join("");
      return (
        '<form data-nm-block="' + bid + '" style="margin:0 0 18px;background:' + bg + ';color:' + col + ';border:1px solid #dfe6f0;border-radius:10px;padding:18px;">' +
        '<h2 data-nm-block="' + bid + '-title" style="margin:0 0 12px;font-size:19px;color:' + col + ';">' + esc(b.title || "Заявка") + '</h2>' +
        fieldsHtml +
        '<button type="button" data-nm-block="' + bid + '-btn" class="nm-btn" style="background:#009866;color:#ffffff;border:none;padding:10px 18px;border-radius:8px;font-size:15px;font-weight:600;cursor:pointer;">' + esc(b.button_text || "Отправить") + '</button>' +
        '</form>'
      );
    }
    if (b.type === "footer") {
      return '<footer data-nm-block="' + bid + '" style="margin-top:20px;padding:16px;border-radius:8px;background:' + bg + ';color:' + col + ';font-size:13px;line-height:1.45;">' + esc(b.text) + '</footer>';
    }
    return "";
  }

  function buildGeneratedPageHtml(pageTitle, blocks) {
    const bodyHtml = (blocks || []).map(function (b, i) { return renderBlockHtml(b, i); }).join("\n");
    return (
      '<!doctype html>\n<html lang="ru">\n<head>\n<meta charset="UTF-8">\n' +
      '<meta name="viewport" content="width=device-width, initial-scale=1">\n' +
      '<title>' + esc(pageTitle || "Новая страница") + '</title>\n' +
      '<style>\n' +
      'body { margin: 0; padding: 18px; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; color: #0f172a; background: #ffffff; line-height: 1.5; }\n' +
      'main { max-width: 720px; margin: 0 auto; }\n' +
      '</style>\n</head>\n<body>\n<main>\n' + bodyHtml + '\n</main>\n</body>\n</html>'
    );
  }

  // Инъекция скрипта конструктора в HTML превью (через srcdoc + postMessage)
  function buildBuilderInjectedHtml(rawHtml, baseUrl, token) {
    const baseTag = baseUrl ? ('<base href="' + esc(baseUrl) + '">') : "";
    const scriptBody = [
      "(function(){",
      "  var TOKEN = " + JSON.stringify(token) + ";",
      "  var SVG_SRC = " + JSON.stringify(PLACEHOLDER_SVG) + ";",
      "  var hoveredEl = null;",
      "  var selectedEl = null;",
      "  var selectedEls = [];",
      "  var interactionMode = 'drag';",
      "  var undoStack = [];",
      "  var builderIdSeq = 0;",
      "  var dragState = null;",
      "  var marqueeState = null;",
      "  var suppressNextClick = false;",
      "  var multiBoxes = [];",
      "  var blockCounter = 1;",
      "  var styleEl = document.createElement('style');",
      "  styleEl.setAttribute('data-nm-builder-ui', 'style');",
      "  styleEl.textContent = 'html.nm-builder-on, html.nm-builder-on * { cursor: pointer !important; user-select: none !important; -webkit-user-select: none !important; } html.nm-builder-select-mode, html.nm-builder-select-mode body, html.nm-builder-dragging, html.nm-builder-dragging body, html.nm-builder-dragging * { touch-action: none !important; user-select: none !important; -webkit-user-select: none !important; } html.nm-builder-dragging, html.nm-builder-dragging * { cursor: grabbing !important; } [data-nm-builder-ui=\"drag-handle\"] { touch-action: none !important; user-select: none !important; -webkit-user-select: none !important; }';",
      "  styleEl.textContent += ' [data-nm-block] { overflow-wrap: anywhere; } [data-nm-block] img { max-width: 100%; height: auto; }';",
      "  (document.head || document.documentElement).appendChild(styleEl);",
      "  document.documentElement.classList.add('nm-builder-on');",
      "  function clearBrowserSelection() {",
      "    try { var sel = window.getSelection && window.getSelection(); if (sel && sel.rangeCount) sel.removeAllRanges(); } catch (_) {}",
      "  }",
      "  function makeBox(id, border, bg, z) {",
      "    var d = document.createElement('div');",
      "    d.setAttribute('data-nm-builder-ui', id);",
      "    d.style.cssText = 'position:fixed;left:0;top:0;width:0;height:0;pointer-events:none;box-sizing:border-box;border:' + border + ';background:' + bg + ';border-radius:4px;z-index:' + z + ';display:none;';",
      "    document.body.appendChild(d);",
      "    return d;",
      "  }",
      "  var hoverBox = makeBox('hover', '2px dashed #0b67f5', 'rgba(11,103,245,0.06)', '2147483644');",
      "  var selectBox = makeBox('select', '2px solid #0b67f5', 'rgba(11,103,245,0.10)', '2147483645');",
      "  var marqueeBox = makeBox('__nm_marquee_box', '1.5px dashed #0b67f5', 'rgba(11,103,245,0.12)', 2147483644);",
      "  var dropLine = document.createElement('div');",
      "  dropLine.id = '__nm_drop_line';",
      "  dropLine.setAttribute('data-nm-ui', '1');",
      "  dropLine.setAttribute('data-nm-builder-ui', 'drop-line');",
      "  dropLine.style.cssText = 'position:fixed;pointer-events:none;z-index:2147483646;display:none;background:#0b67f5;border-radius:3px;box-shadow:0 0 0 2px rgba(11,103,245,0.22);';",
      "  document.documentElement.appendChild(dropLine);",
      "  function clearMultiBoxes() {",
      "    multiBoxes.forEach(function(b) { if (b.parentNode) b.parentNode.removeChild(b); });",
      "    multiBoxes = [];",
      "  }",
      "  function drawMultiBoxes() {",
      "    clearMultiBoxes();",
      "    selectedEls = selectedEls.filter(function(el) { return el && document.contains(el); });",
      "    selectedEls.forEach(function(el, i) {",
      "      if (el === selectedEl) return;",
      "      var mb = makeBox('__nm_multi_' + i, '2px solid #009866', 'rgba(0,152,102,0.10)', 2147483642);",
      "      placeBox(mb, el);",
      "      multiBoxes.push(mb);",
      "    });",
      "  }",
      "  var label = document.createElement('div');",
      "  label.setAttribute('data-nm-builder-ui', 'label');",
      "  label.style.cssText = 'position:fixed;left:0;top:0;pointer-events:none;z-index:2147483646;background:#0f172a;color:#ffffff;font:600 11px/1.3 -apple-system,BlinkMacSystemFont,Segoe UI,sans-serif;padding:2px 7px;border-radius:4px;max-width:240px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;display:none;';",
      "  document.body.appendChild(label);",
      "  var dragHandle = document.createElement('button');",
      "  dragHandle.type = 'button';",
      "  dragHandle.setAttribute('data-nm-builder-ui', 'drag-handle');",
      "  dragHandle.setAttribute('aria-label', 'Перетащить блок');",
      "  dragHandle.textContent = '⋮⋮ Тянуть';",
      "  dragHandle.style.cssText = 'position:fixed;left:0;top:0;pointer-events:auto;touch-action:none;z-index:2147483647;background:#0b67f5;color:#ffffff;border:none;border-radius:999px;padding:6px 11px;min-height:30px;font:600 12px/1 -apple-system,BlinkMacSystemFont,Segoe UI,sans-serif;box-shadow:0 2px 8px rgba(15,23,42,0.28);cursor:grab;display:none;align-items:center;gap:4px;';",
      "  document.body.appendChild(dragHandle);",
      "  function post(type, payload) {",
      "    var msg = Object.assign({ type: type, token: TOKEN }, payload || {});",
      "    window.parent.postMessage(msg, '*');",
      "  }",
      "  function isUiNode(el) {",
      "    return !el || el.nodeType !== 1 || el === document.documentElement || el === document.body || el.hasAttribute('data-nm-builder-ui') || Boolean(el.closest && el.closest('[data-nm-builder-ui]'));",
      "  }",
      "  function isDragHandleNode(el) {",
      "    return Boolean(el && (el === dragHandle || (el.closest && el.closest('[data-nm-builder-ui=\"drag-handle\"]'))));",
      "  }",
      "  function cssEsc(v) {",
      "    if (window.CSS && typeof window.CSS.escape === 'function') return window.CSS.escape(v);",
      "    return String(v).replace(/([^a-zA-Z0-9_-])/g, '\\\\$1');",
      "  }",
      "  function buildSelector(el) {",
      "    if (!el || el.nodeType !== 1) return '';",
      "    var bid = el.getAttribute('data-nm-block');",
      "    if (bid) {",
      "      var byBid = '[data-nm-block=\"' + cssEsc(bid) + '\"]';",
      "      try { if (document.querySelectorAll(byBid).length === 1) return byBid; } catch (_) {}",
      "    }",
      "    if (el.id) {",
      "      var byId = '#' + cssEsc(el.id);",
      "      try { if (document.querySelectorAll(byId).length === 1) return byId; } catch (_) {}",
      "    }",
      "    var parts = [];",
      "    var cur = el;",
      "    var depth = 0;",
      "    while (cur && cur.nodeType === 1 && cur !== document.body && cur !== document.documentElement && depth < 6) {",
      "      var part = cur.tagName.toLowerCase();",
      "      var sibs = cur.parentElement ? Array.prototype.filter.call(cur.parentElement.children, function(n){ return !n.hasAttribute('data-nm-builder-ui') && n.tagName === cur.tagName; }) : [];",
      "      if (sibs.length > 1) part += ':nth-of-type(' + (sibs.indexOf(cur) + 1) + ')';",
      "      parts.unshift(part);",
      "      var cand = parts.join(' > ');",
      "      try { if (document.querySelectorAll(cand).length === 1) return cand; } catch (_) {}",
      "      cur = cur.parentElement;",
      "      depth++;",
      "    }",
      "    return parts.join(' > ');",
      "  }",
      "  function applyBuilderBackground(el, value) {",
      "    if (!el || !value) return;",
      "    var v = String(value).trim();",
      "    var isColor = /^(#|rgb|hsl|hwb|lab|lch|oklab|oklch|color\\()/i.test(v) || /^[a-z]+$/i.test(v);",
      "    if (!isColor) {",
      "      el.style.setProperty('background', v);",
      "      return;",
      "    }",
      "    // Inline background-color проигрывает правилу background с !important и не виден поверх background-image.",
      "    el.style.setProperty('background-image', 'none', 'important');",
      "    el.style.setProperty('background-color', v, 'important');",
      "  }",
      "  function getEffectiveBg(el) {",
      "    var cur = el;",
      "    while (cur && cur.nodeType === 1) {",
      "      var bg = window.getComputedStyle(cur).backgroundColor;",
      "      if (bg && bg !== 'transparent' && bg !== 'rgba(0, 0, 0, 0)') return bg;",
      "      cur = cur.parentElement;",
      "    }",
      "    return 'rgb(255, 255, 255)';",
      "  }",
      "  function builderIdOf(el) {",
      "    if (!el || el.nodeType !== 1) return '';",
      "    var bid = el.getAttribute('data-nm-builder-id');",
      "    if (!bid) {",
      "      builderIdSeq++;",
      "      bid = 'nmb-' + builderIdSeq + '-' + Math.random().toString(36).slice(2, 7);",
      "      el.setAttribute('data-nm-builder-id', bid);",
      "    }",
      "    return bid;",
      "  }",
      "  function getElementInfo(el) {",
      "    if (!el || isUiNode(el)) return null;",
      "    var cs = window.getComputedStyle(el);",
      "    var prev = el.previousElementSibling;",
      "    while (prev && prev.hasAttribute('data-nm-builder-ui')) prev = prev.previousElementSibling;",
      "    var next = el.nextElementSibling;",
      "    while (next && next.hasAttribute('data-nm-builder-ui')) next = next.nextElementSibling;",
      "    return {",
      "      builderId: builderIdOf(el),",
      "      selector: buildSelector(el),",
      "      tag: el.tagName.toLowerCase(),",
      "      className: typeof el.className === 'string' ? el.className : '',",
      "      text: (el.innerText || el.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 300),",
      "      color: cs.color || 'rgb(15, 23, 42)',",
      "      bgColor: getEffectiveBg(el),",
      "      fontSize: cs.fontSize || '16px',",
      "      alt: el.tagName.toLowerCase() === 'img' ? (el.getAttribute('alt') || '') : null,",
      "      canMoveUp: !!prev,",
      "      canMoveDown: !!next",
      "    };",
      "  }",
      "  function placeBox(box, el) {",
      "    if (!el || !document.contains(el)) { box.style.display = 'none'; return; }",
      "    var r = el.getBoundingClientRect();",
      "    box.style.left = r.left + 'px';",
      "    box.style.top = r.top + 'px';",
      "    box.style.width = Math.max(4, r.width) + 'px';",
      "    box.style.height = Math.max(4, r.height) + 'px';",
      "    box.style.display = 'block';",
      "  }",
      "  function placeLabel(el) {",
      "    if (!el || !document.contains(el)) { label.style.display = 'none'; return; }",
      "    var r = el.getBoundingClientRect();",
      "    label.textContent = (el.getAttribute('aria-label') || el.textContent.trim().replace(/\\s+/g, ' ').slice(0, 40) || 'Блок страницы');",
      "    label.style.display = 'block';",
      "    var lh = label.offsetHeight || 18;",
      "    var lw = label.offsetWidth || 60;",
      "    var px = Math.max(2, Math.min(window.innerWidth - 2, r.left + 8));",
      "    var busy = function (y) {",
      "      var hit = document.elementFromPoint(px, y);",
      "      if (!hit || isUiNode(hit) || hit === document.body || hit === document.documentElement) return false;",
      "      if (hit === el || el.contains(hit)) return false;",
      "      if (hit.contains(el)) return true;",
      "      return Boolean((hit.textContent || '').trim()) || /^(IMG|SVG|BUTTON|A|INPUT)$/.test(hit.tagName);",
      "    };",
      "    var lx = Math.max(4, r.left);",
      "    var ly;",
      "    if (r.top >= lh + 6 && !busy(Math.max(1, r.top - 6))) ly = r.top - lh - 2;",
      "    else if (window.innerHeight - r.bottom >= lh + 6 && !busy(Math.min(window.innerHeight - 2, r.bottom + 6))) ly = r.bottom + 2;",
      "    else { lx = Math.max(4, Math.min(r.right - lw - 4, window.innerWidth - lw - 4)); ly = r.top + Math.max(0, (r.height - lh) / 2); }",
      "    label.style.left = lx + 'px';",
      "    label.style.top = Math.max(4, ly) + 'px';",
      "  }",
      "  function placeDragHandle(el) {",
      "    if (!el || !document.contains(el) || !isDraggableBlock(el) || interactionMode !== 'drag') {",
      "      dragHandle.style.display = 'none';",
      "      return;",
      "    }",
      "    var r = el.getBoundingClientRect();",
      "    if (r.width < 8 || r.height < 8 || r.bottom < 0 || r.top > window.innerHeight) {",
      "      dragHandle.style.display = 'none';",
      "      return;",
      "    }",
      "    dragHandle.style.display = 'inline-flex';",
      "    var hw = dragHandle.offsetWidth || 86;",
      "    var hh = dragHandle.offsetHeight || 30;",
      "    var left = Math.min(Math.max(4, r.right - hw), Math.max(4, window.innerWidth - hw - 4));",
      "    var top = r.top - hh - 4;",
      "    if (top < 4) top = Math.min(Math.max(4, r.top + 4), Math.max(4, window.innerHeight - hh - 4));",
      "    dragHandle.style.left = Math.round(left) + 'px';",
      "    dragHandle.style.top = Math.round(top) + 'px';",
      "  }",
      "  function refreshBoxes() {",
      "    drawMultiBoxes();",
      "    if (selectedEl && document.contains(selectedEl)) {",
      "      placeBox(selectBox, selectedEl);",
      "      placeDragHandle(selectedEl);",
      "    } else {",
      "      selectBox.style.display = 'none';",
      "      dragHandle.style.display = 'none';",
      "    }",
      "    if (hoveredEl && hoveredEl !== selectedEl && document.contains(hoveredEl)) {",
      "      placeBox(hoverBox, hoveredEl);",
      "      placeLabel(hoveredEl);",
      "    } else {",
      "      hoverBox.style.display = 'none';",
      "      if (selectedEl && document.contains(selectedEl)) placeLabel(selectedEl);",
      "      else label.style.display = 'none';",
      "    }",
      "  }",
      "  function cleanBodyHtml() {",
      "    var clone = document.body.cloneNode(true);",
      "    clone.querySelectorAll('[data-nm-builder-ui]').forEach(function(n){ n.remove(); });",
      "    return clone.innerHTML;",
      "  }",
      "  function pushUndo() {",
      "    undoStack.push(cleanBodyHtml());",
      "    if (undoStack.length > 25) undoStack.shift();",
      "  }",
      "  function reattachOverlays() {",
      "    if (!document.body.contains(hoverBox)) document.body.appendChild(hoverBox);",
      "    if (!document.body.contains(selectBox)) document.body.appendChild(selectBox);",
      "    if (!document.body.contains(marqueeBox)) document.body.appendChild(marqueeBox);",
      "    if (!document.body.contains(label)) document.body.appendChild(label);",
      "    if (!document.body.contains(dragHandle)) document.body.appendChild(dragHandle);",
      "  }",
      "  function collectSummary() {",
      "    var nodes = document.querySelectorAll('h1, h2, h3, p, a.button, button, img, form, footer, [data-nm-block]');",
      "    var list = [];",
      "    var seen = new Set();",
      "    nodes.forEach(function(el) {",
      "      if (isUiNode(el)) return;",
      "      var sel = buildSelector(el);",
      "      if (!sel || seen.has(sel)) return;",
      "      seen.add(sel);",
      "      var info = getElementInfo(el);",
      "      if (info) list.push(info);",
      "    });",
      "    return list.slice(0, 40);",
      "  }",
      "  function createBlockNode(b) {",
      "    var id = 'nm-added-' + (blockCounter++);",
      "    var col = b.color || '#0f172a';",
      "    var bg = b.bg_color || '#ffffff';",
      "    if (b.type === 'heading') {",
      "      var h = document.createElement('h2');",
      "      h.setAttribute('data-nm-block', id);",
      "      h.textContent = b.text || 'Новый заголовок';",
      "      h.style.cssText = 'margin:18px 0 8px;font-size:22px;color:' + col + ';background:' + bg + ';padding:4px 0;';",
      "      return h;",
      "    }",
      "    if (b.type === 'text') {",
      "      var p = document.createElement('p');",
      "      p.setAttribute('data-nm-block', id);",
      "      p.textContent = b.text || 'Новый абзац текста.';",
      "      p.style.cssText = 'margin:0 0 14px;font-size:15px;line-height:1.5;color:' + col + ';background:' + bg + ';padding:4px 0;';",
      "      return p;",
      "    }",
      "    if (b.type === 'button') {",
      "      var btn = document.createElement('button');",
      "      btn.type = 'button';",
      "      btn.setAttribute('data-nm-block', id);",
      "      btn.className = 'button';",
      "      btn.textContent = b.text || 'Записаться';",
      "      btn.style.cssText = 'display:inline-block;margin:10px 0;padding:10px 18px;border:none;border-radius:8px;font-size:15px;font-weight:600;color:' + (b.color || '#ffffff') + ';background:' + (b.bg_color || '#0b67f5') + ';';",
      "      return btn;",
      "    }",
      "    if (b.type === 'image') {",
      "      var fig = document.createElement('figure');",
      "      fig.setAttribute('data-nm-block', id);",
      "      fig.style.cssText = 'margin:14px 0;padding:16px;border:1px solid #cbd5e1;border-radius:10px;background:' + (b.bg_color || '#f8fafc') + ';text-align:center;';",
      "      var img = document.createElement('img');",
      "      img.setAttribute('data-nm-block', id + '-img');",
      "      img.setAttribute('alt', b.alt || '');",
      "      img.src = SVG_SRC;",
      "      img.style.cssText = 'max-width:100%;height:auto;border-radius:6px;display:block;margin:0 auto 8px;';",
      "      var cap = document.createElement('figcaption');",
      "      cap.setAttribute('data-nm-block', id + '-cap');",
      "      cap.textContent = b.caption || 'Карточка с изображением';",
      "      cap.style.cssText = 'font-size:13px;color:' + col + ';';",
      "      fig.appendChild(img);",
      "      fig.appendChild(cap);",
      "      return fig;",
      "    }",
      "    if (b.type === 'cards') {",
      "      var sec = document.createElement('section');",
      "      sec.setAttribute('data-nm-block', id);",
      "      sec.style.cssText = 'margin:16px 0;background:' + bg + ';color:' + col + ';';",
      "      var st = document.createElement('h2');",
      "      st.setAttribute('data-nm-block', id + '-t');",
      "      st.textContent = b.title || 'Программы и цены';",
      "      st.style.cssText = 'margin:0 0 10px;font-size:20px;color:' + col + ';';",
      "      sec.appendChild(st);",
      "      (b.items || []).forEach(function(it, j) {",
      "        var card = document.createElement('div');",
      "        card.setAttribute('data-nm-block', id + '-c-' + j);",
      "        card.style.cssText = 'border:1px solid #dfe6f0;border-radius:8px;padding:12px;margin-bottom:8px;background:#ffffff;';",
      "        var ct = document.createElement('h3');",
      "        ct.textContent = it.title || 'Пункт';",
      "        ct.style.cssText = 'margin:0 0 4px;font-size:16px;color:#0f172a;';",
      "        var cp = document.createElement('p');",
      "        cp.textContent = it.text || '';",
      "        cp.style.cssText = 'margin:0 0 6px;font-size:14px;color:#475569;';",
      "        card.appendChild(ct);",
      "        card.appendChild(cp);",
      "        if (it.meta) {",
      "          var cm = document.createElement('div');",
      "          cm.textContent = it.meta;",
      "          cm.style.cssText = 'font-size:14px;font-weight:700;color:#0b67f5;';",
      "          card.appendChild(cm);",
      "        }",
      "        sec.appendChild(card);",
      "      });",
      "      return sec;",
      "    }",
      "    if (b.type === 'form') {",
      "      var form = document.createElement('form');",
      "      form.setAttribute('data-nm-block', id);",
      "      form.style.cssText = 'margin:16px 0;padding:16px;border:1px solid #dfe6f0;border-radius:10px;background:' + (b.bg_color || '#f8fafc') + ';color:' + col + ';';",
      "      var ft = document.createElement('h2');",
      "      ft.setAttribute('data-nm-block', id + '-t');",
      "      ft.textContent = b.title || 'Запись на занятие';",
      "      ft.style.cssText = 'margin:0 0 10px;font-size:18px;color:' + col + ';';",
      "      form.appendChild(ft);",
      "      (b.fields || ['Ваше имя', 'Телефон или Telegram']).forEach(function(f) {",
      "        var wrap = document.createElement('div');",
      "        wrap.style.marginBottom = '8px';",
      "        var inp = document.createElement('input');",
      "        inp.type = 'text';",
      "        inp.placeholder = f;",
      "        inp.style.cssText = 'width:100%;box-sizing:border-box;padding:8px 10px;border:1px solid #cbd5e1;border-radius:6px;font-size:14px;';",
      "        wrap.appendChild(inp);",
      "        form.appendChild(wrap);",
      "      });",
      "      var fb = document.createElement('button');",
      "      fb.type = 'button';",
      "      fb.setAttribute('data-nm-block', id + '-btn');",
      "      fb.textContent = b.button_text || 'Отправить заявку';",
      "      fb.style.cssText = 'background:#009866;color:#ffffff;border:none;padding:9px 16px;border-radius:8px;font-size:14px;font-weight:600;';",
      "      form.appendChild(fb);",
      "      return form;",
      "    }",
      "    var foot = document.createElement('footer');",
      "    foot.setAttribute('data-nm-block', id);",
      "    foot.textContent = b.text || 'Контакты: +7 (3822) 55-12-34 · info@example.ru · 2026';",
      "    foot.style.cssText = 'margin-top:18px;padding:14px;border-radius:8px;background:' + (b.bg_color || '#f1f5f9') + ';color:' + (b.color || '#475569') + ';font-size:13px;';",
      "    return foot;",
      "  }",
      "  function isDraggableBlock(el) {",
      "    if (!el || isUiNode(el)) return false;",
      "    var tag = (el.tagName || '').toLowerCase();",
      "    if (tag === 'html' || tag === 'body' || tag === 'main') return false;",
      "    return Boolean(el.parentNode && el.parentNode !== document.documentElement);",
      "  }",
      "  function getElementChildren(container) {",
      "    if (!container || !container.children) return [];",
      "    var out = [];",
      "    for (var i = 0; i < container.children.length; i++) {",
      "      var c = container.children[i];",
      "      if (isUiNode(c)) continue;",
      "      var tag = (c.tagName || '').toLowerCase();",
      "      if (tag === 'script' || tag === 'style' || tag === 'link' || tag === 'meta') continue;",
      "      var r = c.getBoundingClientRect();",
      "      if (r.width < 2 || r.height < 2) continue;",
      "      out.push(c);",
      "    }",
      "    return out;",
      "  }",
      "  function resolveDragElement(t) {",
      "    if (!isDraggableBlock(t)) return null;",
      "    if (t === selectedEl) return t;",
      "    var cur = t.parentElement;",
      "    while (cur && cur !== document.body && cur !== document.documentElement) {",
      "      var tag = (cur.tagName || '').toLowerCase();",
      "      if (tag === 'main' || tag === 'body' || tag === 'html') break;",
      "      if (isDraggableBlock(cur) && cur.parentElement) {",
      "        var p = cur.parentElement;",
      "        var pcs = window.getComputedStyle(p);",
      "        var pDisp = (pcs && pcs.display) || '';",
      "        var isGridItem = (pDisp === 'grid' || pDisp === 'inline-grid');",
      "        var isCardLike = cur.hasAttribute('data-nm-block') || tag === 'article' || tag === 'li' || (cur.classList && (cur.classList.contains('card') || cur.classList.contains('item')));",
      "        if ((isGridItem || isCardLike) && getElementChildren(p).length >= 2) {",
      "          return cur;",
      "        }",
      "      }",
      "      cur = cur.parentElement;",
      "    }",
      "    return t;",
      "  }",
      "  function isContainerHorizontal(container, items) {",
      "    for (var i = 0; i < items.length; i++) {",
      "      for (var j = i + 1; j < items.length; j++) {",
      "        var a = items[i].rect;",
      "        var b = items[j].rect;",
      "        var overlapY = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);",
      "        var minH = Math.min(a.height, b.height);",
      "        var dx = Math.abs((a.left + a.right) / 2 - (b.left + b.right) / 2);",
      "        if (minH > 0 && overlapY > minH * 0.25 && dx > 10) return true;",
      "      }",
      "    }",
      "    return false;",
      "  }",
      "  function isCompatibleContainer(origParent, candParent, dragged) {",
      "    if (!candParent || candParent.nodeType !== 1 || isUiNode(candParent)) return false;",
      "    if (candParent === dragged || dragged.contains(candParent)) return false;",
      "    var tag = (candParent.tagName || '').toLowerCase();",
      "    if (tag === 'html' || tag === 'head' || tag === 'script' || tag === 'style') return false;",
      "    if (candParent === origParent) return true;",
      "    if (origParent && (candParent.contains(origParent) || origParent.contains(candParent))) return false;",
      "    var dTag = (dragged.tagName || '').toLowerCase();",
      "    if (dTag === 'li') return tag === 'ul' || tag === 'ol';",
      "    if (origParent && origParent.className && typeof origParent.className === 'string' && origParent.className.trim() && candParent.className === origParent.className) return true;",
      "    var origDisp = origParent ? (window.getComputedStyle(origParent).display || '') : '';",
      "    if (origDisp === 'grid' || origDisp === 'inline-grid') return false;",
      "    var flowTags = { main: 1, section: 1, article: 1, aside: 1 };",
      "    var origTag = origParent ? (origParent.tagName || '').toLowerCase() : '';",
      "    return Boolean(flowTags[tag] && flowTags[origTag]);",
      "  }",
      "  function pickDropContainer(x, y, dragged) {",
      "    var origParent = dragged.parentElement;",
      "    var origSibs = origParent ? getElementChildren(origParent).filter(function(c) { return c !== dragged; }) : [];",
      "    if (origParent && origSibs.length > 0) {",
      "      var pr = origParent.getBoundingClientRect();",
      "      var pad = 24;",
      "      if (x >= pr.left - pad && x <= pr.right + pad && y >= pr.top - pad && y <= pr.bottom + pad) {",
      "        return origParent;",
      "      }",
      "    }",
      "    var stack = document.elementsFromPoint ? document.elementsFromPoint(x, y) : [];",
      "    for (var i = 0; i < stack.length; i++) {",
      "      var el = stack[i];",
      "      if (!el || isUiNode(el) || el === dragged || dragged.contains(el)) continue;",
      "      if (el !== origParent && !el.contains(dragged) && isCompatibleContainer(origParent, el, dragged) && getElementChildren(el).length > 0) {",
      "        return el;",
      "      }",
      "      var ep = el.parentElement;",
      "      if (ep && ep !== origParent && !el.contains(dragged) && !ep.contains(dragged) && isCompatibleContainer(origParent, ep, dragged) && getElementChildren(ep).length > 0) {",
      "        return ep;",
      "      }",
      "    }",
      "    return (origParent && origSibs.length > 0) ? origParent : null;",
      "  }",
      "  function isNoOpDrop(dragged, target, before) {",
      "    if (!dragged || !target || dragged.parentElement !== target.parentElement) return false;",
      "    if (before) {",
      "      var n = dragged.nextElementSibling;",
      "      while (n && isUiNode(n)) n = n.nextElementSibling;",
      "      return n === target;",
      "    } else {",
      "      var p = dragged.previousElementSibling;",
      "      while (p && isUiNode(p)) p = p.previousElementSibling;",
      "      return p === target;",
      "    }",
      "  }",
      "  function computeDropPlan(x, y, dragged) {",
      "    var container = pickDropContainer(x, y, dragged);",
      "    if (!container) return null;",
      "    var allItems = getElementChildren(container).map(function(el) { return { el: el, rect: el.getBoundingClientRect() }; });",
      "    var sibs = allItems.filter(function(it) { return it.el !== dragged && !it.el.contains(dragged); });",
      "    if (!sibs.length) return null;",
      "    var horizontal = isContainerHorizontal(container, allItems);",
      "    var cs = window.getComputedStyle(container);",
      "    var bestItem = null;",
      "    var before = true;",
      "    var lineRect = null;",
      "    if (horizontal) {",
      "      sibs.sort(function(a, b) { return (a.rect.top - b.rect.top) || (a.rect.left - b.rect.left); });",
      "      var rows = [];",
      "      for (var i = 0; i < sibs.length; i++) {",
      "        var it = sibs[i];",
      "        var placed = false;",
      "        for (var rIdx = 0; rIdx < rows.length; rIdx++) {",
      "          var row = rows[rIdx];",
      "          var ov = Math.min(row.bottom, it.rect.bottom) - Math.max(row.top, it.rect.top);",
      "          var minH = Math.min(row.bottom - row.top, it.rect.height);",
      "          if (minH > 0 && ov > minH * 0.25) {",
      "            row.items.push(it);",
      "            row.top = Math.min(row.top, it.rect.top);",
      "            row.bottom = Math.max(row.bottom, it.rect.bottom);",
      "            placed = true;",
      "            break;",
      "          }",
      "        }",
      "        if (!placed) rows.push({ top: it.rect.top, bottom: it.rect.bottom, items: [it] });",
      "      }",
      "      var bestRow = rows[0];",
      "      var bestRowDist = Infinity;",
      "      var bestRowCenterDist = Infinity;",
      "      for (var k = 0; k < rows.length; k++) {",
      "        var rw = rows[k];",
      "        rw.items.sort(function(a, b) { return a.rect.left - b.rect.left; });",
      "        var dy = y < rw.top ? (rw.top - y) : (y > rw.bottom ? (y - rw.bottom) : 0);",
      "        var cy = Math.abs(y - (rw.top + rw.bottom) / 2);",
      "        if (dy < bestRowDist || (dy === bestRowDist && cy < bestRowCenterDist)) {",
      "          bestRowDist = dy;",
      "          bestRowCenterDist = cy;",
      "          bestRow = rw;",
      "        }",
      "      }",
      "      var bestIdx = 0;",
      "      var bestColDist = Infinity;",
      "      var bestColCenterDist = Infinity;",
      "      for (var m = 0; m < bestRow.items.length; m++) {",
      "        var col = bestRow.items[m];",
      "        var dx = x < col.rect.left ? (col.rect.left - x) : (x > col.rect.right ? (x - col.rect.right) : 0);",
      "        var cx = Math.abs(x - (col.rect.left + col.rect.right) / 2);",
      "        if (dx < bestColDist || (dx === bestColDist && cx < bestColCenterDist)) {",
      "          bestColDist = dx;",
      "          bestColCenterDist = cx;",
      "          bestIdx = m;",
      "        }",
      "      }",
      "      bestItem = bestRow.items[bestIdx];",
      "      var br = bestItem.rect;",
      "      var isVisualLeft = x < (br.left + br.width / 2);",
      "      before = (cs && cs.flexDirection === 'row-reverse') ? !isVisualLeft : isVisualLeft;",
      "      var lineX;",
      "      if (isVisualLeft) {",
      "        lineX = bestIdx > 0 ? ((bestRow.items[bestIdx - 1].rect.right + br.left) / 2 - 2) : Math.max(2, br.left - 3);",
      "      } else {",
      "        lineX = bestIdx < bestRow.items.length - 1 ? ((br.right + bestRow.items[bestIdx + 1].rect.left) / 2 - 2) : Math.min(window.innerWidth - 6, br.right + 1);",
      "      }",
      "      lineRect = { left: Math.round(lineX), top: Math.round(br.top), width: 4, height: Math.max(24, Math.round(br.height)) };",
      "    } else {",
      "      sibs.sort(function(a, b) { return a.rect.top - b.rect.top; });",
      "      var vIdx = 0;",
      "      var bestVDist = Infinity;",
      "      var bestVCenter = Infinity;",
      "      for (var s = 0; s < sibs.length; s++) {",
      "        var sr = sibs[s].rect;",
      "        var vdy = y < sr.top ? (sr.top - y) : (y > sr.bottom ? (y - sr.bottom) : 0);",
      "        var vcy = Math.abs(y - (sr.top + sr.bottom) / 2);",
      "        if (vdy < bestVDist || (vdy === bestVDist && vcy < bestVCenter)) {",
      "          bestVDist = vdy;",
      "          bestVCenter = vcy;",
      "          vIdx = s;",
      "        }",
      "      }",
      "      bestItem = sibs[vIdx];",
      "      var vr = bestItem.rect;",
      "      var isVisualTop = y < (vr.top + vr.height / 2);",
      "      before = (cs && cs.flexDirection === 'column-reverse') ? !isVisualTop : isVisualTop;",
      "      var lineY;",
      "      if (isVisualTop) {",
      "        lineY = vIdx > 0 ? ((sibs[vIdx - 1].rect.bottom + vr.top) / 2 - 2) : Math.max(2, vr.top - 2);",
      "      } else {",
      "        lineY = vIdx < sibs.length - 1 ? ((vr.bottom + sibs[vIdx + 1].rect.top) / 2 - 2) : Math.min(window.innerHeight - 6, vr.bottom - 1);",
      "      }",
      "      lineRect = { left: Math.max(4, Math.round(vr.left)), top: Math.round(lineY), width: Math.max(40, Math.round(vr.width)), height: 4 };",
      "    }",
      "    var noOp = isNoOpDrop(dragged, bestItem.el, before);",
      "    return { target: bestItem.el, before: before, orientation: horizontal ? 'horizontal' : 'vertical', lineRect: lineRect, isNoOp: noOp };",
      "  }",
      "  function collectMarqueeElements(rx1, ry1, rx2, ry2) {",
      "    var candidates = document.querySelectorAll('section, article, header, footer, h1, h2, h3, h4, p, a, button, form, li, img, [data-nm-block]');",
      "    var hit = [];",
      "    for (var i = 0; i < candidates.length; i++) {",
      "      var el = candidates[i];",
      "      if (isUiNode(el)) continue;",
      "      var r = el.getBoundingClientRect();",
      "      if (r.width < 4 || r.height < 4) continue;",
      "      if (r.right >= rx1 && r.left <= rx2 && r.bottom >= ry1 && r.top <= ry2) {",
      "        hit.push(el);",
      "      }",
      "    }",
      "    return hit.filter(function(el) {",
      "      return !hit.some(function(other) { return other !== el && el.contains(other); });",
      "    }).slice(0, 10);",
      "  }",
      "  var suppressClickTimer = null;",
      "  function markSuppressClick() {",
      "    suppressNextClick = true;",
      "    if (suppressClickTimer) clearTimeout(suppressClickTimer);",
      "    suppressClickTimer = setTimeout(function() { suppressNextClick = false; suppressClickTimer = null; }, 450);",
      "  }",
      "  function activateDrag(ds, pointerId) {",
      "    if (!ds || ds.active) return;",
      "    ds.ready = true;",
      "    ds.active = true;",
      "    clearBrowserSelection();",
      "    ds.origOpacity = ds.el.style.opacity;",
      "    ds.origShadow = ds.el.style.boxShadow;",
      "    ds.el.style.opacity = '0.55';",
      "    ds.el.style.boxShadow = '0 0 0 3px rgba(11,103,245,0.35)';",
      "    document.documentElement.classList.add('nm-builder-dragging');",
      "    try { if (typeof pointerId === 'number' && document.documentElement.setPointerCapture) document.documentElement.setPointerCapture(pointerId); } catch (_) {}",
      "    if (ds.pointerType !== 'mouse' && navigator.vibrate) { try { navigator.vibrate(15); } catch (_) {} }",
      "  }",
      "  function clearDragState(restoreVisual) {",
      "    if (!dragState) return;",
      "    var ds = dragState;",
      "    dragState = null;",
      "    if (ds.timer) { clearTimeout(ds.timer); ds.timer = null; }",
      "    dropLine.style.display = 'none';",
      "    document.documentElement.classList.remove('nm-builder-dragging');",
      "    if (restoreVisual && ds.active && ds.el) {",
      "      ds.el.style.opacity = ds.origOpacity || '';",
      "      ds.el.style.boxShadow = ds.origShadow || '';",
      "    }",
      "  }",
      "  document.addEventListener('selectstart', function(e) {",
      "    e.preventDefault();",
      "  }, true);",
      "  document.addEventListener('dragstart', function(e) {",
      "    e.preventDefault();",
      "  }, true);",
      "  document.addEventListener('mousedown', function(e) {",
      "    if (e.button !== 0) return;",
      "    if (!isUiNode(e.target) || isDragHandleNode(e.target)) {",
      "      e.preventDefault();",
      "      clearBrowserSelection();",
      "    }",
      "  }, true);",
      "  document.addEventListener('pointerdown', function(e) {",
      "    if (e.pointerType === 'mouse' && e.button !== 0) return;",
      "    var t = e.target;",
      "    if (isDragHandleNode(t)) {",
      "      if (selectedEl && document.contains(selectedEl) && isDraggableBlock(selectedEl)) {",
      "        e.preventDefault();",
      "        e.stopPropagation();",
      "        clearBrowserSelection();",
      "        dragState = { el: selectedEl, pointerId: e.pointerId, pointerType: e.pointerType || 'mouse', startX: e.clientX, startY: e.clientY, active: false, ready: true, fromHandle: true, target: null, before: true, orientation: 'vertical', isNoOp: false, timer: null };",
      "        activateDrag(dragState, e.pointerId);",
      "      }",
      "      return;",
      "    }",
      "    if (isUiNode(t)) return;",
      "    var startMarquee = (interactionMode === 'select') || e.shiftKey || t === document.body || t === document.documentElement;",
      "    if (startMarquee) {",
      "      if ((e.pointerType || 'mouse') === 'mouse') { e.preventDefault(); clearBrowserSelection(); }",
      "      marqueeState = { pointerId: e.pointerId, pointerType: e.pointerType || 'mouse', startX: e.clientX, startY: e.clientY, active: false, tapTarget: (t !== document.body && t !== document.documentElement) ? t : null };",
      "      if (interactionMode === 'select') {",
      "        try { if (document.documentElement.setPointerCapture) document.documentElement.setPointerCapture(e.pointerId); } catch (_) {}",
      "      }",
      "      return;",
      "    }",
      "    var dragEl = resolveDragElement(t);",
      "    if (dragEl) {",
      "      if ((e.pointerType || 'mouse') === 'mouse') {",
      "        e.preventDefault();",
      "        clearBrowserSelection();",
      "        dragState = { el: dragEl, pointerId: e.pointerId, pointerType: 'mouse', startX: e.clientX, startY: e.clientY, active: false, ready: true, fromHandle: false, target: null, before: true, orientation: 'vertical', isNoOp: false, timer: null };",
      "      } else {",
      "        var ds = { el: dragEl, pointerId: e.pointerId, pointerType: e.pointerType, startX: e.clientX, startY: e.clientY, active: false, ready: false, fromHandle: false, target: null, before: true, orientation: 'vertical', isNoOp: false, timer: null };",
      "        ds.timer = setTimeout(function() {",
      "          if (dragState === ds && !ds.active) activateDrag(ds, ds.pointerId);",
      "        }, 300);",
      "        dragState = ds;",
      "      }",
      "    }",
      "  }, true);",
      "  document.addEventListener('pointermove', function(e) {",
      "    if (marqueeState && marqueeState.pointerId === e.pointerId) {",
      "      var dx = e.clientX - marqueeState.startX;",
      "      var dy = e.clientY - marqueeState.startY;",
      "      if (!marqueeState.active && Math.hypot(dx, dy) > 8) {",
      "        marqueeState.active = true;",
      "      }",
      "      if (marqueeState.active) {",
      "        e.preventDefault();",
      "        clearBrowserSelection();",
      "        var left = Math.min(marqueeState.startX, e.clientX);",
      "        var top = Math.min(marqueeState.startY, e.clientY);",
      "        var w = Math.abs(dx);",
      "        var h = Math.abs(dy);",
      "        marqueeBox.style.display = 'block';",
      "        marqueeBox.style.left = left + 'px';",
      "        marqueeBox.style.top = top + 'px';",
      "        marqueeBox.style.width = w + 'px';",
      "        marqueeBox.style.height = h + 'px';",
      "        return;",
      "      }",
      "    }",
      "    if (dragState && dragState.pointerId === e.pointerId) {",
      "      var ddx = e.clientX - dragState.startX;",
      "      var ddy = e.clientY - dragState.startY;",
      "      var dist = Math.hypot(ddx, ddy);",
      "      if (!dragState.ready) {",
      "        if (dist > 10) clearDragState(false);",
      "        return;",
      "      }",
      "      if (!dragState.active && dist > 6) {",
      "        activateDrag(dragState, e.pointerId);",
      "      }",
      "      if (dragState.active) {",
      "        e.preventDefault();",
      "        clearBrowserSelection();",
      "        var edgeZone = 32;",
      "        if (e.clientY < edgeZone) window.scrollBy(0, -14);",
      "        else if (e.clientY > window.innerHeight - edgeZone) window.scrollBy(0, 14);",
      "        var plan = computeDropPlan(e.clientX, e.clientY, dragState.el);",
      "        if (plan && plan.target && !plan.isNoOp) {",
      "          dragState.target = plan.target;",
      "          dragState.before = plan.before;",
      "          dragState.orientation = plan.orientation;",
      "          dragState.isNoOp = false;",
      "          dropLine.style.display = 'block';",
      "          dropLine.style.left = plan.lineRect.left + 'px';",
      "          dropLine.style.top = plan.lineRect.top + 'px';",
      "          dropLine.style.width = plan.lineRect.width + 'px';",
      "          dropLine.style.height = plan.lineRect.height + 'px';",
      "        } else {",
      "          dragState.target = null;",
      "          dragState.isNoOp = Boolean(plan && plan.isNoOp);",
      "          dropLine.style.display = 'none';",
      "        }",
      "        return;",
      "      }",
      "    }",
      "    if ((e.pointerType || 'mouse') !== 'mouse') return;",
      "    var t = e.target;",
      "    if (isUiNode(t)) return;",
      "    hoveredEl = t;",
      "    refreshBoxes();",
      "  }, true);",
      "  document.addEventListener('touchmove', function(e) {",
      "    if ((dragState && dragState.active) || (marqueeState && (marqueeState.active || interactionMode === 'select'))) {",
      "      e.preventDefault();",
      "    }",
      "  }, { capture: true, passive: false });",
      "  document.addEventListener('pointerup', function(e) {",
      "    try { if (document.documentElement.releasePointerCapture) document.documentElement.releasePointerCapture(e.pointerId); } catch (_) {}",
      "    if (marqueeState && marqueeState.pointerId === e.pointerId) {",
      "      var ms = marqueeState;",
      "      marqueeState = null;",
      "      marqueeBox.style.display = 'none';",
      "      if (ms.active) {",
      "        markSuppressClick();",
      "        var rx1 = Math.min(ms.startX, e.clientX);",
      "        var ry1 = Math.min(ms.startY, e.clientY);",
      "        var rx2 = Math.max(ms.startX, e.clientX);",
      "        var ry2 = Math.max(ms.startY, e.clientY);",
      "        selectedEls = collectMarqueeElements(rx1, ry1, rx2, ry2);",
      "        selectedEl = selectedEls[0] || null;",
      "        refreshBoxes();",
      "        post('nm-builder:select', { element: selectedEl ? getElementInfo(selectedEl) : null, selectedList: selectedEls.map(getElementInfo) });",
      "        return;",
      "      }",
      "      if (interactionMode === 'select' && ms.tapTarget && document.contains(ms.tapTarget)) {",
      "        markSuppressClick();",
      "        var idx = selectedEls.indexOf(ms.tapTarget);",
      "        if (idx >= 0) selectedEls.splice(idx, 1);",
      "        else selectedEls.push(ms.tapTarget);",
      "        selectedEl = selectedEls[selectedEls.length - 1] || null;",
      "        refreshBoxes();",
      "        post('nm-builder:select', { element: selectedEl ? getElementInfo(selectedEl) : null, selectedList: selectedEls.map(getElementInfo) });",
      "        return;",
      "      }",
      "    }",
      "    if (dragState && dragState.pointerId === e.pointerId) {",
      "      var ds = dragState;",
      "      clearDragState(true);",
      "      if (ds.active) {",
      "        markSuppressClick();",
      "        if (ds.target && !ds.isNoOp && ds.target.parentNode && ds.target !== ds.el && !ds.el.contains(ds.target) && !ds.target.contains(ds.el)) {",
      "          var srcSel = buildSelector(ds.el);",
      "          var tgtSel = buildSelector(ds.target);",
      "          pushUndo();",
      "          ds.target.parentNode.insertBefore(ds.el, ds.before ? ds.target : ds.target.nextSibling);",
      "          selectedEl = ds.el;",
      "          selectedEls = [ds.el];",
      "          refreshBoxes();",
      "          post('nm-builder:reordered', {",
      "            element: getElementInfo(ds.el),",
      "            sourceSelector: srcSel,",
      "            targetSelector: tgtSel,",
      "            position: ds.before ? 'before' : 'after',",
      "            orientation: ds.orientation || 'vertical',",
      "            blocks: collectSummary(),",
      "            undoCount: undoStack.length",
      "          });",
      "        }",
      "        return;",
      "      }",
      "    }",
      "  }, true);",
      "  document.addEventListener('pointercancel', function(e) {",
      "    try { if (document.documentElement.releasePointerCapture) document.documentElement.releasePointerCapture(e.pointerId); } catch (_) {}",
      "    if (marqueeState && marqueeState.pointerId === e.pointerId) {",
      "      marqueeState = null;",
      "      marqueeBox.style.display = 'none';",
      "    }",
      "    if (dragState && dragState.pointerId === e.pointerId) {",
      "      clearDragState(true);",
      "    }",
      "  }, true);",
      "  document.addEventListener('contextmenu', function(e) {",
      "    if ((dragState && (dragState.active || dragState.ready)) || marqueeState) e.preventDefault();",
      "  }, true);",
      "  document.addEventListener('click', function(e) {",
      "    if (suppressNextClick) { suppressNextClick = false; e.preventDefault(); e.stopPropagation(); return; }",
      "    var t = e.target;",
      "    if (isUiNode(t)) return;",
      "    e.preventDefault();",
      "    e.stopPropagation();",
      "    if (e.shiftKey) {",
      "      var idx = selectedEls.indexOf(t);",
      "      if (idx >= 0) selectedEls.splice(idx, 1);",
      "      else selectedEls.push(t);",
      "      selectedEl = selectedEls[selectedEls.length - 1] || null;",
      "    } else {",
      "      selectedEl = t;",
      "      selectedEls = [t];",
      "    }",
      "    refreshBoxes();",
      "    post('nm-builder:select', { element: selectedEl ? getElementInfo(selectedEl) : null, selectedList: selectedEls.map(getElementInfo) });",
      "  }, true);",
      "  document.addEventListener('submit', function(e) { e.preventDefault(); }, true);",
      "  document.addEventListener('keydown', function(e) {",
      "    if (e.key === 'Escape') { e.preventDefault(); post('nm-builder:escape'); }",
      "  }, true);",
      "  window.addEventListener('scroll', refreshBoxes, true);",
      "  window.addEventListener('resize', refreshBoxes);",
      "  window.addEventListener('message', function(e) {",
      "    var d = e.data;",
      "    if (!d || d.token !== TOKEN) return;",
      "    if (d.type === 'nm-builder:get-summary') {",
      "      post('nm-builder:summary', { blocks: collectSummary(), undoCount: undoStack.length });",
      "      return;",
      "    }",
      "    if (d.type === 'nm-builder:set-mode') {",
      "      interactionMode = d.mode === 'select' ? 'select' : 'drag';",
      "      document.body.style.cursor = interactionMode === 'select' ? 'crosshair' : '';",
      "      document.documentElement.classList.toggle('nm-builder-select-mode', interactionMode === 'select');",
      "      refreshBoxes();",
      "      return;",
      "    }",
      "    if (d.type === 'nm-builder:clear-selection') {",
      "      selectedEl = null;",
      "      selectedEls = [];",
      "      refreshBoxes();",
      "      return;",
      "    }",
      "    if (d.type === 'nm-builder:reorder' && d.sourceSelector && d.targetSelector) {",
      "      try {",
      "        var srcN = document.querySelector(d.sourceSelector);",
      "        var tgtN = document.querySelector(d.targetSelector);",
      "        if (srcN && tgtN && tgtN.parentNode && srcN !== tgtN && !srcN.contains(tgtN)) {",
      "          pushUndo();",
      "          tgtN.parentNode.insertBefore(srcN, d.position === 'before' ? tgtN : tgtN.nextSibling);",
      "          refreshBoxes();",
      "          post('nm-builder:mutated', { element: null, blocks: collectSummary(), undoCount: undoStack.length });",
      "        }",
      "      } catch (e) {}",
      "      return;",
      "    }",
      "    if (d.type === 'nm-builder:undo') {",
      "      if (!undoStack.length) return;",
      "      document.body.innerHTML = undoStack.pop();",
      "      reattachOverlays();",
      "      selectedEl = null;",
      "      hoveredEl = null;",
      "      refreshBoxes();",
      "      post('nm-builder:mutated', { element: null, blocks: collectSummary(), undoCount: undoStack.length });",
      "      return;",
      "    }",
      "    if (d.type === 'nm-builder:apply-ops') {",
      "      var ops = Array.isArray(d.operations) ? d.operations : [];",
      "      if (!ops.length) return;",
      "      pushUndo();",
      "      var lastNode = null;",
      "      ops.forEach(function(op) {",
      "        if (!op || !op.op) return;",
      "        var t = null;",
      "        if (op.target_selector === '__SELECTED__') {",
      "          if (selectedEl && document.contains(selectedEl)) t = selectedEl;",
      "        } else if (op.target_selector) {",
      "          try { t = document.querySelector(op.target_selector); } catch (_) {}",
      "        }",
      "        if (op.op === 'add' && op.block) {",
      "          var node = createBlockNode(op.block);",
      "          var host = document.querySelector('main') || document.body;",
      "          if (op.position === 'after' && t && t.parentElement && !isUiNode(t)) {",
      "            t.parentElement.insertBefore(node, t.nextSibling);",
      "          } else if (op.position === 'before' && t && t.parentElement && !isUiNode(t)) {",
      "            t.parentElement.insertBefore(node, t);",
      "          } else if (op.position === 'start') {",
      "            host.insertBefore(node, host.firstChild);",
      "          } else {",
      "            var foot = host.querySelector('footer');",
      "            if (op.block.type === 'footer') host.appendChild(node);",
      "            else if (foot && foot.parentNode === host) host.insertBefore(node, foot);",
      "            else host.appendChild(node);",
      "          }",
      "          lastNode = node;",
      "        } else if (op.op === 'update' && t && !isUiNode(t)) {",
      "          if (typeof op.text === 'string' && op.text) t.textContent = op.text;",
      "          if (op.style && typeof op.style === 'object') {",
      "            Object.keys(op.style).forEach(function(k) {",
      "              if (k === 'backgroundColor' || k === 'background-color' || k === 'background') applyBuilderBackground(t, op.style[k]);",
      "              else t.style[k] = op.style[k];",
      "            });",
      "          }",
      "          if (op.attr && typeof op.attr === 'object') {",
      "            if (typeof op.attr.alt === 'string') t.setAttribute('alt', op.attr.alt);",
      "            if (typeof op.attr.href === 'string') {",
      "              try {",
      "                var linkUrl = new URL(op.attr.href, document.baseURI);",
      "                if (['http:', 'https:', 'mailto:', 'tel:'].indexOf(linkUrl.protocol) >= 0) t.setAttribute('href', op.attr.href);",
      "              } catch (_) {}",
      "            }",
      "          }",
      "          lastNode = t;",
      "        } else if (op.op === 'remove' && t && !isUiNode(t)) {",
      "          if (selectedEl === t) selectedEl = null;",
      "          if (hoveredEl === t) hoveredEl = null;",
      "          t.remove();",
      "        } else if (op.op === 'move' && t && t.parentElement && !isUiNode(t)) {",
      "          if (op.direction === 'up' && t.previousElementSibling && !isUiNode(t.previousElementSibling)) {",
      "            t.parentElement.insertBefore(t, t.previousElementSibling);",
      "          } else if (op.direction === 'down' && t.nextElementSibling && !isUiNode(t.nextElementSibling)) {",
      "            t.parentElement.insertBefore(t.nextElementSibling, t);",
      "          }",
      "          lastNode = t;",
      "        }",
      "      });",
      "      reattachOverlays();",
      "      if (lastNode && document.contains(lastNode)) {",
      "        selectedEl = lastNode;",
      "        try { lastNode.scrollIntoView({ behavior: 'smooth', block: 'center' }); } catch (_) {}",
      "      }",
      "      refreshBoxes();",
      "      post('nm-builder:mutated', {",
      "        element: selectedEl ? getElementInfo(selectedEl) : null,",
      "        blocks: collectSummary(),",
      "        undoCount: undoStack.length",
      "      });",
      "      return;",
      "    }",
      "    if (d.type === 'nm-builder:add-block') {",
      "      pushUndo();",
      "      var node = createBlockNode(d.block || {});",
      "      var host = document.querySelector('main') || document.body;",
      "      var foot = host.querySelector('footer');",
      "      if (d.block && d.block.type === 'footer') host.appendChild(node);",
      "      else if (foot && foot.parentNode === host) host.insertBefore(node, foot);",
      "      else host.appendChild(node);",
      "      reattachOverlays();",
      "      selectedEl = node;",
      "      try { node.scrollIntoView({ behavior: 'smooth', block: 'center' }); } catch (_) {}",
      "      refreshBoxes();",
      "      post('nm-builder:mutated', { element: getElementInfo(node), blocks: collectSummary(), undoCount: undoStack.length });",
      "      return;",
      "    }",
      "    var target = null;",
      "    if (d.selector) { try { target = document.querySelector(d.selector); } catch (_) {} }",
      "    if (!target && selectedEl && document.contains(selectedEl)) target = selectedEl;",
      "    if (!target || isUiNode(target)) return;",
      "    if (d.type === 'nm-builder:set-text') {",
      "      pushUndo();",
      "      target.textContent = String(d.text || '');",
      "      selectedEl = target;",
      "      refreshBoxes();",
      "      post('nm-builder:mutated', { element: getElementInfo(target), blocks: collectSummary(), undoCount: undoStack.length });",
      "    } else if (d.type === 'nm-builder:set-style') {",
      "      pushUndo();",
      "      var st = d.style || {};",
      "      if (st.color) target.style.color = st.color;",
      "      if (st.backgroundColor || st.background) applyBuilderBackground(target, st.backgroundColor || st.background);",
      "      if (st.fontSize) target.style.fontSize = st.fontSize;",
      "      selectedEl = target;",
      "      refreshBoxes();",
      "      post('nm-builder:mutated', { element: getElementInfo(target), blocks: collectSummary(), undoCount: undoStack.length });",
      "    } else if (d.type === 'nm-builder:set-attr') {",
      "      pushUndo();",
      "      if (d.attr === 'alt') target.setAttribute('alt', String(d.val || ''));",
      "      selectedEl = target;",
      "      refreshBoxes();",
      "      post('nm-builder:mutated', { element: getElementInfo(target), blocks: collectSummary(), undoCount: undoStack.length });",
      "    } else if (d.type === 'nm-builder:move') {",
      "      var parent = target.parentElement;",
      "      if (!parent) return;",
      "      if (d.dir === 'up') {",
      "        var prev = target.previousElementSibling;",
      "        while (prev && prev.hasAttribute('data-nm-builder-ui')) prev = prev.previousElementSibling;",
      "        if (prev) { pushUndo(); parent.insertBefore(target, prev); }",
      "      } else {",
      "        var next = target.nextElementSibling;",
      "        while (next && next.hasAttribute('data-nm-builder-ui')) next = next.nextElementSibling;",
      "        if (next) { pushUndo(); parent.insertBefore(next, target); }",
      "      }",
      "      selectedEl = target;",
      "      refreshBoxes();",
      "      post('nm-builder:mutated', { element: getElementInfo(target), blocks: collectSummary(), undoCount: undoStack.length });",
      "    } else if (d.type === 'nm-builder:duplicate') {",
      "      pushUndo();",
      "      var clone = target.cloneNode(true);",
      "      clone.removeAttribute('id');",
      "      clone.removeAttribute('data-nm-builder-id');",
      "      clone.querySelectorAll('[data-nm-builder-id]').forEach(function(n){ n.removeAttribute('data-nm-builder-id'); });",
      "      clone.setAttribute('data-nm-block', 'nm-dup-' + (blockCounter++));",
      "      target.parentElement.insertBefore(clone, target.nextSibling);",
      "      selectedEl = clone;",
      "      refreshBoxes();",
      "      post('nm-builder:mutated', { element: getElementInfo(clone), blocks: collectSummary(), undoCount: undoStack.length });",
      "    } else if (d.type === 'nm-builder:delete') {",
      "      pushUndo();",
      "      target.remove();",
      "      selectedEl = null;",
      "      hoveredEl = null;",
      "      refreshBoxes();",
      "      post('nm-builder:mutated', { element: null, blocks: collectSummary(), undoCount: undoStack.length });",
      "    }",
      "  });",
      "  post('nm-builder:ready', { blocks: collectSummary(), undoCount: 0 });",
      "})();"
    ].join("\n");

    const scriptTag = '<script data-nm-builder="1">\n' + scriptBody + '\n</' + 'script>';
    let html = String(rawHtml || "");
    if (baseTag) {
      if (/<head\b[^>]*>/i.test(html)) {
        html = html.replace(/<head\b[^>]*>/i, function (m) { return m + "\n  " + baseTag; });
      } else {
        html = baseTag + "\n" + html;
      }
    }
    if (/<\/body>/i.test(html)) {
      html = html.replace(/<\/body>/i, scriptTag + "\n</body>");
    } else {
      html += "\n" + scriptTag;
    }
    return html;
  }

  const replayableActions = new Set([
    "nm-builder:set-text", "nm-builder:set-style", "nm-builder:set-attr", "nm-builder:add-block",
    "nm-builder:move", "nm-builder:duplicate", "nm-builder:delete",
  ]);

  function postToIframe(msg, remember = false) {
    if (remember && bState.changes.length) {
      bState.changes[bState.changes.length - 1].action = msg;
    }
    const iframe = document.getElementById("previewIframe");
    if (!iframe || !iframe.contentWindow) return;
    iframe.contentWindow.postMessage(Object.assign({ token: TOKEN }, msg), "*");
  }

  // Стабильный идентификатор блока: CSS-селектор с :nth-of-type меняется после перемещения,
  // поэтому один и тот же блок узнаём по data-nm-builder-id, а без него по цепочке селекторов.
  function moveDirection(change) {
    if (!change) return 0;
    const isMove = change.kind === "move" || (change.aiOperation && change.aiOperation.op === "move");
    if (!isMove) return 0;
    const text = String(change.summary || "");
    if (/выше|вверх/.test(text)) return -1;
    if (/ниже|вниз/.test(text)) return 1;
    const dir = change.aiOperation && change.aiOperation.direction;
    if (dir === "up") return -1;
    if (dir === "down") return 1;
    return 0;
  }

  function sameMovedBlock(prev, next) {
    if (prev.builderId && next.builderId && prev.builderId === next.builderId) return true;
    // После «Отменить» разметка восстанавливается из снимка, и блок может получить новый id,
    // поэтому дополнительно сверяем селектор после предыдущего перемещения.
    if (prev.selectorAfter && prev.selectorAfter === next.selector) return true;
    if (prev.builderId && next.builderId) return false;
    return Boolean(prev.selector) && prev.selector === next.selector;
  }

  function pluralPositions(n) {
    const mod10 = n % 10;
    const mod100 = n % 100;
    if (mod10 === 1 && mod100 !== 11) return "позицию";
    if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return "позиции";
    return "позиций";
  }

  function compactChanges(changes) {
    const out = [];
    let group = null;
    function flush() {
      if (!group) return;
      const net = group.net;
      if (net !== 0) {
        const n = Math.abs(net);
        const merged = Object.assign({}, group.last);
        merged.selector = group.last.selectorAfter || group.last.selector;
        merged.summary = "Блок перемещён " + (net < 0 ? "выше" : "ниже") +
          (n > 1 ? " (на " + n + " " + pluralPositions(n) + ")" : "");
        merged.moveCount = group.count;
        out.push(merged);
      }
      group = null;
    }
    (changes || []).forEach(function (c) {
      const dir = moveDirection(c);
      if (!dir) {
        flush();
        out.push(c);
        return;
      }
      if (group && sameMovedBlock(group.last, c)) {
        group.net += dir;
        group.count += 1;
        group.last = c;
        return;
      }
      flush();
      group = { net: dir, count: 1, last: c };
    });
    flush();
    return coalescePropertyChanges(out);
  }

  // Повторные правки одного свойства одного элемента (текст, фон, цвет текста, размер шрифта)
  // склеиваются в одну итоговую: от первого «было» до последнего «стало».
  // Полная история bState.changes не меняется, поэтому «Отменить» откатывает по одному шагу.
  function propertyEditKey(change) {
    if (!change || change.aiOperation || change.action) return "";
    const summary = String(change.summary || "");
    let prop = "";
    if (change.kind === "text" && summary === "Изменён текст") prop = "text";
    else if (change.kind === "style" && summary.indexOf("Цвет фона") === 0) prop = "bg";
    else if (change.kind === "style" && summary.indexOf("Цвет текста") === 0) prop = "color";
    else if (change.kind === "style" && summary.indexOf("Размер шрифта") === 0) prop = "font";
    if (!prop) return "";
    return (change.builderId ? "id:" + change.builderId : "sel:" + (change.selector || "")) + "|" + prop;
  }

  function isStructuralChange(change) {
    if (!change) return false;
    if (["delete", "duplicate", "add", "reorder"].indexOf(change.kind) !== -1) return true;
    const op = change.aiOperation && change.aiOperation.op;
    return ["delete", "duplicate", "add", "add-block", "reorder"].indexOf(op) !== -1;
  }

  function coalescePropertyChanges(changes) {
    const out = [];
    const open = new Map();
    function closeElement(change) {
      const keys = [];
      if (change.builderId) keys.push("id:" + change.builderId + "|");
      if (change.selector) keys.push("sel:" + change.selector + "|");
      if (change.selectorAfter) keys.push("sel:" + change.selectorAfter + "|");
      Array.from(open.keys()).forEach(function (k) {
        if (keys.some(function (prefix) { return k.indexOf(prefix) === 0; })) open.delete(k);
      });
    }
    (changes || []).forEach(function (c) {
      if (isStructuralChange(c)) {
        closeElement(c);
        out.push(c);
        return;
      }
      const key = propertyEditKey(c);
      if (!key) {
        out.push(c);
        return;
      }
      if (open.has(key)) {
        const idx = open.get(key);
        const merged = Object.assign({}, out[idx]);
        merged.after = c.after;
        merged.summary = c.summary;
        if (String(merged.after == null ? "" : merged.after) === String(merged.before == null ? "" : merged.before)) {
          out.splice(idx, 1);
          open.delete(key);
          open.forEach(function (v, k) { if (v > idx) open.set(k, v - 1); });
        } else {
          out[idx] = merged;
        }
        return;
      }
      if (c.before && String(c.after == null ? "" : c.after) === String(c.before)) return;
      open.set(key, out.length);
      out.push(Object.assign({}, c));
    });
    return out;
  }

  function visibleChanges() {
    return compactChanges(bState.changes);
  }

  function recordChange(selector, kind, summary, before, after, builderId) {
    bState.changes.push({
      id: Date.now() + "-" + Math.random().toString(36).slice(2, 6),
      selector: selector || "body",
      builderId: builderId || "",
      kind: kind,
      summary: summary,
      before: String(before || "").slice(0, 2000),
      after: String(after || "").slice(0, 2000),
    });
  }

  function scheduleProactiveHints() {
    if (hintTimer) clearTimeout(hintTimer);
    hintTimer = setTimeout(function () {
      fetchProactiveHints();
    }, 260);
  }

  function abortIf(ctrl) {
    if (ctrl) {
      try { ctrl.abort(); } catch (_) {}
    }
    return null;
  }

  function mergeHintsUnique(primary, secondary) {
    const seen = new Set();
    const out = [];
    (primary || []).concat(secondary || []).forEach(function (item) {
      if (!item || !item.id || bState.dismissedHintIds.has(item.id) || seen.has(item.id)) return;
      seen.add(item.id);
      out.push(item);
    });
    return out.slice(0, 6);
  }

  async function fetchAiStatus(fresh) {
    if (!hostApi || !hostApi.api) return;
    try {
      const res = await hostApi.api("/api/constructor/status" + (fresh ? "?fresh=1" : ""));
      if (res && res.ok) {
        bState.aiStatus = {
          checked: true,
          connected: !!res.connected,
          model: res.model || "",
          mode: res.mode || (res.connected ? "ai" : "template"),
          label: res.label || (res.connected ? "ИИ подключён" : "ИИ не подключён (режим шаблонов)"),
          reason: res.reason || "",
        };
      }
    } catch (_) {
      bState.aiStatus = {
        checked: true,
        connected: false,
        model: "",
        mode: "template",
        label: "ИИ не подключён (режим шаблонов)",
        reason: "",
      };
    }
    renderPanel();
  }

  async function fetchProactiveHints(includeAI = false) {
    if (!hostApi || !bState.active) return;
    hintsAbort = abortIf(hintsAbort);
    const seq = ++hintsSeq;
    const basePayload = {
      kind: "page_review",
      site_id: bState.siteId,
      blocks_summary: bState.blocksSummary,
      page_title: bState.generatedPage ? bState.generatedPage.page_title : bState.pageFile,
      api_config: hostApi.getApiConfig ? hostApi.getApiConfig() : undefined,
    };

    // Этап 1: мгновенно показываем проверки по правилам
    bState.hintsLoading = bState.hints.length === 0;
    bState.hintsAiLoading = false;
    renderPanel();
    let ruleTips = [];
    try {
      const ruleRes = await hostApi.api("/api/constructor/hint", {
        method: "POST",
        body: JSON.stringify(Object.assign({}, basePayload, { hints_mode: "rules" })),
      });
      if (seq !== hintsSeq || !bState.active) return;
      ruleTips = (ruleRes.suggestions || []).filter(function (s) { return !bState.dismissedHintIds.has(s.id); });
      bState.hints = ruleTips;
      bState.hintsNote = ruleRes.note || "Проверки по правилам";
    } catch (_) {
      if (seq !== hintsSeq) return;
      bState.hintsNote = "Не удалось загрузить подсказки";
    } finally {
      if (seq === hintsSeq) {
        bState.hintsLoading = false;
        renderPanel();
      }
    }

    // Keep the Ollama queue for explicit requests.
    if (!includeAI || seq !== hintsSeq || !bState.active) return;
    if (!bState.aiStatus.connected) {
      bState.hintsNote = "Подсказки по правилам, ИИ не подключён";
      renderPanel();
      return;
    }
    hintsAbort = new AbortController();
    bState.hintsAiLoading = true;
    renderPanel();
    try {
      const aiRes = await hostApi.api("/api/constructor/hint", {
        method: "POST",
        signal: hintsAbort.signal,
        body: JSON.stringify(Object.assign({}, basePayload, { hints_mode: "llm" })),
      });
      if (seq !== hintsSeq || !bState.active) return;
      const aiTips = (aiRes.suggestions || []).filter(function (s) { return !bState.dismissedHintIds.has(s.id); });
      if (aiTips.length) {
        bState.hints = mergeHintsUnique(aiTips, ruleTips);
      }
      if (aiRes.note) bState.hintsNote = aiRes.note;
    } catch (err) {
      if (seq !== hintsSeq) return;
      if (err && err.name === "AbortError") {
        bState.hintsNote = "Подсказки ИИ отменены, показаны проверки по правилам";
      }
    } finally {
      if (seq === hintsSeq) {
        bState.hintsAiLoading = false;
        hintsAbort = null;
        renderPanel();
      }
    }
  }

  async function fetchBlockHints(kind) {
    if (!hostApi || !bState.selected) return;
    blockHintsAbort = abortIf(blockHintsAbort);
    const seq = ++blockHintsSeq;
    const basePayload = {
      kind: kind,
      block: bState.selected,
      blocks_summary: bState.blocksSummary,
      api_config: hostApi.getApiConfig ? hostApi.getApiConfig() : undefined,
    };

    // Этап 1: быстрые подсказки по правилам
    bState.blockHintsLoading = true;
    bState.blockHintsAiLoading = false;
    bState.blockHints = [];
    renderPanel();
    let ruleTips = [];
    try {
      const ruleRes = await hostApi.api("/api/constructor/hint", {
        method: "POST",
        body: JSON.stringify(Object.assign({}, basePayload, { hints_mode: "rules" })),
      });
      if (seq !== blockHintsSeq || !bState.active) return;
      ruleTips = ruleRes.suggestions || [];
      bState.blockHints = ruleTips;
      bState.blockHintsNote = ruleRes.note || "Проверки по правилам";
    } catch (_) {
      if (seq === blockHintsSeq) hostApi.toast("Не удалось получить подсказки для блока", "error");
    } finally {
      if (seq === blockHintsSeq) {
        bState.blockHintsLoading = false;
        renderPanel();
      }
    }

    // Этап 2: советы ИИ только если модель реально подключена
    if (!bState.aiStatus.connected) {
      bState.blockHintsNote = "Подсказки по правилам, ИИ не подключён";
      renderPanel();
      return;
    }
    blockHintsAbort = new AbortController();
    bState.blockHintsAiLoading = true;
    renderPanel();
    try {
      const aiRes = await hostApi.api("/api/constructor/hint", {
        method: "POST",
        signal: blockHintsAbort.signal,
        body: JSON.stringify(Object.assign({}, basePayload, { hints_mode: "llm" })),
      });
      if (seq !== blockHintsSeq || !bState.active) return;
      const aiTips = aiRes.suggestions || [];
      if (aiTips.length) {
        bState.blockHints = mergeHintsUnique(aiTips, ruleTips);
      }
      if (aiRes.note) bState.blockHintsNote = aiRes.note;
    } catch (err) {
      if (seq !== blockHintsSeq) return;
      if (err && err.name === "AbortError") {
        bState.blockHintsNote = "Запрос к ИИ отменён";
      }
    } finally {
      if (seq === blockHintsSeq) {
        bState.blockHintsAiLoading = false;
        blockHintsAbort = null;
        renderPanel();
      }
    }
  }

  function applySuggestion(s) {
    if (!s) return;
    if (s.action === "set_text") {
      const block = bState.blocksSummary.find((item) => item.selector === s.selector);
      recordChange(s.selector, "text", "Подсказка: " + s.title, block?.text || "", s.value);
      postToIframe({ type: "nm-builder:set-text", selector: s.selector, text: s.value }, true);
    } else if (s.action === "set_style") {
      recordChange(s.selector, "style", "Подсказка: " + s.title, "", JSON.stringify(s.value));
      postToIframe({ type: "nm-builder:set-style", selector: s.selector, style: s.value }, true);
    } else if (s.action === "set_attr") {
      recordChange(s.selector, "attr", "Подсказка: " + s.title, "", s.value.attr + '="' + s.value.val + '"');
      postToIframe({ type: "nm-builder:set-attr", selector: s.selector, attr: s.value.attr, val: s.value.val }, true);
    } else if (s.action === "add_block") {
      recordChange("body", "add", "Добавлен блок (" + s.value.type + ") по подсказке", "", s.title);
      postToIframe({ type: "nm-builder:add-block", block: s.value }, true);
    }
    if (s.id) bState.dismissedHintIds.add(s.id);
    bState.hints = bState.hints.filter(function (x) { return x.id !== s.id; });
    bState.blockHints = bState.blockHints.filter(function (x) { return x.id !== s.id; });
    if (hostApi && hostApi.api) {
      hostApi.api("/api/constructor/log-hint", {
        method: "POST",
        body: JSON.stringify({ site_id: bState.siteId, title: s.title, selector: s.selector || "" }),
      }).catch(function () {});
    }
    hostApi.toast("Правка применена в превью", "success");
    renderPanel();
  }

  async function handleChatSend(overrideText) {
    const q = (typeof overrideText === "string" ? overrideText : bState.chatInput).trim();
    if (!q || bState.chatLoading) return;
    bState.chatMessages.push({ role: "user", text: q });
    bState.chatInput = "";
    chatAbort = abortIf(chatAbort);
    chatAbort = new AbortController();
    bState.chatLoading = true;
    renderPanel();
    try {
      const hist = bState.chatMessages.slice(-6).map(function (m) {
        return { role: m.role, text: m.text };
      });
      const res = await hostApi.api("/api/constructor/chat", {
        method: "POST",
        signal: chatAbort.signal,
        body: JSON.stringify({
          site_id: bState.siteId,
          page_file: bState.pageFile,
          message: q,
          selected: bState.selected,
          selected_elements: bState.selectedList,
          blocks_summary: bState.blocksSummary,
          history: hist,
          api_config: hostApi.getApiConfig ? hostApi.getApiConfig() : undefined,
        }),
      });
      if (res.ai_status) {
        bState.aiStatus = Object.assign({ checked: true }, res.ai_status);
      } else if (res.used_fallback) {
        bState.aiStatus.connected = false;
        bState.aiStatus.mode = "template";
        bState.aiStatus.label = "ИИ не подключён (режим шаблонов)";
      }

      if (res.intent === "edit" && Array.isArray(res.operations) && res.operations.length) {
        postToIframe({ type: "nm-builder:apply-ops", operations: res.operations });
        res.operations.forEach(function (op) {
          if (op.target_selector === "__SELECTED__" && bState.selected) {
            op = Object.assign({}, op, { target_selector: bState.selected.selector });
          }
          const opTargetsSelected = bState.selected && (!op.target_selector || op.target_selector === bState.selected.selector);
          recordChange(
            op.target_selector || "body",
            op.op,
            op.summary || ("Правка ИИ: " + op.op),
            "",
            op.text || (op.block && (op.block.text || op.block.title)) || (op.style ? JSON.stringify(op.style) : ""),
            opTargetsSelected ? bState.selected.builderId : ""
          );
          bState.changes[bState.changes.length - 1].aiOperation = op;
        });
        bState.chatMessages.push({
          role: "bot",
          response_ms: res.response_ms,
          intent: "edit",
          text: res.reply || "Правка применена.",
          operations: res.operations,
          opsCount: res.operations.length,
          used_fallback: !!res.used_fallback,
          fallback_label: res.fallback_label || (res.used_fallback ? "Ответ по шаблону, ИИ не подключён" : ""),
          canUndo: true,
          undone: false,
        });
        hostApi.toast("Правка применена в превью", "success");
      } else {
        bState.chatMessages.push({
          role: "bot",
          response_ms: res.response_ms,
          intent: res.intent || "question",
          text: res.reply || "Готово.",
          proposed_change: res.proposed_change || null,
          used_fallback: !!res.used_fallback,
          fallback_label: res.fallback_label || (res.used_fallback ? "Ответ по шаблону, ИИ не подключён" : ""),
        });
      }
      saveDraftSilent();
    } catch (e) {
      if (e && e.name === "AbortError") {
        bState.chatMessages.push({ role: "bot", intent: "question", text: "Запрос отменён." });
      } else {
        bState.chatMessages.push({
          role: "bot",
          intent: "question",
          text: (e && e.message) || "Не удалось выполнить запрос.",
        });
      }
    } finally {
      bState.chatLoading = false;
      chatAbort = null;
      renderPanel();
    }
  }

  function undoAiChatEdit(msgIdx) {
    const msg = bState.chatMessages[msgIdx];
    if (!msg || !msg.canUndo || msg.undone) return;
    postToIframe({ type: "nm-builder:undo" });
    const cnt = msg.opsCount || (msg.operations ? msg.operations.length : 1);
    if (bState.changes.length >= cnt) {
      bState.changes.splice(bState.changes.length - cnt, cnt);
    }
    msg.undone = true;
    msg.canUndo = false;
    hostApi.toast("Правка отменена", "info");
    saveDraftSilent();
    renderPanel();
  }

  function saveDraftSilent() {
    if (!hostApi || !hostApi.api) return;
    hostApi.api("/api/constructor/draft", {
      method: "PUT",
      body: JSON.stringify({
        site_id: bState.siteId,
        page_file: bState.pageFile,
        changes: bState.changes,
        generated_page: bState.generatedPage,
        chat_history: bState.chatMessages.slice(-40),
      }),
    }).catch(function () {});
  }

  async function saveDraft() {
    try {
      const res = await hostApi.api("/api/constructor/draft", {
        method: "PUT",
        body: JSON.stringify({
          site_id: bState.siteId,
          page_file: bState.pageFile,
          changes: bState.changes,
          generated_page: bState.generatedPage,
          chat_history: bState.chatMessages.slice(-40),
        }),
      });
      bState.savedDraft = res.draft || null;
      hostApi.toast("Черновик сохранён в базе данных", "success");
    } catch (e) {
      hostApi.toast("Не удалось сохранить черновик: " + (e && e.message ? e.message : "ошибка"), "error");
    }
  }

  async function loadSavedDraft() {
    try {
      const { siteId, pageFile } = bState;
      const url = "/api/constructor/draft?site_id=" + encodeURIComponent(siteId) + "&page=" + encodeURIComponent(pageFile);
      const res = await hostApi.api(url);
      if (!bState.active || bState.siteId !== siteId || bState.pageFile !== pageFile) return;
      const d = res && res.draft;
      if (d && Array.isArray(d.chat_history) && d.chat_history.length && !bState.chatMessages.length) {
        bState.chatMessages = d.chat_history.slice(-40);
      }
      if (d && ((Array.isArray(d.changes) && d.changes.length) || d.generated_page)) {
        bState.savedDraft = d;
        bState.draftNoticeDismissed = false;
        renderPanel();
      } else {
        bState.savedDraft = null;
      }
    } catch (_) {
      bState.savedDraft = null;
    }
  }

  const addTemplates = {
    heading: { type: "heading", text: "Новый заголовок раздела", color: "#0f172a", bg_color: "#ffffff" },
    text: { type: "text", text: "Короткий абзац с описанием. Кликните, чтобы отредактировать.", color: "#334155", bg_color: "#ffffff" },
    button: { type: "button", text: "Оставить заявку", color: "#ffffff", bg_color: "#0b67f5" },
    image: { type: "image", caption: "Фотография или схема", alt: "Иллюстрация раздела", color: "#334155", bg_color: "#f8fafc" },
    form: { type: "form", title: "Запись на занятие", fields: ["Ваше имя", "Телефон или Telegram"], button_text: "Записаться", color: "#0f172a", bg_color: "#f8fafc" },
    footer: { type: "footer", text: "Контакты: +7 (3822) 55-12-34 · info@example.ru · 2026", color: "#475569", bg_color: "#f1f5f9" },
  };

  function restoreSavedDraft() {
    const d = bState.savedDraft;
    if (!d) return;
    bState.generatedPage = d.generated_page || null;
    bState.changes = Array.isArray(d.changes) ? d.changes.slice() : [];
    bState.replayOnReady = true;
    const iframe = document.getElementById("previewIframe");
    if (iframe) {
      iframe.removeAttribute("data-builder-url");
      loadIframeForBuilder(bState.sourceUrl || iframe.getAttribute("data-preview-url"));
    }
    if (Array.isArray(d.chat_history) && d.chat_history.length) {
      bState.chatMessages = d.chat_history.slice(-40);
    }
    bState.draftNoticeDismissed = true;

    renderPanel();
  }

  function replayDraft() {
    bState.replayOnReady = false;
    let skipped = 0;
    for (const change of bState.changes) {
      const selector = change.selector;
      if (change.action && replayableActions.has(change.action.type)) {
        postToIframe(change.action);
      } else if (change.aiOperation) {
        postToIframe({ type: "nm-builder:apply-ops", operations: [change.aiOperation] });
      } else if (change.kind === "text") {
        postToIframe({ type: "nm-builder:set-text", selector, text: change.after });
      } else if (change.kind === "add" && change.summary.startsWith("Добавлен блок: ")) {
        const block = addTemplates[change.summary.slice("Добавлен блок: ".length)];
        if (block) postToIframe({ type: "nm-builder:add-block", block });
        else skipped += 1;
      } else if (change.kind === "reorder" && change.after.includes("|")) {
        const [position, targetSelector] = change.after.split("|");
        postToIframe({ type: "nm-builder:reorder", sourceSelector: selector, position, targetSelector });
      } else {
        skipped += 1;
      }
    }
    hostApi.toast(skipped ? "В старом черновике не сохранились данные для части правок." : "Черновик восстановлен", skipped ? "info" : "success");
  }

  async function clearSavedDraft() {
    if (!window.confirm("Удалить сохранённый черновик?")) return;
    try {
      await hostApi.api("/api/constructor/draft", {
        method: "PUT",
        body: JSON.stringify({ site_id: bState.siteId, page_file: bState.pageFile, clear: true }),
      });
    } catch (_) {
      hostApi.toast("Не удалось удалить черновик", "error");
      return;
    }
    bState.savedDraft = null;
    bState.draftNoticeDismissed = true;
    hostApi.toast("Черновик удалён", "info");
    renderPanel();
  }

  function buildTaskDescription() {
    const lines = [];
    if (bState.generatedPage) {
      lines.push("Конструктор сайтов: новая страница «" + bState.generatedPage.page_title + "» (файл " + bState.pageFile + ").");
    } else {
      lines.push("Конструктор сайтов: правки на странице " + bState.pageFile + ".");
    }
    const taskChanges = visibleChanges();
    if (taskChanges.length) {
      lines.push("Список изменений:");
      taskChanges.forEach(function (c, i) {
        let row = (i + 1) + ". [" + c.selector + "] " + c.summary;
        if (c.before && c.after) row += ' (было: "' + c.before + '" -> стало: "' + c.after + '")';
        else if (c.after) row += " (" + c.after + ")";
        lines.push(row);
      });
    }
    return lines.join("\n");
  }

  async function handleSendAsTask() {
    if (!bState.changes.length || (!visibleChanges().length && !bState.generatedPage)) {
      hostApi.toast("Сначала внесите хотя бы одно изменение", "info");
      return;
    }
    const text = buildTaskDescription();
    if (hostApi && typeof hostApi.onSendTask === "function") {
      await hostApi.onSendTask(text);
      bState.changes = [];
      bState.generatedPage = null;
      bState.selected = null;
      bState.active = false;
    }
  }

  function loadIframeForBuilder(url, retryOpts) {
    const opts = retryOpts || {};
    const iframe = document.getElementById("previewIframe");
    if (!iframe || !url) return;
    if (bState.generatedPage) {
      const marker = "generated://" + bState.generatedPage.page_title;
      if (iframe.getAttribute("data-builder-url") !== marker) {
        const html = buildGeneratedPageHtml(bState.generatedPage.page_title, bState.generatedPage.blocks);
        iframe.removeAttribute("src");
        iframe.setAttribute("data-builder-url", marker);
        bState.iframeReady = false;
        iframe.srcdoc = buildBuilderInjectedHtml(html, "", TOKEN);
        renderPanel();
      }
      return;
    }
    if (iframe.getAttribute("data-builder-url") === url && iframe.hasAttribute("srcdoc")) {
      return;
    }
    bState.iframeReady = false;
    if (bState.sourceUrl === url && bState.changes.length) bState.replayOnReady = true;
    renderPanel();
    if (bState.pendingUrl === url && bState.pendingIframe === iframe) return;
    const baseUrl = new URL(url, window.location.origin).href;
    if (builderHtmlCache.has(url)) {
      const cached = builderHtmlCache.get(url);
      bState.originalHtml = cached;
      bState.sourceUrl = url;
      iframe.removeAttribute("src");
      iframe.setAttribute("data-builder-url", url);
      iframe.srcdoc = buildBuilderInjectedHtml(cached, baseUrl, TOKEN);
      return;
    }
    const seq = ++fetchSeq;
    bState.pendingUrl = url;
    bState.pendingIframe = iframe;
    fetch(url, { credentials: "same-origin" })
      .then(function (r) {
        if (r.status === 401 && !opts._demoRetried && hostApi && typeof hostApi.ensureDemoSession === "function") {
          return hostApi.ensureDemoSession().then(function (recovered) {
            if (recovered && seq === fetchSeq && bState.active) {
              bState.pendingUrl = null;
              bState.pendingIframe = null;
              loadIframeForBuilder(url, { _demoRetried: true });
              return null;
            }
            throw new Error("HTTP 401");
          });
        }
        const ct = (r.headers && r.headers.get("content-type")) || "";
        if (!r.ok || ct.toLowerCase().includes("application/json")) {
          throw new Error("HTTP " + r.status);
        }
        return r.text();
      })
      .then(function (rawHtml) {
        if (rawHtml === null) return;
        builderHtmlCache.set(url, rawHtml);
        if (seq !== fetchSeq || !bState.active) return;
        const curIframe = document.getElementById("previewIframe");
        if (!curIframe) return;
        const expectedUrl = curIframe.getAttribute("data-preview-url") || "";
        if (expectedUrl && expectedUrl !== url) return;
        bState.originalHtml = rawHtml;
        bState.sourceUrl = url;
        curIframe.removeAttribute("src");
        curIframe.setAttribute("data-builder-url", url);
        curIframe.srcdoc = buildBuilderInjectedHtml(rawHtml, baseUrl, TOKEN);
      })
      .catch(function () {
        if (seq !== fetchSeq) return;
        if (hostApi) hostApi.toast("Не удалось загрузить страницу в конструктор", "error");
      })
      .finally(function () {
        if (seq === fetchSeq) {
          bState.pendingUrl = null;
          bState.pendingIframe = null;
        }
      });
  }

  function resetAllChanges() {
    bState.changes = [];
    bState.selected = null;
    bState.selectedList = [];
    bState.generatedPage = null;
    bState.blockHints = [];
    bState.dismissedHintIds.clear();
    bState.undoCount = 0;
    const iframe = document.getElementById("previewIframe");
    if (iframe) iframe.removeAttribute("data-builder-url");
    if (bState.sourceUrl) loadIframeForBuilder(bState.sourceUrl);
    if (hostApi) hostApi.toast("Все изменения сброшены", "info");
    renderPanel();
  }

  function captureBuilderScroll(root) {
    const map = {};
    root.querySelectorAll("[data-scroll-key]").forEach(function (el) {
      const k = el.getAttribute("data-scroll-key");
      if (!k) return;
      map[k] = {
        top: el.scrollTop,
        left: el.scrollLeft,
        scrollHeight: el.scrollHeight,
        atBottom: (el.scrollHeight - el.scrollTop - el.clientHeight) < 40,
      };
    });
    let focusInfo = null;
    const active = document.activeElement;
    if (active && root.contains(active) && active.id) {
      focusInfo = { id: active.id, start: null, end: null };
      const tag = (active.tagName || "").toLowerCase();
      if (tag === "textarea" || (tag === "input" && /^(text|search|email|password|url|tel|number)$/i.test(active.type || "text"))) {
        try { focusInfo.start = active.selectionStart; focusInfo.end = active.selectionEnd; } catch (_) {}
      }
    }
    return { map: map, focusInfo: focusInfo, winX: window.scrollX, winY: window.scrollY };
  }

  function restoreBuilderScroll(root, saved) {
    if (!saved) return;
    if (saved.focusInfo && saved.focusInfo.id) {
      const t = root.querySelector("#" + saved.focusInfo.id);
      if (t && !t.disabled) {
        try { t.focus({ preventScroll: true }); } catch (_) {}
        if (saved.focusInfo.start !== null && typeof t.setSelectionRange === "function") {
          try { t.setSelectionRange(saved.focusInfo.start, saved.focusInfo.end); } catch (_) {}
        }
      }
    }
    const apply = function () {
      root.querySelectorAll("[data-scroll-key]").forEach(function (el) {
        const k = el.getAttribute("data-scroll-key");
        const pos = saved.map[k];
        if (!pos) return;
        if (k === "builder-chat-log" && pos.atBottom && el.scrollHeight > pos.scrollHeight + 4) {
          el.scrollTop = el.scrollHeight;
        } else {
          el.scrollTop = pos.top;
          el.scrollLeft = pos.left;
        }
      });
      window.scrollTo(saved.winX, saved.winY);
    };
    apply();
    requestAnimationFrame(apply);
  }

  function colorPickerBusy(root) {
    const active = document.activeElement;
    if (!active || !root || !root.contains(active)) return false;
    return active.id === "bdBgInput" || active.id === "bdColorInput";
  }

  function renderPanel() {
    const root = document.getElementById("builderPanelRoot");
    if (!root) return;
    // Пока открыт выбор цвета, перерисовка панели уничтожает input и выбранный цвет фона теряется.
    if (bState.active && !bState.colorCommitRender && colorPickerBusy(root)) {
      bState.deferPanelRender = true;
      return;
    }
    bState.colorCommitRender = false;
    bState.deferPanelRender = false;
    if (!bState.active) {
      root.innerHTML = "";
      return;
    }
    if (!bState.iframeReady) {
      root.innerHTML = '<div class="builder-section"><span class="builder-muted">Загрузка страницы…</span></div>';
      return;
    }
    const savedBuilderScroll = captureBuilderScroll(root);

    const sel = bState.selected;
    const selColorHex = sel ? rgbToHex(sel.color) : "#0f172a";
    const selBgHex = sel ? rgbToHex(sel.bgColor) : "#ffffff";

    const hintsHtml = bState.hintsLoading
      ? '<div class="builder-muted">Проверяю страницу...</div>'
      : bState.hints.length
        ? bState.hints.map(function (h) {
            return (
              '<div class="builder-hint-row" data-hint-id="' + esc(h.id) + '">' +
                '<div class="builder-hint-title">' + esc(h.title) + '</div>' +
                (h.reason ? '<div class="builder-hint-reason">' + esc(h.reason) + '</div>' : '') +
                '<div class="builder-hint-actions">' +
                  '<button type="button" class="btn btn-primary btn-xs" data-apply-hint="' + esc(h.id) + '">Применить</button>' +
                  '<button type="button" class="btn btn-outline btn-xs" data-dismiss-hint="' + esc(h.id) + '">Скрыть</button>' +
                '</div>' +
              '</div>'
            );
          }).join("")
        : '<div class="builder-muted">Замечаний нет, страница выглядит аккуратно.</div>';

    let tabBody = "";

    if (bState.tab === "block") {
      tabBody =
        '<div class="builder-section">' +
        (sel
          ? '<div class="builder-sel-meta">Выбран блок' + (sel.text ? ': ' + esc(sel.text.slice(0, 60)) : '') + '</div>' +
            '<label class="builder-label" for="bdTextInput">Текст блока</label>' +
            '<textarea id="bdTextInput" class="builder-textarea" rows="3">' + esc(sel.text) + '</textarea>' +
            '<div class="builder-row-actions">' +
              '<button type="button" class="btn btn-primary btn-xs" id="btnBdApplyText">Применить текст</button>' +
              '<button type="button" class="btn btn-outline btn-xs" id="btnBdMoveUp"' + (sel.canMoveUp ? '' : ' disabled') + '>Выше</button>' +
              '<button type="button" class="btn btn-outline btn-xs" id="btnBdMoveDown"' + (sel.canMoveDown ? '' : ' disabled') + '>Ниже</button>' +
              '<button type="button" class="btn btn-outline btn-xs" id="btnBdDuplicate">Дубль</button>' +
              '<button type="button" class="btn btn-danger-outline btn-xs" id="btnBdDelete">Удалить</button>' +
            '</div>' +
            '<div class="builder-colors-row">' +
              '<label class="builder-color-field"><span>Цвет текста</span><input type="color" id="bdColorInput" value="' + esc(selColorHex) + '" /></label>' +
              '<label class="builder-color-field"><span>Цвет фона</span><input type="color" id="bdBgInput" value="' + esc(selBgHex) + '" /></label>' +
            '</div>' +
            '<div class="builder-label">Размер шрифта</div>' +
            '<div class="builder-row-actions">' +
              '<button type="button" class="btn btn-outline btn-xs" data-bd-size="13px">Мелкий</button>' +
              '<button type="button" class="btn btn-outline btn-xs" data-bd-size="16px">Обычный</button>' +
              '<button type="button" class="btn btn-outline btn-xs" data-bd-size="20px">Крупный</button>' +
              '<button type="button" class="btn btn-outline btn-xs" data-bd-size="28px">Заголовок</button>' +
            '</div>' +
            '<div class="builder-label" style="margin-top:10px;">Подсказки для этого блока</div>' +
            '<div class="builder-row-actions">' +
              '<button type="button" class="btn btn-outline btn-xs" data-bd-block-hint="improve_text">Предложи текст лучше</button>' +
              '<button type="button" class="btn btn-outline btn-xs" data-bd-block-hint="make_noticeable">Сделай заметнее</button>' +
              '<button type="button" class="btn btn-outline btn-xs" data-bd-block-hint="fix_errors">Исправь ошибки</button>' +
            '</div>' +
            (bState.blockHintsLoading ? '<div class="builder-muted" style="margin-top:6px;">Проверяю блок...</div>' : '') +
            (bState.blockHintsAiLoading
              ? '<div class="builder-ai-status"><span class="spinner sm"></span><span>ИИ думает…</span><button type="button" class="btn btn-outline btn-xs" id="btnCancelBlockHints">Отмена</button></div>'
              : '') +
            (bState.blockHints.length
              ? '<div class="builder-block-hints">' +
                  (bState.blockHintsNote ? '<div class="builder-note">' + esc(bState.blockHintsNote) + '</div>' : '') +
                  bState.blockHints.map(function (bh) {
                    return (
                      '<div class="builder-hint-row">' +
                        '<div class="builder-hint-title">' + esc(bh.title) + '</div>' +
                        (bh.reason ? '<div class="builder-hint-reason">' + esc(bh.reason) + '</div>' : '') +
                        '<div class="builder-hint-actions">' +
                          '<button type="button" class="btn btn-primary btn-xs" data-apply-bhint="' + esc(bh.id) + '">Применить</button>' +
                          '<button type="button" class="btn btn-outline btn-xs" data-dismiss-bhint="' + esc(bh.id) + '">Скрыть</button>' +
                        '</div>' +
                      '</div>'
                    );
                  }).join("") +
                '</div>'
              : '')
          : '<div class="builder-empty-sel">Кликните по любому элементу в превью ' + (window.innerWidth <= 900 ? 'выше' : 'слева') + ', чтобы изменить текст, цвета, размер или порядок блока.</div>') +
        '</div>' +
        '<div class="builder-section builder-divider">' +
          '<div class="builder-label">Добавить блок на страницу</div>' +
          '<div class="builder-add-list">' +
            '<button type="button" class="btn btn-outline btn-xs" data-bd-add="heading">+ Заголовок</button>' +
            '<button type="button" class="btn btn-outline btn-xs" data-bd-add="text">+ Абзац</button>' +
            '<button type="button" class="btn btn-outline btn-xs" data-bd-add="button">+ Кнопка</button>' +
            '<button type="button" class="btn btn-outline btn-xs" data-bd-add="image">+ Карточка с фото</button>' +
            '<button type="button" class="btn btn-outline btn-xs" data-bd-add="form">+ Форма записи</button>' +
            '<button type="button" class="btn btn-outline btn-xs" data-bd-add="footer">+ Контакты</button>' +
          '</div>' +
        '</div>';
    } else {
      const st = bState.aiStatus;
      const dotCls = st.connected ? "is-on" : "is-off";
      const loadingHtml = bState.chatLoading
        ? (st.connected
            ? '<div class="builder-ai-status"><span class="spinner sm"></span><span>ИИ думает…</span><button type="button" class="btn btn-outline btn-xs" id="btnCancelChat">Отмена</button></div>'
            : '<div class="builder-ai-status"><span>Применяю правило…</span></div>')
        : '';

      tabBody =
        '<div class="builder-section">' +
          '<div class="builder-status-bar">' +
            '<span class="builder-status-dot ' + dotCls + '"></span>' +
            '<span class="builder-status-text">' + esc(st.connected ? "ИИ подключён" : "ИИ не подключён") + '</span>' +
            '<button type="button" class="builder-link-btn" id="btnBdCheckAi">Проверить</button>' +
          '</div>' +
          '<div class="builder-examples-row">' +
            '<button type="button" class="btn btn-ghost btn-xs" data-bd-chat-sample="Сделай кнопку Записаться под заголовком">Кнопка «Записаться»</button>' +
            '<button type="button" class="btn btn-ghost btn-xs" data-bd-chat-sample="Поменяй цвет шапки на тёмно-зелёный">Цвет шапки</button>' +
            '<button type="button" class="btn btn-ghost btn-xs" data-bd-chat-sample="Добавь блок с контактами">Контакты</button>' +
            '<button type="button" class="btn btn-ghost btn-xs" data-bd-chat-sample="Сделай текст крупнее">Текст крупнее</button>' +
          '</div>' +
          '<div class="builder-chat-log" id="bdChatLog" data-scroll-key="builder-chat-log">' +
            (bState.chatMessages.length === 0
              ? '<div class="builder-muted">Напишите вопрос о сайте или точечную правку: например, «сделай кнопку Записаться под заголовком», «поменяй цвет шапки на тёмно-зелёный» или «добавь блок с контактами».</div>'
              : bState.chatMessages.map(function (m, idx) {
                  if (m.role === "user") {
                    return '<div class="builder-chat-msg user">' + esc(m.text) + '</div>';
                  }
                  const fbBadge = m.used_fallback
                    ? '<div class="builder-chat-fb">' + esc(m.fallback_label || "Ответ по шаблону, ИИ не подключён") + '</div>'
                    : '';
                  const opsHtml = (Array.isArray(m.operations) && m.operations.length)
                    ? '<ul class="builder-chat-ops">' + m.operations.map(function (op) {
                        return '<li>' + esc(op.summary || op.op) + '</li>';
                      }).join("") + '</ul>'
                    : '';
                  const undoBtn = m.canUndo
                    ? '<button type="button" class="btn btn-outline btn-xs" data-undo-ai="' + idx + '" style="margin-top:6px;">Отменить правку</button>'
                    : (m.undone ? '<div class="builder-muted" style="margin-top:4px;">Правка отменена</div>' : '');
                  const applyBtn = m.proposed_change
                    ? '<button type="button" class="btn btn-blue btn-xs" data-apply-chat="' + idx + '" style="margin-top:6px;"' + (m.applied ? ' disabled' : '') + '>' + (m.applied ? 'Применено' : 'Применить: ' + esc(m.proposed_change.label)) + '</button>'
                    : '';
                  return (
                    '<div class="builder-chat-msg bot">' +
                      fbBadge +
                      '<div>' + esc(m.text) + '</div>' +
                      opsHtml +
                      undoBtn +
                      applyBtn +
                      (hostApi?.renderResponseTime?.(m.response_ms) || "") +
                    '</div>'
                  );
                }).join("")) +
            loadingHtml +
          '</div>' +

        '</div>';
    }

    const shownChanges = visibleChanges();
    const diffHtml = bState.showDiff && shownChanges.length
      ? '<div class="builder-diff-list" data-scroll-key="builder-diff-list">' +
          shownChanges.map(function (c, i) {
            return '<div class="builder-diff-row">' + (i + 1) + '. <code>' + esc(c.selector.slice(0, 26)) + '</code>: ' + esc(c.summary) + '</div>';
          }).join("") +
        '</div>'
      : '';

    const hintsAreCollapsed = bState.hintsCollapsed === null
      ? (window.innerHeight <= 760)
      : Boolean(bState.hintsCollapsed);

    const dockedChatForm = bState.tab === "chat"
      ? '<form class="builder-chat-form builder-chat-dock" id="bdChatForm">' +
          '<input type="text" id="bdChatInput" placeholder="Вопрос или правка: сделай кнопку..." value="' + esc(bState.chatInput) + '"' + (bState.chatLoading ? ' disabled' : '') + ' />' +
          (window.NMVoice ? window.NMVoice.renderButtonHtml("btnBdMic", "Голосовой ввод") : '') +
          '<button type="submit" class="btn btn-primary btn-xs"' + (bState.chatLoading ? ' disabled' : '') + '>Отправить</button>' +
        '</form>'
      : '';

    root.innerHTML =
      '<div class="builder-head">' +
        '<div class="builder-title">Конструктор</div>' +
        '<div class="builder-head-actions">' +
          '<button type="button" class="btn btn-outline btn-xs" id="btnBdUndo"' + (bState.undoCount > 0 ? '' : ' disabled') + '>Отменить</button>' +
          '<button type="button" class="btn btn-outline btn-xs" id="btnBdReset"' + (bState.changes.length > 0 || bState.generatedPage ? '' : ' disabled') + '>Сбросить</button>' +
          '<button type="button" class="btn btn-outline btn-xs" id="btnBdDraft">Черновик</button>' +
        '</div>' +
      '</div>' +
      '<div class="builder-tabs" role="tablist">' +
        '<button type="button" class="builder-tab ' + (bState.tab === "block" ? "active" : "") + '" data-bd-tab="block">Блок</button>' +
        '<button type="button" class="builder-tab ' + (bState.tab === "chat" ? "active" : "") + '" data-bd-tab="chat">Чат с ИИ</button>' +
      '</div>' +
      '<div class="builder-scroll-area" id="builderScrollArea" data-scroll-key="builder-scroll-area">' +
        '<div class="builder-hints-box' + (hintsAreCollapsed ? ' is-collapsed' : '') + '" data-scroll-key="builder-hints-box">' +
          '<div class="builder-hints-head">' +
            '<div class="builder-hints-title">Что можно улучшить (' + bState.hints.length + ')</div>' +
            '<div class="builder-hints-head-actions">' +
              '<button type="button" class="builder-link-btn" id="btnBdToggleHints">' + (hintsAreCollapsed ? 'Показать' : 'Свернуть') + '</button>' +
            '</div>' +
          '</div>' +
          (hintsAreCollapsed
            ? ''
            : ((bState.hintsNote ? '<div class="builder-note">' + esc(bState.hintsNote) + '</div>' : '') +
               (bState.hintsAiLoading
                 ? '<div class="builder-ai-status"><span class="spinner sm"></span><span>ИИ думает…</span><button type="button" class="btn btn-outline btn-xs" id="btnCancelHints">Отмена</button></div>'
                 : '') +
               '<div class="builder-hints-list">' + hintsHtml + '</div>')) +
        '</div>' +
        (bState.savedDraft && !bState.draftNoticeDismissed
          ? '<div class="builder-draft-banner">' +
            '<div class="builder-draft-info">Найден черновик (' + esc(String(bState.savedDraft.updated_at || "").slice(0, 16)) + ')</div>' +
            '<div class="builder-draft-actions">' +
            '<button type="button" class="btn btn-blue btn-xs" id="btnRestoreDraft">Восстановить</button>' +
            '<button type="button" class="btn btn-ghost btn-xs" id="btnClearDraft">Удалить</button>' +
            '</div></div>'
          : '') +

        (bState.selectedList.length > 0
          ? '<div class="builder-selection-bar" id="builderSelectionBar">' +
              '<span class="builder-selection-text">Выбрано блоков: <b>' + bState.selectedList.length + '</b></span>' +
              '<div class="builder-selection-actions">' +
                (bState.tab !== "chat" ? '<button type="button" class="btn btn-primary btn-xs" id="btnSendSelToChat">В чат с ИИ</button>' : '') +
                '<button type="button" class="btn btn-outline btn-xs" id="btnClearSel">Снять</button>' +
              '</div>' +
            '</div>'
          : '') +
        '<div class="builder-body" data-scroll-key="builder-body">' + tabBody + '</div>' +
      '</div>' +
      dockedChatForm +
      '<div class="builder-foot">' +
        '<div class="builder-foot-meta">' +
          '<button type="button" class="builder-link-btn" id="btnBdToggleDiff">Изменений: ' + visibleChanges().length + '</button>' +
        '</div>' +
        diffHtml +
        '<button type="button" class="btn btn-green btn-sm builder-send-btn" id="btnBdSendTask"' + ((visibleChanges().length || (bState.generatedPage && bState.changes.length)) ? '' : ' disabled') + '>Отправить как задачу</button>' +
      '</div>';

    bindPanelEvents(root);
    restoreBuilderScroll(root, savedBuilderScroll);
  }

  function bindPanelEvents(root) {
    function askConfirm(opts) {
      if (hostApi && typeof hostApi.confirmAction === "function") {
        hostApi.confirmAction(opts);
      } else if (window.confirm(opts.message || opts.title || "Подтвердить действие?")) {
        if (typeof opts.onConfirm === "function") opts.onConfirm();
      }
    }

    const btnUndo = root.querySelector("#btnBdUndo");
    if (btnUndo) btnUndo.onclick = function () {
      askConfirm({
        title: "Отменить последнее действие?",
        message: "Последнее изменение в конструкторе будет отменено.",
        confirmLabel: "Отменить действие",
        cancelLabel: "Оставить",
        danger: false,
        onConfirm: function () {
          if (bState.changes.length) bState.changes.pop();
          postToIframe({ type: "nm-builder:undo" });
          saveDraftSilent();
        },
      });
    };

    const btnReset = root.querySelector("#btnBdReset");
    if (btnReset) btnReset.onclick = function () {
      askConfirm({
        title: "Сбросить изменения в конструкторе?",
        message: "Все несохранённые изменения в конструкторе будут удалены.",
        confirmLabel: "Сбросить всё",
        cancelLabel: "Оставить",
        danger: true,
        onConfirm: function () {
          resetAllChanges();
        },
      });
    };

    const btnDraft = root.querySelector("#btnBdDraft");
    if (btnDraft) btnDraft.onclick = function () { saveDraft(); };
    const btnRestore = root.querySelector("#btnRestoreDraft");
    if (btnRestore) btnRestore.onclick = function () { restoreSavedDraft(); };
    const btnClear = root.querySelector("#btnClearDraft");
    if (btnClear) btnClear.onclick = function () { clearSavedDraft(); };

    const btnToggleHints = root.querySelector("#btnBdToggleHints");
    if (btnToggleHints) {
      btnToggleHints.onclick = function () {
        const currentlyCollapsed = bState.hintsCollapsed === null
          ? (window.innerHeight <= 760)
          : Boolean(bState.hintsCollapsed);
        bState.hintsCollapsed = !currentlyCollapsed;
        renderPanel();
      };
    }

    const btnRefresh = root.querySelector("#btnBdRefreshHints");
    if (btnRefresh) btnRefresh.onclick = function () {
      bState.dismissedHintIds.clear();
      if (hintTimer) clearTimeout(hintTimer);
      fetchProactiveHints(true);
    };

    document.querySelectorAll("[data-bd-mode]").forEach(function (btn) {
      const modeVal = btn.getAttribute("data-bd-mode") === "select" ? "select" : "drag";
      btn.classList.toggle("active", bState.interactionMode === modeVal);
      btn.setAttribute("aria-pressed", String(bState.interactionMode === modeVal));
      btn.onclick = function () {
        bState.interactionMode = modeVal;
        postToIframe({ type: "nm-builder:set-mode", mode: bState.interactionMode });
        renderPanel();
      };
    });
    const btnSendSel = root.querySelector("#btnSendSelToChat");
    if (btnSendSel) {
      btnSendSel.onclick = function () {
        bState.tab = "chat";
        renderPanel();
        const inp = root.querySelector("#bdChatInput");
        if (inp) inp.focus();
      };
    }
    const btnClearSel = root.querySelector("#btnClearSel");
    if (btnClearSel) {
      btnClearSel.onclick = function () {
        bState.selected = null;
        bState.selectedList = [];
        postToIframe({ type: "nm-builder:clear-selection" });
        renderPanel();
      };
    }
    root.querySelectorAll("[data-bd-tab]").forEach(function (btn) {
      btn.onclick = function () {
        bState.tab = btn.getAttribute("data-bd-tab");
        renderPanel();
      };
    });

    root.querySelectorAll("[data-apply-hint]").forEach(function (btn) {
      btn.onclick = function () {
        const id = btn.getAttribute("data-apply-hint");
        const found = bState.hints.find(function (h) { return h.id === id; });
        if (found) applySuggestion(found);
      };
    });

    root.querySelectorAll("[data-dismiss-hint]").forEach(function (btn) {
      btn.onclick = function () {
        const id = btn.getAttribute("data-dismiss-hint");
        bState.dismissedHintIds.add(id);
        bState.hints = bState.hints.filter(function (h) { return h.id !== id; });
        renderPanel();
      };
    });

    root.querySelectorAll("[data-apply-bhint]").forEach(function (btn) {
      btn.onclick = function () {
        const id = btn.getAttribute("data-apply-bhint");
        const found = bState.blockHints.find(function (h) { return h.id === id; });
        if (found) applySuggestion(found);
      };
    });

    root.querySelectorAll("[data-dismiss-bhint]").forEach(function (btn) {
      btn.onclick = function () {
        const id = btn.getAttribute("data-dismiss-bhint");
        bState.blockHints = bState.blockHints.filter(function (h) { return h.id !== id; });
        renderPanel();
      };
    });

    const txt = root.querySelector("#bdTextInput");
    const btnApplyText = root.querySelector("#btnBdApplyText");
    if (btnApplyText && txt && bState.selected) {
      let textTimer;
      const applyText = function () {
        clearTimeout(textTimer);
        if (!txt.isConnected || !bState.selected || txt.value === bState.selected.text) return;
        const newVal = txt.value;
        recordChange(bState.selected.selector, "text", "Изменён текст", bState.selected.text, newVal);
        postToIframe({ type: "nm-builder:set-text", selector: bState.selected.selector, text: newVal }, true);
      };
      btnApplyText.onclick = applyText;
      txt.oninput = function () {
        clearTimeout(textTimer);
        textTimer = setTimeout(applyText, 230);
      };
    }

    function bindColorInput(input, kind) {
      if (!input || !bState.selected) return;
      const selector = bState.selected.selector;
      const before = kind === "bg" ? bState.selected.bgColor : bState.selected.color;
      const initial = input.value;
      let committed = initial;
      let previewed = initial;
      const applyPreview = function () {
        if (!bState.selected || input.value === previewed) return;
        previewed = input.value;
        const style = kind === "bg" ? { backgroundColor: input.value } : { color: input.value };
        postToIframe({ type: "nm-builder:set-style", selector: selector, style: style }, false);
      };
      const commit = function (ev) {
        if (!bState.selected) return;
        if (input.value !== committed) {
          committed = input.value;
          const label = kind === "bg" ? "Цвет фона -> " : "Цвет текста -> ";
          recordChange(selector, "style", label + input.value, before, input.value);
          const style = kind === "bg" ? { backgroundColor: input.value } : { color: input.value };
          previewed = input.value;
          bState.colorCommitRender = true;
          postToIframe({ type: "nm-builder:set-style", selector: selector, style: style }, true);
          renderPanel();
        }
      };
      input.oninput = applyPreview;
      input.onchange = commit;
      input.onblur = function () {
        commit();
        if (bState.deferPanelRender) {
          bState.deferPanelRender = false;
          renderPanel();
        }
      };
    }

    bindColorInput(root.querySelector("#bdColorInput"), "text");
    bindColorInput(root.querySelector("#bdBgInput"), "bg");

    root.querySelectorAll("[data-bd-size]").forEach(function (btn) {
      btn.onclick = function () {
        if (!bState.selected) return;
        const fs = btn.getAttribute("data-bd-size");
        recordChange(bState.selected.selector, "style", "Размер шрифта -> " + fs, bState.selected.fontSize, fs);
        postToIframe({ type: "nm-builder:set-style", selector: bState.selected.selector, style: { fontSize: fs } }, true);
      };
    });

    const btnUp = root.querySelector("#btnBdMoveUp");
    if (btnUp && bState.selected) {
      btnUp.onclick = function () {
        recordChange(bState.selected.selector, "move", "Блок перемещён выше", "", "", bState.selected.builderId);
        postToIframe({ type: "nm-builder:move", selector: bState.selected.selector, dir: "up" }, true);
      };
    }

    const btnDown = root.querySelector("#btnBdMoveDown");
    if (btnDown && bState.selected) {
      btnDown.onclick = function () {
        recordChange(bState.selected.selector, "move", "Блок перемещён ниже", "", "", bState.selected.builderId);
        postToIframe({ type: "nm-builder:move", selector: bState.selected.selector, dir: "down" }, true);
      };
    }

    const btnDup = root.querySelector("#btnBdDuplicate");
    if (btnDup && bState.selected) {
      btnDup.onclick = function () {
        recordChange(bState.selected.selector, "duplicate", "Блок продублирован", "", "");
        postToIframe({ type: "nm-builder:duplicate", selector: bState.selected.selector }, true);
      };
    }

    const btnDel = root.querySelector("#btnBdDelete");
    if (btnDel && bState.selected) {
      btnDel.onclick = function () {
        recordChange(bState.selected.selector, "delete", "Блок удалён", bState.selected.text, "");
        postToIframe({ type: "nm-builder:delete", selector: bState.selected.selector }, true);
      };
    }

    root.querySelectorAll("[data-bd-block-hint]").forEach(function (btn) {
      btn.onclick = function () { fetchBlockHints(btn.getAttribute("data-bd-block-hint")); };
    });



    root.querySelectorAll("[data-bd-add]").forEach(function (btn) {
      btn.onclick = function () {
        const t = btn.getAttribute("data-bd-add");
        const tpl = addTemplates[t];
        if (!tpl) return;
        recordChange("body", "add", "Добавлен блок: " + t, "", tpl.text || tpl.title || tpl.caption || t);
        postToIframe({ type: "nm-builder:add-block", block: tpl }, true);
      };
    });

    const btnCheckAi = root.querySelector("#btnBdCheckAi");
    if (btnCheckAi) btnCheckAi.onclick = function () { fetchAiStatus(true); };

    root.querySelectorAll("[data-bd-chat-sample]").forEach(function (btn) {
      btn.onclick = function () {
        const sample = btn.getAttribute("data-bd-chat-sample") || "";
        if (sample) handleChatSend(sample);
      };
    });

    root.querySelectorAll("[data-undo-ai]").forEach(function (btn) {
      btn.onclick = function () {
        const idx = parseInt(btn.getAttribute("data-undo-ai"), 10);
        undoAiChatEdit(idx);
      };
    });

    const chatInp = root.querySelector("#bdChatInput");
    if (chatInp) chatInp.oninput = function () { bState.chatInput = chatInp.value; };
    const chatForm = root.querySelector("#bdChatForm");
    if (chatForm) {
      chatForm.onsubmit = function (e) {
        e.preventDefault();
        handleChatSend();
      };
    }
    const chatLog = root.querySelector("#bdChatLog");
    if (chatLog) {
      chatLog.scrollTop = chatLog.scrollHeight;
    }
    root.querySelectorAll("[data-apply-chat]").forEach(function (btn) {
      btn.onclick = function () {
        const idx = parseInt(btn.getAttribute("data-apply-chat"), 10);
        const msg = bState.chatMessages[idx];
        if (!msg || !msg.proposed_change || msg.applied) return;
        const pc = msg.proposed_change;
        applySuggestion({
          id: "chat-" + idx,
          title: pc.label,
          selector: pc.selector,
          action: pc.action,
          value: pc.value,
        });
        msg.applied = true;
        renderPanel();
      };
    });

    const btnDiff = root.querySelector("#btnBdToggleDiff");
    if (btnDiff) btnDiff.onclick = function () {
      bState.showDiff = !bState.showDiff;
      renderPanel();
    };

    const btnCancelHints = root.querySelector("#btnCancelHints");
    if (btnCancelHints) btnCancelHints.onclick = function () { hintsAbort = abortIf(hintsAbort); };
    const btnCancelBlockHints = root.querySelector("#btnCancelBlockHints");
    if (btnCancelBlockHints) btnCancelBlockHints.onclick = function () { blockHintsAbort = abortIf(blockHintsAbort); };
    const btnCancelChat = root.querySelector("#btnCancelChat");
    if (btnCancelChat) btnCancelChat.onclick = function () { chatAbort = abortIf(chatAbort); };

    const btnBdMic = root.querySelector("#btnBdMic");
    if (btnBdMic && chatInp && window.NMVoice) {
      window.NMVoice.attach(btnBdMic, chatInp, function (val) { bState.chatInput = val; });
    }

    const btnSend = root.querySelector("#btnBdSendTask");
    if (btnSend) btnSend.onclick = function () { handleSendAsTask(); };
  }

  window.addEventListener("message", function (e) {
    const iframe = document.getElementById("previewIframe");
    if (!iframe || e.source !== iframe.contentWindow) return;
    const data = e.data;
    if (!data || data.token !== TOKEN) return;

    if (data.type === "nm-builder:ready") {
      bState.iframeReady = true;
      bState.blocksSummary = data.blocks || [];
      bState.undoCount = data.undoCount || 0;
      postToIframe({ type: "nm-builder:set-mode", mode: bState.interactionMode });
      if (bState.replayOnReady) replayDraft();
      renderPanel();
      scheduleProactiveHints();
    } else if (data.type === "nm-builder:summary") {
      bState.blocksSummary = data.blocks || [];
      bState.undoCount = data.undoCount || 0;
      renderPanel();
    } else if (data.type === "nm-builder:select") {
      bState.selected = data.element || null;
      bState.selectedList = Array.isArray(data.selectedList) ? data.selectedList : (data.element ? [data.element] : []);
      bState.blockHints = [];
      if (bState.tab !== "chat") bState.tab = "block";
      renderPanel();
    } else if (data.type === "nm-builder:reordered") {
      bState.selected = data.element || null;
      bState.selectedList = data.element ? [data.element] : [];
      if (Array.isArray(data.blocks)) bState.blocksSummary = data.blocks;
      if (typeof data.undoCount === "number") bState.undoCount = data.undoCount;
      const posLabel = data.orientation === "horizontal"
        ? (data.position === "before" ? "левее" : "правее")
        : (data.position === "before" ? "выше" : "ниже");
      recordChange(
        data.sourceSelector || (data.element && data.element.selector) || "body",
        "reorder",
        "Перетащен блок (" + posLabel + " " + (data.targetSelector || "") + ")",
        "",
        (data.position || "after") + "|" + (data.targetSelector || "")
      );
      saveDraftSilent();
      if (hostApi) hostApi.toast("Порядок блоков обновлён (можно отменить)", "info");
      renderPanel();
    } else if (data.type === "nm-builder:mutated") {
      bState.selected = data.element || null;
      bState.blocksSummary = data.blocks || [];
      bState.undoCount = data.undoCount || 0;
      const lastChange = bState.changes[bState.changes.length - 1];
      if (data.element && lastChange && moveDirection(lastChange) && !lastChange.selectorAfter) {
        lastChange.selectorAfter = data.element.selector || "";
        if (!lastChange.builderId && data.element.builderId) lastChange.builderId = data.element.builderId;
      }
      renderPanel();
      scheduleProactiveHints();
    } else if (data.type === "nm-builder:escape") {
      if (hostApi && typeof hostApi.onExit === "function") {
        hostApi.onExit();
      }
    }
  });

  window.NMBuilder = {
    init: function (apiObj) {
      hostApi = apiObj;
    },
    sync: function (opts) {
      const wasActive = bState.active;
      const lastSite = bState.siteId;
      const lastPage = bState.pageFile;
      bState.active = !!(opts && opts.active);
      if (!bState.active) {
        bState.iframeReady = false;
        bState.pendingUrl = null;
        bState.pendingIframe = null;
        ++fetchSeq;
      }
      bState.siteId = (opts && opts.siteId) || 1;
      bState.pageFile = (opts && opts.pageFile) || "index.html";
      if (!bState.active) {
        if (wasActive) {
          const iframe = document.getElementById("previewIframe");
          if (iframe) {
            iframe.removeAttribute("data-builder-url");
            iframe.removeAttribute("data-loaded-key");
          }
        }
        renderPanel();
        return;
      }
      const pageChanged = lastSite !== bState.siteId || lastPage !== bState.pageFile;
      if (pageChanged) {
        ++fetchSeq;
        ++hintsSeq;
        abortIf(hintsAbort);
        if (hintTimer) clearTimeout(hintTimer);
        Object.assign(bState, {
          selected: null, selectedList: [], blocksSummary: [], hints: [], blockHints: [],
          changes: [], undoCount: 0, generatedPage: null, chatMessages: [], replayOnReady: false,
          sourceUrl: "", originalHtml: "", hintsLoading: false, hintsAiLoading: false, iframeReady: false,
          pendingUrl: null, pendingIframe: null,
        });
        bState.dismissedHintIds.clear();
      }
      renderPanel();
      if (!wasActive || pageChanged) {
        bState.savedDraft = null;
        bState.draftNoticeDismissed = false;
        fetchAiStatus(false);
        loadSavedDraft();
      }
      if (opts && opts.iframeUrl) {
        loadIframeForBuilder(opts.iframeUrl);
      }
    },
    selectMode: function () {
      bState.interactionMode = "select";
      postToIframe({ type: "nm-builder:set-mode", mode: "select" });
      renderPanel();
    },
    getMode: function () {
      return bState.interactionMode;
    },
    setMode: function (mode) {
      bState.interactionMode = mode === "select" ? "select" : "drag";
      postToIframe({ type: "nm-builder:set-mode", mode: bState.interactionMode });
      renderPanel();
    },
    isActive: function () {
      return bState.active;
    },
    compactChanges: compactChanges,
  };
})();
