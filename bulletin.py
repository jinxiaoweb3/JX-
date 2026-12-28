"""JX 4.6 preview. Device session stays in process memory."""
import json,secrets,time,urllib.request,urllib.error,webbrowser
import tkinter as tk
from tkinter.scrolledtext import ScrolledText
import desktools as ui

URL='https://jx-paper-beta.gabledanchor1024.chatgpt.site'
NEWS='每个账号每个版本只能赞或踩一次。请勿公开联系方式或密钥。'
token=''
expires=0

def launch(root):
    root.withdraw()
    w=tk.Toplevel(root)
    w.title('JX  ·  账号登录')
    w.configure(bg=ui.BG,padx=24,pady=22)
    ui.label(w,'登录 JX 自动交易机器人',ui.TEXT,16)
    ui.label(w,'用 ChatGPT 已验证邮箱登录网页，首次激活需邀请码。\n进入「我的」生成设备验证码，5 分钟内粘贴到下方。')
    ui.btn(ui.row(w),'打开网页登录',lambda:webbrowser.open(URL+'/preview46#device'))
    e=ui.secret(w,'一次性设备验证码')
    status=ui.label(w,'设备会话最长 12 小时。请勿分享验证码。')
    def done(x):
        global token,expires
        t=(x or {}).get('token','')
        if len(t)!=64 or any(c not in '0123456789abcdef' for c in t):
            status.config(text=(x or {}).get('error','登录失败，请核查网络和验证码。'))
            return
        token=t
        expires=time.monotonic()+43190
        w.destroy()
    def login():
        code=e.get().strip()
        if len(code)!=20:
            status.config(text='请粘贴 20 位设备验证码')
            return
        ui.background(w,b,lambda:request('redeem',dict(code=code)),done)
    b=ui.btn(ui.row(w),'验证并进入',login)
    root.wait_window(w)
    if token:root.deiconify()
    else:root.destroy()
    return bool(token)

def relay():
    if not token:raise ValueError()
    req=urllib.request.Request(URL+'/market/tiers',headers={'X-JX-Device':token})
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=10) as reply:
        return json.loads(reply.read(16000000))

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kw):return None

def request(action,params):
    raw=json.dumps(dict(action=action,version='4.6.0',**params)).encode()
    req=urllib.request.Request(URL+'/feedback',data=raw,headers={'X-JX-Device':token or 'pairing','Content-Type':'application/json'})
    try:
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=9) as reply:
            return json.loads(reply.read(80000))
    except urllib.error.HTTPError as e:
        if e.code in (400,401,403,409,429):return json.loads(e.read(1000))
        raise

def show(app):
    w=ui.dialog(app,'版本公告   ·   V4.6')
    notice=ui.label(w,NEWS,ui.TEXT)
    status=ui.label(w,'账号反馈，请勿填写 API 密钥、账户或联系方式。')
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
            notice.config(text=x.get('body',NEWS)[:110])
            now.update(vote=x['mine'],cursor=x['comments'][-1]['id'] if x['more'] else None)
            for b,count,d,name in [(up,x['likes'],1,'赞'),(down,x['dislikes'],-1,'踩')]:
                b.primary=now['vote']==d
                b.config(text=f'{name}  {count}')
            if action=='post' and entry.get('1.0','end-1c')==params['body']:entry.delete('1.0','end')
            more.config(state='normal' if now['cursor'] else 'disabled')
            box.config(state='normal')
            if not params.get('cursor'):box.delete('1.0','end')
            for item in x['comments']:
                stamp=time.strftime('%m-%d %H:%M',time.localtime(item['created']/1000))
                box.insert('end',item.get('badge','测试者')+'   '+stamp+'\n','stamp')
                box.insert('end',item['body']+'\n\n')
                heart='like'+str(item['id'])
                box.insert('end','👍 '+str(item.get('hearts',0))+'  ',heart)
                box.tag_config(heart,foreground=ui.GREEN)
                if not item.get('liked'):
                    box.tag_bind(heart,'<Button-1>',lambda e,i=item['id']:send('like',id=i))
                box.insert('end','\n')
                if item['mine']:
                    tag='remove'+str(item['id'])
                    box.insert('end','删除我的这条评论\n\n',tag)
                    box.tag_config(tag,foreground=ui.GREEN)
                    box.tag_bind(tag,'<Button-1>',lambda e,i=item['id']:remove(i))
            if not x['total']:box.insert('end','暂无评论，欢迎留下测试体验。')
            box.config(state='disabled')
            status.config(text=f"公开评论 {x['total']} 条   ·   {x.get('badge','')} · 投票不可修改   ·   不要发布隐私信息")
        ui.background(w,refresh,lambda:request(action,params),result)
    def remove(i):
        if ui.messagebox.askyesno('删除评论','确定删除这条公开评论？',parent=w):send('delete',id=i)
    def vote(d):
        if not now['vote'] and ui.messagebox.askyesno('确认投票','提交后无法修改，确定吗？',parent=w):send('vote',vote=d)
    up=ui.Capsule(f,'赞  —',lambda:vote(1),width=83)
    down=ui.Capsule(f,'踩  —',lambda:vote(-1),width=83)
    for b in (up,down):b.pack(side='left',padx=3)
    refresh=ui.btn(f,'刷新',send)
    ui.btn(f,'公告与统计',lambda:webbrowser.open(URL+'/preview46#news'))
    box=ScrolledText(w,width=53,height=8,wrap='char',bg=ui.CARD,fg=ui.TEXT,font=(ui.FONT,10),relief='flat',padx=10,pady=8)
    ui.btn(f,'AI 回测',lambda:webbrowser.open(URL+'/preview46#lab'))
    box.tag_config('stamp',foreground=ui.GREEN)
    f=ui.row(w)
    for emoji in ['👍','🔥','🚀','❤️','😂','👏','🤔','🐛']:
        tk.Button(f,text=emoji,command=lambda v=emoji:entry.insert('insert',v),relief='flat',bg=ui.CARD,fg=ui.TEXT).pack(side='left',padx=3)
    f=ui.row(w)
    entry=tk.Text(f,width=27,height=3,wrap='char',bg=ui.CARD,fg=ui.TEXT,insertbackground=ui.TEXT,font=(ui.FONT,11),highlightbackground=ui.GREEN,highlightthickness=1)
    entry.pack(side='left',expand=True,fill='x',padx=4)
    def post():
        msg=entry.get('1.0','end-1c')
        if not 1<=len(msg.strip())<=240:status.config(text='请输入 1 至 240 字');return
        send('post',body=msg)
    ui.btn(f,'公开发布',post)
    more=ui.btn(f,'更早评论',lambda:send(cursor=now['cursor']))
    box.pack(fill='both',expand=True)
    entry.focus_set()
    send()
    return w
