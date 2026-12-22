const STATUS_LABELS = {
  draft: "черновик",
  confirmed: "готова",
  in_progress: "в работе",
  review: "черновик",
  accepted: "принята",
  rejected: "доработка",
  rolled_back: "откачена",
  declined: "вне рамок",
};

const LOADING_PHRASES_CLARIFY = [
  "Читаю сообщение заказчика",
  "Проверяю файлы сайта в песочнице",
  "Ищу неясности и формирую план правки",
  "Готовлю критерии приёмки",
];

const LOADING_PHRASES_AGENT = [
  "Агент открывает файлы сайта в песочнице",
  "Вносит изменения согласно утверждённому плану",
  "Запускает автопроверки и Агента-проверяющего",
  "Собирает Diff и черновик для предпросмотра",
];

const state = {
  sites: [],
  activeSiteId: null,
  activeSite: null,
  tasks: [],
  activeTaskId: null,         // текущая выбранная правка в левой панели сайта (null = новый запрос)
  allowedFiles: [],
  stats: {},
  gitLog: [],
  versionTree: { current_branch: "main", current_head: "", branches: [], commits: [] },
  editingPlan: false,
  dirtyPlan: false,
  expandedDiffs: {},          // { "taskId:attNum": true } — по умолчанию всё свёрнуто (QA #6)!
  expandedPlan: {},           // { taskId: true } — детали плана тоже можно сворачивать
  scopeAckByAttempt: {},
  presetsOpen: false,
  loading: null,              // { kind: "clarify"|"agent", taskId, phraseIdx, label }
  loadingTimer: null,
  previewSource: "live",      // live | staging
  previewWidth: "desktop",    // desktop | mobile
  previewPage: "index.html",
  previewTaskId: null,
  previewAttemptNum: null,
  simulateError: false,
  manualTaskId: null,
  apiConfig: (() => {
    try {
      const saved = JSON.parse(localStorage.getItem("notamedia_api_cfg") || "null");
      if (saved && typeof saved === "object") return saved;
    } catch (_) {}
    return {
      LLM_BASE_URL: "https://gigachat.devices.sberbank.ru/api/v1",
      LLM_MODEL: "GigaChat",
      LLM_API_KEY: "",
    };
  })(),
};

function esc(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function shortTime(ts) {
  if (!ts) return "";
  const parts = String(ts).split(" ");
  return parts[1] ? parts[1].slice(0, 5) : ts;
}

function showToast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => el.classList.add("hidden"), 2900);
}

