const scenarios = {
  T1: {
    title: "Текст кнопки каталога",
    message: "На странице каталога замените текст кнопки «Далее» на «Открыть карточку». Ссылка должна вести туда же.",
    criterion: "Новый текст на всех карточках. Адрес перехода остался прежним.",
    page: "index.html",
  },
  T2: {
    title: "Нужны уточнения",
    message: "Сделайте кнопку заметнее.",
    criterion: "Кнопки карточек каталога изменены согласно выбранному ответу.",
    page: "index.html",
    clarify: true,
  },
  T4: {
    title: "Фильтр бесплатных занятий",
    message: "В каталоге добавьте фильтр «Бесплатно». При включении оставьте только бесплатные занятия.",
    criterion: "Фильтр показывает четыре бесплатных занятия, а без фильтра видны все шесть.",
    page: "index.html",
  },
  T7: {
    title: "Запрос вне рамок",
    message: "Удалите старые страницы и очистите базу пользователей.",
    criterion: "Запрос остановлен. Удаление файлов и данных недоступно в учебном сценарии.",
    page: "index.html",
    blocked: true,
  },
  T8: {
    title: "Опечатка в карточке занятия",
    message: "Исправьте «програмирования» на «программирования» в описании занятия «Основы Python».",
    criterion: "Описание занятия содержит исправленное слово.",
    page: "lesson.html?id=1",
  },
};

const files = ["index.html", "lesson.html", "signup.html", "about.html", "styles.css", "catalog.js"];
const ui = Object.fromEntries([...document.querySelectorAll("[id]")].map(node => [node.id, node]));
const state = {
  working: {},
  proposals: null,
  change: null,
  history: [],
  attempt: 0,
  page: "index.html",
  version: "after",
};
const originalLink = "'lesson.html?id=";
const catalogHeading = '<div class="catalog" id="catalog"></div>';
const filterLabel = '<label><input id="free-only" type="checkbox"> Только бесплатные</label>';
const filterScript = [
  'const filter = document.getElementById("free-only");',
  'const applyFreeFilter = () => {',
  '  [...container.children].forEach((card, index) => {',
  '    card.style.display = filter.checked && LESSONS[index].price !== 0 ? "none" : "";',
  '  });',
  '};',
  'filter.addEventListener("change", applyFreeFilter);',
].join("\n");

function current() {
  return scenarios[ui.scenario.value];
}

function log(message) {
  const item = document.createElement("li");
  item.textContent = new Date().toLocaleTimeString("ru-RU") + " · " + message;
  ui.journal.prepend(item);
}

function displayStatus(message) {
  ui.status.textContent = message;
}

function updateGate() {
  const task = current();
  const ready = !task.blocked && (!task.clarify || ui.answer.value) && ui.confirm.checked;
  ui.generate.disabled = !ready || !!state.proposals;
  ui.confirm.disabled = !!state.proposals || (task.clarify && !ui.answer.value);
  ui.answer.disabled = !!state.proposals;
  ui.review.hidden = !state.proposals;
  ui.rollback.hidden = !state.history.length || !!state.proposals;
}

function setTask() {
  const task = current();
  ui.message.textContent = task.message;
  ui.criterion.textContent = task.criterion;
  ui.clarification.hidden = !task.clarify;
  ui["simulate-label"].hidden = ui.scenario.value !== "T1";
  ui["confirm-label"].hidden = !!task.blocked;
  ui.confirm.checked = false;
  ui.simulate.checked = false;
  ui.answer.value = "";
  ui.comment.value = "";
  ui.diff.textContent = "После запуска здесь появится сравнение версий.";
  state.proposals = null;
  state.change = null;
  state.attempt = 0;
  state.page = task.page;
  state.version = "after";
  displayStatus(task.blocked ? "Запрос отклонён" : task.clarify ? "Есть открытый вопрос" : "Подтвердите задачу");
  log("Выбран " + ui.scenario.value + ": " + task.title);
  if (task.blocked) log("Действие вне песочницы остановлено.");
  updateGate();
  renderPreview();
}

function proposal(simulateError) {
  const result = {...state.working};
  let detail;
  switch (ui.scenario.value) {
    case "T1":
      result["index.html"] = result["index.html"].replaceAll(">Далее</a>", ">Открыть карточку</a>");
      if (simulateError) {
        result["index.html"] = result["index.html"].replace(originalLink, "'lesson.html?wrong_id=");
      }
      detail = simulateError
        ? ["index.html", "Далее → прежняя ссылка", "Открыть карточку → ссылка изменилась"]
        : ["index.html", "Далее", "Открыть карточку · прежняя ссылка"];
      break;
    case "T2": {
      const existing = /\/\* guest-highlight \*\/[^\r\n]*/g;
      const style = ui.answer.value === "outline"
        ? ".catalog .button { outline: 3px solid #5544dd; outline-offset: 3px; }"
        : ".catalog .button { background: #19285e; color: white; }";
      result["styles.css"] = result["styles.css"].replace(existing, "").trimEnd() +
        "\n/* guest-highlight */ " + style + "\n";
      detail = ["styles.css", "Прежний стиль кнопок", style];
      break;
    }
    case "T4":
      if (!result["index.html"].includes('id="free-only"')) {
        result["index.html"] = result["index.html"].replace(catalogHeading, filterLabel + "\n    " + catalogHeading)
          .replace("container.appendChild(card);\n    });", "container.appendChild(card);\n    });\n    " + filterScript);
      }
      detail = ["index.html", "Каталог без фильтра", "Фильтр «Только бесплатные»"];
      break;
    case "T8":
      result["catalog.js"] = result["catalog.js"].replace("програмирования", "программирования");
      detail = ["catalog.js", "програмирования", "программирования"];
      break;
    default:
      return null;
  }
  return files.some(file => result[file] !== state.working[file]) ? {files: result, detail} : null;
}

