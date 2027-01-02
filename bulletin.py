"""JX 5.0.2 stable. Device session stays in process memory."""
import re,base64,io,desktopnet,json,secrets,time,urllib.request,urllib.error,webbrowser
import tkinter as tk
from tkinter.scrolledtext import ScrolledText
import desktools as ui

URL='https://jx-paper-beta.gabledanchor1024.chatgpt.site'
NEWS='每个账号每个版本只能赞或踩一次。请勿公开联系方式或密钥。'
token=''
expires=0
badge=''

def launch(root):
    root.withdraw()
    w=tk.Toplevel(root)
    w.title('JX  ·  账号登录')
    w.configure(bg=ui.BG,padx=24,pady=22)
    ui.label(w,'登录 JX 自动交易机器人',ui.TEXT,16)
    ui.label(w,'通过系统浏览器验证 ChatGPT 账号，首次激活需邀请码。\n仅打开电脑授权页。管理员发布公告前请勾选管理权限。')
    f=ui.row(w)
    ui.btn(f,'验证桌面账号',lambda:webbrowser.open(URL+'/desktop'))
    ui.btn(f,'连接诊断',lambda:desktopnet.panel(w))
    ui.label(w,URL+'/desktop')
    e=ui.secret(w,'粘贴 32 位桌面登录码 · 5 分钟内有效')
    status=ui.label(w,'普通会话 12 小时，管理会话 2 小时。请勿分享登录码。')
    def done(x):
        global token,expires,badge
        t=(x or {}).get('token','')
        if len(t)!=64 or any(c not in '0123456789abcdef' for c in t):
            status.config(text=(x or {}).get('error','登录失败，请核查网络和验证码。'))
            return
        token=t
        badge=x.get('badge','')
        expires=time.monotonic()+max(0,min(43200,int(x.get('ttl',0)))-10)
        w.destroy()
    def login():
        code=e.get().strip()
        if not re.fullmatch('[0-9a-f]{32}',code):
            status.config(text='请使用电脑授权页生成的 32 位登录码')
            return
        ui.background(w,b,lambda:request('desktopLogin',dict(code=code)),done)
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
    raw=json.dumps({'version':'4.6.0',**params,'action':action},ensure_ascii=False).encode()
    req=urllib.request.Request(URL+'/feedback',data=raw,headers={'X-JX-Device':token or 'pairing','Content-Type':'application/json'})
    try:
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=9) as reply:
            return json.loads(reply.read(1800000))
    except urllib.error.HTTPError as e:
        if e.code in (400,401,403,404,409,429):return json.loads(e.read(1000))
        raise

