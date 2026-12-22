const STATUS_LABELS = {
  draft: "Черновик",
  confirmed: "Готово к запуску",
  in_progress: "Агент работает...",
  review: "Ждёт проверки",
  accepted: "Принято",
  rejected: "На доработке",
  rolled_back: "Откачено",
  declined: "Вне рамок",
};

const state = {
  sites: [],
  activeSiteId: null,
  activeSite: null,
  tasks: [],
  allowedFiles: [],
  stats: {},
  gitLog: [],
  replyTargetTaskId: null,   // если выбрана задача для ответа на вопросы или замечания агенту
  editingTaskId: null,
  manualTaskId: null,
  presetsOpen: false,
  previewSource: "live",     // staging | live
  previewTaskId: null,
  previewAttemptNum: null,
  previewWidth: "desktop",   // desktop | mobile
  previewPage: "index.html",
  simulateError: false,
  scopeAckByAttempt: {},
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

function showToast(msg) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => el.classList.add("hidden"), 2800);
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

function detectPage(task) {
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

  if (!state.apiConfig.LLM_BASE_URL && data.default_base_url) state.apiConfig.LLM_BASE_URL = data.default_base_url;
  if (!state.apiConfig.LLM_MODEL && data.default_model) state.apiConfig.LLM_MODEL = data.default_model;

  if (siteChanged) {
    state.replyTargetTaskId = null;
    state.editingTaskId = null;
    state.presetsOpen = false;
    state.previewPage = "index.html";
    state.previewSource = "live";
    state.previewTaskId = null;
    state.previewAttemptNum = null;
  }

  // Автовыбор цели для ответа, если последняя задача в чате ждёт ответа или проверки
  if (opts.focusTaskId) {
    state.replyTargetTaskId = opts.focusTaskId;
  } else {
    const inChat = state.tasks.filter((t) => t.in_chat);
    const activeTarget = inChat.find((t) => t.id === state.replyTargetTaskId);
    if (!activeTarget && inChat.length > 0) {
      const latest = inChat[inChat.length - 1];
      const latestAtt = (latest.attempts || []).slice(-1)[0];
      if (
        (latestAtt && latestAtt.decision === "pending") ||
        ((latest.unresolved_critical_questions || []).length > 0 && latest.status !== "declined")
      ) {
        state.replyTargetTaskId = latest.id;
      }
    }
  }

  // Если передали конкретную попытку для предпросмотра справа
  if (opts.previewTaskId && opts.previewAttemptNum) {
    const pt = state.tasks.find((t) => t.id === opts.previewTaskId);
    state.previewTaskId = opts.previewTaskId;
    state.previewAttemptNum = opts.previewAttemptNum;
    state.previewSource = "staging";
    if (pt) state.previewPage = detectPage(pt);
  } else if (opts.previewLive) {
    state.previewSource = "live";
  }

  renderSitesSidebar();
  renderChatHeader();
  renderPresetsDrawer();
  renderChatStream(opts.scrollToBottom !== false);
  renderComposer();
  updatePreview();
}

/* ==================== ЛЕВАЯ ПАНЕЛЬ: САЙТЫ ==================== */
function renderSitesSidebar() {
  const el = document.getElementById("siteList");
  el.innerHTML = state.sites
    .map((s) => {
      const active = s.id === state.activeSiteId ? "active" : "";
      const badges = [];
      if (s.pending_review > 0) badges.push(`<span class="mini-badge purple">На проверке: ${s.pending_review}</span>`);
      if (s.accepted_count > 0) badges.push(`<span class="mini-badge green">Принято: ${s.accepted_count}</span>`);
      if (!badges.length) badges.push(`<span class="mini-badge">${(s.allowed_files || []).length} файлов</span>`);
      return `
        <div class="site-item ${active}" data-site-id="${s.id}">
          <div class="site-icon">${s.is_primary ? "🏛" : "🌐"}</div>
          <div class="site-item-body">
            <div class="site-item-name">${esc(s.name)}</div>
            <div class="site-item-meta">${esc(s.domain)}</div>
            <div class="site-badges">${badges.join("")}</div>
          </div>
        </div>
      `;
    })
    .join("");

  el.querySelectorAll(".site-item").forEach((item) => {
    item.addEventListener("click", () => {
      const sid = Number(item.dataset.siteId);
      if (sid !== state.activeSiteId) loadState(sid);
    });
  });
}

