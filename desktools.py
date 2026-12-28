"""Desktop-only controls. Keys and webhook URLs stay out of preferences."""
import tkinter as tk
from tkinter import ttk,messagebox
import threading,queue,os
from pathlib import Path
import alerts

BASE=Path(os.environ.get('LOCALAPPDATA',Path.home()))/'Pulse50Group'
THEMES=('深蓝','纯黑','浅白')
def theme():
    try:s=(BASE/'theme.txt').read_text(encoding='utf8').strip()
    except OSError:s=''
    return s if s in THEMES else THEMES[0]
ACTIVE=theme()
def paint(c):
    if ACTIVE=='纯黑':
        return {'#0c131f':'#000000','#162235':'#161616','#26374d':'#303030','#26354a':'#232323','#29374a':'#282828'}.get(c,c)
    if ACTIVE=='浅白':
        return {'#0c131f':'#f2f5fa','#162235':'#ffffff','#eef3fa':'#14243d','#a2b4ca':'#52647c',
         '#57e4b2':'#007955','#ff8886':'#bb3044','#26374d':'#dbe6f4','#1d2a3c':'#eef1f6',
         '#26354a':'#eff4fb','#263449':'#e6edf5','#253449':'#eff4fb','#34445a':'#c9d6e6',
         '#29374a':'#dce6f4','#36526c':'#b6d8fa','#155448':'#d5f3ea','#452833':'#ffe6ea',
         '#384b64':'#cad8eb','#95f3cf':'#046647','#a8d8ff':'#1454a0','#ffca82':'#934d00',
         '#c3bbff':'#653aba','#79e6dc':'#007074','#273953':'#e0eaf7','#29394e':'#dce4ef',
         '#385776':'#c4d7ef','#08775c':'#9dddc9','#aa9aff':'#643cd7','#f5bf65':'#b56a00'}.get(c,c)
    return c
BG,CARD,TEXT,MUTED,GREEN=map(paint,('#0c131f','#162235','#eef3fa','#a2b4ca','#57e4b2'))
FONT='Microsoft YaHei UI' if os.name=='nt' else 'Noto Sans CJK SC'
DISCLAIMER="""本软件用于研究、模拟和用户自行授权的交易执行，不提供投资建议、代客理财或收益保证。历史表现、评分、模拟成交和预设策略不能预测未来收益。

合约杠杆可能导致强平和全部保证金损失。全仓可能波及账户其他资金。行情滞后、滑点、断线、限频、交易所规则变动及程序错误可能造成漏单、重复委托、保护单失败或多账户成交不一致。停机、暂停或退出不会自动平仓。

使用者应遵守适用法律及交易所规则，仅使用本人或合法授权的账户，自行决定策略、权限与风险限额，核对实盘成交及保护单。请勿开放提现权限。群通知可能延迟或丢失，群成员可见推送内容。第三方服务依其各自条款运行。

在适用法律允许的范围内，开发者不对交易决定、市场波动或第三方故障产生的损失作出赔偿承诺。本声明不排除依法不得免除的责任。不同意请勿开启实盘。"""
GUIDE=r"""01   更新前
核对所有账户已空仓、无挂单，停止机器人。不要删除状态文件绕过持仓检查。点击主界面「检查更新」，确认版本后允许下载。

02   第一次使用 GitHub CLI
安装官方 GitHub CLI，选中你安装的 gh.exe。JX 记住确认过的路径及文件指纹。登录由 GitHub CLI 管理，凭据有效时无需每次登录。文件变动会重新要求选择。以下示例按实际路径替换。

Windows PowerShell（注意前面的 &）
& "D:\github\gh.exe" auth status --hostname github.com
& "D:\github\gh.exe" auth login --hostname github.com --web

CMD 命令提示符
"D:\github\gh.exe" auth login --hostname github.com --web

只有未登录或授权失效才需要 login。浏览器仅在 github.com 授权，验证码不要提供给他人。网络故障不一定表示登录失效。

03   安装与重启
签名及自检通过后退出 JX，双击桌面快捷方式或原目录 Start.bat 完成切换。程序不会自动开始交易。如在线升级失败，保留旧版，从官方发布页下载 JX-Windows.zip 到新目录完整解压。
https://github.com/jinxiaoweb3/JX-/releases/latest

04   入门与授权
先用本地模拟。切换测试网或实盘，设定同步账户数，点「添加 API」逐个添加，点「只查余额」验证。密钥仅在本次进程内使用，测试网与实盘分开。若需更换，先清空当前模式的授权。实盘仍需单独确认。

05   边扫边开
默认等待整轮。勾选后优先扫描可交易 USDT 永续，涨跌榜靠前的优先。已检查至少 32 个可交易合约且其中有效率至少 90% 时，有候选即可提前检查。每分钟最多一次入场决策，不代表全市场最优，可能错过后续更高分。暂停、限额、过期、点差、止损等检查仍生效。

06   主题与图标
在顶栏选择主题，重启后生效。Windows 如仍缓存旧任务栏图标，取消固定旧图标，用新桌面快捷方式启动后再固定。更新时始终使用桌面快捷方式或 Start.bat。"""

def dialog(ui,title):
    w=tk.Toplevel(ui.root)
    w.title('JX  ·  '+title)
    w.configure(bg=BG,padx=22,pady=18)
    w.transient(ui.root)
    w.grab_set()
    label(w,title,TEXT,15)
    return w

