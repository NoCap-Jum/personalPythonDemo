/* =========================================================
   汉字谜盒 · 前端全部逻辑（配置 + 请求后端 + 界面）
   ---------------------------------------------------------
   前端只做三件事：
     1. 把页面画出来（和设计图一致）
     2. 把用户输入发给后端
     3. 把后端返回的文字显示出来（支持 SSE 流式，一个字一个字蹦）
   出题、判题、提示、存会话 —— 全部由后端（FastAPI + 大模型）负责。

   ============ 后端接口约定 ============
   统一返回 application/json（聊天接口除外）
   鉴权（可选）：请求头 Authorization: Bearer <token>
   时间字段：ISO 字符串（"2026-04-08T15:02:02"）或毫秒时间戳都可以

   1) 获取会话列表
      GET  /api/sessions
      200  [ { "id": "2026-04-08_15-02-02",
               "name": "2026-04-08_15-02-02",   // 可选，列表和标题显示的名字；不传就用 createdAt 格式化
               "createdAt": "2026-04-08T15:02:02" } ]

   2) 新建会话
      POST /api/sessions
      201  { "id": "...", "name": "...", "createdAt": "...",
             "messages": [ ... ] }   // 可选：把开场白一起返回，前端就不用再查一次

   3) 删除会话
      DELETE /api/sessions/{id}
      200 / 204  无响应体

   4) 获取某会话的历史消息
      GET  /api/sessions/{id}/messages
      200  [ { "id": 1,
               "role": "assistant",      // "user" 或 "assistant"（"ai"、"bot" 也兼容）
               "content": "谜面：一箭穿心（打一字）",
               "createdAt": "..." } ]

   5) 发送消息并获取 AI 回复
      POST /api/sessions/{id}/chat
      请求体  { "content": "必" }

      方式 A：SSE 流式（下面配置 STREAM = true）
        响应头 Content-Type: text/event-stream
        每帧以空行分隔，data 里是 JSON：
          data: {"delta":"真聪明"}\n\n            // 增量文本，可以有多帧
          data: {"delta":"！就是「必」字！"}
          data: {"done":true,"messageId":12}\n\n   // 结束帧
          data: {"error":"模型调用失败"}\n\n       // 出错帧
        （data 里如果不是合法 JSON，会被当成纯文本增量处理）

      方式 B：一次性返回（STREAM = false）
        200  { "reply": "真聪明！就是「必」字！要不要再来一题？" }

   ============ 错误约定 ============
   非 2xx 时返回 { "message": "错误原因" }，前端会显示成红色气泡并给出「重试」按钮。
   ========================================================= */

