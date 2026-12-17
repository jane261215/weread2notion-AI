from __future__ import annotations

# Regression coverage includes the user-confirmed missing movie shelf row.

from datetime import datetime, timezone

import pytest

from urllib.error import HTTPError, URLError

from weread2notion.douban_sync import (
    DoubanNotion,
    DoubanSyncError,
    _plain,
    _rich_text,
    fetch_all,
)


def test_fetch_all_pages_and_deduplicates(monkeypatch):
    calls = []
    def fake_page(kind, start, count=20):
        calls.append(start)
        ids = range(start, min(start + count, 51))
        return {"total": 51, "interests": [
            {"status":"done","subject":{"id":str(i),"title":f"Book {i}"}}
            for i in ids
        ]}
    monkeypatch.setattr("weread2notion.douban_sync.fetch_page", fake_page)
    rows = fetch_all("book", sleep=lambda _: None, known_unavailable_offsets=set())
    assert calls == [0, 20, 40]
    assert len(rows) == 51


def test_fetch_all_counts_distinct_interest_rows_not_subjects(monkeypatch):
    def fake_page(kind, start, count=20):
        assert kind == "movie"
        return {
            "total": 2,
            "interests": [
                {"id": "interest-1", "status": "done",
                 "subject": {"id": "same-subject", "title": "Same film"}},
                {"id": "interest-2", "status": "done",
                 "subject": {"id": "same-subject", "title": "Same film"}},
            ],
        }

    monkeypatch.setattr("weread2notion.douban_sync.fetch_page", fake_page)
    rows = fetch_all("movie", sleep=lambda _: None, known_unavailable_offsets=set())
    assert len(rows) == 1
    assert rows[0]["subject"]["id"] == "same-subject"


def test_fetch_all_rejects_repeated_interest_row_ids(monkeypatch):
    def fake_page(kind, start, count=20):
        return {
            "total": 2,
            "interests": [
                {"id": "same-interest", "status": "done",
                 "subject": {"id": "subject-1", "title": "Film 1"}},
                {"id": "same-interest", "status": "done",
                 "subject": {"id": "subject-2", "title": "Film 2"}},
            ],
        }

    monkeypatch.setattr("weread2notion.douban_sync.fetch_page", fake_page)
    with pytest.raises(DoubanSyncError, match="overlapping recovery|pagination incomplete"):
        fetch_all("movie", sleep=lambda _: None, known_unavailable_offsets=set())


def test_fetch_all_retries_short_page_at_same_offset(monkeypatch):
    calls = []
    def fake_page(kind, start, count=20):
        calls.append(start)
        ids = list(range(start, min(start + count, 50)))
        if start == 0 and calls.count(0) == 1:
            ids.remove(19)
        return {"total": 50, "interests": [
            {"status":"done","subject":{"id":str(i),"title":f"Book {i}"}}
            for i in ids
        ]}
    monkeypatch.setattr("weread2notion.douban_sync.fetch_page", fake_page)
    rows = fetch_all("book", sleep=lambda _: None, known_unavailable_offsets=set())
    assert calls[:2] == [0, 0]
    assert len(rows) == 50



def test_fetch_all_recovers_short_page_with_smaller_chunks(monkeypatch):
    calls = []
    def fake_page(kind, start, count=20):
        calls.append((start, count))
        if count == 20:
            ids = [i for i in range(start, min(start + count, 20)) if i != 9]
        else:
            ids = range(start, min(start + count, 20))
        return {"total": 20, "interests": [
            {"status":"done","subject":{"id":str(i),"title":f"Book {i}"}}
            for i in ids
        ]}
    monkeypatch.setattr("weread2notion.douban_sync.fetch_page", fake_page)
    rows = fetch_all("book", sleep=lambda _: None, known_unavailable_offsets=set())
    assert len(rows) == 20
    assert (0, 10) in calls and (10, 10) in calls


def test_fetch_all_fails_closed_without_single_item_probes(monkeypatch):
    calls = []
    def short_page(kind, start, count=20):
        calls.append((start, count))
        return {"total": 20, "interests": [
            {"status":"done","subject":{"id":"only-one","title":"Only one"}}
        ]}
    monkeypatch.setattr("weread2notion.douban_sync.fetch_page", short_page)
    with pytest.raises(DoubanSyncError, match="overlapping recovery"):
        fetch_all("movie", sleep=lambda _: None, known_unavailable_offsets=set())
    assert all(count != 1 for _, count in calls)


