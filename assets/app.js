const urlParams = new URLSearchParams(window.location.search);
const INITIAL_HAS_ROOM_PARAM = urlParams.has("room");

const APP = {
  roomId: urlParams.get("room") || "6578",
  activeTab: "dashboard",
  currentUser: null,
  authToken: localStorage.getItem("jeo_auth_token") || "",
  settings: {},
  aiStatus: {},
  dashboard: {},
  roomState: null,
  generatedQuiz: null,
  slidesDeck: [],
  templatesList: [],
  selectedTemplate: null,
  slidesTopic: "",
  slideIdx: 0,
  livePicked: {},
  solo: {
    active: false,
    format: "classic_test",
    topic: "",
    difficulty: "orta",
    questions: [],
    categories: [],
    idx: 0,
    score: 0,
    total: 0,
    answered: 0,
    mistakes: [],
    speedPoints: 0,
    timeLimit: 20,
    timeLeft: 20,
    timerId: null,
    questionAnswered: false,
  },
};

const TAB_TITLES = {
  dashboard: "Dashboard",
  live: "Jonli o‘yin arenasi",
  solo: "Mustaqil o‘yin",
  "ai-quiz": "AI Quiz Studio",
  slides: "AI Taqdimotlar Studiyasi",
  library: "Savollar va Taqdimotlar Kutubxonasi",
  results: "Natijalar va Statistika",
  settings: "Platforma Sozlamalari",
};

function $(id) {
  return document.getElementById(id);
}

function esc(str) {
  return String(str ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function _authHeaders(extra = {}) {
  const h = { ...extra };
  if (APP.authToken) h["X-Auth-Token"] = APP.authToken;
  return h;
}

async function apiGet(url) {
  const res = await fetch(url, {
    credentials: "same-origin",
    headers: _authHeaders(),
  });
  return await res.json();
}

async function apiPost(url, body) {
  const res = await fetch(url, {
    method: "POST",
    credentials: "same-origin",
    headers: _authHeaders({ "Content-Type": "application/json" }),
    body: JSON.stringify(body),
  });
  return await res.json();
}

function showAlert(elId, msg, type = "info") {
  const el = $(elId);
  if (!el) return;
  if (!msg) {
    el.className = "alert hidden";
    el.textContent = "";
    return;
  }
  el.className = `alert ${type}`;
  el.textContent = msg;
}

function applyTheme(theme) {
  const t = theme === "dark" ? "dark" : "light";
  document.documentElement.setAttribute("data-theme", t);
  if ($("set-theme")) $("set-theme").value = t;
}

function switchTab(tab) {
  APP.activeTab = tab;
  document.querySelectorAll(".nav-item").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tab === tab);
  });
  document.querySelectorAll(".tab-section").forEach((sec) => {
    sec.classList.toggle("active", sec.id === `sec-${tab}`);
  });
  $("topbar-title").textContent = TAB_TITLES[tab] || "Jeo Quiz";
  $("sidebar").classList.remove("open");

  if (tab === "library") loadLibrary();
  if (tab === "results") loadResults();
  if (tab === "live") renderLiveArena();
}

function updateUserProfileUI() {
  const u = APP.currentUser;
  const logoutBtn = $("btn-logout");
  if (u) {
    const uname = u.display_name || u.username || "Foydalanuvchi";
    const urole = u.role || "O‘qituvchi";
    $("sidebar-user-name").textContent = uname;
    $("sidebar-user-role").textContent = urole;
    $("sidebar-avatar").textContent = uname.charAt(0).toUpperCase();
    $("dash-welcome-name").textContent = uname;
    if (logoutBtn) logoutBtn.classList.remove("hidden");
  } else {
    const localName = (localStorage.getItem("jeo_user_name") || "").trim();
    const uname = localName || (INITIAL_HAS_ROOM_PARAM ? "Talaba (Mehmon)" : "Tizimga kirish");
    const urole = localName
      ? localStorage.getItem("jeo_user_role") || "Ishtirokchi"
      : INITIAL_HAS_ROOM_PARAM
      ? `Xona #${APP.roomId}`
      : "O‘qituvchi kabineti";
    $("sidebar-user-name").textContent = uname;
    $("sidebar-user-role").textContent = urole;
    $("sidebar-avatar").textContent = localName ? localName.charAt(0).toUpperCase() : "?";
    $("dash-welcome-name").textContent = localName || "Mehmon";
    if (logoutBtn) logoutBtn.classList.add("hidden");
  }
}

function switchAuthTab(mode = "login") {
  const isReg = mode === "register";
  $("tab-auth-login")?.classList.toggle("active", !isReg);
  $("tab-auth-register")?.classList.toggle("active", isReg);
  $("auth-login-form")?.classList.toggle("hidden", isReg);
  $("auth-register-form")?.classList.toggle("hidden", !isReg);
  showAlert("auth-alert", "");
}

function openAuthModal(mode = "login") {
  switchAuthTab(mode);
  $("auth-modal")?.classList.remove("hidden");
}

function closeAuthModal() {
  $("auth-modal")?.classList.add("hidden");
}

async function handleAuthSuccess(res) {
  APP.currentUser = res.user || null;
  APP.authToken = res.token || "";
  if (APP.authToken) localStorage.setItem("jeo_auth_token", APP.authToken);
  if (APP.currentUser?.display_name) {
    localStorage.setItem("jeo_user_name", APP.currentUser.display_name);
    localStorage.setItem("jeo_user_role", APP.currentUser.role || "O‘qituvchi");
  }
  closeAuthModal();
  updateUserProfileUI();
  if (res.dashboard) {
    APP.dashboard = res.dashboard;
    renderDashboard();
  } else {
    await bootstrap();
  }
  if (APP.activeTab === "library") loadLibrary();
  if (APP.activeTab === "results") loadResults();
}

async function submitLoginForm(e) {
  e?.preventDefault();
  const username = $("auth-login-user").value.trim();
  const password = $("auth-login-pass").value;
  if (!username || !password) {
    showAlert("auth-alert", "Login va parolni kiriting.", "error");
    return;
  }
  $("btn-auth-login").disabled = true;
  try {
    const res = await apiPost("/api/auth/login", { username, password });
    if (!res.ok) {
      showAlert("auth-alert", res.error || "Kirishda xatolik.", "error");
      return;
    }
    await handleAuthSuccess(res);
  } finally {
    $("btn-auth-login").disabled = false;
  }
}

async function submitRegisterForm(e) {
  e?.preventDefault();
  const display_name = $("auth-reg-name").value.trim();
  const role = $("auth-reg-role").value;
  const username = $("auth-reg-user").value.trim();
  const password = $("auth-reg-pass").value;
  if (!username || !password) {
    showAlert("auth-alert", "Login va parolni to‘liq kiriting.", "error");
    return;
  }
  $("btn-auth-register").disabled = true;
  try {
    const res = await apiPost("/api/auth/register", {
      display_name,
      role,
      username,
      password,
    });
    if (!res.ok) {
      showAlert("auth-alert", res.error || "Ro‘yxatdan o‘tishda xatolik.", "error");
      return;
    }
    await handleAuthSuccess(res);
  } finally {
    $("btn-auth-register").disabled = false;
  }
}

async function logoutUser() {
  await apiPost("/api/auth/logout", {});
  APP.currentUser = null;
  APP.authToken = "";
  localStorage.removeItem("jeo_auth_token");
  localStorage.removeItem("jeo_user_name");
  localStorage.removeItem("jeo_user_role");
  APP.dashboard = {
    total_games: 0,
    avg_percentage: 0,
    saved_quizzes: 0,
    saved_slides: 0,
    recent_results: [],
    recent_library: [],
  };
  updateUserProfileUI();
  renderDashboard();
  if (APP.activeTab === "library") loadLibrary();
  if (APP.activeTab === "results") loadResults();
  if (!INITIAL_HAS_ROOM_PARAM) openAuthModal("login");
}

async function bootstrap() {
  try {
    const data = await apiGet(`/api/bootstrap?room=${encodeURIComponent(APP.roomId)}`);
    if (!data.ok) return;
    APP.currentUser = data.user || null;
    APP.settings = data.settings || {};
    APP.aiStatus = data.ai_status || {};
    APP.dashboard = data.dashboard || {};
    APP.roomState = data.state || null;

    /* JEO WORLD THEME MIGRATION */
    let worldTheme = "light";
    try {
      if (!localStorage.getItem("jeo_world_v5")) { localStorage.setItem("jeo_theme", "light"); localStorage.setItem("jeo_world_v5", "1"); }
      worldTheme = localStorage.getItem("jeo_theme") || "light";
    } catch (_) {}
    applyTheme(worldTheme);
    updateUserProfileUI();

    $("topbar-room").textContent = `#${APP.roomId}`;
    const aiBadge = $("topbar-ai-badge");
    if (APP.aiStatus.any_active) {
      const activeList = [
        APP.aiStatus.gemini ? "Gemini" : "",
        APP.aiStatus.openrouter ? "OpenRouter" : "",
        APP.aiStatus.groq ? "Groq" : "",
      ].filter(Boolean);
      aiBadge.textContent = `AI Faol (${activeList.join(" + ")})`;
      aiBadge.className = "pill ai-pill ok";
    } else {
      aiBadge.textContent = "AI kalit kiritilmagan";
      aiBadge.className = "pill ai-pill warn";
    }

    const bootSlides = Array.isArray(APP.roomState?.slides_deck)
      ? APP.roomState.slides_deck
      : Array.isArray(APP.roomState?.slides_deck?.slides)
      ? APP.roomState.slides_deck.slides
      : [];
    if (bootSlides.length) {
      APP.slidesDeck = bootSlides;
      APP.slidesTopic = APP.roomState.slides_topic || APP.roomState.topic;
      APP.selectedTemplate = APP.roomState.slides_template_info || null;
    }

    populateSettingsForm();
    await loadSlideTemplates();
    renderDashboard();
    renderLiveArena();
    if (APP.slidesDeck.length) renderSlideWorkspace();

    if (!APP.currentUser) {
      if (INITIAL_HAS_ROOM_PARAM) {
        closeAuthModal();
        switchTab("live");
      } else {
        openAuthModal("login");
      }
    }
  } catch (e) {
    console.error("Bootstrap xatosi:", e);
  }
}

