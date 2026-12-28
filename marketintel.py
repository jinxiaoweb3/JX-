"""Optional read-only inputs. No account or order submission endpoints."""
import base64,hashlib,hmac,json,logging,math,re,secrets,threading,time
import urllib.request as http
from urllib.parse import urlsplit
import quota
from urllib.parse import urlencode
from urllib.error import HTTPError
from email.utils import parsedate_to_datetime
import xml.etree.ElementTree as ET
from decimal import Decimal

PUBLIC='https://www.binance.com/bapi/futures/v1/friendly/future/common/brackets'
OI='https://fapi.binance.com/futures/data/openInterestHist?'
AICOIN='https://open.aicoin.com/api/upgrade/v2/content/newsflash/list?'
BLOCK='https://api-pro.theblockbeats.info/v1/rss/newsflash?page=1&size=50'

class Fixed(http.HTTPRedirectHandler):
    def redirect_request(self,*args):return None

def read(url,headers=None,limit=1500000):
    req=http.Request(url,headers={'User-Agent':'JX/3.13',**(headers or {})})
    target=urlsplit(url)
    shared=target.hostname=='fapi.binance.com'
    if shared:
        import pulse
        quota.check(pulse.ROOT,target.hostname,pulse.Halt)
    try:
        with http.build_opener(Fixed()).open(req,timeout=4) as r:
            raw=r.read(limit+1)
    except HTTPError as exc:
        if shared and exc.code in (418,429):
            try:quota.check(pulse.ROOT,target.hostname,pulse.Halt,exc,target.path)
            except pulse.Halt as msg:logging.warning('%s',msg)
        raise
    if len(raw)>limit:raise ValueError()
    return raw

def download(keys=None):
    if keys:
        key,secret=keys
        server=int(json.loads(read('https://fapi.binance.com/fapi/v1/time'))['serverTime'])
        query=urlencode(dict(timestamp=server,recvWindow=5000))
        sig=hmac.new(secret.encode(),query.encode(),hashlib.sha256).hexdigest()
        url='https://fapi.binance.com/fapi/v1/leverageBracket?'+query+'&signature='+sig
        return parse(json.loads(read(url,{'X-MBX-APIKEY':key},16000000)))
    return parse(json.loads(read(PUBLIC,limit=16000000)))

def parse(data):
    if isinstance(data,dict) and 'data' in data:
        if data.get('success') is False:raise ValueError()
        data=data['data']
    groups={}
    def walk(x,s=None):
        if isinstance(x,list):
            for v in x:walk(v,s)
        elif isinstance(x,dict):
            s=x.get('symbol',s)
            if isinstance(s,str) and s.endswith('USDT') and ('initialLeverage' in x or 'maxOpenPosLeverage' in x):
                groups.setdefault(s,[]).append(x)
                return
            for k,v in x.items():
                if isinstance(v,(list,dict)):walk(v,k if k.endswith('USDT') else s)
    walk(data)
    out={}
    for s,rows in groups.items():
        try:
            levels=[]
            for b in rows:
                cap=Decimal(str(b.get('bracketNotionalCap',b.get('notionalCap'))))
                lev=float(b.get('maxOpenPosLeverage',b.get('initialLeverage')))
                mm=float(b.get('bracketMaintenanceMarginRate',b.get('maintMarginRatio')))
                floor=b.get('bracketNotionalFloor',b.get('notionalFloor'))
                if not cap.is_finite() or cap<=0 or not lev.is_integer() or not 1<=lev<=1000 or not 0<=mm<1:raise ValueError()
                levels.append((cap,int(lev),mm,floor))
            low=Decimal(0)
            ranges=[]
            for cap,lev,mm,floor in sorted(levels,key=lambda t:t[0]):
                if low>=cap or (floor is not None and Decimal(str(floor))!=low):raise ValueError()
                if ranges and lev>ranges[-1][2]:raise ValueError()
                ranges.append((low,cap,lev,mm))
                low=cap
            out[s]=ranges
        except (ArithmeticError,ValueError,TypeError):continue
    if not out:raise ValueError('无有效档位')
    return out

class Tiers:
    def __init__(self):
        self.snapshot=(0,{})
        self.pending=True
        self.relay=None
        self.old={}
    def levels(self,s):
        stamp,data=self.snapshot
        if s in data and stamp and 0<=time.time()-stamp<900:return data[s]
        ts,rows=self.old.get(s,(0,()))
        return rows if ts and 0<=time.time()-ts<900 else ()
    def get(self,s,amount):
        for lo,hi,lev,mm in self.levels(s):
            if lo<=amount<hi:return lev,mm
        return None
    def run(self,stop,keys):
        while not stop.is_set():
            try:
                received=None
                via='币安只读' if keys else '币安网页'
                try:book=download(keys)
                except Exception as exc:
                    if keys or not self.relay or getattr(exc,'code',0) in (418,429,451):raise
                    raw=self.relay()
                    received=float(raw['_jxFetchedAt'])/1000
                    if not 0<=time.time()-received<900:raise ValueError()
                    book=parse(raw)
                    via='JX 公共档位'
                ts,prev=self.snapshot
                now=time.time()
                cache={**self.old,**{s:(ts,v) for s,v in prev.items()}}
                self.old={s:v for s,v in cache.items() if s not in book and 0<=now-v[0]<900}
                self.snapshot=(received or now,book)
                logging.info('模拟档位 · %s · 已获取 %d 个合约', via,len(book))
                delay=300
            except Exception as exc:
                code=getattr(exc,'code',0)
                logging.warning('模拟档位同步失败 · %s · 仅使用 15 分钟内的有效快照。请核查网络或只读数据源',('HTTP '+str(code)) if code else type(exc).__name__)
                delay=1800 if code==418 else 300 if code==429 else 90
            self.pending=False
            stop.wait(delay)

