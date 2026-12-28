"""Optional anonymous release feedback. No access to account or order state."""
import json,secrets,time,urllib.request,urllib.error,webbrowser
import tkinter as tk
from tkinter.scrolledtext import ScrolledText
import desktools as ui

URL='https://jx-paper-beta.gabledanchor1024.chatgpt.site'
NEWS="""实盘当日连续亏损暂停门槛从 3 次调整到 10 次，按北京时间跨日重置。一次核对中多仓同时平仓按余额净变化合并计次。亏损风险可能增大。
本地模拟和测试网取消连亏次数限制。单笔预算、每日金额风控、冷却与持仓上限仍有效。
手机练习可选 1–125×，在线优先使用真实档位。新增连接诊断与公开模拟测试页。"""

def identity():
    f=ui.BASE/'feedback44.id'
    try:
        k=f.read_text('ascii').strip()
        if len(k)==48 and all(v in '0123456789abcdef' for v in k):return k
    except OSError:pass
    k=secrets.token_hex(24)
    f.parent.mkdir(exist_ok=True,parents=True)
    f.write_text(k,encoding='ascii')
    return k

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kw):return None

def request(action,params):
    raw=json.dumps(dict(key=identity(),action=action,**params)).encode()
    req=urllib.request.Request(URL+'/feedback',data=raw,headers={'Content-Type':'application/json'})
    try:
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=9) as reply:
            return json.loads(reply.read(80000))
    except urllib.error.HTTPError as e:
        if e.code in (400,429):return json.loads(e.read(1000))
        raise

def show(app):
    w=ui.dialog(app,'版本公告   ·   V4.4')
    ui.label(w,NEWS,ui.TEXT)
    status=ui.label(w,'公开匿名反馈，请勿填写 API 密钥、账户或联系方式。')
    now=dict(vote=0,cursor=None,busy=False)
    f=ui.row(w)
    def send(action='read',**params):
        if now['busy']:return
        now['busy']=True
        status.config(text='正在同步…')
        def result(x):
            now['busy']=False
            if not x or 'comments' not in x:
                status.config(text=(x or {}).get('error','反馈服务未连接，可打开网页版查看。'));return
            now.update(vote=x['mine'],cursor=x['comments'][-1]['id'] if x['more'] else None)
            for b,count,d,name in [(up,x['likes'],1,'赞'),(down,x['dislikes'],-1,'踩')]:
                b.primary=now['vote']==d
                b.config(text=f'{name}  {count}')
            if action=='post' and entry.get()==params['body']:entry.delete(0,'end')
            more.config(state='normal' if now['cursor'] else 'disabled')
            box.config(state='normal')
            if not params.get('cursor'):box.delete('1.0','end')
            for item in x['comments']:
                stamp=time.strftime('%m-%d %H:%M',time.localtime(item['created']/1000))
                box.insert('end',('我' if item['mine'] else '测试者')+'   '+stamp+'\n','stamp')
                box.insert('end',item['body']+'\n\n')
                if item['mine']:
                    tag='remove'+str(item['id'])
                    box.insert('end','删除我的这条评论\n\n',tag)
                    box.tag_config(tag,foreground=ui.GREEN)
                    box.tag_bind(tag,'<Button-1>',lambda e,i=item['id']:remove(i))
            if not x['total']:box.insert('end','暂无评论，欢迎留下测试体验。')
            box.config(state='disabled')
            status.config(text=f"公开评论 {x['total']} 条   ·   再点取消投票   ·   不要发布隐私信息")
        ui.background(w,refresh,lambda:request(action,params),result)
    def remove(i):
        if ui.messagebox.askyesno('删除评论','确定删除这条公开评论？',parent=w):send('delete',id=i)
    def vote(d):send('vote',vote=0 if now['vote']==d else d)
    up=ui.Capsule(f,'赞  —',lambda:vote(1),width=83)
    down=ui.Capsule(f,'踩  —',lambda:vote(-1),width=83)
    for b in (up,down):b.pack(side='left',padx=3)
    refresh=ui.btn(f,'刷新',send)
    ui.btn(f,'公开测试页',lambda:webbrowser.open(URL+'/#news'))
    box=ScrolledText(w,width=53,height=8,wrap='char',bg=ui.CARD,fg=ui.TEXT,font=(ui.FONT,10),relief='flat',padx=10,pady=8)
    box.pack(fill='both',expand=True)
    box.tag_config('stamp',foreground=ui.GREEN)
    f=ui.row(w)
    entry=ui.ttk.Entry(f,width=29)
    entry.pack(side='left',expand=True,fill='x',padx=4)
    def post():
        msg=entry.get()
        if not 1<=len(msg.strip())<=240:status.config(text='请输入 1 至 240 字');return
        send('post',body=msg)
    ui.btn(f,'公开发布',post)
    more=ui.btn(f,'更早评论',lambda:send(cursor=now['cursor']))
    send()
    return w
