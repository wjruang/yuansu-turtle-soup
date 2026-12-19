/* 管理后台 */
(function () {
  "use strict";
  const { api, esc, fmtDate, diffBadge, toast, debounce, copyText, loadingHTML, emptyHTML, onUpdate } = window.YHK;
  const $ = function (id) { return document.getElementById(id); };

  const state = {
    authed: false,
    tab: "overview",
    tokens: null,
    q: { q: "", status: "", page: 1, pageSize: 10, total: 0, loading: false },
    el: { q: "", items: [], coverage: null, missingShown: false, loading: false },
    up: { previewType: null, previewMode: null, previewItems: null },
    modal: { onSave: null, kind: null, id: null }
  };

  /* ================= 登录 ================= */
  function showLoginError(text) {
    const box = $("loginError");
    box.hidden = !text;
    box.textContent = text || "";
  }
  function setAuth(v) {
    state.authed = !!v;
    $("loginView").hidden = state.authed;
    $("appView").hidden = !state.authed;
    if (state.authed) { loadState(); }
  }
  async function checkAuth() {
    try {
      const r = await api("/api/admin/session");
      setAuth(!!r.authenticated);
    } catch (_) {
      setAuth(false);
    }
  }
  $("loginForm").addEventListener("submit", async function (e) {
    e.preventDefault();
    const token = $("loginToken").value.trim();
    if (!token) { showLoginError("请输入管理员令牌"); return; }
    const btn = $("loginBtn");
    btn.disabled = true;
    btn.textContent = "登录中…";
    try {
      await api("/api/admin/session", { method: "POST", body: { token: token } });
      showLoginError("");
      $("loginToken").value = "";
      toast("登录成功", "ok");
      setAuth(true);
    } catch (err) {
      showLoginError(err.message || "登录失败");
    } finally {
      btn.disabled = false;
      btn.textContent = "登录";
    }
  });
  $("logoutBtn").addEventListener("click", async function () {
    try { await api("/api/admin/session", { method: "DELETE" }); } catch (_) { /* ignore */ }
    setAuth(false);
    toast("已退出登录", "ok");
  });

  /* ================= 标签页 ================= */
  function switchTab(name) {
    state.tab = name;
    document.querySelectorAll("#adminTabs .tab").forEach(function (t) {
      t.classList.toggle("active", t.getAttribute("data-tab") === name);
    });
    document.querySelectorAll(".tab-panel").forEach(function (p) {
      p.classList.toggle("active", p.id === "tab-" + name);
    });
    if (name === "overview") loadState();
    if (name === "questions") loadQuestions();
    if (name === "elements") loadElements();
    if (name === "tokens") loadTokens();
  }
  $("adminTabs").addEventListener("click", function (e) {
    const t = e.target.closest(".tab[data-tab]");
    if (t) switchTab(t.getAttribute("data-tab"));
  });
  document.addEventListener("click", function (e) {
    const g = e.target.closest("[data-goto-tab]");
    if (g) switchTab(g.getAttribute("data-goto-tab"));
  });
  $("refreshBtn").addEventListener("click", function () {
    loadState();
    if (state.tab === "questions") loadQuestions();
    if (state.tab === "elements") loadElements();
    if (state.tab === "tokens") renderTokens();
    toast("已刷新", "ok");
  });

  /* ================= 概览 ================= */
  const EVENT_LABELS = {
    "question.created": "新增题目", "question.updated": "更新题目", "question.deleted": "删除题目",
    "element.created": "新增知识卡", "element.updated": "更新知识卡", "element.deleted": "删除知识卡"
  };
  function eventObject(evt) {
    const p = evt.payload || {};
    if (String(evt.type || "").indexOf("question.") === 0) return p.id || p.questionId || "—";
    return p.symbol || p.key || "—";
  }
  async function loadState() {
    try {
      const r = await api("/api/admin/state");
      state.tokens = r.tokens || null;
      $("statQPub").textContent = r.questions.published;
      $("statQDraft").textContent = r.questions.draft;
      $("statEUploaded").textContent = r.elements.total;
      $("statECoverage").textContent = r.elements.total + "/" + r.elements.catalog;
      $("statPlayers").textContent = r.players;
      $("statSolved").textContent = r.solved;
      $("baseUrlText").textContent = "站点地址：" + r.baseUrl + " · 会话有效期约 " + r.sessionTtlHours + " 小时（Cookie 登录）";
      const evts = r.recentEvents || [];
      if (!evts.length) {
        $("recentEvents").innerHTML = emptyHTML("还没有更新记录", "上传或编辑题目/知识卡后会出现在这里。");
      } else {
        $("recentEvents").innerHTML = evts.map(function (evt) {
          const p = evt.payload || {};
          return '<div class="list-item"><div class="main"><b>' + esc(EVENT_LABELS[evt.type] || evt.type) + " · " + esc(eventObject(evt)) +
            (p.version ? ' <span class="badge">v' + esc(p.version) + "</span>" : "") + "</b><span>" + esc(fmtDate(evt.createdAt)) + "</span></div></div>";
        }).join("");
      }
      renderTokens();
    } catch (err) {
      if (err.status === 401) { setAuth(false); return; }
      toast(err.message || "加载概览失败", "error");
    }
  }

  /* ================= 令牌 ================= */
  function maskToken(t) {
    if (!t) return "（未配置）";
    if (t.length <= 10) return t.slice(0, 2) + "…" + t.slice(-2);
    return t.slice(0, 6) + "…" + t.slice(-4);
  }
  const TOKEN_META = [
    ["admin", "管理员令牌", "ADMIN_TOKEN", "用于登录后台（请不要交给上传用的 AI）"],
    ["questionUpload", "题目上传令牌", "QUESTION_UPLOAD_TOKEN", "交给负责整理并上传题目的 AI"],
    ["elementUpload", "知识卡上传令牌", "ELEMENT_UPLOAD_TOKEN", "交给负责整理并上传元素知识卡的 AI"]
  ];
  function renderTokens() {
    const wrap = $("tokenList");
    if (!state.tokens) { wrap.innerHTML = loadingHTML("正在加载令牌…"); return; }
    wrap.innerHTML = TOKEN_META.map(function (meta) {
      const key = meta[0], full = state.tokens[key] || "";
      return '<div class="prop-item" style="grid-template-columns: minmax(180px, 260px) 1fr; align-items:start;">' +
        "<div><b>" + esc(meta[1]) + "</b><div class=\"muted small\" style=\"margin-top:4px;\">.env 键名：<code>" + esc(meta[2]) + "</code><br>" + esc(meta[3]) + "</div></div>" +
        '<div class="row" style="gap:8px;">' +
          '<code class="token-text" data-token-text="' + key + '" style="word-break:break-all;">' + esc(maskToken(full)) + "</code>" +
          '<button class="btn btn-sm btn-ghost" type="button" data-token-toggle="' + key + '">显示</button>' +
          '<button class="btn btn-sm btn-ghost" type="button" data-token-copy="' + key + '">复制</button>' +
        "</div></div>";
    }).join("");
  }
  $("tokenList").addEventListener("click", async function (e) {
    const tgl = e.target.closest("[data-token-toggle]");
    if (tgl) {
      const key = tgl.getAttribute("data-token-toggle");
      const full = (state.tokens && state.tokens[key]) || "";
      const code = $("tokenList").querySelector('[data-token-text="' + key + '"]');
      const showing = tgl.getAttribute("data-showing") === "1";
      if (showing) { code.textContent = maskToken(full); tgl.textContent = "显示"; tgl.setAttribute("data-showing", "0"); }
      else { code.textContent = full || "（未配置）"; tgl.textContent = "隐藏"; tgl.setAttribute("data-showing", "1"); }
      return;
    }
    const cp = e.target.closest("[data-token-copy]");
    if (cp) {
      const key = cp.getAttribute("data-token-copy");
      const full = (state.tokens && state.tokens[key]) || "";
      if (!full) { toast("令牌未配置", "error"); return; }
      try { await copyText(full); toast("已复制", "ok"); } catch (_) { toast("复制失败，请手动选中复制", "error"); }
    }
  });

  /* ================= 弹窗 ================= */
  function openModal(opts) {
    state.modal.onSave = opts.onSave || null;
    state.modal.kind = opts.kind || null;
    state.modal.id = opts.id || null;
    $("modalTitle").textContent = opts.title || "编辑";
    $("modalHint").textContent = opts.hint || "";
    $("modalJson").value = opts.text || "";
    $("modalJson").readOnly = !!opts.readonly;
    $("modalSave").hidden = !!opts.readonly;
    $("modalError").hidden = true;
    $("modalBackdrop").classList.add("open");
    $("modalBackdrop").setAttribute("aria-hidden", "false");
  }
  function closeModal() {
    $("modalBackdrop").classList.remove("open");
    $("modalBackdrop").setAttribute("aria-hidden", "true");
    state.modal.onSave = null;
    state.modal.kind = null;
    state.modal.id = null;
  }
  function showModalError(msg) {
    const box = $("modalError");
    box.hidden = !msg;
    box.innerHTML = msg ? "<b>保存失败</b><br>" + esc(msg).replace(/\n/g, "<br>") : "";
  }
  $("modalClose").addEventListener("click", closeModal);
  $("modalCancel").addEventListener("click", closeModal);
  $("modalBackdrop").addEventListener("click", function (e) {
    if (e.target === $("modalBackdrop")) closeModal();
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && $("modalBackdrop").classList.contains("open")) closeModal();
  });
  $("modalSave").addEventListener("click", async function () {
    if (!state.modal.onSave) return;
    let obj;
    try { obj = JSON.parse($("modalJson").value); }
    catch (err) { showModalError("JSON 解析失败：" + err.message); return; }
    const btn = $("modalSave");
    btn.disabled = true;
    btn.textContent = "保存中…";
    try {
      await state.modal.onSave(obj);
      closeModal();
    } catch (err) {
      showModalError(err.message || "保存失败");
    } finally {
      btn.disabled = false;
      btn.textContent = "保存";
    }
  });

  /* ================= 题目管理 ================= */
  function pageButtons(container, page, total, pageSize, onGo) {
    const pages = Math.max(1, Math.ceil(total / pageSize));
    if (pages <= 1) { container.innerHTML = ""; return; }
    let html = '<button type="button" data-page="' + (page - 1) + '" ' + (page <= 1 ? "disabled" : "") + ">上一页</button>";
    const start = Math.max(1, Math.min(page - 2, pages - 4));
    const end = Math.min(pages, start + 4);
    for (let i = start; i <= end; i++) {
      html += '<button type="button" data-page="' + i + '" class="' + (i === page ? "active" : "") + '">' + i + "</button>";
    }
    html += '<button type="button" data-page="' + (page + 1) + '" ' + (page >= pages ? "disabled" : "") + ">下一页</button>";
    container.innerHTML = html;
    container.onclick = function (e) {
      const b = e.target.closest("button[data-page]");
      if (!b || b.disabled) return;
      const p = parseInt(b.getAttribute("data-page"), 10);
      if (!isNaN(p) && p >= 1 && p <= pages) onGo(p);
    };
  }
  function statusBadge(s) {
    return s === "published"
      ? '<span class="badge badge-ok">已发布</span>'
      : '<span class="badge badge-draft">草稿</span>';
  }
  function editableQuestion(q) {
    return {
      title: q.title || "",
      surface: q.surface || [],
      difficulty: q.difficulty || "medium",
      tags: q.tags || [],
      relatedElements: q.relatedElements || [],
      hints: q.hints || [],
      presetQuestions: q.presetQuestions || [],
      answer: q.answer || {},
      explanation: q.explanation || [],
      cardUnlock: q.cardUnlock || "after_solve",
      scoring: q.scoring || { base: 100, wrongGuessPenalty: 5, maxAttempts: 0 },
      status: q.status || "published",
      source: q.source === undefined ? null : q.source
    };
  }
  function batchErrorLines(res) {
    const lines = [];
    (res.items || []).forEach(function (it) {
      const name = it.id || it.key || it.symbol || ("第 " + (Number(it.index) + 1) + " 条");
      (it.errors || []).forEach(function (er) {
        lines.push(name + "：" + (er.field ? er.field + " — " : "") + (er.message || er.code || "校验失败"));
      });
    });
    return lines.join("\n");
  }
  async function loadQuestions() {
    if (state.q.loading) return;
    state.q.loading = true;
    const tbody = $("qList");
    tbody.innerHTML = '<tr><td colspan="8">' + loadingHTML("正在加载题目…") + "</td></tr>";
    try {
      const p = new URLSearchParams({ q: state.q.q, status: state.q.status, page: String(state.q.page), pageSize: String(state.q.pageSize) });
      const r = await api("/api/admin/questions?" + p.toString());
      state.q.total = r.total || 0;
      const items = r.items || [];
      if (!items.length) {
        tbody.innerHTML = '<tr><td colspan="8">' + emptyHTML("没有题目", "可以点击右上角「新建题目」，或用 AI 提示词 / 粘贴 JSON 导入。") + "</td></tr>";
      } else {
        tbody.innerHTML = items.map(function (it) {
          return "<tr>" +
            '<td><code>' + esc(it.id) + "</code></td>" +
            "<td>" + esc(it.title) + "</td>" +
            "<td>" + diffBadge(it.difficulty) + "</td>" +
            '<td class="muted small">' + esc((it.tags || []).join("、") || "—") + "</td>" +
            "<td>v" + esc(it.version) + "</td>" +
            "<td>" + statusBadge(it.status) + "</td>" +
            '<td class="muted small">' + esc(fmtDate(it.updatedAt)) + "</td>" +
            '<td class="actions">' +
              '<button class="btn btn-sm btn-ghost" type="button" data-q-action="view" data-qid="' + esc(it.id) + '">查看</button>' +
              '<button class="btn btn-sm btn-primary" type="button" data-q-action="edit" data-qid="' + esc(it.id) + '">编辑</button>' +
              '<button class="btn btn-sm btn-ghost" type="button" data-q-action="toggle" data-qid="' + esc(it.id) + '" data-status="' + esc(it.status) + '">' + (it.status === "published" ? "转草稿" : "发布") + "</button>" +
              '<button class="btn btn-sm btn-danger" type="button" data-q-action="delete" data-qid="' + esc(it.id) + '">删除</button>' +
            "</td></tr>";
        }).join("");
      }
      pageButtons($("qPager"), state.q.page, state.q.total, state.q.pageSize, function (p) { state.q.page = p; loadQuestions(); });
    } catch (err) {
      if (err.status === 401) { setAuth(false); return; }
      tbody.innerHTML = '<tr><td colspan="8">' + emptyHTML("加载失败", err.message || "请稍后重试") + "</td></tr>";
    } finally {
      state.q.loading = false;
    }
  }
  $("qSearchBtn").addEventListener("click", function () {
    state.q.q = $("qSearch").value.trim();
    state.q.status = $("qStatus").value;
    state.q.page = 1;
    loadQuestions();
  });
  $("qSearch").addEventListener("keydown", function (e) {
    if (e.key === "Enter") { $("qSearchBtn").click(); }
  });
  $("qNewBtn").addEventListener("click", function () {
    const template = {
      id: "q-new-001",
      title: "<题目标题>",
      surface: ["<汤面第一段>", "<汤面第二段>"],
      difficulty: "medium",
      tags: ["<标签>"],
      relatedElements: ["H"],
      hints: [{ level: 1, text: "<一级提示>", cost: 10 }],
      presetQuestions: [{ id: "p1", text: "<预设问题>", answer: "yes" }],
      answer: { symbol: "H", name: "氢", atomicNumber: 1 },
      explanation: ["<汤底与推理链>"],
      cardUnlock: "after_solve",
      scoring: { base: 100, wrongGuessPenalty: 5, maxAttempts: 0 },
      status: "draft",
      source: "管理员新建"
    };
    openModal({
      kind: "question", id: null, title: "新建题目",
      hint: "请填写所有占位内容后保存。id 必填且全局唯一；status=draft 表示暂不对玩家公开。保存后进入列表。",
      text: JSON.stringify(template, null, 2),
      onSave: async function (obj) {
        const r = await api("/api/questions/batch", { method: "POST", body: { mode: "upsert", items: [obj] } });
        if (r.summary && r.summary.errors) throw new Error(batchErrorLines(r) || "校验失败");
        toast("已保存题目", "ok");
        loadQuestions();
        loadState();
      }
    });
  });
  async function patchQuestionStatus(qid, status) {
    try {
      await api("/api/questions/" + encodeURIComponent(qid), { method: "PATCH", body: { status: status } });
      toast(status === "published" ? "已发布" : "已转为草稿", "ok");
      loadQuestions();
      loadState();
    } catch (err) {
      toast(err.message || "操作失败", "error");
    }
  }
  $("qList").addEventListener("click", async function (e) {
    const btn = e.target.closest("button[data-q-action]");
    if (!btn) return;
    const action = btn.getAttribute("data-q-action");
    const qid = btn.getAttribute("data-qid");
    if (action === "toggle") {
      const next = btn.getAttribute("data-status") === "published" ? "draft" : "published";
      patchQuestionStatus(qid, next);
      return;
    }
    if (action === "delete") {
      if (!window.confirm("确定删除题目 " + qid + " 吗？删除后玩家端列表与详情都会消失。")) return;
      try {
        await api("/api/questions/" + encodeURIComponent(qid), { method: "DELETE" });
        toast("已删除", "ok");
        loadQuestions();
        loadState();
      } catch (err) { toast(err.message || "删除失败", "error"); }
      return;
    }
    // view / edit 需要完整对象
    btn.disabled = true;
    try {
      const full = await api("/api/admin/questions/" + encodeURIComponent(qid));
      if (action === "view") {
        openModal({ kind: "question", id: qid, title: "查看题目（含答案）", hint: "只读预览，包含答案与汤底，请勿向玩家展示。", text: JSON.stringify(full, null, 2), readonly: true });
      } else {
        openModal({
          kind: "question", id: qid, title: "编辑题目 · " + qid,
          hint: "所有字段合并提交；请保留全部字段，只修改需要的内容。id 不可修改。",
          text: JSON.stringify(editableQuestion(full), null, 2),
          onSave: async function (obj) {
            await api("/api/questions/" + encodeURIComponent(qid), { method: "PATCH", body: obj });
            toast("已保存", "ok");
            loadQuestions();
            loadState();
          }
        });
      }
    } catch (err) {
      toast(err.message || "加载失败", "error");
    } finally {
      btn.disabled = false;
    }
  });
  $("qExportBtn").addEventListener("click", function () { downloadExport("/api/admin/questions/export", "questions-export.json"); });

  async function downloadExport(url, filename) {
    try {
      const res = await fetch(url, { credentials: "same-origin" });
      if (res.status === 401) { setAuth(false); toast("登录已过期，请重新登录", "error"); return; }
      if (!res.ok) throw new Error("导出失败（HTTP " + res.status + "）");
      const blob = await res.blob();
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      setTimeout(function () { URL.revokeObjectURL(a.href); if (a.parentNode) a.parentNode.removeChild(a); }, 500);
      toast("已开始下载 " + filename, "ok");
    } catch (err) {
      toast(err.message || "导出失败", "error");
    }
  }

  /* ================= 知识卡管理 ================= */
  function editableElement(el) {
    const copy = JSON.parse(JSON.stringify(el));
    ["version", "createdAt", "updatedAt", "contentHash", "updatedBy", "deletedAt"].forEach(function (k) { delete copy[k]; });
    return copy;
  }
  async function loadElements() {
    if (state.el.loading) return;
    state.el.loading = true;
    const tbody = $("elList");
    tbody.innerHTML = '<tr><td colspan="7">' + loadingHTML("正在加载知识卡…") + "</td></tr>";
    try {
      const [listRes, cov] = await Promise.all([
        api("/api/admin/elements?q=" + encodeURIComponent(state.el.q)),
        api("/api/admin/elements/coverage")
      ]);
      state.el.items = listRes.items || [];
      state.el.coverage = cov;
      const items = state.el.items;
      $("elCoverageText").textContent = "已上传 " + cov.uploaded + " / " + cov.total + " 张知识卡，未上传 " + (cov.missing || []).length + " 个元素。";
      if (!items.length) {
        tbody.innerHTML = '<tr><td colspan="7">' + emptyHTML("没有知识卡", "用 AI 提示词生成，或粘贴 JSON 导入。") + "</td></tr>";
      } else {
        tbody.innerHTML = items.map(function (el) {
          const key = el.symbol;
          return "<tr>" +
            '<td><code>' + esc(key) + "</code></td>" +
            "<td>" + esc(el.name) + "</td>" +
            "<td>" + esc(el.atomicNumber) + "</td>" +
            "<td>v" + esc(el.version) + "</td>" +
            "<td>" + statusBadge(el.status) + "</td>" +
            '<td class="muted small">' + esc(fmtDate(el.updatedAt)) + "</td>" +
            '<td class="actions">' +
              '<button class="btn btn-sm btn-ghost" type="button" data-el-action="view" data-key="' + esc(key) + '">查看</button>' +
              '<button class="btn btn-sm btn-primary" type="button" data-el-action="edit" data-key="' + esc(key) + '">编辑</button>' +
              '<button class="btn btn-sm btn-ghost" type="button" data-el-action="versions" data-key="' + esc(key) + '">版本</button>' +
              '<button class="btn btn-sm btn-ghost" type="button" data-el-action="toggle" data-key="' + esc(key) + '" data-status="' + esc(el.status) + '">' + (el.status === "published" ? "转草稿" : "发布") + "</button>" +
              '<button class="btn btn-sm btn-danger" type="button" data-el-action="delete" data-key="' + esc(key) + '">删除</button>' +
            "</td></tr>";
        }).join("");
      }
      const missing = cov.missing || [];
      $("elMissingCount").textContent = String(missing.length);
      $("elMissing").innerHTML = missing.length
        ? missing.map(function (m) { return '<span class="pill">' + esc(m.symbol) + " " + esc(m.name) + "</span>"; }).join("")
        : '<span class="muted">全部元素均已上传 🎉</span>';
      $("elMissingWrap").hidden = !state.el.missingShown;
      $("elCoverageBtn").textContent = state.el.missingShown ? "隐藏未上传名单" : "查看未上传名单";
    } catch (err) {
      if (err.status === 401) { setAuth(false); return; }
      tbody.innerHTML = '<tr><td colspan="7">' + emptyHTML("加载失败", err.message || "请稍后重试") + "</td></tr>";
    } finally {
      state.el.loading = false;
    }
  }
  $("elSearchBtn").addEventListener("click", function () {
    state.el.q = $("elSearch").value.trim();
    loadElements();
  });
  $("elSearch").addEventListener("keydown", function (e) {
    if (e.key === "Enter") $("elSearchBtn").click();
  });
  $("elCoverageBtn").addEventListener("click", function () {
    state.el.missingShown = !state.el.missingShown;
    $("elMissingWrap").hidden = !state.el.missingShown;
    $("elCoverageBtn").textContent = state.el.missingShown ? "隐藏未上传名单" : "查看未上传名单";
  });
  $("elExportBtn").addEventListener("click", function () { downloadExport("/api/admin/elements/export", "elements-export.json"); });
  $("elList").addEventListener("click", async function (e) {
    const btn = e.target.closest("button[data-el-action]");
    if (!btn) return;
    const action = btn.getAttribute("data-el-action");
    const key = btn.getAttribute("data-key");
    const item = state.el.items.find(function (x) { return x.symbol === key; });
    if (action === "toggle") {
      const next = btn.getAttribute("data-status") === "published" ? "draft" : "published";
      try {
        await api("/api/elements/" + encodeURIComponent(key), { method: "PATCH", body: { status: next } });
        toast(next === "published" ? "已发布" : "已转为草稿", "ok");
        loadElements();
        loadState();
      } catch (err) { toast(err.message || "操作失败", "error"); }
      return;
    }
    if (action === "delete") {
      if (!window.confirm("确定删除 " + key + " 的知识卡吗？")) return;
      try {
        await api("/api/elements/" + encodeURIComponent(key), { method: "DELETE" });
        toast("已删除", "ok");
        loadElements();
        loadState();
      } catch (err) { toast(err.message || "删除失败", "error"); }
      return;
    }
    if (action === "versions") {
      btn.disabled = true;
      try {
        const r = await api("/api/admin/elements/" + encodeURIComponent(key) + "/versions");
        openModal({ kind: "element", id: key, title: "版本记录 · " + key, hint: "以下为该知识卡的历史版本（保留最近若干版）。", text: JSON.stringify(r.items || [], null, 2), readonly: true });
      } catch (err) { toast(err.message || "加载版本失败", "error"); }
      finally { btn.disabled = false; }
      return;
    }
    if (!item) { toast("本地没有该知识卡数据，请先刷新", "error"); return; }
    if (action === "view") {
      openModal({ kind: "element", id: key, title: "查看知识卡 · " + key, hint: "只读预览。", text: JSON.stringify(item, null, 2), readonly: true });
      return;
    }
    if (action === "edit") {
      openModal({
        kind: "element", id: key, title: "编辑知识卡 · " + key,
        hint: "符号、原子序数、名称、周期、族、区、类别必须与内置元素基准表一致，不能修改元素身份；请保留全部字段。",
        text: JSON.stringify(editableElement(item), null, 2),
        onSave: async function (obj) {
          await api("/api/elements/" + encodeURIComponent(key), { method: "PATCH", body: obj });
          toast("已保存", "ok");
          loadElements();
          loadState();
        }
      });
    }
  });

  /* ================= 上传与导入 ================= */
  function normalizeUpload(parsed) {
    if (Array.isArray(parsed)) return parsed;
    if (parsed && Array.isArray(parsed.items)) return parsed.items;
    if (parsed && typeof parsed === "object") return [parsed];
    throw new Error("JSON 必须是数组、{\"items\":[...]} 或单个对象");
  }
  function upStatusBadge(s) {
    const map = { created: ["新增", "badge-ok"], updated: ["更新", "badge-primary"], unchanged: ["未变化", "badge-muted"], error: ["错误", "badge-hard"] };
    const m = map[s] || [s, "badge-muted"];
    return '<span class="badge ' + m[1] + '">' + esc(m[0]) + "</span>";
  }
  function renderUploadResult(res) {
    const sm = res.summary || {};
    const rows = (res.items || []).map(function (it) {
      const obj = it.id || it.key || it.symbol || "—";
      const errs = (it.errors || []).map(function (er) {
        return (er.field ? "<b>" + esc(er.field) + "</b>：" : "") + esc(er.message || er.code || "校验失败");
      }).join("<br>");
      return "<tr><td>" + esc(Number(it.index) + 1) + "</td><td><code>" + esc(obj) + "</code></td><td>" + upStatusBadge(it.status) + "</td><td>" + (it.version !== undefined && it.version !== null ? "v" + esc(it.version) : "—") + "</td><td>" + (errs || "—") + "</td></tr>";
    }).join("");
    $("upResult").innerHTML =
      '<div class="row" style="margin-bottom:8px;">' +
        '<span class="badge">共 ' + esc(sm.total || 0) + " 条</span>" +
        '<span class="badge badge-ok">新增 ' + esc(sm.created || 0) + "</span>" +
        '<span class="badge badge-primary">更新 ' + esc(sm.updated || 0) + "</span>" +
        '<span class="badge badge-muted">未变化 ' + esc(sm.unchanged || 0) + "</span>" +
        '<span class="badge badge-hard">错误 ' + esc(sm.errors || 0) + "</span>" +
        '<span class="badge ' + (res.dryRun ? "badge-draft" : "badge-ok") + '">' + (res.dryRun ? "校验预览（未写入）" : "已写入") + "</span>" +
      "</div>" +
      '<div class="result-table"><table><thead><tr><th>#</th><th>对象</th><th>结果</th><th>版本</th><th>错误</th></tr></thead><tbody>' + rows + "</tbody></table></div>";
  }
  async function uploadCall(type, mode, items, dryRun) {
    const path = type === "question" ? "/api/questions/batch" : "/api/elements/batch";
    const body = { mode: mode, items: items, dryRun: dryRun };
    return await api(path, { method: "POST", body: body });
  }
  $("upFile").addEventListener("change", function () {
    const f = $("upFile").files && $("upFile").files[0];
    if (!f) return;
    const reader = new FileReader();
    reader.onload = function () { $("upJson").value = String(reader.result || ""); resetPreview(); toast("已读取文件内容", "ok"); };
    reader.onerror = function () { toast("读取文件失败", "error"); };
    reader.readAsText(f);
  });
  function resetPreview() {
    state.up.previewType = null; state.up.previewMode = null; state.up.previewItems = null;
    $("upConfirmBtn").disabled = true;
    $("upResult").innerHTML = "";
  }
  $("upJson").addEventListener("input", resetPreview);
  $("upType").addEventListener("change", resetPreview);
  $("upMode").addEventListener("change", resetPreview);
  $("upClearBtn").addEventListener("click", function () {
    $("upJson").value = ""; $("upFile").value = ""; resetPreview();
  });
  $("upPreviewBtn").addEventListener("click", async function () {
    const type = $("upType").value;
    const mode = $("upMode").value;
    let items;
    try {
      const parsed = JSON.parse($("upJson").value);
      items = normalizeUpload(parsed);
    } catch (err) {
      $("upResult").innerHTML = '<div class="error-box">JSON 解析失败：' + esc(err.message) + "</div>";
      return;
    }
    if (!items.length) { $("upResult").innerHTML = '<div class="error-box">items 不能为空</div>'; return; }
    const btn = $("upPreviewBtn");
    btn.disabled = true; btn.textContent = "校验中…";
    resetPreview();
    try {
      const res = await uploadCall(type, mode, items, true);
      renderUploadResult(res);
      if ((res.summary || {}).errors === 0) {
        state.up.previewType = type; state.up.previewMode = mode; state.up.previewItems = items;
        $("upConfirmBtn").disabled = false;
        toast("校验通过，可以正式导入", "ok");
      } else {
        toast("存在校验错误，请修正后再试", "error");
      }
    } catch (err) {
      $("upResult").innerHTML = '<div class="error-box">' + esc(err.message || "校验失败") + "</div>";
    } finally {
      btn.disabled = false; btn.textContent = "校验预览（dryRun）";
    }
  });
  $("upConfirmBtn").addEventListener("click", async function () {
    const type = state.up.previewType, mode = state.up.previewMode, items = state.up.previewItems;
    if (!type || !items) { toast("请先完成校验预览", "error"); return; }
    if (!window.confirm("确认按预览结果正式写入 " + items.length + " 条内容吗？")) return;
    const btn = $("upConfirmBtn");
    btn.disabled = true; btn.textContent = "导入中…";
    try {
      const res = await uploadCall(type, mode, items, false);
      renderUploadResult(res);
      if ((res.summary || {}).errors === 0) {
        toast("导入成功", "ok");
        state.up.previewType = null; state.up.previewMode = null; state.up.previewItems = null;
        loadState();
        if (type === "question") { if (state.tab === "questions") loadQuestions(); }
        else if (state.tab === "elements") loadElements();
      } else {
        toast("部分条目导入失败，请查看结果", "error");
        loadState();
        loadElements();
      }
    } catch (err) {
      $("upResult").innerHTML = '<div class="error-box">' + esc(err.message || "导入失败") + "</div>";
      toast(err.message || "导入失败", "error");
    } finally {
      btn.disabled = false; btn.textContent = "正式导入";
    }
  });

  /* ================= 令牌与提示词 ================= */
  async function loadTokens() {
    if (!state.tokens) {
      try { const r = await api("/api/admin/state"); state.tokens = r.tokens || null; renderTokens(); }
      catch (err) { if (err.status === 401) setAuth(false); else toast(err.message || "加载令牌失败", "error"); }
    } else {
      renderTokens();
    }
  }
  document.querySelectorAll("[data-prompt]").forEach(function (btn) {
    btn.addEventListener("click", async function () {
      const type = btn.getAttribute("data-prompt");
      btn.disabled = true;
      try {
        const r = await api("/api/admin/prompt?type=" + encodeURIComponent(type));
        $("promptText").value = r.prompt || "";
        $("promptMeta").textContent = "类型：" + (r.type === "question" ? "题目" : "知识卡") + " · 站点地址：" + r.baseUrl + " · 生成时间：" + fmtDate(r.generatedAt);
        toast("提示词已生成", "ok");
      } catch (err) { toast(err.message || "生成失败", "error"); }
      finally { btn.disabled = false; }
    });
  });
  $("copyPromptBtn").addEventListener("click", async function () {
    const text = $("promptText").value;
    if (!text) { toast("请先生成提示词", "error"); return; }
    try { await copyText(text); toast("提示词已复制", "ok"); }
    catch (_) { toast("复制失败，请手动选中复制", "error"); }
  });

  /* ================= 实时刷新 ================= */
  const liveRefresh = debounce(function () {
    if (!state.authed) return;
    if ($("modalBackdrop").classList.contains("open")) return;
    loadState();
    if (state.tab === "questions") loadQuestions();
    if (state.tab === "elements") loadElements();
  }, 800);
  onUpdate(function () { liveRefresh(); });

  /* ================= 初始化 ================= */
  checkAuth();
})();