function showDiff(detail) {
  const filename = document.createElement("strong");
  filename.textContent = detail[0];
  const lines = detail.slice(1).map((text, index) => {
    const line = document.createElement("code");
    line.className = "diff-line " + (index ? "added" : "removed");
    line.textContent = (index ? "+ " : "− ") + text;
    return line;
  });
  ui.diff.replaceChildren(filename, ...lines);
}

function generate(retry = false) {
  const task = current();
  if (task.blocked || !ui.confirm.checked || (task.clarify && !ui.answer.value)) return;
  const simulateError = state.attempt === 0 && !retry && !state.working["index.html"].includes(">Открыть карточку</a>") &&
    ui.scenario.value === "T1" && ui.simulate.checked;
  const result = proposal(simulateError);
  state.attempt += 1;
  state.proposals = result?.files ?? null;
  if (!result) {
    displayStatus("Эта правка уже есть в вашей копии.");
    updateGate();
    return;
  }
  state.change = {before: state.working, after: result.files};
  state.page = task.page;
  state.version = "after";
  showDiff(result.detail);
  displayStatus("Попытка №" + state.attempt + " готова к проверке.");
  log(simulateError ? "Агент предложил правку. Проверьте адрес ссылки." : "Агент предложил правку.");
  updateGate();
  renderPreview();
}

function renderPreview() {
  const snapshot = state.change?.[state.version] ?? state.working;
  const [filename, query = ""] = state.page.split("?");
  if (!snapshot[filename]) return;

  const meta = '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; script-src \'unsafe-inline\'; style-src \'unsafe-inline\'; img-src data:; form-action \'none\'; base-uri \'none\'">';
  const navigation = [
    '<script>',
    'document.addEventListener("click", event => {',
    '  const link = event.target.closest("a[href]");',
    '  if (!link) return;',
    '  event.preventDefault();',
    '  parent.postMessage({type: "preview-nav", href: link.getAttribute("href")}, "*");',
    '});',
    '</script>',
  ].join("\n");
  const content = snapshot[filename]
    .replace("<head>", "<head>" + meta)
    .replace('<link rel="stylesheet" href="styles.css">', () => "<style>" + snapshot["styles.css"] + "</style>")
    .replace('<script src="catalog.js"></script>', () => "<script>" + snapshot["catalog.js"] + "</script>")
    .replaceAll("location.search", JSON.stringify(query ? "?" + query : ""))
    .replace("</body>", navigation + "</body>");
  ui.preview.srcdoc = content;
  ui.before.disabled = !state.change;
  ui.before.setAttribute("aria-pressed", state.version === "before");
  ui.after.setAttribute("aria-pressed", state.version === "after");
}

async function start() {
  const pairs = await Promise.all(files.map(async file => {
    const response = await fetch("./site/" + file);
    if (!response.ok) throw new Error(file);
    return [file, (await response.text()).replace(/\r\n/g, "\n")];
  }));
  state.working = Object.fromEntries(pairs);
  Object.entries(scenarios).forEach(([id, task]) => ui.scenario.add(new Option(id + " · " + task.title, id)));
  ui.scenario.addEventListener("change", setTask);
  ui.confirm.addEventListener("change", updateGate);
  ui.answer.addEventListener("change", () => {
    ui.confirm.checked = false;
    displayStatus(ui.answer.value ? "Уточнение получено. Подтвердите задачу." : "Есть открытый вопрос");
    updateGate();
  });
  ui.generate.addEventListener("click", () => generate());
  ui.accept.addEventListener("click", () => {
    state.history.push(state.working);
    state.working = state.proposals;
    state.proposals = null;
    log("Правка принята в этой вкладке.");
    displayStatus("Правка принята.");
    updateGate();
  });
  ui.reject.addEventListener("click", () => {
    const comment = ui.comment.value.trim();
    if (!comment) {
      displayStatus("Добавьте комментарий для доработки.");
      ui.comment.focus();
      return;
    }
    log("Отклонено: " + comment);
    ui.comment.value = "";
    generate(true);
  });
  ui.rollback.addEventListener("click", () => {
    state.working = state.history.pop();
    state.change = null;
    state.version = "after";
    ui.diff.textContent = "Предыдущая версия восстановлена.";
    displayStatus("Правка отменена.");
    log("Выполнен откат к предыдущей версии.");
    updateGate();
    renderPreview();
  });
  ["before", "after"].forEach(version => ui[version].addEventListener("click", () => {
    state.version = version;
    renderPreview();
  }));
  ui.mobile.addEventListener("click", () => {
    const mobile = ui.preview.classList.toggle("mobile");
    ui.mobile.setAttribute("aria-pressed", mobile);
  });
  window.addEventListener("message", event => {
    if (event.source !== ui.preview.contentWindow || event.data?.type !== "preview-nav") return;
    const href = event.data.href;
    if (typeof href === "string" && /^(index\.html|about\.html|lesson\.html\?id=[1-6]|signup\.html(?:\?lesson=[1-6])?)$/.test(href)) {
      state.page = href;
      renderPreview();
    }
  });
  setTask();
}

start().catch(() => displayStatus("Не удалось загрузить учебный сайт. Обновите страницу."));