async function api(url, opts = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

function currentMode() {
  return document.getElementById("agentMode").value;
}

function activeTask() {
  return state.tasks.find((t) => t.id === state.activeTaskId) || null;
}

function detectPage(task) {
  if (!task) return "index.html";
  const files = task.files || [];
  const text = `${task.page || ""} ${task.source_message || ""}`.toLowerCase();
  if (files.includes("lesson.html") || task.source_message_id === "T2") return "lesson.html?id=1";
  if (files.includes("signup.html") || text.includes("форм")) return "signup.html";
  if (files.includes("about.html") || text.includes("о центре") || text.includes("таблиц")) return "about.html";
  return "index.html";
}

function getSiteHtmlPages(allowedFiles) {
  const pages = [];
  for (const f of allowedFiles) {
    if (!f.endsWith(".html")) continue;
    if (f === "lesson.html") pages.push({ value: "lesson.html?id=1", label: "lesson.html" });
    else pages.push({ value: f, label: f });
  }
  return pages.length ? pages : [{ value: "index.html", label: "index.html" }];
}

function taskIcon(t) {
  const txt = (t.source_message || "").toLowerCase();
  if (txt.includes("фильтр")) return "▽";
  if (txt.includes("год") || txt.includes("опечатк")) return "📄";
  if (txt.includes("удал")) return "⛔";
  return "</>";
}

/* ==================== ЦИКЛИЧНАЯ АНИМАЦИЯ ЗАГРУЗКИ (QA #1 & #4) ==================== */
function startLoading(kind, label, anchorElId = null) {
  stopLoading();
  state.loading = { kind, label, phraseIdx: 0 };
  renderChatStream({ preserveScroll: true });

  // Плавно оставляем экран на отправленном сообщении / индикаторе (QA #4)
  if (anchorElId) {
    const el = document.getElementById(anchorElId);
    if (el) el.scrollIntoView({ behavior: "smooth", block: "nearest" });
  } else {
    const loader = document.getElementById("activeLoadingCard");
    if (loader) loader.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  const phrases = kind === "clarify" ? LOADING_PHRASES_CLARIFY : LOADING_PHRASES_AGENT;
  state.loadingTimer = setInterval(() => {
    if (!state.loading) return;
    state.loading.phraseIdx = (state.loading.phraseIdx + 1) % phrases.length;
    const txt = document.getElementById("loadingCycleText");
    if (txt) txt.textContent = phrases[state.loading.phraseIdx];
  }, 850);
}

function stopLoading() {
  if (state.loadingTimer) {
    clearInterval(state.loadingTimer);
    state.loadingTimer = null;
  }
  state.loading = null;
}

/* ==================== ЗАГРУЗКА СОСТОЯНИЯ ==================== */
async function loadState(siteId = null, opts = {}) {
  const sid = siteId || state.activeSiteId;
  const q = sid ? `?site_id=${sid}` : "";
  const data = await api(`/api/state${q}`);

  const siteChanged = state.activeSiteId !== (data.active_site && data.active_site.id);
  state.sites = data.sites || [];
  state.activeSite = data.active_site;
  state.activeSiteId = data.active_site ? data.active_site.id : 1;
  state.tasks = data.tasks || [];
  state.allowedFiles = data.allowed_files || [];
  state.stats = data.stats || {};
  state.gitLog = data.git_log || [];
  state.versionTree = data.version_tree || { current_branch: "main", branches: [], commits: [] };

  if (siteChanged) {
    state.activeTaskId = null;
    state.editingPlan = false;
    state.dirtyPlan = false;
    state.presetsOpen = false;
    state.previewPage = "index.html";
    state.previewSource = "live";
    state.previewTaskId = null;
    state.previewAttemptNum = null;
  }

  if (opts.selectTaskId !== undefined) {
    state.activeTaskId = opts.selectTaskId;
  } else if (state.activeTaskId === null && !opts.stayNew) {
    const inChat = state.tasks.filter((t) => t.in_chat);
    if (inChat.length > 0) {
      state.activeTaskId = inChat[inChat.length - 1].id;
    }
  }

  const cur = activeTask();
  if (cur && !opts.keepPreviewSource) {
    state.previewPage = detectPage(cur);
    const lastAtt = (cur.attempts || []).slice(-1)[0];
    if (lastAtt && cur.status === "review") {
      state.previewTaskId = cur.id;
      state.previewAttemptNum = lastAtt.number;
      state.previewSource = "staging";
    } else {
      state.previewTaskId = lastAtt ? cur.id : null;
      state.previewAttemptNum = lastAtt ? lastAtt.number : null;
      state.previewSource = "live";
    }
  } else if (!cur) {
    state.previewSource = "live";
    state.previewTaskId = null;
    state.previewAttemptNum = null;
  }

  renderSiteRail();
  renderSitePanel();
  renderChatHeader();
  renderPresetsDrawer();
  renderChatStream({ preserveScroll: !!opts.preserveScroll, anchorId: opts.anchorId });
  renderVersionActionDock();
  renderComposer();
  updatePreview();
}

/* ==================== КОЛОНКА 1: РЕЛЬС САЙТОВ ==================== */
function renderSiteRail() {
  const el = document.getElementById("siteRailList");
  el.innerHTML = state.sites
    .map((s) => {
      const act = s.id === state.activeSiteId ? "active" : "";
      const ico = s.is_primary ? "🌐" : "💼";
      return `
        <button class="rail-site-btn ${act}" data-site-id="${s.id}" title="${esc(s.name)} (${esc(s.domain)})">
          <div class="rail-site-tile">${ico}</div>
          <span class="rail-site-label">${esc(s.name)}</span>
        </button>
      `;
    })
    .join("");

  el.querySelectorAll(".rail-site-btn").forEach((b) => {
    b.addEventListener("click", () => {
      const sid = Number(b.dataset.siteId);
      if (sid !== state.activeSiteId) loadState(sid);
    });
  });
}

/* ==================== КОЛОНКА 2: ПАНЕЛЬ ПРАВОК САЙТА ==================== */
function renderSitePanel() {
  const s = state.activeSite;
  if (!s) return;
  document.getElementById("panelSiteTitle").textContent = s.name;

  const vt = state.versionTree;
  const br = vt.current_branch || "main";
  const isFork = br !== "main";
  document.getElementById("lvBranchSub").textContent = isFork
    ? `Форк: ${br} · ${vt.current_head || ""}`
    : `Живая версия · ${vt.current_head || "main"}`;
  const badge = document.getElementById("lvBadge");
  badge.textContent = isFork ? "форк" : "живая";
  badge.className = `pill ${isFork ? "pill-rejected" : "pill-live"}`;

  const presets = state.tasks.filter((t) => (t.source_message_id || "").startsWith("T"));
  const btnP = document.getElementById("btnTogglePresets");
  if (presets.length) {
    btnP.classList.remove("hidden");
    btnP.textContent = `📥 Кейсы T1–T8`;
  } else {
    btnP.classList.add("hidden");
  }

  const inChat = state.tasks.filter((t) => t.in_chat).slice().reverse();
  const list = document.getElementById("editsList");

  if (!inChat.length) {
    list.innerHTML = `<div class="muted" style="padding:10px 6px;font-size:12.5px;">Пока нет правок. Нажмите «+ Новая правка» или выберите кейс из T1–T8.</div>`;
    return;
  }

  list.innerHTML = inChat
    .map((t) => {
      const act = t.id === state.activeTaskId ? "active" : "";
      const shortTitle = t.title || t.source_message;
      const stLbl = STATUS_LABELS[t.status] || t.status;
      return `
        <div class="edit-card ${act}" data-tid="${t.id}">
          <div class="edit-ico">${taskIcon(t)}</div>
          <div class="edit-body">
            <div class="edit-top">
              <span class="edit-name">${esc(shortTitle)}</span>
              <span class="edit-time">${esc(shortTime(t.updated_at || t.created_at))}</span>
            </div>
            <div class="edit-bottom">
              <span class="edit-desc">${esc(t.source_message)}</span>
              <span class="pill pill-${esc(t.status)}">${esc(stLbl)}</span>
            </div>
          </div>
        </div>
      `;
    })
    .join("");

  list.querySelectorAll(".edit-card").forEach((card) => {
    card.addEventListener("click", () => {
      state.activeTaskId = Number(card.dataset.tid);
      state.editingPlan = false;
      state.dirtyPlan = false;
      loadState(state.activeSiteId, { selectTaskId: state.activeTaskId });
    });
  });
}

/* ==================== ШАПКА ЧАТА И ПОЛКА КЕЙСОВ ==================== */
function renderChatHeader() {
  const s = state.activeSite;
  if (!s) return;
  document.getElementById("hdrSiteName").textContent = s.name;
  document.getElementById("hdrSiteMeta").textContent = `${s.domain} · ${(s.allowed_files || []).length} файлов · ${(s.allowed_files || []).join(", ")}`;

  const br = state.versionTree.current_branch || "main";
  document.getElementById("hdrBranchName").textContent = br;
  document.getElementById("btnHeaderBranch").classList.toggle("is-fork", br !== "main");
}

function renderPresetsDrawer() {
  const drawer = document.getElementById("presetsDrawer");
  const presets = state.tasks.filter((t) => (t.source_message_id || "").startsWith("T"));
  if (!state.presetsOpen || !presets.length) {
    drawer.classList.add("hidden");
    return;
  }
  drawer.classList.remove("hidden");
  drawer.innerHTML = presets
    .map(
      (t) => `
      <button class="preset-btn" data-preset-id="${t.id}">
        <div class="preset-top">
          <span class="preset-id">${esc(t.source_message_id)}</span>
          <span class="preset-tag">${t.in_chat ? STATUS_LABELS[t.status] : esc(t.clarity)}</span>
        </div>
        <div class="preset-txt">${esc(t.source_message)}</div>
      </button>`
    )
    .join("");

  drawer.querySelectorAll(".preset-btn").forEach((b) => {
    b.addEventListener("click", () => openPresetInChat(Number(b.dataset.presetId)));
  });
}

async function openPresetInChat(taskId) {
  const t = state.tasks.find((x) => x.id === taskId);
  state.presetsOpen = false;
  renderPresetsDrawer();
  if (!t) return;

  state.activeTaskId = taskId;
  state.editingPlan = false;
  state.dirtyPlan = false;

  if (!t.in_chat) {
    // QA #1: Показываем явную цикличную анимацию загрузки!
    startLoading("clarify", `Анализирую сообщение ${t.source_message_id}…`);
    try {
      const minDelay = new Promise((r) => setTimeout(r, 450));
      await Promise.all([
        api(`/api/tasks/${taskId}/clarify`, {
          method: "POST",
          body: JSON.stringify({ mode: currentMode(), api_config: state.apiConfig }),
        }),
        minDelay,
      ]);
      showToast(`Кейс ${t.source_message_id} разобран агентом-уточнителем.`);
    } catch (err) {
      alert(err.message);
    } finally {
      stopLoading();
    }
  }
  await loadState(state.activeSiteId, { selectTaskId: taskId, anchorId: `msg-user-${taskId}` });
}

/* ==================== ЦЕНТРАЛЬНАЯ ЛЕНТА ЧАТА ==================== */
function renderChatStream(opts = {}) {
  const stream = document.getElementById("chatStream");
  const prevScroll = stream.scrollTop;
  const s = state.activeSite;
  const t = activeTask();
  const presets = state.tasks.filter((x) => (x.source_message_id || "").startsWith("T"));

  // Экран новой правки / пустого чата
  if (!t) {
    const starterGrid = presets.length
      ? `
        <div style="font-size:12.5px;font-weight:700;color:#475569;margin-top:12px;">Учебные сообщения заказчика (кликните для запуска):</div>
        <div class="presets-drawer" style="display:grid;border:0;background:transparent;padding:8px 0 0;max-height:none;">
          ${presets
            .map(
              (p) => `
              <button class="preset-btn" data-starter-id="${p.id}">
                <div class="preset-top">
                  <span class="preset-id">${esc(p.source_message_id)}</span>
                  <span class="preset-tag">${esc(p.clarity)}</span>
                </div>
                <div class="preset-txt">${esc(p.source_message)}</div>
              </button>`
            )
            .join("")}
        </div>`
      : "";

    const loadingHtml = state.loading ? renderLoadingBubble() : "";

    stream.innerHTML = `
      <div class="msg-block">
        <div class="msg-avatar ai">AI</div>
        <div class="msg-content">
          <div class="msg-meta"><span class="msg-author">Чат сайта «${esc(s ? s.name : "")}»</span></div>
          <div class="bubble-ai-text">
            Напишите внизу, что нужно изменить на сайте, или выберите учебное сообщение заказчика. Я сначала уточню детали и составлю план, затем подготовлю черновик в песочнице и покажу предпросмотр «До / После».
            ${starterGrid}
          </div>
        </div>
      </div>
      ${loadingHtml}
    `;
    stream.querySelectorAll("[data-starter-id]").forEach((b) => {
      b.addEventListener("click", () => openPresetInChat(Number(b.dataset.starterId)));
    });
    return;
  }

  const gate = t.gate || { can_handover: false, reasons: [] };
  const unresolved = t.unresolved_critical_questions || [];
  const attempts = t.attempts || [];
  const parts = [];

  // 1. Входящее сообщение заказчика (зелёный пузырь как на макете)
  parts.push(`
    <div class="msg-block" id="msg-user-${t.id}">
      <div class="msg-avatar human">АС</div>
      <div class="msg-content">
        <div class="msg-meta">
          <span class="msg-author">Менеджер · ${esc(t.source_message_id)}</span>
          <span class="msg-time">${esc(t.created_at)}</span>
        </div>
        <div class="bubble-human">${esc(t.source_message)}</div>
      </div>
    </div>
  `);

  // 2. Предупреждение о выходе за рамки (T7)
  if (t.out_of_scope_warning) {
    parts.push(`
      <div class="msg-block">
        <div class="msg-avatar ai">AI</div>
        <div class="msg-content">
          <div class="msg-meta"><span class="msg-author">Агент-уточнитель</span></div>
          <div class="proposal-card danger">
            <div class="proposal-title-row" style="color:#991b1b;margin-bottom:6px;">⛔ Запрос выходит за рамки песочницы</div>
            <p style="margin:0 0 10px;color:#991b1b;font-size:13.5px;">${esc(t.out_of_scope_warning)}</p>
            ${
              t.status !== "declined"
                ? `<button class="btn btn-danger btn-sm" id="btnDeclineTask">Отклонить задачу (вне рамок)</button>`
                : `<span class="pill pill-declined">Задача отклонена человеком</span>`
            }
          </div>
        </div>
      </div>
    `);
  }

  // 3. Открытые вопросы (T2, T3, T5)
  if (unresolved.length > 0 && t.status !== "declined") {
    parts.push(`
      <div class="msg-block">
        <div class="msg-avatar ai">AI</div>
        <div class="msg-content">
          <div class="msg-meta"><span class="msg-author">Агент-уточнитель</span></div>
          <div class="proposal-card warn">
            <div class="proposal-title-row" style="color:#92400e;margin-bottom:6px;">✋ Нужны уточнения перед правкой</div>
            <p style="margin:0 0 8px;color:#78350f;font-size:13px;">Агент не выдумывает детали за заказчика — запуск заблокирован. Напишите ответы заказчика в поле ниже (или закройте вопросы):</p>
            <div class="q-list">
              ${unresolved
                .map(
                  (q, i) => `
                  <div class="q-item">
                    <span>❓ ${esc(q)}</span>
                    <button class="btn btn-ghost btn-sm btn-resolve-q" data-qidx="${i}">✓ Закрыть</button>
                  </div>`
                )
                .join("")}
            </div>
          </div>
        </div>
      </div>
    `);
  }

  // 4. Карточка плана (сворачиваемая, если уже есть попытки — QA #6!)
  const hasAttempts = attempts.length > 0;
  const planExpanded = !hasAttempts || !!state.expandedPlan[t.id] || state.editingPlan;
  const checksItems = (t.acceptance_checks || []).map((c) => `<li><span class="chk-dot pass">✓</span><span>${esc(c)}</span></li>`).join("");

  parts.push(`
    <div class="msg-block" id="msg-plan-${t.id}">
      <div class="msg-avatar ai">AI</div>
      <div class="msg-content">
        <div class="msg-meta">
          <span class="msg-author">План правки · «${esc(s ? s.name : "")}»</span>
          <span class="msg-time">${esc(shortTime(t.updated_at))}</span>
        </div>

        <div class="proposal-card">
          <div class="proposal-head">
            <div class="proposal-title-row">
              <span class="code-badge">&lt;/&gt;</span>
              <span>${esc(t.title || "Черновик карточки задачи")}</span>
              ${state.dirtyPlan ? `<span class="dirty-badge">● не сохранено</span>` : ""}
            </div>
            <div style="display:flex;gap:6px;align-items:center;">
              ${
                hasAttempts
                  ? `<button class="collapse-toggle" style="margin:0;" id="btnTogglePlan">${planExpanded ? "▾ Свернуть план" : "▸ Развернуть план"}</button>`
                  : ""
              }
              <button class="btn btn-ghost btn-sm" id="btnEditPlan">${state.editingPlan ? "Свернуть форму" : "✏️ Редактировать"}</button>
            </div>
          </div>

          ${
            planExpanded
              ? `
                <div style="font-size:13px;color:#334155;margin-bottom:8px;">
                  ${t.page ? `<b>Страница:</b> ${esc(t.page)} · ` : ""}
                  <b>Файлы:</b> ${(t.files || []).length ? (t.files || []).map((f) => `<code>${esc(f)}</code>`).join(" ") : "не выбраны"}
                </div>
                <p style="margin:0 0 8px;font-size:13.5px;">${esc(t.change || "Описание правки ещё не заполнено.")}</p>
                ${checksItems ? `<ul class="check-summary-list">${checksItems}</ul>` : `<div class="muted" style="font-size:12px;">Критерии приёмки не добавлены.</div>`}
              `
              : `<div class="muted" style="font-size:12.5px;">План утверждён (${(t.files || []).join(", ") || "site/"}). Нажмите «Развернуть план», чтобы посмотреть или изменить поля.</div>`
          }

          ${state.editingPlan ? renderEditDrawer(t) : ""}

          ${
            t.status !== "declined" && t.status !== "accepted" && t.status !== "rolled_back"
              ? `
                <div class="plan-action-bar">
                  <label class="confirm-check">
                    <input type="checkbox" id="chkConfirm" ${t.human_confirmed ? "checked" : ""}>
                    <span>Подтверждаю задачу${state.dirtyPlan ? " (и сохраню правки)" : ""}</span>
                  </label>
                  ${
                    currentMode() === "manual"
                      ? `<button class="btn btn-primary btn-sm" id="btnOpenManual" ${gate.can_handover ? "" : "disabled"}>✋ Получить промпт</button>`
                      : `<button class="btn btn-primary btn-sm" id="btnRunAgent" ${gate.can_handover ? "" : "disabled"}>▶ Запустить агента</button>`
                  }
                </div>
                ${!gate.can_handover ? `<div style="font-size:12px;color:#b91c1c;margin-top:6px;">🔒 ${esc(gate.reasons[0])}</div>` : ""}
              `
              : ""
          }
        </div>
      </div>
    </div>
  `);

  // 5. Попытки агента — компактные, с изначально СВЁРНУТЫМ кодом (QA #6) и стилем макета!
  attempts.forEach((att) => {
    const key = `${t.id}:${att.number}`;
    const isDiffOpen = !!state.expandedDiffs[key];
    const totalAdded = (att.diff_files || []).reduce((acc, f) => acc + (f.added || 0), 0);
    const totalRemoved = (att.diff_files || []).reduce((acc, f) => acc + (f.removed || 0), 0);

    // Компактные пункты с зелёными/жёлтыми/красными кружками (как на скриншоте!)
    const summaryChecks = (att.auto_checks || [])
      .slice(0, 4)
      .map(
        (c) => `
        <li>
          <span class="chk-dot ${esc(c.status)}">${c.status === "pass" ? "✓" : c.status === "warn" ? "!" : "✕"}</span>
          <span>${esc(c.title)}</span>
        </li>`
      )
      .join("");

    const reviewerAlerts = (att.reviewer_notes || [])
      .map(
        (n) => `
        <li>
          <span class="chk-dot ${n.severity === "error" ? "fail" : n.severity === "warn" ? "warn" : "pass"}">
            ${n.severity === "error" ? "✕" : n.severity === "warn" ? "!" : "✓"}
          </span>
          <span><b>Проверяющий:</b> ${esc(n.text)}</span>
        </li>`
      )
      .join("");

    const diffBlocks = (att.diff_files || [])
      .map(
        (df) => `
        <div class="diff-box">
          <div class="diff-head">
            <span>${esc(df.filename)} ${df.out_of_scope ? "⚠️ ВНЕ ЗАДАЧИ" : ""}</span>
            <span><span style="color:#86efac">+${df.added}</span> <span style="color:#fca5a5">-${df.removed}</span></span>
          </div>
          <div class="diff-body">
            ${df.lines.map((l) => `<div class="dl ${esc(l.type)}">${esc(l.text)}</div>`).join("")}
          </div>
        </div>`
      )
      .join("");

    parts.push(`
      <div class="msg-block" id="msg-att-${t.id}-${att.number}">
        <div class="msg-avatar ai">AI</div>
        <div class="msg-content">
          <div class="msg-meta">
            <span class="msg-author">Чат сайта «${esc(s ? s.name : "")}» · Попытка #${att.number}</span>
            <span class="msg-time">${esc(shortTime(att.created_at))}</span>
          </div>

          <div class="bubble-ai-text">${esc(att.summary)}</div>

          <div class="proposal-card">
            <div class="proposal-head">
              <div class="proposal-title-row">
                <span class="code-badge">&lt;/&gt;</span>
                <span>Предложение агента · ${esc((att.changed_files || []).join(", ") || "без изменений")}</span>
              </div>
              <button class="btn btn-ghost btn-sm btn-preview-att" data-att="${att.number}">👁 Превью справа</button>
            </div>

            <ul class="check-summary-list">
              ${summaryChecks}
              ${reviewerAlerts}
            </ul>

            <button class="collapse-toggle btn-toggle-diff" data-key="${esc(key)}">
              ${isDiffOpen ? "▾ Свернуть изменения в коде" : `▸ Показать изменения в коде (+${totalAdded} -${totalRemoved})`}
            </button>

            ${
              isDiffOpen
                ? `<div class="collapsible-body">
                    ${diffBlocks || '<div class="muted">Файлы не изменились.</div>'}
                  </div>`
                : ""
            }
          </div>
        </div>
      </div>
    `);

    if (att.decision === "rejected") {
      parts.push(`
        <div class="msg-block" id="msg-rej-${t.id}-${att.number}">
          <div class="msg-avatar human">АС</div>
          <div class="msg-content">
            <div class="msg-meta">
              <span class="msg-author">Замечание на доработку</span>
              <span class="msg-time">${esc(shortTime(att.decided_at))}</span>
            </div>
            <div class="bubble-reject">«${esc(att.comment)}»</div>
          </div>
        </div>
      `);
    }
  });

  // Итоговое системное уведомление (если принята или откачена)
  if (t.status === "accepted") {
    parts.push(`
      <div class="msg-block">
        <div class="msg-avatar ai" style="background:var(--success);">✓</div>
        <div class="msg-content">
          <div class="proposal-card success">
            <div class="proposal-title-row" style="color:#065f46;">✓ Правка применена на сайт · <code>git ${esc(t.accepted_commit_hash)}</code></div>
            <div style="font-size:12.5px;color:#047857;margin-top:4px;">Управлять откатом или переключением версий можно в панели снизу или через 🌿 Дерево версий.</div>
          </div>
        </div>
      </div>
    `);
  } else if (t.status === "rolled_back") {
    parts.push(`
      <div class="msg-block">
        <div class="msg-avatar ai" style="background:#64748b;">↶</div>
        <div class="msg-content">
          <div class="proposal-card">
            <div class="proposal-title-row">↶ Правка откачена (git revert)</div>
            <div class="muted" style="margin-top:3px;">Живая версия сайта возвращена в предыдущее состояние.</div>
          </div>
        </div>
      </div>
    `);
  }

  // Если идёт загрузка — рисуем анимированный индикатор в конце ленты
  if (state.loading) {
    parts.push(renderLoadingBubble());
  }

  stream.innerHTML = parts.join("");
  bindStreamEvents();

  // QA #4: НЕ прыгаем резко вниз! Сохраняем позицию или плавно держим отправленное сообщение
  if (opts.preserveScroll) {
    stream.scrollTop = prevScroll;
  } else if (opts.anchorId) {
    const anchor = document.getElementById(opts.anchorId);
    if (anchor) anchor.scrollIntoView({ behavior: "smooth", block: "start" });
  }
}

function renderLoadingBubble() {
  const l = state.loading;
  const phrases = l.kind === "clarify" ? LOADING_PHRASES_CLARIFY : LOADING_PHRASES_AGENT;
  const phrase = phrases[l.phraseIdx % phrases.length];
  return `
    <div class="msg-block" id="activeLoadingCard">
      <div class="msg-avatar ai">AI</div>
      <div class="msg-content">
        <div class="loading-card">
          <div class="spinner"></div>
          <div>
            <div class="loading-title">${esc(l.label)} <span class="loading-dots"><span></span><span></span><span></span></span></div>
            <div class="loading-cycle" id="loadingCycleText">${esc(phrase)}</div>
          </div>
        </div>
      </div>
    </div>
  `;
}

function renderEditDrawer(t) {
  const pills = state.allowedFiles
    .map((f) => {
      const sel = (t.files || []).includes(f);
      return `<label class="file-pill ${sel ? "selected" : ""}">
        <input type="checkbox" class="ed-file" value="${esc(f)}" ${sel ? "checked" : ""} style="display:none;">
        ${sel ? "✓ " : ""}${esc(f)}
      </label>`;
    })
    .join("");
  return `
    <div class="edit-drawer" id="planEditDrawer">
      <label class="field"><span>Название *</span><input id="edTitle" type="text" value="${esc(t.title)}"></label>
      <label class="field"><span>Страница *</span><input id="edPage" type="text" value="${esc(t.page)}"></label>
      <div class="field"><span>Файлы в песочнице</span><div class="file-pills">${pills}</div></div>
      <label class="field"><span>Что изменить *</span><textarea id="edChange" rows="2">${esc(t.change)}</textarea></label>
      <label class="field"><span>Ожидаемый результат *</span><textarea id="edExpected" rows="2">${esc(t.expected_result)}</textarea></label>
      <label class="field"><span>Критерии приёмки (по одному в строке) *</span><textarea id="edChecks" rows="3">${esc((t.acceptance_checks || []).join("\n"))}</textarea></label>
      <div style="display:flex;gap:8px;align-items:center;">
        <button class="btn btn-primary btn-sm" id="btnSaveDrawer">💾 Сохранить изменения</button>
        <span class="muted" style="font-size:11.5px;">При нажатии «Подтверждаю задачу» правки тоже сохранятся автоматически.</span>
      </div>
    </div>
  `;
}

function collectDrawerPayload() {
  const drawer = document.getElementById("planEditDrawer");
  if (!drawer) return {};
  const files = Array.from(drawer.querySelectorAll(".ed-file:checked")).map((c) => c.value);
  const checks = document
    .getElementById("edChecks")
    .value.split("\n")
    .map((s) => s.trim())
    .filter(Boolean);
  return {
    title: document.getElementById("edTitle").value,
    page: document.getElementById("edPage").value,
    files,
    change: document.getElementById("edChange").value,
    expected_result: document.getElementById("edExpected").value,
    acceptance_checks: checks,
  };
}

function bindStreamEvents() {
  const t = activeTask();
  if (!t) return;

  const btnTogglePlan = document.getElementById("btnTogglePlan");
  if (btnTogglePlan) {
    btnTogglePlan.addEventListener("click", () => {
      state.expandedPlan[t.id] = !state.expandedPlan[t.id];
      renderChatStream({ preserveScroll: true });
    });
  }

  const btnEditPlan = document.getElementById("btnEditPlan");
  if (btnEditPlan) {
    btnEditPlan.addEventListener("click", () => {
      state.editingPlan = !state.editingPlan;
      if (state.editingPlan) state.expandedPlan[t.id] = true;
      renderChatStream({ preserveScroll: true });
    });
  }

  // Отслеживаем несохранённые правки в форме (QA #2)
  const drawer = document.getElementById("planEditDrawer");
  if (drawer) {
    const markDirty = () => {
      if (!state.dirtyPlan) {
        state.dirtyPlan = true;
        const lbl = document.querySelector(".confirm-check span");
        if (lbl) lbl.textContent = "Подтверждаю задачу (и сохраню правки)";
      }
    };
    drawer.querySelectorAll("input, textarea").forEach((inp) => inp.addEventListener("input", markDirty));
    drawer.querySelectorAll(".file-pill").forEach((pill) => {
      pill.addEventListener("click", (e) => {
        e.preventDefault();
        const cb = pill.querySelector("input");
        cb.checked = !cb.checked;
        pill.classList.toggle("selected", cb.checked);
        pill.lastChild.textContent = (cb.checked ? "✓ " : "") + cb.value;
        markDirty();
      });
    });

    document.getElementById("btnSaveDrawer").addEventListener("click", async () => {
      await api(`/api/tasks/${t.id}`, {
        method: "PUT",
        body: JSON.stringify(collectDrawerPayload()),
      });
      state.dirtyPlan = false;
      state.editingPlan = false;
      showToast("Карточка задачи сохранена ✓");
      await loadState(state.activeSiteId, { selectTaskId: t.id, preserveScroll: true });
    });
  }

  // QA #2: «Подтверждаю задачу» АВТОМАТИЧЕСКИ сохраняет все несохранённые правки из формы!
  const chkConfirm = document.getElementById("chkConfirm");
  if (chkConfirm) {
    chkConfirm.addEventListener("change", async () => {
      const unsaved = state.editingPlan ? collectDrawerPayload() : {};
      const hadUnsaved = state.dirtyPlan;
      await api(`/api/tasks/${t.id}`, {
        method: "PUT",
        body: JSON.stringify({ ...unsaved, human_confirmed: chkConfirm.checked }),
      });
      state.dirtyPlan = false;
      if (hadUnsaved) {
        state.editingPlan = false;
        showToast("Изменения в заявке автоматически сохранены и подтверждены ✓");
      }
      await loadState(state.activeSiteId, { selectTaskId: t.id, preserveScroll: true });
    });
  }

  document.querySelectorAll(".btn-resolve-q").forEach((b) => {
    b.addEventListener("click", async () => {
      const qidx = Number(b.dataset.qidx);
      const qList = [...(t.unresolved_critical_questions || [])];
      qList.splice(qidx, 1);
      await api(`/api/tasks/${t.id}`, {
        method: "PUT",
        body: JSON.stringify({ unresolved_critical_questions: qList }),
      });
      showToast("Вопрос закрыт.");
      await loadState(state.activeSiteId, { selectTaskId: t.id, preserveScroll: true });
    });
  });

  const btnDecline = document.getElementById("btnDeclineTask");
  if (btnDecline) {
    btnDecline.addEventListener("click", async () => {
      await api(`/api/tasks/${t.id}`, {
        method: "PUT",
        body: JSON.stringify({ status: "declined", human_confirmed: false }),
      });
      showToast("Задача отклонена (вне рамок песочницы).");
      await loadState(state.activeSiteId, { selectTaskId: t.id, preserveScroll: true });
    });
  }

  const btnRun = document.getElementById("btnRunAgent");
  if (btnRun) {
    btnRun.addEventListener("click", async () => {
      // Если форма открыта с несохранёнными правками — сначала автосохраним их!
      if (state.editingPlan && state.dirtyPlan) {
        await api(`/api/tasks/${t.id}`, {
          method: "PUT",
          body: JSON.stringify(collectDrawerPayload()),
        });
        state.dirtyPlan = false;
        state.editingPlan = false;
      }
      startLoading("agent", "Агент готовит правку в песочнице", `msg-plan-${t.id}`);
      try {
        const minDelay = new Promise((r) => setTimeout(r, 550));
        const [res] = await Promise.all([
          api(`/api/tasks/${t.id}/run-agent`, {
            method: "POST",
            body: JSON.stringify({
              mode: currentMode(),
              simulate_error: state.simulateError,
              api_config: state.apiConfig,
            }),
          }),
          minDelay,
        ]);
        stopLoading();
        const lastAtt = (res.attempts || []).slice(-1)[0];
        state.previewTaskId = t.id;
        state.previewAttemptNum = lastAtt ? lastAtt.number : 1;
        state.previewSource = "staging";
        showToast("Предложение агента готово! Проверьте превью «После» справа.");
        // QA #4: НЕ прокручиваем резко вниз — держим экран ровно на плане/начале ответа!
        await loadState(state.activeSiteId, {
          selectTaskId: t.id,
          preserveScroll: true,
        });
      } catch (err) {
        stopLoading();
        renderChatStream({ preserveScroll: true });
        alert(err.message);
      }
    });
  }

  const btnManual = document.getElementById("btnOpenManual");
  if (btnManual) {
    btnManual.addEventListener("click", async () => {
      state.manualTaskId = t.id;
      try {
        const data = await api(`/api/tasks/${t.id}/manual-prompt`, { method: "POST", body: "{}" });
        document.getElementById("manualPromptText").value = data.prompt;
        document.getElementById("manualResponseText").value = "";
        document.getElementById("manualModal").classList.remove("hidden");
      } catch (err) {
        alert(err.message);
      }
    });
  }

  document.querySelectorAll(".btn-toggle-diff").forEach((b) => {
    b.addEventListener("click", () => {
      const k = b.dataset.key;
      state.expandedDiffs[k] = !state.expandedDiffs[k];
      renderChatStream({ preserveScroll: true });
    });
  });

  document.querySelectorAll(".btn-preview-att").forEach((b) => {
    b.addEventListener("click", () => {
      state.previewTaskId = t.id;
      state.previewAttemptNum = Number(b.dataset.att);
      state.previewSource = "staging";
      state.previewPage = detectPage(t);
      updatePreview();
      showToast(`Справа открыт черновик Попытки #${b.dataset.att}`);
    });
  });
}

/* ==================== QA #7: ПАНЕЛЬ ПРИНЯТЬ / ОТКАТИТЬ НА УРОВНЕ ЧАТА ==================== */
function renderVersionActionDock() {
  const dock = document.getElementById("versionActionDock");
  const t = activeTask();
  const vt = state.versionTree;
  const hasHistory = (vt.commits || []).length > 1;
  const lastAtt = t && (t.attempts || []).length ? t.attempts[t.attempts.length - 1] : null;
  const canAcceptPending = Boolean(t && lastAtt && lastAtt.decision === "pending");

  // Если нечего принимать и нечего откатывать — скрываем док
  if (!canAcceptPending && !hasHistory) {
    dock.classList.add("hidden");
    return;
  }

  dock.classList.remove("hidden");
  const scopeKey = canAcceptPending ? `${t.id}:${lastAtt.number}` : "";
  const needsScopeAck = canAcceptPending && (lastAtt.out_of_scope_files || []).length > 0;
  const acked = !!state.scopeAckByAttempt[scopeKey];

  // Находим последний принятый коммит, который можно безопасно откатить (только на вершине ветки / через дерево версий)
  const latestAcceptedTask = state.tasks
    .filter((x) => x.status === "accepted" && x.accepted_commit_hash)
    .slice()
    .reverse()[0];

  dock.innerHTML = `
    <div style="display:flex;flex-direction:column;gap:6px;width:100%;">
      ${
        needsScopeAck
          ? `<label class="confirm-check" style="color:#b91c1c;font-size:12.5px;">
              <input type="checkbox" id="chkDockScopeAck" ${acked ? "checked" : ""}>
              Подтверждаю изменение файлов вне списка задачи (${esc(lastAtt.out_of_scope_files.join(", "))})
            </label>`
          : ""
      }
      <div style="display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;">
        <div class="dock-buttons">
          <button
            class="btn-accept-main"
            id="btnDockAccept"
            ${canAcceptPending && (!needsScopeAck || acked) ? "" : "disabled"}
            title="${canAcceptPending ? `Применить Попытку #${lastAtt.number} в ветку ${vt.current_branch}` : "Нет активного черновика для применения"}"
          >
            ✓ Принять
          </button>
          <button
            class="btn-rollback-main"
            id="btnDockRollback"
            ${hasHistory ? "" : "disabled"}
            title="Откатить последнее изменение в ветке ${vt.current_branch}"
          >
            ↶ Откатить
          </button>
          <button class="btn btn-ghost btn-sm" id="btnDockTree">🌿 Дерево версий</button>
        </div>
        <div class="dock-note">
          ${
            canAcceptPending
              ? `Применит в ветку <b>${esc(vt.current_branch)}</b>`
              : latestAcceptedTask
              ? `Вернуть последнюю принятую версию (<code>${esc(vt.current_head)}</code>)`
              : `Ветка <b>${esc(vt.current_branch)}</b>`
          }
        </div>
      </div>
    </div>
  `;

  const chkScope = document.getElementById("chkDockScopeAck");
  if (chkScope) {
    chkScope.addEventListener("change", () => {
      state.scopeAckByAttempt[scopeKey] = chkScope.checked;
      renderVersionActionDock();
    });
  }

  document.getElementById("btnDockAccept").addEventListener("click", async () => {
    if (!canAcceptPending) return;
    const btn = document.getElementById("btnDockAccept");
    btn.disabled = true;
    try {
      await api(`/api/tasks/${t.id}/attempts/${lastAtt.number}/accept`, { method: "POST", body: "{}" });
      state.previewSource = "live";
      showToast(`Правка принята в ветку ${state.versionTree.current_branch}!`);
      await loadState(state.activeSiteId, { selectTaskId: t.id, preserveScroll: true });
    } catch (err) {
      alert(err.message);
      btn.disabled = false;
    }
  });

  document.getElementById("btnDockRollback").addEventListener("click", async () => {
    // Безопасный откат на уровне сайта: откатываем либо текущую последнюю принятую задачу, либо предыдущий коммит в дереве
    if (latestAcceptedTask && latestAcceptedTask.accepted_commit_hash === state.versionTree.current_head) {
      await api(`/api/tasks/${latestAcceptedTask.id}/rollback`, { method: "POST", body: "{}" });
      showToast(`Последняя правка (${latestAcceptedTask.source_message_id}) откачена!`);
      await loadState(state.activeSiteId, { selectTaskId: state.activeTaskId, preserveScroll: true });
    } else if ((state.versionTree.commits || []).length > 1) {
      // Открываем дерево версий, чтобы безопасно выбрать нужную версию без поломки сайта!
      openVersionTreeModal();
      showToast("Выберите в дереве версий, к какому состоянию откатить сайт.");
    }
  });

  document.getElementById("btnDockTree").addEventListener("click", openVersionTreeModal);
}

/* ==================== QA #3: КОМПОЗЕР С РАЗНЕСЁННЫМИ ТЕГАМИ И ПОДСКАЗКАМИ ==================== */
function getComposerMode() {
  const t = activeTask();
  if (!t) return { type: "new_task", task: null };
  const lastAtt = (t.attempts || []).slice(-1)[0];
  if (lastAtt && lastAtt.decision === "pending") return { type: "reject_comment", task: t };
  if ((t.unresolved_critical_questions || []).length > 0 && t.status !== "declined") {
    return { type: "answer_questions", task: t };
  }
  return { type: "new_task", task: null };
}

function renderComposer() {
  const mode = getComposerMode();
  const ctx = document.getElementById("composerContext");
  const hints = document.getElementById("composerHints");
  const inp = document.getElementById("chatInput");
  const tip = document.getElementById("composerTip");

  if (mode.type === "answer_questions") {
    const t = mode.task;
    ctx.innerHTML = `<span class="ctx-tag warn">💬 Ответ на вопросы (${esc(t.source_message_id)}) <button class="ctx-clear" id="btnClearCtx" title="Создать новую правку">✕</button></span>`;
    inp.placeholder = `Введите ответ заказчика для ${t.source_message_id}...`;
    tip.textContent = "Enter — закрыть вопросы и обновить план";
    if (t.source_message_id === "T2") {
      hints.innerHTML = `<button class="quick-chip" data-fill="На странице занятия (lesson.html) сделайте кнопку «Записаться» ярко-синей и контрастной">💡 Ответ для T2</button>`;
    } else if (t.source_message_id === "T3") {
      hints.innerHTML = `<button class="quick-chip" data-fill="Оставьте Учебный код, Занятие, необязательный Комментарий и галочку правил; при ошибке пишите, какое поле пустое">💡 Ответ для T3</button>`;
    } else {
      hints.innerHTML = "";
    }
  } else if (mode.type === "reject_comment") {
    const t = mode.task;
    ctx.innerHTML = `<span class="ctx-tag">↺ Замечание агенту (${esc(t.source_message_id)}) <button class="ctx-clear" id="btnClearCtx" title="Создать новую правку">✕</button></span>`;
    inp.placeholder = `Что исправить в попытке? (отклонит и сделает новую)...`;
    tip.textContent = "Enter — отправить на доработку";
    hints.innerHTML = `<button class="quick-chip" data-fill="Верните прежнюю ссылку, измените только текст кнопки">💡 «Верните прежнюю ссылку...»</button>`;
  } else {
    ctx.innerHTML = "";
    hints.innerHTML = "";
    inp.placeholder = `Напишите, что изменить на сайте «${state.activeSite ? state.activeSite.name : ""}»...`;
    tip.textContent = "Enter — создать новую правку";
  }

  const clearBtn = document.getElementById("btnClearCtx");
  if (clearBtn) {
    clearBtn.addEventListener("click", () => {
      state.activeTaskId = null;
      renderSitePanel();
      renderChatStream();
      renderVersionActionDock();
      renderComposer();
      inp.focus();
    });
  }
  hints.querySelectorAll(".quick-chip").forEach((c) => {
    c.addEventListener("click", () => {
      inp.value = c.dataset.fill;
      inp.focus();
    });
  });
}

async function handleSend() {
  const inp = document.getElementById("chatInput");
  const text = inp.value.trim();
  if (!text) return;
  const mode = getComposerMode();
  inp.value = "";

  try {
    if (mode.type === "answer_questions") {
      const t = mode.task;
      const curChange = (t.change || "").trim();
      const newChange = curChange ? `${curChange}\nУточнение заказчика: ${text}` : text;
      const defaultFile = state.allowedFiles[0] || "index.html";
      const page = t.page || (t.source_message_id === "T2" ? "lesson.html (Карточка занятия)" : defaultFile);
      const files = (t.files || []).length
        ? t.files
        : t.source_message_id === "T2"
        ? ["styles.css", "lesson.html"]
        : [defaultFile];

      await api(`/api/tasks/${t.id}`, {
        method: "PUT",
        body: JSON.stringify({
          page,
          files,
          change: newChange,
          expected_result: t.expected_result || `Выполнено согласно уточнению заказчика: ${text}`,
          acceptance_checks: (t.acceptance_checks || []).length
            ? t.acceptance_checks
            : [`Учтено требование заказчика: ${text}`, "На ширине 375 px нет горизонтальной прокрутки"],
          unresolved_critical_questions: [],
        }),
      });
      showToast("Ответ заказчика учтён! Подтвердите задачу и запускайте агента.");
      await loadState(state.activeSiteId, { selectTaskId: t.id, preserveScroll: true });
    } else if (mode.type === "reject_comment") {
      const t = mode.task;
      const last = t.attempts[t.attempts.length - 1];
      const rerun = currentMode() !== "manual";
      startLoading("agent", `Отправляю замечание и готовлю Попытку #${last.number + 1}`);
      try {
        const minDelay = new Promise((r) => setTimeout(r, 550));
        const [res] = await Promise.all([
          api(`/api/tasks/${t.id}/attempts/${last.number}/reject`, {
            method: "POST",
            body: JSON.stringify({
              comment: text,
              rerun,
              mode: currentMode(),
              api_config: state.apiConfig,
            }),
          }),
          minDelay,
        ]);
        stopLoading();
        const newAtt = (res.attempts || []).slice(-1)[0];
        state.previewTaskId = t.id;
        state.previewAttemptNum = newAtt ? newAtt.number : last.number;
        state.previewSource = "staging";
        showToast("Готова исправленная попытка!");
        // QA #4: оставляем экран на отправленном замечании (не прокручиваем мимо него вниз!)
        await loadState(state.activeSiteId, {
          selectTaskId: t.id,
          anchorId: `msg-rej-${t.id}-${last.number}`,
        });
      } catch (err) {
        stopLoading();
        renderChatStream({ preserveScroll: true });
        throw err;
      }
    } else {
      startLoading("clarify", "Анализирую ваш запрос…");
      try {
        const created = await api("/api/tasks", {
          method: "POST",
          body: JSON.stringify({ source_message: text, site_id: state.activeSiteId }),
        });
        const minDelay = new Promise((r) => setTimeout(r, 450));
        await Promise.all([
          api(`/api/tasks/${created.id}/clarify`, {
            method: "POST",
            body: JSON.stringify({ mode: currentMode(), api_config: state.apiConfig }),
          }),
          minDelay,
        ]);
        stopLoading();
        showToast("Новая правка создана и разобрана ИИ.");
        await loadState(state.activeSiteId, {
          selectTaskId: created.id,
          anchorId: `msg-user-${created.id}`,
        });
      } catch (err) {
        stopLoading();
        renderChatStream({ preserveScroll: true });
        throw err;
      }
    }
  } catch (err) {
    alert(err.message);
  }
}

