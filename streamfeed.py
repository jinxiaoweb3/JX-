"""Public futures streams. Only complete one-minute bars enter the scanner."""
import json,logging,math,threading,time

class Feed:
    def __init__(self,stop):
        self.stop=stop
        self.lock=threading.Lock()
        self.bars={}
        self.groups={}

    def accept(self,data,names):
        if data.get('e')!='kline' or data.get('s') not in names:return
        k=data['k']
        if k.get('x') is not True or k.get('i')!='1m' or k.get('s')!=data['s']:return
        t=k['t']
        if t%60000 or k['T']!=t+59999:return
        vals=[float(k[f]) for f in 'ohlcv']
        o,h,l,c,v=vals
        if not all(map(math.isfinite,vals)) or not 0<l<=min(o,c)<=max(o,c)<=h or v<0:return
        with self.lock:
            b=self.bars.setdefault(data['s'],{})
            b[t]=[t,*vals,k['T']]
            if len(b)>6:del b[min(b)]

    def roll(self,s,old,end):
        if not old:return
        start=int(old[-1][6])+1
        if not 0<end-start<=360000:return
        with self.lock:
            bars=self.bars.get(s,{})
            try:return (old+[bars[t] for t in range(start,end,60000)])[-79:]
            except KeyError:return

    def subscribe(self,symbols):
        wanted=tuple(sorted(symbols))
        if wanted==getattr(self,'wanted',None):return
        self.wanted=wanted
        try:from websockets.sync.client import connect
        except ImportError:
            logging.warning('未安装 websockets，继续用 REST 扫描')
            return
        groups={wanted[i:i+180] for i in range(0,len(wanted),180)}
        for names in set(self.groups)-groups:self.groups.pop(names).set()
        for names in groups-set(self.groups):
            quit=self.groups[names]=threading.Event()
            threading.Thread(target=self.listen,args=(connect,frozenset(names),quit),daemon=True).start()

    def listen(self,connect,names,quit):
        delay=2
        req=json.dumps(dict(method='SUBSCRIBE',params=[s.lower()+'@kline_1m' for s in names],id=1))
        while not self.stop.is_set() and not quit.is_set():
            try:
                with connect('wss://fstream.binance.com/market/stream',open_timeout=8,
                             close_timeout=1,max_queue=512,ping_interval=30) as ws:
                    ws.send(req)
                    last=time.monotonic()
                    while not self.stop.is_set() and not quit.is_set():
                        try:raw=ws.recv(timeout=1)
                        except TimeoutError:
                            if time.monotonic()-last>60:raise
                            continue
                        msg=json.loads(raw)
                        if 'code' in msg or 'error' in msg:raise ValueError()
                        if 'data' in msg:
                            last=time.monotonic()
                            delay=2
                            self.accept(msg['data'],names)
            except Exception:
                if self.stop.is_set() or quit.is_set():return
                logging.warning('行情推送中断 · %d 个合约将重连，缺口由 REST 补齐',len(names))
                self.stop.wait(delay)
                delay=min(delay*2,60)