def show(app):
    w=ui.dialog(app,'版本公告   ·   V5.0.2')
    w.geometry(f'{min(760,w.winfo_screenwidth()-50)}x{min(720,w.winfo_screenheight()-90)}')
    tools=ui.row(w)
    version=ui.ttk.Combobox(tools,state='readonly',width=13)
    version.pack(side='left',padx=5)
    version.set('4.6.0')
    notice=ui.label(w,NEWS,ui.TEXT)
    publish=ui.btn(tools,'撰写公告',lambda:compose(w,version.get(),lambda name:read_version(name)))
    publish.pack_forget()
    def read_version(name):
        version.set(name)
        send()
    version.bind('<<ComboboxSelected>>',lambda _:send())
    ui.btn(tools,'连接诊断',lambda:desktopnet.panel(w))
    def research():
        import quantui
        w.destroy()
        app.switch('K 线')
        quantui.open_panel(app.chart)
    ui.btn(tools,'量化研究',research)
    status=ui.label(w,'账号反馈，请勿填写 API 密钥、账户或联系方式。')
    now=dict(vote=0,cursor=None,busy=False)
    f=ui.row(w)
    def fetch(action,params):
        latest=params.pop('latest',False)
        result=request(action,params)
        if latest and result.get('list'):
            first=result['list'][0]['version']
            if first!=params['version']:
                result=request('read',dict(version=first,rich=True))
        return result
    def send(action='read',**params):
        if now['busy']:return
        now['busy']=True
        version.config(state='disabled')
        params.update(version=version.get(),rich=True)
        status.config(text='正在同步…')
        def result(x):
            now['busy']=False
            version.config(state='readonly')
            if not x or 'comments' not in x:
                status.config(text=(x or {}).get('error','服务未连接，请检查网络或桌面授权。'));return
            version.set(x.get('version',version.get()))
            version.config(values=[n['version'] for n in x.get('list',[])])
            if x.get('admin'):publish.pack(side='left',padx=5)
            else:publish.pack_forget()
            votes=x['likes']+x['dislikes']
            rating=('好评 %.1f%%'%(100*x['likes']/votes)) if votes else '暂无投票'
            notice.config(text=rating+'   ·   '+('管理员' if x.get('admin') else '普通会话')+'   ·   每个版本一票，不能修改。')
            now.update(vote=x['mine'],cursor=x['comments'][-1]['id'] if x['more'] else None)
            for b,count,d,name in [(up,x['likes'],1,'赞'),(down,x['dislikes'],-1,'踩')]:
                b.primary=now['vote']==d
                b.config(text=f'{name}  {count}')
            if action=='post' and entry.get('1.0','end-1c')==params['body']:entry.delete('1.0','end')
            more.config(state='normal' if now['cursor'] else 'disabled')
            box.config(state='normal')
            if not params.get('cursor'):
                box.delete('1.0','end')
                box.insert('end','版本 '+version.get()+'\n','stamp')
                insert_body(box,x.get('body',NEWS))
                box.image_ref=None
                if x.get('image'):
                    try:
                        box.image_ref=thumbnail(x['image'])
                        box.image_create('end',image=box.image_ref)
                    except Exception:box.insert('end','配图无法显示')
                box.insert('end','\n\n公开评论\n','stamp')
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
                if item['mine'] or x.get('admin'):
                    tag='remove'+str(item['id'])
                    box.insert('end','删除这条评论\n\n',tag)
                    box.tag_config(tag,foreground=ui.GREEN)
                    box.tag_bind(tag,'<Button-1>',lambda e,i=item['id']:remove(i))
            if not x['total']:box.insert('end','暂无评论，欢迎留下测试体验。')
            box.config(state='disabled')
            status.config(text=f"公开评论 {x['total']} 条   ·   {x.get('badge','')} · 投票不可修改   ·   不要发布隐私信息")
        ui.background(w,refresh,lambda:fetch(action,params.copy()),result)
    def remove(i):
        if ui.messagebox.askyesno('删除评论','确定删除这条公开评论？',parent=w):send('delete',id=i)
    def vote(d):
        if not now['vote'] and ui.messagebox.askyesno('确认投票','提交后无法修改，确定吗？',parent=w):send('vote',vote=d)
    up=ui.Capsule(f,'赞  —',lambda:vote(1),width=83)
    down=ui.Capsule(f,'踩  —',lambda:vote(-1),width=83)
    for b in (up,down):b.pack(side='left',padx=3)
    refresh=ui.btn(f,'最新公告',lambda:send(latest=True))
    ui.btn(f,'账号信息',lambda:ui.messagebox.showinfo('桌面账号',f'{badge}   剩余 {max(0,int((expires-time.monotonic())/60))} 分钟\n请在安全停止机器人后重新启动以切换账号。',parent=w))
    box=ScrolledText(w,width=53,height=8,wrap='char',bg=ui.CARD,fg=ui.TEXT,font=(ui.FONT,10),relief='flat',padx=10,pady=8)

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
    send(latest=True)
    return w

def insert_body(box,body):
    for i,part in enumerate(re.split(r'(https://[^\s<>"，。]+)',body)):
        if i%2:
            tag='link'+str(i)
            box.insert('end',part,tag)
            box.tag_config(tag,foreground=ui.GREEN,underline=1)
            def visit(_,url=part):
                if ui.messagebox.askyesno('访问外部链接',url,parent=box.winfo_toplevel()):
                    webbrowser.open(url)
            box.tag_bind(tag,'<Button-1>',visit)
        else:box.insert('end',part)

