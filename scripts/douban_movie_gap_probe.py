from __future__ import annotations

import json
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from weread2notion.douban_sync import API_URL, HEADERS


def fetch(status, start, count):
    query = urlencode({"type":"movie","status":status,"start":start,"count":count})
    req = Request(f"{API_URL}?{query}", headers=HEADERS)
    with urlopen(req, timeout=25) as response:
        data = json.loads(response.read().decode("utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("interests"), list):
        raise RuntimeError("unexpected response")
    return data


def main():
    print("READ-ONLY small-window status recovery; no Notion writes.", flush=True)
    recovered = {}
    for status in ("mark", "done"):
        for start, count in ((0,20),(20,20),(40,10)):
            for attempt in range(2):
                if start or attempt:
                    time.sleep(1.5)
                data = fetch(status, start, count)
                items = data["interests"]
                ids=[]
                for item in items:
                    subject=item.get("subject") or {}
                    sid=str(subject.get("id",""))
                    if sid:
                        ids.append(sid)
                        recovered[(status,sid)]=item
                print(f"PAGE status={status} start={start} count={count} attempt={attempt+1} returned={len(items)} unique={len(set(ids))} total={data.get('total')}",flush=True)
                for item in items:
                    created=str(item.get("create_time",""))
                    if "2021-12" <= created[:7] <= "2022-04":
                        subject=item.get("subject") or {}
                        print(f" WINDOW status={status} id={subject.get('id')} title={subject.get('title')} date={created}",flush=True)
    print(f"UNIQUE_SMALL_WINDOW={len(recovered)}",flush=True)


if __name__ == "__main__":
    main()