def test_fetch_all_reports_exact_unknown_gap_after_short_chunk(monkeypatch):
    calls = []

    def fake_page(kind, start, count=20):
        calls.append((start, count))
        end = min(start + count, 20)
        ids = [i for i in range(start, end) if i != 7]
        if count == 1:
            ids = [] if start == 7 else [start]
        return {
            "total": 20,
            "interests": [
                {"status":"done","subject":{"id":str(i),"title":f"Movie {i}"}}
                for i in ids
            ],
        }

    monkeypatch.setattr("weread2notion.douban_sync.fetch_page", fake_page)
    with pytest.raises(DoubanSyncError, match="pagination incomplete"):
        fetch_all("movie", sleep=lambda _: None, known_unavailable_offsets=set())
    assert all(count != 1 for _, count in calls)


def test_fetch_all_recovers_short_chunk_with_overlapping_batches(monkeypatch):
    calls = []

    def fake_page(kind, start, count=20):
        calls.append((start, count))
        end = min(start + count, 40)
        ids = list(range(start, end))
        # The first 20-row page is short by one record, forcing chunk fallback.
        # The first chunk's initial request and an early overlap still omit 7;
        # a later overlap can recover it.
        if start == 0 and count in (10, 20) and 7 in ids:
            ids.remove(7)
        if start == 1 and count == 10 and 7 in ids:
            ids.remove(7)
        return {
            "total": 40,
            "interests": [
                {"status": "done", "subject": {"id": str(i), "title": f"Movie {i}"}}
                for i in ids
            ],
        }

    monkeypatch.setattr("weread2notion.douban_sync.fetch_page", fake_page)
    rows = fetch_all("movie", sleep=lambda _: None, known_unavailable_offsets=set())
    assert len(rows) == 40
    assert (2, 10) in calls
    # The second half of the original 20-row window must still be fetched
    # after overlap recovery in the first half.
    assert (10, 10) in calls
    assert all(count != 1 for _, count in calls)


def test_fetch_all_fills_only_the_screenshot_verified_movie_gap(monkeypatch):
    def fake_page(kind, start, count=20):
        assert kind == "movie"
        return {
            "total": 1006,
            "interests": [
                {
                    "status": "done",
                    "create_time": "2020-01-01",
                    "subject": {"id": str(100000 + position), "title": f"Movie {position}"},
                }
                for position in range(start, min(start + count, 1006))
                if position != 124
            ],
        }

    monkeypatch.setattr("weread2notion.douban_sync.fetch_page", fake_page)
    rows = fetch_all("movie", sleep=lambda _: None)
    ids = {row["subject"]["id"] for row in rows}
    assert len(rows) == 1006
    assert "35030325" in ids


def test_verified_supplement_restores_screenshot_confirmed_movie():
    from weread2notion.douban_sync import merge_verified_supplements

    rows = {}
    merge_verified_supplements("movie", 1006, rows)
    assert "35030325" in rows
    normalized = __import__(
        "weread2notion.douban", fromlist=["normalize_interest"]
    ).normalize_interest(rows["35030325"], "movie")
    assert normalized["名称"] == "僵尸校园 第一季"
    assert normalized["状态"] == "看过"
    assert normalized["发布时间"].startswith("2022-02-12")
    assert normalized["短评"] == "3.5星"
    assert normalized["评分"] == 6


def test_verified_supplement_does_not_duplicate_existing_api_row():
    from weread2notion.douban_sync import merge_verified_supplements

    existing = {"35030325": {"subject": {"id": "35030325", "title": "API版本"}}}
    merge_verified_supplements("movie", 1006, existing)
    assert len(existing) == 1
    assert existing["35030325"]["subject"]["title"] == "API版本"


def test_verified_supplement_not_applied_to_small_or_book_feeds():
    from weread2notion.douban_sync import merge_verified_supplements

    rows = {}
    merge_verified_supplements("movie", 1005, rows)
    merge_verified_supplements("book", 1200, rows)
    assert rows == {}


def test_fetch_all_status_specific_feed_uses_status_filter(monkeypatch):
    calls = []
    def fake_page(kind, start, count=20, status=None):
        calls.append((kind, start, count, status))
        ids = range(start, min(start + count, 3))
        return {
            "total": 3,
            "interests": [
                {"status":"doing","subject":{"id":str(i),"title":f"Watching {i}"}}
                for i in ids
            ],
        }
    monkeypatch.setattr("weread2notion.douban_sync.fetch_page", fake_page)
    rows = fetch_all(
        "movie", sleep=lambda _: None, known_unavailable_offsets=set(),
        status="doing",
    )
    assert len(rows) == 3
    assert calls and all(call[3] == "doing" for call in calls)


