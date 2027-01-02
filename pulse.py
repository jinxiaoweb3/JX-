"""JX 自动交易机器人 | Python 3.10+ | python pulse.py --help"""
import argparse, datetime as dt, getpass, hashlib, hmac, json, logging, math, os
import quota,ssl,quotes,marketintel,desktopnet
TLS=ssl.create_default_context()
import socket, time, urllib.parse, urllib.request, urllib.error, uuid
from decimal import Decimal as D
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TZ = dt.timezone(dt.timedelta(hours=8))
LIMIT = 10000.0

def paper_capital(st):
    # Legacy paper wallets started at 50 U. Preserve P/L and all exposure.
    if 'paper_capital' not in st:
        st['balance']+=LIMIT-50
        st['start']+=LIMIT-50
        st['paper_capital']=LIMIT

def today():
    return dt.datetime.now(TZ).date().isoformat()

class Reject(Exception): pass
class Halt(Exception): pass

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def diagnosis(exc):
    if isinstance(exc,(Reject,Halt)):return str(exc)
    reason=getattr(exc,'reason',exc)
    if isinstance(reason,socket.gaierror):return 'DNS 解析失败，检查网络和 DNS'
    if isinstance(reason,ssl.SSLCertVerificationError):return 'TLS 证书校验失败，检查系统时间及代理'
    if isinstance(reason,ssl.SSLError):return 'TLS 连接失败'
    if isinstance(reason,TimeoutError):return '连接或读取超时'
    if isinstance(reason,ConnectionRefusedError):return '连接被拒绝，检查代理或网络'
    if isinstance(reason,ConnectionResetError):return '连接被重置'
    if isinstance(reason,ConnectionAbortedError):return '连接中止'
    if isinstance(exc,urllib.error.URLError):
        num=getattr(reason,'winerror',None) or getattr(reason,'errno',None)
        return 'URLError 网络连接失败'+(' (错误号 %d)'%num if type(num)==int else '')
    return type(exc).__name__

def failure(e):
    return (getattr(e,'operation','')+' '+diagnosis(e)).strip()

class API:
    def __init__(self,mode,keys=None):
        self.mode=mode
        self.base='https://demo-fapi.binance.com' if mode=='demo' else 'https://fapi.binance.com'
        self.offset=0
        if mode!='paper':
            self.key,self.secret=keys if keys else (getpass.getpass('API Key (hidden): ').strip(),getpass.getpass('HMAC Secret (hidden): ').strip().encode())
            if not self.key or not self.secret: raise Halt('缺少密钥')
    def now(self):
        return int(time.time()*1000)+self.offset
    def call(self,path,method='GET',signed=False,coin=False,**kw):
        host='dapi.binance.com' if coin else urllib.parse.urlsplit(self.base).hostname
        quota.check(ROOT,host,Halt)
        headers={}
        if signed:
            if self.mode=='paper': raise Halt('模拟模式禁止签名请求')
            kw.update(timestamp=self.now(),recvWindow=5000)
            headers['X-MBX-APIKEY']=self.key
        query=urllib.parse.urlencode(kw)
        if signed:
            query+='&signature='+hmac.new(self.secret,query.encode(),hashlib.sha256).hexdigest()
        url=self.base+'/fapi/'+(path if path.startswith(('v1/', 'v2/', 'v3/')) else 'v1/'+path)
        if coin:
            if signed: raise Halt('币本位只读')
            url='https://dapi.binance.com/dapi/v1/'+path
        req=urllib.request.Request(url+'?'+query,headers=headers,method=method)
        try:
            if signed:
                opener=urllib.request.build_opener(NoRedirect(),urllib.request.HTTPSHandler(context=TLS))
                response=opener.open(req,timeout=6)
            elif desktopnet.enabled and method=='GET' and path in ('exchangeInfo','time','ticker/24hr','ticker/bookTicker','klines','premiumIndex','ticker/price'):
                response=desktopnet.reuse(req.full_url,TLS)
            else:
                response=urllib.request.urlopen(req,timeout=6,context=TLS)
            with response as resp:
                data=json.load(resp)
                quota.observe(host,getattr(resp,"headers",{}),data)
                return data
        except urllib.error.HTTPError as e:
            if e.code in (418,429): quota.check(ROOT,host,Halt,e,path)
            try: code=json.loads(e.read()).get('code')
            except Exception: code=None
            raise Reject(code if code is not None else 'HTTP %d'%e.code) from None
        except (urllib.error.URLError,TimeoutError,ConnectionError,ssl.SSLError) as exc:
            exc.operation=method+' '+path
            raise
    def auth(self,path,method='GET',**kw):
        return self.call(path,method,True,**kw)
    def sync(self):
        t=int(time.time()*1000)
        self.offset=self.call('time')['serverTime']-(t+int(time.time()*1000))//2
    def balance(self):
        u=next(x for x in self.auth('v3/balance') if x['asset']=='USDT')
        self.alias=u.get("accountAlias")
        return float(u['balance']), float(u['availableBalance'])
    def positions(self):
        return [p for p in self.auth('v3/positionRisk') if float(p['positionAmt'])]
    def clean(self):
        if self.auth('positionSide/dual')['dualSidePosition'] is not True:
            raise Halt('请使用专用双向持仓账户')
        allowed={p['symbol']:p for p in holdings(getattr(self,'st',{}))}
        rows=self.positions()
        if len(rows)!=len(allowed) or self.auth('openOrders'):
            raise Halt('账户仓位或挂单不匹配')
        for r in rows:
            p=allowed.get(r['symbol'])
            if not p or r['positionSide']!=params(p)['positionSide'] or abs(D(r['positionAmt']))!=D(p['q']):
                raise Halt('存在未管理仓位')
        if set(allowed)!={r['symbol'] for r in rows}:raise Halt('持仓合约不符')
        expected={(p['symbol'],p['tag']+k) for p in allowed.values() for k in ('sl','tp')}
        actual={(o['symbol'],o['clientAlgoId']) for o in self.auth('openAlgoOrders')}
        if actual!=expected:raise Halt('保护单数量或归属不符')
    def mark(self,s):
        x=self.call('premiumIndex',symbol=s)
        if abs(self.now()-int(x['time']))>12000: raise ValueError('标记价格过期')
        return float(x['markPrice'])

def ema(a,n):
    z=a[0]
    for v in a[1:]: z+=(v-z)*2/(n+1)
    return z

from concurrent.futures import ThreadPoolExecutor
import csv, threading
from collections import deque

def universe(info):
    return {m['symbol']:m for m in info['symbols'] if m.get('contractStatus',m.get('status'))=='TRADING'}

def eligible(group,m):
    return (group=='UM' and m['quoteAsset']==m['marginAsset']=='USDT'
            and m['contractType'] in ('PERPETUAL','TRADIFI_PERPETUAL'))

import strategies as strat

def metrics(one,five,quarter,rule=strat.Rule(),rank=0,pct=0):
    closes=[[r[4] for r in a] for a in (one,five,quarter)]
    a,b,c=closes
    fast,b9,b21,c9,c21=ema(a,9),ema(b,9),ema(b,21),ema(c,9),ema(c,21)
    rsi=strat.rsi(a)
    vol=sum(x[5] for x in one[-21:-1])
    ratio=20*one[-1][5]/vol if vol else 0
    atr=sum(max(x[2]-x[3],abs(x[2]-p[4]),abs(x[3]-p[4]))
            for p,x in zip(five[-15:-1],five[-14:]))/14
    gap=max(.006,1.25*atr/a[-1])
    score=min(ratio,5)+100*(abs(b9/b21-1)+abs(c9/c21-1))
    side=strat.decide(rule,rank,pct,one,fast,ema(a[:-1],9),(b[-1],b9,b21),(c[-1],c9,c21),ratio,gap)
    return dict(close=a[-1],ema9_1m=fast,rsi14_1m=rsi,volume_ratio=ratio,
                close_5m=b[-1],close_15m=c[-1],ema9_5m=b9,ema21_5m=b21,atr14_5m=atr,ema9_15m=c9,ema21_15m=c21,
                score=score,side=side,gap=gap)

def signal(*args):
    v=metrics(*args)
    if v['side']: return v['side'],v['gap']

