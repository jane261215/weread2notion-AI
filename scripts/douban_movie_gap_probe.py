from __future__ import annotations
import re,time
from html import unescape
from urllib.request import Request,urlopen
H={"User-Agent":"Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36","Accept-Language":"zh-CN,zh;q=0.9"}
def main():
 for shelf,start in (("collect",90),("wish",30),("do",0)):
  url=f"https://movie.douban.com/people/102913809/{shelf}?start={start}&sort=time&rating=all&mode=list"
  with urlopen(Request(url,headers=H),timeout=25) as r: body=r.read().decode("utf-8","replace")
  rows=re.findall(r'<li id="list(\\d+)" class="item(?: last)?">(.*?)</li>',body,re.S)
  print(f"SHELF={shelf} START={start} ROWS={len(rows)}",flush=True)
  for sid,block in rows:
   a=re.search(r'<div class="title">\\s*<a[^>]*>(.*?)</a>',block,re.S)
   d=re.search(r'<div class="date">\\s*(.*?)\\s*</div>',block,re.S)
   title=unescape(re.sub(r"<.*?>","",a.group(1))).strip() if a else ""
   date=unescape(re.sub(r"<.*?>","",d.group(1))).strip() if d else ""
   print(f"  id={sid} title={title} date={date}",flush=True)
  time.sleep(2)
if __name__=="__main__": main()
