"""Only public prices. No position size, API key or order is sent to the stream."""
import json,math,time,logging,threading

class Quotes:
    def __init__(self):
        self.wanted=frozenset()
        self.data={}
        self.lock=threading.Lock()
        self.version=0
    def watch(self,symbols):
        names=frozenset(symbols)
        if names!=self.wanted:
            with self.lock:
                self.wanted=names
                self.data={k:v for k,v in self.data.items() if k[0] in names}
                self.version+=1
    def accept(self,msg,now):
        symbol=msg.get('s')
        kind={'markPriceUpdate':'mark','aggTrade':'last'}.get(msg.get('e'))
        if not kind or symbol not in self.wanted:return
        event=int(msg['E'])
        value=float(msg['p'])
        if not math.isfinite(value) or value<=0 or not -1000<=now-event<3000:return
        key=(symbol,kind)
        with self.lock:
            if symbol not in self.wanted or event<=self.data.get(key,(0,0,0))[1]:return
            self.data[key]=(value,event,time.time()-max(0,now-event)/1000)
            self.version+=1
    def read(self,s,kind):
        item=self.data.get((s,kind))
        if item and 0<=time.time()-item[2]<3:return item[0],item[2]
        return None,0
    def run(self,api,stop):
        host='demo-fstream.binance.com' if api.mode=='demo' else 'fstream.binance.com'
        try:from websockets.sync.client import connect
        except ImportError:return
        delay=1
        while not stop.is_set():
            names=self.wanted
            if not names:
                stop.wait(.15)
                continue
            try:
                topics=[s.lower()+suffix for s in sorted(names) for suffix in ('@aggTrade','@markPrice@1s')]
                with connect('wss://'+host+'/market/stream',open_timeout=5,close_timeout=1,max_queue=256) as ws:
                    ws.send(json.dumps(dict(method='SUBSCRIBE',params=topics,id=1)))
                    heard=time.monotonic()
                    while names==self.wanted and not stop.is_set():
                        try:raw=ws.recv(timeout=.25)
                        except TimeoutError:
                            if time.monotonic()-heard>8:raise
                            continue
                        msg=json.loads(raw)
                        if 'error' in msg or 'code' in msg:raise ValueError()
                        if 'data' in msg:
                            heard=time.monotonic()
                            self.accept(msg['data'],api.now())
                            delay=1
            except Exception:
                if stop.is_set():return
                logging.warning('持仓行情中断，使用快照并自动重连')
                stop.wait(delay)
                delay=min(delay*2,20)

def projection(p,feed,latest,now):
    # Never present updated prices against a stale/unverified private position.
    last,ts=feed.read(p['symbol'],'last')
    mark,mt=feed.read(p['symbol'],'mark')
    fallback,updated=latest.get(p['symbol'],(None,0))
    if last is None and 0<=now-updated<12:last,ts=fallback,updated
    age=now-p.get('quoted',0)
    ready=p.get('phase') in ('paper','protected') and not p.get('manual_pending')
    if not ready or age<0 or age>=15:return last,None,0,0
    if mark is None:mark,mt=p.get('mark'),p.get('quoted',0)
    if mark is None:return last,None,0,0
    return last,mark,mt,ts

def estimate(p,ref):
    q=float(p['q'])
    entry=float(p['entry'])
    margin=float(p.get('margin_used') or q*entry/p['lev'])
    pnl=p['d']*q*(ref-entry)
    return pnl,100*pnl/margin if margin>0 else None
