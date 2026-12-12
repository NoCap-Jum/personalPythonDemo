/* =========================================================
   汉字谜盒 · 前端（只画页面、发请求、显示后端返回的文字）
   对接 Web应用.py —— FastAPI + uvicorn + BaseModel + DeepSeek
   ---------------------------------------------------------
   后端全部返回 { code, messages, data }，且出错也是 HTTP 200，
   所以这里必须判 code，不能只看 res.ok。

     GET    /api/sessions          -> data: ["2026-12-12_17-00-00", ...]  会话 id 列表
     POST   /api/sessions          -> data: "2026-12-12_17-00-00"         新建，返回 id
     GET    /api/session/{id}      -> data: { id, message: [{role, content}, ...] }
     DELETE /api/session/{id}      -> data: null                          删除
     POST   /api/chat              -> body: { session_id, message } -> data: "AI 回复文本"

   注意：单个会话的路径是单数 /api/session/{id}，对话是 /api/chat。
   ========================================================= */

const API_BASE = "/api";

const URLS = {
  sessions: API_BASE + "/sessions", // GET 列表 / POST 新建
  session: API_BASE + "/session/", // GET 详情 / DELETE 删除（单数）
  chat: API_BASE + "/chat" // POST 对话
};

/* ---------------- 页面元素（DOM 就绪后再取） ---------------- */
const el = {};

function cacheEls() {
  el.list = document.getElementById("sessionList");
  el.emptyTip = document.getElementById("emptyTip");
  el.modeTip = document.getElementById("modeTip");
  el.messages = document.getElementById("messages");
  el.meta = document.getElementById("sessionMeta");
  el.form = document.getElementById("chatForm");
  el.input = document.getElementById("userInput");
  el.sendBtn = document.getElementById("sendBtn");
  el.newBtn = document.getElementById("newGameBtn");
  el.sidebar = document.getElementById("sidebar");
  el.info = document.getElementById("info");
  el.backdrop = document.getElementById("backdrop");
  el.toggleSidebar = document.getElementById("toggleSidebar");
  el.toggleInfo = document.getElementById("toggleInfo");
}

let sessions = []; // [{ id, messages: null | [{role, content}] }]
let activeId = null; // 当前会话 id

/* =========================================================
   1. 请求：统一处理 { code, messages, data }
   ========================================================= */

async function request(url, method, body) {
  const opt = { method: method || "GET" };
  if (body !== undefined) {
    opt.headers = { "Content-Type": "application/json" };
    opt.body = JSON.stringify(body);
  }

  let res;
  try {
    res = await fetch(url, opt);
  } catch (e) {
    throw new Error("连不上后端，确认 uvicorn 已启动（127.0.0.1:8000）");
  }

  if (res.status === 404) {
    throw new Error("接口不存在（404）：" + opt.method + " " + url + "，检查后端路由是否一致");
  }
  if (!res.ok) {
    throw new Error("请求出错：HTTP " + res.status);
  }

  const result = await res.json();
  if (!result || result.code !== 200) {
    throw new Error((result && result.messages) || "后端返回错误");
  }
  return result.data;
}

/* ---------------- 5 个接口 ---------------- */
const api = {
  listSessions: function () {
    return request(URLS.sessions);
  },
  createSession: function () {
    return request(URLS.sessions, "POST");
  },
  loadSession: function (id) {
    return request(URLS.session + encodeURIComponent(id));
  },
  deleteSession: function (id) {
    return request(URLS.session + encodeURIComponent(id), "DELETE");
  },
  chat: function (id, text) {
    // 后端 ChatRequest 的字段是 session_id 和 message
    return request(URLS.chat, "POST", { session_id: id, message: text });
  }
};

/* =========================================================
   2. 渲染
   ========================================================= */