function renderChatHeader() {
  const s = state.activeSite;
  if (!s) return;
  document.getElementById("hdrSiteName").textContent = s.name;
  document.getElementById("hdrSiteDomain").textContent = `${s.domain} · файлы: ${(s.allowed_files || []).join(", ")}`;

  const presets = state.tasks.filter((t) => (t.source_message_id || "").startsWith("T"));
  const btnPresets = document.getElementById("btnTogglePresets");
  if (presets.length > 0) {
    btnPresets.classList.remove("hidden");
    const waiting = presets.filter((t) => !t.in_chat).length;
    btnPresets.textContent = waiting > 0 ? `📥 Кейсы T1–T8 (${waiting})` : `📥 Кейсы T1–T8`;
  } else {
    btnPresets.classList.add("hidden");
  }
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
      <button class="preset-btn ${t.in_chat ? "in-chat" : ""}" data-preset-id="${t.id}">
        <div class="preset-top">
          <span class="preset-id">${esc(t.source_message_id)}</span>
          <span class="preset-tag">${t.in_chat ? STATUS_LABELS[t.status] || t.status : esc(t.clarity)}</span>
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
  if (!t) return;
  if (!t.in_chat) {
    await api(`/api/tasks/${taskId}/clarify`, {
      method: "POST",
      body: JSON.stringify({ mode: currentMode(), api_config: state.apiConfig }),
    });
    showToast(`Сообщение ${t.source_message_id} добавлено в чат сайта и разобрано ИИ.`);
  }
  await loadState(state.activeSiteId, { focusTaskId: taskId });
  const el = document.getElementById(`thread-${taskId}`);
  if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
}

/* ==================== ЕДИНЫЙ ЧАТ ВЫБРАННОГО САЙТА ==================== */
function renderChatStream(scrollBottom = true) {
  const stream = document.getElementById("chatStream");
  const s = state.activeSite;
  const inChatTasks = state.tasks.filter((t) => t.in_chat);
  const presets = state.tasks.filter((t) => (t.source_message_id || "").startsWith("T"));

  if (!inChatTasks.length) {
    const starterChips = presets.length
      ? `
        <div style="font-size:12px;font-weight:700;color:#475569;margin-top:10px;">Или кликните на любое учебное сообщение заказчика (T1–T8):</div>
        <div class="starter-grid">
          ${presets
            .map(
              (t) => `
              <button class="preset-btn" data-starter-id="${t.id}">
                <div class="preset-top">
                  <span class="preset-id">${esc(t.source_message_id)}</span>
                  <span class="preset-tag">${esc(t.clarity)}</span>
                </div>
                <div class="preset-txt">${esc(t.source_message)}</div>
              </button>`
            )
            .join("")}
        </div>`
      : `<div style="margin-top:10px;display:flex;gap:6px;flex-wrap:wrap;">
           <button class="quick-chip" data-quick-msg="Замените текст кнопки «Оставить заявку» на «Записаться на консультацию»">💡 «Замените текст кнопки на «Записаться на консультацию»»</button>
           <button class="quick-chip" data-quick-msg="Сделайте кнопку заметнее">💡 «Сделайте кнопку заметнее» (мутный запрос)</button>
         </div>`;

    stream.innerHTML = `
      <div class="msg-row">
        <div class="avatar avatar-ai">AI</div>
        <div class="bubble-ai">
          <div class="ai-card">
            <div class="ai-card-title" style="margin-bottom:5px;">Чат проекта «${esc(s ? s.name : "")}»</div>
            <p class="plan-text">Напишите внизу, что нужно поменять на этом сайте. Я сначала составлю понятный план (или задам уточняющие вопросы), покажу Diff и предпросмотр справа — и применю правку на сайт только после вашего «Принять».</p>
            ${starterChips}
          </div>
        </div>
      </div>
    `;

    stream.querySelectorAll("[data-starter-id]").forEach((b) => {
      b.addEventListener("click", () => openPresetInChat(Number(b.dataset.starterId)));
    });
    stream.querySelectorAll("[data-quick-msg]").forEach((b) => {
      b.addEventListener("click", () => {
        document.getElementById("chatInput").value = b.dataset.quickMsg;
        handleSend();
      });
    });
    return;
  }

  stream.innerHTML = inChatTasks.map((t) => renderTaskThread(t)).join("");
  bindStreamEvents();

  if (scrollBottom) {
    stream.scrollTop = stream.scrollHeight;
  }
}

