"""Anonymous, read-only check of one public Douban long review.

Makes one request for the reviews index and at most one request for a
same-domain review detail. Never sends cookies, credentials or app signatures.
Never prints or stores review text or full review URLs.
"""
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen
import re
import time

USER_ID = "102913809"
INDEX_URL = f"https://www.douban.com/people/{USER_ID}/reviews"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; DoubanPublicReadOnlyCheck/1.2)",
    "Accept": "text/html,application/xhtml+xml",
}
REVIEW_PATH = re.compile(r"^/review/\d+/?$")


class Signals(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.text_chars = 0
        self.in_title = False
        self.title_parts = []
        self.login = False
        self.security = False
        self.review_container = False
        self.in_review_container = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        href = attrs.get("href", "")
        cls = attrs.get("class", "")
        if tag == "a" and href:
            parsed = urlparse(href)
            if parsed.netloc in ("douban.com", "www.douban.com", "m.douban.com") and REVIEW_PATH.match(parsed.path):
                self.links.append(href)
        if tag == "title":
            self.in_title = True
        marker = (href + " " + cls).lower()
        if "login" in marker or "passport" in marker:
            self.login = True
        if any(x in marker for x in ("captcha", "verify", "security")):
            self.security = True
        if any(x in cls.lower() for x in ("review-content", "review-content clearfix", "main-bd")):
            self.review_container = True
            self.in_review_container += 1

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


def safe_location(url):
    parsed = urlparse(url)
    return parsed.netloc or "unknown", parsed.path or "/"


def main():
    try:
        status, index_final, body = get(INDEX_URL)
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
    print(f"INDEX_REVIEW_DETAIL_LINKS={len(index.links)}")
    print(f"INDEX_LOGIN_GATE={'yes' if index.login else 'no'}")
    print(f"INDEX_SECURITY_GATE={'yes' if index.security else 'no'}")
    print("INDEX_BODY=not_printed")

    if not index.links:
        print("DETAIL_CHECK=skipped_no_valid_review_link")
        return

    review_url = urljoin(index_final, index.links[0])
    link_host, link_path = safe_location(review_url)
    if link_host not in ("douban.com", "www.douban.com", "m.douban.com") or not REVIEW_PATH.match(link_path):
        print("DETAIL_CHECK=skipped_invalid_review_link")
        return

    time.sleep(3)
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
    final_host, final_path = safe_location(detail_final)
    final_is_review = final_host in ("douban.com", "www.douban.com", "m.douban.com") and bool(REVIEW_PATH.match(final_path))
    print(f"DETAIL_HTTP_STATUS={detail_status}")
    print(f"DETAIL_LINK_HOST={link_host}")
    print(f"DETAIL_LINK_PATH_IS_REVIEW={'yes' if REVIEW_PATH.match(link_path) else 'no'}")
    print(f"DETAIL_FINAL_HOST={final_host}")
    print(f"DETAIL_FINAL_PATH={final_path[:120]}")
    print(f"DETAIL_FINAL_URL_IS_REVIEW={'yes' if final_is_review else 'no'}")
    print(f"DETAIL_TITLE={' '.join(detail.title_parts)[:80] or 'not_detected'}")
    print(f"DETAIL_TEXT_CHARACTERS={detail.text_chars}")
    print(f"DETAIL_REVIEW_CONTAINER={'yes' if detail.review_container else 'no'}")
    print(f"DETAIL_LOGIN_GATE={'yes' if detail.login else 'no'}")
    print(f"DETAIL_SECURITY_GATE={'yes' if detail.security else 'no'}")
    print("DETAIL_BODY=not_printed")

    if detail_status in (403, 429) or detail.security:
        decision = "stop_without_retry"
    elif not final_is_review:
        decision = "redirected_away_not_a_review"
    elif detail.login:
        decision = "login_required_or_partial_content"
    elif detail.review_container and detail.text_chars > 500:
        decision = "review_container_detected_manual_completeness_check_needed"
    else:
        decision = "review_content_not_confirmed"
    print(f"DETAIL_DECISION={decision}")


if __name__ == "__main__":
    main()
