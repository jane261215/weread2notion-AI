from __future__ import annotations

import time
from typing import Any

from weread2notion.douban_sync import PAGE_DELAY, fetch_page

KIND = "book"
GAP_OFFSET = 226
WINDOW_START = 220
WINDOW_COUNT = 15


def describe(item: dict[str, Any]) -> str:
    subject = item.get("subject") or {}
    if not isinstance(subject, dict):
        subject = {}
    subject_id = subject.get("id", "")
    title = subject.get("title", "")
    url = subject.get("url") or subject.get("sharing_url") or ""
    created = item.get("create_time", "")
    status = item.get("status", "")
    return (
        f"id={subject_id!s} | title={title!s} | url={url!s} "
        f"| marked_at={created!s} | status={status!s}"
    )


def main() -> None:
    print(
        "READ-ONLY Douban gap diagnostic. "
        "No Notion token, no Notion API calls, no writes."
    )
    print(
        f"Target: {KIND} list offset={GAP_OFFSET} "
        f"(1-based position {GAP_OFFSET + 1})"
    )

    window = fetch_page(KIND, WINDOW_START, count=WINDOW_COUNT)
    print(
        f"\nWindow request start={WINDOW_START} count={WINDOW_COUNT} "
        f"reported_total={window.get('total')} "
        f"returned={len(window.get('interests', []))}"
    )
    for index, item in enumerate(window.get("interests", []), start=1):
        print(f"window_result[{index}]: {describe(item)}")

    for offset in range(GAP_OFFSET - 2, GAP_OFFSET + 3):
        time.sleep(PAGE_DELAY)
        page = fetch_page(KIND, offset, count=1)
        items = page.get("interests", [])
        print(
            f"\nexact_offset={offset} position={offset + 1} "
            f"returned={len(items)}"
        )
        for item in items:
            print(describe(item))

    print(
        "\nInterpretation: if offset 226 is empty in every request, "
        "the anonymous endpoint does not expose a record at that position. "
        "The neighboring titles/IDs are provided for manual comparison; "
        "this does not prove the missing item is corrupt or deleted."
    )


if __name__ == "__main__":
    main()
