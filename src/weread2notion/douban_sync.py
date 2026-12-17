from __future__ import annotations

import os
import time
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
import socket
import ssl

from notion_client import Client

from .douban import normalize_interest

USER_ID = "102913809"
DOUBAN_DATA_SOURCE_ID = "4374b3b0-b4c3-81c3-9a63-000bdcc3f2fa"
API_URL = f"https://m.douban.com/rexxar/api/v2/user/{USER_ID}/interests"
# Douban's anonymous endpoint has repeatedly returned short pages at count=50.
# Smaller pages were verified during the initial probe and reduce silent omissions.
PAGE_SIZE = 20
PAGE_DELAY = 2.5
REQUEST_TIMEOUT = 30
REQUEST_RETRIES = 4  # total attempts, including the first request
REQUEST_RETRY_BASE_DELAY = 3.0
# One historical book slot was checked directly by the user and confirmed absent.
# No movie gap has been confirmed by the user, so movie positions must never be
# skipped. Keep the exception narrow and fail closed for every movie short page.
KNOWN_UNAVAILABLE_BASELINE = {
    "book": {"total": 474, "offsets": (226,)},
}

# The anonymous interests endpoint omits this screenshot-verified movie row.
# Keep the user-confirmed record as a supplemental source, keyed by Douban ID;
# if the endpoint later starts returning it, the ID merge prevents duplicates.
VERIFIED_SUPPLEMENTAL_OFFSETS = {
    "movie": {"total": 1006, "offsets": (124,)},
}


VERIFIED_SUPPLEMENTAL_INTERESTS = {
    "movie": (
        {
            "status": "done",
            "create_time": "2022-02-12",
            "comment": "3.5星",
            "rating": {"value": 6},
            "subject": {
                "id": "35030325",
                "title": "僵尸校园 第一季",
                "directors": ["李宰圭"],
                "url": "https://movie.douban.com/subject/35030325/",
            },
        },
    ),
}


def merge_verified_supplements(
    kind: str, total: int, unique: dict[str, dict[str, Any]]
) -> None:
    """Add user-verified source rows missing from the anonymous feed, by ID."""
    if total < 1006:
        return
    for item in VERIFIED_SUPPLEMENTAL_INTERESTS.get(kind, ()):
        record = normalize_interest(item, kind)
        key = record["豆瓣ID"]
        if key not in unique:
            unique[key] = item
            print(
                f"Douban {kind}: restored user-verified supplemental record "
                f"{key} ({record['名称']}) from the user's shelf evidence"
            )
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; DoubanPersonalArchive/1.0)",
    "Accept": "application/json",
    "Referer": "https://m.douban.com/mine/",
}


class DoubanSyncError(RuntimeError):
    pass


def _interest_record_id(item: dict[str, Any], kind: str) -> str:
    """Return the source interest-row ID, distinct from its subject ID.

    Douban pagination counts interest rows. Subject IDs are only the Notion
    upsert key and may legitimately repeat across distinct interest rows.
    Older fixtures without an interest ID fall back to subject ID.
    """
    value = item.get("id")
    if value is not None and str(value).strip():
        return str(value).strip()
    return normalize_interest(item, kind)["豆瓣ID"]


def fetch_page(
    kind: str,
    start: int,
    count: int = PAGE_SIZE,
    sleep=time.sleep,
    status: str | None = None,
) -> dict[str, Any]:
    params = {"type": kind, "start": start, "count": count}
    if status is not None:
        if status not in {"mark", "doing", "done"}:
            raise ValueError("status must be mark, doing, done, or None")
        params["status"] = status
    query = urlencode(params)
    request = Request(f"{API_URL}?{query}", headers=HEADERS)

    for attempt in range(REQUEST_RETRIES):
        try:
            with urlopen(request, timeout=REQUEST_TIMEOUT) as response:
                if response.status != 200:
                    raise DoubanSyncError(f"Douban returned HTTP {response.status}")
                import json
                data = json.loads(response.read().decode("utf-8"))
            break
        except HTTPError as exc:
            if exc.code in (403, 429):
                raise DoubanSyncError(
                    f"Douban returned HTTP {exc.code}; stopped to avoid triggering restrictions"
                ) from exc
            if exc.code not in (408, 425, 500, 502, 503, 504) or attempt + 1 >= REQUEST_RETRIES:
                raise DoubanSyncError(f"Douban request failed: HTTP {exc.code}") from exc
            delay = REQUEST_RETRY_BASE_DELAY * (2 ** attempt)
            print(
                f"Douban transient HTTP {exc.code}; "
                f"retrying request {attempt + 2}/{REQUEST_RETRIES} in {delay:g}s"
            )
            sleep(delay)
        except (URLError, TimeoutError, socket.timeout, ssl.SSLError, ConnectionError) as exc:
            if attempt + 1 >= REQUEST_RETRIES:
                raise DoubanSyncError(
                    f"Douban request failed after {REQUEST_RETRIES} attempts: "
                    f"{type(exc).__name__}"
                ) from exc
            delay = REQUEST_RETRY_BASE_DELAY * (2 ** attempt)
            print(
                f"Douban transient network error ({type(exc).__name__}); "
                f"retrying request {attempt + 2}/{REQUEST_RETRIES} in {delay:g}s"
            )
            sleep(delay)
        except DoubanSyncError:
            raise
        except Exception as exc:
            raise DoubanSyncError(f"Douban request failed: {type(exc).__name__}") from exc
    else:
        raise DoubanSyncError("Douban request exhausted retries")

    if not isinstance(data, dict) or not isinstance(data.get("interests"), list):
        raise DoubanSyncError("Douban response format changed; refusing partial import")
    return data


