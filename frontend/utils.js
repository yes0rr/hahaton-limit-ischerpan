(function () {
  "use strict";

  function esc(str) {
    return String(str === null || str === undefined ? "" : str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function safeStorageGet(storage, key, fallback) {
    try {
      const v = storage.getItem(key);
      return v === null ? fallback : v;
    } catch (_err) {
      return fallback;
    }
  }

  function safeStorageSet(storage, key, value) {
    try {
      storage.setItem(key, value);
      return true;
    } catch (_err) {
      return false;
    }
  }

  function safeStorageRemove(storage, key) {
    try {
      storage.removeItem(key);
      return true;
    } catch (_err) {
      return false;
    }
  }

  function trySetSelection(el, start, end) {
    if (!el || start === null || start === undefined || typeof el.setSelectionRange !== "function") return;
    try {
      el.setSelectionRange(start, end);
    } catch (_err) {
      // ignore inputs that do not support selection ranges
    }
  }

  function tryFocus(el, opts) {
    if (!el || typeof el.focus !== "function") return;
    try {
      el.focus(opts);
    } catch (_err) {
      // ignore focus errors on detached or disabled nodes
    }
  }

  async function copyTextReliable(text) {
    try {
      if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
        await navigator.clipboard.writeText(text);
        return true;
      }
    } catch (_err) {
      // fallback to textarea execCommand below
    }
    try {
      const ta = document.createElement("textarea");
      ta.value = String(text || "");
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.focus();
      ta.select();
      const ok = document.execCommand("copy");
      ta.remove();
      return Boolean(ok);
    } catch (_err) {
      return false;
    }
  }

  function boundedMapSet(map, key, value, maxSize) {
    const limit = maxSize || 20;
    if (map.has(key)) map.delete(key);
    map.set(key, value);
    while (map.size > limit) {
      const oldestKey = map.keys().next().value;
      map.delete(oldestKey);
    }
  }

  window.NMUtils = {
    esc,
    safeStorageGet,
    safeStorageSet,
    safeStorageRemove,
    trySetSelection,
    tryFocus,
    copyTextReliable,
    boundedMapSet,
  };
})();
