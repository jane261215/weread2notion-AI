from __future__ import annotations

import html
import re
import time
from urllib.request import Request, urlopen

USER_ID = "102913809"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
    "Accept-Language": "zh-CN,zh;q=0.9",
}


def fetch_shelf_page(shelf: str, start: int, sort: str) -> str:
    url = (
        f"https://movie.douban.com/people/{USER_ID}/{shelf}"
        f"?start={start}&sort={sort}&rating=all&mode=list"
    )
    request = Request(url, headers=HEADERS)
    with urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8", "replace")


def parse_shelf_rows(source: str) -> tuple[set[str], set[str], list[str]]:
    list_ids: set[str] = set()
    row_link_ids: set[str] = set()
    rows_without_list_id: list[str] = []
    for block in re.findall(r"<li\\b[^>]*>.*?</li>", source, flags=re.I | re.S):
        list_match = re.search(r"""\\bid=["']list(\\d+)["']""", block, flags=re.I)
        links = set(re.findall(r"/subject/(\\d+)", block, flags=re.I))
        if list_match:
            list_ids.add(list_match.group(1))
        if links:
            row_link_ids.update(links)
            if not list_match:
                plain = html.unescape(re.sub(r"<[^>]+>", " ", block))
                rows_without_list_id.append(" ".join(plain.split())[:400])
    return list_ids, row_link_ids, rows_without_list_id


def main() -> None:
    for sort in ("rating", "title"):
        for shelf, total in (("wish", 750), ("collect", 256), ("do", 51)):
            ids: set[str] = set()
            list_ids: set[str] = set()
            print(f"\\nSORT_PROBE sort={sort} shelf={shelf}", flush=True)
            for start in range(0, total, 30):
                source = fetch_shelf_page(shelf, start, sort)
                page_list_ids, page_links, missing_list_id = parse_shelf_rows(source)
                ids.update(page_links)
                list_ids.update(page_list_ids)
                print(
                    f"SORT_PAGE sort={sort} shelf={shelf} start={start} "
                    f"list_ids={len(page_list_ids)} links={len(page_links)} "
                    f"rows_without_list_id={len(missing_list_id)} union={len(ids)}",
                    flush=True,
                )
                for row in missing_list_id:
                    print(f"SORT_ROW_WITHOUT_LIST_ID sort={sort} shelf={shelf} {row}", flush=True)
                time.sleep(1.5)
            print(
                f"SORT_SUMMARY sort={sort} shelf={shelf} reported={total} "
                f"list_ids={len(list_ids)} subject_links={len(ids)}",
                flush=True,
            )


if __name__ == "__main__":
    main()
