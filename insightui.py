"""JX Windows 5.0. Local research and user-triggered OpenAI Q&A."""
import time,tkinter as tk
from tkinter import ttk,filedialog,messagebox
from tkinter.scrolledtext import ScrolledText
import desktools as ui
import insights,strategies

def area(parent,height):
    return ScrolledText(parent,font=(ui.FONT,10),height=height,width=68,relief='flat',wrap='char',
        bg=ui.CARD,fg=ui.TEXT,insertbackground=ui.TEXT,padx=12,pady=9,spacing2=3)

def panel(app):
    if not hasattr(app,'study'):
        app.study=insights.Study(app.study_path)
    study=app.study
    if app.mode.get()=="本地模拟":app.session.study=study
    w=ui.dialog(app,'JX 5.0.1   ·   量化研究助手')
    w.geometry(f'{min(810,w.winfo_screenwidth()-50)}x{min(710,w.winfo_screenheight()-90)}')
    book=ttk.Notebook(w)
    book.pack(fill='both',expand=True)
    chat,feed,review=[tk.Frame(book,bg=ui.BG,padx=10,pady=6) for _ in range(3)]
    for frame,name in zip((chat,feed,review),('  问 AI  ','  帖子数据源  ','  学习记录  ')):book.add(frame,text=name)

    ui.label(chat,'仅发送本窗口的问题和最近三轮对话。可选附带公开行情，不读取余额、仓位、API 配置或日志。')
    key=ui.secret(chat,'个人 OpenAI API Key · 仅本窗口使用，API 单独计费')
    history=[]
    snapshot=tk.StringVar()
    use=tk.BooleanVar()
    selection=app.table.selection()
    if selection:
        values=app.table.item(selection[0],'values')
        if len(values)>1:
            for row in app.rows:
                if row.get('symbol')==values[0] and row.get('market')==values[1]:
                    try:snapshot.set(insights.public_context(row))
                    except ValueError:pass
                    break
    check=tk.Checkbutton(chat,variable=use,text='附带选中合约的公开扫描快照' if snapshot.get() else '如需行情，请先在市场扫描选中一行，再打开问答',
        state='normal' if snapshot.get() else 'disabled',bg=ui.BG,fg=ui.TEXT,selectcolor=ui.CARD,activebackground=ui.BG)
    check.pack(anchor='w')
    if snapshot.get():ui.label(chat,snapshot.get())
    transcript=area(chat,10)
    transcript.tag_config('title',foreground=ui.GREEN)
    def append(name,text):
        transcript.configure(state='normal')
        transcript.insert('end',name+'\n','title')
        transcript.insert('end',text+'\n\n')
        transcript.see('end')
        transcript.configure(state='disabled')
    append('JX · 只读问答','可以问我为什么有信号却没有开仓，或怎样比较 1 分钟和 15 分钟策略。回答不能执行交易。请勿提交密钥、账号或私人信息。')
    bottom=tk.Frame(chat,bg=ui.BG)
    bottom.pack(side='bottom',fill='x')
    query=area(chat,3)
    query.pack(side='bottom',fill='x',pady=6)
    transcript.pack(fill='both',expand=True)
    def clear():
        history.clear()
        transcript.config(state='normal')
        transcript.delete('1.0','end')
        transcript.config(state='disabled')
    def submit():
        if send.busy:return
        question=query.get('1.0','end-1c').strip()
        credential=key.get().strip()
        if not credential or not question:return messagebox.showinfo('问 AI','请先填写 OpenAI API Key 和问题。',parent=w)
        context=snapshot.get() if use.get() else ''
        previous=list(history)
        send.config(text='等待回答…')
        reset.config(state='disabled')
        query.config(state='disabled')
        def task():
            try:return True,insights.ask(credential,question,context,previous)
            except ValueError as exc:return False,str(exc)
        def done(result):
            reset.config(state='normal')
            send.config(text='发送问题')
            query.config(state='normal')
            if not result or not result[0]:
                append('未完成',result[1] if result else '未收到可用回答')
                return
            append('你',question)
            append('OpenAI · GPT-5 mini',result[1])
            history.extend([dict(role='user',content=question),dict(role='assistant',content=result[1])])
            del history[:-6]
            query.delete('1.0','end')
        ui.background(w,send,task,done)
    send=ui.btn(bottom,'发送问题',submit)
    reset=ui.btn(bottom,'清空对话',clear)
    ui.btn(bottom,'清空密钥',lambda:key.delete(0,'end'))
    query.bind('<Control-Return>',lambda e:(submit(),'break')[1])

    
    ui.label(feed,'X 每 5 分钟最多读取 100 条，可能计费。留空用户名搜索币圈话题，模拟扫描后轮换加入合约代码。')
    bearer=ui.secret(feed,'X Bearer Token · 仅本次采集使用，留空不联网读取 X')
    ui.label(feed,'X 用户名 · 留空搜全市场话题，或指定 1–8 个账号，逗号分隔')
    authors=ttk.Entry(feed)
    authors.pack(fill='x')
    path=tk.StringVar()
    def pick():
        f=filedialog.askopenfilename(parent=w,filetypes=[('已授权的帖子','*.jsonl')])
        if f:path.set(f)
    f=ui.row(feed)
    ui.btn(f,'选择 JSONL',pick)
    ttk.Entry(f,textvariable=path).pack(side='left',fill='x',expand=True)
    ui.label(feed,'广场、快讯、社区等授权 JSONL 文件每 5 分钟重读。关闭窗口仍在采集，退出 JX 停止。')
    status=ui.label(feed,'')
    def start():
        token=bearer.get().strip()
        names=[v.strip().lstrip('@') for v in authors.get().replace('，',',').split(',') if v.strip()]
        if token and not messagebox.askyesno('X API','每 5 分钟最多 100 条，一天最多读取 28,800 条，可能产生较高费用。开始采集？',parent=w):return
        try:
            study.start(token,names,path.get().strip())
            bearer.delete(0,'end')
        except ValueError as exc:messagebox.showwarning('数据源',str(exc),parent=w)
    def stop():
        study.stop.set()
        study.status='已请求停止 · 不再发起下一轮请求'
    f=ui.row(feed)
    ui.btn(f,'开始自动采集',start)
    ui.btn(f,'停止采集',stop)
    ui.label(feed,'模拟开仓筛选 · 重启后需重新勾选',ui.TEXT,13)
    strict=tk.BooleanVar(value=study.strict)
    def apply():
        if app.worker or app.mode.get()!='本地模拟':
            strict.set(study.strict)
            return messagebox.showinfo('仅限本地模拟','先停止机器人并切换至本地模拟，再更改筛选模式。',parent=w)
        study.strict=strict.get()
        if study.strict:
            study.previous_ai=app.ai.get()
            app.ai.set(True)
        else:app.ai.set(study.previous_ai)
        app.rulebtn.config(text=('AI · ' if app.ai.get() else '')+strategies.NAMES[app.rule.style])
    tk.Checkbutton(feed,variable=strict,command=apply,text='严格确认 · K 线策略 + AI + 帖子同向，限本地模拟',bg=ui.BG,fg=ui.TEXT,selectcolor=ui.CARD).pack(anchor='w')
    ui.label(feed,'先运行本地模拟积累记录。勾选后需至少两位作者同向，每个来源该方向至少 10 个已验证样本，平滑命中率不低于 55%，且平均净变化为正。无确认时不开新仓。')

    ui.label(review,'近 30 天 · 15 分钟方向统计',ui.TEXT,13)
    ui.label(review,'本地模拟扫描时自动验证。以收到帖子后的首个完整分钟收盘价计入，扣除双边合计 0.14% 的费用和滑点假设，不含资金费和杠杆。命中率不等于实际交易胜率。')
    log=area(review,15)
    log.pack(fill='both',expand=True)
    def refresh():
        live=study.thread and study.thread.is_alive() and not study.stop.is_set()
        status.config(text=('运行中   ' if live else '未运行   ')+study.status)
        if book.index('current')==2:
            stats,items=study.snapshot()
            count,topics,coins=study.trends(time.time())
            show=lambda pairs:'  '.join(f'{k} {v}' for k,v in pairs) or '暂无'
            out=[f'近 1 小时 · 去重 {count} 条',show(topics),show(coins),'','近 30 天 · 单币帖后 15 分钟价格变化（非交易收益）']
            for topic,n,mean,absolute in study.reactions(time.time()):
                out.append(f'{topic}   {n} 条   均值 {mean:+.2%}   平均绝对变化 {absolute:.2%}')
            out.append('\n方向验证 · 已扣估计成本')
            for source,d,total,n,wins,mean in stats:
                out.append('%s  %s   已验证 %d / %d   '%(source,'多' if d==1 else '空',n,total)+('命中 %.1f%%   均值 %+.3f%%'%(100*wins/n,mean*100) if n else '样本等待验证'))
            if not stats:out.append('暂无样本。开启采集和本地模拟，保持合约扫描运行。')
            out.append('\n最近接收')
            for symbol,d,src,seen,ret in items:
                out.append('%s   %s   %s   %s   %s'%(time.strftime('%m-%d %H:%M',time.localtime(seen)),src,symbol,'多' if d==1 else '空',('等待验证' if time.time()-seen<3600 else '缺少行情') if ret is None else '%+.3f%%'%(ret*100)))
            log.config(state='normal')
            log.delete('1.0','end')
            log.insert('end','\n'.join(out))
            log.config(state='disabled')
        w.after(3000,refresh)
    refresh()
    return w
