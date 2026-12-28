"""Closed-bar decisions and signed ranks for eligible USDT perpetuals."""
from dataclasses import dataclass
import math

NAMES=('全市场突破','榜单突破','榜单回踩','榜单反转','增仓突破','均价收复','窄幅放量','快讯共振')
HELP=('5m 与 15m 均线同向，1m 放量突破前 N 根高低点。',
      '涨榜只多、跌榜只空。双周期趋势一致，1m 放量突破前 N 根。',
      '涨榜只多、跌榜只空。双周期趋势一致，1m 收盘重新穿过 EMA9。',
      '跌榜找多、涨榜找空。1m RSI 从极值区返回，收盘突破前 N 根，5m 同向确认。',
      '超短线 · 5m 趋势，1m 放量突破，要求 5m 未平仓量增长。',
      '短线 · 5m 与 15m 趋势同向，1m 收盘穿回 20 根滚动成交量加权均价。',
      '超短线 · 5m 同向，前 N 根 1m 高低区间不超过 1.2%，放量突破。',
      '事件 · 近 10 分钟同向快讯 + 5m 增仓 + 5m 趋势 + 1m 放量突破。需配置快讯。')
@dataclass(frozen=True)
class Rule:
    style:int=0
    top:int=20
    minimum:float=3
    volume:float=1.3
    lookback:int=5
    distance:float=1.5
    extreme:int=30
    direction:int=0
    oi:float=0
    news:int=0
    def __post_init__(self):
        if self.style in (4,7) and not self.oi:raise ValueError('请设置正数 OI 增幅')
        if self.style==7 and self.news!=2:raise ValueError('快讯共振需同向确认')
        for v,lo,hi in [(self.style,0,7),(self.top,1,200),(self.lookback,1,30),
                        (self.extreme,10,45),(self.direction,-1,1),(self.news,0,2)]:
            if type(v)!=int or not lo<=v<=hi:raise ValueError('整数参数超出范围')
        for v,lo,hi in [(self.oi,0,50),(self.minimum,0,1000),(self.volume,.5,20),(self.distance,.1,5)]:
            if type(v) not in (float,int) or not lo<=v<=hi:raise ValueError('数值参数超出范围')

PRESETS=(Rule(),Rule(1,20,5,1.6,8,1.2),Rule(2,30,3,1.1,5,1),Rule(3,15,6,1.5,2,1.5),
         Rule(4,40,2,1.5,3,1.2,oi=.3),Rule(5,50,2,1.15,5,1),
         Rule(6,60,1,1.8,8,1.2),Rule(7,100,0,1.4,3,1.5,oi=.2,news=2))

def board(tickers,symbols,now):
    changes={}
    for t in tickers:
        try:
            s=t['symbol']
            if s not in symbols or not -3000<=now-int(t['closeTime'])<=90000:continue
            pct=float(t['priceChangePercent'])
            if math.isfinite(pct):changes[s]=pct
        except (ValueError,KeyError,TypeError):continue
    if len(changes)<.9*len(symbols):return {}
    out={}
    for d in (1,-1):
        names=sorted((s for s in changes if d*changes[s]>0),key=lambda s:(-d*changes[s],s))
        for i,s in enumerate(names,1):out[s]=(d*i,changes[s])
    return out

def rsi(a):
    dif=[y-x for x,y in zip(a[-15:-1],a[-14:])]
    return 100*sum(max(0,x) for x in dif)/sum(map(abs,dif)) if any(dif) else 50

def decide(rule,rank,pct,one,fast,prev_fast,trend5,trend15,ratio,gap):
    a=[r[4] for r in one]
    if ratio<rule.volume or gap>.025 or abs(a[-1]/fast-1)>rule.distance/100:return 0
    if rule.style and (not rank or abs(rank)>rule.top or abs(pct)<rule.minimum):return 0
    for d in (1,-1):
        if rule.direction and rule.direction!=d:continue
        if rule.style and (rank*d>0)!=(rule.style!=3):continue
        if not d*trend5[0]>d*trend5[1]>d*trend5[2]:continue
        if rule.style in (0,1,2,5) and not d*trend15[0]>d*trend15[1]>d*trend15[2]:continue
        if rule.style==5:
            def vwap(rows):
                vol=sum(x[5] for x in rows)
                return sum((x[2]+x[3]+x[4])*x[5]/3 for x in rows)/vol if vol else math.nan
            if d*(a[-2]-vwap(one[-21:-1]))<=0<d*(a[-1]-vwap(one[-20:])):return d
            continue
        if rule.style==6:
            band=one[-rule.lookback-1:-1]
            if max(x[2] for x in band)/min(x[3] for x in band)-1>.012:continue
        if rule.style==2:
            if d*(a[-2]-prev_fast)<=0<d*(a[-1]-fast):return d
            continue
        if d*a[-1]<=max(d*r[2 if d==1 else 3] for r in one[-rule.lookback-1:-1]):continue
        if rule.style==3:
            old,new=rsi(a[:-1]),rsi(a)
            if d==1 and not old<=rule.extreme<new:continue
            if d==-1 and not old>=100-rule.extreme>new:continue
        return d
    return 0


def confirmed(rule,d,oi,vote):
    if rule.oi and (oi is None or not math.isfinite(oi) or oi<rule.oi):return False
    if rule.news==2:return vote==d
    if rule.news==1:return vote in (0,d)
    return True
