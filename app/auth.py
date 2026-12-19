"""令牌与管理员会话。令牌从环境变量读取，管理会话保存在内存。"""
from __future__ import annotations

import os
import secrets
import time

SESSION_TTL = int(os.getenv("SESSION_TTL", str(8 * 3600)))
_sessions: dict[str, float] = {}
_generated: dict[str, str] = {}


def ensure_tokens() -> dict[str, str]:
    """读取三枚令牌；缺失时临时生成并打印到控制台，保证本地可直接运行。"""
    names = {
        "ADMIN_TOKEN": "管理员令牌",
        "QUESTION_UPLOAD_TOKEN": "题目上传令牌",
        "ELEMENT_UPLOAD_TOKEN": "知识卡上传令牌",
    }
    out: dict[str, str] = {}
    for env_name, label in names.items():
        value = os.getenv(env_name, "").strip()
        if not value:
            value = secrets.token_urlsafe(32)
            os.environ[env_name] = value
            _generated[env_name] = value
            print(f"[提示] 未配置 {env_name}，已临时生成（重启后会变化）：{value}   # {label}")
        out[env_name] = value
    return out


def admin_token() -> str:
    return os.getenv("ADMIN_TOKEN", "")


def question_upload_token() -> str:
    return os.getenv("QUESTION_UPLOAD_TOKEN", "")


def element_upload_token() -> str:
    return os.getenv("ELEMENT_UPLOAD_TOKEN", "")


def create_session() -> str:
    token = secrets.token_urlsafe(32)
    _sessions[token] = time.time() + SESSION_TTL
    _prune()
    return token


def valid_session(token: str | None) -> bool:
    if not token:
        return False
    exp = _sessions.get(token)
    if exp is None:
        return False
    if exp < time.time():
        _sessions.pop(token, None)
        return False
    return True


def revoke_session(token: str | None) -> None:
    if token:
        _sessions.pop(token, None)


def _prune() -> None:
    now = time.time()
    for k, exp in list(_sessions.items()):
        if exp < now:
            _sessions.pop(k, None)
