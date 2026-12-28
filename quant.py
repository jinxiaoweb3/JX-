"""Local research only. A sample sees exactly 80 closed bars up to its timestamp."""
import math

def avg(a):return sum(a)/len(a)
def sd(a):
    m=avg(a)
    return math.sqrt(avg([(x-m)**2 for x in a]))
def div(a,b,neutral=0):return a/b if b else neutral
def ema(xs,n,alpha=None):
    a=alpha or 2/(n+1)
    out=[xs[0]]
    for x in xs[1:]:out.append(out[-1]+a*(x-out[-1]))
    return out

def indicators(h,l,c):
    dif=[x-y for x,y in zip(ema(c,12),ema(c,26))]
    dea=ema(dif,9)
    tr=[];up=[];dn=[];pos=[];neg=[];k=d=50
    for i in range(1,len(c)):
        tr.append(max(h[i],c[i-1])-min(l[i],c[i-1]))
        a,b=h[i]-h[i-1],l[i-1]-l[i]
        up.append(max(0,a) if a>b else 0)
        dn.append(max(0,b) if b>a else 0)
        pos.append(max(0,c[i]-c[i-1]))
        neg.append(max(0,c[i-1]-c[i]))
        if i>=8:
            lo,hi=min(l[i-8:i+1]),max(h[i-8:i+1])
            k=(2*k+div(100*(c[i]-lo),hi-lo,50))/3
            d=(2*d+k)/3
    smooth=lambda a:ema(a,14,1/14)
    atr=smooth(tr)[-1]
    dx=[div(100*abs(a-b),a+b) for a,b in zip(smooth(up),smooth(dn))]
    rsi=[50]+[div(100*a,a+b,50) for a,b in zip(smooth(pos),smooth(neg))]
    typical=[(a+b+x)/3 for a,b,x in zip(h[-20:],l[-20:],c[-20:])]
    m=avg(typical)
    cci=div(typical[-1]-m,.015*avg([abs(v-m) for v in typical]))
    hi,lo=max(h[-14:]),min(l[-14:])
    wr=div(100*(c[-1]-hi),hi-lo,-50)
    mid=avg(c[-20:]);w=2*sd(c[-20:])
    return dict(DIF=dif[-1],DEA=dea[-1],MACD=2*(dif[-1]-dea[-1]),K=k,D=d,J=3*k-2*d,
                RSI=rsi[-1],ATR=atr,ADX=smooth(dx)[-1],CCI=cci,WR=wr,
                BOLL下=mid-w,BOLL中=mid,BOLL上=mid+w),rsi

def pivots(h,l):
    out=[]
    for i in range(2,len(h)-2):
        high=h[i]>max(h[i-2:i]+h[i+1:i+3])
        low=l[i]<min(l[i-2:i]+l[i+1:i+3])
        if high==low:continue
        s=1 if high else -1
        x=h[i] if high else l[i]
        if out and out[-1][1]==s:
            if s*(x-out[-1][2])<=0:continue
            out.pop()
        out.append((i,s,x))
    return out

