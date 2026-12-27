const titles = {
  home: ["לוח שליטה", "הפעלה נוחה של BiTV בלי טרמינל"],
  keys: ["מפתחות", "הזנה מקומית של כל המפתחות"],
  telegram: ["טלגרם", "התחברות לחשבון בלי טרמינל"],
  sources: ["קבוצות וערוצים", "בחירה מתוך החשבון המחובר"],
  tv: ["טלוויזיה", "התקנת BiTV על Google TV"],
  logs: ["לוגים", "פלט ההפעלה של השרת והאתר"],
};

const state = {
  status: null,
  sources: [],
  loginPhase: "phone",
};

function $(id) {
  return document.getElementById(id);
}

function showMessage(id, text, ok = true) {
  const el = $(id);
  el.textContent = text || "";
  el.className = `hint ${text ? (ok ? "ok" : "bad") : ""}`;
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(data.detail || "הפעולה נכשלה");
  }
  return data;
}

function setView(name) {
  document.querySelectorAll(".view").forEach((view) => view.classList.add("hidden"));
  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === name);
  });
  $(`view-${name}`).classList.remove("hidden");
  $("page-title").textContent = titles[name][0];
  $("page-subtitle").textContent = titles[name][1];
  if (name === "logs") refreshLogs();
  if (name === "tv") renderTv(state.status && state.status.tv);
}

function processLabel(info) {
  if (!info.running) return ["כבוי", "bad"];
  if (info.external) return ["רץ מבחוץ", "ok"];
  return ["רץ", "ok"];
}

function renderStatus(payload) {
  state.status = payload;
  const [apiText, apiClass] = processLabel(payload.processes.api);
  const [webText, webClass] = processLabel(payload.processes.web);
  $("api-state").textContent = apiText;
  $("api-state").className = apiClass;
  $("web-state").textContent = webText;
  $("web-state").className = webClass;

  const telegram = payload.telegram || {};
  $("tg-state").textContent = telegram.authorized ? "מחובר" : "לא מחובר";
  $("tg-state").className = telegram.authorized ? "ok" : "bad";
  $("tg-detail").textContent = telegram.user
    ? telegram.user.username || telegram.user.first_name || "חשבון מחובר"
    : telegram.held_by_api
      ? "הסשן בשימוש על ידי ה-API"
      : "סשן מקומי";

  const missing = payload.settings.missing || [];
  $("setup-state").textContent = missing.length ? "חסר" : "מוכן";
  $("setup-state").className = missing.length ? "bad" : "ok";
  $("setup-detail").textContent = missing.length ? missing.join(", ") : "אפשר להפעיל";

  if (payload.processes.api.external || payload.processes.web.external) {
    showMessage(
      "home-message",
      "יש תהליכים שכבר רצים. אפשר להשאיר אותם פעילים. טעינת קבוצות או התחברות מחדש תעצור את ה-API ואז אפשר להפעיל הכל שוב."
    );
  }

  renderTv(payload.tv);
  $("setup-btn").classList.toggle("hidden", Boolean(payload.tools.bundled));

  const tools = payload.tools;
  $("tools-list").innerHTML = [
    ["Python", tools.python.ok, tools.python.version || tools.python.path],
    ["Node.js", tools.node.ok, tools.node.path || "חסר"],
    ["npm", tools.npm.ok, tools.npm.path || "חסר"],
    ["סביבת API", tools.api_venv, tools.api_venv ? "מוכנה" : "תותקן בהפעלה הראשונה"],
    ["חבילות האתר", tools.web_deps, tools.web_deps ? "מותקנות" : "יותקנו בהפעלה הראשונה"],
  ]
    .map(
      ([label, ok, detail]) =>
        `<li><span>${label}</span><span class="${ok ? "ok" : "bad"}">${detail}</span></li>`
    )
    .join("");

  renderTelegram(telegram);
  fillKeys(payload.settings);
}

function fillKeys(settings) {
  const form = $("keys-form");
  form.GEMINI_MODEL.value = settings.public.GEMINI_MODEL || "";
  $("secret-hints").innerHTML = Object.entries(settings.secrets)
    .map(([key, info]) => `<div class="hint-row"><span>${key}</span><span class="${info.set ? "ok" : "bad"}">${info.set ? "שמור במחשב" : "לא הוגדר"}</span></div>`)
    .join("");
}

