(() => {
  "use strict";

  // ===== CONSTANTS =====
  const STORAGE_PROFILE = "nm_demo_profile_v1";
  const STORAGE_SETTINGS = "nm_settings_v1";
  const STORAGE_ONBOARDED = "nm_onboarded_v1";
  const SESSION_API_CFG = "nm_api_cfg_session_v1";

  const STATUS_LABELS = {
    draft: "черновик",
    confirmed: "подтверждена",
    in_progress: "агент работает",
    review: "на проверке",
    accepted: "принята",
    rejected: "отклонена",
    rolled_back: "откачена",
    declined: "отказ",
  };

  // ===== INLINE SVG ICONS =====
  const ICONS = {
    eye: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>',
    eyeOff: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94"/><path d="M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19"/><line x1="1" y1="1" x2="23" y2="23"/></svg>',
    shieldCheck: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><polyline points="9 12 11 14 15 10"/></svg>',
    check: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>',
    google: '<svg width="17" height="17" viewBox="0 0 24 24"><path fill="#EA4335" d="M12 10.2v3.9h5.5c-.2 1.3-1.5 3.8-5.5 3.8-3.3 0-6-2.7-6-6s2.7-6 6-6c1.9 0 3.1.8 3.8 1.5l2.6-2.5C16.7 3.3 14.6 2.4 12 2.4 6.7 2.4 2.4 6.7 2.4 12s4.3 9.6 9.6 9.6c5.5 0 9.2-3.9 9.2-9.4 0-.6-.1-1.1-.2-1.6H12z"/></svg>',
    yandex: '<svg width="17" height="17" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10" fill="#FC3F1D"/><path d="M13.5 18h-2.1v-4.7l-3.1-6.8h2.3l2 4.6 1.9-4.6h2.2l-3.2 6.8V18z" fill="#fff"/></svg>',
    github: '<svg width="19" height="19" viewBox="0 0 24 24" fill="currentColor"><path d="M12 2C6.48 2 2 6.58 2 12.26c0 4.54 2.87 8.39 6.84 9.75.5.09.68-.22.68-.49 0-.24-.01-.87-.01-1.71-2.78.62-3.37-1.37-3.37-1.37-.45-1.18-1.11-1.49-1.11-1.49-.91-.64.07-.63.07-.63 1 .07 1.53 1.05 1.53 1.05.89 1.57 2.34 1.12 2.91.85.09-.66.35-1.12.63-1.38-2.22-.26-4.56-1.14-4.56-5.08 0-1.12.39-2.04 1.03-2.76-.1-.26-.45-1.3.1-2.71 0 0 .84-.27 2.75 1.05a9.3 9.3 0 0 1 5 0c1.91-1.32 2.75-1.05 2.75-1.05.55 1.41.2 2.45.1 2.71.64.72 1.03 1.64 1.03 2.76 0 3.95-2.34 4.82-4.57 5.07.36.32.68.94.68 1.9 0 1.37-.01 2.48-.01 2.82 0 .27.18.59.69.49A10.26 10.26 0 0 0 22 12.26C22 6.58 17.52 2 12 2z"/></svg>',
    gitverse: '<svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="#0284c7" stroke-width="2"><circle cx="12" cy="12" r="5"/><ellipse cx="12" cy="12" rx="10" ry="4" transform="rotate(-22 12 12)"/></svg>',
    home: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 10.5L12 3l9 7.5"/><path d="M5 9.5V20h14V9.5"/></svg>',
    layers: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="12 2 2 7 12 12 22 7 12 2"/><polyline points="2 17 12 22 22 17"/><polyline points="2 12 12 17 22 12"/></svg>',
    settings: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.85 1 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>',
    monitor: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="3" width="20" height="14" rx="2"/><line x1="8" y1="21" x2="16" y2="21"/><line x1="12" y1="17" x2="12" y2="21"/></svg>',
    globe: '<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="2" y1="12" x2="22" y2="12"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/></svg>',
    lock: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>',
    chart: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/></svg>',
    code: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/></svg>',
    clip: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48"/></svg>',
    send: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><polyline points="9 18 15 12 9 6"/></svg>',
    rollback: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="1 4 1 10 7 10"/><path d="M3.51 15a9 9 0 1 0 2.13-9.36L1 10"/></svg>',
    file: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>',
    calendar: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>',
    user: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>',
    bot: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="8" width="18" height="12" rx="3"/><line x1="12" y1="4" x2="12" y2="8"/><circle cx="9" cy="14" r="1.5"/><circle cx="15" cy="14" r="1.5"/></svg>',
    bell: '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/></svg>',
    sun: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="5"/><line x1="12" y1="1" x2="12" y2="3"/><line x1="12" y1="21" x2="12" y2="23"/><line x1="4.22" y1="4.22" x2="5.64" y2="5.64"/><line x1="18.36" y1="18.36" x2="19.78" y2="19.78"/><line x1="1" y1="12" x2="3" y2="12"/><line x1="21" y1="12" x2="23" y2="12"/></svg>',
    moon: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>',
    chevronDown: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><polyline points="6 9 12 15 18 9"/></svg>',
    info: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg>',
    logout: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><polyline points="16 17 21 12 16 7"/><line x1="21" y1="12" x2="9" y2="12"/></svg>',
    edit: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 1 1 3 3L7 19l-4 1 1-4 12.5-12.5z"/></svg>',
    trash: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14H6L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/></svg>',
    building: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 21h18"/><path d="M5 21V7l7-4 7 4v14"/><path d="M9 10h.01M15 10h.01M9 14h.01M15 14h.01"/></svg>',
    branch: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="6" y1="3" x2="6" y2="15"/><circle cx="18" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><path d="M18 9a9 9 0 0 1-9 9"/></svg>',
    list: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="8" y1="6" x2="21" y2="6"/><line x1="8" y1="12" x2="21" y2="12"/><line x1="8" y1="18" x2="21" y2="18"/><line x1="3" y1="6" x2="3.01" y2="6"/><line x1="3" y1="12" x2="3.01" y2="12"/><line x1="3" y1="18" x2="3.01" y2="18"/></svg>',
    crosshair: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="7"/><line x1="12" y1="2" x2="12" y2="5"/><line x1="12" y1="19" x2="12" y2="22"/><line x1="2" y1="12" x2="5" y2="12"/><line x1="19" y1="12" x2="22" y2="12"/></svg>',
  };

  // ===== UTILITIES =====
  function esc(str) {
    return String(str == null ? "" : str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function initials(name) {
    const parts = String(name || "АС").trim().split(/\s+/);
    return ((parts[0] || "А")[0] + (parts[1] ? parts[1][0] : "")).toUpperCase();
  }

  function shortTime(ts) {
    if (!ts) return "Сегодня";
    const s = String(ts);
    const m = s.match(/(\d{2}:\d{2})/);
    return m ? m[1] : s.slice(0, 10);
  }

  function loadJson(storage, key, fallback) {
    try {
      const raw = storage.getItem(key);
      return raw ? JSON.parse(raw) : fallback;
    } catch {
      return fallback;
    }
  }

  function saveJson(storage, key, val) {
    try {
      storage.setItem(key, JSON.stringify(val));
    } catch {
      // ignore storage quota errors
    }
  }

  function defaultSettings() {
    return {
      language: "ru",
      theme: "light", // light | dark | system
      previewWidth: "375", // 375 | full
      previewTab: "after", // after | before
      notifyAgentReady: true,
      notifyPendingTasks: true,
    };
  }

  function loadApiConfig() {
    if (state.defaultAgentMode === "api") {
      return { mode: "api", base_url: "", model: "", api_key: "" };
    }
    const saved = loadJson(sessionStorage, SESSION_API_CFG, null);
    return saved || { mode: state.defaultAgentMode, base_url: "", model: "", api_key: "" };
  }

  function saveApiConfig(cfg) {
    saveJson(sessionStorage, SESSION_API_CFG, {
      mode: cfg.mode === "api" ? "api" : "demo",
      base_url: String(cfg.base_url || "").trim(),
      model: String(cfg.model || "").trim(),
      api_key: String(cfg.api_key || "").trim(),
    });
  }

  function buildApiPayload() {
    const cfg = loadApiConfig();
    const out = { mode: cfg.mode };
    if (cfg.mode === "api") {
      out.api_config = {
        base_url: cfg.base_url || state.defaultBaseUrl,
        model: cfg.model || state.defaultModel,
        api_key: cfg.api_key,
      };
    }
    return out;
  }

  // ===== GLOBAL STATE =====
  const state = {
    profile: loadJson(localStorage, STORAGE_PROFILE, null),
    settings: Object.assign(defaultSettings(), loadJson(localStorage, STORAGE_SETTINGS, {})),
    onboarded: localStorage.getItem(STORAGE_ONBOARDED) === "1",
    secureLogin: false,
    demoAccount: false,
    authTab: "login", // login | register
    authError: "",
    showPass1: false,
    showPass2: false,

    route: "workspace", // workspace | sites | settings
    profileMenuOpen: false,
    examplesOpen: false,
    siteActionsOpen: false,
    busy: false,
    busyText: "",

    sites: [],
    activeSiteId: null,
    tasks: [],
    activeTaskId: null,
    stats: {},
    gitLog: [],
    versionTree: null,
    allowedFiles: ["index.html", "lesson.html", "signup.html", "about.html", "styles.css", "catalog.js"],
    hasEnvApiKey: false,
    defaultAgentMode: "demo",
    defaultModel: "openai/gpt-4o-mini",
    defaultBaseUrl: "https://openrouter.ai/api/v1",

    previewFile: "index.html",
    previewWidth: "375",
    previewTab: "after",
    previewNonce: Date.now(),

    pickerActive: false,
    pickedElement: null, // { page, selector, tag, text, outerHtml, autoPrefix }

    composerText: "",
    answerDrafts: {},
    simulateError: false,
    showRejectBox: false,
    rejectComment: "",
    showDiffMap: {},
    showCardEditorMap: {},
    settingsDraft: null,
  };

  state.previewWidth = state.settings.previewWidth || "375";
  state.previewTab = state.settings.previewTab || "after";

  // ===== THEME =====
  function applyTheme(themePref) {
    let resolved = themePref || "light";
    if (resolved === "system") {
      resolved = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
    }
    document.documentElement.setAttribute("data-theme", resolved);
  }
  applyTheme(state.settings.theme);

  // ===== TOASTS =====
  function toast(msg, kind = "info") {
    const root = document.getElementById("toastRoot");
    if (!root) return;
    while (root.children.length >= 1) root.firstChild.remove();
    const el = document.createElement("div");
    el.className = "toast " + kind;
    el.textContent = String(msg || "");
    root.appendChild(el);
    setTimeout(() => {
      el.remove();
    }, kind === "error" ? 9000 : 4200);
  }

  // ===== API HELPER =====
  async function api(url, opts = {}) {
    let res;
    try {
      res = await fetch(url, {
        headers: Object.assign({ "Content-Type": "application/json" }, opts.headers || {}),
        ...opts,
      });
    } catch (error) {
      throw new Error("Не удалось связаться с сервером. Проверьте подключение и повторите действие.");
    }
    let data = {};
    try {
      data = await res.json();
    } catch {
      data = {};
    }
    if (!res.ok) {
      const msg = data.detail || data.error || ("Сервер вернул ошибку " + res.status + ". Повторите действие.");
      throw new Error(msg);
    }
    return data;
  }

  async function withBusy(label, fn) {
    state.busy = true;
    state.busyText = label || "Загрузка...";
    render();
    try {
      return await fn();
    } catch (err) {
      const action = (label || "Запрос").replace(/\.{3}$/, "");
      toast(`${action}. ${err.message || "Не удалось выполнить действие. Повторите попытку."}`, "error");
      throw err;
    } finally {
      state.busy = false;
      state.busyText = "";
      render();
    }
  }

  async function loadServerState(siteId = null, selectTaskId = null) {
    const qs = siteId ? ("?site_id=" + encodeURIComponent(siteId)) : "";
    const data = await api("/api/state" + qs);
    state.sites = Array.isArray(data.sites) ? data.sites : [];
    const activeSite = data.active_site || state.sites[0] || null;
    state.activeSiteId = activeSite ? activeSite.id : null;
    state.tasks = Array.isArray(data.tasks) ? data.tasks : [];
    state.stats = data.stats || {};
    state.gitLog = Array.isArray(data.git_log) ? data.git_log : [];
    state.versionTree = data.version_tree || null;
    state.allowedFiles = Array.isArray(data.allowed_files) && data.allowed_files.length
      ? data.allowed_files
      : ["index.html"];
    state.hasEnvApiKey = Boolean(data.has_env_api_key);
    state.defaultAgentMode = data.default_agent_mode === "api" ? "api" : "demo";
    if (data.default_model) state.defaultModel = data.default_model;
    if (data.default_base_url) state.defaultBaseUrl = data.default_base_url;

    const htmlFiles = state.allowedFiles.filter((f) => f.endsWith(".html"));
    if (!state.allowedFiles.includes(state.previewFile)) {
      state.previewFile = htmlFiles[0] || state.allowedFiles[0] || "index.html";
    }

    const chatTasks = state.tasks.filter((t) => t.in_chat);
    if (selectTaskId && state.tasks.some((t) => t.id === selectTaskId)) {
      state.activeTaskId = selectTaskId;
    } else if (state.activeTaskId && state.tasks.some((t) => t.id === state.activeTaskId)) {
      // keep current
    } else if (chatTasks.length > 0) {
      state.activeTaskId = chatTasks[chatTasks.length - 1].id;
    } else {
      state.activeTaskId = null;
    }
    state.previewNonce = Date.now();
  }

  function getActiveSite() {
    return state.sites.find((s) => s.id === state.activeSiteId) || state.sites[0] || null;
  }

  function getActiveTask() {
    return state.tasks.find((t) => t.id === state.activeTaskId) || null;
  }

  function statusLabel(status) {
    return STATUS_LABELS[status] || status || "черновик";
  }

  // ===== MODALS =====
  function closeModal() {
    const root = document.getElementById("modalRoot");
    root.classList.add("hidden");
    root.setAttribute("aria-hidden", "true");
    root.innerHTML = "";
  }

  function openModal({ title, bodyHtml, footHtml = "", wide = false, onMount = null }) {
    const root = document.getElementById("modalRoot");
    root.innerHTML = `
      <div class="modal-box ${wide ? "wide" : ""}" role="dialog" aria-modal="true">
        <div class="modal-head">
          <h3>${esc(title)}</h3>
          <button type="button" class="btn btn-ghost btn-xs" id="modalCloseBtn">✕</button>
        </div>
        <div class="modal-body">${bodyHtml}</div>
        ${footHtml ? `<div class="modal-foot">${footHtml}</div>` : ""}
      </div>
    `;
    root.classList.remove("hidden");
    root.setAttribute("aria-hidden", "false");
    root.onclick = (e) => {
      if (e.target === root) closeModal();
    };
    const closeBtn = document.getElementById("modalCloseBtn");
    if (closeBtn) closeBtn.onclick = closeModal;
    if (onMount) onMount(root);
  }

  function confirmAction({ title, message, confirmLabel, onConfirm, danger = true }) {
    openModal({
      title,
      bodyHtml: `<p style="margin:0;color:var(--text-secondary)">${esc(message)}</p>`,
      footHtml: `
        <button type="button" class="btn btn-outline btn-sm" id="cancelActionBtn">Отмена</button>
        <button type="button" class="btn ${danger ? "btn-danger-outline" : "btn-green"} btn-sm" id="confirmActionBtn">${esc(confirmLabel)}</button>
      `,
      onMount: () => {
        document.getElementById("cancelActionBtn").onclick = closeModal;
        document.getElementById("confirmActionBtn").onclick = () => {
          closeModal();
          onConfirm();
        };
        document.getElementById("cancelActionBtn").focus();
      },
    });
  }

  function openLegalModal(kind) {
    const isPrivacy = kind === "privacy";
    openModal({
      title: isPrivacy ? "Политика конфиденциальности (демо)" : "Условия использования (демо)",
      bodyHtml: `
        <p style="margin:0;color:var(--text-secondary)">
          Это учебный хакатон-прототип Notamedia AI. Авторизация работает локально в браузере (демо-режим):
          имя и почта хранятся в localStorage, пароль нигде не сохраняется. Ключ API модели хранится только в sessionStorage текущей вкладки.
        </p>
      `,
      footHtml: '<button type="button" class="btn btn-blue btn-sm" id="legalOkBtn">Понятно</button>',
      onMount: () => {
        document.getElementById("legalOkBtn").onclick = closeModal;
      },
    });
  }

  function openConnectSiteModal(sourceLabel = "") {
    const hint = sourceLabel
      ? `Выбран источник: ${sourceLabel}. Сервер создаёт локальную рабочую копию сайта в изолированной песочнице.`
      : "Сервер создаст локальную рабочую копию сайта в изолированной песочнице.";
    openModal({
      title: "Подключить сайт",
      bodyHtml: `
        <div class="alert-box info">${esc(hint)}</div>
        <div class="field">
          <label for="newSiteName">Название сайта</label>
          <input id="newSiteName" class="input" placeholder="Например: Сайт мастерской" />
        </div>
        <div class="field" style="margin-bottom:0">
          <label for="newSiteDomain">Домен (необязательно)</label>
          <input id="newSiteDomain" class="input" placeholder="workshop.example" />
        </div>
      `,
      footHtml: `
        <button type="button" class="btn btn-outline btn-sm" id="cancelConnectSite">Отмена</button>
        <button type="button" class="btn btn-green btn-sm" id="submitConnectSite">Создать рабочую копию</button>
      `,
      onMount: () => {
        document.getElementById("cancelConnectSite").onclick = closeModal;
        document.getElementById("submitConnectSite").onclick = async () => {
          const name = document.getElementById("newSiteName").value.trim();
          const domain = document.getElementById("newSiteDomain").value.trim();
          if (!name) {
            toast("Укажите название сайта", "error");
            return;
          }
          closeModal();
          await withBusy("Подключаю сайт...", async () => {
            const site = await api("/api/sites", {
              method: "POST",
              body: JSON.stringify({ name, domain }),
            });
            state.onboarded = true;
            localStorage.setItem(STORAGE_ONBOARDED, "1");
            await loadServerState(site.id);
            state.route = "workspace";
            toast("Сайт подключён в песочницу", "success");
          });
        };
      },
    });
  }

  function openApiModal() {
    if (state.defaultAgentMode === "api") {
      return openModal({
        title: "Модель на сервере",
        bodyHtml: `<div class="alert-box info">Активная модель: <b>${esc(state.defaultModel)}</b> через локальную Ollama. Для работы в панели ключ API не нужен.</div>`,
      });
    }
    const cfg = loadApiConfig();
    openModal({
      title: "Настройки API модели",
      bodyHtml: `
        <div class="alert-box info">
          Ключ модели хранится только в <b>sessionStorage</b> (до закрытия вкладки) и не попадает в localStorage.
          ${state.hasEnvApiKey ? "На сервере также найден ключ из .env." : "Для защиты без интернета используйте Демо-режим."}
        </div>
        <div class="field">
          <label for="apiModeSel">Режим работы агента</label>
          <select id="apiModeSel" class="select" style="width:100%">
            <option value="demo" ${cfg.mode === "demo" ? "selected" : ""}>Демо-режим (без ключа и интернета)</option>
            <option value="api" ${cfg.mode === "api" ? "selected" : ""}>Внешняя LLM по API</option>
          </select>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <button type="button" class="btn btn-outline btn-xs" id="presetOpenRouter">OpenRouter</button>
          <button type="button" class="btn btn-outline btn-xs" id="presetGigaChat">GigaChat (Сбер)</button>
          <button type="button" class="btn btn-outline btn-xs" id="presetGemini">Google Gemini</button>
        </div>
        <div class="field">
          <label for="apiBaseUrl">Base URL</label>
          <input id="apiBaseUrl" class="input" value="${esc(cfg.base_url || state.defaultBaseUrl)}" />
        </div>
        <div class="field">
          <label for="apiModel">Модель</label>
          <input id="apiModel" class="input" value="${esc(cfg.model || state.defaultModel)}" />
        </div>
        <div class="field" style="margin-bottom:0">
          <label for="apiKeyInput">API-ключ (только sessionStorage)</label>
          <input id="apiKeyInput" type="password" class="input" value="${esc(cfg.api_key)}" placeholder="sk-..." autocomplete="off" />
        </div>
      `,
      footHtml: `
        <button type="button" class="btn btn-outline btn-sm" id="clearApiKeyBtn">Очистить ключ</button>
        <button type="button" class="btn btn-green btn-sm" id="saveApiBtn">Сохранить</button>
      `,
      onMount: () => {
        document.getElementById("presetOpenRouter").onclick = () => {
          document.getElementById("apiModeSel").value = "api";
          document.getElementById("apiBaseUrl").value = "https://openrouter.ai/api/v1";
          document.getElementById("apiModel").value = "openrouter/free";
        };
        document.getElementById("presetGigaChat").onclick = () => {
          document.getElementById("apiModeSel").value = "api";
          document.getElementById("apiBaseUrl").value = "https://gigachat.devices.sberbank.ru/api/v1";
          document.getElementById("apiModel").value = "GigaChat";
        };
        document.getElementById("presetGemini").onclick = () => {
          document.getElementById("apiModeSel").value = "api";
          document.getElementById("apiBaseUrl").value = "https://generativelanguage.googleapis.com/v1beta";
          document.getElementById("apiModel").value = "gemini-2.0-flash";
        };
        document.getElementById("clearApiKeyBtn").onclick = () => {
          saveApiConfig({ mode: "demo", base_url: "", model: "", api_key: "" });
          toast("Ключ удалён, включён демо-режим", "info");
          closeModal();
        };
        document.getElementById("saveApiBtn").onclick = () => {
          saveApiConfig({
            mode: document.getElementById("apiModeSel").value,
            base_url: document.getElementById("apiBaseUrl").value,
            model: document.getElementById("apiModel").value,
            api_key: document.getElementById("apiKeyInput").value,
          });
          toast("Настройки API сохранены в сессии", "success");
          closeModal();
        };
      },
    });
  }

  async function openReportModal() {
    const site = getActiveSite();
    const sid = site ? site.id : 1;
    let rep = { markdown: "Нет данных", accepted_count: 0 };
    try {
      rep = await api("/api/report?site_id=" + encodeURIComponent(sid));
    } catch (e) {
      toast(e.message, "error");
      return;
    }
    const s = state.stats || {};
    openModal({
      title: "Отчёт и статистика сайта",
      wide: true,
      bodyHtml: `
        <div class="stats-grid">
          <div class="stat-box"><div class="stat-val">${esc(s.accepted_count ?? 0)}</div><div class="stat-lbl">Принято правок</div></div>
          <div class="stat-box"><div class="stat-val">${esc(s.stopped_on_clarification ?? 0)}</div><div class="stat-lbl">Остановлено на вопросах</div></div>
          <div class="stat-box"><div class="stat-val">${esc(s.rolled_back_count ?? 0)}</div><div class="stat-lbl">Откачено</div></div>
          <div class="stat-box"><div class="stat-val">${esc(s.avg_attempts ?? 0)}</div><div class="stat-lbl">Среднее попыток</div></div>
        </div>
        <div>
          <div style="font-weight:700;margin-bottom:6px">Текст отчёта для заказчика</div>
          <textarea class="textarea" rows="11" readonly id="reportMarkdown">${esc(rep.markdown || "")}</textarea>
        </div>
      `,
      footHtml: `
        <button type="button" class="btn btn-outline btn-sm" id="copyReportBtn">Скопировать</button>
        <button type="button" class="btn btn-blue btn-sm" id="closeReportBtn">Закрыть</button>
      `,
      onMount: () => {
        document.getElementById("closeReportBtn").onclick = closeModal;
        document.getElementById("copyReportBtn").onclick = () => {
          const txt = document.getElementById("reportMarkdown").value;
          if (navigator.clipboard) navigator.clipboard.writeText(txt).catch(() => {});
          toast("Отчёт скопирован", "success");
        };
      },
    });
  }

  function openAuditModal(task) {
    if (!task) {
      toast("Сначала выберите правку", "info");
      return;
    }
    const logs = Array.isArray(task.audit_log) ? task.audit_log : [];
    const itemsHtml = logs.length
      ? logs.map((l) => `
          <div class="audit-item">
            <div class="audit-top">
              <span>${esc(l.actor || "Система")} · ${esc(l.event_type || "")}</span>
              <span style="color:var(--text-muted)">${esc(l.created_at || "")}</span>
            </div>
            <div class="audit-msg">${esc(l.message || "")}</div>
          </div>
        `).join("")
      : '<div style="color:var(--text-muted)">Пока нет записей в журнале по этой задаче.</div>';

    openModal({
      title: "Журнал событий: " + (task.title || task.source_message_id || ("Задача #" + task.id)),
      wide: true,
      bodyHtml: itemsHtml,
      footHtml: '<button type="button" class="btn btn-blue btn-sm" id="closeAuditBtn">Закрыть</button>',
      onMount: () => {
        document.getElementById("closeAuditBtn").onclick = closeModal;
      },
    });
  }

  function openVersionTreeModal() {
    const site = getActiveSite();
    if (!site) return;
    const vt = state.versionTree || { current_branch: "main", current_head: "", branches: [], commits: [] };
    const branches = Array.isArray(vt.branches) ? vt.branches : [];
    const commits = Array.isArray(vt.commits) ? vt.commits : [];

    const brHtml = branches.map((b) => `
      <div class="audit-item" style="display:flex;align-items:center;justify-content:space-between;gap:8px">
        <div>
          <b>${esc(b.name)}</b> <span style="color:var(--text-muted);font-size:12px">(${esc(b.head)})</span>
          ${b.is_current ? ' <span class="status-badge live">текущая</span>' : ""}
        </div>
        <div style="display:flex;gap:6px">
          ${!b.is_current ? `<button type="button" class="btn btn-outline btn-xs" data-checkout="${esc(b.name)}">Переключиться</button>` : ""}
          ${!b.is_main ? `<button type="button" class="btn btn-green btn-xs" data-merge="${esc(b.name)}">Влить в main</button>` : ""}
        </div>
      </div>
    `).join("");

    const cmHtml = commits.map((c) => `
      <div class="audit-item" style="display:flex;align-items:center;justify-content:space-between;gap:10px">
        <div style="min-width:0">
          <div style="font-weight:700;font-size:12.5px">
            <code>${esc(c.hash)}</code> · ${esc(c.date || "")}
            ${c.is_head ? ' <span class="status-badge live">HEAD</span>' : ""}
          </div>
          <div style="font-size:12.5px;color:var(--text-secondary)">${esc(c.message || "")}</div>
        </div>
        ${!c.is_head ? `<button type="button" class="btn btn-outline btn-xs" data-restore="${esc(c.hash)}">Восстановить</button>` : ""}
      </div>
    `).join("");

    openModal({
      title: "Дерево версий и ветки: " + site.name,
      wide: true,
      bodyHtml: `
        <div style="display:flex;gap:8px;align-items:center">
          <input id="newForkName" class="input" placeholder="Имя новой ветки (форка), например exp-1" />
          <button type="button" class="btn btn-blue btn-sm" id="createForkBtn">Создать форк</button>
        </div>
        <div style="font-weight:700">Ветки</div>
        ${brHtml || '<div style="color:var(--text-muted)">Нет веток</div>'}
        <div style="font-weight:700">История коммитов</div>
        ${cmHtml || '<div style="color:var(--text-muted)">Нет коммитов</div>'}
      `,
      footHtml: `
        <button type="button" class="btn btn-danger-outline btn-sm" id="resetDemoFromTree">Сбросить демо</button>
        <button type="button" class="btn btn-outline btn-sm" id="closeTreeBtn">Закрыть</button>
      `,
      onMount: (root) => {
        document.getElementById("closeTreeBtn").onclick = closeModal;
        document.getElementById("createForkBtn").onclick = async () => {
          const name = document.getElementById("newForkName").value.trim() || "experiment";
          closeModal();
          await withBusy("Создаю форк...", async () => {
            await api(`/api/sites/${site.id}/fork`, { method: "POST", body: JSON.stringify({ name, base_ref: "HEAD" }) });
            await loadServerState(site.id, state.activeTaskId);
            toast("Создана ветка " + name, "success");
          });
        };
        document.getElementById("resetDemoFromTree").onclick = () => {
          closeModal();
          handleResetDemo();
        };
        root.querySelectorAll("[data-checkout]").forEach((btn) => {
          btn.onclick = async () => {
            const branch = btn.getAttribute("data-checkout");
            closeModal();
            await withBusy("Переключаю ветку...", async () => {
              await api(`/api/sites/${site.id}/checkout`, { method: "POST", body: JSON.stringify({ branch }) });
              await loadServerState(site.id, state.activeTaskId);
              toast("Ветка: " + branch, "success");
            });
          };
        });
        root.querySelectorAll("[data-merge]").forEach((btn) => {
          btn.onclick = async () => {
            const branch = btn.getAttribute("data-merge");
            closeModal();
            await withBusy("Вливаю форк в main...", async () => {
              await api(`/api/sites/${site.id}/merge-fork`, { method: "POST", body: JSON.stringify({ branch }) });
              await loadServerState(site.id, state.activeTaskId);
              toast("Ветка влита в main", "success");
            });
          };
        });
        root.querySelectorAll("[data-restore]").forEach((btn) => {
          btn.onclick = async () => {
            const commitHash = btn.getAttribute("data-restore");
            closeModal();
            await withBusy("Восстанавливаю версию...", async () => {
              await api(`/api/sites/${site.id}/restore`, { method: "POST", body: JSON.stringify({ commit_hash: commitHash }) });
              await loadServerState(site.id, state.activeTaskId);
              toast("Восстановлена версия " + commitHash, "success");
            });
          };
        });
      },
    });
  }

  async function openManualAgentModal(task) {
    if (!task) return;
    let promptText = "";
    try {
      const res = await api(`/api/tasks/${task.id}/manual-prompt`, { method: "POST", body: "{}" });
      promptText = res.prompt || "";
    } catch (e) {
      toast(e.message, "error");
      return;
    }
    openModal({
      title: "Ручной агент (без API-ключа)",
      wide: true,
      bodyHtml: `
        <div class="field">
          <label>1. Скопируйте промпт и отправьте в любую нейросеть</label>
          <textarea id="manualPromptOut" class="textarea" rows="7" readonly>${esc(promptText)}</textarea>
        </div>
        <div class="field" style="margin-bottom:0">
          <label for="manualRespIn">2. Вставьте ответ модели сюда</label>
          <textarea id="manualRespIn" class="textarea" rows="7" placeholder="Вставьте ответ модели с тегами <file> или HTML..."></textarea>
        </div>
      `,
      footHtml: `
        <button type="button" class="btn btn-outline btn-sm" id="copyManualPromptBtn">Скопировать промпт</button>
        <button type="button" class="btn btn-green btn-sm" id="submitManualRespBtn">Загрузить на проверку</button>
      `,
      onMount: () => {
        document.getElementById("copyManualPromptBtn").onclick = () => {
          const v = document.getElementById("manualPromptOut").value;
          if (navigator.clipboard) navigator.clipboard.writeText(v).catch(() => {});
          toast("Промпт скопирован", "success");
        };
        document.getElementById("submitManualRespBtn").onclick = async () => {
          const raw = document.getElementById("manualRespIn").value.trim();
          if (!raw) {
            toast("Вставьте ответ модели", "error");
            return;
          }
          closeModal();
          await withBusy("Проверяю ответ в песочнице...", async () => {
            await api(`/api/tasks/${task.id}/manual-submit`, {
              method: "POST",
              body: JSON.stringify({ raw_response: raw }),
            });
            await loadServerState(state.activeSiteId, task.id);
            state.previewTab = "after";
            toast("Правка загружена на проверку", "success");
          });
        };
      },
    });
  }

  async function handleResetDemo() {
    openModal({
      title: "Сбросить демо-состояние?",
      bodyHtml: '<p style="margin:0;color:var(--text-secondary)">Все сайты, ветки и история правок вернутся к исходному учебному состоянию.</p>',
      footHtml: `
        <button type="button" class="btn btn-outline btn-sm" id="cancelResetBtn">Отмена</button>
        <button type="button" class="btn btn-danger-outline btn-sm" id="confirmResetBtn">Сбросить</button>
      `,
      onMount: () => {
        document.getElementById("cancelResetBtn").onclick = closeModal;
        document.getElementById("confirmResetBtn").onclick = async () => {
          closeModal();
          await withBusy("Сбрасываю демо...", async () => {
            await api("/api/demo/reset", { method: "POST", body: "{}" });
            state.activeTaskId = null;
            await loadServerState(null, null);
            toast("Демо сброшено", "success");
          });
        };
      },
    });
  }


  // ===== ELEMENT PICKER (SANDBOX-SAFE SRCDOC + POSTMESSAGE) =====
  const PICKER_TOKEN = (window.crypto && typeof window.crypto.randomUUID === "function")
    ? window.crypto.randomUUID()
    : ("pk-" + Math.random().toString(36).slice(2) + Date.now().toString(36));
  let pickerMenuState = null;
  let pickerSrcdocCache = { url: "", html: "" };
  let pickerFetchSeq = 0;

  function formatElementReferenceLine(el) {
    if (!el) return "";
    const parts = ["Элемент: " + el.selector + " на странице " + el.page];
    if (el.text) {
      parts.push('текст: "' + el.text + '"');
    }
    return parts.join(", ");
  }

  function sanitizePickedPayload(raw) {
    if (!raw || typeof raw !== "object") return null;
    const selector = String(raw.selector || "").trim().slice(0, 240);
    if (!selector) return null;
    const tag = String(raw.tag || "").toLowerCase().replace(/[^a-z0-9_-]/g, "").slice(0, 32) || "element";
    const page = String(raw.page || state.previewFile || "index.html").trim().slice(0, 120);
    const text = String(raw.text || "").replace(/\s+/g, " ").trim().slice(0, 120);
    const outerHtml = String(raw.outerHtml || "").replace(/\s+/g, " ").trim().slice(0, 300);
    return { page, selector, tag, text, outerHtml };
  }

  function buildPickerInjectedHtml(rawHtml, baseUrl, token, pagePath) {
    const baseTag = '<base href="' + esc(baseUrl) + '">';
    const scriptBody = [
      "(function(){",
      "  var TOKEN = " + JSON.stringify(token) + ";",
      "  var PAGE_PATH = " + JSON.stringify(pagePath) + ";",
      "  var active = false;",
      "  var hoveredEl = null;",
      "  var selectedEl = null;",
      "  var styleEl = document.createElement('style');",
      "  styleEl.setAttribute('data-nm-picker-ui', '1');",
      "  styleEl.textContent = 'html.nm-picker-on, html.nm-picker-on * { cursor: crosshair !important; }';",
      "  (document.head || document.documentElement).appendChild(styleEl);",
      "  function makeBox(id, border, bg, z) {",
      "    var d = document.createElement('div');",
      "    d.setAttribute('data-nm-picker-ui', id);",
      "    d.style.cssText = 'position:fixed;left:0;top:0;width:0;height:0;pointer-events:none;box-sizing:border-box;border:' + border + ';background:' + bg + ';border-radius:3px;z-index:' + z + ';display:none;';",
      "    document.body.appendChild(d);",
      "    return d;",
      "  }",
      "  var hoverBox = makeBox('hover', '2px dashed #0b67f5', 'rgba(11,103,245,0.08)', '2147483645');",
      "  var selectBox = makeBox('select', '2px solid #0b67f5', 'rgba(11,103,245,0.12)', '2147483644');",
      "  var label = document.createElement('div');",
      "  label.setAttribute('data-nm-picker-ui', 'label');",
      "  label.style.cssText = 'position:fixed;left:0;top:0;pointer-events:none;z-index:2147483647;background:#0f172a;color:#ffffff;font:600 11px/1.3 -apple-system,BlinkMacSystemFont,Segoe UI,sans-serif;padding:3px 7px;border-radius:5px;max-width:260px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;box-shadow:0 4px 12px rgba(15,23,42,0.28);display:none;';",
      "  document.body.appendChild(label);",
      "  function cssEsc(v) {",
      "    if (window.CSS && typeof window.CSS.escape === 'function') return window.CSS.escape(v);",
      "    return String(v).replace(/([^a-zA-Z0-9_-])/g, '\\$1');",
      "  }",
      "  function isUiNode(el) {",
      "    return !el || el.nodeType !== 1 || el === document.documentElement || el === document.body || el.hasAttribute('data-nm-picker-ui');",
      "  }",
      "  function buildSelector(el) {",
      "    if (!el || el.nodeType !== 1) return '';",
      "    if (el.id) {",
      "      var byId = '#' + cssEsc(el.id);",
      "      try { if (document.querySelectorAll(byId).length === 1) return byId; } catch (_) {}",
      "    }",
      "    var parts = [];",
      "    var cur = el;",
      "    while (cur && cur.nodeType === 1 && cur !== document.body && cur !== document.documentElement) {",
      "      if (cur.id) {",
      "        parts.unshift('#' + cssEsc(cur.id));",
      "        break;",
      "      }",
      "      var tag = cur.tagName.toLowerCase();",
      "      var cls = [];",
      "      if (cur.classList) {",
      "        for (var i = 0; i < cur.classList.length && cls.length < 2; i++) {",
      "          var c = cur.classList[i];",
      "          if (c && c.indexOf('nm-picker-') !== 0) cls.push(cssEsc(c));",
      "        }",
      "      }",
      "      var seg = tag + (cls.length ? '.' + cls.join('.') : '');",
      "      var parent = cur.parentElement;",
      "      if (parent) {",
      "        var sameTag = [];",
      "        for (var j = 0; j < parent.children.length; j++) {",
      "          if (parent.children[j].tagName === cur.tagName) sameTag.push(parent.children[j]);",
      "        }",
      "        if (sameTag.length > 1) {",
      "          var needsNth = !cls.length;",
      "          if (!needsNth) {",
      "            var sameSegCount = 0;",
      "            for (var k = 0; k < sameTag.length; k++) {",
      "              var ok = true;",
      "              for (var m = 0; m < cls.length; m++) {",
      "                if (!sameTag[k].classList || !sameTag[k].classList.contains(cls[m])) { ok = false; break; }",
      "              }",
      "              if (ok) sameSegCount++;",
      "            }",
      "            if (sameSegCount > 1) needsNth = true;",
      "          }",
      "          if (needsNth) seg += ':nth-of-type(' + (sameTag.indexOf(cur) + 1) + ')';",
      "        }",
      "      }",
      "      parts.unshift(seg);",
      "      var candidate = parts.join(' > ');",
      "      try { if (document.querySelectorAll(candidate).length === 1) return candidate; } catch (_) {}",
      "      cur = parent;",
      "    }",
      "    return parts.join(' > ');",
      "  }",
      "  function shortText(el, maxLen) {",
      "    return String((el.innerText || el.textContent || '')).replace(/\\s+/g, ' ').trim().slice(0, maxLen);",
      "  }",
      "  function extractInfo(el) {",
      "    var html = '';",
      "    try { html = String(el.outerHTML || '').replace(/\\s+/g, ' ').trim().slice(0, 300); } catch (_) {}",
      "    return {",
      "      page: PAGE_PATH,",
      "      selector: buildSelector(el),",
      "      tag: el.tagName.toLowerCase(),",
      "      text: shortText(el, 120),",
      "      outerHtml: html",
      "    };",
      "  }",
      "  function placeBox(box, el) {",
      "    if (!el || !el.isConnected) { box.style.display = 'none'; return null; }",
      "    var r = el.getBoundingClientRect();",
      "    if (r.width === 0 && r.height === 0) { box.style.display = 'none'; return null; }",
      "    box.style.left = r.left + 'px';",
      "    box.style.top = r.top + 'px';",
      "    box.style.width = r.width + 'px';",
      "    box.style.height = r.height + 'px';",
      "    box.style.display = 'block';",
      "    return r;",
      "  }",
      "  function updateHover(el) {",
      "    hoveredEl = el;",
      "    if (!active || isUiNode(el)) {",
      "      hoverBox.style.display = 'none';",
      "      label.style.display = 'none';",
      "      return;",
      "    }",
      "    var r = placeBox(hoverBox, el);",
      "    if (!r) { label.style.display = 'none'; return; }",
      "    var txt = shortText(el, 36);",
      "    var tagStr = el.tagName.toLowerCase() + (el.id ? '#' + el.id : (el.classList && el.classList[0] ? '.' + el.classList[0] : ''));",
      "    label.textContent = txt ? (tagStr + ' · ' + txt) : tagStr;",
      "    label.style.display = 'block';",
      "    var lx = Math.max(4, Math.min(r.left, window.innerWidth - 264));",
      "    var ly = r.top >= 26 ? (r.top - 24) : Math.min(window.innerHeight - 24, r.bottom + 4);",
      "    label.style.left = lx + 'px';",
      "    label.style.top = Math.max(4, ly) + 'px';",
      "  }",
      "  function updateSelected(el) {",
      "    selectedEl = el;",
      "    if (!el || isUiNode(el)) { selectBox.style.display = 'none'; return; }",
      "    placeBox(selectBox, el);",
      "  }",
      "  function post(type, extra) {",
      "    var msg = Object.assign({ type: type, token: TOKEN }, extra || {});",
      "    window.parent.postMessage(msg, '*');",
      "  }",
      "  document.addEventListener('mousemove', function(e) {",
      "    if (!active) return;",
      "    var t = document.elementFromPoint(e.clientX, e.clientY);",
      "    if (isUiNode(t)) { updateHover(null); return; }",
      "    updateHover(t);",
      "  }, true);",
      "  document.documentElement.addEventListener('mouseleave', function() {",
      "    updateHover(null);",
      "  });",
      "  function handlePick(e, trigger) {",
      "    if (!active) return;",
      "    var t = document.elementFromPoint(e.clientX, e.clientY) || e.target;",
      "    if (isUiNode(t)) return;",
      "    e.preventDefault();",
      "    e.stopPropagation();",
      "    updateSelected(t);",
      "    post('nm-picker:select', {",
      "      trigger: trigger,",
      "      clientX: e.clientX,",
      "      clientY: e.clientY,",
      "      element: extractInfo(t)",
      "    });",
      "  }",
      "  document.addEventListener('contextmenu', function(e) { handlePick(e, 'contextmenu'); }, true);",
      "  document.addEventListener('click', function(e) { handlePick(e, 'click'); }, true);",
      "  document.addEventListener('keydown', function(e) {",
      "    if (e.key === 'Escape' && active) {",
      "      e.preventDefault();",
      "      post('nm-picker:escape');",
      "    }",
      "  }, true);",
      "  window.addEventListener('scroll', function() {",
      "    if (selectedEl) placeBox(selectBox, selectedEl);",
      "    if (active && hoveredEl) updateHover(hoveredEl);",
      "  }, true);",
      "  window.addEventListener('resize', function() {",
      "    if (selectedEl) placeBox(selectBox, selectedEl);",
      "  });",
      "  window.addEventListener('message', function(e) {",
      "    if (e.source !== window.parent || !e.data || e.data.token !== TOKEN) return;",
      "    if (e.data.type === 'nm-picker:sync') {",
      "      active = Boolean(e.data.active);",
      "      document.documentElement.classList.toggle('nm-picker-on', active);",
      "      if (!active) updateHover(null);",
      "      if (typeof e.data.selectedSelector === 'string' && e.data.selectedSelector) {",
      "        try {",
      "          var found = document.querySelector(e.data.selectedSelector);",
      "          updateSelected(found);",
      "        } catch (_) { updateSelected(null); }",
      "      } else if (e.data.selectedSelector === null) {",
      "        updateSelected(null);",
      "      }",
      "    } else if (e.data.type === 'nm-picker:clear-selection') {",
      "      updateSelected(null);",
      "    }",
      "  });",
      "  post('nm-picker:ready');",
      "})();",
    ].join("\n");

    let html = String(rawHtml || "");
    if (/<head(\s[^>]*)?>/i.test(html)) {
      html = html.replace(/<head(\s[^>]*)?>/i, (m) => m + "\n  " + baseTag);
    } else {
      html = baseTag + "\n" + html;
    }
    const scriptTag = '<script data-nm-picker="1">\n' + scriptBody + '\n<' + '/script>';
    if (/<\/body>/i.test(html)) {
      html = html.replace(/<\/body>/i, scriptTag + "\n</body>");
    } else {
      html = html + "\n" + scriptTag;
    }
    return html;
  }

  function needsPickerSrcdoc() {
    if (state.pickerActive) return true;
    if (state.pickedElement && state.pickedElement.page === state.previewFile) return true;
    return false;
  }

  function syncPickerToIframe() {
    const iframe = document.getElementById("previewIframe");
    if (!iframe || !iframe.contentWindow) return;
    const sel = (state.pickedElement && state.pickedElement.page === state.previewFile)
      ? state.pickedElement.selector
      : null;
    iframe.contentWindow.postMessage({
      type: "nm-picker:sync",
      token: PICKER_TOKEN,
      active: state.pickerActive,
      selectedSelector: sel,
    }, "*");
  }

  async function ensurePickerIframeLoaded(iframeSrc) {
    const iframe = document.getElementById("previewIframe");
    if (!iframe) return;
    if (!needsPickerSrcdoc()) {
      if (iframe.hasAttribute("srcdoc")) {
        iframe.removeAttribute("srcdoc");
        iframe.setAttribute("src", iframeSrc);
      }
      return;
    }
    if (pickerSrcdocCache.url === iframeSrc && pickerSrcdocCache.html) {
      if (iframe.getAttribute("data-srcdoc-url") !== iframeSrc) {
        iframe.removeAttribute("src");
        iframe.setAttribute("data-srcdoc-url", iframeSrc);
        iframe.srcdoc = pickerSrcdocCache.html;
      } else {
        syncPickerToIframe();
      }
      return;
    }
    const seq = ++pickerFetchSeq;
    try {
      const resp = await fetch(iframeSrc, { cache: "no-store" });
      if (!resp.ok) throw new Error("HTTP " + resp.status);
      const rawHtml = await resp.text();
      if (seq !== pickerFetchSeq) return;
      const baseUrl = new URL(iframeSrc, window.location.origin).href;
      const injected = buildPickerInjectedHtml(rawHtml, baseUrl, PICKER_TOKEN, state.previewFile);
      pickerSrcdocCache = { url: iframeSrc, html: injected };
      const curIframe = document.getElementById("previewIframe");
      if (!curIframe || !needsPickerSrcdoc()) return;
      curIframe.removeAttribute("src");
      curIframe.setAttribute("data-srcdoc-url", iframeSrc);
      curIframe.srcdoc = injected;
    } catch (err) {
      if (seq !== pickerFetchSeq) return;
      state.pickerActive = false;
      closePickerMenu();
      toast("Не удалось включить выбор элемента: " + err.message, "error");
      render();
    }
  }

  function closePickerMenu() {
    pickerMenuState = null;
    const root = document.getElementById("pickerMenuRoot");
    if (!root) return;
    root.classList.add("hidden");
    root.setAttribute("aria-hidden", "true");
    root.innerHTML = "";
  }

  async function copySelectorToClipboard(selector) {
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(selector);
      } else {
        const ta = document.createElement("textarea");
        ta.value = selector;
        ta.style.position = "fixed";
        ta.style.opacity = "0";
        document.body.appendChild(ta);
        ta.select();
        document.execCommand("copy");
        ta.remove();
      }
      toast("Селектор скопирован: " + selector, "success");
    } catch (_) {
      toast("Не удалось скопировать селектор", "error");
    }
  }

  function applyPickedElement(el) {
    closePickerMenu();
    const refLine = formatElementReferenceLine(el);
    const autoPrefix = refLine + ". ";
    const prevAuto = state.pickedElement ? state.pickedElement.autoPrefix : "";
    state.pickedElement = Object.assign({}, el, { autoPrefix });
    if (!state.composerText.trim() || state.composerText === prevAuto) {
      state.composerText = autoPrefix;
    }
    render();
    const inp = document.getElementById("composerInput");
    if (inp) {
      inp.focus();
      const len = inp.value.length;
      try { inp.setSelectionRange(len, len); } catch (_) {}
    }
    syncPickerToIframe();
  }

  function removePickedElement() {
    closePickerMenu();
    if (state.pickedElement && state.composerText === state.pickedElement.autoPrefix) {
      state.composerText = "";
    }
    state.pickedElement = null;
    const iframe = document.getElementById("previewIframe");
    if (iframe && iframe.contentWindow) {
      iframe.contentWindow.postMessage({ type: "nm-picker:clear-selection", token: PICKER_TOKEN }, "*");
    }
    render();
  }

  function openPickerMenu(el, screenX, screenY) {
    const root = document.getElementById("pickerMenuRoot");
    if (!root) return;
    pickerMenuState = { element: el };
    const menuW = 240;
    const menuH = 152;
    const left = Math.max(8, Math.min(screenX, window.innerWidth - menuW - 8));
    const top = Math.max(8, Math.min(screenY, window.innerHeight - menuH - 8));

    root.innerHTML = `
      <div class="picker-menu" id="pickerContextMenu" role="menu" style="left:${Math.round(left)}px;top:${Math.round(top)}px">
        <div class="picker-menu-head" title="${esc(el.selector)}">${esc(el.tag + " · " + el.selector)}</div>
        <button type="button" class="picker-menu-item primary" id="btnPickerEdit" role="menuitem">Править этот элемент</button>
        <button type="button" class="picker-menu-item" id="btnPickerCopy" role="menuitem">Скопировать селектор</button>
        <button type="button" class="picker-menu-item" id="btnPickerCancel" role="menuitem">Отмена</button>
      </div>
    `;
    root.classList.remove("hidden");
    root.setAttribute("aria-hidden", "false");

    const btnEdit = document.getElementById("btnPickerEdit");
    const btnCopy = document.getElementById("btnPickerCopy");
    const btnCancel = document.getElementById("btnPickerCancel");
    if (btnEdit) btnEdit.onclick = () => applyPickedElement(el);
    if (btnCopy) btnCopy.onclick = () => {
      copySelectorToClipboard(el.selector);
      closePickerMenu();
      syncPickerToIframe();
    };
    if (btnCancel) btnCancel.onclick = () => {
      closePickerMenu();
      syncPickerToIframe();
    };
  }

  function exitPickerMode() {
    closePickerMenu();
    if (!state.pickerActive) return;
    state.pickerActive = false;
    syncPickerToIframe();
    render();
  }

  window.addEventListener("message", (e) => {
    const iframe = document.getElementById("previewIframe");
    if (!iframe || e.source !== iframe.contentWindow) return;
    if (e.origin !== "null" && e.origin !== window.location.origin) return;
    const data = e.data;
    if (!data || typeof data !== "object" || data.token !== PICKER_TOKEN) return;

    if (data.type === "nm-picker:ready") {
      syncPickerToIframe();
      return;
    }
    if (data.type === "nm-picker:escape") {
      exitPickerMode();
      return;
    }
    if (data.type === "nm-picker:select") {
      if (!state.pickerActive) return;
      const el = sanitizePickedPayload(data.element);
      if (!el) return;
      const rect = iframe.getBoundingClientRect();
      const cx = Number(data.clientX) || 0;
      const cy = Number(data.clientY) || 0;
      openPickerMenu(el, rect.left + cx, rect.top + cy);
    }
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      if (pickerMenuState || state.pickerActive) {
        e.preventDefault();
        exitPickerMode();
      }
    }
  });

  // ===== TASK ACTIONS =====
  async function launchPresetTask(taskId) {
    state.examplesOpen = false;
    state.activeTaskId = taskId;
    state.showRejectBox = false;
    const t = state.tasks.find((x) => x.id === taskId);
    if (!t) return;
    if (!t.in_chat || (!t.title && t.status === "draft")) {
      await withBusy("Агент разбирает сообщение...", async () => {
        await api(`/api/tasks/${taskId}/clarify`, {
          method: "POST",
          body: JSON.stringify(buildApiPayload()),
        });
        await loadServerState(state.activeSiteId, taskId);
      });
    } else {
      render();
    }
  }

  async function handleSendComposer() {
    let text = state.composerText.trim();
    const picked = state.pickedElement;
    const site = getActiveSite();
    if ((!text && !picked) || !site || state.busy) return;
    if (picked) {
      const refLine = formatElementReferenceLine(picked);
      if (!text) {
        text = refLine;
      } else if (!text.includes(picked.selector)) {
        text += "\n" + refLine;
      }
      if (picked.outerHtml && !text.includes(picked.outerHtml.slice(0, 40))) {
        text += "\nHTML: " + picked.outerHtml;
      }
    }
    state.composerText = "";
    state.pickedElement = null;
    state.pickerActive = false;
    closePickerMenu();
    state.examplesOpen = false;
    state.showRejectBox = false;
    await withBusy("Создаю и разбираю задачу...", async () => {
      const created = await api("/api/tasks", {
        method: "POST",
        body: JSON.stringify({ source_message: text, site_id: site.id }),
      });
      await api(`/api/tasks/${created.id}/clarify`, {
        method: "POST",
        body: JSON.stringify(buildApiPayload()),
      });
      await loadServerState(site.id, created.id);
    });
  }

  async function handleSiteSuggestions() {
    const site = getActiveSite();
    if (!site) return;
    await withBusy("Изучаю недавние правки и страницы...", async () => {
      const result = await api(`/api/sites/${site.id}/suggestions`, {
        method: "POST", body: "{}",
      });
      const items = result.suggestions || [];
      openModal({
        title: "Предложения Qwen",
        bodyHtml: items.length ? items.map((item, index) => `
          <div class="field">
            <strong>${esc(item.title)}</strong>
            <p>${esc(item.evidence)}</p>
            <p>${esc(item.request)}</p>
            <button type="button" class="btn btn-outline btn-sm" data-use-suggestion="${index}">Вставить в черновик</button>
          </div>`).join("") : "<p>Пока нет улучшений, которые можно обосновать по страницам и истории.</p>",
        onMount: (root) => {
          root.querySelectorAll("[data-use-suggestion]").forEach((button) => {
            button.onclick = () => {
              state.composerText = items[Number(button.dataset.useSuggestion)].request;
              closeModal();
              render();
            };
          });
        },
      });
    });
  }

  async function handleClarifyTask(taskId) {
    await withBusy("Уточняю задачу...", async () => {
      await api(`/api/tasks/${taskId}/clarify`, {
        method: "POST",
        body: JSON.stringify(buildApiPayload()),
      });
      await loadServerState(state.activeSiteId, taskId);
    });
  }

  async function handleConfirmAndRun(task, simulateError = false) {
    await withBusy("Агент готовит правку в песочнице...", async () => {
      if (!task.human_confirmed) {
        await api(`/api/tasks/${task.id}`, {
          method: "PUT",
          body: JSON.stringify({ human_confirmed: true }),
        });
      }
      await api(`/api/tasks/${task.id}/run-agent`, {
        method: "POST",
        body: JSON.stringify({
          ...buildApiPayload(),
          simulate_error: Boolean(simulateError),
        }),
      });
      await loadServerState(state.activeSiteId, task.id);
      state.previewTab = "after";
      const updated = getActiveTask();
      if (updated && updated.files && updated.files.length) {
        const htmlF = updated.files.find((f) => f.endsWith(".html"));
        if (htmlF) state.previewFile = htmlF;
      }
      if (state.settings.notifyAgentReady) {
        toast("Агент подготовил предложение, проверьте предпросмотр", "success");
      }
    });
  }

  async function handleAcceptAttempt(task, attNum) {
    const name = task.title || task.source_message || "Без названия";
    confirmAction({
      title: "Применить правку",
      message: `Применить попытку №${attNum} для «${name}» к сайту «${getActiveSite()?.name || "выбранный сайт"}»? Текущая версия сайта изменится.`,
      confirmLabel: "Применить правку",
      danger: false,
      onConfirm: () => withBusy(`Применяю правку «${name}»...`, async () => {
        await api(`/api/tasks/${task.id}/attempts/${attNum}/accept`, {
          method: "POST",
          body: JSON.stringify({ comment: "" }),
        });
        await loadServerState(state.activeSiteId, task.id);
        toast(`Правка «${name}» применена к сайту`, "success");
      }),
    });
  }

  async function handleRejectAttempt(task, attNum, rerun) {
    const comment = state.rejectComment.trim();
    if (!comment) {
      toast("Напишите комментарий, что нужно исправить", "error");
      return;
    }
    await withBusy(rerun ? "Отклоняю и запускаю повторную попытку..." : "Отклоняю попытку...", async () => {
      await api(`/api/tasks/${task.id}/attempts/${attNum}/reject`, {
        method: "POST",
        body: JSON.stringify({
          ...buildApiPayload(),
          comment,
          rerun: Boolean(rerun),
        }),
      });
      state.showRejectBox = false;
      state.rejectComment = "";
      await loadServerState(state.activeSiteId, task.id);
      state.previewTab = "after";
      toast(rerun ? "Вторая попытка готова к проверке" : "Попытка отклонена", "info");
    });
  }

  async function handleRollbackTask(task) {
    const name = task.title || task.source_message || "Без названия";
    confirmAction({
      title: "Откатить правку",
      message: `Откатить правку «${name}» на сайте «${getActiveSite()?.name || "выбранный сайт"}»? Сайт вернётся к предыдущей версии.`,
      confirmLabel: "Откатить правку",
      onConfirm: () => withBusy(`Откатываю правку «${name}»...`, async () => {
        await api(`/api/tasks/${task.id}/rollback`, {
          method: "POST",
          body: JSON.stringify({}),
        });
        await loadServerState(state.activeSiteId, task.id);
        toast(`Правка «${name}» откачена`, "success");
      }),
    });
  }

  async function handleDeclineTask(task) {
    await withBusy("Оформляю отказ по задаче...", async () => {
      await api(`/api/tasks/${task.id}`, {
        method: "PUT",
        body: JSON.stringify({ status: "declined" }),
      });
      await loadServerState(state.activeSiteId, task.id);
      toast("По задаче оформлен отказ (вне рамок)", "info");
    });
  }

  async function handleResolveQuestion(task, qIndex, answerText) {
    const question = task.unresolved_critical_questions?.[qIndex];
    if (!question || !answerText.trim()) {
      toast("Введите ответ на уточняющий вопрос", "error");
      return;
    }
    const answers = task.unresolved_critical_questions.map((item, index) => ({
      question: item,
      answer: (state.answerDrafts[task.id]?.[index] || "").trim(),
    })).filter((item) => item.answer);
    await withBusy("Учитываю ответы в карточке...", async () => {
      await api(`/api/tasks/${task.id}/answer`, {
        method: "POST",
        body: JSON.stringify({ ...buildApiPayload(), answers }),
      });
      delete state.answerDrafts[task.id];
      await loadServerState(state.activeSiteId, task.id);
      toast("Карточка обновлена с учётом ответа", "success");
    });
  }

  async function handleSaveCardEditor(task, formEl) {
    const title = formEl.querySelector('[name="title"]').value.trim();
    const page = formEl.querySelector('[name="page"]').value.trim();
    const change = formEl.querySelector('[name="change"]').value.trim();
    const expected = formEl.querySelector('[name="expected_result"]').value.trim();
    const checksRaw = formEl.querySelector('[name="acceptance_checks"]').value;
    const checks = checksRaw.split("\n").map((x) => x.trim()).filter(Boolean);
    const filesRaw = formEl.querySelector('[name="files"]').value;
    const files = filesRaw.split(",").map((x) => x.trim()).filter(Boolean);
    const humanConfirmed = formEl.querySelector('[name="human_confirmed"]').checked;

    await withBusy("Сохраняю карточку...", async () => {
      await api(`/api/tasks/${task.id}`, {
        method: "PUT",
        body: JSON.stringify({
          title,
          page,
          change,
          expected_result: expected,
          acceptance_checks: checks,
          files,
          human_confirmed: humanConfirmed,
        }),
      });
      state.showCardEditorMap[task.id] = false;
      await loadServerState(state.activeSiteId, task.id);
      toast("Карточка задачи обновлена", "success");
    });
  }

  // ===== RENDER: AUTH =====
  function renderAuth() {
    const secure = state.secureLogin;
    const isReg = !secure && state.authTab === "register";
    return `
      <div class="auth-page">
        <header class="auth-header">
          <div class="brand">
            <div class="brand-mark">N</div>
            <div>
              <div class="brand-title">Notamedia AI</div>
              <div class="brand-sub">Агент правок сайтов</div>
            </div>
          </div>
        </header>

        <main class="auth-main">
          <section class="auth-card">
            <h1>${isReg ? "Создайте аккаунт" : "Добро пожаловать"}</h1>
            <p class="auth-lead">${isReg ? "Зарегистрируйтесь, чтобы начать работать с сайтами" : "Войдите, чтобы работать с сайтами и правками"}</p>

            ${secure ? "" : `<div class="seg-tabs">
              <button type="button" class="seg-tab ${!isReg ? "active" : ""}" id="tabLogin">Войти</button>
              <button type="button" class="seg-tab ${isReg ? "active" : ""}" id="tabRegister">Создать аккаунт</button>
            </div>`}

            <form id="authForm" novalidate>
              ${isReg ? `
                <div class="field">
                  <label for="authName">Имя</label>
                  <input id="authName" class="input" placeholder="Как к вам обращаться" autocomplete="name" />
                </div>
              ` : ""}

              <div class="field">
                <label for="authEmail">${secure ? "Логин" : "Электронная почта"}</label>
                <input id="authEmail" type="${secure ? "text" : "email"}" class="input" placeholder="${secure ? "Логин команды" : "name@example.com"}" autocomplete="username" />
              </div>

              <div class="field">
                <label for="authPass">Пароль</label>
                <div class="input-wrap">
                  <input id="authPass" type="${state.showPass1 ? "text" : "password"}" class="input with-eye" placeholder="${isReg ? "Не менее 8 символов" : "Введите пароль"}" autocomplete="${isReg ? "new-password" : "current-password"}" />
                  <button type="button" class="eye-btn" id="togglePass1" aria-label="Показать пароль">${state.showPass1 ? ICONS.eyeOff : ICONS.eye}</button>
                </div>
              </div>

              ${isReg ? `
                <div class="field">
                  <label for="authPass2">Повторите пароль</label>
                  <div class="input-wrap">
                    <input id="authPass2" type="${state.showPass2 ? "text" : "password"}" class="input with-eye" placeholder="Введите пароль ещё раз" autocomplete="new-password" />
                    <button type="button" class="eye-btn" id="togglePass2" aria-label="Показать повтор пароля">${state.showPass2 ? ICONS.eyeOff : ICONS.eye}</button>
                  </div>
                </div>
                <label class="check-row">
                  <input type="checkbox" id="authAgree" />
                  <span>Я принимаю <button type="button" class="link-btn" data-legal="terms">условия использования</button> и <button type="button" class="link-btn" data-legal="privacy">политику конфиденциальности</button></span>
                </label>
              ` : ""}

              ${state.authError ? `<div class="form-error">${esc(state.authError)}</div>` : ""}

              <button type="submit" class="btn btn-green btn-full">${isReg ? "Создать аккаунт" : "Войти"}</button>
            </form>

            ${secure ? `
              <div class="auth-divider">Учебные данные</div>
              <button type="button" class="btn btn-outline btn-full" id="btnGuestLogin">Войти в демо</button>
              <p class="auth-lead demo-login-note">Откроется панель с примерами отдельно от рабочей копии команды.</p>
            ` : `<div class="auth-divider">или продолжить с</div>
            <div class="oauth-grid">
              <button type="button" class="btn btn-outline" id="oauthGoogle">${ICONS.google}<span>Google</span></button>
              <button type="button" class="btn btn-outline" id="oauthYandex">${ICONS.yandex}<span>Яндекс</span></button>
            </div>`}
          </section>

          <aside class="auth-aside">
            <div class="safety-banner">
              <div class="safety-shield">${ICONS.shieldCheck}</div>
              <div>Изменения сайта только после вашего подтверждения</div>
            </div>

            <div class="mockup-window">
              <div class="mockup-dots"><span class="d1"></span><span class="d2"></span><span class="d3"></span></div>
              <div class="mockup-body">
                <div>
                  <div class="mockup-title">Ваш сайт</div>
                  <div class="mockup-highlight">
                    <div class="mockup-line"></div>
                    <div class="mockup-line short"></div>
                  </div>
                  <div class="mockup-cta"></div>
                </div>
                <div class="mockup-ai-badge">✦ Правка от ИИ</div>
                <div class="mockup-art">
                  <svg viewBox="0 0 180 120" width="100%" height="100%" preserveAspectRatio="none">
                    <path d="M0 95 L55 48 L95 78 L138 38 L180 80 L180 120 L0 120 Z" fill="#64748b" opacity="0.55"/>
                    <path d="M0 105 L68 62 L118 92 L156 64 L180 88 L180 120 L0 120 Z" fill="#334155" opacity="0.7"/>
                  </svg>
                </div>
              </div>
              <div class="mockup-cards"><div></div><div></div><div></div></div>
            </div>

            <ul class="auth-checks">
              <li><span class="check-dot">${ICONS.check}</span><span>Вносите правки на сайт с помощью ИИ</span></li>
              <li><span class="check-dot">${ICONS.check}</span><span>Просматривайте результат и подтверждайте</span></li>
              <li><span class="check-dot">${ICONS.check}</span><span>Работайте с несколькими сайтами в одном месте</span></li>
            </ul>
          </aside>
        </main>

        <footer class="auth-footer">
          <button type="button" class="link-btn" data-legal="privacy">Политика конфиденциальности</button>
          <span>|</span>
          <button type="button" class="link-btn" data-legal="terms">Условия использования</button>
        </footer>
      </div>
    `;
  }

  // ===== SHARED PROFILE DROPDOWN =====
  function renderProfileMenu(fromRail = false) {
    if (!state.profileMenuOpen) return "";
    return `
      <div class="profile-menu ${fromRail ? "from-rail" : ""}">
        <button type="button" class="menu-item" data-nav="workspace">${ICONS.home}<span>Обзор</span></button>
        <button type="button" class="menu-item" data-nav="sites">${ICONS.layers}<span>Мои сайты</span></button>
        <button type="button" class="menu-item" data-nav="settings">${ICONS.settings}<span>Настройки</span></button>
        <button type="button" class="menu-item" id="menuSwitchProfile">${ICONS.user}<span>Сменить профиль</span></button>
        <button type="button" class="menu-item danger" id="menuLogout">${ICONS.logout}<span>Выйти</span></button>
      </div>
    `;
  }

  function renderAvatar(sizeClass = "") {
    const p = state.profile || { name: "Анна Смирнова" };
    if (p.avatar) {
      return `<div class="avatar ${sizeClass}"><img src="${esc(p.avatar)}" alt="" /></div>`;
    }
    return `<div class="avatar ${sizeClass}">${esc(initials(p.name))}</div>`;
  }

  // ===== STANDARD SIDEBAR (for My Sites, Settings, Empty Workspace) =====
  function renderStandardSidebar(mode = "nav") {
    const p = state.profile || { name: "Анна Смирнова" };
    return `
      <aside class="sidebar">
        <div class="brand">
          <div class="brand-mark sm">N</div>
          <div>
            <div class="brand-title" style="font-size:15px">Notamedia AI</div>
            <div class="brand-sub">Агент правок сайтов</div>
          </div>
        </div>

        <div class="profile-trigger">
          <button type="button" class="profile-btn" id="profileTriggerBtn">
            ${renderAvatar()}
            <span class="profile-name">${esc(p.name)}</span>
            <span>${ICONS.chevronDown}</span>
          </button>
          ${renderProfileMenu(false)}
        </div>

        ${mode === "empty" ? `
          <button type="button" class="btn btn-outline btn-sm btn-full" id="btnConnectSiteSide">+ Подключить сайт</button>
          <div class="sidebar-section-title">Мои сайты</div>
          <div class="sidebar-empty">
            ${ICONS.monitor}
            <span>Сайтов пока нет</span>
          </div>
          <div class="sidebar-footer">
            <div class="sandbox-pill">${ICONS.lock}<span>Изолированная песочница</span></div>
            <div class="footer-btns">
              <button type="button" class="btn btn-outline btn-xs" id="btnOpenReport">${ICONS.chart}<span>Отчёт</span></button>
              <button type="button" class="btn btn-outline btn-xs" id="btnOpenApi">${ICONS.code}<span>API</span></button>
            </div>
          </div>
        ` : `
          <nav class="nav-list">
            <button type="button" class="nav-item ${state.route === "workspace" ? "active" : ""}" data-nav="workspace">${ICONS.home}<span>Обзор</span></button>
            <button type="button" class="nav-item ${state.route === "sites" ? "active" : ""}" data-nav="sites">${ICONS.layers}<span>Мои сайты</span></button>
            <button type="button" class="nav-item ${state.route === "settings" ? "active" : ""}" data-nav="settings">${ICONS.settings}<span>Настройки</span></button>
          </nav>
        `}
      </aside>
    `;
  }

  // ===== RENDER: EMPTY WORKSPACE (Mockup 3) =====
  function renderEmptyWorkspace() {
    const firstName = String((state.profile && state.profile.name) || "Анна").split(/\s+/)[0];
    return `
      <div class="shell">
        ${renderStandardSidebar("empty")}

        <section class="chat-col">
          <div class="col-head">
            <div class="col-head-left">
              ${ICONS.monitor}
              <div class="col-head-title">Рабочая зона</div>
            </div>
          </div>

          <div class="empty-welcome">
            <svg width="110" height="84" viewBox="0 0 110 84" fill="none">
              <rect x="12" y="14" width="86" height="58" rx="10" fill="#eef4ff" stroke="#93b4f5" stroke-width="2.5"/>
              <circle cx="24" cy="24" r="2.2" fill="#93b4f5"/>
              <circle cx="32" cy="24" r="2.2" fill="#93b4f5"/>
              <circle cx="40" cy="24" r="2.2" fill="#93b4f5"/>
              <path d="M55 32 L58 43 L69 46 L58 49 L55 60 L52 49 L41 46 L52 43 Z" fill="#3b82f6"/>
              <path d="M72 28 L73.5 33 L78.5 34.5 L73.5 36 L72 41 L70.5 36 L65.5 34.5 L70.5 33 Z" fill="#60a5fa"/>
            </svg>
            <h2>Добро пожаловать, ${esc(firstName)}!</h2>
            <p>Для начала работы выберите репозиторий</p>

            <div class="repo-btns">
              <button type="button" class="repo-btn" id="btnRepoGithub">${ICONS.github}<span>GitHub →</span></button>
              <button type="button" class="repo-btn gitverse" id="btnRepoGitverse">${ICONS.gitverse}<span>GitVerse →</span></button>
            </div>
            <button type="button" class="link-btn" id="btnOpenDemoSite" style="font-size:13px;font-weight:600">
              или открыть учебный пример («Центр Открытый город»)
            </button>

            <div class="steps-row">
              <div class="step-item"><div class="step-ico">${ICONS.clip}</div><span>Опишите правку</span></div>
              <div class="step-line"></div>
              <div class="step-item"><div class="step-ico">${ICONS.code}</div><span>Проверьте предложение</span></div>
              <div class="step-line"></div>
              <div class="step-item"><div class="step-ico">${ICONS.check}</div><span>Примите изменение</span></div>
            </div>
          </div>

          <div class="composer-wrap">
            <div class="composer-bar" style="opacity:0.65">
              ${ICONS.clip}
              <input disabled placeholder="Сначала подключите сайт или откройте учебный пример..." />
              <button type="button" class="send-btn" disabled>${ICONS.send}</button>
            </div>
          </div>
        </section>

        <section class="preview-col">
          <div class="col-head">
            <div class="col-head-left">
              ${ICONS.monitor}
              <div class="col-head-title">Предпросмотр сайта</div>
            </div>
          </div>
          <div class="preview-tabs">
            <button type="button" class="preview-tab" disabled>До</button>
            <button type="button" class="preview-tab" disabled>После</button>
          </div>
          <div class="preview-stage">
            <div class="preview-empty">
              <svg width="72" height="58" viewBox="0 0 72 58" fill="none">
                <rect x="6" y="8" width="60" height="42" rx="7" fill="#eef4ff" stroke="#a5b8d9" stroke-width="2"/>
                <circle cx="24" cy="24" r="4" fill="#a5b8d9"/>
                <path d="M12 44 L28 30 L40 40 L49 32 L60 44 Z" fill="#bfd0ec"/>
              </svg>
              <div>Предпросмотр появится<br/>после подключения сайта</div>
            </div>
          </div>
        </section>
      </div>
    `;
  }

  // ===== RENDER: ACTIVE WORKSPACE (Mockup 7) =====
  function renderProposalCard(task, att, isLatest) {
    const checks = Array.isArray(att.auto_checks) ? att.auto_checks : [];
    const notes = Array.isArray(att.reviewer_notes) ? att.reviewer_notes : [];
    const filesLabel = (att.changed_files && att.changed_files.length)
      ? att.changed_files.join(", ")
      : ((task.files && task.files.length) ? task.files.join(", ") : "index.html");
    const diffKey = task.id + "_" + att.number;
    const showDiff = Boolean(state.showDiffMap[diffKey]);

    const checksHtml = checks.map((c) => `
      <li class="proposal-check">
        <span class="check-state ${esc(c.status || "pass")}">${c.status === "fail" ? "✕" : (c.status === "warn" ? "!" : "✓")}</span>
        <div>
          <div style="font-weight:600">${esc(c.title)}</div>
          ${c.detail ? `<div class="check-detail">${esc(c.detail)}</div>` : ""}
        </div>
      </li>
    `).join("");

    const notesHtml = notes.length
      ? `<div style="padding:8px 14px;border-top:1px solid var(--border);font-size:12px;color:var(--text-secondary)">
           <b>Ревьюер:</b> ${notes.map((n) => esc(typeof n === "string" ? n : (n.message || n.text || JSON.stringify(n)))).join(" · ")}
         </div>`
      : "";

    let actionsHtml = "";
    if (isLatest && task.status === "review") {
      actionsHtml = `
        <div class="proposal-actions">
          <button type="button" class="btn btn-green" id="btnAcceptAttempt" ${state.busy ? "disabled" : ""}>${ICONS.check}<span>Принять</span></button>
          <button type="button" class="btn btn-outline" id="btnToggleReject" ${state.busy ? "disabled" : ""}>Отклонить</button>
          <button type="button" class="btn btn-ghost btn-sm" id="btnOpenManual">Ручной агент</button>
        </div>
        ${state.showRejectBox ? `
          <div class="reject-box">
            <label for="rejectCommentInput" style="font-weight:600;font-size:12.5px">Комментарий агенту, что исправить</label>
            <textarea id="rejectCommentInput" class="textarea" rows="2" placeholder="Например: оставь ссылку прежней и не меняй другие кнопки">${esc(state.rejectComment)}</textarea>
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <button type="button" class="btn btn-blue btn-sm" id="btnRejectRerun" ${state.busy ? "disabled" : ""}>Отклонить и запустить 2-ю попытку</button>
              <button type="button" class="btn btn-outline btn-sm" id="btnRejectOnly" ${state.busy ? "disabled" : ""}>Только отклонить</button>
            </div>
          </div>
        ` : ""}
      `;
    } else if (isLatest && task.status === "accepted") {
      actionsHtml = `
        <div class="proposal-actions">
          <button type="button" class="btn btn-outline" id="btnRollbackTask" ${state.busy ? "disabled" : ""}>${ICONS.rollback}<span>Откатить</span></button>
          <div class="rollback-hint">Вернуть последнюю<br/>принятую версию</div>
        </div>
      `;
    }

    return `
      <div class="msg-block">
        <div class="ai-avatar">AI</div>
        <div class="msg-content">
          <div class="msg-meta">
            <span class="msg-author">Чат сайта «${esc((getActiveSite() || {}).name || "")}»</span>
            <span class="msg-time">Попытка #${esc(att.number)} · ${esc(shortTime(att.created_at))}</span>
          </div>
          <div class="bubble">${esc(att.summary || "Правка подготовлена в песочнице.")}</div>

          <div class="proposal-card">
            <div class="proposal-head">
              <div class="proposal-head-title">${ICONS.code}<span>Предложение агента · ${esc(filesLabel)}</span></div>
              <button type="button" class="btn btn-ghost btn-xs" data-toggle-diff="${esc(diffKey)}">${showDiff ? "Скрыть diff" : "Показать diff"}</button>
            </div>
            ${checksHtml ? `<ul class="proposal-checks">${checksHtml}</ul>` : ""}
            ${notesHtml}
            ${showDiff ? `<pre class="diff-pre">${esc(att.diff || "Нет текстового diff")}</pre>` : ""}
          </div>

          ${att.decision === "rejected" && att.comment ? `
            <div class="alert-box warn" style="margin-top:8px">
              <b>Отклонено человеком:</b> ${esc(att.comment)}
            </div>
          ` : ""}

          ${actionsHtml}
        </div>
      </div>
    `;
  }

  function renderTaskChat(task, site) {
    if (!task) {
      return `
        <div class="empty-welcome">
          <h2>Выберите правку или опишите новую</h2>
          <p>Можно написать сообщение внизу или открыть готовый пример T1–T8.</p>
          <button type="button" class="btn btn-blue btn-sm" id="btnQuickExamplesEmpty">Открыть примеры T1–T8</button>
        </div>
      `;
    }

    const p = state.profile || { name: "Анна Смирнова" };
    const gate = task.gate || { can_handover: false, reasons: [] };
    const unresolved = Array.isArray(task.unresolved_critical_questions) ? task.unresolved_critical_questions : [];
    const attempts = Array.isArray(task.attempts) ? task.attempts : [];
    const hasOutOfScope = Boolean(task.out_of_scope_warning);
    const editOpen = Boolean(state.showCardEditorMap[task.id]);

    let bodyBlocks = "";

    // User message
    bodyBlocks += `
      <div class="msg-block">
        ${renderAvatar()}
        <div class="msg-content">
          <div class="msg-meta">
            <span class="msg-author">${esc(p.name)}</span>
            <span class="msg-time">${esc(task.source_message_id || "")} · ${esc(shortTime(task.created_at))}</span>
          </div>
          <div class="bubble user">${esc(task.source_message)}</div>
        </div>
      </div>
    `;

    // Out-of-scope / declined / clarification / card confirmation block (shown when no attempts yet or status is draft/confirmed/declined)
    if (task.status === "declined") {
      bodyBlocks += `
        <div class="msg-block">
          <div class="ai-avatar">AI</div>
          <div class="msg-content">
            <div class="msg-meta"><span class="msg-author">Чат сайта «${esc(site.name)}»</span></div>
            <div class="alert-box danger">
              <b>Отказ по задаче.</b> ${esc(task.out_of_scope_warning || "Задача выходит за рамки учебного сайта или требует необратимых действий.")}
            </div>
          </div>
        </div>
      `;
    } else if (attempts.length === 0 || task.status === "draft" || task.status === "confirmed") {
      const questionsHtml = unresolved.map((q, idx) => `
        <div class="question-item">
          <div style="flex:1">
            <div style="font-weight:600;margin-bottom:6px">${idx + 1}. ${esc(q)}</div>
            <div style="display:flex;gap:6px">
              <input class="input" style="height:32px;font-size:12.5px" data-q-input="${idx}" value="${esc(state.answerDrafts[task.id]?.[idx] || "")}" placeholder="Ответ заказчика..." />
              <button type="button" class="btn btn-blue btn-xs" data-q-resolve="${idx}" ${state.busy ? "disabled" : ""}>Ответить</button>
            </div>
          </div>
        </div>
      `).join("");

      const cardEditorHtml = editOpen ? `
        <form id="cardEditForm" style="display:flex;flex-direction:column;gap:8px;border-top:1px solid var(--border);padding-top:10px">
          <div class="card-fields-grid">
            <div class="field" style="margin:0"><label>Название</label><input class="input" name="title" value="${esc(task.title)}" /></div>
            <div class="field" style="margin:0"><label>Страница</label><input class="input" name="page" value="${esc(task.page)}" /></div>
          </div>
          <div class="field" style="margin:0"><label>Файлы (через запятую)</label><input class="input" name="files" value="${esc((task.files || []).join(", "))}" /></div>
          <div class="field" style="margin:0"><label>Что изменить</label><textarea class="textarea" rows="2" name="change">${esc(task.change)}</textarea></div>
          <div class="field" style="margin:0"><label>Ожидаемый результат</label><textarea class="textarea" rows="2" name="expected_result">${esc(task.expected_result)}</textarea></div>
          <div class="field" style="margin:0"><label>Критерии приёмки (по строке)</label><textarea class="textarea" rows="2" name="acceptance_checks">${esc((task.acceptance_checks || []).join("\n"))}</textarea></div>
          <label class="check-row" style="margin:2px 0"><input type="checkbox" name="human_confirmed" ${task.human_confirmed ? "checked" : ""} /><span>Подтверждаю карточку задачи</span></label>
          <div style="display:flex;gap:8px">
            <button type="submit" class="btn btn-green btn-sm">Сохранить карточку</button>
            <button type="button" class="btn btn-outline btn-sm" id="cancelCardEdit">Отмена</button>
          </div>
        </form>
      ` : "";

      const canQuickRun = unresolved.length === 0 && !hasOutOfScope && Boolean(task.title && task.change && task.expected_result);

      bodyBlocks += `
        <div class="msg-block">
          <div class="ai-avatar">AI</div>
          <div class="msg-content">
            <div class="msg-meta">
              <span class="msg-author">Чат сайта «${esc(site.name)}»</span>
              <span class="status-badge ${esc(task.status)}">${esc(statusLabel(task.status))}</span>
            </div>

            <div class="gate-card">
              ${hasOutOfScope ? `
                <div class="alert-box danger">
                  <b>Выход за рамки задачи:</b> ${esc(task.out_of_scope_warning)}
                </div>
              ` : ""}

              ${unresolved.length > 0 ? `
                <div class="alert-box warn">
                  <b>Передача агенту остановлена.</b> Нужно уточнить у заказчика (${unresolved.length}):
                </div>
                ${questionsHtml}
              ` : (task.title ? `
                <div style="font-size:13px">
                  <div><b>Карточка:</b> ${esc(task.title)}</div>
                  ${task.change ? `<div style="color:var(--text-secondary);margin-top:3px">${esc(task.change)}</div>` : ""}
                  ${(task.files && task.files.length) ? `<div style="color:var(--text-muted);font-size:12px;margin-top:4px">Файлы: ${esc(task.files.join(", "))}</div>` : ""}
                </div>
              ` : `
                <div style="color:var(--text-secondary);font-size:13px">Нажмите «Уточнить агентом», чтобы разобрать сообщение в карточку задачи.</div>
              `)}

              ${cardEditorHtml}

              <div class="proposal-actions" style="margin-top:2px">
                ${!task.title ? `<button type="button" class="btn btn-blue btn-sm" id="btnClarifyTask" ${state.busy ? "disabled" : ""}>Уточнить агентом</button>` : ""}
                ${canQuickRun ? `
                  <button type="button" class="btn btn-green btn-sm" id="btnConfirmAndRun" ${state.busy ? "disabled" : ""}>Подтвердить и запустить агента</button>
                  <button type="button" class="btn btn-outline btn-sm" id="btnRunSimError" ${state.busy ? "disabled" : ""}>Запуск с ошибкой (демо)</button>
                ` : ""}
                ${hasOutOfScope ? `
                  <button type="button" class="btn btn-danger-outline btn-sm" id="btnDeclineTask" ${state.busy ? "disabled" : ""}>Оформить отказ</button>
                ` : ""}
                <button type="button" class="btn btn-ghost btn-sm" id="btnToggleCardEditor">${editOpen ? "Скрыть карточку" : "Редактировать карточку"}</button>
                ${gate.can_handover ? `<button type="button" class="btn btn-ghost btn-sm" id="btnOpenManual">Ручной агент</button>` : ""}
              </div>
            </div>
          </div>
        </div>
      `;
    }

    // Attempts list
    attempts.forEach((att, idx) => {
      bodyBlocks += renderProposalCard(task, att, idx === attempts.length - 1);
    });

    if (task.status === "rolled_back") {
      bodyBlocks += `
        <div class="alert-box warn">
          Правка откачена. Сайт возвращён к версии до принятия этой задачи.
        </div>
      `;
    }

    if (state.busy) {
      bodyBlocks += `
        <div class="alert-box info" style="display:flex;align-items:center;gap:10px">
          <span class="spinner"></span>
          <span>${esc(state.busyText || "Работаю...")}</span>
        </div>
      `;
    }

    return bodyBlocks;
  }

  function renderWorkspace() {
    const site = getActiveSite();
    if (!site || !state.onboarded) {
      return renderEmptyWorkspace();
    }

    const task = getActiveTask();
    const chatTasks = state.tasks.filter((t) => t.in_chat || t.id === state.activeTaskId);
    const htmlFiles = state.allowedFiles.filter((f) => f.endsWith(".html"));
    const previewFileList = htmlFiles.length ? htmlFiles : state.allowedFiles;

    // Preview URL logic
    const lastAtt = task && task.attempts && task.attempts.length
      ? task.attempts[task.attempts.length - 1]
      : null;
    const liveUrl = `/site/s/${encodeURIComponent(site.slug)}/live/${encodeURIComponent(state.previewFile)}?v=${state.previewNonce}`;
    const stagingUrl = lastAtt
      ? `${lastAtt.staging_url_prefix}/${encodeURIComponent(state.previewFile)}?v=${state.previewNonce}`
      : liveUrl;
    const iframeSrc = state.previewTab === "before" ? liveUrl : (task && task.status === "accepted" ? liveUrl : stagingUrl);

    let previewFootText = "Живая версия сайта";
    if (task) {
      if (task.status === "accepted") previewFootText = "Принято · применено к сайту";
      else if (task.status === "rolled_back") previewFootText = "Откачено · возвращена прошлая версия";
      else if (task.status === "declined") previewFootText = "Отказ · сайт не изменялся";
      else if (lastAtt) previewFootText = "Черновик · не применён к сайту";
    }

    const railSitesHtml = state.sites.map((s) => `
      <button type="button" class="rail-site ${s.id === site.id ? "active" : ""}" data-select-site="${s.id}" title="${esc(s.name)}">
        <span class="rail-site-ico">${ICONS.building}</span>
        <span class="rail-site-label">${esc(s.name)}</span>
      </button>
    `).join("");

    const tasksListHtml = chatTasks.map((t) => `
      <button type="button" class="task-row ${task && t.id === task.id ? "active" : ""}" data-select-task="${t.id}">
        <span class="task-row-ico">${ICONS.code}</span>
        <span class="task-row-body">
          <span class="task-row-top">
            <span class="task-row-name">${esc(t.title || t.source_message_id || ("Правка #" + t.id))}</span>
            <span class="task-row-time">${esc(shortTime(t.updated_at || t.created_at))}</span>
          </span>
          <span class="task-row-sub">
            <span class="task-row-desc">${esc(t.source_message)}</span>
            <span class="status-badge ${esc(t.status)}">${esc(statusLabel(t.status))}</span>
          </span>
        </span>
      </button>
    `).join("");

    const examplesHtml = state.examplesOpen ? `
      <div class="examples-popover">
        <div style="font-weight:700;font-size:12px;padding:4px 8px;color:var(--text-muted)">Готовые сообщения кейса (T1–T8)</div>
        ${state.tasks.map((t) => `
          <button type="button" class="example-row" data-preset-task="${t.id}">
            <span class="example-id">${esc(t.source_message_id || ("#" + t.id))}</span>
            <span style="flex:1">
              <span>${esc(t.source_message)}</span>
              <span class="status-badge ${esc(t.status)}" style="margin-left:6px">${esc(statusLabel(t.status))}</span>
            </span>
          </button>
        `).join("")}
      </div>
    ` : "";

    return `
      <div class="shell">
        <nav class="site-rail" aria-label="Сайты и навигация">
          <div class="brand-mark sm">N</div>
          <div class="profile-trigger">
            <button type="button" style="border:none;background:none;padding:0" id="profileTriggerBtn" title="Профиль">
              ${renderAvatar()}
            </button>
            ${renderProfileMenu(true)}
          </div>
          <button type="button" class="rail-add" id="btnRailAddSite" title="Подключить сайт">+</button>
          <div class="rail-sites">${railSitesHtml}</div>
          <div class="rail-bottom">
            <button type="button" class="rail-ico-btn" data-nav="sites" title="Мои сайты">${ICONS.layers}</button>
            <button type="button" class="rail-ico-btn" data-nav="settings" title="Настройки">${ICONS.settings}</button>
          </div>
        </nav>

        <aside class="tasks-col">
          <div class="tasks-col-head">
            <button type="button" class="tasks-col-title" data-nav="sites" title="К списку сайтов">
              <span>←</span>
              <span style="overflow:hidden;text-overflow:ellipsis">${esc(site.name)}</span>
            </button>
            <button type="button" class="btn btn-ghost btn-xs" id="btnOpenTreeHead" title="Дерево версий и сброс">•••</button>
          </div>

          <div class="tasks-list">
            <button type="button" class="task-row" id="btnCurrentVersionRow">
              <span class="task-row-ico">${ICONS.globe}</span>
              <span class="task-row-body">
                <span class="task-row-top">
                  <span class="task-row-name">Текущая версия</span>
                </span>
                <span class="task-row-sub">
                  <span class="task-row-desc">Живая версия сайта</span>
                  <span class="status-badge live">живая</span>
                </span>
              </span>
            </button>

            ${tasksListHtml}

            <button type="button" class="new-task-btn" id="btnNewTask">+ Новая правка</button>
          </div>

          <div class="tasks-col-foot">
            <div class="sandbox-pill">${ICONS.lock}<span>Изолированная песочница</span></div>
            <div class="footer-btns">
              <button type="button" class="btn btn-outline btn-xs" id="btnOpenReport">${ICONS.chart}<span>Отчёт</span></button>
              <button type="button" class="btn btn-outline btn-xs" id="btnOpenApi">${ICONS.code}<span>API</span></button>
            </div>
          </div>
        </aside>

        <section class="chat-col">
          <div class="col-head">
            <div class="col-head-left">
              <span style="color:var(--blue)">${ICONS.globe}</span>
              <div style="min-width:0">
                <div class="col-head-title">${esc(site.name)}</div>
                <div class="col-head-sub">${esc(site.domain || "local")} · ${state.allowedFiles.length} файлов · ${esc(state.allowedFiles.slice(0, 3).join(", "))}...</div>
              </div>
            </div>
            <div class="col-head-actions">
              <button type="button" class="btn btn-outline btn-xs" id="btnOpenAudit">${ICONS.list}<span>Журнал</span></button>
              <button type="button" class="btn btn-outline btn-xs" id="btnOpenTree">${ICONS.branch}<span>Версии</span></button>
            </div>
          </div>

          <div class="chat-feed" id="chatFeed">
            ${renderTaskChat(task, site)}
          </div>

          <div class="composer-wrap">
            ${examplesHtml}
            ${state.pickedElement ? `
              <div class="picker-chip" id="pickedElementChip">
                <div class="picker-chip-body">
                  <div class="picker-chip-top">
                    <span class="picker-chip-tag">${esc(state.pickedElement.selector)}</span>
                    <span class="picker-chip-page">${esc(state.pickedElement.page)} · &lt;${esc(state.pickedElement.tag)}&gt;</span>
                  </div>
                  ${state.pickedElement.text ? `<div class="picker-chip-text" title="${esc(state.pickedElement.text)}">${esc(state.pickedElement.text)}</div>` : ""}
                </div>
                <button type="button" class="picker-chip-remove" id="btnRemovePickedElement" title="Убрать выбранный элемент" aria-label="Убрать выбранный элемент">×</button>
              </div>
            ` : ""}
            <div class="composer-tools">
              ${state.defaultAgentMode === "api" ? '<button type="button" class="btn btn-outline btn-xs" id="btnSiteSuggestions">Идеи Qwen</button>' : ""}
              <button type="button" class="btn btn-outline btn-xs" id="btnToggleExamples">Примеры T1–T8 ${state.examplesOpen ? "▴" : "▾"}</button>
              <span style="font-size:11.5px;color:var(--text-muted)">${state.defaultAgentMode === "api" ? esc(state.defaultModel) : loadApiConfig().mode === "api" ? "API" : "Демо"}</span>
            </div>
            <form class="composer-bar" id="composerForm">
              <span style="color:var(--text-muted)">${ICONS.clip}</span>
              <input id="composerInput" value="${esc(state.composerText)}" placeholder="Напишите, что изменить на сайте..." ${state.busy ? "disabled" : ""} />
              <button type="submit" class="send-btn" ${state.busy ? "disabled" : ""} aria-label="Отправить">${ICONS.send}</button>
            </form>
          </div>
        </section>

        <section class="preview-col">
          <div class="col-head">
            <div class="col-head-left">
              ${ICONS.monitor}
              <div class="col-head-title">Предпросмотр сайта</div>
            </div>
            <div class="preview-controls">
              <select class="preview-select" id="previewFileSel" aria-label="Страница">
                ${previewFileList.map((f) => `<option value="${esc(f)}" ${f === state.previewFile ? "selected" : ""}>${esc(f)}</option>`).join("")}
              </select>
              <select class="preview-select" id="previewWidthSel" aria-label="Ширина">
                <option value="375" ${state.previewWidth === "375" ? "selected" : ""}>375px</option>
                <option value="full" ${state.previewWidth === "full" ? "selected" : ""}>100%</option>
              </select>
            </div>
          </div>

          <div class="preview-tabs">
            <button type="button" class="preview-tab ${state.previewTab === "before" ? "active" : ""}" id="tabPreviewBefore">До</button>
            <button type="button" class="preview-tab ${state.previewTab === "after" ? "active" : ""}" id="tabPreviewAfter">После</button>
          </div>

          <div class="preview-picker-bar">
            <button type="button" class="btn btn-outline btn-xs picker-toggle-btn ${state.pickerActive ? "active" : ""}" id="btnTogglePicker" aria-pressed="${state.pickerActive ? "true" : "false"}">
              ${ICONS.crosshair}<span>Выбрать элемент</span>
            </button>
            <span class="picker-hint">${state.pickerActive ? "Клик или ПКМ · Esc выход" : "Укажите элемент для правки"}</span>
          </div>

          <div class="preview-stage ${state.pickerActive ? "picker-on" : ""}">
            <iframe
              id="previewIframe"
              class="preview-iframe"
              style="width:${state.previewWidth === "375" ? "375px" : "100%"}"
              ${needsPickerSrcdoc() ? "" : `src="${esc(iframeSrc)}"`}
              data-preview-url="${esc(iframeSrc)}"
              title="Предпросмотр сайта"
            ></iframe>
          </div>

          <div class="preview-foot">
            ${ICONS.info}
            <span>${esc(previewFootText)}</span>
          </div>
        </section>
      </div>
    `;
  }

  // ===== RENDER: MY SITES (Mockup 4) =====
  function renderMySites() {
    const rowsHtml = state.sites.map((s) => {
      const filesCount = (s.allowed_files && s.allowed_files.length) || 6;
      const changesText = s.accepted_count > 0 ? "Изменения сегодня" : "Изменений нет";
      return `
        <div class="site-row ${s.id === state.activeSiteId ? "active" : ""}" data-open-site="${s.id}">
          <div class="site-row-ico">${ICONS.building}</div>
          <div class="site-row-info">
            <div class="site-row-name">${esc(s.name)}</div>
            <div class="site-row-domain">${esc(s.domain || "local")}</div>
          </div>
          <div class="site-meta">${ICONS.file}<span>${filesCount} ${filesCount % 10 === 1 && filesCount % 100 !== 11 ? "файл" : (filesCount % 10 >= 2 && filesCount % 10 <= 4 && (filesCount % 100 < 10 || filesCount % 100 >= 20) ? "файла" : "файлов")}</span></div>
          <div class="site-meta">${ICONS.calendar}<span>${changesText}</span></div>
          <span class="workcopy-badge">Рабочая копия</span>
          <div class="site-row-actions">
            <button type="button" class="btn btn-outline btn-sm" disabled title="Скоро (сервер пока не поддерживает переименование)">${ICONS.edit}<span>Переименовать</span></button>
            <button type="button" class="btn btn-danger-outline btn-sm" data-delete-site="${s.id}">${ICONS.trash}<span>Удалить</span></button>
          </div>
        </div>
      `;
    }).join("");

    return `
      <div class="shell">
        ${renderStandardSidebar("nav")}
        <main class="page-main">
          <div class="page-head">
            <div>
              <h1>Мои сайты</h1>
              <p>Управляйте подключёнными сайтами и их версиями</p>
            </div>
            <button type="button" class="btn btn-green" id="btnConnectSitePage">+ Подключить сайт</button>
          </div>

          <div class="sites-list">
            ${rowsHtml || '<div style="color:var(--text-muted)">Сайтов пока нет. Нажмите «+ Подключить сайт».</div>'}
          </div>

          <div class="page-note">
            ${ICONS.info}
            <span>Удаление сайта убирает его из рабочего пространства.</span>
          </div>
        </main>
      </div>
    `;
  }

  // ===== RENDER: SETTINGS (Mockup 5) =====
  function renderSettings() {
    if (!state.settingsDraft) {
      state.settingsDraft = {
        ...state.settings,
        name: (state.profile && state.profile.name) || "Анна Смирнова",
        email: (state.profile && state.profile.email) || "anna@example.com",
        avatar: (state.profile && state.profile.avatar) || "",
      };
    }
    const d = state.settingsDraft;
    return `
      <div class="shell">
        ${renderStandardSidebar("nav")}
        <main class="page-main">
          <div class="page-head">
            <div>
              <h1>Настройки</h1>
              <p>Управляйте профилем, рабочим пространством и параметрами ИИ-агента</p>
            </div>
          </div>

          <div class="settings-wrap">
            <section class="settings-card">
              <div class="settings-card-head">
                <div class="settings-card-ico">${ICONS.user}</div>
                <div>
                  <h3>Профиль и вход</h3>
                  <p>Ваши данные и параметры входа в Notamedia AI (демо-профиль в браузере).</p>
                </div>
              </div>
              <div class="profile-grid">
                <div class="profile-avatar-col">
                  ${d.avatar ? `<div class="avatar lg"><img src="${esc(d.avatar)}" alt="" /></div>` : `<div class="avatar lg">${esc(initials(d.name))}</div>`}
                  <label class="btn btn-outline btn-xs" style="cursor:pointer">
                    Изменить фото
                    <input type="file" id="setAvatarFile" accept="image/*" class="hidden" />
                  </label>
                </div>
                <div style="display:flex;flex-direction:column;gap:10px">
                  <div class="field" style="margin:0">
                    <label for="setName">Имя</label>
                    <input id="setName" class="input" value="${esc(d.name)}" />
                  </div>
                  <div class="setting-row-inline">
                    <div class="field" style="margin:0">
                      <label for="setEmail">Электронная почта</label>
                      <input id="setEmail" type="email" class="input" value="${esc(d.email)}" />
                    </div>
                    <button type="button" class="btn btn-outline btn-sm" id="btnDemoChangeEmail">Изменить почту</button>
                  </div>
                  <div class="setting-row-inline">
                    <div class="field" style="margin:0">
                      <label>Пароль</label>
                      <input class="input" type="password" value="••••••••••••" readonly />
                    </div>
                    <button type="button" class="btn btn-outline btn-sm" id="btnDemoChangePass">Изменить пароль</button>
                  </div>
                </div>
              </div>
            </section>

            <section class="settings-card">
              <div class="settings-card-head">
                <div class="settings-card-ico">${ICONS.layers}</div>
                <div>
                  <h3>Рабочее пространство</h3>
                  <p>Общие параметры интерфейса и работы с сервисом.</p>
                </div>
              </div>
              <div class="workspace-grid">
                <div class="field" style="margin:0">
                  <label for="setLang">Язык интерфейса</label>
                  <select id="setLang" class="select" style="width:100%">
                    <option value="ru" selected>Русский</option>
                  </select>
                </div>
                <div class="field" style="margin:0">
                  <label>Тема интерфейса</label>
                  <div class="theme-pills">
                    <button type="button" class="theme-pill ${d.theme === "light" ? "active" : ""}" data-theme-pick="light">${ICONS.sun}<span>Светлая</span></button>
                    <button type="button" class="theme-pill ${d.theme === "dark" ? "active" : ""}" data-theme-pick="dark">${ICONS.moon}<span>Тёмная</span></button>
                    <button type="button" class="theme-pill ${d.theme === "system" ? "active" : ""}" data-theme-pick="system">${ICONS.monitor}<span>Системная</span></button>
                  </div>
                </div>
              </div>
            </section>

            <section class="settings-card">
              <div class="settings-card-head">
                <div class="settings-card-ico">${ICONS.bot}</div>
                <div>
                  <h3>ИИ-агент и предпросмотр</h3>
                  <p>Настройте параметры предпросмотра правок (ключ API задаётся отдельно в окне API).</p>
                </div>
              </div>
              <div class="agent-setting-row">
                <label for="setPreviewWidth" style="font-weight:600">Ширина экрана по умолчанию</label>
                <select id="setPreviewWidth" class="select">
                  <option value="375" ${d.previewWidth === "375" ? "selected" : ""}>375 px · мобильный</option>
                  <option value="full" ${d.previewWidth === "full" ? "selected" : ""}>100% · полная ширина</option>
                </select>
              </div>
              <div class="agent-setting-row">
                <label style="font-weight:600">Открывать вкладку</label>
                <div class="seg-tabs" style="margin:0">
                  <button type="button" class="seg-tab ${d.previewTab === "after" ? "active" : ""}" data-tab-pick="after">После</button>
                  <button type="button" class="seg-tab ${d.previewTab === "before" ? "active" : ""}" data-tab-pick="before">До</button>
                </div>
              </div>
            </section>

            <section class="settings-card">
              <div class="settings-card-head">
                <div class="settings-card-ico">${ICONS.bell}</div>
                <div>
                  <h3>Уведомления</h3>
                  <p>Настройте, о каких событиях вас уведомлять в сервисе.</p>
                </div>
              </div>
              <div class="toggle-row">
                <div>
                  <div style="font-weight:700">Ответ агента готов</div>
                  <div style="font-size:12.5px;color:var(--text-muted)">Уведомлять, когда ИИ-агент подготовил результат (вариант правки или предпросмотр).</div>
                </div>
                <label class="switch">
                  <input type="checkbox" id="setNotifyReady" ${d.notifyAgentReady ? "checked" : ""} />
                  <span class="slider"></span>
                </label>
              </div>
              <div class="toggle-row">
                <div>
                  <div style="font-weight:700">Напоминания о незавершённых задачах</div>
                  <div style="font-size:12.5px;color:var(--text-muted)">Напоминать, если задача требует вашего подтверждения.</div>
                </div>
                <label class="switch">
                  <input type="checkbox" id="setNotifyPending" ${d.notifyPendingTasks ? "checked" : ""} />
                  <span class="slider"></span>
                </label>
              </div>
            </section>

            <div class="settings-footer">
              <button type="button" class="btn btn-outline" id="btnCancelSettings">Отменить</button>
              <button type="button" class="btn btn-green" id="btnSaveSettings">Сохранить изменения</button>
            </div>
          </div>
        </main>
      </div>
    `;
  }

  // ===== MAIN RENDER & EVENT BINDING =====
  function render() {
    const app = document.getElementById("app");
    if (!state.profile) {
      app.innerHTML = renderAuth();
      bindAuthEvents();
      return;
    }

    if (state.route === "sites") {
      app.innerHTML = renderMySites();
    } else if (state.route === "settings") {
      app.innerHTML = renderSettings();
    } else {
      app.innerHTML = renderWorkspace();
    }
    if (state.demoAccount) {
      app.insertAdjacentHTML("afterbegin", '<div class="demo-session-note" role="status">Демо-аккаунт · учебная копия сайта</div>');
    }
    bindAppEvents();
    const feed = document.getElementById("chatFeed");
    if (feed && state.route === "workspace") {
      feed.scrollTop = feed.scrollHeight;
    }
  }

  function completeDemoLogin(name, email, isNewRegistration = false) {
    state.profile = {
      name: name || "Анна Смирнова",
      email: email || "anna@example.com",
      avatar: "",
    };
    saveJson(localStorage, STORAGE_PROFILE, state.profile);
    state.authError = "";
    if (isNewRegistration) {
      state.onboarded = false;
      localStorage.removeItem(STORAGE_ONBOARDED);
    }
    state.route = "workspace";
    loadServerState().then(() => render()).catch((e) => {
      toast(e.message, "error");
      render();
    });
  }

  async function doSecureLogin(path, details) {
    try {
      const session = await api(path, { method: "POST", body: JSON.stringify(details) });
      state.demoAccount = session.role === "demo";
      state.onboarded = true;
      completeDemoLogin(session.profile.name, session.profile.email);
    } catch (error) {
      state.authError = error.message;
      render();
    }
  }

  async function endSecureLogin() {
    if (!state.secureLogin) return true;
    try {
      await api("/api/session", { method: "DELETE" });
      state.demoAccount = false;
      return true;
    } catch (error) {
      toast(error.message, "error");
      return false;
    }
  }

  function bindAuthEvents() {
    const guest = document.getElementById("btnGuestLogin");
    if (guest) guest.onclick = () => doSecureLogin("/api/session/demo", {});
    const tabLogin = document.getElementById("tabLogin");
    const tabReg = document.getElementById("tabRegister");
    if (tabLogin) tabLogin.onclick = () => { state.authTab = "login"; state.authError = ""; render(); };
    if (tabReg) tabReg.onclick = () => { state.authTab = "register"; state.authError = ""; render(); };

    const t1 = document.getElementById("togglePass1");
    if (t1) t1.onclick = () => { state.showPass1 = !state.showPass1; render(); };
    const t2 = document.getElementById("togglePass2");
    if (t2) t2.onclick = () => { state.showPass2 = !state.showPass2; render(); };

    document.querySelectorAll("[data-legal]").forEach((el) => {
      el.onclick = () => openLegalModal(el.getAttribute("data-legal"));
    });

    const gBtn = document.getElementById("oauthGoogle");
    if (gBtn) gBtn.onclick = () => completeDemoLogin("Анна Смирнова", "anna@gmail.com", false);
    const yBtn = document.getElementById("oauthYandex");
    if (yBtn) yBtn.onclick = () => completeDemoLogin("Анна Смирнова", "anna@yandex.ru", false);

    const form = document.getElementById("authForm");
    if (form) {
      form.onsubmit = (e) => {
        e.preventDefault();
        const isReg = state.authTab === "register";
        const email = (document.getElementById("authEmail").value || "").trim();
        const pass = document.getElementById("authPass").value || "";
        if (state.secureLogin) {
          doSecureLogin("/api/session", { username: email, password: pass });
          return;
        }
        if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
          state.authError = "Введите корректную электронную почту.";
          render();
          return;
        }
        if (pass.length < 8) {
          state.authError = "Пароль должен содержать не менее 8 символов.";
          render();
          return;
        }
        if (isReg) {
          const name = (document.getElementById("authName").value || "").trim();
          const pass2 = document.getElementById("authPass2").value || "";
          const agree = document.getElementById("authAgree").checked;
          if (!name) {
            state.authError = "Укажите ваше имя.";
            render();
            return;
          }
          if (pass !== pass2) {
            state.authError = "Пароли не совпадают.";
            render();
            return;
          }
          if (!agree) {
            state.authError = "Нужно принять условия использования и политику конфиденциальности.";
            render();
            return;
          }
          completeDemoLogin(name, email, true);
        } else {
          const guessedName = email.split("@")[0];
          const pretty = guessedName.charAt(0).toUpperCase() + guessedName.slice(1);
          completeDemoLogin(pretty || "Анна Смирнова", email, false);
        }
      };
    }
  }

  function bindAppEvents() {
    // Profile menu toggle
    const pBtn = document.getElementById("profileTriggerBtn");
    if (pBtn) {
      pBtn.onclick = (e) => {
        e.stopPropagation();
        state.profileMenuOpen = !state.profileMenuOpen;
        render();
      };
    }

    const menuSwitch = document.getElementById("menuSwitchProfile");
    if (menuSwitch) {
      menuSwitch.onclick = async () => {
        if (!(await endSecureLogin())) return;
        state.profileMenuOpen = false;
        state.profile = null;
        localStorage.removeItem(STORAGE_PROFILE);
        state.authTab = "login";
        render();
      };
    }
    const menuLogout = document.getElementById("menuLogout");
    if (menuLogout) {
      menuLogout.onclick = async () => {
        if (!(await endSecureLogin())) return;
        state.profileMenuOpen = false;
        state.profile = null;
        localStorage.removeItem(STORAGE_PROFILE);
        sessionStorage.removeItem(SESSION_API_CFG);
        state.authTab = "login";
        render();
      };
    }

    // Navigation buttons
    document.querySelectorAll("[data-nav]").forEach((el) => {
      el.onclick = () => {
        const target = el.getAttribute("data-nav");
        state.profileMenuOpen = false;
        state.settingsDraft = null;
        state.route = target;
        render();
      };
    });

    // Empty workspace buttons
    const btnRepoGh = document.getElementById("btnRepoGithub");
    if (btnRepoGh) btnRepoGh.onclick = () => openConnectSiteModal("GitHub");
    const btnRepoGv = document.getElementById("btnRepoGitverse");
    if (btnRepoGv) btnRepoGv.onclick = () => openConnectSiteModal("GitVerse");
    const btnDemoSite = document.getElementById("btnOpenDemoSite");
    if (btnDemoSite) {
      btnDemoSite.onclick = async () => {
        state.onboarded = true;
        localStorage.setItem(STORAGE_ONBOARDED, "1");
        if (!state.sites.length) {
          await loadServerState();
        }
        state.route = "workspace";
        render();
      };
    }

    // Connect site buttons
    ["btnConnectSiteSide", "btnRailAddSite", "btnConnectSitePage"].forEach((id) => {
      const el = document.getElementById(id);
      if (el) el.onclick = () => openConnectSiteModal();
    });

    // Report & API buttons
    const btnRep = document.getElementById("btnOpenReport");
    if (btnRep) btnRep.onclick = openReportModal;
    const btnApi = document.getElementById("btnOpenApi");
    if (btnApi) btnApi.onclick = openApiModal;

    // Workspace rail & tasks
    async function removeSite(siteId) {
      const site = state.sites.find((item) => item.id === siteId);
      if (!site) return;
      confirmAction({
        title: "Убрать сайт из рабочего пространства",
        message: `Сайт «${site.name}» и его чаты исчезнут из списка. Данные сохранятся в архиве на сервере.`,
        confirmLabel: "Убрать сайт",
        onConfirm: () => withBusy(`Удаляю сайт «${site.name}»...`, async () => {
          await api(`/api/sites/${siteId}`, { method: "DELETE" });
          if (state.activeSiteId === siteId) {
            state.activeTaskId = null;
            state.activeSiteId = null;
          }
          await loadServerState(state.activeSiteId);
          toast(`Сайт «${site.name}» и его чаты убраны из списка`, "success");
        }),
      });
    }
    document.querySelectorAll("[data-delete-site]").forEach((button) => {
      button.onclick = (event) => {
        event.stopPropagation();
        removeSite(Number(button.getAttribute("data-delete-site")));
      };
    });
    document.querySelectorAll("[data-select-site]").forEach((el) => {
      el.onclick = async () => {
        const sid = Number(el.getAttribute("data-select-site"));
        if (sid === state.activeSiteId) return;
        state.activeTaskId = null;
        await withBusy("Загружаю сайт...", () => loadServerState(sid));
      };
      el.oncontextmenu = (event) => {
        event.preventDefault();
        document.getElementById("siteContextMenu")?.remove();
        const menu = document.createElement("div");
        menu.id = "siteContextMenu";
        menu.className = "picker-menu";
        menu.setAttribute("role", "menu");
        menu.style.left = Math.max(8, Math.min(event.clientX, window.innerWidth - 200)) + "px";
        menu.style.top = Math.max(8, Math.min(event.clientY, window.innerHeight - 55)) + "px";
        menu.innerHTML = '<button type="button" class="picker-menu-item" role="menuitem">Удалить сайт и чаты</button>';
        document.body.appendChild(menu);
        const close = (e) => {
          if (!menu.contains(e.target)) {
            menu.remove();
            document.removeEventListener("pointerdown", close);
          }
        };
        document.addEventListener("pointerdown", close);
        menu.querySelector("button").onclick = () => {
          menu.remove();
          document.removeEventListener("pointerdown", close);
          removeSite(Number(el.getAttribute("data-select-site")));
        };
        menu.querySelector("button").focus();
      };
    });
    document.querySelectorAll("[data-open-site]").forEach((el) => {
      el.onclick = async (e) => {
        if (e.target.closest("button")) return;
        const sid = Number(el.getAttribute("data-open-site"));
        state.onboarded = true;
        localStorage.setItem(STORAGE_ONBOARDED, "1");
        state.route = "workspace";
        await withBusy("Открываю сайт...", () => loadServerState(sid));
      };
    });
    document.querySelectorAll("[data-select-task]").forEach((el) => {
      el.onclick = () => {
        state.activeTaskId = Number(el.getAttribute("data-select-task"));
        state.showRejectBox = false;
        state.previewNonce = Date.now();
        render();
      };
      el.oncontextmenu = (event) => {
        event.preventDefault();
        document.getElementById("taskContextMenu")?.remove();
        const taskId = Number(el.getAttribute("data-select-task"));
        const task = state.tasks.find((item) => item.id === taskId);
        if (!task) return;
        const menu = document.createElement("div");
        menu.id = "taskContextMenu";
        menu.className = "picker-menu";
        menu.setAttribute("role", "menu");
        menu.style.left = Math.max(8, Math.min(event.clientX, window.innerWidth - 200)) + "px";
        menu.style.top = Math.max(8, Math.min(event.clientY, window.innerHeight - 55)) + "px";
        menu.innerHTML = '<button type="button" class="picker-menu-item" role="menuitem">Удалить правку</button>';
        document.body.appendChild(menu);
        const close = (e) => {
          if (!menu.contains(e.target)) {
            menu.remove();
            document.removeEventListener("pointerdown", close);
          }
        };
        document.addEventListener("pointerdown", close);
        menu.querySelector("button").onclick = async () => {
          menu.remove();
          document.removeEventListener("pointerdown", close);
          const taskName = task.title || task.source_message || "Без названия";
          const warning = task.status === "accepted"
            ? `Запись «${taskName}» и история её попыток будут удалены. Изменения на сайте сохранятся, откат через эту запись станет недоступен.`
            : `Запись «${taskName}» и история её попыток будут удалены.`;
          confirmAction({
            title: "Удалить правку",
            message: warning,
            confirmLabel: "Удалить правку",
            onConfirm: () => withBusy("Удаляю правку...", async () => {
              await api(`/api/tasks/${taskId}`, { method: "DELETE" });
              if (state.activeTaskId === taskId) state.activeTaskId = null;
              delete state.answerDrafts[taskId];
              await loadServerState(state.activeSiteId);
              toast(`Правка «${taskName}» удалена`, "success");
            }),
          });
        };
        menu.querySelector("button").focus();
      };
    });

    const btnNewTask = document.getElementById("btnNewTask");
    if (btnNewTask) {
      btnNewTask.onclick = () => {
        const inp = document.getElementById("composerInput");
        if (inp) inp.focus();
      };
    }

    const btnTree = document.getElementById("btnOpenTree");
    if (btnTree) btnTree.onclick = openVersionTreeModal;
    const btnTreeHead = document.getElementById("btnOpenTreeHead");
    if (btnTreeHead) btnTreeHead.onclick = openVersionTreeModal;
    const btnCurVer = document.getElementById("btnCurrentVersionRow");
    if (btnCurVer) btnCurVer.onclick = openVersionTreeModal;

    const btnAudit = document.getElementById("btnOpenAudit");
    if (btnAudit) btnAudit.onclick = () => openAuditModal(getActiveTask());

    // Quick examples T1-T8
    const suggestions = document.getElementById("btnSiteSuggestions");
    if (suggestions) suggestions.onclick = handleSiteSuggestions;
    const btnEx = document.getElementById("btnToggleExamples");
    if (btnEx) btnEx.onclick = () => { state.examplesOpen = !state.examplesOpen; render(); };
    const btnExEmpty = document.getElementById("btnQuickExamplesEmpty");
    if (btnExEmpty) btnExEmpty.onclick = () => { state.examplesOpen = true; render(); };
    document.querySelectorAll("[data-preset-task]").forEach((el) => {
      el.onclick = () => launchPresetTask(Number(el.getAttribute("data-preset-task")));
    });

    // Composer
    const compInput = document.getElementById("composerInput");
    if (compInput) {
      compInput.oninput = (e) => { state.composerText = e.target.value; };
    }
    const compForm = document.getElementById("composerForm");
    if (compForm) {
      compForm.onsubmit = (e) => {
        e.preventDefault();
        handleSendComposer();
      };
    }

    // Task actions inside chat
    const task = getActiveTask();
    if (task) {
      const btnClarify = document.getElementById("btnClarifyTask");
      if (btnClarify) btnClarify.onclick = () => handleClarifyTask(task.id);

      const btnRun = document.getElementById("btnConfirmAndRun");
      if (btnRun) btnRun.onclick = () => handleConfirmAndRun(task, false);

      const btnRunErr = document.getElementById("btnRunSimError");
      if (btnRunErr) btnRunErr.onclick = () => handleConfirmAndRun(task, true);

      const btnDecline = document.getElementById("btnDeclineTask");
      if (btnDecline) btnDecline.onclick = () => handleDeclineTask(task);

      const btnManual = document.getElementById("btnOpenManual");
      if (btnManual) btnManual.onclick = () => openManualAgentModal(task);

      const btnToggleEd = document.getElementById("btnToggleCardEditor");
      if (btnToggleEd) {
        btnToggleEd.onclick = () => {
          state.showCardEditorMap[task.id] = !state.showCardEditorMap[task.id];
          render();
        };
      }
      const cancelEd = document.getElementById("cancelCardEdit");
      if (cancelEd) {
        cancelEd.onclick = () => { state.showCardEditorMap[task.id] = false; render(); };
      }
      const cardForm = document.getElementById("cardEditForm");
      if (cardForm) {
        cardForm.onsubmit = (e) => {
          e.preventDefault();
          handleSaveCardEditor(task, cardForm);
        };
      }

      document.querySelectorAll("[data-q-input]").forEach((input) => {
        input.oninput = () => {
          state.answerDrafts[task.id] ||= {};
          state.answerDrafts[task.id][input.getAttribute("data-q-input")] = input.value;
        };
      });
      document.querySelectorAll("[data-q-resolve]").forEach((btn) => {
        btn.onclick = () => {
          const idx = Number(btn.getAttribute("data-q-resolve"));
          const inp = document.querySelector(`[data-q-input="${idx}"]`);
          const ans = inp ? inp.value.trim() : "";
          handleResolveQuestion(task, idx, ans);
        };
      });

      const lastAtt = task.attempts && task.attempts.length ? task.attempts[task.attempts.length - 1] : null;
      const btnAcc = document.getElementById("btnAcceptAttempt");
      if (btnAcc && lastAtt) btnAcc.onclick = () => handleAcceptAttempt(task, lastAtt.number);

      const btnTogRej = document.getElementById("btnToggleReject");
      if (btnTogRej) btnTogRej.onclick = () => { state.showRejectBox = !state.showRejectBox; render(); };

      const rejInput = document.getElementById("rejectCommentInput");
      if (rejInput) rejInput.oninput = (e) => { state.rejectComment = e.target.value; };

      const btnRejRerun = document.getElementById("btnRejectRerun");
      if (btnRejRerun && lastAtt) btnRejRerun.onclick = () => handleRejectAttempt(task, lastAtt.number, true);

      const btnRejOnly = document.getElementById("btnRejectOnly");
      if (btnRejOnly && lastAtt) btnRejOnly.onclick = () => handleRejectAttempt(task, lastAtt.number, false);

      const btnRoll = document.getElementById("btnRollbackTask");
      if (btnRoll) btnRoll.onclick = () => handleRollbackTask(task);

      document.querySelectorAll("[data-toggle-diff]").forEach((btn) => {
        btn.onclick = () => {
          const k = btn.getAttribute("data-toggle-diff");
          state.showDiffMap[k] = !state.showDiffMap[k];
          render();
        };
      });
    }

    // Preview controls
    const fSel = document.getElementById("previewFileSel");
    if (fSel) fSel.onchange = (e) => { closePickerMenu(); state.previewFile = e.target.value; state.previewNonce = Date.now(); render(); };
    const wSel = document.getElementById("previewWidthSel");
    if (wSel) wSel.onchange = (e) => { closePickerMenu(); state.previewWidth = e.target.value; render(); };
    const tBefore = document.getElementById("tabPreviewBefore");
    if (tBefore) tBefore.onclick = () => { closePickerMenu(); state.previewTab = "before"; render(); };
    const tAfter = document.getElementById("tabPreviewAfter");
    if (tAfter) tAfter.onclick = () => { closePickerMenu(); state.previewTab = "after"; render(); };

    const btnTogglePicker = document.getElementById("btnTogglePicker");
    if (btnTogglePicker) {
      btnTogglePicker.onclick = () => {
        closePickerMenu();
        state.pickerActive = !state.pickerActive;
        render();
      };
    }

    const btnRemovePicked = document.getElementById("btnRemovePickedElement");
    if (btnRemovePicked) {
      btnRemovePicked.onclick = () => removePickedElement();
    }

    const previewIframe = document.getElementById("previewIframe");
    if (previewIframe && needsPickerSrcdoc()) {
      const targetUrl = previewIframe.getAttribute("data-preview-url") || "";
      if (targetUrl) ensurePickerIframeLoaded(targetUrl);
    }

    // Settings page events
    if (state.route === "settings" && state.settingsDraft) {
      const d = state.settingsDraft;
      const setName = document.getElementById("setName");
      if (setName) setName.oninput = (e) => { d.name = e.target.value; };
      const setEmail = document.getElementById("setEmail");
      if (setEmail) setEmail.oninput = (e) => { d.email = e.target.value; };
      const setAvatar = document.getElementById("setAvatarFile");
      if (setAvatar) {
        setAvatar.onchange = (e) => {
          const file = e.target.files && e.target.files[0];
          if (!file) return;
          const reader = new FileReader();
          reader.onload = () => { d.avatar = String(reader.result || ""); render(); };
          reader.readAsDataURL(file);
        };
      }
      const btnEmail = document.getElementById("btnDemoChangeEmail");
      if (btnEmail) btnEmail.onclick = () => toast("Отредактируйте поле почты и нажмите «Сохранить изменения»", "info");
      const btnPass = document.getElementById("btnDemoChangePass");
      if (btnPass) btnPass.onclick = () => toast("В демо-режиме пароль на сервере не хранится", "info");

      document.querySelectorAll("[data-theme-pick]").forEach((btn) => {
        btn.onclick = () => {
          d.theme = btn.getAttribute("data-theme-pick");
          applyTheme(d.theme);
          render();
        };
      });
      const setPW = document.getElementById("setPreviewWidth");
      if (setPW) setPW.onchange = (e) => { d.previewWidth = e.target.value; };
      document.querySelectorAll("[data-tab-pick]").forEach((btn) => {
        btn.onclick = () => { d.previewTab = btn.getAttribute("data-tab-pick"); render(); };
      });
      const nReady = document.getElementById("setNotifyReady");
      if (nReady) nReady.onchange = (e) => { d.notifyAgentReady = e.target.checked; };
      const nPend = document.getElementById("setNotifyPending");
      if (nPend) nPend.onchange = (e) => { d.notifyPendingTasks = e.target.checked; };

      const btnCancel = document.getElementById("btnCancelSettings");
      if (btnCancel) {
        btnCancel.onclick = () => {
          state.settingsDraft = null;
          applyTheme(state.settings.theme);
          toast("Изменения отменены", "info");
          render();
        };
      }
      const btnSave = document.getElementById("btnSaveSettings");
      if (btnSave) {
        btnSave.onclick = () => {
          state.profile = {
            name: (d.name || "").trim() || "Анна Смирнова",
            email: (d.email || "").trim() || "anna@example.com",
            avatar: d.avatar || "",
          };
          state.settings = {
            language: "ru",
            theme: d.theme,
            previewWidth: d.previewWidth,
            previewTab: d.previewTab,
            notifyAgentReady: Boolean(d.notifyAgentReady),
            notifyPendingTasks: Boolean(d.notifyPendingTasks),
          };
          state.previewWidth = state.settings.previewWidth;
          state.previewTab = state.settings.previewTab;
          saveJson(localStorage, STORAGE_PROFILE, state.profile);
          saveJson(localStorage, STORAGE_SETTINGS, state.settings);
          applyTheme(state.settings.theme);
          state.settingsDraft = null;
          toast("Настройки сохранены", "success");
          render();
        };
      }
    }
  }

  // Close dropdown on outside click
  document.addEventListener("click", (e) => {
    if (state.profileMenuOpen && !e.target.closest(".profile-trigger")) {
      state.profileMenuOpen = false;
      render();
    }
    if (pickerMenuState && !e.target.closest("#pickerContextMenu")) {
      closePickerMenu();
      syncPickerToIframe();
    }
  });

  // ===== INIT =====
  async function init() {
    try {
      const response = await fetch("/api/session", { cache: "no-store" });
      if (response.ok) {
        const session = await response.json();
        state.secureLogin = true;
        state.profile = session.profile;
        state.demoAccount = session.role === "demo";
        if (state.demoAccount) state.onboarded = true;
      }
    } catch (error) {
      state.profile = null;
    }
    render();
    if (state.profile) {
      try {
        await loadServerState();
      } catch (e) {
        toast("Не удалось подключиться к серверу: " + e.message, "error");
      }
      render();
    }
  }

  init();
})();
