from urllib.request import Request,urlopen
import re
url="https://movie.douban.com/people/102913809/wish?start=0&sort=time&rating=all&mode=list"
req=Request(url,headers={"User-Agent":"Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36","Accept-Language":"zh-CN,zh;q=0.9"})
with urlopen(req,timeout=25) as r: body=r.read().decode("utf-8","replace")
print("bytes",len(body))
for term in ("subject-item","subject/","title","date","rating"):
 i=body.find(term)
 print("\nTERM",term,"INDEX",i)
 if i>=0: print(body[max(0,i-350):i+1100])
