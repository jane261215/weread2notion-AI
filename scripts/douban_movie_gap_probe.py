from __future__ import annotations
import re
import time
from urllib.request import Request,urlopen
USER="102913809"
H={"User-Agent":"Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36","Accept-Language":"zh-CN,zh;q=0.9"}
def main():
 for start in (0,29,30,31,59,60):
  url=f"https://movie.douban.com/people/{USER}/collect?start={start}&sort=time&rating=all&mode=list"
  with urlopen(Request(url,headers=H),timeout=25) as r: body=r.read().decode("utf-8","replace")
  ids=re.findall(r'<li[^>]*id="list(\\d+)"[^>]*class="item"[^>]*>',body)
  ids2=re.findall(r'<li[^>]*class="item"[^>]*id="list(\\d+)"[^>]*>',body)
  starts=re.findall(r'<li[^>]*>',body)
  print(f"START={start} list_id_count={len(ids)+len(ids2)} ids={ids+ids2}",flush=True)
  print("  item_tags="+str([x for x in starts if 'class="item' in x][:35]),flush=True)
  time.sleep(1)
if __name__=="__main__": main()
