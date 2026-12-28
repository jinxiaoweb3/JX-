import quantui
from desktools import paint,Capsule
"""Read-only Tk candlestick view. No trading client or credentials."""
import tkinter as tk
from tkinter import ttk
import queue,time,threading,math
import pulse,livechart

def load_chart(key):
    s,market,period,demo=key
    api=pulse.API('paper')
    if demo and market=='UM':api.base='https://demo-fapi.binance.com'
    data=api.call('klines',coin=market=='CM',symbol=s,interval=period,limit=99)
    rows=[list(map(float,b[:7])) for b in data]
    if not rows or any(len(b)!=7 or not all(map(math.isfinite,b)) for b in rows):raise ValueError()
    return rows

def average(rows,n):
    a=[rows[0][4]]
    for r in rows[1:]:a.append(a[-1]+(r[4]-a[-1])*2/(n+1))
    return a

def matches(query,names):
    q=query.strip().upper().replace('/','')
    return sorted({s for s in names if q in s},key=lambda s:(s!=q,s!=q+'USDT',not s.startswith(q),len(s),s))

def reference_lines(p):
    price=float(p['entry'])
    d=p['d']
    fee=.0005
    be=p.get('breakEvenPrice')
    liq=p.get('liquidationPrice')
    if not liq and 'paper_mm' in p and p.get('margin')=='ISOLATED':
        liq=price*(1-d/p['lev'])/(1-d*p['paper_mm'])
    return [('开仓',price,'#79a7ff'),('保本' if be else '保本估',float(be or price*(1+d*fee)/(1-d*fee)),'#f6c552'),
        ('强平估' if 'paper_mm' in p else '强平',float(liq or 0),'#db83e9'),
        ('止盈',float(p.get('tp') or 0),'#4ddfb1'),('止损',float(p.get('sl') or 0),'#fc828f')]

