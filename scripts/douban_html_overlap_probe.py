from __future__ import annotations

import re
import time
from urllib.request import Request, urlopen

USER_ID = "102913809"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
    "Accept-Language": "zh-CN,zh;q=0.9",
}


def fetch_page(shelf: str, start: int) -> str:
    url = f"https://movie.douban.com/people/{USER_ID}/{shelf}?start={start}&sort=time&rating=all&mode=list"
    request = Request(url, headers=HEADERS)
    with urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8", "replace")


def parse_ids(source: str) -> set[str]:
    result: set[str] = set()
    for block in re.findall(r"<li\\b[^>]*>.*?</li>", source, flags=re.I | re.S):
        result.update(re.findall(r"/subject/(\\d+)", block, flags=re.I))
    return result


def main() -> None:
    for shelf, total in (("wish", 750), ("collect", 256), ("do", 51)):
        ids: set[str] = set()
        page_count = 0
        for start in range(0, total, 20):
            source = fetch_page(shelf, start)
            page_ids = parse_ids(source)
            ids.update(page_ids)
            page_count += 1
            print(
                f"OVERLAP_PAGE shelf={shelf} start={start} "
                f"page_ids={len(page_ids)} union_so_far={len(ids)}",
                flush=True,
            )
            time.sleep(1.5)
        print(
            f"OVERLAP_SUMMARY shelf={shelf} reported={total} "
            f"pages={page_count} unique_subjects={len(ids)}",
            flush=True,
        )


if __name__ == "__main__":
    main()
