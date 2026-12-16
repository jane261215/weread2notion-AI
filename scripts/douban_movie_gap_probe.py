from __future__ import annotations
import re
import time
from urllib.request import Request,urlopen
from urllib.error import HTTPError,URLError

USER="102913809"
HEADERS={
 "User-Agent":"Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
 "Accept":"text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
 "Accept-Language":"zh-CN,zh;q=0.9,en;q=0.8",
 "Referer":"https://www.douban.com/",
}

def main():
 for shelf in ("collect","wish","do"):
  url=f"https://movie.douban.com/people/{USER}/{shelf}?start=0&sort=time&rating=all&mode=list"
  req=Request(url,headers=HEADERS)
  try:
   with urlopen(req,timeout=25) as response:
    body=response.read().decode("utf-8","replace")
    print(f"SHELF={shelf} HTTP={response.status} bytes={len(body)} final={response.geturl()}",flush=True)
    print("  TITLE="+(re.search(r"<title>(.*?)</title>",body,re.S).group(1).strip() if re.search(r"<title>(.*?)</title>",body,re.S) else "none"),flush=True)
    ids=re.findall(r"/subject/(\d+)/",body)
    print(f"  SUBJECT_IDS={len(ids)} unique={len(set(ids))} sample={ids[:8]}",flush=True)
    for block in re.findall(r'<li[^>]*class="[^"]*subject-item[^"]*"[^>]*>.*?</li>',body,re.S):
     title=re.search(r'<a[^>]*class="[^"]*title[^"]*"[^>]*>(.*?)</a>',block,re.S)
     sid=re.search(r"/subject/(\d+)/",block)
     if sid:
      clean=re.sub(r"<.*?>","",title.group(1)).strip() if title else ""
      print(f"  ITEM id={sid.group(1)} title={clean[:100]}",flush=True)
  except HTTPError as e:
   print(f"SHELF={shelf} HTTP={e.code}",flush=True)
  except (URLError,TimeoutError) as e:
   print(f"SHELF={shelf} ERROR={type(e).__name__}",flush=True)
  time.sleep(2)
if __name__=="__main__":
 main()
