"""元素知识海龟汤 —— FastAPI 后端入口。"""
from __future__ import annotations

import asyncio
import json
import os
import re
import sqlite3
import time
import unicodedata
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from dotenv import load_dotenv

# 先加载 .env，再导入读取环境变量的本地模块（db 的 DATA_DIR、auth 的 SESSION_TTL）
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from fastapi import Body, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ValidationError

from . import auth, prompts
from .db import BASE_DIR, DB_PATH, connect, content_hash, dumps, init_db, loads, write_event
from .models import BatchRequest, ElementCardInput, QuestionInput
from .refdata import BY_SYMBOL, CATEGORIES, PERIODIC, canonical_category, get_by_any, get_by_name, get_by_number, get_by_symbol

WEB_DIR = BASE_DIR / "web"
KEEP_VERSIONS = int(os.getenv("KEEP_VERSIONS", "20"))
MAX_BATCH = int(os.getenv("MAX_BATCH_ITEMS", "200"))
MAX_BODY = int(os.getenv("MAX_BODY_BYTES", str(1024 * 1024)))
COOKIE_NAME = "element_admin_session"
SERVER_FIELDS = {"version", "createdAt", "updatedAt", "contentHash", "updatedBy", "deletedAt"}


# ------------------------------------------------------------------ 通用工具


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def fail(status_code: int, code: str, message: str, details: list | None = None) -> None:
    raise HTTPException(status_code=status_code, detail={"error": {"code": code, "message": message, "details": details or []}})


def pyd_errors(exc: ValidationError) -> list[dict]:
    out: list[dict] = []
    for err in exc.errors():
        loc = ".".join(str(x) for x in err.get("loc", ()))
        msg = str(err.get("msg", ""))
        if msg.startswith("Value error, "):
            msg = msg[len("Value error, "):]
        out.append({"field": loc, "code": err.get("type", "invalid"), "message": msg})
    return out


def require_player(value: Any) -> str:
    if not isinstance(value, str):
        fail(400, "invalid_player", "playerId 必须是字符串")
    value = value.strip()
    if not value or len(value) > 100:
        fail(400, "invalid_player", "playerId 长度必须为 1~100")
    return value


def parse_paging(page: int, page_size: int) -> tuple[int, int]:
    try:
        page = int(page)
        page_size = int(page_size)
    except (TypeError, ValueError):
        fail(400, "invalid_paging", "分页参数必须是整数")
    if page < 1:
        page = 1
    if page_size < 1:
        page_size = 20
    if page_size > 50:
        page_size = 50
    return page, page_size


def admin_via_request(request: Request, x_admin_token: str | None) -> bool:
    if x_admin_token and x_admin_token == auth.admin_token():
        return True
    return auth.valid_session(request.cookies.get(COOKIE_NAME))


def require_admin(request: Request, x_admin_token: str | None = Header(default=None)) -> None:
    if not admin_via_request(request, x_admin_token):
        fail(401, "unauthorized", "需要管理员身份")


def parse_bearer(authorization: str | None) -> str | None:
    if not authorization:
        return None
    parts = authorization.split(" ", 1)
    if len(parts) == 2 and parts[0].lower() == "bearer" and parts[1].strip():
        return parts[1].strip()
    return None


def require_upload(request: Request, authorization: str | None, x_admin_token: str | None, kind: str) -> str:
    """kind = 'question' | 'element'；返回操作者标签。"""
    if admin_via_request(request, x_admin_token):
        return "admin"
    token = parse_bearer(authorization)
    if not token:
        fail(401, "unauthorized", "缺少上传令牌")
    if token == auth.admin_token():
        return "admin"
    if kind == "question":
        if token == auth.question_upload_token():
            return "question-upload"
        if token == auth.element_upload_token():
            fail(403, "forbidden", "该令牌无权上传题目")
    else:
        if token == auth.element_upload_token():
            return "element-upload"
        if token == auth.question_upload_token():
            fail(403, "forbidden", "该令牌无权上传元素知识卡")
    fail(401, "unauthorized", "上传令牌无效")


_rl: dict[str, list[float]] = {}


def rate_limit(request: Request, bucket: str, limit: int, window: int = 60) -> None:
    host = request.client.host if request.client else "unknown"
    key = f"{bucket}:{host}"
    nowt = time.time()
    arr = _rl.setdefault(key, [])
    arr[:] = [t for t in arr if nowt - t < window]
    if len(arr) >= limit:
        fail(429, "too_many_requests", "操作过于频繁，请稍后再试")
    arr.append(nowt)


# ------------------------------------------------------------------ 启动


@asynccontextmanager
async def lifespan(app: FastAPI):
    auth.ensure_tokens()
    init_db()
    yield


app = FastAPI(title="元素知识海龟汤", version="0.1.0", lifespan=lifespan)

_origins = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip()]
if _origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Admin-Token"],
    )


@app.middleware("http")
async def api_guard(request: Request, call_next):
    if request.method in ("POST", "PATCH", "PUT") and request.url.path.startswith("/api/"):
        try:
            length = int(request.headers.get("content-length") or 0)
        except ValueError:
            length = 0
        if length > MAX_BODY:
            return JSONResponse(
                {"error": {"code": "payload_too_large", "message": f"请求体不能超过 {MAX_BODY} 字节", "details": []}},
                status_code=413,
            )
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    if isinstance(exc.detail, dict) and "error" in exc.detail:
        return JSONResponse({"error": exc.detail["error"]}, status_code=exc.status_code, headers=exc.headers)
    return JSONResponse(
        {"error": {"code": "http_error", "message": str(exc.detail), "details": []}},
        status_code=exc.status_code,
        headers=exc.headers,
    )


@app.exception_handler(RequestValidationError)
async def request_validation_handler(request: Request, exc: RequestValidationError):
    details = []
    for err in exc.errors():
        details.append(
            {
                "field": ".".join(str(x) for x in err.get("loc", ())),
                "code": err.get("type", "invalid"),
                "message": str(err.get("msg", "")),
            }
        )
    return JSONResponse(
        {"error": {"code": "validation_error", "message": "请求数据不合法", "details": details}},
        status_code=422,
    )


# ------------------------------------------------------------------ 题目：持久化与响应


def progress_get(conn: sqlite3.Connection, player_id: str, qid: str) -> dict | None:
    row = conn.execute("SELECT data FROM progress WHERE player_id=? AND question_id=?", (player_id, qid)).fetchone()
    return loads(row["data"]) if row else None


def progress_save(conn: sqlite3.Connection, player_id: str, qid: str, prog: dict, now: str) -> None:
    prog["updatedAt"] = now
    conn.execute(
        "INSERT INTO progress (player_id, question_id, data, updated_at) VALUES (?,?,?,?) "
        "ON CONFLICT(player_id, question_id) DO UPDATE SET data=excluded.data, updated_at=excluded.updated_at",
        (player_id, qid, dumps(prog), now),
    )


def default_progress(q: dict, now: str) -> dict:
    base = q.get("scoring", {}).get("base", 100)
    return {
        "status": "in_progress",
        "attempts": 0,
        "wrongGuesses": 0,
        "hintsUnlocked": 0,
        "presetAnswers": {},
        "score": base,
        "bestScore": 0,
        "startedAt": now,
        "updatedAt": now,
    }


