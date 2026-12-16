from __future__ import annotations

import os
import time
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from notion_client import Client

from .douban import normalize_interest

USER_ID = "102913809"
DOUBAN_DATA_SOURCE_ID = "4374b3b0-b4c3-81c3-9a63-000bdcc3f2fa"
API_URL = f"https://m.douban.com/rexxar/api/v2/user/{USER_ID}/interests"
PAGE_SIZE = 50
PAGE_DELAY = 2.5
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; DoubanPersonalArchive/1.0)",
    "Accept": "application/json",
    "Referer": "https://m.douban.com/mine/",
}


class DoubanSyncError(RuntimeError):
    pass


def fetch_page(kind: str, start: int, count: int = PAGE_SIZE) -> dict[str, Any]:
    query = urlencode({"type": kind, "start": start, "count": count})
    request = Request(f"{API_URL}?{query}", headers=HEADERS)
    try:
        with urlopen(request, timeout=20) as response:
            if response.status != 200:
                raise DoubanSyncError(f"Douban returned HTTP {response.status}")
            import json
            data = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        if exc.code in (403, 429):
            raise DoubanSyncError(
                f"Douban returned HTTP {exc.code}; stopped to avoid triggering restrictions"
            ) from exc
        raise DoubanSyncError(f"Douban request failed: HTTP {exc.code}") from exc
    except DoubanSyncError:
        raise
    except Exception as exc:
        raise DoubanSyncError(f"Douban request failed: {type(exc).__name__}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("interests"), list):
        raise DoubanSyncError("Douban response format changed; refusing partial import")
    return data


def fetch_all(kind: str, sleep=time.sleep) -> list[dict[str, Any]]:
    if kind not in {"book", "movie"}:
        raise ValueError("Only book and movie interests are in scope")
    first = fetch_page(kind, 0)
    total = first.get("total")
    if not isinstance(total, int) or isinstance(total, bool) or total < 0:
        raise DoubanSyncError("Douban did not provide a valid total count")

    # Douban may transiently omit one or more rows from an otherwise successful
    # page. Retry the same fixed offset and merge by subject ID before advancing.
    items: list[dict[str, Any]] = []
    for start in range(0, total, PAGE_SIZE):
        if start:
            sleep(PAGE_DELAY)
            page = fetch_page(kind, start)
        else:
            page = first
        expected = min(PAGE_SIZE, total - start)
        page_items = list(page["interests"])
        page_unique: dict[str, dict[str, Any]] = {}
        for item in page_items:
            record = normalize_interest(item, kind)
            page_unique[record["豆瓣ID"]] = item

        attempts = 1
        while len(page_unique) < expected and attempts < 3:
            sleep(PAGE_DELAY)
            retry_page = fetch_page(kind, start)
            for item in retry_page["interests"]:
                record = normalize_interest(item, kind)
                page_unique[record["豆瓣ID"]] = item
            attempts += 1

        if len(page_unique) < expected:
            raise DoubanSyncError(
                f"Douban page at offset {start} returned {len(page_unique)} unique "
                f"records after {attempts} attempts; expected {expected}; no records written"
            )
        items.extend(page_unique.values())

    # Deduplicate on stable Douban IDs, then verify the API total was actually covered.
    unique: dict[str, dict[str, Any]] = {}
    for item in items:
        normalized = normalize_interest(item, kind)
        unique[normalized["豆瓣ID"]] = item
    if len(unique) < total:
        raise DoubanSyncError(
            f"Douban pagination stopped early: received {len(unique)} unique records "
            f"for total {total}; no records written"
        )
    return list(unique.values())


def _rich_text(value: Any) -> list[dict[str, Any]]:
    text = str(value or "")
    return [
        {"type": "text", "text": {"content": text[i:i + 2000]}}
        for i in range(0, len(text), 2000)
    ] or []


def _plain(prop: dict[str, Any] | None) -> str:
    if not prop:
        return ""
    kind = prop.get("type")
    if kind == "title":
        parts = prop.get("title") or []
    elif kind == "rich_text":
        parts = prop.get("rich_text") or []
    else:
        return ""
    return "".join(part.get("plain_text", "") for part in parts)


class DoubanNotion:
    """Dedicated writer: only talks to the configured Douban data source."""

    def __init__(self, token: str, data_source_id: str, client=None):
        if not token:
            raise DoubanSyncError("Missing NOTION_TOKEN")
        if data_source_id != DOUBAN_DATA_SOURCE_ID:
            raise DoubanSyncError(
                "Refusing to write: configured data source is not the approved Douban database"
            )
        self.client = client or Client(auth=token, notion_version="2025-09-03")
        self.data_source_id = DOUBAN_DATA_SOURCE_ID

    def request(self, path: str, method: str = "GET", body=None):
        return self.client.request(path=path, method=method, body=body)

    def existing_index(self) -> dict[str, dict[str, Any]]:
        result: dict[str, dict[str, Any]] = {}
        cursor = None
        while True:
            body: dict[str, Any] = {"page_size": 100}
            if cursor:
                body["start_cursor"] = cursor
            page = self.request(
                f"data_sources/{self.data_source_id}/query", "POST", body
            )
            for row in page.get("results", []):
                props = row.get("properties") or {}
                key = _plain(props.get("豆瓣ID"))
                if key:
                    result[key] = row
            if not page.get("has_more"):
                return result
            cursor = page.get("next_cursor")
            if not cursor:
                raise DoubanSyncError("Notion pagination cursor missing; stopped")

    @staticmethod
    def properties(record: dict[str, Any], first_sync: str) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        props: dict[str, Any] = {
            "名称": {"title": _rich_text(record["名称"])},
            "作者/导演/艺人": {"rich_text": _rich_text(record["作者/导演/艺人"])},
            "内容类型": {"select": {"name": record["内容类型"]}},
            "同步状态": {"select": {"name": "部分内容"}},
            "状态": {"select": {"name": record["状态"]}},
            "豆瓣ID": {"rich_text": _rich_text(record["豆瓣ID"])},
            "来源说明": {"rich_text": _rich_text(
                "来自豆瓣公开书籍和电影标记接口；独立长评未能匿名读取，故标记为部分内容。"
            )},
            "最后同步时间": {"date": {"start": now}},
            "首次同步时间": {"date": {"start": first_sync}},
        }
        if record.get("原始链接"):
            props["原始链接"] = {"url": record["原始链接"]}
        if record.get("封面图片URL"):
            props["封面图片URL"] = {"url": record["封面图片URL"]}
        if record.get("发布时间"):
            props["发布时间"] = {"date": {"start": record["发布时间"]}}
        if record.get("短评"):
            props["短评"] = {"rich_text": _rich_text(record["短评"])}
        if record.get("评分") is not None:
            props["评分"] = {"number": record["评分"]}
        return props

    def sync(self, items: list[dict[str, Any]], kind: str) -> tuple[int, int]:
        existing = self.existing_index()
        created = updated = 0
        for item in items:
            record = normalize_interest(item, kind)
            key = record["豆瓣ID"]
            old = existing.get(key)
            first_sync = (
                ((old.get("properties") or {}).get("首次同步时间") or {})
                .get("date", {}).get("start")
            ) if old else None
            first_sync = first_sync or datetime.now(timezone.utc).isoformat()
            body = {"properties": self.properties(record, first_sync)}
            if old:
                self.request(f"pages/{old['id']}", "PATCH", body)
                updated += 1
            else:
                body["parent"] = {
                    "type": "data_source_id",
                    "data_source_id": self.data_source_id,
                }
                self.request("pages", "POST", body)
                created += 1
        return created, updated


def main() -> None:
    token = os.getenv("NOTION_TOKEN", "").strip()
    data_source_id = os.getenv("NOTION_DOUBAN_DATA_SOURCE_ID", "").strip()
    notion = DoubanNotion(token, data_source_id)
    totals = {}
    for kind in ("book", "movie"):
        items = fetch_all(kind)
        created, updated = notion.sync(items, kind)
        totals[kind] = {"fetched": len(items), "created": created, "updated": updated}
        time.sleep(PAGE_DELAY)
    print("Douban sync summary:", totals)


if __name__ == "__main__":
    main()
