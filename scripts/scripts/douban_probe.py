import json
import time
import urllib.error
import urllib.parse
import urllib.request

USER_ID = "102913809"
BASE_URL = f"https://m.douban.com/rexxar/api/v2/user/{USER_ID}/interests"

HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Accept": "application/json",
    "Referer": "https://m.douban.com/mine/",
}


def probe(kind):
    params = urllib.parse.urlencode({
        "type": kind,
        "start": 0,
        "count": 1,
    })
    request = urllib.request.Request(
        f"{BASE_URL}?{params}",
        headers=HEADERS,
    )

    print(f"\n===== {kind} =====")

    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            status = response.status
            body = response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        print("HTTP 状态:", error.code)
        return error.code
    except Exception as error:
        print("请求失败:", type(error).__name__)
        return None

    print("HTTP 状态:", status)

    try:
        data = json.loads(body)
    except Exception:
        print("返回内容不是有效 JSON")
        return status

    print("顶层字段:", list(data.keys()) if isinstance(data, dict) else type(data).__name__)

    if not isinstance(data, dict):
        return status

    items = data.get("interests", [])
    if not isinstance(items, list):
        print("interests 字段不是列表")
        return status

    print("记录总数:", data.get("total", "未提供"))
    print("本次返回条数:", len(items))

    if items and isinstance(items[0], dict):
        first = items[0]
        print("记录字段:", list(first.keys()))

        for field in ("comment", "rating", "create_time", "status"):
            print(f"{field} 字段存在:", field in first)

        subject = first.get("subject")
        if isinstance(subject, dict):
            print("作品信息字段:", list(subject.keys()))

    return status


if __name__ == "__main__":
    for index, kind in enumerate(("book", "movie", "music")):
        status = probe(kind)
        if status in (403, 429):
            print("检测到访问限制，停止后续请求。")
            break
        if index < 2:
            time.sleep(3)
