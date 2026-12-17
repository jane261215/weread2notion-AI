from __future__ import annotations

from weread2notion.douban import normalize_interest
from weread2notion.douban_sync import DoubanSyncError, fetch_all


def main() -> None:
    feeds: dict[str, list[dict]] = {}
    failures: list[str] = []
    for status in ("mark", "done", "doing"):
        print(f"\n=== READ-ONLY movie status feed: {status} ===", flush=True)
        try:
            items = fetch_all("movie", status=status)
        except DoubanSyncError as exc:
            message = str(exc)
            print(f"STATUS_FEED_FAILED status={status} error={message}", flush=True)
            if "HTTP 403" in message or "HTTP 429" in message:
                raise SystemExit("Stopped immediately on Douban access/rate-limit response")
            failures.append(f"{status}: {message}")
            continue
        ids = {normalize_interest(item, "movie")["豆瓣ID"] for item in items}
        feeds[status] = items
        print(
            f"STATUS_FEED_OK status={status} records={len(items)} unique_ids={len(ids)}",
            flush=True,
        )

    mark_ids = {
        normalize_interest(item, "movie")["豆瓣ID"]
        for item in feeds.get("mark", [])
    }
    done_ids = {
        normalize_interest(item, "movie")["豆瓣ID"]
        for item in feeds.get("done", [])
    }
    doing_ids = {
        normalize_interest(item, "movie")["豆瓣ID"]
        for item in feeds.get("doing", [])
    }
    print(
        "STATUS_FEED_SUMMARY "
        f"mark={len(mark_ids)} done={len(done_ids)} "
        f"mark_done_union={len(mark_ids | done_ids)} "
        f"mark_done_overlap={len(mark_ids & done_ids)} "
        f"doing={len(doing_ids)} all_union={len(mark_ids | done_ids | doing_ids)}",
        flush=True,
    )
    if failures:
        raise SystemExit("Status-feed diagnostic incomplete: " + " | ".join(failures))
    if len(mark_ids | done_ids) != 1006:
        raise SystemExit(
            "Status-specific mark/done feeds did not independently recover "
            "the reported 1006 default movie records; production sync remains blocked"
        )


if __name__ == "__main__":
    main()