def test_merge_movie_feeds_deduplicates_and_prefers_doing_status():
    from weread2notion.douban_sync import merge_movie_feeds

    mark = [
        {"status":"mark","create_time":"2024-01-01","subject":{"id":"1","title":"A"}},
        {"status":"mark","create_time":"2024-01-02","subject":{"id":"2","title":"B"}},
    ]
    done = [
        {"status":"done","create_time":"2024-01-03","subject":{"id":"1","title":"A"}},
    ]
    doing = [
        {"status":"doing","create_time":"2024-01-04","subject":{"id":"1","title":"A"}},
        {"status":"doing","create_time":"2024-01-04","subject":{"id":"3","title":"C"}},
    ]
    merged = merge_movie_feeds(mark, done, doing)
    by_id = {item["subject"]["id"]: item for item in merged}
    assert set(by_id) == {"1", "2", "3"}
    assert by_id["1"]["status"] == "doing"
    assert by_id["2"]["status"] == "mark"


def test_merge_movie_feeds_prefers_newer_mark_or_done_record():
    from weread2notion.douban_sync import merge_movie_feeds

    mark = [
        {"status":"mark","create_time":"2024-03-01","subject":{"id":"1","title":"A"}},
    ]
    done = [
        {"status":"done","create_time":"2024-02-01","subject":{"id":"1","title":"A"}},
        {"status":"done","create_time":"2024-04-01","subject":{"id":"2","title":"B"}},
    ]
    merged = merge_movie_feeds(mark, done, [])
    by_id = {item["subject"]["id"]: item for item in merged}
    assert by_id["1"]["status"] == "mark"
    assert by_id["2"]["status"] == "done"

def test_fetch_all_only_books_and_movies():
    with pytest.raises(ValueError):
        fetch_all("music")


def test_rich_text_chunks_long_values():
    chunks = _rich_text("x" * 2001)
    assert [len(c["text"]["content"]) for c in chunks] == [2000, 1]


def test_plain_extracts_title_and_rich_text():
    assert _plain({"type":"rich_text","rich_text":[{"plain_text":"abc"}]}) == "abc"
    assert _plain({"type":"title","title":[{"plain_text":"title"}]}) == "title"


def test_properties_map_only_schema_fields_and_partial_status():
    record = {
        "名称":"书名", "作者/导演/艺人":"作者", "内容类型":"书籍",
        "豆瓣ID":"123", "状态":"读过", "原始链接":"https://douban.com/subject/123",
        "封面图片URL":"https://img.example/a.jpg", "发布时间":"2024-01-02",
        "短评":"短评", "评分":8.0,
    }
    props = DoubanNotion.properties(record, "2024-01-01T00:00:00+00:00")
    assert props["名称"]["title"][0]["text"]["content"] == "书名"
    assert props["同步状态"]["select"]["name"] == "部分内容"
    assert props["短评"]["rich_text"][0]["text"]["content"] == "短评"
    assert props["评分"]["number"] == 8.0
    assert "原文内容" not in props


class FakeClient:
    def __init__(self, existing=None):
        self.existing = existing or []
        self.calls = []
    def request(self, path, method="GET", body=None):
        self.calls.append((path, method, body))
        if path.endswith("/query"):
            return {"results": self.existing, "has_more": False}
        if path == "pages":
            return {"id":"new"}
        return {"id":"old"}


def test_sync_creates_new_page_with_explicit_data_source_parent():
    client = FakeClient()
    writer = DoubanNotion("token", "4374b3b0-b4c3-81c3-9a63-000bdcc3f2fa", client=client)
    item = {"status":"done","subject":{"id":"123","title":"书名"}}
    created, updated = writer.sync([item], "book")
    assert (created, updated) == (1, 0)
    path, method, body = client.calls[-1]
    assert (path, method) == ("pages", "POST")
    assert body["parent"] == {"type":"data_source_id","data_source_id":"4374b3b0-b4c3-81c3-9a63-000bdcc3f2fa"}


def test_sync_updates_existing_page_and_preserves_first_sync():
    old = {
        "id":"page-1",
        "properties":{
            "豆瓣ID":{"type":"rich_text","rich_text":[{"plain_text":"123"}]},
            "首次同步时间":{"date":{"start":"2024-01-01T00:00:00+00:00"}},
        },
    }
    client = FakeClient([old])
    writer = DoubanNotion("token", "4374b3b0-b4c3-81c3-9a63-000bdcc3f2fa", client=client)
    item = {"status":"done","subject":{"id":"123","title":"书名"}}
    created, updated = writer.sync([item], "book")
    assert (created, updated) == (0, 1)
    path, method, body = client.calls[-1]
    assert (path, method) == ("pages/page-1", "PATCH")
    assert body["properties"]["首次同步时间"]["date"]["start"] == "2024-01-01T00:00:00+00:00"


