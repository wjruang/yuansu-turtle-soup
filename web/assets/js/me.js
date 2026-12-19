/* 我的进度页 */
(function () {
  "use strict";
  const { api, esc, fmtDate, toast, getPlayerId, loadingHTML, emptyHTML, statusLabel } = window.YHK;

  const root = document.getElementById("meRoot");
  const playerId = getPlayerId();

  function renderList(items, emptyTitle, emptyDesc) {
    if (!items || !items.length) return emptyHTML(emptyTitle, emptyDesc);
    return '<div class="list-item-group">' + items.map(function (item) {
      const status = item.status || "in_progress";
      return (
        '<div class="list-item">' +
          '<div class="main">' +
            '<b><a href="/play/' + encodeURIComponent(item.questionId) + '">' + esc(item.title || item.questionId) + "</a></b>" +
            "<span>得分 " + esc(item.score !== undefined ? item.score : 0) + " · 最佳 " + esc(item.bestScore !== undefined ? item.bestScore : 0) +
              " · 尝试 " + esc(item.attempts !== undefined ? item.attempts : 0) + " 次 · 更新 " + esc(fmtDate(item.updatedAt)) + "</span>" +
          "</div>" +
          '<span class="badge ' + (status === "solved" ? "badge-ok" : status === "revealed" ? "badge-warn" : "badge-primary") + '">' + esc(statusLabel(status)) + "</span>" +
        "</div>"
      );
    }).join("") + "</div>";
  }

  async function load() {
    root.innerHTML = loadingHTML("正在加载进度…");
    try {
      const data = await api("/api/me?playerId=" + encodeURIComponent(playerId));
      const items = data.items || [];
      const stats = data.stats || {};
      const solved = items.filter(function (x) { return x.status === "solved"; });
      const inProgress = items.filter(function (x) { return x.status === "in_progress"; });
      const revealed = items.filter(function (x) { return x.status === "revealed"; });

      root.innerHTML =
        '<div class="row row-between" style="margin-bottom:14px;">' +
          '<div><h1 style="margin:6px 0 0;">我的进度</h1><p class="muted" style="margin:4px 0 0;">进度保存在你当前浏览器的匿名 ID 中（换浏览器或清缓存会丢失）。</p></div>' +
          '<button class="btn btn-sm btn-danger" id="clearBtn" type="button">清空我的进度</button>' +
        "</div>" +
        '<div class="stat-grid" style="grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));">' +
          '<div class="stat-card"><b>' + items.length + "</b><span>全部记录</span></div>" +
          '<div class="stat-card"><b>' + (stats.solved || 0) + "</b><span>已答对</span></div>" +
          '<div class="stat-card"><b>' + (stats.inProgress || 0) + "</b><span>进行中</span></div>" +
          '<div class="stat-card"><b>' + (stats.revealed || 0) + "</b><span>已揭晓</span></div>" +
          '<div class="stat-card"><b>' + (stats.totalBestScore || 0) + "</b><span>累计最佳得分</span></div>" +
        "</div>" +
        '<div class="card" style="margin-top:18px;"><h3>已答对 <span class="badge badge-ok">' + solved.length + "</span></h3>" +
          renderList(solved, "还没有答对的题目", "去题库挑一道试试吧。") +
        "</div>" +
        '<div class="card" style="margin-top:16px;"><h3>进行中 <span class="badge badge-primary">' + inProgress.length + "</span></h3>" +
          renderList(inProgress, "没有进行中的题目", "开始新的一题后会显示在这里。") +
        "</div>" +
        '<div class="card" style="margin-top:16px;"><h3>已揭晓 <span class="badge badge-warn">' + revealed.length + "</span></h3>" +
          renderList(revealed, "没有揭晓的题目", "放弃并查看答案的题目会显示在这里。") +
        "</div>" +
        '<div style="text-align:center; margin-top:20px;"><a class="btn btn-primary" href="/">去题库 →</a></div>';

      const clearBtn = document.getElementById("clearBtn");
      if (clearBtn) {
        clearBtn.addEventListener("click", async function () {
          if (!window.confirm("确定清空全部答题进度吗？此操作不可恢复。")) return;
          try {
            await api("/api/me?playerId=" + encodeURIComponent(playerId), { method: "DELETE" });
            toast("进度已清空", "ok");
            load();
          } catch (err) {
            toast(err.message || "清空失败", "error");
          }
        });
      }
    } catch (err) {
      root.innerHTML = '<div class="card">' + emptyHTML("加载失败", err.message || "请稍后重试") + "</div>";
    }
  }

  load();
})();
