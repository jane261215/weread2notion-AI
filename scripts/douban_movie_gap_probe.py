from __future__ import annotations
import json
from urllib.parse import urlencode
from urllib.request import Request,urlopen
from weread2notion.douban_sync import API_URL,HEADERS

def main():
    for start,count in ((50,50),(100,50),(150,50)):
        q=urlencode({"type":"movie","status":"done","start":start,"count":count})
        req=Request(f"{API_URL}?{q}",headers=HEADERS)
        with urlopen(req,timeout=25) as response:
            data=json.loads(response.read().decode("utf-8"))
        items=data.get("interests",[])
        print(f"PAGE start={start} count={count} total={data.get('total')} returned={len(items)}",flush=True)
        for i,item in enumerate(items):
            sub=item.get("subject") or {}
            created=str(item.get("create_time",""))
            if "2021" <= created[:4] <= "2023":
                print(f"  [{start+i}] id={sub.get('id')} title={sub.get('title')} date={created}",flush=True)

if __name__=="__main__":
    main()