def structures(p,c,rsi,a):
    tags=[]
    if len(p)<4:return tags
    highs=[x for _,s,x in p if s==1]
    lows=[x for _,s,x in p if s==-1]
    for sign,name in [(1,'上升'),(-1,'下降')]:
        if all(sign*(v[-1]-v[-2])>0 for v in (highs,lows)):tags.append('道氏'+name)
    # Project the last two confirmed trend lines to the current bar.
    def line(side):
        (i,_,x),(j,_,y)=[t for t in p if t[1]==side][-2:]
        slope=(y-x)/(j-i)
        return slope,y+slope*(len(c)-1-j)
    u,top=line(1);v,bot=line(-1)
    eps=.025*a
    if bot<top and len(p)>=5:
        if abs(u)<=eps and abs(v)<=eps:tags.append('矩形')
        elif u< -eps and v>eps:tags.append('对称三角')
        elif abs(u)<=eps and v>eps:tags.append('上升三角')
        elif abs(v)<=eps and u< -eps:tags.append('下降三角')
        elif u>eps and v< -eps:tags.append('扩散三角')
        elif u*v>0 and v-u>eps:tags.append('上升楔形' if u>0 else '下降楔形')
        elif u*v>0 and abs(u-v)<=eps and (c[-16]-c[-26])*u<0 and abs(c[-16]-c[-26])>3*a:tags.append('旗形')
        if v>0 and c[-2]>=bot-v and c[-1]<bot:tags.append('上升支撑破位')
        if u<0 and c[-2]<=top-u and c[-1]>top:tags.append('下降阻力突破')
        if v>0 and 0<=c[-1]-bot<.5*a and c[-1]>c[-2]:tags.append('支撑反弹')
        if u<0 and 0<=top-c[-1]<.5*a and c[-1]<c[-2]:tags.append('阻力回落')
    j,s,val=p[-1]
    end='顶' if s>0 else '底'
    x=[s*t[2] for t in p]
    if abs(x[-1]-x[-3])<.6*a and min(x[-1],x[-3])-x[-2]>a:tags.append('双重'+end)
    if x[-1]>x[-3] and s*(rsi[j]-rsi[p[-3][0]])<0:tags.append('RSI '+end+'背离')
    if len(x)<5:return tags
    if abs(x[-1]-x[-5])<.6*a and min(x[-1],x[-5])-max(x[-2],x[-4])>a:
        if x[-3]>max(x[-1],x[-5])+.6*a:tags.append('头肩'+end)
        if max(x[-5::2])-min(x[-5::2])<.6*a:tags.append('三重'+end)
    legs=[abs(b-z) for z,b in zip(x,x[1:])]
    if not all(legs):return tags
    xa,ab,bc,cd=legs[-4:]
    r,t,q,z=ab/xa,bc/ab,cd/bc,abs(x[-1]-x[-4])/xa
    for name,b1,b2,b3,b4 in [
        ('伽利',(.56,.67),(.35,.91),(1.1,1.72),(.73,.84)),
        ('蝙蝠',(.35,.53),(.35,.91),(1.55,2.7),(.83,.94)),
        ('蝴蝶',(.73,.84),(.35,.91),(1.55,2.7),(1.22,1.67)),
        ('螃蟹',(.35,.67),(.35,.91),(2.18,3.72),(1.55,1.68))]:
        if all(lo<=n<=hi for n,(lo,hi) in zip((r,t,q,z),(b1,b2,b3,b4))):tags.append('谐波'+name+end)
    if .35<=r<=.67 and 1.22<=abs(x[-2]-x[-5])/xa<=1.47 and .73<=div(cd,abs(x[-2]-x[-5]))<=.84:tags.append('谐波赛福'+end)
    if 1.1<=t<=1.67 and 1.55<=q<=2.3 and .84<=div(cd,abs(x[-2]-x[-5]))<=1.18:tags.append('谐波鲨鱼'+end)
    direction='上升' if s>0 else '下跌'
    def abc(b):
        f,g=b[1]/b[0],b[2]/b[0]
        if .2<=f<.9 and g>f:return '锯齿'
        if .9<=f<=1.05 and .85<=g<=1.2:return '规则平台'
        if 1.05<f<=1.5:return '扩散平台' if g>f else '顺势平台'
    form=abc(legs[-3:])
    if form and xa>ab:tags.append(direction+'ABC '+form)
    if form and len(legs)>=7 and abc(legs[-7:-4])==form:tags.append('双锯齿' if form=='锯齿' else '双平台')
    if len(x)>=6:
        if x[-6]<x[-4]<x[-5]<x[-2]<x[-3]<x[-1] and legs[-3]>=min(legs[-5],legs[-1]):tags.append(direction+'五浪')
        if len(x)>=10 and all(b>z for z,b in zip(x[-10:-2],x[-8:])):tags.append(direction+'九浪结构')
        # Simplified Chan proxies, with three overlapping legs then departure.
        buy='买' if s<0 else '卖'
        zone=x[-6:-2]
        lower=max(min(m,n) for m,n in zip(zone,zone[1:]))
        upper=min(max(m,n) for m,n in zip(zone,zone[1:]))
        if lower<upper:
            if x[-1]>max(upper,x[-3]) and legs[-1]<legs[-3]:tags.append('缠论一'+buy)
            if x[-3]>upper and x[-2]<x[-1]<x[-3] and legs[-3]<legs[-5]:tags.append('缠论二'+buy)
            if x[-2]<x[-1]<lower:tags.append('缠论三'+buy)
    return tags

