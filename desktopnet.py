"""Direct, public market reads only. No credentials, relays or exchange orders."""
import http.client,json,threading,time,urllib.error,urllib.request,urllib.parse
import quota
from io import BytesIO

_hosts={'fapi.binance.com','dapi.binance.com','demo-fapi.binance.com'}
_local=threading.local()
enabled=False

def reuse(url,context):
    parsed=urllib.parse.urlsplit(url)
    host=parsed.hostname
    if parsed.scheme!='https' or host not in _hosts or parsed.netloc!=host or parsed.fragment:
        raise ValueError('非官方行情地址')
    if urllib.request.getproxies().get('https'):
        return urllib.request.urlopen(url,timeout=6,context=context)
    pool=getattr(_local,'pool',None)
    if pool is None:pool=_local.pool={}
    conn,last=pool.pop(host,(None,0))
    if conn and time.monotonic()-last>10:
        conn.close()
        conn=None
    for attempt in range(2):
        cached=conn is not None
        if conn is None:conn=http.client.HTTPSConnection(host,timeout=6,context=context)
        try:
            conn.request('GET',parsed.path+('?'+parsed.query if parsed.query else ''),headers={'Accept':'application/json','User-Agent':'JX-Desktop/4.6.1'})
            resp=conn.getresponse()
            if resp.status!=200:
                body=resp.read(8192)
                raise urllib.error.HTTPError(url,resp.status,resp.reason,resp.headers,BytesIO(body))
            data=resp.read(16000001)
            if len(data)>16000000:raise ValueError('行情响应超长')
            if not resp.will_close:pool[host]=(conn,time.monotonic())
            else:conn.close()
            out=BytesIO(data)
            out.headers=resp.headers
            return out
        except (http.client.RemoteDisconnected,BrokenPipeError,ConnectionResetError):
            conn.close()
            conn=None
            if not cached or attempt:raise
        except Exception:
            conn.close()
            raise

def probe():
    import pulse
    lines=[]
    if urllib.request.getproxies().get('https'):
        lines.append('检测到 HTTPS 代理配置，沿用系统网络设置。')
    else:lines.append('未检测到 HTTPS 代理配置。系统 VPN 路由可能仍生效。')
    for label,host,path in [('U 本位','fapi.binance.com','fapi'),('币本位','dapi.binance.com','dapi'),('测试网','demo-fapi.binance.com','fapi')]:
        try:
            quota.check(pulse.ROOT,host,pulse.Halt)
            t=time.monotonic()
            url='https://'+host+'/'+path+'/v1/time'
            with urllib.request.build_opener(pulse.NoRedirect()).open(url,timeout=5) as response:
                stamp=json.loads(response.read(4096)).get('serverTime')
                if not isinstance(stamp,int):raise ValueError()
            result='可达 · %.0f ms'%((time.monotonic()-t)*1000)
        except urllib.error.HTTPError as ex:
            if ex.code in (418,429):
                try:quota.check(pulse.ROOT,host,pulse.Halt,ex,'time')
                except pulse.Halt as stop:result=str(stop)
                else:result='请求受限'
            else:result='HTTP %d · '%ex.code+{403:'访问被拒绝，请核对网络与服务权限',451:'服务不可用，请核对地区可用性'}.get(ex.code,'服务未正常响应')
        except (ValueError,AttributeError):result='响应格式异常，请检查网络认证页'
        except Exception as ex:result=pulse.diagnosis(ex)
        lines.append(label+'  '+host+'\n'+result)
    return '\n\n'.join(lines)

def panel(parent):
    import tkinter as tk
    import desktools as ui
    w=tk.Toplevel(parent)
    w.title('JX · 币安连接诊断')
    w.configure(bg=ui.BG,padx=20,pady=16)
    w.transient(parent)
    w.grab_set()
    ui.label(w,'官方接口连接诊断',ui.TEXT,15)
    ui.label(w,'仅检测公开时间接口，不使用 API 密钥。延迟包含 DNS、TCP、TLS 和请求时间，无法代表成交延迟或交易权限。')
    flag=tk.BooleanVar(value=enabled)
    def toggle():
        global enabled
        enabled=flag.get()
    tk.Checkbutton(w,variable=flag,text='复用公开行情 HTTPS 连接（仅本次运行）',command=toggle,bg=ui.BG,fg=ui.TEXT,selectcolor=ui.CARD,activebackground=ui.BG,activeforeground=ui.TEXT).pack(anchor='w')
    ui.label(w,'直连时可减少重复握手。不会更改出口 IP，不影响签名、下单或限频规则。')
    out=ui.label(w,'点击开始检测，通常需要数秒。',ui.TEXT)
    def check():
        out.config(text='正在检测…')
        ui.background(w,b,probe,lambda s:out.config(text=s or '未完成，请检查网络。'))
    f=ui.row(w)
    b=ui.btn(f,'开始检测',check)
    ui.btn(f,'关闭',w.destroy)
