from __future__ import annotations

import html
import re
import time
from urllib.request import Request, urlopen

from weread2notion.douban_sync import fetch_page

USER_ID = "102913809"
HTML_HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
    "Accept-Language": "zh-CN,zh;q=0.9",
}


def fetch_shelf_page(shelf: str, start: int) -> str:
    url = (
        f"https://movie.douban.com/people/{USER_ID}/{shelf}"
        f"?start={start}&sort=time&rating=all&mode=list"
    )
    request = Request(url, headers=HTML_HEADERS)
    with urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8", "replace")


def parse_shelf_rows(source: str) -> tuple[set[str], set[str], list[str]]:
    list_ids: set[str] = set()
    row_link_ids: set[str] = set()
    rows_without_list_id: list[str] = []
    for block in re.findall(r"<li\\b[^>]*>.*?</li>", source, flags=re.I | re.S):
        list_match = re.search(r"""\\bid=["']list(\\d+)["']""", block, flags=re.I)
        links = set(re.findall(r"/subject/(\\d+)(?:/|\\?|[""'])", block, flags=re.I))
        if list_match:
            list_ids.add(list_match.group(1))
        if links:
            row_link_ids.update(links)
            if not list_match:
                plain = html.unescape(re.sub(r"<[^>]+>", " ", block))
                rows_without_list_id.append(" ".join(plain.split())[:600])
    return list_ids, row_link_ids, rows_without_list_id


def main() -> None:
    all_api: dict[str, set[str]] = {}
    all_html: dict[str, set[str]] = {}
    for status, shelf, expected_total in (
        ("mark", "wish", 750),
        ("done", "collect", 256),
        ("doing", "do", 51),
    ):
        print(f"\\n=== READ-ONLY comparison status={status} shelf={shelf} ===", flush=True)
        api_ids: set[str] = set()
        first = fetch_page("movie", 0, count=20, status=status)
        total = first.get("total")
        if total != expected_total:
            print(f"TOTAL_CHANGED status={status} expected={expected_total} actual={total}", flush=True)
        for start in range(0, int(total or 0), 20):
            page = first if start == 0 else fetch_page("movie", start, count=20, status=status)
            items = page.get("interests", [])
            ids = {
                str((item.get("subject") or {}).get("id"))
                for item in items
                if isinstance(item, dict) and (item.get("subject") or {}).get("id") is not None
            }
            api_ids.update(ids)
            expected = min(20, int(total or 0) - start)
            if len(ids) < expected:
                print(f"API_SHORT status={status} offset={start} returned={len(ids)} expected={expected}", flush=True)
            time.sleep(1.0)
        print(f"API_SUMMARY status={status} reported={total} unique_subjects={len(api_ids)}", flush=True)

        html_ids: set[str] = set()
        html_list_ids: set[str] = set()
        for start in range(0, int(total or 0), 30):
            source = fetch_shelf_page(shelf, start)
            list_ids, row_link_ids, rows_without_id = parse_shelf_rows(source)
            html_list_ids.update(list_ids)
            html_ids.update(row_link_ids)
            expected = min(30, int(total or 0) - start)
            print(
                f"HTML_PAGE shelf={shelf} start={start} "
                f"list_ids={len(list_ids)} subject_links_in_rows={len(row_link_ids)} "
                f"expected_at_most={expected} rows_without_list_id={len(rows_without_id)}",
                flush=True,
            )
            for row in rows_without_id:
                print(f"HTML_ROW_WITHOUT_LIST_ID shelf={shelf} start={start} {row}", flush=True)
            time.sleep(1.5)
        all_api[status] = api_ids
        all_html[status] = html_ids
        print(
            f"HTML_SUMMARY shelf={shelf} reported={total} "
            f"list_ids={len(html_list_ids)} row_subject_links={len(html_ids)}",
            flush=True,
        )
        print(
            f"COMPARE status={status} api_only={len(api_ids - html_ids)} "
            f"html_only={len(html_ids - api_ids)} intersection={len(api_ids & html_ids)}",
            flush=True,
        )
        for subject_id in sorted(html_ids - api_ids):
            print(f"HTML_ONLY_SUBJECT status={status} id={subject_id}", flush=True)

    api_union = set().union(*all_api.values())
    html_union = set().union(*all_html.values())
    print(
        f"ALL_SUMMARY api_union={len(api_union)} html_union={len(html_union)} "
        f"html_only_union={len(html_union - api_union)}",
        flush=True,
    )


if __name__ == "__main__":
    main()