(function () {
  "use strict";

  /* =========================================================
     一、配置（后端地址、接口路径、流式开关都在这里改）
     ========================================================= */
  const CONFIG = {
    // 后端根地址。
    // 留空 ""  = 同源请求（FastAPI 直接托管 static 目录时用这个，最省事）
    // 填地址  = 前后端分开跑，例如 "http://localhost:8000"（此时后端要开 CORS）
    BASE_URL: "",

    // 接口路径：改成和你 FastAPI 里 @app.get / @app.post 的路径一致即可
    // {id} 会被替换成会话 id
    PATHS: {
      sessions: "/api/sessions",
      messages: "/api/sessions/{id}/messages",
      chat: "/api/sessions/{id}/chat"
    },

    // true  = 聊天接口返回 SSE 流（text/event-stream）
    // false = 聊天接口一次性返回 JSON（{ "reply": "..." }）
    STREAM: true,

    // 打开页面时如果会话列表为空，是否自动新建一局
    AUTO_CREATE_FIRST_SESSION: true,

    // 登录令牌在 localStorage 里的键名（后端用 JWT 时才需要）
    TOKEN_KEY: "hanzi_token",

    // 单次请求超时（毫秒）
    TIMEOUT: 60000
  };

  /* =========================================================
     二、数据层：请求后端（UI 只调用 api.xxx，不直接碰 fetch）
     ========================================================= */

  /** 错误对象 */
  class ApiError extends Error {
    constructor(message, status) {
      super(message);
      this.name = "ApiError";
      this.status = status;
    }
  }

  function getToken() {
    try {
      return localStorage.getItem(CONFIG.TOKEN_KEY);
    } catch (e) {
      return null;
    }
  }

  function setToken(token) {
    try {
      if (token) localStorage.setItem(CONFIG.TOKEN_KEY, token);
      else localStorage.removeItem(CONFIG.TOKEN_KEY);
    } catch (e) {
      /* 忽略 */
    }
  }

  /** 拼完整地址：BASE_URL + 路径，并把 {id} 换成真实 id */
  function buildUrl(path, id) {
    const base = (CONFIG.BASE_URL || "").replace(/\/+$/, "");
    const real = id === undefined ? path : path.replace("{id}", encodeURIComponent(id));
    return base + real;
  }

  function buildHeaders(extra) {
    const headers = Object.assign({ "Content-Type": "application/json" }, extra || {});
    const token = getToken();
    if (token) headers.Authorization = "Bearer " + token;
    return headers;
  }

  /** 普通 JSON 请求 */
  async function request(path, options) {
    const opts = options || {};
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), CONFIG.TIMEOUT);

    let res;
    try {
      res = await fetch(buildUrl(path, opts.id), {
        method: opts.method || "GET",
        headers: buildHeaders(),
        body: opts.body ? JSON.stringify(opts.body) : undefined,
        signal: controller.signal
      });
    } catch (err) {
      clearTimeout(timer);
      if (err.name === "AbortError") throw new ApiError("请求超时，请稍后重试", 0);
      throw new ApiError("无法连接后端服务，请确认后端已启动、地址是否正确", 0);
    }

    if (!res.ok) {
      let msg = "请求失败（HTTP " + res.status + "）";
      try {
        const data = await res.json();
        if (data && (data.message || data.detail)) msg = data.message || data.detail;
      } catch (e) {
        /* 响应不是 JSON，忽略 */
      }
      clearTimeout(timer);
      throw new ApiError(msg, res.status);
    }

    clearTimeout(timer);
    if (res.status === 204) return null;
    const text = await res.text();
    return text ? JSON.parse(text) : null;
  }

  /** 解析一帧 SSE（只认 data: 开头的行） */
  function handleEventBlock(block, onDelta) {
    let out = "";
    const lines = block.split("\n");
    for (const line of lines) {
      if (!line.startsWith("data:")) continue; // 忽略 event: / id: / 注释行
      const raw = line.slice(5).trim();
      if (!raw || raw === "[DONE]") continue;

      let data;
      try {
        data = JSON.parse(raw);
      } catch (e) {
        out += raw; // 不是 JSON，就当作纯文本增量
        if (onDelta) onDelta(raw);
        continue;
      }

      if (data.error) throw new ApiError(data.error, 500);
      const piece = data.delta || data.content;
      if (typeof piece === "string" && piece) {
        out += piece;
        if (onDelta) onDelta(piece);
      }
      // data.done / data.messageId 不需要处理
    }
    return out;
  }

  /** 发送消息并拿回 AI 回复 */
  async function chatRequest(id, content, handlers) {
    const h = handlers || {};
    const controller = new AbortController();
    if (h.signal) h.signal.addEventListener("abort", () => controller.abort());
    const timer = setTimeout(() => controller.abort(), CONFIG.TIMEOUT);

    let res;
    try {
      res = await fetch(buildUrl(CONFIG.PATHS.chat, id), {
        method: "POST",
        headers: buildHeaders({
          Accept: CONFIG.STREAM ? "text/event-stream" : "application/json"
        }),
        body: JSON.stringify({ content: content }),
        signal: controller.signal
      });
    } catch (err) {
      clearTimeout(timer);
      if (err.name === "AbortError") throw new ApiError("请求超时，请稍后重试", 0);
      throw new ApiError("无法连接后端服务，请确认后端已启动、地址是否正确", 0);
    }

    if (!res.ok) {
      let msg = "请求失败（HTTP " + res.status + "）";
      try {
        const data = await res.json();
        if (data && (data.message || data.detail)) msg = data.message || data.detail;
      } catch (e) {
        /* 忽略 */
      }
      clearTimeout(timer);
      throw new ApiError(msg, res.status);
    }

    // 以响应头为准判断是流式还是一次性返回（比配置更可靠）
    const contentType = res.headers.get("Content-Type") || "";
    const isSse =
      CONFIG.STREAM && res.body && contentType.indexOf("text/event-stream") !== -1;

    // 一次性返回
    if (!isSse) {
      const raw = await res.text();
      clearTimeout(timer);
      if (!raw) return "";
      try {
        const data = JSON.parse(raw);
        const text = (data && (data.reply || data.content || data.message)) || "";
        if (h.onDelta) h.onDelta(text);
        return text;
      } catch (e) {
        // 不是 JSON：如果长得像 SSE 就按 SSE 解析，否则当纯文本
        if (/^\s*(data:|event:)/m.test(raw)) {
          let out = "";
          raw.split("\n\n").forEach(function (block) {
            if (block.trim()) out += handleEventBlock(block, h.onDelta);
          });
          return out;
        }
        if (h.onDelta) h.onDelta(raw);
        return raw;
      }
    }

    // 流式读取
    const reader = res.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";
    let full = "";

    try {
      for (;;) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        const blocks = buffer.split("\n\n");
        buffer = blocks.pop(); // 最后一段可能不完整，留到下一轮
        for (const block of blocks) {
          if (!block.trim()) continue;
          full += handleEventBlock(block, h.onDelta);
        }
      }
      if (buffer.trim()) full += handleEventBlock(buffer, h.onDelta);
    } catch (err) {
      if (err instanceof ApiError) throw err;
      throw new ApiError("接收回复时出错：" + err.message, 0);
    } finally {
      clearTimeout(timer);
    }

    return full;
  }

  const api = {
    setToken: setToken,
    getToken: getToken,

    async listSessions() {
      const data = await request(CONFIG.PATHS.sessions);
      return Array.isArray(data) ? data : [];
    },

    async createSession() {
      return await request(CONFIG.PATHS.sessions, { method: "POST" });
    },

    async deleteSession(id) {
      return await request(CONFIG.PATHS.sessions + "/{id}", { method: "DELETE", id: id });
    },

    async listMessages(id) {
      const data = await request(CONFIG.PATHS.messages, { id: id });
      return Array.isArray(data) ? data : [];
    },

    chat: chatRequest
  };

  /* =========================================================
     三、界面层（只负责展示与交互）
     ========================================================= */

  /* ---------- DOM ---------- */
  const el = {
    list: document.getElementById("sessionList"),
    emptyTip: document.getElementById("emptyTip"),
    newBtn: document.getElementById("newGameBtn"),
    meta: document.getElementById("sessionMeta"),
    messages: document.getElementById("messages"),
    form: document.getElementById("chatForm"),
    input: document.getElementById("userInput"),
    sendBtn: document.getElementById("sendBtn"),
    sidebar: document.getElementById("sidebar"),
    info: document.getElementById("info"),
    backdrop: document.getElementById("backdrop"),
    toggleSidebar: document.getElementById("toggleSidebar"),
    toggleInfo: document.getElementById("toggleInfo"),
    modeTip: document.getElementById("modeTip")
  };

  /* ---------- 状态 ---------- */
  let sessions = [];    // [{ id, name, createdAt, messages }]
  let activeId = null;
  let streaming = false; // 是否正在接收 AI 回复

  /* ---------- 工具 ---------- */
  function escapeHtml(str) {
    return String(str).replace(/[&<>"']/g, (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])
    );
  }

  /**
   * 把后端返回的纯文本转成安全的 HTML，并做两处显示高亮：
   *   谜面：xxx（打一字）  → 白色加粗
   *   「必」 / “必”        → 金黄色
   * 纯显示效果，不影响任何逻辑。
   */
  function formatMessage(text) {
    let html = escapeHtml(text || "");
    html = html.replace(
      /谜面：([^<\n]*?（打一字）)/g,
      '谜面：<span class="riddle">$1</span>'
    );
    html = html.replace(/「([^」\n]{1,8})」/g, '<span class="answer">$1</span>');
    html = html.replace(/“([^”\n]{1,8})”/g, '<span class="answer">$1</span>');
    return html;
  }

  /** 后端没给 name 时，用 createdAt 生成 2026-04-08_15-02-02 这样的名字 */
  function sessionLabel(s) {
    if (s.name) return s.name;
    if (!s.createdAt) return String(s.id);
    const d = new Date(s.createdAt);
    if (isNaN(d.getTime())) return String(s.id);
    const p = (n) => String(n).padStart(2, "0");
    return (
      `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}_` +
      `${p(d.getHours())}-${p(d.getMinutes())}-${p(d.getSeconds())}`
    );
  }

  function currentSession() {
    return sessions.find((s) => s.id === activeId) || null;
  }

  /** role 兼容：assistant / ai / bot 都当作 AI 消息 */
  function isAiRole(role) {
    return role === "assistant" || role === "ai" || role === "bot";
  }

  function scrollToBottom() {
    el.messages.scrollTop = el.messages.scrollHeight;
  }

  function setSending(on) {
    streaming = on;
    el.sendBtn.disabled = on;
    el.sendBtn.setAttribute("aria-busy", on ? "true" : "false");
  }

  /* ---------- 渲染：左侧会话列表 ---------- */
  function renderSessions() {
    el.list.innerHTML = "";
    el.emptyTip.hidden = sessions.length > 0;

    sessions.forEach((s) => {
      const li = document.createElement("li");
      li.className = "session-item" + (s.id === activeId ? " active" : "");

      const nameBtn = document.createElement("button");
      nameBtn.type = "button";
      nameBtn.className = "session-name";
      nameBtn.textContent = sessionLabel(s);
      nameBtn.title = "切换到会话 " + sessionLabel(s);
      nameBtn.addEventListener("click", () => switchSession(s.id));

      const delBtn = document.createElement("button");
      delBtn.type = "button";
      delBtn.className = "btn-del";
      delBtn.textContent = "✕";
      delBtn.title = "删除";
      delBtn.setAttribute("aria-label", "删除会话 " + sessionLabel(s));
      delBtn.addEventListener("click", () => removeSession(s.id));

      li.append(nameBtn, delBtn);
      el.list.appendChild(li);
    });
  }

  function renderHeader() {
    const s = currentSession();
    el.meta.textContent = s ? "会话创建 " + sessionLabel(s) : "会话创建 --";
  }

  function renderModeTip() {
    if (!el.modeTip) return;
    el.modeTip.textContent =
      "后端接口：" + (CONFIG.BASE_URL ? CONFIG.BASE_URL : "同源 " + CONFIG.PATHS.sessions);
  }

  /* ---------- 渲染：消息区 ---------- */
  function createRow(role) {
    const row = document.createElement("div");
    row.className = "msg " + (role === "ai" ? "ai" : "user");

    const avatar = document.createElement("div");
    avatar.className = "avatar";
    avatar.setAttribute("aria-hidden", "true");
    avatar.textContent = role === "ai" ? "🤖" : "🧑";

    const bubble = document.createElement("div");
    bubble.className = "bubble";

    if (role === "ai") row.append(avatar, bubble);
    else row.append(bubble, avatar);

    return { row: row, bubble: bubble };
  }

  function appendMessage(role, content) {
    const { row, bubble } = createRow(role);
    bubble.innerHTML = formatMessage(content);
    el.messages.appendChild(row);
    scrollToBottom();
    return { row: row, bubble: bubble };
  }

  function renderMessages() {
    el.messages.innerHTML = "";
    const s = currentSession();
    const list = (s && s.messages) || [];

    if (!list.length) {
      const tip = document.createElement("p");
      tip.className = "chat-empty";
      tip.textContent = "还没有对话，输入内容开始挑战吧～";
      el.messages.appendChild(tip);
      return;
    }

    list.forEach((m) => {
      appendMessage(isAiRole(m.role) ? "ai" : "user", m.content);
    });
  }

  /** 请求失败时的红色气泡 + 重试按钮 */
  function showError(err, onRetry) {
    const { row, bubble } = createRow("ai");
    bubble.classList.add("error");

    const text = document.createElement("span");
    text.textContent = "请求失败：" + (err && err.message ? err.message : "未知错误");
    bubble.appendChild(text);

    if (onRetry) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "btn-retry";
      btn.textContent = "重试";
      btn.addEventListener("click", () => {
        row.remove();
        onRetry();
      });
      bubble.appendChild(btn);
    }

    el.messages.appendChild(row);
    scrollToBottom();
  }

  /* ---------- 会话操作（全部走后端接口） ---------- */
  async function loadMessages(id) {
    const s = sessions.find((x) => x.id === id);
    if (!s) return;
    try {
      s.messages = await api.listMessages(id);
      if (activeId === id) renderMessages();
    } catch (err) {
      if (activeId === id) {
        el.messages.innerHTML = "";
        showError(err, () => loadMessages(id));
      }
    }
  }

  async function createSession() {
    try {
      const s = await api.createSession();
      // 后端可能直接带回开场消息；没带就再查一次
      if (!Array.isArray(s.messages)) s.messages = await api.listMessages(s.id);

      sessions.unshift(s);
      activeId = s.id;
      renderSessions();
      renderHeader();
      renderMessages();
      closeDrawers();
    } catch (err) {
      window.alert("新建游戏失败：" + err.message);
    }
  }

  async function switchSession(id) {
    if (id === activeId) {
      closeDrawers();
      return;
    }
    activeId = id;
    renderSessions();
    renderHeader();
    el.messages.innerHTML = "";
    closeDrawers();
    await loadMessages(id);
  }

  async function removeSession(id) {
    const target = sessions.find((s) => s.id === id) || { id: id };
    if (!window.confirm("确定删除会话 " + sessionLabel(target) + " 吗？")) return;

    try {
      await api.deleteSession(id);
    } catch (err) {
      window.alert("删除失败：" + err.message);
      return;
    }

    sessions = sessions.filter((s) => s.id !== id);
    if (activeId === id) {
      activeId = sessions.length ? sessions[0].id : null;
      renderHeader();
      if (activeId) await loadMessages(activeId);
      else renderMessages();
    }
    renderSessions();
  }

  /* ---------- 发送消息 + 接收 AI 回复 ---------- */
  async function sendMessage(text, isRetry) {
    const s = currentSession();
    if (!s) return;

    if (!isRetry) {
      appendMessage("user", text);
      s.messages = s.messages || [];
      s.messages.push({ role: "user", content: text });
    }

    const { row, bubble } = createRow("ai");
    bubble.classList.add("typing");
    bubble.innerHTML = '<span class="thinking"><i></i><i></i><i></i></span>';
    el.messages.appendChild(row);
    scrollToBottom();

    setSending(true);
    let full = "";
    let started = false;

    try {
      full = await api.chat(s.id, text, {
        onDelta: function (delta) {
          if (!delta) return;
          started = true;
          full += delta;
          bubble.innerHTML = formatMessage(full);
          scrollToBottom();
        }
      });

      if (!started && full) {
        bubble.innerHTML = formatMessage(full);
      }
      bubble.classList.remove("typing");
      s.messages.push({ role: "assistant", content: full });
    } catch (err) {
      row.remove();
      showError(err, function () {
        sendMessage(text, true);
      });
    } finally {
      setSending(false);
      el.input.focus();
    }
  }

  function handleSubmit(e) {
    e.preventDefault();
    const text = el.input.value.trim();
    if (!text || streaming) return;
    if (!currentSession()) {
      window.alert("请先新建一局游戏");
      return;
    }
    el.input.value = "";
    sendMessage(text, false);
  }

  /* ---------- 移动端抽屉 ---------- */
  function openDrawer(node, btn) {
    node.classList.add("open");
    el.backdrop.hidden = false;
    btn.setAttribute("aria-expanded", "true");
  }

  function closeDrawers() {
    el.sidebar.classList.remove("open");
    el.info.classList.remove("open");
    el.backdrop.hidden = true;
    el.toggleSidebar.setAttribute("aria-expanded", "false");
    el.toggleInfo.setAttribute("aria-expanded", "false");
  }

  /* ---------- 初始化 ---------- */
  async function init() {
    renderModeTip();

    el.form.addEventListener("submit", handleSubmit);
    el.newBtn.addEventListener("click", createSession);

    el.toggleSidebar.addEventListener("click", function () {
      const open = el.sidebar.classList.contains("open");
      closeDrawers();
      if (!open) openDrawer(el.sidebar, el.toggleSidebar);
    });
    el.toggleInfo.addEventListener("click", function () {
      const open = el.info.classList.contains("open");
      closeDrawers();
      if (!open) openDrawer(el.info, el.toggleInfo);
    });
    el.backdrop.addEventListener("click", closeDrawers);
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") closeDrawers();
    });

    try {
      sessions = await api.listSessions();

      if (!sessions.length && CONFIG.AUTO_CREATE_FIRST_SESSION) {
        const s = await api.createSession();
        if (!Array.isArray(s.messages)) s.messages = await api.listMessages(s.id);
        sessions.unshift(s);
      }

      if (sessions.length) {
        activeId = sessions[0].id;
        renderSessions();
        renderHeader();
        await loadMessages(activeId);
      } else {
        renderSessions();
        renderHeader();
        renderMessages();
      }
    } catch (err) {
      el.messages.innerHTML = "";
      showError(err, function () {
        location.reload();
      });
    }
  }

  // app.js 是在 <head> 里动态加载的，等 DOM 解析完再初始化
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