/* 1. DASHBOARD */
function renderDashboard() {
  const d = APP.dashboard || {};
  $("stat-games").textContent = d.total_games ?? 0;
  $("stat-avg").textContent = `${d.avg_percentage ?? 0}%`;
  $("stat-quizzes").textContent = d.saved_quizzes ?? 0;
  $("stat-slides").textContent = d.saved_slides ?? 0;

  const resWrap = $("dash-recent-results");
  const recRes = d.recent_results || [];
  resWrap.innerHTML = recRes.length
    ? recRes
        .map(
          (r) => `
      <div class="list-row">
        <div>
          <div class="list-row-title">${esc(r.topic)}</div>
          <div class="list-row-sub">${esc(r.player_name)} • ${r.score}/${r.total} to‘g‘ri</div>
        </div>
        <span class="badge-tag">${r.percentage}%</span>
      </div>`
        )
        .join("")
    : `<div class="list-row-sub">Hali yakunlangan o‘yinlar yo‘q. Mustaqil o‘yinni sinab ko‘ring!</div>`;

  const libWrap = $("dash-recent-library");
  const recLib = d.recent_library || [];
  libWrap.innerHTML = recLib.length
    ? recLib
        .map(
          (it) => `
      <div class="list-row">
        <div>
          <div class="list-row-title">${it.item_type === "slides" ? "📽️" : "📝"} ${esc(it.title)}</div>
          <div class="list-row-sub">Mavzu: ${esc(it.topic)}</div>
        </div>
        <button class="btn btn-outline btn-sm" onclick="openLibraryItem('${esc(it.id)}')">Ochish</button>
      </div>`
        )
        .join("")
    : `<div class="list-row-sub">Kutubxona bo‘sh.</div>`;
}

/* 2. JONLI O'YIN ARENASI */
async function liveAction(payload) {
  const res = await apiPost("/api/action", { room: APP.roomId, ...payload });
  if (res.ok && res.state) {
    APP.roomState = res.state;
    renderLiveArena();
  }
  if (res.dashboard) {
    APP.dashboard = res.dashboard;
    renderDashboard();
  }
  return res;
}

function renderLiveArena() {
  const st = APP.roomState;
  if (!st) return;

  $("live-topic-label").textContent = st.topic || "Umumiy Bilimlar";
  $("live-room-code").textContent = `#${st.room_id}`;
  $("topbar-room").textContent = `#${st.room_id}`;

  document.querySelectorAll("#live-mode-pills .mode-pill").forEach((b) => {
    b.classList.toggle("active", b.dataset.mode === st.mode);
  });

  const teams = st.teams || [];
  $("live-teams-grid").innerHTML = teams
    .map(
      (t, i) => `
    <div class="team-box">
      <div class="team-name">${esc(t.name)}</div>
      <div class="team-score">${t.score}</div>
      <div class="team-ctrls">
        <button onclick="liveAction({action:'update_score', team_idx:${i}, delta:-100})">-100</button>
        <button onclick="liveAction({action:'update_score', team_idx:${i}, delta:100})">+100</button>
      </div>
    </div>`
    )
    .join("");

  const stage = $("live-stage");
  const mode = st.mode || "jeopardy";

  if (mode === "jeopardy" || mode === "auction") {
    const cats = (st.data && st.data.categories) || [];
    if (!cats.length) {
      stage.innerHTML = `<div class="stage-card">Savollar topilmadi. AI Quiz bo‘limidan yangi savollar yarating.</div>`;
      return;
    }
    const cols = cats.length;
    let html = `<div class="jeopardy-grid" style="grid-template-columns:repeat(${cols}, 1fr)">`;
    cats.forEach((c) => {
      html += `<div class="j-cat-head">${esc(c.title)}</div>`;
    });
    const maxRows = Math.max(...cats.map((c) => (c.questions || []).length));
    for (let r = 0; r < maxRows; r++) {
      for (let c = 0; c < cols; c++) {
        const q = (cats[c].questions || [])[r];
        if (!q) {
          html += `<div class="j-cell used">—</div>`;
        } else {
          html += `<button class="j-cell ${q.used ? "used" : ""}" onclick="openJeopardyCell(${c}, ${r})">${q.points}</button>`;
        }
      }
    }
    html += `</div>`;
    stage.innerHTML = html;

    const act = st.active || {};
    if (act.cat_idx !== null && act.q_idx !== null && cats[act.cat_idx]) {
      const activeQ = (cats[act.cat_idx].questions || [])[act.q_idx];
      if (activeQ) showLiveModal(activeQ, act.show_answer);
    } else {
      $("live-modal").classList.add("hidden");
    }
  } else {
    $("live-modal").classList.add("hidden");
    const questions = (st.data && st.data.questions) || [];
    if (!questions.length) {
      stage.innerHTML = `<div class="stage-card">Ushbu rejim uchun hali savol tuzilmagan. <b>AI Quiz</b> bo‘limiga o‘tib mavzu kiriting.</div>`;
      return;
    }
    const idx = Math.min(st.active?.q_index || 0, questions.length - 1);
    const q = questions[idx];
    const showAns = Boolean(st.active?.show_answer);
    const ansText =
      typeof q.answer === "number" && Array.isArray(q.options)
        ? q.options[q.answer]
        : q.answer;

    stage.innerHTML = `
      <div class="stage-card">
        <div class="panel-head">
          <span class="badge-tag">Savol ${idx + 1} / ${questions.length}</span>
          <div class="btn-row">
            <button class="btn btn-outline btn-sm" onclick="liveAction({action:'nav_index', index:${Math.max(0, idx - 1)}})">◀ Oldingi</button>
            <button class="btn btn-outline btn-sm" onclick="liveAction({action:'nav_index', index:${Math.min(questions.length - 1, idx + 1)}})">Keyingi ▶</button>
          </div>
        </div>
        <h2 style="margin-bottom:14px">${esc(q.q)}</h2>
        ${
          Array.isArray(q.options)
            ? q.options
                .map((opt, oi) => {
                  const isRight = oi === q.answer || opt === q.answer;
                  const picked = APP.livePicked[`q_${idx}`];
                  let cls = "opt-btn";
                  if (showAns || picked !== undefined) {
                    if (isRight) cls += " correct";
                    else if (picked === oi) cls += " wrong";
                  }
                  return `<button type="button" class="${cls}" onclick="pickLiveOption(${idx}, ${oi})">${String.fromCharCode(65 + oi)}) ${esc(opt)}</button>`;
                })
                .join("")
            : ""
        }
        ${
          showAns
            ? `<div class="modal-answer-box">✔ To‘g‘ri javob: ${esc(ansText)} ${q.explanation ? `— ${esc(q.explanation)}` : ""}</div>`
            : ""
        }
        <div class="form-actions">
          <button class="btn btn-gold" onclick="liveAction({action:'show_answer', value:${!showAns}})">
            ${showAns ? "🙈 Javobni yashirish" : "👁️ Javobni ko‘rsatish"}
          </button>
          <a class="btn btn-outline btn-sm" href="/api/export_test?room=${encodeURIComponent(APP.roomId)}" target="_blank">📥 Testni yuklab olish</a>
        </div>
      </div>`;
  }
}


function pickLiveOption(qIdx, optIdx) {
  APP.livePicked[`q_${qIdx}`] = optIdx;
  if (APP.roomState && APP.roomState.active) {
    APP.roomState.active.show_answer = true;
  }
  renderLiveArena();
  liveAction({ action: "show_answer", value: true });
}

function pickModalOption(optIdx) {
  const act = (APP.roomState && APP.roomState.active) || {};
  APP.livePicked[`m_${act.cat_idx}_${act.q_idx}`] = optIdx;
  if (APP.roomState && APP.roomState.active) {
    APP.roomState.active.show_answer = true;
  }
  renderLiveArena();
  liveAction({ action: "show_answer", value: true });
}

function openJeopardyCell(catIdx, qIdx) {
  liveAction({ action: "select_jeopardy", cat_idx: catIdx, q_idx: qIdx });
}

function showLiveModal(q, showAnswer) {
  $("live-modal").classList.remove("hidden");
  $("modal-points-badge").textContent = `${q.points || 100} ball`;
  $("modal-q-text").textContent = q.q || "";
  const opts = q.options || [];
  const act = (APP.roomState && APP.roomState.active) || {};
  const mKey = `m_${act.cat_idx}_${act.q_idx}`;
  const mPicked = APP.livePicked[mKey];
  const revealed = Boolean(showAnswer || mPicked !== undefined);
  $("modal-options-grid").innerHTML = opts
    .map((o, i) => {
      const isRight = o === q.answer || i === q.answer;
      let cls = "opt-btn";
      if (revealed) {
        if (isRight) cls += " correct";
        else if (mPicked === i) cls += " wrong";
      }
      return `<button type="button" class="${cls}" onclick="pickModalOption(${i})">${String.fromCharCode(65 + i)}) ${esc(o)}</button>`;
    })
    .join("");

  const ansBox = $("modal-answer-box");
  if (showAnswer) {
    ansBox.classList.remove("hidden");
    ansBox.textContent = `✔ To‘g‘ri javob: ${q.answer}${q.explanation ? " — " + q.explanation : ""}`;
  } else {
    ansBox.classList.add("hidden");
  }

  const pts = Number(q.points || 100);
  const teams = (APP.roomState && APP.roomState.teams) || [];
  $("modal-award-teams").innerHTML = teams
    .map(
      (t, i) =>
        `<button class="btn btn-primary btn-sm" onclick="awardAndClose(${i}, ${pts})">+${pts} ${esc(t.name)}</button>`
    )
    .join("");
}

async function awardAndClose(teamIdx, pts) {
  await liveAction({ action: "update_score", team_idx: teamIdx, delta: pts });
  await liveAction({ action: "close_modal" });
}

/* 3. MUSTAQIL O'YIN (SOLO MODE) */
async function startSoloGame(customData = null) {
  const topic = customData?.topic || $("solo-topic").value.trim() || "Umumiy bilimlar";
  const format = customData?.format || $("solo-format").value;
  const count = Number($("solo-count").value || 10);
  const difficulty = customData?.difficulty || $("solo-difficulty").value;

  showAlert("solo-alert", customData?.payload ? "Savollar yuklanmoqda..." : "⏳ AI mustaqil o‘yin savollarini tayyorlamoqda...", "info");
  $("btn-start-solo").disabled = true;

  try {
    let payload = customData?.payload || null;
    if (!payload) {
      const res = await apiPost("/api/generate_quiz", {
        mode: format,
        topic,
        count,
        difficulty,
        language: APP.settings.default_lang || "uz",
        target: "solo",
      });
      if (!res.ok) {
        showAlert("solo-alert", `Xatolik: ${res.error}`, "error");
        return;
      }
      if (res.dashboard) {
        APP.dashboard = res.dashboard;
        renderDashboard();
      }
      payload = res.data;
    }

    showAlert("solo-alert", "");
    APP.solo = {
      active: true,
      format,
      topic,
      difficulty,
      questions: payload.questions || [],
      categories: payload.categories || [],
      idx: 0,
      score: 0,
      total: 0,
      answered: 0,
      mistakes: [],
      speedPoints: 0,
      timeLimit: Number($("v9-solo-time")?.value || 20),
      timeLeft: 0,
      timerId: null,
      questionAnswered: false,
    };

    if (format === "jeopardy") {
      APP.solo.total = APP.solo.categories.reduce(
        (acc, c) => acc + (c.questions || []).length,
        0
      );
    } else {
      APP.solo.total = APP.solo.questions.length;
    }

    if (!APP.solo.total) {
      showAlert("solo-alert", "Savollar ro‘yxati bo‘sh qaytdi.", "error");
      return;
    }

    $("solo-setup").classList.add("hidden");
    $("solo-summary").classList.add("hidden");
    $("solo-arena").classList.remove("hidden");
    renderSoloStep();
  } finally {
    $("btn-start-solo").disabled = false;
  }
}

