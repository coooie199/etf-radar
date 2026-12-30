"""Window-bound context evidence. Fetching never approves a causal statement."""
import re
from datetime import date
from urllib.parse import urlsplit,urljoin
import requests
from bs4 import BeautifulSoup
from .core import now,sha,read
HOSTS=('cnfin.com','csindex.com.cn','cnindex.com.cn','sse.com.cn','szse.cn','csrc.gov.cn','gov.cn','eastmoney.com','sina.com.cn','stcn.com','cnstock.com','10jqka.com.cn','cls.cn')
def allowed(url):
    p=urlsplit(url);h=p.hostname or ''
    if p.scheme!='https' or p.username or p.password or p.port not in (None,443):raise ValueError('仅接受HTTPS公开来源')
    if not any(h==host or h.endswith('.'+host) for host in HOSTS):raise ValueError('此来源尚未加入采集名单，请先通过人工资料补证')
def fetch(url):
    for _ in range(4):
        allowed(url)
        with requests.get(url,headers={'User-Agent':'Mozilla/5.0'},timeout=20,allow_redirects=False,stream=True) as r:
            if r.status_code in (301,302,303,307,308):url=urljoin(url,r.headers['Location']);continue
            r.raise_for_status();chunks=[];size=0
            for chunk in r.iter_content(16384):
                size+=len(chunk)
                if size>2*1024*1024:raise ValueError('页面超过2MB')
                chunks.append(chunk)
            raw=b''.join(chunks);soup=BeautifulSoup(raw,'html.parser')
            for el in soup(['script','style','nav','footer']):el.decompose()
            title=soup.find('h1') or soup.find('title')
            return raw,soup,' '.join(soup.stripped_strings),title.get_text(' ',strip=True)[:160] if title else '',url
    raise ValueError('页面重定向过多')
def ingest(review,data,downloader=fetch):
    url=data['url'].strip();allowed(url);published=data['published_date'];date.fromisoformat(published)
    facts=read(review.backend/'agent-attribution-facts.json')
    if not facts['dates'][1]<=published<=facts['as_of']:raise ValueError('资料发布时间不在当前五日观察窗口内')
    sectors=list(dict.fromkeys(data.get('sectors',[])));labels={r['sector'] for r in facts['sectors']}
    if not sectors or not set(sectors)<=labels:raise ValueError('请选择已计算的行业')
    raw,soup,text,title,final=downloader(url);quote=data.get('quote','').strip()
    if not quote or len(quote)>24:raise ValueError('请输入不超过24字的关键原文')
    if quote not in text:raise ValueError('页面正文未找到所填原文，不能保存为已抓取证据')
    dates=set()
    for match in re.finditer(r'(20\d{2})[年/.-](\d{1,2})[月/.-](\d{1,2})',text):
        try:dates.add(date(*map(int,match.groups())).isoformat())
        except ValueError:pass
    meta=[v.get('content','') for v in soup.select('meta[property="article:published_time"],meta[name="publishdate"],meta[name="pubdate"]')]
    known=[v[:10] for v in meta if re.match(r'20\d{2}-\d{2}-\d{2}',v)]
    if known and published not in known:raise ValueError('网页发布元数据与填写日期不一致，请核对')
    digest=sha(raw);folder=review.store/'news';folder.mkdir(exist_ok=True);file=folder/(digest+'.html');file.write_bytes(raw)
    return review.put('news',{'url':final,'title':title,'quote':quote,'published_date':published,'sectors':sectors,
        'retrieved_at':now(),'sha256':digest,'raw_path':str(file.relative_to(review.root)),
        'date_check':'metadata_match' if any(v.startswith(published) for v in meta) else 'page_contains_date' if published in dates else 'date_not_confirmed',
        'status':'needs_review','note':'已抓取关键原文。行业关联和发布时间仍需人工复核，不能据此确认申赎原因。'})
def confirm(review,data):
    item=review.get('news',data['id'])
    if item['status']!='needs_review':raise ValueError('资料状态已改变')
    if not data.get('reviewer','').strip() or not data.get('checked'):raise ValueError('请填写复核人并确认原文、日期及行业关联')
    if sha((review.root/item['raw_path']).read_bytes())!=item['sha256']:raise ValueError('资料原文已变化')
    item.update(status='reviewed',reviewer=data['reviewer'].strip(),reviewed_at=now());return review.put('news',item)
