"""One-request, anonymous probe for the public Douban long-review page.

This deliberately does not send cookies, credentials, or app signatures and
does not save review text. It reports only whether the public page is readable,
whether review entries and pagination markers are present, and whether access
appears restricted.
"""
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

USER_ID = "102913809"
URL = f"https://www.douban.com/people/{USER_ID}/reviews"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; DoubanPublicReadOnlyCheck/1.0)",
    "Accept": "text/html,application/xhtml+xml",
}


class PageSignals(HTMLParser):
    def __init__(self):
        super().__init__()
        self.review_links = 0
        self.next_links = 0
        self.login_signals = 0
        self.captcha_signals = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        href = attrs.get("href", "")
        classes = attrs.get("class", "")
        if tag == "a" and "/review/" in href:
            self.review_links += 1
        if tag == "a" and ("next" in classes or "start=" in href):
            self.next_links += 1
        if "captcha" in (href + " " + classes).lower():
            self.captcha_signals += 1
        if "login" in (href + " " + classes).lower():
            self.login_signals += 1


def main():
    request = Request(URL, headers=HEADERS)
    try:
        with urlopen(request, timeout=20) as response:
            status = response.status
            final_url = response.geturl()
            body = response.read(2_000_000).decode("utf-8", errors="replace")
    except HTTPError as exc:
        print(f"HTTP_STATUS={exc.code}")
        print("ACCESS=restricted" if exc.code in (403, 429) else "ACCESS=unavailable")
        return 0
    except (URLError, TimeoutError) as exc:
        print(f"REQUEST_ERROR={type(exc).__name__}")
        return 0

    parser = PageSignals()
    parser.feed(body)
    lowered = body.lower()
    login_text = any(token in lowered for token in ("登录后查看", "请先登录", "passport.douban.com"))
    captcha_text = any(token in lowered for token in ("验证码", "captcha", "安全验证"))
    print(f"HTTP_STATUS={status}")
    print(f"FINAL_URL_IS_REVIEW_PAGE={'yes' if '/reviews' in final_url else 'no'}")
    print(f"REVIEW_LINKS={parser.review_links}")
    print(f"PAGINATION_LINKS={parser.next_links}")
    print(f"LOGIN_GATE={'yes' if login_text or parser.login_signals else 'no'}")
    print(f"CAPTCHA_OR_SECURITY_GATE={'yes' if captcha_text or parser.captcha_signals else 'no'}")
    print("BODY_CONTENT=not_printed")
    if status in (403, 429) or captcha_text or parser.captcha_signals:
        print("DECISION=stop_without_retry")
    elif parser.review_links:
        print("DECISION=public_reviews_detected")
    elif login_text or parser.login_signals:
        print("DECISION=login_required")
    else:
        print("DECISION=structure_or_visibility_unconfirmed")


if __name__ == "__main__":
    main()