function renderSoloStep() {
  const s = APP.solo;
  clearInterval(s.timerId);
  s.timerId = null;
  s.questionAnswered = false;
  $("solo-live-score").textContent = s.score;
  const box = $("solo-question-box");

  if (s.format === "jeopardy") {
    $("solo-progress").textContent = `Ochilgan kataklar: ${s.answered} / ${s.total}`;
    if (s.answered >= s.total) {
      finishSoloGame();
      return;
    }
    const cols = s.categories.length || 4;
    let html = `<div class="jeopardy-grid" style="grid-template-columns:repeat(${cols}, 1fr)">`;
    s.categories.forEach((c) => {
      html += `<div class="j-cat-head">${esc(c.title)}</div>`;
    });
    const maxR = Math.max(...s.categories.map((c) => (c.questions || []).length));
    for (let r = 0; r < maxR; r++) {
      for (let c = 0; c < cols; c++) {
        const q = (s.categories[c].questions || [])[r];
        if (!q) {
          html += `<div class="j-cell used">—</div>`;
        } else {
          html += `<button class="j-cell ${q.used ? "used" : ""}" ${
            q.used ? "disabled" : ""
          } onclick="pickSoloJeopardy(${c}, ${r})">${q.points}</button>`;
        }
      }
    }
    html += `</div><div id="solo-j-active" style="margin-top:16px"></div>`;
    box.innerHTML = html;
    return;
  }

  if (s.idx >= s.questions.length) {
    finishSoloGame();
    return;
  }
  const q = s.questions[s.idx];
  $("solo-progress").textContent = `Savol ${s.idx + 1} / ${s.questions.length}`;
  const opts = q.options || [];
  box.innerHTML = `
    <div id="v9-timer" class="v9-timer" role="timer" aria-live="off"></div>
    <h3 style="margin-bottom:14px">${s.idx + 1}. ${esc(q.q)}</h3>
    <div id="solo-opts-wrap">
      ${opts
        .map(
          (o, i) =>
            `<button class="opt-btn" onclick="submitSoloOption(${i})">${String.fromCharCode(
              65 + i
            )}) ${esc(o)}</button>`
        )
        .join("")}
    </div>
    <div id="solo-feedback" style="margin-top:14px"></div>`;
  startV9SoloTimer();
}

function startV9SoloTimer() {
  const s = APP.solo;
  if (s.format === "jeopardy") return;
  s.timeLeft = s.timeLimit;
  const paint = () => {
    const node = $("v9-timer");
    if (node) {
      node.textContent = `⏱ ${s.timeLeft} soniya qoldi`;
      node.classList.toggle("urgent", s.timeLeft <= 5);
    }
  };
  paint();
  s.timerId = setInterval(() => {
    if (s.questionAnswered || !s.active) { clearInterval(s.timerId); return; }
    s.timeLeft = Math.max(0, s.timeLeft - 1);
    paint();
    if (s.timeLeft === 0) submitSoloOption(-1);
  }, 1000);
}

function submitSoloOption(optIdx) {
  const s = APP.solo;
  if (s.questionAnswered) return;
  s.questionAnswered = true;
  clearInterval(s.timerId);
  const q = s.questions[s.idx];
  const btns = document.querySelectorAll("#solo-opts-wrap .opt-btn");
  btns.forEach((b) => (b.disabled = true));

  const correctIdx =
    typeof q.answer === "number"
      ? q.answer
      : (q.options || []).findIndex((o) => o === q.answer);

  const isRight = optIdx === correctIdx;
  if (btns[optIdx]) btns[optIdx].classList.add(isRight ? "correct" : "wrong");
  if (btns[correctIdx]) btns[correctIdx].classList.add("correct");

  if (isRight) {
    s.score += 1;
    s.speedPoints += 100 + Math.round(100 * s.timeLeft / Math.max(1, s.timeLimit));
  } else {
    s.mistakes.push({
      q: q.q,
      your: optIdx === -1 ? "Vaqt tugadi" : ((q.options || [])[optIdx] || "—"),
      correct: (q.options || [])[correctIdx] || String(q.answer),
      explanation: q.explanation || "",
    });
  }
  $("solo-live-score").textContent = s.score;

  const isLast = s.idx + 1 >= s.questions.length;
  $("solo-feedback").innerHTML = `
    <div class="alert ${isRight ? "success" : "error"}">
      ${isRight ? `✔ To‘g‘ri javob! +${100 + Math.round(100 * s.timeLeft / Math.max(1, s.timeLimit))} ball` : optIdx === -1 ? `⏱ Vaqt tugadi. To‘g‘ri javob: ${esc((q.options || [])[correctIdx] || q.answer)}` : `✕ Noto‘g‘ri. To‘g‘ri javob: ${esc((q.options || [])[correctIdx] || q.answer)}`}
      ${q.explanation ? ` — ${esc(q.explanation)}` : ""}
    </div>
    <button class="btn btn-primary" style="margin-top:10px" onclick="nextSoloQuestion()">
      ${isLast ? "🏁 Natijani ko‘rish" : "Keyingi savol ▶"}
    </button>`;
}

function nextSoloQuestion() {
  APP.solo.idx += 1;
  renderSoloStep();
}

function pickSoloJeopardy(cIdx, qIdx) {
  const q = APP.solo.categories[cIdx].questions[qIdx];
  if (!q || q.used) return;
  const opts = q.options || [];
  $("solo-j-active").innerHTML = `
    <div class="stage-card">
      <span class="badge-tag">${q.points} ball</span>
      <h3 style="margin:10px 0">${esc(q.q)}</h3>
      ${opts
        .map(
          (o, i) =>
            `<button class="opt-btn" onclick="answerSoloJeopardy(${cIdx}, ${qIdx}, ${i})">${String.fromCharCode(
              65 + i
            )}) ${esc(o)}</button>`
        )
        .join("")}
    </div>`;
}

function answerSoloJeopardy(cIdx, qIdx, optIdx) {
  const s = APP.solo;
  const q = s.categories[cIdx].questions[qIdx];
  q.used = true;
  s.answered += 1;
  const chosen = (q.options || [])[optIdx];
  const isRight = chosen === q.answer || optIdx === q.answer;
  if (isRight) {
    s.score += 1;
  } else {
    s.mistakes.push({
      q: q.q,
      your: chosen || "—",
      correct: String(q.answer),
      explanation: q.explanation || "",
    });
  }
  renderSoloStep();
}

function finishSoloGame() {
  const s = APP.solo;
  clearInterval(s.timerId);
  s.active = false;
  $("solo-arena").classList.add("hidden");
  $("solo-summary").classList.remove("hidden");

  const pct = s.total ? Math.round((s.score / s.total) * 100) : 0;
  $("solo-final-pct").textContent = `${pct}%`;
  $("solo-final-title").textContent = `${s.topic} — Yakuniy natija`;
  $("solo-final-stats").textContent = `${s.total} ta savoldan ${s.score} tasi to‘g‘ri topildi.${s.format !== "jeopardy" ? ` Tezlik balli: ${s.speedPoints}.` : ""}`;

  const mBox = $("solo-mistakes-list");
  if (!s.mistakes.length) {
    mBox.innerHTML = `<div class="alert success">🎉 Ajoyib! Birorta ham xato qilmadingiz!</div>`;
  } else {
    mBox.innerHTML =
      `<h4>❌ Xato qilingan savollar tahlili (${s.mistakes.length} ta):</h4>` +
      s.mistakes
        .map(
          (m) => `
        <div class="mistake-item">
          <div><b>Savol:</b> ${esc(m.q)}</div>
          <div><b>Sizning javobingiz:</b> ${esc(m.your)} | <b>To‘g‘ri javob:</b> ${esc(m.correct)}</div>
          ${m.explanation ? `<div style="margin-top:4px;opacity:.9">💡 ${esc(m.explanation)}</div>` : ""}
        </div>`
        )
        .join("");
  }
}

async function saveSoloResult() {
  const s = APP.solo;
  const res = await apiPost("/api/results/save", {
    player_name: APP.settings.user_name || "Abubakr",
    game_type: "solo",
    mode: s.format,
    topic: s.topic,
    difficulty: s.difficulty,
    score: s.score,
    total: s.total,
    mistakes: s.mistakes,
  });
  if (res.ok) {
    APP.dashboard = res.dashboard || APP.dashboard;
    renderDashboard();
    $("btn-save-solo-result").textContent = "✔ Natija saqlandi";
    $("btn-save-solo-result").disabled = true;
  }
}

/* 4. AI QUIZ STUDIO */
async function generateQuizStudio() {
  const quizFile = $("quiz-source-file")?.files?.[0];
  const sourceText = $("quiz-source-text")?.value?.trim() || "";
  const topic = $("quiz-topic").value.trim() || (quizFile ? quizFile.name.replace(/\.[^.]+$/, "") : sourceText ? "Manba asosida viktorina" : "");
  const mode = $("quiz-mode").value;
  const count = Number($("quiz-count").value || 10);
  const difficulty = $("quiz-difficulty").value;
  const language = $("quiz-lang").value;

  if (!topic) {
    showAlert("quiz-gen-alert", "Iltimos, viktorina mavzusini kiriting.", "error");
    return;
  }
  showAlert("quiz-gen-alert", "⏳ AI savollar tuzmoqda va tekshirmoqda...", "info");
  $("btn-gen-quiz").disabled = true;

  try {
    const res = await apiPost("/api/generate_quiz", {
      mode,
      topic,
      count,
      difficulty,
      language,
      target: "studio",
    });
    if (!res.ok) {
      showAlert("quiz-gen-alert", `Xatolik: ${res.error}`, "error");
      return;
    }
    const autoMsg = res.auto_saved ? " • Kutubxonaga avtomatik saqlandi!" : "";
    showAlert("quiz-gen-alert", `✔ Tayyor! Model: ${res.provider}${autoMsg}`, "success");
    APP.generatedQuiz = {
      mode,
      topic,
      difficulty,
      language,
      payload: res.data,
      library_id: res.library_item?.id || "",
    };
    if (res.dashboard) {
      APP.dashboard = res.dashboard;
      renderDashboard();
    }
    if ($("btn-save-quiz-lib")) {
      $("btn-save-quiz-lib").textContent = res.auto_saved
        ? "✔ Avtomatik saqlandi"
        : "💾 Kutubxonaga saqlash";
    }
    renderQuizPreview();
  } catch (err) {
    showAlert("quiz-gen-alert", "Server bilan bog‘lanishda xatolik. Qayta urinib ko‘ring.", "error");
  } finally {
    $("btn-gen-quiz").disabled = false;
  }
}