function renderTaskThread(t) {
  const gate = t.gate || { can_handover: false, reasons: [] };
  const unresolved = t.unresolved_critical_questions || [];
  const attempts = t.attempts || [];
  const hasDraft = Boolean(t.title || t.change || t.out_of_scope_warning || unresolved.length);
  const parts = [];

  // 1. Сообщение заказчика
  parts.push(`
    <div class="msg-row user">
      <div class="bubble-user">
        <div class="bubble-label">
          <span>${esc(t.source_message_id)} · Заказчик · ${esc(t.created_at)}</span>
          <span class="status-pill st-${esc(t.status)}">${esc(STATUS_LABELS[t.status] || t.status)}</span>
        </div>
        <div>«${esc(t.source_message)}»</div>
      </div>
    </div>
  `);

  // 2. Карточка / Уточнения
  if (!hasDraft) {
    parts.push(`
      <div class="msg-row">
        <div class="avatar avatar-ai">AI</div>
        <div class="bubble-ai">
          <div class="ai-card">
            <div class="ai-card-title">Разобрать это сообщение?</div>
            <div style="margin-top:8px;display:flex;gap:8px;flex-wrap:wrap;">
              <button class="btn btn-primary btn-sm btn-clarify" data-tid="${t.id}">✨ Разобрать с ИИ</button>
              <button class="btn btn-ghost btn-sm btn-edit-plan" data-tid="${t.id}">✏️ Заполнить вручную</button>
            </div>
          </div>
        </div>
      </div>
    `);
  } else {
    if (t.out_of_scope_warning) {
      parts.push(`
        <div class="msg-row">
          <div class="avatar avatar-ai">AI</div>
          <div class="bubble-ai">
            <div class="ai-card danger">
              <div class="ai-card-title" style="color:#991b1b;">⛔ Запрос выходит за рамки песочницы</div>
              <p class="plan-text" style="color:#991b1b;">${esc(t.out_of_scope_warning)}</p>
              ${
                t.status !== "declined"
                  ? `<button class="btn btn-danger btn-sm btn-decline" data-tid="${t.id}">Отклонить задачу (вне рамок)</button>`
                  : `<span class="status-pill st-declined">Задача отклонена человеком</span>`
              }
            </div>
          </div>
        </div>
      `);
    }

    if (unresolved.length > 0 && t.status !== "declined") {
      parts.push(`
        <div class="msg-row">
          <div class="avatar avatar-ai">AI</div>
          <div class="bubble-ai">
            <div class="ai-card warn">
              <div class="ai-card-title" style="color:#92400e;">✋ Нужны уточнения перед правкой</div>
              <p class="plan-text" style="color:#78350f;margin-bottom:6px;">Агент не имеет права додумывать за заказчика. Ответьте в чате ниже (или закройте вопросы):</p>
              <div class="q-list">
                ${unresolved
                  .map(
                    (q, i) => `
                    <div class="q-item">
                      <span>❓ ${esc(q)}</span>
                      <button class="btn btn-ghost btn-sm btn-resolve-q" data-tid="${t.id}" data-qidx="${i}">✓ Закрыть</button>
                    </div>`
                  )
                  .join("")}
              </div>
              <button class="btn btn-ghost btn-sm btn-focus-reply" data-tid="${t.id}">💬 Ответить на эти вопросы в чате</button>
            </div>
          </div>
        </div>
      `);
    }

    const filesChips = (t.files || []).length
      ? (t.files || []).map((f) => `<span class="chip">${esc(f)}</span>`).join("")
      : `<span class="chip">файлы не выбраны</span>`;
    const checksList = (t.acceptance_checks || []).length
      ? `<ul class="checks-compact">${(t.acceptance_checks || []).map((c) => `<li>${esc(c)}</li>`).join("")}</ul>`
      : `<div class="muted" style="font-size:12px;">Критерии приёмки не указаны</div>`;

    const drawerHtml = state.editingTaskId === t.id ? renderEditDrawer(t) : "";

    parts.push(`
      <div class="msg-row">
        <div class="avatar avatar-ai">AI</div>
        <div class="bubble-ai">
          <div class="ai-card">
            <div class="ai-card-head">
              <span class="ai-card-title">📋 План правки (${esc(t.source_message_id)})</span>
              <button class="btn btn-ghost btn-sm btn-edit-plan" data-tid="${t.id}">${state.editingTaskId === t.id ? "Свернуть" : "✏️ Редактировать"}</button>
            </div>
            <div class="plan-meta">
              ${t.page ? `<span class="chip">📄 ${esc(t.page)}</span>` : ""}
              ${filesChips}
            </div>
            <p class="plan-text">${esc(t.change || "Описание правки пока не заполнено.")}</p>
            ${t.expected_result ? `<p class="muted" style="margin:0 0 6px;font-size:12.5px;"><b>Результат:</b> ${esc(t.expected_result)}</p>` : ""}
            <div style="font-size:12px;font-weight:700;color:#475569;margin-top:4px;">Критерии приёмки:</div>
            ${checksList}
            ${drawerHtml}

            ${
              t.status !== "declined" && t.status !== "accepted" && t.status !== "rolled_back"
                ? `
                  <div class="action-bar">
                    <label class="confirm-check">
                      <input type="checkbox" class="chk-confirm" data-tid="${t.id}" ${t.human_confirmed ? "checked" : ""}>
                      <span>Подтверждаю задачу</span>
                    </label>
                    ${
                      currentMode() === "manual"
                        ? `<button class="btn btn-primary btn-sm btn-manual" data-tid="${t.id}" ${gate.can_handover ? "" : "disabled"}>✋ Получить промпт</button>`
                        : `<button class="btn btn-primary btn-sm btn-run-agent" data-tid="${t.id}" ${gate.can_handover ? "" : "disabled"}>▶ Запустить агента</button>`
                    }
                  </div>
                  ${!gate.can_handover ? `<div class="muted" style="font-size:12px;color:#b91c1c;margin-top:6px;">🔒 ${esc(gate.reasons[0])}</div>` : ""}
                `
                : ""
            }
          </div>
        </div>
      </div>
    `);
  }

  // 3. Попытки агента
  attempts.forEach((att, idx) => {
    const isLatest = idx === attempts.length - 1;
    const diffBlocks = (att.diff_files || [])
      .map(
        (df) => `
        <div class="diff-box" style="margin-top:8px;">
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

    const badges = (att.auto_checks || [])
      .map((c) => {
        const cls = c.status === "pass" ? "ab-pass" : c.status === "warn" ? "ab-warn" : "ab-fail";
        const ico = c.status === "pass" ? "✓" : c.status === "warn" ? "!" : "✕";
        return `<span class="ab ${cls}" title="${esc(c.detail)}">${ico} ${esc(c.title)}</span>`;
      })
      .join("");

    const revHtml = (att.reviewer_notes || [])
      .map((n) => {
        const cls = n.severity === "error" ? "rev-error" : n.severity === "warn" ? "rev-warn" : "rev-ok";
        return `<div class="reviewer-banner ${cls}">🔍 <b>Проверяющий:</b> ${esc(n.text)}</div>`;
      })
      .join("");

    const scopeKey = `${t.id}:${att.number}`;
    const needsScopeAck = (att.out_of_scope_files || []).length > 0;
    const acked = !!state.scopeAckByAttempt[scopeKey];

    parts.push(`
      <div class="msg-row">
        <div class="avatar avatar-ai">AI</div>
        <div class="bubble-ai">
          <div class="ai-card">
            <div class="ai-card-head">
              <span class="ai-card-title">${esc(t.source_message_id)} · Попытка #${att.number} (${esc(att.model_name)})</span>
              <button class="btn btn-ghost btn-sm btn-preview-att" data-tid="${t.id}" data-att="${att.number}">👁 Превью справа</button>
            </div>
            <p class="plan-text" style="margin-bottom:4px;">${esc(att.summary)}</p>
            ${diffBlocks || '<div class="muted">Изменений в коде не обнаружено.</div>'}
            <div class="auto-badges">${badges}</div>
            ${revHtml}
            ${
              att.decision === "pending" && isLatest
                ? `
                  ${
                    needsScopeAck
                      ? `<label class="confirm-check" style="margin-top:8px;color:#b91c1c;">
                          <input type="checkbox" class="chk-scope-ack" data-key="${esc(scopeKey)}" ${acked ? "checked" : ""}>
                          Подтверждаю файл вне списка задачи (${esc(att.out_of_scope_files.join(", "))})
                        </label>`
                      : ""
                  }
                  <div class="action-bar">
                    <button class="btn btn-success btn-sm btn-accept" data-tid="${t.id}" data-att="${att.number}" ${needsScopeAck && !acked ? "disabled" : ""}>
                      ✓ Принять на сайт
                    </button>
                    <button class="btn btn-ghost btn-sm btn-focus-reply" data-tid="${t.id}">
                      ↺ Написать замечание в чат
                    </button>
                  </div>
                `
                : ""
            }
          </div>
        </div>
      </div>
    `);

    if (att.decision === "rejected") {
      parts.push(`
        <div class="msg-row user">
          <div class="bubble-user" style="background:#fff7ed;border:1px solid #fed7aa;">
            <div class="bubble-label" style="color:#c2410c;"><span>Отклонено (${esc(t.source_message_id)}) · ${esc(att.decided_at)}</span></div>
            <div>«${esc(att.comment)}»</div>
          </div>
        </div>
      `);
    }
  });

  // 4. Итог принятия / отката
  if (t.status === "accepted") {
    parts.push(`
      <div class="msg-row">
        <div class="avatar avatar-sys">✓</div>
        <div class="bubble-ai">
          <div class="ai-card success">
            <div class="ai-card-head" style="margin-bottom:4px;">
              <span class="ai-card-title" style="color:#166534;">Правка ${esc(t.source_message_id)} применена на сайт!</span>
              <code>git ${esc(t.accepted_commit_hash)}</code>
            </div>
            <button class="btn btn-danger btn-sm btn-rollback" data-tid="${t.id}">↶ Откатить правку</button>
          </div>
        </div>
      </div>
    `);
  } else if (t.status === "rolled_back") {
    parts.push(`
      <div class="msg-row">
        <div class="avatar avatar-sys" style="background:#e2e8f0;color:#475569;">↶</div>
        <div class="bubble-ai">
          <div class="ai-card">
            <div class="ai-card-title">Правка ${esc(t.source_message_id)} откачена (git revert)</div>
            <p class="muted" style="margin:4px 0 0;">Рабочий сайт справа возвращён в состояние до этой правки.</p>
          </div>
        </div>
      </div>
    `);
  }

  return `<div class="task-thread" id="thread-${t.id}">${parts.join("")}</div>`;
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
    <div class="edit-drawer" data-drawer-tid="${t.id}">
      <label class="field"><span>Название *</span><input class="ed-title" type="text" value="${esc(t.title)}"></label>
      <label class="field"><span>Страница *</span><input class="ed-page" type="text" value="${esc(t.page)}"></label>
      <div class="field"><span>Файлы сайта</span><div class="file-pills">${pills}</div></div>
      <label class="field"><span>Что изменить *</span><textarea class="ed-change" rows="2">${esc(t.change)}</textarea></label>
      <label class="field"><span>Ожидаемый результат *</span><textarea class="ed-expected" rows="2">${esc(t.expected_result)}</textarea></label>
      <label class="field"><span>Критерии приёмки (по одному в строке) *</span><textarea class="ed-checks" rows="3">${esc((t.acceptance_checks || []).join("\n"))}</textarea></label>
      <div><button class="btn btn-primary btn-sm btn-save-drawer" data-tid="${t.id}">💾 Сохранить карточку</button></div>
    </div>
  `;
}

function bindStreamEvents() {
  document.querySelectorAll(".btn-clarify").forEach((b) => {
    b.addEventListener("click", async () => {
      const tid = Number(b.dataset.tid);
      b.disabled = true;
      await api(`/api/tasks/${tid}/clarify`, {
        method: "POST",
        body: JSON.stringify({ mode: currentMode(), api_config: state.apiConfig }),
      });
      await loadState(state.activeSiteId, { focusTaskId: tid });
    });
  });

  document.querySelectorAll(".btn-edit-plan").forEach((b) => {
    b.addEventListener("click", () => {
      const tid = Number(b.dataset.tid);
      state.editingTaskId = state.editingTaskId === tid ? null : tid;
      renderChatStream(false);
    });
  });

  document.querySelectorAll(".file-pill").forEach((pill) => {
    pill.addEventListener("click", (e) => {
      e.preventDefault();
      const cb = pill.querySelector("input");
      cb.checked = !cb.checked;
      pill.classList.toggle("selected", cb.checked);
      pill.lastChild.textContent = (cb.checked ? "✓ " : "") + cb.value;
    });
  });

  document.querySelectorAll(".btn-save-drawer").forEach((b) => {
    b.addEventListener("click", async () => {
      const tid = Number(b.dataset.tid);
      const wrap = document.querySelector(`[data-drawer-tid="${tid}"]`);
      const files = Array.from(wrap.querySelectorAll(".ed-file:checked")).map((c) => c.value);
      const checks = wrap.querySelector(".ed-checks").value.split("\n").map((s) => s.trim()).filter(Boolean);
      await api(`/api/tasks/${tid}`, {
        method: "PUT",
        body: JSON.stringify({
          title: wrap.querySelector(".ed-title").value,
          page: wrap.querySelector(".ed-page").value,
          files,
          change: wrap.querySelector(".ed-change").value,
          expected_result: wrap.querySelector(".ed-expected").value,
          acceptance_checks: checks,
        }),
      });
      state.editingTaskId = null;
      showToast("Карточка обновлена.");
      await loadState(state.activeSiteId, { scrollToBottom: false });
    });
  });

  document.querySelectorAll(".btn-resolve-q").forEach((b) => {
    b.addEventListener("click", async () => {
      const tid = Number(b.dataset.tid);
      const qidx = Number(b.dataset.qidx);
      const t = state.tasks.find((x) => x.id === tid);
      const qList = [...(t.unresolved_critical_questions || [])];
      qList.splice(qidx, 1);
      await api(`/api/tasks/${tid}`, {
        method: "PUT",
        body: JSON.stringify({ unresolved_critical_questions: qList }),
      });
      showToast("Вопрос закрыт.");
      await loadState(state.activeSiteId, { scrollToBottom: false });
    });
  });

  document.querySelectorAll(".btn-decline").forEach((b) => {
    b.addEventListener("click", async () => {
      const tid = Number(b.dataset.tid);
      await api(`/api/tasks/${tid}`, {
        method: "PUT",
        body: JSON.stringify({ status: "declined", human_confirmed: false }),
      });
      if (state.replyTargetTaskId === tid) state.replyTargetTaskId = null;
      showToast("Задача отклонена как выходящая за рамки.");
      await loadState(state.activeSiteId, { scrollToBottom: false });
    });
  });

  document.querySelectorAll(".chk-confirm").forEach((cb) => {
    cb.addEventListener("change", async () => {
      const tid = Number(cb.dataset.tid);
      await api(`/api/tasks/${tid}`, {
        method: "PUT",
        body: JSON.stringify({ human_confirmed: cb.checked }),
      });
      await loadState(state.activeSiteId, { scrollToBottom: false });
    });
  });

  document.querySelectorAll(".btn-run-agent").forEach((b) => {
    b.addEventListener("click", async () => {
      const tid = Number(b.dataset.tid);
      b.disabled = true;
      b.textContent = "⏳ Работаю...";
      try {
        const res = await api(`/api/tasks/${tid}/run-agent`, {
          method: "POST",
          body: JSON.stringify({
            mode: currentMode(),
            simulate_error: state.simulateError,
            api_config: state.apiConfig,
          }),
        });
        const lastAtt = (res.attempts || []).slice(-1)[0];
        showToast("Готова правка! Смотрите Diff в чате и превью справа.");
        await loadState(state.activeSiteId, {
          focusTaskId: tid,
          previewTaskId: tid,
          previewAttemptNum: lastAtt ? lastAtt.number : 1,
        });
      } catch (err) {
        alert(err.message);
        b.disabled = false;
      }
    });
  });

  document.querySelectorAll(".btn-manual").forEach((b) => {
    b.addEventListener("click", async () => {
      const tid = Number(b.dataset.tid);
      state.manualTaskId = tid;
      try {
        const data = await api(`/api/tasks/${tid}/manual-prompt`, { method: "POST", body: "{}" });
        document.getElementById("manualPromptText").value = data.prompt;
        document.getElementById("manualResponseText").value = "";
        document.getElementById("manualModal").classList.remove("hidden");
      } catch (err) {
        alert(err.message);
      }
    });
  });

  document.querySelectorAll(".btn-preview-att").forEach((b) => {
    b.addEventListener("click", () => {
      const tid = Number(b.dataset.tid);
      const att = Number(b.dataset.att);
      const t = state.tasks.find((x) => x.id === tid);
      state.previewTaskId = tid;
      state.previewAttemptNum = att;
      state.previewSource = "staging";
      if (t) state.previewPage = detectPage(t);
      updatePreview();
      showToast(`Справа открыт черновик Попытки #${att}`);
    });
  });

  document.querySelectorAll(".chk-scope-ack").forEach((cb) => {
    cb.addEventListener("change", () => {
      state.scopeAckByAttempt[cb.dataset.key] = cb.checked;
      renderChatStream(false);
    });
  });

  document.querySelectorAll(".btn-accept").forEach((b) => {
    b.addEventListener("click", async () => {
      const tid = Number(b.dataset.tid);
      const att = Number(b.dataset.att);
      b.disabled = true;
      await api(`/api/tasks/${tid}/attempts/${att}/accept`, { method: "POST", body: "{}" });
      if (state.replyTargetTaskId === tid) state.replyTargetTaskId = null;
      showToast("Правка применена на рабочий сайт!");
      await loadState(state.activeSiteId, { previewLive: true });
    });
  });

  document.querySelectorAll(".btn-focus-reply").forEach((b) => {
    b.addEventListener("click", () => {
      state.replyTargetTaskId = Number(b.dataset.tid);
      renderComposer();
      document.getElementById("chatInput").focus();
    });
  });

  document.querySelectorAll(".btn-rollback").forEach((b) => {
    b.addEventListener("click", async () => {
      const tid = Number(b.dataset.tid);
      await api(`/api/tasks/${tid}/rollback`, { method: "POST", body: "{}" });
      showToast("Правка откачена! Сайт возвращён в прежнее состояние.");
      await loadState(state.activeSiteId, { previewLive: true, scrollToBottom: false });
    });
  });
}

/* ==================== УМНЫЙ КОМПОЗЕР ==================== */
function getComposerMode() {
  const t = state.tasks.find((x) => x.id === state.replyTargetTaskId && x.in_chat);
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
    ctx.innerHTML = `<span class="ctx-pill warn">💬 Ответ на вопросы по ${esc(t.source_message_id)} <button class="ctx-clear" id="btnClearCtx" title="Написать новый запрос вместо ответа">✕</button></span>`;
    inp.placeholder = `Напишите ответ заказчика для ${t.source_message_id}...`;
    tip.textContent = "Enter — закрыть вопросы и обновить план";
    if (t.source_message_id === "T2") {
      hints.innerHTML = `<button class="quick-chip" data-fill="На странице занятия (lesson.html) сделайте кнопку «Записаться» ярко-синей и контрастной">💡 Подставить ответ для T2</button>`;
    } else if (t.source_message_id === "T3") {
      hints.innerHTML = `<button class="quick-chip" data-fill="Оставьте Учебный код, Занятие, необязательный Комментарий и галочку правил; при ошибке пишите, какое поле пустое">💡 Подставить ответ для T3</button>`;
    } else {
      hints.innerHTML = "";
    }
  } else if (mode.type === "reject_comment") {
    const t = mode.task;
    ctx.innerHTML = `<span class="ctx-pill">↺ Замечание агенту по ${esc(t.source_message_id)} <button class="ctx-clear" id="btnClearCtx" title="Написать новый запрос">✕</button></span>`;
    inp.placeholder = `Напишите, что исправить в ${t.source_message_id} (отклонит попытку и запустит новую)...`;
    tip.textContent = "Enter — отправить на доработку";
    hints.innerHTML = `<button class="quick-chip" data-fill="Верните прежнюю ссылку, измените только текст кнопки">💡 «Верните прежнюю ссылку, измените только текст»</button>`;
  } else {
    ctx.innerHTML = "";
    hints.innerHTML = "";
    const sName = state.activeSite ? state.activeSite.name : "сайта";
    inp.placeholder = `Напишите, что изменить на сайте «${sName}»...`;
    tip.textContent = "Enter — отправить новый запрос в чат этого сайта";
  }

  const clearBtn = document.getElementById("btnClearCtx");
  if (clearBtn) {
    clearBtn.addEventListener("click", () => {
      state.replyTargetTaskId = null;
      renderComposer();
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
      state.replyTargetTaskId = null;
      showToast("Ответ заказчика учтён! Подтвердите задачу и запускайте агента.");
      await loadState(state.activeSiteId);
    } else if (mode.type === "reject_comment") {
      const t = mode.task;
      const last = t.attempts[t.attempts.length - 1];
      const rerun = currentMode() !== "manual";
      const res = await api(`/api/tasks/${t.id}/attempts/${last.number}/reject`, {
        method: "POST",
        body: JSON.stringify({
          comment: text,
          rerun,
          mode: currentMode(),
          api_config: state.apiConfig,
        }),
      });
      const newAtt = (res.attempts || []).slice(-1)[0];
      showToast(rerun ? "Агент учёл замечание и подготовил новую попытку!" : "Замечание сохранено.");
      await loadState(state.activeSiteId, {
        focusTaskId: t.id,
        previewTaskId: t.id,
        previewAttemptNum: newAtt ? newAtt.number : last.number,
      });
    } else {
      const created = await api("/api/tasks", {
        method: "POST",
        body: JSON.stringify({ source_message: text, site_id: state.activeSiteId }),
      });
      await api(`/api/tasks/${created.id}/clarify`, {
        method: "POST",
        body: JSON.stringify({ mode: currentMode(), api_config: state.apiConfig }),
      });
      showToast("Запрос добавлен в чат сайта и разобран ИИ.");
      await loadState(state.activeSiteId, { focusTaskId: created.id });
    }
  } catch (err) {
    alert(err.message);
  }
}

/* ==================== ПРЕДПРОСМОТР СПРАВА ==================== */
function updatePreview() {
  const s = state.activeSite;
  if (!s) return;
  const slug = s.slug;

  const pageSel = document.getElementById("previewPageSelect");
  const pages = getSiteHtmlPages(state.allowedFiles);
  pageSel.innerHTML = pages.map((p) => `<option value="${esc(p.value)}">${esc(p.label)}</option>`).join("");
  if (!pages.some((p) => p.value === state.previewPage)) {
    state.previewPage = pages[0].value;
  }
  pageSel.value = state.previewPage;

  const hasStaging = Boolean(state.previewTaskId && state.previewAttemptNum);
  const srcMode = state.previewSource === "staging" && hasStaging ? "staging" : "live";

  document.getElementById("btnSrcStaging").classList.toggle("active", srcMode === "staging");
  document.getElementById("btnSrcLive").classList.toggle("active", srcMode === "live");
  document.getElementById("btnSrcStaging").disabled = !hasStaging;
  document.getElementById("btnWidthDesk").classList.toggle("active", state.previewWidth === "desktop");
  document.getElementById("btnWidthMob").classList.toggle("active", state.previewWidth === "mobile");

  const baseUrl =
    srcMode === "staging"
      ? `/site/s/${slug}/staging/${state.previewTaskId}/${state.previewAttemptNum}/${state.previewPage}`
      : `/site/s/${slug}/live/${state.previewPage}`;

  const bust = (baseUrl.includes("?") ? "&" : "?") + "_t=" + Date.now();
  const frame = document.getElementById("previewFrame");
  frame.classList.toggle("mobile-375", state.previewWidth === "mobile");
  frame.src = baseUrl + bust;

  document.getElementById("previewUrlLabel").textContent =
    srcMode === "staging"
      ? `Черновик (Попытка #${state.previewAttemptNum}) · ${state.previewPage}`
      : `${s.name} · ${state.previewPage}`;
  document.getElementById("btnOpenLiveTab").href = `/site/s/${slug}/live/${state.previewPage}`;
}

/* ==================== ГЛОБАЛЬНЫЕ СОБЫТИЯ ==================== */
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
    try {
      const site = await api("/api/sites", {
        method: "POST",
        body: JSON.stringify({ name, domain }),
      });
      document.getElementById("addSiteModal").classList.add("hidden");
      showToast(`Сайт «${site.name}» подключён в своей песочнице!`);
      await loadState(site.id);
    } catch (err) {
      alert(err.message);
    }
  });

  document.getElementById("btnTogglePresets").addEventListener("click", () => {
    state.presetsOpen = !state.presetsOpen;
    renderPresetsDrawer();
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

  document.getElementById("agentMode").addEventListener("change", () => renderChatStream(false));

  document.getElementById("btnSrcStaging").addEventListener("click", () => {
    state.previewSource = "staging";
    updatePreview();
  });
  document.getElementById("btnSrcLive").addEventListener("click", () => {
    state.previewSource = "live";
    updatePreview();
  });
  document.getElementById("btnWidthDesk").addEventListener("click", () => {
    state.previewWidth = "desktop";
    updatePreview();
  });
  document.getElementById("btnWidthMob").addEventListener("click", () => {
    state.previewWidth = "mobile";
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
            badge.textContent = `✕ Скролл! (${sw}px > 375px)`;
          }
        } else {
          badge.className = "scroll-badge";
          badge.textContent = `ПК (${cw}px)`;
        }
      } catch (_) {
        badge.className = "scroll-badge";
        badge.textContent = "Превью готово";
      }
    }, 80);
  });

  // Журнал по всем задачам сайта
  document.getElementById("btnToggleAudit").addEventListener("click", () => {
    const s = state.activeSite;
    document.getElementById("auditSiteTitle").textContent = s ? `«${s.name}»` : "";
    const allLogs = [];
    state.tasks.forEach((t) => {
      (t.audit_log || []).forEach((l) => {
        allLogs.push({ ...l, code: t.source_message_id });
      });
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
      : `<div class="muted">Событий по этому сайту пока нет.</div>`;
    document.getElementById("auditModal").classList.remove("hidden");
  });

  // API modal + быстрые пресеты
  document.getElementById("presetGigaChat").addEventListener("click", () => {
    document.getElementById("apiBaseUrl").value = "https://gigachat.devices.sberbank.ru/api/v1";
    document.getElementById("apiModel").value = "GigaChat";
    document.getElementById("apiHint").innerHTML = "Вставьте <b>Authorization key</b> (ключ авторизации) из личного кабинета Sber Studio — OAuth-токен (GIGACHAT_API_PERS) подтянется сам!";
  });
  document.getElementById("presetOpenRouter").addEventListener("click", () => {
    document.getElementById("apiBaseUrl").value = "https://openrouter.ai/api/v1";
    document.getElementById("apiModel").value = "openrouter/free";
    document.getElementById("apiHint").textContent = "Вставьте ключ sk-or-v1-... с openrouter.ai/keys.";
  });
  document.getElementById("presetGemini").addEventListener("click", () => {
    document.getElementById("apiBaseUrl").value = "https://generativelanguage.googleapis.com/v1beta";
    document.getElementById("apiModel").value = "gemini-2.5-flash";
    document.getElementById("apiHint").textContent = "Вставьте ключ Google AI Studio (AIza...).";
  });

  document.getElementById("btnApiSettings").addEventListener("click", () => {
    document.getElementById("apiBaseUrl").value = state.apiConfig.LLM_BASE_URL;
    document.getElementById("apiModel").value = state.apiConfig.LLM_MODEL;
    document.getElementById("apiKey").value = state.apiConfig.LLM_API_KEY;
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
      renderChatStream(false);
    }
    document.getElementById("apiModal").classList.add("hidden");
    showToast("Настройки API сохранены и включён режим 🌐 LLM API!");
  });

  // Stats modal
  document.getElementById("btnOpenStats").addEventListener("click", async () => {
    await loadState(state.activeSiteId, { scrollToBottom: false });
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
      <div class="ai-card" style="margin-bottom:12px;">
        <div class="ai-card-title" style="margin-bottom:6px;">Git-история сайта «${esc(state.activeSite ? state.activeSite.name : "")}»</div>
        <ul style="margin:0;padding-left:18px;font-size:12.5px;">${gitHtml}</ul>
      </div>
      <div class="ai-card">
        <div class="ai-card-head">
          <span class="ai-card-title">Отчёт для заказчика</span>
          <button class="btn btn-primary btn-sm" id="btnCopyRep">📋 Скопировать</button>
        </div>
        <textarea id="repText" rows="8" style="width:100%;border:1px solid #d1d5db;border-radius:8px;padding:8px;font-family:inherit;font-size:12.5px;" readonly>${esc(rep.markdown)}</textarea>
      </div>
    `;
    document.getElementById("btnCopyRep").addEventListener("click", () => {
      navigator.clipboard.writeText(document.getElementById("repText").value);
      showToast("Отчёт скопирован.");
    });
    document.getElementById("statsModal").classList.remove("hidden");
  });

  // Manual modal
  document.getElementById("btnCopyPrompt").addEventListener("click", () => {
    navigator.clipboard.writeText(document.getElementById("manualPromptText").value);
    showToast("Промпт скопирован!");
  });
  document.getElementById("btnSubmitManual").addEventListener("click", async () => {
    const raw = document.getElementById("manualResponseText").value.trim();
    if (!raw || !state.manualTaskId) return alert("Вставьте JSON-ответ модели.");
    try {
      const res = await api(`/api/tasks/${state.manualTaskId}/manual-submit`, {
        method: "POST",
        body: JSON.stringify({ raw_response: raw }),
      });
      const lastAtt = (res.attempts || []).slice(-1)[0];
      document.getElementById("manualModal").classList.add("hidden");
      showToast("Ответ загружен как попытка агента!");
      await loadState(state.activeSiteId, {
        focusTaskId: state.manualTaskId,
        previewTaskId: state.manualTaskId,
        previewAttemptNum: lastAtt ? lastAtt.number : 1,
      });
    } catch (err) {
      alert(err.message);
    }
  });

  // Reset demo
  document.getElementById("btnResetDemo").addEventListener("click", async () => {
    if (!confirm("Сбросить сайты, Git и историю чатов в исходное демо-состояние?")) return;
    await api("/api/demo/reset", { method: "POST", body: "{}" });
    state.activeSiteId = null;
    state.replyTargetTaskId = null;
    state.previewSource = "live";
    state.previewTaskId = null;
    state.previewAttemptNum = null;
    showToast("Демо сброшено в начало.");
    await loadState();
  });

  document.querySelectorAll("[data-close]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.getElementById(btn.dataset.close).classList.add("hidden");
    });
  });
}

initEvents();
loadState();
