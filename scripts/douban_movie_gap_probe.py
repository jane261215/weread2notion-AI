from __future__ import annotations

import time
import re
from html.parser import HTMLParser
from urllib.request import Request, urlopen

USER_ID = "102913809"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
    "Accept-Language": "zh-CN,zh;q=0.9",
}


class ShelfParser(HTMLParser):
    """Extract public shelf rows by subject ID, not brittle HTML snippets."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.current = None
        self.capture = None
        self.in_title_link = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        subject_node = attrs.get("id", "")
        if subject_node.startswith("list") and subject_node[4:].isdigit():
            self._finish()
            self.current = {
                "id": subject_node[4:],
                "title_parts": [],
                "date_parts": [],
                "url": "",
                "classes": attrs.get("class", ""),
            }
            self.capture = None
            self.in_title_link = False
            return
        if self.current is None:
            return
        classes = set((attrs.get("class") or "").split())
        if tag == "div" and "title" in classes:
            self.capture = "title"
        elif tag == "div" and "date" in classes:
            self.capture = "date"
        elif tag == "a" and self.capture == "title":
            self.in_title_link = True
            self.current["url"] = attrs.get("href", "")

    def handle_endtag(self, tag):
        if self.current is None:
            return
        if tag == "a":
            self.in_title_link = False
        elif tag == "div":
            self.capture = None
        elif tag == "li":
            self._finish()

    def handle_data(self, data):
        if self.current is None:
            return
        if self.capture == "title" and self.in_title_link:
            self.current["title_parts"].append(data)
        elif self.capture == "date":
            self.current["date_parts"].append(data)

    def _finish(self):
        if self.current is None:
            return
        title = " ".join(" ".join(self.current.pop("title_parts")).split())
        date = " ".join(" ".join(self.current.pop("date_parts")).split())
        self.current["title"] = title
        self.current["date"] = date
        self.rows.append(self.current)
        self.current = None
        self.capture = None
        self.in_title_link = False

    def close(self):
        super().close()
        self._finish()


def fetch_page(shelf, start):
    url = (
        f"https://movie.douban.com/people/{USER_ID}/{shelf}"
        f"?start={start}&sort=time&rating=all&mode=list"
    )
    request = Request(url, headers=HEADERS)
    with urlopen(request, timeout=30) as response:
        html = response.read().decode("utf-8", "replace")
    parser = ShelfParser()
    parser.feed(html)
    parser.close()
    return parser.rows


def debug_raw_page(shelf, start):
    url = (
        f"https://movie.douban.com/people/{USER_ID}/{shelf}"
        f"?start={start}&sort=time&rating=all&mode=list"
    )
    request = Request(url, headers=HEADERS)
    with urlopen(request, timeout=30) as response:
        html = response.read().decode("utf-8", "replace")
    starts = list(re.finditer(r'<li\\b[^>]*id=[\"\\']list\\d+[\"\\'][^>]*>', html, re.I))
    print(f"RAW_PAGE shelf={shelf} start={start} li_with_subject_ids={len(starts)}", flush=True)
    for i, match in enumerate(starts):
        end = starts[i + 1].start() if i + 1 < len(starts) else html.find("</ul>", match.start())
        snippet = html[match.start():end if end > match.start() else match.end()]
        plain = re.sub(r"<[^>]+>", " ", snippet)
        plain = " ".join(plain.split())
        if any(token in plain for token in ("2022-02", "2022-01", "僵尸校园", "Zombie")):
            print(f"RAW_MATCH {plain[:1800]}", flush=True)

def main():
    all_rows = {}
    for shelf, total in (("wish", 750), ("collect", 256), ("do", 51)):
        shelf_rows = {}
        for start in range(0, total, 30):
            rows = fetch_page(shelf, start)
            ids = [row["id"] for row in rows]
            duplicates = len(ids) - len(set(ids))
            print(
                f"PAGE shelf={shelf} start={start} rows={len(rows)} "
                f"unique={len(set(ids))} duplicates={duplicates} "
                f"expected_at_most={min(30, total-start)}",
                flush=True,
            )
            for row in rows:
                shelf_rows[row["id"]] = row
            time.sleep(1.5)
        all_rows[shelf] = shelf_rows
        print(
            f"SHELF_SUMMARY shelf={shelf} reported={total} "
            f"unique_subjects={len(shelf_rows)}",
            flush=True,
        )

    for shelf, rows in all_rows.items():
        for row in rows.values():
            if "2022-01-15" <= row["date"][:10] <= "2022-03-01":
                print(
                    f"TARGET shelf={shelf} id={row['id']} "
                    f"date={row['date']} title={row['title']} url={row['url']}",
                    flush=True,
                )

    debug_raw_page("collect", 90)
    combined = {}
    for rows in all_rows.values():
        combined.update(rows)
    print(
        f"COMBINED unique_subjects={len(combined)} "
        f"wish={len(all_rows['wish'])} collect={len(all_rows['collect'])} "
        f"do={len(all_rows['do'])}",
        flush=True,
    )


if __name__ == "__main__":
    main()