function renderQuizPreview() {
  const g = APP.generatedQuiz;
  if (!g) return;
  $("quiz-preview-area").classList.remove("hidden");
  $("quiz-preview-title").textContent = `${g.topic} (${g.mode})`;

  const list = $("quiz-preview-list");
  if (g.payload.categories) {
    list.innerHTML = g.payload.categories
      .map(
        (c) => `
      <div class="list-row">
        <div>
          <div class="list-row-title">📂 ${esc(c.title)}</div>
          <div class="list-row-sub">${(c.questions || []).length} ta savol (100–500 ball)</div>
        </div>
      </div>`
      )
      .join("");
  } else {
    const qs = g.payload.questions || [];
    list.innerHTML = qs
      .map(
        (q, i) => `
      <div class="list-row">
        <div>
          <div class="list-row-title">${i + 1}. ${esc(q.q)}</div>
          <div class="list-row-sub">Javob: ${esc(
            typeof q.answer === "number" && q.options ? q.options[q.answer] : q.answer
          )}</div>
        </div>
      </div>`
      )
      .join("");
  }
}

async function saveQuizToLibrary() {
  const g = APP.generatedQuiz;
  if (!g) return;
  const res = await apiPost("/api/library/save", {
    id: g.library_id || undefined,
    item_type: "quiz",
    mode: g.mode,
    title: g.topic,
    topic: g.topic,
    difficulty: g.difficulty,
    language: g.language,
    payload: g.payload,
  });
  if (res.ok) {
    if (res.item?.id) g.library_id = res.item.id;
    APP.dashboard = res.dashboard || APP.dashboard;
    renderDashboard();
    showAlert("quiz-gen-alert", "✔ Viktorina Savollar kutubxonasiga saqlandi!", "success");
  } else if (res.error) {
    showAlert("quiz-gen-alert", `Xatolik: ${res.error}`, "error");
    if (!APP.currentUser) openAuthModal("login");
  }
}

async function launchQuizToLive() {
  const g = APP.generatedQuiz;
  if (!g) return;
  const res = await liveAction({
    action: "load_quiz_data",
    library_id: g.library_id || "",
    mode: g.mode,
    topic: g.topic,
    difficulty: g.difficulty,
    language: g.language,
    data: g.payload,
  });
  if (res.library_item?.id) g.library_id = res.library_item.id;
  switchTab("live");
}

function launchQuizToSolo() {
  const g = APP.generatedQuiz;
  if (!g) return;
  switchTab("solo");
  startSoloGame({
    topic: g.topic,
    format: g.mode === "jeopardy" || g.mode === "auction" ? "jeopardy" : "classic_test",
    difficulty: g.difficulty,
    payload: g.payload,
  });
}

/* 5. TAQDIMOTLAR STUDIYASI (AI SLIDE STUDIO) */

async function loadSlideTemplates() {
  const sel = $("slide-template");
  if (!sel) return;
  try {
    const res = await apiGet("/api/templates");
    if (!res.ok || !Array.isArray(res.templates)) return;
    APP.templatesList = res.templates;
    const cur = sel.value || "auto";
    sel.innerHTML =
      '<option value="auto">Avtomatik (mavzuga mos)</option>' +
      res.templates
        .map((t) => `<option value="${esc(t.id)}">${esc(t.id)} — ${esc(t.name)} (${t.slides} slayd)</option>`)
        .join("");
    sel.value = cur;
    if (!sel._boundChange) {
      sel.addEventListener("change", async () => {
        const picked = sel.value || "auto";
        if (picked !== "auto") {
          const found = (APP.templatesList || []).find((t) => t.id === picked);
          if (found) APP.selectedTemplate = found;
        }
        if (APP.slidesDeck.length) {
          const upd = await apiPost("/api/update_slides", {
            room: APP.roomId,
            topic: APP.slidesTopic,
            slides: APP.slidesDeck,
            template_id: picked,
          });
          if (upd.ok && upd.template) APP.selectedTemplate = upd.template;
          renderSlideWorkspace();
        }
      });
      sel._boundChange = true;
    }
  } catch (e) {}
}

async function generateSlidesStudio() {
  const rawTopic = $("slide-topic").value.trim();
  const file = $("slide-source-file")?.files?.[0] || null;
  const sourceText = $("slide-source-text")?.value.trim() || "";
  const topic =
    rawTopic ||
    (file ? file.name.replace(/\.[^.]+$/, "") : "") ||
    (sourceText ? "Konspekt asosida taqdimot" : "");

  const slide_count = Number($("slide-count").value || 8);
  const language = $("slide-lang").value;
  const audience = $("slide-audience").value;
  const purpose = $("slide-purpose").value;

  if (!topic) {
    showAlert("slide-gen-alert", "Taqdimot mavzusini kiriting yoki fayl/matn yuklang.", "error");
    return;
  }
  const generation_mode = $("slide-generation-mode")?.value || "fast";
  const started = performance.now();
  const elapsed = () => Math.round((performance.now() - started) / 1000);
  const tick = () => showAlert("slide-gen-alert", `⏳ ${generation_mode === "pro" ? "Pro" : "Turbo"}: slaydlar yaratilmoqda... ${elapsed()} soniya`, "info");
  tick();
  const timer = setInterval(tick, 1000);
  $("btn-gen-slides").disabled = true;

  try {
    const res = await apiPost("/api/generate_slides", {
      room: APP.roomId,
      topic,
      slide_count,
      language,
      audience,
      purpose,
      generation_mode,
      allow_skeleton: false,
      template_id: $("slide-template")?.value || "auto",
    });
    if (!res.ok) {
      showAlert("slide-gen-alert", `Xatolik: ${res.error}`, "error");
      return;
    }
    const slides = Array.isArray(res.slides)
      ? res.slides
      : Array.isArray(res.slides?.slides)
      ? res.slides.slides
      : [];
    if (!slides.length) {
      showAlert("slide-gen-alert", "Slaydlar ro‘yxati bo‘sh yoki noto‘g‘ri formatda qaytdi.", "error");
      return;
    }
    APP.slidesDeck = slides;
    APP.slidesTopic = topic;
    APP.slideIdx = 0;
    if (res.template) APP.selectedTemplate = res.template;
    const tplLabel = res.template ? ` • Shablon: ${res.template.id} — ${res.template.name}` : "";
    if (res.source === "skeleton") {
      showAlert(
        "slide-gen-alert",
        `⚠️ AI ishlamadi (${res.ai_error || "xato"}). Smart Skeleton + Slide Bank karkasi ochildi${tplLabel}.`,
        "info"
      );
    } else if (res.source === "cache") {
      showAlert(
        "slide-gen-alert",
        `⚡ ${APP.slidesDeck.length} ta slayd keshdan olindi (${elapsed()} s)${tplLabel}.`,
        "success"
      );
    } else {
      showAlert(
        "slide-gen-alert",
        `✔ ${APP.slidesDeck.length} ta slayd tayyor! (${elapsed()} s • ${res.provider})${tplLabel}`,
        "success"
      );
    }
    renderSlideWorkspace();
  } catch (err) {
    showAlert("slide-gen-alert", `Ulanish xatosi: ${err.message || err}`, "error");
  } finally {
    clearInterval(timer);
    $("btn-gen-slides").disabled = false;
  }
}

function renderSlideWorkspace() {
  if (!Array.isArray(APP.slidesDeck) || !APP.slidesDeck.length) return;
  $("slides-workspace").classList.remove("hidden");
  APP.slideIdx = Math.max(0, Math.min(APP.slideIdx, APP.slidesDeck.length - 1));
  const sl = APP.slidesDeck[APP.slideIdx];

  $("slide-counter").textContent = `${APP.slideIdx + 1} / ${APP.slidesDeck.length}`;

  const fbox = sl.formula_box || {};
  const expr = fbox.expression || "";
  const leg = Array.isArray(fbox.legend) ? fbox.legend.join(" • ") : "";

  const flow = Array.isArray(sl.flow_steps) ? sl.flow_steps.filter(Boolean) : [];
  const comp = sl.compare || {};
  const cards = Array.isArray(sl.cards) ? sl.cards : [];
  const chart = sl.chart_data || {};
  const points = Array.isArray(chart.points) ? chart.points : [];

  let visualSideHtml = "";
  if (sl.image_url) {
    visualSideHtml += `<img src="${esc(sl.image_url)}" alt="Visual" onerror="this.style.display='none'" />`;
  }
  if (points.length) {
    const maxV = Math.max(...points.map((p) => Number(p.value) || 1), 1);
    visualSideHtml += `
      <div style="width:100%">
        <div style="font-size:11.5px;font-weight:800;color:#0F2C67;margin-bottom:6px">📊 ${esc(chart.caption || "Grafik")}</div>
        ${points
          .map((p) => {
            const w = Math.max(12, Math.round(((Number(p.value) || 0) / maxV) * 100));
            return `<div style="margin-bottom:5px;font-size:11px">
              <div style="display:flex;justify-content:space-between"><span>${esc(p.label)}</span><b>${esc(p.value)}</b></div>
              <div style="background:#e2e8f0;height:7px;border-radius:4px"><div style="background:#1d4ed8;width:${w}%;height:7px;border-radius:4px"></div></div>
            </div>`;
          })
          .join("")}
      </div>`;
  }

  const selTplId = $("slide-template")?.value || "auto";
  const activeTpl =
    (selTplId !== "auto" && (APP.templatesList || []).find((t) => t.id === selTplId)) ||
    APP.selectedTemplate ||
    APP.roomState?.slides_template_info ||
    (APP.templatesList || []).find((t) => t.id === APP.roomState?.slides_template) ||
    (APP.templatesList || [])[0] ||
    { id: "001", name: "Corporate Premium", palette: ["0F2C67", "1D4ED8", "F59E0B", "FFFFFF", "F1F5F9"] };
  APP.selectedTemplate = activeTpl;
  if ($("slide-active-template")) {
    $("slide-active-template").textContent = `🎨 Shablon: ${activeTpl.id} — ${activeTpl.name}`;
  }
  const pal = activeTpl.palette || ["0F2C67", "1D4ED8", "F59E0B", "FFFFFF", "F1F5F9"];
  const cPrimary = `#${pal[0] || "0F2C67"}`;
  const cAccent = `#${pal[1] || "1D4ED8"}`;
  const cGold = `#${pal[2] || "F59E0B"}`;

  $("slide-canvas").innerHTML = `
    <div class="as-header" style="background:${cPrimary};border-left-color:${cGold}">
      <h2>${esc(sl.title || `${APP.slideIdx + 1}-slayd`)}</h2>
      ${sl.subtitle ? `<div class="as-sub">${esc(sl.subtitle)}</div>` : ""}
    </div>

    ${sl.definition ? `<div class="as-def">${esc(sl.definition)}</div>` : ""}
    ${sl.example ? `<div class="as-def" style="background:#f0fdf4;border-color:#22c55e;color:#14532d">💡 <b>Misol:</b> ${esc(sl.example)}</div>` : ""}

    ${
      expr
        ? `<div class="as-formula">
            <div class="as-formula-expr">${esc(expr)}</div>
            ${leg ? `<div class="as-formula-leg">${esc(leg)}</div>` : ""}
          </div>`
        : ""
    }

    ${
      flow.length
        ? `<div class="as-flow">${flow
            .map((st, i) => `<div class="as-flow-step">${i + 1}. ${esc(st)}</div>`)
            .join("")}</div>`
        : ""
    }

    ${
      comp.positive_steps || comp.negative_steps
        ? `<div class="as-compare">
            <div class="as-comp-pos"><b>▲ ${esc(comp.positive_title || "O‘sish")}</b><br>${(
              comp.positive_steps || []
            )
              .map(esc)
              .join(" → ")}</div>
            <div class="as-comp-neg"><b>▼ ${esc(comp.negative_title || "Pasayish")}</b><br>${(
              comp.negative_steps || []
            )
              .map(esc)
              .join(" → ")}</div>
          </div>`
        : ""
    }

    <div class="as-mid-row">
      <div class="as-cards-grid">
        ${cards
          .map(
            (c, i) => `
          <div class="as-card tone-${esc(c.tone || "blue")}">
            <div class="as-card-head">
              <span class="as-badge"><span>${esc(c.badge || i + 1)}</span></span>
              <span>${esc(c.title || "")}</span>
            </div>
            <div class="as-card-body">${esc(c.text || "")}</div>
          </div>`
          )
          .join("")}
      </div>
      ${visualSideHtml ? `<div class="as-visual-side">${visualSideHtml}</div>` : ""}
    </div>

    <div class="as-conclusion" style="background:${cPrimary}">✔ ${esc(sl.conclusion || "Xulosa: Mavzu bo‘yicha asosiy fikrlar umumlashtirildi.")}</div>
    <div class="as-footer">
      <span>Shablon: ${esc(activeTpl.id)} — ${esc(activeTpl.name)}</span>
      <span>Slayd ${APP.slideIdx + 1} / ${APP.slidesDeck.length}</span>
    </div>`;

  populateSlideEditor(sl);
}

