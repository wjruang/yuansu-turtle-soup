/* 元素知识卡详情页 */
(function () {
  "use strict";
  const { api, esc, fmtDate, toast, getPlayerId, loadingHTML, emptyHTML } = window.YHK;

  const root = document.getElementById("elementRoot");
  const playerId = getPlayerId();
  let key = null;
  (function resolveKey() {
    const parts = location.pathname.split("/").filter(Boolean);
    if (parts[0] === "elements" && parts.length >= 2) key = decodeURIComponent(parts[1]);
    if (!key) {
      const sp = new URLSearchParams(location.search);
      key = sp.get("key") || sp.get("symbol");
    }
  })();

  if (!key) {
    root.innerHTML = '<div class="card">' + emptyHTML("未指定元素", "请从元素知识库中选择一张知识卡。") +
      '<div style="text-align:center"><a class="btn btn-primary" href="/elements">← 返回知识库</a></div></div>';
    return;
  }

  function strList(arr, ordered) {
    if (!Array.isArray(arr) || !arr.length) return "";
    return '<ul style="margin:0;padding-left:20px;">' + arr.map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") + "</ul>";
  }

  function kvs(obj) {
    return '<div class="kv">' + obj.map(function (it) {
      return '<div class="kv-item"><span>' + esc(it[0]) + "</span><b>" + esc(it[1]) + "</b></div>";
    }).join("") + "</div>";
  }

  function section(title, inner) {
    if (!inner) return "";
    return '<div class="card sec" style="margin-top:16px;"><h3>' + esc(title) + "</h3>" + inner + "</div>";
  }

  function render(d) {
    const phys = (d.physicalProperties || []).length
      ? '<div class="prop-list">' + d.physicalProperties.map(function (p) {
          return '<div class="prop-item"><b>' + esc(p.label) + "</b><div>" + esc(p.value) + (p.note ? ' <span class="muted small">（' + esc(p.note) + "）</span>" : "") + "</div></div>";
        }).join("") + "</div>"
      : "";

    const chemParts = [];
    if ((d.commonValences || []).length) {
      chemParts.push('<div class="tags" style="margin-bottom:10px;">' + d.commonValences.map(function (v) { return '<span class="pill">' + esc(v) + "</span>"; }).join("") + "</div>");
    }
    if ((d.chemicalProperties || []).length) {
      chemParts.push('<div class="prop-list">' + d.chemicalProperties.map(function (p) {
        return '<div class="prop-item"><b>' + esc(p.label) + "</b><div>" + esc(p.description) + "</div></div>";
      }).join("") + "</div>");
    }
    const chem = chemParts.join("");

    const reactions = (d.reactions || []).length
      ? d.reactions.map(function (r) {
          const rows = [];
          if (r.reactants) rows.push("<li><b>反应物：</b>" + esc(r.reactants) + "</li>");
          if (r.conditions) rows.push("<li><b>条件：</b>" + esc(r.conditions) + "</li>");
          if (r.phenomena) rows.push("<li><b>现象：</b>" + esc(r.phenomena) + "</li>");
          if (r.valenceChange) rows.push("<li><b>价态变化：</b>" + esc(r.valenceChange) + "</li>");
          if (r.note) rows.push("<li><b>备注：</b>" + esc(r.note) + "</li>");
          return '<div class="reaction-item">' +
            (r.equation ? '<div class="eq">' + esc(r.equation) + "</div>" : "") +
            '<ul style="margin:0;padding-left:18px;">' + rows.join("") + "</ul></div>";
        }).join("")
      : "";

    const compounds = (d.compounds || []).length
      ? '<div class="prop-list">' + d.compounds.map(function (c) {
          return '<div class="prop-item"><b>' + esc(c.formula) + "</b><div>" + esc(c.name) + (c.note ? ' <span class="muted small">— ' + esc(c.note) + "</span>" : "") + "</div></div>";
        }).join("") + "</div>"
      : "";

    const oc = [];
    if ((d.occurrence || []).length) oc.push("<h4 style='margin:0 0 6px;font-size:14px;'>存在形式</h4>" + strList(d.occurrence));
    if ((d.preparation || []).length) oc.push("<h4 style='margin:10px 0 6px;font-size:14px;'>制备方法</h4>" + strList(d.preparation));
    if ((d.uses || []).length) oc.push("<h4 style='margin:10px 0 6px;font-size:14px;'>主要用途</h4>" + strList(d.uses));
    const occur = oc.join("");

    const examParts = [];
    if ((d.competitionPoints || []).length) examParts.push("<h4 style='margin:0 0 6px;font-size:14px;'>竞赛考点</h4>" + strList(d.competitionPoints));
    if ((d.pitfalls || []).length) examParts.push("<h4 style='margin:10px 0 6px;font-size:14px;'>易错点</h4>" + strList(d.pitfalls));
    if ((d.memoryTips || []).length) examParts.push("<h4 style='margin:10px 0 6px;font-size:14px;'>记忆提示</h4>" + strList(d.memoryTips));
    const exam = examParts.join("");

    const extras = (d.extraFields || []).slice().sort(function (a, b) { return (a.order || 0) - (b.order || 0); });
    const extra = extras.length
      ? '<div class="prop-list">' + extras.map(function (x) {
          return '<div class="prop-item"><b>' + esc(x.label || x.key) + "</b><div>" + esc(x.value) + "</div></div>";
        }).join("") + "</div>"
      : "";

    const sources = (d.sources || []).length
      ? '<ul style="margin:0;padding-left:20px;">' + d.sources.map(function (s) {
          const title = s.url ? '<a href="' + esc(s.url) + '" target="_blank" rel="noopener noreferrer">' + esc(s.title) + "</a>" : esc(s.title);
          return '<li class="source-item">' + title + (s.note ? " — " + esc(s.note) : "") + "</li>";
        }).join("") + "</ul>"
      : "";

    const related = (d.relatedQuestions || []).length
      ? '<div class="list-item-group">' + d.relatedQuestions.map(function (q) {
          return '<div class="list-item"><div class="main"><b><a href="/play/' + encodeURIComponent(q.id) + '">' + esc(q.title) + "</a></b><span>已解题目</span></div><span class=\"badge badge-ok\">已解</span></div>";
        }).join("") + "</div>"
      : "";

    const tags = (d.tags || []).map(function (t) { return '<span class="tag">' + esc(t) + "</span>"; }).join("");
    const aliases = (d.aliases || []).length ? '<span class="muted small">别名：' + esc(d.aliases.join("、")) + "</span>" : "";

    root.innerHTML =
      '<div class="row row-between" style="margin-bottom:14px;">' +
        '<a class="btn btn-sm btn-ghost" href="/elements">← 返回知识库</a>' +
        '<a class="btn btn-sm btn-ghost" href="/">去题库</a>' +
      "</div>" +
      '<div class="card">' +
        '<div class="el-hero">' +
          '<span class="big-symbol">' + esc(d.symbol) + "</span>" +
          '<div class="title">' +
            "<h1>" + esc(d.name) + "</h1>" +
            '<div class="row">' +
              '<span class="badge badge-primary">' + esc(d.category || "—") + "</span>" +
              '<span class="badge">原子序数 ' + esc(d.atomicNumber) + "</span>" +
              '<span class="badge">第 ' + esc(d.period) + " 周期</span>" +
              (d.group !== null && d.group !== undefined ? '<span class="badge">第 ' + esc(d.group) + " 族</span>" : "") +
              '<span class="badge">' + esc(d.block) + " 区</span>" +
            "</div>" +
            '<p class="muted" style="margin:10px 0 0;">' + esc(d.summary || "") + "</p>" +
          "</div>" +
        "</div>" +
        '<div class="divider"></div>' +
        kvs([
          ["元素符号", d.symbol],
          ["中文名称", d.name],
          ["原子序数", d.atomicNumber],
          ["周期 / 族 / 区", "第 " + d.period + " 周期 / " + (d.group !== null && d.group !== undefined ? "第 " + d.group + " 族" : "—") + " / " + d.block + " 区"],
          ["类别", d.category],
          ["版本", "v" + d.version],
          ["更新时间", fmtDate(d.updatedAt)]
        ]) +
      "</div>" +
      section("物理性质", phys) +
      section("化学性质与常见价态", chem) +
      section("典型反应", reactions) +
      section("重要化合物", compounds) +
      section("存在、制备与用途", occur) +
      section("竞赛考点与易错点", exam) +
      section("拓展字段", extra) +
      ((tags || sources || aliases) ? '<div class="card sec" style="margin-top:16px;"><h3>标签与来源</h3>' +
        (tags ? '<div class="tags" style="margin-bottom:10px;">' + tags + "</div>" : "") +
        aliases + (aliases ? '<div class="divider"></div>' : "") +
        (sources ? "<h4 style='margin:0 0 6px;font-size:14px;'>参考来源</h4>" + sources : "") +
        "</div>" : "") +
      section("相关题目", related ? related + '<p class="muted small" style="margin:10px 0 0;">这里只会显示你已答对的关联题目，避免提前泄题。</p>' : "");
  }

  async function load() {
    root.innerHTML = loadingHTML("正在加载知识卡…");
    try {
      const d = await api("/api/elements/" + encodeURIComponent(key) + "?playerId=" + encodeURIComponent(playerId));
      render(d);
    } catch (err) {
      root.innerHTML =
        '<div class="card">' +
          emptyHTML("知识卡不可用", err.message || "这张知识卡可能尚未上传或未发布。") +
          '<div style="text-align:center"><a class="btn btn-primary" href="/elements">← 返回知识库</a></div>' +
        "</div>";
      toast(err.message || "加载失败", "error");
    }
  }

  load();
})();