def compute_score(q: dict, prog: dict) -> int:
    scoring = q.get("scoring", {})
    base = int(scoring.get("base", 100))
    penalty = int(scoring.get("wrongGuessPenalty", 5))
    cost = sum(int(h.get("cost", 10)) for h in q.get("hints", []) if int(h.get("level", 0)) <= int(prog.get("hintsUnlocked", 0)))
    return max(0, base - cost - int(prog.get("wrongGuesses", 0)) * penalty)


def player_question_payload(row: sqlite3.Row, prog: dict | None) -> dict:
    q = loads(row["data"])
    status = prog.get("status") if prog else None
    out: dict[str, Any] = {
        "id": row["id"],
        "title": q["title"],
        "surface": q["surface"],
        "difficulty": q["difficulty"],
        "tags": q.get("tags", []),
        "cardUnlock": q.get("cardUnlock", "after_solve"),
        "version": row["version"],
        "updatedAt": row["updated_at"],
        "hintCount": len(q.get("hints", [])),
        "presetQuestions": [{"id": p["id"], "text": p["text"]} for p in q.get("presetQuestions", [])],
        "scoring": q.get("scoring", {}),
    }
    unlocked = int(prog.get("hintsUnlocked", 0)) if prog else 0
    hints = q.get("hints", [])
    out["nextHint"] = (
        {"level": hints[unlocked]["level"], "cost": hints[unlocked].get("cost", 10)}
        if unlocked < len(hints) and status in (None, "in_progress")
        else None
    )
    if prog:
        out["progress"] = {
            "status": status,
            "attempts": prog.get("attempts", 0),
            "wrongGuesses": prog.get("wrongGuesses", 0),
            "hintsUnlocked": unlocked,
            "hints": [{"level": h["level"], "text": h["text"]} for h in hints if int(h.get("level", 0)) <= unlocked],
            "presetAnswers": prog.get("presetAnswers", {}),
            "score": prog.get("score", 0),
            "bestScore": prog.get("bestScore", 0),
            "maxAttempts": q.get("scoring", {}).get("maxAttempts", 0),
        }
    solved = status == "solved"
    revealed = status == "revealed"
    if solved or revealed:
        out["answer"] = q["answer"]
        out["explanation"] = q["explanation"]
    if solved:
        out["relatedElements"] = q.get("relatedElements", [])
    elif q.get("cardUnlock", "after_solve") == "public":
        out["relatedElements"] = q.get("relatedElements", [])
    else:
        out.pop("relatedElements", None)
    return out


def question_full(row: sqlite3.Row) -> dict:
    data = loads(row["data"])
    data.update(
        {
            "version": row["version"],
            "createdAt": row["created_at"],
            "updatedAt": row["updated_at"],
            "contentHash": row["content_hash"],
        }
    )
    return data


def persist_question(conn: sqlite3.Connection, q: QuestionInput, mode: str = "upsert", dry_run: bool = False, now: str | None = None) -> dict:
    now = now or now_iso()
    data = q.model_dump(mode="json")
    h = content_hash(data)
    row = conn.execute("SELECT id, data, version, content_hash, updated_at FROM questions WHERE id=?", (q.id,)).fetchone()
    if row is not None:
        if mode == "create_only":
            return {"status": "error", "errors": [{"field": "id", "code": "exists", "message": "题目 id 已存在"}], "version": row["version"]}
        if row["content_hash"] == h:
            return {"status": "unchanged", "version": row["version"], "updatedAt": row["updated_at"]}
        new_version = int(row["version"]) + 1
        if dry_run:
            return {"status": "updated", "version": new_version}
        if KEEP_VERSIONS > 0:
            conn.execute(
                "INSERT OR REPLACE INTO question_versions (question_id, version, data, archived_at) VALUES (?,?,?,?)",
                (q.id, row["version"], row["data"], now),
            )
            conn.execute(
                "DELETE FROM question_versions WHERE question_id=? AND version NOT IN "
                "(SELECT version FROM question_versions WHERE question_id=? ORDER BY version DESC LIMIT ?)",
                (q.id, q.id, KEEP_VERSIONS),
            )
        conn.execute(
            "UPDATE questions SET data=?, status=?, version=?, content_hash=?, updated_at=? WHERE id=?",
            (dumps(data), q.status, new_version, h, now, q.id),
        )
        write_event(conn, "question.updated", {"type": "question.updated", "id": q.id, "action": "updated", "version": new_version, "at": now}, now)
        return {"status": "updated", "version": new_version, "updatedAt": now}
    if dry_run:
        return {"status": "created", "version": 1}
    conn.execute(
        "INSERT INTO questions (id, data, status, version, content_hash, created_at, updated_at) VALUES (?,?,?,?,?,?,?)",
        (q.id, dumps(data), q.status, 1, h, now, now),
    )
    write_event(conn, "question.created", {"type": "question.created", "id": q.id, "action": "created", "version": 1, "at": now}, now)
    return {"status": "created", "version": 1, "updatedAt": now}


def guess_matches(answer: dict, raw: str) -> bool:
    text = unicodedata.normalize("NFKC", raw).strip().lower()
    text = re.sub(r"\s+", "", text)
    variants = {text}
    changed = True
    while changed:
        changed = False
        for suffix in ("元素", "号"):
            for v in list(variants):
                if v.endswith(suffix) and len(v) > len(suffix):
                    nv = v[: -len(suffix)]
                    if nv not in variants:
                        variants.add(nv)
                        changed = True
    candidates: set[str] = set()
    for value in [answer.get("symbol"), answer.get("name"), answer.get("atomicNumber"), *answer.get("aliases", [])]:
        if value is None:
            continue
        s = unicodedata.normalize("NFKC", str(value)).strip().lower()
        candidates.add(re.sub(r"\s+", "", s))
    ref = get_by_any(answer.get("symbol"))
    if ref:
        candidates.add(ref["zh"].lower())
        candidates.add(ref["en"].lower())
    for v in variants:
        if v.isdigit() and answer.get("atomicNumber") is not None:
            try:
                if int(v) == int(answer["atomicNumber"]):
                    return True
            except ValueError:
                pass
        if v in candidates:
            return True
    return False


# ------------------------------------------------------------------ 元素卡：持久化与响应


def element_full(row: sqlite3.Row) -> dict:
    data = loads(row["data"])
    data.update(
        {
            "version": row["version"],
            "createdAt": row["created_at"],
            "updatedAt": row["updated_at"],
            "updatedBy": row["updated_by"],
            "contentHash": row["content_hash"],
        }
    )
    return data