function populateSlideEditor(sl) {
  $("ed-slide-title").value = sl.title || "";
  $("ed-slide-sub").value = sl.subtitle || "";
  $("ed-slide-def").value = sl.definition || "";
  $("ed-slide-formula").value = (sl.formula_box && sl.formula_box.expression) || "";
  $("ed-slide-conc").value = sl.conclusion || "";

  const cards = Array.isArray(sl.cards) ? sl.cards : [];
  $("ed-slide-cards").innerHTML = cards
    .map(
      (c, i) => `
    <div class="field">
      <label>${i + 1}-karta sarlavhasi va matni</label>
      <input type="text" data-card-title="${i}" value="${esc(c.title || "")}" style="margin-bottom:4px" />
      <textarea data-card-text="${i}" rows="2">${esc(c.text || "")}</textarea>
    </div>`
    )
    .join("");
}

async function applySlideEdit() {
  const sl = APP.slidesDeck[APP.slideIdx];
  if (!sl) return;
  sl.title = $("ed-slide-title").value.trim();
  sl.subtitle = $("ed-slide-sub").value.trim();
  sl.definition = $("ed-slide-def").value.trim();
  const fVal = $("ed-slide-formula").value.trim();
  if (!sl.formula_box) sl.formula_box = {};
  sl.formula_box.expression = fVal;
  sl.conclusion = $("ed-slide-conc").value.trim();

  if (Array.isArray(sl.cards)) {
    sl.cards.forEach((c, i) => {
      const tInp = document.querySelector(`[data-card-title="${i}"]`);
      const bInp = document.querySelector(`[data-card-text="${i}"]`);
      if (tInp) c.title = tInp.value.trim();
      if (bInp) c.text = bInp.value.trim();
    });
  }

  await apiPost("/api/update_slides", {
    room: APP.roomId,
    topic: APP.slidesTopic,
    slides: APP.slidesDeck,
  });
  renderSlideWorkspace();
  showAlert("slide-gen-alert", "✔ Slayd o‘zgarishlari saqlandi!", "success");
}

async function saveSlidesToLibrary() {
  if (!APP.slidesDeck.length) return;
  const tplId =
    ($("slide-template")?.value && $("slide-template").value !== "auto"
      ? $("slide-template").value
      : APP.selectedTemplate?.id) || "auto";
  const res = await apiPost("/api/library/save", {
    item_type: "slides",
    mode: "slides",
    title: APP.slidesTopic || "Taqdimot",
    topic: APP.slidesTopic || "Taqdimot",
    language: $("slide-lang").value,
    template_id: tplId,
    template_name: APP.selectedTemplate?.name || "",
    payload: { slides: APP.slidesDeck, template_id: tplId },
  });
  if (res.ok) {
    APP.dashboard = res.dashboard || APP.dashboard;
    renderDashboard();
    showAlert("slide-gen-alert", "✔ Taqdimot Kutubxonaga saqlandi!", "success");
  } else if (res.error) {
    showAlert("slide-gen-alert", `Xatolik: ${res.error}`, "error");
    if (!APP.currentUser) openAuthModal("login");
  }
}

/* 6. KUTUBXONA */
async function loadLibrary() {
  const itype = $("lib-filter").value;
  const q = $("lib-search").value.trim().toLowerCase();
  const res = await apiGet(`/api/library?type=${encodeURIComponent(itype)}`);
  if (!res.ok) return;
  if (res.requires_auth) {
    $("library-grid").innerHTML = `
      <div class="stage-card" style="grid-column:1/-1">
        <h4>🔐 Shaxsiy kutubxonani ko‘rish uchun tizimga kiring</h4>
        <p class="list-row-sub" style="margin:8px 0 12px">Har bir o‘qituvchi/foydalanuvchining saqlangan viktorina va taqdimotlari o‘z akkauntiga bog‘lanadi.</p>
        <button class="btn btn-primary btn-sm" onclick="openAuthModal('login')">🔐 Kirish / Ro‘yxatdan o‘tish</button>
      </div>`;
    return;
  }
  const items = (res.items || []).filter(
    (x) =>
      !q ||
      (x.title || "").toLowerCase().includes(q) ||
      (x.topic || "").toLowerCase().includes(q)
  );

  $("library-grid").innerHTML = items.length
    ? items
        .map(
          (it) => `
      <div class="lib-card">
        <div>
          <span class="badge-tag">${it.item_type === "slides" ? "📽️ Taqdimot" : "📝 Viktorina"}</span>
          <h4 style="margin:8px 0 4px">${esc(it.title)}</h4>
          <div class="list-row-sub">Mavzu: ${esc(it.topic)}${it.template_name ? ` • Shablon: ${esc(it.template_name)}` : ""}</div>
        </div>
        <div class="btn-row">
          <button class="btn btn-primary btn-sm" onclick="openLibraryItem('${esc(it.id)}')">Ochish</button>
          <button class="btn btn-outline btn-sm" onclick="deleteLibraryItem('${esc(it.id)}')">🗑️</button>
        </div>
      </div>`
        )
        .join("")
    : `<div class="list-row-sub">Mos materiallar topilmadi.</div>`;
}

async function openLibraryItem(id) {
  const res = await apiPost("/api/library/load_to_room", { room: APP.roomId, id });
  if (!res.ok) return;
  const it = res.item;
  if (it.item_type === "slides") {
    APP.slidesDeck = (it.payload && it.payload.slides) || [];
    APP.slidesTopic = it.topic || it.title;
    APP.slideIdx = 0;
    if (res.template) {
      APP.selectedTemplate = res.template;
    } else if (it.template_id) {
      APP.selectedTemplate = (APP.templatesList || []).find((t) => t.id === it.template_id) || null;
    }
    if ($("slide-template") && APP.selectedTemplate?.id) {
      $("slide-template").value = APP.selectedTemplate.id;
    }
    switchTab("slides");
    renderSlideWorkspace();
  } else {
    APP.roomState = res.state;
    switchTab("live");
  }
}

async function deleteLibraryItem(id) {
  if (!confirm("Ushbu materialni o‘chirishni tasdiqlaysizmi?")) return;
  const res = await apiPost("/api/library/delete", { id });
  if (res.ok) {
    APP.dashboard = res.dashboard || APP.dashboard;
    renderDashboard();
    loadLibrary();
  }
}

/* 7. NATIJALAR */
async function loadResults() {
  const res = await apiGet("/api/results");
  if (!res.ok) return;
  const items = res.items || [];
  $("results-list").innerHTML = items.length
    ? items
        .map(
          (r) => `
      <div class="list-row">
        <div>
          <div class="list-row-title">${esc(r.topic)} (${esc(r.mode)})</div>
          <div class="list-row-sub">O‘yinchi: ${esc(r.player_name)} • Natija: ${r.score}/${r.total}</div>
        </div>
        <span class="badge-tag">${r.percentage}%</span>
      </div>`
        )
        .join("")
    : `<div class="list-row-sub">Hali natijalar qayd etilmagan.</div>`;
}

/* 8. SOZLAMALAR */
function populateSettingsForm() {
  const s = APP.settings || {};
  const localName = (localStorage.getItem("jeo_user_name") || "").trim();
  const localRole = (localStorage.getItem("jeo_user_role") || "").trim();
  const localTheme = localStorage.getItem("jeo_theme") || s.theme || "light";
  const localLang = localStorage.getItem("jeo_default_lang") || s.default_lang || "uz";
  const localChat = (localStorage.getItem("jeo_tg_chat_id") || "").trim();

  $("set-name").value = localName;
  $("set-name").placeholder = "Ismingizni kiriting";
  $("set-role").value = localRole;
  $("set-role").placeholder = "O'qituvchi / Talaba";
  $("set-theme").value = localTheme;
  $("set-lang").value = localLang;
  $("set-primary-ai").value = s.primary_ai || "auto";
  $("set-or-model").value = s.openrouter_model || "google/gemini-2.0-flash-001";
  $("set-tg-chat").value = localChat;

  const st = (APP.aiStatus && APP.aiStatus.stats) || {};
  $("settings-ai-diag").innerHTML = `
    <b>AI Tizimi Holati:</b> Gemini: ${APP.aiStatus.gemini ? "✅" : "❌"} |
    OpenRouter: ${APP.aiStatus.openrouter ? "✅" : "❌"} |
    Groq: ${APP.aiStatus.groq ? "✅" : "❌"} <br>
    <b>Oxirgi ishlatilgan model:</b> ${esc(st.last_provider || "—")} |
    <b>Taxminiy token sarfi:</b> ${st.estimated_tokens || 0}
  `;
}