def extend(old,one,n,end):
    # Only aggregate consecutive, fully closed one-minute candles.
    if not old: return
    period=n*60000
    start=int(old[-1][6])+1
    target=end//period*period
    if start>target or start<one[0][0]: return
    out=old.copy()
    for t in range(start,target,period):
        a=[x for x in one if t<=x[0]<t+period]
        if len(a)!=n: return
        out.append([t,a[0][1],max(x[2] for x in a),min(x[3] for x in a),
                    a[-1][4],sum(x[5] for x in a),t+period-1])
    return out[-79:]

import queue
class Session:
    def __init__(self):
        self.tiers=marketintel.Tiers()
        self.news=marketintel.News()
        self.commands=queue.Queue()
        self.progress=None
        self.prices={}
        self.pending=set()
        self.feed=quotes.Quotes()
        self.mark_cache={}
        self.signals={}
        self.funding={}
        self.mark_lock=threading.Lock()
        self.symbol_locks={}
    def paper_mark(self,api,s):
        value,_=self.feed.read(s,'mark')
        if value is not None:return value
        with self.mark_lock:
            lock=self.symbol_locks.setdefault(s,threading.Lock())
        with lock:
            item=self.mark_cache.get(s)
            if item and time.monotonic()-item[0]<1:
                if item[2]:raise item[2][0](item[2][1])
                return item[1]
            try:value=api.mark(s)
            except Exception as e:
                if isinstance(e,(urllib.error.URLError,TimeoutError,ConnectionError,ssl.SSLError,Reject,ValueError,Halt)):
                    self.mark_cache[s]=(time.monotonic(),None,(Halt if isinstance(e,Halt) else QuoteUnavailable,failure(e)))
                raise
            self.mark_cache[s]=(time.monotonic(),value,None)
            return value
    def prices_loop(self,api,stop):
        due=0
        while not stop.is_set():
            try:
                if not self.feed.wanted:
                    stop.wait(.5)
                    continue
                raw=api.call('v2/ticker/price')
                self.prices={r['symbol']:(float(r['price']),time.time()) for r in raw}
            except Halt:
                pause_path(api.mode).touch()
                logging.error('行情请求限频，已暂停新开仓')
                return
            except Exception:pass
            if self.feed.wanted and time.monotonic()>=due:
                due=time.monotonic()+20
                try:
                    data=api.call('premiumIndex')
                    self.funding={x['symbol']:x for x in data if x.get('symbol') in self.feed.wanted}
                    self.clock=api.now()/1000-time.time()
                except Halt:
                    pause_path(api.mode).touch()
                    logging.error('资金费率请求限频，已暂停新开仓')
                    return
                except Exception:pass
            stop.wait(5)

def funding_estimate(p,row,now):
    try:
        if not row or row['symbol']!=p['symbol'] or not -2<=now-int(row['time'])/1000<45:return None
        mark,rate,due=float(row['markPrice']),float(row['lastFundingRate']),int(row['nextFundingTime'])/1000
        value=-p['d']*float(p['q'])*mark*rate
        if due>now and mark>0 and math.isfinite(value):return rate,value,due
    except (TypeError,ValueError,KeyError,OverflowError):pass
    return None

def summary(events):
    done=[v['net'] for v in events if v.get('net') is not None]
    return sum(done),sum(v>0 for v in done)/len(done)*100 if done else None,len(done)

def update_quote(p,mark,row=None):
    q=float(p['q'])
    entry=float(p['entry'])
    margin=float((row or {}).get('positionInitialMargin') or 0) or entry*q/p['lev']
    pnl=float((row or {}).get('unRealizedProfit',p['d']*q*(mark-entry)))
    if row:
        for k in ('liquidationPrice','breakEvenPrice'):
            try:
                value=float(row.get(k,0))
                p[k]=value if math.isfinite(value) and value>0 else None
            except (ValueError,TypeError):p[k]=None
    p.update(mark=mark,margin_used=margin,pnl=pnl,roe=100*pnl/margin,quoted=time.time())

def trade_record(p,exit_price,net,reason):
    return dict(tag=p['tag'],symbol=p['symbol'],d=p['d'],q=p['q'],entry=p['entry'],
                opened=p.get('opened'),closed=time.time(),exit=exit_price,net=net,reason=reason,
                open_id=p.get('open_id'),exit_id=p.get('exit_id'))

def reconcile(api,r):
    if not r.get('open_id'):return False
    trades=api.auth('userTrades',symbol=r['symbol'],limit=1000)
    side='LONG' if r['d']==1 else 'SHORT'
    rows=sorted([x for x in trades if x['positionSide']==side and x['symbol']==r['symbol']],key=lambda t:int(t['id']))
    first=[x for x in rows if str(x['orderId'])==str(r['open_id'])]
    qty=D(r['q'])
    if sum(D(x['qty']) for x in first)!=qty:return False
    end=[]
    for x in rows:
        if int(x['id'])<=int(first[-1]['id']):continue
        if x['side']==first[0]['side']:return False
        if r.get('exit_id') and str(x['orderId'])!=str(r['exit_id']):return False
        end.append(x)
        if sum(D(t['qty']) for t in end)>=qty:break
    if sum(D(x['qty']) for x in end)!=qty:return False
    if any(x['commissionAsset']!='USDT' and D(x['commission'])!=0 for x in first+end):return False
    fees=sum(D(x['commission']) for x in first+end)
    r.update(exit=float(sum(D(x['price'])*D(x['qty']) for x in end)/qty),
             net=float(sum(D(x['realizedPnl']) for x in end)-fees),fees=float(fees),
             opened=int(first[0]['time'])/1000,closed=int(end[-1]['time'])/1000)
    return True

def append_record(st,record):
    history=st.setdefault('history',[])
    if not any(x['tag']==record['tag'] for x in history):history.append(record)

def notify(m,kind,p=None,detail=''):
    sink=getattr(m,'notice',None)
    if sink is None:return
    try:
        mode={'paper':'模拟','demo':'测试网','live':'实盘'}[m.mode]
        line=f'【{mode}】账户 {m.num:02d} · {kind}'
        if p:
            side='多' if p['d']==1 else '空'
            line+=f"\n{p['symbol']} {side} · 数量 {p['q']} · 开仓均价 {p['entry']}"
        sink(line+('\n'+detail if detail else ''))
    except Exception:logging.warning('未能生成通知')

def pause_path(mode):
    return ROOT/('PAUSE.paper' if mode=='paper' else 'PAUSE')

class QuoteUnavailable(Exception):pass

def paper_price(m,s):
    session=getattr(m,'session',None)
    try:
        price=session.paper_mark(m,s) if session else m.mark(s)
        if not math.isfinite(price) or price<=0:raise ValueError('invalid mark')
        return price
    except (urllib.error.URLError,TimeoutError,ConnectionError,ssl.SSLError,Reject,ValueError,QuoteUnavailable) as e:
        raise QuoteUnavailable(failure(e) if not isinstance(e,QuoteUnavailable) else str(e)) from None

def paper_close(m,p,mark,reason):
    fill=mark*(1-p['d']*.0005)
    change=float(p['q'])*(p['d']*(fill-p['entry'])-.0005*(fill+p['entry']))
    st=m.st
    remaining=[v for v in holdings(st) if v['tag']!=p['tag']]
    append_record(st,trade_record(p,fill,change,reason))
    settle(st,st['balance']+change)
    store_positions(st,remaining)
    save(m.file,st)
    notify(m,reason+"平仓",p,f"平仓价 {fill:.8g} · 净盈亏 {change:+.4f} U")

