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

class Channel:
    def __init__(self):
        self.config=None
        self.paper=True
        self.status="当前未启用"
        self.pending=queue.Queue(80)
        self.thread=None
    def set(self,config):
        if config:target(*config)
        self.config=config
        self.status=('已启用 · '+('含模拟' if self.paper else '不含模拟')) if config else '推送已关闭'
        logging.info(self.status)
        if config and not self.thread:
            self.thread=threading.Thread(target=self.run,daemon=True)
            self.thread.start()
    def emit(self,text):
        config=self.config
        if not self.paper and text.startswith("【模拟】"):return
        if config:
            try:self.pending.put_nowait((config,text))
            except queue.Full:logging.warning('推送队列已满，一条通知未发送')
    def run(self):
        while True:
            cfg,text=self.pending.get()
            if self.config!=cfg:continue
            time.sleep(.25)
            group=[text]
            while len(group)<5:
                try:other,msg=self.pending.get_nowait()
                except queue.Empty:break
                if other==cfg:group.append(msg)
                elif other==self.config:
                    try:self.pending.put_nowait((other,msg))
                    except queue.Full:logging.warning('推送队列已满')
                    break
            if cfg!=self.config:continue
            try:
                post(cfg,'\n────────\n'.join(group))
                self.status='群机器人已接收 · '+time.strftime('%H:%M:%S')
                logging.info('%s · %d 条',self.status,len(group))
            except Exception:
                self.status='推送失败 · '+time.strftime('%H:%M:%S')
                logging.warning('消息推送失败，请查看群机器人权限、关键词、加签或网络')
            time.sleep(.3)
