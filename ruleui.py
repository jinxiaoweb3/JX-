from desktools import paint
from desktools import Capsule
import tkinter as tk
from tkinter import ttk,messagebox
import strategies as st

def edit(ui,bg,card,text,green,muted,font):
    if ui.worker or ui.installing:return
    w=tk.Toplevel(ui.root)
    w.title('策略方案  ·  JX')
    w.configure(bg=bg,padx=22,pady=18)
    w.transient(ui.root)
    w.resizable(False,False)
    w.grab_set()
    tk.Label(w,text='策略方案',font=(font,16,'bold'),fg=text,bg=bg).pack(anchor='w')
    line=tk.Frame(w,bg=bg)
    line.pack(fill='x',pady=10)
    style=tk.IntVar(value=ui.rule.style)
    desc=tk.StringVar()
    for i,name in enumerate(st.NAMES):
        Capsule(line,name,lambda:populate(st.PRESETS[style.get()]),style,i,width=111).grid(row=i//4,column=i%4,padx=3,pady=2)
    tk.Label(w,textvariable=desc,wraplength=480,justify='left',fg=green,bg=bg,font=(font,10)).pack(anchor='w',pady=(0,12))
    grid=tk.Frame(w,bg=card,padx=16,pady=12)
    grid.pack(fill='x')
    fields={}
    for i,(k,title,hint) in enumerate([
        ('direction','交易方向','按所选方向过滤'),
        ('top','涨榜、跌榜各取前 N 名','1 – 200'),
        ('minimum','24h 最小涨跌幅绝对值 (%)','0 – 1000'),
        ('volume','最低量比','0.5 – 20'),
        ('lookback','突破回看根数','1 – 30'),
        ('distance','距 EMA9 上限 (%)','0.1 – 5'),
        ('extreme','RSI 下限（上限 = 100 − 下限）','10 – 45'),
        ('oi','5m OI 最小增幅 (%)','0 关闭 · 最高 50')]):
        tk.Label(grid,text=title,font=(font,10),bg=card,fg=text).grid(row=i,column=0,sticky='w',pady=3)
        entry=ttk.Combobox(grid,values=('双向','只做多','只做空'),width=10,state='readonly') if not i else ttk.Entry(grid,width=12)
        entry.grid(row=i,column=1,padx=15)
        fields[k]=entry
        tk.Label(grid,text=hint,bg=card,fg=muted,font=(font,9)).grid(row=i,column=2,sticky='w')
    tk.Label(grid,text='快讯过滤 · 近 10 分钟',font=(font,10),bg=card,fg=text).grid(row=8,column=0,sticky='w')
    news=ttk.Combobox(grid,values=('关闭','拦截逆向','同向确认'),width=10,state='readonly')
    news.grid(row=8,column=1,pady=4)
    tk.Label(grid,text='需在数据源授权',bg=card,fg=muted,font=(font,9)).grid(row=8,column=2,sticky='w')
    def populate(rule):
        news.current(rule.news)
        news.configure(state='disabled' if rule.style==7 else 'readonly')
        desc.set(st.HELP[rule.style])
        fields['direction'].current((0,1,-1).index(rule.direction))
        for k,entry in list(fields.items())[1:]:
            entry.config(state='normal')
            entry.delete(0,'end')
            entry.insert(0,getattr(rule,k))
            if ((k in ('top','minimum') and not rule.style) or (k=='lookback' and rule.style in (2,5))
                or (k=='extreme' and rule.style!=3)):entry.config(state='disabled')
    ai=tk.BooleanVar(value=ui.ai_enabled())
    if ui.strict_enabled():
        tk.Label(w,text='已启用帖子严格确认。取消 AI 并应用方案会同时关闭严格确认，保留帖子统计。',
                 bg=bg,fg=green,font=(font,9)).pack(anchor='w')
    tk.Checkbutton(w,text='AI 确认开单 · 仅本地模拟，验证优于基准且同向评分 ≥ 55',variable=ai,
        bg=bg,fg=text,selectcolor=card,activebackground=bg,activeforeground=text,font=(font,10)).pack(anchor='w')
    def save():
        try:
            data={k:(int if k in ('top','lookback','extreme') else float)(e.get()) for k,e in list(fields.items())[1:]}
            rule=st.Rule(style=style.get(),news=news.current(),direction=(0,1,-1)[fields['direction'].current()],**data)
        except ValueError:
            messagebox.showerror('参数错误','名次、根数和 RSI 请填整数。增仓突破和快讯共振要求 OI 最小增幅大于 0。',parent=w)
            return
        if ui.apply_strategy(rule,ai.get()):w.destroy()
    populate(ui.rule)
    tk.Label(w,text='OI 使用币安主网数据。启用的外部数据不可用时不新开仓。',bg=bg,fg=muted,font=(font,9)).pack(anchor='w',pady=12)
    Capsule(w,'应用方案',save,primary=True).pack(side='right')
    Capsule(w,'恢复预设',lambda:populate(st.PRESETS[style.get()])).pack(side='right',padx=10)
    w.update_idletasks()
    w.geometry('+%d+%d'%(max(0,ui.root.winfo_rootx()+(ui.root.winfo_width()-w.winfo_width())//2),max(0,ui.root.winfo_rooty()+45)))
    return w
