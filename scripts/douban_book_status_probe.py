from __future__ import annotations

import time

from weread2notion.douban_sync import fetch_all, fetch_page, normalize_interest


def describe_page(start: int, count: int) -> None:
    page = fetch_page("book", start, count=count, status="mark")
    rows = []
    for item in page["interests"]:
        subject = item.get("subject") or {}
        rows.append({
            "interest_id": str(item.get("id") or ""),
            "subject_id": str(subject.get("id") or ""),
            "title": str(subject.get("title") or ""),
            "status": str(item.get("status") or ""),
        })
    print(
        f"MARK_WINDOW start={start} count={count} total={page.get('total')} "
        f"raw={len(rows)} rows={rows}",
        flush=True,
    )


def main() -> None:
    # Read-only boundary probe: compare the short page with overlapping windows.
    for start, count in ((200, 20), (210, 20), (219, 20), (220, 20), (221, 20), (222, 20), (230, 20)):
        try:
            describe_page(start, count)
        except Exception as exc:
            print(f"MARK_WINDOW_FAILED start={start} count={count} error={exc}", flush=True)
            raise
        time.sleep(2.5)

    failures = []
    for status in ("mark", "doing", "done"):
        try:
            items = fetch_all("book", status=status)
            ids = sorted({normalize_interest(item, "book")["豆瓣ID"] for item in items})
            print(
                f"BOOK_STATUS_OK status={status} unique_subjects={len(ids)} "
                f"ids={','.join(ids)}",
                flush=True,
            )
        except Exception as exc:
            failures.append((status, str(exc)))
            print(f"BOOK_STATUS_FAILED status={status} error={exc}", flush=True)
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