function renderTelegram(telegram) {
  const authorized = Boolean(telegram.authorized);
  if (authorized) state.loginPhase = "phone";
  $("telegram-status-text").textContent = authorized
    ? "החשבון מחובר במחשב הזה."
    : state.loginPhase === "code"
      ? "הקוד נשלח. הזן אותו כאן כדי להשלים את ההתחברות."
      : state.loginPhase === "password"
        ? "צריך גם את סיסמת האימות הדו-שלבי."
        : "צריך להתחבר עם מספר הטלפון של החשבון.";
  $("login-authorized").classList.toggle("hidden", !authorized);
  $("phone-form").classList.toggle("hidden", authorized || state.loginPhase !== "phone");
  $("code-form").classList.toggle("hidden", authorized || state.loginPhase !== "code");
  $("password-form").classList.toggle("hidden", authorized || state.loginPhase !== "password");
  if (authorized) {
    const user = telegram.user || {};
    $("telegram-user").textContent = user.username
      ? `@${user.username}`
      : user.first_name || "החשבון מחובר";
  }
}

async function refreshStatus() {
  const payload = await api("/api/status");
  renderStatus(payload);
}

async function refreshLogs() {
  const logs = await api("/api/logs");
  $("api-logs").textContent = (logs.api || []).join("\n") || "אין לוגים עדיין";
  $("web-logs").textContent = (logs.web || []).join("\n") || "אין לוגים עדיין";
}

async function withBusy(button, work) {
  const original = button.textContent;
  button.disabled = true;
  try {
    await work();
  } finally {
    button.disabled = false;
    button.textContent = original;
  }
}

document.querySelectorAll(".nav-btn").forEach((btn) => {
  btn.addEventListener("click", () => setView(btn.dataset.view));
});

$("refresh-btn").addEventListener("click", () => {
  refreshStatus().catch((err) => showMessage("home-message", err.message, false));
  if (!$("view-logs").classList.contains("hidden")) {
    refreshLogs().catch(() => {});
  }
});
$("open-web-btn").addEventListener("click", (event) =>
  withBusy(event.currentTarget, async () => {
    showMessage("top-message", "פותח את האתר...");
    await api("/api/open-web", { method: "POST" });
    showMessage("top-message", "האתר נפתח בדפדפן.");
  }).catch((err) => showMessage("top-message", err.message, false))
);

function formatSize(bytes) {
  if (!bytes) return "";
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function renderTv(tv) {
  if (!tv) return;
  $("tv-apk-path").textContent = tv.apk_exists ? tv.apk_path : "הקובץ עדיין לא נמצא";
  $("tv-apk-detail").textContent = tv.apk_exists
    ? `שם הקובץ לטלוויזיה: ${tv.apk_name}${tv.apk_size ? ` · ${formatSize(tv.apk_size)}` : ""}. זה הקובץ שצריך להתקין.`
    : "צריך קודם לבנות או להעתיק את קובץ ההתקנה של הטלוויזיה.";
  $("tv-download-url").textContent = tv.download_url || "";
  $("tv-api-url").textContent = tv.api_url || "";
}

document.querySelectorAll("[data-copy]").forEach((button) => {
  button.addEventListener("click", async () => {
    const value = $(button.dataset.copy).textContent.trim();
    try {
      await navigator.clipboard.writeText(value);
      showMessage("tv-message", "הכתובת הועתקה.");
    } catch {
      showMessage("tv-message", value);
    }
  });
});

$("reveal-apk-btn").addEventListener("click", async () => {
  try {
    await api("/api/tv/reveal", { method: "POST" });
    showMessage("tv-message", "תיקיית הקובץ נפתחה במחשב.");
  } catch (err) {
    showMessage("tv-message", err.message, false);
  }
});

$("start-all-btn").addEventListener("click", (event) =>
  withBusy(event.currentTarget, async () => {
    showMessage("home-message", "מפעיל...");
    await api("/api/processes/start", { method: "POST" });
    await refreshStatus();
    showMessage("home-message", "BiTV רץ. אפשר לפתוח את האתר.");
  }).catch((err) => showMessage("home-message", err.message, false))
);

$("stop-all-btn").addEventListener("click", (event) =>
  withBusy(event.currentTarget, async () => {
    await api("/api/processes/stop", { method: "POST" });
    await refreshStatus();
    showMessage("home-message", "התהליכים שהאפליקציה הפעילה נעצרו.");
  }).catch((err) => showMessage("home-message", err.message, false))
);

$("setup-btn").addEventListener("click", (event) =>
  withBusy(event.currentTarget, async () => {
    showMessage("home-message", "מתקין תלויות. זה יכול לקחת כמה דקות...");
    await api("/api/setup", { method: "POST" });
    await refreshStatus();
    showMessage("home-message", "התלויות מוכנות.");
  }).catch((err) => showMessage("home-message", err.message, false))
);

$("keys-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const values = {};
  [...form.elements].forEach((el) => {
    if (el.name) values[el.name] = el.value;
  });
  try {
    await api("/api/settings", { method: "POST", body: JSON.stringify({ values }) });
    form.TELEGRAM_API_HASH.value = "";
    form.TMDB_READ_TOKEN.value = "";
    form.GEMINI_API_KEY.value = "";
    form.OPENSUBTITLES_API_KEY.value = "";
    form.SUBDL_API_KEY.value = "";
    form.WYZIE_API_KEY.value = "";
    await refreshStatus();
    showMessage("keys-message", "המפתחות נשמרו במחשב.");
  } catch (err) {
    showMessage("keys-message", err.message, false);
  }
});

