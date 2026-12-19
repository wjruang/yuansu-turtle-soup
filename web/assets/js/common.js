/* 元素知识海龟汤 · 公共脚本 */
(function () {
  "use strict";

  const PLAYER_KEY = "yhk_player_id_v1";
  const THEME_KEY = "yhk_theme";

  /* ---------- 主题 ---------- */
  function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme === "dark" ? "dark" : "light");
  }
  function initTheme() {
    let saved = null;
    try { saved = localStorage.getItem(THEME_KEY); } catch (_) { /* ignore */ }
    const prefersDark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
    applyTheme(saved || (prefersDark ? "dark" : "light"));
    document.addEventListener("click", function (e) {
      const btn = e.target.closest("#themeToggle");
      if (!btn) return;
      const cur = document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
      const next = cur === "dark" ? "light" : "dark";
      applyTheme(next);
      try { localStorage.setItem(THEME_KEY, next); } catch (_) { /* ignore */ }
    });
  }

  /* ---------- 玩家 ID ---------- */
  function uuid() {
    if (window.crypto && typeof window.crypto.randomUUID === "function") return window.crypto.randomUUID();
    return "p-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 10) + Math.random().toString(36).slice(2, 10);
  }
  function getPlayerId() {
    let id = null;
    try { id = localStorage.getItem(PLAYER_KEY); } catch (_) { /* ignore */ }
    if (!id) {
      id = uuid();
      try { localStorage.setItem(PLAYER_KEY, id); } catch (_) { /* ignore */ }
    }
    return id;
  }

  /* ---------- API ---------- */
  async function api(path, opts) {
    opts = opts || {};
    const headers = Object.assign({}, opts.headers || {});
    const init = { method: opts.method || "GET", headers: headers, credentials: "same-origin" };
    if (opts.body !== undefined) {
      headers["Content-Type"] = "application/json";
      init.body = JSON.stringify(opts.body);
    }
    let res;
    try {
      res = await fetch(path, init);
    } catch (_) {
      const err = new Error("网络连接失败，请检查服务是否启动");
      err.status = 0;
      throw err;
    }
    let data = null;
    try { data = await res.json(); } catch (_) { data = null; }
    if (!res.ok) {
      const msg = (data && data.error && data.error.message) || ("请求失败（HTTP " + res.status + "）");
      const err = new Error(msg);
      err.status = res.status;
      err.payload = data;
      throw err;
    }
    return data;
  }

  /* ---------- 转义 ---------- */
  function esc(value) {
    return String(value === null || value === undefined ? "" : value)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }
  function escAttr(value) { return esc(value); }

  /* ---------- 文本格式 ---------- */
  function pad(n) { return n < 10 ? "0" + n : "" + n; }
  function fmtDate(iso) {
    if (!iso) return "—";
    const d = new Date(iso);
    if (isNaN(d.getTime())) return String(iso);
    return d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate()) + " " + pad(d.getHours()) + ":" + pad(d.getMinutes());
  }
  function diffLabel(d) { return { easy: "简单", medium: "中等", hard: "困难" }[d] || d || "中等"; }
  function diffBadge(d) {
    const cls = d === "easy" ? "badge-easy" : d === "hard" ? "badge-hard" : "badge-medium";
    return '<span class="badge ' + cls + '">' + esc(diffLabel(d)) + "</span>";
  }
  function statusLabel(s) { return { in_progress: "进行中", solved: "已答对", revealed: "已揭晓" }[s] || s || "进行中"; }
  function answerLabel(a) {
    return { yes: "是", no: "否", irrelevant: "无关", both: "是也不是" }[a] || a || "—";
  }
  function answerClass(a) {
    return { yes: "ans-yes", no: "ans-no", irrelevant: "ans-irrelevant", both: "ans-both" }[a] || "ans-irrelevant";
  }
  function categoryLabel(c) { return c || "—"; }
  function groupLabel(g) { return g === null || g === undefined || g === "" ? "—" : "第 " + g + " 族"; }

  /* ---------- Toast ---------- */
  let toastWrap = null;
  function toast(message, type, timeout) {
    if (!toastWrap) {
      toastWrap = document.createElement("div");
      toastWrap.className = "toast-wrap";
      document.body.appendChild(toastWrap);
    }
    const el = document.createElement("div");
    el.className = "toast" + (type ? " " + type : "");
    el.textContent = message;
    toastWrap.appendChild(el);
    const t = timeout || (type === "error" ? 3600 : 2200);
    setTimeout(function () {
      el.style.opacity = "0";
      el.style.transition = "opacity .25s ease";
      setTimeout(function () { if (el.parentNode) el.parentNode.removeChild(el); }, 260);
    }, t);
  }

  /* ---------- 加载/空状态 ---------- */
  function loadingHTML(text) {
    return '<div class="loading"><span class="spinner"></span><span>' + esc(text || "加载中…") + "</span></div>";
  }
  function emptyHTML(title, desc) {
    return '<div class="empty"><b>' + esc(title) + "</b>" + esc(desc || "") + "</div>";
  }
  function debounce(fn, wait) {
    let timer = null;
    return function () {
      const args = arguments;
      const self = this;
      clearTimeout(timer);
      timer = setTimeout(function () { fn.apply(self, args); }, wait || 250);
    };
  }
  function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(text);
    }
    return new Promise(function (resolve, reject) {
      try {
        const ta = document.createElement("textarea");
        ta.value = text;
        ta.style.position = "fixed";
        ta.style.left = "-9999px";
        document.body.appendChild(ta);
        ta.select();
        const ok = document.execCommand("copy");
        document.body.removeChild(ta);
        ok ? resolve() : reject(new Error("复制失败"));
      } catch (e) { reject(e); }
    });
  }

  /* ---------- 实时更新（SSE + 20s 轮询降级） ---------- */
  const updateListeners = new Set();
  let updatesStarted = false;
  let pollTimer = null;
  let pollSince = null;

  function notifyUpdate(evt) {
    updateListeners.forEach(function (cb) {
      try { cb(evt); } catch (e) { console.error(e); }
    });
  }
  function startUpdates() {
    if (updatesStarted) return;
    updatesStarted = true;
    if (/[?&]nosse=1(?:&|$)/.test(window.location.search)) return; // 截图/调试时跳过常驻连接

    pollSince = new Date().toISOString();
    if (window.EventSource) {
      try {
        const es = new EventSource("/api/events");
        const types = ["question.created", "question.updated", "question.deleted", "element.created", "element.updated", "element.deleted"];
        types.forEach(function (t) {
          es.addEventListener(t, function (e) {
            try { notifyUpdate(JSON.parse(e.data)); } catch (_) { /* ignore */ }
          });
        });
        es.onerror = function () { try { es.close(); } catch (_) { /* ignore */ } };
      } catch (_) { /* ignore */ }
    }
    pollTimer = setInterval(async function () {
      try {
        const data = await api("/api/updates?since=" + encodeURIComponent(pollSince));
        if (data && data.now) pollSince = data.now;
        (data && data.events || []).forEach(notifyUpdate);
      } catch (_) { /* ignore polling errors */ }
    }, 20000);
  }
  function onUpdate(cb) {
    updateListeners.add(cb);
    startUpdates();
  }

  /* ---------- 导航高亮 / 公共初始化 ---------- */
  function initNav() {
    const page = document.body.getAttribute("data-page") || "";
    document.querySelectorAll(".nav a[data-nav]").forEach(function (a) {
      if (a.getAttribute("data-nav") === page) a.classList.add("active");
    });
  }
  document.addEventListener("DOMContentLoaded", function () {
    initTheme();
    initNav();
  });

  /* 导出 */
  window.YHK = {
    api: api, esc: esc, escAttr: escAttr, fmtDate: fmtDate, diffLabel: diffLabel, diffBadge: diffBadge,
    statusLabel: statusLabel, answerLabel: answerLabel, answerClass: answerClass,
    categoryLabel: categoryLabel, groupLabel: groupLabel,
    getPlayerId: getPlayerId, toast: toast, loadingHTML: loadingHTML, emptyHTML: emptyHTML,
    debounce: debounce, copyText: copyText, onUpdate: onUpdate, uuid: uuid
  };
})();