async function saveSettingsForm() {
  const uname = $("set-name").value.trim();
  const urole = $("set-role").value.trim();
  const utheme = $("set-theme").value;
  const ulang = $("set-lang").value;
  const uchat = $("set-tg-chat").value.trim();

  if (uname) localStorage.setItem("jeo_user_name", uname);
  else localStorage.removeItem("jeo_user_name");
  if (urole) localStorage.setItem("jeo_user_role", urole);
  else localStorage.removeItem("jeo_user_role");
  localStorage.setItem("jeo_theme", utheme);
  localStorage.setItem("jeo_default_lang", ulang);
  if (uchat) localStorage.setItem("jeo_tg_chat_id", uchat);
  else localStorage.removeItem("jeo_tg_chat_id");

  applyTheme(utheme);
  $("sidebar-user-name").textContent = uname || "Kirish / Ismingiz";
  $("sidebar-user-role").textContent = uname ? (urole || "Ishtirokchi") : "Profilni sozlash";
  $("sidebar-avatar").textContent = uname ? uname.charAt(0).toUpperCase() : "?";
  $("dash-welcome-name").textContent = uname || "Mehmon";

  const payload = {
    primary_ai: $("set-primary-ai").value,
    openrouter_model: $("set-or-model").value.trim(),
  };
  const res = await apiPost("/api/settings/save", payload);
  if (res.ok) {
    APP.settings = res.settings;
    showAlert("settings-alert", "✔ Sozlamalar saqlandi!", "success");
  }
}

/* HODISALARNI ULASH */
document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll(".nav-item").forEach((b) =>
    b.addEventListener("click", () => switchTab(b.dataset.tab))
  );
  document.querySelectorAll("[data-jump]").forEach((b) =>
    b.addEventListener("click", () => switchTab(b.dataset.jump))
  );

  $("btn-menu-toggle").addEventListener("click", () =>
    $("sidebar").classList.toggle("open")
  );
  $("btn-theme-toggle").addEventListener("click", async () => {
    const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
    applyTheme(next);
    try { localStorage.setItem("jeo_theme", next); } catch (_) {}
    await apiPost("/api/settings/save", { theme: next });
  });

  $("btn-new-room").addEventListener("click", async () => {
    const res = await liveAction({ action: "create_room" });
    if (res.ok && res.room_id) {
      APP.roomId = res.room_id;
      APP.roomState = res.state;
      localStorage.setItem("jeo_my_room", res.room_id);
      const url = new URL(window.location.href);
      url.searchParams.set("room", res.room_id);
      window.history.replaceState({}, "", url.toString());
      renderLiveArena();
    }
  });

  document.querySelectorAll("#live-mode-pills .mode-pill").forEach((b) =>
    b.addEventListener("click", () => liveAction({ action: "set_mode", mode: b.dataset.mode }))
  );

  $("btn-edit-teams").addEventListener("click", async () => {
    const cur = (APP.roomState?.teams || []).map((t) => t.name).join(", ");
    const inp = prompt("Jamoalar nomini vergul bilan kiriting:", cur);
    if (inp !== null) {
      const names = inp.split(",").map((x) => x.trim()).filter(Boolean);
      if (names.length) await liveAction({ action: "set_teams", teams: names });
    }
  });

  $("btn-copy-link").addEventListener("click", () => {
    const url = `${window.location.origin}/?room=${encodeURIComponent(APP.roomId)}`;
    navigator.clipboard?.writeText(url);
    alert(`Xona havolasi nusxalandi:\n${url}`);
  });

  $("btn-live-tg").addEventListener("click", async () => {
    const res = await apiPost("/api/send_telegram", { room: APP.roomId, send_type: "link" });
    alert(res.ok ? "✔ Havola Telegramga yuborildi!" : `Xatolik: ${res.error}`);
  });

  $("btn-fullscreen").addEventListener("click", () => {
    if (!document.fullscreenElement) document.documentElement.requestFullscreen?.();
    else document.exitFullscreen?.();
  });

  $("btn-close-live-modal").addEventListener("click", () => liveAction({ action: "close_modal" }));
  $("btn-modal-reveal").addEventListener("click", () => liveAction({ action: "show_answer", value: true }));

  // Solo
  $("btn-start-solo").addEventListener("click", () => startSoloGame());
  $("btn-solo-from-lib").addEventListener("click", () => switchTab("library"));
  $("btn-solo-quit").addEventListener("click", () => {
    $("solo-arena").classList.add("hidden");
    $("solo-setup").classList.remove("hidden");
  });
  $("btn-save-solo-result").addEventListener("click", saveSoloResult);
  $("btn-solo-restart").addEventListener("click", () => {
    $("solo-summary").classList.add("hidden");
    $("solo-setup").classList.remove("hidden");
    $("btn-save-solo-result").disabled = false;
    $("btn-save-solo-result").textContent = "💾 Natijani saqlash";
  });

  // AI Quiz Studio
  $("btn-gen-quiz").addEventListener("click", generateQuizStudio);
  $("btn-save-quiz-lib").addEventListener("click", saveQuizToLibrary);
  $("btn-launch-quiz-live").addEventListener("click", launchQuizToLive);
  $("btn-launch-quiz-solo").addEventListener("click", launchQuizToSolo);

  // Slides Studio
  $("btn-gen-slides").addEventListener("click", generateSlidesStudio);
  $("btn-slide-prev").addEventListener("click", () => {
    APP.slideIdx = Math.max(0, APP.slideIdx - 1);
    renderSlideWorkspace();
  });
  $("btn-slide-next").addEventListener("click", () => {
    APP.slideIdx = Math.min(APP.slidesDeck.length - 1, APP.slideIdx + 1);
    renderSlideWorkspace();
  });
  $("btn-apply-slide-edit").addEventListener("click", applySlideEdit);
  $("btn-save-slides-lib").addEventListener("click", saveSlidesToLibrary);
  $("btn-download-pptx").addEventListener("click", () => {
    const selVal = $("slide-template")?.value || "auto";
    const tplId = selVal !== "auto" ? selVal : (APP.selectedTemplate?.id || "auto");
    window.open(`/api/export_pptx?room=${encodeURIComponent(APP.roomId)}&template=${encodeURIComponent(tplId)}`, "_blank");
  });
  $("btn-download-pdf").addEventListener("click", () => {
    window.open(`/api/export_pdf?room=${encodeURIComponent(APP.roomId)}`, "_blank");
  });
  $("btn-send-slides-tg").addEventListener("click", async () => {
    const selVal = $("slide-template")?.value || "auto";
    const tplId = selVal !== "auto" ? selVal : (APP.selectedTemplate?.id || "auto");
    const res = await apiPost("/api/send_telegram", { room: APP.roomId, send_type: "pptx", template_id: tplId });
    showAlert(
      "slide-gen-alert",
      res.ok ? "✔ PowerPoint (.pptx) fayli Telegramga yuborildi!" : `Xatolik: ${res.error}`,
      res.ok ? "success" : "error"
    );
  });

  // Auth & Room Join
  $("btn-profile-login")?.addEventListener("click", () => {
    if (APP.currentUser) switchTab("settings");
    else openAuthModal("login");
  });
  $("btn-logout")?.addEventListener("click", logoutUser);
  $("btn-close-auth-modal")?.addEventListener("click", closeAuthModal);
  $("tab-auth-login")?.addEventListener("click", () => switchAuthTab("login"));
  $("tab-auth-register")?.addEventListener("click", () => switchAuthTab("register"));
  $("auth-login-form")?.addEventListener("submit", submitLoginForm);
  $("auth-register-form")?.addEventListener("submit", submitRegisterForm);
  $("btn-auth-student-join")?.addEventListener("click", () => {
    const code = ($("auth-student-room").value || "").replace(/[^0-9A-Za-z]/g, "").slice(0, 8);
    if (!code) {
      showAlert("auth-alert", "Xona kodini kiriting (masalan: 6578).", "error");
      return;
    }
    window.location.href = `/?room=${encodeURIComponent(code)}`;
  });
  $("btn-join-room")?.addEventListener("click", () => {
    const code = prompt("Kirish uchun xona kodini kiriting:", APP.roomId);
    if (code !== null) {
      const clean = code.replace(/[^0-9A-Za-z]/g, "").slice(0, 8);
      if (clean) window.location.href = `/?room=${encodeURIComponent(clean)}`;
    }
  });

  // Library & Settings
  $("lib-search").addEventListener("input", loadLibrary);
  $("lib-filter").addEventListener("change", loadLibrary);
  $("btn-save-settings").addEventListener("click", saveSettingsForm);

  bootstrap();
});


// === FAYL YUKLASH VA MATNDAN SAVOL/SLAYD TUZISH (v4) ===
function readFileAsBase64(file) {
  return new Promise((resolve) => {
    if (!file) return resolve("");
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ""));
    reader.onerror = () => resolve("");
    reader.readAsDataURL(file);
  });
}

(function patchApiPostForFiles() {
  const origApiPost = window.apiPost;
  if (typeof origApiPost !== "function" || origApiPost._filePatched) return;
  window.apiPost = async function(url, body) {
    const payload = { ...(body || {}) };
    if (url === "/api/generate_quiz" && payload.target === "studio") {
      const fInp = document.getElementById("quiz-source-file");
      const tInp = document.getElementById("quiz-source-text");
      const file = fInp && fInp.files && fInp.files[0];
      if (file) {
        payload.file_name = file.name;
        payload.file_b64 = await readFileAsBase64(file);
      }
      if (tInp && tInp.value.trim()) {
        payload.source_text = tInp.value.trim();
      }
      if (!payload.topic && file) payload.topic = file.name.replace(/\.[^.]+$/, "");
    } else if (url === "/api/generate_slides") {
      const fInp = document.getElementById("slide-source-file");
      const tInp = document.getElementById("slide-source-text");
      const file = fInp && fInp.files && fInp.files[0];
      if (file) {
        payload.file_name = file.name;
        payload.file_b64 = await readFileAsBase64(file);
      }
      if (tInp && tInp.value.trim()) {
        payload.source_text = tInp.value.trim();
      }
      if (!payload.topic && file) payload.topic = file.name.replace(/\.[^.]+$/, "");
    }
    return origApiPost(url, payload);
  };
  window.apiPost._filePatched = true;
})();