def manual(m,tag,expires,reason='手动'):
    p=next((x for x in holdings(m.st) if x['tag']==tag),None)
    if p is None and m.mode=='paper':
        logging.info('模拟账户 %02d 此仓位已关闭，忽略重复请求',m.num)
        return False
    if p is None or time.monotonic()>expires:raise Halt('仓位已变化或操作超时')
    if m.mode=='paper':
        price=paper_price(m,p['symbol'])
        if time.monotonic()>expires:raise Halt('手动平仓请求已过期')
        paper_close(m,p,price,reason)
        return
    if p['phase']!='protected' or p.get('manual_pending'):raise Halt('状态未确认，请到币安核查')
    row=owned(m,p)
    if not row or abs(D(row['positionAmt']))!=D(p['q']) or time.monotonic()>expires:raise Halt('交易所仓位变化或超时')
    if reason!='手动' and m.shutdown.is_set():return False
    p['manual_pending']=True
    p['exit_reason']=reason
    save(m.file,m.st)
    response=m.auth('order','POST',**params(p,True),type='MARKET',quantity=p['q'],
                    newOrderRespType='RESULT',newClientOrderId=p['tag']+'manual')
    if response.get('status')!='FILLED' or D(response['executedQty'])!=D(p['q']):raise Halt('手动平仓未确认')
    p['exit_id']=response['orderId']
    save(m.file,m.st)
    monitor(m,m.st)

def commands(session,team):
    while not session.commands.empty():
        file,tag,expiry=session.commands.get()
        m=None
        try:
            m=next(x for x in team if x.file==file)
            if manual(m,tag,expiry) is False:continue
            logging.info('账户 %d 手动平仓已处理，核对持仓与历史记录',m.num)
        except Exception as e:
            if m and m.mode=='paper':
                if not isinstance(e,(QuoteUnavailable,Halt)) or '限频' in str(e):pause_path('paper').touch()
                logging.warning('模拟账户 %02d 手动平仓未完成 · %s，请核查当前持仓',m.num,str(e) if isinstance(e,QuoteUnavailable) else failure(e))
                continue
            (ROOT/'PAUSE').touch()
            logging.error('平仓未确认，已暂停开仓，请核查交易所仓位和保护单 %s',failure(e))
        finally:session.pending.discard(tag)


from streamfeed import Feed as CandleFeed

class Scanner:
    def __init__(self,api):
        self.api=api
        self.cache={}
        self.times=deque()
        self.lock=threading.Lock()
        self.stop=threading.Event()
        self.early=False
        self.ai=False
        self.rule=strat.Rule()
        self.interest=marketintel.Interest()
        self.ranks={}
        self.short={}
        self.feed=CandleFeed(self.stop)
        self.wake=threading.Event()
        self.result=None
        self.failed=False
    def fetch(self,g,s,n,end):
        while True:
            if self.stop.is_set(): raise Halt('扫描停止')
            with self.lock:
                now=time.monotonic()
                while self.times and self.times[0]<now-60.1: self.times.popleft()
                interval=quota.spacing('dapi.binance.com' if g=='CM' else urllib.parse.urlsplit(getattr(self.api,'base','https://fapi.binance.com')).hostname)
                if not self.times or now-self.times[-1]>=interval:
                    self.times.append(now)
                    break
                delay=interval-(now-self.times[-1])
            self.stop.wait(max(.001,delay))
        data=self.api.call('klines',coin=g=='CM',symbol=s,interval=str(n)+'m',limit=79,endTime=end//(60000*n)*(60000*n)-1)
        a=[list(map(float,x[:7])) for x in data if x[6]<end]
        if len(a)<60: raise ValueError('history')
        if a[-1][6]+1!=end//(60000*n)*(60000*n) or any(y[0]-x[0]!=n*60000 for x,y in zip(a,a[1:])):
            raise ValueError('stale')
        return a
    def inspect(self,job):
        g,s,m,end=job
        row=dict(market=g,symbol=s,contract=m['contractType'],margin=m['marginAsset'],
                 eligible=eligible(g,m),end_ms=end,status='ok')
        try:
            key=(g,s)
            one=self.feed.roll(s,self.short.get(key),end)
            row['source']='WS' if one else 'REST'
            if not one:one=self.fetch(g,s,1,end)
            self.short[key]=one
            longer=[extend(old,one,n,end) or self.fetch(g,s,n,end)
                    for old,n in zip(self.cache.get(key,(None,None)),(5,15))]
            self.cache[key]=longer
            rank,pct=self.ranks.get(s,(0,0)) if row['eligible'] else (0,0)
            row.update(rank=rank,change24=pct if rank else '',strategy=strat.NAMES[self.rule.style])
            row.update(metrics(one,*longer,self.rule,rank,pct))
            if one[-1][5]<=0: row['side']=0
            elif row['eligible'] and hasattr(self,'session'):
                self.session.signals[s]=row
                study=getattr(self.session,'study',None)
                if study is not None and self.api.mode=='paper':
                    try:study.observe(s,one,end)
                    except Exception:
                        if study.strict:raise
                        study.status="写入失败，请检查本地数据库"
                if self.rule.news:
                    vote=self.session.news.vote(s,self.api.now()/1000)
                    row['news']={None:'缺数据',0:'中性',1:'利多',-1:'利空',2:'冲突'}[vote]
                else:vote=None
                if row['side']:
                    oi=self.interest.get(s,end) if self.rule.oi else None
                    if self.rule.oi:row['oi']='缺数据' if oi is None else f'{oi:+.3f}%'
                    if not strat.confirmed(self.rule,row['side'],oi,vote):
                        row.update(side=0,status='ok',filtered='未确认')
                    else:row['oi_value']=oi
        except Halt as exc:
            if str(exc)!='扫描停止':self.failure_reason=str(exc)
            self.stop.set()
            raise
        except Exception as e:
            row['status']=str(e) if isinstance(e,(Reject,ValueError)) else type(e).__name__
            if not row['status']: row['status']='invalid'
        return row
    def refresh_board(self,jobs,quotes):
        self.ranks={}
        symbols={s for g,s,m,_ in jobs if eligible(g,m)}
        if symbols:
            try:
                data=quotes.result()
                self.ranks=strat.board(data,symbols,self.api.now())
            except Halt:raise
            except Exception:pass
        if not self.ranks and self.rule.style:
            logging.warning('24h 榜单无有效数据，本轮信号停用')
    def screen(self,end,choices):
        study=getattr(getattr(self,'session',None),'study',None)
        if study and study.strict:
            if self.api.mode!='paper' or not self.ai:return []
            choices=[(row,meta) for row,meta in choices if study.decision(row['symbol'],row['side'],self.api.now()/1000)[0]]
        if not self.ai:return choices
        selected=[]
        for row,meta in choices[:5]:
            if self.stop.is_set() or not 0<=self.api.now()-end<55000:break
            try:
                if ai_check(self.api,row,end):
                    selected.append((dict(row,ai_end=end),meta))
            except Halt:raise
            except Exception as e:
                logging.warning('AI 模拟 · %s 数据不可用，跳过 %s',row['symbol'],type(e).__name__)
        if choices and not selected:logging.info('AI 未确认候选、样本不足或行情超时，本轮不开仓')
        return selected
    def publish_early(self,end,done,good,choices):
        if not choices or done<32 or good*10<done*9:return False
        if self.stop.is_set() or self.failed or not 0<=self.api.now()-end<55000:return False
        self.result=(end,self.screen(end,sorted(choices,key=lambda x:-x[0]['score'])))
        self.wake.set()
        logging.info('边扫边选 · 已检查 %d 个可交易合约，有效 %d，提交 %d 个候选，继续扫描',done,good,len(choices))
        return True
    def cycle(self,end):
        jobs=[]
        if self.stop.is_set(): return
        with ThreadPoolExecutor(max_workers=3) as meta:
            quotes=meta.submit(self.api.call,'v1/ticker/24hr')
            markets={g:meta.submit(self.api.call,'exchangeInfo',coin=g=='CM') for g in ('UM','CM')}
            for g,future in markets.items():
                jobs.extend((g,s,m,end) for s,m in universe(future.result()).items())
            self.refresh_board(jobs,quotes)
        if self.api.mode=='paper' and getattr(getattr(self,'session',None),'tiers',None):
            symbols={s for g,s,m,t in jobs if eligible(g,m)}
            study=getattr(self.session,"study",None)
            if study:study.markets(symbols)
            missing=sorted(s for s in symbols if not self.session.tiers.get(s,D(0)))
            if getattr(self.session.tiers,'pending',False):
                logging.info('全市场 %d · USDT 永续 %d · 首次同步档位中，未确认前跳过开仓',len(jobs),len(symbols))
            else:logging.info('全市场 %d · USDT 永续档位 %d/%d · 缺失或过期 %d %s',len(jobs),len(symbols)-len(missing),len(symbols),len(missing),' '.join(missing[:6]))
        if self.early:
            def priority(job):
                g,s,m,t=job
                rank,pct=self.ranks.get(s,(0,0))
                return (not eligible(g,m),abs(rank) if rank else 100000,-abs(pct))
            jobs.sort(key=priority)
        if getattr(self,'streaming',False):
            self.feed.subscribe({s for g,s,m,t in jobs})
        if not self.cache:logging.info("正在扫描 %d 个合约，首次加载需要几分钟",len(jobs))
        with ThreadPoolExecutor(max_workers=8) as workers:
            from concurrent.futures import as_completed
            session=getattr(self,'session',None)
            start=time.monotonic()
            if session:session.progress=(0,len(jobs),start,0)
            tasks={workers.submit(self.inspect,job):i for i,job in enumerate(jobs)}
            rows=[None]*len(jobs)
            choices=[]
            done=good=0
            published=False
            for count,f in enumerate(as_completed(tasks),1):
                index=tasks[f]
                row=rows[index]=f.result()
                if self.early and not published and row['eligible']:
                    done+=1
                    if row['status']=='ok':
                        good+=1
                        if row.get('side'):choices.append((row,jobs[index][2]))
                    published=self.publish_early(end,done,good,choices)
                if session:session.progress=(count,len(jobs),start,time.monotonic()-start)
        if not rows: raise ValueError('empty market')
        keys=list(dict.fromkeys(k for r in rows for k in r))
        path=ROOT/(self.api.mode+'_scan.csv')
        tmp=path.with_suffix('.tmp')
        with tmp.open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fieldnames=keys)
            w.writeheader()
            w.writerows(rows)
        try: tmp.replace(path)
        except PermissionError: logging.warning('请关闭 Excel 以便刷新扫描表')
        picks=[(r,j[2]) for r,j in zip(rows,jobs) if r.get('side') and r['eligible']]
        picks.sort(key=lambda item:-item[0]['score'])
        ok=sum(r['status']=='ok' for r in rows)
        logging.info('全市场 %d | 已算 %d | 推送 %d | 异常 %d | 信号 %d | 收盘后 %.2fs',
                     len(rows),ok,sum(r.get("source")=="WS" for r in rows),len(rows)-ok,len(picks),(self.api.now()-end)/1000)
        if published:
            if ok<len(rows)*.90:logging.warning('全轮覆盖低于 90%%，早期候选可能已成交，请检查仓位')
            return
        if ok<len(rows)*.90:
            logging.warning('未开仓 · 有效数据不足 90%%（%d/%d），检查网络或合约休市情况',ok,len(rows))
            picks=[]
        elif self.api.mode=='paper' and not self.early and not self.rule.style and self.api.now()-end>=55000:
            end,picks=self.recheck(rows,jobs)
        if not picks and ok>=len(rows)*.90:logging.info('未开仓 · 暂无符合所选策略的合约')
        self.result=(end,self.screen(end,picks))
        self.wake.set()
    def recheck(self,rows,jobs):
        now=self.api.now()
        if now%60000>=50000 or now%60000<1800:
            self.stop.wait(((60000-now%60000)%60000 if now%60000>=50000 else -now%60000)/1000+1.9)
        end=self.api.now()//60000*60000
        ranked=sorted([(r,j) for r,j in zip(rows,jobs) if r['eligible'] and r['status']=='ok'],
                      key=lambda x:(bool(x[0]['side']),x[0]['score']),reverse=True)
        jobs=[(*j[:3],end) for r,j in ranked[:24]]
        logging.info('模拟盘 · 整轮超时，重新获取 %d 个候选的已收盘 K 线',len(jobs))
        with ThreadPoolExecutor(max_workers=10) as w:
            fresh=list(w.map(self.inspect,jobs))
        picks=[(r,j[2]) for r,j in zip(fresh,jobs) if r.get('side') and r['status']=='ok']
        logging.info('模拟复核 · 最新信号 %d 个',len(picks))
        return end,sorted(picks,key=lambda x:-x[0]['score'])
    def loop(self):
        self.streaming=self.api.mode!="demo"
        prev=0
        while not self.stop.is_set():
            now=self.api.now()
            end=now//60000*60000
            if end<=prev or now-end<(900 if self.streaming and self.cache else 1800):
                self.stop.wait(.1)
                continue
            prev=end
            try: self.cycle(end)
            except Halt as exc:
                self.failure_reason=getattr(self,'failure_reason',str(exc))
                if self.failure_reason=="扫描停止": return
                self.failed=True
                logging.error('%s，暂停新开仓',self.failure_reason)
                return
            except Exception as e:
                logging.error('全市场扫描失败 %s，本轮不下单',failure(e))

