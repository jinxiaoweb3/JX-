from desktools import paint
import os,sys,logging,threading,csv,json,queue,time
from pathlib import Path
import tkinter as tk
from tkinter import ttk,messagebox,simpledialog
import bulletin,alerts,desktools,quotes,insightui,hashlib
import pulse,updater,candles,shortcut,ruleui,strategies

BASE=Path(os.environ.get('LOCALAPPDATA',Path.home()))/'Pulse50Group'
BASE.mkdir(parents=True,exist_ok=True)
pulse.ROOT=BASE
MODES={'本地模拟':'paper','币安测试网':'demo','真实交易':'live'}
BG=paint('#0c131f');CARD=paint('#162235');TEXT=paint('#eef3fa');MUTED=paint('#a2b4ca');GREEN=paint('#57e4b2');RED=paint('#ff8886')
FONT='Microsoft YaHei UI' if os.name=='nt' else 'Noto Sans CJK SC'

def roundrect(c,w,h,r,color):
    c.delete('shell')
    c.create_polygon(r,0,w-r,0,w,0,w,r,w,h-r,w,h,w-r,h,r,h,0,h,0,h-r,0,r,0,0,
                     fill=color,outline='',smooth=True,splinesteps=30,tags='shell')
    c.tag_lower('shell')

def panel(parent,fill='x',expand=False,color=CARD,pad=11,**pack):
    c=tk.Canvas(parent,bg=parent['bg'],highlightthickness=0,height=100,width=1)
    c.pack(fill=fill,expand=expand,**pack)
    f=tk.Frame(c,bg=color)
    item=c.create_window(16,pad,anchor='nw',window=f)
    def size(e):
        roundrect(c,e.width,e.height,26,color)
        c.itemconfigure(item,width=max(1,e.width-32),height=max(1,e.height-2*pad) if expand else f.winfo_reqheight())
    c.bind('<Configure>',size)
    if not expand:
        c.reflow=lambda:c.configure(height=f.winfo_reqheight()+2*pad)
    return f

class Pill(tk.Canvas):
    def __init__(self,parent,title,cmd,bg,fg):
        super().__init__(parent,width=103,height=37,bg=parent['bg'],highlightthickness=0,cursor='hand2',takefocus=True)
        self.cmd,self.color,self.ink,self.disabled=cmd,bg,fg,False
        self.caption=self.create_text(51,18,text=title,fill=fg,font=(FONT,10,'bold'))
        self.bind('<Button-1>',lambda _:self.invoke())
        self.bind('<Return>',lambda _:self.invoke())
        self.bind('<Enter>',lambda _:self.draw(True))
        self.bind('<Leave>',lambda _:self.draw())
        self.draw()
    def draw(self,hot=False):
        color=paint('#263449') if self.disabled else (paint('#95f3cf') if self.color==GREEN else paint('#384b64')) if hot else self.color
        self.delete('shell')
        self.create_line(18,18,85,18,width=36,fill=color,capstyle='round',tags='shell')
        self.tag_lower('shell')
        self.itemconfigure(self.caption,fill=MUTED if self.disabled else self.ink)
    def config(self,**kw):
        if 'text' in kw:self.itemconfigure(self.caption,text=kw.pop('text'))
        if 'state' in kw:self.disabled=kw.pop('state')=='disabled'
        if kw:super().config(**kw)
        self.draw()
    def invoke(self):
        if not self.disabled:return self.cmd()

