import json
import time
import urllib.error
import urllib.parse
import urllib.request

USER_ID = "102913809"
BASE_URL = f"https://m.douban.com/rexxar/api/v2/user/{USER_ID}/interests"
KINDS = ("book", "movie", "music")
PAGE_SIZE = 20
MAX_PAGES = 2
DELAY_SECONDS = 3

HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Accept": "application/json",
    "Referer": "https://m.douban.com/mine/",
}


def fetch_page(kind, start):
    params = urllib.parse.urlencode({
        "type": kind,
        "start": start,
        "count": PAGE_SIZE,
    })
    request = urllib.request.Request(f"{BASE_URL}?{params}", headers=HEADERS)

    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            status = response.status
            body = response.read().decode("utf-8")
    except urllib.error.HTTPError as error:
        print(f"HTTP 状态: {error.code}")
        return error.code, None
    except Exception as error:
        print("请求失败:", type(error).__name__)
        return None, None

    try:
        data = json.loads(body)
    except Exception:
        print("返回内容不是有效 JSON")
        return status, None

    return status, data


def probe_kind(kind):
    print(f"\n===== {kind} =====")
    seen_ids = set()
    totals = []
    status_counts = {}
    private_count = 0
    comment_count = 0
    rating_count = 0
    page_counts = []

    for page in range(MAX_PAGES):
        start = page * PAGE_SIZE
        status, data = fetch_page(kind, start)

        if status in (403, 429):
            print("检测到访问限制，立即停止后续请求。")
            return False
        if status != 200 or not isinstance(data, dict):
            print("本类别分页检测未完成。")
            return True

        items = data.get("interests", [])
        if not isinstance(items, list):
            print("interests 字段不是列表，停止本类别。")
            return True

        total = data.get("total")
        totals.append(total)
        page_counts.append(len(items))

        for item in items:
            if not isinstance(item, dict):
                continue
            item_id = str(item.get("id", ""))
            if item_id:
                seen_ids.add(item_id)
            status_value = str(item.get("status", "未提供"))
            status_counts[status_value] = status_counts.get(status_value, 0) + 1
            private_count += int(bool(item.get("is_private", False)))
            comment_count += int(bool(item.get("comment")))
            rating_count += int(bool(item.get("rating")))

        if not items or (total is not None and start + len(items) >= total):
            break
        time.sleep(DELAY_SECONDS)

    print("接口报告总数:", totals)
    print("各页返回条数:", page_counts)
    print("本次检查记录数:", sum(page_counts))
    print("本次唯一记录 ID 数:", len(seen_ids))
    print("状态分布:", status_counts)
    print("含短评记录数:", comment_count)
    print("含评分记录数:", rating_count)
    print("标记为私密的记录数:", private_count)
    print("记录字段样例:", list(items[0].keys()) if items else "无记录")
    if items and isinstance(items[0].get("subject"), dict):
        print("作品字段样例:", list(items[0]["subject"].keys()))
    if len(totals) > 1 and totals[0] != totals[1]:
        print("提示：分页期间接口 total 发生变化。")
    return True


if __name__ == "__main__":
    for index, kind in enumerate(KINDS):
        keep_going = probe_kind(kind)
        if not keep_going:
            break
        if index < len(KINDS) - 1:
            time.sleep(DELAY_SECONDS)