def fetch_all(
    kind: str,
    sleep=time.sleep,
    known_unavailable_offsets: set[int] | frozenset[int] | None = None,
    status: str | None = None,
) -> list[dict[str, Any]]:
    if kind not in {"book", "movie"}:
        raise ValueError("Only book and movie interests are in scope")
    if status not in {None, "mark", "doing", "done"}:
        raise ValueError("status must be mark, doing, done, or None")

    def request_page(start: int, count: int = PAGE_SIZE) -> dict[str, Any]:
        if status is None:
            return fetch_page(kind, start, count=count)
        return fetch_page(kind, start, count=count, status=status)

    first = request_page(0)
    total = first.get("total")
    if not isinstance(total, int) or isinstance(total, bool) or total < 0:
        raise DoubanSyncError("Douban did not provide a valid total count")

    # One historical book slot is confirmed unavailable by the user. Keep
    # the exception narrow: only that known position is excluded from the
    # expected count; every other short page still fails closed.
    if known_unavailable_offsets is None:
        baseline = KNOWN_UNAVAILABLE_BASELINE.get(kind) if status is None else None
        if baseline:
            if total < baseline["total"]:
                raise DoubanSyncError(
                    f"Douban {kind} total decreased below the known-gap baseline "
                    f"({total} < {baseline['total']}); re-run the read-only gap "
                    "diagnostic before syncing; no records written"
                )
            shift = total - baseline["total"]
            unavailable = {offset + shift for offset in baseline["offsets"]}
        else:
            unavailable = set()
    else:
        unavailable = set(known_unavailable_offsets)

    if any(
        not isinstance(offset, int) or isinstance(offset, bool)
        or offset < 0 or offset >= total
        for offset in unavailable
    ):
        raise DoubanSyncError("Known unavailable offsets are outside the current list")
    if unavailable:
        print(
            f"Douban {kind}: excluding {len(unavailable)} user-confirmed "
            f"uncatalogued position(s): {sorted(unavailable)}"
        )

    supplemental_baseline = VERIFIED_SUPPLEMENTAL_OFFSETS.get(kind) if status is None else None
    if supplemental_baseline and total >= supplemental_baseline["total"]:
        supplemental_shift = total - supplemental_baseline["total"]
        supplemental_offsets = {
            offset + supplemental_shift
            for offset in supplemental_baseline["offsets"]
        }
    else:
        # Small synthetic/test feeds and a genuinely reduced live shelf do not
        # inherit the historical offset assumption.
        supplemental_offsets = set()
    if unavailable & supplemental_offsets:
        raise DoubanSyncError("A position cannot be both unavailable and supplemented")

    def expected_records(start: int, span: int) -> int:
        missing_from_api = unavailable | supplemental_offsets
        return span - sum(
            start <= offset < start + span for offset in missing_from_api
        )

    # Scan non-overlapping windows to halve normal request volume. If a page
    # stays short, split it into smaller bounded chunks. Never fall back to
    # one request per item: that can turn a bad page into a workflow timeout.
    # Validate pagination with source interest-row IDs; deduplicate Notion
    # entries separately with subject IDs.
    unique: dict[str, dict[str, Any]] = {}
    seen_interest_ids: set[str] = set()
    source_subject_ids: set[str] = set()
    stride = PAGE_SIZE

    def collect(page: dict[str, Any], offset: int, expected: int, label: str) -> int:
        page_total = page.get("total")
        if isinstance(page_total, int) and page_total != total:
            raise DoubanSyncError(
                f"Douban total changed during pagination ({total} to {page_total}); "
                "no records written"
            )
        page_items = page["interests"]
        page_interest_ids = []
        page_subject_ids = set()
        for item in page_items:
            record = normalize_interest(item, kind)
            interest_id = _interest_record_id(item, kind)
            page_interest_ids.append(interest_id)
            seen_interest_ids.add(interest_id)
            subject_id = record["豆瓣ID"]
            page_subject_ids.add(subject_id)
            source_subject_ids.add(subject_id)
            unique[subject_id] = item
        distinct_interest_ids = len(set(page_interest_ids))
        duplicates = len(page_items) - distinct_interest_ids
        print(
            f"Douban {kind} {label} offset={offset}: "
            f"raw={len(page_items)} unique_interest_ids={distinct_interest_ids} "
            f"unique_subject_ids={len(page_subject_ids)} "
            f"duplicate_interest_rows={duplicates} expected_rows={expected}"
        )
        return distinct_interest_ids

    for window_start in range(0, total, stride):
        span = min(PAGE_SIZE, total - window_start)
        expected = expected_records(window_start, span)
        page = first if window_start == 0 else None
        complete = False
        for attempt in range(3):
            if page is None or attempt > 0:
                if window_start != 0 or attempt > 0:
                    sleep(PAGE_DELAY)
                page = request_page(window_start, count=PAGE_SIZE)
            distinct = collect(page, window_start, expected, "page")
            if len(page["interests"]) >= expected and distinct >= expected:
                complete = True
                break
            print(
                f"Douban {kind} page offset {window_start} short; "
                f"retry {attempt + 1}/3"
            )
            page = None

        if not complete:
            # Split the failing window into non-overlapping half-size requests.
            # A smaller count can avoid endpoint boundary/short-page anomalies.
            chunk_size = max(1, PAGE_SIZE // 2)
            print(
                f"Douban {kind} page offset {window_start}: "
                f"falling back to chunks of {chunk_size}"
            )
            window_end = window_start + span
            for chunk_start in range(window_start, window_end, chunk_size):
                chunk_span = min(chunk_size, window_end - chunk_start)
                chunk_expected = expected_records(chunk_start, chunk_span)
                if chunk_expected == 0:
                    print(
                        f"Douban {kind} fallback offset {chunk_start}: "
                        "entire chunk is a confirmed unavailable position"
                    )
                    continue
                chunk_complete = False
                for attempt in range(3):
                    if attempt:
                        sleep(PAGE_DELAY)
                    chunk = request_page(chunk_start, count=chunk_span)
                    distinct = collect(
                        chunk, chunk_start, chunk_expected, "fallback"
                    )
                    if (
                        len(chunk["interests"]) >= chunk_expected
                        and distinct >= chunk_expected
                    ):
                        chunk_complete = True
                        break
                    print(
                        f"Douban {kind} fallback offset {chunk_start} short; "
                        f"retry {attempt + 1}/3"
                    )
                if not chunk_complete:
                    # A count=1 request is unreliable, and shortening the
                    # overlapping window at the chunk boundary can reproduce
                    # the same one-row omission. Keep every probe at the normal
                    # batch size (clamped only by the overall feed end), merge
                    # by stable ID, and let the final feed-wide unique-count
                    # check detect any missing row or out-of-window substitution.
                    recovered: dict[str, dict[str, Any]] = {}
                    for item in chunk.get("interests", []):
                        record = normalize_interest(item, kind)
                        recovered[_interest_record_id(item, kind)] = item
                    recovery_end = chunk_start + chunk_span
                    for probe_offset in range(chunk_start + 1, recovery_end):
                        probe_count = min(chunk_size, total - probe_offset)
                        if probe_count < 2:
                            continue
                        sleep(PAGE_DELAY)
                        probe = request_page(probe_offset, count=probe_count)
                        collect(
                            probe, probe_offset,
                            expected_records(probe_offset, probe_count),
                            "overlap-probe",
                        )
                        for item in probe.get("interests", []):
                            record = normalize_interest(item, kind)
                            recovered[_interest_record_id(item, kind)] = item
                        # Continue probing the entire chunk: reaching the
                        # local count can still include a spillover ID from the
                        # next chunk. The final feed-wide unique count is the
                        # authority, so collect every overlapping window first.
                    if len(recovered) < chunk_expected:
                        raise DoubanSyncError(
                            f"Douban {kind} overlapping recovery at offset "
                            f"{chunk_start} found {len(recovered)} unique records; "
                            f"expected at least {chunk_expected}; no records written"
                        )
                    print(
                        f"Douban {kind} fallback offset={chunk_start}: "
                        f"overlapping batches recovered {len(recovered)} unique IDs "
                        f"for {chunk_expected} expected positions; feed-wide "
                        "unique-count validation remains authoritative"
                    )
                    chunk_complete = True

    # Restore the one row independently verified by the user screenshot.
    # This is a keyed supplement, not an ignored gap; unknown gaps still fail closed.
    if (
        status is None
        and supplemental_baseline
        and total >= supplemental_baseline["total"]
    ):
        merge_verified_supplements(kind, total, unique)
        # The screenshot-verified supplemental movie row represents one source
        # interest row when the anonymous endpoint omits it. Count it only when
        # its subject was not already present in the fetched source rows.
        for item in VERIFIED_SUPPLEMENTAL_INTERESTS.get(kind, ()):
            subject_id = normalize_interest(item, kind)["豆瓣ID"]
            if subject_id not in source_subject_ids:
                seen_interest_ids.add(f"verified-supplement:{subject_id}")

    expected_total = total - len(unavailable)
    if len(seen_interest_ids) < expected_total:
        raise DoubanSyncError(
            f"Douban pagination incomplete: received {len(seen_interest_ids)} "
            f"unique source interest rows and {len(unique)} unique subjects "
            f"for {expected_total} expected accessible interest rows "
            f"(reported total {total}, confirmed unavailable positions "
            f"{len(unavailable)}); no records written"
        )
    if len(seen_interest_ids) > expected_total:
        raise DoubanSyncError(
            f"Douban returned {len(seen_interest_ids)} unique source interest rows "
            f"for {expected_total} expected accessible rows; refusing ambiguous import"
        )
    print(
        f"Douban {kind} integrity verified: "
        f"source_interest_rows={len(seen_interest_ids)} "
        f"unique_subjects={len(unique)}"
    )
    return list(unique.values())


def merge_movie_feeds(
    mark_items: list[dict[str, Any]],
    done_items: list[dict[str, Any]],
    doing_items: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Merge the three complete movie status feeds by subject ID.

    The unfiltered movie feed can omit rows even when its total includes them.
    Fetching mark/done/doing independently avoids that unstable combined feed.
    If a subject appears in both mark and done, keep the newer interest record;
    the current doing feed always wins because it represents the active shelf.
    """
    merged: dict[str, dict[str, Any]] = {}
    for items in (mark_items, done_items):
        for item in items:
            subject_id = normalize_interest(item, "movie")["豆瓣ID"]
            previous = merged.get(subject_id)
            current_time = str(item.get("create_time") or "")
            previous_time = str((previous or {}).get("create_time") or "")
            if previous is None or current_time >= previous_time:
                merged[subject_id] = item
    for item in doing_items:
        subject_id = normalize_interest(item, "movie")["豆瓣ID"]
        merged[subject_id] = item
    return list(merged.values())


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
    # Fetch and validate every source list before writing any records. The
    # unfiltered movie feed is known to omit rows, so fetch each shelf separately.
    books = fetch_all("book")
    mark_movies = fetch_all("movie", status="mark")
    done_movies = fetch_all("movie", status="done")
    doing_movies = fetch_all("movie", status="doing")
    movie_index = {
        normalize_interest(item, "movie")["豆瓣ID"]: item
        for item in merge_movie_feeds(mark_movies, done_movies, doing_movies)
    }
    # Restore the one movie independently verified by the user's shelf evidence
    # if none of the three status feeds exposes it. Keyed merge prevents duplicates.
    merge_verified_supplements(
        "movie", VERIFIED_SUPPLEMENTAL_OFFSETS["movie"]["total"], movie_index
    )
    fetched = {
        "book": books,
        "movie": list(movie_index.values()),
    }
    print(
        "Douban movie status feeds validated:",
        f"mark={len(mark_movies)} done={len(done_movies)} "
        f"doing={len(doing_movies)} unique_merged={len(fetched['movie'])}",
    )
    totals = {}
    for kind in ("book", "movie"):
        created, updated = notion.sync(fetched[kind], kind)
        totals[kind] = {
            "fetched": len(fetched[kind]),
            "created": created,
            "updated": updated,
        }
        time.sleep(PAGE_DELAY)
    print("Douban sync summary:", totals)


if __name__ == "__main__":
    main()