class Chart:
    def __init__(self,frame,ui,font,card,ink,muted,green,red):
        self.ui=ui
        self.font=(font,9)
        self.ink,self.muted,self.up,self.down=ink,muted,green,red
        self.key=None
        self.rows=[]
        self.q=queue.Queue()
        self.busy=False
        self.due=0
        line=tk.Frame(frame,bg=card)
        line.pack(fill='x')
        self.symbol=tk.StringVar(value='BTCUSDT')
        self.catalog={}
        self.catalog_q=queue.Queue()
        self.loading=set()
        self.entry=entry=ttk.Combobox(line,textvariable=self.symbol,width=18,font=(font,10),height=12)
        entry.bind('<<ComboboxSelected>>',lambda _:self.request())
        entry.bind('<KeyRelease>',lambda _:self.suggest())
        entry.configure(postcommand=self.suggest)
        tk.Label(line,text='片段搜索 ▾',bg=card,fg=muted,font=self.font).pack(side='left')
        entry.pack(side='left')
        entry.bind('<Return>',lambda _:self.request())
        self.market=tk.StringVar(value='UM')
        box=ttk.Combobox(line,textvariable=self.market,values=('UM','CM'),state='readonly',width=4)
        box.pack(side='left',padx=5)
        box.bind('<<ComboboxSelected>>',lambda _:self.request())
        self.period=tk.StringVar(value='1m')
        for p in ('查看','1m','5m','15m'):
            b=Capsule(line,p,self.request,None if p=='查看' else self.period,p,width=54)
            b.pack(side='left',padx=2)
        Capsule(line,'AI 量化',lambda:quantui.open_panel(self),width=84,primary=True).pack(side='left',padx=3)
        for t,col in [('EMA 9',paint('#f5bf65')),('EMA 21',paint('#aa9aff'))]:
            tk.Label(line,text=t,bg=card,fg=col,font=self.font).pack(side='left',padx=6)
        self.status=tk.StringVar()
        tk.Label(line,textvariable=self.status,font=self.font,fg=muted,bg=card).pack(side='right')
        self.c=tk.Canvas(frame,bg=card,highlightthickness=0,width=1,height=1,cursor='crosshair')
        self.c.pack(fill='both',expand=True)
        self.c.bind('<Configure>',lambda _:self.draw())
        self.c.bind('<Motion>',self.hover)
        self.c.bind('<Leave>',lambda _:self.hover())
        self.width46=60
        self.shift=0
        self.zone=tk.StringVar(value='UTC+8')
        z=ttk.Combobox(line,textvariable=self.zone,values=('UTC+0','UTC+8'),state='readonly',width=7)
        z.pack(side='left')
        z.bind('<<ComboboxSelected>>',lambda _:self.draw())
        self.c.bind('<MouseWheel>',lambda e:self.zoom(-10 if e.delta>0 else 10))
        self.c.bind('<ButtonPress-1>',lambda e:setattr(self,'start46',(e.x,self.shift)))
        self.c.bind('<B1-Motion>',self.pan)
        self.c.bind('<Double-Button-1>',lambda e:self.zoom(0))
        self.stop=threading.Event()
        self.active=None
        self.gen=0
        self.timer=self.c.after(40,self.poll)
        self.c.bind("<Destroy>",self.close)

    def close(self,event=None):
        self.stop.set()
        self.c.after_cancel(self.timer)

    def suggest(self):
        market=self.market.get()
        key=(market,self.ui.mode.get())
        names=self.catalog.get(key,[])
        if not names:
            names=[r['symbol'] for r in self.ui.rows if r.get('market')==market]
        if key not in self.catalog and key not in self.loading:
            self.loading.add(key)
            def fetch():
                try:
                    api=pulse.API('paper')
                    if key==('UM','币安测试网'):api.base='https://demo-fapi.binance.com'
                    symbols=list(pulse.universe(api.call('exchangeInfo',coin=market=='CM')))
                except Exception:symbols=[]
                self.catalog_q.put((key,symbols))
            threading.Thread(target=fetch,daemon=True).start()
        items=matches(self.symbol.get(),names)
        self.entry.configure(values=items)
        return items

    def request(self):
        s=self.symbol.get().strip().upper()
        s=s.replace('/','')
        options=self.suggest()
        suffix='USDT' if self.market.get()=='UM' else 'USD_PERP'
        if not s or (s not in options and s+suffix not in options and len(options)>1):
            self.entry.focus_set()
            self.entry.event_generate('<Down>')
            return
        if s+suffix in options and s not in options:s+=suffix
        elif len(options)==1:s=options[0]
        elif not options and not s.endswith(('USD_PERP','USDT','USDC')) and '_' not in s:
            if (self.market.get(),self.ui.mode.get()) in self.loading:
                self.status.set('目录加载中，请稍后按回车')
                return
            s+=suffix
        self.symbol.set(s)
        key=(s,self.market.get(),self.period.get(),self.ui.mode.get()=='币安测试网')
        if key!=self.key:
            self.stop.set()
            self.active=None
            self.shift=0
            self.key=key
            self.rows=[]
            self.draw()
            self.status.set('正在加载行情…')
        self.due=0

        return key

    def poll(self):
        while not self.catalog_q.empty():
            k,names=self.catalog_q.get()
            self.loading.discard(k)
            if names:
                self.catalog[k]=names
                if k==(self.market.get(),self.ui.mode.get()):self.suggest()
        key=self.key if self.ui.tab=='K 线' else None
        now=time.monotonic()
        if key!=self.active:
            self.stop.set()
            if not key:self.rows=[]
            self.active=key
            self.gen+=1
            self.due=self.last=self.event=0
            self.pending=queue.Queue(80)
            self.stop=threading.Event()
            if key:
                self.draw()
                self.status.set('连接中…')
                threading.Thread(target=livechart.stream,args=(key,self.stop,self.pending),daemon=True).start()
        dirty=False
        if not self.q.empty():
            gen,rows,offset=self.q.get()
            self.busy=False
            if gen==self.gen and key:
                self.due=now+(10 if not rows else 3)
                if not rows:self.status.set('行情不可用 · 正在重试')
                elif now-self.last>3 or not self.rows:
                    self.rows=rows
                    self.offset=offset
                    dirty=True
                    self.status.set(('测试网' if key[3] and key[1]=='UM' else '主网')+' · 快照 '+time.strftime('%H:%M:%S')+' · 末根可能未收盘')
        if key:
            while self.rows and not self.pending.empty():
                row,event,closed=self.pending.get()
                if event<=self.event or row[0]<self.rows[-1][0]:continue
                if not livechart.merge(self.rows,row):
                    self.rows=[]
                    self.last=self.due=0
                    self.status.set('检测到断档 · 正在补齐')
                    dirty=True
                    break
                self.event=event
                self.last=now
                lag=time.time()*1000+self.offset-event
                estimate=('约 %.0f ms'%lag) if lag>=0 else '时钟偏差'
                self.status.set('推送  ·  '+estimate+('  ·  已收盘' if closed else '  ·  形成中'))
                dirty=True
            if self.last and now-self.last>3:
                self.last=0
                self.status.set('推送停顿 · 正在刷新快照')
            if not self.busy and not self.last and now>=self.due:
                self.busy=True
                def worker(gen,selected):
                    off=getattr(self,'offset',0)
                    try:
                        if not hasattr(self,'offset'):
                            api=pulse.API('paper')
                            before=time.time()*1000
                            stamp=api.call('time')['serverTime']
                            off=stamp-(before+time.time()*1000)/2
                    except Exception:pass
                    try:self.q.put((gen,load_chart(selected),off))
                    except Exception:self.q.put((gen,[],off))
                threading.Thread(target=worker,args=(self.gen,key),daemon=True).start()
        if dirty:self.draw()
        self.timer=self.c.after(40,self.poll)

    def zoom(self,change):
        self.width46=max(12,min(99,self.width46+change)) if change else 60
        if not change:self.shift=0
        self.draw()

    def pan(self,event):
        if not hasattr(self,'start46'):return
        x,k=self.start46
        self.shift=k+round((event.x-x)*self.width46/max(1,self.c.winfo_width()-96))
        self.draw()

    def stamp46(self,t):
        return time.gmtime(t/1000+(28800 if self.zone.get()=='UTC+8' else 0))

    def draw(self):
        c=self.c
        c.delete('all')
        w,h=c.winfo_width()-96,c.winfo_height()
        self.points=[]
        if not self.rows or w<80 or h<75:return
        self.shift=max(0,min(len(self.rows)-self.width46,self.shift))
        end=len(self.rows)-self.shift
        start=max(0,end-self.width46)
        rows=self.visible=self.rows[start:end]
        overlays=[]
        if self.key and self.key[1]=='UM':
            for _,account,order in getattr(self.ui,'managed',{}).values():
                if order.get('symbol')==self.key[0]:
                    overlays.extend((str(account)+' '+name,v,col) for name,v,col in reference_lines(order) if v>0)
        top=31
        bottom=h-22
        base=top+(bottom-top)*.76
        step=w/len(rows)
        lo=min(r[3] for r in rows)
        hi=max(r[2] for r in rows)
        if overlays:
            hi=max(hi,max(r[1] for r in overlays))
            lo=min(lo,min(r[1] for r in overlays))
            pad=max(hi-lo,hi*.001)*.04
            lo-=pad
            hi+=pad
        span=max(hi-lo,hi*.00001,1e-14)
        y=lambda p:top+(hi-p)*(base-top)/span
        vol=max(max(r[5] for r in rows),1e-12)
        for i in range(5 if h>180 else 3):
            a=i/(4 if h>180 else 2)
            v=hi-span*a
            c.create_line(0,y(v),w,y(v),fill=paint('#29394e'))
            c.create_text(w+6,y(v),anchor='w',text='%.8g'%v,font=self.font,fill=self.muted)
        for i,r in enumerate(rows):
            t,o,high,low,close,v,_=r
            x=(i+.5)*step
            self.points.append(x)
            col=self.up if close>=o else self.down
            c.create_line(x,y(high),x,y(low),fill=col)
            d=max(1,step*.32)
            c.create_rectangle(x-d,min(y(close),y(o)),x+d,max(y(close),y(o))+1,fill=col,outline='')
            c.create_rectangle(x-d,bottom,x+d,bottom-v/vol*(bottom-base-4),fill=paint('#28695f') if close>=o else paint('#804353'),outline='')
            if i%max(1,len(rows)//8)==0 and x<w-20:
                c.create_text(max(23,x),h-9,text=time.strftime('%H:%M',self.stamp46(t)),font=self.font,fill=self.muted)
        if len(rows)>1:
            for n,col in [(9,paint('#f5bf65')),(21,paint('#aa9aff'))]:
                c.create_line(*[(x,y(p)) for x,p in zip(self.points,average(self.rows,n)[start:end])],fill=col,width=1.4)
        c.create_line(0,y(close),w,y(close),fill=self.muted,dash=(3,5))
        col=self.up if close>=o else self.down
        c.create_rectangle(w,y(close)-10,w+96,y(close)+10,fill=col,outline='')
        c.create_text(w+5,y(close),anchor='w',text='%.8g'%close,font=self.font,fill=paint('#0c131f'))
        last=17
        for name,v,col in sorted(overlays,key=lambda r:-r[1]):
            c.create_line(0,y(v),w,y(v),fill=paint(col),dash=(5,3))
            last=max(last+17,y(v))
            c.create_text(6,last,text=name+' %.8g'%v,fill=paint(col),font=self.font,anchor='w')
        self.hover()

    def hover(self,event=None):
        c=self.c
        c.delete('hover')
        if not getattr(self,'points',[]):return
        i=-1
        if event:
            i=min(range(len(self.points)),key=lambda i:abs(self.points[i]-event.x))
            x=self.points[i]
            for coords in [(x,24,x,c.winfo_height()-20),(0,event.y,c.winfo_width()-96,event.y)]:
                c.create_line(*coords,fill=paint('#8299af'),dash=(3,4),tags='hover')
        t,o,h,l,p,v,_=self.visible[i]
        msg='%s   %s   开 %.8g    高 %.8g    低 %.8g    收 %.8g    量 %.6g'%(self.key[0],time.strftime('%m-%d %H:%M',self.stamp46(t)),o,h,l,p,v)
        c.create_text(1,12,text=msg,fill=self.up if p>=o else self.down,anchor='w',font=self.font,tags='hover')
