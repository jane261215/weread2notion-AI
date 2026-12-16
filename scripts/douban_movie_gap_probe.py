from __future__ import annotations

import json
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from weread2notion.douban_sync import API_URL, HEADERS, PAGE_DELAY, fetch_page

KIND = "movie"
GAP_OFFSET = 124
SUBJECT_ID = "35030325"
WINDOW_START = 118
WINDOW_COUNT = 14


def describe(item):
    subject = item.get("subject") or {}
    if not isinstance(subject, dict):
        subject = {}
    return (
        f"id={subject.get('id', '')!s} | title={subject.get('title', '')!s} "
        f"| url={subject.get('url') or subject.get('sharing_url') or ''!s} "
        f"| marked_at={item.get('create_time', '')!s} "
        f"| status={item.get('status', '')!s}"
    )


def report(label, data):
    items = data.get("interests", [])
    print(f"\\n{label}: total={data.get('total')} returned={len(items)}")
    for i, item in enumerate(items):
        print(f"  [{i}] {describe(item)}")
    matching = [
        item for item in items
        if str(((item.get("subject") or {}).get("id", ""))) == SUBJECT_ID
    ]
    if matching:
        print("  >>> MATCHING USER INTEREST:")
        for item in matching:
            print("  " + describe(item))


def probe_url(label, url):
    request = Request(url, headers=HEADERS)
    try:
        with urlopen(request, timeout=20) as response:
            raw = response.read().decode("utf-8", errors="replace")
            print(f"\\n{label}: HTTP {response.status}; bytes={len(raw)}")
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                print(raw[:800])
                return
            if isinstance(data, dict):
                report(label, data)
                if not data.get("interests"):
                    print("  response keys:", sorted(data.keys())[:30])
            else:
                print(str(data)[:800])
    except HTTPError as exc:
        print(f"\\n{label}: HTTP {exc.code}")
    except (URLError, TimeoutError) as exc:
        print(f"\\n{label}: {type(exc).__name__}: {exc}")


def main():
    print("READ-ONLY Douban subject recovery diagnostic; no Notion token or writes.")
    print(f"Known title: 僵尸校园 第一季; subject_id={SUBJECT_ID}; missing offset={GAP_OFFSET}")

    report(
        f"original window start={WINDOW_START} count={WINDOW_COUNT}",
        fetch_page(KIND, WINDOW_START, count=WINDOW_COUNT),
    )
    time.sleep(PAGE_DELAY)

    # Douban's interests endpoint can transiently omit rows from a response.
    # Re-fetch the same broad window several times and union by subject ID.
    recovered = {}
    for attempt in range(1, 5):
        time.sleep(PAGE_DELAY)
        data = fetch_page(KIND, WINDOW_START, count=40)
        items = data.get("interests", [])
        print(f"\\nrepeat broad window attempt={attempt}: returned={len(items)}")
        for item in items:
            subject = item.get("subject") or {}
            sid = str(subject.get("id", ""))
            if sid:
                recovered[sid] = item
        if SUBJECT_ID in recovered:
            print("  >>> CONFIRMED subject found in repeat window")
            print("  " + describe(recovered[SUBJECT_ID]))
    print(f"\\nrepeat-window union unique={len(recovered)}; target_found={SUBJECT_ID in recovered}")

    # Split the shelf by status; this can reveal an item hidden in the mixed feed.
    for status in ("mark", "doing", "done"):
        time.sleep(PAGE_DELAY)
        probe_url(
            f"user interest status={status} first page",
            API_URL + "?" + urlencode({"type": KIND, "status": status, "start": 0, "count": 100}),
        )

    variants = [
        ("user interest by subject_id", {"type": KIND, "start": GAP_OFFSET, "count": 1, "subject_id": SUBJECT_ID}),
        ("user interest by subject", {"type": KIND, "start": GAP_OFFSET, "count": 1, "subject": SUBJECT_ID}),
        ("user interest with larger window", {"type": KIND, "start": GAP_OFFSET - 10, "count": 40}),
    ]
    for label, params in variants:
        time.sleep(PAGE_DELAY)
        probe_url(label, API_URL + "?" + urlencode(params))

    for path in (
        f"https://m.douban.com/rexxar/api/v2/subject/{SUBJECT_ID}",
        f"https://m.douban.com/rexxar/api/v2/movie/{SUBJECT_ID}",
    ):
        time.sleep(PAGE_DELAY)
        probe_url("subject detail " + path.rsplit("/", 1)[-1], path)


if __name__ == "__main__":
    main()