def features(rows):
    o,h,l,c,v=map(list,zip(*rows))
    signals,rsi=indicators(h,l,c)
    a=max(signals['ATR'],c[-1]*1e-10)
    tags=structures(pivots(h,l),c,rsi,a)
    ma={n:avg(c[-n:]) for n in (5,10,20,60)}
    signals.update({'MA'+str(n):m for n,m in ma.items()})
    vol=div(v[-1],avg(v[-21:-1]))
    body=[abs(z-y) for z,y in zip(o,c)]
    tiny=body[-1]<.1*(h[-1]-l[-1])
    counts=[]
    for s in (1,-1):
        x,y,hi,lo=[[s*z for z in arr] for arr in (c,o,h if s>0 else l,l if s>0 else h)]
        b=[z-t for z,t in zip(x,y)]
        trend=x[-2]-x[-7]
        before=x[-4]-x[-9]
        lower=min(x[-1],y[-1])-lo[-1]
        upper=hi[-1]-max(x[-1],y[-1])
        rising=trend>a
        falling=trend< -a
        gap=lo[-1]>hi[-2]
        br=x[-1]>max(hi[-21:-1])
        m,n,k=[s*ma[i] for i in (5,10,20)]
        old=avg(x[-21:-1])
        slope=k-avg(x[-25:-5])
        cross=x[-2]<=old and x[-1]>k
        long=b[-1]>.65*a
        pin=lower>max(.45*a,2*body[-1]) and upper<.2*a
        fast=avg(x[-6:-1])
        medium=avg(x[-11:-1])
        curve=[avg(x[i:i+4]) for i in (-21,-17,-13,-9,-5)]
        valley=m>n>k and medium<=old and fast>medium
        prior=any(avg(x[i-5:i])>avg(x[i-10:i])>avg(x[i-20:i]) for i in range(-38,-10))
        rules=[
          (valley and not prior,'银山谷','初次空头排列'),
          (valley and prior,'金山谷','再次空头排列'),
          (long and vol>2 and x[-1]>max(hi[-11:-1]) and k>ma[60]*s,'旱地拔葱','绝命跳'),
          (cross and vol>1.5 and k>ma[60]*s and m>n,'鱼跃龙门','高山滑雪'),
          (m>n>k and slope>0 and min(lo[-5:])>=k and m-n<.5*a,'烘云托月','乌云密布'),
          (m>n>k and fast<=medium and long and vol>1.2,'战机起航','均线向下发散'),
          (curve[0]>curve[1]>curve[2]<curve[3]<curve[4] and abs(curve[0]-curve[4])<a and curve[0]-curve[2]>2*a,'圆底','圆顶'),
          (min(b[-4:])>0 and max(b[-4:])<.45*a and x[-1]>x[-5],'徐缓上升','徐缓下降'),
          (min(b[-3:])>0 and b[-3]>b[-2]>b[-1] and upper>.3*a,'升势受阻','降势受阻'),
          (b[-3]>.5*a and b[-2]>.5*a and 0<b[-1]<.15*a and x[-1]>x[-2],'升势停顿','降势停顿'),
          (rising and b[-1]<0 and lo[-1]>lo[-2] and x[-1]>k,'上升抵抗','下跌抵抗'),
          (hi[-4]-x[-4]>.8*a and b[-4]>0 and max(hi[-3:-1])<hi[-4] and x[-1]>hi[-4],'多方尖兵','空方尖兵'),
          (b[-3]>0>b[-2] and b[-1]>0 and x[-1]<=hi[-3],'两红夹一黑','两黑夹一红'),
          (all(lo[i]>hi[i-1] for i in (-3,-2,-1)) and min(b[-3:])>0,'三空阳线','三空阴线'),
          (lo[-4]>hi[-5] and not long and b[-4]>.6*a and max(body[-3:])<.2*a,'跳空上涨三颗星','跳空下跌三颗星'),
          (tiny and lo[-1]>hi[-2] and rising,'上涨孤独十字','下跌孤独十字'),
          (rising and lower>.4*a and upper>.4*a and body[-1]<.2*a,'上涨螺旋桨','下跌螺旋桨'),
          (falling and b[-2]<-.6*a and long and y[-1]>x[-2] and x[-1]>y[-2],'旭日东升','倾盆大雨'),
          (falling and lo[-1]<min(lo[-8:-1]) and x[-1]>hi[-2],'下探上涨','上探下跌'),
          (min(b[-2:])>.3*a and abs(y[-1]-y[-2])<.12*a and abs(x[-1]-x[-2])<.12*a and falling,'低位并排阳线','高位并排阴线'),
          (rising and long and hi[-1]-x[-1]>.7*a and vol>1.5,'仙人指路','下探长影'),
          (br,'20根突破','20根破位'),
          (br and vol>1.5,'放量突破','放量跌破'),
          (x[-1]>k+2*sd(x[-20:]),'突破布林上轨','跌破布林下轨'),
          (m>n>k and slope>0,'均线多排','均线空排'),
          (cross and slope>=0,'葛兰威尔一买','葛兰威尔五卖'),
          (slope>0 and x[-2]>old and x[-1]<k,'葛兰威尔二买','葛兰威尔六卖'),
          (slope>0 and k<=lo[-1]<k+.35*a and b[-1]>0,'葛兰威尔三买','葛兰威尔七卖'),
          (slope<0 and x[-1]<k-2.5*a,'葛兰威尔四买','葛兰威尔八卖'),
          (long and y[-1]<min(m,n,k) and x[-1]>max(m,n,k),'蛟龙出海','断头铡刀'),
          (m>n>k and max(m,n,k)-min(m,n,k)<.35*a and avg(x[-7:-2])<=avg(x[-22:-2]),'金蜘蛛','毒蜘蛛'),
          (b[-2]<0 and y[-1]<=x[-2] and x[-1]>=y[-2],'阳包阴','阴包阳'),
          (b[-2]<0<b[-1] and x[-2]<y[-1]<x[-1]<y[-2],'上涨孕线','下跌孕线'),
          (tiny and b[-2]<0 and x[-2]<x[-1]<y[-2],'上涨孕十字','下跌孕十字'),
          (falling and pin,'锤头线','流星线'),
          (rising and pin,'吊颈线','低位倒锤头'),
          (pin and b[-1]>0 and x[-1]>x[-2],'上涨 Pinbar','下跌 Pinbar'),
          (tiny and lower>.6*a and upper<.1*a,'蜻蜓十字','墓碑十字'),
          (falling and abs(lo[-1]-lo[-2])<.08*a and b[-2]<0<b[-1],'上涨镊子线','下跌镊子线'),
          (falling and pin and min(x[-2],y[-2])-lo[-2]>.45*a,'双针探底','双针探顶'),
          (b[-3]<-.55*a and body[-2]<.25*a and long and x[-1]>(x[-3]+y[-3])/2 and before<0,'早晨之星','黄昏之星'),
          (falling and b[-2]<-.5*a and y[-1]<=x[-2] and (x[-2]+y[-2])/2<x[-1]<y[-2],'曙光初现','乌云盖顶'),
          (falling and b[-2]<-.5*a and y[-1]<x[-2] and long and abs(x[-1]-x[-2])<.08*a,'好友反攻','淡友反攻'),
          (min(b[-3:])>.3*a and x[-3]<x[-2]<x[-1],'红三兵','三只乌鸦'),
          (b[-3]>0>b[-2] and b[-1]>0 and x[-1]>hi[-3],'多方炮','空方炮'),
          (b[-5]>.6*a and max(b[-4:-1])<0 and min(lo[-4:-1])>lo[-5] and x[-1]>hi[-5] and long,'上升三部曲','下降三部曲'),
          (min(b[-5:])>0 and x[-6]<avg(x[-26:-6]),'低档五阳线','高档五阴线'),
          (all(i<j for i,j in zip(x[-6:-1],x[-5:])),'稳步上涨','绵绵阴跌'),
          (b[-1]>b[-2]>b[-3]>.2*a,'向上加速度','向下加速度'),
          (b[-3]>.65*a and max(body[-2:])<.2*a and min(x[-2:])>y[-3]+.5*a,'上涨两颗星','下跌两颗星'),
          (b[-4]>.65*a and max(body[-3:])<.2*a and min(x[-3:])>y[-4]+.5*a,'上涨三颗星','下跌三颗星'),
          (b[-5]<-.7*a and max(body[-4:-1])<.35*a and long and x[-1]>y[-5],'塔形底','塔形顶'),
          (gap,'高开缺口','低开缺口'),
          (gap and lo[-1]>max(hi[-21:-1]),'向上突破缺口','向下突破缺口'),
          (gap and rising and trend<3*a,'向上中继缺口','向下中继缺口'),
          (gap and trend>3*a and vol>2 and b[-1]<0,'上涨竭尽缺口','下跌竭尽缺口'),
          (gap and abs(trend)<=a and not br,'向上普通缺口','向下普通缺口')]
        found=[(u if s>0 else d) for match,u,d in rules if match]
        counts.append(len(found))
        tags.extend(found)
    ret=[math.log(q/z) for z,q in zip(c,c[1:])]
    signals.update(量比=vol,支撑=min(l[-21:-1]),阻力=max(h[-21:-1]),波动率=sd(ret[-20:]))
    z=[(c[-1]-c[-1-i])/a for i in (1,3,6,12,24)]
    z+=[(c[-1]-m)/a for m in ma.values()]
    z+=[signals[t] for t in ('RSI','K','J','ADX','CCI','WR')]
    z+=[signals['MACD']/a,vol,a/c[-1],sd(ret[-20:]),div(sd(ret[-5:]),sd(ret[-30:])),
        (c[-1]-2*c[-6]+c[-11])/a,*counts]
    return z,tags,signals