def persist_element(conn: sqlite3.Connection, e: ElementCardInput, dry_run: bool = False, now: str | None = None, actor: str = "upload") -> dict:
    now = now or now_iso()
    data = e.model_dump(mode="json")
    h = content_hash(data)
    key = e.symbol
    row = conn.execute("SELECT * FROM element_cards WHERE key=?", (key,)).fetchone()
    if row is not None:
        if row["content_hash"] == h:
            return {"status": "unchanged", "version": row["version"], "updatedAt": row["updated_at"]}
        new_version = int(row["version"]) + 1
        if dry_run:
            return {"status": "updated", "version": new_version}
        if KEEP_VERSIONS > 0:
            conn.execute(
                "INSERT OR REPLACE INTO element_card_versions (card_key, version, data, archived_at, updated_by) VALUES (?,?,?,?,?)",
                (key, row["version"], row["data"], now, row["updated_by"]),
            )
            conn.execute(
                "DELETE FROM element_card_versions WHERE card_key=? AND version NOT IN "
                "(SELECT version FROM element_card_versions WHERE card_key=? ORDER BY version DESC LIMIT ?)",
                (key, key, KEEP_VERSIONS),
            )
        conn.execute(
            "UPDATE element_cards SET atomic_number=?, name=?, period=?, group_num=?, block=?, category=?, data=?, status=?, "
            "version=?, content_hash=?, updated_by=?, updated_at=? WHERE key=?",
            (e.atomicNumber, e.name, e.period, e.group, e.block, e.category, dumps(data), e.status, new_version, h, actor, now, key),
        )
        write_event(conn, "element.updated", {"type": "element.updated", "key": key, "symbol": key, "action": "updated", "version": new_version, "at": now}, now)
        return {"status": "updated", "version": new_version, "updatedAt": now}
    if dry_run:
        return {"status": "created", "version": 1}
    conn.execute(
        "INSERT INTO element_cards (key, symbol, atomic_number, name, period, group_num, block, category, data, status, version, content_hash, updated_by, created_at, updated_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (key, e.symbol, e.atomicNumber, e.name, e.period, e.group, e.block, e.category, dumps(data), e.status, 1, h, actor, now, now),
    )
    write_event(conn, "element.created", {"type": "element.created", "key": key, "symbol": key, "action": "created", "version": 1, "at": now}, now)
    return {"status": "created", "version": 1, "updatedAt": now}


# ------------------------------------------------------------------ 请求体模型


class AskBody(BaseModel):
    playerId: str
    presetQuestionId: str
    idempotencyKey: Optional[str] = None


class PlayerBody(BaseModel):
    playerId: str
    idempotencyKey: Optional[str] = None


class HintBody(BaseModel):
    playerId: str
    idempotencyKey: Optional[str] = None


class GuessBody(PlayerBody):
    input: str


class RevealBody(PlayerBody):
    confirm: bool = False


class ResetBody(BaseModel):
    playerId: str


class SessionBody(BaseModel):
    token: str


# ------------------------------------------------------------------ 玩家端：题目


@app.get("/api/questions")
def list_questions(
    q: Optional[str] = None,
    difficulty: Optional[str] = None,
    tag: Optional[list[str]] = Query(default=None),
    solved: Optional[str] = None,
    playerId: Optional[str] = None,
    page: int = 1,
    pageSize: int = 20,
):
    page, page_size = parse_paging(page, pageSize)
    if difficulty and difficulty not in ("easy", "medium", "hard"):
        fail(400, "invalid_difficulty", "difficulty 只能是 easy/medium/hard")
    if solved and solved not in ("solved", "unsolved"):
        fail(400, "invalid_solved", "solved 只能是 solved 或 unsolved")
    if solved and not playerId:
        fail(400, "missing_player", "按是否已解筛选需要 playerId")
    if playerId:
        playerId = require_player(playerId)
    conn = connect()
    try:
        rows = conn.execute("SELECT * FROM questions WHERE status='published' ORDER BY updated_at DESC").fetchall()
        progress_map: dict[str, dict] = {}
        if playerId:
            for r in conn.execute("SELECT question_id, data FROM progress WHERE player_id=?", (playerId,)):
                progress_map[r["question_id"]] = loads(r["data"])
        out = []
        ql = (q or "").strip().lower()
        tags_req = [t.strip().lower() for t in (tag or []) if t and t.strip()]
        for row in rows:
            data = loads(row["data"])
            if difficulty and data.get("difficulty", "medium") != difficulty:
                continue
            if ql and ql not in data.get("title", "").lower() and not any(ql in str(t).lower() for t in data.get("tags", [])):
                continue
            if tags_req:
                row_tags = {str(t).strip().lower() for t in data.get("tags", [])}
                if not all(t in row_tags for t in tags_req):
                    continue
            prog = progress_map.get(row["id"])
            is_solved = bool(prog and prog.get("status") == "solved")
            if solved == "solved" and not is_solved:
                continue
            if solved == "unsolved" and is_solved:
                continue
            out.append(
                {
                    "id": row["id"],
                    "title": data.get("title", ""),
                    "difficulty": data.get("difficulty", "medium"),
                    "tags": data.get("tags", []),
                    "version": row["version"],
                    "updatedAt": row["updated_at"],
                    "solved": is_solved,
                    "bestScore": (prog or {}).get("bestScore", 0),
                }
            )
        total = len(out)
        start = (page - 1) * page_size
        items = out[start:start + page_size]
        return {"items": items, "total": total, "page": page, "pageSize": page_size}
    finally:
        conn.close()


@app.get("/api/questions/existing")
def existing_questions(ids: Optional[str] = None, q: Optional[str] = None):
    conn = connect()
    try:
        rows = conn.execute("SELECT * FROM questions WHERE status='published' ORDER BY updated_at DESC").fetchall()
        out: list[dict] = []
        id_set = {x.strip() for x in (ids or "").split(",") if x.strip()}
        ql = (q or "").strip().lower()
        for row in rows:
            data = loads(row["data"])
            if id_set and row["id"] not in id_set:
                continue
            if ql and ql not in data.get("title", "").lower():
                continue
            out.append(
                {
                    "id": row["id"],
                    "title": data.get("title", ""),
                    "version": row["version"],
                    "contentHash": row["content_hash"],
                    "updatedAt": row["updated_at"],
                }
            )
            if len(out) >= 500:
                break
        return {"items": out}
    finally:
        conn.close()


@app.get("/api/questions/{qid}")
def get_question(qid: str, playerId: Optional[str] = None):
    conn = connect()
    try:
        row = conn.execute("SELECT * FROM questions WHERE id=?", (qid,)).fetchone()
        if row is None or row["status"] != "published":
            fail(404, "not_found", "题目不存在")
        prog = None
        if playerId:
            pid = require_player(playerId)
            prog = progress_get(conn, pid, qid)
        return player_question_payload(row, prog)
    finally:
        conn.close()


def _idem_key(pid: str, qid: str, action: str, key: str | None) -> str | None:
    if not key or not isinstance(key, str):
        return None
    key = key.strip()
    if not key:
        return None
    return f"{pid}:{qid}:{action}:{key}"[:400]


def _idem_lookup(conn: sqlite3.Connection, key: str | None):
    if not key:
        return None
    row = conn.execute("SELECT response, status FROM idempotency WHERE key=?", (key,)).fetchone()
    if not row:
        return None
    return JSONResponse(loads(row["response"]), status_code=row["status"])


def _idem_store(conn: sqlite3.Connection, key: str | None, obj: dict, now: str) -> None:
    if not key:
        return
    conn.execute(
        "INSERT OR REPLACE INTO idempotency (key, response, status, created_at) VALUES (?,?,?,?)",
        (key, json.dumps(obj, ensure_ascii=False), 200, now),
    )


