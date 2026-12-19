"""本地冒烟测试：启动服务后运行 `python scripts/smoke_test.py`。

覆盖：令牌鉴权、元素知识卡上传、题目上传、玩家端脱敏、提问/提示/猜题、个人进度、管理员登录与编辑/删除。
测试数据会以 q-test-001 / He(知识卡) 身份写入并尽量清理，请勿对生产数据库运行。
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = os.getenv("BASE", "http://127.0.0.1:8000").rstrip("/")


def env_value(key: str) -> str:
    env_file = ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.startswith(key + "="):
                return line.split("=", 1)[1].strip()
    return os.getenv(key, "")


ADMIN = env_value("ADMIN_TOKEN")
QTOKEN = env_value("QUESTION_UPLOAD_TOKEN")
ETOKEN = env_value("ELEMENT_UPLOAD_TOKEN")


def call(method: str, path: str, body=None, token: str | None = None, expect: int | tuple = 200, cookies: dict | None = None):
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    if cookies:
        req.add_header("Cookie", "; ".join(f"{k}={v}" for k, v in cookies.items()))
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            raw = resp.read().decode("utf-8")
            status = resp.status
            headers = dict(resp.headers)
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8")
        status = exc.code
        headers = dict(exc.headers)
    try:
        parsed = json.loads(raw) if raw else None
    except json.JSONDecodeError:
        parsed = raw
    ok = status in (expect if isinstance(expect, tuple) else (expect,))
    if not ok:
        raise AssertionError(f"{method} {path} -> {status}, expected {expect}: {raw[:400]}")
    return status, parsed, headers


def check(cond: bool, msg: str):
    if not cond:
        raise AssertionError(msg)
    print("  ok -", msg)


def main():
    assert ADMIN and QTOKEN and ETOKEN, "缺少 .env 令牌"
    player = "tester-" + str(int(time.time() * 1000))

    print("[1] 未授权访问")
    call("POST", "/api/elements", {"symbol": "H"}, expect=401)
    call("GET", "/api/admin/state", expect=401)

    print("[2] 上传元素知识卡 He（草稿）")
    element = {
        "symbol": "He", "name": "氦", "atomicNumber": 2, "period": 1, "group": 18,
        "block": "s", "category": "稀有气体", "summary": "冒烟测试用知识卡（可删除）",
        "status": "draft",
    }
    _, res, _ = call("POST", "/api/elements", element, token=ETOKEN, expect=(200, 201))
    element_created = res["status"] == "created"
    check(res["status"] in ("created", "updated", "unchanged") and res["version"] >= 1, "知识卡上传成功")

    print("[3] 上传题目（发布）")
    question = {
        "id": "q-test-001", "title": "冒烟测试题", "surface": ["这是一个测试汤面。"],
        "difficulty": "easy", "tags": ["测试"], "relatedElements": ["He"],
        "hints": [{"level": 1, "text": "提示一", "cost": 10}],
        "presetQuestions": [{"id": "p1", "text": "是元素吗？", "answer": "yes"}],
        "answer": {"symbol": "He", "name": "氦", "atomicNumber": 2},
        "explanation": ["测试汤底。"], "cardUnlock": "after_solve",
        "scoring": {"base": 100, "wrongGuessPenalty": 5, "maxAttempts": 0},
        "status": "published",
    }
    _, res, _ = call("POST", "/api/questions/batch", {"mode": "upsert", "items": [question]}, token=QTOKEN, expect=200)
    check(res["summary"]["errors"] == 0, "题目上传无错误")

    print("[4] 玩家端列表与详情脱敏")
    _, listing, _ = call("GET", "/api/questions")
    ids = [q["id"] for q in listing["items"]]
    check("q-test-001" in ids, "列表包含已发布题目")
    _, detail, _ = call("GET", "/api/questions/q-test-001?playerId=" + player)
    check("answer" not in detail, "详情不泄露答案")
    check("explanation" not in detail, "详情不泄露汤底")
    check(detail.get("hints") == [] or all("text" not in h for h in detail.get("hints", [])), "未解锁提示不泄露内容")

    print("[5] 提问 / 提示 / 猜题 / 进度")
    _, res, _ = call("POST", "/api/questions/q-test-001/ask", {"playerId": player, "presetQuestionId": "p1"}, expect=200)
    check(res["answer"] == "yes", "预设问题返回答案")
    _, res, _ = call("POST", "/api/questions/q-test-001/hint", {"playerId": player}, expect=200)
    check(res["text"] == "提示一" and res["score"] == 90, "提示解锁并扣分")
    _, res, _ = call("POST", "/api/questions/q-test-001/guess", {"playerId": player, "input": "锂"}, expect=200)
    check(res["correct"] is False and res["score"] == 85, "错误猜测扣分")
    _, res, _ = call("POST", "/api/questions/q-test-001/guess", {"playerId": player, "input": "氦"}, expect=200)
    check(res["correct"] is True and res["status"] == "solved", "猜对进入 solved")
    check("explanation" in res and res["score"] == 85, "猜对返回汤底且分数正确")
    _, me, _ = call("GET", "/api/me?playerId=" + player)
    check(me["stats"]["solved"] == 1, "进度统计已答对 1 题")
    check(any(it["questionId"] == "q-test-001" for it in me["items"]), "进度列表包含该题")

    print("[6] 管理员登录与后台操作")
    status, _, headers = call("POST", "/api/admin/session", {"token": ADMIN}, expect=200)
    set_cookie = headers.get("set-cookie") or headers.get("Set-Cookie", "")
    cookie_value = set_cookie.split(";", 1)[0].split("=", 1)[1] if "=" in set_cookie else ""
    cookies = {"element_admin_session": cookie_value}
    _, state, _ = call("GET", "/api/admin/session", cookies=cookies)
    check(state.get("authenticated") is True, "管理员会话有效")
    _, st, _ = call("GET", "/api/admin/state", cookies=cookies)
    check(st["questions"]["published"] >= 1 and st["baseUrl"], "后台概览可用")
    check(all(st["tokens"].get(k) for k in ("admin", "questionUpload", "elementUpload")), "后台可显示三枚令牌")
    _, q, _ = call("GET", "/api/admin/questions/q-test-001", cookies=cookies)
    check(q["title"] == "冒烟测试题" and "answer" in q, "管理员可查看完整题目")
    _, res, _ = call("PATCH", "/api/questions/q-test-001", {"title": "冒烟测试题（已编辑）"}, cookies=cookies)
    check(res["version"] == 2, "题目编辑后版本 +1")
    _, prompt, _ = call("GET", "/api/admin/prompt?type=element", cookies=cookies)
    check(ETOKEN in prompt["prompt"], "知识卡提示词包含上传令牌")
    _, schemas, _ = call("GET", "/api/schema/question")
    check("properties" in schemas, "题目 JSON Schema 可用")

    print("[7] 清理测试数据")
    call("DELETE", "/api/questions/q-test-001", cookies=cookies, expect=200)
    _, els, _ = call("GET", "/api/admin/elements?q=He", cookies=cookies)
    for item in els.get("items", []):
        if item.get("symbol") == "He" and item.get("summary") == element["summary"]:
            call("DELETE", "/api/elements/He", cookies=cookies, expect=200)
    call("DELETE", "/api/me?playerId=" + player, expect=200)
    call("GET", "/api/questions/q-test-001", expect=404)

    print("\n全部冒烟测试通过 (PASS)")


if __name__ == "__main__":
    try:
        main()
    except AssertionError as exc:
        print("\n[FAIL]", exc)
        sys.exit(1)
