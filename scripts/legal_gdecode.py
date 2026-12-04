# 구글뉴스 RSS 링크 -> 원문 주소 (뉴스보드 db.py 에서 분리한 독립 모듈)
import re, json, urllib.request as ur, urllib.parse
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36'}
def gdecode(u, timeout=10):
    m = re.search(r'/(?:rss/)?articles/([^?/]+)', u)
    if not m: return ''
    gid = m.group(1)
    t = ur.urlopen(ur.Request('https://news.google.com/articles/' + gid, headers=UA), timeout=timeout).read().decode('utf8', 'ignore')
    sg = re.search(r'data-n-a-sg="([^"]+)"', t); ts = re.search(r'data-n-a-ts="([^"]+)"', t)
    if not (sg and ts): return ''
    req = ["Fbv4je", '["garturlreq",[["X","X",["X","X"],null,null,1,1,"US:en",null,1,null,null,null,null,null,0,1],"X","X",1,[1,1,1],1,1,null,0,0,null,0],"%s",%s,"%s"]' % (gid, ts.group(1), sg.group(1))]
    body = 'f.req=' + urllib.parse.quote(json.dumps([[req]]))
    r = ur.urlopen(ur.Request('https://news.google.com/_/DotsSplashUi/data/batchexecute', data=body.encode(), headers=dict(UA, **{'Content-Type': 'application/x-www-form-urlencoded;charset=UTF-8'})), timeout=timeout).read().decode('utf8', 'ignore')
    x = json.loads(r.split('\n\n', 1)[1])[:-2]
    return json.loads(x[0][2])[1]
