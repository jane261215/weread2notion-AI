import argparse
import json
import time
import urllib.error
import urllib.parse
import urllib.request

USER_ID = "102913809"
BASE_URL = f"https://m.douban.com/rexxar/api/v2/user/{USER_ID}/interests"
KINDS = ("book", "movie")
PAGE_SIZE = 20
MAX_PAGES = 5  # bounded sample: first 100 records per category
DELAY_SECONDS = 3

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; DoubanReadOnlyPaginationCheck/1.0)",
    "Accept": "application/json",
    "Referer": "https://m.douban.com/mine/",
}


def fetch_page(kind, start):
    params = urllib.parse.urlencode({
        "type": kind,
        "start": start,
        "count": PAGE_SIZE,
    })
    request = urllib.request.Request(f"{BASE_URL}?{params}", headers=HEADERS)

    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            status = response.status
            body = response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        print(f"HTTP_STATUS={error.code}")
        return error.code, None
    except Exception as error:
        print("REQUEST_ERROR:", type(error).__name__)
        return None, None

    try:
        data = json.loads(body)
    except Exception:
        print("RESPONSE_ERROR=invalid_json")
        return status, None

    return status, data


def probe_kind(kind):
    print(f"\n===== {kind} =====")
    seen_ids = set()
    totals = []
    page_counts = []
    status_counts = {}
    comment_count = 0
    rating_count = 0
    private_count = 0
    duplicate_count = 0
    expected_total = None

    for page in range(MAX_PAGES):
        start = page * PAGE_SIZE
        status, data = fetch_page(kind, start)

        if status in (403, 429):
            print("DECISION=stop_without_retry")
            return False
        if status != 200 or not isinstance(data, dict):
            print("DECISION=sample_incomplete")
            return True

        items = data.get("interests", [])
        if not isinstance(items, list):
            print("DECISION=unexpected_response_shape")
            return True

        # Print only structural metadata from the first returned record.
        # Never print titles, comments, ratings, URLs, IDs, or other values.
        if page == 0 and items and isinstance(items[0], dict):
            first = items[0]
            print("RECORD_TOP_LEVEL_KEYS:", sorted(first.keys()))
            nested_shapes = {}
            for key, value in first.items():
                if isinstance(value, dict):
                    nested_shapes[key] = {"type": "object", "keys": sorted(value.keys())}
                elif isinstance(value, list):
                    child_keys = sorted({
                        child_key
                        for child in value[:3]
                        if isinstance(child, dict)
                        for child_key in child.keys()
                    })
                    nested_shapes[key] = {"type": "array", "sample_child_keys": child_keys}
                else:
                    nested_shapes[key] = {"type": type(value).__name__}
            print("RECORD_FIELD_SHAPES:", json.dumps(nested_shapes, ensure_ascii=False, sort_keys=True))

        total = data.get("total")
        totals.append(total)
        if expected_total is None:
            expected_total = total
        elif total != expected_total:
            print("WARNING=total_changed_during_pagination")

        page_counts.append(len(items))
        for item in items:
            if not isinstance(item, dict):
                continue
            item_id = str(item.get("id", ""))
            if item_id:
                if item_id in seen_ids:
                    duplicate_count += 1
                seen_ids.add(item_id)
            state = str(item.get("status", "未提供"))
            status_counts[state] = status_counts.get(state, 0) + 1
            comment_count += int(bool(item.get("comment")))
            rating_count += int(bool(item.get("rating")))
            private_count += int(bool(item.get("is_private", False)))

        if not items or (total is not None and start + len(items) >= total):
            break
        if page < MAX_PAGES - 1:
            time.sleep(DELAY_SECONDS)

    checked = sum(page_counts)
    print("API_TOTAL:", expected_total)
    print("PAGE_OFFSETS:", [i * PAGE_SIZE for i in range(len(page_counts))])
    print("PAGE_COUNTS:", page_counts)
    print("CHECKED_RECORDS:", checked)
    print("UNIQUE_IDS:", len(seen_ids))
    print("DUPLICATE_IDS:", duplicate_count)
    print("STATUS_DISTRIBUTION:", status_counts)
    print("WITH_SHORT_COMMENT:", comment_count)
    print("WITH_RATING:", rating_count)
    print("PRIVATE_FLAGS:", private_count)
    print("SAMPLE_LIMIT_REACHED:", "yes" if checked < (expected_total or 0) else "no")
    print("DECISION=bounded_pagination_sample_complete")
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--kind", choices=KINDS, required=True)
    args = parser.parse_args()
    print(f"START_CATEGORY={args.kind}", flush=True)
    try:
        keep_going = probe_kind(args.kind)
        print(f"CATEGORY_COMPLETED={args.kind}", flush=True)
        if not keep_going:
            raise SystemExit(2)
    except Exception as error:
        print(f"CATEGORY_ERROR={args.kind}:{type(error).__name__}", flush=True)
        raise