def _load_question_row(conn: sqlite3.Connection, qid: str) -> tuple[sqlite3.Row, dict]:
    row = conn.execute("SELECT * FROM questions WHERE id=?", (qid,)).fetchone()
    if row is None or row["status"] != "published":
        fail(404, "not_found", "题目不存在")
    return row, loads(row["data"])


@app.post("/api/questions/{qid}/ask")
def ask_preset(qid: str, body: AskBody):
    pid = require_player(body.playerId)
    conn = connect()
    try:
        idem = _idem_key(pid, qid, "ask", body.idempotencyKey)
        cached = _idem_lookup(conn, idem)
        if cached is not None:
            return cached
        now = now_iso()
        row, q = _load_question_row(conn, qid)
        prog = progress_get(conn, pid, qid) or default_progress(q, now)
        if prog.get("status") != "in_progress":
            fail(409, "round_finished", "本轮已结束，不能继续提问")
        pq = next((p for p in q.get("presetQuestions", []) if p["id"] == body.presetQuestionId), None)
        if pq is None:
            fail(404, "not_found", "预设问题不存在")
        already = body.presetQuestionId in prog.get("presetAnswers", {})
        if not already:
            prog.setdefault("presetAnswers", {})[body.presetQuestionId] = pq["answer"]
            progress_save(conn, pid, qid, prog, now)
        res = {"presetQuestionId": pq["id"], "answer": pq["answer"], "alreadyAsked": already}
        _idem_store(conn, idem, res, now)
        conn.commit()
        return res
    finally:
        conn.close()


@app.post("/api/questions/{qid}/hint")
def unlock_hint(qid: str, body: HintBody):
    pid = require_player(body.playerId)
    conn = connect()
    try:
        idem = _idem_key(pid, qid, "hint", body.idempotencyKey)
        cached = _idem_lookup(conn, idem)
        if cached is not None:
            return cached
        now = now_iso()
        row, q = _load_question_row(conn, qid)
        prog = progress_get(conn, pid, qid) or default_progress(q, now)
        if prog.get("status") != "in_progress":
            fail(409, "round_finished", "本轮已结束，不能再解锁提示")
        hints = q.get("hints", [])
        unlocked = int(prog.get("hintsUnlocked", 0))
        if unlocked >= len(hints):
            fail(409, "no_more_hints", "没有更多提示了")
        level = unlocked + 1
        hint = hints[unlocked]
        prog["hintsUnlocked"] = level
        prog["score"] = compute_score(q, prog)
        progress_save(conn, pid, qid, prog, now)
        res: dict[str, Any] = {"level": level, "text": hint["text"], "cost": hint.get("cost", 10), "score": prog["score"]}
        if level < len(hints):
            res["nextHint"] = {"level": hints[level]["level"], "cost": hints[level].get("cost", 10)}
        else:
            res["nextHint"] = None
        _idem_store(conn, idem, res, now)
        conn.commit()
        return res
    finally:
        conn.close()


@app.post("/api/questions/{qid}/guess")
def submit_guess(qid: str, body: GuessBody):
    pid = require_player(body.playerId)
    guess = body.input.strip()
    if not guess:
        fail(400, "empty_guess", "请输入你的猜测")
    conn = connect()
    try:
        idem = _idem_key(pid, qid, "guess", body.idempotencyKey)
        cached = _idem_lookup(conn, idem)
        if cached is not None:
            return cached
        now = now_iso()
        row, q = _load_question_row(conn, qid)
        prog = progress_get(conn, pid, qid) or default_progress(q, now)
        if prog.get("status") != "in_progress":
            fail(409, "round_finished", "本轮已结束")
        scoring = q.get("scoring", {})
        max_attempts = int(scoring.get("maxAttempts", 0))
        if max_attempts > 0 and int(prog.get("attempts", 0)) >= max_attempts:
            fail(409, "max_attempts", "已达到最大尝试次数")
        correct = guess_matches(q["answer"], guess)
        prog["attempts"] = int(prog.get("attempts", 0)) + 1
        if correct:
            prog["status"] = "solved"
            prog["score"] = compute_score(q, prog)
            prog["bestScore"] = max(int(prog.get("bestScore", 0)), int(prog["score"]))
            prog["solvedAt"] = now
            progress_save(conn, pid, qid, prog, now)
            res = {
                "correct": True,
                "attempts": prog["attempts"],
                "wrongGuesses": prog["wrongGuesses"],
                "score": prog["score"],
                "status": "solved",
                "bestScore": prog["bestScore"],
                "answer": q["answer"],
                "explanation": q["explanation"],
                "relatedElements": q.get("relatedElements", []),
            }
        else:
            prog["wrongGuesses"] = int(prog.get("wrongGuesses", 0)) + 1
            prog["score"] = compute_score(q, prog)
            progress_save(conn, pid, qid, prog, now)
            res = {
                "correct": False,
                "attempts": prog["attempts"],
                "wrongGuesses": prog["wrongGuesses"],
                "score": prog["score"],
                "status": "in_progress",
                "maxAttempts": max_attempts,
            }
        _idem_store(conn, idem, res, now)
        conn.commit()
        return res
    finally:
        conn.close()


@app.post("/api/questions/{qid}/reveal")
def reveal_question(qid: str, body: RevealBody):
    pid = require_player(body.playerId)
    if not body.confirm:
        fail(400, "confirm_required", "需要确认放弃并查看答案")
    conn = connect()
    try:
        idem = _idem_key(pid, qid, "reveal", body.idempotencyKey)
        cached = _idem_lookup(conn, idem)
        if cached is not None:
            return cached
        now = now_iso()
        row, q = _load_question_row(conn, qid)
        prog = progress_get(conn, pid, qid) or default_progress(q, now)
        if prog.get("status") != "in_progress":
            fail(409, "round_finished", "本轮已结束")
        prog["status"] = "revealed"
        prog["score"] = 0
        prog["revealedAt"] = now
        progress_save(conn, pid, qid, prog, now)
        res: dict[str, Any] = {
            "status": "revealed",
            "score": 0,
            "answer": q["answer"],
            "explanation": q["explanation"],
            "bestScore": prog.get("bestScore", 0),
        }
        if q.get("cardUnlock", "after_solve") == "public":
            res["relatedElements"] = q.get("relatedElements", [])
        _idem_store(conn, idem, res, now)
        conn.commit()
        return res
    finally:
        conn.close()


@app.post("/api/questions/{qid}/reset")
def reset_question(qid: str, body: ResetBody):
    pid = require_player(body.playerId)
    conn = connect()
    try:
        now = now_iso()
        row, q = _load_question_row(conn, qid)
        old = progress_get(conn, pid, qid)
        best = int(old.get("bestScore", 0)) if old else 0
        prog = default_progress(q, now)
        prog["bestScore"] = best
        progress_save(conn, pid, qid, prog, now)
        conn.commit()
        return {"status": "in_progress", "score": prog["score"], "attempts": 0, "bestScore": best}
    finally:
        conn.close()


