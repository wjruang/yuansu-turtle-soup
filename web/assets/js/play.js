/* 答题页 */
(function () {
  "use strict";
  const { api, esc, fmtDate, diffBadge, statusLabel, answerLabel, answerClass, toast, getPlayerId, loadingHTML, emptyHTML, onUpdate, uuid } = window.YHK;

  const root = document.getElementById("playRoot");
  const playerId = getPlayerId();
  let qid = null;
  (function resolveId() {
    const parts = location.pathname.split("/").filter(Boolean);
    if (parts[0] === "play" && parts.length >= 2) qid = decodeURIComponent(parts[1]);
    if (!qid) {
      const sp = new URLSearchParams(location.search);
      qid = sp.get("qid") || sp.get("id");
    }
  })();

  let question = null;
  let busy = false;
  let lastUpdateAt = 0;

  if (!qid) {
    root.innerHTML = '<div class="card">' + emptyHTML("未指定题目", "请从题库中选择一道题开始。") +
      '<div style="text-align:center"><a class="btn btn-primary" href="/">← 返回题库</a></div></div>';
    return;
  }

  function answerDisplay(ans) {
    if (!ans) return "—";
    const parts = [];
    if (ans.name) parts.push(ans.name);
    if (ans.symbol) parts.push("（" + ans.symbol + "）");
    let s = parts.join("");
    const meta = [];
    if (ans.atomicNumber !== undefined && ans.atomicNumber !== null) meta.push("原子序数 " + ans.atomicNumber);
    if (Array.isArray(ans.aliases) && ans.aliases.length) meta.push("别名：" + ans.aliases.join("、"));
    return s + (meta.length ? " · " + meta.join(" · ") : "");
  }

  function hintList(progress, h3) {
    const hints = progress && Array.isArray(progress.hints) ? progress.hints : [];
    if (!hints.length) return "";
    return hints.map(function (h) {
      return '<div class="hint-item"><b>提示 ' + esc(h.level) + "</b> " + esc(h.text) + "</div>";
    }).join("");
  }

  function presetHTML(q, progress, finished) {
    const presets = q.presetQuestions || [];
    if (!presets.length) return '<p class="muted small">这道题没有预设问题，直接开始推理吧。</p>';
    const answers = (progress && progress.presetAnswers) || {};
    return '<div class="preset-list">' + presets.map(function (p) {
      const ans = answers[p.id];
      const answered = ans !== undefined;
      let right;
      if (answered) {
        right = '<span class="preset-answer ' + answerClass(ans) + '">' + esc(answerLabel(ans)) + "</span>";
      } else if (finished) {
        right = '<span class="preset-answer ans-irrelevant">—</span>';
      } else {
        right = '<button class="btn btn-sm" type="button" data-action="ask" data-id="' + esc(p.id) + '">追问</button>';
      }
      return '<div class="preset-item"><span class="preset-q">' + esc(p.text) + "</span>" + right + "</div>";
    }).join("") + "</div>";
  }

  function revealHTML(q) {
    const related = q.relatedElements || [];
    const relLinks = related.length
      ? '<div class="related-list">' + related.map(function (s) {
          return '<a href="/elements/' + encodeURIComponent(s) + '">' + esc(s) + "</a>";
        }).join("") + "</div>"
      : "";
    const explanation = (q.explanation || []).map(function (p) { return "<p>" + esc(p) + "</p>"; }).join("");
    return (
      '<div class="reveal-box" style="margin-bottom:16px;">' +
        "<h3>汤底揭晓</h3>" +
        '<p class="answer-line">' + esc(answerDisplay(q.answer)) + "</p>" +
        explanation +
        (relLinks ? '<div class="divider"></div><p class="small muted">相关元素知识卡</p>' + relLinks : "") +
      "</div>"
    );
  }

  function publicRelatedHTML(q, status) {
    if (status !== "in_progress") return "";
    const related = q.relatedElements || [];
    if (!related.length) return "";
    return (
      '<div class="card" style="margin-top:16px;">' +
        '<div class="card-title"><h3>相关元素</h3><span class="badge badge-primary">公开</span></div>' +
        '<div class="related-list">' +
        related.map(function (s) { return '<a href="/elements/' + encodeURIComponent(s) + '">' + esc(s) + "</a>"; }).join("") +
        "</div></div>"
    );
  }

  function render() {
    const q = question;
    const p = q.progress || null;
    const status = (p && p.status) || "in_progress";
    const finished = status !== "in_progress";
    const scoring = q.scoring || {};
    const base = scoring.base !== undefined ? scoring.base : 100;
    const score = p ? p.score : base;
    const attempts = p ? p.attempts : 0;
    const wrong = p ? p.wrongGuesses : 0;
    const maxAttempts = p && p.maxAttempts !== undefined ? p.maxAttempts : (scoring.maxAttempts || 0);
    const hintsUnlocked = p ? (p.hintsUnlocked || 0) : 0;
    const totalHints = q.hintCount || 0;
    const nextHint = q.nextHint;
    const presetTotal = (q.presetQuestions || []).length;
    const presetAnswered = p ? Object.keys(p.presetAnswers || {}).length : 0;

    const hintButtons = [];
    if (!finished) {
      if (nextHint) {
        hintButtons.push(
          '<button class="btn btn-sm" type="button" data-action="hint">解锁下一条提示 · 第 ' + esc(nextHint.level) +
          " 级（扣 " + esc(nextHint.cost) + " 分）</button>"
        );
      } else if (totalHints > 0 && hintsUnlocked >= totalHints) {
        hintButtons.push('<span class="muted small">已解锁全部提示</span>');
      } else if (totalHints === 0) {
        hintButtons.push('<span class="muted small">这道题没有提示</span>');
      }
    }

    let guessBlock = "";
    if (!finished) {
      guessBlock =
        '<div class="card">' +
          '<div class="card-title"><h3>提交猜测</h3>' +
            '<span class="muted small">' + (maxAttempts > 0 ? "最多尝试 " + esc(maxAttempts) + " 次" : "尝试次数不限") + "</span>" +
          "</div>" +
          '<form id="guessForm" class="stack">' +
            '<div class="guess-row">' +
              '<input id="guessInput" type="text" placeholder="输入元素名称 / 符号 / 原子序数" autocomplete="off" maxlength="60">' +
              '<button class="btn btn-primary" type="submit">提交猜测</button>' +
            "</div>" +
            '<p class="muted small" style="margin:0;">答错扣 ' + esc(scoring.wrongGuessPenalty !== undefined ? scoring.wrongGuessPenalty : 5) + " 分；猜对后锁定当前得分。支持中文名、元素符号和原子序数。</p>" +
          "</form>" +
        "</div>";
    } else {
      guessBlock =
        '<div class="card">' +
          '<div class="card-title"><h3>本轮已结束</h3></div>' +
          '<p class="muted" style="margin:0 0 12px;">可以重新开始挑战本题（最佳得分会保留），或者返回题库继续下一题。</p>' +
          '<button class="btn" type="button" data-action="reset">↻ 重新开始</button>' +
        "</div>";
    }

    const sideRelated = publicRelatedHTML(q, status);

    root.innerHTML =
      '<div class="game-head">' +
        '<div class="game-title">' +
          '<a class="btn btn-sm btn-ghost" href="/">← 返回题库</a>' +
          "<h1>" + esc(q.title) + "</h1>" +
          diffBadge(q.difficulty) +
          '<span class="badge"><span class="status-dot status-' + esc(status) + '"></span> ' + esc(statusLabel(status)) + "</span>" +
        "</div>" +
        '<div class="row">' +
          (finished ? '<button class="btn btn-sm" type="button" data-action="reset">↻ 重新开始</button>' : '<button class="btn btn-sm btn-danger" type="button" data-action="reveal">放弃并查看答案</button>') +
        "</div>" +
      "</div>" +
      '<div class="play-layout">' +
        '<div class="play-main">' +
          '<div class="card">' +
            '<div class="card-title"><h3>汤面</h3><span class="muted small">更新于 ' + esc(fmtDate(q.updatedAt)) + "</span></div>" +
            '<div class="surface-text">' + (q.surface || []).map(function (p) { return "<p>" + esc(p) + "</p>"; }).join("") + "</div>" +
          "</div>" +
          (finished ? revealHTML(q) : "") +
          '<div class="card">' +
            '<div class="card-title"><h3>追问 · 预设问题</h3><span class="muted small">已问 ' + esc(presetAnswered) + " / " + esc(presetTotal) + " · 提问不扣分</span></div>" +
            presetHTML(q, p, finished) +
          "</div>" +
          '<div class="card">' +
            '<div class="card-title"><h3>提示</h3><span class="muted small">已解锁 ' + esc(hintsUnlocked) + " / " + esc(totalHints) + "</span></div>" +
            hintList(p) +
            (hintButtons.length ? '<div class="row" style="margin-top:10px;">' + hintButtons.join("") + "</div>" : "") +
            (!finished && totalHints > 0 && hintsUnlocked === 0 ? '<p class="muted small" style="margin: 6px 0 0;">提示按级别依次解锁，解锁即扣分；重复解锁不会重复扣分。</p>' : "") +
          "</div>" +
          guessBlock +
        "</div>" +
        '<aside class="play-side">' +
          '<div class="card">' +
            '<div class="card-title"><h3>状态</h3><span class="muted small">' + esc(statusLabel(status)) + "</span></div>" +
            '<div class="stat-list">' +
              '<div class="stat-box"><b>' + esc(score) + "</b><span>当前得分</span></div>" +
              '<div class="stat-box"><b>' + esc(attempts) + "</b><span>尝试次数</span></div>" +
              '<div class="stat-box"><b>' + esc(wrong) + "</b><span>错误猜测</span></div>" +
              '<div class="stat-box"><b>' + esc(maxAttempts > 0 ? maxAttempts : "∞") + "</b><span>次数上限</span></div>" +
            "</div>" +
            '<div class="divider"></div>' +
            '<p class="muted small" style="margin:0;">得分公式：基础分 ' + esc(base) + " − 已解锁提示扣分 − 错误猜测次数 × " + esc(scoring.wrongGuessPenalty !== undefined ? scoring.wrongGuessPenalty : 5) + "。放弃后本轮得分记 0。</p>" +
          "</div>" +
          sideRelated +
          '<div class="card">' +
            '<div class="card-title"><h3>玩法</h3></div>' +
            '<ul class="small muted" style="margin:0;padding-left:18px;">' +
              "<li>阅读汤面，点击追问获取「是 / 否 / 无关 / 是也不是」的回答。</li>" +
              "<li>需要时解锁提示，每解锁一级会扣分。</li>" +
              "<li>输入元素中文名、符号或原子序数提交猜测。</li>" +
              "<li>答对即解锁汤底；放弃则直接揭晓，得分归零。</li>" +
            "</ul>" +
          "</div>" +
        "</aside>" +
      "</div>";
  }

  async function load(silent) {
    if (!silent) root.innerHTML = loadingHTML("正在加载题目…");
    try {
      const data = await api("/api/questions/" + encodeURIComponent(qid) + "?playerId=" + encodeURIComponent(playerId));
      question = data;
      render();
    } catch (err) {
      root.innerHTML =
        '<div class="card">' +
          emptyHTML("题目加载失败", err.message || "请稍后重试") +
          '<div style="text-align:center"><a class="btn btn-primary" href="/">← 返回题库</a></div>' +
        "</div>";
    }
  }

  function requireQuestion() {
    if (!question) { toast("题目尚未加载完成", "error"); return false; }
    return true;
  }

  root.addEventListener("click", async function (e) {
    const el = e.target.closest("[data-action]");
    if (!el) return;
    const action = el.getAttribute("data-action");
    if (busy || !requireQuestion()) return;

    if (action === "ask") {
      const presetId = el.getAttribute("data-id");
      if (!presetId) return;
      busy = true; el.disabled = true;
      try {
        await api("/api/questions/" + encodeURIComponent(qid) + "/ask", {
          method: "POST",
          body: { playerId: playerId, presetQuestionId: presetId, idempotencyKey: uuid() }
        });
        await load(true);
      } catch (err) {
        toast(err.message || "追问失败", "error");
        el.disabled = false;
      } finally { busy = false; }
    } else if (action === "hint") {
      busy = true; el.disabled = true;
      try {
        const res = await api("/api/questions/" + encodeURIComponent(qid) + "/hint", {
          method: "POST",
          body: { playerId: playerId, idempotencyKey: uuid() }
        });
        toast("已解锁提示 " + res.level + "（-" + res.cost + " 分）", "ok");
        await load(true);
      } catch (err) {
        toast(err.message || "解锁提示失败", "error");
        el.disabled = false;
      } finally { busy = false; }
    } else if (action === "reveal") {
      if (!window.confirm("确定放弃这道题吗？\n\n确认后将显示汤底，本轮记为「已揭晓」，得分归零。")) return;
      busy = true; el.disabled = true;
      try {
        await api("/api/questions/" + encodeURIComponent(qid) + "/reveal", {
          method: "POST",
          body: { playerId: playerId, confirm: true, idempotencyKey: uuid() }
        });
        await load(true);
      } catch (err) {
        toast(err.message || "操作失败", "error");
        el.disabled = false;
      } finally { busy = false; }
    } else if (action === "reset") {
      if (!window.confirm("重新开始本题？\n\n尝试次数、已问问题、已解锁提示都会重置，但最佳得分会保留。")) return;
      busy = true; el.disabled = true;
      try {
        await api("/api/questions/" + encodeURIComponent(qid) + "/reset", {
          method: "POST",
          body: { playerId: playerId }
        });
        toast("已重置，开始新一轮挑战", "ok");
        await load(true);
      } catch (err) {
        toast(err.message || "重置失败", "error");
        el.disabled = false;
      } finally { busy = false; }
    }
  });

  root.addEventListener("submit", async function (e) {
    if (!e.target || e.target.id !== "guessForm") return;
    e.preventDefault();
    if (busy || !requireQuestion()) return;
    const input = document.getElementById("guessInput");
    const raw = input ? input.value.trim() : "";
    if (!raw) { toast("请先输入你的猜测", "error"); if (input) input.focus(); return; }
    busy = true;
    const submitBtn = e.target.querySelector('button[type="submit"]');
    if (submitBtn) submitBtn.disabled = true;
    try {
      const res = await api("/api/questions/" + encodeURIComponent(qid) + "/guess", {
        method: "POST",
        body: { playerId: playerId, input: raw, idempotencyKey: uuid() }
      });
      if (res.correct) {
        toast("答对了！得分 " + res.score, "ok");
      } else {
        toast("不对，再想想。（当前 " + res.score + " 分）", "error");
      }
      await load(true);
    } catch (err) {
      toast(err.message || "提交失败", "error");
      if (submitBtn) submitBtn.disabled = false;
      if (input) input.focus();
    } finally { busy = false; }
  });

  onUpdate(function (evt) {
    if (!evt || evt.type === undefined) return;
    if (evt.id !== qid) return;
    const now = Date.now();
    if (now - lastUpdateAt < 800) return;
    lastUpdateAt = now;
    toast("题目已更新，正在刷新", "ok", 1500);
    load(true);
  });

  load(false);
})();
