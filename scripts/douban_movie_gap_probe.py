from __future__ import annotations

import json
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from weread2notion.douban_sync import API_URL, HEADERS


def fetch(start, count):
    query=urlencode({"type":"movie","status":"mark","start":start,"count":count})
    req=Request(f"{API_URL}?{query}",headers=HEADERS)
    with urlopen(req,timeout=25) as response:
        return json.loads(response.read().decode("utf-8"))


def main():
    print("READ-ONLY exact probes for short Douban mark page; no writes.",flush=True)
    for offset in range(40,50):
        time.sleep(1.5)
        data=fetch(offset,1)
        items=data.get("interests",[])
        print(f"OFFSET={offset} returned={len(items)} total={data.get('total')}",flush=True)
        for item in items:
            subject=item.get("subject") or {}
            print(f"  id={subject.get('id')} title={subject.get('title')} date={item.get('create_time')} status={item.get('status')}",flush=True)
    time.sleep(1.5)
    data=fetch(40,10)
    print(f"WINDOW40_COUNT10 returned={len(data.get('interests',[]))}",flush=True)
    for item in data.get("interests",[]):
        subject=item.get("subject") or {}
        print(f"  id={subject.get('id')} title={subject.get('title')} date={item.get('create_time')}",flush=True)


if __name__=="__main__":
    main()
