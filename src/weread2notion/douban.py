from __future__ import annotations

from datetime import datetime
from typing import Any


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, dict):
        for key in ("name", "title", "value", "url", "normal", "large"):
            candidate = value.get(key)
            if candidate:
                return _text(candidate)
        return ""
    if isinstance(value, (list, tuple)):
        return "、".join(part for item in value if (part := _text(item)))
    return ""


def _rating(value: Any) -> float | None:
    if isinstance(value, dict):
        value = value.get("value")
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if 0 <= number <= 10 else None


def _date(value: Any) -> str | None:
    if not value:
        return None
    raw = str(value).strip()
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return parsed.isoformat()
    except ValueError:
        return raw[:10] if len(raw) >= 10 else None


def normalize_interest(item: dict[str, Any], kind: str) -> dict[str, Any]:
    """Map one public Douban interest record to the existing Douban Notion schema.

    This function is deliberately side-effect free: it performs no network or
    Notion requests and never merges long reviews into the short-comment field.
    """
    if kind not in {"book", "movie"}:
        raise ValueError("kind must be 'book' or 'movie'")

    subject = item.get("subject") or {}
    if not isinstance(subject, dict):
        subject = {}

    subject_id = _text(subject.get("id"))
    if not subject_id:
        raise ValueError("Douban subject ID is missing")

    is_book = kind == "book"
    content_type = "书籍" if is_book else "电影"
    status_map = (
        {"mark": "想读", "doing": "在读", "done": "读过"}
        if is_book
        else {"mark": "想看", "doing": "在看", "done": "看过"}
    )
    status = status_map.get(_text(item.get("status")), "未分类")

    author_or_director = (
        _text(subject.get("author"))
        if is_book
        else _text(subject.get("directors"))
    )
    cover = _text(subject.get("cover_url")) or _text(subject.get("pic"))
    original_url = (
        _text(subject.get("url"))
        or _text(subject.get("sharing_url"))
        or _text(item.get("sharing_url"))
    )

    return {
        "名称": _text(subject.get("title")) or f"未命名{content_type}",
        "作者/导演/艺人": author_or_director,
        "内容类型": content_type,
        "原始链接": original_url or None,
        "发布时间": _date(item.get("create_time")),
        "封面图片URL": cover or None,
        "同步状态": "待同步",
        "状态": status,
        "短评": _text(item.get("comment")),
        "评分": _rating(item.get("rating")),
        "豆瓣ID": subject_id,
        "来源说明": "豆瓣公开标记记录；独立长评尚未合并或导入。",
    }