/* ==================== ВИЗУАЛЬНОЕ ДЕРЕВО ВЕРСИЙ И ФОРКИ (QA #5 + #7) ==================== */
async function openVersionTreeModal() {
  await loadState(state.activeSiteId, { selectTaskId: state.activeTaskId, preserveScroll: true });
  renderVersionTreeModal();
  document.getElementById("versionTreeModal").classList.remove("hidden");
}

function renderVersionTreeModal() {
  const s = state.activeSite;
  const vt = state.versionTree;
  document.getElementById("vtSiteName").textContent = s ? s.name : "";

  const branchBtns = (vt.branches || [])
    .map(
      (b) => `
      <button class="branch-btn ${b.is_current ? "active" : ""}" data-branch="${esc(b.name)}">
        ${b.is_main ? "🌐" : "🌿"} ${esc(b.name)} <code>${esc(b.head)}</code>
      </button>`
    )
    .join("");

  const isOnFork = vt.current_branch && vt.current_branch !== "main";

  const nodesHtml = (vt.commits || [])
    .map((c) => {
      const refsBadges = (c.refs || [])
        .map((r) => `<span class="pill ${r.includes("main") ? "pill-live" : "pill-rejected"}">${esc(r)}</span>`)
        .join(" ");
      const isForkCommit = (c.refs || []).some((r) => r.includes("fork/"));
      return `
        <div class="vt-node ${c.is_head ? "is-head" : ""} ${isForkCommit ? "is-fork-node" : ""}">
          <span class="vt-dot"></span>
          <div style="min-width:0;flex:1;">
            <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;">
              <code>${esc(c.hash)}</code>
              <b>${esc(c.message)}</b>
              ${c.is_head ? '<span class="pill pill-confirmed">ТЕКУЩАЯ</span>' : ""}
              ${refsBadges}
            </div>
            <div class="muted" style="font-size:11.5px;margin-top:2px;">
              ${esc(c.date)} ${c.parents && c.parents.length ? `· родитель: ${c.parents.join(", ")}` : "· начальная версия"}
            </div>
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;">
            <button class="btn btn-ghost btn-sm btn-vt-fork" data-hash="${esc(c.hash)}" title="Создать форк от этой версии">🌿 Форк отсюда</button>
            ${
              !c.is_head
                ? `<button class="btn btn-primary btn-sm btn-vt-restore" data-hash="${esc(c.hash)}">↺ Восстановить</button>`
                : ""
            }
          </div>
        </div>
      `;
    })
    .join("");

  document.getElementById("versionTreeBody").innerHTML = `
    <div class="vt-toolbar">
      <div>
        <div style="font-size:11.5px;font-weight:700;color:#64748b;margin-bottom:5px;">ВЕТКИ И ФОРКИ САЙТА:</div>
        <div class="branch-list">${branchBtns}</div>
      </div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center;">
        <input id="newForkName" type="text" placeholder="Имя форка, напр. red-design" style="border:1px solid #cbd5e1;border-radius:8px;padding:6px 9px;font-size:12.5px;width:185px;">
        <button class="btn btn-primary btn-sm" id="btnCreateFork">🌿 Создать форк</button>
        ${isOnFork ? `<button class="btn btn-success btn-sm" id="btnMergeFork">🔀 Влить форк в main</button>` : ""}
      </div>
    </div>

    <div style="font-size:12px;font-weight:700;color:#475569;margin-bottom:8px;">ВИЗУАЛЬНОЕ ДЕРЕВО ВЕРСИЙ (Git):</div>
    <div class="vt-tree">${nodesHtml}</div>
  `;

  document.querySelectorAll(".branch-btn").forEach((b) => {
    b.addEventListener("click", async () => {
      const br = b.dataset.branch;
      await api(`/api/sites/${state.activeSiteId}/checkout`, {
        method: "POST",
        body: JSON.stringify({ branch: br }),
      });
      showToast(`Переключено на ветку ${br}`);
      await loadState(state.activeSiteId, { selectTaskId: state.activeTaskId, preserveScroll: true });
      renderVersionTreeModal();
    });
  });

  document.getElementById("btnCreateFork").addEventListener("click", async () => {
    const name = document.getElementById("newForkName").value.trim() || "experiment";
    await api(`/api/sites/${state.activeSiteId}/fork`, {
      method: "POST",
      body: JSON.stringify({ name, base_ref: "HEAD" }),
    });
    showToast(`Создан форк от текущей версии! Можно безопасно тестировать правки.`);
    await loadState(state.activeSiteId, { selectTaskId: state.activeTaskId, preserveScroll: true });
    renderVersionTreeModal();
  });

  const btnMerge = document.getElementById("btnMergeFork");
  if (btnMerge) {
    btnMerge.addEventListener("click", async () => {
      await api(`/api/sites/${state.activeSiteId}/merge-fork`, {
        method: "POST",
        body: JSON.stringify({ branch: state.versionTree.current_branch }),
      });
      showToast("Форк успешно влит в основную версию (main)!");
      await loadState(state.activeSiteId, { selectTaskId: state.activeTaskId, preserveScroll: true });
      renderVersionTreeModal();
    });
  }

  document.querySelectorAll(".btn-vt-fork").forEach((b) => {
    b.addEventListener("click", async () => {
      const base = b.dataset.hash;
      const name = prompt(`Название нового форка от версии ${base}:`, `from-${base}`);
      if (!name) return;
      await api(`/api/sites/${state.activeSiteId}/fork`, {
        method: "POST",
        body: JSON.stringify({ name, base_ref: base }),
      });
      showToast(`Создан форк от версии ${base}!`);
      await loadState(state.activeSiteId, { selectTaskId: state.activeTaskId, preserveScroll: true });
      renderVersionTreeModal();
    });
  });

  document.querySelectorAll(".btn-vt-restore").forEach((b) => {
    b.addEventListener("click", async () => {
      const h = b.dataset.hash;
      const idx = (vt.commits || []).findIndex((c) => c.hash === h);
      const newerCount = idx > 0 ? idx : 0;
      const warn =
        newerCount > 0
          ? `Внимание: поверх версии ${h} уже сделано более новых изменений (${newerCount} шт.).\n\n` +
            `Восстановление создаст новый коммит с файлами версии ${h} (текущая история Git сохранится, можно будет вернуться обратно).\n` +
            `Если не хотите менять текущую ветку, нажмите «Отмена» и используйте «🌿 Форк отсюда».\n\nПродолжить восстановление?`
          : `Восстановить файлы сайта к состоянию версии ${h}?`;
      if (!confirm(warn)) return;
      await api(`/api/sites/${state.activeSiteId}/restore`, {
        method: "POST",
        body: JSON.stringify({ commit_hash: h }),
      });
      showToast(`Сайт восстановлен к версии ${h} (создан новый коммит, история сохранена)!`);
      await loadState(state.activeSiteId, { selectTaskId: state.activeTaskId, preserveScroll: true });
      renderVersionTreeModal();
    });
  });
}