function escapeHtml(s) {
  return String(s == null ? "" : s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

/** 纯显示效果：谜面变亮白、答案金黄金，不影响任何逻辑 */
function formatText(text) {
  let html = escapeHtml(text);
  // “一箭穿心”（打一字） -> 谜面高亮
  html = html.replace(/“([^”\n]{1,20})”（打一字）/g, '<span class="riddle">“$1”（打一字）</span>');
  // 「必」 -> 答案高亮
  html = html.replace(/「([^」\n]{1,8})」/g, '「<span class="answer">$1</span>」');
  return html.replace(/\n/g, "<br>");
}

function renderSessions() {
  el.list.innerHTML = "";
  el.emptyTip.hidden = sessions.length > 0;

  sessions.forEach(function (s) {
    const li = document.createElement("li");
    li.className = "session-item" + (s.id === activeId ? " active" : "");

    const name = document.createElement("button");
    name.type = "button";
    name.className = "session-name";
    name.textContent = s.id;
    name.title = "切换到会话 " + s.id;
    name.onclick = function () {
      openSession(s.id);
    };

    const del = document.createElement("button");
    del.type = "button";
    del.className = "btn-del";
    del.textContent = "✕";
    del.title = "删除这个会话";
    del.onclick = function (e) {
      e.stopPropagation();
      removeSession(s.id);
    };

    li.append(name, del);
    el.list.appendChild(li);
  });
}

function renderHeader() {
  el.meta.textContent = "会话创建 " + (activeId || "--");
}

function scrollBottom() {
  el.messages.scrollTop = el.messages.scrollHeight;
}

/** 加一条消息气泡，返回气泡元素 */
function addMessage(role, text) {
  const row = document.createElement("div");
  row.className = "msg " + role;

  const avatar = document.createElement("div");
  avatar.className = "avatar";
  avatar.setAttribute("aria-hidden", "true");
  avatar.textContent = role === "user" ? "🧑" : "🤖";

  const bubble = document.createElement("div");
  bubble.className = "bubble";
  bubble.innerHTML = formatText(text);

  if (role === "user") row.append(bubble, avatar);
  else row.append(avatar, bubble);

  el.messages.appendChild(row);
  scrollBottom();
  return bubble;
}

/** 错误气泡（红色）+ 可选的重试按钮 */
function showError(msg, retry) {
  const bubble = addMessage("ai", "");
  bubble.classList.add("error");
  bubble.textContent = "请求失败：" + msg;

  if (retry) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "btn-retry";
    btn.textContent = "重试";
    btn.onclick = function () {
      bubble.parentNode.remove();
      retry();
    };
    bubble.appendChild(btn);
  }
  return bubble;
}

function renderMessages() {
  const s = sessions.find(function (x) {
    return x.id === activeId;
  });
  const list = (s && s.messages) || [];

  el.messages.innerHTML = "";
  if (!list.length) {
    const tip = document.createElement("p");
    tip.className = "chat-empty";
    tip.textContent = "还没有对话，输入内容开始挑战吧～";
    el.messages.appendChild(tip);
    return;
  }

  list.forEach(function (m) {
    addMessage(m.role === "user" ? "user" : "ai", m.content || "");
  });
}

/* =========================================================
   3. 动作
   ========================================================= */

async function openSession(id) {
  activeId = id;
  renderSessions();
  renderHeader();
  closeDrawer();

  const s = sessions.find(function (x) {
    return x.id === id;
  });
  if (!s) return;

  // 新会话已知没有消息，不必再查一次（保证空列表时只有 2 个请求）
  if (s.messages) {
    renderMessages();
    return;
  }

  el.messages.innerHTML = "";
  try {
    const data = await api.loadSession(id); // { id, message: [...] }
    s.messages = (data && data.message) || [];
    if (activeId === id) renderMessages();
  } catch (err) {
    s.messages = null; // 保持 null，下次进入会重新查
    el.messages.innerHTML = "";
    showError(err.message, function () {
      openSession(id);
    });
  }
}

async function createSession() {
  try {
    const id = await api.createSession();
    sessions.unshift({ id: String(id), messages: [] });
    await openSession(String(id));
  } catch (err) {
    el.messages.innerHTML = "";
    showError(err.message, createSession);
  }
}

async function removeSession(id) {
  if (!window.confirm("确定删除会话 " + id + " 吗？")) return;

  try {
    await api.deleteSession(id);
  } catch (err) {
    showError(err.message);
    return;
  }

  sessions = sessions.filter(function (x) {
    return x.id !== id;
  });

  if (activeId !== id) {
    renderSessions();
    return;
  }

  activeId = sessions.length ? sessions[0].id : null;
  renderSessions();
  renderHeader();
  if (activeId) await openSession(activeId);
  else renderMessages();
}

/** 只发请求拿 AI 回复；bubble 传了就复用它（重试时用） */
async function askAI(session, text, bubble) {
  let b = bubble;
  if (!b) {
    b = addMessage("ai", "");
    b.classList.add("typing"); // 光标闪动，表示正在请求
  }

  el.sendBtn.disabled = true;
  el.input.disabled = true;
  try {
    const reply = await api.chat(session.id, text);
    b.classList.remove("typing");
    b.innerHTML = formatText(reply || "（AI 没有返回内容）");
    session.messages.push({ role: "assistant", content: reply || "" });
  } catch (err) {
    b.parentNode.remove();
    showError(err.message, function () {
      askAI(session, text);
    });
  } finally {
    el.sendBtn.disabled = false;
    el.input.disabled = false;
    el.input.focus();
  }
}

async function sendMessage(text) {
  const s = sessions.find(function (x) {
    return x.id === activeId;
  });
  if (!s) {
    showError("还没有会话，点左边的「新建游戏」先建一个");
    return;
  }

  addMessage("user", text);
  if (!s.messages) s.messages = [];
  s.messages.push({ role: "user", content: text });

  await askAI(s, text);
}

/* =========================================================
   4. 交互
   ========================================================= */

function syncBackdrop() {
  const open = el.sidebar.classList.contains("open") || el.info.classList.contains("open");
  el.backdrop.hidden = !open;
}

function toggleDrawer(node) {
  node.classList.toggle("open");
  syncBackdrop();
}

function closeDrawer() {
  el.sidebar.classList.remove("open");
  el.info.classList.remove("open");
  syncBackdrop();
}

function bindEvents() {
  el.newBtn.onclick = createSession;

  el.form.onsubmit = function (e) {
    e.preventDefault(); // 阻止表单默认提交（会刷新页面）
    const text = el.input.value.trim();
    if (!text || el.sendBtn.disabled) return;
    el.input.value = "";
    sendMessage(text);
  };

  el.toggleSidebar.onclick = function () {
    toggleDrawer(el.sidebar);
  };
  el.toggleInfo.onclick = function () {
    toggleDrawer(el.info);
  };
  el.backdrop.onclick = closeDrawer;

  window.addEventListener("keydown", function (e) {
    if (e.key === "Escape") closeDrawer();
  });
}

/* =========================================================
   5. 启动：先查列表，没有会话就新建一个
   ========================================================= */

async function start() {
  cacheEls();
  bindEvents();
  renderSessions();
  renderHeader();
  renderMessages();
  el.modeTip.textContent = "后端接口：/api/sessions · /api/session · /api/chat";

  // 请求 1：查会话列表
  let ids;
  try {
    ids = await api.listSessions();
  } catch (err) {
    el.messages.innerHTML = "";
    showError(err.message, start);
    return;
  }

  sessions = (ids || []).map(function (id) {
    return { id: String(id), messages: null };
  });

  // 请求 2：一个会话都没有 → 新建一局
  if (!sessions.length) {
    await createSession();
    return;
  }

  await openSession(sessions[0].id);
}

// index.html 里的脚本是动态插入的，可能比 body 早执行，所以等 DOM 就绪
if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", start);
} else {
  start();
}