$("phone-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    const result = await api("/api/telegram/send-code", {
      method: "POST",
      body: JSON.stringify({ phone: $("phone-input").value }),
    });
    if (result.authorized) {
      state.loginPhase = "phone";
      await refreshStatus();
      showMessage("telegram-message", "כבר היית מחובר.");
      return;
    }
    state.loginPhase = "code";
    $("phone-form").classList.add("hidden");
    $("code-form").classList.remove("hidden");
    showMessage("telegram-message", "הקוד נשלח לטלגרם.");
  } catch (err) {
    showMessage("telegram-message", err.message, false);
  }
});

$("code-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    const result = await api("/api/telegram/code", {
      method: "POST",
      body: JSON.stringify({ code: $("code-input").value }),
    });
    if (result.needs_password) {
      state.loginPhase = "password";
      $("password-form").classList.remove("hidden");
      showMessage("telegram-message", "צריך גם את סיסמת האימות הדו-שלבי.");
      return;
    }
    state.loginPhase = "phone";
    await refreshStatus();
    showMessage("telegram-message", "ההתחברות הצליחה.");
  } catch (err) {
    showMessage("telegram-message", err.message, false);
  }
});

$("password-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    await api("/api/telegram/password", {
      method: "POST",
      body: JSON.stringify({ password: $("password-input").value }),
    });
    $("password-input").value = "";
    state.loginPhase = "phone";
    await refreshStatus();
    showMessage("telegram-message", "ההתחברות הצליחה.");
  } catch (err) {
    showMessage("telegram-message", err.message, false);
  }
});

$("logout-btn").addEventListener("click", async () => {
  try {
    await api("/api/telegram/logout", { method: "POST" });
    state.loginPhase = "phone";
    await refreshStatus();
    showMessage("telegram-message", "החשבון נותק מהמחשב הזה.");
  } catch (err) {
    showMessage("telegram-message", err.message, false);
  }
});

function renderSources() {
  const query = $("source-search").value.trim().toLowerCase();
  const items = state.sources.filter((item) => !query || (item.title || "").toLowerCase().includes(query));
  $("sources-list").innerHTML = items
    .map((item) => {
      const kind = item.kind === "channel" ? "ערוץ" : "קבוצה";
      return `<label class="source-item">
        <span>
          <strong>${item.title || item.enter_as}</strong>
          <div class="source-meta">${kind} · ${item.enter_as}${item.noforwards ? " · מוגן" : ""}</div>
        </span>
        <input type="checkbox" data-source="${item.enter_as}" ${item.selected ? "checked" : ""} />
      </label>`;
    })
    .join("");
}

$("load-sources-btn").addEventListener("click", (event) =>
  withBusy(event.currentTarget, async () => {
    showMessage("sources-message", "טוען קבוצות וערוצים...");
    const payload = await api("/api/telegram/sources");
    state.sources = payload.sources || [];
    renderSources();
    refreshMap();
    showMessage("sources-message", `נטענו ${payload.count} מקורות.`);
  }).catch((err) => showMessage("sources-message", err.message, false))
);

$("source-search").addEventListener("input", renderSources);

function selectedMapSources() {
  return [...document.querySelectorAll("#map-list input[type=checkbox]:checked")].map((input) => input.dataset.source);
}

