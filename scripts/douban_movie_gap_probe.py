from __future__ import annotations
import json
from urllib.parse import urlencode
from urllib.request import Request,urlopen
from weread2notion.douban_sync import API_URL,HEADERS

def main():
    for status,start,count in (("mark",20,20),("done",0,50),("doing",0,50)):
        q=urlencode({"type":"movie","status":status,"start":start,"count":count})
        req=Request(f"{API_URL}?{q}",headers=HEADERS)
        with urlopen(req,timeout=25) as response:
            data=json.loads(response.read().decode("utf-8"))
        items=data.get("interests",[])
        print(f"FEED status={status} start={start} count={count} total={data.get('total')} returned={len(items)}",flush=True)
        for i,item in enumerate(items):
            sub=item.get("subject") or {}
            print(f"  [{start+i}] id={sub.get('id')} title={sub.get('title')} date={item.get('create_time')} status={item.get('status')}",flush=True)

if __name__=="__main__":
    main()