// === V5: ALOHIDA XONA, SHAXSIY PROFIL VA ZAXIRA AI GENERATOR ===
(function initIsolatedRoomAndProfile() {
  const url = new URL(window.location.href);
  if (!url.searchParams.get("room")) {
    let myRoom = localStorage.getItem("jeo_my_room");
    if (!myRoom || myRoom === "6578") {
      myRoom = String(Math.floor(1000 + Math.random() * 9000));
      localStorage.setItem("jeo_my_room", myRoom);
    }
    if (typeof APP !== "undefined") APP.roomId = myRoom;
    url.searchParams.set("room", myRoom);
    window.history.replaceState({}, "", url.toString());
  }
})();

const _origRenderAll = window.renderAll;
if (typeof _origRenderAll === "function" && !_origRenderAll._v5) {
  window.renderAll = function() {
    _origRenderAll.apply(this, arguments);
    if (typeof applyLocalGuestProfile === "function") applyLocalGuestProfile();
  };
  window.renderAll._v5 = true;
}


// === V7: XONA VA PROFILNI MAJBURIY SINXRONLASH ===
(function syncRoomAndProfileV7() {
  function getRoom() {
    const url = new URL(window.location.href);
    let r = (url.searchParams.get("room") || "").replace(/[^0-9A-Za-z]/g, "");
    if (!r || (!INITIAL_HAS_ROOM_PARAM && r === "6578")) {
      r = localStorage.getItem("jeo_my_room") || "";
      if (!r || (!INITIAL_HAS_ROOM_PARAM && r === "6578")) {
        r = String(Math.floor(1000 + Math.random() * 9000));
        localStorage.setItem("jeo_my_room", r);
      }
      url.searchParams.set("room", r);
      window.history.replaceState({}, "", url.toString());
    } else {
      localStorage.setItem("jeo_my_room", r);
    }
    return r;
  }

  function applyAll() {
    const r = getRoom();
    if (typeof APP !== "undefined") APP.roomId = r;

    const topRoom = document.getElementById("topbar-room");
    const liveRoom = document.getElementById("live-room-code");
    if (topRoom && topRoom.textContent !== "#" + r) topRoom.textContent = "#" + r;
    if (liveRoom && liveRoom.textContent !== "#" + r) liveRoom.textContent = "#" + r;

    if (typeof APP !== "undefined" && typeof updateUserProfileUI === "function") {
      updateUserProfileUI();
    }
  }

  applyAll();
  setInterval(applyAll, 400);


})();

(() => {
  const CONSENT_KEY = "jeo_analytics_consent_v1";
  const VID_KEY = "jeo_visitor_id_v1";

  function getVid() {
    let id = localStorage.getItem(VID_KEY);
    if (!id) {
      id = (crypto.randomUUID ? crypto.randomUUID() : String(Date.now()) + Math.random());
      localStorage.setItem(VID_KEY, id);
    }
    return id;
  }

  function sendEvent(eventType) {
    if (localStorage.getItem(CONSENT_KEY) !== "yes") return;
    const params = new URLSearchParams(location.search);
    const nameEl = document.querySelector("[data-user-name]");
    const userName = (nameEl && nameEl.textContent || localStorage.getItem("jeo_user_name") || "").trim();
    const payload = {
      consent: true,
      visitor_id: getVid(),
      path: location.pathname + (location.hash || ""),
      event_type: eventType,
      user_name: userName,
      room_id: params.get("room") || "",
    };
    navigator.sendBeacon?.(
      "/api/monitor/collect",
      new Blob([JSON.stringify(payload)], { type: "application/json" })
    );
  }

  window.setJeoAnalyticsConsent = (allowed) => {
    localStorage.setItem(CONSENT_KEY, allowed ? "yes" : "no");
    if (!allowed) localStorage.removeItem(VID_KEY);
    document.getElementById("jeo-consent-bar")?.remove();
    if (allowed) sendEvent("view");
  };

  if (!localStorage.getItem(CONSENT_KEY)) {
    const bar = document.createElement("div");
    bar.id = "jeo-consent-bar";
    bar.style.cssText = "position:fixed;right:16px;bottom:16px;z-index:9999;max-width:340px;background:#0f172a;color:#f8fafc;padding:12px 14px;border-radius:12px;font:13px/1.4 system-ui;box-shadow:0 10px 28px rgba(0,0,0,.28)";
    bar.innerHTML = 'Statistika uchun sahifa va qurilma turi rozilik bilan saqlanadi (shaxsiy fayl/kontakt olinmaydi). <div style="margin-top:8px;display:flex;gap:8px"><button id="jeo-c-yes" style="padding:5px 10px;border:0;border-radius:8px;background:#22c55e;color:#052e16;font-weight:600;cursor:pointer">Roziman</button><button id="jeo-c-no" style="padding:5px 10px;border:1px solid #475569;border-radius:8px;background:transparent;color:#e2e8f0;cursor:pointer">Rad etaman</button></div>';
    document.body.appendChild(bar);
    bar.querySelector("#jeo-c-yes").onclick = () => window.setJeoAnalyticsConsent(true);
    bar.querySelector("#jeo-c-no").onclick = () => window.setJeoAnalyticsConsent(false);
  }

  sendEvent("view");
  setInterval(() => {
    if (document.visibilityState === "visible") sendEvent("ping");
  }, 45000);
})();