/* ==================== КОЛОНКА 4: ПРЕДПРОСМОТР САЙТА ==================== */
function updatePreview() {
  const s = state.activeSite;
  if (!s) return;
  const slug = s.slug;

  const pageSel = document.getElementById("previewPageSelect");
  const pages = getSiteHtmlPages(state.allowedFiles);
  pageSel.innerHTML = pages.map((p) => `<option value="${esc(p.value)}">${esc(p.label)}</option>`).join("");
  if (!pages.some((p) => p.value === state.previewPage)) state.previewPage = pages[0].value;
  pageSel.value = state.previewPage;

  const hasStaging = Boolean(state.previewTaskId && state.previewAttemptNum);
  const srcMode = state.previewSource === "staging" && hasStaging ? "staging" : "live";

  document.getElementById("btnSrcStaging").classList.toggle("active", srcMode === "staging");
  document.getElementById("btnSrcLive").classList.toggle("active", srcMode === "live");
  document.getElementById("btnSrcStaging").disabled = !hasStaging;
  document.getElementById("btnToggleMobile").classList.toggle("active", state.previewWidth === "mobile");

  const baseUrl =
    srcMode === "staging"
      ? `/site/s/${slug}/staging/${state.previewTaskId}/${state.previewAttemptNum}/${state.previewPage}`
      : `/site/s/${slug}/live/${state.previewPage}`;

  const bust = (baseUrl.includes("?") ? "&" : "?") + "_t=" + Date.now();
  const frame = document.getElementById("previewFrame");
  frame.classList.toggle("mobile-375", state.previewWidth === "mobile");
  frame.src = baseUrl + bust;

  const footerStatus = document.getElementById("previewFooterStatus");
  if (srcMode === "staging") {
    footerStatus.textContent = `ⓘ Черновик (Попытка #${state.previewAttemptNum}) · не применён к сайту`;
  } else {
    footerStatus.textContent = `✓ Живая версия · ветка ${state.versionTree.current_branch || "main"}`;
  }
  document.getElementById("btnOpenLiveTab").href = `/site/s/${slug}/live/${state.previewPage}`;
}