def ai_check(api,row,end):
    if api.mode!='paper':raise Halt('AI 确认仅限本地模拟')
    import quant
    raw=api.call('klines',symbol=row['symbol'],interval='1m',limit=499,endTime=end-1)
    rows=quant.parse(raw,end,60000)
    if rows[-1][3]!=float(row['close']):return False
    stats=quant.evaluate(rows)[2]
    ok=quant.confirms(stats,row['side'])
    if stats:
        logging.info('AI 模拟 · %s %s · 上涨评分 %.1f · 验证 %.1f%% / 基准 %.1f%% · %s',
            row['symbol'],'多' if row['side']==1 else '空',stats[-1]*100,stats[2]*100,stats[3]*100,'通过' if ok else '跳过')
    return ok

def choose(api,budget,result,cfg=None):
    end,picks=result
    from collections import Counter
    reasons=Counter()
    for row,meta in picks:
        if not 0<=api.now()-end<55000:
            reasons['行情已超过55秒']+=1
            break
        s=row['symbol']
        study=getattr(getattr(api,'session',None),'study',None)
        if study and study.strict and (api.mode!='paper' or not cfg or not cfg.ai or not study.decision(s,row['side'],api.now()/1000)[0]):
            reasons['帖子未确认']+=1
            continue
        if cfg and (cfg.rule.oi or cfg.rule.news):
            vote=api.session.news.vote(s,api.now()/1000) if cfg.rule.news else None
            if not strat.confirmed(cfg.rule,row['side'],row.get('oi_value'),vote):
                reasons['OI 或快讯未确认']+=1
                continue
        if cfg and api.mode=='paper' and not api.session.tiers.get(s,D('0')):
            reasons['逐币杠杆档位缺失或过期']+=1
            continue
        if cfg and cfg.ai and (api.mode!='paper' or row.get('ai_end')!=end):
            reasons['AI 未确认本轮信号']+=1
            continue
        t=api.call('ticker/bookTicker',symbol=s)
        bid,ask=float(t['bidPrice']),float(t['askPrice'])
        if not 0<bid<=ask<=bid*1.001: reasons['点差过大']+=1; continue
        price=ask if row['side']==1 else bid
        if abs(price/row['close']-1)>.002: reasons['偏离收盘价']+=1; continue
        if api.mode=='paper': price*=1+row['side']*.0005
        if cfg and cfg.fixed:
            proto=dict(symbol=s,entry=price,d=row['side'],sizing=(meta,row['gap'],budget))
            if api.mode=='paper':
                try:
                    preview=dict(proto)
                    lv,mm=size_fixed(preview,cfg,api.session.tiers.levels(s))
                    if api.mode!='demo' and cfg.margin=='ISOLATED' and not isolated_ok(preview,lv,mm):
                        raise Halt('逐仓强平缓冲不足')
                except Halt as e:
                    reasons[str(e)]+=1
                    continue
            return proto
        p=plan(meta,price,row['side'],row['gap'],budget)
        if p:
            if cfg:
                f=next(x for x in meta['filters'] if x['filterType']=='PRICE_FILTER')
                p.update(type=cfg.kind,target=cfg.target,tick=f['tickSize'],
                         minPrice=f['minPrice'],maxPrice=f['maxPrice'])
                set_target(p)
                if api.mode=='paper':
                    tier=api.session.tiers.get(s,D(p['q'])*D(str(price)))
                    if not tier:
                        reasons['逐币杠杆档位缺失或过期']+=1
                        continue
                    if api.mode!='demo' and cfg.margin=='ISOLATED' and not isolated_ok(p,min(cfg.lev or tier[0],tier[0]),tier[1]):
                        reasons['逐仓强平缓冲不足']+=1
                        continue
            return p
        reasons['下单额、步长或风险限制']+=1
    if reasons:logging.info('未开仓 · '+' / '.join('%s %d 个'%(k,v) for k,v in reasons.items()))

