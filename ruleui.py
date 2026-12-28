from desktools import paint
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
        tk.Radiobutton(line,variable=style,value=i,text=name,indicatoron=0,bd=0,bg=card,fg=text,
            activebackground=paint('#385776'),activeforeground=text,selectcolor=paint('#08775c'),
            font=(font,10,'bold'),padx=12,pady=7,command=lambda:populate(st.PRESETS[style.get()])).pack(side='left',padx=3)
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
        ('extreme','RSI 下限（上限 = 100 − 下限）','10 – 45')]):
        tk.Label(grid,text=title,font=(font,10),bg=card,fg=text).grid(row=i,column=0,sticky='w',pady=6)
        entry=ttk.Combobox(grid,values=('双向','只做多','只做空'),width=10,state='readonly') if not i else ttk.Entry(grid,width=12)
        entry.grid(row=i,column=1,padx=15)
        fields[k]=entry
        tk.Label(grid,text=hint,bg=card,fg=muted,font=(font,9)).grid(row=i,column=2,sticky='w')
    def populate(rule):
        desc.set(st.HELP[rule.style])
        fields['direction'].current((0,1,-1).index(rule.direction))
        for k,entry in list(fields.items())[1:]:
            entry.config(state='normal')
            entry.delete(0,'end')
            entry.insert(0,getattr(rule,k))
            if ((k in ('top','minimum') and not rule.style) or (k=='lookback' and rule.style==2)
                or (k=='extreme' and rule.style!=3)):entry.config(state='disabled')
    def save():
        try:
            data={k:(int if k in ('top','lookback','extreme') else float)(e.get()) for k,e in list(fields.items())[1:]}
            rule=st.Rule(style=style.get(),direction=(0,1,-1)[fields['direction'].current()],**data)
        except ValueError:
            messagebox.showerror('参数错误','请按右侧范围填写，名次、根数和 RSI 请填整数。',parent=w)
            return
        if ui.worker or ui.installing:return
        ui.rule=rule
        ui.rulebtn.config(text=st.NAMES[rule.style])
        w.destroy()
    populate(ui.rule)
    tk.Label(w,text='仅用已收盘 K 线。方案未经实盘验证，建议先模拟。',bg=bg,fg=muted,font=(font,9)).pack(anchor='w',pady=12)
    tk.Button(w,text='应用方案',command=save,bg=green,fg=bg,relief='flat',font=(font,10,'bold'),padx=17,pady=5).pack(side='right')
    tk.Button(w,text='恢复预设',command=lambda:populate(st.PRESETS[style.get()]),bg=card,fg=text,relief='flat',padx=12,pady=5).pack(side='right',padx=10)
    w.update_idletasks()
    w.geometry('+%d+%d'%(max(0,ui.root.winfo_rootx()+(ui.root.winfo_width()-w.winfo_width())//2),max(0,ui.root.winfo_rooty()+45)))
    return w
