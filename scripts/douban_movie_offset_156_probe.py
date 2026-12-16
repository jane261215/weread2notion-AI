from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
import urllib.error

USER_ID = "102913809"
BASE_URL = f"https://m.douban.com/rexxar/api/v2/user/{USER_ID}/interests"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; DoubanReadOnlyGapProbe/1.0)",
    "Accept": "application/json",
    "Referer": "https://m.douban.com/mine/",
}


def probe(label: str, params: dict[str, str | int]) -> None:
    query = urllib.parse.urlencode(params)
    request = urllib.request.Request(f"{BASE_URL}?{query}", headers=HEADERS)
    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        print(f"PROBE {label} HTTP={exc.code}", flush=True)
        if exc.code in (403, 429):
            raise SystemExit("Stopped on Douban rate-limit/access response")
        return
    items = data.get("interests", []) if isinstance(data, dict) else []
    print(
        f"PROBE {label} total={data.get('total') if isinstance(data, dict) else None} "
        f"count={len(items) if isinstance(items, list) else 'invalid'}",
        flush=True,
    )
    if isinstance(items, list):
        for i, item in enumerate(items):
            if not isinstance(item, dict):
                continue
            subject = item.get("subject") or {}
            print(
                f"ROW {label} index={params.get('start', 0) + i} "
                f"id={item.get('id')} subject_id={subject.get('id')} "
                f"title={subject.get('title')} date={item.get('create_time')} "
                f"status={item.get('status')}",
                flush=True,
            )


def main() -> None:
    # All requests are read-only. Compare overlapping window sizes around the
    # confirmed empty slot without changing the production fail-closed policy.
    probes = [
        ("window20", {"type": "movie", "start": 150, "count": 20}),
        ("window50", {"type": "movie", "start": 140, "count": 50}),
        ("window10", {"type": "movie", "start": 151, "count": 10}),
        ("exact156", {"type": "movie", "start": 156, "count": 1}),
        ("from156", {"type": "movie", "start": 156, "count": 5}),
        ("mark", {"type": "movie", "status": "mark", "start": 145, "count": 20}),
        ("doing", {"type": "movie", "status": "doing", "start": 0, "count": 20}),
        ("done", {"type": "movie", "status": "done", "start": 145, "count": 20}),
    ]
    for index, (label, params) in enumerate(probes):
        probe(label, params)
        if index + 1 < len(probes):
            time.sleep(2.5)


if __name__ == "__main__":
    main()

# Execute this focused probe via the pull_request workflow trigger.