@app.get("/api/me")
def my_progress(playerId: Optional[str] = None):
    if not playerId:
        fail(400, "missing_player", "需要 playerId")
    pid = require_player(playerId)
    conn = connect()
    try:
        rows = conn.execute(
            "SELECT p.question_id, p.data AS pdata, p.updated_at AS pupdated, q.data AS qdata FROM progress p "
            "JOIN questions q ON q.id = p.question_id WHERE p.player_id=? AND q.status='published' "
            "ORDER BY p.updated_at DESC",
            (pid,),
        ).fetchall()
        items = []
        stats = {"solved": 0, "inProgress": 0, "revealed": 0, "totalBestScore": 0, "totalAttempts": 0}
        for r in rows:
            pd = loads(r["pdata"])
            qd = loads(r["qdata"])
            st = pd.get("status", "in_progress")
            items.append(
                {
                    "questionId": r["question_id"],
                    "title": qd.get("title", ""),
                    "status": st,
                    "score": pd.get("score", 0),
                    "bestScore": pd.get("bestScore", 0),
                    "attempts": pd.get("attempts", 0),
                    "updatedAt": pd.get("updatedAt", r["pupdated"]),
                }
            )
            if st == "solved":
                stats["solved"] += 1
            elif st == "revealed":
                stats["revealed"] += 1
            else:
                stats["inProgress"] += 1
            stats["totalBestScore"] += int(pd.get("bestScore", 0))
            stats["totalAttempts"] += int(pd.get("attempts", 0))
        return {"stats": stats, "items": items}
    finally:
        conn.close()


@app.delete("/api/me")
def clear_my_progress(playerId: Optional[str] = None):
    if not playerId:
        fail(400, "missing_player", "需要 playerId")
    pid = require_player(playerId)
    conn = connect()
    try:
        cur = conn.execute("DELETE FROM progress WHERE player_id=?", (pid,))
        conn.commit()
        return {"ok": True, "deleted": cur.rowcount}
    finally:
        conn.close()


# ------------------------------------------------------------------ 上传：题目


@app.post("/api/questions/batch")
def upload_questions(
    payload: BatchRequest,
    request: Request,
    authorization: Optional[str] = Header(default=None),
    x_admin_token: Optional[str] = Header(default=None),
):
    rate_limit(request, "question-upload", 120)
    actor = require_upload(request, authorization, x_admin_token, "question")
    if not payload.items:
        fail(400, "empty_items", "items 不能为空")
    if len(payload.items) > MAX_BATCH:
        fail(413, "too_many_items", f"单批最多 {MAX_BATCH} 条")
    now = now_iso()
    conn = connect()
    summary = {"total": len(payload.items), "created": 0, "updated": 0, "unchanged": 0, "errors": 0}
    results: list[dict] = []
    try:
        for i, raw in enumerate(payload.items):
            if not isinstance(raw, dict):
                summary["errors"] += 1
                results.append({"index": i, "id": None, "status": "error", "errors": [{"field": "", "code": "invalid_item", "message": "题目必须是 JSON 对象"}]})
                continue
            try:
                q = QuestionInput.model_validate(raw)
            except ValidationError as e:
                summary["errors"] += 1
                results.append({"index": i, "id": raw.get("id"), "status": "error", "errors": pyd_errors(e)})
                continue
            res = persist_question(conn, q, mode=payload.mode, dry_run=payload.dryRun, now=now)
            if res["status"] == "error":
                summary["errors"] += 1
                results.append({"index": i, "id": q.id, "status": "error", "errors": res.get("errors", [])})
            else:
                summary[res["status"]] += 1
                item = {"index": i, "id": q.id, "status": res["status"], "version": res["version"]}
                if not payload.dryRun and res.get("updatedAt"):
                    item["updatedAt"] = res["updatedAt"]
                results.append(item)
        if not payload.dryRun:
            conn.commit()
        else:
            conn.rollback()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    body = {"summary": summary, "items": results, "dryRun": payload.dryRun}
    return JSONResponse(body, status_code=200 if summary["errors"] == 0 else 207)


# ------------------------------------------------------------------ 上传：元素知识卡


@app.post("/api/elements")
def upload_one_element(
    request: Request,
    body: dict = Body(...),
    authorization: Optional[str] = Header(default=None),
    x_admin_token: Optional[str] = Header(default=None),
):
    rate_limit(request, "element-upload", 120)
    actor = require_upload(request, authorization, x_admin_token, "element")
    try:
        e = ElementCardInput.model_validate(body)
    except ValidationError as exc:
        fail(422, "validation_error", "元素知识卡不合法", pyd_errors(exc))
    now = now_iso()
    conn = connect()
    try:
        res = persist_element(conn, e, now=now, actor=actor)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    out = {"key": e.symbol, "atomicNumber": e.atomicNumber, "status": res["status"], "version": res["version"]}
    if res.get("updatedAt"):
        out["updatedAt"] = res["updatedAt"]
    return JSONResponse(out, status_code=201 if res["status"] == "created" else 200)


@app.post("/api/elements/batch")
def upload_elements(
    payload: BatchRequest,
    request: Request,
    authorization: Optional[str] = Header(default=None),
    x_admin_token: Optional[str] = Header(default=None),
):
    rate_limit(request, "element-upload", 120)
    actor = require_upload(request, authorization, x_admin_token, "element")
    if not payload.items:
        fail(400, "empty_items", "items 不能为空")
    if len(payload.items) > MAX_BATCH:
        fail(413, "too_many_items", f"单批最多 {MAX_BATCH} 条")
    now = now_iso()
    conn = connect()
    summary = {"total": len(payload.items), "created": 0, "updated": 0, "unchanged": 0, "errors": 0}
    results: list[dict] = []
    try:
        for i, raw in enumerate(payload.items):
            if not isinstance(raw, dict):
                summary["errors"] += 1
                results.append({"index": i, "key": None, "status": "error", "errors": [{"field": "", "code": "invalid_item", "message": "知识卡必须是 JSON 对象"}]})
                continue
            try:
                e = ElementCardInput.model_validate(raw)
            except ValidationError as exc:
                summary["errors"] += 1
                results.append(
                    {
                        "index": i,
                        "key": raw.get("symbol"),
                        "symbol": raw.get("symbol"),
                        "atomicNumber": raw.get("atomicNumber"),
                        "status": "error",
                        "errors": pyd_errors(exc),
                    }
                )
                continue
            res = persist_element(conn, e, dry_run=payload.dryRun, now=now, actor=actor)
            summary[res["status"]] += 1
            item: dict[str, Any] = {
                "index": i,
                "key": e.symbol,
                "symbol": e.symbol,
                "atomicNumber": e.atomicNumber,
                "status": res["status"],
                "version": res["version"],
            }
            if not payload.dryRun and res.get("updatedAt"):
                item["updatedAt"] = res["updatedAt"]
            results.append(item)
        if not payload.dryRun:
            conn.commit()
        else:
            conn.rollback()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    body = {"summary": summary, "items": results, "dryRun": payload.dryRun}
    return JSONResponse(body, status_code=200 if summary["errors"] == 0 else 207)


@app.get("/api/elements/existing")
def existing_elements():
    conn = connect()
    try:
        rows = conn.execute("SELECT * FROM element_cards WHERE status='published' ORDER BY atomic_number").fetchall()
        return {
            "items": [
                {
                    "symbol": r["symbol"],
                    "name": r["name"],
                    "atomicNumber": r["atomic_number"],
                    "version": r["version"],
                    "updatedAt": r["updated_at"],
                    "contentHash": r["content_hash"],
                }
                for r in rows
            ]
        }
    finally:
        conn.close()