class WindowLock:
    def __init__(self,folder):
        self.path=folder/'window.lock'
        self.wake=folder/'activate.flag'
        self.handle=None
    def acquire(self):
        self.handle=self.path.open('a+b')
        self.handle.seek(0)
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(self.handle.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(self.handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError:
            self.handle.close()
            self.wake.touch()
            return False
        return True
    def close(self):
        if self.handle:self.handle.close()

class Lever(tk.Canvas):
    def __init__(self,parent,command):
        super().__init__(parent,width=226,height=32,bg=CARD,bd=0,highlightthickness=0,takefocus=True,cursor='hand2')
        self.command=command
        self.value=3
        self.off=False
        self.hot=False
        self.bind('<Button-1>',self.drag)
        self.bind('<B1-Motion>',self.drag)
        self.bind('<Enter>',lambda e:self.hover(True))
        self.bind('<Leave>',lambda e:self.hover(False))
        for key,step in [('Left',-1),('Right',1),('Home',-126),('End',126)]:
            self.bind('<'+key+'>',lambda e,d=step:self.set(self.value+d) if not self.off else None)
        self.draw()
    def drag(self,e):
        if self.off:return
        self.focus_set()
        self.set(1+round((e.x-14)*125/198))
    def hover(self,h):
        self.hot=h
        self.draw()
    def config(self,**kw):
        self.off=kw.pop('state','normal')=='disabled'
        super().config(cursor='arrow' if self.off else 'hand2',**kw)
        self.draw()
    def set(self,n):
        self.value=min(126,max(1,int(n)))
        self.command(str(self.value))
        self.draw()
    def get(self):return self.value
    def draw(self):
        self.delete('all')
        x=14+(self.value-1)*198/125
        color=paint('#55766e') if self.off else GREEN
        self.create_line(14,16,212,16,fill=paint('#384c67'),width=8,capstyle='round')
        self.create_line(14,16,x,16,fill=color,width=8,capstyle='round')
        for i in (1,25,50,75,100,126):
            a=14+(i-1)*198/125
            self.create_oval(a-1,15,a+1,17,fill=BG,outline='')
        for r,c in [(13 if self.hot and not self.off else 11,paint('#27584f')),(9,color),(5,paint('#e0fff4'))]:
            self.create_oval(x-r,16-r,x+r,16+r,fill=c,outline='')

class Feed(logging.Handler):
    def __init__(self,q):
        super().__init__()
        self.q=q
    def emit(self,r):
        self.q.put(time.strftime('%H:%M:%S')+'   '+r.getMessage())

class App:
    def __init__(self,root):
        self.root=root
        self.rule=strategies.Rule()
        self.accounts={'demo':[],'live':[]}
        self.sources={}
        self.channel=alerts.Channel()
        self.ai=tk.BooleanVar(value=False)
        self.early=tk.BooleanVar(value=False)
        self.basis=tk.StringVar(value='标记价')
        self.snapshot=[]
        self.feed_key=None
        if os.name=='nt':
            icon=Path(sys.executable if getattr(sys,'frozen',False) else __file__).parent/'JX.ico'
            try:root.iconbitmap(default=str(icon));root.iconbitmap(str(icon))
            except tk.TclError:pass
        root.title('JX 自动交易机器人 V5.0.2 正式版   |   币安合约全市场扫描')
        root.configure(bg=BG)
        root.geometry('1160x800')
        root.minsize(995,680)
        self.q=queue.Queue()
        self.installing=False
        self.worker=None
        self.stamp=None
        self.rows=[]
        self.closing=False
        self.stop=threading.Event()
        self.mode=tk.StringVar(value='本地模拟')
        self.search=tk.StringVar()
        self.only=tk.BooleanVar()
        self.metrics=[tk.StringVar(value='—') for _ in range(5)]
        self.status=tk.StringVar(value='未启动')
        self.pausefile=pulse.pause_path('paper')
        logging.basicConfig(level=logging.INFO,handlers=[Feed(self.q),logging.FileHandler(BASE/'desktop.log',encoding='utf8')],force=True)
        style=ttk.Style()
        style.theme_use('clam')
        style.configure('.',font=(FONT,10))
        for ctl in ['TEntry','TCombobox']:
            style.configure(ctl,fieldbackground=paint('#26354a'),foreground=TEXT,background=paint('#26354a'),
                            bordercolor=paint('#26354a'),lightcolor=paint('#26354a'),darkcolor=paint('#26354a'),arrowcolor=GREEN,padding=4,insertcolor=TEXT)
            style.map(ctl,fieldbackground=[('readonly',paint('#26354a')),('disabled',paint('#1d2a3c'))],foreground=[('disabled',MUTED),('readonly',TEXT)])
        style.configure('Vertical.TScrollbar',background=paint('#384b63'),troughcolor=CARD,bordercolor=CARD,arrowcolor=MUTED)
        root.option_add('*TCombobox*Listbox.background',paint('#253449'))
        root.option_add('*TCombobox*Listbox.foreground',TEXT)
        self.preview=[]
        self.querying=False
        self.checkq=queue.Queue()
        self.api_status=None
        self.pending_balance=False
        self.balance_rev=0
        def btn(parent,title,cmd,bg=paint('#26374d'),fg=TEXT):
            b=Pill(parent,title,cmd,bg,fg)
            b.pack(side='left',padx=(0,8))
            return b
        top=tk.Frame(root,bg=BG)
        top.pack(fill='x',padx=24,pady=(12,8))
        logo=tk.Canvas(top,width=39,height=39,bg=BG,highlightthickness=0)
        logo.pack(side='left',padx=(0,10))
        roundrect(logo,39,39,13,GREEN)
        logo.create_line(5,21,12,21,16,10,22,29,26,17,29,21,34,21,width=3,fill=BG,joinstyle='round')
        tk.Label(top,text='JX 自动交易机器人',bg=BG,fg=TEXT,font=(FONT,18,'bold')).pack(side='left')
        desktools.Capsule(top,'账号与公告',lambda:bulletin.show(self),primary=True,width=93).pack(side='left',padx=7)
        desktools.btn(top,'添加 API',lambda:desktools.api(self,MODES[self.mode.get()]))
        self.pushbtn=desktools.btn(top,'消息推送',lambda:desktools.hooks(self))
        desktools.btn(top,'更新教程',lambda:desktools.help_page(self))
        desktools.btn(top,'免责声明',lambda:desktools.help_page(self,True))
        theme=ttk.Combobox(top,values=desktools.THEMES,width=6,state='readonly')
        theme.set(desktools.theme())
        theme.pack(side='left',padx=5)
        def recolor(event):
            try:(BASE/'theme.txt').write_text(theme.get(),encoding='utf8')
            except OSError:messagebox.showerror('主题','主题保存失败');return
            messagebox.showinfo('主题已保存','下次启动生效。更换主题不需要中断正在运行的交易。')
        theme.bind('<<ComboboxSelected>>',recolor)
        tk.Label(top,textvariable=self.status,bg=BG,fg=GREEN,font=(FONT,11,'bold')).pack(side='right')
        cards=tk.Frame(root,bg=BG)
        cards.pack(fill='x',padx=20,pady=(0,10))
        for i,(title,accent) in enumerate(zip(['钱包余额  /  USDT','可用余额  /  USDT','总持仓  /  总上限','已计算  /  总合约','策略信号'],[GREEN,paint('#a8d8ff'),paint('#c3bbff'),paint('#ffca82'),paint('#79e6dc')])):
            cards.columnconfigure(i,weight=1,uniform='card')
            c=tk.Canvas(cards,bg=BG,highlightthickness=0,height=82,width=1)
            c.grid(row=0,column=i,sticky='ew',padx=4)
            c.bind('<Configure>',lambda e:roundrect(e.widget,e.width,e.height,28,CARD))
            c.create_text(16,21,text=title,anchor='w',fill=MUTED,font=(FONT,10))
            val=c.create_text(16,53,text='—',anchor='w',fill=accent,font=(FONT,16,'bold'))
            v=self.metrics[i]
            v.trace_add('write',lambda *_,c=c,v=v,val=val:c.itemconfigure(val,text=v.get()))
        controls=panel(root,padx=24,pad=12)
        def bar():
            f=tk.Frame(controls,bg=CARD)
            f.pack(fill='x',pady=(0 if not controls.pack_slaves() else 8,0))
            return f
        tools=bar()
        self.box=ttk.Combobox(tools,values=list(MODES),textvariable=self.mode,width=12,state='readonly',font=(FONT,11))
        self.box.pack(side='left',padx=(0,12))
        self.box.bind('<<ComboboxSelected>>',self.changed)
        self.startbtn=btn(tools,'启动机器人',self.start,GREEN,BG)
        self.pausebtn=btn(tools,'暂停开仓',self.pause)
        self.stopbtn=btn(tools,'停止运行',self.halt,CARD,RED)
        btn(tools,'数据目录',lambda:os.startfile(str(BASE)))
        btn(tools,'只查余额',self.inquiry)
        btn(tools,'模拟自检',self.demo)
        updater.install_ui(self,btn(tools,'检查更新',lambda:None))
        self.files=[]
        self.settings=[]
        def field(f,name):
            tk.Label(f,text=name,bg=CARD,fg=MUTED,font=(FONT,10)).pack(side='left',padx=(0,5))
        def capsule(f,widget,width,**kw):
            surface=paint('#26354a')
            wrap=tk.Canvas(f,bg=CARD,width=1,height=31,bd=0,highlightthickness=0)
            child=widget(wrap,width=width,font=(FONT,10),**kw)
            child.update_idletasks()
            size=child.winfo_reqwidth()+16
            height=max(31,child.winfo_reqheight()+2)
            wrap.configure(width=size,height=height)
            roundrect(wrap,size,height,14,surface)
            wrap.create_window(size//2,height//2,window=child)
            wrap.pack(side='left',padx=(0,9))
            return child
        def box(f,options,w):
            b=capsule(f,ttk.Combobox,max(3,w-1),values=options,state='readonly')
            b.current(0)
            self.settings.append((b,'readonly'))
            return b
        def entry(f,w):
            b=capsule(f,ttk.Entry,w-1)
            self.settings.append((b,'normal'))
            return b
        line=bar()
        field(line,'保证金')
        self.margin=box(line,['逐仓','全仓'],6)
        field(line,'杠杆')
        self.lev=Lever(line,self.showlev)
        self.lev.pack(side='left')
        self.settings.append((self.lev,'normal'))
        self.mult=tk.StringVar(value='3×')
        tk.Label(line,textvariable=self.mult,width=6,bg=CARD,fg=GREEN,font=(FONT,10)).pack(side='left')
        self.lev.set(3)
        highest=desktools.Capsule(line,'逐币最高',lambda:self.lev.set(126),width=82)
        highest.pack(side='left')
        self.settings.append((highest,'normal'))
        field(line,'  同步账户数')
        self.count=box(line,list(range(1,11)),4)
        self.count.bind('<<ComboboxSelected>>',self.changed)
        btn(line,'各户盈亏',self.details)
        field(line,'策略')
        self.rulebtn=btn(line,strategies.NAMES[0],lambda:ruleui.edit(self,BG,CARD,TEXT,GREEN,MUTED,FONT),paint('#155448'),GREEN)
        self.settings.append((self.rulebtn,'normal'))
        line=bar()
        field(line,'每笔止盈')
        self.kind=box(line,['自动 2R','价格幅度 %','毛利 USDT'],11)
        self.target=entry(line,8)
        field(line,'每户日盈利目标 U')
        self.daily=entry(line,8)
        field(line,'每仓保证金 U')
        self.fixed=entry(line,8)
        field(line,'留空自动')
        def confirm_early():
            if self.early.get() and not messagebox.askyesno('边扫边开','检查至少 32 个可交易合约、其中有效率达到 90% 后，有候选可在全轮完成前开仓。可能错过更高评分，也可能在全市场数据不完整时成交。启用本模式？'):
                self.early.set(False)
        def toggle_early():
            self.early.set(not self.early.get())
            confirm_early()
        early=desktools.Capsule(line,'边扫边开 · 关',toggle_early,width=125)
        def update_early(*args):
            early.primary=self.early.get()
            early.config(text='边扫边开 · '+('开' if early.primary else '关'))
        self.early.trace_add('write',update_early)
        early.pack(side='left',padx=8)
        self.settings.append((early,'normal'))
        line=bar()
        field(line,'每户持仓上限')
        self.slots=box(line,list(range(1,11)),4)
        field(line,'单笔风险 U')
        self.budget=entry(line,7)
        self.budget.insert(0,'0.25')
        field(line,'每日亏损预算 U')
        self.losslimit=entry(line,7)
        self.losslimit.insert(0,'1')
        field(line,'反转离场')
        self.exitbox=box(line,['关闭','15 分钟','30 分钟','60 分钟','120 分钟'],10)
        source=btn(line,'数据源 · 档位 / 快讯',lambda:desktools.sources(self))
        self.settings.append((source,'normal'))
        self.make_trade_view(root,style)
        filters=self.filters=tk.Frame(root,bg=BG)
        filters.pack(fill='x',padx=26,pady=(10,0))
        tk.Label(filters,text='双击看 K 线   ·   搜索',fg=TEXT,bg=BG,font=(FONT,10)).pack(side='left')
        ttk.Entry(filters,textvariable=self.search,width=17,font=(FONT,10)).pack(side='left',padx=10)
        self.search.trace_add('write',lambda *_:self.render())
        tk.Checkbutton(filters,text='仅看有信号',variable=self.only,command=self.render,bg=BG,fg=TEXT,selectcolor=CARD,activebackground=BG,activeforeground=TEXT,font=(FONT,10)).pack(side='left')
        self.board=tk.StringVar(value='全部合约')
        select=ttk.Combobox(filters,textvariable=self.board,values=('全部合约','24h 涨榜','24h 跌榜'),width=10,state='readonly')
        select.pack(side='left',padx=8)
        select.bind('<<ComboboxSelected>>',lambda _:self.render())
        self.note=tk.StringVar(value='选择本地模拟，点击启动机器人即可开始')
        tk.Label(filters,textvariable=self.note,fg=MUTED,bg=BG,font=(FONT,10)).pack(side='right')
        style.configure('Treeview',background=CARD,fieldbackground=CARD,bordercolor=CARD,lightcolor=CARD,darkcolor=CARD,foreground=TEXT,rowheight=30,font=(FONT,10),borderwidth=0)
        style.configure('Treeview.Heading',background=paint('#29374a'),foreground=TEXT,font=(FONT,10,'bold'),relief='flat')
        style.map('Treeview',background=[('selected',paint('#36526c'))])
        tablebox=panel(self.body,fill='both',expand=True,padx=24,pady=8,pad=8)
        names=['合约','市场','24h 榜','涨跌 %','收盘价','RSI 14','量比','信号','评分','OI 5m','快讯','范围','数据']
        self.table=ttk.Treeview(tablebox,columns=names,show='headings',height=7)
        for n,w in zip(names,[117,47,59,68,85,64,50,59,57,84,60,70,80]):
            self.table.heading(n,text=n)
            self.table.column(n,width=w,minwidth=45,anchor='center')
        scroll=ttk.Scrollbar(tablebox,command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y')
        self.table.pack(fill='both',expand=True)
        self.table.tag_configure('1',foreground=GREEN)
        self.table.tag_configure('-1',foreground=RED)
        self.pages['市场扫描']=tablebox.master
        chartbox=panel(self.body,fill='both',expand=True,pad=8)
        self.pages['K 线']=chartbox.master
        self.chart=candles.Chart(chartbox,self,FONT,CARD,TEXT,MUTED,GREEN,RED)
        for tree in [self.table,*self.charts.values()]:
            tree.bind('<Double-1>',self.open_chart)
            tree.bind('<Return>',self.open_chart)
        self.switch('当前持仓')
        logs=panel(root,padx=24,pad=6)
        self.log=tk.Text(logs,bg=CARD,fg=TEXT,height=2,highlightthickness=0,relief='flat',font=(FONT,10),padx=10,pady=6,state='disabled')
        self.log.pack(fill='x')
        tk.Label(root,text='合约交易可能损失全部保证金，详见免责声明。停止或退出不会自动平仓，请核查币安仓位与保护单。',bg=BG,fg=MUTED,font=(FONT,10)).pack(pady=8)
        root.protocol('WM_DELETE_WINDOW',self.close)
        root.update_idletasks()
        controls.master.reflow();logs.master.reflow()
        root.update_idletasks()
        self.hook_path=BASE/'webhooks.dpapi'
        self.channel.restore(self.hook_path)
        self.restore()
        threading.Thread(target=shortcut.install,args=(BASE,),daemon=True).start()
        self.changed()
        self.tick()
        self.fast_tick()
        root.bind('<Destroy>',lambda e:root.after_cancel(self.fast_id) if e.widget is root else None,add='+')
    def make_trade_view(self,parent,style):
        self.snapshot=[]
        self.session=pulse.Session()
        self.managed={}
        self.last_history=None
        self.tab='当前持仓'
        self.charts={}
        self.pages={}
        self.nav={}
        bar=tk.Frame(parent,bg=BG)
        bar.pack(fill='x',padx=25,pady=(7,2))
        for title in ('当前持仓','成交历史','市场扫描','K 线'):
            button=Pill(bar,title,lambda t=title:self.switch(t),paint('#26374d'),TEXT)
            button.pack(side='left',padx=(0,7))
            self.nav[title]=button
        self.study_path=BASE/('study-'+hashlib.sha256(bulletin.badge.encode()).hexdigest()[:20]+'.sqlite')
        desktools.btn(bar,'问 AI · 自动学习',lambda:insightui.panel(self))
        self.scantext=tk.StringVar(value='等待启动')
        tk.Label(bar,textvariable=self.scantext,bg=BG,fg=MUTED,font=(FONT,9)).pack(side='right')
        self.track=tk.Canvas(bar,width=106,height=12,highlightthickness=0,bg=BG)
        self.track.pack(side='right',padx=12)
        self.toolbar=tk.Frame(parent,bg=BG)
        self.toolbar.pack(fill='x',padx=25,pady=(3,0))
        self.basisbox=ttk.Combobox(self.toolbar,textvariable=self.basis,values=('标记价','最新价'),width=6,state='readonly')
        self.basisbox.pack(side='left',padx=(0,8))
        self.total=tk.Label(self.toolbar,bg=BG,fg=GREEN,font=(FONT,11,'bold'))
        self.total.pack(side='left')
        self.stats=tk.Label(self.toolbar,bg=BG,fg=TEXT,font=(FONT,10))
        self.stats.pack(side='left',padx=16)
        self.flat=Pill(self.toolbar,'平选中仓位',self.flatten,paint('#452833'),RED)
        self.flat.pack(side='right')
        self.when=tk.Label(self.toolbar,bg=BG,fg=MUTED,font=(FONT,9))
        self.when.pack(side='right',padx=9)
        self.body=tk.Frame(parent,bg=BG)
        self.body.pack(fill='both',expand=True)
        for tab,cols,widths in [
          ('当前持仓','账户 合约 方向 开仓均价 最新价 标记价 持仓量 初始保证金 浮盈亏(U) 收益率 止盈价 止损价 持仓时长 资金费率 预计收付(U) 下次结算',[45,104,64,90,85,85,75,92,90,78,85,85,85,96,108,125]),
          ('成交历史','账户 合约 方向 开仓时间 平仓时间 开仓均价 平仓均价 成交量 净盈亏(U) 类型',[44,111,52,136,136,94,94,81,90,80])]:
            wrap=panel(self.body,fill='both',expand=True,padx=24,pady=7,pad=8)
            self.pages[tab]=wrap.master
            names=cols.split()
            t=ttk.Treeview(wrap,columns=names,show='headings',height=4,selectmode='browse')
            for n,w in zip(names,widths):
                t.heading(n,text=n)
                t.column(n,width=w,minwidth=int(.85*w),anchor='center')
            ys=ttk.Scrollbar(wrap,command=t.yview)
            xs=ttk.Scrollbar(wrap,orient='horizontal',command=t.xview)
            t.configure(yscrollcommand=ys.set,xscrollcommand=xs.set)
            ys.pack(side='right',fill='y')
            xs.pack(side='bottom',fill='x')
            t.pack(fill='both',expand=True)
            for mark,color in [('gain',GREEN),('loss',RED),('muted',MUTED),('normal',TEXT)]:
                t.tag_configure(mark,foreground=color)
            self.charts[tab]=t
            wrap.master.pack_forget()
        self.placeholder=tk.Label(self.charts['当前持仓'],text='暂无持仓   ·   可切换到市场扫描查看信号',bg=CARD,fg=MUTED,font=(FONT,11))
    def open_chart(self,event):
        tree=event.widget
        row=tree.focus() if event.keysym=='Return' else tree.identify_row(event.y)
        if not row:return
        self.chart.symbol.set(tree.set(row,'合约'))
        self.chart.market.set(tree.set(row,'市场') if tree==self.table else 'UM')
        self.switch('K 线')
    def switch(self,title):
        self.tab=title
        for key,w in self.pages.items():
            w.pack_forget()
            b=self.nav[key]
            b.color,b.ink=(GREEN,BG) if title==key else (paint('#26374d'),TEXT)
            b.draw()
        self.filters.pack_forget()
        self.toolbar.pack_forget()
        if title=='K 线':self.chart.request()
        elif title=='市场扫描':
            self.filters.pack(fill='x',padx=26,pady=(5,0),before=self.body)
        else:
            self.toolbar.pack(fill='x',padx=25,pady=(3,0),before=self.body)
            self.flat.pack_forget()
            self.basisbox.pack_forget()
            if title=='当前持仓':
                self.flat.pack(side='right',before=self.when)
                self.basisbox.pack(side='left',before=self.total,padx=(0,8))
        self.pages[title].pack(fill='both',expand=True,padx=24,pady=7)
    def flatten(self):
        chosen=self.charts['当前持仓'].selection()
        if not chosen or chosen[0] not in self.managed:
            messagebox.showinfo('平仓','请先选中一个正在管理的仓位');return
        tag=chosen[0]
        if tag in self.session.pending or not self.worker or self.stop.is_set():return
        file,i,p=self.managed[tag]
        if p.get('manual_pending') or p['phase'] not in ('paper','protected'):
            messagebox.showwarning('不能重复提交','请在交易所核实仓位及挂单');return
        mode=self.mode.get()
        msg=f"{mode}  ·  账户 {i:02d}\n{p['symbol']}   {'多' if p['d']==1 else '空'}   数量 {p['q']}\n仅平这一笔的全部数量，其他账户不跟随。"
        if mode=='真实交易':
            if simpledialog.askstring('确认真实市价平仓',msg+'\n会产生真实成交。输入 CLOSE 确认。')!='CLOSE':return
        elif not messagebox.askyesno('确认平仓',msg+'\n确定继续？'):return
        if not self.worker or self.stop.is_set() or tag not in self.managed:return
        self.session.pending.add(tag)
        self.session.commands.put((file,tag,time.monotonic()+15))
        logging.info('账户 %d · 已提交平仓请求，等待确认',i)
    def progress(self):
        v=self.session.progress
        done,total,started,elapsed=v or (0,0,0,0)
        ratio=done/total if total else 0
        self.track.delete('all')
        self.track.create_line(5,6,101,6,width=7,fill=paint('#304156'),capstyle='round')
        if done:self.track.create_line(5,6,5+96*ratio,6,width=7,fill=GREEN,capstyle='round')
        if not total:
            self.scantext.set('正在获取合约目录' if self.worker else '等待启动')
            return
        eta='估算中'
        if done==total:eta=f'完成 · 用时 {elapsed:.0f} 秒'
        elif not self.worker:eta='已停止'
        elif done>=5:
            remain=max(1,round((time.monotonic()-started)*(total-done)/done))
            eta='预计剩余 %d 分 %02d 秒'%divmod(remain,60)
        self.scantext.set(f'扫描 {done}/{total}   {ratio:.0%}   ·   {eta}')
    def fast_tick(self):
        key=(id(self.session),self.session.feed.version,self.basis.get(),self.tab)
        if self.worker and self.tab=='当前持仓' and self.snapshot and self.feed_key!=key:
            self.feed_key=key
            try:self.portfolio(self.snapshot,True)
            except (ValueError,KeyError,IndexError):pass
        self.fast_id=self.root.after(80,self.fast_tick)
    def portfolio(self,states,quick=False):
        if not quick:self.progress()
        def price(v):return '—' if v is None else ('%.10f'%float(v)).rstrip('0').rstrip('.')
        def stamp(v):return time.strftime('%m-%d %H:%M:%S',time.localtime(v)) if v else '—'
        def shade(x):return 'muted' if x is None else 'gain' if x>0 else 'loss' if x<0 else 'normal'
        current=self.charts['当前持仓']
        records=self.charts['成交历史']
        entries=[]
        self.managed={}
        floats=[]
        times=[]
        streaming=False
        use_last=self.basis.get()=="最新价"
        now=time.time()
        for i,s in enumerate(states,1):
            if not quick:entries.extend((i,r) for r in s.get('history',[]))
            for p in pulse.holdings(s):
                tag=p['tag']
                self.managed[tag]=(self.files[i-1],i,p)
                last,mark,mt,ts=quotes.projection(p,self.session.feed,self.session.prices,now)
                value=last if use_last and mark is not None else mark
                if not self.worker:last=mark=value=None
                pnl=roe=None
                if value is not None and tag not in self.session.pending:
                    pnl,roe=quotes.estimate(p,value)
                    floats.append(pnl)
                    times.append(ts if use_last else mt)
                    streaming=streaming or self.session.feed.read(p['symbol'],'last' if use_last else 'mark')[0] is not None
                margin=p.get('margin_used',float(p['q'])*p['entry']/p['lev'])
                side=('多' if p['d']==1 else '空')+str(p['lev'])+'×'
                if tag in self.session.pending or p.get('manual_pending'):side='核对中'
                held=max(0,int(now-p['opened'])) if p.get('opened') else None
                duration='%02d:%02d:%02d'%(held//3600,held//60%60,held%60) if held is not None else '—'
                est=pulse.funding_estimate(p,self.session.funding.get(p['symbol']),now+getattr(self.session,'clock',0)) if self.worker else None
                funding=(f'{est[0]:+.5%}',f'{est[1]:+.6f}',time.strftime('%m-%d %H:%M',time.localtime(est[2]))) if est else ('—','—','—')
                values=(f'{i:02d}',p['symbol'],side,price(p['entry']),price(last),
                    price(mark),p['q'],f'{margin:.4f}',f'{pnl:+.4f}' if pnl is not None else '—',
                    f"{roe:+.2f}%" if roe is not None else '—',price(p['tp']),price(p['sl']),duration,*funding)
                if not current.exists(tag):current.insert('','end',iid=tag)
                current.item(tag,values=values,tags=(shade(pnl),))
        for tag in current.get_children():
            if tag not in self.managed:current.delete(tag)
        if not self.managed:self.placeholder.place(relx=.5,rely=.58,anchor='center')
        else:self.placeholder.place_forget()
        if not quick:self.flat.config(state='normal' if self.worker and self.managed and not self.stop.is_set() else 'disabled')
        total=sum(floats)
        known=len(floats)==len(self.managed) and bool(states)
        self.total.config(text='预估盈亏  '+(f'{total:+.4f} U' if known else '—'),fg=(GREEN if total>=0 else RED) if known else MUTED)
        self.when.config(text=(('推送' if streaming else '快照')+f' · {max(0,now-min(times)):.1f}s') if times and self.tab=='当前持仓' else '')
        if quick:return
        profit,rate,count=pulse.summary([r for i,r in entries])
        self.stats.config(text='累计净盈亏  %s    ·    胜率 %s    ·    已结算 %d 笔    待核对 %d'%(
            f'{profit:+.4f} U' if count else '—',f'{rate:.1f}%' if rate is not None else '—',count,len(entries)-count))
        key=tuple((i,r['tag'],r.get('net')) for i,r in entries)
        if key!=self.last_history:
            self.last_history=key
            records.delete(*records.get_children())
            for i,r in sorted(entries,key=lambda x:-x[1]['closed']):
                net=r.get('net')
                records.insert('','end',values=(f'{i:02d}',r['symbol'],'多' if r['d']==1 else '空',
                  stamp(r.get('opened')),stamp(r['closed']),price(r['entry']),price(r['exit']),r['q'],
                  f'{net:+.4f}' if net is not None else '待核对',r['reason']),tags=(shade(net),))

    def strict_enabled(self):
        return bool(getattr(getattr(self,'study',None),'strict',False))

    def ai_enabled(self):
        # The persistent AI preference is independent of this session's strict filter.
        return self.ai.get() or self.strict_enabled()

    def refresh_rule_label(self):
        self.rulebtn.config(text=('AI · ' if self.ai_enabled() else '')+strategies.NAMES[self.rule.style])

    def apply_strategy(self,rule,enabled):
        if self.worker or self.installing:return False
        if self.strict_enabled():
            if not enabled:
                self.study.strict=False
                self.ai.set(False)
                logging.info('已关闭 AI 和帖子严格确认，按普通策略运行。帖子统计不受影响。')
        else:
            self.ai.set(enabled)
        self.rule=rule
        self.refresh_rule_label()
        return True

    def remember(self):
        values=dict(mode=self.mode.get(),margin=self.margin.current(),lev=self.lev.get(),
                    count=self.count.current(),kind=self.kind.current(),slots=self.slots.current(),
                    exit_minutes=self.config().exit_minutes,only=self.only.get(),basis=self.basis.get(),rule=vars(self.rule),early=self.early.get(),ai=self.ai.get())
        for key in ('target','daily','budget','losslimit','fixed'):
            text=getattr(self,key).get().strip()
            if text and (not text.isascii() or not all(c in '0123456789.eE+-' for c in text)):
                raise ValueError('请填写有效数值')
            values[key]=text
        self.config()
        pulse.save(BASE/'preferences.json',values)
    def restore(self):
        f=BASE/'preferences.json'
        if not f.exists():return
        try:
            v=json.loads(f.read_text(encoding='utf8'))
            v.setdefault('fixed','')
            if v['mode'] not in MODES or type(v['lev'])!=int or not 1<=v['lev']<=126:raise ValueError
            for name in ('margin','count','kind','slots'):
                if type(v[name])!=int or not 0<=v[name]<len(getattr(self,name)['values']):raise ValueError
            pulse.Settings(['ISOLATED','CROSSED'][v['margin']],v['lev']%126,
                  ['auto','pct','usdt'][v['kind']],float(v['target'] or 0) if v['kind'] else 0,
                  float(v['daily'] or 0),v['slots']+1,float(v['budget']),float(v['losslimit']),fixed=float(v['fixed'] or 0))
            for name in ('margin','count','kind','slots'):getattr(self,name).current(v[name])
            for name in ('target','daily','budget','losslimit','fixed'):
                w=getattr(self,name)
                w.delete(0,'end')
                w.insert(0,v[name])
            self.rule=strategies.Rule(**v.get('rule',{}))
            self.lev.set(v['lev'])
            self.exitbox.current((0,15,30,60,120).index(v.get('exit_minutes',0)))
            self.only.set(bool(v.get('only')))
            self.early.set(v.get('early') is True)
            self.ai.set(v.get('ai') is True)
            self.refresh_rule_label()
            if v.get('basis') in ('标记价','最新价'):self.basis.set(v['basis'])
            self.mode.set(v['mode'])
            logging.info('已恢复上次设置 · %s · 尚未启动',v['mode'])
        except (ValueError,KeyError,TypeError,OSError,tk.TclError):
            logging.warning('无法恢复设置，请检查参数后启动')
    def changed(self,*a):
        self.pausefile=pulse.pause_path(MODES[self.mode.get()])
        if self.tab=="K 线":self.chart.request()
        self.snapshot=[]
        self.session=pulse.Session()
        self.preview=[]
        self.files=[]
        self.rows=[]
        self.stamp=None
        self.render()
        for v in self.metrics:v.set('—')
        if self.mode.get()=='本地模拟':
            self.metrics[1].set('模拟账户')
            self.metrics[0].set('%.4f'%(pulse.LIMIT*int(self.count.get())))
            paths=[BASE/('paper_'+pulse.hashlib.sha256(('paper'+str(i)).encode()).hexdigest()[:20]+'.json') for i in range(1,int(self.count.get())+1)]
            if all(x.exists() for x in paths):self.files=paths
        self.note.set('尚未扫描   ·   '+self.mode.get())
    def showlev(self,v):
        self.mult.set('最高' if int(v)==126 else v+'×')
    def config(self):
        fixed=self.fixed.get().strip()
        if fixed and not float(fixed)>0:raise ValueError('每仓保证金须大于零，留空自动')
        return pulse.Settings(['ISOLATED','CROSSED'][self.margin.current()],self.lev.get()%126,
             ['auto','pct','usdt'][self.kind.current()],float(self.target.get().strip() or 0) if self.kind.current() else 0,
             float(self.daily.get().strip() or 0),int(self.slots.get()),float(self.budget.get()),float(self.losslimit.get()),self.rule,self.early.get(),(0,15,30,60,120)[self.exitbox.current()],float(fixed or 0),ai=self.ai_enabled())
    def auto_balance(self,mode):
        self.balance_rev+=1
        self.files=[];self.preview=[]
        for v in self.metrics[:3]:v.set('—')
        self.pending_balance=bool(self.accounts[mode])
        if self.api_status is not None and self.api_status.winfo_exists():
            self.api_status.config(text='正在核对账户及余额…' if self.pending_balance else '已清空本组')
        if self.pending_balance and not self.querying:self.inquiry(True)
    def inquiry(self,partial=False):
        if self.worker or self.querying or self.installing:return
        mode=MODES[self.mode.get()]
        if mode=='paper':
            messagebox.showinfo('本地模拟','本地模拟不连接私人账户。切换到币安测试网或真实交易后，点只查余额。')
            return
        keys=list(self.accounts[mode])
        if not partial and len(keys)!=int(self.count.get()):
            desktools.api(self,mode)
            return
        self.files=[]
        self.preview=[]
        self.pending_balance=False
        rev=self.balance_rev
        self.querying=True
        self.box.config(state='disabled')
        self.startbtn.config(state='disabled')
        self.count.config(state='disabled')
        for v in self.metrics[:3]:v.set('—')
        def query():
            try:self.checkq.put((rev,pulse.read_balances(mode,keys),None))
            except Exception as e:self.checkq.put((rev,[],pulse.failure(e)))
            finally:keys.clear()
        threading.Thread(target=query,daemon=True).start()
    def demo(self):
        try:out=pulse.rehearsal()+pulse.rehearsal_checks()
        except Exception:
            messagebox.showerror('模拟自检','未通过，请检查程序版本');return
        messagebox.showinfo('离线自检通过','合成行情 · 独立测试，未动用任何账户\n\n'+'\n'.join(out)+'\n\n仅验证代码路径，不代表策略回测收益。')
    def details(self):
        out=['账户 %02d   钱包 %.4f U   可用 %.4f U'%(i,*pair) for i,pair in enumerate(self.preview,1)]
        for i,s in enumerate(self.states(),1):
            info=' / '.join("%s %s %s× %s"%(p['symbol'],'多' if p['d']==1 else '空',p['lev'],p['margin']) for p in pulse.holdings(s)) or '空仓'
            if 'updated' in s:out.append('同步于 '+time.strftime('%H:%M:%S',time.localtime(s['updated']))+'    可用 %.4f U'%s['free'])
            out.append("账户 %02d   余额 %.4f U    当日 %+.4f U    %s"%(i,s['balance'],s['balance']-s['start'],info))
        messagebox.showinfo('账户快照 · 已结算盈亏','\n'.join(out) or '请先启动并等待账户同步')
    def states(self):
        states=[json.loads(f.read_text()) for f in self.files if f.exists()]
        if self.mode.get()=='本地模拟':
            for st in states:pulse.paper_capital(st)
        return states
    def start(self):
        if bulletin.token and __import__('time').monotonic()>=bulletin.expires:
            return bulletin.ui.messagebox.showwarning('登录过期','请核查持仓及保护单后重新登录。')
        if self.worker or self.querying or self.installing:return
        self.preview=[]
        mode=MODES[self.mode.get()]
        try: cfg=self.config()
        except ValueError as exc:
            messagebox.showerror('检查风险与止盈参数','请输入有效数字。'+str(exc));return
        if self.strict_enabled() and mode!='paper':
            return messagebox.showerror('严格确认','帖子严格确认仅限本地模拟。请在策略中取消「AI 确认开单」并点击「应用方案」，同时关闭两项确认。')
        if cfg.ai and mode!='paper':
            messagebox.showerror('AI 仅供模拟','请切换到本地模拟，或在策略窗口关闭 AI 确认。')
            return
        if cfg.rule.news and not any(k in self.sources for k in ('AiCoin','律动')):
            messagebox.showerror('快讯未授权','请先在「数据源」配置 AiCoin 或律动，或关闭快讯过滤。')
            return
        if cfg.fixed:
            logging.info('每户每仓目标 %.5f U · 名义价值按各户实际杠杆计算 · 超风险预算跳过',cfg.fixed)
        n=int(self.count.get())
        keys=[None]*n
        if mode!='paper':
            keys=list(self.accounts[mode])
            if len(keys)!=n:
                desktools.api(self,mode)
                return
            if cfg.exit_minutes and not messagebox.askyesno('确认反转离场',f'持仓达到 {cfg.exit_minutes} 分钟且收盘趋势反转时，将自动市价平仓。包含已持有的受管仓位，暂停开仓期间仍执行。确定启用？'):return
            if mode=='live':
                if not messagebox.askyesno('实盘风险与免责声明',desktools.DISCLAIMER+'\n\n已阅读并同意继续？'):return
                sizing=f"每户每仓目标保证金 {cfg.fixed:g} U，名义金额可超过自动模式的 15 U。 " if cfg.fixed else "按风险自动定仓，名义上限 15 U。 "
                hint=sizing+("边扫边开，未等完整市场排名。 " if cfg.early else "")+f"策略 {strategies.NAMES[cfg.rule.style]}，将自动交易 {n} 个真实账户，{self.margin.get()}，杠杆 {self.mult.get()}。每户最多 {cfg.slots} 仓，单笔预算 {cfg.budget} U，日预算 {cfg.day_limit} U。实盘当日连续亏损 10 次暂停新开仓（原 3 次），日亏金额限制独立生效。全仓可能损失共享余额。\n无法保证同时成交。仅限已授权账户，输入 LIVE-50 确认。"
                if simpledialog.askstring('实盘确认',hint)!='LIVE-50':return
        self.files=[]
        for v in self.metrics[:3]:v.set('—')
        for w,_ in self.settings:w.config(state='disabled')
        self.snapshot=[]
        self.session=pulse.Session()
        if mode=='paper':self.session.study=getattr(self,'study',None)
        self.session.tiers.relay=bulletin.relay
        self.session.notice=self.channel.emit
        if mode=='paper':self.session.tier_keys=self.sources.get('币安')
        self.session.feeds={k:v for k,v in self.sources.items() if k in ('AiCoin','律动')}
        def job():
            try:pulse.run(mode,keys,self.stop,cfg,lambda files:setattr(self,'files',files),self.session)
            except Exception as e:
                msg=pulse.failure(e)
                self.channel.emit('机器人运行中断，请在币安核查账户和保护单')
                logging.error('运行已中断 %s。检查网络、账户、重复启动及持仓。',msg)
        self.stop.clear()
        self.box.config(state='disabled')
        self.startbtn.config(state='disabled')
        self.worker=threading.Thread(target=job,daemon=True)
        self.worker.start()
        logging.info('%s 正在连接币安…',self.mode.get())
    def pause(self):
        if self.pausefile.exists():self.pausefile.unlink()
        else:self.pausefile.touch()
        self.channel.emit(('【模拟】' if self.mode.get()=='本地模拟' else self.mode.get())+('已暂停新开仓' if self.pausefile.exists() else '已取消手动暂停，仍须满足冷却及风控'))
        logging.info('已暂停新开仓' if self.pausefile.exists() else '已允许新开仓')
    def halt(self):
        if self.worker and not self.stop.is_set():
            if self.mode.get()!='本地模拟' and not messagebox.askyesno('停止运行','停止后不会自动平仓，确认已检查持仓？'):return False
            self.stop.set()
        return True
    def close(self):
        if self.installing:
            messagebox.showinfo(updater.NAME,"请等待校验完成后关闭")
            return
        if self.halt():
            try:self.remember()
            except (ValueError,OSError):
                if not messagebox.askyesno('未保存','参数无效或无法写入。保留之前的设置并关闭？'):return
            if self.worker:self.closing=True
            else:self.root.destroy()
    def render(self):
        self.table.delete(*self.table.get_children())
        query=self.search.get().strip().upper()
        sign={'全部合约':0,'24h 涨榜':1,'24h 跌榜':-1}[self.board.get()]
        rows=self.rows if not sign else sorted((r for r in self.rows if int(r.get('rank') or 0)*sign>0),key=lambda r:abs(int(r['rank'])))
        for r in rows:
            rank=int(r.get('rank') or 0)
            label=(('涨' if rank>0 else '跌')+str(abs(rank))) if rank else '—'
            side=r.get('side','')
            if query not in r['symbol'].upper() or (self.only.get() and side not in ('1','-1')):continue
            def num(k):return format(float(r[k]),'.2f') if r.get(k) else '—'
            self.table.insert('','end',values=(r['symbol'],r['market'],label,num('change24'),r.get('close') or '—',num('rsi14_1m'),num('volume_ratio'),{'1':'做多','-1':'做空','0':'观望'}.get(side,'—'),num('score'),r.get('oi') or '—',r.get('news') or '—','候选' if r['eligible']=='True' else '仅分析',r.get('filtered') or r['status']),tags=(side,))
    def refresh(self):
        mode=MODES[self.mode.get()]
        states=self.states()
        self.snapshot=states
        self.portfolio(states)
        if states:
            self.metrics[0].set('%.4f'%sum(s.get('wallet',s['balance']) for s in states))
            self.metrics[1].set('%.4f'%sum(s['free'] for s in states) if mode!='paper' else '模拟账户')
            self.metrics[2].set('%d / %s'%(sum(len(pulse.holdings(s)) for s in states),len(states)*int(self.slots.get()) if MODES[self.mode.get()]=='live' else '∞'))
        f=BASE/(mode+'_scan.csv')
        if f.exists() and self.stamp!=f.stat().st_mtime_ns:
            with f.open(encoding='utf-8-sig',newline='') as h: rows=list(csv.DictReader(h))
            self.rows=sorted(rows,key=lambda r:(r.get('side') in ('1','-1'),float(r.get('score') or 0)),reverse=True)
            self.stamp=f.stat().st_mtime_ns
            self.metrics[3].set('%s / %s'%(sum(r['status']=='ok' for r in rows),len(rows)))
            self.metrics[4].set(str(sum(r['eligible']=='True' and r.get('side') in ('1','-1') for r in rows)))
            self.note.set(rows[0].get('strategy','上轮')+'   '+time.strftime('%H:%M:%S',time.localtime(float(rows[0]['end_ms'])/1000)))
            self.render()
    def tick(self):
        wake=BASE/'activate.flag'
        if wake.exists():
            try:
                wake.unlink()
                self.root.deiconify()
                self.root.lift()
                self.root.focus_force()
            except OSError:pass
        if not self.checkq.empty():
            rev,results,error=self.checkq.get()
            self.querying=False
            self.box.config(state='readonly')
            self.count.config(state='readonly')
            self.startbtn.config(state='normal')
            if rev!=self.balance_rev:
                if self.pending_balance:self.inquiry(True)
            elif error:
                logging.error('查询失败 %s，检查权限、网络、时间与 IP',error)
                if self.api_status is not None and self.api_status.winfo_exists():
                    self.api_status.config(text=f'查询失败 {error} · 核对权限、时间、IP 后重试')
            else:
                self.preview=results
                if self.api_status is not None and self.api_status.winfo_exists():
                    self.api_status.config(text=f'已核对 {len(results)} 户 · 末户钱包 {results[-1][0]:.4f} U · 可用 {results[-1][1]:.4f} U')
                for i in (0,1):self.metrics[i].set('%.4f'%sum(v[i] for v in self.preview))
                logging.info('余额查询完成 · 仅为本次快照，未启动交易')

        if self.worker and not self.worker.is_alive():
            self.worker=None
            if self.closing:self.root.destroy();return
            self.box.config(state='readonly')
            self.startbtn.config(state='normal')
            for w,state in self.settings:w.config(state=state)
        paused=self.pausefile.exists()
        label='消息推送' if not self.channel.config else ('推送失败' if '失败' in self.channel.status else '含模拟 ✓' if self.channel.paper else '推送开 ✓')
        if self.pushbtn.title!=label:self.pushbtn.config(text=label)
        self.pausebtn.config(text='恢复开仓' if paused else '暂停开仓')
        wait=max([0]+[int(s.get('cool',0)-time.time()+.999) for s in self.snapshot])
        if MODES[self.mode.get()] in ('demo','paper'):wait=0
        info='已暂停开仓' if paused else '等待行情' if getattr(self.session,'quote_wait',False) else f'冷却 {wait//60:02d}:{wait%60:02d}' if wait else '运行中'
        self.status.set('正在查询余额' if self.querying else '只读快照' if self.preview else '已停止' if not self.worker else '正在停止' if self.stop.is_set() else self.mode.get()+' · '+info)
        try:self.refresh()
        except (OSError,ValueError,KeyError,IndexError):pass
        while not self.q.empty():
            self.log.config(state='normal')
            self.log.insert('end',self.q.get()+'\n')
            if int(self.log.index('end').split('.')[0])>250:self.log.delete('1.0','50.0')
            self.log.see('end')
            self.log.config(state='disabled')
        self.root.after(700,self.tick)

if __name__=='__main__':
    if '--jx-check' in sys.argv:
        try:
            from websockets.sync.client import connect
            pulse.rehearsal()
            pulse.rehearsal_checks()
            if os.name=='nt' and alerts.unprotect(alerts.protect(b'JX offline check'))!=b'JX offline check':raise ValueError()
            probe=tk.Tk()
            probe.withdraw()
            probe.update_idletasks()
            probe.destroy()
        except Exception:sys.exit(1)
        sys.exit(0)
    if os.name=='nt':
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('JX.Trading.Desktop')
    instance=WindowLock(BASE)
    if instance.acquire():
        try:
            root=tk.Tk()
            if bulletin.launch(root):App(root).root.mainloop()
        finally:instance.close()