def oi_delta(data,s,end):
    if not isinstance(data,list):raise ValueError()
    rows=sorted((int(x['timestamp']),float(x['sumOpenInterest'])) for x in data if x['symbol']==s and int(x['timestamp'])<=end)
    (a,v),(b,w)=rows[-2:]
    if b-a!=300000 or end-b>360000 or min(v,w)<=0 or not math.isfinite(v+w):raise ValueError()
    return round((w/v-1)*100,10)

class Interest:
    def __init__(self):
        self.lock=threading.Lock()
        self.calls=[]
        self.blocked=0
    def get(self,s,end):
        with self.lock:
            now=time.monotonic()
            self.calls=[v for v in self.calls if v>now-60]
            if now<self.blocked or len(self.calls)>=32:return None
            self.calls.append(now)
        try:
            raw=read(OI+urlencode(dict(symbol=s,period='5m',limit=4,endTime=end)))
            return oi_delta(json.loads(raw),s,end)
        except HTTPError as e:
            if e.code in (429,418):self.blocked=time.monotonic()+(1800 if e.code==418 else 300)
        except Exception:pass
        return None

def ai_params(access,secret):
    params=dict(AccessKeyId=access,SignatureNonce=secrets.token_hex(8),Timestamp=int(time.time()))
    text='&'.join(f'{k}={v}' for k,v in params.items())
    digest=hmac.new(secret.encode(),text.encode(),hashlib.sha1).hexdigest()
    return dict(**params,Signature=base64.b64encode(digest.encode()).decode(),lan='cn',pagesize=20)

def headlines(source,keys):
    if source=='AiCoin':
        obj=json.loads(read(AICOIN+urlencode(ai_params(*keys))))
        if str(obj['code'])!='0':raise ValueError()
        return [(int(x['timestamp']),x['title']) for x in obj['data']['list'] if x.get('title')]
    raw=read(BLOCK,{'api-key':keys[0]})
    if b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():raise ValueError()
    return [(int(parsedate_to_datetime(x.findtext('pubDate')).timestamp()),x.findtext('title'))
            for x in ET.fromstring(raw).findall('./channel/item') if x.findtext('title')]

def classify(symbol,items,now):
    base=symbol.removesuffix('USDT')
    tag=re.compile(r'(?<![A-Za-z0-9])'+re.escape(base)+r'(?:/USDT|USDT)?(?![A-Za-z0-9])')
    votes=set()
    for stamp,title in items:
        if not 0<=now-stamp<=600 or not tag.search(title):continue
        if len(base)<3 and re.search('[a-z]{3,}',title) and not re.search(r'[$(]'+re.escape(base)+r'\b|'+re.escape(base)+'USDT',title):continue
        if re.search('传闻|据传|疑似|辟谣|否认|澄清|未获|未上线|假消息|或将|是否|[?？]',title):continue
        if re.search('上线|上架|获批|回购|销毁|获得融资|完成融资|达成合作|恢复交易',title):votes.add(1)
        if re.search('下架|下线|被盗|遭攻击|漏洞|暂停交易|被起诉|大额解锁|停止交易|终止交易|清退',title):votes.add(-1)
    return 2 if len(votes)>1 else next(iter(votes),0)

class News:
    def __init__(self):
        self.items={}
        self.sources=()
    def start(self,stop,feeds):
        self.sources=tuple(feeds)
        for name,key in feeds.items():
            threading.Thread(target=self.run,args=(stop,name,key),daemon=True).start()
    def run(self,stop,name,key):
        while not stop.is_set():
            try:
                data=headlines(name,key)
                if not data or not any(0<=time.time()-t<=3600 for t,_ in data):raise ValueError()
                first=name not in self.items
                self.items[name]=(time.time(),data)
                if first:logging.info('%s 快讯连接成功，已读取 %d 条标题',name,len(data))
                delay=60
            except Exception:
                self.items.pop(name,None)
                logging.warning('%s 快讯不可用，检查授权、配额或网络',name)
                delay=180
            stop.wait(delay)
    def vote(self,s,now):
        if not self.sources:return None
        items=[]
        for name in self.sources:
            stamp,data=self.items.get(name,(0,[]))
            if not 0<=now-stamp<100:return None
            items.extend(data)
        return classify(s,items,now)
