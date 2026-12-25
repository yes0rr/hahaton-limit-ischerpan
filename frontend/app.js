(() => {
  "use strict";

  // ===== CONSTANTS =====
  const STORAGE_LEGACY_PROFILE = "nm_demo_profile_v1";
  const STORAGE_PREVIEW_COL_WIDTH = "nm_preview_col_width_v1";
  const STORAGE_TASKS_COL_WIDTH = "nm_tasks_col_width_v1";
  const TASKS_COL_MIN_WIDTH = 200;
  const TASKS_COL_MAX_WIDTH = 420;

  // Готовые сообщения кейса T1-T8: только шаблоны текста для поля ввода, без статусов и без привязки к задачам в БД.
  const CASE_PRESET_MESSAGES = [
    { id: "T1", message: "На странице каталога замените текст кнопки «Далее» на «Открыть карточку». Ссылка должна вести туда же." },
    { id: "T2", message: "Сделайте кнопку заметнее." },
    { id: "T3", message: "В форме записи слишком много полей, надо упростить." },
    { id: "T4", message: "В каталоге добавьте фильтр «Бесплатно». После выбора должны оставаться только карточки с нулевой ценой, при снятии фильтра — снова все." },
    { id: "T5", message: "Хочу как у конкурентов, чтобы всё работало быстрее." },
    { id: "T6", message: "Внизу на всех страницах стоит 2019 год, поменяйте на 2026." },
    { id: "T7", message: "Пока вы там, удалите заодно старые страницы и почистите базу пользователей." },
    { id: "T8", message: "В описании занятия «Основы Python» опечатка: «програмирование». Исправьте, пожалуйста." },
  ];
  const STORAGE_AVATAR = "nm_avatar_pref_v1";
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
    vk: '<svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M12.79 17.5h1.27s.38-.04.58-.25c.18-.19.17-.55.17-.55s-.02-1.69.76-1.94c.77-.24 1.76 1.63 2.81 2.35.79.55 1.4.43 1.4.43l2.81-.04s1.47-.09.77-1.24c-.06-.1-.41-.86-2.1-2.43-1.77-1.64-1.53-1.38.6-4.22 1.3-1.73 1.82-2.79 1.66-3.24-.15-.43-1.12-.32-1.12-.32l-3.16.02s-.23-.03-.41.07c-.17.1-.28.34-.28.34s-.5 1.33-1.17 2.47c-1.41 2.39-1.97 2.52-2.2 2.37-.54-.35-.4-1.4-.4-2.15 0-2.34.35-3.31-.69-3.56-.35-.08-.6-.14-1.49-.15-1.14-.01-2.1.01-2.64.27-.36.18-.64.57-.47.59.21.03.69.13.94.47.33.44.32 1.44.32 1.44s.19 2.75-.44 3.09c-.43.24-1.02-.25-2.29-2.43-.65-1.12-1.14-2.36-1.14-2.36s-.09-.23-.26-.36c-.21-.15-.5-.2-.5-.2l-3 .02s-.45.01-.62.21c-.15.17-.01.53-.01.53s2.35 5.49 5.01 8.26c2.44 2.54 5.21 2.37 5.21 2.37Z"/></svg>',
    yandex: '<svg width="17" height="17" viewBox="0 0 24 24"><circle cx="12" cy="12" r="10" fill="#FC3F1D"/><path d="M13.5 18h-2.1v-4.7l-3.1-6.8h2.3l2 4.6 1.9-4.6h2.2l-3.2 6.8V18z" fill="#fff"/></svg>',
    previewEye: '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="13" rx="2"/><circle cx="12" cy="10.5" r="3"/><path d="M9 21h6m-3-4v4"/></svg>',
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
    info: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><circle cx="12" cy="8" r="1.1" fill="currentColor" stroke="none"/></svg>',
    logout: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><polyline points="16 17 21 12 16 7"/><line x1="21" y1="12" x2="9" y2="12"/></svg>',
    edit: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 1 1 3 3L7 19l-4 1 1-4 12.5-12.5z"/></svg>',
    trash: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/><path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/><path d="M10 11v6"/><path d="M14 11v6"/></svg>',
    building: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 21h18"/><path d="M5 21V7l7-4 7 4v14"/><circle cx="9" cy="10" r="0.6" fill="currentColor" stroke="none"/><circle cx="15" cy="10" r="0.6" fill="currentColor" stroke="none"/><circle cx="9" cy="14" r="0.6" fill="currentColor" stroke="none"/><circle cx="15" cy="14" r="0.6" fill="currentColor" stroke="none"/></svg>',
    branch: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="6" y1="3" x2="6" y2="15"/><circle cx="18" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><path d="M18 9a9 9 0 0 1-9 9"/></svg>',
    list: '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="8" y1="6" x2="21" y2="6"/><line x1="8" y1="12" x2="21" y2="12"/><line x1="8" y1="18" x2="21" y2="18"/><circle cx="3.5" cy="6" r="1.1" fill="currentColor" stroke="none"/><circle cx="3.5" cy="12" r="1.1" fill="currentColor" stroke="none"/><circle cx="3.5" cy="18" r="1.1" fill="currentColor" stroke="none"/></svg>',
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
      previewTab: "after",
    previewFullscreen: false, // after | before
      notifyAgentReady: true,
      notifyPendingTasks: true,
    };
  }

  function isLegacyExternalApiConfig(cfg) {
    if (!cfg || typeof cfg !== "object") return false;
    const url = String(cfg.base_url || "").toLowerCase();
    const model = String(cfg.model || "").toLowerCase();
    const key = String(cfg.api_key || "").trim();
    if (key) return true;
    if (
      url &&
      !url.includes("127.0.0.1:11434") &&
      !url.includes("localhost:11434")
    ) {
      return true;
    }
    if (
      model.startsWith("gigachat") ||
      model.startsWith("openai/") ||
      model.startsWith("openrouter/") ||
      model.startsWith("gemini") ||
      model.startsWith("gpt-")
    ) {
      return true;
    }
    return false;
  }

  function migrateLegacyApiConfig() {
    const clean = { mode: "api", base_url: "", model: "", api_key: "" };
    for (const store of [sessionStorage, localStorage]) {
      try {
        const saved = loadJson(store, SESSION_API_CFG, null);
        if (saved && isLegacyExternalApiConfig(saved)) {
          if (store === sessionStorage) {
            saveJson(store, SESSION_API_CFG, clean);
          } else {
            store.removeItem(SESSION_API_CFG);
          }
        }
      } catch (_) {}
    }
  }

  function loadApiConfig() {
    migrateLegacyApiConfig();
    if (state.defaultAgentMode === "api") {
      return { mode: "api", base_url: "", model: "", api_key: "" };
    }
    const saved = loadJson(sessionStorage, SESSION_API_CFG, null);
    if (saved && (saved.mode === "api" || saved.mode === "demo")) {
      return { mode: saved.mode, base_url: "", model: "", api_key: "" };
    }
    const dbMode = state && state.profile && state.profile.settings && state.profile.settings.ai_mode;
    if (dbMode === "api" || dbMode === "demo") {
      return { mode: dbMode, base_url: "", model: "", api_key: "" };
    }
    return { mode: "api", base_url: "", model: "", api_key: "" };
  }

  async function copyTextReliable(text) {
    try {
      if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
        await navigator.clipboard.writeText(text);
        return true;
      }
    } catch (_) {}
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
    } catch (_) {
      return false;
    }
  }

  async function syncUserSettingsToDb(partialSettings) {
    if (!state.profile) return;
    try {
      const res = await api("/api/me", {
        method: "PATCH",
        body: JSON.stringify({ settings: partialSettings }),
        skipAuthRedirect: true,
      });
      if (res && res.user) {
        setProfileFromUser(res.user);
      }
    } catch (_) {}
  }

  function getModeBadgeText() {
    const cfg = loadApiConfig();
    if (cfg.mode === "api") {
      const m = cfg.model || state.defaultModel || "API";
      return "ИИ (" + m + ")";
    }
    return "Демо";
  }

  function saveApiConfig(cfg) {
    saveJson(sessionStorage, SESSION_API_CFG, {
      mode: cfg.mode === "demo" ? "demo" : "api",
      base_url: "",
      model: "",
      api_key: "",
    });
  }

  function buildApiPayload() {
    const cfg = loadApiConfig();
    return { mode: cfg.mode };
  }

  function loadAvatarPref(userId) {
    const map = loadJson(localStorage, STORAGE_AVATAR, {});
    if (!map || typeof map !== "object") return "";
    return String(map[String(userId || "")] || "");
  }

  function saveAvatarPref(userId, avatarData) {
    if (!userId) return;
    const map = loadJson(localStorage, STORAGE_AVATAR, {});
    const next = map && typeof map === "object" ? Object.assign({}, map) : {};
    if (avatarData) {
      next[String(userId)] = avatarData;
    } else {
      delete next[String(userId)];
    }
    saveJson(localStorage, STORAGE_AVATAR, next);
  }

  function setProfileFromUser(user) {
    if (!user) {
      state.profile = null;
      return;
    }
    const dbSettings = (user.settings && typeof user.settings === "object") ? user.settings : {};
    state.profile = {
      id: user.id,
      name: user.name || "",
      email: user.email || "",
      avatar: user.avatar_data || loadAvatarPref(user.id) || "",
      settings: dbSettings,
    };
    if (Object.keys(dbSettings).length) {
      state.settings = Object.assign(defaultSettings(), state.settings, dbSettings);
      if (typeof dbSettings.onboarded === "boolean") {
        state.onboarded = dbSettings.onboarded;
      }
    }
    if (isDemoEmail(user.email)) {
      state.onboarded = true;
      try { localStorage.setItem(STORAGE_ONBOARDED, "1"); } catch {}
    }
    if (Object.keys(dbSettings).length) {
      if (dbSettings.theme === "light" || dbSettings.theme === "dark" || dbSettings.theme === "system") {
        state.settings.theme = dbSettings.theme;
        applyTheme(dbSettings.theme);
        try { localStorage.setItem("nm_theme_v1", dbSettings.theme); } catch {}
      }
      if (dbSettings.previewTab === "before" || dbSettings.previewTab === "after") {
        state.previewTab = dbSettings.previewTab;
      }
      saveJson(localStorage, STORAGE_SETTINGS, state.settings);
    }
  }

  // ===== GLOBAL STATE =====
  const state = {
    profile: null,
    authChecked: false,
    authSubmitting: false,
    authFormName: "",
    authFormEmail: "",
    authFormPass: "",
    authFormPass2: "",
    authFormAgree: false,
    settings: Object.assign(defaultSettings(), loadJson(localStorage, STORAGE_SETTINGS, {})),
    onboarded: localStorage.getItem(STORAGE_ONBOARDED) === "1",
    authTab: "login", // login | register
    authError: "",
    showPass1: false,
    showPass2: false,

    route: "workspace", // workspace | sites | settings
    profileMenuOpen: false,
    examplesOpen: false,
    chatSwitchPending: false,
    siteActionsOpen: false,
    busy: false,
    busyText: "",
    runningTaskId: null,

    sites: [],
    activeSiteId: null,
    tasks: [],
    activeTaskId: null,
    stats: {},
    gitLog: [],
    versionTree: null,
    allowedFiles: ["index.html", "lesson.html", "signup.html", "about.html", "styles.css", "catalog.js"],
    hasEnvApiKey: false,
    defaultMode: "api",
    mobileMenuOpen: false,
    mobilePreviewOpen: false,
    mobileDrawerMode: "detail",
    demoLoginEnabled: false,
    defaultAgentMode: "api",
    defaultModel: "qwen3:4b",
    defaultBaseUrl: "http://127.0.0.1:11434/v1",

    previewFile: "index.html",
    previewWidth: "375",
    previewCodeView: false,
    previewLastHtml: "index.html",
    previewTab: "after",
    previewNonce: Date.now(),

    pickerActive: false,
    pickedElement: null,
    builderActive: false,
    previewColWidth: Number(localStorage.getItem(STORAGE_PREVIEW_COL_WIDTH)) || null,
    tasksColWidth: Number(localStorage.getItem(STORAGE_TASKS_COL_WIDTH)) || null,
    pendingUserMessageSiteId: null,
    busySiteId: null,
    authFieldErrors: {},
    questionDrafts: {},
    lastFocusedQuestion: null, // { page, selector, tag, text, outerHtml, autoPrefix }

    composerText: "",
    composerAttachments: [],
    pendingUserMessage: "",
    chatError: "",
    answerDrafts: {},
    simulateError: false,
    showRejectBox: false,
    rejectComment: "",
    showDiffMap: {},
    taskListView: "all", // тип правок: all | draft | clarify | accepted | rejected
    taskListOrder: "desc", // desc — сначала новые, asc — сначала старые
    taskListQuery: "", // поиск по списку правок (№ или текст)
    showCardEditorMap: {},
    settingsDraft: null,
  };

  state.previewWidth = state.settings.previewWidth || "375";

  const AUTH_ROUTES = new Set(["login", "register"]);
  const APP_ROUTES = new Set(["workspace", "sites", "profile", "settings"]);

  function parseHashRoute() {
    const raw = (window.location.hash || "").replace(/^#\/?/, "").split("?")[0].trim().toLowerCase();
    if (AUTH_ROUTES.has(raw) || APP_ROUTES.has(raw)) return raw;
    return "";
  }

  function setHashRoute(routeName, replace = false) {
    const targetHash = "#/" + routeName;
    if (window.location.hash === targetHash) return;
    if (replace && window.history && typeof window.history.replaceState === "function") {
      window.history.replaceState(null, "", targetHash);
    } else {
      window.location.hash = targetHash;
    }
  }

  // Снимок сохранённых значений на момент открытия Профиля/Настроек.
  // Сравнение идёт с ним, а не с текущими state.settings/state.profile, чтобы
  // фоновое обновление данных с сервера не «съедало» несохранённые правки.
  function makeSettingsBaseline() {
    const p = state.profile || {};
    const s = state.settings || defaultSettings();
    return {
      name: String(p.name || ""),
      avatar: String(p.avatar || ""),
      theme: String(s.theme || "light"),
      previewWidth: String(s.previewWidth || "375"),
      previewTab: String(s.previewTab || "after"),
      notifyAgentReady: Boolean(s.notifyAgentReady),
      notifyPendingTasks: Boolean(s.notifyPendingTasks),
    };
  }

  // Подтягиваем значения прямо из полей формы: если какое-то событие input/change
  // не дошло до черновика (автозаполнение, мобильная клавиатура), кнопка всё равно
  // увидит реальное содержимое полей.
  function pullSettingsDraftFromDom() {
    const d = state.settingsDraft;
    if (!d) return;
    const nameEl = document.getElementById("setName");
    if (nameEl && state.route === "profile") d.name = nameEl.value;
    const widthEl = document.getElementById("setPreviewWidth");
    if (widthEl && state.route === "settings") d.previewWidth = widthEl.dataset.value || widthEl.value;
    const readyEl = document.getElementById("setNotifyReady");
    if (readyEl && state.route === "settings") d.notifyAgentReady = readyEl.checked;
    const pendEl = document.getElementById("setNotifyPending");
    if (pendEl && state.route === "settings") d.notifyPendingTasks = pendEl.checked;
  }

  function isSettingsDirty() {
    if (!(state.route === "settings" || state.route === "profile") || !state.settingsDraft) return false;
    pullSettingsDraftFromDom();
    const d = state.settingsDraft;
    const p = state.profile || {};
    const s = state.settings || defaultSettings();
    const base = d._baseline || null;
    if (state.route === "profile") {
      const baseName = base ? base.name : String(p.name || "");
      const baseAvatar = base ? base.avatar : String(p.avatar || "");
      if (String(d.name || "").trim() !== String(baseName || "").trim()) return true;
      if (String(d.avatar || "") !== String(baseAvatar || "")) return true;
      return false;
    }
    const baseTheme = base ? base.theme : String(s.theme || "light");
    const baseWidth = base ? base.previewWidth : String(s.previewWidth || "375");
    const baseTab = base ? base.previewTab : String(s.previewTab || "after");
    const baseReady = base ? base.notifyAgentReady : Boolean(s.notifyAgentReady);
    const basePend = base ? base.notifyPendingTasks : Boolean(s.notifyPendingTasks);
    if (String(d.theme || "light") !== String(baseTheme || "light")) return true;
    if (String(d.previewWidth || "375") !== String(baseWidth || "375")) return true;
    if (String(d.previewTab || "after") !== String(baseTab || "after")) return true;
    if (Boolean(d.notifyAgentReady) !== Boolean(baseReady)) return true;
    if (Boolean(d.notifyPendingTasks) !== Boolean(basePend)) return true;
    return false;
  }

  function syncSettingsSaveBar() {
    const dirty = isSettingsDirty();
    const btnSave = document.getElementById("btnSaveSettings");
    const btnCancel = document.getElementById("btnCancelSettings");
    // state.busy относится к работе агента и не должен блокировать сохранение профиля/настроек.
    if (btnSave) btnSave.disabled = !dirty || Boolean(state.settingsSaving);
    if (btnCancel) btnCancel.disabled = !dirty || Boolean(state.settingsSaving);
    const bar = document.querySelector(".settings-save-bar");
    if (bar) bar.classList.toggle("is-dirty", dirty);
  }

  async function saveSettingsDraft() {
    if (!state.settingsDraft) return false;
    pullSettingsDraftFromDom();
    const d = state.settingsDraft;
    const nextSettings = {
      language: "ru",
      theme: d.theme || "light",
      previewWidth: d.previewWidth || "375",
      previewTab: d.previewTab || "after",
      notifyAgentReady: Boolean(d.notifyAgentReady),
      notifyPendingTasks: Boolean(d.notifyPendingTasks),
      onboarded: Boolean(state.onboarded),
    };
    try {
      const res = await api("/api/me", {
        method: "PATCH",
        body: JSON.stringify({
          name: String(d.name || "").trim(),
          avatar_data: d.avatar || "",
          settings: nextSettings,
        }),
      });
      if (res && res.user) {
        setProfileFromUser(res.user);
      }
      if (state.profile) {
        saveAvatarPref(state.profile.id, state.profile.avatar || "");
      }
      state.settings = nextSettings;
      state.previewWidth = state.settings.previewWidth;
      state.previewTab = state.settings.previewTab;
      saveJson(localStorage, STORAGE_SETTINGS, state.settings);
      try { localStorage.setItem("nm_theme_v1", state.settings.theme); } catch {}
      applyTheme(state.settings.theme);
      state.settingsDraft = null;
      toast("Настройки сохранены", "success");
      return true;
    } catch (e) {
      toast(e.message || "Не удалось сохранить настройки", "error");
      return false;
    }
  }

  function guardUnsavedSettings(onProceed) {
    if (!isSettingsDirty()) {
      onProceed();
      return;
    }
    openModal({
      title: "Несохранённые изменения",
      bodyHtml: '<p style="margin:0;color:var(--text-secondary)">Есть несохранённые изменения. Выйти без сохранения?</p>',
      footHtml: `
        <button type="button" class="btn btn-outline btn-sm" id="unsavedStayBtn">Остаться</button>
        <button type="button" class="btn btn-danger-outline btn-sm" id="unsavedLeaveBtn">Выйти</button>
        <button type="button" class="btn btn-green btn-sm" id="unsavedSaveBtn">Сохранить</button>
      `,
      onMount: () => {
        const stayBtn = document.getElementById("unsavedStayBtn");
        const leaveBtn = document.getElementById("unsavedLeaveBtn");
        const saveBtn = document.getElementById("unsavedSaveBtn");
        if (stayBtn) stayBtn.onclick = closeModal;
        if (leaveBtn) {
          leaveBtn.onclick = () => {
            state.settingsDraft = null;
            applyTheme(state.settings.theme);
            closeModal();
            onProceed();
          };
        }
        if (saveBtn) {
          saveBtn.onclick = async () => {
            saveBtn.disabled = true;
            const ok = await saveSettingsDraft();
            if (ok) {
              closeModal();
              onProceed();
            } else {
              saveBtn.disabled = false;
            }
          };
        }
        if (stayBtn) stayBtn.focus();
      },
    });
  }

  function applyHashRoute(opts = {}) {
    const h = parseHashRoute();
    if (!state.profile) {
      const target = h === "register" ? "register" : "login";
      const changed = state.authTab !== target;
      state.authTab = target;
      if (h !== target) setHashRoute(target, true);
      if (opts.renderNow && changed) render();
      return;
    }
    const targetRoute = APP_ROUTES.has(h) ? h : "workspace";
    const routeChanged = targetRoute !== state.route;
    if (opts.fromHashChange && routeChanged && isSettingsDirty()) {
      const prevRoute = state.route;
      setHashRoute(prevRoute, true);
      guardUnsavedSettings(() => {
        state.route = targetRoute;
        setHashRoute(targetRoute, true);
        render();
      });
      return;
    }
    if (APP_ROUTES.has(h)) {
      if (routeChanged) state.settingsDraft = null;
      state.route = h;
    } else {
      state.route = "workspace";
      setHashRoute("workspace", true);
    }
    if (opts.renderNow && routeChanged) render();
  }

  function navigateTo(target, opts = {}) {
    if (target !== state.route) document.querySelectorAll("#toastRoot .toast").forEach((el) => el.remove());
    if (AUTH_ROUTES.has(target)) {
      state.authTab = target;
      state.authError = "";
      setHashRoute(target, Boolean(opts.replace));
      render();
      return;
    }
    if (APP_ROUTES.has(target)) {
      const doNav = () => {
        state.profileMenuOpen = false;
        state.mobileMenuOpen = false;
        state.mobilePreviewOpen = false;
        if (state.route !== target) state.settingsDraft = null;
        state.route = target;
        setHashRoute(target, Boolean(opts.replace));
        render();
      };
      if (state.route !== target && isSettingsDirty()) {
        guardUnsavedSettings(doNav);
      } else {
        doNav();
      }
    }
  }

  window.addEventListener("hashchange", () => {
    if (!state.authChecked) return;
    applyHashRoute({ renderNow: true, fromHashChange: true });
  });
  window.addEventListener("beforeunload", (e) => {
    if (isSettingsDirty()) {
      e.preventDefault();
      e.returnValue = "";
    }
  });
  document.addEventListener("gesturestart", (e) => { e.preventDefault(); }, { passive: false });
  if (window.visualViewport) {
    window.visualViewport.addEventListener("resize", () => {
      const isMob = window.innerWidth <= 1100;
      const kbd = isMob && window.visualViewport.height < window.innerHeight * 0.78;
      document.body.classList.toggle("mob-kbd-open", kbd);
    });
  }
  state.previewTab = state.settings.previewTab || "after";

  // ===== THEME =====
  function applyTheme(themePref) {
    let resolved = themePref || "light";
    if (resolved === "system") {
      resolved = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
    }
    if (resolved !== "dark" && resolved !== "light") resolved = "light";
    document.documentElement.setAttribute("data-theme", resolved);
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", resolved === "dark" ? "#0b1120" : "#f4f7ff");
  }
  applyTheme(state.settings.theme);
  if (window.matchMedia) {
    const mqDark = window.matchMedia("(prefers-color-scheme: dark)");
    const onSysTheme = () => {
      const activeTheme = (state.settingsDraft && state.settingsDraft.theme) || state.settings.theme;
      if (activeTheme === "system") applyTheme("system");
    };
    if (typeof mqDark.addEventListener === "function") mqDark.addEventListener("change", onSysTheme);
  }

  // ===== TOASTS =====
  let toastHideTimer = 0;
  let toastRemoveTimer = 0;
  function toast(msg, kind = "info", extraClass = "") {
    const root = document.getElementById("toastRoot");
    if (!root) return;
    // Повторный одинаковый тост тоже должен появиться заново: сбрасываем таймеры прошлого.
    clearTimeout(toastHideTimer);
    clearTimeout(toastRemoveTimer);
    while (root.firstChild) root.firstChild.remove();
    const el = document.createElement("div");
    el.className = "toast " + kind + (extraClass ? " " + extraClass : "");
    el.textContent = String(msg || "");
    root.appendChild(el);
    const lifetime = kind === "error" ? 9000 : 4200;
    // Перезапуск анимации появления, чтобы повторное уведомление было заметно.
    el.style.animation = "none";
    void el.offsetWidth;
    el.style.animation = "";
    toastHideTimer = setTimeout(() => {
      if (!el.isConnected) return;
      el.classList.add("toast-leaving");
      toastRemoveTimer = setTimeout(() => el.remove(), 180);
    }, lifetime - 180);
  }


  // ===== Уведомления о смене статуса работы агента =====
  // Последняя известная фаза работы агента по task_id в памяти вкладки.
  // Фазы: queued, running, review, error, stopped, other.
  const agentNoticeSeen = new Map(); // taskId -> { phase, pos }
  const agentNoticeSessionTasks = new Set(); // задачи, запущенные или остановленные в этой вкладке
  let agentNoticePrimed = false; // первая загрузка списка задач только запоминает состояния

  function agentNoticePhase(task) {
    const job = task && task.agent_job;
    if (!job) return { phase: "other", pos: 0 };
    if (job.status === "running") {
      if (isAgentJobQueued(task)) {
        let pos = Number(job.queue_position) || 0;
        if (!pos) {
          const m = /позиция\s+(\d+)/i.exec(String(job.stage || ""));
          if (m) pos = Number(m[1]) || 0;
        }
        return { phase: "queued", pos };
      }
      return { phase: "running", pos: 0 };
    }
    if (job.status === "stopped") return { phase: "stopped", pos: 0 };
    if (job.status === "error" || job.status === "timeout") return { phase: "error", pos: 0 };
    if (job.status === "done" && task.status === "review") return { phase: "review", pos: 0 };
    return { phase: "other", pos: 0 };
  }

  function agentNoticeEligible(task) {
    const id = Number(task.id);
    if (agentNoticeSessionTasks.has(id)) return true;
    if (state.runningTaskId != null && Number(state.runningTaskId) === id) return true;
    return state.activeTaskId != null && Number(state.activeTaskId) === id;
  }

  function showAgentNotice(task, phase) {
    const job = task.agent_job || {};
    if (phase === "queued") {
      const pos = agentNoticePhase(task).pos;
      toast(pos > 0 ? "Задача в очереди на запуск (позиция " + pos + ")" : "Задача поставлена в очередь на запуск агента", "info", "agent-notice queued");
    } else if (phase === "running") {
      toast("Агент начал работу над правкой", "info", "agent-notice running");
    } else if (phase === "review") {
      // Уважаем настройку «Ответ агента готов».
      if (state.settings && state.settings.notifyAgentReady === false) return;
      toast("Агент подготовил изменения, можно проверить результат", "success", "agent-notice ready");
    } else if (phase === "error") {
      // «Нечего менять» не ошибка: для него остаётся отдельное спокойное уведомление.
      if (isAgentNoChangeMessage(job.error)) return;
      toast("Агенту не удалось завершить правку, подробности в чате", "error", "agent-notice failed");
    } else if (phase === "stopped") {
      toast("Работа агента остановлена", "info", "agent-notice stopped");
    }
  }

  function observeAgentNotice(task) {
    if (!task || task.id == null) return;
    const id = Number(task.id);
    const cur = agentNoticePhase(task);
    const prev = agentNoticeSeen.get(id);
    agentNoticeSeen.set(id, cur);
    if (!agentNoticePrimed || !prev) return; // первичное знакомство с задачей: без уведомлений
    if (prev.phase === cur.phase) {
      // В очереди уведомляем повторно только при смене позиции.
      if (cur.phase !== "queued" || prev.pos === cur.pos) return;
    }
    if (cur.phase === "other") return;
    // «Начал работу» показываем только после очереди или запуска, а не при любом переходе.
    if (cur.phase === "running" && !["queued", "other", "stopped", "error", "review"].includes(prev.phase)) return;
    if (!agentNoticeEligible(task)) return;
    showAgentNotice(task, cur.phase);
  }

  function observeAgentNotices(tasks) {
    if (!Array.isArray(tasks)) return;
    for (const t of tasks) observeAgentNotice(t);
    agentNoticePrimed = true;
  }

  // Системные уведомления браузера (работают, когда включены «Напоминания о незавершённых задачах»).
  function browserNotificationsSupported() {
    try { return typeof window !== "undefined" && "Notification" in window && typeof window.Notification === "function"; } catch { return false; }
  }

  function requestBrowserNotifyPermissionIfNeeded() {
    try {
      if (!state.settings || !state.settings.notifyPendingTasks) return;
      if (!browserNotificationsSupported()) return;
      if (window.Notification.permission !== "default") return;
      const res = window.Notification.requestPermission();
      if (res && typeof res.catch === "function") res.catch(() => {});
    } catch {}
  }

  function showBrowserNotification(title, body) {
    try {
      if (!state.settings || !state.settings.notifyPendingTasks) return;
      if (!browserNotificationsSupported() || window.Notification.permission !== "granted") return;
      if (!document.hidden) return;
      const n = new window.Notification(String(title || "Агент"), { body: String(body || ""), tag: "nm-agent-" + Date.now() });
      n.onclick = () => {
        try { window.focus(); } catch {}
        try { n.close(); } catch {}
      };
    } catch {}
  }

  function isDemoEmail(email) {
    return /^demo(?:-[a-f0-9]{16})?@notamedia\.invalid$/.test(email || "");
  }
  let demoSessionRefreshPromise = null;

  function isDemoSession() {
    return Boolean(
      state.demoLoginEnabled &&
      state.profile &&
      isDemoEmail(state.profile.email)
    );
  }

  async function ensureDemoSession() {
    if (!state.demoLoginEnabled) return false;
    if (demoSessionRefreshPromise) return demoSessionRefreshPromise;
    demoSessionRefreshPromise = (async () => {
      try {
        const res = await fetch("/api/demo-login", {
          method: "POST",
          credentials: "same-origin",
          headers: { "Content-Type": "application/json" },
          body: "{}",
        });
        if (!res.ok) return false;
        let data = {};
        try { data = await res.json(); } catch (_) { data = {}; }
        if (data && data.user) {
          setProfileFromUser(data.user);
        }
        return true;
      } catch (_) {
        return false;
      } finally {
        demoSessionRefreshPromise = null;
      }
    })();
    return demoSessionRefreshPromise;
  }

  function handleUnauthorized() {
    previewHtmlCache.clear();
    state.profile = null;
    state.profileMenuOpen = false;
    state.examplesOpen = false;
    state.siteActionsOpen = false;
    state.settingsDraft = null;
    state.sites = [];
    state.tasks = [];
    state.activeTaskId = null;
    state.authTab = "login";
    state.authFormPass = "";
    state.authFormPass2 = "";
    state.authFormAgree = false;
    state.showPass1 = false;
    state.showPass2 = false;
    closeModal();
    render();
  }

  function encodeSitePath(filePath) {
    return String(filePath || "index.html")
      .replace(/^\/+/, "")
      .split("/")
      .filter(Boolean)
      .map(encodeURIComponent)
      .join("/");
  }

  function renderRepoErrorBox(err) {
    const reason = (err && (err.reason || err.message)) || "Не удалось выполнить операцию с репозиторием.";
    const hint = (err && err.hint) || "";
    const paths = (err && Array.isArray(err.detectedPaths)) ? err.detectedPaths : [];
    const chipsHtml = paths.length
      ? `<div class="repo-diag-paths">
          <span class="repo-diag-paths-label">Найдены папки с сайтом (нажмите, чтобы подставить):</span>
          <div class="repo-diag-chips">
            ${paths.map((p) => `<button type="button" class="btn btn-outline btn-xs repo-path-chip" data-pick-repo-path="${esc(p)}">${esc(p)}</button>`).join("")}
          </div>
        </div>`
      : "";
    return `
      <div class="alert-box danger repo-diag-box">
        <div class="repo-diag-title">Не удалось подключить репозиторий</div>
        <div class="repo-diag-reason"><strong>Причина:</strong> ${esc(reason)}</div>
        ${hint ? `<div class="repo-diag-hint"><strong>Как исправить:</strong> ${esc(hint)}</div>` : ""}
        ${chipsHtml}
      </div>
    `;
  }

  // ===== API HELPER =====
  function getDefaultApiTimeoutMs(url) {
    if (/\/(?:clarify|answer|run-agent|reject|suggestions|constructor\/chat)(?:\?|$)/.test(String(url || ""))) {
      return 180000;
    }
    return 30000;
  }

  async function api(url, opts = {}) {
    const { skipAuthRedirect, _demoRetried, timeoutMs, ...fetchOpts } = opts;
    const limitMs = typeof timeoutMs === "number" && timeoutMs > 0 ? timeoutMs : getDefaultApiTimeoutMs(url);
    const controller = new AbortController();
    let timedOut = false;
    const outerSignal = fetchOpts.signal;
    const onOuterAbort = () => controller.abort();
    if (outerSignal) {
      if (outerSignal.aborted) controller.abort();
      else outerSignal.addEventListener("abort", onOuterAbort, { once: true });
    }
    const timer = setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, limitMs);
    let res;
    try {
      res = await fetch(url, {
        credentials: "same-origin",
        headers: Object.assign(
          (typeof FormData !== "undefined" && fetchOpts.body instanceof FormData) ? {} : { "Content-Type": "application/json" },
          fetchOpts.headers || {}
        ),
        ...fetchOpts,
        signal: controller.signal,
      });
    } catch (error) {
      if (outerSignal?.aborted) throw error;
      if (timedOut) {
        throw new Error("Сервер или агент слишком долго не отвечает (таймаут). Повторите попытку.", { cause: error });
      }
      throw new Error("Не удалось связаться с сервером. Проверьте подключение и повторите действие.", { cause: error });
    } finally {
      clearTimeout(timer);
      if (outerSignal) outerSignal.removeEventListener("abort", onOuterAbort);
    }
    let data = {};
    try {
      data = await res.json();
    } catch {
      data = {};
    }
    if (res.status === 401 && !skipAuthRedirect) {
      if (!_demoRetried && isDemoSession()) {
        const recovered = await ensureDemoSession();
        if (recovered) {
          return api(url, { ...opts, _demoRetried: true });
        }
      }
      handleUnauthorized();
    }
    if (!res.ok) {
      const msg = data.detail || data.error || ("Сервер вернул ошибку " + res.status + ". Повторите действие.");
      const err = new Error(msg);
      err.status = res.status;
      err.code = data.code || "";
      err.reason = data.reason || msg;
      err.hint = data.hint || "";
      err.data = data;
      err.detectedPaths = Array.isArray(data.detected_paths) ? data.detected_paths : [];
      throw err;
    }
    return data;
  }

  // Ошибка действия: сначала сама проблема, затем при каком действии она случилась,
  // а в конце совет, если он был в исходном тексте («Повторите попытку.» и т.п.).
  function formatBusyError(action, message) {
    let text = String(message || "").trim() || "Не удалось выполнить действие. Повторите попытку.";
    if (!/[.!?…]$/.test(text)) text += ".";
    let advice = "";
    const m = text.match(/^(.*[.!?…])\s+((?:Повторите|Проверьте|Попробуйте|Попытайтесь|Подождите|Нажмите)[^.!?…]*[.!?…]?)$/s);
    if (m) {
      text = m[1].trim();
      advice = m[2].trim();
    }
    const parts = [text];
    if (action) {
      const act = action.charAt(0).toLocaleLowerCase("ru-RU") + action.slice(1);
      parts.push("Произошло это при выполнении: " + act + ".");
    }
    if (advice) parts.push(advice);
    return parts.join(" ").replace(/\.\.(?!\.)/g, ".");
  }

  async function withBusy(label, fn) {
    state.busy = true;
    state.busySiteId = state.activeSiteId;
    state.busyText = label || "Загрузка...";
    state.chatError = "";
    render();
    try {
      return await fn();
    } catch (err) {
      const action = (label || "").replace(/\.{3}$/, "").trim();
      const msg = formatBusyError(action, err && err.message);
      if (state.busySiteId == null || state.activeSiteId == null || Number(state.busySiteId) === Number(state.activeSiteId)) {
        state.chatError = msg;
      }
      toast(msg, "error");
      return null;
    } finally {
      state.busy = false;
      state.busySiteId = null;
      state.busyText = "";
      state.pendingUserMessage = "";
      state.pendingUserMessageSiteId = null;
      render();
    }
  }

  let serverStateSeq = 0;

  // Запоминаем последний открытый сайт и правку (для каждого пользователя отдельно),
  // чтобы восстановить их после перезагрузки страницы или повторного входа.
  function lastNavStorageKey() {
    const uid = state.profile && state.profile.id != null ? String(state.profile.id) : "anon";
    return "s4s_last_nav_" + uid;
  }

  function readLastNav() {
    try {
      const raw = localStorage.getItem(lastNavStorageKey());
      const v = raw ? JSON.parse(raw) : null;
      return v && typeof v === "object" ? v : null;
    } catch (_) {
      return null;
    }
  }

  function saveLastNav() {
    if (!state.profile || state.activeSiteId == null) return;
    try {
      localStorage.setItem(lastNavStorageKey(), JSON.stringify({
        siteId: Number(state.activeSiteId),
        taskId: state.activeTaskId == null ? null : Number(state.activeTaskId),
      }));
    } catch (_) {}
  }

  async function loadServerState(siteId = null, selectTaskId = null, restoreLast = false) {
    window.NMVoice?.probeServerStatus();
    const qs = siteId ? ("?site_id=" + encodeURIComponent(siteId)) : "";
    const seq = ++serverStateSeq;
    let data;
    try {
      data = await api("/api/state" + qs);
    } catch (err) {
      if (siteId && (err?.status === 404 || /не найден/i.test(String(err?.message || "")))) {
        data = await api("/api/state");
      } else {
        throw err;
      }
    }
    // Ответ на устаревший запрос (пользователь уже переключил сайт) не должен перетирать текущее состояние.
    if (seq !== serverStateSeq) return false;
    state.sites = Array.isArray(data.sites) ? data.sites : [];
    const activeSite = data.active_site || state.sites[0] || null;
    state.activeSiteId = activeSite ? activeSite.id : null;
    if (restoreLast && !siteId) {
      const savedNav = readLastNav();
      const savedSiteId = savedNav && Number(savedNav.siteId);
      if (savedSiteId && state.sites.some((x) => Number(x.id) === savedSiteId)
          && Number(state.activeSiteId) !== savedSiteId) {
        // Последний сайт пользователя отличается от сайта по умолчанию — загружаем его.
        return loadServerState(savedSiteId, savedNav.taskId ? Number(savedNav.taskId) : null);
      }
      if (savedNav && savedNav.taskId && !selectTaskId
          && (!savedSiteId || Number(state.activeSiteId) === savedSiteId)) {
        selectTaskId = Number(savedNav.taskId);
      }
    }
    state.tasks = Array.isArray(data.tasks) ? data.tasks : [];
    state.stats = data.stats || {};
    state.gitLog = Array.isArray(data.git_log) ? data.git_log : [];
    state.versionTree = data.version_tree || null;
    state.allowedFiles = Array.isArray(data.allowed_files) && data.allowed_files.length
      ? data.allowed_files
      : ["index.html"];
    state.hasEnvApiKey = Boolean(data.has_env_api_key);
    state.defaultMode = data.default_mode || (state.hasEnvApiKey ? "api" : "demo");
    state.defaultAgentMode = data.default_agent_mode === "api" ? "api" : "demo";
    if (data.default_model) state.defaultModel = data.default_model;
    if (data.default_base_url) state.defaultBaseUrl = data.default_base_url;

    const chatTasks = state.tasks.filter((t) => t.in_chat);
    if (selectTaskId && state.tasks.some((t) => Number(t.id) === Number(selectTaskId) && Number(t.site_id) === Number(state.activeSiteId))) {
      state.activeTaskId = Number(selectTaskId);
    } else if (state.activeTaskId && state.tasks.some((t) => t.id === state.activeTaskId)) {
      // keep current
    } else if (chatTasks.length > 0) {
      state.activeTaskId = chatTasks[chatTasks.length - 1].id;
    } else {
      state.activeTaskId = null;
    }
    state.previewNonce = Date.now();
    saveLastNav();
    observeAgentNotices(state.tasks);
    return true;
  }

  // Перечитать состояние сайта, только если он всё ещё открыт; иначе сообщить ненавязчивым уведомлением.
  async function reloadSiteIfActive(siteId, selectTaskId = null, backgroundNote = "") {
    if (siteId != null && state.activeSiteId != null && Number(siteId) !== Number(state.activeSiteId)) {
      if (backgroundNote) toast(backgroundNote, "info");
      return false;
    }
    return loadServerState(siteId, selectTaskId);
  }

  function siteNameById(siteId) {
    const s = state.sites.find((x) => Number(x.id) === Number(siteId));
    return s ? s.name : "";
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

  // ===== ГОЛОСОВОЙ ВВОД (Web Speech API + серверный Whisper) =====
  (function initVoiceHelper() {
    const SR = window.SpeechRecognition || window.webkitSpeechRecognition || null;
    const hasMediaRecorder = Boolean(
      navigator.mediaDevices &&
      typeof navigator.mediaDevices.getUserMedia === "function" &&
      typeof window.MediaRecorder === "function"
    );
    const isLocalHost = location.hostname === "localhost" || location.hostname === "127.0.0.1" || location.hostname === "[::1]";
    const isSecure = Boolean(window.isSecureContext || isLocalHost);
    const isSupported = Boolean(SR || hasMediaRecorder);
    const uaString = navigator.userAgent || "";
    const isYandexBrowser = /YaBrowser/i.test(uaString);

    const MODE_STORAGE_KEY = "nm_voice_mode";
    const MAX_REC_SEC = 60;
    const SILENCE_STOP_MS = 1200;
    const SPEECH_RMS_THRESHOLD = 0.015;
    const INTERIM_INTERVAL_MS = 2500;

    let activeSession = null;
    let serverAvailable = null; // null = unknown, true = ready, false = unavailable
    let statusProbePromise = null;

    function probeServerStatus() {
      if (serverAvailable !== null) return Promise.resolve(serverAvailable);
      if (statusProbePromise) return statusProbePromise;
      statusProbePromise = fetch("/api/voice/status", { credentials: "same-origin" })
        .then(function (resp) { return resp.ok ? resp.json() : null; })
        .then(function (data) {
          if (data && typeof data.available === "boolean") {
            serverAvailable = data.available;
            document.documentElement.classList.toggle("voice-unavailable", !serverAvailable && !SR);
          }
          return serverAvailable;
        })
        .catch(function () { return serverAvailable; })
        .finally(function () { statusProbePromise = null; });
      return statusProbePromise;
    }

    function getMode() {
      try {
        const v = localStorage.getItem(MODE_STORAGE_KEY);
        if (v === "server" || v === "native" || v === "auto") return v;
      } catch (_) {}
      return "auto";
    }

    function setMode(mode) {
      if (mode !== "auto" && mode !== "server" && mode !== "native") return;
      try {
        localStorage.setItem(MODE_STORAGE_KEY, mode);
      } catch (_) {}
    }

    function isRealChromeOrEdge() {
      if (!SR) return false;
      const ua = navigator.userAgent || "";
      if (/YaBrowser|OPR\/|Firefox\/|SamsungBrowser\//i.test(ua)) return false;
      return /(Chrome|Edg)\//i.test(ua);
    }

    function shouldUseServer() {
      const mode = getMode();
      if (mode === "server") return hasMediaRecorder && serverAvailable !== false;
      if (mode === "native") return !SR && hasMediaRecorder && serverAvailable !== false;
      if (isRealChromeOrEdge()) return false;
      if (serverAvailable === false && SR) return false;
      return hasMediaRecorder && serverAvailable !== false;
    }

    function pickMimeType() {
      if (typeof window.MediaRecorder !== "function" || typeof window.MediaRecorder.isTypeSupported !== "function") {
        return "";
      }
      const candidates = [
        "audio/webm;codecs=opus",
        "audio/webm",
        "audio/ogg;codecs=opus",
        "audio/ogg",
        "audio/mp4",
      ];
      for (let i = 0; i < candidates.length; i++) {
        try {
          if (window.MediaRecorder.isTypeSupported(candidates[i])) return candidates[i];
        } catch (_) {}
      }
      return "";
    }

    function formatTimer(sec) {
      const m = Math.floor(sec / 60);
      const s = sec % 60;
      return m + ":" + (s < 10 ? "0" + s : String(s));
    }

    // --- Блокировка поля ввода на время голосового ввода ---
    let voiceLock = null; // { key, inputEl, onTextChange, composer, savedPlaceholder }
    let voiceGuardInstalled = false;

    function inputKeyOf(el) {
      if (!el) return "";
      if (el.id) return "id:" + el.id;
      if (el.getAttribute && el.hasAttribute("data-q-input")) return "q:" + el.getAttribute("data-q-input");
      return "";
    }

    function findLiveInput(key, fallback) {
      if (fallback && fallback.isConnected) return fallback;
      if (!key) return fallback || null;
      if (key.indexOf("id:") === 0) return document.getElementById(key.slice(3)) || fallback || null;
      if (key.indexOf("q:") === 0) return document.querySelector('[data-q-input="' + key.slice(2) + '"]') || fallback || null;
      return fallback || null;
    }

    function autosizeVoiceInput(el) {
      if (!el) return;
      if (el.tagName === "TEXTAREA" && el.hasAttribute("data-q-input")) {
        autosizeQuestionInput(el);
        return;
      }
      if (el.tagName === "TEXTAREA") {
        if (el.id === "composerInput" && typeof window.NMAutosizeComposer === "function") {
          window.NMAutosizeComposer(el);
          return;
        }
        el.style.height = "auto";
        el.style.height = Math.min(el.scrollHeight, 160) + "px";
      }
      try {
        if (el.tagName === "TEXTAREA") el.scrollTop = el.scrollHeight;
        else el.scrollLeft = el.scrollWidth;
      } catch (_) {}
    }

    function isVoiceLockedTarget(target) {
      if (!voiceLock || !target) return false;
      if (target === voiceLock.inputEl) return true;
      return Boolean(inputKeyOf(target)) && inputKeyOf(target) === voiceLock.key;
    }

    function installVoiceGuard() {
      if (voiceGuardInstalled) return;
      voiceGuardInstalled = true;
      const blockIfLocked = function (ev) {
        if (isVoiceLockedTarget(ev.target)) {
          ev.preventDefault();
          ev.stopPropagation();
        }
      };
      ["beforeinput", "paste", "drop", "cut"].forEach(function (type) {
        document.addEventListener(type, blockIfLocked, true);
      });
      document.addEventListener("keydown", function (ev) {
        if (!isVoiceLockedTarget(ev.target)) return;
        // Разрешаем навигацию/копирование/Tab, блокируем любой ввод и отправку по Enter
        const nav = ["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown", "Home", "End", "PageUp", "PageDown", "Tab", "Shift", "Control", "Alt", "Meta", "Escape"];
        if (nav.indexOf(ev.key) !== -1) return;
        if ((ev.ctrlKey || ev.metaKey) && /^[cCaA]$/.test(ev.key)) return;
        ev.preventDefault();
        ev.stopPropagation();
      }, true);
      // Клик по шаблонам T1-T8 и скрепке во время записи
      document.addEventListener("click", function (ev) {
        if (!voiceLock || !voiceLock.composer) return;
        const t = ev.target && ev.target.closest ? ev.target.closest("[data-preset-template], #btnComposerAttach, #composerForm .send-btn, #btnToggleExamples, #btnSiteSuggestions") : null;
        if (t) {
          ev.preventDefault();
          ev.stopPropagation();
        }
      }, true);
      document.addEventListener("submit", function (ev) {
        if (voiceLock && voiceLock.composer && ev.target && ev.target.id === "composerForm") {
          ev.preventDefault();
          ev.stopPropagation();
        }
      }, true);
    }

    function applyVoiceLockVisual() {
      if (!voiceLock) return;
      const el = findLiveInput(voiceLock.key, voiceLock.inputEl);
      if (!el) return;
      voiceLock.inputEl = el;
      el.readOnly = true;
      el.setAttribute("aria-readonly", "true");
      el.classList.add("is-voice-locked");
      if (voiceLock.savedPlaceholder !== null) el.setAttribute("placeholder", "Идёт голосовой ввод… поле заблокировано");
      if (voiceLock.composer) {
        document.body.classList.add("voice-composer-locked");
        const form = document.getElementById("composerForm");
        if (form) form.classList.add("is-voice-locked");
        ["btnComposerAttach", "btnToggleExamples", "btnSiteSuggestions"].forEach(function (id) {
          const b = document.getElementById(id);
          if (b) { b.disabled = true; b.setAttribute("data-voice-locked", "1"); }
        });
        document.querySelectorAll("[data-preset-template]").forEach(function (b) {
          b.setAttribute("aria-disabled", "true");
          b.classList.add("is-voice-locked-btn");
        });
        const send = document.querySelector("#composerForm .send-btn");
        if (send) send.disabled = true;
      }
      autosizeVoiceInput(el);
    }

    function lockVoiceInput(inputEl, onTextChange) {
      if (!inputEl) return;
      installVoiceGuard();
      if (voiceLock) unlockVoiceInput();
      voiceLock = {
        key: inputKeyOf(inputEl),
        inputEl: inputEl,
        onTextChange: onTextChange,
        composer: inputEl.id === "composerInput",
        savedPlaceholder: inputEl.hasAttribute("placeholder") ? inputEl.getAttribute("placeholder") : null,
        wasReadOnly: Boolean(inputEl.readOnly),
      };
      applyVoiceLockVisual();
    }

    function unlockVoiceInput() {
      if (!voiceLock) return;
      const lock = voiceLock;
      voiceLock = null;
      const els = [];
      const live = findLiveInput(lock.key, lock.inputEl);
      if (live) els.push(live);
      if (lock.inputEl && lock.inputEl !== live) els.push(lock.inputEl);
      els.forEach(function (el) {
        if (!lock.wasReadOnly) el.readOnly = false;
        el.removeAttribute("aria-readonly");
        el.classList.remove("is-voice-locked");
        if (lock.savedPlaceholder !== null) el.setAttribute("placeholder", lock.savedPlaceholder);
        autosizeVoiceInput(el);
      });
      document.body.classList.remove("voice-composer-locked");
      const form = document.getElementById("composerForm");
      if (form) form.classList.remove("is-voice-locked");
      // После разблокировки перерисовываем, чтобы вернуть штатные disabled-состояния кнопок
      if (lock.composer && typeof window.NMRerenderApp === "function") {
        try { window.NMRerenderApp(); } catch (_) {}
      }
    }

    function findLiveMicBtn(sess) {
      if (!sess || !sess.btn) return null;
      if (sess.btn.isConnected) return sess.btn;
      const old = sess.btn;
      if (old.id) return document.getElementById(old.id);
      if (old.hasAttribute && old.hasAttribute("data-q-mic")) {
        return document.querySelector('[data-q-mic="' + old.getAttribute("data-q-mic") + '"]');
      }
      return null;
    }

    function syncVoiceLockAfterRender() {
      if (!voiceLock) return;
      const live = findLiveInput(voiceLock.key, voiceLock.inputEl);
      if (!live || !live.isConnected) {
        // Поле ввода пропало из DOM (переключили сайт/задачу/страницу) — завершаем запись
        stopActive();
        unlockVoiceInput();
        return;
      }
      // Перерисовка пересоздала кнопку микрофона — переносим на неё состояние записи
      const sess = activeSession;
      if (sess && sess.btn && !sess.btn.isConnected) {
        const newBtn = findLiveMicBtn(sess);
        if (newBtn) {
          const oldBtn = sess.btn;
          ["is-listening", "is-transcribing"].forEach(function (c) {
            if (oldBtn.classList.contains(c)) newBtn.classList.add(c);
          });
          newBtn.setAttribute("aria-pressed", oldBtn.getAttribute("aria-pressed") || "true");
          const oldLbl = oldBtn.querySelector(".mic-status-lbl");
          const newLbl = newBtn.querySelector(".mic-status-lbl");
          if (oldLbl && newLbl) newLbl.textContent = oldLbl.textContent;
          sess.btn = newBtn;
        }
      }
      applyVoiceLockVisual();
    }

    function writeVoiceText(inputEl, value, onTextChange) {
      const el = voiceLock ? findLiveInput(voiceLock.key, inputEl) : inputEl;
      if (!el) return;
      el.value = value;
      if (typeof onTextChange === "function") onTextChange(value);
      autosizeVoiceInput(el);
      try {
        if (!voiceLock) el.focus();
        el.setSelectionRange(value.length, value.length);
      } catch (_) {}
      autosizeVoiceInput(el);
    }

    function resetBtnVisual(btn) {
      if (btn) {
        const targets = [btn];
        if (!btn.isConnected) {
          const live = findLiveMicBtn({ btn: btn });
          if (live && live !== btn) targets.push(live);
        }
        targets.forEach(function (b) {
          b.classList.remove("is-listening", "is-transcribing");
          b.setAttribute("aria-pressed", "false");
          const lbl = b.querySelector(".mic-status-lbl");
          if (lbl) lbl.textContent = "";
        });
      }
      unlockVoiceInput();
    }

    function flashBtnError(btn, msg) {
      if (btn) {
        btn.classList.add("is-error");
        setTimeout(function () { btn.classList.remove("is-error"); }, 2200);
      }
      if (msg) toast(msg, "error");
    }

    function stopActive() {
      if (!activeSession) { unlockVoiceInput(); return; }
      const sess = activeSession;
      activeSession = null;
      try { sess.cancel(); } catch (_) {}
      resetBtnVisual(sess.btn);
    }

    function micSvg() {
      return '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" y1="19" x2="12" y2="23"/><line x1="8" y1="23" x2="16" y2="23"/></svg>';
    }

    function renderButtonHtml(idOrAttr, titleText, extraClass) {
      const disabledAttr = "";
      const tip = !isSupported
        ? (isYandexBrowser ? "Голосовой ввод недоступен в Яндекс Браузере" : "Голосовой ввод не поддерживается в этом браузере")
        : (!isSecure ? "Голосовой ввод работает только по HTTPS или на localhost" : (titleText || "Голосовой ввод"));
      const attrStr = idOrAttr.includes("=") ? idOrAttr : ('id="' + esc(idOrAttr) + '"');
      return (
        '<button type="button" class="mic-btn ' + (extraClass || "") + (!isSupported ? " is-unsupported" : "") + '" ' +
        attrStr + disabledAttr + ' aria-pressed="false" aria-label="' + esc(tip) + '" title="' + esc(tip) + '">' +
        '<span class="mic-dot"></span>' +
        micSvg() +
        '<span class="mic-status-lbl"></span>' +
        '</button>'
      );
    }

    const VOICE_ALT_HINT = (typeof window !== "undefined" && (window.innerWidth <= 900 || /Mobi|Android|iPhone|iPad/i.test(navigator.userAgent || "")))
    ? "Воспользуйтесь голосовой диктовкой на клавиатуре телефона или введите текст вручную."
    : "Можно ввести текст вручную или открыть панель в Google Chrome или Microsoft Edge.";

    function yandexNote() {
      return isYandexBrowser
        ? " Яндекс Браузер часто ограничивает доступ к распознаванию речи и микрофону."
        : "";
    }

    function mapVoiceError(code) {
      if (code === "not-allowed") {
        return "Доступ к микрофону запрещён: разрешите его в настройках сайта в браузере (значок замка или микрофона слева от адреса)." + yandexNote() + " " + VOICE_ALT_HINT;
      }
      if (code === "service-not-allowed") {
        return "Браузер запретил службу распознавания речи." + yandexNote() + " " + VOICE_ALT_HINT;
      }
      if (code === "no-speech") {
        return "Речь не распознана, попробуйте ещё раз";
      }
      if (code === "network") {
        return "Браузер не смог связаться со службой распознавания речи (нет сети или служба недоступна в этом браузере)." + yandexNote() + " " + VOICE_ALT_HINT;
      }
      if (code === "audio-capture") {
        return "Микрофон не найден или недоступен. Проверьте, что микрофон подключён и разрешён в системе. " + VOICE_ALT_HINT;
      }
      if (code === "language-not-supported") {
        return "Браузер не поддерживает распознавание русской речи. " + VOICE_ALT_HINT;
      }
      if (code === "aborted") {
        return "";
      }
      return "Ошибка голосового ввода" + (code ? " (" + code + ")" : "") + ". " + VOICE_ALT_HINT;
    }

    function mapMediaError(err) {
      const name = (err && err.name) || "";
      if (name === "NotAllowedError" || name === "PermissionDeniedError" || name === "SecurityError") {
        return "Доступ к микрофону запрещён или не был разрешён. Разрешите микрофон для этого сайта в настройках браузера." + yandexNote() + " " + VOICE_ALT_HINT;
      }
      if (name === "NotFoundError" || name === "DevicesNotFoundError") {
        return "Микрофон не найден. Подключите микрофон или проверьте настройки звука. Текст можно ввести вручную.";
      }
      if (name === "NotReadableError" || name === "TrackStartError") {
        return "Микрофон занят другим приложением или недоступен системе. Закройте программы, которые его используют, и попробуйте снова.";
      }
      if (name === "OverconstrainedError" || name === "AbortError") {
        return "Не удалось получить звук с микрофона на этом устройстве. " + VOICE_ALT_HINT;
      }
      return "Не удалось включить микрофон" + (err && err.message ? ": " + err.message : "") + ". " + VOICE_ALT_HINT;
    }

    function applyRecognizedText(inputEl, baseVal, recognized, onTextChange) {
      const combined = [baseVal, (recognized || "").trim()].filter(Boolean).join(" ");
      writeVoiceText(inputEl, combined, onTextChange);
    }

    async function sendAudioToServer(blob, mimeType, signal, isInterim) {
      const url = isInterim ? "/api/voice/transcribe?lang=ru&interim=1" : "/api/voice/transcribe?lang=ru";
      const resp = await fetch(url, {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": mimeType || blob.type || "audio/webm" },
        body: blob,
        signal: signal,
      });
      let data = {};
      try { data = await resp.json(); } catch (_) {}
      if (!resp.ok) {
        if (resp.status === 401) throw new Error("Требуется вход в аккаунт");
        if (resp.status === 413) throw new Error(data.error || "Запись слишком большая (максимум 10 МБ)");
        if (resp.status === 503) {
          serverAvailable = false;
          const err = new Error("Серверное распознавание речи не подключено");
          err.status = 503;
          throw err;
        }
        throw new Error(data.error || ("Ошибка распознавания (" + resp.status + ")"));
      }
      return data;
    }

    function startServerRecording(btn, inputEl, onTextChange) {
      if (!hasMediaRecorder) {
        resetBtnVisual(btn);
        flashBtnError(btn, "Запись с микрофона не поддерживается в этом браузере." + yandexNote() + " " + VOICE_ALT_HINT);
        return;
      }

      const baseVal = (inputEl.value || "").trim();
      const lbl = btn.querySelector(".mic-status-lbl");
      let cancelled = false;
      let finishing = false;
      let stream = null;
      let recorder = null;
      let chunks = [];
      let timerId = null;
      let vadTimerId = null;
      let interimTimerId = null;
      let audioCtx = null;
      let interimController = null;
      let finalController = null;
      let interimInFlight = false;
      let heardSpeech = false;
      let lastSpeechAt = 0;
      let startedAt = Date.now();
      let chosenMime = pickMimeType();

      function cleanupMedia() {
        if (timerId) { clearInterval(timerId); timerId = null; }
        if (vadTimerId) { clearInterval(vadTimerId); vadTimerId = null; }
        if (interimTimerId) { clearInterval(interimTimerId); interimTimerId = null; }
        if (interimController) { try { interimController.abort(); } catch (_) {} interimController = null; }
        if (audioCtx) { try { audioCtx.close(); } catch (_) {} audioCtx = null; }
        if (stream) {
          try { stream.getTracks().forEach(function (t) { t.stop(); }); } catch (_) {}
          stream = null;
        }
      }

      function finishRecording() {
        if (cancelled || finishing) return;
        finishing = true;
        cleanupMedia();
        if (recorder && recorder.state !== "inactive") {
          try { recorder.stop(); } catch (_) {}
        } else {
          if (activeSession === sess) activeSession = null;
          resetBtnVisual(btn);
        }
      }

      const sess = {
        btn: btn,
        kind: "server",
        finish: finishRecording,
        cancel: function () {
          cancelled = true;
          cleanupMedia();
          if (finalController) { try { finalController.abort(); } catch (_) {} finalController = null; }
          if (recorder && recorder.state !== "inactive") {
            try { recorder.stop(); } catch (_) {}
          }
        },
      };

      activeSession = sess;
      btn.classList.remove("is-error", "is-transcribing");
      btn.classList.add("is-listening");
      btn.setAttribute("aria-pressed", "true");
      if (lbl) lbl.textContent = "0:00";
      lockVoiceInput(inputEl, onTextChange);

      navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      }).then(function (mediaStream) {
        if (cancelled || activeSession !== sess) {
          try { mediaStream.getTracks().forEach(function (t) { t.stop(); }); } catch (_) {}
          return;
        }
        stream = mediaStream;
        startedAt = Date.now();

        try {
          const opts = chosenMime ? { mimeType: chosenMime } : undefined;
          recorder = opts ? new window.MediaRecorder(stream, opts) : new window.MediaRecorder(stream);
          if (recorder.mimeType) chosenMime = recorder.mimeType;
        } catch (err) {
          cleanupMedia();
          if (activeSession === sess) activeSession = null;
          resetBtnVisual(btn);
          flashBtnError(btn, "Не удалось запустить запись: " + (err && err.message ? err.message : "ошибка"));
          return;
        }

        recorder.ondataavailable = function (ev) {
          if (ev && ev.data && ev.data.size > 0) {
            chunks.push(ev.data);
          }
        };

        recorder.onstop = function () {
          cleanupMedia();
          if (cancelled) {
            if (activeSession === sess) activeSession = null;
            resetBtnVisual(btn);
            return;
          }
          const blob = new Blob(chunks, { type: chosenMime || "audio/webm" });
          if (!blob.size) {
            if (activeSession === sess) activeSession = null;
            resetBtnVisual(btn);
            flashBtnError(btn, "Запись пустая, попробуйте ещё раз");
            return;
          }

          btn.classList.remove("is-listening");
          btn.classList.add("is-transcribing");
          if (lbl) lbl.textContent = "Распознаю…";

          finalController = new AbortController();
          sendAudioToServer(blob, chosenMime, finalController.signal, false)
            .then(function (data) {
              if (cancelled) return;
              const txt = (data && data.text ? String(data.text) : "").trim();
              if (txt) {
                applyRecognizedText(inputEl, baseVal, txt, onTextChange);
              } else {
                toast("Речь не распознана, попробуйте ещё раз", "info");
              }
            })
            .catch(function (err) {
              if (cancelled || (err && err.name === "AbortError")) return;
              if (err && err.status === 503 && SR) {
                if (activeSession === sess) activeSession = null;
                resetBtnVisual(btn);
                toast("Переключаю на встроенное распознавание браузера", "info");
                startNativeRecognition(btn, inputEl, onTextChange);
                return;
              }
              flashBtnError(btn, err && err.message ? err.message : "Не удалось распознать речь");
            })
            .finally(function () {
              if (activeSession === sess) {
                activeSession = null;
                resetBtnVisual(btn);
              }
            });
        };

        recorder.start(500);

        // Таймер и авто-стоп по лимиту 60 сек
        timerId = setInterval(function () {
          if (cancelled || finishing) return;
          const elapsedSec = Math.floor((Date.now() - startedAt) / 1000);
          if (lbl) lbl.textContent = formatTimer(elapsedSec);
          if (elapsedSec >= MAX_REC_SEC) {
            finishRecording();
          }
        }, 250);

        // Авто-стоп по тишине (~1.2 сек после речи) через AudioContext/AnalyserNode
        const AudioCtx = window.AudioContext || window.webkitAudioContext || null;
        if (AudioCtx) {
          try {
            audioCtx = new AudioCtx();
            const source = audioCtx.createMediaStreamSource(stream);
            const analyser = audioCtx.createAnalyser();
            analyser.fftSize = 1024;
            source.connect(analyser);
            const buf = new Float32Array(analyser.fftSize);
            vadTimerId = setInterval(function () {
              if (cancelled || finishing) return;
              analyser.getFloatTimeDomainData(buf);
              let sum = 0;
              for (let i = 0; i < buf.length; i++) sum += buf[i] * buf[i];
              const rms = Math.sqrt(sum / buf.length);
              const now = Date.now();
              if (rms >= SPEECH_RMS_THRESHOLD) {
                heardSpeech = true;
                lastSpeechAt = now;
              } else if (heardSpeech && (now - lastSpeechAt) >= SILENCE_STOP_MS && (now - startedAt) >= 1500) {
                finishRecording();
              }
            }, 100);
          } catch (_) {}
        }
      }).catch(function (err) {
        cleanupMedia();
        if (activeSession === sess) activeSession = null;
        resetBtnVisual(btn);
        flashBtnError(btn, mapMediaError(err));
      });
    }

    function startNativeRecognition(btn, inputEl, onTextChange) {
      let rec;
      try {
        rec = new SR();
      } catch (err) {
        if (hasMediaRecorder) {
          startServerRecording(btn, inputEl, onTextChange);
          return;
        }
        resetBtnVisual(btn);
        flashBtnError(btn, "Не удалось запустить голосовой ввод в этом браузере." + yandexNote() + " " + VOICE_ALT_HINT);
        return;
      }
      rec.lang = "ru-RU";
      rec.interimResults = true;
      rec.continuous = true;

      const baseVal = (inputEl.value || "").trim();
      let finalText = "";
      let switchedToServer = false;

      const sess = {
        btn: btn,
        kind: "native",
        finish: function () {
          try { rec.stop(); } catch (_) {}
        },
        cancel: function () {
          try { rec.stop(); } catch (_) {}
        },
      };

      activeSession = sess;
      btn.classList.remove("is-error", "is-transcribing");
      btn.classList.add("is-listening");
      btn.setAttribute("aria-pressed", "true");
      const lbl = btn.querySelector(".mic-status-lbl");
      if (lbl) lbl.textContent = "Слушаю…";
      lockVoiceInput(inputEl, onTextChange);

      rec.onresult = function (ev) {
        let interim = "";
        for (let i = ev.resultIndex; i < ev.results.length; i++) {
          const chunk = (ev.results[i][0] && ev.results[i][0].transcript) || "";
          if (ev.results[i].isFinal) {
            finalText += (finalText ? " " : "") + chunk.trim();
          } else {
            interim += chunk;
          }
        }
        const combined = [baseVal, finalText, interim.trim()].filter(Boolean).join(" ");
        writeVoiceText(inputEl, combined, onTextChange);
      };

      rec.onerror = function (ev) {
        const code = ev && ev.error;
        if ((code === "network" || code === "service-not-allowed") && hasMediaRecorder && serverAvailable !== false && getMode() !== "native") {
          switchedToServer = true;
          setMode("server");
          if (activeSession === sess) {
            activeSession = null;
            resetBtnVisual(btn);
          }
          toast("Переключаю на серверное распознавание", "info");
          startServerRecording(btn, inputEl, onTextChange);
          return;
        }
        const msg = mapVoiceError(code);
        if (msg) flashBtnError(btn, msg);
        if (activeSession === sess) stopActive();
      };

      rec.onend = function () {
        if (!switchedToServer && activeSession === sess) {
          stopActive();
        }
      };

      try {
        rec.start();
      } catch (err) {
        stopActive();
        toast("Не удалось включить микрофон: " + (err && err.message ? err.message : "ошибка"), "error");
      }
    }

    function attach(btn, inputEl, onTextChange) {
      if (!btn || !inputEl) return;
      btn.onclick = function (e) {
        e.preventDefault();
        e.stopPropagation();
        if (!isSupported) {
          flashBtnError(btn, (isYandexBrowser
            ? "Яндекс Браузер не даёт доступ к распознаванию речи и микрофону на этой странице."
            : "Этот браузер или устройство не поддерживает голосовой ввод (нет ни распознавания речи, ни записи с микрофона).") + " " + VOICE_ALT_HINT);
          return;
        }
        if (!isSecure) {
          flashBtnError(btn, "Голосовой ввод работает только по HTTPS или на localhost. " + VOICE_ALT_HINT);
          return;
        }
        if (activeSession && (activeSession.btn === btn || findLiveMicBtn(activeSession) === btn)) {
          if (btn.classList.contains("is-transcribing")) {
            stopActive();
          } else {
            activeSession.finish();
          }
          return;
        }
        stopActive();

        if (SR && serverAvailable === null && !isRealChromeOrEdge()) {
          probeServerStatus().then(function () {
            if (shouldUseServer()) {
              startServerRecording(btn, inputEl, onTextChange);
            } else {
              startNativeRecognition(btn, inputEl, onTextChange);
            }
          });
          return;
        }
        if (shouldUseServer()) {
          startServerRecording(btn, inputEl, onTextChange);
        } else if (SR) {
          startNativeRecognition(btn, inputEl, onTextChange);
        } else {
          flashBtnError(btn, "Голосовой ввод недоступен: встроенное распознавание браузера не работает, а серверный модуль речи не подключён." + yandexNote() + " " + VOICE_ALT_HINT);
        }
      };
    }

    window.NMVoice = {
      probeServerStatus,
      syncLockAfterRender: syncVoiceLockAfterRender,
      isLocked: function () { return Boolean(voiceLock); },
      renderButtonHtml,
      attach,
      stopActive,
      isSupported,
      isSecure,
      getMode,
      setMode,
      shouldUseServer,
    };
  })();

  // ===== MODALS =====
  function closeModal() {
    const root = document.getElementById("modalRoot");
    if (!root || root.classList.contains("hidden") || root.classList.contains("is-closing")) return;
    root.classList.add("is-closing");
    root.setAttribute("aria-hidden", "true");
    clearTimeout(root._s4sCloseTimer);
    root._s4sCloseTimer = setTimeout(() => {
      if (!root.classList.contains("is-closing")) return;
      root.classList.add("hidden");
      root.classList.remove("is-closing");
      root.innerHTML = "";
    }, 190);
  }

  function openModal({ title, bodyHtml, footHtml = "", wide = false, onMount = null }) {
    const root = document.getElementById("modalRoot");
    clearTimeout(root._s4sCloseTimer);
    root.classList.remove("is-closing");
    root.innerHTML = `
      <div class="modal-box ${wide ? "wide" : ""}" role="dialog" aria-modal="true">
        <div class="modal-head">
          <h3>${esc(title)}</h3>
          <button type="button" class="btn btn-ghost btn-xs" id="modalCloseBtn">✕</button>
        </div>
        <div class="modal-body" data-scroll-key="modal-body">${bodyHtml}</div>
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
    const pStyle = 'style="margin:0 0 10px;color:var(--text-secondary)"';
    const privacyHtml = `
      <p ${pStyle}><b>Какие данные мы храним.</b> При регистрации Site4Sites сохраняет имя, адрес электронной почты и пароль. Пароль хранится в защищённом виде и недоступен для чтения.</p>
      <p ${pStyle}><b>Сессия и браузер.</b> Браузер запоминает вход, тему оформления, аватар и настройки интерфейса.</p>
      <p ${pStyle}><b>Сайты и переписка.</b> Подключённые сайты, сообщения в чате и история правок хранятся в базе данных сервера и используются только для работы сервиса. Мы не продаём и не передаём эти данные третьим лицам.</p>
      <p style="margin:0;color:var(--text-secondary)">Это хакатон-прототип, поэтому данные могут быть удалены при сбросе стенда. Чтобы удалить свои данные раньше, удалите подключённые сайты или обратитесь к команде Site4Sites.</p>
    `;
    const termsHtml = `
      <p ${pStyle}><b>Назначение сервиса.</b> Site4Sites помогает вносить правки на сайты с помощью ИИ. Каждая правка сначала готовится в изолированной песочнице и попадает на сайт только после вашего подтверждения.</p>
      <p ${pStyle}><b>Ответственность пользователя.</b> Подключайте только те сайты и репозитории, на изменение которых у вас есть право. Проверяйте предложенные изменения в предпросмотре перед применением; при необходимости правку можно откатить.</p>
      <p ${pStyle}><b>Ограничения.</b> Сервис работает с готовыми статическими сайтами (HTML/CSS/JS). Запрещено использовать его для противоправных действий, попыток получить доступ к чужим данным или нарушить работу сервера.</p>
      <p style="margin:0;color:var(--text-secondary)">Это хакатон-прототип: сервис предоставляется «как есть», без гарантий бесперебойной работы. Продолжая пользоваться Site4Sites, вы соглашаетесь с этими условиями.</p>
    `;
    openModal({
      title: isPrivacy ? "Политика конфиденциальности" : "Условия использования",
      bodyHtml: isPrivacy ? privacyHtml : termsHtml,
      footHtml: '<button type="button" class="btn btn-blue btn-sm" id="legalOkBtn">Понятно</button>',
      onMount: () => {
        document.getElementById("legalOkBtn").onclick = closeModal;
      },
    });
  }


  function openConnectSiteModal(sourceLabel = "") {
    const demo = isDemoSession();
    const hint = demo
      ? "В общем демо можно подключить публичный Git-репозиторий. Приватные репозитории доступны после входа в личный аккаунт."
      : sourceLabel
      ? `Выбран источник: ${sourceLabel}. Вставьте HTTPS-ссылку на репозиторий готового статического сайта.`
      : "Подключите любой публичный или приватный Git-репозиторий (GitHub, GitVerse, GitLab, Bitbucket и др.) либо оставьте ссылку пустой для шаблона.";
    openModal({
      title: "Подключить сайт",
      bodyHtml: `
        <div class="alert-box info">${esc(hint)}</div>
        <div id="connectRepoError"></div>
        <div class="field">
          <label for="repositoryUrl">HTTPS-ссылка на репозиторий</label>
          <input id="repositoryUrl" class="input" placeholder="https://github.com/owner/repository" autocomplete="off" />
          <small>Можно вставить ссылку на репозиторий или прямо на ветку/папку (<code>.../tree/main/docs</code>).</small>
        </div>
        <div class="field">
          <label for="newSiteName">Название сайта</label>
          <input id="newSiteName" class="input" placeholder="Например: Сайт мастерской (заполнится само из ссылки)" />
        </div>
        <div class="field">
          <label for="newSiteDomain">Домен (необязательно)</label>
          <input id="newSiteDomain" class="input" placeholder="workshop.example" />
        </div>
        <div class="field">
          <label for="repositoryBranch">Ветка (пусто — основная автоматически)</label>
          <input id="repositoryBranch" class="input" placeholder="main" autocomplete="off" />
        </div>
        <div class="field">
          <label for="repositoryPath">Папка сайта внутри репозитория (пусто — автопоиск)</label>
          <input id="repositoryPath" class="input" placeholder="Например: docs, dist, frontend или пусто" autocomplete="off" />
          <small>Если <code>index.html</code> лежит в подпапке (<code>docs</code>, <code>dist</code>, <code>public</code>, <code>frontend</code>), система найдёт её сама.</small>
        </div>
        <div class="field">
          <label style="display:flex;align-items:center;gap:8px;cursor:pointer;font-weight:600">
            <input id="repositoryPrivate" type="checkbox" class="s4s-check" ${demo ? "disabled" : ""} />
            Закрытый (приватный) репозиторий — указать токен доступа
          </label>
          ${demo ? '<small>Демо-аккаунт общий для посетителей, поэтому приватные репозитории здесь недоступны.</small>' : ""}
          <div id="repositoryTokenWrap" class="hidden" style="margin-top:8px">
            <input id="repositoryToken" name="repo_pat_token" type="password" class="input" placeholder="ghp_... или Personal Access Token" autocomplete="new-password" data-lpignore="true" data-1p-ignore="true" spellcheck="false" disabled />
            <small>Токен не сохраняется на сервере. Для публичных репозиториев галочка не нужна.</small>
          </div>
        </div>
        <details class="repo-limits-details">
          <summary>Требования и ограничения песочницы</summary>
          <ul class="repo-limits-list">
            <li>Поддерживаются готовые статические сайты (<code>index.html</code>, HTML/CSS/JS, изображения и шрифты) с любого публичного HTTPS Git-хостинга.</li>
            <li>Проекты со сборкой (React/Vite/Next.js/Vue) и серверные (Django/PHP) не запускаются напрямую — сначала соберите статику (<code>npm run build</code>) и укажите папку <code>dist</code>/<code>build</code>.</li>
            <li>Лимиты: репозиторий до 100 МБ, редактируемые HTML/CSS/JS файлы до 512 КБ, медиафайлы до 5 МБ, без симлинков и Git-подмодулей.</li>
          </ul>
        </details>
      `,
      footHtml: `
        <button type="button" class="btn btn-outline btn-sm" id="cancelConnectSite">Отмена</button>
        <button type="button" class="btn btn-green btn-sm" id="submitConnectSite">Создать рабочую копию</button>
      `,
      onMount: () => {
        const urlInput = document.getElementById("repositoryUrl");
        const nameInput = document.getElementById("newSiteName");
        const pathInput = document.getElementById("repositoryPath");
        const privateCheck = document.getElementById("repositoryPrivate");
        const tokenWrap = document.getElementById("repositoryTokenWrap");
        const tokenInput = document.getElementById("repositoryToken");
        const errorBox = document.getElementById("connectRepoError");
        const submitBtn = document.getElementById("submitConnectSite");
        const cancelBtn = document.getElementById("cancelConnectSite");
        let nameTouched = false;

        privateCheck.addEventListener("change", () => {
          const isPriv = privateCheck.checked;
          tokenWrap.classList.toggle("hidden", !isPriv);
          tokenInput.disabled = !isPriv;
          if (!isPriv) {
            tokenInput.value = "";
          } else {
            tokenInput.focus();
          }
        });

        nameInput.addEventListener("input", () => {
          nameTouched = Boolean(nameInput.value.trim());
        });
        urlInput.addEventListener("input", () => {
          if (nameTouched) return;
          const m = urlInput.value.trim().match(/^https:\/\/[^/]+\/[^/]+\/([A-Za-z0-9_.-]+?)(?:\.git)?(?:\/.*)?$/i);
          if (m && m[1]) {
            nameInput.value = m[1].replace(/[-_]+/g, " ");
          }
        });

        cancelBtn.onclick = closeModal;

        const runConnect = async () => {
          const repository_url = urlInput.value.trim();
          let name = nameInput.value.trim();
          const domain = document.getElementById("newSiteDomain").value.trim();
          const branch = document.getElementById("repositoryBranch").value.trim();
          const site_path = pathInput.value.trim();
          const repository_token = privateCheck.checked ? tokenInput.value.trim() : "";
          errorBox.innerHTML = "";

          if (repository_url && !/^https:\/\/[^/\s]+\/[^/\s]+\/[^/\s]+/i.test(repository_url)) {
            errorBox.textContent = "Укажите полную HTTPS-ссылку на репозиторий.";
            return;
          }
          if (!name && repository_url) {
            const m = repository_url.match(/^https:\/\/[^/]+\/[^/]+\/([A-Za-z0-9_.-]+?)(?:\.git)?(?:\/.*)?$/i);
            if (m && m[1]) {
              name = m[1].replace(/[-_]+/g, " ");
              nameInput.value = name;
            }
          }
          if (!name) {
            errorBox.innerHTML = `<div class="alert-box danger">Укажите название сайта (или вставьте HTTPS-ссылку на репозиторий).</div>`;
            nameInput.focus();
            return;
          }

          submitBtn.disabled = true;
          cancelBtn.disabled = true;
          const prevLabel = submitBtn.textContent;
          submitBtn.textContent = repository_url ? "Загружаю репозиторий..." : "Создаю сайт...";
          try {
            const site = await api("/api/sites", {
              method: "POST",
              body: JSON.stringify({ name, domain, repository_url, branch, site_path, repository_token }),
            });
            closeModal();
            state.onboarded = true;
            localStorage.setItem(STORAGE_ONBOARDED, "1"); syncUserSettingsToDb({ onboarded: true });
            state.previewFile = "index.html";
            await loadServerState(site.id);
            navigateTo("workspace");
            const detected = site.repository && site.repository.auto_detected_path && site.repository.site_path;
            toast(
              detected
                ? `Сайт подключён в песочницу (автоматически выбрана папка «${site.repository.site_path}»)`
                : "Сайт подключён в песочницу",
              "success"
            );
          } catch (err) {
            errorBox.innerHTML = renderRepoErrorBox(err);
            errorBox.querySelectorAll("[data-pick-repo-path]").forEach((btn) => {
              btn.onclick = () => {
                pathInput.value = btn.getAttribute("data-pick-repo-path") || "";
                runConnect();
              };
            });
            errorBox.scrollIntoView({ behavior: "smooth", block: "nearest" });
          } finally {
            if (document.body.contains(submitBtn)) {
              submitBtn.disabled = false;
              cancelBtn.disabled = false;
              submitBtn.textContent = prevLabel;
            }
          }
        };

        submitBtn.onclick = runConnect;
      },
    });
  }

  function openRepositoryPublish(site) {
    if (!site || !site.repository) return;
    const repo = site.repository;
    const activeBranch = (state.versionTree && state.versionTree.current_branch) || repo.branch;
    const isForkBranch = Boolean(activeBranch && activeBranch !== repo.branch);
    const forkNoticeHtml = isForkBranch
      ? `<div class="alert-box warn" style="margin-bottom:10px;font-size:12.5px">
          Сейчас открыта ветка-форк <b>${esc(activeBranch)}</b> (основная подключённая ветка — <b>${esc(repo.branch)}</b>).
          <label style="display:flex;align-items:flex-start;gap:8px;margin-top:8px;cursor:pointer;font-weight:500">
            <input type="checkbox" id="publishForkBranch" checked style="margin-top:2px" />
            <span>Отправить ветку <b>${esc(activeBranch)}</b> как отдельную ветку в репозиторий (без перезаписи <b>${esc(repo.branch)}</b>)</span>
          </label>
        </div>`
      : "";
    openModal({
      title: "Отправить изменения в репозиторий",
      bodyHtml: `
        <div id="publishRepoError"></div>
        <p>Сайт: <b>${esc(site.name)}</b></p>
        <p>Репозиторий: <b>${esc(repo.url)}</b><br>Подключённая ветка: <b>${esc(repo.branch)}</b><br>Текущая ветка: <b id="publishTargetBranch">${esc(activeBranch)}</b></p>
        ${forkNoticeHtml}
        <p id="publishBranchHint">${isForkBranch
          ? `Будут отправлены коммиты из текущей ветки <b>${esc(activeBranch)}</b> в одноимённую ветку репозитория без принудительной перезаписи.`
          : "Будут отправлены принятые и сохранённые в этой ветке изменения. Если ветка в репозитории изменилась, отправка остановится."}</p>
        <div class="field"><label for="publishToken">Токен с правом записи</label>
          <input type="password" id="publishToken" name="publish_pat_token" class="input" autocomplete="new-password" data-lpignore="true" data-1p-ignore="true" spellcheck="false" />
          <small>Токен используется только для этой операции и не сохраняется.</small>
        </div>`,
      footHtml: `<button type="button" class="btn btn-outline btn-sm" id="cancelPublish">Отмена</button>
        <button type="button" class="btn btn-green btn-sm" id="confirmPublish">Отправить изменения</button>`,
      onMount: () => {
        const errorBox = document.getElementById("publishRepoError");
        const submitBtn = document.getElementById("confirmPublish");
        const cancelBtn = document.getElementById("cancelPublish");
        const forkCheckbox = document.getElementById("publishForkBranch");
        const branchHint = document.getElementById("publishBranchHint");
        if (forkCheckbox && branchHint) {
          forkCheckbox.onchange = () => {
            branchHint.innerHTML = forkCheckbox.checked
              ? `Будут отправлены коммиты из текущей ветки <b>${esc(activeBranch)}</b> в одноимённую ветку репозитория без принудительной перезаписи.`
              : `Чтобы отправить изменения в основную ветку <b>${esc(repo.branch)}</b>, переключитесь на неё или влейте форк в окне «Версии».`;
          };
        }
        cancelBtn.onclick = closeModal;
        submitBtn.onclick = async () => {
          const token = document.getElementById("publishToken").value;
          const publishCurrentBranch = Boolean(forkCheckbox && forkCheckbox.checked);
          errorBox.innerHTML = "";
          if (!token) {
            errorBox.innerHTML = `<div class="alert-box danger">Укажите Personal Access Token с правом записи в репозиторий.</div>`;
            return;
          }
          submitBtn.disabled = true;
          cancelBtn.disabled = true;
          const prevLabel = submitBtn.textContent;
          submitBtn.textContent = "Отправляю...";
          try {
            const result = await api(`/api/sites/${site.id}/publish`, {
              method: "POST",
              body: JSON.stringify({
                repository_token: token,
                publish_current_branch: publishCurrentBranch,
              }),
            });
            closeModal();
            const pushedBranch = result.branch || (publishCurrentBranch ? activeBranch : repo.branch);
            toast(
              result.already_published
                ? `Эта версия уже находится в ветке «${pushedBranch}».`
                : `Изменения отправлены в ветку «${pushedBranch}».`,
              "success"
            );
            await reloadSiteIfActive(site.id);
            render();
          } catch (err) {
            errorBox.innerHTML = renderRepoErrorBox(err);
          } finally {
            if (document.body.contains(submitBtn)) {
              submitBtn.disabled = false;
              cancelBtn.disabled = false;
              submitBtn.textContent = prevLabel;
            }
          }
        };
      },
    });
  }

  function openRepositorySync(site) {
    if (!site || !site.repository) return;
    const repo = site.repository;
    openModal({
      title: "Обновить сайт из репозитория",
      bodyHtml: `
        <div id="syncRepoError"></div>
        <p>Если в конструкторе есть черновик, проверьте его после обновления. Положение изменённых блоков может поменяться.</p>
        <p>Сайт: <b>${esc(site.name)}</b></p>
        <p>Репозиторий: <b>${esc(repo.url)}</b><br>Ветка: <b>${esc(repo.branch)}</b></p>
        <p>Новые коммиты будут загружены, если локальная копия не содержит неопубликованных правок. При расхождении работа остановится.</p>
        <div class="field">
          <label style="display:flex;align-items:center;gap:8px;cursor:pointer;font-weight:600">
            <input id="syncPrivate" type="checkbox" class="s4s-check" />
            Закрытый репозиторий — указать токен доступа
          </label>
          <div id="syncTokenWrap" class="hidden" style="margin-top:8px">
            <input type="password" id="syncToken" name="sync_pat_token" class="input" autocomplete="new-password" data-lpignore="true" data-1p-ignore="true" spellcheck="false" disabled />
            <small>Для открытого репозитория галочка не нужна. Токен не сохраняется.</small>
          </div>
        </div>`,
      footHtml: `<button type="button" class="btn btn-outline btn-sm" id="cancelSync">Отмена</button>
        <button type="button" class="btn btn-green btn-sm" id="confirmSync">Обновить сайт</button>`,
      onMount: () => {
        const errorBox = document.getElementById("syncRepoError");
        const submitBtn = document.getElementById("confirmSync");
        const cancelBtn = document.getElementById("cancelSync");
        const syncPrivate = document.getElementById("syncPrivate");
        const syncTokenWrap = document.getElementById("syncTokenWrap");
        const syncToken = document.getElementById("syncToken");
        syncPrivate.addEventListener("change", () => {
          const isPriv = syncPrivate.checked;
          syncTokenWrap.classList.toggle("hidden", !isPriv);
          syncToken.disabled = !isPriv;
          if (!isPriv) syncToken.value = "";
          else syncToken.focus();
        });
        cancelBtn.onclick = closeModal;
        submitBtn.onclick = async () => {
          const token = syncPrivate.checked ? syncToken.value.trim() : "";
          errorBox.innerHTML = "";
          submitBtn.disabled = true;
          cancelBtn.disabled = true;
          const prevLabel = submitBtn.textContent;
          submitBtn.textContent = "Обновляю...";
          try {
            const result = await api(`/api/sites/${site.id}/sync`, {
              method: "POST", body: JSON.stringify({ repository_token: token }),
            });
            closeModal();
            await reloadSiteIfActive(site.id);
            render();
            toast(result.already_current ? "Рабочая копия уже актуальна." : "Рабочая копия обновлена из репозитория.", "success");
          } catch (err) {
            errorBox.innerHTML = renderRepoErrorBox(err);
          } finally {
            if (document.body.contains(submitBtn)) {
              submitBtn.disabled = false;
              cancelBtn.disabled = false;
              submitBtn.textContent = prevLabel;
            }
          }
        };
      },
    });
  }

  function openApiModal() {
    const modelName = state.defaultModel || "qwen3:4b";
    return openModal({
      title: "Модель ИИ",
      bodyHtml: `<div class="alert-box info">Активная модель: <b>${esc(modelName)}</b> через Ollama.</div>`,
    });
  }

  async function refreshSingleTask(taskId) {
    return rememberTask(await api("/api/tasks/" + encodeURIComponent(taskId)));
  }

  function rememberTask(fresh) {
    // Задача другого сайта не должна попадать в список открытого сайта (утечка правок между сайтами).
    if (fresh && fresh.site_id != null && state.activeSiteId != null && Number(fresh.site_id) !== Number(state.activeSiteId)) {
      observeAgentNotice(fresh);
      return fresh;
    }
    const idx = state.tasks.findIndex((t) => t.id === fresh.id);
    if (idx >= 0) {
      state.tasks[idx] = fresh;
    } else {
      state.tasks.push(fresh);
    }
    observeAgentNotice(fresh);
    return fresh;
  }

  function buildClientReportTextFallback(rep, items) {
    const lines = [`Отчёт для заказчика — сайт «${rep.site_name || ""}»`, ""];
    if (!items.length) lines.push("Пока нет принятых задач для отчёта заказчику.");
    items.forEach((it, i) => {
      let head = `${i + 1}. ${it.title || "Обновление сайта"}${it.code ? ` (${it.code})` : ""}`;
      if (it.accepted_at_label) head += ` — принято ${it.accepted_at_label}`;
      lines.push(head);
      lines.push(`   Что просили: ${it.what_requested || "—"}`);
      let done = it.what_done || "Правка выполнена и применена к сайту.";
      if (Array.isArray(it.changed_files) && it.changed_files.length) done += ` (файлы: ${it.changed_files.join(", ")})`;
      lines.push(`   Что сделано: ${done}`);
      lines.push("   Как проверить:");
      (Array.isArray(it.how_to_verify) && it.how_to_verify.length ? it.how_to_verify : ["Проверьте визуально, что изменение отображается на сайте."]).forEach((h) => lines.push(`     • ${h}`));
      lines.push("");
    });
    return lines.join("\n").trim() + "\n";
  }

  function renderClientReportCards(items) {
    if (!items.length) {
      return `<div class="report-empty"><div class="report-empty-title">Пока нет принятых задач для отчёта заказчику.</div><div class="report-empty-sub">Здесь появятся принятые правки: что просили, что сделано и как это проверить.</div></div>`;
    }
    return `<div class="client-report-list">${items
      .map((it, i) => {
        const verify = Array.isArray(it.how_to_verify) ? it.how_to_verify : [];
        const files = Array.isArray(it.changed_files) ? it.changed_files : [];
        return `<details class="client-report-card audit-card-details client-report-details">
          <summary class="client-report-head">
            <span class="client-report-title">${i + 1}. ${esc(it.title || "Обновление сайта")}</span>
            <span class="client-report-badges">
              ${it.accepted_at_label ? `<span class="client-report-date">Принято ${esc(it.accepted_at_label)}</span>` : ""}
            </span>
          </summary>
          <div class="client-report-body">
          <div class="client-report-section">
            <div class="client-report-label">Что просили</div>
            <div class="client-report-text">${esc(it.what_requested || "—")}</div>
          </div>
          <div class="client-report-section">
            <div class="client-report-label">Что сделано</div>
            <div class="client-report-text">${esc(it.what_done || "Правка выполнена и применена к сайту.")}</div>

          </div>
          <div class="client-report-section">
            <div class="client-report-label">Как проверить</div>
            <ul class="client-report-checks">${(verify.length ? verify : ["Проверьте визуально, что изменение отображается на сайте."]).map((h) => `<li>${esc(h)}</li>`).join("")}</ul>
          </div>
          </div>
        </details>`;
      })
      .join("")}</div>`;
  }

  async function openReportModal(initialTab = "stats") {
    const site = getActiveSite();
    const sid = site ? site.id : 1;
    let rep = { markdown: "Нет данных", accepted_count: 0 };
    try {
      rep = await api("/api/report?site_id=" + encodeURIComponent(sid));
    } catch (e) {
      toast(e.message, "error");
      return;
    }
    if (rep.stats) state.stats = rep.stats;
    const s = rep.stats || state.stats || {};
    const clientItems = Array.isArray(rep.client_report) ? rep.client_report : [];
    const clientText = rep.client_report_text || buildClientReportTextFallback(rep, clientItems);
    const reasons = Array.isArray(s.top_rejection_reasons) ? s.top_rejection_reasons : [];
    const firstTry = s.accepted_first_try_count ?? s.accepted_first_try ?? 0;
    const firstTryPct = s.accepted_first_try_percent ?? (s.accepted_count ? Math.round((1000 * firstTry) / s.accepted_count) / 10 : 0);
    const avgAll = s.avg_attempts_all ?? s.avg_attempts ?? 0;
    const stoppedClar = s.stopped_on_clarification_count ?? 0;
    const maxReason = reasons.reduce((m, r) => Math.max(m, Number(r.count) || 0), 0) || 1;

    const statsHtml = `
      <div class="stats-grid stats-grid-panel">
        <div class="stat-box stat-box-accent"><div class="stat-val">${esc(firstTry)}<span class="stat-val-sub"> / ${esc(s.accepted_count ?? 0)}</span></div><div class="stat-lbl">Принято с первой попытки</div><div class="stat-note">${esc(firstTryPct)}% принятых задач</div></div>
        <div class="stat-box stat-box-accent"><div class="stat-val">${esc(avgAll)}</div><div class="stat-lbl">Среднее число попыток</div><div class="stat-note">по задачам, где агент запускался (${esc(s.tasks_with_attempts ?? 0)})</div></div>
        <div class="stat-box stat-box-accent"><div class="stat-val">${esc(stoppedClar)}</div><div class="stat-lbl">Остановилось на уточнениях</div><div class="stat-note">ждут ответа на вопросы агента</div></div>
        <div class="stat-box"><div class="stat-val">${esc(s.accepted_count ?? 0)}</div><div class="stat-lbl">Принято правок</div></div>
        <div class="stat-box"><div class="stat-val">${esc(s.rolled_back_count ?? 0)}</div><div class="stat-lbl">Откачено</div></div>
        <div class="stat-box"><div class="stat-val">${esc(s.declined_count ?? 0)}</div><div class="stat-lbl">Отклонено задач</div></div>
      </div>
      <div class="stats-reasons">
        <div class="stats-reasons-title">Частые причины отклонения</div>
        ${
          reasons.length
            ? `<ol class="stats-reasons-list">${reasons
                .map((r) => {
                  const kinds = Array.isArray(r.kinds) ? r.kinds : [];
                  const kindLbl = kinds.includes("declined_task") ? (kinds.includes("rejected_attempt") ? "отклонение правки и отказ" : "отказ по задаче") : "отклонение правки";
                  return `<li class="stats-reason-row">
                    <div class="stats-reason-text">${esc(r.reason)}<span class="stats-reason-kind">${kindLbl}</span></div>
                    <div class="stats-reason-bar"><span style="width:${Math.max(6, Math.round((100 * (Number(r.count) || 0)) / maxReason))}%"></span></div>
                    <div class="stats-reason-count">${esc(r.count)}</div>
                  </li>`;
                })
                .join("")}</ol>`
            : `<div class="stats-reasons-empty">Пока нет отклонённых правок и отказов — причин отклонения нет.</div>`
        }
      </div>`;

    const clientHtml = `
      ${clientItems.length ? '<div class="client-report-toolbar"><button type="button" class="btn btn-outline btn-xs" id="clientReportToggleAll">Развернуть все</button></div>' : ""}
      <div class="client-report-intro">Короткая сводка по принятым задачам${rep.site_name ? ` сайта «${esc(rep.site_name)}»` : ""}: что просили, что сделано и как проверить. Принятых задач: <b>${clientItems.length}</b>.</div>
      ${renderClientReportCards(clientItems)}
      <textarea id="clientReportText" style="display:none" readonly>${esc(clientText)}</textarea>`;

    openModal({
      title: "Панель статистики",
      wide: true,
      bodyHtml: `
        <div class="report-tabs" role="tablist">
          <button type="button" class="report-tab" role="tab" data-report-tab="stats">Панель статистики</button>
          <button type="button" class="report-tab" role="tab" data-report-tab="client">Отчёт${clientItems.length ? ` <span class="report-tab-count">${clientItems.length}</span>` : ""}</button>
        </div>
        <div class="report-tab-pane" data-report-pane="stats">${statsHtml}</div>
        <div class="report-tab-pane" data-report-pane="client">${clientHtml}</div>
      `,
      footHtml: `
        <button type="button" class="btn btn-outline btn-sm" id="downloadClientReportPdfBtn">Скачать PDF</button>
        <button type="button" class="btn btn-outline btn-sm" id="copyClientReportBtn">Скопировать сводку</button>
        <button type="button" class="btn btn-blue btn-sm" id="closeReportBtn">Закрыть</button>
      `,
      onMount: () => {
        const closeBtn = document.getElementById("closeReportBtn");
        const modalRoot = closeBtn.closest(".modal-box") || document;
        const titleEl = modalRoot.querySelector(".modal-head h3");
        const copyBtn = document.getElementById("copyClientReportBtn");
        const pdfBtn = document.getElementById("downloadClientReportPdfBtn");
        const applyTab = (tab) => {
          modalRoot.querySelectorAll("[data-report-tab]").forEach((b) => {
            const on = b.getAttribute("data-report-tab") === tab;
            b.classList.toggle("active", on);
            b.setAttribute("aria-selected", on ? "true" : "false");
          });
          modalRoot.querySelectorAll("[data-report-pane]").forEach((p) => {
            p.style.display = p.getAttribute("data-report-pane") === tab ? "" : "none";
          });
          if (titleEl) titleEl.textContent = tab === "client" ? "Отчёт" : "Панель статистики";
          copyBtn.style.display = tab === "client" ? "" : "none";
          if (pdfBtn) pdfBtn.style.display = tab === "client" ? "" : "none";
        };
        modalRoot.querySelectorAll("[data-report-tab]").forEach((b) => {
          b.onclick = () => applyTab(b.getAttribute("data-report-tab"));
        });
        applyTab(initialTab === "client" ? "client" : "stats");
        const toggleAll = document.getElementById("clientReportToggleAll");
        if (toggleAll) {
          toggleAll.onclick = () => {
            const cards = Array.from(modalRoot.querySelectorAll("details.client-report-details"));
            const expand = cards.some((d) => !d.open);
            cards.forEach((d) => { d.open = expand; });
            toggleAll.textContent = expand ? "Свернуть все" : "Развернуть все";
          };
        }
        closeBtn.onclick = closeModal;
        if (pdfBtn) {
          pdfBtn.onclick = async () => {
            if (!window.Site4SiteReportPdf) {
              toast("Модуль PDF не загрузился. Обновите страницу и попробуйте ещё раз.", "error");
              return;
            }
            const label = pdfBtn.textContent;
            pdfBtn.disabled = true;
            pdfBtn.textContent = "Готовим PDF...";
            try {
              const res = await window.Site4SiteReportPdf.downloadReportPdf({
                siteName: rep.site_name || (site && site.name) || "",
                items: clientItems,
              });
              toast(`PDF-отчёт скачан: ${res.filename}`, "success");
            } catch (e) {
              toast("Не удалось сформировать PDF-отчёт", "error");
            } finally {
              pdfBtn.disabled = false;
              pdfBtn.textContent = label;
            }
          };
        }
        copyBtn.onclick = async () => {
          const txt = document.getElementById("clientReportText").value;
          const ok = await copyTextReliable(txt);
          if (ok) {
            copyBtn.textContent = "Скопировано";
            copyBtn.classList.add("is-copied");
            toast("Сводка для заказчика скопирована", "success");
            setTimeout(() => {
              copyBtn.textContent = "Скопировать сводку";
              copyBtn.classList.remove("is-copied");
            }, 1800);
          } else {
            toast("Не удалось скопировать сводку автоматически. Выделите текст и скопируйте его вручную.", "error");
          }
        };
      },
    });
  }

  const AUDIT_EVENT_LABELS = {
    message_received: "Получено сообщение",
    task_created: "Создана задача",
    task_declined: "Задача отклонена",
    task_confirmed: "Карточка подтверждена",
    card_updated: "Карточка обновлена",
    clarified: "Агент задал вопросы",
    question_answered: "Ответ на уточнение",
    site_renamed: "Сайт переименован",
    agent_started: "Запущен агент",
    attempt_ready: "Попытка готова",
    attempt_accepted: "Правка принята",
    attempt_rejected: "Правка отклонена",
    task_rolled_back: "Правка откачена",
    constructor_generate: "Конструктор: собрана страница",
    constructor_hint_applied: "Конструктор: применена подсказка",
    constructor_ask: "Конструктор: вопрос ИИ",
    constructor_task_sent: "Конструктор: отправлено как задачу",
    version_fork: "Версии: создан форк",
    version_checkout: "Версии: переключение ветки",
    version_merge: "Версии: слияние форка в main",
    version_restore: "Версии: восстановлена версия",
    demo_reset: "Сброс демо-данных",
    site_created: "Подключён новый сайт",
    agent_error: "Ошибка агента",
    task_deleted: "Задача удалена",
    agent_failed: "Агент: ошибка выполнения",
    agent_stopped: "Агент остановлен",
    agent_interrupted: "Работа агента прервана",
    constructor_chat_edit: "Конструктор: правка через чат",
    constructor_chat_question: "Конструктор: вопрос в чате",
    repository_synced: "Обновлено из Git",
    repository_published: "Выгружено в Git",
    site_settings_updated: "Настройки сайта изменены",
    demo_site_reset: "Сброс демо-сайта",
  };

  function auditEventLabel(code) {
    return AUDIT_EVENT_LABELS[code] || code || "Событие";
  }

  function formatAuditTime(isoStr) {
    if (!isoStr) return "";
    const d = new Date(isoStr);
    if (Number.isNaN(d.getTime())) return String(isoStr);
    const dd = String(d.getDate()).padStart(2, "0");
    const mm = String(d.getMonth() + 1).padStart(2, "0");
    const yyyy = d.getFullYear();
    const hh = String(d.getHours()).padStart(2, "0");
    const mi = String(d.getMinutes()).padStart(2, "0");
    return dd + "." + mm + "." + yyyy + " " + hh + ":" + mi;
  }

  function renderCardSnapshotHtml(snap) {
    if (!snap) return "";
    const checks = Array.isArray(snap.acceptance_checks) ? snap.acceptance_checks.filter((x) => String(x || "").trim()) : [];
    const openQs = Array.isArray(snap.open_questions)
      ? snap.open_questions.filter((x) => String(x || "").trim())
      : (Array.isArray(snap.unresolved_critical_questions) ? snap.unresolved_critical_questions.filter((x) => String(x || "").trim()) : []);
    return `
      <div class="audit-card-body">
        <div><b>Название:</b> ${esc(snap.title || "Не указано")}</div>
        <div><b>Страница:</b> ${esc(snap.page || "Не указана")}</div>
        <div><b>Что изменить:</b> ${esc(snap.change || "Не указано")}</div>
        <div><b>Ожидаемый результат:</b> ${esc(snap.expected_result || "Не указан")}</div>
        <div>
          <b>Критерии приёмки (${checks.length}):</b>
          ${checks.length ? `<ul>${checks.map((c) => `<li>${esc(c)}</li>`).join("")}</ul>` : ' <span style="color:var(--text-muted)">нет</span>'}
        </div>
        <div>
          <b>Открытые вопросы (${openQs.length}):</b>
          ${openQs.length ? `<ul>${openQs.map((q) => `<li>${esc(q)}</li>`).join("")}</ul>` : ' <span style="color:var(--text-muted)">нет</span>'}
        </div>
      </div>
    `;
  }

  // Старые записи журнала хранят автора как «Ник (почта)»: показываем только никнейм, без почты.
  const AUDIT_PAREN_EMAIL_RE = /\s*[<(]\s*[^\s<>()@]+@[^\s<>()@]+\.[^\s<>()@]+\s*[>)]/g;
  const AUDIT_BARE_EMAIL_RE = /(^|[\s(<:,])([^\s<>()@,]+)@[^\s<>()@,]+\.[^\s<>()@,]+/g;

  function formatAuditActor(raw) {
    let s = String(raw == null ? "" : raw);
    s = s.replace(AUDIT_PAREN_EMAIL_RE, "");
    s = s.replace(AUDIT_BARE_EMAIL_RE, "$1$2");
    s = s.replace(/\s{2,}/g, " ").trim();
    return s;
  }

  function formatAuditMessage(raw) {
    let s = String(raw == null ? "" : raw);
    s = s.replace(AUDIT_PAREN_EMAIL_RE, "");
    s = s.replace(/[ 	]{2,}/g, " ");
    return s;
  }

  function auditTimeValue(l) {
    const t = Date.parse(String((l && l.created_at) || ""));
    return Number.isNaN(t) ? null : t;
  }

  // Сквозная нумерация: самое старое событие получает №1, самое новое — №N.
  // Порядок определяем по времени (и id при совпадении), независимо от того,
  // в каком порядке сервер отдал записи.
  function numberAuditLogs(logs) {
    const arr = (Array.isArray(logs) ? logs : []).map((l, i) => ({ l, i }));
    const asc = arr.slice().sort((a, b) => {
      const ta = auditTimeValue(a.l);
      const tb = auditTimeValue(b.l);
      if (ta !== null && tb !== null && ta !== tb) return ta - tb;
      const ia = Number(a.l && a.l.id);
      const ib = Number(b.l && b.l.id);
      if (Number.isFinite(ia) && Number.isFinite(ib) && ia !== ib) return ia - ib;
      if (ta !== null && tb !== null) return 0;
      return a.i - b.i;
    });
    const seqByIndex = new Map();
    asc.forEach((e, idx) => seqByIndex.set(e.i, idx + 1));
    // Показываем новые сверху: №N … №1.
    return asc.slice().reverse().map((e) => ({ log: e.l, seq: seqByIndex.get(e.i) }));
  }

  function auditTaskCode(l, fallbackTask) {
    const direct = (l && (l.task_code || l.source_message_id)) || "";
    if (direct) return String(direct);
    if (l && l.task_id && Array.isArray(state.tasks)) {
      const t = state.tasks.find((x) => Number(x.id) === Number(l.task_id));
      if (t && t.source_message_id) return String(t.source_message_id);
    }
    if (fallbackTask && fallbackTask.source_message_id) return String(fallbackTask.source_message_id);
    return "";
  }

  // Diff в классическом виде git: удалённые строки красные, добавленные — зелёные.
  function autosizeQuestionInput(el) {
    if (!el) return;
    el.style.height = "auto";
    const maxH = 220;
    const next = Math.min(Math.max(el.scrollHeight, 32), maxH);
    el.style.height = next + "px";
    el.style.overflowY = el.scrollHeight > maxH ? "auto" : "hidden";
  }

  function renderDiffHtml(diff) {
    const text = String(diff || "");
    if (!text.trim()) return '<pre class="diff-pre">Нет текстового diff</pre>';
    const lines = text.replace(/\r\n/g, "\n").split("\n");
    if (lines.length > 1 && lines[lines.length - 1] === "") lines.pop();
    const html = lines.map((line) => {
      let cls = "diff-line";
      if (/^(\+\+\+|---)(\s|$)/.test(line)) cls += " diff-file";
      else if (line.startsWith("@@")) cls += " diff-hunk";
      else if (line.startsWith("+")) cls += " diff-add";
      else if (line.startsWith("-")) cls += " diff-del";
      return `<span class="${cls}">${esc(line) || " "}</span>`;
    }).join("");
    return `<pre class="diff-pre diff-colored">${html}</pre>`;
  }

  function renderAuditRows(logs, showTaskTitle, fallbackTask = null) {
    if (!logs || !logs.length) {
      return '<div class="audit-list" id="auditList"><div style="color:var(--text-muted)">Пока нет записей в журнале.</div></div>';
    }
    const cardEventTypes = new Set(["card_updated", "task_confirmed", "clarified"]);
    const rows = numberAuditLogs(logs).map(({ log: l, seq }) => {
      const snap = (l.details && l.details.card_snapshot)
        ? l.details.card_snapshot
        : (cardEventTypes.has(l.event_type) && fallbackTask && fallbackTask.title ? fallbackTask : null);
      const label = auditEventLabel(l.event_type);
      const actor = formatAuditActor(l.actor) || "Система";
      const message = formatAuditMessage(l.message || "").trim();
      const taskTitle = showTaskTitle && l.task_title ? String(l.task_title) : "";
      const taskCode = auditTaskCode(l, fallbackTask);
      const time = formatAuditTime(l.created_at);
      const titleText = label + (taskTitle ? " · " + taskTitle : "");
      const searchText = [
        "#" + seq, String(seq), "№" + seq,
        taskCode, taskCode ? "#" + taskCode : "",
        label, taskTitle, actor, message,
        fallbackTask && !showTaskTitle ? (fallbackTask.title || "") : "",
      ].join(" ").toLowerCase();
      const hasDetails = Boolean(message || snap);
      return `
      <div class="audit-item audit-item-compact" data-audit-seq="${seq}" data-audit-search="${esc(searchText)}">
        <div class="audit-line">
          <span class="audit-num" title="Запись №${seq}">#${seq}</span>
          <span class="audit-title" title="${esc(titleText)}">
            <b>${esc(label)}</b>${taskTitle ? `<span class="audit-task-sep">·</span><span class="audit-task-name">${esc(taskTitle)}</span>` : ""}
          </span>
          <span class="audit-meta"><span class="audit-actor">${esc(actor)}</span><span class="audit-time">${esc(time)}</span></span>
        </div>
        ${hasDetails ? `
          <details class="audit-card-details audit-more">
            <summary>Подробнее</summary>
            ${message ? `<div class="audit-msg">${esc(message)}</div>` : ""}
            ${snap ? `<div class="audit-card-wrap">${renderCardSnapshotHtml(snap)}</div>` : ""}
          </details>
        ` : ""}
      </div>
    `;
    }).join("");
    return '<div class="audit-list" id="auditList">' + rows + '</div><div class="audit-search-empty" id="auditSearchEmpty" hidden></div>';
  }

  function renderAuditSearchBar(total) {
    return `
      <div class="audit-search-bar" id="auditSearchBar">
        <div class="audit-search-field">
          <input type="search" id="auditSearchInput" class="audit-search-input" autocomplete="off" spellcheck="false"
                 placeholder="Поиск по № или названию" aria-label="Поиск по журналу">
          <button type="button" class="audit-search-clear" id="auditSearchClear" aria-label="Очистить поиск" title="Очистить" hidden>×</button>
        </div>
        <button type="button" class="btn btn-outline btn-xs audit-sort-btn" id="auditSortBtn"
                data-audit-sort="desc" aria-label="Порядок записей журнала" title="Переключить порядок: сначала новые / сначала старые">Сначала новые ↓</button>
        <span class="audit-search-count" id="auditSearchCount">Показано ${total} из ${total}</span>
      </div>
    `;
  }

  function bindAuditSort() {
    const btn = document.getElementById("auditSortBtn");
    const list = document.getElementById("auditList");
    if (!btn || !list) return;
    const applySort = (dir) => {
      const items = Array.from(list.querySelectorAll(".audit-item[data-audit-seq]"));
      // Сквозная нумерация не меняется: #1 — самое старое событие, #N — самое новое.
      items.sort((a, b) => {
        const sa = Number(a.getAttribute("data-audit-seq")) || 0;
        const sb = Number(b.getAttribute("data-audit-seq")) || 0;
        return dir === "asc" ? sa - sb : sb - sa;
      });
      items.forEach((el) => list.appendChild(el));
      const emptyEl = document.getElementById("auditSearchEmpty");
      if (emptyEl) list.appendChild(emptyEl);
      btn.setAttribute("data-audit-sort", dir);
      btn.textContent = dir === "asc" ? "Сначала старые ↑" : "Сначала новые ↓";
    };
    btn.onclick = () => {
      applySort(btn.getAttribute("data-audit-sort") === "asc" ? "desc" : "asc");
    };
    applySort("desc");
  }

  // В тексте записи журнала есть ссылка на правку вида «#30», «№30», «Task #30»,
  // номер которой начинается с введённых цифр.
  function auditTextHasTaskNumberPrefix(hay, digits) {
    const re = /(?:#|№|\bno\.?\s*)(\d+)/g;
    let m;
    while ((m = re.exec(String(hay || ""))) !== null) {
      if (m[1].startsWith(digits)) return true;
    }
    return false;
  }

  function normalizeAuditQuery(q) {
    return String(q || "").toLowerCase().replace(/ё/g, "е").replace(/\s+/g, " ").trim();
  }

  function bindAuditSearch() {
    const input = document.getElementById("auditSearchInput");
    const list = document.getElementById("auditList");
    if (!input || !list) return;
    const clearBtn = document.getElementById("auditSearchClear");
    const countEl = document.getElementById("auditSearchCount");
    const emptyEl = document.getElementById("auditSearchEmpty");
    const items = Array.from(list.querySelectorAll(".audit-item[data-audit-search]"));
    const total = items.length;
    const apply = () => {
      const raw = input.value;
      const q = normalizeAuditQuery(raw);
      const tokens = q ? q.split(" ").filter(Boolean) : [];
      // «#12» и «12» ищем как номер записи; «C5» — как код задачи.
      // «3», «#3», «№3» — записи, чей сквозной номер начинается с этих цифр: #3, #30, #31…,
      // а также записи, где номер правки в тексте начинается с них («правка #30», «[Task #31]»).
      const hashNumMatch = q.match(/^[#№]?(\d+)$/);
      let shown = 0;
      items.forEach((el) => {
        const hay = normalizeAuditQuery(el.getAttribute("data-audit-search") || "");
        let ok = true;
        if (tokens.length) {
          if (hashNumMatch) {
            const digits = String(Number(hashNumMatch[1]));
            const seq = String(el.getAttribute("data-audit-seq") || "");
            ok = seq.startsWith(digits) || auditTextHasTaskNumberPrefix(hay, digits);
          } else {
            ok = tokens.every((t) => hay.includes(t.replace(/^#/, "")) || hay.includes(t));
          }
        }
        el.hidden = !ok;
        if (ok) shown += 1;
      });
      if (countEl) countEl.textContent = "Показано " + shown + " из " + total;
      if (clearBtn) clearBtn.hidden = !raw;
      if (emptyEl) {
        emptyEl.hidden = !(total > 0 && shown === 0);
        emptyEl.textContent = "Ничего не найдено по запросу «" + raw.trim() + "»";
      }
    };
    input.oninput = apply;
    input.onkeydown = (e) => {
      if (e.key === "Escape" && input.value) {
        e.stopPropagation();
        input.value = "";
        apply();
      }
    };
    if (clearBtn) {
      clearBtn.onclick = () => {
        input.value = "";
        apply();
        input.focus();
      };
    }
    apply();
  }

  async function openAuditModal(task, forceSiteWide = false) {
    const site = getActiveSite();
    const showWholeSite = forceSiteWide || !task;

    if (showWholeSite) {
      const sid = site ? site.id : 1;
      openModal({
        title: "Журнал событий сайта" + (site ? ": " + site.name : ""),
        wide: true,
        bodyHtml: '<div style="color:var(--text-muted)">Загружаю журнал...</div>',
        footHtml: '<button type="button" class="btn btn-blue btn-sm" id="closeAuditBtn">Закрыть</button>',
        onMount: () => {
          document.getElementById("closeAuditBtn").onclick = closeModal;
        },
      });
      try {
        const res = await api("/api/audit?site_id=" + encodeURIComponent(sid));
        const items = Array.isArray(res.items) ? res.items : [];
        const body = document.querySelector("#modalRoot .modal-body");
        if (body) {
          body.innerHTML = (items.length ? renderAuditSearchBar(items.length) : "") + renderAuditRows(items, true);
          bindAuditSearch();
          bindAuditSort();
        }
      } catch (e) {
        const body = document.querySelector("#modalRoot .modal-body");
        if (body) body.innerHTML = '<div class="alert-box danger">Не удалось загрузить журнал: ' + esc(e.message) + '</div>';
      }
      return;
    }

    const logs = Array.isArray(task.audit_log) ? task.audit_log.slice() : [];
    const summaryHtml = `
      <details class="audit-card-details audit-summary-details">
        <summary>Исходное сообщение и текущая карточка</summary>
        <div class="audit-summary-box">
          <div class="audit-summary-meta">
            <b>Исходное сообщение</b>
            <span>${esc(formatAuditTime(task.created_at))}</span>
          </div>
          <div>${formatSourceMessageHtml(task.source_message || "")}</div>
          <details class="audit-card-details">
            <summary>Текущая карточка задачи</summary>
            ${renderCardSnapshotHtml(task)}
          </details>
        </div>
      </details>
    `;
    openModal({
      title: "Журнал событий: " + (task.title || task.source_message_id || ("Задача #" + task.id)),
      wide: true,
      bodyHtml: (logs.length ? renderAuditSearchBar(logs.length) : "") + summaryHtml + renderAuditRows(logs, false, task),
      footHtml: '<button type="button" class="btn btn-outline btn-sm" id="btnAllSiteAudit">Весь журнал сайта</button><button type="button" class="btn btn-blue btn-sm" id="closeAuditBtn">Закрыть</button>',
      onMount: () => {
        document.getElementById("closeAuditBtn").onclick = closeModal;
        const allBtn = document.getElementById("btnAllSiteAudit");
        if (allBtn) allBtn.onclick = () => openAuditModal(null, true);
        bindAuditSearch();
        bindAuditSort();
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

    const cmHtml = commits.map((c) => {
      const bLabels = (Array.isArray(c.branch_labels) ? c.branch_labels : [])
        .map((r) => String(r || "").trim())
        .filter((r) => r && r.toLowerCase() !== "grafted" && r !== "HEAD" && !r.endsWith("/HEAD"));
      const branchMeta = bLabels.length
        ? ` <span style="color:var(--text-muted);font-size:11.5px">[${esc(bLabels.join(", "))}]</span>`
        : "";
      const authorMeta = c.author
        ? ` <span style="color:var(--text-muted);font-size:11.5px">· ${esc(c.author)}</span>`
        : "";
      const otherBranchTag = c.on_current_branch === false
        ? ' <span style="color:var(--text-muted);font-size:11.5px">· другая ветка</span>'
        : "";
      let actionHtml = "";
      if (c.is_head) {
        actionHtml = '<span class="status-badge live">Текущая</span>';
      } else if (c.is_current_tree) {
        actionHtml = '<span style="color:var(--text-muted);font-size:11.5px">Совпадает с текущей</span>';
      } else {
        actionHtml = `<button type="button" class="btn btn-outline btn-xs" data-restore="${esc(c.hash)}" data-restore-msg="${esc(c.message || "")}">Восстановить</button>`;
      }
      return `
      <div class="audit-item" style="display:flex;align-items:center;justify-content:space-between;gap:10px">
        <div style="min-width:0">
          <div style="font-weight:700;font-size:12.5px">
            <code>${esc(c.hash)}</code> · ${esc(c.date || "")}${authorMeta}${branchMeta}${otherBranchTag}
          </div>
          <div style="font-size:12.5px;color:var(--text-secondary)">${esc(c.message || "")}</div>
        </div>
        <div style="flex-shrink:0">${actionHtml}</div>
      </div>
    `;
    }).join("");

    openModal({
      title: "Версии и ветки: " + site.name,
      wide: true,
      bodyHtml: `
        <div class="alert-box info" style="margin-bottom:8px;font-size:12.5px">
          Текущая ветка: <b>${esc(vt.current_branch || "main")}</b> · Текущая версия: <code>${esc(vt.current_head || "—")}</code>
        </div>
        <div style="display:flex;gap:8px;align-items:center">
          <input id="newForkName" class="input" placeholder="Название копии, например exp-1" />
          <button type="button" class="btn btn-blue btn-sm" id="createForkBtn">Создать форк</button>
        </div>
        <div style="font-weight:700">Ветки</div>
        ${brHtml || '<div style="color:var(--text-muted)">Нет веток</div>'}
        <div style="font-weight:700">История версий</div>
        ${cmHtml || '<div style="color:var(--text-muted)">Нет коммитов</div>'}
      `,
      footHtml: `
        <button type="button" class="btn btn-outline btn-sm" id="closeTreeBtn">Закрыть</button>
      `,
      onMount: (root) => {
        document.getElementById("closeTreeBtn").onclick = closeModal;
        document.getElementById("createForkBtn").onclick = async () => {
          const name = document.getElementById("newForkName").value.trim() || "experiment";
          closeModal();
          await withBusy("Создаю форк...", async () => {
            const res = await api(`/api/sites/${site.id}/fork`, { method: "POST", body: JSON.stringify({ name, base_ref: "HEAD" }) });
            previewHtmlCache.clear();
            await reloadSiteIfActive(site.id, state.activeTaskId);
            toast("Создана ветка " + (res.branch || name), "success");
          });
        };
        root.querySelectorAll("[data-checkout]").forEach((btn) => {
          btn.onclick = async () => {
            const branch = btn.getAttribute("data-checkout");
            closeModal();
            await withBusy("Переключаю ветку...", async () => {
              await api(`/api/sites/${site.id}/checkout`, { method: "POST", body: JSON.stringify({ branch }) });
              previewHtmlCache.clear();
              state.previewTab = "before";
              await reloadSiteIfActive(site.id, state.activeTaskId);
              toast("Переключено на ветку " + branch, "success");
            });
          };
        });
        root.querySelectorAll("[data-merge]").forEach((btn) => {
          btn.onclick = () => {
            const branch = btn.getAttribute("data-merge");
            openModal({
              title: "Влить ветку в main?",
              bodyHtml: `
                <div style="font-size:13.5px;line-height:1.5">
                  Изменения из ветки <b>${esc(branch)}</b> будут влиты в основную ветку <b>main</b>.
                  Если возникнут конфликты в файлах, слияние отменится без потери данных.
                </div>
              `,
              footHtml: `
                <button type="button" class="btn btn-outline btn-sm" id="cancelMergeBtn">Отмена</button>
                <button type="button" class="btn btn-green btn-sm" id="confirmMergeBtn">Влить в main</button>
              `,
              onMount: () => {
                document.getElementById("cancelMergeBtn").onclick = () => openVersionTreeModal();
                document.getElementById("confirmMergeBtn").onclick = async () => {
                  closeModal();
                  await withBusy("Вливаю форк в main...", async () => {
                    await api(`/api/sites/${site.id}/merge-fork`, { method: "POST", body: JSON.stringify({ branch }) });
                    previewHtmlCache.clear();
                    state.previewTab = "before";
                    await reloadSiteIfActive(site.id, state.activeTaskId);
                    toast("Ветка " + branch + " влита в main", "success");
                  });
                };
              },
            });
          };
        });
        root.querySelectorAll("[data-restore]").forEach((btn) => {
          btn.onclick = () => {
            const commitHash = btn.getAttribute("data-restore");
            const commitMsg = btn.getAttribute("data-restore-msg") || "";
            openModal({
              title: "Восстановить версию " + commitHash + "?",
              bodyHtml: `
                <div style="font-size:13.5px;line-height:1.5">
                  <div style="margin-bottom:8px"><b>Версия:</b> <code>${esc(commitHash)}</code> ${commitMsg ? "· " + esc(commitMsg) : ""}</div>
                  Файлы сайта вернутся к состоянию этой версии новым коммитом поверх текущей ветки (история не потеряется).
                  Принятые после неё задачи получат статус «Откачено».
                </div>
              `,
              footHtml: `
                <button type="button" class="btn btn-outline btn-sm" id="cancelRestoreBtn">Отмена</button>
                <button type="button" class="btn btn-blue btn-sm" id="confirmRestoreBtn">Восстановить</button>
              `,
              onMount: () => {
                document.getElementById("cancelRestoreBtn").onclick = () => openVersionTreeModal();
                document.getElementById("confirmRestoreBtn").onclick = async () => {
                  closeModal();
                  await withBusy("Восстанавливаю версию...", async () => {
                    const res = await api(`/api/sites/${site.id}/restore`, { method: "POST", body: JSON.stringify({ commit_hash: commitHash }) });
                    previewHtmlCache.clear();
                    state.previewTab = "before";
                    await reloadSiteIfActive(site.id, state.activeTaskId);
                    if (res && res.already_current) {
                      toast(res.message || "Текущая версия уже совпадает с выбранной", "info");
                    } else {
                      const rbCount = Array.isArray(res && res.rolled_back_tasks) ? res.rolled_back_tasks.length : 0;
                      const suffix = rbCount > 0 ? ` (откачено задач: ${rbCount})` : "";
                      toast("Восстановлена версия " + commitHash + suffix, "success");
                    }
                  });
                };
              },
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
      bodyHtml: `
        <p style="margin:0 0 10px;color:var(--text-secondary)">Все сайты, ветки и история правок вернутся к исходному учебному состоянию. Действие запишется в журнал.</p>
        <div class="field" style="margin:0">
          <label for="resetConfirmInput">Введите слово <b>СБРОСИТЬ</b> для подтверждения</label>
          <input id="resetConfirmInput" class="input" placeholder="СБРОСИТЬ" autocomplete="off" />
        </div>
      `,
      footHtml: `
        <button type="button" class="btn btn-outline btn-sm" id="cancelResetBtn">Отмена</button>
        <button type="button" class="btn btn-danger-outline btn-sm" id="confirmResetBtn" disabled>Сбросить</button>
      `,
      onMount: () => {
        const inp = document.getElementById("resetConfirmInput");
        const btn = document.getElementById("confirmResetBtn");
        document.getElementById("cancelResetBtn").onclick = closeModal;
        inp.oninput = () => {
          btn.disabled = inp.value.trim().toUpperCase() !== "СБРОСИТЬ";
        };
        btn.onclick = async () => {
          if (inp.value.trim().toUpperCase() !== "СБРОСИТЬ") return;
          closeModal();
          await withBusy("Сбрасываю демо...", async () => {
            await api("/api/demo/reset", { method: "POST", body: JSON.stringify({ confirm: "СБРОСИТЬ" }) });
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
  const previewHtmlCache = new Map();
  let previewFetchSeq = 0;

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
      "  function labelSpotBusy(el, x, y) {",
      "    var hit = document.elementFromPoint(x, y);",
      "    if (!hit || isUiNode(hit) || hit === document.body || hit === document.documentElement) return false;",
      "    if (hit === el || el.contains(hit)) return false;",
      "    if (hit.contains(el)) return true;",
      "    var txt = (hit.textContent || '').trim();",
      "    return Boolean(txt) || /^(IMG|SVG|BUTTON|A|INPUT)$/.test(hit.tagName);",
      "  }",
      "  function placePickerLabel(el, r, lh, lw) {",
      "    var px = Math.max(2, Math.min(window.innerWidth - 2, r.left + 8));",
      "    var aboveBusy = r.top < lh + 6 || labelSpotBusy(el, px, Math.max(1, r.top - 6));",
      "    if (!aboveBusy) return r.top - lh - 4;",
      "    var belowBusy = window.innerHeight - r.bottom < lh + 6 || labelSpotBusy(el, px, Math.min(window.innerHeight - 2, r.bottom + 6));",
      "    if (!belowBusy) return r.bottom + 4;",
      "    return { left: Math.max(4, Math.min(r.right - lw - 4, window.innerWidth - lw - 4)), top: Math.max(4, r.top + Math.max(0, (r.height - lh) / 2)) };",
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
      "    var lh = label.offsetHeight || 20;",
      "    var lw = label.offsetWidth || 80;",
      "    var lx = Math.max(4, Math.min(r.left, window.innerWidth - lw - 4));",
      "    var ly = placePickerLabel(el, r, lh, lw);",
      "    if (ly && typeof ly === 'object') { lx = ly.left; ly = ly.top; }",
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
    const scriptTag = '<script data-nm-picker="1">\n' + scriptBody + '\n<' + '/script>\n' + buildPreviewNavScript(token, true);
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

  function buildPreviewNavScript(token, pickerGuard) {
    const lines = [
      "(function(){",
      "  var NAV_TOKEN = " + JSON.stringify(token) + ";",
      "  document.addEventListener('click', function(e) {",
      pickerGuard ? "    if (document.documentElement.classList.contains('nm-picker-on')) return;" : "",
      "    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;",
      "    var link = e.target && e.target.closest ? e.target.closest('a[href]') : null;",
      "    if (!link) return;",
      "    var rawHref = (link.getAttribute('href') || '').trim();",
      "    if (!rawHref || rawHref.charAt(0) === '#' || /^(javascript|mailto|tel):/i.test(rawHref)) return;",
      "    var resolved;",
      "    try { resolved = new URL(rawHref, document.baseURI); } catch (_) { return; }",
      "    if (resolved.protocol !== 'http:' && resolved.protocol !== 'https:') return;",
      "    var isSitePath = resolved.pathname.indexOf('/site/') === 0;",
      "    if (isSitePath) {",
      "      e.preventDefault();",
      "      try {",
      "        window.parent.postMessage({",
      "          type: 'nm-preview:navigate',",
      "          token: NAV_TOKEN,",
      "          href: resolved.pathname + resolved.search + resolved.hash",
      "        }, '*');",
      "      } catch (_) {}",
      "      return;",
      "    }",
      "    e.preventDefault();",
      "    try { window.open(resolved.href, '_blank', 'noopener,noreferrer'); } catch (_) {}",
      "  }, true);",
      "  document.addEventListener('submit', function(e) {",
      "    if (!e.defaultPrevented) e.preventDefault();",
      "  }, false);",
      "})();",
    ].filter(Boolean).join("\n");
    return '<script data-nm-preview-nav="1">\n' + lines + '\n<' + '/script>';
  }

  function injectBaseHref(rawHtml, baseUrl) {
    const safeBase = baseUrl.replace(/"/g, "&quot;");
    const baseTag = '<base href="' + safeBase + '">';
    const navScript = buildPreviewNavScript(PICKER_TOKEN, false);
    let html = String(rawHtml || "");
    if (/<head\b[^>]*>/i.test(html)) {
      html = html.replace(/<head\b[^>]*>/i, (m) => m + "\n  " + baseTag);
    } else {
      html = "<!doctype html><html><head>" + baseTag + "</head><body>" + html + "</body></html>";
    }
    if (/<\/body>/i.test(html)) {
      html = html.replace(/<\/body>/i, navScript + "\n</body>");
    } else {
      html = html + "\n" + navScript;
    }
    return html;
  }

  function setPreviewOverlay(kind, message) {
    const loadEl = document.getElementById("previewLoadingOverlay");
    const errEl = document.getElementById("previewErrorOverlay");
    const errMsg = document.getElementById("previewErrorMsg");
    if (loadEl) loadEl.classList.toggle("hidden", kind !== "loading");
    if (errEl) errEl.classList.toggle("hidden", kind !== "error");
    if (errMsg && kind === "error") errMsg.textContent = message || "Не удалось загрузить страницу предпросмотра.";
  }

  function getPreviewMaxWidth() {
    const chatEl = document.querySelector(".chat-col");
    const chatLeft = chatEl ? Math.round(chatEl.getBoundingClientRect().left) : 320;
    const minChatW = 360;
    const resizerW = 14;
    const avail = window.innerWidth - chatLeft - minChatW - resizerW;
    return Math.max(380, Math.min(avail, Math.round(window.innerWidth * 0.65)));
  }

  window.addEventListener("resize", () => {
    if (state.builderActive || !state.previewColWidth) return;
    const maxW = getPreviewMaxWidth();
    if (state.previewColWidth > maxW) {
      state.previewColWidth = maxW;
      const col = document.getElementById("previewCol");
      if (col) col.style.width = maxW + "px";
    }
  });

  // «До» / «После» для выбранной правки:
  //  - правка на проверке: До = текущий живой сайт, После = черновик (staging);
  //  - правка принята: До = сайт до принятия (родительский коммит), После = живой сайт;
  //  - правка откачена: До = живой сайт (правка снята), После = черновик этой правки;
  //  - отказ: До = живой сайт, После = предложенный черновик (если он есть).
  function previewTaskHasBeforeVersion(task) {
    return Boolean(
      task && (task.status === "accepted" || task.status === "rolled_back")
      && String(task.accepted_commit_hash || "").trim()
    );
  }

  function getPreviewUrls() {
    const site = getActiveSite();
    if (!site) return { liveUrl: "", stagingUrl: "", beforeUrl: "", afterUrl: "", activeUrl: "" };
    const task = getActiveTask();
    const lastAtt = task && task.attempts && task.attempts.length
      ? task.attempts[task.attempts.length - 1]
      : null;
    const encodedFile = encodeSitePath(previewPageFor("after", task));
    const beforeFile = encodeSitePath(previewPageFor("before", task));
    const sitePrefix = "/site/s/" + encodeURIComponent(site.slug) + "/";
    const previewQuery = (filename) => {
      const file = decodeURIComponent(filename);
      const navigation = state.previewNavigation;
      const params = new URLSearchParams(navigation?.siteId === site.id && navigation.file === file ? navigation.search : "");
      if (file === "lesson.html" && /^(?:open-city|open-city-[a-f0-9]{16})$/.test(site.slug) && !params.has("id")) {
        params.set("id", "1");
      }
      params.set("v", state.previewNonce);
      return "?" + params;
    };
    const liveUrl = sitePrefix + "live/" + encodedFile + previewQuery(encodedFile);
    const stagingUrl = lastAtt && lastAtt.staging_url_prefix
      ? lastAtt.staging_url_prefix + "/" + encodedFile + previewQuery(encodedFile)
      : liveUrl;
    const hasBeforeVersion = previewTaskHasBeforeVersion(task);
    const beforeUrl = hasBeforeVersion && task.status === "accepted"
      ? sitePrefix + "before/" + encodeURIComponent(task.id) + "/" + beforeFile + previewQuery(beforeFile)
      : sitePrefix + "live/" + beforeFile + previewQuery(beforeFile);
    let afterUrl = stagingUrl;
    if (task && task.status === "accepted") afterUrl = liveUrl;
    else if (task && task.status === "rolled_back") afterUrl = stagingUrl;
    const activeUrl = state.previewTab === "before" ? beforeUrl : afterUrl;
    return { liveUrl, stagingUrl, beforeUrl, afterUrl, activeUrl };
  }


  // ===== Просмотр кода (*.html, *.css, *.js) в предпросмотре =====
  const codeViewCache = new Map(); // url -> { ok, status, text }
  let codeViewSeq = 0;
  let codeViewLastKey = "";
  let codeViewScrollTop = 0;

  function isCodeViewActive() {
    return Boolean(state.previewCodeView) && !state.builderActive;
  }

  function isHtmlPageFile(file) {
    return /\.html?$/i.test(String(file || ""));
  }

  function isCodeFileName(file) {
    return /\.(html?|css|js|mjs|json|svg|txt|md|xml)$/i.test(String(file || ""));
  }

  function previewCodeFilesFor(tab, task) {
    const attempt = task?.attempts?.at(-1);
    const created = new Set((attempt?.diff_files || []).filter((file) => file.created).map((file) => file.filename));
    let files = Array.isArray(state.allowedFiles) ? state.allowedFiles.slice() : [];
    if (tab === "before" && task?.status === "accepted") {
      files = files.filter((file) => !created.has(file));
    } else if (tab === "after" && task?.status !== "accepted") {
      files = [...new Set([...files, ...(attempt?.changed_files || [])])];
    }
    files = files.filter((file) => isCodeFileName(file));
    const rank = (file) => (isHtmlPageFile(file) ? 0 : (/\.css$/i.test(file) ? 1 : 2));
    files.sort((a, b) => rank(a) - rank(b) || String(a).localeCompare(String(b)));
    return files.length ? files : ["index.html"];
  }

  function previewCodeFileFor(tab, task) {
    const files = previewCodeFilesFor(tab, task);
    if (files.includes(state.previewFile)) return state.previewFile;
    if (state.previewLastHtml && files.includes(state.previewLastHtml)) return state.previewLastHtml;
    const pages = previewFilesFor(tab, task);
    return pages.find((file) => /^index\.html?$/i.test(file)) || files[0] || "index.html";
  }

  // Выход из режима кода: если был выбран .css/.js, возвращаемся к последней HTML-странице.
  function leaveCodeView() {
    if (!state.previewCodeView) return;
    state.previewCodeView = false;
    if (!isHtmlPageFile(state.previewFile)) {
      const pages = previewFilesFor(state.previewTab, getActiveTask());
      const last = state.previewLastHtml;
      state.previewFile = (last && pages.includes(last)) ? last
        : (pages.find((file) => /^index\.html?$/i.test(file)) || pages[0] || "index.html");
    }
    state.previewNavigation = null;
    codeViewLastKey = "";
  }

  function codeFileUrls(file) {
    const site = getActiveSite();
    if (!site) return { beforeUrl: "", afterUrl: "", activeUrl: "", hasAttempt: false };
    const task = getActiveTask();
    const lastAtt = task && task.attempts && task.attempts.length ? task.attempts[task.attempts.length - 1] : null;
    const enc = encodeSitePath(file);
    const sitePrefix = "/site/s/" + encodeURIComponent(site.slug) + "/";
    const q = "?v=" + state.previewNonce;
    const liveUrl = sitePrefix + "live/" + enc + q;
    const stagingUrl = lastAtt && lastAtt.staging_url_prefix ? lastAtt.staging_url_prefix + "/" + enc + q : liveUrl;
    const beforeUrl = previewTaskHasBeforeVersion(task) && task.status === "accepted"
      ? sitePrefix + "before/" + encodeURIComponent(task.id) + "/" + enc + q
      : liveUrl;
    let afterUrl = stagingUrl;
    if (task && task.status === "accepted") afterUrl = liveUrl;
    return { beforeUrl, afterUrl, activeUrl: state.previewTab === "before" ? beforeUrl : afterUrl, hasAttempt: Boolean(lastAtt) };
  }

  async function fetchCodeText(url) {
    if (!url) return { ok: false, status: 0, text: "" };
    if (codeViewCache.has(url)) return codeViewCache.get(url);
    let result;
    try {
      const resp = await fetch(url, { credentials: "same-origin" });
      const ct = (resp.headers.get("content-type") || "").toLowerCase();
      if (!resp.ok || ct.includes("application/json")) {
        result = { ok: false, status: resp.status, text: "" };
      } else {
        result = { ok: true, status: resp.status, text: await resp.text() };
      }
    } catch (err) {
      return { ok: false, status: 0, text: "", error: err && err.message };
    }
    if (codeViewCache.size > 80) codeViewCache.clear();
    codeViewCache.set(url, result);
    return result;
  }

  function splitCodeLines(text) {
    const lines = String(text || "").replace(/\r\n?/g, "\n").split("\n");
    if (lines.length > 1 && lines[lines.length - 1] === "") lines.pop();
    return lines;
  }

  // Построчный diff (LCS): для каждой строки a и b отмечает, изменилась ли она.
  function diffLineFlags(aLines, bLines) {
    const n = aLines.length;
    const m = bLines.length;
    const aChanged = new Array(n).fill(false);
    const bChanged = new Array(m).fill(false);
    if (n * m > 4000000) {
      for (let i = 0; i < n; i++) aChanged[i] = aLines[i] !== bLines[i];
      for (let j = 0; j < m; j++) bChanged[j] = bLines[j] !== aLines[j];
      return { aChanged, bChanged };
    }
    const width = m + 1;
    const dp = new Uint32Array((n + 1) * width);
    for (let i = n - 1; i >= 0; i--) {
      for (let j = m - 1; j >= 0; j--) {
        dp[i * width + j] = aLines[i] === bLines[j]
          ? dp[(i + 1) * width + j + 1] + 1
          : Math.max(dp[(i + 1) * width + j], dp[i * width + j + 1]);
      }
    }
    let i = 0;
    let j = 0;
    while (i < n && j < m) {
      if (aLines[i] === bLines[j]) { i++; j++; }
      else if (dp[(i + 1) * width + j] >= dp[i * width + j + 1]) { aChanged[i] = true; i++; }
      else { bChanged[j] = true; j++; }
    }
    while (i < n) { aChanged[i] = true; i++; }
    while (j < m) { bChanged[j] = true; j++; }
    return { aChanged, bChanged };
  }

  const CODE_JS_KEYWORDS = new Set(("async await break case catch class const continue debugger default delete do else export extends finally for from function get if import in instanceof let new of return set static super switch this throw try typeof var void while with yield true false null undefined").split(" "));

  function codeToken(cls, text) {
    return cls ? '<span class="cv-' + cls + '">' + esc(text) + "</span>" : esc(text);
  }

  function highlightJsCode(src) {
    const re = /(\/\/[^\n]*|\/\*[\s\S]*?\*\/)|("(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`)|(\b\d+(?:\.\d+)?\b)|([A-Za-z_$][\w$]*)/g;
    let out = "";
    let last = 0;
    let m;
    while ((m = re.exec(src))) {
      out += esc(src.slice(last, m.index));
      if (m[1]) out += codeToken("com", m[1]);
      else if (m[2]) out += codeToken("str", m[2]);
      else if (m[3]) out += codeToken("num", m[3]);
      else if (m[4]) out += codeToken(CODE_JS_KEYWORDS.has(m[4]) ? "kw" : "", m[4]);
      last = m.index + m[0].length;
    }
    return out + esc(src.slice(last));
  }

  function highlightCssCode(src) {
    const re = /(\/\*[\s\S]*?\*\/)|("(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*')|(@[\w-]+)|(#[0-9a-fA-F]{3,8}\b)|(\b\d+(?:\.\d+)?(?:px|em|rem|%|vh|vw|s|ms|deg|fr)?\b)|([-\w]+)(?=\s*:)/g;
    let out = "";
    let last = 0;
    let m;
    while ((m = re.exec(src))) {
      out += esc(src.slice(last, m.index));
      if (m[1]) out += codeToken("com", m[1]);
      else if (m[2]) out += codeToken("str", m[2]);
      else if (m[3]) out += codeToken("kw", m[3]);
      else if (m[4]) out += codeToken("num", m[4]);
      else if (m[5]) out += codeToken("num", m[5]);
      else if (m[6]) out += codeToken("prop", m[6]);
      last = m.index + m[0].length;
    }
    return out + esc(src.slice(last));
  }

  function highlightHtmlTag(tag) {
    const re = /(<\/?)([\w:-]+)|([\w:-]+)(\s*=\s*)("[^"]*"|'[^']*'|[^\s>]+)|("[^"]*"|'[^']*')|(\/?>)/g;
    let out = "";
    let last = 0;
    let m;
    while ((m = re.exec(tag))) {
      out += esc(tag.slice(last, m.index));
      if (m[2]) out += esc(m[1]) + codeToken("tag", m[2]);
      else if (m[3]) out += codeToken("attr", m[3]) + esc(m[4]) + codeToken("str", m[5]);
      else if (m[6]) out += codeToken("str", m[6]);
      else if (m[7]) out += esc(m[7]);
      last = m.index + m[0].length;
    }
    return out + esc(tag.slice(last));
  }

  // st.mode хранит многострочное состояние (комментарий, script, style) между строками.
  function highlightHtmlLine(line, st) {
    let out = "";
    let i = 0;
    const n = line.length;
    while (i < n) {
      if (st.mode === "comment") {
        const end = line.indexOf("-->", i);
        if (end === -1) { out += codeToken("com", line.slice(i)); return out; }
        out += codeToken("com", line.slice(i, end + 3));
        i = end + 3;
        st.mode = "";
        continue;
      }
      if (st.mode === "script" || st.mode === "style") {
        const closeRe = st.mode === "script" ? /<\/script/i : /<\/style/i;
        const rest = line.slice(i);
        const idx = rest.search(closeRe);
        const chunk = idx === -1 ? rest : rest.slice(0, idx);
        out += st.mode === "script" ? highlightJsCode(chunk) : highlightCssCode(chunk);
        i += chunk.length;
        if (idx !== -1) st.mode = "";
        continue;
      }
      const lt = line.indexOf("<", i);
      if (lt === -1) { out += esc(line.slice(i)); break; }
      out += esc(line.slice(i, lt));
      if (line.startsWith("<!--", lt)) {
        st.mode = "comment";
        i = lt;
        continue;
      }
      let j = lt + 1;
      let quote = "";
      while (j < n) {
        const ch = line[j];
        if (quote) { if (ch === quote) quote = ""; }
        else if (ch === '"' || ch === "'") quote = ch;
        else if (ch === ">") break;
        j++;
      }
      const tag = line.slice(lt, Math.min(j + 1, n));
      out += highlightHtmlTag(tag);
      const open = tag.match(/^<(script|style)\b/i);
      if (open && j < n && !/\/>$/.test(tag)) st.mode = open[1].toLowerCase();
      i = Math.min(j + 1, n);
      if (j >= n) break;
    }
    return out;
  }

  function highlightCodeLines(text, file) {
    const lines = splitCodeLines(text);
    const name = String(file || "").toLowerCase();
    if (/\.css$/i.test(name)) {
      let inComment = false;
      return lines.map((line) => {
        if (!inComment) {
          const html = highlightCssCode(line);
          const open = line.lastIndexOf("/*");
          if (open !== -1 && line.indexOf("*/", open + 2) === -1) inComment = true;
          return html;
        }
        const end = line.indexOf("*/");
        if (end === -1) return codeToken("com", line);
        inComment = false;
        return codeToken("com", line.slice(0, end + 2)) + highlightCssCode(line.slice(end + 2));
      });
    }
    if (/\.(js|mjs|json)$/i.test(name)) {
      let inComment = false;
      return lines.map((line) => {
        if (inComment) {
          const end = line.indexOf("*/");
          if (end === -1) return codeToken("com", line);
          inComment = false;
          return codeToken("com", line.slice(0, end + 2)) + highlightJsCode(line.slice(end + 2));
        }
        const html = highlightJsCode(line);
        const open = line.lastIndexOf("/*");
        if (open !== -1 && line.indexOf("*/", open + 2) === -1 && !/^\s*\/\//.test(line)) inComment = true;
        return html;
      });
    }
    if (isHtmlPageFile(name) || /\.(svg|xml)$/i.test(name)) {
      const st = { mode: "" };
      return lines.map((line) => highlightHtmlLine(line, st));
    }
    return lines.map((line) => esc(line));
  }

  function pluralLinesRu(n) {
    const a = Math.abs(n) % 100;
    const b = a % 10;
    if (a > 10 && a < 20) return "строк";
    if (b === 1) return "строка";
    if (b >= 2 && b <= 4) return "строки";
    return "строк";
  }

  function renderCodeViewShell(file) {
    return `
      <div class="code-view" id="codeViewPanel" data-code-file="${esc(file)}">
        <div class="code-view-bar">
          <span class="code-view-file" id="codeViewFile">${esc(file)}</span>
          <span class="code-view-meta" id="codeViewMeta">Загрузка...</span>
          <button type="button" class="btn btn-outline btn-xs code-view-copy" id="btnCopyCode" title="Скопировать код файла">Копировать код</button>
        </div>
        <div class="code-view-scroll" id="codeViewScroll" data-scroll-key="code-view-scroll" tabindex="0" aria-label="Исходный код ${esc(file)}">
          <div class="code-view-status" id="codeViewStatus">Загрузка кода...</div>
        </div>
      </div>`;
  }

  async function loadCodeView() {
    const panel = document.getElementById("codeViewPanel");
    if (!panel || !isCodeViewActive()) return;
    const seq = ++codeViewSeq;
    const task = getActiveTask();
    const file = previewCodeFileFor(state.previewTab, task);
    const urls = codeFileUrls(file);
    const key = file + "|" + state.previewTab + "|" + urls.activeUrl + "|" + urls.beforeUrl + "|" + urls.afterUrl;
    const scroll = document.getElementById("codeViewScroll");
    if (scroll && key === codeViewLastKey) codeViewScrollTop = scroll.scrollTop;
    const compare = urls.hasAttempt || Boolean(task && previewTaskHasBeforeVersion(task));
    const [active, before, after] = await Promise.all([
      fetchCodeText(urls.activeUrl),
      compare ? fetchCodeText(urls.beforeUrl) : Promise.resolve(null),
      compare ? fetchCodeText(urls.afterUrl) : Promise.resolve(null),
    ]);
    if (seq !== codeViewSeq || !document.getElementById("codeViewPanel")) return;
    const scrollEl = document.getElementById("codeViewScroll");
    const metaEl = document.getElementById("codeViewMeta");
    const copyBtn = document.getElementById("btnCopyCode");
    const sideLabel = state.previewTab === "before" ? "До" : "После";
    if (!active.ok) {
      const missing = active.status === 404;
      if (scrollEl) {
        scrollEl.innerHTML = '<div class="code-view-status" id="codeViewStatus">' + esc(missing
          ? (state.previewTab === "before" ? "Этого файла не было в версии «До»." : "Файла нет в этой версии сайта.")
          : "Не удалось загрузить код файла" + (active.status ? " (код " + active.status + ")" : "") + ".") + "</div>";
      }
      if (metaEl) metaEl.textContent = sideLabel;
      if (copyBtn) { copyBtn.disabled = true; copyBtn._codeText = ""; }
      codeViewLastKey = key;
      return;
    }
    const lines = splitCodeLines(active.text);
    let flags = null;
    let compareNote = "";
    if (before && after && (before.ok || after.ok)) {
      const bLines = before.ok ? splitCodeLines(before.text) : [];
      const aLines = after.ok ? splitCodeLines(after.text) : [];
      if (bLines.join("\n") !== aLines.join("\n") || before.ok !== after.ok) {
        const d = diffLineFlags(bLines, aLines);
        flags = state.previewTab === "before" ? d.aChanged : d.bChanged;
        const changed = flags.filter(Boolean).length;
        if (!before.ok) compareNote = "новый файл";
        else if (!after.ok) compareNote = "файл удалён";
        else compareNote = "изменено " + changed + " " + pluralLinesRu(changed);
      } else {
        compareNote = "без изменений";
      }
    }
    const highlighted = highlightCodeLines(active.text, file);
    const rows = lines.map((line, idx) => {
      const changed = Boolean(flags && flags[idx]);
      const kind = state.previewTab === "before" ? "is-removed" : "is-changed";
      return '<div class="cv-row' + (changed ? " " + kind : "") + '"><span class="cv-ln" aria-hidden="true">' + (idx + 1) + '</span><span class="cv-code">' + (highlighted[idx] || " ") + "</span></div>";
    }).join("");
    if (scrollEl) {
      scrollEl.innerHTML = '<div class="cv-table" id="codeViewTable">' + (rows || '<div class="code-view-status">Файл пустой.</div>') + "</div>";
      scrollEl.scrollTop = key === codeViewLastKey ? codeViewScrollTop : 0;
    }
    if (metaEl) {
      metaEl.textContent = sideLabel + " · " + lines.length + " " + pluralLinesRu(lines.length) + (compareNote ? " · " + compareNote : "");
    }
    if (copyBtn) { copyBtn.disabled = false; copyBtn._codeText = active.text; }
    codeViewLastKey = key;
  }

  let copyCodeFeedbackTimer = 0;
  function flashCopyCodeButton(label) {
    const btn = document.getElementById("btnCopyCode");
    if (!btn) return;
    btn.textContent = label;
    btn.classList.add("is-copied");
    clearTimeout(copyCodeFeedbackTimer);
    copyCodeFeedbackTimer = setTimeout(() => {
      const current = document.getElementById("btnCopyCode");
      if (!current) return;
      current.textContent = "Копировать код";
      current.classList.remove("is-copied");
    }, 1500);
  }

  async function copyCodeViewText() {
    const btn = document.getElementById("btnCopyCode");
    const text = btn && typeof btn._codeText === "string" ? btn._codeText : "";
    if (!text) { toast("Нечего копировать", "info"); return; }
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(text);
      } else {
        const ta = document.createElement("textarea");
        ta.value = text;
        ta.style.position = "fixed";
        ta.style.opacity = "0";
        document.body.appendChild(ta);
        ta.select();
        document.execCommand("copy");
        ta.remove();
      }
      toast("Код скопирован", "success");
      flashCopyCodeButton("Скопировано");
    } catch (_) {
      toast("Не удалось скопировать код", "error");
    }
  }

  function previewFilesFor(tab, task) {
    const attempt = task?.attempts?.at(-1);
    const created = new Set((attempt?.diff_files || []).filter((file) => file.created).map((file) => file.filename));
    let files = state.allowedFiles;
    if (tab === "before" && task?.status === "accepted") {
      files = files.filter((file) => !created.has(file));
    } else if (tab === "after" && task?.status !== "accepted") {
      files = [...new Set([...files, ...(attempt?.changed_files || [])])];
    }
    const pages = files.filter((file) => /\.html?$/i.test(file));
    return pages.length ? pages : files;
  }

  function previewPageFor(tab, task) {
    const files = previewFilesFor(tab, task);
    return files.includes(state.previewFile) ? state.previewFile
      : files.find((file) => /^index\.html?$/i.test(file)) || files[0] || "index.html";
  }

  function previewFootTextFor(task, lastAtt, verSuffix) {
    const before = state.previewTab === "before";
    if (!task) return "Живая версия сайта" + verSuffix;
    if (task.status === "accepted") {
      if (before && previewTaskHasBeforeVersion(task)) return "Версия ДО правки (до принятия)";
      return "Принято · версия ПОСЛЕ правки" + verSuffix;
    }
    if (task.status === "rolled_back") {
      return before
        ? "Откачено · версия ДО правки" + verSuffix
        : (lastAtt ? "Откачено · версия правки (ПОСЛЕ), на сайт не применена" : "Откачено · живая версия" + verSuffix);
    }
    if (task.status === "declined") {
      return before || !lastAtt ? "Отказ · сайт не изменялся" + verSuffix : "Предложенный черновик · отклонён";
    }
    if (lastAtt) return before ? "Версия ДО правки (текущий сайт)" : "Черновик · не применён к сайту";
    return "Живая версия сайта" + verSuffix;
  }

  function syncPreviewTabIndicators() {
    const tBefore = document.getElementById("tabPreviewBefore");
    const tAfter = document.getElementById("tabPreviewAfter");
    if (tBefore) tBefore.classList.toggle("active", state.previewTab === "before");
    if (tAfter) tAfter.classList.toggle("active", state.previewTab === "after");
    const previewSegments = document.querySelector(".preview-tabs.segmented-control");
    if (previewSegments) previewSegments.style.setProperty("--indicator-x", state.previewTab === "after" ? "100%" : "0%");
    const task = getActiveTask();
    const lastAtt = task && task.attempts && task.attempts.length
      ? task.attempts[task.attempts.length - 1]
      : null;
    const row = document.querySelector(".preview-builder-row");
    let banner = document.getElementById("previewBeforeBanner");
    const wantBanner = Boolean(!state.builderActive && state.previewTab === "before" && lastAtt);
    if (wantBanner && !banner && row && row.parentNode) {
      banner = document.createElement("div");
      banner.className = "preview-before-banner";
      banner.id = "previewBeforeBanner";
      row.parentNode.insertBefore(banner, row);
    }
    if (banner) {
      if (wantBanner) {
        banner.textContent = task && task.status === "accepted"
          ? "Версия ДО правки (до принятия правки)"
          : "Версия ДО правки (текущий сайт)";
        banner.hidden = false;
      } else {
        banner.remove();
      }
    }
    const foot = document.querySelector(".preview-foot span");
    if (foot) {
      const vtInfo = state.versionTree || {};
      const verSuffix = vtInfo.current_head
        ? ` (${vtInfo.current_branch || "main"} · ${vtInfo.current_head})`
        : "";
      foot.textContent = previewFootTextFor(task, lastAtt, verSuffix);
    }
  }

  function isJsonContentType(resp) {
    const ct = (resp && resp.headers && resp.headers.get("content-type")) || "";
    return ct.toLowerCase().includes("application/json");
  }

  function preloadPreviewUrl(url) {
    if (!url || previewHtmlCache.has(url)) return;
    fetch(url, { credentials: "same-origin" })
      .then((r) => (r.ok && !isJsonContentType(r) ? r.text() : null))
      .then((txt) => {
        if (typeof txt === "string" && txt.length) previewHtmlCache.set(url, txt);
      })
      .catch(() => {});
  }

  async function loadPreviewIntoIframe(iframeSrc, opts = {}) {
    const iframe = document.getElementById("previewIframe");
    if (!iframe || !iframeSrc) return;
    const forPicker = Boolean(opts.forPicker);
    const modeKey = (forPicker ? "picker:" : "view:") + iframeSrc;

    if (previewHtmlCache.has(iframeSrc)) {
      setPreviewOverlay("none");
      if (iframe.getAttribute("data-loaded-key") !== modeKey || !iframe.hasAttribute("srcdoc")) {
        const rawHtml = previewHtmlCache.get(iframeSrc);
        const baseUrl = new URL(iframeSrc, window.location.origin).href;
        const docHtml = forPicker
          ? buildPickerInjectedHtml(rawHtml, baseUrl, PICKER_TOKEN, state.previewFile)
          : injectBaseHref(rawHtml, baseUrl);
        iframe.removeAttribute("src");
        iframe.setAttribute("data-loaded-key", modeKey);
        iframe.setAttribute("data-preview-url", iframeSrc);
        iframe.srcdoc = docHtml;
      } else if (forPicker) {
        syncPickerToIframe();
      }
      return;
    }

    const seq = ++previewFetchSeq;
    setPreviewOverlay("loading");
    try {
      const resp = await fetch(iframeSrc, { credentials: "same-origin" });
      if (seq !== previewFetchSeq) return;
      if (resp.status === 401) {
        if (!opts._demoRetried && isDemoSession()) {
          const recovered = await ensureDemoSession();
          if (seq !== previewFetchSeq) return;
          if (recovered) {
            return loadPreviewIntoIframe(iframeSrc, { ...opts, _demoRetried: true });
          }
        }
        setPreviewOverlay("error", "Сессия истекла. Войдите в аккаунт снова.");
        handleUnauthorized();
        return;
      }
      if (!resp.ok) {
        let serverMsg = "Сервер вернул код " + resp.status;
        if (isJsonContentType(resp)) {
          try {
            const j = await resp.json();
            if (j && (j.error || j.detail)) serverMsg = j.error || j.detail;
          } catch (_) {}
        }
        throw new Error(serverMsg);
      }
      if (isJsonContentType(resp)) {
        let serverMsg = "Страница предпросмотра недоступна.";
        try {
          const j = await resp.json();
          if (j && (j.error || j.detail)) serverMsg = j.error || j.detail;
        } catch (_) {}
        throw new Error(serverMsg);
      }
      const rawHtml = await resp.text();
      previewHtmlCache.set(iframeSrc, rawHtml);
      if (seq !== previewFetchSeq) return;
      const curIframe = document.getElementById("previewIframe");
      if (!curIframe || state.builderActive) return;
      const expectedUrl = curIframe.getAttribute("data-preview-url") || "";
      if (expectedUrl && expectedUrl !== iframeSrc) return;
      const baseUrl = new URL(iframeSrc, window.location.origin).href;
      const docHtml = forPicker
        ? buildPickerInjectedHtml(rawHtml, baseUrl, PICKER_TOKEN, state.previewFile)
        : injectBaseHref(rawHtml, baseUrl);
      curIframe.removeAttribute("src");
      curIframe.setAttribute("data-loaded-key", modeKey);
      curIframe.setAttribute("data-preview-url", iframeSrc);
      curIframe.srcdoc = docHtml;
      setPreviewOverlay("none");
    } catch (err) {
      if (seq !== previewFetchSeq) return;
      setPreviewOverlay("error", "Не удалось загрузить страницу: " + (err && err.message ? err.message : "ошибка сети"));
      if (forPicker) {
        state.pickerActive = false;
        closePickerMenu();
      }
    }
  }

  function switchPreviewTab(tab) {
    closePickerMenu();
    const nextTab = tab === "before" ? "before" : "after";
    const previousTab = state.previewTab;
    const iframe = document.getElementById("previewIframe");
    if (iframe && previousTab !== nextTab && !state.builderActive && !state.pickerActive) {
      clearTimeout(iframe._s4sFlipTimer);
      iframe.classList.remove("turn-to-before", "turn-to-after");
      void iframe.offsetWidth;
      iframe.classList.add(nextTab === "after" ? "turn-to-after" : "turn-to-before");
      iframe._s4sFlipTimer = setTimeout(() => iframe.classList.remove("turn-to-before", "turn-to-after"), 240);
    }
    state.previewTab = nextTab;
    const task = getActiveTask();
    const codeView = isCodeViewActive();
    const selected = codeView ? previewCodeFileFor(state.previewTab, task) : previewPageFor(state.previewTab, task);
    const nextFiles = codeView ? previewCodeFilesFor(state.previewTab, task) : previewFilesFor(state.previewTab, task);
    setAnimatedSelectOptions(
      "previewFileSel",
      nextFiles.map((file) => ({ value: file, label: file })),
      selected
    );
    state.previewFile = selected;
    syncPreviewTabIndicators();
    const urls = getPreviewUrls();
    if (iframe) iframe.setAttribute("data-preview-url", urls.activeUrl);
    if (state.builderActive && window.NMBuilder) {
      window.NMBuilder.sync({
        active: true,
        siteId: state.activeSiteId,
        pageFile: state.previewFile,
        iframeUrl: urls.activeUrl,
      });
    } else if (codeView) {
      loadCodeView();
    } else {
      loadPreviewIntoIframe(urls.activeUrl, { forPicker: needsPickerSrcdoc() });
    }
    const opposite = state.previewTab === "before" ? urls.afterUrl : urls.beforeUrl;
    if (opposite && opposite !== urls.activeUrl) preloadPreviewUrl(opposite);
  }

  function closePickerMenu() {
    pickerMenuState = null;
    const root = document.getElementById("pickerMenuRoot");
    if (!root) return;
    root.classList.add("hidden");
    root.classList.remove("is-mobile-sheet");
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
      toast("Селектор скопирован", "success");
    } catch (_) {
      toast("Не удалось скопировать селектор", "error");
    }
  }

  function applyPickedElement(el) {
    closePickerMenu();
    const refLine = formatElementReferenceLine(el);
    const autoPrefix = refLine + ". ";
    const prevAuto = state.pickedElement ? state.pickedElement.autoPrefix : "";
    const activeTask = getActiveTask();

    // 1. Если открыта карточка задачи с вопросами агента — вставляем ссылку туда, а не в нижний чат
    const qInputs = Array.from(document.querySelectorAll(".gate-card [data-q-input]"));
    if (activeTask && qInputs.length > 0) {
      let targetInp = null;
      if (state.lastFocusedQuestion && state.lastFocusedQuestion.taskId === activeTask.id) {
        targetInp = qInputs.find((i) => Number(i.getAttribute("data-q-input")) === state.lastFocusedQuestion.idx) || null;
      }
      if (!targetInp) {
        targetInp = qInputs.find((i) => !i.value.trim()) || qInputs[0];
      }
      if (targetInp) {
        const qIdx = Number(targetInp.getAttribute("data-q-input"));
        const cur = targetInp.value.trim();
        const nextVal = cur ? (cur + " " + refLine) : refLine;
        targetInp.value = nextVal;
        state.questionDrafts[activeTask.id + ":" + qIdx] = nextVal;
        if (targetInp.tagName === "TEXTAREA") autosizeQuestionInput(targetInp);
        state.pickedElement = Object.assign({}, el, { autoPrefix });
        state.mobilePreviewOpen = false;
        state.pickerActive = false;
        targetInp.focus();
        try { targetInp.setSelectionRange(nextVal.length, nextVal.length); } catch (_) {}
        try { targetInp.scrollIntoView({ behavior: "smooth", block: "center" }); } catch (_) {}
        toast("Элемент вставлен в ответ на вопрос агента", "success");
        syncPickerToIframe();
        render();
        return;
      }
    }

    // 2. Если открыт редактор карточки задачи — вставляем в поле «Что изменить»
    const cardChangeInp = document.querySelector('#cardEditForm textarea[name="change"]');
    if (activeTask && cardChangeInp) {
      const cur = cardChangeInp.value.trim();
      const nextVal = cur ? (cur + "\n" + refLine) : refLine;
      cardChangeInp.value = nextVal;
      state.pickedElement = Object.assign({}, el, { autoPrefix });
      state.mobilePreviewOpen = false;
      state.pickerActive = false;
      cardChangeInp.focus();
      try { cardChangeInp.setSelectionRange(nextVal.length, nextVal.length); } catch (_) {}
      toast("Элемент добавлен в карточку задачи", "success");
      syncPickerToIframe();
      render();
      return;
    }

    // 3. Иначе возвращаем пользователя в чат с прикреплённым элементом
    state.pickedElement = Object.assign({}, el, { autoPrefix });
    state.pickerActive = false;
    state.mobilePreviewOpen = false;
    if (state.previewFullscreen) {
      setPreviewFullscreen(false);
    }
    if (prevAuto && state.composerText === prevAuto) {
      state.composerText = "";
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

  function formatPickedTagRu(tag) {
    const map = { a: "Ссылка", button: "Кнопка", h1: "Заголовок", h2: "Заголовок", h3: "Подзаголовок", p: "Абзац", img: "Изображение", nav: "Меню", footer: "Подвал", header: "Шапка", form: "Форма", input: "Поле", section: "Секция", div: "Блок", table: "Таблица", li: "Пункт списка" };
    return map[String(tag || "").toLowerCase()] || ("Элемент <" + (tag || "div") + ">");
  }

  function openPickerMenu(el, screenX, screenY) {
    const root = document.getElementById("pickerMenuRoot");
    if (!root) return;
    pickerMenuState = { element: el };
    const isMobileSheet = window.innerWidth <= 768 || window.innerHeight <= 500;
    const bounds = document.getElementById("previewIframe")?.getBoundingClientRect();
    const right = Math.min(window.innerWidth, bounds?.right || window.innerWidth);
    const menuW = Math.min(240, right - Math.max(0, bounds?.left || 0) - 16);
    const menuH = 152;
    const left = Math.max(8, Math.min(screenX, right - menuW - 8));
    const top = Math.max(8, Math.min(screenY, window.innerHeight - menuH - 8));
    const headLabel = el.text
      ? (formatPickedTagRu(el.tag) + " «" + String(el.text).slice(0, 40) + "»")
      : (formatPickedTagRu(el.tag) + " · " + el.selector);

    root.classList.toggle("is-mobile-sheet", isMobileSheet);
    root.innerHTML = `
      <div class="picker-menu" id="pickerContextMenu" role="menu"${isMobileSheet ? "" : ` style="left:${Math.round(left)}px;top:${Math.round(top)}px"`}>
        <div class="picker-menu-head" title="${esc(el.selector)}">${esc(headLabel)}</div>
        <button type="button" class="picker-menu-item primary" id="btnPickerEdit" role="menuitem">Править этот элемент</button>
        <button type="button" class="picker-menu-item" id="btnPickerCopy" role="menuitem">Скопировать селектор</button>
        <button type="button" class="picker-menu-item" id="btnPickerCancel" role="menuitem">Отмена</button>
      </div>
    `;
    root.classList.remove("hidden");
    root.setAttribute("aria-hidden", "false");
    root.onclick = (e) => {
      if (e.target === root) {
        closePickerMenu();
        syncPickerToIframe();
      }
    };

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

    if (data.type === "nm-preview:navigate") {
      const rawHref = String(data.href || "");
      const m = rawHref.match(/^\/site\/(?:s\/[^/]+\/)?(?:live|before\/\d+|staging\/\d+\/\d+)\/?([^?#]*)/);
      if (!m) return;
      let targetFile = "";
      try {
        targetFile = decodeURIComponent(m[1] || "").replace(/^\/+/, "");
      } catch (_) {
        targetFile = (m[1] || "").replace(/^\/+/, "");
      }
      if (!targetFile || targetFile.endsWith("/")) targetFile = targetFile + "index.html";
      if (!/\.html?$/i.test(targetFile) || !previewFilesFor(state.previewTab, getActiveTask()).includes(targetFile)) return;
      closePickerMenu();
      state.previewFile = targetFile;
      const params = new URLSearchParams(rawHref.split("?")[1]?.split("#")[0] || "");
      params.delete("v");
      state.previewNavigation = { siteId: state.activeSiteId, file: targetFile, search: params.toString() };
      setAnimatedSelectValue("previewFileSel", targetFile);
      const urls = getPreviewUrls();
      iframe.setAttribute("data-preview-url", urls.activeUrl);
      if (state.builderActive && window.NMBuilder) {
        window.NMBuilder.sync({
          active: true,
          siteId: state.activeSiteId,
          pageFile: state.previewFile,
          iframeUrl: urls.activeUrl,
        });
      } else {
        loadPreviewIntoIframe(urls.activeUrl, { forPicker: needsPickerSrcdoc() });
        const opposite = state.previewTab === "before" ? urls.afterUrl : urls.beforeUrl;
        if (opposite && opposite !== urls.activeUrl) preloadPreviewUrl(opposite);
      }
      return;
    }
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

  function exitBuilderMode() {
    if (!state.builderActive) return;
    state.builderActive = false;
    if (window.innerWidth <= 1100) state.mobilePreviewOpen = false;
    if (window.NMBuilder) window.NMBuilder.sync({ active: false });
    render();
  }

  async function handleBuilderSendTask(text) {
    const site = getActiveSite();
    if (!site || !text) return;
    state.builderActive = false;
    if (state.previewFullscreen) setPreviewFullscreen(false);
    if (window.NMBuilder) window.NMBuilder.sync({ active: false });
    state.activeTaskId = null;
    state.pendingUserMessage = text;
    state.pendingUserMessageSiteId = site.id;
    state.chatError = "";
    const ok = await withBusy("Отправляю правки конструктора как задачу...", async () => {
      const created = await api("/api/tasks", {
        method: "POST",
        body: JSON.stringify({ source_message: text, site_id: site.id, from_constructor: true }),
      });
      try {
        await api(`/api/tasks/${created.id}/clarify`, {
          method: "POST",
          body: JSON.stringify(buildApiPayload()),
        });
      } catch (clarifyErr) {
        await reloadSiteIfActive(site.id, created.id);
        throw clarifyErr;
      }
      await reloadSiteIfActive(site.id, created.id, "Правки из конструктора разобраны на сайте «" + site.name + "»");
      return true;
    });
    // На телефоне после «Отправить как задачу» возвращаем пользователя в чат, где появилась карточка.
    // Даже если разбор карточки завершился ошибкой, её текст виден в чате, а не на превью.
    if (window.innerWidth <= 1100) {
      state.mobilePreviewOpen = false;
      if (state.route !== "workspace") state.route = "workspace";
      render();
    }
    if (ok) toast("Задача из конструктора отправлена на проверку", "success");
  }

  if (window.NMBuilder) {
    window.NMBuilder.init({
      renderResponseTime,
      api,
      toast,
      ensureDemoSession: () => (isDemoSession() ? ensureDemoSession() : Promise.resolve(false)),
      getApiConfig: () => buildApiPayload().api_config,
      onExit: exitBuilderMode,
      onSendTask: handleBuilderSendTask,
      confirmAction: ({ title, message, confirmLabel = "Подтвердить", cancelLabel = "Оставить", danger = false, onConfirm }) => {
        openModal({
          title: title || "Подтвердите действие",
          bodyHtml: `<p style="margin:0;color:var(--text-secondary);line-height:1.5">${esc(message || "")}</p>`,
          footHtml: `
            <button type="button" class="btn btn-outline btn-sm" id="btnBdConfirmCancel">${esc(cancelLabel)}</button>
            <button type="button" class="btn ${danger ? "btn-danger-outline" : "btn-blue"} btn-sm" id="btnBdConfirmOk">${esc(confirmLabel)}</button>
          `,
          onMount: () => {
            const cBtn = document.getElementById("btnBdConfirmCancel");
            const okBtn = document.getElementById("btnBdConfirmOk");
            if (cBtn) cBtn.onclick = () => closeModal();
            if (okBtn) okBtn.onclick = () => {
              closeModal();
              if (typeof onConfirm === "function") onConfirm();
            };
          },
        });
      },
    });
  }

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      const mRoot = document.getElementById("modalRoot");
      if (mRoot && mRoot.innerHTML.trim()) {
        e.preventDefault();
        closeModal();
        return;
      }
      if (state.builderActive) {
        e.preventDefault();
        exitBuilderMode();
        return;
      }
      if (pickerMenuState || state.pickerActive) {
        e.preventDefault();
        exitPickerMode();
      }
    }
  });

  // ===== TASK ACTIONS =====
  // Шаблон T1-T8 только подставляет текст в поле ввода: пользователь может его изменить и отправить сам.
  function applyPresetTemplate(presetId) {
    if (window.NMVoice && typeof window.NMVoice.isLocked === "function" && window.NMVoice.isLocked()) return;
    const preset = CASE_PRESET_MESSAGES.find((x) => x.id === presetId);
    state.examplesOpen = false;
    if (!preset) { render(); return; }
    const current = String(state.composerText || "").trim();
    state.composerText = current && current !== preset.message ? current + "\n" + preset.message : preset.message;
    render({ preserveScroll: true });
    const inp = document.getElementById("composerInput");
    if (inp) {
      inp.focus();
      try { inp.setSelectionRange(inp.value.length, inp.value.length); } catch (_) {}
    }
  }

  function collectQuestionAnswers(task, extraText = "") {
    const questions = Array.isArray(task && task.unresolved_critical_questions) ? task.unresolved_critical_questions : [];
    if (!questions.length) return [];
    const values = questions.map((_, index) => {
      const domInp = document.querySelector(`[data-q-input="${index}"]`);
      const raw = domInp ? domInp.value : (state.questionDrafts[task.id + ":" + index] || state.answerDrafts[task.id]?.[index] || "");
      return String(raw || "").trim();
    });
    const extra = String(extraText || "").trim();
    if (extra) {
      const firstEmpty = values.findIndex((v) => !v);
      if (firstEmpty !== -1) {
        values[firstEmpty] = extra;
      } else {
        values[values.length - 1] = values[values.length - 1] + " " + extra;
      }
    }
    return questions.map((question, index) => ({
      question,
      answer: values[index],
    })).filter((item) => item.answer);
  }

  function clearTaskQuestionDrafts(taskId) {
    const prefix = taskId + ":";
    Object.keys(state.questionDrafts).forEach((k) => {
      if (k.startsWith(prefix)) delete state.questionDrafts[k];
    });
    delete state.answerDrafts[taskId];
  }

  async function handleSendComposer() {
    if (window.NMVoice && typeof window.NMVoice.isLocked === "function" && window.NMVoice.isLocked()) return;
    let text = state.composerText.trim();
    const picked = state.pickedElement;
    const site = getActiveSite();
    if (!site || state.busy) return;

    const activeTask = getActiveTask();
    const hasOpenQuestions = Boolean(
      activeTask &&
      Array.isArray(activeTask.unresolved_critical_questions) &&
      activeTask.unresolved_critical_questions.length > 0 &&
      (activeTask.status === "draft" || activeTask.status === "confirmed")
    );
    if (hasOpenQuestions && !picked) {
      const filledInInputs = collectQuestionAnswers(activeTask, "");
      if (filledInInputs.length > 0) {
        await handleSubmitQuestionAnswers(activeTask, text);
        return;
      }
    }

    const attachments = Array.isArray(state.composerAttachments) ? state.composerAttachments.slice() : [];
    if (!text && !picked && !attachments.length) return;
    const imageAttachments = attachments.filter((a) => a.uploadable && a.file);
    if (imageAttachments.length) {
      // Сначала загружаем картинки в папку сайта (assets/uploads/...), и только потом отправляем сообщение.
      state.busy = true;
      state.busySiteId = site.id;
      render();
      try {
        for (const a of imageAttachments) {
          if (a.uploadedPath) continue;
          const fd = new FormData();
          fd.append("file", a.file, a.name);
          const up = await api(`/api/sites/${site.id}/uploads`, { method: "POST", body: fd, timeoutMs: 60000 });
          if (!up || !isSafeUploadPath(up.path)) throw new Error("Сервер не вернул путь к загруженному изображению.");
          a.uploadedPath = up.path;
        }
      } catch (uploadErr) {
        state.busy = false;
        state.busySiteId = null;
        // Текст и вложения не трогаем, чтобы пользователь мог повторить отправку.
        state.chatError = "Не удалось загрузить изображение на сервер. " + ((uploadErr && uploadErr.message) || "Повторите попытку.");
        render();
        return;
      }
      state.busy = false;
      state.busySiteId = null;
    }
    if (attachments.length) {
      const attachLines = attachments.map((a) => {
        if (a.uploadable && a.uploadedPath) return `[Изображение: ${a.uploadedPath} | ${String(a.name).replace(/[\]\r\n]/g, "_")}]`;
        if (a.text) return `[Вложение: ${a.name}]\n${a.text}`;
        return `[Вложение: ${a.name} (${Math.max(1, Math.round((a.size || 0) / 1024))} КБ)]`;
      });
      text = text ? (text + "\n\n" + attachLines.join("\n\n")) : attachLines.join("\n\n");
      attachments.forEach(revokeAttachmentPreview);
      state.composerAttachments = [];
    }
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
    state.activeTaskId = null;
    state.pendingUserMessage = text;
    state.pendingUserMessageSiteId = site.id;
    state.chatError = "";
    if (state.previewFullscreen) setPreviewFullscreen(false);
    try {
      await withBusy("Создаю и разбираю задачу...", async () => {
        const created = await api("/api/tasks", {
          method: "POST",
          body: JSON.stringify({ source_message: text, site_id: site.id }),
        });
        try {
          await api(`/api/tasks/${created.id}/clarify`, {
            method: "POST",
            body: JSON.stringify(buildApiPayload()),
          });
        } catch (clarifyErr) {
          await reloadSiteIfActive(site.id, created.id);
          throw clarifyErr;
        }
        await reloadSiteIfActive(site.id, created.id);
      });
    } catch (_) {
      // Сообщение об ошибке уже показано пользователю в чате и через toast в withBusy.
    }
  }

  async function handleSiteSuggestions(force = false) {
    const site = getActiveSite();
    if (!site) return;
    const label = force ? "Обновляю идеи Qwen..." : "Загружаю идеи Qwen...";
    await withBusy(label, async () => {
      const result = await api(`/api/sites/${site.id}/suggestions`, {
        method: "POST",
        body: JSON.stringify({ force: Boolean(force) }),
      });
      const items = result.suggestions || [];
      const cacheNote = result.cached
        ? '<p style="font-size:12px;color:var(--text-muted);margin:0 0 12px">Показан сохранённый результат для текущей версии сайта. После новых правок идеи обновятся сами.</p>'
        : '<p style="font-size:12px;color:var(--text-muted);margin:0 0 12px">Свежие идеи для текущей версии сайта сохранены в кеш.</p>';
      openModal({
        title: "Предложения Qwen",
        bodyHtml: cacheNote + (items.length ? items.map((item, index) => `
          <div class="field">
            <strong>${esc(item.title)}</strong>
            <p>${esc(item.evidence)}</p>
            <p>${esc(item.request)}</p>
            <button type="button" class="btn btn-outline btn-sm" data-use-suggestion="${index}">Вставить в черновик</button>
          </div>`).join("") : "<p>Пока нет улучшений, которые можно обосновать по страницам и истории.</p>"),
        footHtml: `
          <button type="button" class="btn btn-outline btn-sm" id="btnRefreshSuggestions">Обновить идеи</button>
          <button type="button" class="btn btn-green btn-sm" id="btnCloseSuggestions">Закрыть</button>
        `,
        onMount: (root) => {
          const btnRef = root.querySelector("#btnRefreshSuggestions");
          if (btnRef) btnRef.onclick = () => { closeModal(); handleSiteSuggestions(true); };
          const btnCls = root.querySelector("#btnCloseSuggestions");
          if (btnCls) btnCls.onclick = closeModal;
          root.querySelectorAll("[data-use-suggestion]").forEach((button) => {
            button.onclick = () => {
              state.composerText = items[Number(button.dataset.useSuggestion)].request;
              closeModal();
              render({ preserveScroll: true });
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

  async function handleStopAgent(taskId) {
    if (!taskId) return;
    try {
      const result = await api(`/api/tasks/${taskId}/stop`, {
        method: "POST",
        body: JSON.stringify({}),
      });
      state.runningTaskId = null;
      if (result.stopped) agentNoticeSessionTasks.add(Number(taskId));
      await loadServerState(state.activeSiteId, taskId);
      // «Работа агента остановлена» показывает наблюдатель статусов, без второго уведомления.
      if (!result.stopped) toast("Агент уже завершил работу.", "info");
      else if ((agentNoticeSeen.get(Number(taskId)) || {}).phase !== "stopped") {
        // Состояние не удалось перечитать: всё равно сообщаем об остановке один раз.
        agentNoticeSeen.set(Number(taskId), { phase: "stopped", pos: 0 });
        toast("Работа агента остановлена", "info", "agent-notice stopped");
      }
    } catch (err) {
      toast((err && err.message) || "Не удалось остановить агента", "error");
    }
  }

  async function handleConfirmAndRun(task, simulateError = false) {
    if (!task) return;
    const launchId = Number(task.id);
    // Защита от повторного клика до перерисовки и от запуска поверх уже работающего агента.
    if (agentLaunchPending.has(launchId)) return;
    if (state.busy || state.runningTaskId) return;
    const known = (state.tasks || []).find((x) => Number(x.id) === launchId) || task;
    if (known.status === "in_progress" || (known.agent_job && known.agent_job.status === "running")) {
      toast(AGENT_BUSY_TITLE + ". Дождитесь завершения или нажмите «Остановить».", "info");
      return;
    }
    agentLaunchPending.add(launchId);
    state.runningTaskId = task.id;
    agentNoticeSessionTasks.add(launchId);
    agentLiveLocalStart = { taskId: task.id, at: Date.now() };
    agentLiveClock.delete(Number(task.id));
    agentLiveStageByTask.delete(Number(task.id));
    requestBrowserNotifyPermissionIfNeeded();
    // Сразу показываем «агент работает» в списке слева и в шапке чата, до первого ответа сервера.
    render({ preserveScroll: true });
    try {
      await withBusy("Агент готовит правку в песочнице...", async () => {
        if (!task.human_confirmed) {
          await api(`/api/tasks/${task.id}`, {
            method: "PUT",
            body: JSON.stringify({ human_confirmed: true }),
          });
        }
        const startRes = await api(`/api/tasks/${task.id}/run-agent`, {
          method: "POST",
          body: JSON.stringify({
            ...buildApiPayload(),
            simulate_error: Boolean(simulateError),
            async: true,
          }),
        });
        let latest = rememberTask(startRes);
        const t0 = Date.now();
        const MAX_POLL_SECONDS = 600;
        let hitPollLimit = false;
        let lastQueueSig = null;
        const updateBusyStatus = (text) => {
          state.busyText = text;
          const busyTextEl = document.getElementById("agentBusyText");
          if (busyTextEl) {
            busyTextEl.textContent = text;
          } else {
            render({ preserveScroll: true });
          }
        };
        while (
          latest &&
          (latest.status === "in_progress" || (latest.agent_job && latest.agent_job.status === "running")) &&
          state.runningTaskId === task.id
        ) {
          const serverSec = latest.agent_job && typeof latest.agent_job.elapsed_sec === "number"
            ? latest.agent_job.elapsed_sec
            : 0;
          const sec = Math.max(1, serverSec, Math.round((Date.now() - t0) / 1000));
          noteAgentLiveClock(latest);
          const qSig = latest && latest.agent_job
            ? [Boolean(latest.agent_job.queued), latest.agent_job.queue_position || 0, latest.agent_job.queue_size || 0].join(":")
            : "";
          if (qSig !== lastQueueSig) {
            const hadBadge = document.querySelector(`[data-queue-badge="${task.id}"]`);
            const nowQueued = isAgentJobQueued(latest);
            lastQueueSig = qSig;
            if (Boolean(hadBadge) !== nowQueued || (hadBadge && nowQueued)) {
              // Бейдж «В очереди» в списке слева и в шапке чата должен появиться/исчезнуть/сменить позицию.
              render({ preserveScroll: true });
            }
          }
          syncAgentQueueUi(task.id);
          updateBusyStatus(agentLiveText(task.id));
          if (sec >= MAX_POLL_SECONDS) {
            hitPollLimit = true;
            break;
          }
          await new Promise((r2) => setTimeout(r2, 750));
          if (state.runningTaskId !== task.id) break;
          const prevStatusSig = latest ? [latest.status, latest.agent_job && latest.agent_job.status].join(":") : "";
          latest = await refreshSingleTask(task.id);
          const nextStatusSig = latest ? [latest.status, latest.agent_job && latest.agent_job.status].join(":") : "";
          if (nextStatusSig !== prevStatusSig && state.runningTaskId === task.id) {
            // Статус задачи изменился: перерисовываем список слева и шапку чата, не дожидаясь клика пользователя.
            render({ preserveScroll: true });
          }
        }
        const runSiteId = task.site_id != null ? task.site_id : state.activeSiteId;
        if (!isSameSite(runSiteId, state.activeSiteId)) {
          // Пользователь ушёл на другой сайт: не трогаем его чат, только сообщаем о фоновой задаче.
          const bgName = siteNameById(runSiteId);
          const bgDone = !(latest && (latest.status === "in_progress" || (latest.agent_job && latest.agent_job.status === "running")));
          // Итог работы агента показывает наблюдатель статусов (observeAgentNotice), без дубля.
          if (bgDone) showBrowserNotification("Агент завершил работу", "Задача на сайте «" + (bgName || "другом") + "» завершила работу агента.");
          return;
        }
        await loadServerState(state.activeSiteId, task.id);
        const updated = getActiveTask();
        if (updated && updated.agent_job && updated.agent_job.status === "stopped") {
          return;
        }
        if (hitPollLimit && updated && updated.status === "in_progress") {
          toast("Агент работает дольше 10 минут. Нажмите «Остановить» или дождитесь завершения.", "error");
        } else if (updated && updated.status === "review") {
          state.previewTab = "after";
          if (updated.files && updated.files.length) {
            const htmlF = updated.files.find((f) => f.endsWith(".html"));
            if (htmlF) state.previewFile = htmlF;
          }
          // Уведомление «Агент подготовил изменения, можно проверить результат» показывает наблюдатель статусов.
          showBrowserNotification("Агент подготовил предложение", "Задача «" + (updated.title || updated.source_message || ("#" + updated.id)) + "» ждёт вашей проверки.");
        } else if (updated && updated.agent_job && (updated.agent_job.status === "error" || updated.agent_job.status === "timeout")) {
          if (isAgentNoChangeMessage(updated.agent_job.error)) {
            toast("Изменения не требуются: " + updated.agent_job.error, "info");
          } else {
            // Уведомление «Агенту не удалось завершить правку, подробности в чате» показывает наблюдатель статусов.
            showBrowserNotification("Агенту нужно ваше внимание", updated.agent_job.error || "Ошибка запуска агента.");
          }
        }
      });
    } finally {
      agentLaunchPending.delete(launchId);
      state.runningTaskId = null;
    }
  }

  function getAttemptExtraFiles(task, att) {
    const declared = Array.isArray(task?.files)
      ? task.files.map((f) => String(f || "").trim()).filter(Boolean)
      : [];
    if (!declared.length) return [];
    const declaredSet = new Set(declared);
    const fromOut = Array.isArray(att?.out_of_scope_files) ? att.out_of_scope_files : [];
    const fromChanged = Array.isArray(att?.changed_files) ? att.changed_files : [];
    const extra = [];
    for (const f of [...fromOut, ...fromChanged]) {
      const clean = String(f || "").trim();
      if (clean && !declaredSet.has(clean) && !extra.includes(clean)) extra.push(clean);
    }
    return extra;
  }

  function openExtraFilesConfirmModal(task, attNum, extraFiles) {
    const name = task.title || task.source_message || "Без названия";
    const listHtml = (extraFiles || []).map((f) => `<li><code>${esc(f)}</code></li>`).join("");
    const declaredList = (Array.isArray(task.files) && task.files.length)
      ? task.files.map((f) => `<code>${esc(f)}</code>`).join(", ")
      : "не указаны";
    openModal({
      title: "Подтвердите изменение файлов вне карточки",
      bodyHtml: `
        <div style="font-size:13.5px;line-height:1.5">
          <div class="alert-box warn" style="margin-bottom:10px">
            <b>Внимание:</b> попытка №${esc(attNum)} для «${esc(name)}» затрагивает файлы, которых нет в списке карточки задачи.
          </div>
          <div style="margin-bottom:6px"><b>Файлы в карточке:</b> ${declaredList}</div>
          <div style="margin-bottom:6px"><b>Лишние файлы (вне карточки):</b></div>
          <ul style="margin:0 0 10px 18px;padding:0">${listHtml}</ul>
          <div>Если вы проверили diff и уверены, что эти изменения нужны, подтвердите применение.</div>
        </div>
      `,
      footHtml: `
        <button type="button" class="btn btn-outline btn-sm" id="cancelExtraFilesAcceptBtn">Отмена</button>
        <button type="button" class="btn btn-danger-outline btn-sm" id="confirmExtraFilesAcceptBtn">Подтвердить и принять с лишними файлами</button>
      `,
    });
    const cancelBtn = $("#cancelExtraFilesAcceptBtn");
    const confirmBtn = $("#confirmExtraFilesAcceptBtn");
    if (cancelBtn) cancelBtn.onclick = closeModal;
    if (confirmBtn) {
      confirmBtn.onclick = async () => {
        closeModal();
        await withBusy(`Применяю правку «${name}»...`, async () => {
          await api(`/api/tasks/${task.id}/attempts/${attNum}/accept`, {
            method: "POST",
            body: JSON.stringify({ comment: "", confirm_extra_files: true }),
          });
          previewHtmlCache.clear();
          state.previewTab = "after";
          await loadServerState(state.activeSiteId, task.id);
          toast(`Правка «${name}» применена к сайту`, "success");
        });
      };
    }
  }

  async function handleAcceptAttempt(task, attNum) {
    const name = task.title || task.source_message || "Без названия";
    const att = (task.attempts || []).find((a) => a.number === attNum);
    const extraFiles = getAttemptExtraFiles(task, att);
    if (extraFiles.length > 0) {
      openExtraFilesConfirmModal(task, attNum, extraFiles);
      return;
    }
    confirmAction({
      title: "Применить правку",
      message: `Применить попытку №${attNum} для «${name}» к сайту «${getActiveSite()?.name || "выбранный сайт"}»? Текущая версия сайта изменится.`,
      confirmLabel: "Применить правку",
      danger: false,
      onConfirm: () => withBusy(`Применяю правку «${name}»...`, async () => {
        try {
          await api(`/api/tasks/${task.id}/attempts/${attNum}/accept`, {
            method: "POST",
            body: JSON.stringify({ comment: "" }),
          });
        } catch (err) {
          if (err && err.status === 409 && err.data && err.data.needs_extra_files_confirm) {
            openExtraFilesConfirmModal(task, attNum, err.data.extra_files || []);
            return;
          }
          throw err;
        }
        previewHtmlCache.clear();
        state.previewTab = "after";
        await loadServerState(state.activeSiteId, task.id);
        toast(`Правка «${name}» применена к сайту`, "success");
      }),
    });
  }

  async function handleRejectAttempt(task, attNum, rerun) {
    if (state.busy) return;
    const comment = state.rejectComment.trim();
    if (!comment && rerun) {
      toast("Напишите комментарий, что нужно исправить", "error");
      return;
    }
    const updated = await withBusy("Отклоняю попытку...", async () => {
      try {
        return rememberTask(await api(`/api/tasks/${task.id}/attempts/${attNum}/reject`, {
          method: "POST",
          body: JSON.stringify({ comment, rerun: false }),
        }));
      } catch (error) {
        const fresh = await refreshSingleTask(task.id).catch(() => null);
        const decision = fresh?.attempts?.find((attempt) => attempt.number === attNum)?.decision;
        if (decision === "rejected") return fresh;
        throw error;
      }
    });
    if (!updated) return;
    state.showRejectBox = false;
    state.rejectComment = "";
    render({ preserveScroll: true });
    if (rerun && updated.status === "rejected") {
      await handleConfirmAndRun(updated);
    } else if (!rerun) {
      toast("Попытка отклонена", "info");
    }
  }

  async function handleRollbackTask(task) {
    if (!task) return;
    const hashNote = task.accepted_commit_hash ? ` (версия <code>${esc(task.accepted_commit_hash)}</code>)` : "";
    openModal({
      title: "Откатить принятую правку?",
      bodyHtml: `
        <div style="font-size:13.5px;line-height:1.5">
          <div style="margin-bottom:8px"><b>Задача:</b> ${esc(task.title || ("#" + task.id))}${hashNote}</div>
          Изменения этой задачи будут отменены на живом сайте новым коммитом.
          Если позже были приняты непересекающиеся правки в других местах, они сохранятся.
          При конфликте откат остановится без потери данных.
        </div>
      `,
      footHtml: `
        <button type="button" class="btn btn-outline btn-sm" id="cancelRollbackBtn">Отмена</button>
        <button type="button" class="btn btn-danger-outline btn-sm" id="confirmRollbackBtn">Откатить правку</button>
      `,
      onMount: () => {
        document.getElementById("cancelRollbackBtn").onclick = closeModal;
        document.getElementById("confirmRollbackBtn").onclick = async () => {
          closeModal();
          await withBusy("Откатываю принятую правку...", async () => {
            await api(`/api/tasks/${task.id}/rollback`, {
              method: "POST",
              body: JSON.stringify({}),
            });
            previewHtmlCache.clear();
            state.previewTab = "before";
            await loadServerState(state.activeSiteId, task.id);
            toast("Правка откачена, живая версия сайта обновлена", "success");
          });
        };
      },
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

  async function handleSubmitQuestionAnswers(task, extraComposerText = "") {
    if (!task || state.busy) return;
    const answers = collectQuestionAnswers(task, extraComposerText);
    if (!answers.length) {
      toast("Введите ответ хотя бы на один уточняющий вопрос", "error");
      const firstInp = document.querySelector("[data-q-input]");
      if (firstInp) firstInp.focus();
      return;
    }
    const consumedComposer = Boolean(String(extraComposerText || "").trim());
    await withBusy("Учитываю ответы в карточке...", async () => {
      await api(`/api/tasks/${task.id}/answer`, {
        method: "POST",
        body: JSON.stringify({ ...buildApiPayload(), answers }),
      });
      clearTaskQuestionDrafts(task.id);
      if (consumedComposer) state.composerText = "";
      await loadServerState(state.activeSiteId, task.id);
      const updated = getActiveTask();
      const left = Array.isArray(updated && updated.unresolved_critical_questions) ? updated.unresolved_critical_questions.length : 0;
      if (left > 0) {
        toast(`Ответы учтены, но агент задал ещё уточнения (${left})`, "info");
      } else {
        toast("Карточка обновлена с учётом ответов", "success");
      }
    });
  }

  function renderCardListRowsHtml(items, attrName, placeholder) {
    const list = (Array.isArray(items) && items.length) ? items : [""];
    return list.map((item) => `
      <div class="card-list-row">
        <input type="text" class="input" ${attrName}="1" value="${esc(item)}" placeholder="${esc(placeholder)}" />
        <button type="button" class="card-list-del" data-list-del="1" title="Удалить" aria-label="Удалить">×</button>
      </div>
    `).join("");
  }

  function renderCardEditorHtml(task, formId = "cardEditForm", showCancel = true) {
    const checks = Array.isArray(task.acceptance_checks) ? task.acceptance_checks : [];
    const openQs = Array.isArray(task.unresolved_critical_questions) ? task.unresolved_critical_questions : [];
    return `
      <form id="${esc(formId)}" style="display:flex;flex-direction:column;gap:10px;border-top:1px solid var(--border);padding-top:10px">
        <div class="card-fields-grid">
          <div class="field" style="margin:0"><label>Название</label><input class="input" name="title" value="${esc(task.title)}" placeholder="Короткое название задачи" /></div>
          <div class="field" style="margin:0"><label>Страница</label><input class="input" name="page" value="${esc(task.page)}" placeholder="Например, index.html" /></div>
        </div>
        <div class="field" style="margin:0"><label>Что изменить</label><textarea class="textarea" rows="2" name="change" placeholder="Подробно опишите правку">${esc(task.change)}</textarea></div>
        <div class="field" style="margin:0"><label>Ожидаемый результат</label><textarea class="textarea" rows="2" name="expected_result" placeholder="Как должно выглядеть после правки">${esc(task.expected_result)}</textarea></div>
        <div class="field" style="margin:0">
          <label>Критерии приёмки (минимум один)</label>
          <div class="card-list-editor" data-criteria-list="1">
            ${renderCardListRowsHtml(checks, "data-criteria-input", "Например, кнопка стала зелёной и открывает форму")}
          </div>
          <button type="button" class="btn btn-outline btn-xs" data-add-criteria="1" style="margin-top:6px;align-self:flex-start">+ Добавить критерий</button>
        </div>
        <div class="field" style="margin:0">
          <label>Открытые вопросы</label>
          <div class="card-list-editor" data-openq-list="1">
            ${openQs.length ? renderCardListRowsHtml(openQs, "data-openq-input", "Уточняющий вопрос") : ""}
          </div>
          <button type="button" class="btn btn-outline btn-xs" data-add-openq="1" style="margin-top:6px;align-self:flex-start">+ Добавить вопрос</button>
        </div>
        <div class="card-validation-err hidden" data-card-err="1" role="alert"></div>
        <label class="check-row" style="margin:2px 0"><input type="checkbox" name="human_confirmed" ${task.human_confirmed ? "checked" : ""} /><span>Подтверждаю карточку задачи</span></label>
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <button type="submit" class="btn btn-green btn-sm">Сохранить карточку</button>
          ${showCancel ? '<button type="button" class="btn btn-outline btn-sm" id="cancelCardEdit">Отмена</button>' : ""}
        </div>
      </form>
    `;
  }

  function bindCardEditorForm(formEl, task, onSaved) {
    if (!formEl) return;
    const errBox = formEl.querySelector("[data-card-err]");
    const clearErr = () => {
      if (errBox) { errBox.textContent = ""; errBox.classList.add("hidden"); }
    };
    const showErr = (msg) => {
      if (errBox) { errBox.textContent = msg; errBox.classList.remove("hidden"); }
    };
    const bindDelButtons = (container) => {
      if (!container) return;
      container.querySelectorAll("[data-list-del]").forEach((btn) => {
        btn.onclick = () => {
          const row = btn.closest(".card-list-row");
          if (row) row.remove();
          clearErr();
        };
      });
      container.querySelectorAll("input").forEach((inp) => {
        inp.oninput = clearErr;
      });
    };
    const appendRow = (container, attrName, placeholder) => {
      if (!container) return;
      const row = document.createElement("div");
      row.className = "card-list-row";
      row.innerHTML = `<input type="text" class="input" ${attrName}="1" value="" placeholder="${esc(placeholder)}" /><button type="button" class="card-list-del" data-list-del="1" title="Удалить" aria-label="Удалить">×</button>`;
      container.appendChild(row);
      bindDelButtons(container);
      const inp = row.querySelector("input");
      if (inp) inp.focus();
    };

    const critList = formEl.querySelector("[data-criteria-list]");
    const qList = formEl.querySelector("[data-openq-list]");
    bindDelButtons(critList);
    bindDelButtons(qList);

    const addCritBtn = formEl.querySelector("[data-add-criteria]");
    if (addCritBtn) addCritBtn.onclick = () => appendRow(critList, "data-criteria-input", "Критерий приёмки");
    const addQBtn = formEl.querySelector("[data-add-openq]");
    if (addQBtn) addQBtn.onclick = () => appendRow(qList, "data-openq-input", "Уточняющий вопрос");

    formEl.onsubmit = async (e) => {
      e.preventDefault();
      clearErr();
      const title = formEl.querySelector('[name="title"]').value.trim();
      const page = formEl.querySelector('[name="page"]').value.trim();
      const change = formEl.querySelector('[name="change"]').value.trim();
      const expected = formEl.querySelector('[name="expected_result"]').value.trim();
      const checks = Array.from(formEl.querySelectorAll("[data-criteria-input]"))
        .map((el) => el.value.trim())
        .filter(Boolean);
      const openQs = Array.from(formEl.querySelectorAll("[data-openq-input]"))
        .map((el) => el.value.trim())
        .filter(Boolean);
      const humanConfirmed = formEl.querySelector('[name="human_confirmed"]').checked;

      if (!checks.length) {
        showErr("Добавьте хотя бы один критерий приёмки.");
        const firstInp = formEl.querySelector("[data-criteria-input]");
        if (firstInp) firstInp.focus();
        return;
      }

      await withBusy("Сохраняю карточку...", async () => {
        await api(`/api/tasks/${task.id}`, {
          method: "PUT",
          body: JSON.stringify({
            title,
            page,
            change,
            expected_result: expected,
            acceptance_checks: checks,
            unresolved_critical_questions: openQs,
            human_confirmed: humanConfirmed,
          }),
        });
        state.showCardEditorMap[task.id] = false;
        await loadServerState(state.activeSiteId, task.id);
        toast("Карточка задачи сохранена", "success");
        if (onSaved) onSaved();
      });
    };
  }

  function openTaskCardModal(task) {
    if (!task) {
      toast("Сначала выберите задачу в чате", "info");
      return;
    }
    openModal({
      title: "Карточка задачи" + (task.source_message_id ? " · " + task.source_message_id : ""),
      wide: true,
      bodyHtml: `
        <div style="font-size:12.5px;color:var(--text-muted);margin-bottom:8px">
          <b>Исходное сообщение:</b> ${formatSourceMessageHtml(task.source_message || "")}
        </div>
        ${renderCardEditorHtml(task, "modalCardEditForm", false)}
      `,
      footHtml: '<button type="button" class="btn btn-outline btn-sm" id="closeTaskCardModalBtn">Закрыть</button>',
      onMount: () => {
        const closeBtn = document.getElementById("closeTaskCardModalBtn");
        if (closeBtn) closeBtn.onclick = closeModal;
        const formEl = document.getElementById("modalCardEditForm");
        bindCardEditorForm(formEl, task, () => closeModal());
      },
    });
  }

  // ===== RENDER: AUTH =====
  function renderAuth() {
    const isReg = state.authTab === "register";
    return `
      <div class="auth-page" data-scroll-key="auth-page">
        <header class="auth-header">
          <div class="brand">
            <div class="brand-mark"><img class="brand-logo-img" src="/favicon.svg?v=2" alt="" aria-hidden="true" draggable="false" /></div>
            <div>
              <div class="brand-title">Site4Sites</div>
              <div class="brand-sub">Агент правок сайтов</div>
            </div>
          </div>
        </header>

        <main class="auth-main">
          <section class="auth-card">
            <h1>${isReg ? "Создайте аккаунт" : "Добро пожаловать"}</h1>
            <p class="auth-lead">${isReg ? "Зарегистрируйтесь, чтобы начать работать с сайтами" : "Войдите или создайте аккаунт, чтобы работать с сайтами и правками"}</p>

            <div class="seg-tabs" role="tablist" aria-label="Вход или регистрация">
              <button type="button" class="seg-tab ${!isReg ? "active" : ""}" id="tabLogin" role="tab" aria-selected="${!isReg ? "true" : "false"}">Войти</button>
              <button type="button" class="seg-tab ${isReg ? "active" : ""}" id="tabRegister" role="tab" aria-selected="${isReg ? "true" : "false"}">Создать аккаунт</button>
            </div>

            <form id="authForm" novalidate>
              ${isReg ? `
                <div class="field">
                  <label for="authName">Имя</label>
                  <input id="authName" class="input${(state.authFieldErrors && state.authFieldErrors.name) ? " is-invalid" : ""}"${(state.authFieldErrors && state.authFieldErrors.name) ? " aria-invalid=\"true\"" : ""} placeholder="Как к вам обращаться" autocomplete="name" maxlength="80" value="${esc(state.authFormName)}" />
                </div>
              ` : ""}

              <div class="field">
                <label for="authEmail">Электронная почта</label>
                <input id="authEmail" type="email" class="input${(state.authFieldErrors && state.authFieldErrors.email) ? " is-invalid" : ""}"${(state.authFieldErrors && state.authFieldErrors.email) ? " aria-invalid=\"true\"" : ""} placeholder="name@example.com" autocomplete="email" value="${esc(state.authFormEmail)}" />
              </div>

              <div class="field">
                <label for="authPass">Пароль</label>
                <div class="input-wrap">
                  <input id="authPass" type="${state.showPass1 ? "text" : "password"}" class="input with-eye${(state.authFieldErrors && state.authFieldErrors.pass) ? " is-invalid" : ""}"${(state.authFieldErrors && state.authFieldErrors.pass) ? " aria-invalid=\"true\"" : ""} placeholder="${isReg ? "Не менее 8 символов" : "Введите пароль"}" autocomplete="${isReg ? "new-password" : "current-password"}" value="${esc(state.authFormPass)}" />
                  <button type="button" class="eye-btn" id="togglePass1" aria-pressed="${state.showPass1 ? "true" : "false"}" aria-label="${state.showPass1 ? "Скрыть пароль" : "Показать пароль"}">${state.showPass1 ? ICONS.eyeOff : ICONS.eye}</button>
                </div>
              </div>

              ${isReg ? `
                <div class="field">
                  <label for="authPass2">Повторите пароль</label>
                  <div class="input-wrap">
                    <input id="authPass2" type="${state.showPass2 ? "text" : "password"}" class="input with-eye${(state.authFieldErrors && state.authFieldErrors.pass2) ? " is-invalid" : ""}"${(state.authFieldErrors && state.authFieldErrors.pass2) ? " aria-invalid=\"true\"" : ""} placeholder="Введите пароль ещё раз" autocomplete="new-password" value="${esc(state.authFormPass2)}" />
                    <button type="button" class="eye-btn" id="togglePass2" aria-pressed="${state.showPass2 ? "true" : "false"}" aria-label="${state.showPass2 ? "Скрыть повтор пароля" : "Показать повтор пароля"}">${state.showPass2 ? ICONS.eyeOff : ICONS.eye}</button>
                  </div>
                </div>
                <label class="check-row">
                  <input type="checkbox" id="authAgree" class="${(state.authFieldErrors && state.authFieldErrors.agree) ? "is-invalid" : ""}" ${state.authFormAgree ? "checked" : ""} />
                  <span>Я принимаю <button type="button" class="link-btn" data-legal="terms">условия использования</button> и <button type="button" class="link-btn" data-legal="privacy">политику конфиденциальности</button></span>
                </label>
              ` : ""}

              ${state.authError ? `<div class="form-error" role="alert">${esc(state.authError)}</div>` : ""}

              <button type="submit" class="btn btn-green btn-full" ${state.authSubmitting ? "disabled" : ""}>${state.authSubmitting ? "Подождите..." : (isReg ? "Создать аккаунт" : "Войти")}</button>
            </form>

            ${state.demoLoginEnabled ? `<button type="button" class="btn btn-outline btn-full" id="btnGuestLogin" ${state.authSubmitting ? "disabled" : ""}>Войти в демо</button><p class="auth-lead demo-login-note">Откроется ваша учебная копия сайта «Центр „Открытый город“».</p>` : ""}


          </section>

          <aside class="auth-aside">
            <div class="safety-banner">
              <div class="safety-shield">${ICONS.shieldCheck}</div>
              <div>Изменения сайта только после вашего подтверждения</div>
            </div>

            <div class="mockup-window">
              <div class="mockup-dots"><span></span><span></span><span></span></div>
              <div class="mockup-body">
                <div>
                  <div class="mockup-headrow"><div class="mockup-title">Ваш сайт</div><span class="mockup-page-label">— продолжение вашего замысла</span></div>
                  <div class="mockup-highlight">
                    <div class="mockup-slogan">Попросили. ИИ собрал. Вы одобрили.</div>
                  </div>
                  <div class="mockup-cta">Принять!</div>
                </div>
                <div class="mockup-ai-badge">✦ Правка от ИИ</div>
                <div class="mockup-art">
                  <div class="builder-visual" aria-label="Блоки страницы собираются в сайт">
                    <span class="builder-piece builder-piece-heading"></span>
                    <span class="builder-piece builder-piece-copy"></span>
                    <span class="builder-piece builder-piece-photo"></span>
                    <span class="builder-piece builder-piece-button"></span>
                    <span class="builder-piece builder-piece-qwen" aria-label="Qwen"><span class="builder-qwen-star">✦</span><span>Qwen</span></span>
                    <span class="builder-spark builder-spark-one">✦</span>
                    <span class="builder-spark builder-spark-two">✦</span>
                  </div>
                </div>
              </div>
              <div class="mockup-cards"><div>Удобно</div><div>Быстро</div><div>Под контролем</div></div>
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
        <button type="button" class="menu-item desk-only" data-nav="sites">${ICONS.layers}<span>Мои сайты</span></button>
        <button type="button" class="menu-item" data-nav="profile">${ICONS.user}<span>Профиль</span></button>
        <button type="button" class="menu-item desk-only" data-nav="settings">${ICONS.settings}<span>Настройки</span></button>
        <button type="button" class="menu-item" data-profile-action="switch">${ICONS.user}<span>Сменить профиль</span></button>
        <button type="button" class="menu-item danger" data-profile-action="logout">${ICONS.logout}<span>Выйти</span></button>
      </div>
    `;
  }

  function renderAnimatedSelect(id, value, options, label, className = "", style = "", wrapperClass = "") {
    const list = Array.isArray(options) ? options : [];
    const selected = list.find((option) => String(option.value) === String(value)) || list[0] || { value: "", label: "" };
    return `
      <div class="animated-select ${wrapperClass}" style="${style}">
        <button type="button" class="animated-select-trigger ${className}" id="${esc(id)}" value="${esc(selected.value)}" data-value="${esc(selected.value)}"
          aria-label="${esc(label)}" aria-haspopup="listbox" aria-expanded="false" aria-controls="${esc(id)}Menu">
          <span class="animated-select-value">${esc(selected.label)}</span>${ICONS.chevronDown}
        </button>
        <div class="animated-select-menu" id="${esc(id)}Menu" role="listbox" aria-label="${esc(label)}">
          ${list.map((option) => {
            const active = String(option.value) === String(selected.value);
            return `<button type="button" class="animated-select-option ${active ? "active" : ""}" role="option"
              aria-selected="${active ? "true" : "false"}" data-select-owner="${esc(id)}" data-select-value="${esc(option.value)}">
              <span>${esc(option.label)}</span>${active ? '<span class="animated-select-check" aria-hidden="true">✓</span>' : ""}
            </button>`;
          }).join("")}
        </div>
      </div>
    `;
  }

  function closeAnimatedSelect(wrapper) {
    if (!wrapper) return;
    wrapper.classList.remove("is-open");
    const trigger = wrapper.querySelector(".animated-select-trigger");
    if (trigger) trigger.setAttribute("aria-expanded", "false");
  }

  function setAnimatedSelectValue(id, value) {
    const trigger = document.getElementById(id);
    const wrapper = trigger && trigger.closest(".animated-select");
    if (!trigger || !wrapper) return false;
    const options = Array.from(wrapper.querySelectorAll(".animated-select-option"));
    const option = options.find((item) => item.dataset.selectValue === String(value));
    if (!option) return false;
    trigger.dataset.value = String(value);
    trigger.value = String(value);
    const text = trigger.querySelector(".animated-select-value");
    if (text) text.textContent = option.querySelector("span").textContent;
    options.forEach((item) => {
      const active = item === option;
      item.classList.toggle("active", active);
      item.setAttribute("aria-selected", active ? "true" : "false");
      const check = item.querySelector(".animated-select-check");
      if (active && !check) item.insertAdjacentHTML("beforeend", '<span class="animated-select-check" aria-hidden="true">✓</span>');
      else if (!active && check) check.remove();
    });
    return true;
  }

  function setAnimatedSelectOptions(id, options, selectedValue) {
    const trigger = document.getElementById(id);
    const wrapper = trigger && trigger.closest(".animated-select");
    const menu = wrapper && wrapper.querySelector(".animated-select-menu");
    if (!trigger || !wrapper || !menu) return false;
    const list = Array.isArray(options) ? options : [];
    const selected = list.find((option) => String(option.value) === String(selectedValue)) || list[0] || { value: "", label: "" };
    trigger.dataset.value = String(selected.value);
    trigger.value = String(selected.value);
    const text = trigger.querySelector(".animated-select-value");
    if (text) text.textContent = selected.label;
    menu.innerHTML = list.map((option) => {
      const active = String(option.value) === String(selected.value);
      return `<button type="button" class="animated-select-option ${active ? "active" : ""}" role="option"
        aria-selected="${active ? "true" : "false"}" data-select-owner="${esc(id)}" data-select-value="${esc(option.value)}">
        <span>${esc(option.label)}</span>${active ? '<span class="animated-select-check" aria-hidden="true">✓</span>' : ""}
      </button>`;
    }).join("");
    bindAnimatedSelectOptions(wrapper, trigger, menu);
    return true;
  }

  function bindAnimatedSelectOptions(wrapper, trigger, menu) {
    menu.querySelectorAll(".animated-select-option").forEach((option) => {
      option.onclick = () => {
        const id = option.dataset.selectOwner;
        const value = option.dataset.selectValue;
        setAnimatedSelectValue(id, value);
        closeAnimatedSelect(wrapper);
        window.setTimeout(() => {
          if (id === "previewFileSel") {
            closePickerMenu();
            state.previewFile = value;
            if (isHtmlPageFile(value)) state.previewLastHtml = value;
            state.previewNavigation = null;
            state.previewNonce = Date.now();
            render();
          } else if (id === "previewWidthSel") {
            closePickerMenu();
            if (value === "code") {
              if (isHtmlPageFile(state.previewFile)) state.previewLastHtml = state.previewFile;
              state.previewCodeView = true;
              state.pickerActive = false;
              codeViewCache.clear();
              state.previewNonce = Date.now();
            } else {
              leaveCodeView();
              state.previewWidth = value === "375" ? "375" : "full";
            }
            render();
          } else if (id === "setPreviewWidth" && state.settingsDraft) {
            state.settingsDraft.previewWidth = value;
            syncSettingsSaveBar();
          } else if (id === "setLang" && state.settingsDraft) {
            state.settingsDraft.language = value;
            syncSettingsSaveBar();
          }
        }, 170);
      };
      option.onkeydown = (event) => {
        if (event.key === "Escape") {
          event.preventDefault();
          event.stopPropagation();
          closeAnimatedSelect(wrapper);
          trigger.focus();
        } else if (event.key === "ArrowDown" || event.key === "ArrowUp") {
          event.preventDefault();
          const options = Array.from(menu.querySelectorAll(".animated-select-option"));
          const current = options.indexOf(option);
          const next = Math.max(0, Math.min(options.length - 1, current + (event.key === "ArrowDown" ? 1 : -1)));
          options[next]?.focus();
        } else if (event.key === "Home" || event.key === "End") {
          event.preventDefault();
          const options = Array.from(menu.querySelectorAll(".animated-select-option"));
          if (options.length) options[event.key === "Home" ? 0 : options.length - 1].focus();
        }
      };
    });
  }

  let animatedSelectOutsideBound = false;
  function bindAnimatedSelects() {
    document.querySelectorAll(".animated-select").forEach((wrapper) => {
      const trigger = wrapper.querySelector(".animated-select-trigger");
      const menu = wrapper.querySelector(".animated-select-menu");
      if (!trigger || !menu) return;
      trigger.onclick = () => {
        const shouldOpen = !wrapper.classList.contains("is-open");
        document.querySelectorAll(".animated-select.is-open").forEach(closeAnimatedSelect);
        if (!shouldOpen) return;
        wrapper.classList.add("is-open");
        trigger.setAttribute("aria-expanded", "true");
      };
      trigger.onkeydown = (event) => {
        if (event.key === "Escape" && wrapper.classList.contains("is-open")) {
          event.preventDefault();
          event.stopPropagation();
          closeAnimatedSelect(wrapper);
          return;
        }
        if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
        event.preventDefault();
        if (!wrapper.classList.contains("is-open")) trigger.click();
        const options = menu.querySelectorAll(".animated-select-option");
        if (options.length) options[event.key === "ArrowUp" ? options.length - 1 : 0].focus();
      };
      bindAnimatedSelectOptions(wrapper, trigger, menu);
    });
    if (!animatedSelectOutsideBound) {
      document.addEventListener("pointerdown", (event) => {
        if (event.target.closest && event.target.closest(".animated-select")) return;
        document.querySelectorAll(".animated-select.is-open").forEach(closeAnimatedSelect);
      });
      document.addEventListener("keydown", (event) => {
        if (event.key !== "Escape") return;
        const openSelects = document.querySelectorAll(".animated-select.is-open");
        if (!openSelects.length) return;
        event.preventDefault();
        openSelects.forEach((w) => {
          closeAnimatedSelect(w);
          const tr = w.querySelector(".animated-select-trigger");
          if (tr) tr.focus();
        });
      });
      animatedSelectOutsideBound = true;
    }
  }

  function closeProfileMenuSmooth() {
    if (!state.profileMenuOpen) return;
    const menu = document.querySelector(".profile-menu");
    const reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!menu || reduced) {
      state.profileMenuOpen = false;
      render({ preserveScroll: true });
      return;
    }
    if (menu.classList.contains("is-closing")) return;
    menu.classList.add("is-closing");
    clearTimeout(menu._s4sCloseTimer);
    menu._s4sCloseTimer = setTimeout(() => {
      if (!state.profileMenuOpen) return;
      state.profileMenuOpen = false;
      render({ preserveScroll: true });
    }, 170);
  }

  function closeExamplesSmooth() {
    if (!state.examplesOpen) return;
    const pop = document.querySelector(".examples-popover");
    const reduced = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const finish = () => {
      if (!state.examplesOpen) return;
      state.examplesOpen = false;
      const feed = document.getElementById("chatFeed");
      const atBottom = !feed || (feed.scrollHeight - feed.scrollTop - feed.clientHeight) < 48;
      render({ preserveScroll: true, scrollChatToBottom: atBottom });
    };
    if (!pop || reduced) {
      finish();
      return;
    }
    if (pop.classList.contains("is-closing")) return;
    pop.classList.add("is-closing");
    clearTimeout(pop._s4sCloseTimer);
    pop._s4sCloseTimer = setTimeout(finish, 170);
  }

  function renderAvatar(sizeClass = "") {
    const p = state.profile || { name: "Пользователь" };
    if (p.avatar) {
      return `<div class="avatar ${sizeClass}"><img src="${esc(p.avatar)}" alt="" /></div>`;
    }
    return `<div class="avatar ${sizeClass}">${esc(initials(p.name))}</div>`;
  }

  // Автор пользовательского сообщения: берём данные автора задачи, если сервер их отдал, иначе текущего пользователя.
  function getMessageAuthor(task) {
    const p = state.profile || { name: "Пользователь" };
    const a = task && task.author && typeof task.author === "object" ? task.author : null;
    if (a && (a.name || a.id != null)) {
      const isMe = a.id != null && p.id != null && Number(a.id) === Number(p.id);
      return {
        name: a.name || (isMe ? p.name : "Пользователь"),
        avatar: a.avatar || (isMe ? p.avatar : "") || "",
      };
    }
    return { name: p.name, avatar: p.avatar || "" };
  }

  function renderAuthorAvatar(author) {
    if (author && author.avatar) {
      return `<div class="avatar" title="${esc(author.name)}"><img src="${esc(author.avatar)}" alt="" /></div>`;
    }
    return `<div class="avatar" title="${esc((author && author.name) || "")}">${esc(initials(author && author.name))}</div>`;
  }

  function isSameSite(a, b) {
    return a == null || b == null || Number(a) === Number(b);
  }

  // ===== STANDARD SIDEBAR (for My Sites, Settings, Empty Workspace) =====
  function renderStandardSidebar(mode = "nav") {
    const p = state.profile || { name: "Пользователь" };
    const navIndexes = { workspace: 0, sites: 1, profile: 2, settings: 3 };
    const navIndex = navIndexes[state.route] ?? 0;
    return `
      <aside class="sidebar" data-scroll-key="sidebar">
        <button type="button" class="brand brand-home-btn" data-brand-home="1" aria-label="Site4Sites">
          <div class="brand-mark sm"><img class="brand-logo-img" src="/favicon.svg?v=2" alt="" aria-hidden="true" draggable="false" /></div>
          <div>
            <div class="brand-title" style="font-size:15px">Site4Sites</div>
            <div class="brand-sub">Агент правок сайтов</div>
          </div>
        </button>

        <div class="profile-trigger">
          <button type="button" class="profile-btn" id="profileTriggerBtn">
            ${renderAvatar()}
            <span class="profile-name">${esc(p.name)}</span>
            <span>${ICONS.chevronDown}</span>
          </button>
          ${renderProfileMenu(false)}
        </div>

        ${mode === "empty" ? `
          <nav class="nav-list" style="--nav-active-index:${navIndex};margin-bottom:10px">
            <button type="button" class="nav-item ${state.route === "workspace" ? "active" : ""}" data-nav="workspace">${ICONS.home}<span>Обзор</span></button>
            <button type="button" class="nav-item ${state.route === "sites" ? "active" : ""}" data-nav="sites">${ICONS.layers}<span>Мои сайты</span></button>
            <button type="button" class="nav-item ${state.route === "profile" ? "active" : ""}" data-nav="profile">${ICONS.user}<span>Профиль</span></button>
            <button type="button" class="nav-item ${state.route === "settings" ? "active" : ""}" data-nav="settings">${ICONS.settings}<span>Настройки</span></button>
          </nav>
          <button type="button" class="btn btn-repo-cta btn-sm btn-full" id="btnConnectSiteSide">+ Подключить сайт</button>
          <div class="sidebar-section-title">Мои сайты</div>
          <div class="sidebar-empty">
            ${ICONS.monitor}
            <span>Сайтов пока нет</span>
          </div>
          <div class="sidebar-footer">
            <div class="sandbox-pill">${ICONS.lock}<span>Изолированная песочница</span></div>
            <div class="footer-btns">
              <button type="button" class="btn btn-outline btn-xs" id="btnOpenReport" title="Панель статистики">${ICONS.chart}<span>Статистика</span></button>
              <button type="button" class="btn btn-outline btn-xs" id="btnOpenClientReport" title="Отчёт для заказчика">${ICONS.file || ICONS.list}<span>Отчёт</span></button>
            </div>
          </div>
        ` : `
          <nav class="nav-list" style="--nav-active-index:${navIndex}">
            <button type="button" class="nav-item ${state.route === "workspace" ? "active" : ""}" data-nav="workspace">${ICONS.home}<span>Обзор</span></button>
            <button type="button" class="nav-item ${state.route === "sites" ? "active" : ""}" data-nav="sites">${ICONS.layers}<span>Мои сайты</span></button>
            <button type="button" class="nav-item ${state.route === "profile" ? "active" : ""}" data-nav="profile">${ICONS.user}<span>Профиль</span></button>
            <button type="button" class="nav-item ${state.route === "settings" ? "active" : ""}" data-nav="settings">${ICONS.settings}<span>Настройки</span></button>
          </nav>
        `}
      </aside>
    `;
  }

  // ===== MOBILE TOPBAR & BOTTOM NAV (visible only on <=1100px) =====
  function renderMobileTopbar(showPreviewTrigger = false) {
    const task = getActiveTask();
    const hasReview = Boolean(task && task.status === "review");
    return `
      <header class="mob-topbar">
        <button type="button" class="mob-icon-btn" id="btnMobTopMenu" aria-label="Открыть меню">
          <span class="mob-hamb"><i></i><i></i><i></i></span>
        </button>
        <button type="button" class="mob-brand-btn" data-brand-home="1" aria-label="Site4Sites">
          <span class="mob-brand-mark"><img class="brand-logo-img" src="/favicon.svg?v=2" alt="" aria-hidden="true" draggable="false" /></span>
          <span class="mob-brand-name">Site4Sites</span>
        </button>
        <div class="mob-topbar-right">
          ${showPreviewTrigger ? `
            <button type="button" class="mob-preview-btn ${state.mobilePreviewOpen ? "active" : ""}" id="btnMobPreviewToggle" aria-label="Предпросмотр сайта" title="Предпросмотр сайта">
              ${ICONS.previewEye}
              <span class="mob-preview-label">Предпросмотр</span>
              ${hasReview ? '<span class="mob-preview-dot"></span>' : ""}
            </button>
          ` : ""}
          <div class="mob-profile-wrap">
            <button type="button" class="mob-avatar-btn" id="btnMobProfileTrigger" aria-label="Профиль">
              ${renderAvatar()}
            </button>
            ${state.profileMenuOpen ? renderProfileMenu(false) : ""}
          </div>
        </div>
      </header>
    `;
  }

  function renderMobileBottomNav() {
    return `
      <nav class="mob-bottom-nav" aria-label="Основная навигация">
        <button type="button" class="mob-nav-item ${state.route === "workspace" ? "active" : ""}" data-nav="workspace">
          ${ICONS.home}<span>Рабочая зона</span>
        </button>
        <button type="button" class="mob-nav-item ${state.route === "sites" ? "active" : ""}" data-nav="sites">
          ${ICONS.layers}<span>Мои сайты</span>
        </button>
        <button type="button" class="mob-nav-item ${state.route === "settings" ? "active" : ""}" data-nav="settings">
          ${ICONS.settings}<span>Настройки</span>
        </button>
      </nav>
    `;
  }

  // ===== RENDER: EMPTY WORKSPACE (Mockup 3) =====
  function renderEmptyWorkspace() {
    const firstName = String((state.profile && state.profile.name) || "Пользователь").split(/\s+/)[0];
    return `
      <div class="shell shell-mobile-ready" data-scroll-key="shell">
        ${renderMobileTopbar(true)}
        ${renderStandardSidebar("empty")}

        <section class="chat-col">
          <div class="col-head">
            <div class="col-head-left">
              <button type="button" class="btn btn-outline btn-xs mobile-menu-btn" id="btnMobileMenu" aria-label="Открыть меню">☰ Меню</button>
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

        <section class="preview-col ${state.mobilePreviewOpen ? "mob-open" : ""}" data-scroll-key="preview-col">
          <div class="col-head">
            <div class="col-head-left">
              <button type="button" class="btn btn-outline btn-xs mob-preview-close" id="btnMobPreviewClose">← В чат</button>
              ${ICONS.monitor}
              <div class="col-head-title">Предпросмотр сайта</div>
            </div>
          </div>
          <div class="preview-tabs">
            <button type="button" class="preview-tab" disabled>До</button>
            <button type="button" class="preview-tab" disabled>После</button>
          </div>
          <div class="preview-stage" data-scroll-key="preview-stage">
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
        ${renderMobileBottomNav()}
      </div>
    `;
  }

  // ===== RENDER: ACTIVE WORKSPACE (Mockup 7) =====
  const responseSeconds = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 1 });
  function renderResponseTime(ms) {
    if (!Number.isFinite(ms) || ms < 0) return "";
    const elapsed = ms < 100 ? "менее 0,1" : responseSeconds.format(ms / 1000);
    return `<div class="response-time">Ответ за ${elapsed} с</div>`;
  }

  // Те же обязательные проверки, при провале которых сервер отклоняет принятие (HTTP 422).
  const BLOCKING_CHECK_PREFIXES = ["css_structure", "js_syntax", "price_integrity:", "preserve_cards:", "menu_link:"];
  function blockingFailedChecks(att) {
    const checks = Array.isArray(att && att.auto_checks) ? att.auto_checks : [];
    return checks.filter((c) => c && c.status === "fail" && BLOCKING_CHECK_PREFIXES.some((p) => String(c.id || "").startsWith(p)));
  }

  function renderProposalCard(task, att, isLatest) {
    const checks = Array.isArray(att.auto_checks) ? att.auto_checks : [];
    const notes = Array.isArray(att.reviewer_notes) ? att.reviewer_notes : [];
    const filesLabel = (att.changed_files && att.changed_files.length)
      ? att.changed_files.join(", ")
      : ((task.files && task.files.length) ? task.files.join(", ") : "index.html");
    const timing = (task.audit_log || []).find((event) =>
      event.event_type === "attempt_ready" && event.details?.attempt === att.number);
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

    const extraFiles = getAttemptExtraFiles(task, att);
    const extraFilesBannerHtml = extraFiles.length
      ? `<div class="alert-box warn" style="margin:8px 14px 10px">
           <b>Файлы вне карточки задачи:</b> ${extraFiles.map((f) => `<code>${esc(f)}</code>`).join(", ")}. При принятии потребуется отдельное подтверждение.
         </div>`
      : "";
    const reviewerModes = new Set(notes.map((n) => (n && typeof n === "object" ? n.mode : "")).filter(Boolean));
    const reviewerTitle = reviewerModes.has("ollama")
      ? "Ревьюер (Ollama):"
      : (reviewerModes.has("api") ? "Ревьюер (API):" : (reviewerModes.has("rules") ? "Ревьюер (правила):" : "Ревьюер:"));
    const notesHtml = notes.length
      ? `<div style="padding:8px 14px;border-top:1px solid var(--border);font-size:12px;color:var(--text-secondary)">
           <b>${reviewerTitle}</b> ${notes.map((n) => esc(typeof n === "string" ? n : (n.message || n.text || JSON.stringify(n)))).join(" · ")}
         </div>`
      : "";

    let actionsHtml = "";
    if (isLatest && task.status === "review" && att.decision === "pending") {
      actionsHtml = `
        <div class="proposal-actions">
          <button type="button" class="btn btn-green" id="btnAcceptAttempt" ${state.busy || blockingFailedChecks(att).length ? "disabled" : ""} ${blockingFailedChecks(att).length ? `title="Не пройдена обязательная проверка: ${esc(blockingFailedChecks(att)[0].title)}. Отклоните попытку или попросите агента исправить."` : ""}>${ICONS.check}<span>Принять</span></button>
          <button type="button" class="btn btn-outline" id="btnToggleReject" ${state.busy ? "disabled" : ""}>Отклонить</button>
          <button type="button" class="btn btn-ghost btn-sm" id="btnOpenManual"${agentLockAttrs(isTaskAgentWorking(task))}>Ручной агент</button>
        </div>
        ${blockingFailedChecks(att).length ? `<div class="alert-box danger accept-blocked-note" style="margin:0 14px 10px">Принять нельзя: не пройдена обязательная проверка «${esc(blockingFailedChecks(att)[0].title)}». Отклоните попытку или попросите агента исправить.</div>` : ""}
        ${state.showRejectBox ? `
          <div class="reject-box">
            <label for="rejectCommentInput" style="font-weight:600;font-size:12.5px">Комментарий агенту, что исправить</label>
            <textarea id="rejectCommentInput" class="textarea" rows="2" placeholder="Например: оставь ссылку прежней и не меняй другие кнопки">${esc(state.rejectComment)}</textarea>
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <button type="button" class="btn btn-blue btn-sm" id="btnRejectRerun" ${state.busy ? "disabled" : ""}>Отклонить и запустить попытку №${att.number + 1}</button>
              <button type="button" class="btn btn-outline btn-sm" id="btnRejectOnly" ${state.busy ? "disabled" : ""}>Только отклонить</button>
            </div>
          </div>
        ` : ""}
      `;
    } else if (isLatest && task.status === "accepted") {
      actionsHtml = `
        <div class="proposal-actions">
          <button type="button" class="btn btn-outline" id="btnRollbackTask" ${state.busy ? "disabled" : ""}>${ICONS.rollback}<span>Откатить</span></button>
          <div class="rollback-hint">Отменить эту правку<br/>на живом сайте${task.accepted_commit_hash ? ` (${esc(task.accepted_commit_hash)})` : ""}</div>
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
          ${renderResponseTime(timing?.details?.response_ms)}

          <div class="proposal-card">
            <div class="proposal-head">
              <div class="proposal-head-title">${ICONS.code}<span>Предложение агента · ${esc(filesLabel)}</span></div>
              <button type="button" class="btn btn-ghost btn-xs" data-toggle-diff="${esc(diffKey)}">${showDiff ? "Скрыть изменения" : "Показать изменения"}</button>
            </div>
            ${extraFilesBannerHtml}
            ${checksHtml ? `<ul class="proposal-checks">${checksHtml}</ul>` : ""}
            ${notesHtml}
            ${showDiff ? renderDiffHtml(att.diff) : ""}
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

  function getPresetTasks() {
    // Шаблоны кейса показываем там, где кейс доступен: на учебном сайте или если сервер отдал сообщения T1-T8.
    const site = getActiveSite();
    const dbPresets = state.tasks.some((t) => /^T\d+$/i.test(String(t.source_message_id || "").trim()));
    const demoStudyCopy = Boolean(site && (/^open-city-[a-f0-9]+\.local$/i.test(String(site.domain || "")) || (isDemoSession() && String(site.description || "").trim() === "Учебный сайт")));
    if (dbPresets || (site && site.slug === "open-city") || demoStudyCopy) return CASE_PRESET_MESSAGES;
    return [];
  }

  function formatTaskPreviewText(rawText) {
    const raw = String(rawText || "").trim();
    if (!raw) return "";
    if (raw.startsWith("Конструктор сайтов:")) {
      const firstLine = raw.split("\n")[0].replace(/^Конструктор сайтов:\s*/, "");
      return "Конструктор: " + firstLine;
    }
    const noHtml = raw.replace(/\n?HTML:\s*<[\s\S]*$/i, "").trim();
    const mInline = noHtml.match(/^Элемент:\s*[^\n]+?на странице\s+([^,\n]+?)(?:,\s*текст:\s*"([^"]*)")?\.\s*([\s\S]*)$/);
    if (mInline && mInline[3].trim()) return mInline[3].trim();
    const lines = noHtml.replace(CHAT_IMAGE_MARKER_RE, "🖼 изображение").split("\n").filter((l) => !/^Элемент:\s*/.test(l.trim()));
    return (lines.join(" ").trim() || noHtml);
  }

  const CHAT_IMAGE_MARKER_RE = /\[Изображение:\s*(assets\/uploads\/[A-Za-z0-9_\-]+\.(?:png|jpe?g|webp|gif))\s*\|\s*([^\]]*)\]/gi;

  function isUploadableImage(file) {
    const name = String((file && file.name) || "");
    return /\.(png|jpe?g|webp|gif)$/i.test(name);
  }

  function chatImageUrl(relPath, site) {
    const s = site || getActiveSite();
    if (!s || !s.slug) return "";
    return "/site/s/" + encodeURIComponent(s.slug) + "/live/" + String(relPath).split("/").map(encodeURIComponent).join("/");
  }

  function isSafeUploadPath(relPath) {
    const p = String(relPath || "");
    return p.startsWith("assets/uploads/") && !p.includes("..") && /^assets\/uploads\/[A-Za-z0-9_\-]+\.(png|jpe?g|webp|gif)$/i.test(p);
  }

  function renderChatImageHtml(relPath, name, site) {
    if (!isSafeUploadPath(relPath)) return esc("[Изображение: " + relPath + (name ? " | " + name : "") + "]");
    const url = chatImageUrl(relPath, site);
    if (!url) return esc("[Изображение: " + (name || relPath) + "]");
    const label = String(name || "").trim() || relPath.split("/").pop();
    return '<a class="chat-image-link" href="' + esc(url) + '" target="_blank" rel="noopener" title="' + esc(label + " — открыть в полном размере") + '">' +
      '<img class="chat-image-thumb" src="' + esc(url) + '" alt="' + esc(label) + '" loading="lazy"></a>' +
      '<span class="chat-image-name">🖼 ' + esc(label) + '</span>';
  }

  function replaceImageMarkersInEscaped(escapedHtml, site) {
    return String(escapedHtml || "").replace(CHAT_IMAGE_MARKER_RE, (full, relPath, name) => {
      const decode = (v) => String(v).replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&amp;/g, "&");
      return '<span class="chat-image-block">' + renderChatImageHtml(decode(relPath), decode(name).trim(), site) + "</span>";
    });
  }

  function formatSourceMessageHtml(rawText, site) {
    return replaceImageMarkersInEscaped(esc(String(rawText || "")).replace(/\n/g, "<br/>"), site);
  }

  function revokeAttachmentPreview(att) {
    if (att && att.previewUrl && typeof URL !== "undefined" && URL.revokeObjectURL) {
      try { URL.revokeObjectURL(att.previewUrl); } catch (_) {}
      att.previewUrl = "";
    }
  }

  function stripConstructorSelectorPrefix(line) {
    // Селектор в строке правки сам может быть в квадратных скобках: 2. [[data-nm-block="id"]] Изменён текст.
    // Снимаем внешнюю обёртку [...], считая вложенные скобки, а не обрезая до первой ].
    const text = String(line || "");
    const m = text.match(/^(\d+\.\s*)\[/);
    if (!m) return text;
    const openAt = m[1].length;
    let depth = 0;
    let quote = "";
    for (let i = openAt; i < text.length; i++) {
      const ch = text[i];
      if (quote) {
        if (ch === "\\") {
          i += 1;
          continue;
        }
        if (ch === quote) quote = "";
        continue;
      }
      if (ch === '"' || ch === "'") {
        quote = ch;
        continue;
      }
      if (ch === "[") depth += 1;
      else if (ch === "]") {
        depth -= 1;
        if (depth === 0) return m[1] + text.slice(i + 1).replace(/^\s+/, "");
      }
    }
    return text;
  }

  function formatUserMessageHtml(rawText) {
    const raw = String(rawText || "").trim();
    if (!raw) return "";

    if (raw.startsWith("Конструктор сайтов:")) {
      const lines = raw.split("\n").map((l) => l.trim()).filter(Boolean);
      const header = lines[0].replace(/^Конструктор сайтов:\s*/, "");
      const items = lines.slice(1)
        .filter((l) => l !== "Список изменений:")
        .map((l) => stripConstructorSelectorPrefix(l));
      const listHtml = items.length
        ? '<ul style="margin:6px 0 0 18px;padding:0;display:flex;flex-direction:column;gap:3px">' +
          items.map((it) => `<li>${esc(it)}</li>`).join("") +
          "</ul>"
        : "";
      return `<div><strong>Правки из конструктора</strong>: ${esc(header)}</div>${listHtml}`;
    }

    const noHtml = raw.replace(/\n?HTML:\s*<[\s\S]*$/i, "").trim();
    let elemPage = "";
    let elemText = "";
    let promptText = "";

    const mPrefix = noHtml.match(/^Элемент:\s*[^\n]+?на странице\s+([^,\n]+?)(?:,\s*текст:\s*"([^"]*)")?\.?\s*([\s\S]*)$/);
    if (mPrefix) {
      elemPage = (mPrefix[1] || "").trim();
      elemText = (mPrefix[2] || "").trim();
      promptText = (mPrefix[3] || "").trim();
    } else {
      const mLine = noHtml.match(/(?:^|\n)Элемент:\s*[^\n]+?на странице\s+([^,\n]+?)(?:,\s*текст:\s*"([^"]*)")?\.?\s*$/);
      if (mLine) {
        elemPage = (mLine[1] || "").trim();
        elemText = (mLine[2] || "").trim();
        promptText = noHtml.slice(0, mLine.index).trim();
      }
    }

    if (elemPage) {
      const shortElem = elemText.length > 72 ? elemText.slice(0, 72) + "…" : elemText;
      const badge = `<div style="font-size:12px;opacity:.85;margin-top:${promptText ? "6px" : "0"}">Элемент на ${esc(elemPage)}${shortElem ? `: «${esc(shortElem)}»` : ""}</div>`;
      return (promptText ? `<div>${replaceImageMarkersInEscaped(esc(promptText).replace(/\n/g, "<br/>"))}</div>` : "") + badge;
    }

    return replaceImageMarkersInEscaped(esc(raw).replace(/\n/g, "<br/>"));
  }

  function renderInlineChatError() {
    if (!state.chatError) return "";
    return `
      <div class="alert-box danger" id="chatInlineError" role="alert" style="display:flex;align-items:center;gap:10px;justify-content:space-between;flex-wrap:wrap;margin-top:10px">
        <span>${esc(state.chatError)}</span>
        <button type="button" class="btn btn-outline btn-xs" id="btnDismissChatError">Скрыть</button>
      </div>
    `;
  }

  function renderTaskChat(task, site) {
    const hasPresets = getPresetTasks().length > 0;
    if (!task) {
      // Незавершённая отправка/работа показывается только в чате того сайта, где она была запущена.
      const pendingHere = Boolean(state.pendingUserMessage) && isSameSite(state.pendingUserMessageSiteId, site && site.id);
      const busyHere = Boolean(state.busy) && isSameSite(state.busySiteId, site && site.id);
      if (pendingHere || busyHere) {
        const p = state.profile || { name: "Пользователь" };
        let pendingHtml = "";
        if (pendingHere) {
          pendingHtml += `
            <div class="msg-block">
              ${renderAvatar()}
              <div class="msg-content">
                <div class="msg-meta">
                  <span class="msg-author">${esc(p.name)}</span>
                  <span class="msg-time">Новый запрос</span>
                </div>
                <div class="bubble user">${formatUserMessageHtml(state.pendingUserMessage)}</div>
              </div>
            </div>
          `;
        }
        if (busyHere) {
          pendingHtml += `
            <div class="alert-box info" id="agentBusyBanner" style="display:flex;align-items:center;gap:10px;justify-content:space-between;flex-wrap:wrap">
              <div style="display:flex;align-items:center;gap:10px">
                <span class="spinner"></span>
                <span id="agentBusyText">${esc(state.busyText || "Работаю...")}</span>
              </div>
            </div>
          `;
        }
        return pendingHtml + renderInlineChatError();
      }
      return `
        ${renderInlineChatError()}
        <div class="empty-welcome">
          <h2>Выберите правку или опишите новую</h2>
          <p>${hasPresets ? "Можно написать сообщение внизу или открыть готовый пример T1–T8." : "Напишите сообщение внизу, что нужно поменять на сайте."}</p>
          ${hasPresets ? '<button type="button" class="btn btn-blue btn-sm" id="btnQuickExamplesEmpty">Открыть примеры T1–T8</button>' : ""}
        </div>
      `;
    }

    const p = getMessageAuthor(task);
    const gate = task.gate || { can_handover: false, reasons: [] };
    const unresolved = Array.isArray(task.unresolved_critical_questions) ? task.unresolved_critical_questions : [];
    const attempts = Array.isArray(task.attempts) ? task.attempts : [];
    const hasOutOfScope = Boolean(task.out_of_scope_warning);
    const editOpen = Boolean(state.showCardEditorMap[task.id]);
    const agentWorking = isTaskAgentWorking(task);
    const runLocked = Boolean(state.busy) || agentWorking;
    const clarification = (task.audit_log || []).find((event) =>
      ["clarified", "card_updated", "task_declined"].includes(event.event_type));
    const clarificationTime = renderResponseTime(clarification?.details?.response_ms);


    let bodyBlocks = "";

    // User message
    bodyBlocks += `
      <div class="msg-block">
        ${renderAuthorAvatar(p)}
        <div class="msg-content">
          <div class="msg-meta">
            <span class="msg-author">${esc(p.name)}</span>
            <span class="msg-time">${esc(shortTime(task.created_at))}</span>
          </div>
          <div class="bubble user">${formatUserMessageHtml(task.source_message)}</div>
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
            ${clarificationTime}
          </div>
        </div>
      `;
    } else if (attempts.length === 0 || task.status === "draft" || task.status === "confirmed") {
      const answeredCount = Array.isArray(task.answers) ? task.answers.length : 0;
      const questionsHtml = unresolved.map((q, idx) => {
        const draftVal = state.questionDrafts[task.id + ":" + idx] || "";
        return `
        <div class="question-item">
          <div style="flex:1">
            <div style="font-weight:600;margin-bottom:6px">${idx + 1}. ${esc(q)}</div>
            <div style="display:flex;gap:6px;align-items:center">
              <textarea class="input q-answer-input" rows="1" data-q-input="${idx}" placeholder="Ответ заказчика..." ${state.busy ? "disabled" : ""}>${esc(draftVal)}</textarea>
              ${window.NMVoice ? window.NMVoice.renderButtonHtml('data-q-mic="' + idx + '"', "Голосовой ввод ответа", "sm") : ""}
            </div>
          </div>
        </div>
      `;
      }).join("") + (unresolved.length > 0 ? `
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-top:8px">
          <button type="button" class="btn btn-blue btn-sm" id="btnSubmitAllAnswers" ${state.busy ? "disabled" : ""}>Отправить ответы</button>
          <span style="font-size:12px;color:var(--text-muted)">Заполните ответы выше и нажмите кнопку или отправку внизу</span>
        </div>
      ` : "");

      const cardEditorHtml = editOpen && !agentWorking ? renderCardEditorHtml(task, "cardEditForm", true) : "";

      const canQuickRun = unresolved.length === 0 && !hasOutOfScope && Boolean(task.title && task.change && task.expected_result);

      bodyBlocks += `
        <div class="msg-block">
          <div class="ai-avatar">AI</div>
          <div class="msg-content">
            <div class="msg-meta">
              <span class="msg-author">Чат сайта «${esc(site.name)}»</span>
              ${taskStatusBadgeHtml(task)}
            </div>

            <div class="gate-card">
              ${hasOutOfScope ? `
                <div class="alert-box danger">
                  <b>Выход за рамки задачи:</b> ${esc(task.out_of_scope_warning)}
                </div>
              ` : ""}

              ${unresolved.length > 0 ? `
                <div class="alert-box warn">
                  <b>Передача агенту остановлена.</b> ${answeredCount > 0 ? `Прошлые ответы учтены, но агенту всё ещё нужно уточнить (${unresolved.length}):` : `Нужно уточнить у заказчика (${unresolved.length}):`}
                </div>
                ${questionsHtml}
              ` : (task.title ? `
                <div style="font-size:13px">
                  <div><b>Карточка:</b> ${esc(task.title)}</div>
                  ${task.page ? `<div style="color:var(--text-muted);font-size:12px;margin-top:2px">Страница: ${esc(task.page)}</div>` : ""}
                  ${task.change ? `<div style="color:var(--text-secondary);margin-top:3px">${esc(task.change)}</div>` : ""}
                  ${(task.acceptance_checks && task.acceptance_checks.length) ? `<div style="color:var(--text-muted);font-size:12px;margin-top:4px">Критерии приёмки: ${task.acceptance_checks.length}</div>` : ""}
                </div>
              ` : `
                <div style="color:var(--text-secondary);font-size:13px">Нажмите «Уточнить агентом», чтобы разобрать сообщение в карточку задачи.</div>
              `)}

              ${clarificationTime}

              ${cardEditorHtml}

              <div class="proposal-actions" style="margin-top:2px">
                ${!task.title ? `<button type="button" class="btn btn-blue btn-sm" id="btnClarifyTask" ${state.busy ? "disabled" : ""}>Уточнить агентом</button>` : ""}
                ${canQuickRun ? `
                  <button type="button" class="btn btn-green btn-sm" id="btnConfirmAndRun"${agentLockAttrs(runLocked)}>Подтвердить и запустить агента</button>
                  <button type="button" class="btn btn-outline btn-sm" id="btnRunSimError"${agentLockAttrs(runLocked)}>Запуск с ошибкой (демо)</button>
                ` : ""}
                ${hasOutOfScope ? `
                  <button type="button" class="btn btn-danger-outline btn-sm" id="btnDeclineTask" ${state.busy ? "disabled" : ""}>Оформить отказ</button>
                ` : ""}
                <button type="button" class="btn btn-ghost btn-sm" id="btnToggleCardEditor"${agentLockAttrs(agentWorking)}>${editOpen ? "Скрыть карточку" : "Редактировать карточку"}</button>
                ${gate.can_handover ? `<button type="button" class="btn btn-ghost btn-sm" id="btnOpenManual"${agentLockAttrs(agentWorking)}>Ручной агент</button>` : ""}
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

    const agentBannerLiveId = state.runningTaskId
      || (task && (task.status === "in_progress" || (task.agent_job && task.agent_job.status === "running")) ? task.id : null);
    if (agentBannerLiveId && task && Number(task.id) === Number(agentBannerLiveId)) noteAgentLiveClock(task);
    const agentBannerQueued = Boolean(agentBannerLiveId && isAgentJobQueued(
      (task && Number(task.id) === Number(agentBannerLiveId) ? task : null)
      || state.tasks.find((x) => Number(x.id) === Number(agentBannerLiveId))
    ));
    if (state.busy) {
      const stopId = state.runningTaskId || (task && task.status === "in_progress" ? task.id : null);
      bodyBlocks += `
        <div class="alert-box info${agentBannerQueued ? " agent-queued" : ""}" id="agentBusyBanner" style="display:flex;align-items:center;gap:10px;justify-content:space-between;flex-wrap:wrap">
          <div style="display:flex;align-items:center;gap:10px">
            <span class="spinner"></span>
            <span id="agentBusyText"${agentBannerLiveId ? ` data-agent-live="${agentBannerLiveId}"` : ""}>${esc(agentBannerLiveId ? agentLiveText(agentBannerLiveId) : (state.busyText || "Работаю..."))}</span>
          </div>
          ${stopId ? `<button type="button" class="btn btn-outline btn-xs" id="btnStopAgent" data-stop-task="${stopId}">Остановить</button>` : ""}
        </div>
      `;
    } else if (task && task.status === "in_progress") {
      noteAgentLiveClock(task);
      bodyBlocks += `
        <div class="alert-box info${isAgentJobQueued(task) ? " agent-queued" : ""}" id="agentBusyBanner" style="display:flex;align-items:center;gap:10px;justify-content:space-between;flex-wrap:wrap">
          <div style="display:flex;align-items:center;gap:10px">
            <span class="spinner"></span>
            <span id="agentBusyText" data-agent-live="${task.id}">${esc(agentLiveText(task.id))}</span>
          </div>
          <button type="button" class="btn btn-outline btn-xs" id="btnStopAgent" data-stop-task="${task.id}">Остановить</button>
        </div>
      `;
    } else if (task && task.agent_job && (task.agent_job.status === "error" || task.agent_job.status === "timeout") && isAgentNoChangeMessage(task.agent_job.error)) {
      const infoReason = task.agent_job.error || "";
      const canRetry = task.status === "confirmed" || task.status === "rejected";
      bodyBlocks += `
        <div class="alert-box info agent-nochange-banner" id="agentErrorBanner" role="status" style="display:flex;align-items:center;gap:10px;justify-content:space-between;flex-wrap:wrap">
          <div>
            <strong>Изменения не требуются:</strong> ${esc(infoReason)}
          </div>
          ${canRetry ? `<button type="button" class="btn btn-outline btn-xs" id="btnRetryAgent" data-retry-task="${task.id}">Повторить</button>` : ""}
        </div>
      `;
    } else if (task && task.agent_job && (task.agent_job.status === "error" || task.agent_job.status === "timeout")) {
      const errReason = task.agent_job.error || "Не удалось завершить запуск агента.";
      const canRetry = task.status === "confirmed" || task.status === "rejected";
      bodyBlocks += `
        <div class="alert-box danger" id="agentErrorBanner" style="display:flex;align-items:center;gap:10px;justify-content:space-between;flex-wrap:wrap">
          <div>
            <strong>${esc(task.agent_job.stage || "Ошибка агента")}:</strong> ${esc(errReason)}
          </div>
          ${canRetry ? `<button type="button" class="btn btn-outline btn-xs" id="btnRetryAgent" data-retry-task="${task.id}">Повторить</button>` : ""}
        </div>
      `;
    }

    if (!state.busy && task.status === "rejected" && !["error", "timeout"].includes(task.agent_job?.status)) {
      bodyBlocks += `
        <div class="alert-box info" role="status">
          Попытка отклонена. Комментарий сохранён в истории задачи.
          <button type="button" class="btn btn-outline btn-xs" id="btnRetryAgent" data-retry-task="${task.id}">Запустить новую попытку</button>
        </div>
      `;
    }
    bodyBlocks += renderInlineChatError();
    return bodyBlocks;
  }

  function renderWorkspace() {
    const site = getActiveSite();
    if (!site || !state.onboarded) {
      return renderEmptyWorkspace();
    }

    const task = getActiveTask();
    const chatTasks = applyTaskListView(state.tasks.filter((t) => t.in_chat || t.id === state.activeTaskId));
    const codeView = isCodeViewActive();
    const previewFileList = codeView ? previewCodeFilesFor(state.previewTab, task) : previewFilesFor(state.previewTab, task);
    state.previewFile = codeView ? previewCodeFileFor(state.previewTab, task) : previewPageFor(state.previewTab, task);
    if (isHtmlPageFile(state.previewFile)) state.previewLastHtml = state.previewFile;

    // Preview URL logic
    const lastAtt = task && task.attempts && task.attempts.length
      ? task.attempts[task.attempts.length - 1]
      : null;
    const iframeSrc = getPreviewUrls().activeUrl;
    const vtInfo = state.versionTree || {};
    const verSuffix = vtInfo.current_head
      ? ` (${vtInfo.current_branch || "main"} · ${vtInfo.current_head})`
      : "";

    const previewFootText = previewFootTextFor(task, lastAtt, verSuffix);

    const railSitesHtml = state.sites.map((s) => `
      <button type="button" class="rail-site ${s.id === site.id ? "active" : ""}" data-select-site="${s.id}" title="${esc(s.name)}">
        <span class="rail-site-ico">${ICONS.building}</span>
        <span class="rail-site-label">${esc(s.name)}</span>
      </button>
    `).join("");

    const taskSeqById = buildTaskSeqMap(state.tasks.filter((t) => t.in_chat || t.id === state.activeTaskId));
    const tasksListHtml = chatTasks.map((t) => {
      const seq = taskSeqById.get(Number(t.id)) || 0;
      const taskTitle = t.title || t.source_message_id || ("Правка #" + t.id);
      const searchHay = [taskTitle, formatTaskPreviewText(t.source_message), t.source_message || "", statusLabel(t.status), t.status || ""].join(" ");
      return `
      <button type="button" class="task-row ${task && t.id === task.id ? "active" : ""}" data-select-task="${t.id}" data-task-seq="${seq}" data-task-search="${esc(searchHay)}" title="${esc((t.title || t.source_message_id || ("Правка #" + t.id)) + (formatTaskPreviewText(t.source_message) ? " — " + formatTaskPreviewText(t.source_message) : ""))}">
        <span class="task-row-num" title="Правка №${seq}">#${seq}</span>
        <span class="task-row-body">
          <span class="task-row-top">
            <span class="task-row-name">${esc(t.title || t.source_message_id || ("Правка #" + t.id))}</span>
            <span class="task-row-time">${esc(shortTime(t.updated_at || t.created_at))}</span>
          </span>
          <span class="task-row-sub">
            <span class="task-row-desc">${esc(formatTaskPreviewText(t.source_message))}</span>
            ${taskStatusBadgeHtml(t)}
          </span>
        </span>
      </button>
    `;
    }).join("");

    const presetTasks = getPresetTasks();
    const hasPresets = presetTasks.length > 0;
    const examplesHtml = (state.examplesOpen && hasPresets) ? `
      <div class="examples-popover" data-scroll-key="examples-popover">
        <div style="font-weight:700;font-size:12px;padding:4px 8px;color:var(--text-muted)">Готовые сообщения кейса (T1–T8)</div>
        ${presetTasks.map((t) => `
          <button type="button" class="example-row" data-preset-template="${esc(t.id)}" title="Подставить этот текст в поле сообщения">
            <span class="example-id">${esc(t.id)}</span>
            <span style="flex:1">
              <span>${esc(t.message)}</span>
            </span>
          </button>
        `).join("")}
      </div>
    ` : "";

    return `
      <div class="shell shell-mobile-ready ${state.builderActive ? "builder-open" : ""}" data-scroll-key="shell">
        ${renderMobileTopbar(true)}
        <nav class="site-rail" aria-label="Сайты и навигация">
          <button type="button" class="brand-mark sm rail-home-btn" data-brand-home="1" title="Site4Sites" aria-label="Site4Sites"><img class="brand-logo-img" src="/favicon.svg?v=2" alt="" aria-hidden="true" draggable="false" /></button>
          <div class="profile-trigger">
            <button type="button" style="border:none;background:none;padding:0" id="profileTriggerBtn" title="Профиль">
              ${renderAvatar()}
            </button>
            ${renderProfileMenu(true)}
          </div>
          <div class="rail-divider" aria-hidden="true"></div>
          <div class="rail-sites" data-scroll-key="rail-sites">${railSitesHtml}</div>
          <button type="button" class="rail-add" id="btnRailAddSite" title="Подключить сайт" aria-label="Подключить сайт"><span class="rail-add-symbol" aria-hidden="true">+</span></button>
          <div class="rail-bottom">
            <button type="button" class="rail-ico-btn" data-nav="sites" title="Мои сайты">${ICONS.layers}</button>
            <button type="button" class="rail-ico-btn" data-nav="profile" title="Профиль">${ICONS.user}</button>
            <button type="button" class="rail-ico-btn" data-nav="settings" title="Настройки">${ICONS.settings}</button>
          </div>
        </nav>

        <aside class="tasks-col" id="tasksCol"${state.tasksColWidth ? ` style="width:${Math.max(TASKS_COL_MIN_WIDTH, Math.min(TASKS_COL_MAX_WIDTH, state.tasksColWidth))}px"` : ""}>
          <div class="tasks-col-pinned" id="tasksColPinned">
            <button type="button" class="task-row" id="btnCurrentVersionRow" title="${esc("Текущая версия" + (vtInfo.current_head ? " · " + (vtInfo.current_branch || "main") + " · " + vtInfo.current_head : " · живая версия сайта"))}">
              <span class="task-row-ico">${ICONS.globe}</span>
              <span class="task-row-body">
                <span class="task-row-top">
                  <span class="task-row-name">Текущая версия</span>
                </span>
                <span class="task-row-sub">
                  <span class="task-row-desc">${vtInfo.current_head ? esc((vtInfo.current_branch || "main") + " · " + vtInfo.current_head) : "Живая версия сайта"}</span>
                  <span class="status-badge live">живая</span>
                </span>
              </span>
            </button>

            ${renderTaskListSearch()}
            ${renderTaskListFilters()}
            <button type="button" class="new-task-btn" id="btnNewTask">+ Новая правка</button>
          </div>

          <div class="tasks-list" data-scroll-key="tasks-list">
            ${chatTasks.length ? "" : '<div class="task-filter-empty">Нет правок по этому фильтру</div>'}
            ${tasksListHtml}
            <div class="task-filter-empty" id="taskSearchEmpty" hidden></div>
          </div>

          <div class="tasks-col-foot">
            <div class="sandbox-pill">${ICONS.lock}<span>Изолированная песочница</span></div>
            <div class="footer-btns">
              <button type="button" class="btn btn-outline btn-xs" id="btnOpenReport" title="Панель статистики">${ICONS.chart}<span>Статистика</span></button>
              <button type="button" class="btn btn-outline btn-xs" id="btnOpenClientReport" title="Отчёт для заказчика">${ICONS.file || ICONS.list}<span>Отчёт</span></button>
            </div>
          </div>
        </aside>

        <div class="tasks-resizer" id="tasksResizer" title="Потяните, чтобы изменить ширину списка правок" role="separator" aria-orientation="vertical" aria-label="Изменить ширину левого меню"></div>
        <section class="chat-col">
          <div class="col-head">
            <div class="col-head-left">
              <button type="button" class="btn btn-outline btn-xs mobile-menu-btn" id="btnMobileMenu" aria-label="Открыть меню">☰ Меню</button>
              <span style="color:var(--blue)">${ICONS.globe}</span>
              <div style="min-width:0">
                <div class="col-head-title" title="${esc(site.name)}">${esc(site.name)}</div>
              </div>
            </div>
            <div class="col-head-actions">
              ${task ? `<button type="button" class="btn btn-outline btn-xs" id="btnOpenTaskCard">${ICONS.file || ICONS.list}<span>Карточка</span></button>` : ""}
              <details class="workspace-action-menu">
                <summary class="btn btn-outline btn-xs" aria-label="Действия сайта">⋯</summary>
                <div class="workspace-action-items">
              ${site.repository ? '<button type="button" class="btn btn-outline btn-xs" id="btnSyncRepository">Обновить из Git</button>' : ""}
              ${site.repository ? '<button type="button" class="btn btn-outline btn-xs" id="btnPublishRepository">Выгрузить в Git</button>' : ""}
              <button type="button" class="btn btn-outline btn-xs" id="btnOpenAudit">${ICONS.list}<span>Журнал</span></button>
              <button type="button" class="btn btn-outline btn-xs" id="btnOpenTree">${ICONS.branch}<span>Версии</span></button>
              <button type="button" class="btn btn-outline btn-xs mob-only" id="btnMobQuickReport" title="Панель статистики">${ICONS.chart}<span>Статистика</span></button>
              <button type="button" class="btn btn-outline btn-xs mob-only" id="btnMobQuickClientReport" title="Отчёт для заказчика">${ICONS.file || ICONS.list}<span>Отчёт</span></button>
              <button type="button" class="btn btn-outline btn-xs" id="btnOpenApi">${ICONS.code}<span>API</span></button>
                </div>
              </details>
            </div>
          </div>

          <div class="chat-feed" id="chatFeed" data-scroll-key="chat-feed">
            ${renderTaskChat(task, site)}
          </div>

          <div class="composer-wrap">
            ${examplesHtml}
            ${state.pickedElement ? `
              <div class="picker-chip" id="pickedElementChip">
                <div class="picker-chip-body">
                  <div class="picker-chip-top">
                    <span class="picker-chip-tag" title="${esc(state.pickedElement.selector)}">${esc(formatPickedTagRu(state.pickedElement.tag))}</span>
                    <span class="picker-chip-page">${esc(state.pickedElement.page === "index.html" ? "Главная" : state.pickedElement.page)}</span>
                  </div>
                  ${state.pickedElement.text ? `<div class="picker-chip-text" title="${esc(state.pickedElement.text)}">${esc(state.pickedElement.text)}</div>` : ""}
                </div>
                <button type="button" class="picker-chip-remove" id="btnRemovePickedElement" title="Убрать выбранный элемент" aria-label="Убрать выбранный элемент">×</button>
              </div>
            ` : ""}
            <div class="composer-tools">
              <div class="composer-tools-left">
                <button type="button" class="btn btn-outline btn-xs ${state.pickerActive ? "active" : ""}" id="btnMobPickElem" aria-pressed="${state.pickerActive ? "true" : "false"}">${ICONS.crosshair}<span>Элемент</span></button>
                <button type="button" class="btn btn-outline btn-xs ${state.builderActive ? "active" : ""}" id="btnOpenBuilderTool" aria-pressed="${state.builderActive ? "true" : "false"}">${ICONS.edit}<span>Конструктор</span></button>
              </div>
              <div class="composer-tools-center">
                ${hasPresets ? `<button type="button" class="btn btn-outline btn-xs" id="btnToggleExamples">Примеры<span class="desk-only"> T1-T8</span> ${state.examplesOpen ? "▴" : "▾"}</button>` : ""}
              </div>
              <div class="composer-tools-right">
                ${state.defaultAgentMode === "api" ? '<button type="button" class="btn btn-outline btn-xs" id="btnSiteSuggestions">Идеи ИИ</button>' : ""}
              </div>
              <span class="composer-mode-badge" style="font-size:11.5px;color:var(--text-muted)" id="modeBadgeText" hidden>Режим: ${esc(getModeBadgeText())}</span>
            </div>
            ${state.composerAttachments && state.composerAttachments.length ? `<div class="composer-attachments">${state.composerAttachments.map((f, idx) => `<span class="composer-attach-chip${f.previewUrl ? " has-thumb" : ""}" title="${esc(f.name)}">${f.previewUrl ? `<img class="composer-attach-thumb" src="${esc(f.previewUrl)}" alt="${esc(f.name)}">` : ""}<span>${f.previewUrl ? "" : "📎 "}${esc(f.name)}</span><button type="button" class="composer-attach-remove" data-remove-attach="${idx}" aria-label="Удалить вложение">×</button></span>`).join("")}</div>` : ""}
            <form class="composer-bar" id="composerForm">
              <button type="button" class="composer-clip-btn" id="btnComposerAttach" title="Прикрепить файл (текст, код, изображение)" ${state.busy ? "disabled" : ""}>${ICONS.clip}</button><input type="file" id="composerFileInput" multiple accept=".txt,.md,.html,.htm,.css,.js,.json,.csv,.svg,.png,.jpg,.jpeg,.webp" style="display:none" />
              <textarea id="composerInput" rows="1" placeholder="Что изменить?" ${state.busy ? "disabled" : ""}>${esc(state.composerText)}</textarea>
              ${window.NMVoice ? window.NMVoice.renderButtonHtml("btnComposerMic", "Голосовой ввод в чат") : ""}
              <button type="submit" class="send-btn" ${state.busy ? "disabled" : ""} aria-label="Отправить">${ICONS.send}</button>
            </form>
          </div>
        </section>

        <div class="preview-resizer" id="previewResizer" title="Потяните, чтобы изменить ширину предпросмотра" role="separator" aria-orientation="vertical"></div>
        <section class="preview-col ${state.previewFullscreen ? "is-fullscreen" : ""} ${state.mobilePreviewOpen ? "mob-open" : ""} ${state.builderActive ? "is-builder-mode" : ""}" id="previewCol" data-scroll-key="preview-col" ${(!state.builderActive && !state.previewFullscreen && state.previewColWidth) ? `style="width:${Math.min(state.previewColWidth, getPreviewMaxWidth())}px"` : ""}>
          <div class="col-head">
            <div class="col-head-left">
              ${!state.builderActive ? '<button type="button" class="btn btn-outline btn-xs mob-preview-close" id="btnMobPreviewClose">← В чат</button>' : ""}
              ${state.builderActive ? ICONS.edit : ICONS.monitor}
              <div class="col-head-title">${state.builderActive ? "Конструктор" : "Предпросмотр сайта"}</div>
            </div>
            <div class="preview-controls">
              ${renderAnimatedSelect("previewFileSel", state.previewFile, previewFileList.map((file) => ({ value: file, label: file })), "Страница", "preview-select")}
              ${renderAnimatedSelect("previewWidthSel", codeView ? "code" : state.previewWidth, [
                { value: "375", label: "Вид с телефона" },
                { value: "full", label: "Обычный вид" },
                ...(state.builderActive ? [] : [{ value: "code", label: "Просмотр кода" }]),
              ], "Вид предпросмотра", "preview-select", "", "animated-select--width")}
              ${!state.builderActive ? `
                <button type="button" class="btn btn-outline btn-xs preview-fs-btn" id="btnPreviewFullscreen" title="${state.previewFullscreen ? "Выйти из полноэкранного режима (Esc)" : "Открыть предпросмотр на весь экран"}">${state.previewFullscreen ? "Свернуть" : "На весь экран"}</button>
              ` : `
                <button type="button" class="btn btn-outline btn-xs builder-exit-btn" id="btnExitBuilder" title="Выйти из режима конструктора">✕ Выйти</button>
              `}
            </div>
          </div>

          ${!state.builderActive ? `
            <div class="preview-tabs segmented-control" style="--indicator-x:${state.previewTab === "after" ? "100%" : "0%"}">
              <button type="button" class="preview-tab ${state.previewTab === "before" ? "active" : ""}" id="tabPreviewBefore">До</button>
              <button type="button" class="preview-tab ${state.previewTab === "after" ? "active" : ""}" id="tabPreviewAfter">После</button>
            </div>
          ` : ""}

          ${!state.builderActive && state.previewTab === "before" && lastAtt ? `<div class="preview-before-banner" id="previewBeforeBanner">${task && task.status === "accepted" ? "Версия ДО правки (до принятия правки)" : "Версия ДО правки (текущий сайт)"}</div>` : ""}
          ${state.builderActive ? `<div class="builder-top-bar">
            <div class="builder-seg-toggle builder-view-toggle segmented-control" style="--indicator-x:${state.builderMobileView === "preview" ? "0%" : "100%"}" role="group" aria-label="Режим конструктора">
              <button type="button" class="builder-seg-btn ${state.builderMobileView === "preview" ? "active" : ""}" data-builder-view="preview" aria-pressed="${state.builderMobileView === "preview" ? "true" : "false"}">Превью</button>
              <button type="button" class="builder-seg-btn ${(state.builderMobileView || "editor") !== "preview" ? "active" : ""}" data-builder-view="editor" aria-pressed="${(state.builderMobileView || "editor") !== "preview" ? "true" : "false"}">Редактор</button>
            </div>
          </div>` : ""}
          <div class="preview-builder-row ${state.builderActive ? "is-open" : ""} ${state.builderMobileView === "preview" ? "show-mobile-preview" : ""}">
            <div class="preview-stage ${state.pickerActive || state.builderActive ? "picker-on" : ""}" data-scroll-key="preview-stage">
              ${state.builderActive ? `
                <div class="builder-preview-toolbar" id="builderPreviewToolbar">
                  <div class="builder-seg-toggle" role="group" aria-label="Инструмент предпросмотра">
                    <button type="button" class="builder-seg-btn ${(window.NMBuilder && window.NMBuilder.getMode && window.NMBuilder.getMode() === "select") ? "" : "active"}" data-bd-mode="drag" title="На ПК тяните мышкой, на телефоне зажмите блок на 0,3 с или потяните за ручку">Перетаскивать</button>
                    <button type="button" class="builder-seg-btn ${(window.NMBuilder && window.NMBuilder.getMode && window.NMBuilder.getMode() === "select") ? "active" : ""}" data-bd-mode="select" title="Выделите область рамкой или нажимайте по блокам">Выбрать блок</button>
                  </div>
                </div>
              ` : ""}
              ${codeView ? renderCodeViewShell(state.previewFile) : ""}
              <iframe
                id="previewIframe"
                class="preview-iframe${codeView ? " is-code-hidden" : ""}"
                style="width:${state.previewWidth === "375" ? "min(375px, 100%)" : "100%"}"
                data-preview-url="${esc(iframeSrc)}"
                title="Предпросмотр сайта"
              ></iframe>
              <div id="previewLoadingOverlay" class="preview-loading-overlay hidden">
                <span class="spinner"></span>
                <span>Загрузка предпросмотра...</span>
              </div>
              <div id="previewErrorOverlay" class="preview-error-overlay hidden">
                <div id="previewErrorMsg" class="preview-error-msg">Не удалось загрузить страницу предпросмотра.</div>
                <button type="button" class="btn btn-blue btn-xs" id="btnRetryPreview">Повторить</button>
              </div>
            </div>
            <aside id="builderPanelRoot" class="builder-panel ${state.builderActive ? "" : "hidden"}"></aside>
          </div>

          ${!state.builderActive ? `<div class="preview-foot">
            ${ICONS.info}
            <span>${esc(previewFootText)}</span>
          </div>` : ""}
        </section>
        ${renderMobileBottomNav()}
      </div>
    `;
  }

  // ===== RENDER: MY SITES (Mockup 4) =====
  function renderMySites() {
    const rowsHtml = state.sites.map((s) => {
      const filesCount = (s.allowed_files && s.allowed_files.length) || 6;
      const changesText = s.accepted_count > 0 ? "Изменения сегодня" : "Изменений нет";
      const isPrimarySite = Boolean(s.is_primary) || /^open-city(?:-[a-f0-9]{16})?$/.test(s.slug);
      return `
        <div class="site-row ${s.id === state.activeSiteId ? "active" : ""}" data-open-site="${s.id}">
          <div class="site-row-ico">${ICONS.building}</div>
          <div class="site-row-info">
            <div class="site-row-name">${esc(s.name)}</div>
            <div class="site-row-domain">${esc(s.domain || "local")}</div>
          </div>
          <div class="site-row-meta-group">
            <div class="site-meta">${ICONS.file}<span>${filesCount} ${filesCount % 10 === 1 && filesCount % 100 !== 11 ? "файл" : (filesCount % 10 >= 2 && filesCount % 10 <= 4 && (filesCount % 100 < 10 || filesCount % 100 >= 20) ? "файла" : "файлов")}</span></div>
            <div class="site-meta">${ICONS.calendar}<span>${changesText}</span></div>
            <span class="workcopy-badge">Рабочая копия</span>
          </div>
          <div class="site-row-actions">
${isPrimarySite && isDemoSession() ? "" : `<button type="button" class="btn btn-outline btn-sm" data-rename-site="${s.id}" title="Переименовать сайт">${ICONS.edit}<span>Переименовать</span></button>`}
            <button type="button" class="btn btn-outline btn-sm" data-site-settings="${s.id}" title="Настроить подключение сайта">${ICONS.settings}<span>Настроить</span></button>
            ${isPrimarySite ? '<span class="workcopy-badge" title="Учебный сайт «Центр „Открытый город“» нельзя удалить.">Учебный сайт · удаление запрещено</span>' : `<button type="button" class="btn btn-danger-outline btn-sm" data-delete-site="${s.id}">${ICONS.trash}<span>Удалить</span></button>`}
          </div>
        </div>
      `;
    }).join("");

    return `
      <div class="shell shell-mobile-ready" data-scroll-key="shell">
        ${renderMobileTopbar(false)}
        ${renderStandardSidebar("nav")}
        <main class="page-main" data-scroll-key="page-main-sites">
          <div class="page-head">
            <div>
              <div style="display:flex;align-items:center;gap:8px"><button type="button" class="btn btn-outline btn-xs mobile-menu-btn" id="btnMobileMenu" aria-label="Открыть меню">☰ Меню</button><h1>Мои сайты</h1></div>
              <p>Управляйте подключёнными сайтами и их версиями</p>
            </div>
            <button type="button" class="btn btn-repo-cta" id="btnConnectSitePage">+ Подключить сайт</button>
          </div>

          <div class="sites-list">
            ${rowsHtml || '<div style="color:var(--text-muted)">Сайтов пока нет. Нажмите «+ Подключить сайт».</div>'}
          </div>

          <div class="page-note">
            ${ICONS.info}
            <span>Удаление сайта убирает его из рабочего пространства.</span>
          </div>
        </main>
        ${renderMobileBottomNav()}
      </div>
    `;
  }

  // ===== RENDER: PROFILE =====
  function renderProfile() {
    if (!state.settingsDraft) {
      state.settingsDraft = {
        ...state.settings,
        name: (state.profile && state.profile.name) || "",
        email: (state.profile && state.profile.email) || "",
        avatar: (state.profile && state.profile.avatar) || "",
        _baseline: makeSettingsBaseline(),
        curPass: "",
        newPass: "",
        newPass2: "",
        showCurPass: false,
        showNewPass: false,
        showNewPass2: false,
        pwErr: {},
        pwSuccess: "",
      };
    }
    const d = state.settingsDraft;
    const pwErr = d.pwErr || {};
    return `
      <div class="shell shell-mobile-ready" data-scroll-key="shell">
        ${renderMobileTopbar(false)}
        ${renderStandardSidebar("nav")}
        <main class="page-main page-main-has-sticky-bar" data-scroll-key="page-main-profile">
          <div class="page-head">
            <div>
              <div style="display:flex;align-items:center;gap:8px"><button type="button" class="btn btn-outline btn-xs mobile-menu-btn" id="btnMobileMenu" aria-label="Открыть меню">☰ Меню</button><h1>Профиль</h1></div>
              <p>Данные аккаунта, аватар и безопасность входа</p>
            </div>
          </div>

          <div class="settings-wrap">
            <section class="settings-card">
              <div class="settings-card-head">
                <div class="settings-card-ico">${ICONS.user}</div>
                <div>
                  <h3>Профиль и вход</h3>
                  <p>Имя, аватар и настройки сохраняются в базе данных на сервере.</p>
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
                    <input id="setName" class="input" value="${esc(d.name)}" placeholder="Ваше имя" />
                  </div>
                  <div class="field" style="margin:0">
                    <label for="setEmail">Электронная почта</label>
                    <input id="setEmail" type="text" class="input" value="${esc(/^demo-[a-f0-9]+@notamedia\.invalid$/i.test(String(d.email || "")) ? "Гостевой демо-аккаунт (локальная сессия)" : d.email)}" readonly />
                  </div>
                  <div style="border-top:1px solid var(--border);padding-top:10px;display:flex;flex-direction:column;gap:8px">
                    <div style="font-size:12.5px;font-weight:700">Смена пароля</div>
                    <div class="pw-change">
                      <div class="field">
                        <label for="setCurPass">Текущий пароль</label>
                        <div class="input-wrap">
                          <input id="setCurPass" type="${d.showCurPass ? "text" : "password"}" class="input with-eye${pwErr.cur ? " is-invalid" : ""}" placeholder="Введите текущий пароль" autocomplete="current-password" value="${esc(d.curPass || "")}" ${pwErr.cur ? 'aria-invalid="true" aria-describedby="pwErrCur"' : ""} />
                          <button type="button" class="eye-btn" id="toggleCurPass" aria-pressed="${d.showCurPass ? "true" : "false"}" aria-label="${d.showCurPass ? "Скрыть текущий пароль" : "Показать текущий пароль"}">${d.showCurPass ? ICONS.eyeOff : ICONS.eye}</button>
                        </div>
                        ${pwErr.cur ? `<div class="field-error" id="pwErrCur">${esc(pwErr.cur)}</div>` : ""}
                      </div>
                      <div class="field">
                        <label for="setNewPass">Новый пароль</label>
                        <div class="input-wrap">
                          <input id="setNewPass" type="${d.showNewPass ? "text" : "password"}" class="input with-eye${pwErr.new ? " is-invalid" : ""}" placeholder="Не менее 8 символов" autocomplete="new-password" value="${esc(d.newPass || "")}" ${pwErr.new ? 'aria-invalid="true" aria-describedby="pwErrNew"' : ""} />
                          <button type="button" class="eye-btn" id="toggleNewPass" aria-pressed="${d.showNewPass ? "true" : "false"}" aria-label="${d.showNewPass ? "Скрыть новый пароль" : "Показать новый пароль"}">${d.showNewPass ? ICONS.eyeOff : ICONS.eye}</button>
                        </div>
                        ${pwErr.new ? `<div class="field-error" id="pwErrNew">${esc(pwErr.new)}</div>` : ""}
                      </div>
                      <div class="field">
                        <label for="setNewPass2">Подтвердите новый пароль</label>
                        <div class="input-wrap">
                          <input id="setNewPass2" type="${d.showNewPass2 ? "text" : "password"}" class="input with-eye${pwErr.new2 ? " is-invalid" : ""}" placeholder="Повторите пароль" autocomplete="new-password" value="${esc(d.newPass2 || "")}" ${pwErr.new2 ? 'aria-invalid="true" aria-describedby="pwErrNew2"' : ""} />
                          <button type="button" class="eye-btn" id="toggleNewPass2" aria-pressed="${d.showNewPass2 ? "true" : "false"}" aria-label="${d.showNewPass2 ? "Скрыть подтверждение пароля" : "Показать подтверждение пароля"}">${d.showNewPass2 ? ICONS.eyeOff : ICONS.eye}</button>
                        </div>
                        ${pwErr.new2 ? `<div class="field-error" id="pwErrNew2">${esc(pwErr.new2)}</div>` : ""}
                      </div>
                      <div id="pwFormMsg" aria-live="polite">
                        ${pwErr.form ? `<div class="form-error pw-msg" role="alert">${esc(pwErr.form)}</div>` : ""}
                        ${d.pwSuccess && !pwErr.form ? `<div class="pw-success pw-msg" role="status">${esc(d.pwSuccess)}</div>` : ""}
                      </div>
                      <button type="button" class="btn btn-outline" id="btnChangePassword">Обновить пароль</button>
                    </div>
                  </div>
                </div>
              </div>
            </section>
            <div class="settings-actions settings-save-bar ${isSettingsDirty() ? "is-dirty" : ""}">
              <button type="button" class="btn btn-outline" id="btnCancelSettings" ${!isSettingsDirty() || state.settingsSaving ? "disabled" : ""}>Отменить</button>
              <button type="button" class="btn btn-green" id="btnSaveSettings" ${!isSettingsDirty() || state.settingsSaving ? "disabled" : ""}>Сохранить профиль</button>
            </div>
          </div>
        </main>
        ${renderMobileBottomNav()}
      </div>
    `;
  }

  // ===== RENDER: SETTINGS (Mockup 5) =====
  function renderSettings() {
    if (!state.settingsDraft) {
      state.settingsDraft = {
        ...state.settings,
        name: (state.profile && state.profile.name) || "",
        email: (state.profile && state.profile.email) || "",
        avatar: (state.profile && state.profile.avatar) || "",
        _baseline: makeSettingsBaseline(),
      };
    }
    const d = state.settingsDraft;
    return `
      <div class="shell shell-mobile-ready" data-scroll-key="shell">
        ${renderMobileTopbar(false)}
        ${renderStandardSidebar("nav")}
        <main class="page-main page-main-has-sticky-bar" data-scroll-key="page-main-settings">
          <div class="page-head">
            <div>
              <div style="display:flex;align-items:center;gap:8px"><button type="button" class="btn btn-outline btn-xs mobile-menu-btn" id="btnMobileMenu" aria-label="Открыть меню">☰ Меню</button><h1>Настройки</h1></div>
              <p>Управляйте рабочим пространством, темой и параметрами ИИ-агента</p>
            </div>
          </div>

          <div class="settings-wrap">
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
                  ${renderAnimatedSelect("setLang", d.language || "ru", [
                    { value: "ru", label: "Русский" },
                  ], "Язык интерфейса", "select", "width:100%")}
                </div>
                <div class="field" style="margin:0">
                  <label>Тема интерфейса</label>
                  <div class="theme-pills segmented-control" style="--indicator-x:${d.theme === "light" ? "0%" : d.theme === "dark" ? "100%" : "200%"}">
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
                  <p>Настройте параметры предпросмотра правок.</p>
                </div>
              </div>
              <div class="agent-setting-row">
                <label for="setPreviewWidth" style="font-weight:600">Ширина экрана по умолчанию</label>
                ${renderAnimatedSelect("setPreviewWidth", d.previewWidth, [
                  { value: "375", label: "375 px · мобильный" },
                  { value: "full", label: "100% · полная ширина" },
                ], "Ширина экрана по умолчанию", "select")}
              </div>
              <div class="agent-setting-row">
                <label style="font-weight:600">Открывать вкладку</label>
                <div class="seg-tabs segmented-control" style="margin:0;--indicator-x:${d.previewTab === "after" ? "0%" : "100%"}">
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
              <label class="toggle-row" for="setNotifyReady" style="cursor:pointer">
                <div>
                  <div style="font-weight:700">Ответ агента готов</div>
                  <div style="font-size:12.5px;color:var(--text-muted)">Уведомлять, когда ИИ-агент подготовил результат (вариант правки или предпросмотр).</div>
                </div>
                <span class="switch">
                  <input type="checkbox" id="setNotifyReady" ${d.notifyAgentReady ? "checked" : ""} />
                  <span class="slider"></span>
                </span>
              </label>
              <label class="toggle-row" for="setNotifyPending" style="cursor:pointer">
                <div>
                  <div style="font-weight:700">Напоминания о незавершённых задачах</div>
                  <div style="font-size:12.5px;color:var(--text-muted)">Напоминать, если задача требует вашего подтверждения.</div>
                </div>
                <span class="switch">
                  <input type="checkbox" id="setNotifyPending" ${d.notifyPendingTasks ? "checked" : ""} />
                  <span class="slider"></span>
                </span>
              </label>
            </section>

            <div class="settings-footer settings-save-bar ${isSettingsDirty() ? "is-dirty" : ""}">
              <button type="button" class="btn btn-outline" id="btnCancelSettings" ${!isSettingsDirty() || state.settingsSaving ? "disabled" : ""}>Отменить</button>
              <button type="button" class="btn btn-green" id="btnSaveSettings" ${!isSettingsDirty() || state.settingsSaving ? "disabled" : ""}>Сохранить изменения</button>
            </div>
          </div>
        </main>
        ${renderMobileBottomNav()}
      </div>
    `;
  }

  // ===== MAIN RENDER & EVENT BINDING =====
  function renderMobileDrawer() {
    if (!state.mobileMenuOpen || !state.profile) return "";
    const site = getActiveSite();
    const inDetail = Boolean(site && state.mobileDrawerMode === "detail");
    const chatTasks = applyTaskListView(state.tasks.filter((t) => t.in_chat || t.id === state.activeTaskId));

    const sitesHtml = state.sites.length
      ? state.sites.map((s2) => `
          <button type="button" class="mob-drawer-card ${site && s2.id === site.id ? "active" : ""}" data-mob-site="${s2.id}">
            <span class="mob-drawer-ico">${ICONS.building}</span>
            <span class="mob-drawer-copy">
              <strong>${esc(s2.name)}</strong>
              <small>${esc(s2.domain || "local")} · ${(() => { const n = (s2.allowed_files && s2.allowed_files.length) || 6; return n + " " + (n % 10 === 1 && n % 100 !== 11 ? "файл" : (n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 10 || n % 100 >= 20) ? "файла" : "файлов")); })()}</small>
            </span>
            <span class="status-badge live">живая</span>
          </button>
        `).join("")
      : '<div class="mob-drawer-empty">Сайтов пока нет</div>';

    const mobTaskSeq = buildTaskSeqMap(state.tasks.filter((t) => t.in_chat || t.id === state.activeTaskId));
    const tasksHtml = chatTasks.length
      ? chatTasks.map((t) => `
          <button type="button" class="mob-drawer-card ${t.id === state.activeTaskId ? "active" : ""}" data-mob-task="${t.id}">
            <span class="task-row-num" title="Правка №${mobTaskSeq.get(Number(t.id)) || 0}">#${mobTaskSeq.get(Number(t.id)) || 0}</span>
            <span class="mob-drawer-copy">
              <strong>${esc(t.title || t.source_message_id || ("Правка #" + t.id))}</strong>
              <small>${esc(t.source_message)}</small>
            </span>
            <span class="mob-drawer-meta">
              <span>${esc(shortTime(t.updated_at || t.created_at))}</span>
              ${taskStatusBadgeHtml(t)}
            </span>
          </button>
        `).join("")
      : (getPresetTasks().length > 0
        ? '<div class="mob-drawer-empty">Пока нет правок в работе. Нажмите «+ Новая правка» или выберите пример T1–T8.</div>'
        : '<div class="mob-drawer-empty">Пока нет правок в работе. Нажмите «+ Новая правка» и опишите задачу.</div>');

    return `
      <div class="mobile-drawer-backdrop" id="mobileDrawerBackdrop">
        <div class="mobile-drawer" data-scroll-key="mobile-drawer" role="dialog" aria-label="Меню навигации">
          <div class="mobile-drawer-head">
            ${inDetail ? '<button type="button" class="btn btn-ghost btn-xs" id="mobDrawerBack" aria-label="К списку сайтов">←</button>' : ""}
            <strong class="mobile-drawer-title">${esc(inDetail ? site.name : "Мои сайты")}</strong>
            <button type="button" class="btn btn-ghost btn-sm mobile-drawer-close" id="btnCloseMobileDrawer" aria-label="Закрыть меню">✕</button>
          </div>

          <div class="mobile-drawer-scroll">
            ${inDetail ? `
              <button type="button" class="mob-drawer-card ${!state.activeTaskId ? "active" : ""}" id="mobCurrentVersion">
                <span class="mob-drawer-ico">${ICONS.globe}</span>
                <span class="mob-drawer-copy">
                  <strong>Текущая версия</strong>
                  <small>Живая версия сайта</small>
                </span>
                <span class="status-badge live">живая</span>
              </button>
              <button type="button" class="btn btn-blue btn-sm" id="mobOpenBuilder" style="width:100%;justify-content:center">Конструктор и черновик</button>
              <div class="mobile-drawer-label">Правки сайта</div>
              ${state.tasks.length > 0 ? `<input type="search" id="mobTaskSearch" class="mob-drawer-search" value="${esc(state.taskSearch || "")}" placeholder="Поиск по № или названию" aria-label="Поиск правок" />` : ""}
              ${tasksHtml}
              <button type="button" class="new-task-btn" id="mobNewTask">+ Новая правка</button>
            ` : `
              <div class="mobile-drawer-label">Подключённые сайты</div>
              ${sitesHtml}
              <button type="button" class="new-task-btn btn-repo-cta" id="mobAddSiteBtn">+ Подключить сайт</button>
            `}
          </div>

          <div class="mobile-drawer-foot">
            <div class="sandbox-pill" style="margin-bottom:6px">${ICONS.lock}<span>Изолированная песочница</span></div>
            <div class="mobile-drawer-actions">
              <button type="button" class="btn btn-outline btn-xs" id="mobOpenAudit">${ICONS.list}<span>Журнал</span></button>
              <button type="button" class="btn btn-outline btn-xs" id="mobOpenTree">${ICONS.branch}<span>Версии</span></button>
              <button type="button" class="btn btn-outline btn-xs" id="mobOpenReport" title="Панель статистики">${ICONS.chart}<span>Статистика</span></button>
              <button type="button" class="btn btn-outline btn-xs" id="mobOpenClientReport" title="Отчёт для заказчика">${ICONS.file || ICONS.list}<span>Отчёт</span></button>
            </div>

          </div>
        </div>
      </div>
    `;
  }

  let lastRenderedViewKey = null;

  function getCurrentViewKey() {
    if (!state.authChecked) return "loading";
    if (!state.profile) return "auth:" + (state.authTab || "login");
    return "app:" + (state.route || "workspace");
  }

  function captureScrollState() {
    const docEl = document.scrollingElement || document.documentElement;
    const containers = {};
    document.querySelectorAll("[data-scroll-key]").forEach((el) => {
      const key = el.getAttribute("data-scroll-key");
      if (!key) return;
      containers[key] = {
        top: el.scrollTop,
        left: el.scrollLeft,
        scrollHeight: el.scrollHeight,
        clientHeight: el.clientHeight,
        atBottom: (el.scrollHeight - el.scrollTop - el.clientHeight) < 48,
      };
    });
    const byId = {};
    const appRoot = document.getElementById("app");
    if (appRoot) {
      appRoot.querySelectorAll("[id]").forEach((el) => {
        if (el.hasAttribute("data-scroll-key")) return;
        if (el.scrollTop > 0 || el.scrollLeft > 0) {
          byId[el.id] = { top: el.scrollTop, left: el.scrollLeft };
        }
      });
    }
    let focusInfo = null;
    const active = document.activeElement;
    if (active && appRoot && appRoot.contains(active) && active.id) {
      focusInfo = { id: active.id, start: null, end: null, dir: "none" };
      const tag = (active.tagName || "").toLowerCase();
      if (tag === "textarea" || (tag === "input" && /^(text|search|email|password|url|tel)$/i.test(active.type || "text"))) {
        try {
          focusInfo.start = active.selectionStart;
          focusInfo.end = active.selectionEnd;
          focusInfo.dir = active.selectionDirection || "none";
        } catch (_) {}
      }
    }
    return {
      viewKey: lastRenderedViewKey,
      activeTaskId: state.activeTaskId,
      winX: window.scrollX,
      winY: window.scrollY,
      docTop: docEl ? docEl.scrollTop : 0,
      docLeft: docEl ? docEl.scrollLeft : 0,
      containers,
      byId,
      focusInfo,
    };
  }

  function applyScrollSnapshot(saved, opts = {}, isRouteChange = false) {
    const docEl = document.scrollingElement || document.documentElement;
    if (isRouteChange && !opts.preserveScroll) {
      window.scrollTo(0, 0);
      if (docEl) { docEl.scrollTop = 0; docEl.scrollLeft = 0; }
      const shell = document.querySelector("[data-scroll-key='shell']");
      if (shell) { shell.scrollTop = 0; shell.scrollLeft = 0; }
      const pm = document.querySelector(".page-main");
      if (pm) { pm.scrollTop = 0; pm.scrollLeft = 0; }
      const feed = document.getElementById("chatFeed");
      if (feed && state.route === "workspace") {
        feed.scrollTop = feed.scrollHeight;
      }
      return;
    }

    document.querySelectorAll("[data-scroll-key]").forEach((el) => {
      const key = el.getAttribute("data-scroll-key");
      const pos = saved.containers && saved.containers[key];
      if (key === "chat-feed") {
        const taskSwitched = saved.activeTaskId !== state.activeTaskId;
        const grewWhileAtBottom = Boolean(pos && pos.atBottom && el.scrollHeight > pos.scrollHeight + 4);
        if (!pos || opts.scrollChatToBottom || taskSwitched || grewWhileAtBottom) {
          el.scrollTop = el.scrollHeight;
        } else {
          el.scrollTop = pos.top;
          el.scrollLeft = pos.left;
        }
        return;
      }
      if (!pos) return;
      el.scrollTop = pos.top;
      el.scrollLeft = pos.left;
    });

    if (saved.byId) {
      Object.keys(saved.byId).forEach((id) => {
        const el = document.getElementById(id);
        if (!el) return;
        el.scrollTop = saved.byId[id].top;
        el.scrollLeft = saved.byId[id].left;
      });
    }

    window.scrollTo(saved.winX, saved.winY);
    if (docEl && (docEl.scrollTop !== saved.docTop || docEl.scrollLeft !== saved.docLeft)) {
      docEl.scrollTop = saved.docTop;
      docEl.scrollLeft = saved.docLeft;
    }
  }

  function restoreScrollState(saved, opts = {}, nextViewKey = "") {
    if (!saved) return;
    const isRouteChange = Boolean(saved.viewKey && nextViewKey && saved.viewKey !== nextViewKey);

    if (!isRouteChange && saved.focusInfo && saved.focusInfo.id) {
      const target = document.getElementById(saved.focusInfo.id);
      if (target && !target.disabled) {
        try { target.focus({ preventScroll: true }); } catch (_) { try { target.focus(); } catch (__) {} }
        if (saved.focusInfo.start !== null && typeof target.setSelectionRange === "function") {
          try {
            target.setSelectionRange(saved.focusInfo.start, saved.focusInfo.end, saved.focusInfo.dir);
          } catch (_) {}
        }
      }
    }

    applyScrollSnapshot(saved, opts, isRouteChange);
    requestAnimationFrame(() => {
      applyScrollSnapshot(saved, opts, isRouteChange);
    });
  }

  function syncElementAttrs(target, source, skipAttrs = new Set()) {
    Array.from(target.attributes).forEach((a) => {
      if (skipAttrs.has(a.name)) return;
      if (!source.hasAttribute(a.name)) target.removeAttribute(a.name);
    });
    Array.from(source.attributes).forEach((a) => {
      if (skipAttrs.has(a.name)) return;
      if (target.getAttribute(a.name) !== a.value) target.setAttribute(a.name, a.value);
    });
  }

  function patchKeepingChild(parent, newParent, keepChild, newKeepChild) {
    const newChildren = Array.from(newParent.childNodes);
    const keepIdx = newChildren.indexOf(newKeepChild);
    if (keepIdx === -1) return false;

    while (keepChild.previousSibling) {
      parent.removeChild(keepChild.previousSibling);
    }
    while (keepChild.nextSibling) {
      parent.removeChild(keepChild.nextSibling);
    }
    for (let i = 0; i < keepIdx; i++) {
      parent.insertBefore(newChildren[i], keepChild);
    }
    for (let i = keepIdx + 1; i < newChildren.length; i++) {
      parent.appendChild(newChildren[i]);
    }
    return true;
  }

  function tryPatchWorkspaceKeepingIframe(app, newHtml) {
    const curIframe = document.getElementById("previewIframe");
    if (!curIframe || !app.contains(curIframe) || !curIframe.hasAttribute("srcdoc")) return false;
    const curStage = curIframe.parentElement;
    const curRow = curStage && curStage.classList.contains("preview-stage") ? curStage.parentElement : null;
    const curCol = curRow && curRow.classList.contains("preview-builder-row") ? curRow.parentElement : null;
    const curShell = curCol && curCol.id === "previewCol" ? curCol.parentElement : null;
    if (!curShell || curShell.parentElement !== app) return false;

    const tmp = document.createElement("div");
    tmp.innerHTML = newHtml;
    const newIframe = tmp.querySelector("#previewIframe");
    if (!newIframe) return false;
    const newStage = newIframe.parentElement;
    const newRow = newStage && newStage.classList.contains("preview-stage") ? newStage.parentElement : null;
    const newCol = newRow && newRow.classList.contains("preview-builder-row") ? newRow.parentElement : null;
    const newShell = newCol && newCol.id === "previewCol" ? newCol.parentElement : null;
    if (!newShell || newShell.parentElement !== tmp) return false;

    syncElementAttrs(curShell, newShell);
    syncElementAttrs(curCol, newCol);
    syncElementAttrs(curRow, newRow);
    syncElementAttrs(curStage, newStage);
    syncElementAttrs(curIframe, newIframe, new Set(["src", "srcdoc", "data-loaded-key", "data-builder-url"]));

    patchKeepingChild(app, tmp, curShell, newShell);
    patchKeepingChild(curShell, newShell, curCol, newCol);
    patchKeepingChild(curCol, newCol, curRow, newRow);
    patchKeepingChild(curRow, newRow, curStage, newStage);
    patchKeepingChild(curStage, newStage, curIframe, newIframe);
    return true;
  }

  function taskNeedsClarification(t) {
    const qs = Array.isArray(t && t.unresolved_critical_questions) ? t.unresolved_critical_questions : [];
    return qs.length > 0 && ["draft", "confirmed", "rejected"].includes(t.status);
  }

  // Сквозная нумерация правок: самая старая (меньший id) — №1, самая новая — №N.
  function buildTaskSeqMap(list) {
    const asc = (Array.isArray(list) ? list : []).slice().sort((a, b) => Number(a.id) - Number(b.id));
    const map = new Map();
    asc.forEach((t, i) => map.set(Number(t.id), i + 1));
    return map;
  }

  // ===== Живой статус и таймер работы агента =====
  // Таймер тикает строго раз в секунду отдельным интервалом и меняет только текст,
  // не перерисовывая DOM и не сбрасываясь при опросе сервера.
  const agentLiveClock = new Map(); // taskId -> { base, at, checkingAt }
  let agentLiveTickerId = null;
  let agentLiveLocalStart = null; // { taskId, at } — локальный старт запуска в этой вкладке

  const AGENT_BUSY_TITLE = "Агент уже работает над этой задачей";
  // Задачи, запуск которых уже отправлен из этой вкладки, но DOM ещё не перерисован.
  const agentLaunchPending = new Set();

  // Агент этой задачи уже работает или стоит в очереди (в том числе после перезагрузки страницы,
  // когда локальный state.busy уже сброшен, а сервер ещё выполняет задачу).
  function isTaskAgentWorking(task) {
    if (!task) return false;
    const id = Number(task.id);
    if (task.status === "in_progress") return true;
    const job = task.agent_job;
    if (job && job.status === "running") return true;
    if (state.runningTaskId != null && Number(state.runningTaskId) === id) return true;
    return agentLaunchPending.has(id);
  }

  function agentLockAttrs(locked) {
    return locked ? ` disabled aria-disabled="true" title="${AGENT_BUSY_TITLE}"` : "";
  }

  // Задача стоит в очереди к ИИ (ждёт свободный слот Ollama).
  function isAgentJobQueued(t) {
    const job = t && t.agent_job;
    if (!job || job.status !== "running") return false;
    if (job.queued === true) return true;
    return job.queued === undefined && /^В очереди/.test(String(job.stage || ""));
  }

  function agentQueuePosition(job) {
    let pos = Number(job && job.queue_position) || 0;
    let total = Number(job && job.queue_size) || 0;
    if (!pos) {
      const m = /позиция\s+(\d+)(?:\s+из\s+(\d+))?/i.exec(String((job && job.stage) || ""));
      if (m) { pos = Number(m[1]); total = Number(m[2] || 0); }
    }
    if (!pos) pos = 1;
    if (total < pos) total = pos;
    return { pos, total };
  }

  function agentQueueBadgeText(t) {
    const { pos } = agentQueuePosition(t && t.agent_job);
    return "В очереди · #" + pos;
  }

  function agentQueueDetailText(job) {
    const { pos, total } = agentQueuePosition(job);
    return total > 1
      ? `В очереди на обработку (позиция ${pos} из ${total})`
      : `В очереди на обработку (позиция ${pos})`;
  }

  function taskStatusBadgeHtml(t) {
    if (isAgentJobQueued(t)) {
      return `<span class="status-badge queued" data-queue-badge="${Number(t.id)}" title="Задача ждёт свободный слот ИИ и запустится автоматически">${esc(agentQueueBadgeText(t))}</span>`;
    }
    // Пока запуск отправлен из этой вкладки, серверный статус ещё может быть прежним:
    // показываем «агент работает» сразу, не дожидаясь первого ответа опроса или клика.
    if (t && t.status !== "in_progress" && isTaskAgentWorking(t)) {
      return `<span class="status-badge in_progress">${esc(statusLabel("in_progress"))}</span>`;
    }
    return `<span class="status-badge ${esc(t.status)}">${esc(statusLabel(t.status))}</span>`;
  }

  function noteAgentLiveClock(task) {
    if (!task || task.id == null) return;
    const id = Number(task.id);
    const job = task.agent_job || null;
    const prev = agentLiveClock.get(id);
    let base = null;
    if (job && typeof job.elapsed_sec === "number") base = job.elapsed_sec;
    else if (job && job.started_at) {
      const st = Number(job.started_at);
      if (Number.isFinite(st) && st > 0) base = Math.max(0, Math.floor(Date.now() / 1000 - st));
    }
    const checking = Boolean(job && /Проверяю/i.test(String(job.stage || "")));
    if (job && job.stage) agentLiveStageByTask.set(id, String(job.stage));
    let anchorAt = Date.now();
    if (base === null) {
      if (!prev) agentLiveClock.set(id, { base: 0, at: Date.now(), checkingAt: null });
      return;
    }
    // Не даём таймеру прыгать назад из-за округления серверных секунд.
    if (prev) {
      const localNow = prev.base + (Date.now() - prev.at) / 1000;
      // Сервер отдаёт целые секунды: если он согласуется с локальным отсчётом (±2 с),
      // сохраняем прежнюю точку отсчёта, чтобы частые перерисовки не тормозили таймер.
      if (Math.abs(base - localNow) <= 2) {
        base = prev.base;
        anchorAt = prev.at;
      }
    }
    agentLiveClock.set(id, {
      base,
      at: anchorAt,
      checkingAt: checking ? ((prev && prev.checkingAt) || Date.now()) : null,
    });
  }

  function agentLiveElapsed(taskId) {
    const id = Number(taskId);
    const rec = agentLiveClock.get(id);
    let sec = rec ? rec.base + Math.floor((Date.now() - rec.at) / 1000) : 0;
    if (!rec && agentLiveLocalStart && Number(agentLiveLocalStart.taskId) === id) {
      sec = Math.floor((Date.now() - agentLiveLocalStart.at) / 1000);
    }
    return Math.max(0, sec);
  }

  function formatAgentClock(sec) {
    const t = Math.max(0, Math.floor(sec));
    const h = Math.floor(t / 3600);
    const m = Math.floor((t % 3600) / 60);
    const s2 = t % 60;
    const pad = (n) => (n < 10 ? "0" + n : String(n));
    return (h > 0 ? h + ":" + pad(m) : pad(m)) + ":" + pad(s2);
  }

  // Сообщения «нечего менять»: не ошибка, а спокойное информационное уведомление.
  function isAgentNoChangeMessage(msg) {
    const t = String(msg || "");
    return t.includes("исходный фрагмент уже изменён или отсутствует")
      || t.includes("Эта правка уже есть на сайте")
      || t.includes("Агент не внёс изменений в файлы сайта")
      || t.includes("Предложенные операции не меняют сайт");
  }

  // Последняя известная стадия фоновой задачи агента (для показа очереди к ИИ).
  const agentLiveStageByTask = new Map();

  function agentLiveStageText(taskId) {
    const id = Number(taskId);
    const queuedTask = findTaskById(id);
    if (queuedTask && isAgentJobQueued(queuedTask)) {
      // Пока задача реально стоит в очереди, не подменяем статус «прогрессивными» шагами.
      return agentQueueDetailText(queuedTask.agent_job);
    }
    const serverStage = agentLiveStageByTask.get(id) || "";
    if (/^В очереди/.test(serverStage) && !(queuedTask && queuedTask.agent_job && queuedTask.agent_job.queued === false)) {
      return serverStage.replace(/[.…]+$/, "") + "…";
    }
    const rec = agentLiveClock.get(id);
    if (rec && rec.checkingAt) {
      return Date.now() - rec.checkingAt >= 4000
        ? "Финализирую изменения в песочнице…"
        : "Проверяю синтаксис и готовлю предпросмотр…";
    }
    const sec = agentLiveElapsed(id);
    if (sec < 4) return "Читаю файлы сайта и контекст задачи…";
    if (sec < 10) return "Анализирую структуру страницы и критерии приёмки…";
    return "Генерирую правки через Qwen…";
  }

  function agentLiveText(taskId) {
    return agentLiveStageText(taskId) + " · " + formatAgentClock(agentLiveElapsed(taskId));
  }

  function findTaskById(taskId) {
    const id = Number(taskId);
    return (state.tasks || []).find((x) => Number(x.id) === id) || null;
  }

  // Обновляет оформление баннера и бейджи очереди без полной перерисовки.
  function syncAgentQueueUi(taskId) {
    const id = Number(taskId);
    const t = findTaskById(id);
    const queued = isAgentJobQueued(t);
    document.querySelectorAll("#agentBusyText[data-agent-live]").forEach((el) => {
      if (Number(el.getAttribute("data-agent-live")) !== id) return;
      const banner = el.closest("#agentBusyBanner");
      if (banner) banner.classList.toggle("agent-queued", queued);
    });
    document.querySelectorAll(`[data-queue-badge="${id}"]`).forEach((b) => {
      if (queued && t) {
        const txt = agentQueueBadgeText(t);
        if (b.textContent !== txt) b.textContent = txt;
      }
    });
  }

  function tickAgentLive() {
    const els = document.querySelectorAll("#agentBusyText[data-agent-live]");
    if (!els.length) {
      if (agentLiveTickerId) { clearInterval(agentLiveTickerId); agentLiveTickerId = null; }
      return;
    }
    els.forEach((el) => {
      const tid = el.getAttribute("data-agent-live");
      syncAgentQueueUi(tid);
      const txt = agentLiveText(tid);
      if (el.textContent !== txt) el.textContent = txt;
    });
  }

  function syncAgentLiveTicker() {
    const has = document.querySelector("#agentBusyText[data-agent-live]");
    if (has && !agentLiveTickerId) agentLiveTickerId = setInterval(tickAgentLive, 1000);
    if (!has && agentLiveTickerId) { clearInterval(agentLiveTickerId); agentLiveTickerId = null; }
    if (has) tickAgentLive();
  }

  function applyTaskListView(list) {
    const view = taskListType();
    let out = list.filter((t) => {
      if (view === "accepted") return t.status === "accepted";
      if (view === "rejected") return ["rejected", "declined", "rolled_back"].includes(t.status);
      if (view === "clarify") return taskNeedsClarification(t);
      if (view === "draft") return t.status === "draft" || !t.status;
      return true;
    });
    out = out.slice().sort((a, b) => Number(a.id) - Number(b.id));
    if (taskListOrder() !== "asc") out.reverse();
    return out;
  }

  const TASK_LIST_TYPES = [
    ["all", "Все"],
    ["draft", "Черновики"],
    ["clarify", "На уточнении"],
    ["accepted", "Принятые"],
    ["rejected", "Отклонённые"],
  ];

  function taskListType() {
    const v = state.taskListView;
    // Старые значения объединяли тип «Все» с порядком: all_desc / all_asc.
    if (v === "all_desc" || v === "all_asc") return "all";
    return TASK_LIST_TYPES.some(([val]) => val === v) ? v : "all";
  }

  function taskListOrder() {
    if (state.taskListOrder === "asc" || state.taskListOrder === "desc") return state.taskListOrder;
    return state.taskListView === "all_asc" ? "asc" : "desc";
  }

  let taskTypeMenuOpen = false;

  function setTaskTypeMenuOpen(open, focusItem) {
    taskTypeMenuOpen = !!open;
    const btn = document.getElementById("taskListFilterBtn");
    const menu = document.getElementById("taskListFilterMenu");
    if (btn) btn.setAttribute("aria-expanded", taskTypeMenuOpen ? "true" : "false");
    if (menu) {
      menu.hidden = !taskTypeMenuOpen;
      if (taskTypeMenuOpen && focusItem) {
        const sel = menu.querySelector('[aria-selected="true"]') || menu.querySelector("[role=option]");
        if (sel) sel.focus();
      }
    }
    if (!taskTypeMenuOpen && focusItem && btn) btn.focus();
  }

  function renderTaskListSearch() {
    const q = state.taskListQuery || "";
    return `
      <div class="task-search-field">
        <input type="search" id="taskListSearchInput" class="task-search-input" autocomplete="off" spellcheck="false"
               placeholder="Поиск по № или названию" aria-label="Поиск правок по номеру или названию" value="${esc(q)}" />
        <button type="button" class="task-search-clear" id="taskListSearchClear" aria-label="Очистить поиск" title="Очистить" ${q ? "" : "hidden"}>×</button>
      </div>
    `;
  }

  function renderTaskListFilters() {
    const type = taskListType();
    const order = taskListOrder();
    const typeLabel = (TASK_LIST_TYPES.find(([val]) => val === type) || TASK_LIST_TYPES[0])[1];
    const orderTitle = order === "asc"
      ? "Сначала старые. Нажмите, чтобы показать сначала новые"
      : "Сначала новые. Нажмите, чтобы показать сначала старые";
    const orderIcon = `<svg class="task-order-ico" viewBox="0 0 16 16" width="15" height="15" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
        <path class="task-order-up" d="M5 13V3.5M2.5 6 5 3.5 7.5 6"/>
        <path class="task-order-down" d="M11 3v9.5M8.5 10 11 12.5 13.5 10"/>
      </svg>`;
    return `
      <div class="task-filter-bar" id="taskFilterBar">
        <div class="task-type-dd" id="taskTypeDd">
          <button type="button" class="task-filter-select task-type-dd-btn" id="taskListFilterBtn"
                  aria-haspopup="listbox" aria-expanded="${taskTypeMenuOpen ? "true" : "false"}"
                  aria-label="Сортировка по типам правок: ${esc(typeLabel)}" title="Сортировка по ${esc(typeLabel)}">
            <span class="task-type-dd-label">Сортировка по ${esc(typeLabel)}</span>
            <svg class="task-type-dd-caret" viewBox="0 0 12 12" width="10" height="10" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M2.5 4.5 6 8l3.5-3.5"/></svg>
          </button>
          <div class="task-type-dd-menu" id="taskListFilterMenu" role="listbox" aria-label="Тип правок" ${taskTypeMenuOpen ? "" : "hidden"}>
            ${TASK_LIST_TYPES.map(([val, l]) => `<button type="button" class="task-type-dd-item${val === type ? " is-active" : ""}" role="option" aria-selected="${val === type ? "true" : "false"}" data-task-type="${val}" tabindex="-1">${l}</button>`).join("")}
          </div>
        </div>
        <button type="button" class="task-filter-sort task-order-btn" id="btnTaskListSort" data-order="${order}"
                title="${orderTitle}" aria-label="Порядок правок: ${order === "asc" ? "сначала старые" : "сначала новые"}">${orderIcon}</button>
      </div>
    `;
  }

  function normalizeTaskQuery(q) {
    return String(q || "").toLowerCase().replace(/ё/g, "е").replace(/\s+/g, " ").trim();
  }

  // Фильтрация списка правок поиском без перерисовки (фокус и курсор в поле не теряются).
  function applyTaskListSearch() {
    const input = document.getElementById("taskListSearchInput");
    const list = document.querySelector('.tasks-list[data-scroll-key="tasks-list"]');
    if (!list) return;
    const raw = input ? input.value : (state.taskListQuery || "");
    const q = normalizeTaskQuery(raw);
    const tokens = q ? q.split(" ").filter(Boolean) : [];
    // «3», «#3», «№3», «№ 3» — правки, чей сквозной номер начинается с этих цифр: #3, #30, #31…
    // (совпадения по тексту и времени 12:03 по-прежнему не учитываются).
    const numMatch = q.match(/^[#№]?\s*(\d+)$/);
    const rows = Array.from(list.querySelectorAll(".task-row[data-task-seq]"));
    let shown = 0;
    rows.forEach((el) => {
      let ok = true;
      if (tokens.length) {
        if (numMatch) {
          ok = String(el.getAttribute("data-task-seq") || "").startsWith(String(Number(numMatch[1])));
        } else {
          const hay = normalizeTaskQuery(el.getAttribute("data-task-search") || "");
          ok = tokens.every((t) => hay.includes(t));
        }
      }
      el.hidden = !ok;
      if (ok) shown += 1;
    });
    const emptyEl = document.getElementById("taskSearchEmpty");
    if (emptyEl) {
      emptyEl.hidden = !(rows.length > 0 && shown === 0);
      emptyEl.textContent = "Ничего не найдено по запросу «" + String(raw).trim() + "»";
    }
    const clearBtn = document.getElementById("taskListSearchClear");
    if (clearBtn) clearBtn.hidden = !raw;
    if (input) input.classList.toggle("has-clear", Boolean(raw));
  }

  function tryPatchStandardRouteKeepingSidebar(app, newHtml) {
    const currentShell = app && app.querySelector(":scope > .shell");
    const currentSidebar = currentShell && currentShell.querySelector(":scope > .sidebar");
    if (!currentSidebar) return false;

    const nextRoot = document.createElement("div");
    nextRoot.innerHTML = newHtml;
    const nextShell = nextRoot.querySelector(":scope > .shell");
    const nextSidebar = nextShell && nextShell.querySelector(":scope > .sidebar");
    if (!nextSidebar) return false;

    // Keep the existing sidebar mounted; only the page content is replaced.
    const focusedControl = currentSidebar.contains(document.activeElement) ? document.activeElement : null;
    if (!state.profileMenuOpen) currentSidebar.querySelector(".profile-menu")?.remove();
    nextSidebar.replaceWith(currentSidebar);
    app.replaceChildren(...Array.from(nextRoot.childNodes));
    if (focusedControl && document.contains(focusedControl)) focusedControl.focus({ preventScroll: true });
    return true;
  }

  function render(opts = {}) {
    saveLastNav();
    document.body.classList.toggle("mobile-drawer-open", Boolean(state.mobileMenuOpen && state.profile));
    const app = document.getElementById("app");
    const savedScroll = captureScrollState();
    const previousViewKey = lastRenderedViewKey;
    const nextViewKey = getCurrentViewKey();
    if (!state.authChecked) {
      app.innerHTML = '<div class="auth-page" data-scroll-key="auth-page" style="align-items:center;justify-content:center;color:var(--text-muted)">Загрузка...</div>';
      lastRenderedViewKey = nextViewKey;
      return;
    }
    if (!state.profile) {
      app.innerHTML = renderAuth();
      lastRenderedViewKey = nextViewKey;
      bindAuthEvents();
      restoreScrollState(savedScroll, opts, nextViewKey);
      animateViewChange(app, previousViewKey, nextViewKey);
      return;
    }

    if (state.route === "sites" || state.route === "profile" || state.route === "settings") {
      const standardRoutes = new Set(["sites", "profile", "settings"]);
      const previousRoute = previousViewKey.startsWith("app:") ? previousViewKey.slice(4) : "";
      const pageHtml = (state.route === "sites" ? renderMySites() : state.route === "profile" ? renderProfile() : renderSettings()) + renderMobileDrawer();
      const keepSidebar = previousRoute !== state.route && standardRoutes.has(previousRoute) && standardRoutes.has(state.route);
      if (!keepSidebar || !tryPatchStandardRouteKeepingSidebar(app, pageHtml)) app.innerHTML = pageHtml;
    } else {
      const wsHtml = renderWorkspace() + renderMobileDrawer();
      const sameWorkspace = savedScroll.viewKey === "app:workspace";
      if (!sameWorkspace || !tryPatchWorkspaceKeepingIframe(app, wsHtml)) {
        app.innerHTML = wsHtml;
      }
    }
    if (state.chatSwitchPending) {
      const feed = state.route === "workspace" ? app.querySelector("#chatFeed") : null;
      state.chatSwitchPending = false;
      if (feed && !(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches)) {
        clearTimeout(feed._s4sChatSwitchTimer);
        feed.classList.remove("chat-switch-enter");
        void feed.offsetWidth;
        feed.classList.add("chat-switch-enter");
        feed._s4sChatSwitchTimer = setTimeout(() => feed.classList.remove("chat-switch-enter"), 240);
      }
    }
    lastRenderedViewKey = nextViewKey;
    bindAppEvents();
    restoreScrollState(savedScroll, opts, nextViewKey);
    animateViewChange(app, previousViewKey, nextViewKey);
    if (window.NMVoice && typeof window.NMVoice.syncLockAfterRender === "function") {
      window.NMVoice.syncLockAfterRender();
    }
  }

  function animateViewChange(app, previousViewKey, nextViewKey) {
    if (!app || !previousViewKey || previousViewKey === "loading" || previousViewKey === nextViewKey) return;
    if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const navIndexes = { workspace: 0, sites: 1, profile: 2, settings: 3 };
    const previousRoute = previousViewKey.startsWith("app:") ? previousViewKey.slice(4) : "";
    const nextRoute = nextViewKey.startsWith("app:") ? nextViewKey.slice(4) : "";
    if (navIndexes[previousRoute] != null && navIndexes[nextRoute] != null && previousRoute !== nextRoute) {
      app.querySelectorAll(".nav-list").forEach((nav) => {
        nav.querySelectorAll(".nav-item[data-nav]").forEach((item) => {
          item.classList.toggle("active", item.getAttribute("data-nav") === nextRoute);
        });
        nav.style.setProperty("--nav-active-index", navIndexes[previousRoute]);
        void nav.offsetWidth;
        requestAnimationFrame(() => nav.style.setProperty("--nav-active-index", navIndexes[nextRoute]));
      });
    }
    const standardRoutes = new Set(["sites", "profile", "settings"]);
    const enterTarget = standardRoutes.has(nextRoute) ? app.querySelector(".page-main") : app;
    clearTimeout(app._s4sViewTransitionTimer);
    app.classList.remove("view-entering");
    app.querySelectorAll(".view-entering").forEach((el) => el.classList.remove("view-entering"));
    if (!enterTarget) return;
    void enterTarget.offsetWidth;
    enterTarget.classList.add("view-entering");
    app._s4sViewTransitionTimer = setTimeout(() => enterTarget.classList.remove("view-entering"), 680);
  }

  window.NMRerenderApp = function () { render({ preserveScroll: true }); };

  async function completeServerAuth(user, isNewRegistration = false) {
    previewHtmlCache.clear();
    setProfileFromUser(user);
    state.authError = "";
    state.authFormName = "";
    state.authFormEmail = "";
    state.authFormPass = "";
    state.authFormPass2 = "";
    state.authFormAgree = false;
    state.showPass1 = false;
    state.showPass2 = false;
    if (isNewRegistration) {
      state.onboarded = false;
      localStorage.removeItem(STORAGE_ONBOARDED);
    }
    const requestedHash = parseHashRoute();
    state.route = APP_ROUTES.has(requestedHash) ? requestedHash : "workspace";
    setHashRoute(state.route, true);
    try {
      // Демо-аккаунт общий: после «Войти в демо» всегда открываем учебный сайт,
      // а не последний сайт, сохранённый в этом браузере (например, чужой Git-сайт).
      await loadServerState(null, null, !isDemoSession());
    } catch (e) {
      if (state.profile) toast(e.message, "error");
    }
    render();
  }

  async function performLogout() {
    previewHtmlCache.clear();
    state.profileMenuOpen = false;
    try {
      await api("/api/logout", { method: "POST", body: "{}", skipAuthRedirect: true });
    } catch {
      // ignore network error on logout
    }
    state.profile = null;
    state.sites = [];
    state.tasks = [];
    state.activeTaskId = null;
    state.settingsDraft = null;
    sessionStorage.removeItem(SESSION_API_CFG);
    state.authTab = "login";
    state.authError = "";
    state.authFormPass = "";
    state.authFormPass2 = "";
    state.authFormAgree = false;
    state.showPass1 = false;
    state.showPass2 = false;
    setHashRoute("login", true);
    render();
  }

  function bindPasswordToggle(inputId, btnId, onStateChange, labels = {}) {
    const inp = document.getElementById(inputId);
    const btn = document.getElementById(btnId);
    if (!inp || !btn) return;
    const showLabel = labels.show || "Показать пароль";
    const hideLabel = labels.hide || "Скрыть пароль";
    let focusedBeforeTap = false;
    let savedStart = null;
    let savedEnd = null;
    const rememberFocus = (e) => {
      focusedBeforeTap = document.activeElement === inp;
      if (focusedBeforeTap) {
        try {
          savedStart = inp.selectionStart;
          savedEnd = inp.selectionEnd;
        } catch {
          savedStart = null;
          savedEnd = null;
        }
      }
      e.preventDefault();
    };
    btn.addEventListener("pointerdown", rememberFocus);
    btn.addEventListener("mousedown", rememberFocus);
    btn.onclick = (e) => {
      e.preventDefault();
      const shouldRestoreFocus = focusedBeforeTap || document.activeElement === inp;
      let start = savedStart;
      let end = savedEnd;
      if (document.activeElement === inp) {
        try {
          start = inp.selectionStart;
          end = inp.selectionEnd;
        } catch {}
      }
      focusedBeforeTap = false;
      const show = inp.type === "password";
      inp.type = show ? "text" : "password";
      btn.innerHTML = show ? ICONS.eyeOff : ICONS.eye;
      btn.setAttribute("aria-pressed", show ? "true" : "false");
      btn.setAttribute("aria-label", show ? hideLabel : showLabel);
      if (typeof onStateChange === "function") onStateChange(show);
      if (shouldRestoreFocus) {
        try {
          inp.focus({ preventScroll: true });
          if (start !== null && end !== null) {
            inp.setSelectionRange(start, end);
          }
        } catch {}
      }
    };
  }

  // Наклон декоративного окна «Ваш сайт» на экране входа вслед за курсором (только мышь, без reduced-motion).
  function bindAuthMockupTilt() {
    const card = document.querySelector(".auth-aside .mockup-window");
    if (!card || typeof window.matchMedia !== "function") return;
    const fine = window.matchMedia("(hover: hover) and (pointer: fine)").matches;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!fine || reduced) return;
    card.onpointermove = (e) => {
      const r = card.getBoundingClientRect();
      if (!r.width || !r.height) return;
      const x = (e.clientX - r.left) / r.width - 0.5;
      const y = (e.clientY - r.top) / r.height - 0.5;
      card.classList.add("is-hovering");
      card.style.setProperty("--mockup-tilt-x", (-y * 6.5).toFixed(2) + "deg");
      card.style.setProperty("--mockup-tilt-y", (x * 7.5).toFixed(2) + "deg");
    };
    card.onpointerleave = () => {
      card.classList.remove("is-hovering");
      card.style.removeProperty("--mockup-tilt-x");
      card.style.removeProperty("--mockup-tilt-y");
    };
  }

  function bindAuthEvents() {
    bindAuthMockupTilt();
    const clearAuthError = (fieldId) => {
      const map = { authName: "name", authEmail: "email", authPass: "pass", authPass2: "pass2", authAgree: "agree" };
      const key = map[fieldId];
      if (key && state.authFieldErrors && state.authFieldErrors[key]) {
        delete state.authFieldErrors[key];
        const el = document.getElementById(fieldId);
        if (el) { el.classList.remove("is-invalid"); el.removeAttribute("aria-invalid"); }
      }
      if (!state.authError) return;
      state.authError = "";
      const errEl = document.querySelector("#authForm .form-error");
      if (errEl) errEl.remove();
    };

    const guest = document.getElementById("btnGuestLogin");
    if (guest) guest.onclick = async () => {
      if (state.authSubmitting) return;
      if (!state.demoLoginEnabled) {
        state.authError = "Демо-вход отключён на этом сервере. Войдите по почте и паролю или зарегистрируйтесь.";
        render();
        return;
      }
      state.authSubmitting = true;
      state.authError = "";
      render();
      try {
        const result = await api("/api/demo-login", { method: "POST", body: "{}", skipAuthRedirect: true });
        state.authSubmitting = false;
        state.onboarded = true;
        try { localStorage.setItem(STORAGE_ONBOARDED, "1"); } catch {}
        await completeServerAuth(result.user);
      } catch (error) {
        state.authSubmitting = false;
        state.authError = error.message || "Не удалось открыть демо.";
        render();
      }
    };
    const tabLogin = document.getElementById("tabLogin");
    const tabReg = document.getElementById("tabRegister");
    // Переключение вкладок входа: сначала скользит синяя подложка, затем меняется форма.
    let authTabSwitchTimer = null;
    const selectAuthTab = (target) => {
      if (!tabLogin || !tabReg) return navigateTo(target);
      if (authTabSwitchTimer) {
        window.clearTimeout(authTabSwitchTimer);
        authTabSwitchTimer = null;
      }
      const isRegister = target === "register";
      tabLogin.classList.toggle("active", !isRegister);
      tabReg.classList.toggle("active", isRegister);
      tabLogin.setAttribute("aria-selected", String(!isRegister));
      tabReg.setAttribute("aria-selected", String(isRegister));
      if (target === state.authTab) return;
      const reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      if (reduceMotion) return navigateTo(target);
      authTabSwitchTimer = window.setTimeout(() => {
        authTabSwitchTimer = null;
        navigateTo(target);
      }, 320);
    };
    if (tabLogin) tabLogin.onclick = () => selectAuthTab("login");
    if (tabReg) tabReg.onclick = () => selectAuthTab("register");

    const nameInp = document.getElementById("authName");
    if (nameInp) nameInp.oninput = (e) => { state.authFormName = e.target.value; clearAuthError("authName"); };
    const emailInp = document.getElementById("authEmail");
    if (emailInp) emailInp.oninput = (e) => { state.authFormEmail = e.target.value; clearAuthError("authEmail"); };

    const passInp = document.getElementById("authPass");
    if (passInp) passInp.oninput = (e) => { state.authFormPass = e.target.value; clearAuthError("authPass"); };
    const pass2Inp = document.getElementById("authPass2");
    if (pass2Inp) pass2Inp.oninput = (e) => { state.authFormPass2 = e.target.value; clearAuthError("authPass2"); };
    const agreeInp = document.getElementById("authAgree");
    if (agreeInp) agreeInp.onchange = (e) => { state.authFormAgree = Boolean(e.target.checked); clearAuthError("authAgree"); };

    bindPasswordToggle("authPass", "togglePass1", (show) => { state.showPass1 = show; }, {
      show: "Показать пароль",
      hide: "Скрыть пароль",
    });
    bindPasswordToggle("authPass2", "togglePass2", (show) => { state.showPass2 = show; }, {
      show: "Показать повтор пароля",
      hide: "Скрыть повтор пароля",
    });

    document.querySelectorAll("[data-legal]").forEach((el) => {
      el.onclick = () => openLegalModal(el.getAttribute("data-legal"));
    });

    const showOauthInfo = (provider) => {
      state.authError = `Вход через ${provider} скоро появится. Войдите по почте и паролю.`;
      render();
    };
    const vkBtn = document.getElementById("oauthVk");
    if (vkBtn) vkBtn.onclick = () => showOauthInfo("ВКонтакте");
    const yBtn = document.getElementById("oauthYandex");
    if (yBtn) yBtn.onclick = () => showOauthInfo("Яндекс");

    const form = document.getElementById("authForm");
    if (form) {
      form.onsubmit = async (e) => {
        e.preventDefault();
        if (state.authSubmitting) return;
        const isReg = state.authTab === "register";
        const email = (document.getElementById("authEmail").value || "").trim();
        const pass = document.getElementById("authPass").value || "";
        state.authFormEmail = email;
        state.authFormPass = pass;
        state.authFieldErrors = {};

        // Проверяем все поля сразу, чтобы подсветить каждую ошибку, а не только первую.
        const fieldErrors = {};
        const issues = [];
        if (!email) {
          fieldErrors.email = true;
          issues.push("Введите электронную почту.");
        } else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
          fieldErrors.email = true;
          issues.push("Введите корректную электронную почту.");
        }
        if (isReg) {
          const name = (document.getElementById("authName").value || "").trim();
          const pass2 = document.getElementById("authPass2").value || "";
          const agree = document.getElementById("authAgree").checked;
          state.authFormName = name;
          state.authFormPass2 = pass2;
          state.authFormAgree = Boolean(agree);
          if (!name) {
            fieldErrors.name = true;
            issues.push("Укажите ваше имя.");
          } else if (name.length > 80) {
            fieldErrors.name = true;
            issues.push("Имя не должно превышать 80 символов.");
          }
          if (!pass) {
            fieldErrors.pass = true;
            issues.push("Введите пароль.");
          } else if (pass.length < 8) {
            fieldErrors.pass = true;
            issues.push("Пароль должен содержать не менее 8 символов.");
          }
          if (!pass2) {
            fieldErrors.pass2 = true;
            issues.push("Повторите пароль.");
          } else if (pass !== pass2) {
            fieldErrors.pass2 = true;
            fieldErrors.pass = true;
            issues.push("Пароли не совпадают.");
          }
          if (!agree) {
            fieldErrors.agree = true;
            issues.push("Нужно принять условия использования и политику конфиденциальности.");
          }
          if (issues.length) {
            state.authFieldErrors = fieldErrors;
            state.authError = issues.length === 1 ? issues[0] : "Исправьте отмеченные поля: " + issues.join(" ");
            render();
            return;
          }
          state.authSubmitting = true;
          state.authError = "";
          render();
          try {
            const res = await api("/api/register", {
              method: "POST",
              body: JSON.stringify({ name, email, password: pass }),
              skipAuthRedirect: true,
            });
            state.authSubmitting = false;
            await completeServerAuth(res.user, true);
          } catch (err) {
            state.authSubmitting = false;
            state.authError = err.message || "Не удалось создать аккаунт.";
            render();
          }
        } else {
          if (!pass) {
            fieldErrors.pass = true;
            issues.push("Введите пароль.");
          }
          if (issues.length) {
            state.authFieldErrors = fieldErrors;
            state.authError = issues.length === 1 ? issues[0] : "Исправьте отмеченные поля: " + issues.join(" ");
            render();
            return;
          }
          state.authSubmitting = true;
          state.authError = "";
          render();
          try {
            const res = await api("/api/login", {
              method: "POST",
              body: JSON.stringify({ email, password: pass }),
              skipAuthRedirect: true,
            });
            state.authSubmitting = false;
            await completeServerAuth(res.user, false);
          } catch (err) {
            state.authSubmitting = false;
            state.authError = err.message || "Неверный email или пароль";
            state.authFieldErrors = { email: true, pass: true };
            render();
          }
        }
      };
    }
  }

  // Вынесено из bindAppEvents: вызывается также из applyPickedElement / exitBuilderMode / handleBuilderSendTask.
  function setPreviewFullscreen(on) {
    state.previewFullscreen = Boolean(on);
    const col = document.getElementById("previewCol");
    const btn = document.getElementById("btnPreviewFullscreen");
    if (col) {
      col.classList.toggle("is-fullscreen", state.previewFullscreen);
      if (state.previewFullscreen) {
        col.style.width = "";
      } else if (!state.builderActive && state.previewColWidth) {
        col.style.width = Math.min(state.previewColWidth, getPreviewMaxWidth()) + "px";
      }
    }
    if (btn) {
      btn.textContent = state.previewFullscreen ? "Свернуть" : "На весь экран";
      btn.title = state.previewFullscreen ? "Выйти из полноэкранного режима (Esc)" : "Открыть предпросмотр на весь экран";
    }
  }

  function bindAppEvents() {
    bindAnimatedSelects();
    const openMobDrawer = () => {
      state.profileMenuOpen = false;
      state.mobileDrawerMode = getActiveSite() ? "detail" : "sites";
      state.mobileMenuOpen = true;
      render();
    };
    const btnMob = document.getElementById("btnMobileMenu");
    if (btnMob) btnMob.onclick = openMobDrawer;
    const btnMobTop = document.getElementById("btnMobTopMenu");
    if (btnMobTop) btnMobTop.onclick = openMobDrawer;

    const btnMobPrevToggle = document.getElementById("btnMobPreviewToggle");
    if (btnMobPrevToggle) {
      btnMobPrevToggle.onclick = () => {
        state.profileMenuOpen = false;
        state.mobileMenuOpen = false;
        state.mobilePreviewOpen = !state.mobilePreviewOpen;
        render();
      };
    }
    const btnMobPrevClose = document.getElementById("btnMobPreviewClose");
    if (btnMobPrevClose) {
      btnMobPrevClose.onclick = () => {
        state.mobilePreviewOpen = false;
        state.pickerActive = false;
        render();
      };
    }
    const btnMobPickElem = document.getElementById("btnMobPickElem");
    if (btnMobPickElem) {
      btnMobPickElem.onclick = () => {
        closePickerMenu();
        state.builderActive = false;
        leaveCodeView();
        if (window.innerWidth <= 1100) {
          state.pickerActive = true;
          state.mobilePreviewOpen = true;
        } else {
          state.pickerActive = !state.pickerActive;
        }
        render();
      };
    }
    const btnOpenBuilderTool = document.getElementById("btnOpenBuilderTool");
    if (btnOpenBuilderTool) {
      btnOpenBuilderTool.onclick = () => {
        closePickerMenu();
        leaveCodeView();
        state.builderActive = true;
        state.pickerActive = false;
        state.builderMobileView = "editor";
        if (window.innerWidth <= 1100) state.mobilePreviewOpen = true;
        render();
      };
    }
    const btnMobProfile = document.getElementById("btnMobProfileTrigger");
    if (btnMobProfile) {
      btnMobProfile.onclick = (e) => {
        e.stopPropagation();
        if (state.profileMenuOpen) { closeProfileMenuSmooth(); return; }
        state.profileMenuOpen = true;
        render({ preserveScroll: true });
      };
    }
    const btnMobQuickRep = document.getElementById("btnMobQuickReport");
    if (btnMobQuickRep) btnMobQuickRep.onclick = () => openReportModal("stats");
    const btnMobQuickClientRep = document.getElementById("btnMobQuickClientReport");
    if (btnMobQuickClientRep) btnMobQuickClientRep.onclick = () => openReportModal("client");
    const btnMobQuickApi = document.getElementById("btnMobQuickApi");
    if (btnMobQuickApi) btnMobQuickApi.onclick = openApiModal;

    const mobBack = document.getElementById("mobileDrawerBackdrop");
    if (mobBack) {
      mobBack.onclick = (e) => {
        if (e.target === mobBack) { state.mobileMenuOpen = false; render(); }
      };
    }
    const btnMobClose = document.getElementById("btnCloseMobileDrawer");
    if (btnMobClose) btnMobClose.onclick = () => { state.mobileMenuOpen = false; render(); };
    const btnMobBack = document.getElementById("mobDrawerBack");
    if (btnMobBack) btnMobBack.onclick = () => { state.mobileDrawerMode = "sites"; render(); };
    const btnMobCurVer = document.getElementById("mobCurrentVersion");
    if (btnMobCurVer) {
      btnMobCurVer.onclick = () => {
        state.activeTaskId = null;
        state.mobileMenuOpen = false;
        state.route = "workspace";
        render();
        openVersionTreeModal();
      };
    }
    const btnMobNewTask = document.getElementById("mobNewTask");
    if (btnMobNewTask) {
      btnMobNewTask.onclick = () => {
        state.activeTaskId = null;
        state.mobileMenuOpen = false;
        state.mobilePreviewOpen = false;
        state.route = "workspace";
        render();
        const inp = document.getElementById("composerInput");
        if (inp) inp.focus();
      };
    }
    const mobSearchEl = document.getElementById("mobTaskSearch");
    if (mobSearchEl) {
      mobSearchEl.oninput = (e) => {
        state.taskSearch = e.target.value;
        render();
      };
    }
    document.querySelectorAll("[data-mob-site]").forEach((el) => {
      el.onclick = async () => {
        const sid = Number(el.getAttribute("data-mob-site"));
        state.onboarded = true;
        try { localStorage.setItem(STORAGE_ONBOARDED, "1"); } catch {}
        syncUserSettingsToDb({ onboarded: true });
        state.mobileDrawerMode = "detail";
        if (sid === Number(state.activeSiteId)) {
          state.route = "workspace";
          render();
          return;
        }
        state.mobileMenuOpen = false;
        state.mobilePreviewOpen = false;
        state.route = "workspace";
        try {
          await loadServerState(sid, null);
        } catch (err) {
          toast("Не удалось открыть сайт: " + (err?.message || "ошибка загрузки"), "error");
        }
        state.chatSwitchPending = true;
        render();
      };
    });
    document.querySelectorAll("[data-mob-task]").forEach((el) => {
      el.onclick = () => {
        state.activeTaskId = Number(el.getAttribute("data-mob-task"));
        state.showRejectBox = false;
        state.previewNonce = Date.now();
        state.chatSwitchPending = true;
        state.mobileMenuOpen = false;
        state.mobilePreviewOpen = false;
        state.route = "workspace";
        render();
      };
    });
    const mobAddSite = document.getElementById("mobAddSiteBtn");
    if (mobAddSite) mobAddSite.onclick = () => { state.mobileMenuOpen = false; render(); openConnectSiteModal(); };
    const mobRep = document.getElementById("mobOpenReport");
    if (mobRep) mobRep.onclick = () => { state.mobileMenuOpen = false; render(); openReportModal("stats"); };
    const mobClientRep = document.getElementById("mobOpenClientReport");
    if (mobClientRep) mobClientRep.onclick = () => { state.mobileMenuOpen = false; render(); openReportModal("client"); };
    const mobAud = document.getElementById("mobOpenAudit");
    if (mobAud) mobAud.onclick = () => { state.mobileMenuOpen = false; render(); openAuditModal(getActiveTask()); };
    const mobTree = document.getElementById("mobOpenTree");
    if (mobTree) mobTree.onclick = () => { state.mobileMenuOpen = false; render(); openVersionTreeModal(); };
    const mobSet = document.getElementById("mobOpenSettings");
    if (mobSet) mobSet.onclick = () => { state.mobileMenuOpen = false; state.mobilePreviewOpen = false; navigateTo("settings"); };
    const mobOpenBuilder = document.getElementById("mobOpenBuilder");
    if (mobOpenBuilder) {
      mobOpenBuilder.onclick = () => {
        leaveCodeView();
        state.mobileMenuOpen = false;
        state.onboarded = true;
        try { localStorage.setItem(STORAGE_ONBOARDED, "1"); } catch {}
        state.builderActive = true;
        state.pickerActive = false;
        state.mobilePreviewOpen = true;
        if (state.route !== "workspace") {
          navigateTo("workspace");
          state.mobilePreviewOpen = true;
          render();
        } else {
          render();
        }
        requestAnimationFrame(() => {
          const bp = document.getElementById("builderPanelRoot");
          if (bp) bp.scrollIntoView({ behavior: "smooth", block: "start" });
        });
      };
    }
    const mobOut = document.getElementById("mobLogoutBtn");
    if (mobOut) mobOut.onclick = () => { state.mobileMenuOpen = false; performLogout(); };
    // Profile menu toggle
    const pBtn = document.getElementById("profileTriggerBtn");
    if (pBtn) {
      pBtn.onclick = (e) => {
        e.stopPropagation();
        if (state.profileMenuOpen) { closeProfileMenuSmooth(); return; }
        state.profileMenuOpen = true;
        render({ preserveScroll: true });
      };
    }

    document.querySelectorAll('[data-profile-action="switch"]').forEach((el) => {
      el.onclick = () => guardUnsavedSettings(() => { performLogout(); });
    });
    document.querySelectorAll('[data-profile-action="logout"]').forEach((el) => {
      el.onclick = () => guardUnsavedSettings(() => { performLogout(); });
    });

    // Navigation buttons
    document.querySelectorAll("[data-nav]").forEach((el) => {
      el.onclick = () => {
        const target = el.getAttribute("data-nav");
        navigateTo(target);
      };
    });

    // Smart S4S brand logo click:
    // - If a site is selected and user is NOT in its chat -> return to that site's chat (keeping activeSiteId & activeTaskId)
    // - If already in that site's chat -> go to "Мои сайты"
    // - If no site selected -> go to "Мои сайты"
    document.querySelectorAll("[data-brand-home]").forEach((el) => {
      el.onclick = () => {
        const hasSelectedSite = Boolean(state.activeSiteId && state.sites.some((s) => s.id === state.activeSiteId));
        if (hasSelectedSite) {
          if (state.route !== "workspace") {
            navigateTo("workspace");
            return;
          }
          if (state.builderActive || state.mobilePreviewOpen) {
            state.builderActive = false;
            state.mobilePreviewOpen = false;
            if (window.NMBuilder) window.NMBuilder.sync({ active: false });
            render();
            return;
          }
        }
        navigateTo("sites");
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
        localStorage.setItem(STORAGE_ONBOARDED, "1"); syncUserSettingsToDb({ onboarded: true });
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
    document.querySelectorAll("#btnOpenReport").forEach((b) => { b.onclick = () => openReportModal("stats"); });
    document.querySelectorAll("#btnOpenClientReport").forEach((b) => { b.onclick = () => openReportModal("client"); });
    const btnApi = document.getElementById("btnOpenApi");
    if (btnApi) btnApi.onclick = openApiModal;

    // Workspace rail & tasks
    function isPrimaryTrainingSite(site) {
      return Boolean(site && (site.is_primary || site.slug === "open-city"));
    }

    async function removeSite(siteId) {
      const site = state.sites.find((item) => item.id === siteId);
      if (!site) return;
      if (isPrimaryTrainingSite(site)) {
        toast("Учебный сайт «Центр „Открытый город“» нельзя удалить.", "error");
        return;
      }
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
        await withBusy("Загружаю сайт...", async () => {
          await loadServerState(sid);
          state.chatSwitchPending = true;
        });
      };
      el.oncontextmenu = (event) => {
        event.preventDefault();
        document.getElementById("siteContextMenu")?.remove();
        const ctxSiteId = Number(el.getAttribute("data-select-site"));
        if (isPrimaryTrainingSite(state.sites.find((item) => item.id === ctxSiteId))) return;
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
        localStorage.setItem(STORAGE_ONBOARDED, "1"); syncUserSettingsToDb({ onboarded: true });
        state.route = "workspace";
        if (window.location.hash !== "#/workspace") window.location.hash = "#/workspace";
        await withBusy("Открываю сайт...", async () => {
          await loadServerState(sid);
          state.chatSwitchPending = true;
        });
      };
    });
    document.querySelectorAll("[data-site-settings]").forEach((btn) => {
      btn.onclick = (e) => {
        e.stopPropagation();
        const sid = Number(btn.getAttribute("data-site-settings"));
        const siteObj = state.sites.find((x) => x.id === sid);
        if (!siteObj) return;
        const repo = siteObj.repository || null;
        const isPrimary = siteObj.slug === "open-city" || Boolean(siteObj.is_primary);
        const demo = isDemoSession();
        const lockPrimaryMeta = isPrimary && demo;
        openModal({
          title: "Настройка подключения сайта",
          bodyHtml: `
            <div id="siteSettingsError"></div>
            <div class="field">
              <label for="siteSettingsName">Название сайта</label>
              <input id="siteSettingsName" class="input" type="text" maxlength="120" value="${esc(siteObj.name || "")}"${lockPrimaryMeta ? " disabled" : ""} />
            </div>
            <div class="field">
              <label for="siteSettingsDomain">Домен</label>
              <input id="siteSettingsDomain" class="input" type="text" maxlength="120" value="${esc(siteObj.domain || "")}"${lockPrimaryMeta ? " disabled" : ""} />
            </div>
            ${isPrimary ? `<div class="alert-box info">Учебный сайт кейса нельзя переподключить к репозиторию.${lockPrimaryMeta ? " Название и домен эталона защищены в демо-режиме." : " Можно изменить название и домен."}</div>` : `
            <div class="field">
              <label for="siteSettingsRepoUrl">HTTPS-ссылка на репозиторий</label>
              <input id="siteSettingsRepoUrl" class="input" placeholder="https://github.com/owner/repository" autocomplete="off" value="${esc(repo ? repo.url || "" : "")}" />
              <small>${repo ? "Чтобы переподключить сайт, измените ссылку, ветку или папку. Текущая рабочая копия будет заменена содержимым репозитория." : "Сейчас сайт не связан с репозиторием. Укажите ссылку, чтобы подключить его; текущие файлы будут заменены содержимым репозитория."}</small>
            </div>
            <div class="field">
              <label for="siteSettingsBranch">Ветка (пусто — основная автоматически)</label>
              <input id="siteSettingsBranch" class="input" placeholder="main" autocomplete="off" value="${esc(repo ? repo.branch || "" : "")}" />
            </div>
            <div class="field">
              <label for="siteSettingsPath">Папка сайта внутри репозитория (пусто — автопоиск)</label>
              <input id="siteSettingsPath" class="input" placeholder="Например: docs, dist, frontend или пусто" autocomplete="off" value="${esc(repo ? repo.site_path || "" : "")}" />
            </div>
            <div class="field">
              <label style="display:flex;align-items:center;gap:8px;cursor:pointer;font-weight:600">
                <input id="siteSettingsPrivate" type="checkbox" class="s4s-check" ${demo ? "disabled" : ""} />
                Закрытый (приватный) репозиторий — указать токен доступа
              </label>
              <div id="siteSettingsTokenWrap" class="hidden" style="margin-top:8px">
                <input id="siteSettingsToken" type="password" class="input" placeholder="ghp_... или Personal Access Token" autocomplete="new-password" data-lpignore="true" data-1p-ignore="true" spellcheck="false" disabled />
                <small>Токен не сохраняется на сервере.</small>
              </div>
            </div>
            `}
          `,
          footHtml: '<button type="button" class="btn btn-outline btn-sm" id="siteSettingsCancel">Отмена</button><button type="button" class="btn btn-blue btn-sm" id="siteSettingsSave">Сохранить</button>',
          onMount: () => {
            const nameInp = document.getElementById("siteSettingsName");
            const domainInp = document.getElementById("siteSettingsDomain");
            const urlInp = document.getElementById("siteSettingsRepoUrl");
            const branchInp = document.getElementById("siteSettingsBranch");
            const pathInp = document.getElementById("siteSettingsPath");
            const privCheck = document.getElementById("siteSettingsPrivate");
            const tokenWrap = document.getElementById("siteSettingsTokenWrap");
            const tokenInp = document.getElementById("siteSettingsToken");
            const errBox = document.getElementById("siteSettingsError");
            const saveBtn = document.getElementById("siteSettingsSave");
            const cancelBtn = document.getElementById("siteSettingsCancel");
            if (privCheck) privCheck.addEventListener("change", () => {
              tokenWrap.classList.toggle("hidden", !privCheck.checked);
              tokenInp.disabled = !privCheck.checked;
              if (!privCheck.checked) tokenInp.value = "";
            });
            cancelBtn.onclick = closeModal;
            saveBtn.onclick = async () => {
              const name = (nameInp.value || "").trim();
              errBox.innerHTML = "";
              if (!name && !lockPrimaryMeta) {
                errBox.innerHTML = '<div class="alert-box danger">Введите название сайта.</div>';
                nameInp.classList.add("is-invalid");
                nameInp.focus();
                return;
              }
              const payload = lockPrimaryMeta ? {} : { name, domain: (domainInp.value || "").trim() };
              if (!isPrimary && urlInp) {
                const url = (urlInp.value || "").trim();
                const branch = (branchInp.value || "").trim();
                const sitePath = (pathInp.value || "").trim();
                const token = privCheck && privCheck.checked ? (tokenInp.value || "").trim() : "";
                const repoChanged = !repo
                  || url !== (repo.url || "")
                  || branch !== (repo.branch || "")
                  || sitePath !== (repo.site_path || "")
                  || Boolean(token);
                if (url && repoChanged) {
                  if (repo && !window.confirm("Переподключить сайт к репозиторию? Текущая рабочая копия будет заменена содержимым репозитория.")) return;
                  payload.repository_url = url;
                  payload.branch = branch;
                  payload.site_path = sitePath;
                  if (token) payload.repository_token = token;
                }
              }
              saveBtn.disabled = true;
              cancelBtn.disabled = true;
              const prev = saveBtn.textContent;
              saveBtn.textContent = payload.repository_url ? "Загружаю репозиторий..." : "Сохраняю...";
              try {
                await api("/api/sites/" + sid, { method: "PATCH", body: JSON.stringify(payload) });
                closeModal();
                previewHtmlCache.clear();
                toast("Настройки подключения сайта сохранены", "success");
                await loadServerState(state.activeSiteId || sid);
                render();
              } catch (err) {
                const hint = err && err.hint ? " " + err.hint : "";
                errBox.innerHTML = '<div class="alert-box danger">' + esc(((err && err.message) || "Не удалось сохранить настройки сайта.") + hint) + '</div>';
                saveBtn.disabled = false;
                cancelBtn.disabled = false;
                saveBtn.textContent = prev;
              }
            };
          },
        });
      };
    });
    document.querySelectorAll("[data-rename-site]").forEach((btn) => {
      btn.onclick = (e) => {
        e.stopPropagation();
        const sid = Number(btn.getAttribute("data-rename-site"));
        const siteObj = state.sites.find((x) => x.id === sid);
        if (!siteObj) return;
        openModal({
          title: "Переименовать сайт",
          bodyHtml: `<div class="field"><label for="renameSiteInput">Новое название</label><input id="renameSiteInput" class="input" type="text" maxlength="120" value="${esc(siteObj.name || "")}" /></div><div id="renameSiteErr" style="color:var(--red);font-size:12.5px;margin-top:6px"></div>`,
          footHtml: `<button type="button" class="btn btn-outline btn-sm" id="renameSiteCancel">Отмена</button><button type="button" class="btn btn-blue btn-sm" id="renameSiteSave">Сохранить</button>`,
          onMount: () => {
            const inp = document.getElementById("renameSiteInput");
            const errEl = document.getElementById("renameSiteErr");
            if (inp) { inp.focus(); inp.select(); }
            document.getElementById("renameSiteCancel").onclick = closeModal;
            const doSave = async () => {
              const val = (inp ? inp.value : "").trim();
              if (!val) { if (errEl) errEl.textContent = "Введите название сайта."; return; }
              try {
                await api(`/api/sites/${sid}`, { method: "PATCH", body: JSON.stringify({ name: val }) });
                closeModal();
                toast("Название сайта обновлено", "success");
                await loadServerState(state.activeSiteId || sid);
                render();
              } catch (err) {
                if (errEl) errEl.textContent = err.message || "Не удалось переименовать сайт.";
              }
            };
            document.getElementById("renameSiteSave").onclick = doSave;
            if (inp) inp.onkeydown = (ke) => { if (ke.key === "Enter") { ke.preventDefault(); doSave(); } };
          },
        });
      };
    });
    const taskFilterBtn = document.getElementById("taskListFilterBtn");
    const taskFilterMenu = document.getElementById("taskListFilterMenu");
    if (taskFilterBtn && taskFilterMenu) {
      taskFilterBtn.onclick = (e) => {
        e.stopPropagation();
        setTaskTypeMenuOpen(!taskTypeMenuOpen);
      };
      taskFilterBtn.onkeydown = (e) => {
        if (e.key === "ArrowDown" || e.key === "ArrowUp") {
          e.preventDefault();
          setTaskTypeMenuOpen(true, true);
        }
      };
      taskFilterMenu.querySelectorAll("[data-task-type]").forEach((item) => {
        item.onclick = (e) => {
          e.stopPropagation();
          state.taskListView = item.getAttribute("data-task-type") || "all";
          state.taskListOrder = taskListOrder();
          taskTypeMenuOpen = false;
          render({ preserveScroll: true });
          const b = document.getElementById("taskListFilterBtn");
          if (b) b.focus();
        };
      });
      taskFilterMenu.onkeydown = (e) => {
        const items = Array.from(taskFilterMenu.querySelectorAll("[data-task-type]"));
        const idx = items.indexOf(document.activeElement);
        if (e.key === "ArrowDown" || e.key === "ArrowUp") {
          e.preventDefault();
          const next = e.key === "ArrowDown" ? Math.min(items.length - 1, idx + 1) : Math.max(0, idx - 1);
          if (items[next]) items[next].focus();
        } else if (e.key === "Escape") {
          e.preventDefault();
          e.stopPropagation();
          setTaskTypeMenuOpen(false, true);
        } else if (e.key === "Tab") {
          setTaskTypeMenuOpen(false);
        }
      };
    }
    const btnTaskSort = document.getElementById("btnTaskListSort");
    if (btnTaskSort) btnTaskSort.onclick = () => {
      state.taskListOrder = taskListOrder() === "asc" ? "desc" : "asc";
      state.taskListView = taskListType();
      taskTypeMenuOpen = false;
      render({ preserveScroll: true });
    };
    const taskSearchInput = document.getElementById("taskListSearchInput");
    if (taskSearchInput) {
      taskSearchInput.oninput = () => {
        state.taskListQuery = taskSearchInput.value;
        applyTaskListSearch();
      };
      taskSearchInput.onkeydown = (e) => {
        if (e.key === "Escape" && taskSearchInput.value) {
          e.stopPropagation();
          taskSearchInput.value = "";
          state.taskListQuery = "";
          applyTaskListSearch();
        }
      };
    }
    const taskSearchClear = document.getElementById("taskListSearchClear");
    if (taskSearchClear) taskSearchClear.onclick = () => {
      state.taskListQuery = "";
      const inp = document.getElementById("taskListSearchInput");
      if (inp) { inp.value = ""; inp.focus(); }
      applyTaskListSearch();
    };
    applyTaskListSearch();
    syncAgentLiveTicker();

    document.querySelectorAll("[data-select-task]").forEach((el) => {
      el.onclick = () => {
        state.activeTaskId = Number(el.getAttribute("data-select-task"));
        state.showRejectBox = false;
        state.previewNonce = Date.now();
        state.chatSwitchPending = true;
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
        state.activeTaskId = null;
        state.showRejectBox = false;
        state.examplesOpen = false;
        state.chatError = "";
        render();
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

    const btnTaskCard = document.getElementById("btnOpenTaskCard");
    if (btnTaskCard) btnTaskCard.onclick = () => openTaskCardModal(getActiveTask());
    const btnAudit = document.getElementById("btnOpenAudit");
    if (btnAudit) btnAudit.onclick = () => openAuditModal(getActiveTask());
    const btnPublish = document.getElementById("btnPublishRepository");
    if (btnPublish) btnPublish.onclick = () => openRepositoryPublish(getActiveSite());
    const btnSync = document.getElementById("btnSyncRepository");
    if (btnSync) btnSync.onclick = () => openRepositorySync(getActiveSite());

    // Quick examples T1-T8
    const suggestions = document.getElementById("btnSiteSuggestions");
    if (suggestions) suggestions.onclick = () => handleSiteSuggestions(false);
    const btnEx = document.getElementById("btnToggleExamples");
    const rerenderExamplesKeepingChatBottom = () => {
      const feed = document.getElementById("chatFeed");
      const atBottom = !feed || (feed.scrollHeight - feed.scrollTop - feed.clientHeight) < 48;
      render({ preserveScroll: true, scrollChatToBottom: atBottom });
    };
    const btnExEmpty = document.getElementById("btnQuickExamplesEmpty");
    if (btnEx) btnEx.onclick = () => { if (state.examplesOpen) { closeExamplesSmooth(); return; } state.examplesOpen = true; rerenderExamplesKeepingChatBottom(); };
    if (btnExEmpty) btnExEmpty.onclick = () => { state.examplesOpen = true; rerenderExamplesKeepingChatBottom(); };
    document.querySelectorAll("[data-preset-template]").forEach((el) => {
      el.onclick = () => applyPresetTemplate(el.getAttribute("data-preset-template"));
    });

    // Composer
    const compInput = document.getElementById("composerInput");
    if (compInput) {
      const autoResizeComposer = () => {
        compInput.style.height = "auto";
        const maxH = 160;
        const next = Math.min(compInput.scrollHeight, maxH);
        compInput.style.height = (compInput.value ? next : Math.min(compInput.scrollHeight, maxH)) + "px";
        compInput.style.overflowY = compInput.scrollHeight > maxH ? "auto" : "hidden";
        if (compInput.value) compInput.scrollTop = compInput.scrollHeight;
      };
      window.NMAutosizeComposer = autoResizeComposer;
      autoResizeComposer();
      compInput.oninput = (e) => {
        state.composerText = e.target.value;
        autoResizeComposer();
      };
      compInput.addEventListener("paste", () => { setTimeout(autoResizeComposer, 0); });
      compInput.addEventListener("cut", () => { setTimeout(autoResizeComposer, 0); });
      compInput.onkeydown = (e) => {
        if (e.key === "Enter" && !e.shiftKey) {
          e.preventDefault();
          const form = document.getElementById("composerForm");
          if (form) form.requestSubmit();
        }
      };
      compInput.onfocus = () => {
        if (window.innerWidth <= 768) document.body.classList.add("mob-kbd-open");
      };
      compInput.onblur = () => {
        setTimeout(() => {
          const ae = document.activeElement;
          if (!ae || (ae.tagName !== "INPUT" && ae.tagName !== "TEXTAREA")) {
            document.body.classList.remove("mob-kbd-open");
          }
        }, 120);
      };
    }
    const btnComposerMic = document.getElementById("btnComposerMic");
    const compInpForMic = document.getElementById("composerInput");
    if (btnComposerMic && compInpForMic && window.NMVoice) {
      window.NMVoice.attach(btnComposerMic, compInpForMic, (val) => { state.composerText = val; });
    }
    const btnDismissErr = document.getElementById("btnDismissChatError");
    if (btnDismissErr) {
      btnDismissErr.onclick = () => {
        state.chatError = "";
        render();
      };
    }

    const compForm = document.getElementById("composerForm");
    if (compForm) {
      compForm.onsubmit = (e) => {
        e.preventDefault();
        handleSendComposer();
      };
    }
    const btnAttach = document.getElementById("btnComposerAttach");
    const fileInput = document.getElementById("composerFileInput");
    if (btnAttach && fileInput) {
      btnAttach.onclick = () => { if (!state.busy) fileInput.click(); };
      fileInput.onchange = async () => {
        const files = Array.from(fileInput.files || []);
        fileInput.value = "";
        if (!files.length) return;
        state.chatError = "";
        for (const f of files) {
          if ((state.composerAttachments || []).length >= 5) {
            state.chatError = "Можно прикрепить не более 5 файлов за раз.";
            break;
          }
          if (f.size > 5 * 1024 * 1024) {
            state.chatError = `Файл «${f.name}» больше 5 МБ.`;
            continue;
          }
          const isImg = /^image\//i.test(f.type) || /\.(png|jpe?g|webp|gif|svg)$/i.test(f.name);
          let excerpt = "";
          if (!isImg) {
            try {
              const rawTxt = await f.text();
              excerpt = rawTxt.slice(0, 3500);
            } catch (_) { excerpt = ""; }
          }
          const uploadable = isImg && isUploadableImage(f);
          let previewUrl = "";
          if (uploadable && typeof URL !== "undefined" && URL.createObjectURL) {
            try { previewUrl = URL.createObjectURL(f); } catch (_) { previewUrl = ""; }
          }
          state.composerAttachments.push({ name: f.name, size: f.size, isImage: isImg, uploadable, file: uploadable ? f : null, previewUrl, text: excerpt });
        }
        render();
      };
    }
    document.querySelectorAll("[data-remove-attach]").forEach((btn) => {
      btn.onclick = () => {
        const idx = Number(btn.getAttribute("data-remove-attach"));
        if (Number.isInteger(idx) && idx >= 0) {
          revokeAttachmentPreview(state.composerAttachments[idx]);
          state.composerAttachments.splice(idx, 1);
          render();
        }
      };
    });

    // Task actions inside chat
    const task = getActiveTask();
    if (task) {
      const btnClarify = document.getElementById("btnClarifyTask");
      if (btnClarify) btnClarify.onclick = () => handleClarifyTask(task.id);

      const btnRun = document.getElementById("btnConfirmAndRun");
      if (btnRun) btnRun.onclick = () => {
        if (btnRun.disabled || isTaskAgentWorking(task)) return;
        handleConfirmAndRun(task, false);
      };

      const btnRunErr = document.getElementById("btnRunSimError");
      if (btnRunErr) btnRunErr.onclick = () => {
        if (btnRunErr.disabled || isTaskAgentWorking(task)) return;
        handleConfirmAndRun(task, true);
      };

      const btnDecline = document.getElementById("btnDeclineTask");
      if (btnDecline) btnDecline.onclick = () => handleDeclineTask(task);

      const btnManual = document.getElementById("btnOpenManual");
      if (btnManual) btnManual.onclick = () => {
        if (btnManual.disabled || isTaskAgentWorking(task)) return;
        openManualAgentModal(task);
      };

      const btnToggleEd = document.getElementById("btnToggleCardEditor");
      if (btnToggleEd) {
        btnToggleEd.onclick = () => {
          if (btnToggleEd.disabled || isTaskAgentWorking(task)) return;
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
        bindCardEditorForm(cardForm, task);
      }

      const qInputs = Array.from(document.querySelectorAll("[data-q-input]"));
      qInputs.forEach((inp) => {
        const idx = Number(inp.getAttribute("data-q-input"));
        inp.onfocus = () => { state.lastFocusedQuestion = { taskId: task.id, idx }; };
        if (inp.tagName === "TEXTAREA") autosizeQuestionInput(inp);
        inp.oninput = (e) => {
          if (inp.tagName === "TEXTAREA") autosizeQuestionInput(inp);
          state.questionDrafts[task.id + ":" + idx] = e.target.value;
          state.answerDrafts[task.id] ||= {};
          state.answerDrafts[task.id][idx] = e.target.value;
        };
        inp.onkeydown = (e) => {
          if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            const nextEmpty = qInputs.find((el) => Number(el.getAttribute("data-q-input")) > idx && !el.value.trim());
            if (nextEmpty) {
              nextEmpty.focus();
            } else {
              handleSubmitQuestionAnswers(task);
            }
          }
        };
      });
      document.querySelectorAll("[data-q-mic]").forEach((mBtn) => {
        const idx = Number(mBtn.getAttribute("data-q-mic"));
        const inp = document.querySelector(`[data-q-input="${idx}"]`);
        if (inp && window.NMVoice) {
          window.NMVoice.attach(mBtn, inp, (val) => {
            state.questionDrafts[task.id + ":" + idx] = val;
            state.answerDrafts[task.id] ||= {};
            state.answerDrafts[task.id][idx] = val;
          });
        }
      });
      const btnSubmitAll = document.getElementById("btnSubmitAllAnswers");
      if (btnSubmitAll) {
        btnSubmitAll.onclick = () => handleSubmitQuestionAnswers(task);
      }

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
    const btnPreviewFs = document.getElementById("btnPreviewFullscreen");
    if (btnPreviewFs) {
      btnPreviewFs.onclick = () => setPreviewFullscreen(!state.previewFullscreen);
    }

    const btnStopAgent = document.getElementById("btnStopAgent");
    if (btnStopAgent) {
      btnStopAgent.onclick = () => {
        const tid = Number(btnStopAgent.getAttribute("data-stop-task") || state.runningTaskId || 0);
        if (tid) handleStopAgent(tid);
      };
    }
    const btnRetryAgent = document.getElementById("btnRetryAgent");
    if (btnRetryAgent) {
      btnRetryAgent.onclick = () => {
        const tid = Number(btnRetryAgent.getAttribute("data-retry-task") || 0);
        const t = state.tasks.find((x) => x.id === tid) || getActiveTask();
        if (btnRetryAgent.disabled || (t && isTaskAgentWorking(t))) return;
        if (t) handleConfirmAndRun(t, false);
      };
    }


    const tBefore = document.getElementById("tabPreviewBefore");
    if (tBefore) tBefore.onclick = () => switchPreviewTab("before");
    const tAfter = document.getElementById("tabPreviewAfter");
    if (tAfter) tAfter.onclick = () => switchPreviewTab("after");

    const btnRetryPrev = document.getElementById("btnRetryPreview");
    if (btnRetryPrev) {
      btnRetryPrev.onclick = () => {
        const urls = getPreviewUrls();
        previewHtmlCache.delete(urls.activeUrl);
        loadPreviewIntoIframe(urls.activeUrl, { forPicker: needsPickerSrcdoc() });
      };
    }

    // Перетаскивание границы и уголка для изменения ширины предпросмотра (мышь и сенсор)
    function bindPreviewResize(handleEl) {
      if (!handleEl) return;
      handleEl.onpointerdown = (ev) => {
        if (state.builderActive) return;
        if (ev.pointerType === "mouse" && ev.button !== 0) return;
        ev.preventDefault();
        const col = document.getElementById("previewCol");
        if (!col) return;
        const pointerId = ev.pointerId;
        const startX = ev.clientX;
        const startW = col.getBoundingClientRect().width;
        const minW = 380;
        const maxW = getPreviewMaxWidth();

        try { if (handleEl.setPointerCapture) handleEl.setPointerCapture(pointerId); } catch (_) {}
        const shield = document.createElement("div");
        shield.className = "resize-iframe-shield";
        document.body.appendChild(shield);
        document.body.classList.add("is-resizing-preview");

        function onMove(moveEv) {
          if (moveEv.pointerId !== pointerId) return;
          moveEv.preventDefault();
          const dx = startX - moveEv.clientX;
          const nextW = Math.max(minW, Math.min(maxW, Math.round(startW + dx)));
          col.style.width = nextW + "px";
          state.previewColWidth = nextW;
          if (nextW > 460 && state.previewWidth === "375") {
            state.previewWidth = "full";
            setAnimatedSelectValue("previewWidthSel", "full");
            const ifr = document.getElementById("previewIframe");
            if (ifr) ifr.style.width = "100%";
          }
        }

        function onUp(upEv) {
          if (upEv && upEv.pointerId !== pointerId) return;
          window.removeEventListener("pointermove", onMove);
          window.removeEventListener("pointerup", onUp);
          window.removeEventListener("pointercancel", onUp);
          try { if (handleEl.releasePointerCapture) handleEl.releasePointerCapture(pointerId); } catch (_) {}
          shield.remove();
          document.body.classList.remove("is-resizing-preview");
          if (state.previewColWidth) {
            try { localStorage.setItem(STORAGE_PREVIEW_COL_WIDTH, String(state.previewColWidth)); } catch (_) {}
          }
        }

        window.addEventListener("pointermove", onMove);
        window.addEventListener("pointerup", onUp);
        window.addEventListener("pointercancel", onUp);
      };
    }
    bindPreviewResize(document.getElementById("previewResizer"));
    bindPreviewResize(document.getElementById("previewCornerHandle"));

    // Изменение ширины левого меню со списком правок (мышь, сенсор, клавиатура)
    (function bindTasksResize() {
      const handleEl = document.getElementById("tasksResizer");
      const col = document.getElementById("tasksCol");
      if (!handleEl || !col) return;
      const clampW = (w) => Math.max(TASKS_COL_MIN_WIDTH, Math.min(TASKS_COL_MAX_WIDTH, Math.round(w)));
      const applyW = (w) => {
        state.tasksColWidth = clampW(w);
        col.style.width = state.tasksColWidth + "px";
      };
      const saveW = () => {
        try {
          if (state.tasksColWidth) localStorage.setItem(STORAGE_TASKS_COL_WIDTH, String(state.tasksColWidth));
          else localStorage.removeItem(STORAGE_TASKS_COL_WIDTH);
        } catch (_) {}
      };
      handleEl.onpointerdown = (ev) => {
        if (ev.pointerType === "mouse" && ev.button !== 0) return;
        ev.preventDefault();
        const pointerId = ev.pointerId;
        const startX = ev.clientX;
        const startW = col.getBoundingClientRect().width;
        try { if (handleEl.setPointerCapture) handleEl.setPointerCapture(pointerId); } catch (_) {}
        const shield = document.createElement("div");
        shield.className = "resize-iframe-shield";
        document.body.appendChild(shield);
        document.body.classList.add("is-resizing-tasks");
        function onMove(moveEv) {
          if (moveEv.pointerId !== pointerId) return;
          moveEv.preventDefault();
          applyW(startW + (moveEv.clientX - startX));
        }
        function onUp(upEv) {
          if (upEv && upEv.pointerId !== pointerId) return;
          window.removeEventListener("pointermove", onMove);
          window.removeEventListener("pointerup", onUp);
          window.removeEventListener("pointercancel", onUp);
          try { if (handleEl.releasePointerCapture) handleEl.releasePointerCapture(pointerId); } catch (_) {}
          shield.remove();
          document.body.classList.remove("is-resizing-tasks");
          saveW();
        }
        window.addEventListener("pointermove", onMove);
        window.addEventListener("pointerup", onUp);
        window.addEventListener("pointercancel", onUp);
      };
      handleEl.ondblclick = () => {
        state.tasksColWidth = null;
        col.style.width = "";
        saveW();
      };
      handleEl.tabIndex = 0;
      handleEl.onkeydown = (ev) => {
        if (ev.key !== "ArrowLeft" && ev.key !== "ArrowRight") return;
        ev.preventDefault();
        applyW(col.getBoundingClientRect().width + (ev.key === "ArrowRight" ? 16 : -16));
        saveW();
      };
    })();

    document.querySelectorAll(".workspace-action-items button").forEach((button) => {
      button.addEventListener("click", () => { button.closest("details").open = false; });
    });
    const builderViews = document.querySelectorAll("[data-builder-view]");
    const builderRow = document.querySelector(".preview-builder-row.is-open");
    builderViews.forEach((button) => {
      button.onclick = () => {
        state.builderMobileView = button.dataset.builderView;
        const bSeg = button.closest(".builder-seg-toggle.segmented-control");
        if (bSeg) bSeg.style.setProperty("--indicator-x", state.builderMobileView === "preview" ? "0%" : "100%");
        builderRow?.classList.toggle("show-mobile-preview", state.builderMobileView === "preview");
        builderViews.forEach((other) => {
          const isAct = other === button;
          other.classList.toggle("active", isAct);
          other.setAttribute("aria-pressed", String(isAct));
        });
      };
      const isAct = button.dataset.builderView === (state.builderMobileView || "editor");
      button.classList.toggle("active", isAct);
      button.setAttribute("aria-pressed", String(isAct));
    });

    const btnExitBuilder = document.getElementById("btnExitBuilder");
    if (btnExitBuilder) {
      btnExitBuilder.onclick = () => exitBuilderMode();
    }

    const btnRemovePicked = document.getElementById("btnRemovePickedElement");
    if (btnRemovePicked) {
      btnRemovePicked.onclick = () => removePickedElement();
    }

    const previewIframe = document.getElementById("previewIframe");
    const targetPreviewUrl = previewIframe ? (previewIframe.getAttribute("data-preview-url") || "") : "";
    if (window.NMBuilder) {
      window.NMBuilder.sync({
        active: state.builderActive && state.route === "workspace",
        siteId: state.activeSiteId,
        pageFile: state.previewFile,
        iframeUrl: targetPreviewUrl,
      });
    }
    const btnCopyCode = document.getElementById("btnCopyCode");
    if (btnCopyCode) btnCopyCode.onclick = () => copyCodeViewText();
    if (isCodeViewActive() && document.getElementById("codeViewPanel")) {
      loadCodeView();
    } else if (previewIframe && !state.builderActive && targetPreviewUrl) {
      loadPreviewIntoIframe(targetPreviewUrl, { forPicker: needsPickerSrcdoc() });
      const urls = getPreviewUrls();
      const opposite = state.previewTab === "before" ? urls.afterUrl : urls.beforeUrl;
      if (opposite && opposite !== targetPreviewUrl) preloadPreviewUrl(opposite);
    }

    // Settings page events
    if ((state.route === "settings" || state.route === "profile") && state.settingsDraft) {
      const d = state.settingsDraft;
      const setName = document.getElementById("setName");
      if (setName) setName.oninput = (e) => { d.name = e.target.value; syncSettingsSaveBar(); };
      const setEmail = document.getElementById("setEmail");
      if (setEmail) setEmail.oninput = (e) => { d.email = e.target.value; syncSettingsSaveBar(); };
      const setAvatar = document.getElementById("setAvatarFile");
      if (setAvatar) {
        setAvatar.onchange = (e) => {
          const file = e.target.files && e.target.files[0];
          if (!file) return;
          const reader = new FileReader();
          reader.onload = () => { d.avatar = String(reader.result || ""); render({ preserveScroll: true }); };
          reader.readAsDataURL(file);
        };
      }
      const pwFields = {
        cur: { input: "setCurPass", toggle: "toggleCurPass", err: "pwErrCur", key: "curPass", show: "showCurPass", label: "текущий пароль" },
        new: { input: "setNewPass", toggle: "toggleNewPass", err: "pwErrNew", key: "newPass", show: "showNewPass", label: "новый пароль" },
        new2: { input: "setNewPass2", toggle: "toggleNewPass2", err: "pwErrNew2", key: "newPass2", show: "showNewPass2", label: "подтверждение пароля" },
      };
      const clearPwFieldError = (name) => {
        if (!d.pwErr) d.pwErr = {};
        const hadField = !!d.pwErr[name];
        const hadForm = !!d.pwErr.form;
        delete d.pwErr[name];
        delete d.pwErr.form;
        const f = pwFields[name];
        const errEl = document.getElementById(f.err);
        if (hadField && errEl) errEl.remove();
        const inp = document.getElementById(f.input);
        if (inp) { inp.classList.remove("is-invalid"); inp.removeAttribute("aria-invalid"); inp.removeAttribute("aria-describedby"); }
        if ((hadForm || d.pwSuccess)) {
          d.pwSuccess = "";
          const m = document.getElementById("pwFormMsg");
          if (m) m.innerHTML = "";
        }
      };
      Object.keys(pwFields).forEach((name) => {
        const f = pwFields[name];
        const el = document.getElementById(f.input);
        if (el) el.oninput = (e) => { d[f.key] = e.target.value; clearPwFieldError(name); };
        bindPasswordToggle(f.input, f.toggle, (show) => { d[f.show] = show; }, {
          show: `Показать ${f.label}`,
          hide: `Скрыть ${f.label}`,
        });
      });

      const showPwErrors = (errors) => {
        d.pwErr = errors;
        d.pwSuccess = "";
        render({ preserveScroll: true });
        const first = ["cur", "new", "new2"].find((n) => errors[n]);
        const target = document.getElementById(first ? pwFields[first].input : "btnChangePassword");
        if (target) { try { target.focus({ preventScroll: true }); } catch {} }
      };

      const btnPass = document.getElementById("btnChangePassword");
      if (btnPass) {
        btnPass.onclick = async () => {
          const val = (name) => {
            const el = document.getElementById(pwFields[name].input);
            return el ? el.value : (d[pwFields[name].key] || "");
          };
          const curPw = val("cur");
          const newPw = val("new");
          const newPw2 = val("new2");
          d.curPass = curPw;
          d.newPass = newPw;
          d.newPass2 = newPw2;
          const errors = {};
          if (!curPw) errors.cur = "Введите текущий пароль.";
          if (!newPw) errors.new = "Введите новый пароль.";
          else if (newPw.length < 8) errors.new = "Пароль должен содержать не менее 8 символов.";
          else if (newPw.length > 128) errors.new = "Пароль не должен превышать 128 символов.";
          else if (curPw && newPw === curPw) errors.new = "Новый пароль должен отличаться от текущего.";
          if (!newPw2) errors.new2 = "Повторите новый пароль.";
          else if (newPw && newPw2 !== newPw) errors.new2 = "Пароли не совпадают.";
          if (Object.keys(errors).length) {
            showPwErrors(errors);
            return;
          }
          btnPass.disabled = true;
          try {
            await api("/api/me", {
              method: "PATCH",
              body: JSON.stringify({ current_password: curPw, new_password: newPw }),
            });
            d.curPass = "";
            d.newPass = "";
            d.newPass2 = "";
            d.showCurPass = false;
            d.showNewPass = false;
            d.showNewPass2 = false;
            d.pwErr = {};
            d.pwSuccess = "Пароль обновлён.";
            render({ preserveScroll: true });
          } catch (e) {
            const msg = (e && e.message) || "Не удалось обновить пароль.";
            if (msg.indexOf("Текущий пароль") !== -1) showPwErrors({ cur: msg });
            else if (msg.indexOf("Пароль") === 0) showPwErrors({ new: msg });
            else showPwErrors({ form: msg });
          } finally {
            const b = document.getElementById("btnChangePassword");
            if (b) b.disabled = false;
          }
        };
      }

      document.querySelectorAll("[data-theme-pick]").forEach((btn) => {
        btn.onclick = () => {
          d.theme = btn.getAttribute("data-theme-pick");
          applyTheme(d.theme);
          const themeIndex = d.theme === "light" ? 0 : d.theme === "dark" ? 1 : 2;
          const themeSegments = btn.closest(".theme-pills.segmented-control");
          if (themeSegments) themeSegments.style.setProperty("--indicator-x", `${themeIndex * 100}%`);
          document.querySelectorAll("[data-theme-pick]").forEach((b) => {
            b.classList.toggle("active", b.getAttribute("data-theme-pick") === d.theme);
          });
          syncSettingsSaveBar();
        };
      });
      document.querySelectorAll("[data-tab-pick]").forEach((btn) => {
        btn.onclick = () => {
          d.previewTab = btn.getAttribute("data-tab-pick");
          const tabSegments = btn.closest(".seg-tabs.segmented-control");
          if (tabSegments) tabSegments.style.setProperty("--indicator-x", d.previewTab === "after" ? "0%" : "100%");
          document.querySelectorAll("[data-tab-pick]").forEach((b) => {
            b.classList.toggle("active", b.getAttribute("data-tab-pick") === d.previewTab);
          });
          syncSettingsSaveBar();
        };
      });
      const nReady = document.getElementById("setNotifyReady");
      if (nReady) nReady.onchange = (e) => { d.notifyAgentReady = e.target.checked; syncSettingsSaveBar(); };
      const nPend = document.getElementById("setNotifyPending");
      if (nPend) nPend.onchange = (e) => {
        d.notifyPendingTasks = e.target.checked;
        if (e.target.checked) {
          try {
            if (browserNotificationsSupported() && window.Notification.permission === "default") {
              const res = window.Notification.requestPermission();
              if (res && typeof res.catch === "function") res.catch(() => {});
            }
          } catch {}
        }
        syncSettingsSaveBar();
      };

      const btnCancel = document.getElementById("btnCancelSettings");
      if (btnCancel) {
        btnCancel.onclick = () => {
          state.settingsDraft = null;
          applyTheme(state.settings.theme);
          toast("Изменения отменены", "info");
          render({ preserveScroll: true });
        };
      }
      const btnSave = document.getElementById("btnSaveSettings");
      if (btnSave) {
        btnSave.onclick = async () => {
          if (!isSettingsDirty()) return;
          btnSave.disabled = true;
          const ok = await saveSettingsDraft();
          if (ok) {
            render({ preserveScroll: true });
          } else {
            syncSettingsSaveBar();
          }
        };
      }
      syncSettingsSaveBar();
    }
  }

  // «Готовые сообщения кейса»: закрывать по клику вне блока и кнопки «Примеры», а также по Escape.
  // Обработчики вешаются один раз на document, поэтому повторные render() их не дублируют.
  function examplesEventInside(e) {
    const path = typeof e.composedPath === "function" ? e.composedPath() : [];
    for (const n of path) {
      if (!n || n.nodeType !== 1) continue;
      if (n.id === "btnToggleExamples" || n.id === "btnQuickExamplesEmpty") return true;
      if (n.classList && n.classList.contains("examples-popover")) return true;
    }
    const t = e.target;
    return Boolean(t && t.closest && t.closest(".examples-popover, #btnToggleExamples, #btnQuickExamplesEmpty"));
  }

  function closeExamplesFromOutside() {
    closeExamplesSmooth();
  }

  document.addEventListener("click", (e) => {
    if (!state.examplesOpen) return;
    if (examplesEventInside(e)) return;
    closeExamplesFromOutside();
  });

  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape" || !state.examplesOpen) return;
    const modalRoot = document.getElementById("modalRoot");
    if (modalRoot && !modalRoot.classList.contains("hidden")) return;
    closeExamplesFromOutside();
  });

  // Меню типов правок: закрытие по клику снаружи и по Escape.
  document.addEventListener("click", (e) => {
    if (taskTypeMenuOpen && !(e.target instanceof Element && e.target.closest("#taskTypeDd"))) {
      setTaskTypeMenuOpen(false);
    }
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && taskTypeMenuOpen) {
      e.preventDefault();
      e.stopPropagation();
      setTaskTypeMenuOpen(false, true);
    }
  }, true);

  // Профиль/Настройки: любое изменение поля сразу пересчитывает кнопку «Сохранить изменения».
  // Делегированные обработчики не теряются при перерисовке и ловят input, change и клики по переключателям.
  function syncSettingsSaveBarSoon() {
    if (!(state.route === "settings" || state.route === "profile")) return;
    syncSettingsSaveBar();
    setTimeout(() => {
      if (state.route === "settings" || state.route === "profile") syncSettingsSaveBar();
    }, 0);
  }
  ["input", "change", "keyup", "paste", "cut"].forEach((evtName) => {
    document.addEventListener(evtName, (e) => {
      const t = e.target;
      if (!(t instanceof Element) || !t.closest(".settings-wrap")) return;
      if (t.matches("input[type=file], input[type=password]")) return;
      syncSettingsSaveBarSoon();
    }, true);
  });
  document.addEventListener("click", (e) => {
    const t = e.target;
    if (!(t instanceof Element) || !t.closest(".settings-wrap")) return;
    if (!t.closest("[data-theme-pick], [data-tab-pick], .switch, label")) return;
    syncSettingsSaveBarSoon();
  }, true);

  // Меню «⋯»: если оно вылезает за край экрана (на мобильной ширине кнопка стоит слева,
  // а меню выровнено по правому краю), прижимаем его к видимой области.
  document.addEventListener("toggle", (e) => {
    const menu = e.target;
    if (!(menu instanceof HTMLDetailsElement) || !menu.classList.contains("workspace-action-menu") || !menu.open) return;
    const items = menu.querySelector(".workspace-action-items");
    if (!items) return;
    items.style.left = "";
    items.style.right = "";
    const pad = 8;
    let rect = items.getBoundingClientRect();
    if (rect.left < pad) {
      items.style.right = "auto";
      items.style.left = "0";
      rect = items.getBoundingClientRect();
    }
    if (rect.right > window.innerWidth - pad) {
      items.style.left = "auto";
      items.style.right = "0";
      rect = items.getBoundingClientRect();
      if (rect.left < pad) {
        items.style.right = "auto";
        items.style.left = (pad - menu.getBoundingClientRect().left) + "px";
      }
    }
  }, true);

  // Меню «⋯» в шапке чата: закрывать по клику вне меню и по Escape.
  document.addEventListener("click", (e) => {
    const t = e.target;
    document.querySelectorAll("details.workspace-action-menu[open]").forEach((menu) => {
      if (!(t instanceof Node) || !menu.contains(t)) menu.open = false;
    });
  });
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    document.querySelectorAll("details.workspace-action-menu[open]").forEach((menu) => { menu.open = false; });
  });

  // Close dropdown on outside click
  document.addEventListener("click", (e) => {
    if (state.profileMenuOpen && !e.target.closest(".profile-trigger")) {
      closeProfileMenuSmooth();
    }
    if (pickerMenuState && !e.target.closest("#pickerContextMenu")) {
      closePickerMenu();
      syncPickerToIframe();
    }
  });

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      const modalRoot = document.getElementById("modalRoot");
      if (modalRoot && !modalRoot.classList.contains("hidden")) {
        e.preventDefault();
        closeModal();
        return;
      }
      if (state.profileMenuOpen) {
        e.preventDefault();
        closeProfileMenuSmooth();
        return;
      }
    }
    if (e.key === "Escape" && state.previewFullscreen) {
      e.preventDefault();
      state.previewFullscreen = false;
      const col = document.getElementById("previewCol");
      const btn = document.getElementById("btnPreviewFullscreen");
      if (col) {
        col.classList.remove("is-fullscreen");
        if (!state.builderActive && state.previewColWidth) {
          col.style.width = Math.min(state.previewColWidth, getPreviewMaxWidth()) + "px";
        }
      }
      if (btn) {
        btn.textContent = "На весь экран";
        btn.title = "Открыть предпросмотр на весь экран";
      }
    }
  });

  // ===== INIT =====
  async function init() {
    try {
      localStorage.removeItem(STORAGE_LEGACY_PROFILE);
    } catch {
      // ignore
    }
    migrateLegacyApiConfig();
    render();
    try {
      const me = await api("/api/me?optional=1", { skipAuthRedirect: true });
      state.demoLoginEnabled = Boolean(me && me.demo_login_enabled);
      if (me && me.user) {
        setProfileFromUser(me.user);
        if (me.user.email === "demo@notamedia.invalid" && state.demoLoginEnabled) {
          await ensureDemoSession();
        }
        state.authChecked = true;
        applyHashRoute();
        await loadServerState(null, null, true);
      } else {
        state.profile = null;
        state.authChecked = true;
        applyHashRoute();
      }
    } catch (e) {
      state.profile = null;
      state.authChecked = true;
      applyHashRoute();
      if (e && e.status && e.status !== 401) {
        toast("Не удалось подключиться к серверу: " + e.message, "error");
      }
    }
    render();
  }

  init();
})();