def test_writer_rejects_any_non_douban_data_source():
    with pytest.raises(DoubanSyncError, match="not the approved Douban database"):
        DoubanNotion("token", "wechat-reading-database", client=FakeClient())



def _book_interest(subject_id: int) -> dict:
    return {
        "status": "mark",
        "create_time": "2019-03-21 12:00:00",
        "comment": "",
        "rating": None,
        "subject": {
            "id": str(subject_id),
            "title": f"测试书籍{subject_id}",
            "author": ["作者"],
            "url": f"https://book.douban.com/subject/{subject_id}/",
        },
    }


def test_fetch_all_excludes_only_user_confirmed_unavailable_offset(monkeypatch):
    def fake_page(kind, start, count=20):
        assert kind == "book"
        return {
            "total": 3,
            "interests": [
                _book_interest(position + 1)
                for position in range(start, min(start + count, 3))
                if position != 1
            ],
        }

    monkeypatch.setattr("weread2notion.douban_sync.fetch_page", fake_page)
    rows = fetch_all(
        "book", sleep=lambda _: None, known_unavailable_offsets={1}
    )
    assert {row["subject"]["id"] for row in rows} == {"1", "3"}


def test_fetch_all_still_rejects_an_unconfirmed_missing_offset(monkeypatch):
    def fake_page(kind, start, count=20):
        return {
            "total": 3,
            "interests": [
                _book_interest(position + 1)
                for position in range(start, min(start + count, 3))
                if position != 1
            ],
        }

    monkeypatch.setattr("weread2notion.douban_sync.fetch_page", fake_page)
    with pytest.raises(DoubanSyncError, match="no records written"):
        fetch_all("book", sleep=lambda _: None, known_unavailable_offsets=set())


def test_known_missing_book_slot_shifts_when_new_records_are_added(monkeypatch):
    monkeypatch.setattr(
        "weread2notion.douban_sync.KNOWN_UNAVAILABLE_BASELINE",
        {"book": {"total": 3, "offsets": (1,)}},
    )

    def fake_page(kind, start, count=20):
        assert kind == "book"
        return {
            "total": 4,
            "interests": [
                _book_interest(position + 1)
                for position in range(start, min(start + count, 4))
                if position != 2
            ],
        }

    monkeypatch.setattr("weread2notion.douban_sync.fetch_page", fake_page)
    rows = fetch_all("book", sleep=lambda _: None)
    assert {row["subject"]["id"] for row in rows} == {"1", "2", "4"}


def test_fetch_page_retries_transient_ssl_timeout(monkeypatch):
    import json
    import weread2notion.douban_sync as sync

    calls = []
    delays = []

    class Response:
        status = 200
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def read(self):
            return json.dumps({"total": 1, "interests": []}).encode()

    def flaky_urlopen(request, timeout):
        calls.append(timeout)
        if len(calls) == 1:
            raise URLError(TimeoutError("SSL handshake timed out"))
        return Response()

    monkeypatch.setattr(sync, "urlopen", flaky_urlopen)
    result = sync.fetch_page("book", 0, sleep=delays.append)
    assert result == {"total": 1, "interests": []}
    assert len(calls) == 2
    assert delays == [sync.REQUEST_RETRY_BASE_DELAY]


@pytest.mark.parametrize("status", [403, 429])
def test_fetch_page_does_not_retry_restriction_responses(monkeypatch, status):
    import weread2notion.douban_sync as sync

    calls = []
    def forbidden(request, timeout):
        calls.append(1)
        raise HTTPError(request.full_url, status, "restricted", {}, None)

    monkeypatch.setattr(sync, "urlopen", forbidden)
    with pytest.raises(DoubanSyncError, match=f"HTTP {status}"):
        sync.fetch_page("book", 0, sleep=lambda _: None)
    assert len(calls) == 1


def test_fetch_page_retries_transient_server_error(monkeypatch):
    import json
    import weread2notion.douban_sync as sync

    calls = []
    delays = []

    class Response:
        status = 200
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def read(self):
            return json.dumps({"total": 0, "interests": []}).encode()

    def flaky_urlopen(request, timeout):
        calls.append(1)
        if len(calls) == 1:
            raise HTTPError(request.full_url, 503, "unavailable", {}, None)
        return Response()

    monkeypatch.setattr(sync, "urlopen", flaky_urlopen)
    assert sync.fetch_page("movie", 0, sleep=delays.append)["total"] == 0
    assert len(calls) == 2
    assert delays == [sync.REQUEST_RETRY_BASE_DELAY]
