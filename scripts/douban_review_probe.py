"""Anonymous, read-only check of one public Douban long review.

Makes one request for the reviews index and at most one request for the first
review detail. Never sends cookies, credentials or app signatures, and never
prints or stores review text.
"""
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin
from urllib.request import Request, urlopen
import time

USER_ID = "102913809"
INDEX_URL = f"https://www.douban.com/people/{USER_ID}/reviews"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; DoubanPublicReadOnlyCheck/1.1)",
    "Accept": "text/html,application/xhtml+xml",
}


class Signals(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.title_parts = []
        self.text_chars = 0
        self.in_title = False
        self.login = False
        self.security = False
        self.classes = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        href = attrs.get("href", "")
        cls = attrs.get("class", "")
        if tag == "a" and "/review/" in href:
            self.links.append(href)
        if tag == "title":
            self.in_title = True
        if cls:
            self.classes.update(cls.split())
        marker = (href + " " + cls).lower()
        if "login" in marker or "passport" in marker:
            self.login = True
        if any(x in marker for x in ("captcha", "verify", "security")):
            self.security = True

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False

    def handle_data(self, data):
        value = data.strip()
        if not value:
            return
        self.text_chars += len(value)
        if self.in_title:
            self.title_parts.append(value)
        lowered = value.lower()
        if any(x in lowered for x in ("登录后查看", "请先登录", "登录豆瓣")):
            self.login = True
        if any(x in lowered for x in ("验证码", "安全验证", "captcha")):
            self.security = True


def get(url):
    req = Request(url, headers=HEADERS)
    with urlopen(req, timeout=20) as response:
        body = response.read(2_000_000).decode("utf-8", errors="replace")
        return response.status, response.geturl(), body


def main():
    try:
        status, final_url, body = get(INDEX_URL)
    except HTTPError as exc:
        print(f"INDEX_HTTP_STATUS={exc.code}")
        print("DECISION=stop_without_retry" if exc.code in (403, 429) else "DECISION=unavailable")
        return
    except (URLError, TimeoutError) as exc:
        print(f"INDEX_REQUEST_ERROR={type(exc).__name__}")
        return

    index = Signals()
    index.feed(body)
    print(f"INDEX_HTTP_STATUS={status}")
    print(f"INDEX_REVIEW_LINKS={len(index.links)}")
    print(f"INDEX_LOGIN_GATE={'yes' if index.login else 'no'}")
    print(f"INDEX_SECURITY_GATE={'yes' if index.security else 'no'}")
    print("INDEX_BODY=not_printed")

    if not index.links:
        print("DETAIL_CHECK=skipped_no_review_link")
        return
    time.sleep(3)
    review_url = urljoin(final_url, index.links[0])
    try:
        detail_status, detail_final, detail_body = get(review_url)
    except HTTPError as exc:
        print(f"DETAIL_HTTP_STATUS={exc.code}")
        print("DETAIL_DECISION=stop_without_retry" if exc.code in (403, 429) else "DETAIL_DECISION=unavailable")
        return
    except (URLError, TimeoutError) as exc:
        print(f"DETAIL_REQUEST_ERROR={type(exc).__name__}")
        return

    detail = Signals()
    detail.feed(detail_body)
    print(f"DETAIL_HTTP_STATUS={detail_status}")
    print(f"DETAIL_FINAL_URL_IS_REVIEW={'yes' if '/review/' in detail_final else 'no'}")
    print(f"DETAIL_TITLE={' '.join(detail.title_parts)[:120] or 'not_detected'}")
    print(f"DETAIL_TEXT_CHARACTERS={detail.text_chars}")
    print(f"DETAIL_LOGIN_GATE={'yes' if detail.login else 'no'}")
    print(f"DETAIL_SECURITY_GATE={'yes' if detail.security else 'no'}")
    print("DETAIL_BODY=not_printed")
    if detail_status in (403, 429) or detail.security:
        print("DETAIL_DECISION=stop_without_retry")
    elif detail.text_chars > 500 and not detail.login:
        print("DETAIL_DECISION=content_may_be_readable_needs_selector_validation")
    elif detail.login:
        print("DETAIL_DECISION=login_required_or_partial_content")
    else:
        print("DETAIL_DECISION=content_structure_unconfirmed")


if __name__ == "__main__":
    main()
