from __future__ import annotations

import time

from weread2notion.douban_sync import fetch_page


CASES = [
    (None, 140, 20, "default"),
    (None, 340, 20, "default"),
    (None, 420, 20, "default"),
    (None, 500, 20, "default"),
    (None, 560, 20, "default"),
    (None, 640, 20, "default"),
    ("mark", 40, 20, "mark"),
    ("mark", 200, 20, "mark"),
    ("mark", 260, 20, "mark"),
    ("mark", 320, 20, "mark"),
    ("mark", 380, 20, "mark"),
    ("mark", 420, 20, "mark"),
    ("done", 80, 20, "done"),
    ("done", 160, 20, "done"),
    ("doing", 40, 11, "doing"),
]


def subject_ids(page: dict) -> set[str]:
    return {
        str((item.get("subject") or {}).get("id"))
        for item in page.get("interests", [])
        if isinstance(item, dict) and (item.get("subject") or {}).get("id") is not None
    }


def main() -> None:
    for status, offset, expected, label in CASES:
        kwargs = {} if status is None else {"status": status}
        base = fetch_page("movie", offset, count=expected, **kwargs)
        time.sleep(1.0)
        plus = fetch_page("movie", offset, count=expected + 1, **kwargs)
        time.sleep(1.0)
        next_page = None
        if offset + expected < int(base.get("total") or 0):
            next_page = fetch_page(
                "movie", offset + expected, count=expected, **kwargs
            )
        base_ids = subject_ids(base)
        plus_ids = subject_ids(plus)
        next_ids = subject_ids(next_page) if next_page else set()
        added = plus_ids - base_ids
        not_next = added - next_ids
        print(
            f"COUNT_PLUS_ONE label={label} status={status or 'default'} "
            f"offset={offset} expected={expected} "
            f"base_count={len(base_ids)} plus_count={len(plus_ids)} "
            f"added={sorted(added)} added_not_in_next_page={sorted(not_next)} "
            f"next_page_count={len(next_ids)} total={base.get('total')}",
            flush=True,
        )
        time.sleep(1.0)


if __name__ == "__main__":
    main()