def label(w,text,color=MUTED,size=10):
    item=tk.Label(w,text=text,bg=BG,fg=color,font=(FONT,size),wraplength=520,justify='left')
    item.pack(anchor='w',pady=4)
    return item

def btn(parent,text,fn):
    b=tk.Button(parent,text=text,font=(FONT,10,'bold'),bg=CARD,fg=GREEN,relief='flat',command=fn,padx=9,pady=5,cursor='hand2')
    b.pack(side='left',padx=(0,7))
    return b

def row(w):
    f=tk.Frame(w,bg=BG)
    f.pack(fill='x',pady=7)
    return f

def help_page(ui,risk=False):
    w=dialog(ui,'免责声明与风险提示' if risk else '更新教程与使用指引')
    area=row(w)
    t=tk.Text(area,width=67,height=19,bg=CARD,fg=TEXT,wrap='word',relief='flat',font=(FONT,10),padx=14,pady=12,spacing2=4)
    sb=ttk.Scrollbar(area,command=t.yview)
    sb.pack(side='right',fill='y')
    t.config(yscrollcommand=sb.set)
    t.pack(fill='both',expand=True)
    t.insert('end',DISCLAIMER if risk else GUIDE)
    t.config(state='disabled')
    btn(row(w),'关闭',w.destroy)
    return w

def background(w,button,fn,done):
    q=queue.Queue()
    button.config(state='disabled')
    def run():
        try:q.put(fn())
        except Exception:q.put(None)
    def poll():
        if q.empty():w.after(100,poll);return
        button.config(state='normal')
        done(q.get())
    threading.Thread(target=run,daemon=True).start()
    w.after(100,poll)

def secret(w,title):
    label(w,title)
    e=ttk.Entry(w,width=54,show='*')
    e.pack(fill='x')
    return e

def api(ui,mode):
    if ui.worker or ui.querying or ui.installing:return
    if mode=='paper':
        messagebox.showinfo('添加 API','本地模拟无需 API。请先在主界面选择币安测试网或真实交易，并设置同步账户数。')
        return
    w=dialog(ui,'添加 API  ·  '+ui.mode.get())
    vault=ui.accounts[mode]
    n=int(ui.count.get())
    state=label(w,'',GREEN)
    label(w,'仅限授权账户。只在本次运行中保留，不写入配置。禁止开启提现权限。')
    key=secret(w,'API Key')
    sec=secret(w,'HMAC Secret')
    def update():
        state.config(text=f'已添加 {len(vault)} / {n} 户  ·  '+('可关闭窗口并只查余额' if len(vault)==n else '请按账户顺序添加'))
    def add():
        a,b=key.get().strip(),sec.get().strip()
        if not a or not b or len(vault)>=n or any(k==a for k,_ in vault):
            messagebox.showerror('未添加','检查空值、重复密钥或同步账户数。',parent=w);return
        vault.append((a,b.encode()))
        key.delete(0,'end');sec.delete(0,'end')
        update()
    def clear():
        vault.clear()
        key.delete(0,'end');sec.delete(0,'end')
        update()
    update()
    actions=row(w)
    btn(actions,'添加到账户组',add);btn(actions,'清空本组',clear);btn(actions,'完成',w.destroy)
    label(w,'IP 白名单需填写币安实际看到的公网出口。点击查询会访问 api.ipify.org，不发送密钥。代理、分流、动态 IP 可能导致结果不同，请核对后再绑定。')
    ip=tk.StringVar()
    f=row(w)
    query=btn(f,'查询公网 IPv4',lambda:background(w,query,alerts.public_ip,lambda x:ip.set(x or '查询失败')))
    ttk.Entry(f,textvariable=ip,state='readonly',width=19).pack(side='left',padx=5)
    def copy():
        if ip.get() and ip.get()!='查询失败':
            w.clipboard_clear();w.clipboard_append(ip.get())
    btn(f,'复制 IP',copy)
    return w

def hooks(ui):
    w=dialog(ui,'群机器人推送')
    label(w,'企业微信群或钉钉群中添加机器人，复制 Webhook。钉钉使用关键词时请包含 JX，启用加签时填写下方密钥。普通个人微信不可直接使用。')
    state=label(w,'本次会话已启用' if ui.channel.config else '当前未启用',GREEN)
    hook=secret(w,'Webhook 地址（仅支持官方 HTTPS 地址）')
    sec=secret(w,'钉钉加签密钥（可选）')
    label(w,'启用后该群可见模式、账户序号、合约、方向、数量、价格及运行告警。不会发送币安密钥。退出后需重新配置。')
    def config():
        c=(hook.get().strip(),sec.get().strip())
        try:alerts.target(*c)
        except ValueError as e:messagebox.showerror('配置无效',str(e),parent=w);return
        return c
    def test():
        c=config()
        if c:background(w,button,lambda:alerts.post(c,'连通测试 · 未触发交易') or True,lambda ok:state.config(text='测试成功' if ok else '测试失败，请核对网络、关键词和加签'))
    def enable():
        c=config()
        if c:ui.channel.set(c);w.destroy()
    def off():
        ui.channel.set(None);w.destroy()
    f=row(w)
    button=btn(f,'发送测试消息',test)
    btn(f,'启用本次推送',enable);btn(f,'关闭推送',off)
    return w
