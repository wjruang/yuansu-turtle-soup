/* 元素知识库列表页 */
(function () {
  "use strict";
  const { api, esc, fmtDate, toast, debounce, loadingHTML, emptyHTML, onUpdate } = window.YHK;

  const state = { q: "", period: "", group: "", category: "", sort: "atomic", page: 1, pageSize: 12, total: 0, loading: false };
  const grid = document.getElementById("elGrid");
  const pager = document.getElementById("elPager");
  const totalText = document.getElementById("elTotalText");
  const groupSelect = document.getElementById("elGroup");

  for (let g = 1; g <= 18; g++) {
    const opt = document.createElement("option");
    opt.value = String(g);
    opt.textContent = "第 " + g + " 族";
    groupSelect.appendChild(opt);
  }

  function buildQuery(extra) {
    const p = new URLSearchParams();
    if (state.q) p.set("q", state.q);
    if (state.period) p.set("period", state.period);
    if (state.group) p.set("group", state.group);
    if (state.category) p.set("category", state.category);
    if (state.sort) p.set("sort", state.sort);
    Object.keys(extra || {}).forEach(function (k) { p.set(k, extra[k]); });
    return p;
  }

  function renderCard(item) {
    const tags = (item.tags || []).slice(0, 4).map(function (t) { return '<span class="tag">' + esc(t) + "</span>"; }).join("");
    return (
      '<a class="q-card el-card" href="/elements/' + encodeURIComponent(item.symbol) + '">' +
        '<div class="el-head">' +
          '<span class="el-symbol">' + esc(item.symbol) + "</span>" +
          '<div style="min-width:0;">' +
            '<div class="name">' + esc(item.name) + "</div>" +
            '<div class="meta small muted">原子序数 ' + esc(item.atomicNumber) + " · " + esc(item.category || "—") + "</div>" +
          "</div>" +
        "</div>" +
        '<div class="summary">' + esc(item.summary || "暂无概述") + "</div>" +
        '<div class="tags">' + tags + "</div>" +
        '<div class="foot"><span>第 ' + esc(item.period) + " 周期" + (item.group !== null && item.group !== undefined ? " · 第 " + esc(item.group) + " 族" : "") + "</span><span>更新 " + esc(fmtDate(item.updatedAt)) + "</span></div>" +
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
    grid.innerHTML = loadingHTML("正在加载知识卡…");
    pager.innerHTML = "";
    try {
      const data = await api("/api/elements?" + buildQuery({ page: state.page, pageSize: state.pageSize }).toString());
      state.total = data.total || 0;
      const items = data.items || [];
      if (totalText) totalText.textContent = items.length ? "共 " + state.total + " 张已发布知识卡。" : "";
      if (!items.length) {
        grid.innerHTML = emptyHTML("暂无知识卡", "这个筛选条件下还没有已发布的元素知识卡，换个条件试试。");
      } else {
        grid.innerHTML = items.map(renderCard).join("");
      }
      renderPager();
    } catch (err) {
      grid.innerHTML = emptyHTML("加载失败", err.message || "请稍后重试");
    } finally {
      state.loading = false;
    }
  }

  function bind() {
    const search = document.getElementById("elSearch");
    const period = document.getElementById("elPeriod");
    const category = document.getElementById("elCategory");
    const sort = document.getElementById("elSort");
    const reset = document.getElementById("elReset");

    const onSearch = debounce(function () {
      state.q = search.value.trim();
      state.page = 1;
      loadList();
    }, 300);
    search.addEventListener("input", onSearch);
    period.addEventListener("change", function () { state.period = period.value; state.page = 1; loadList(); });
    groupSelect.addEventListener("change", function () { state.group = groupSelect.value; state.page = 1; loadList(); });
    category.addEventListener("change", function () { state.category = category.value; state.page = 1; loadList(); });
    sort.addEventListener("change", function () { state.sort = sort.value; state.page = 1; loadList(); });
    reset.addEventListener("click", function () {
      search.value = ""; period.value = ""; groupSelect.value = ""; category.value = ""; sort.value = "atomic";
      state.q = ""; state.period = ""; state.group = ""; state.category = ""; state.sort = "atomic"; state.page = 1;
      loadList();
    });
    pager.addEventListener("click", function (e) {
      const btn = e.target.closest("button[data-page]");
      if (!btn || btn.disabled) return;
      const p = parseInt(btn.getAttribute("data-page"), 10);
      if (!isNaN(p) && p >= 1) { state.page = p; loadList(); }
    });
  }

  const refreshAfterUpdate = debounce(function () { loadList(); }, 600);
  onUpdate(function (evt) {
    if (evt && typeof evt.type === "string" && evt.type.indexOf("element.") === 0) {
      toast("知识库已更新", "ok", 1500);
      refreshAfterUpdate();
    }
  });

  bind();
  loadList();
})();