def encode_picture(path):
    from PIL import Image,ImageOps
    with Image.open(path) as src:
        if src.format not in ('PNG','JPEG','WEBP') or src.width*src.height>24000000:raise ValueError()
        img=ImageOps.exif_transpose(src).convert('RGB')
    for n in [1280,900,600,420]:
        img.thumbnail((n,n))
        out=io.BytesIO()
        img.save(out,format='JPEG',quality=78)
        value='data:image/jpeg;base64,'+base64.b64encode(out.getvalue()).decode('ascii')
        if len(value)<=320000:return value
    raise ValueError()

def thumbnail(value):
    from PIL import Image,ImageTk
    if not value.startswith('data:image/jpeg;base64,') or len(value)>320000:raise ValueError()
    with Image.open(io.BytesIO(base64.b64decode(value.split(',',1)[1],validate=True))) as src:
        if src.format!='JPEG' or src.width*src.height>24000000:raise ValueError()
        src.thumbnail((560,280))
        return ImageTk.PhotoImage(src)

def compose(parent,current,on_saved):
    from tkinter import filedialog
    w=tk.Toplevel(parent)
    w.title('JX · 发布公告')
    w.transient(parent)
    w.grab_set()
    w.configure(bg=ui.BG,padx=18,pady=12)
    w.geometry(f'{min(700,w.winfo_screenwidth()-50)}x{min(610,w.winfo_screenheight()-95)}')
    ui.label(w,'发布到桌面和手机',ui.TEXT,15)
    ui.label(w,'版本号如 5.0.2。同版本覆盖原文及配图，投票与评论保留。')
    name=ui.ttk.Entry(w,width=20)
    name.pack(anchor='w')
    name.insert(0,'4.6.1' if current=='4.6.0' else current)
    f=ui.row(w)
    for emoji in ['📢','🚀','🔥','✅','❤️','👏','⚠️','📈','📉']:
        tk.Button(f,text=emoji,relief='flat',bg=ui.CARD,fg=ui.TEXT,command=lambda e=emoji:editor.insert('insert',e)).pack(side='left',padx=2)
    status=ui.label(w,'最多 1500 字，支持 HTTPS 链接及一张图片。')
    image=['']
    def attach():
        path=filedialog.askopenfilename(parent=w,filetypes=[('公告图片','*.jpg *.jpeg *.png *.webp')])
        if not path:return
        try:
            image[0]=encode_picture(path)
            status.config(text='已添加 '+ui.Path(path).name)
        except Exception:
            image[0]=''
            status.config(text='配图失败，请使用 2400 万像素以内的 JPG、PNG 或 WebP。')
    def remove():
        image[0]=''
        status.config(text='未附图片')
    def publish():
        v=name.get().strip()
        msg=editor.get('1.0','end-1c').strip() or ('图片公告' if image[0] else '')
        if not re.fullmatch(r'[0-9]{1,3}\.[0-9]{1,3}(\.[0-9]{1,3})?',v) or not msg or len(msg.encode('utf-16-le'))>3000:
            status.config(text='检查版本号和公告长度，表情可能占两个字符。')
            return
        if not ui.messagebox.askyesno('确认发布',f'向所有已激活用户发布 V{v}？同版本原文和图片会被覆盖。',parent=w):return
        payload=dict(name=v,body=msg,image=image[0])
        def done(result):
            if not result or not result.get('ok'):
                status.config(text=(result or {}).get('error','发布状态未知，请先刷新公告核对。'))
                return
            w.destroy()
            parent.grab_set()
            on_saved(v)
        ui.background(w,send,lambda:request('notice',payload),done)
    line=ui.row(w)
    ui.btn(line,'添加图片',attach)
    ui.btn(line,'移除图片',remove)
    send=ui.btn(line,'确认发布',publish)
    editor=ScrolledText(w,font=(ui.FONT,12),bg=ui.CARD,fg=ui.TEXT,insertbackground=ui.TEXT,wrap='char',padx=12,pady=10)
    editor.pack(fill='both',expand=True)
    editor.focus_set()
    w.protocol('WM_DELETE_WINDOW',lambda:(w.destroy(),parent.grab_set()))
    return w
