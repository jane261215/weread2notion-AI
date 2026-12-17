from __future__ import annotations

import re
from html import unescape
from urllib.request import Request, urlopen

USER_ID = "102913809"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
    "Accept-Language": "zh-CN,zh;q=0.9",
}
PAGE_SIZE = 15
SHELVES = (
    ("movie", "wish", 750),
    ("movie", "collect", 256),
    ("movie", "do", 51),
    ("book", "wish", None),
    ("book", "collect", None),
    ("book", "do", None),
)


def fetch(url: str) -> tuple[str, int]:
    request = Request(url, headers=HEADERS)
    with urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8", "replace"), response.status


def main() -> None:
    for domain, shelf, expected in SHELVES:
        host = domain
        ids: list[str] = []
        reported_total = None
        start = 0
        while start == 0 or (reported_total is not None and start < reported_total):
            url = (
                f"https://{host}.douban.com/people/{USER_ID}/{shelf}"
                f"?start={start}&sort=time&rating=all&mode=list"
            )
            source, status = fetch(url)
            if status != 200:
                raise SystemExit(f"HTTP_FAILURE shelf={domain}:{shelf} start={start} status={status}")
            title = re.search(r"<title[^>]*>(.*?)</title>", source, re.I | re.S)
            title_text = " ".join(unescape(title.group(1)).split()) if title else ""
            count_match = re.search(r"\((\d+)\)", title_text)
            if count_match:
                page_total = int(count_match.group(1))
                if reported_total is None:
                    reported_total = page_total
                elif page_total != reported_total:
                    raise SystemExit(f"TOTAL_CHANGED shelf={domain}:{shelf} start={start}")
            if reported_total is None:
                raise SystemExit(f"NO_REPORTED_TOTAL shelf={domain}:{shelf} start={start} title={title_text!r}")
            hrefs = re.findall(r"""href=["']([^"']+)["']""", source, re.I)
            page_ids = []
            for href in hrefs:
                match = re.search(r"/subject/(\d+)/?", unescape(href))
                if match:
                    page_ids.append(match.group(1))
            page_ids = list(dict.fromkeys(page_ids))
            print(
                f"HTML_PAGE shelf={domain}:{shelf} start={start} "
                f"title={title_text[:100]!r} page_subjects={len(page_ids)}",
                flush=True,
            )
            ids.extend(page_ids)
            if not page_ids:
                raise SystemExit(f"EMPTY_PAGE shelf={domain}:{shelf} start={start}")
            start += PAGE_SIZE
        unique = set(ids)
        print(
            f"HTML_SHELF_SUMMARY shelf={domain}:{shelf} "
            f"reported_total={reported_total} page_rows={len(ids)} "
            f"unique_subjects={len(unique)} duplicate_subjects={len(ids)-len(unique)}",
            flush=True,
        )
        if expected is not None and len(unique) != expected:
            raise SystemExit(
                f"HTML_SHELF_INCOMPLETE shelf={domain}:{shelf} "
                f"expected={expected} got={len(unique)}"
            )


if __name__ == "__main__":
    main()