function renderMap(payload) {
  const selected = new Set(payload.sources || []);
  const sources = state.sources.filter((item) => item.selected || selected.has(item.enter_as));
  $("map-list").innerHTML = sources
    .map((item) => {
      const checked = selected.has(item.enter_as) ? "checked" : "";
      return `<label class="source-item">
        <span><strong>${item.title || item.enter_as}</strong></span>
        <input type="checkbox" data-source="${item.enter_as}" ${checked} />
      </label>`;
    })
    .join("");
  $("map-interval").value = String(payload.interval_hours ?? 6);
  const lines = (payload.channels || []).map((item) => {
    const title = item.title || item.source_ref;
    return `${title}: ${item.status}, ${item.mapped_count || 0}/${item.file_count || 0}`;
  });
  showMessage("map-message", payload.running ? "המיפוי רץ..." : lines.join(" · "));
}

async function refreshMap() {
  try {
    renderMap(await api("/api/channel-map"));
    await loadMapFiles("all");
  } catch (err) {
    showMessage("map-message", err.message, false);
  }
}

async function loadMapFiles(status) {
  const query = encodeURIComponent($("map-file-search").value.trim());
  const payload = await api(`/api/channel-map/files?q=${query}&status=${status}&limit=40`);
  const counts = payload.counts || {};
  $("map-files").innerHTML = (payload.items || [])
    .map((item) => {
      const pending = !item.mapped_at;
      const result = pending
        ? "עדיין לא מופה"
        : item.belongs
          ? `${item.tmdb_title || item.parsed_title || ""} · ${item.season ? `ע${item.season}פ${item.episode}` : "סרט"} · ${item.quality || ""} · ${item.matcher === "gemini" ? "Gemini" : "פירוק שם"}`
          : "לא הותאם לכותרת";
      return `<div class="source-item"><span><strong>${item.file_name || "בלי שם קובץ"}</strong><div class="source-meta">${result}</div></span></div>`;
    })
    .join("");
  if ((payload.items || []).length) {
    showMessage("map-message", `מוצגים ${payload.items.length} מתוך ${payload.total}. ממופים ${counts.mapped_count || 0}, לא הותאמו ${counts.rejected_count || 0}, ממתינים ${counts.pending_count || 0}.`);
  }
}

$("map-files-all").addEventListener("click", () => loadMapFiles("all").catch((err) => showMessage("map-message", err.message, false)));
$("map-files-mapped").addEventListener("click", () => loadMapFiles("mapped").catch((err) => showMessage("map-message", err.message, false)));
$("map-files-rejected").addEventListener("click", () => loadMapFiles("rejected").catch((err) => showMessage("map-message", err.message, false)));
$("map-files-pending").addEventListener("click", () => loadMapFiles("pending").catch((err) => showMessage("map-message", err.message, false)));
$("map-file-search").addEventListener("change", () => loadMapFiles("all").catch((err) => showMessage("map-message", err.message, false)));

$("save-map-btn").addEventListener("click", async () => {
  try {
    const payload = await api("/api/channel-map", {
      method: "PUT",
      body: JSON.stringify({ sources: selectedMapSources(), interval_hours: Number($("map-interval").value) }),
    });
    renderMap(payload);
    showMessage("map-message", "הגדרות המיפוי נשמרו.");
  } catch (err) {
    showMessage("map-message", err.message, false);
  }
});

$("scan-map-btn").addEventListener("click", async () => {
  try {
    await api("/api/channel-map", {
      method: "PUT",
      body: JSON.stringify({ sources: selectedMapSources(), interval_hours: Number($("map-interval").value) }),
    });
    renderMap(await api("/api/channel-map/scan", { method: "POST", body: JSON.stringify({ full: false }) }));
  } catch (err) {
    showMessage("map-message", err.message, false);
  }
});

$("rescan-map-btn").addEventListener("click", async () => {
  try {
    renderMap(await api("/api/channel-map/scan", { method: "POST", body: JSON.stringify({ full: true }) }));
  } catch (err) {
    showMessage("map-message", err.message, false);
  }
});

$("save-sources-btn").addEventListener("click", async () => {
  const selected = [...document.querySelectorAll("#sources-list input[type=checkbox]:checked")].map(
    (input) => input.dataset.source
  );
  try {
    await api("/api/telegram/sources", { method: "POST", body: JSON.stringify({ sources: selected }) });
    await refreshStatus();
    showMessage("sources-message", `נשמרו ${selected.length} מקורות.`);
  } catch (err) {
    showMessage("sources-message", err.message, false);
  }
});

refreshStatus().catch((err) => showMessage("home-message", err.message, false));
setInterval(() => {
  refreshStatus().catch(() => {});
  if (!$("view-logs").classList.contains("hidden")) refreshLogs().catch(() => {});
}, 4000);