@app.get("/api/elements")
def list_elements(
    q: Optional[str] = None,
    period: Optional[int] = None,
    group: Optional[int] = None,
    category: Optional[str] = None,
    tag: Optional[str] = None,
    sort: str = "atomic",
    page: int = 1,
    pageSize: int = 20,
):
    if sort not in ("atomic", "updated"):
        fail(400, "invalid_sort", "sort 只能是 atomic 或 updated")
    page, page_size = parse_paging(page, pageSize)
    conn = connect()
    try:
        rows = conn.execute("SELECT * FROM element_cards WHERE status='published' ORDER BY atomic_number").fetchall()
        ql = (q or "").strip().lower()
        cat = canonical_category(category) if category else None
        tagl = (tag or "").strip().lower()
        filtered: list[dict] = []
        for r in rows:
            data = loads(r["data"])
            if period is not None and r["period"] != period:
                continue
            if group is not None and r["group_num"] != group:
                continue
            if category and r["category"] != (cat or category):
                continue
            if tagl and tagl not in [str(t).strip().lower() for t in data.get("tags", [])]:
                continue
            if ql:
                hay = " ".join(
                    [
                        str(r["symbol"]).lower(),
                        str(r["name"]).lower(),
                        str(r["atomic_number"]),
                        " ".join(str(a).lower() for a in data.get("aliases", [])),
                        str(data.get("summary", "")).lower(),
                        " ".join(str(t).lower() for t in data.get("tags", [])),
                    ]
                )
                if ql not in hay:
                    continue
            filtered.append(
                {
                    "symbol": data.get("symbol", r["symbol"]),
                    "name": data.get("name", r["name"]),
                    "atomicNumber": data.get("atomicNumber", r["atomic_number"]),
                    "period": data.get("period"),
                    "group": data.get("group"),
                    "block": data.get("block"),
                    "category": data.get("category"),
                    "tags": data.get("tags", []),
                    "summary": data.get("summary", ""),
                    "version": r["version"],
                    "updatedAt": r["updated_at"],
                }
            )
        if sort == "updated":
            filtered.sort(key=lambda x: x.get("updatedAt") or "", reverse=True)
        total = len(filtered)
        start = (page - 1) * page_size
        return {"items": filtered[start:start + page_size], "total": total, "page": page, "pageSize": page_size, "sort": sort}
    finally:
        conn.close()


@app.get("/api/elements/{key}")
def get_element(key: str, playerId: Optional[str] = None):
    ref = get_by_any(key)
    if not ref:
        fail(404, "not_found", "知识卡不存在")
    conn = connect()
    try:
        row = conn.execute("SELECT * FROM element_cards WHERE key=?", (ref["symbol"],)).fetchone()
        if row is None or row["status"] != "published":
            fail(404, "not_found", "知识卡不存在")
        out = element_full(row)
        related: list[dict] = []
        if playerId:
            pid = require_player(playerId)
            prog = {r["question_id"]: loads(r["data"]) for r in conn.execute("SELECT question_id, data FROM progress WHERE player_id=?", (pid,))}
            for qrow in conn.execute("SELECT * FROM questions WHERE status='published' ORDER BY updated_at DESC").fetchall():
                qdata = loads(qrow["data"])
                if ref["symbol"] not in qdata.get("relatedElements", []):
                    continue
                if (prog.get(qrow["id"]) or {}).get("status") == "solved":
                    related.append({"id": qrow["id"], "title": qdata.get("title", "")})
                    if len(related) >= 20:
                        break
        out["relatedQuestions"] = related
        return out
    finally:
        conn.close()


# ------------------------------------------------------------------ 管理：会话


@app.post("/api/admin/session")
def admin_login(body: SessionBody, request: Request, response: Response):
    rate_limit(request, "admin-login", 20)
    if not auth.admin_token() or body.token.strip() != auth.admin_token():
        fail(401, "unauthorized", "管理员令牌不正确")
    token = auth.create_session()
    secure = (
        request.url.scheme == "https"
        or request.headers.get("x-forwarded-proto", "").split(",")[0].strip().lower() == "https"
        or os.getenv("COOKIE_SECURE", "0").lower() in ("1", "true", "yes")
    )
    response.set_cookie(COOKIE_NAME, token, max_age=auth.SESSION_TTL, httponly=True, samesite="strict", secure=secure, path="/")
    return {"ok": True}


@app.get("/api/admin/session")
def admin_session_state(request: Request, x_admin_token: Optional[str] = Header(default=None)):
    return {"authenticated": admin_via_request(request, x_admin_token)}


@app.delete("/api/admin/session")
def admin_logout(request: Request, response: Response):
    auth.revoke_session(request.cookies.get(COOKIE_NAME))
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"ok": True}


# ------------------------------------------------------------------ 管理：题目


@app.get("/api/admin/questions")
def admin_list_questions(
    request: Request,
    q: Optional[str] = None,
    status: Optional[str] = None,
    page: int = 1,
    pageSize: int = 20,
    x_admin_token: Optional[str] = Header(default=None),
):
    require_admin(request, x_admin_token)
    page, page_size = parse_paging(page, pageSize)
    conn = connect()
    try:
        rows = conn.execute("SELECT * FROM questions ORDER BY updated_at DESC").fetchall()
        ql = (q or "").strip().lower()
        out = []
        for row in rows:
            data = loads(row["data"])
            if status and row["status"] != status:
                continue
            if ql and ql not in row["id"].lower() and ql not in data.get("title", "").lower():
                continue
            out.append(
                {
                    "id": row["id"],
                    "title": data.get("title", ""),
                    "difficulty": data.get("difficulty", "medium"),
                    "tags": data.get("tags", []),
                    "status": row["status"],
                    "version": row["version"],
                    "updatedAt": row["updated_at"],
                    "createdAt": row["created_at"],
                }
            )
        total = len(out)
        start = (page - 1) * page_size
        return {"items": out[start:start + page_size], "total": total, "page": page, "pageSize": page_size}
    finally:
        conn.close()


@app.get("/api/admin/questions/export")
def admin_export_questions(request: Request, x_admin_token: Optional[str] = Header(default=None)):
    require_admin(request, x_admin_token)
    conn = connect()
    try:
        rows = conn.execute("SELECT * FROM questions ORDER BY updated_at DESC").fetchall()
        payload = {"schemaVersion": 1, "exportedAt": now_iso(), "items": [question_full(r) for r in rows]}
        return JSONResponse(payload, headers={"Content-Disposition": 'attachment; filename="questions-export.json"'})
    finally:
        conn.close()


@app.get("/api/admin/questions/{qid}")
def admin_get_question(qid: str, request: Request, x_admin_token: Optional[str] = Header(default=None)):
    require_admin(request, x_admin_token)
    conn = connect()
    try:
        row = conn.execute("SELECT * FROM questions WHERE id=?", (qid,)).fetchone()
        if row is None:
            fail(404, "not_found", "题目不存在")
        return question_full(row)
    finally:
        conn.close()


