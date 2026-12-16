from __future__ import annotations

import time
from typing import Any

from weread2notion.douban_sync import PAGE_DELAY, fetch_page

KIND = "movie"
GAP_OFFSET = 124
WINDOW_START = 118
WINDOW_COUNT = 14


def describe(item: dict[str, Any]) -> str:
    subject = item.get("subject") or {}
    if not isinstance(subject, dict):
        subject = {}
    return (
        f"id={subject.get('id', '')!s} | title={subject.get('title', '')!s} "
        f"| url={subject.get('url') or subject.get('sharing_url') or ''!s} "
        f"| marked_at={item.get('create_time', '')!s} "
        f"| status={item.get('status', '')!s}"
    )


def report(label: str, data: dict[str, Any]) -> None:
    items = data.get("interests", [])
    print(f"\\n{label}: total={data.get('total')} returned={len(items)}")
    for i, item in enumerate(items):
        print(f"  [{i}] {describe(item)}")


def main() -> None:
    print("READ-ONLY Douban movie gap diagnostic. No Notion token or writes.")
    print(f"Target offset={GAP_OFFSET} (1-based position {GAP_OFFSET + 1})")

    report(
        f"window start={WINDOW_START} count={WINDOW_COUNT}",
        fetch_page(KIND, WINDOW_START, count=WINDOW_COUNT),
    )
    for offset in range(GAP_OFFSET - 2, GAP_OFFSET + 3):
        time.sleep(PAGE_DELAY)
        report(
            f"exact start={offset} count=1",
            fetch_page(KIND, offset, count=1),
        )

    for start, count in ((GAP_OFFSET - 2, 5), (GAP_OFFSET, 2), (GAP_OFFSET - 5, 10)):
        time.sleep(PAGE_DELAY)
        report(
            f"alternate start={start} count={count}",
            fetch_page(KIND, start, count=count),
        )


if __name__ == "__main__":
    main()