def fit(X,Y):
    cols=list(zip(*X))
    norm=[(avg(c),sd(c)) for c in cols]
    def scale(x):
        return [1]+[max(-4,min(4,div(a-m,d))) for a,(m,d) in zip(x,norm)]
    train=list(map(scale,X))
    w=[0.]*len(train[0])
    def predict(row):
        t=sum(a*b for a,b in zip(w,row))
        return 1/(1+math.exp(-max(-35,min(35,t))))
    columns=list(zip(*train))
    for _ in range(55):
        err=[y-predict(x) for x,y in zip(train,Y)]
        for j,col in enumerate(columns):
            w[j]+=.12*(sum(a*b for a,b in zip(err,col))/len(Y)-(.08*w[j] if j else 0))
    return lambda x:predict(scale(x))

def parse(raw,end,step):
    if len(raw)<240:raise ValueError('不足 240 根已收盘 K 线')
    out=[]
    for i,r in enumerate(raw):
        t=end-(len(raw)-i)*step
        if int(r[0])!=t or int(r[6])!=t+step-1:raise ValueError('时间不连续或末根未收盘')
        o,h,l,c,v=map(float,r[1:6])
        if not all(map(math.isfinite,(o,h,l,c,v))) or not (0<l<=min(o,c)<=max(o,c)<=h and v>=0):
            raise ValueError('K 线数值无效')
        out.append((o,h,l,c,v))
    return out

