"""Shared REST cooldown. Never store URLs, query parameters or exchange messages."""
import json, math, re, threading, time

lock=threading.Lock()
cache={}
weight={}
limits={}

def check(root,host,error,response=None,path=''):
    with lock:
        file=root/('cooldown-'+host+'.json')
        if file not in cache:
            try:
                code,until,label=json.loads(file.read_text())
                if code in (418,429) and math.isfinite(until) and isinstance(label,str):
                    cache[file]=(code,until,label)
            except (ValueError,TypeError,OSError):pass
        now=time.time()
        code,until,label=cache.get(file,(0,0,''))
        if response is not None:
            headers=response.headers or {}
            try: wait=int(headers.get('Retry-After',0))
            except (TypeError,ValueError):wait=0
            try:
                match=re.search(rb'until\s+(\d{13})',response.read(4096))
                if match: wait=max(wait,math.ceil(int(match[1])/1000-now))
            except Exception:pass
            delay=wait if wait>0 else (300 if response.code==418 else 60)
            if now+delay>=until:
                code,until,label=response.code,now+delay,path.split('?')[0]
                cache[file]=(code,until,label)
                try:
                    tmp=file.with_suffix('.tmp')
                    tmp.write_text(json.dumps(cache[file]))
                    tmp.replace(file)
                except OSError:pass
        if until>now:
            why='IP 临时封禁' if code==418 else '请求限频'
            raise error(f'HTTP {code} {why} · {host} {label} · 本地暂停 {math.ceil(until-now)} 秒，请核查持仓后再试')

def observe(host,headers,data):
    with lock:
        if isinstance(data,dict):
            for rule in data.get('rateLimits',[]) or []:
                if rule.get('rateLimitType')=='REQUEST_WEIGHT' and rule.get('interval')=='MINUTE' and rule.get('intervalNum')==1:
                    limits[host]=int(rule['limit'])
        try: used=int(headers.get('X-MBX-USED-WEIGHT-1M',''))
        except (AttributeError,TypeError,ValueError):return
        minute=int(time.time()/60)
        prev=weight.get(host,(0,0))
        weight[host]=(minute,max(used,prev[1] if minute==prev[0] else 0))

def spacing(host):
    minute,used=weight.get(host,(0,0))
    if minute==int(time.time()/60) and used>=limits.get(host,2400)*.75:return .5
    return 1/15
