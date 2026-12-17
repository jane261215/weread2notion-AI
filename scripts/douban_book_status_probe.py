from __future__ import annotations

from weread2notion.douban_sync import DoubanSyncError, fetch_all, normalize_interest

def main() -> None:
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
