/* 题库页 */
(function () {
  "use strict";
  const { api, esc, fmtDate, diffBadge, toast, getPlayerId, debounce, loadingHTML, emptyHTML, onUpdate } = window.YHK;

  const state = { q: "", difficulty: "", solved: "", tag: "", page: 1, pageSize: 12, total: 0, loading: false };
  const grid = document.getElementById("qGrid");
  const pager = document.getElementById("qPager");
  const playerId = getPlayerId();

  function buildParams(extra) {
    const p = new URLSearchParams();
    if (state.q) p.set("q", state.q);
    if (state.difficulty) p.set("difficulty", state.difficulty);
    if (state.solved) p.set("solved", state.solved);
    if (state.tag) p.set("tag", state.tag);
    p.set("playerId", playerId);
    Object.keys(extra || {}).forEach(function (k) { p.set(k, extra[k]); });
    return p;
  }

  function renderCard(item) {
    const tags = (item.tags || []).slice(0, 4).map(function (t) { return '<span class="tag">' + esc(t) + "</span>"; }).join("");
    const more = (item.tags || []).length > 4 ? '<span class="tag">+' + ((item.tags || []).length - 4) + "</span>" : "";
    const solved = item.solved ? '<span class="badge badge-ok">✓ 已解</span>' : "";
    const foot = item.solved
      ? '<span>最佳得分</span><b style="color:var(--ok)">' + esc(item.bestScore) + " 分</b>"
      : "<span>尚未挑战</span><b>—</b>";
    return (
      '<a class="q-card" href="/play/' + encodeURIComponent(item.id) + '">' +
        '<div class="meta">' + diffBadge(item.difficulty) + solved + "</div>" +
        "<h3>" + esc(item.title) + "</h3>" +
        '<div class="tags">' + tags + more + "</div>" +
        '<div class="foot">' + foot + '<span class="muted">更新 ' + esc(fmtDate(item.updatedAt)) + "</span></div>" +
      "</a>"
    );
  }

  function renderPager() {
    const pages = Math.max(1, Math.ceil(state.total / state.pageSize));
    if (pages <= 1) { pager.innerHTML = ""; return; }
    let html = '<button type="button" data-page="' + (state.page - 1) + '" ' + (state.page <= 1 ? "disabled" : "") + ">上一页</button>";
    const start = Math.max(1, Math.min(state.page - 2, pages - 4));
    const end = Math.min(pages, start + 4);
    for (let i = start; i <= end; i++) {
      html += '<button type="button" data-page="' + i + '" class="' + (i === state.page ? "active" : "") + '">' + i + "</button>";
    }
    html += '<button type="button" data-page="' + (state.page + 1) + '" ' + (state.page >= pages ? "disabled" : "") + ">下一页</button>";
    pager.innerHTML = html;
  }

  async function loadList() {
    if (state.loading) return;
    state.loading = true;
    grid.innerHTML = loadingHTML("正在加载题目…");
    pager.innerHTML = "";
    try {
      const data = await api("/api/questions?" + buildParams({ page: state.page, pageSize: state.pageSize }).toString());
      state.total = data.total || 0;
      const items = data.items || [];
      if (!items.length) {
        grid.innerHTML = emptyHTML("暂无题目", "试试调整筛选条件，或清空搜索关键词。");
      } else {
        grid.innerHTML = items.map(renderCard).join("");
      }
      renderPager();
      loadStats();
    } catch (err) {
      grid.innerHTML = emptyHTML("加载失败", err.message || "请稍后重试");
    } finally {
      state.loading = false;
    }
  }

  async function loadStats() {
    try {
      const r = await api("/api/questions?pageSize=1&playerId=" + encodeURIComponent(playerId));
      const el = document.getElementById("statQuestions");
      if (el) el.textContent = r.total || 0;
    } catch (_) { /* ignore */ }
    try {
      const r2 = await api("/api/elements?pageSize=1");
      const el2 = document.getElementById("statElements");
      if (el2) el2.textContent = r2.total || 0;
    } catch (_) { /* ignore */ }
  }

  async function randomPick() {
    try {
      const data = await api("/api/questions?" + buildParams({ page: 1, pageSize: 1 }).toString());
      const total = data.total || 0;
      if (!total) { toast("当前筛选下没有题目", "error"); return; }
      const idx = Math.floor(Math.random() * total);
      const page = Math.floor(idx / 50) + 1;
      const data2 = await api("/api/questions?" + buildParams({ page: page, pageSize: 50 }).toString());
      const item = (data2.items || [])[idx % 50];
      if (!item) { toast("抽题失败，请重试", "error"); return; }
      location.href = "/play/" + encodeURIComponent(item.id);
    } catch (err) {
      toast(err.message || "抽题失败", "error");
    }
  }

  function bind() {
    const search = document.getElementById("qSearch");
    const difficulty = document.getElementById("qDifficulty");
    const solved = document.getElementById("qSolved");
    const tag = document.getElementById("qTag");
    const reset = document.getElementById("resetFilters");
    const onSearch = debounce(function () {
      state.q = search.value.trim();
      state.tag = tag.value.trim();
      state.page = 1;
      loadList();
    }, 300);
    search.addEventListener("input", onSearch);
    tag.addEventListener("input", onSearch);
    difficulty.addEventListener("change", function () { state.difficulty = difficulty.value; state.page = 1; loadList(); });
    solved.addEventListener("change", function () { state.solved = solved.value; state.page = 1; loadList(); });
    reset.addEventListener("click", function () {
      search.value = ""; tag.value = ""; difficulty.value = ""; solved.value = "";
      state.q = ""; state.tag = ""; state.difficulty = ""; state.solved = ""; state.page = 1;
      loadList();
    });
    document.getElementById("randomBtn").addEventListener("click", randomPick);
    document.getElementById("randomHeroBtn").addEventListener("click", randomPick);
    pager.addEventListener("click", function (e) {
      const btn = e.target.closest("button[data-page]");
      if (!btn || btn.disabled) return;
      const p = parseInt(btn.getAttribute("data-page"), 10);
      if (!isNaN(p) && p >= 1) { state.page = p; loadList(); }
    });
  }

  const refreshAfterUpdate = debounce(function () { loadList(); }, 600);
  onUpdate(function (evt) {
    if (evt && typeof evt.type === "string" && evt.type.indexOf("question.") === 0) {
      toast("题库已更新", "ok", 1500);
      refreshAfterUpdate();
    }
  });

  bind();
  loadList();
})();