def evaluate(rows):
    """Identical evaluation for the manual panel and the paper-only decision gate."""
    if len(rows)<240:raise ValueError('不足 240 根已收盘 K 线')
    samples=[features(rows[i-79:i+1]) for i in range(79,len(rows))]
    current,tags,ind=samples[-1]
    change=[rows[i+3][3]/rows[i][3]-1 for i in range(79,len(rows)-3)]
    X=[q[0] for q in samples[:-3]]
    Y=[int(x>0) for x in change]
    cut=len(Y)*3//4
    train=cut-3
    if len(set(Y[:train]))<2 or ind['ATR']<=0:return samples,change,None
    model=fit(X[:train],Y[:train])
    pred=list(map(model,X[cut:]))
    check=Y[cut:]
    acc=avg([(p>=.5)==y for p,y in zip(pred,check)])
    majority=avg(Y[:train])>=.5
    baseline=avg([y==majority for y in check])
    brier=avg([(p-y)**2 for p,y in zip(pred,check)])
    score=fit(X,Y)(current)
    return samples,change,(train,len(check),acc,baseline,brier,score)

def confirms(stats,side):
    if not stats or side not in (-1,1):return False
    _,_,accuracy,base,_,score=stats
    return accuracy>base and (score>=.55 if side==1 else score<=.45)