def floor_step(x,k):
    return (D(str(x))//k)*k

def plan(meta,price,d,gap,risk):
    f={x['filterType']:x for x in meta['filters']}
    lot=[f['LOT_SIZE'],f['MARKET_LOT_SIZE']]
    step=max(D(x['stepSize']) for x in lot)
    tick=D(f['PRICE_FILTER']['tickSize'])
    q=floor_step(min(15,risk/(gap+.003))/price,step)
    if not q or any(not D(x['minQty'])<=q<=D(x['maxQty']) for x in lot): return
    if float(q)*price<float(f['MIN_NOTIONAL']['notional'])*1.02: return
    sl=floor_step(price*(1-d*gap),tick)
    tp=floor_step(price*(1+d*2*gap),tick)
    if not d*(price-float(sl))>0 or d*(float(tp)-price)<=0: return
    if float(q)*(abs(price-float(sl))+.0025*price)>risk: return
    return dict(symbol=meta['symbol'],d=d,q=format(q,'f'),sl=format(sl,'f'),tp=format(tp,'f'),
                entry=price,tag='jx'+uuid.uuid4().hex[:18],phase='pending')

def save(file,state):
    temp=file.with_suffix('.tmp')
    with temp.open('w',encoding='utf8') as h:
        json.dump(state,h)
        h.flush()
        os.fsync(h.fileno())
    for attempt in range(5):
        try:
            temp.replace(file)
            break
        except PermissionError:
            if attempt==4:raise
            time.sleep(.025*(attempt+1))

def holdings(st):
    return ([st['pos']] if st.get('pos') else [])+st.get('additional',[])

def store_positions(st,items):
    st.update(pos=items[0] if items else None,additional=items[1:])

def reserved(st):
    return sum(float(p['q'])*(abs(float(p['entry'])-float(p['sl']))+.003*float(p['entry'])) for p in holdings(st))

def streak_blocked(st,mode):
    return mode not in ('demo','paper') and (st.get('streak_stop',False) or st['losses']>=10)

def risk(st,cfg=None,mode='live'):
    cfg=cfg or Settings()
    if mode in ("demo","paper"):return max(cfg.budget,1.0)
    if streak_blocked(st,mode):return 0.
    used=reserved(st)
    remaining=cfg.day_limit-max(0,st['start']-st['balance'])-used
    return max(0.,min(cfg.budget,remaining,st['balance']-used))

def rollover(st):
    day=today()
    if st.get('day',day)!=day:st.update(day=day,start=st['balance'],losses=0,streak_stop=False)

def settle(st,balance):
    rollover(st)
    pnl=balance-st['balance']
    st.update(balance=balance,losses=st['losses']+1 if pnl<0 else 0,
              pos=None,cool=time.time()+60)
    if st["losses"]>=10:st["streak_stop"]=True
    logging.info('平仓 %+.4f U | 余额 %.4f U',pnl,balance)

def paper_result(p,mark):
    d=p['d']
    if d*(mark-float(p['sl']))<=0 or d*(mark-float(p['tp']))>=0:
        fill=mark*(1-d*.0005)
        return float(p['q'])*(d*(fill-p['entry'])-.0005*(fill+p['entry']))

def params(p,close=False):
    return dict(symbol=p['symbol'],positionSide='LONG' if p['d']==1 else 'SHORT',
                side='BUY' if (p['d']==1)!=close else 'SELL')

def owned(api,p):
    rows=[r for r in api.positions() if r["symbol"]==p["symbol"]]
    if not rows: return None
    if len(rows)!=1 or rows[0]['symbol']!=p['symbol'] or rows[0]['positionSide']!=params(p)['positionSide']:
        raise Halt('仓位不匹配，需人工检查')
    if abs(D(rows[0]['positionAmt']))>D(p['q']): raise Halt('仓位超过预期，需检查')
    return rows[0]

def emergency(api,p):
    row=owned(api,p)
    if row:
        api.auth('order','POST',**params(p,True),type='MARKET',
                 quantity=format(abs(D(row['positionAmt'])),'f'),newOrderRespType='RESULT',
                 newClientOrderId=p['tag']+'exit')
        notify(api,'已请求紧急平仓，请核对成交及剩余挂单',p)
        logging.warning('已请求紧急平仓，请核对成交及剩余挂单')
    raise Halt('交易状态异常，禁止再入场。立即在币安检查持仓、成交和条件单')

def guards(api,p):
    return [o for o in api.auth('openAlgoOrders',symbol=p['symbol'])
            if o['clientAlgoId'] in (p['tag']+'sl',p['tag']+'tp')]

def setup(api,p):
    s=p['symbol']
    try: api.auth('marginType','POST',symbol=s,marginType=p.get('margin','ISOLATED'))
    except Reject as exc:
        if exc.args!=(-4046,): raise
    if int(api.auth('leverage','POST',symbol=s,leverage=p.get('lev',3))['leverage'])!=p.get('lev',3):
        raise Halt('杠杆不匹配')

def enter(api,p,prepared=False):
    if not prepared:setup(api,p)
    s=p['symbol']
    if abs(api.mark(s)/p['entry']-1)>.0015: raise Halt('价格变化过大，未开仓')
    try:
        res=api.auth('order','POST',**params(p),quantity=p['q'],type='MARKET',
                     newClientOrderId=p['tag'],newOrderRespType='RESULT')
        if res['status']!='FILLED' or D(res['executedQty'])!=D(p['q']): raise Halt('成交异常')
        avg=float(res['avgPrice'])
        if abs(avg/p['entry']-1)>.002: raise Halt('滑点过大')
        p.update(entry=avg,open_id=res.get('orderId'))
        if 'type' in p:set_target(p)
        for k,typ in [('sl','STOP_MARKET'),('tp','TAKE_PROFIT_MARKET')]:
            api.auth('algoOrder','POST',**params(p,True),algoType='CONDITIONAL',
                     type=typ,triggerPrice=p[k],workingType='MARK_PRICE',
                     closePosition='true',clientAlgoId=p['tag']+k)
        if len(guards(api,p))!=2: raise Halt('保护单未确认')
        p['phase']='protected'
    except BaseException as exc:
        logging.error('账户 %s 开仓或保护单状态异常 · %s，尝试核对并紧急平仓',getattr(api,'num','—'),failure(exc))
        time.sleep(1)
        emergency(api,p)

def monitor(api,st):
    items=holdings(st)
    if not items:return
    if api.mode=='paper':
        gaps=set()
        for p in items:
            try:mark=paper_price(api,p['symbol'])
            except QuoteUnavailable as e:
                gaps.add(p['symbol'])
                if p['symbol'] not in getattr(api,'quote_gaps',set()):
                    logging.warning('模拟账户 %02d · %s 标记价暂不可用 · %s，保留持仓，等待重试',api.num,p['symbol'],e)
                continue
            update_quote(p,mark)
            if paper_result(p,mark) is not None:
                paper_close(api,p,mark,'止盈' if p['d']*(mark-float(p['tp']))>=0 else '止损')
        api.quote_gaps=gaps
        save(api.file,st)
        return
    positions=api.positions()
    closed=[]
    failures=[]
    for p in items:
        if p['phase']!='protected':
            failures.append(p['symbol'])
            continue
        try:
            rows=[r for r in positions if r['symbol']==p['symbol']]
            if rows:
                if len(rows)!=1 or rows[0]['positionSide']!=params(p)['positionSide'] or abs(D(rows[0]['positionAmt']))!=D(p['q']):
                    raise Halt('持仓不一致')
                if p.get('manual_pending'):raise Halt('平仓状态未核实')
                if len(guards(api,p))!=2:emergency(api,p)
                if rows[0].get('markPrice'):update_quote(p,float(rows[0]['markPrice']),rows[0])
                continue
            time.sleep(.4)
            if owned(api,p):raise Halt('持仓状态不一致')
            for o in guards(api,p):
                api.auth('algoOrder','DELETE',algoId=o['algoId'])
            closed.append(p)
        except Exception as e:
            logging.error('账户 %02d · %s 保护单核对异常 · %s',api.num,p['symbol'],failure(e))
            failures.append(p['symbol'])
    if closed:
        balance,free=api.balance()
        remaining=[p for p in items if p not in closed]
        for p in closed:
            rec=trade_record(p,None,None,p.get('exit_reason','手动') if p.get('exit_id') else '已平仓')
            append_record(st,rec)
        settle(st,balance)
        store_positions(st,remaining)
        st.update(wallet=balance,free=free,updated=time.time())
        save(api.file,st)
        for item in closed:
            notify(api,item.get('exit_reason','手动')+'平仓' if item.get('exit_id') else '已平仓',item,'成交明细请在币安核对')
    save(api.file,st)
    if failures:raise Halt('请核查仓位和保护单 '+','.join(failures))

from dataclasses import dataclass
@dataclass(frozen=True)
class Settings:
    margin:str='ISOLATED'
    lev:int=3
    kind:str='auto'
    target:float=0
    daily:float=0
    slots:int=1
    budget:float=.25
    day_limit:float=1.
    rule:strat.Rule=strat.Rule()
    early:bool=False
    exit_minutes:int=0
    fixed:float=0
    ai:bool=False
    def __post_init__(self):
        if not math.isfinite(self.fixed) or self.fixed<0:raise ValueError("每仓保证金须为正数，留空自动")
        if self.exit_minutes not in (0,15,30,60,120):raise ValueError('离场时间无效')
        if type(self.slots)!=int or not 1<=self.slots<=10:raise ValueError('持仓上限应为 1 至 10')
        if not (0<self.budget<=self.day_limit and math.isfinite(self.day_limit)):raise ValueError('需满足 0 < 单笔风险 ≤ 每日亏损预算')
        if self.margin not in ('ISOLATED','CROSSED') or type(self.lev)!=int or not 0<=self.lev<=125:raise ValueError('倍数或仓位无效')
        if self.kind not in ('auto','pct','usdt') or not math.isfinite(self.target) or self.target<0:raise ValueError('止盈无效')
        if self.kind!='auto' and self.target<=0:raise ValueError('止盈必须大于零')
        if self.kind=='pct' and self.target>=100:raise ValueError('价格幅度应小于100%')
        if not math.isfinite(self.daily) or self.daily<0:raise ValueError('日盈利目标不能为负数')

def set_target(p):
    if p['type']=='auto':return
    avg=D(str(p['entry']))
    amount=D(str(p['target']))
    dist=amount/D(p['q']) if p['type']=='usdt' else avg*amount/100
    tick=D(p['tick'])
    value=avg+p['d']*dist
    if value<=0: raise ValueError('目标价格无效')
    target=floor_step(value,tick)
    if p['d']==1 and target<value:target+=tick
    if not D(p['minPrice'])<=target<=D(p['maxPrice']) or target<=0:raise ValueError('目标超出价格限制')
    p['tp']=format(target,'f')

def isolated_ok(p,lev,mm):
    return abs(float(p['sl'])/p['entry']-1)+mm+.003<1/lev

def size_fixed(p,cfg,levels):
    meta,gap,budget=p.pop('sizing')
    f={x['filterType']:x for x in meta['filters']}
    lots=[f['LOT_SIZE'],f['MARKET_LOT_SIZE']]
    step=max(D(x['stepSize']) for x in lots)
    tick=D(f['PRICE_FILTER']['tickSize'])
    price=D(str(p['entry']))
    target=D(str(cfg.fixed))
    if not levels or step<=0 or tick<=0 or price<=0:raise Halt('保证金计算缺少有效档位或步长')
    # Select the highest valid leverage for this account and rounded order.
    for lev in range(min(cfg.lev or levels[0][2],levels[0][2]),0,-1):
        qty=floor_step(target*lev/price,step)
        amount=price*qty
        found=[b for b in levels if b[0]<=amount<b[1] and lev<=b[2]]
        if len(found)==1:break
    else:raise Halt('保证金与杠杆档位不匹配')
    if qty<=0 or any(not D(x['minQty'])<=qty<=D(x['maxQty']) for x in lots):
        raise Halt('每仓保证金对应数量超出交易所范围')
    if amount<D(f['MIN_NOTIONAL']['notional'])*D('1.02'):raise Halt('每仓保证金对应名义金额低于开仓门槛')
    d=p['d']
    distance=D(str(gap))
    sl=floor_step(price*(1-d*distance),tick)
    tp=floor_step(price*(1+d*2*distance),tick)
    if sl<=0 or d*(price-sl)<=0:raise Halt('止损精度不足')
    need=qty*(abs(price-sl)+D('.003')*price)
    if need>D(str(budget)):
        raise Halt(f'固定保证金预计风险 {need:.5f} U 超过可用预算 {budget:.5f} U')
    pf=f['PRICE_FILTER']
    p.update(q=format(qty,'f'),sl=format(sl,'f'),tp=format(tp,'f'),phase='pending',
             type=cfg.kind,target=cfg.target,tick=pf['tickSize'],minPrice=pf['minPrice'],maxPrice=pf['maxPrice'])
    set_target(p)
    if not D(p['minPrice'])<=sl<=D(p['maxPrice']) or not D(p['minPrice'])<=D(p['tp'])<=D(p['maxPrice']) or d*(D(p['tp'])-price)<=0:
        raise Halt('止盈止损超出交易所价格范围')
    return lev,found[0][3]

def configure(api,p,cfg):
    held=holdings(api.st)
    if (api.mode not in ("demo","paper") and len(held)>=cfg.slots) or any(t['symbol']==p['symbol'] for t in held):raise Halt('已达持仓上限或重复合约')
    free=api.st['balance']-sum(float(t['q'])*t['entry']*(1/t['lev']+.003) for t in held)
    if api.mode=='paper':
        levels=api.session.tiers.levels(p['symbol'])
    else:
        api.sync()
        api.clean()
        balance,free=api.balance()
        if abs(api.st['balance']-balance)>.01:raise Halt('账户余额发生变化')
        rows=api.auth('leverageBracket',symbol=p['symbol'])
        if isinstance(rows,dict):rows=[rows]
        levels=sorted((D(str(b['notionalFloor'])),D(str(b['notionalCap'])),int(b['initialLeverage']),float(b['maintMarginRatio']))
                     for x in rows if x['symbol']==p['symbol'] for b in x['brackets'])
    if not levels:raise Halt('缺少有效逐币档位')
    for i,(lo,hi,limit,mm) in enumerate(levels):
        if not math.isfinite(lo) or not math.isfinite(hi) or not 0<=lo<hi or not 1<=limit<=1000 or not 0<=mm<1 or (i and lo<levels[i-1][1]):
            raise Halt('杠杆档位异常')
    if cfg.fixed:
        if api.mode in ('demo','paper'):p['sizing']=(*p['sizing'][:2],float('inf'))
        lev,mm=size_fixed(p,cfg,levels)
    else:
        amount=D(p['q'])*D(str(p['entry']))
        matches=[b for b in levels if b[0]<=amount<b[1]]
        if len(matches)!=1:raise Halt('无法确定唯一杠杆档位')
        maximum,mm=matches[0][2:]
        lev=min(cfg.lev or maximum,maximum)
    amount=float(p['q'])*p['entry']
    logging.info('%s · 账户 %02d · %d× · 名义 %.5f U · 预计初始保证金 %.5f U',p['symbol'],getattr(api,'num',0),lev,amount,amount/lev)
    p.update(margin=cfg.margin,lev=lev)
    if api.mode=='paper':
        p['paper_mm']=float(mm)
        return True
    if not math.isfinite(free) or free<float(p['q'])*p['entry']*(1/lev+.003):raise Halt('可用保证金不足')
    if api.mode!='demo' and cfg.margin=='ISOLATED' and not isolated_ok(p,lev,mm):
        raise Halt('逐仓止损距离超出估算强平缓冲，跳过')
    if api.mode!='paper':setup(api,p)
    return True

def ready(st,cfg,mode="live"):
    if mode in ("demo","paper"):return True
    return (len(holdings(st))<cfg.slots and risk(st,cfg,mode)>0 and time.time()>=st['cool']
            and (not cfg.daily or st['balance']-st['start']+1e-9<cfg.daily))

def batch(pool,team,fn,stage="操作"):
    tasks=[pool.submit(fn,m) for m in team]
    ok=True
    for m,f in zip(team,tasks):
        try:f.result()
        except Exception as e:
            mode={'paper':'模拟','demo':'测试网','live':'实盘'}.get(m.mode,'账户')
            tip='模拟状态待核对，未向币安下单' if m.mode=='paper' else '核对持仓、成交、普通挂单及条件单'
            logging.error('%s · 账户 %02d · %s异常 · %s · %s',mode,m.num,stage,failure(e),tip)
            if stage in ('提交订单','开仓预检','同步余额') or not pause_path(m.mode).exists():
                notify(m,stage+'异常',detail=diagnosis(e)+' · '+tip)
            ok=False
    return ok

def send(m,p):
    p['opened']=time.time()
    p['style']=getattr(m,'style',0)
    store_positions(m.st,holdings(m.st)+[p])
    save(m.file,m.st)
    if m.mode!='paper':enter(m,p,True)
    else:p['phase']='paper'
    save(m.file,m.st)
    if p.get('phase') in ('protected','paper'):
        notify(m,'开仓',p,f"止盈 {p['tp']} · 止损 {p['sl']}")
    if m.mode!='paper':
        b,free=m.balance()
        m.st.update(balance=b,wallet=b,free=free,updated=time.time())
    save(m.file,m.st)
    logging.info('账户 %d 已开 %s %s %s %sx | 止盈 %s 止损 %s',m.num,p['symbol'],'多' if p['d']==1 else '空',p['margin'],p['lev'],p['tp'],p['sl'])

def execute(pool,team,proto,cfg,cancel):
    study=getattr(getattr(team[0],'session',None),'study',None)
    if study and study.strict:
        if not cfg.ai or any(m.mode!='paper' for m in team):return
        if not study.decision(proto['symbol'],proto['d'],team[0].now()/1000)[0]:return
    orders={m:dict(proto,tag='jx'+uuid.uuid4().hex[:18]) for m in team}
    if any((getattr(m,"mode","live") not in ("paper","demo") and len(holdings(m.st))>=cfg.slots) or any(x['symbol']==proto['symbol'] for x in holdings(m.st)) for m in team):return
    if any('start' in m.st and not ready(m.st,cfg,m.mode) for m in team):return
    if not batch(pool,team,lambda m:configure(m,orders[m],cfg),"开仓预检"):return
    if cfg.rule.news:
        vote=team[0].session.news.vote(proto['symbol'],team[0].now()/1000)
        if vote!=proto['d'] and (cfg.rule.news==2 or vote!=0):
            logging.info('快讯方向变化或过期，取消开仓')
            return
    if cancel():
        logging.info('未开仓 · 预检后信号过期或已暂停')
        return
    if not batch(pool,team,lambda m:send(m,orders[m]),"提交订单"):
        pause_path(team[0].mode).touch()
        notify(team[0],'全组暂停 · 可能部分成交，请逐户核查持仓及保护单')
        logging.error('可能部分成交，已暂停全部新开仓。必须逐户核对，未自动回滚。')

def exit_signal(p,row,minutes,style,now,server_ms):
    if not minutes or not row or not p.get('opened') or now-p['opened']<60*minutes:return False
    if row.get('symbol')!=p['symbol'] or row.get('status')!='ok' or not row.get('eligible'):return False
    if not 0<=server_ms-row['end_ms']<55000 or row['end_ms']<=p['opened']*1000:return False
    d=p['d']
    def reversed_trend(n):
        return d*row['close_'+n]<d*row['ema9_'+n]<d*row['ema21_'+n]
    if not reversed_trend('5m'):return False
    if style in (4,6,7):return True
    if style==3:return d*(row['rsi14_1m']-50)<0
    return reversed_trend('15m')

def check(m):
    monitor(m,m.st)
    if getattr(m,'exit_minutes',0) and not m.shutdown.is_set():
        for pos in holdings(m.st):
            symbol=pos['symbol']
            if pos['tag'] in m.session.pending or symbol in getattr(m,'quote_gaps',()):continue
            row=m.session.signals.get(symbol)
            if not exit_signal(pos,row,m.exit_minutes,pos.get('style',m.style),time.time(),m.now()):continue
            if m.shutdown.is_set():break
            logging.info('账户 %02d · %s 达到 %d 分钟且趋势反向，申请策略平仓',m.num,symbol,m.exit_minutes)
            try:
                remaining=(row['end_ms']+55000-m.now())/1000
                if remaining<=0:continue
                manual(m,pos['tag'],time.monotonic()+min(10,remaining),'趋势反转')
            except QuoteUnavailable:
                if m.mode!='paper':raise
                m.quote_gaps.add(symbol)
            break
    if not m.st['pos']:save(m.file,m.st)

def run(mode,keys=None,stop=None,cfg=None,report=None,session=None):
    stop=stop or threading.Event()
    if cfg and cfg.ai and mode!='paper':raise Halt('AI 确认仅限本地模拟')
    if mode not in ('live','demo','paper') or not keys:raise Halt('缺少账户')
    with socket.socket() as lock:
        lock.bind(('127.0.0.1',49371))
        team=[]
        for i,k in enumerate(keys,1):
            m=API(mode,k)
            m.num=i
            m.exit_minutes=(cfg or Settings()).exit_minutes
            m.style=(cfg or Settings()).rule.style
            m.shutdown=stop
            m.notice=getattr(session,'notice',None)
            if team and mode=='paper':m.offset=team[0].offset
            else:m.sync()
            if mode=='paper':b,alias=LIMIT,'paper'+str(i)
            else:
                b,free=m.balance()
                logging.info('账户 %d · USDT 钱包 %.4f  可用 %.4f',i,b,free)
                alias=m.alias
                if not alias:raise Halt('无法识别账户')
            ident=hashlib.sha256(alias.encode()).hexdigest()[:20]
            m.file=ROOT/(mode+'_'+ident+'.json')
            if any(m.file==x.file for x in team):raise Halt('同一账户不能重复加入')
            if m.file.exists():
                m.st=json.loads(m.file.read_text())
                if mode=="paper":paper_capital(m.st)
                if m.st.get('history') and m.st['cool']>time.time():
                    closed=max((r.get('closed') or 0 for r in m.st['history']),default=0)
                    if closed and abs(m.st['cool']-closed-900)<5:m.st['cool']=closed+60
            else:
                if mode=='live' and b>50.01:raise Halt('每户首次实盘余额限50 U')
                m.st=dict(day=today(),start=b,balance=b,pos=None,cool=0,losses=0,minute=0)
            if mode=='paper':m.st['paper_capital']=LIMIT
            if mode!='paper':
                if m.st['pos']:
                    if any(p['phase']!='protected' for p in holdings(m.st)):(ROOT/'PAUSE').touch()
                else:
                    m.clean()
                    if abs(m.st['balance']-b)>.01:raise Halt('余额变动，请核实账户')
            if mode!='paper':m.st.update(wallet=b,free=free,updated=time.time())
            save(m.file,m.st)
            team.append(m)
        if report:report([m.file for m in team])
        scanner=Scanner(team[0])
        scanner.rule=(cfg or Settings()).rule
        scanner.ai=bool(cfg and cfg.ai)
        scanner.early=bool(cfg and cfg.early)
        logging.info('本次策略 · %s',strat.NAMES[scanner.rule.style]+(' · AI 确认模拟' if cfg and cfg.ai else ''))
        scanner.session=session or Session()
        for m in team:m.session=scanner.session
        if mode=='paper':
            threading.Thread(target=scanner.session.tiers.run,args=(scanner.stop,getattr(scanner.session,'tier_keys',None)),daemon=True).start()
        if scanner.rule.news:scanner.session.news.start(scanner.stop,getattr(scanner.session,'feeds',{}))
        threading.Thread(target=scanner.session.feed.run,args=(team[0],scanner.stop),daemon=True).start()
        prices=threading.Thread(target=scanner.session.prices_loop,args=(team[0],scanner.stop),daemon=True)
        prices.start()
        thread=threading.Thread(target=scanner.loop,daemon=True)
        thread.start()
        try:
            with ThreadPoolExecutor(max_workers=len(team)) as pool:
                drive(team,pool,scanner,stop,cfg or Settings())
        finally:
            scanner.stop.set()
            thread.join()
            prices.join()
            for m in team:m.key=m.secret=None

def drive(team,pool,scanner,stop,cfg):
    api=team[0]
    last=0
    refresh_at=time.monotonic()+30
    next_watch=0
    sync_trades=0
    pause=pause_path(api.mode)
    while not stop.is_set():
        commands(scanner.session,team)
        if api.mode!='paper' and time.monotonic()>=sync_trades:
            for m in team:
                records=[r for r in m.st.get('history',[]) if r['net'] is None and r.get('open_id') and r.get('attempts',0)<10]
                if records:
                    rec=records[-1]
                    rec['attempts']=rec.get('attempts',0)+1
                    try:reconcile(m,rec)
                    except Exception:logging.warning('成交明细暂未同步，请核查交易所')
                    save(m.file,m.st)
            sync_trades=time.monotonic()+15
        if api.mode!='paper' and time.monotonic()>=refresh_at:
            def sync_balance(m):
                b,free=m.balance()
                m.st.update(wallet=b,free=free,updated=time.time())
                save(m.file,m.st)
            if not batch(pool,team,sync_balance,"同步余额"):pause.touch()
            refresh_at=time.monotonic()+30
        active=[m for m in team if holdings(m.st)]
        scanner.session.feed.watch(p['symbol'] for m in active for p in holdings(m.st))
        if active and time.monotonic()>=next_watch:
            if not batch(pool,active,check,"持仓检查"):
                if not pause.exists():
                    notify(team[0],'模拟状态异常，已暂停模拟开仓，请核查日志' if api.mode=='paper' else '全组暂停 · 持仓管理异常，请立即核查')
                pause.touch()
            next_watch=time.monotonic()+(1 if api.mode=='paper' else 4)
            sync_trades=min(sync_trades,time.monotonic()+2) if any(m.st.get("history") and m.st["history"][-1]["net"] is None for m in active) else sync_trades
        if api.mode=='paper':
            blocked=any(getattr(m,'quote_gaps',set()).intersection(p['symbol'] for p in holdings(m.st)) for m in active)
            if blocked!=getattr(scanner.session,'quote_wait',False):
                scanner.session.quote_wait=blocked
                text='模拟行情缺失，暂缓新开仓，继续检查其他仓位' if blocked else '模拟行情恢复或缺价仓位已关闭，解除行情等待'
                logging.info(text)
                notify(api,text)
            if blocked:
                stop.wait(.2)
                continue
        if scanner.failed and active:
            pause.touch()
            stop.wait(1)
            continue
        result=scanner.result
        if scanner.failed:raise Halt(getattr(scanner,'failure_reason','行情扫描已停止，请检查限频'))
        if not result or result[0]<=last:
            scanner.wake.wait(.2 if api.mode=='paper' else .5)
            scanner.wake.clear()
            continue
        last=result[0]
        if last//60000<=max(m.st['minute'] for m in team):continue
        for m in team:
            s=m.st
            rollover(s)
            s['minute']=last//60000
            save(m.file,s)
        if pause.exists() or not all(ready(m.st,cfg,m.mode) for m in team):
            why=['手动暂停'] if pause.exists() else []
            for m in team:
                v=m.st
                if v['cool']>time.time():why.append('冷却剩余 %d 秒'%math.ceil(v['cool']-time.time()))
                if len(holdings(v))>=cfg.slots:why.append('已达每户持仓上限')
                if risk(v,cfg,m.mode)<=0:
                    if streak_blocked(v,m.mode):why.append(f'账户 {m.num} 实盘连亏 10 次，次日北京时间零点后重评')
                    else:why.append(f"账户 {m.num} 风险不足 · 日限 {cfg.day_limit:g} U，日亏 {max(0,v['start']-v['balance']):.3f} U，持仓预留 {reserved(v):.3f} U，余额 {v['balance']:.3f} U")
                if cfg.daily and v['balance']-v['start']+1e-9>=cfg.daily:why.append('当日盈利已达标')
            logging.info('未开仓 · '+' / '.join(dict.fromkeys(why)))
            continue
        try:
            excluded={p['symbol'] for m in team for p in holdings(m.st)}
            options=[item for item in result[1] if item[0]['symbol'] not in excluded]
            if result[1] and not options:logging.info('候选合约已有持仓，跳过重复开仓')
            p=choose(api,min(risk(m.st,cfg,m.mode) for m in team),(last,options),cfg)
            if p:
                execute(pool,team,p,cfg,lambda:stop.is_set() or pause.exists() or api.now()-last>=55000 or scanner.failed)
        except (Reject,OSError,ValueError) as e:
            logging.warning('本轮跳过，检查行情及目标参数 %s',failure(e))

def read_balances(mode,keys):
    if mode not in ('live','demo'):raise Halt('请选择币安测试网或真实交易')
    results=[]
    aliases=set()
    for key in keys:
        api=API(mode,key)
        try:
            api.sync()
            wallet,free=api.balance()
            if not api.alias or api.alias in aliases:raise Halt('账户重复或无标识')
            aliases.add(api.alias)
            results.append((wallet,free))
        finally:api.key=api.secret=None
    return results

def rehearsal_checks():
    result=[]
    for n in (10,20,40,50,75):
        api=API('paper')
        api.st={'balance':50}
        order=dict(symbol='DEMO',entry=1,q='10',sl='.99')
        api.session=Session()
        api.session.tiers.snapshot=(time.time(),{'DEMO':[(D(0),D(500),n,.005)]})
        configure(api,order,Settings('CROSSED',125))
        if order['lev']!=n:raise Halt('杠杆自检未通过')
    result.append('模拟滑块 125× · 逐币 10 / 20 / 40 / 50 / 75 × 通过')
    row=dict(symbol='DEMO',time=2000000,nextFundingTime=2400000,markPrice='10',lastFundingRate='.001')
    pos=dict(symbol='DEMO',d=1,q='10',opened=100)
    if funding_estimate(pos,row,2000)[1]!=-.1 or funding_estimate(dict(pos,d=-1),row,2000)[1]!=.1:
        raise Halt('费率方向自检未通过')
    result.append('费率 +0.1% · 名义 100 U · 多付 0.1 / 空收 0.1 U')
    trend=dict(symbol='DEMO',status='ok',eligible=True,end_ms=1980000,close_5m=1,close_15m=1,
               ema9_5m=2,ema21_5m=3,ema9_15m=2,ema21_15m=3)
    if not exit_signal(pos,trend,30,0,2000,2000000) or exit_signal(pos,trend,60,0,2000,2000000):
        raise Halt('离场时间自检未通过')
    return result+['反转离场 · 达时触发 / 未达时保留 通过']

def rehearsal():
    # Independent synthetic candles. Never touches user state or any endpoint.
    reports=[]
    for d in (1,-1):
        bars=[]
        for i in range(79):
            v=1+i*d*.0005
            bars.append([i,v,v+.0002,v-.0002,v,45 if i==78 else 20,i])
        sig=signal(bars,bars,bars)
        if not sig or sig[0]!=d:raise Halt('指标自检未通过')
        meta=dict(symbol='DEMO',filters=[dict(filterType=t,minQty='1',maxQty='100000',stepSize='1')
            for t in ('LOT_SIZE','MARKET_LOT_SIZE')]+[dict(filterType='MIN_NOTIONAL',notional='5'),
            dict(filterType='PRICE_FILTER',tickSize='0.000001')])
        p=plan(meta,bars[-1][4],d,sig[1],.25)
        if not p:raise Halt('仓位自检失败')
        pnl=paper_result(p,float(p['tp' if d==1 else 'sl']))
        if pnl is None or d*pnl<=0:raise Halt('模拟平仓自检失败')
        reports.append('%s   入场 %.4f    %s   %+.4f U'%('多单' if d==1 else '空单',p['entry'],'止盈' if d==1 else '止损',pnl))
    return reports
