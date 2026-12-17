from __future__ import annotations

import re
from html import unescape
from urllib.request import Request, urlopen

USER_ID = "102913809"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
    "Accept-Language": "zh-CN,zh;q=0.9",
}


def main() -> None:
    for shelf in ("wish", "collect", "do"):
        url = f"https://movie.douban.com/people/{USER_ID}/{shelf}?start=0&sort=time&rating=all&mode=list"
        request = Request(url, headers=HEADERS)
        with urlopen(request, timeout=30) as response:
            source = response.read().decode("utf-8", "replace")
            print(
                f"PAGE_META shelf={shelf} status={response.status} "
                f"final_url={response.geturl()} content_type={response.headers.get('Content-Type')} "
                f"bytes={len(source)}",
                flush=True,
            )
        title = re.search(r"<title[^>]*>(.*?)</title>", source, flags=re.I | re.S)
        title_text = " ".join(unescape(title.group(1)).split()) if title else "NO_TITLE"
        print(f"PAGE_TITLE shelf={shelf} title={title_text[:200]}", flush=True)
        li_count = len(re.findall(r"<li\\b", source, re.I))
        subject_count = len(re.findall(r"/subject/\\d+", source, re.I))
        captcha = bool(re.search(r"captcha|验证码|异常请求|安全验证", source, re.I))
        hrefs = re.findall(r"""href=["']([^"']+)["']""", source, re.I)
        subject_hrefs = [href for href in hrefs if "subject" in href.lower()]
        subject_pos = source.lower().find("subject")
        subject_context = source[max(0, subject_pos - 180):subject_pos + 320] if subject_pos >= 0 else "NO_SUBJECT_TOKEN"
        print(
            f"PAGE_MARKERS shelf={shelf} li={li_count} "
            f"subject_links={subject_count} subject_tokens={source.lower().count('subject')} "
            f"href_count={len(hrefs)} captcha={captcha}",
            flush=True,
        )
        print(f"PAGE_SUBJECT_HREFS shelf={shelf} hrefs={subject_hrefs[:8]}", flush=True)
        print(f"PAGE_SUBJECT_CONTEXT shelf={shelf} context={subject_context[:500]}", flush=True)
        visible = " ".join(unescape(re.sub(r"<[^>]+>", " ", source)).split())
        print(f"PAGE_TEXT_SAMPLE shelf={shelf} text={visible[:450]}", flush=True)


if __name__ == "__main__":
    main()
