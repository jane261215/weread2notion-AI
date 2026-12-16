from __future__ import annotations

import time
from html.parser import HTMLParser
from urllib.request import Request, urlopen

HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
    "Accept-Language": "zh-CN,zh;q=0.9",
}


class ShelfParser(HTMLParser):
    """Parse each public shelf <li> structurally, including class='item last'."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.current = None
        self.capture = None
        self.in_title_link = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = set((attrs.get("class") or "").split())
        if tag == "li" and attrs.get("id", "").startswith("list") and "item" in classes:
            self._finish()
            self.current = {
                "id": attrs["id"][4:],
                "title": "",
                "date": "",
                "url": "",
                "title_parts": [],
                "date_parts": [],
            }
            self.capture = None
            self.in_title_link = False
        elif self.current is not None and tag == "div":
            if "title" in classes:
                self.capture = "title"
            elif "date" in classes:
                self.capture = "date"
        elif self.current is not None and tag == "a" and self.capture == "title":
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
        if self.current is not None:
            self.current["title"] = " ".join(" ".join(self.current.pop("title_parts")).split())
            self.current["date"] = " ".join(" ".join(self.current.pop("date_parts")).split())
            self.rows.append(self.current)
            self.current = None
            self.capture = None
            self.in_title_link = False

    def close(self):
        super().close()
        self._finish()


def fetch_shelf(shelf, start):
    url = (
        f"https://movie.douban.com/people/102913809/{shelf}"
        f"?start={start}&sort=time&rating=all&mode=list"
    )
    request = Request(url, headers=HEADERS)
    with urlopen(request, timeout=25) as response:
        body = response.read().decode("utf-8", "replace")
    parser = ShelfParser()
    parser.feed(body)
    parser.close()
    return parser.rows


def main():
    # The missing API slot is between the Feb 18 and Jan 30 entries. Fetch
    # adjacent public shelf pages with the observed 30-row page stride.
    for shelf, start in (("wish", 30), ("collect", 90), ("do", 0)):
        rows = fetch_shelf(shelf, start)
        print(f"SHELF={shelf} START={start} PARSED_ROWS={len(rows)}", flush=True)
        for row in rows:
            print(
                f"  id={row['id']} title={row['title']} date={row['date']} "
                f"url={row['url']}",
                flush=True,
            )
        time.sleep(2)


if __name__ == "__main__":
    main()
