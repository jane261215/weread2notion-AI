from __future__ import annotations

import json
import time
from collections import Counter
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from weread2notion.douban_sync import API_URL, HEADERS

PAGE = 50
DELAY = 1.5


def fetch(status: str, start: int):
    query = urlencode({"type": "movie", "status": status, "start": start, "count": PAGE})
    request = Request(f"{API_URL}?{query}", headers=HEADERS)
    with urlopen(request, timeout=30) as response:
        if response.status != 200:
            raise RuntimeError(f"HTTP {response.status}")
        data = json.loads(response.read().decode("utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("interests"), list):
        raise RuntimeError("unexpected response shape")
    return data


def main():
    print("READ-ONLY status pagination diagnostic; no Notion access or writes.", flush=True)
    feeds = {}
    for status in ("mark", "doing", "done"):
        first = fetch(status, 0)
        total = first.get("total")
        if not isinstance(total, int):
            raise RuntimeError(f"{status}: invalid total")
        by_id = {}
        page_stats = []
        for start in range(0, total, PAGE):
            # Repeat each page once and union by subject ID to recover transient omissions.
            for attempt in range(2):
                if start or attempt:
                    time.sleep(DELAY)
                data = first if start == 0 and attempt == 0 else fetch(status, start)
                items = data["interests"]
                ids = []
                for item in items:
                    subject = item.get("subject") or {}
                    sid = str(subject.get("id", ""))
                    if sid:
                        ids.append(sid)
                        by_id[sid] = item
                page_stats.append((start, attempt + 1, len(items), len(set(ids))))
            if start == 0:
                first = None
        feeds[status] = (total, by_id)
        counts = Counter(str((x.get("status") or "unknown")) for x in by_id.values())
        print(f"STATUS={status} reported_total={total} union_unique={len(by_id)} actual_statuses={dict(counts)}", flush=True)
        for sid, item in by_id.items():
            created = str(item.get("create_time", ""))
            if "2021-12" <= created[:7] <= "2022-04":
                subject = item.get("subject") or {}
                print(
                    f"  WINDOW id={sid} title={subject.get('title','')} "
                    f"marked_at={created} status={item.get('status')}",
                    flush=True,
                )
        print(f"  PAGE_STATS={page_stats}", flush=True)

    union = {}
    for _, records in feeds.values():
        union.update(records)
    overlaps = {}
    names = list(feeds)
    for i, left in enumerate(names):
        for right in names[i + 1:]:
            overlaps[f"{left}&{right}"] = len(set(feeds[left][1]) & set(feeds[right][1]))
    print(
        f"SUMMARY status_totals={{{', '.join(f'{k}: {v[0]}' for k,v in feeds.items())}}} "
        f"union_unique={len(union)} overlaps={overlaps}",
        flush=True,
    )


if __name__ == "__main__":
    main()