def report(rows):
    samples,change,stats=evaluate(rows)
    current,tags,ind=samples[-1]
    lines=['模型  /  未来 3 根收盘价高于当前价，持平计入未涨']
    if not stats:lines.append('样本缺少变化，暂停评分')
    else:
        train,count,acc,baseline,brier,score=stats
        lines.extend([f'本地逻辑回归  ·  上涨评分 {score*100:.1f} / 100（未校准）',
          f'训练 {train}  ·  隔离 3  ·  后段验证 {count}  ·  方向准确率 {acc:.1%}',
          f'训练多数类基准 {baseline:.1%}  ·  Brier {brier:.3f}（越低越好）',
          '未超过基准，暂无优势' if acc<=baseline else '本段超过基准，仍需跨行情验证'])
    lines.extend(['标签有重叠，评分用全部有标签样本重训。未计交易成本，非盈利胜率。','','形态候选  /  近 80 根 · 拐点需右侧 2 根确认','、'.join(tags) or '未识别到形态',
      '缠论、波浪和谐波为拐点近似规则，未确认反转。','','指标快照'])
    kv=[f'{k} {v:.6g}' for k,v in ind.items()]
    lines.extend('     '.join(kv[i:i+3]) for i in range(0,len(kv),3))
    lines.extend(['','历史匹配  /  同币同周期 · 3 根后原始涨幅，样本可重叠'])
    for label,group in [(t,[t]) for t in tags]+([('全部同时出现',tags)] if len(tags)>1 else []):
        vals=[v for (_,hist,_),v in zip(samples,change) if set(group)<=set(hist)]
        lines.append(f'{label}   {len(vals)} 次   '+(f'上涨占比 {avg([x>0 for x in vals]):.1%}   平均 {avg(vals):+.3%}' if len(vals)>=10 else '少于 10 次，略去比例'))
    return '\n'.join(lines)

def link(rows,other):
    def returns(a):
        return [b[3]/z[3]-1 for z,b in zip(a[-61:-1],a[-60:])]
    x,y=returns(rows),returns(other)
    if not sd(x)*sd(y):return 'BTC 联动 · 波动不足'
    cov=avg([i*j for i,j in zip(x,y)])-avg(x)*avg(y)
    return f'近 60 根与 BTC 收益相关 {cov/(sd(x)*sd(y)):+.2f}   β {cov/sd(y)**2:+.2f}'