@app.patch("/api/questions/{qid}")
def admin_patch_question(qid: str, request: Request, body: dict = Body(...), x_admin_token: Optional[str] = Header(default=None)):
    require_admin(request, x_admin_token)
    if not isinstance(body, dict):
        fail(400, "invalid_body", "请求体必须是 JSON 对象")
    conn = connect()
    try:
        row = conn.execute("SELECT * FROM questions WHERE id=?", (qid,)).fetchone()
        if row is None:
            fail(404, "not_found", "题目不存在")
        existing = loads(row["data"])
        patch = {k: v for k, v in body.items() if k not in SERVER_FIELDS}
        if "id" in patch and patch["id"] != qid:
            fail(422, "validation_error", "不能修改题目 id", [{"field": "id", "code": "immutable", "message": "题目 id 不可修改"}])
        merged = {**existing, **patch}
        merged["id"] = qid
        try:
            q = QuestionInput.model_validate(merged)
        except ValidationError as exc:
            fail(422, "validation_error", "题目数据不合法", pyd_errors(exc))
        res = persist_question(conn, q)
        conn.commit()
        new_row = conn.execute("SELECT * FROM questions WHERE id=?", (qid,)).fetchone()
        return question_full(new_row)
    except HTTPException:
        conn.rollback()
        raise
    finally:
        conn.close()


@app.delete("/api/questions/{qid}")
def admin_delete_question(qid: str, request: Request, x_admin_token: Optional[str] = Header(default=None)):
    require_admin(request, x_admin_token)
    conn = connect()
    try:
        row = conn.execute("SELECT * FROM questions WHERE id=?", (qid,)).fetchone()
        if row is None:
            fail(404, "not_found", "题目不存在")
        now = now_iso()
        conn.execute("DELETE FROM questions WHERE id=?", (qid,))
        write_event(conn, "question.deleted", {"type": "question.deleted", "id": qid, "action": "deleted", "version": row["version"], "at": now}, now)
        conn.commit()
        return {"deleted": True, "id": qid}
    finally:
        conn.close()


# ------------------------------------------------------------------ 管理：元素知识卡


@app.get("/api/admin/elements/coverage")
def admin_coverage(request: Request, x_admin_token: Optional[str] = Header(default=None)):
    require_admin(request, x_admin_token)
    conn = connect()
    try:
        rows = conn.execute("SELECT * FROM element_cards ORDER BY atomic_number").fetchall()
        have = {r["symbol"]: r for r in rows}
        missing = [{"symbol": p["symbol"], "atomicNumber": p["z"], "name": p["zh"]} for p in PERIODIC if p["symbol"] not in have]
        items = [
            {
                "symbol": r["symbol"],
                "name": r["name"],
                "atomicNumber": r["atomic_number"],
                "version": r["version"],
                "updatedAt": r["updated_at"],
                "status": r["status"],
            }
            for r in rows
        ]
        return {"total": len(PERIODIC), "uploaded": len(rows), "missing": missing, "items": items}
    finally:
        conn.close()


@app.get("/api/admin/elements/export")
def admin_export_elements(request: Request, x_admin_token: Optional[str] = Header(default=None)):
    require_admin(request, x_admin_token)
    conn = connect()
    try:
        rows = conn.execute("SELECT * FROM element_cards ORDER BY atomic_number").fetchall()
        payload = {"schemaVersion": 1, "exportedAt": now_iso(), "items": [element_full(r) for r in rows]}
        return JSONResponse(payload, headers={"Content-Disposition": 'attachment; filename="elements-export.json"'})
    finally:
        conn.close()


@app.get("/api/admin/elements")
def admin_list_elements(request: Request, q: Optional[str] = None, x_admin_token: Optional[str] = Header(default=None)):
    require_admin(request, x_admin_token)
    conn = connect()
    try:
        rows = conn.execute("SELECT * FROM element_cards ORDER BY atomic_number").fetchall()
        ql = (q or "").strip().lower()
        items = []
        for r in rows:
            data = element_full(r)
            if ql and ql not in " ".join([str(r["symbol"]).lower(), str(r["name"]).lower(), str(r["atomic_number"]), str(data.get("summary", "")).lower()]):
                continue
            items.append(data)
        return {"items": items, "total": len(items), "totalElements": len(PERIODIC)}
    finally:
        conn.close()


@app.get("/api/admin/elements/{key}/versions")
def admin_element_versions(key: str, request: Request, x_admin_token: Optional[str] = Header(default=None)):
    require_admin(request, x_admin_token)
    ref = get_by_any(key)
    if not ref:
        fail(404, "not_found", "元素不存在")
    conn = connect()
    try:
        rows = conn.execute("SELECT * FROM element_card_versions WHERE card_key=? ORDER BY version DESC", (ref["symbol"],)).fetchall()
        return {
            "items": [
                {"version": r["version"], "updatedAt": r["archived_at"], "updatedBy": r["updated_by"], "contentHash": content_hash(loads(r["data"]))}
                for r in rows
            ]
        }
    finally:
        conn.close()


@app.patch("/api/elements/{key}")
def admin_patch_element(key: str, request: Request, body: dict = Body(...), x_admin_token: Optional[str] = Header(default=None)):
    require_admin(request, x_admin_token)
    ref = get_by_any(key)
    if not ref:
        fail(404, "not_found", "元素不存在")
    if not isinstance(body, dict):
        fail(400, "invalid_body", "请求体必须是 JSON 对象")
    conn = connect()
    try:
        row = conn.execute("SELECT * FROM element_cards WHERE key=?", (ref["symbol"],)).fetchone()
        if row is None:
            fail(404, "not_found", "知识卡不存在")
        existing = loads(row["data"])
        patch = {k: v for k, v in body.items() if k not in SERVER_FIELDS}
        if patch.get("symbol") and get_by_symbol(patch["symbol"]) and get_by_symbol(patch["symbol"])["symbol"] != ref["symbol"]:  # type: ignore[index]
            fail(422, "validation_error", "不能修改元素符号或原子序数", [{"field": "symbol", "code": "immutable", "message": "元素符号/原子序数不可修改"}])
        if patch.get("atomicNumber") not in (None, "", ref["z"]) and str(patch.get("atomicNumber")) != str(ref["z"]):
            fail(422, "validation_error", "不能修改元素符号或原子序数", [{"field": "atomicNumber", "code": "immutable", "message": "元素符号/原子序数不可修改"}])
        merged = {**existing, **patch}
        try:
            e = ElementCardInput.model_validate(merged)
        except ValidationError as exc:
            fail(422, "validation_error", "知识卡数据不合法", pyd_errors(exc))
        if e.symbol != ref["symbol"]:
            fail(422, "validation_error", "不能修改元素符号或原子序数", [{"field": "symbol", "code": "immutable", "message": "元素符号/原子序数不可修改"}])
        res = persist_element(conn, e, actor="admin")
        conn.commit()
        new_row = conn.execute("SELECT * FROM element_cards WHERE key=?", (ref["symbol"],)).fetchone()
        return element_full(new_row)
    except HTTPException:
        conn.rollback()
        raise
    finally:
        conn.close()


