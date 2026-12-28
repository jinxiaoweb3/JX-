"""A disposable, public chart stream. No connection to order decisions."""
import json,time,math

def bar(msg,key):
    s,market,period,demo=key
    if msg.get('s')!=s or msg.get('e')!='kline':return
    k=msg['k']
    if k['i']!=period or k['s']!=s:return
    t=k['t']
    step=int(period[:-1])*60000
    if t%step or k['T']!=t+step-1:return
    o,h,l,c,v=map(float,(k[a] for a in 'ohlcv'))
    if not all(map(math.isfinite,(o,h,l,c,v))) or not 0<l<=min(o,c)<=max(o,c)<=h or v<0:return
    return [t,o,h,l,c,v,k['T']],int(msg['E']),k['x']

def merge(rows,b):
    if not rows or b[0]>rows[-1][6]+1:return False
    if b[0]==rows[-1][0]:
        if b[5]>=rows[-1][5]:rows[-1]=b
    elif b[0]==rows[-1][6]+1:
        rows.append(b)
        del rows[:-99]
    return True

def stream(key,stop,out):
    try:from websockets.sync.client import connect
    except ImportError:return
    s,market,period,demo=key
    if demo and market=='UM':return
    delay=1
    while not stop.is_set():
        try:
            with connect('wss://fstream.binance.com/market/stream',open_timeout=6,close_timeout=1) as ws:
                ws.send(json.dumps(dict(method='SUBSCRIBE',params=[s.lower()+'@kline_'+period],id=1)))
                heard=time.monotonic()
                while not stop.is_set():
                    try:raw=ws.recv(timeout=.5)
                    except TimeoutError:
                        if time.monotonic()-heard>20:raise
                        continue
                    data=bar(json.loads(raw).get('data',{}),key)
                    if data:
                        heard=time.monotonic()
                        delay=1
                        if out.full():raise ValueError('backlog')
                        out.put(data)
        except Exception:
            if stop.wait(delay):return
            delay=min(30,delay*2)
