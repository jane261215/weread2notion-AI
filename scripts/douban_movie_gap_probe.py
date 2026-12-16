from __future__ import annotations
import re
import time
from html import unescape
from urllib.request import Request,urlopen

USER="102913809"
HEADERS={
 "User-Agent":"Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
 "Accept":"text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
 "Accept-Language":"zh-CN,zh;q=0.9,en;q=0.8",
 "Referer":"https://www.douban.com/",
}
SHELVES={"collect":"看过","wish":"想看","do":"在看"}
PAGE=30

def fetch(shelf,start):
 url=f"https://movie.douban.com/people/{USER}/{shelf}?start={start}&sort=time&rating=all&mode=list"
 req=Request(url,headers=HEADERS)
 with urlopen(req,timeout=25) as response:
  if response.status!=200: raise RuntimeError(f"{shelf} HTTP {response.status}")
  return response.read().decode("utf-8","replace")

def parse(body):
 rows=[]
 pattern=r'<li id="list(\\d+)" class="item">(.*?)</li>'
 for match in re.finditer(pattern,body,re.S):
  sid,block=match.group(1),match.group(2)
  a=re.search(r'<div class="title">\\s*<a[^>]*href="([^"]+)"[^>]*>(.*?)</a>',block,re.S)
  d=re.search(r'<div class="date">\\s*(.*?)\\s*</div>',block,re.S)
  title=unescape(re.sub(r"<.*?>","",a.group(2))).strip() if a else ""
  url=unescape(a.group(1)) if a else f"https://movie.douban.com/subject/{sid}/"
  date=unescape(re.sub(r"<.*?>","",d.group(1))).strip() if d else ""
  rows.append({"id":sid,"title":title,"url":url,"date":date})
 return rows

def main():
 print("READ-ONLY full public shelf pagination; no login and no Notion writes.",flush=True)
 allrows={}
 for shelf,label in SHELVES.items():
  first=fetch(shelf,0)
  title_match=re.search(r"<title>(.*?)</title>",first,re.S)
  title=unescape(title_match.group(1)).strip() if title_match else ""
  total_match=re.search(r"\\((\\d+)\\)",title)
  if not total_match: raise RuntimeError(f"Cannot read shelf total: {title}")
  total=int(total_match.group(1))
  records={}
  stats=[]
  for start in range(0,total,PAGE):
   if start:
    time.sleep(1.5)
    body=fetch(shelf,start)
   else: body=first
   rows=parse(body)
   if len(rows)<min(PAGE,total-start):
    time.sleep(1.5)
    retry=parse(fetch(shelf,start))
    for row in retry: records[row["id"]]=row
    stats.append((start,len(rows),len(retry),"retried"))
   else:
    for row in rows: records[row["id"]]=row
    stats.append((start,len(rows),len(rows),"ok"))
  allrows[shelf]=records
  print(f"SHELF={shelf} label={label} total={total} unique={len(records)} pages={stats}",flush=True)
  for row in records.values():
   if "2022-01-30" <= row["date"] <= "2022-02-18":
    print(f"  GAP_WINDOW shelf={shelf} id={row['id']} title={row['title']} date={row['date']} url={row['url']}",flush=True)
 combined={}
 for shelf,records in allrows.items():
  for sid,row in records.items():
   if sid in combined: print(f"DUPLICATE id={sid} shelf={shelf}",flush=True)
   combined[sid]=(shelf,row)
 print(f"SUMMARY shelf_counts={{{', '.join(f'{k}:{len(v)}' for k,v in allrows.items())}}} combined_unique={len(combined)}",flush=True)
 print("TARGET_TITLE_MATCHES:")
 for shelf,records in allrows.items():
  for row in records.values():
   if "僵尸校园" in row["title"]:
    print(f"  shelf={shelf} id={row['id']} title={row['title']} date={row['date']} url={row['url']}",flush=True)

if __name__=="__main__":
 main()