@app.delete("/api/elements/{key}")
def admin_delete_element(key: str, request: Request, x_admin_token: Optional[str] = Header(default=None)):
    require_admin(request, x_admin_token)
    ref = get_by_any(key)
    if not ref:
        fail(404, "not_found", "元素不存在")
    conn = connect()
    try:
        row = conn.execute("SELECT * FROM element_cards WHERE key=?", (ref["symbol"],)).fetchone()
        if row is None:
            fail(404, "not_found", "知识卡不存在")
        now = now_iso()
        conn.execute("DELETE FROM element_cards WHERE key=?", (ref["symbol"],))
        write_event(conn, "element.deleted", {"type": "element.deleted", "key": ref["symbol"], "symbol": ref["symbol"], "action": "deleted", "version": row["version"], "at": now}, now)
        conn.commit()
        return {"deleted": True, "key": ref["symbol"]}
    finally:
        conn.close()


# ------------------------------------------------------------------ 管理：提示词


@app.get("/api/admin/prompt")
def admin_prompt(request: Request, type: str = "question", x_admin_token: Optional[str] = Header(default=None)):
    require_admin(request, x_admin_token)
    rate_limit(request, "prompt", 120)
    if type not in ("question", "element"):
        fail(400, "invalid_type", "type 只能是 question 或 element")
    base_url = (os.getenv("PUBLIC_BASE_URL") or str(request.base_url)).rstrip("/")
    prompt = prompts.build_question_prompt(base_url, auth.question_upload_token()) if type == "question" else prompts.build_element_prompt(base_url, auth.element_upload_token())
    return JSONResponse(
        {"type": type, "baseUrl": base_url, "prompt": prompt, "generatedAt": now_iso()},
        headers={"Cache-Control": "no-store"},
    )


# ------------------------------------------------------------------ 管理：状态概览


@app.get("/api/admin/state")
def admin_state(request: Request, x_admin_token: Optional[str] = Header(default=None)):
    require_admin(request, x_admin_token)
    conn = connect()
    try:
        q_total = int(conn.execute("SELECT COUNT(*) AS c FROM questions").fetchone()["c"])
        q_pub = int(conn.execute("SELECT COUNT(*) AS c FROM questions WHERE status='published'").fetchone()["c"])
        e_total = int(conn.execute("SELECT COUNT(*) AS c FROM element_cards").fetchone()["c"])
        e_pub = int(conn.execute("SELECT COUNT(*) AS c FROM element_cards WHERE status='published'").fetchone()["c"])
        prog_rows = conn.execute("SELECT player_id, data FROM progress").fetchall()
        players = len({r["player_id"] for r in prog_rows})
        solved = sum(1 for r in prog_rows if loads(r["data"]).get("status") == "solved")
        recent_rows = conn.execute("SELECT id, type, payload, created_at FROM events ORDER BY id DESC LIMIT 12").fetchall()
        recent = [
            {"id": r["id"], "type": r["type"], "payload": loads(r["payload"]), "createdAt": r["created_at"]}
            for r in recent_rows
        ]
        base_url = (os.getenv("PUBLIC_BASE_URL") or str(request.base_url)).rstrip("/")
        return JSONResponse(
            {
                "questions": {"total": q_total, "published": q_pub, "draft": q_total - q_pub},
                "elements": {"total": e_total, "published": e_pub, "draft": e_total - e_pub, "catalog": len(PERIODIC)},
                "players": players,
                "solved": solved,
                "recentEvents": recent,
                "baseUrl": base_url,
                "tokens": {
                    "admin": auth.admin_token(),
                    "questionUpload": auth.question_upload_token(),
                    "elementUpload": auth.element_upload_token(),
                },
                "sessionTtlHours": round(auth.SESSION_TTL / 3600, 1),
            },
            headers={"Cache-Control": "no-store"},
        )
    finally:
        conn.close()


# ------------------------------------------------------------------ 格式与实时


@app.get("/api/schema/question")
def schema_question():
    return QuestionInput.model_json_schema()


@app.get("/api/schema/element")
def schema_element():
    return ElementCardInput.model_json_schema()


def _max_event_id() -> int:
    conn = connect()
    try:
        row = conn.execute("SELECT COALESCE(MAX(id), 0) AS m FROM events").fetchone()
        return int(row["m"])
    finally:
        conn.close()


@app.get("/api/events")
async def event_stream(request: Request, last_event_id: Optional[str] = Header(default=None, alias="Last-Event-ID")):
    start = int(last_event_id) if last_event_id and str(last_event_id).isdigit() else _max_event_id()

    async def gen():
        last = start
        heartbeat = time.monotonic()
        yield "retry: 3000\n\n"
        while True:
            if await request.is_disconnected():
                break
            conn = connect()
            try:
                rows = conn.execute("SELECT id, type, payload, created_at FROM events WHERE id > ? ORDER BY id LIMIT 200", (last,)).fetchall()
            finally:
                conn.close()
            if rows:
                for r in rows:
                    yield f"id: {r['id']}\nevent: {r['type']}\ndata: {r['payload']}\n\n"
                    last = int(r["id"])
                heartbeat = time.monotonic()
            if time.monotonic() - heartbeat >= 15:
                yield ": ping\n\n"
                heartbeat = time.monotonic()
            await asyncio.sleep(0.5)

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )


@app.get("/api/updates")
def updates(since: str = "0"):
    conn = connect()
    try:
        if since.isdigit():
            rows = conn.execute("SELECT id, type, payload, created_at FROM events WHERE id > ? ORDER BY id LIMIT 200", (int(since),)).fetchall()
        else:
            rows = conn.execute("SELECT id, type, payload, created_at FROM events WHERE created_at > ? ORDER BY id LIMIT 200", (since,)).fetchall()
        return {
            "now": now_iso(),
            "events": [{"id": r["id"], "type": r["type"], "payload": loads(r["payload"]), "createdAt": r["created_at"]} for r in rows],
        }
    finally:
        conn.close()


# ------------------------------------------------------------------ 静态页面


def _page(name: str):
    path = WEB_DIR / name
    if not path.exists():
        return JSONResponse({"error": {"code": "not_found", "message": "页面不存在", "details": []}}, status_code=404)
    return FileResponse(str(path))


@app.get("/")
def page_index():
    return _page("index.html")


for _route, _file in {
    "/index.html": "index.html",
    "/play.html": "play.html",
    "/elements.html": "elements.html",
    "/element.html": "element.html",
    "/me.html": "me.html",
    "/admin.html": "admin.html",
}.items():
    app.add_api_route(_route, (lambda f=_file: lambda: _page(f))(), methods=["GET"])


for _alias, _file in {"elements": "elements.html", "me": "me.html", "admin": "admin.html", "play": "play.html"}.items():
    app.add_api_route(f"/{_alias}", (lambda f=_file: lambda: _page(f))(), methods=["GET"])


@app.get("/play/{qid}")
def page_play(qid: str):
    return _page("play.html")


@app.get("/elements/{key}")
def page_element(key: str):
    return _page("element.html")


@app.get("/admin/login")
def page_admin_login():
    return _page("admin.html")


app.mount("/assets", StaticFiles(directory=str(WEB_DIR / "assets"), check_dir=False), name="assets")