/* MANUAL QUIZ CREATOR — no AI requests */
(function(){
 const KEY='jeo_manual_draft_v1';let questions=[];
 const el=id=>document.getElementById(id);
 const notice=(s,error=false)=>{el('manual-msg').textContent=s;el('manual-msg').className='manual-message'+(error?' error':'');};
 function persist(){try{localStorage.setItem(KEY,JSON.stringify({topic:el('manual-topic').value,mode:el('manual-mode').value,questions}));}catch(e){} }
 function balancedAnswers(source){
  // Every four questions contain one correct A, B, C and D, in a shuffled order.
  // This guarantees balanced answers and prevents three identical letters in a row.
  const targets=[];
  const letters=[0,1,2,3];
  while(targets.length<source.length){
    const group=letters.slice();
    for(let i=group.length-1;i>0;i--){const j=Math.floor(Math.random()*(i+1));[group[i],group[j]]=[group[j],group[i]];}
    // A group boundary can form a run of 3; reshuffle the group if needed.
    if(targets.length>=2 && targets.at(-1)===targets.at(-2) && group[0]===targets.at(-1)){
      const swap=group.findIndex(v=>v!==targets.at(-1));
      [group[0],group[swap]]=[group[swap],group[0]];
    }
    targets.push(...group);
  }
  return source.map((q,i)=>{
    const answer=Number(q.answer);
    const target=targets[i];
    const options=q.options.slice();
    if(!Number.isInteger(answer)||answer<0||answer>=options.length||options.length!==4)return {...q};
    [options[answer],options[target]]=[options[target],options[answer]];
    return {...q,options,answer:target};
  });
}
 function render(){el('manual-count').textContent=questions.length+' ta savol';el('manual-list').innerHTML=questions.length?questions.map((q,i)=>'<div class="manual-item"><div><strong>'+(i+1)+'. '+esc(q.q)+'</strong><small>'+esc(q.category||'')+' · 4 ta variant'+'</small></div><button type="button" data-manual-delete="'+i+'">O‘chirish</button></div>').join(''):'Hozircha savol qo‘shilmadi.';persist();}
 function payload(){if(!questions.length){notice('Avval kamida bitta savol qo‘shing.',true);return null;}const mode=el('manual-mode').value;const topic=el('manual-topic').value.trim()||'Qo‘lda yaratilgan o‘yin';const mixed=balancedAnswers(questions);if(mode==='jeopardy'){const cats=[];for(const q of mixed){let c=cats.find(x=>x.title===(q.category||'Umumiy'));if(!c){c={title:q.category||'Umumiy',questions:[]};cats.push(c);}c.questions.push({q:q.q,options:q.options,answer:q.options[q.answer],explanation:q.explanation,points:q.points,used:false});}return {mode,topic,data:{categories:cats}};}return {mode,topic,data:{questions:mixed.map(q=>({q:q.q,options:q.options,answer:q.answer,explanation:q.explanation}))}};}
 document.addEventListener('DOMContentLoaded',()=>{
  try{const d=JSON.parse(localStorage.getItem(KEY)||'{}');questions=Array.isArray(d.questions)?d.questions:[];el('manual-topic').value=d.topic||'';el('manual-mode').value='classic_test';}catch(e){}render();
  const toggle=el('btn-manual-toggle');
  toggle.addEventListener('click',()=>{const panel=el('sec-manual');panel.hidden=!panel.hidden;toggle.setAttribute('aria-expanded',String(!panel.hidden));if(!panel.hidden)panel.scrollIntoView({behavior:'smooth',block:'nearest'});});
  el('manual-source-file').addEventListener('change',async e=>{
    const f=e.target.files[0];if(!f)return;
    try{
      if(f.size>1024*1024)throw Error('Fayl 1 MB dan katta.');
      const txt=(await f.text()).replace(/^\uFEFF/,'');const ext=f.name.split('.').pop().toLowerCase();let rows=[];
      if(ext==='json'){
        const d=JSON.parse(txt);const data=d.data||d;
        if(Array.isArray(data.questions))rows=data.questions.map(q=>({...q,category:q.category||'Umumiy'}));
        else if(Array.isArray(data.categories))rows=data.categories.flatMap(c=>(c.questions||[]).map(q=>({...q,category:c.title||'Umumiy'})));
        else if(Array.isArray(data))rows=data;
        if(d.topic)el('manual-topic').value=String(d.topic).slice(0,120);
      }else if(ext==='csv'||ext==='txt'){
        const lines=txt.split(/\r?\n/).filter(x=>x.trim());
        const splitCSV=line=>{let out=[],cur='',quoted=false;for(let i=0;i<line.length;i++){const ch=line[i];if(ch==='"'){if(quoted&&line[i+1]==='"'){cur+='"';i++;}else quoted=!quoted;}else if(ch===','&&!quoted){out.push(cur.trim());cur='';}else cur+=ch;}out.push(cur.trim());return out;};
        rows=lines.map(line=>{const parts=ext==='csv'?splitCSV(line):line.split('|').map(x=>x.trim());if(parts.length<6)throw Error('Har qatorda savol, 4 variant va to‘g‘ri javob bo‘lishi kerak.');return {q:parts[0],options:parts.slice(1,5),answer:parts[5],category:'Umumiy',explanation:parts[6]||'',points:100};});
        if(rows.length&&/^(savol|question)$/i.test(rows[0].q))rows.shift();
      }else throw Error('Faqat JSON, CSV va TXT qo‘llab-quvvatlanadi.');
      const normalized=rows.map(q=>{const opts=q.options||[q.A,q.B,q.C,q.D];let answer=q.answer;if(typeof answer==='string'){const v=answer.trim();answer=/^[A-D]$/i.test(v)?v.toUpperCase().charCodeAt(0)-65:opts.indexOf(v);}return {q:String(q.q||q.question||'').trim(),options:opts,answer,category:String(q.category||'Umumiy'),explanation:String(q.explanation||''),points:Number(q.points)||100};});
      if(!normalized.length||normalized.length>100||normalized.some(q=>!q.q||!Array.isArray(q.options)||q.options.length!==4||q.options.some(v=>typeof v!=='string'||!v.trim())||!Number.isInteger(q.answer)||q.answer<0||q.answer>3))throw Error('Savollar formati noto‘g‘ri yoki 100 tadan ko‘p.');
      questions=normalized;el('manual-mode').value='classic_test';render();notice(normalized.length+' ta savol fayldan yuklandi. O‘yin turini tanlab boshlang.');
    }catch(err){notice('Fayl xatosi: '+err.message,true);}finally{e.target.value='';}
  });

  el('manual-demo').addEventListener('click',()=>{
    const demo={"topic":"Jeo Quiz — 20 ta namunaviy savol","questions":[{"q":"Talab qonuniga ko‘ra narx oshsa, boshqa sharoitlar o‘zgarmaganda talab miqdori qanday o‘zgaradi?","options":["Oshadi","Kamayadi","O‘zgarmaydi","Har doim nol bo‘ladi"],"answer":1,"category":"Iqtisodiyot","points":100,"explanation":""},{"q":"Inflyatsiya nima?","options":["Narxlar umumiy darajasining oshishi","Ishsizlikning kamayishi","Eksportning ortishi","Soliqning bekor qilinishi"],"answer":0,"category":"Iqtisodiyot","points":100,"explanation":""},{"q":"YAIM nimani o‘lchaydi?","options":["Faqat davlat daromadini","Mamlakatda ma’lum davrda ishlab chiqarilgan yakuniy tovar va xizmatlar qiymatini","Faqat importni","Faqat bank depozitlarini"],"answer":1,"category":"Iqtisodiyot","points":100,"explanation":""},{"q":"Muqobil xarajat deganda nima tushuniladi?","options":["Tanlangan variantning narxi","Voz kechilgan eng yaxshi alternativaning qiymati","Faqat transport xarajati","Doimiy xarajat"],"answer":1,"category":"Iqtisodiyot","points":100,"explanation":""},{"q":"Monopoliya bozorining asosiy belgisi qaysi?","options":["Ko‘plab teng sotuvchilar","Yagona sotuvchi ustunligi","Narxlar doim nol","Barcha tovarlar bepul"],"answer":1,"category":"Iqtisodiyot","points":100,"explanation":""},{"q":"15 × 8 nechaga teng?","options":["110","115","120","125"],"answer":2,"category":"Matematika","points":100,"explanation":""},{"q":"144 ning kvadrat ildizi nechaga teng?","options":["10","11","12","14"],"answer":2,"category":"Matematika","points":100,"explanation":""},{"q":"25% ning o‘nli ko‘rinishi qaysi?","options":["0.025","0.25","2.5","25"],"answer":1,"category":"Matematika","points":100,"explanation":""},{"q":"Uchburchak ichki burchaklari yig‘indisi nechaga teng?","options":["90°","180°","270°","360°"],"answer":1,"category":"Matematika","points":100,"explanation":""},{"q":"7 ning kvadrati nechaga teng?","options":["14","42","49","56"],"answer":2,"category":"Matematika","points":100,"explanation":""},{"q":"Amir Temur davlatining poytaxti qaysi shahar bo‘lgan?","options":["Buxoro","Samarqand","Toshkent","Xiva"],"answer":1,"category":"Tarix","points":100,"explanation":""},{"q":"Alisher Navoiy qaysi asrda yashagan?","options":["XIII","XIV","XV","XVII"],"answer":2,"category":"Tarix","points":100,"explanation":""},{"q":"O‘zbekiston mustaqilligi qaysi yilda e’lon qilingan?","options":["1989","1990","1991","1992"],"answer":2,"category":"Tarix","points":100,"explanation":""},{"q":"Mirzo Ulug‘bek qaysi fan bilan mashhur?","options":["Astronomiya","Biologiya","Kimyo","Geologiya"],"answer":0,"category":"Tarix","points":100,"explanation":""},{"q":"Buyuk Ipak yo‘li asosan nimaga xizmat qilgan?","options":["Faqat harbiy yurishlarga","Savdo va madaniy aloqalarga","Faqat sportga","Faqat dengiz sayohatiga"],"answer":1,"category":"Tarix","points":100,"explanation":""},{"q":"Quyosh sistemasidagi eng katta sayyora qaysi?","options":["Yer","Mars","Yupiter","Venera"],"answer":2,"category":"Umumiy bilim","points":100,"explanation":""},{"q":"Bir bayt necha bitdan iborat?","options":["4","8","16","32"],"answer":1,"category":"Umumiy bilim","points":100,"explanation":""},{"q":"Suvning kimyoviy formulasi qaysi?","options":["CO2","O2","H2O","NaCl"],"answer":2,"category":"Umumiy bilim","points":100,"explanation":""},{"q":"HTML asosan nima uchun ishlatiladi?","options":["Veb-sahifa tuzilmasini yaratish","Rasmni chop etish","Elektr toki o‘lchash","Kompyuterni sovutish"],"answer":0,"category":"Umumiy bilim","points":100,"explanation":""},{"q":"Yerning tabiiy yo‘ldoshi nima?","options":["Mars","Oy","Quyosh","Venera"],"answer":1,"category":"Umumiy bilim","points":100,"explanation":""}]};
    questions=demo.questions.map(q=>({q:q.q,options:q.options,answer:q.answer,category:q.category||'Umumiy',explanation:q.explanation||'',points:100}));
    el('manual-topic').value=demo.topic;el('manual-mode').value='classic_test';render();notice('20 ta namunaviy savol tayyor. Oddiy testni boshlashingiz mumkin.');
  });
  el('manual-topic').addEventListener('input',persist);el('manual-mode').addEventListener('change',persist);
  el('manual-add').addEventListener('click',()=>{const q=el('manual-q').value.trim(),options=['manual-a','manual-b','manual-c','manual-d'].map(x=>el(x).value.trim());if(!q||options.some(x=>!x)){notice('Savol va barcha 4 javob variantini kiriting.',true);return;}if(questions.length>=100){notice('Bitta o‘yinda 100 tagacha savol mumkin.',true);return;}questions.push({q,options,answer:Number(el('manual-answer').value),explanation:el('manual-explanation').value.trim(),category:el('manual-category').value.trim()||'Umumiy',points:Math.max(10,Math.min(10000,Number(el('manual-points').value)||100))});['manual-q','manual-a','manual-b','manual-c','manual-d','manual-explanation'].forEach(x=>el(x).value='');render();notice('Savol qo‘shildi.');});
  el('manual-list').addEventListener('click',e=>{const b=e.target.closest('[data-manual-delete]');if(!b)return;questions.splice(Number(b.dataset.manualDelete),1);render();});
  el('manual-clear').addEventListener('click',()=>{if(confirm('Barcha qo‘lda yozilgan savollar o‘chirilsinmi?')){questions=[];render();notice('Ro‘yxat tozalandi.');}});
  el('manual-live').addEventListener('click',async()=>{const p=payload();if(!p)return;try{const r=await liveAction({action:'load_quiz_data',room:APP.roomId,mode:p.mode,topic:p.topic,data:p.data});if(!r?.ok){notice(r?.error||'O‘yinni yuklab bo‘lmadi',true);return;}APP.roomState=r.state||APP.roomState;switchTab('live');}catch(e){notice('Server bilan aloqa xatosi: '+e.message,true);}});
  el('manual-solo').addEventListener('click',()=>{const p=payload();if(!p)return;switchTab('solo');startSoloGame({topic:p.topic,format:p.mode==='jeopardy'||p.mode==='auction'?'jeopardy':'classic_test',difficulty:'orta',payload:p.data});});
  el('manual-save').addEventListener('click',async()=>{const p=payload();if(!p)return;if(!APP.currentUser){notice('Kutubxonaga saqlash uchun tizimga kiring.',true);openAuthModal('login');return;}try{const r=await apiPost('/api/library/save',{item_type:'quiz',mode:p.mode,title:p.topic,topic:p.topic,difficulty:'orta',language:'uz',payload:p.data});notice(r.ok?'Viktorina kutubxonaga saqlandi!':r.error||'Saqlash xatosi',!r.ok);if(r.ok){APP.dashboard=r.dashboard||APP.dashboard;renderDashboard();}}catch(e){notice(e.message,true);}});
  el('manual-export').addEventListener('click',()=>{const p=payload();if(!p)return;const blob=new Blob([JSON.stringify({format:'jeo-manual-v1',...p},null,2)],{type:'application/json'});const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download='jeo-quiz-manual.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);});
  el('manual-import').addEventListener('change',async e=>{const f=e.target.files[0];if(!f)return;try{if(f.size>1024*1024)throw Error('Fayl 1 MB dan katta');const d=JSON.parse(await f.text());if(!d.data||typeof d.data!=='object')throw Error('Noto‘g‘ri JSON formati');let imported=[];if(Array.isArray(d.data.questions))imported=d.data.questions.map(q=>({...q,category:'Umumiy'}));else if(Array.isArray(d.data.categories))imported=d.data.categories.flatMap(c=>(c.questions||[]).map(q=>({...q,category:c.title||'Umumiy',answer:typeof q.answer==='number'?q.answer:(q.options||[]).indexOf(q.answer)})));if(!imported.length||imported.length>100||imported.some(q=>typeof q.q!=='string'||!Array.isArray(q.options)||q.options.length!==4||!q.options.every(x=>typeof x==='string')||!Number.isInteger(q.answer)||q.answer<0||q.answer>3))throw Error('Savollar formati mos emas');questions=imported;el('manual-topic').value=String(d.topic||'').slice(0,120);el('manual-mode').value='classic_test';render();notice('JSON fayldan savollar yuklandi.');}catch(err){notice('Import xatosi: '+err.message,true);}e.target.value='';});
 });
})();

/* v9 — Solo taymer sozlamasi (AI va boshqa bo‘limlarga tegmaydi) */
document.addEventListener("DOMContentLoaded", () => {
  const setup = document.getElementById("solo-setup");
  if (!setup || document.getElementById("v9-solo-time")) return;
  const field = document.createElement("div");
  field.className = "field v9-time-field";
  field.innerHTML = '<label for="v9-solo-time">Har bir savol uchun vaqt</label><select id="v9-solo-time"><option value="10">10 soniya</option><option value="15">15 soniya</option><option value="20" selected>20 soniya</option><option value="30">30 soniya</option><option value="60">60 soniya</option></select><small>To‘g‘ri javob: 100–200 tezlik balli. Vaqt tugasa javob noto‘g‘ri hisoblanadi.</small>';
  setup.appendChild(field);
});