/* ==================== ИНИЦИАЛИЗАЦИЯ СОБЫТИЙ ==================== */
function initEvents() {
  document.getElementById("btnAddSite").addEventListener("click", () => {
    document.getElementById("newSiteName").value = "";
    document.getElementById("newSiteDomain").value = "";
    document.getElementById("addSiteModal").classList.remove("hidden");
    document.getElementById("newSiteName").focus();
  });

  document.getElementById("btnConfirmAddSite").addEventListener("click", async () => {
    const name = document.getElementById("newSiteName").value.trim();
    const domain = document.getElementById("newSiteDomain").value.trim();
    if (!name) return alert("Введите название сайта.");
    const site = await api("/api/sites", { method: "POST", body: JSON.stringify({ name, domain }) });
    document.getElementById("addSiteModal").classList.add("hidden");
    showToast(`Сайт «${site.name}» подключён!`);
    await loadState(site.id, { stayNew: true });
  });

  document.getElementById("btnOpenVersionTree").addEventListener("click", openVersionTreeModal);
  document.getElementById("btnHeaderBranch").addEventListener("click", openVersionTreeModal);

  document.getElementById("btnNewEdit").addEventListener("click", () => {
    state.activeTaskId = null;
    state.editingPlan = false;
    state.dirtyPlan = false;
    state.previewSource = "live";
    renderSitePanel();
    renderChatStream();
    renderVersionActionDock();
    renderComposer();
    updatePreview();
    document.getElementById("chatInput").focus();
  });

  document.getElementById("btnTogglePresets").addEventListener("click", () => {
    state.presetsOpen = !state.presetsOpen;
    renderPresetsDrawer();
  });
  document.getElementById("btnAttachPresets").addEventListener("click", () => {
    state.presetsOpen = !state.presetsOpen;
    renderPresetsDrawer();
  });

  document.getElementById("btnSiteMenu").addEventListener("click", () => {
    document.getElementById("siteMenuModal").classList.remove("hidden");
  });
  document.getElementById("btnMenuOpenTree").addEventListener("click", () => {
    document.getElementById("siteMenuModal").classList.add("hidden");
    openVersionTreeModal();
  });
  document.getElementById("btnMenuOpenAudit").addEventListener("click", () => {
    document.getElementById("siteMenuModal").classList.add("hidden");
    document.getElementById("btnToggleAudit").click();
  });

  document.getElementById("btnSend").addEventListener("click", handleSend);
  document.getElementById("chatInput").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  });

  document.getElementById("chkSimError").addEventListener("change", (e) => {
    state.simulateError = e.target.checked;
  });

  document.getElementById("agentMode").addEventListener("change", () => {
    renderChatStream({ preserveScroll: true });
  });

  document.getElementById("btnSrcStaging").addEventListener("click", () => {
    state.previewSource = "staging";
    updatePreview();
  });
  document.getElementById("btnSrcLive").addEventListener("click", () => {
    state.previewSource = "live";
    updatePreview();
  });
  document.getElementById("btnToggleMobile").addEventListener("click", () => {
    state.previewWidth = state.previewWidth === "mobile" ? "desktop" : "mobile";
    updatePreview();
  });
  document.getElementById("previewPageSelect").addEventListener("change", (e) => {
    state.previewPage = e.target.value;
    updatePreview();
  });

  document.getElementById("previewFrame").addEventListener("load", () => {
    const badge = document.getElementById("scrollBadge");
    setTimeout(() => {
      try {
        const frame = document.getElementById("previewFrame");
        const doc = frame.contentDocument;
        const sw = doc.documentElement.scrollWidth;
        const cw = frame.clientWidth;
        if (state.previewWidth === "mobile") {
          if (sw <= 375) {
            badge.className = "scroll-badge ok";
            badge.textContent = `✓ 375px OK (${sw}px)`;
          } else {
            badge.className = "scroll-badge fail";
            badge.textContent = `✕ Скролл (${sw}px > 375px)`;
          }
        } else {
          badge.className = "scroll-badge";
          badge.textContent = `ПК · ${cw}px`;
        }
      } catch (_) {
        badge.className = "scroll-badge";
        badge.textContent = "Готово";
      }
    }, 80);
  });

  // Журнал
  document.getElementById("btnToggleAudit").addEventListener("click", () => {
    const s = state.activeSite;
    document.getElementById("auditSiteTitle").textContent = s ? `«${s.name}»` : "";
    const allLogs = [];
    state.tasks.forEach((t) => {
      (t.audit_log || []).forEach((l) => allLogs.push({ ...l, code: t.source_message_id }));
    });
    allLogs.sort((a, b) => b.id - a.id);
    document.getElementById("auditBody").innerHTML = allLogs.length
      ? allLogs
          .map(
            (l) => `
            <div class="audit-row">
              <div class="audit-time">${esc(l.created_at)}</div>
              <div class="audit-actor">${esc(l.code)} · ${esc(l.actor)}</div>
              <div>${esc(l.message)}</div>
            </div>`
          )
          .join("")
      : `<div class="muted">Событий пока нет.</div>`;
    document.getElementById("auditModal").classList.remove("hidden");
  });

  // API modal — подсветка выбранной нейросети
  function syncApiPresetHighlight() {
    const url = (document.getElementById("apiBaseUrl").value || "").toLowerCase();
    const model = (document.getElementById("apiModel").value || "").toLowerCase();
    const isGiga = url.includes("sberbank.ru") || url.includes("giga.chat") || model.startsWith("gigachat");
    const isOpenRouter = url.includes("openrouter.ai");
    const isGemini = url.includes("googleapis.com") || model.includes("gemini");
    document.getElementById("presetGigaChat").classList.toggle("active", isGiga);
    document.getElementById("presetOpenRouter").classList.toggle("active", isOpenRouter);
    document.getElementById("presetGemini").classList.toggle("active", isGemini);
  }

  document.getElementById("presetGigaChat").addEventListener("click", () => {
    document.getElementById("apiBaseUrl").value = "https://gigachat.devices.sberbank.ru/api/v1";
    document.getElementById("apiModel").value = "GigaChat";
    document.getElementById("apiHint").innerHTML = "Выбран <b>GigaChat (Сбер)</b>: вставьте <b>Authorization key</b> из Sber Studio — OAuth-токен подтянется сам!";
    syncApiPresetHighlight();
  });
  document.getElementById("presetOpenRouter").addEventListener("click", () => {
    document.getElementById("apiBaseUrl").value = "https://openrouter.ai/api/v1";
    document.getElementById("apiModel").value = "openrouter/free";
    document.getElementById("apiHint").innerHTML = "Выбран <b>OpenRouter</b>: вставьте ключ <code>sk-or-v1-...</code> с openrouter.ai/keys.";
    syncApiPresetHighlight();
  });
  document.getElementById("presetGemini").addEventListener("click", () => {
    document.getElementById("apiBaseUrl").value = "https://generativelanguage.googleapis.com/v1beta";
    document.getElementById("apiModel").value = "gemini-2.5-flash";
    document.getElementById("apiHint").innerHTML = "Выбран <b>Google Gemini</b>: вставьте ключ Google AI Studio.";
    syncApiPresetHighlight();
  });
  document.getElementById("apiBaseUrl").addEventListener("input", syncApiPresetHighlight);
  document.getElementById("apiModel").addEventListener("input", syncApiPresetHighlight);

  document.getElementById("btnApiSettings").addEventListener("click", () => {
    document.getElementById("apiBaseUrl").value = state.apiConfig.LLM_BASE_URL;
    document.getElementById("apiModel").value = state.apiConfig.LLM_MODEL;
    document.getElementById("apiKey").value = state.apiConfig.LLM_API_KEY;
    syncApiPresetHighlight();
    document.getElementById("apiModal").classList.remove("hidden");
  });
  document.getElementById("saveApiSettings").addEventListener("click", () => {
    state.apiConfig.LLM_BASE_URL = document.getElementById("apiBaseUrl").value.trim();
    state.apiConfig.LLM_MODEL = document.getElementById("apiModel").value.trim();
    state.apiConfig.LLM_API_KEY = document.getElementById("apiKey").value.trim();
    try {
      localStorage.setItem("notamedia_api_cfg", JSON.stringify(state.apiConfig));
    } catch (_) {}
    if (state.apiConfig.LLM_API_KEY) {
      document.getElementById("agentMode").value = "api";
      renderChatStream({ preserveScroll: true });
    }
    document.getElementById("apiModal").classList.add("hidden");
    showToast("Настройки API сохранены и включён режим 🌐 LLM API!");
  });

  // Отчёт и статистика
  document.getElementById("btnOpenStats").addEventListener("click", async () => {
    await loadState(state.activeSiteId, { selectTaskId: state.activeTaskId, preserveScroll: true });
    const rep = await api(`/api/report?site_id=${state.activeSiteId}`);
    const s = state.stats;
    const gitHtml = (state.gitLog || [])
      .map((c) => `<li><code>${esc(c.hash)}</code> <span class="muted">${esc(c.date)}</span> — ${esc(c.message)}</li>`)
      .join("");

    document.getElementById("statsBody").innerHTML = `
      <div class="kpi-grid">
        <div class="kpi-box"><div class="kpi-val">${s.accepted_count || 0}</div><div class="kpi-lbl">Принято</div></div>
        <div class="kpi-box"><div class="kpi-val">${s.accepted_first_try || 0}</div><div class="kpi-lbl">С 1-й попытки</div></div>
        <div class="kpi-box"><div class="kpi-val">${s.avg_attempts || 0}</div><div class="kpi-lbl">Средн. попыток</div></div>
        <div class="kpi-box"><div class="kpi-val">${s.stopped_on_clarification || 0}</div><div class="kpi-lbl">На уточнении</div></div>
      </div>
      <div class="proposal-card" style="margin-bottom:12px;">
        <div class="proposal-title-row" style="margin-bottom:6px;">Git-история сайта «${esc(state.activeSite ? state.activeSite.name : "")}»</div>
        <ul style="margin:0;padding-left:18px;font-size:12.5px;">${gitHtml}</ul>
      </div>
      <div class="proposal-card">
        <div class="proposal-head">
          <span class="proposal-title-row">Отчёт для заказчика</span>
          <button class="btn btn-primary btn-sm" id="btnCopyRep">📋 Скопировать</button>
        </div>
        <textarea id="repText" rows="8" style="width:100%;border:1px solid #cbd5e1;border-radius:8px;padding:8px;font-family:inherit;font-size:12.5px;" readonly>${esc(rep.markdown)}</textarea>
      </div>
    `;
    document.getElementById("btnCopyRep").addEventListener("click", () => {
      navigator.clipboard.writeText(document.getElementById("repText").value);
      showToast("Отчёт скопирован.");
    });
    document.getElementById("statsModal").classList.remove("hidden");
  });

  // Ручной агент
  document.getElementById("btnCopyPrompt").addEventListener("click", () => {
    navigator.clipboard.writeText(document.getElementById("manualPromptText").value);
    showToast("Промпт скопирован!");
  });
  document.getElementById("btnSubmitManual").addEventListener("click", async () => {
    const raw = document.getElementById("manualResponseText").value.trim();
    if (!raw || !state.manualTaskId) return alert("Вставьте ответ модели.");
    try {
      await api(`/api/tasks/${state.manualTaskId}/manual-submit`, {
        method: "POST",
        body: JSON.stringify({ raw_response: raw }),
      });
      document.getElementById("manualModal").classList.add("hidden");
      showToast("Ответ загружен как попытка агента!");
      await loadState(state.activeSiteId, { selectTaskId: state.manualTaskId, preserveScroll: true });
    } catch (err) {
      alert(err.message);
    }
  });

  // Сброс демо
  document.getElementById("btnResetDemo").addEventListener("click", async () => {
    if (!confirm("Сбросить сайты, Git-ветки и историю правок в исходное демо-состояние?")) return;
    await api("/api/demo/reset", { method: "POST", body: "{}" });
    document.getElementById("siteMenuModal").classList.add("hidden");
    state.activeSiteId = null;
    state.activeTaskId = null;
    state.expandedDiffs = {};
    state.expandedPlan = {};
    state.previewSource = "live";
    showToast("Демо сброшено в начало.");
    await loadState(null, { stayNew: true });
  });

  document.querySelectorAll("[data-close]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.getElementById(btn.dataset.close).classList.add("hidden");
    });
  });
}

initEvents();
loadState();
