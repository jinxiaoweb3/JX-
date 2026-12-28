"""Outgoing text only. No incoming commands, no exchange credentials."""
import base64,hashlib,hmac,ipaddress,json,logging,queue,re,threading,time
import urllib.parse as url
import urllib.request as http

class Direct(http.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

def request(req):
    with http.build_opener(Direct()).open(req,timeout=6) as response:
        return response.read(8192)

def public_ip():
    addr=ipaddress.IPv4Address(request('https://api.ipify.org').decode().strip())
    if not addr.is_global or addr.is_multicast:raise ValueError()
    return str(addr)

def target(hook,secret='',stamp=None):
    wx=re.fullmatch(r'https://qyapi\.weixin\.qq\.com/cgi-bin/webhook/send\?key=[a-zA-Z0-9_-]{8,160}',hook)
    ding=re.fullmatch(r'https://oapi\.dingtalk\.com/robot/send\?access_token=[a-zA-Z0-9_-]{8,160}',hook)
    if not (wx or ding) or (wx and secret):raise ValueError('请核对企业微信或钉钉群机器人的 Webhook。企业微信不需要钉钉加签密钥。')
    if secret:
        ts=str(stamp or int(time.time()*1000))
        sig=hmac.new(secret.encode(),(ts+'\n'+secret).encode(),hashlib.sha256).digest()
        hook+='&'+url.urlencode(dict(timestamp=ts,sign=base64.b64encode(sig).decode()))
    return hook

def post(config,text):
    payload=json.dumps(dict(msgtype='text',text=dict(content='JX 自动交易机器人\n'+text)),ensure_ascii=False).encode()
    reply=json.loads(request(http.Request(target(*config),payload,{'Content-Type':'application/json'})))
    if reply.get('errcode')!=0:raise ValueError('推送未被接受')

def validate(entries):
    if not isinstance(entries,(tuple,list)) or len(entries)>10:raise ValueError('最多保存 10 个机器人')
    seen=set()
    result=[]
    for pair in entries:
        if not isinstance(pair,(list,tuple)) or len(pair)!=2 or not all(isinstance(v,str) for v in pair):
            raise ValueError('地址格式无效')
        hook,sec=pair
        if len(sec)>512 or any(ord(c)<32 for c in sec):raise ValueError('加签密钥格式错误')
        target(hook,sec)
        if hook in seen:raise ValueError('该地址已存在')
        seen.add(hook)
        result.append((hook,sec))
    return tuple(result)

def protect(raw):
    import win32crypt
    return win32crypt.CryptProtectData(raw,'JX Webhooks',None,None,None,1)

def unprotect(raw):
    import win32crypt
    return win32crypt.CryptUnprotectData(raw,None,None,None,1)[1]

def save_hooks(path,entries,enabled,paper):
    entries=validate(entries)
    if not entries:
        path.unlink(missing_ok=True)
        return
    raw=json.dumps(dict(version=1,entries=entries,enabled=bool(enabled),paper=bool(paper))).encode()
    encrypted=protect(raw)
    tmp=path.with_suffix('.tmp')
    try:
        tmp.write_bytes(encrypted)
        tmp.replace(path)
    finally:tmp.unlink(missing_ok=True)

class Channel:
    def __init__(self):
        self.config=None
        self.entries=()
        self.paper=True
        self.status="当前未启用"
        self.pending=queue.Queue(80)
        self.thread=None
        self.generation=0
    def restore(self,path):
        if not path.exists():return
        try:
            data=json.loads(unprotect(path.read_bytes()))
            if data['version']!=1 or type(data['enabled'])!=bool or type(data['paper'])!=bool:raise ValueError()
            self.apply(data['entries'],data['enabled'],data['paper'])
        except Exception:
            self.status='推送配置读取失败，未启用，请检查当前 Windows 用户'
            logging.warning(self.status)
    def save(self,path,entries,enabled,paper):
        entries=validate(entries)
        save_hooks(path,entries,enabled,paper)
        self.apply(entries,enabled,paper)
    def set(self,config):
        self.apply([config] if config else self.entries,bool(config),self.paper)
    def apply(self,entries,enabled,paper):
        entries=validate(entries)
        self.generation+=1
        self.entries=entries
        self.config=entries if enabled and entries else None
        self.paper=paper
        self.status=(f'已启用 {len(entries)} 个 · '+('含模拟' if paper else '不含模拟')) if self.config else '推送已关闭'
        logging.info(self.status)
        if self.config and not self.thread:
            self.thread=threading.Thread(target=self.run,daemon=True)
            self.thread.start()
    def emit(self,text):
        gen=self.generation
        if not self.paper and text.startswith("【模拟】"):return
        if self.config:
            try:self.pending.put_nowait((gen,text))
            except queue.Full:logging.warning('推送队列已满，一条通知未发送')
    def deliver(self,gen,entries,text):
        from concurrent.futures import ThreadPoolExecutor
        def send(item):
            i,pair=item
            if gen!=self.generation or not self.config:return
            try:post(pair,text)
            except Exception:return str(i)
        with ThreadPoolExecutor(max_workers=10) as pool:
            errors=[n for n in pool.map(send,enumerate(entries,1)) if n]
        if gen!=self.generation:return
        self.status=(f'接收 {len(entries)-len(errors)}/{len(entries)}'+(' · 失败编号 '+','.join(errors) if errors else '')+' · '+time.strftime('%H:%M:%S'))
        logging.log(logging.WARNING if errors else logging.INFO,'群推送 %s',self.status)
    def run(self):
        while True:
            gen,text=self.pending.get()
            if gen!=self.generation:continue
            time.sleep(.25)
            group=[text]
            while len(group)<5:
                try:other,msg=self.pending.get_nowait()
                except queue.Empty:break
                if other==gen:group.append(msg)
                elif other==self.generation:
                    gen=other
                    group=[msg]
            entries=self.config
            if gen==self.generation and entries:self.deliver(gen,entries,'\n────────\n'.join(group))
            time.sleep(.3)
