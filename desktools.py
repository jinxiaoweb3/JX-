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
GUIDE=r"""3.11 使用指南

- 电脑本地模拟移除统一的模拟上限。拖到 125× 时取滑块与币安对应合约、拟开仓名义价值档位的较小值。最右「逐币最高」取该档位上限。旧持仓不追溯修改。逐仓强平缓冲不足仍跳过。
- 停止机器人后进入「数据源 · 档位 / 快讯」，点「检查数据源」查看 ATUSDT 首档。模拟默认读取币安网页公开档位，该网页接口可能变动或无法访问。可选填单独的币安主网只读 HMAC Key 和 Secret，改用账户签名档位查询。选中只读来源后不会自动改用其他来源。每 5 分钟刷新，过期 15 分钟或缺失就跳过该合约。模拟不计算实际强平。
- 电脑策略新增增仓突破、均价收复、窄幅放量和快讯共振。均价收复以 20 根 1m 典型价格按成交量加权，要求 5m 和 15m 同向。窄幅放量要求前 8 根 1m 区间不超过 1.2%，突破并放量。增仓突破要求 5m OI 增幅至少 0.3%，快讯共振要求至少 0.2% 且近期标题方向一致。新方案均先按榜单选币，预设参数未做收益验证。
- 电脑策略可自定义 5m OI 最小增幅，0 表示关闭。只为技术候选查询币安主网连续两个 5m 未平仓量采样，测试网也参考主网，最多每分钟 32 次。增仓本身不代表方向。启用反转离场时，增仓突破、窄幅放量与快讯共振按 5m 趋势反转判断，均价收复按 5m 与 15m 判断。
- 电脑快讯需提供 AiCoin 开放平台凭据或律动 API Key。点击「本次应用」并在策略内选「拦截逆向」或「同向确认」。使用最近 10 分钟带对应币种代码的标题，按上线、回购、被盗、下架等关键词分类，可能误判或漏判。前者允许中性，后者只允许同向。冲突或启用的数据源异常时不新开仓。快讯不能单独下单。每分钟拉取，可能消耗服务商配额。
- 数据源凭据仅保留在当前进程，不要复用交易密钥。关闭软件后需重新输入。手机仅支持模拟，不填密钥。手机在线模式读取网页档位，若浏览器限制访问，在电脑「数据源」导出本次档位 JSON，传给自己的手机并在策略页导入，快照自导出起有效 15 分钟。手机离线演练为合成数据，最高 10×。
- K 线支持片段搜索。先选 UM 或 CM，输入部分名称后按回车或点下拉箭头。多条匹配时手动选择。手机交易页也可搜索。搜索不改变扫描范围。
- 桌面「逐币最高」按测试网或实盘每户、每个合约和拟开仓名义价值读取杠杆档位，兼容两种接口返回格式。滑块选 20× 时，10× 上限取 10×，75× 上限取 20×。逐币最高分别取 10× 和 75×。不更改已有杠杆偏好、风险预算或名义仓位上限。保证金、止损缓冲或其他检查不通过时跳过。高杠杆可能在止损成交前强平。
- 「反转离场」默认关闭，可选 15、30、60、120 分钟。达到时长后，突破和回踩策略要求 5m 和 15m 两个周期均反向排列。多仓要求收盘价低于 EMA9 且 EMA9 低于 EMA21，空仓相反。榜单反转改用 5m 反向排列并确认 1m RSI14 多仓低于 50、空仓高于 50。只使用新鲜收盘数据，时间本身不会触发卖出。
- 电脑启用后覆盖既有受管仓位，暂停开仓时仍执行，按市价退出，可能滑点。旧仓缺少策略编号时采用当前策略，缺少开仓时间时跳过。手机仅应用于新模拟仓，需保持前台。止盈止损独立生效。
- 电脑「当前持仓」底部横向滚动到右侧查看持仓时长、资金费率、下次结算时间和预计收付。正数预计收取，负数预计支付。按当前标记价格 × 数量 × 资金费率估算，做多取反。仅预估下一次，不计入模拟余额或成交盈亏。行情过期显示 —，实际结算看币安流水。
- 桌面平仓及手机自动模拟冷却改为 60 秒。信号、每分钟一次入场检查、风险预算等限制仍然有效。
- Windows 验证可先点「模拟自检」，无需联网或密钥。再选本地模拟，点击启动机器人，检查行情和持仓。若异常，在「数据目录」打开 desktop.log，只截取事发前后约 20 行，遮盖密钥、账户标识、IP 和推送链接。

01   更新前
可带仓更新。先停止机器人，更新期间请到币安 App 或测试网页核对仓位、挂单和保护单。模拟仓仅保存在本机，停机时不检查止盈止损。点击主界面「检查更新」，确认版本后允许下载。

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

06   持仓、推送与网络排查
标记价是默认的预估盈亏基准，最新价模式按最近成交估算，切换不更改下单或止损。推送过期会使用快照，数据不足显示横线。账户序号按启动时的顺序排列。
网络异常时先暂停新开仓。实盘请在币安检查仓位、成交、普通挂单和条件单，不要因超时重复提交。模拟模式仅检查本地状态。查看数据目录 desktop.log 中的阶段及 DNS、TLS、连接或超时提示，切勿分享密钥。
消息推送中勾选包含本地模拟，测试后还需启用。重启后需再次配置。测试与离线自检不会创建真实仓位。
多 IP 白名单在添加 API 内，仅整理自己控制的公网出口，不能随机创建 IP 或把其他平台出口变成本机出口。

07   主题与图标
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

class Capsule(tk.Canvas):
    def __init__(self,parent,text,fn,var=None,value=None,width=None,primary=False):
        from tkinter.font import Font
        self.font=Font(family=FONT,size=10,weight='bold')
        self.w=width or self.font.measure(text)+28
        super().__init__(parent,width=self.w,height=33,bg=parent['bg'],cursor='hand2',highlightthickness=0,takefocus=True)
        self.fn,self.var,self.value,self.primary=fn,var,value,primary
        self.title=text
        self.busy=False
        self.bind('<Enter>',lambda _:self.draw(True))
        self.bind('<Leave>',lambda _:self.draw())
        for event in ('<Button-1>','<Return>','<space>'):self.bind(event,lambda _:self.invoke())
        if var is not None:
            ident=var.trace_add('write',lambda *_:self.draw())
            self.bind('<Destroy>',lambda _:var.trace_remove('write',ident))
        self.draw()
    def draw(self,hot=False):
        selected=self.primary or (self.var is not None and self.var.get()==self.value)
        self.delete('all')
        base=GREEN if selected else paint('#26374d')
        color=paint('#263449') if self.busy else (paint('#95f3cf') if selected else paint('#384b64')) if hot else base
        self.create_line(16,16,self.w-16,16,width=31,capstyle='round',fill=color)
        self.create_text(self.w/2,16,text=self.title,font=self.font,fill=MUTED if self.busy else BG if selected else TEXT)
    def config(self,**kw):
        if 'state' in kw:self.busy=kw.pop('state')=='disabled'
        if 'text' in kw:self.title=kw.pop('text')
        if kw:super().config(**kw)
        self.draw()
    def invoke(self):
        if self.busy:return
        if self.var is not None:self.var.set(self.value)
        return self.fn()

def btn(parent,text,fn):
    b=Capsule(parent,text,fn)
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
    btn(f,'多 IP 白名单',lambda:addresses(ui,w,ip.get()))
    return w

def parse_ips(raw):
    import ipaddress,re
    result=[]
    for word in re.split(r'[\s,，;；]+',raw.strip()):
        if not word:continue
        ip=ipaddress.IPv4Address(word)
        if not ip.is_global or ip.is_multicast:raise ValueError()
        result.append(str(ip))
    return list(dict.fromkeys(result))

def addresses(ui,parent,ip):
    w=dialog(ui,'多 IP 白名单助手')
    w.transient(parent)
    label(w,'只添加你控制且实际用于 JX 的固定公网 IPv4。可粘贴多个地址，空格、逗号或换行分隔。这里只做格式检查和去重，不改变路由，不会提交到币安。')
    label(w,'AICoin 的「币安 API 授权 → 获取 IP 地址」用于该平台发出的请求。其地址不能作为本机出口。请为不同平台使用独立密钥。',GREEN)
    area=tk.Text(w,width=54,height=7,font=(FONT,10),bg=CARD,fg=TEXT,insertbackground=TEXT,relief='flat',padx=12,pady=10)
    area.pack(fill='x',pady=8)
    area.insert('1.0',getattr(ui,'trusted_ips',''))
    status=label(w,'仅在本次窗口会话保存。请逐个核实地址归属。')
    def add():
        try:val=parse_ips(ip)
        except ValueError:val=[]
        if not val:status.config(text='请先在添加 API 窗口查询公网地址。');return
        area.insert('end',' '+ip)
    def copy():
        try:ips=parse_ips(area.get('1.0','end'))
        except ValueError:status.config(text='含有无效或非公网 IPv4，未复制。');return
        if not ips:status.config(text='请填写已核实的公网 IPv4。');return
        ui.trusted_ips=' '.join(ips)
        area.delete('1.0','end');area.insert('1.0',ui.trusted_ips)
        w.clipboard_clear();w.clipboard_append(ui.trusted_ips)
        status.config(text=f'已复制 {len(ips)} 个地址，尚未提交到币安。')
    def close():
        w.destroy()
        if parent.winfo_exists():parent.grab_set()
    w.protocol('WM_DELETE_WINDOW',close)
    line=row(w)
    btn(line,'加入查询结果',add);btn(line,'去重并复制',copy);btn(line,'返回',close)
    return w

def hooks(ui):
    w=dialog(ui,'群机器人推送')
    label(w,'企业微信群或钉钉群中添加机器人，复制 Webhook。钉钉使用关键词时请包含 JX，启用加签时填写下方密钥。普通个人微信不可直接使用。')
    state=label(w,ui.channel.status,GREEN)
    paper=tk.BooleanVar(value=ui.channel.paper)
    tk.Checkbutton(w,text='包含本地模拟的开仓、平仓和止盈止损',variable=paper,fg=TEXT,bg=BG,selectcolor=CARD,activebackground=BG,activeforeground=TEXT,font=(FONT,10)).pack(anchor='w',pady=5)
    label(w,'测试消息只检查连通性。请点击启用本次推送，重启软件后需要重新启用。')
    hook=secret(w,'Webhook 地址（仅支持官方 HTTPS 地址）')
    sec=secret(w,'钉钉加签密钥（可选）')
    label(w,'启用后该群可见模式、账户序号、合约、方向、数量、价格及运行告警。不会发送币安密钥。退出后需重新配置。')
    def config():
        c=(hook.get().strip(),sec.get().strip())
        if not any(c) and ui.channel.config:return ui.channel.config
        try:alerts.target(*c)
        except ValueError as e:messagebox.showerror('配置无效',str(e),parent=w);return
        return c
    def test():
        c=config()
        if c:background(w,button,lambda:alerts.post(c,'【模拟示例】开仓 → 止盈平仓 · 仅测试消息，未触发交易') or True,lambda ok:state.config(text='测试成功' if ok else '测试失败，请核对网络、关键词和加签'))
    def enable():
        c=config()
        if c:
            ui.channel.paper=paper.get()
            ui.channel.set(c)
            w.destroy()
    def off():
        ui.channel.set(None);w.destroy()
    f=row(w)
    button=btn(f,'发送测试消息',test)
    btn(f,'启用本次推送',enable);btn(f,'关闭推送',off)
    return w

def sources(ui):
    import queue,threading,time,json,marketintel
    from tkinter import filedialog
    if ui.worker or ui.installing:return
    w=dialog(ui,'数据源 · 模拟档位与快讯')
    label(w,'默认读取币安网页档位。可选填专用只读密钥，改用账户档位。不要填可交易或提现的密钥。凭据仅保留到退出。')
    fields={}
    for name,title in [('币安','币安只读 Key / Secret'),('AiCoin','AiCoin 开放平台 AccessKeyId / AccessSecret'),('律动','律动 BlockBeats API Key')]:
        label(w,title,GREEN)
        f=row(w)
        entries=[]
        for i in range(1 if name=='律动' else 2):
            e=ttk.Entry(f,show='*',width=29)
            e.pack(side='left',padx=4)
            if name in ui.sources:e.insert(0,ui.sources[name][i])
            entries.append(e)
        fields[name]=entries
    label(w,'快讯授权与币安密钥不同。启用后每分钟请求各来源一次，可能消耗配额。请在策略内选择过滤方式。')
    info=label(w,'检查数据源可核对 ATUSDT 首档。手机导出仅含合约档位，不含凭据。',GREEN)
    def values():
        result={}
        for name,entries in fields.items():
            pair=tuple(e.get().strip() for e in entries)
            if not any(pair):continue
            if not all(pair):raise ValueError('请补齐 '+name+' 授权')
            result[name]=pair
        tokens=[x for v in result.values() for x in v]
        trading={x for group in ui.accounts.values() for pair in group for x in (pair[0],pair[1].decode(errors='ignore'))}
        if len(set(tokens))!=len(tokens) or trading.intersection(tokens):raise ValueError('请使用各平台独立凭据，不要复用交易密钥')
        return result
    def apply():
        try:ui.sources=values()
        except ValueError as e:info.config(text=str(e));return
        w.destroy()
    def check(export=False):
        try:keys=values()
        except ValueError as e:info.config(text=str(e));return
        info.config(text='正在查询…')
        for b in buttons:b.config(state='disabled')
        q=queue.Queue()
        def worker():
            report=[]
            data=None
            try:
                book=marketintel.download(keys.get('币安'))
                report.append('档位 %d 个 · ATUSDT '%len(book)+(str(book['ATUSDT'][0][2])+'×' if 'ATUSDT' in book else '未知'))
                data=dict(format='JX-tiers-1',time=int(time.time()*1000),tiers={s:[[str(lo),str(hi),lev,mm] for lo,hi,lev,mm in levels] for s,levels in book.items()})
            except Exception:report.append('档位不可用，请检查网络或只读授权')
            if not export:
                for name in ('AiCoin','律动'):
                    if name in keys:
                        try:report.append(name+' '+str(len(marketintel.headlines(name,keys[name])))+' 条')
                        except Exception:report.append(name+' 快讯不可用')
            q.put((' · '.join(report),data))
        def poll():
            if q.empty():w.after(100,poll);return
            summary,data=q.get()
            info.config(text=summary)
            for b in buttons:b.config(state='normal')
            if export and data:
                path=filedialog.asksaveasfilename(parent=w,initialfile='JX-tiers.json',defaultextension='.json')
                if path:
                    try:
                        with open(path,'w',encoding='utf-8') as f:json.dump(data,f)
                        info.config(text='已导出，本次快照有效 15 分钟。请在手机策略页导入。')
                    except OSError:info.config(text='导出失败')
        threading.Thread(target=worker,daemon=True).start()
        w.after(100,poll)
    f=row(w)
    buttons=[btn(f,'检查数据源',check),btn(f,'导出手机档位',lambda:check(True)),btn(f,'本次应用',apply)]
    return w
