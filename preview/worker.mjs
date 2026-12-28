import desktop from './desktop.html?raw'
import html from '../JX-Mobile.html?raw'
const site='https://jx-paper-beta.gabledanchor1024.chatgpt.site'
const random=()=>crypto.randomUUID().replaceAll('-','')
async function hash(s){return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(s))),b=>b.toString(16).padStart(2,'0')).join('')}
const cors={'Access-Control-Allow-Origin':'*','Access-Control-Allow-Headers':'Content-Type, X-JX-Device','Access-Control-Allow-Methods':'GET, POST, OPTIONS','Cache-Control':'no-store'}
const json=(x,status=200)=>Response.json(x,{status,headers:cors})
const fail=(error,status=403)=>json({error},status)
export async function handle(req,env){
 const url=new URL(req.url),h=req.headers,device=h.get('X-JX-Device'),now=Date.now()
 if(req.method==='OPTIONS')return new Response(null,{headers:cors})
 if(['/','/preview46','/v45'].includes(url.pathname)&&req.method==='GET')return new Response(html,{headers:{'Content-Type':'text/html;charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff'}})
 if(url.pathname==='/desktop'&&req.method==='GET')return new Response(desktop,{headers:{'Content-Type':'text/html;charset=utf-8','Cache-Control':'no-store','Referrer-Policy':'no-referrer','Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'"}})
 const db=env.DB,q=(s,...p)=>p.length?db.prepare(s).bind(...p):db.prepare(s)
 let x={}
 if(url.pathname==='/feedback'){
 if(req.method!=='POST'||!h.get('Content-Type')?.startsWith('application/json')||!device&&h.get('Origin')!==url.origin)return fail('来源无效')
 if(+h.get('Content-Length')>360000)return fail('超长',400);let body=await req.text();if(body.length>328000)return fail('超长',400)
 try{x=JSON.parse(body)}catch{return fail('格式错误',400)}
 if(!x||typeof x.action!=='string')return fail('缺少操作',400)
 }else if(!url.pathname.startsWith('/market/')||req.method!=='GET')return fail('路径无效',404)
 let a=x.action,code=await hash(String(x.code||'').trim()),email=h.get('oai-authenticated-user-email')?.trim().toLowerCase(),id=h.get('oai-authenticated-user-id')
 const grant=await hash('publish:'+String(env.OWNER_EMAIL||'').trim().toLowerCase())
 if(device==='pairing'&&a==='desktopLogin'){
 const t=random()+random(),key=await hash(t)
 const r=await q("INSERT OR IGNORE INTO jx_sessions SELECT ?,key,owner,? + CASE WHEN kind=? THEN 7200000 ELSE 43200000 END FROM jx_codes WHERE kind IN ('desktop',?) AND key=? AND expires>?",key,now,grant,grant,code,now).run()
 if(!r.meta.changes)return fail('桌面登录码错误、过期或已经使用')
 let result=await q("SELECT m.badge,s.expires FROM jx_sessions s JOIN jx_members m ON m.uid=s.uid WHERE token=?",key).first()
 if(!result)return fail('账号未激活')
 return json({token:t,badge:result.badge,ttl:Math.floor((result.expires-now)/1000)})
 }
 if(device==='pairing'&&a==='redeem'){
 let token=random()+random()
 let r=await q("INSERT OR IGNORE INTO jx_sessions SELECT ?,key,owner,? FROM jx_codes WHERE kind='pair' AND key=? AND expires>?",await hash(token),now+43200000,code,now).run()
 return r.meta.changes?json({token}):fail('设备验证码无效、过期或已使用')
 }
 let session=device?await q('SELECT s.uid,c.kind FROM jx_sessions s LEFT JOIN jx_codes c ON s.code=c.key WHERE s.token=? AND s.expires>?',await hash(device),now).first():null
 let uid=device?session?.uid:email&&id?await hash(id):null
 if(!uid)return fail('请使用 ChatGPT 登录或重新配对',401)
 let admin=device?!!env.OWNER_EMAIL&&session?.kind===grant:!!email&&email===env.OWNER_EMAIL?.trim().toLowerCase()
 let member=await q('SELECT badge FROM jx_members WHERE uid=?',uid).first()
 if(!member&&(admin||a==='activate')){
 let badge='JX-'+random().slice(0,10).toUpperCase()
 if(admin)await q("INSERT OR IGNORE INTO jx_members VALUES(?,?,'owner')",uid,badge).run()
 else await q("INSERT OR IGNORE INTO jx_members SELECT ?,?,key FROM jx_codes WHERE kind='invite' AND key=? AND expires>?",uid,badge,code,now).run()
 member=await q('SELECT badge FROM jx_members WHERE uid=?',uid).first()
 }
 if(!member)return fail('请输入有效的一次性邀请码')
 if(!a)return market(url)
 let profile={...member,admin}
 if(['activate','me'].includes(a))return json(profile)
 if(!device&&a==='desktopCode'){
 if(x.manage&&!admin)return fail('仅站点管理员可以授权公告管理')
 const value=random(),kind=x.manage?grant:'desktop'
 await q('INSERT INTO jx_codes VALUES(?,?,?,?)',await hash(value),kind,uid,now+300000).run()
 return json({code:value,admin:!!x.manage})
 }
 if(device&&a==='logout'){
 await q('UPDATE jx_sessions SET expires=0 WHERE token=?',await hash(device)).run()
 return json({ok:true})
 }
 if(!device&&admin&&a==='invites'){
 let codes=Array.from({length:10},()=>random().slice(0,20))
 await db.batch(await Promise.all(codes.map(async c=>q('INSERT INTO jx_codes VALUES(?,?,?,?)',await hash(c),'invite',uid,now+604800000))))
 return json({codes})
 }
 if(!device&&(a==='pair'||admin&&a==='invite')){
 let value=random().slice(0,20)
 await db.batch([q('DELETE FROM jx_codes WHERE expires<=? AND NOT EXISTS (SELECT 1 FROM jx_sessions s WHERE s.code=jx_codes.key AND s.expires>?)',now,now),q('DELETE FROM jx_sessions WHERE expires<=? AND code NOT IN (SELECT key FROM jx_codes)',now),q('INSERT INTO jx_codes VALUES(?,?,?,?)',await hash(value),a,uid,now+(a==='pair'?300000:604800000))])
 return json({code:value})
 }
 if(!device&&a==='revoke'){
 await db.batch([q("DELETE FROM jx_codes WHERE owner=? AND kind!='invite'",uid),q('DELETE FROM jx_sessions WHERE uid=?',uid)])
 return json({ok:true})
 }
 let body=String(x.body||'').trim(),version=x.version||'4.5.0'
 if(admin&&a==='notice'&&/^\d{1,3}\.\d{1,3}(\.\d{1,3})?$/.test(x.name)&&body&&body.length<=1500){
 let image=x.image||''
 if(typeof image!=='string'||image.length>320000||image&&!/^data:image\/jpeg;base64,\/9j\/[A-Za-z0-9+/]+=*$/.test(image))return fail('图片过大或格式错误',400)
 let post=q('INSERT INTO jx_news VALUES(?,?,?) ON CONFLICT(version) DO UPDATE SET body=excluded.body,created=excluded.created',x.name,body,now)
 await db.batch(x.image===undefined?[post]:[post,q('INSERT OR REPLACE INTO jx_media VALUES(?,?)',x.name,image)])
 return json({ok:true})
 }
 let news=await q('SELECT body FROM jx_news WHERE version=?',version).first()
 if(!news)return fail('没有此版本',404)
 if(a==='vote'&&[1,-1].includes(x.vote)){
 if(!(await q('INSERT OR IGNORE INTO jx_ballots VALUES(?,?,?)',version,uid,x.vote).run()).meta.changes)return fail('已投票，无法修改',409)
 }else if(a==='post'&&body&&body.length<=240){
 let r=await q('INSERT INTO jx_messages(version,uid,body,created) SELECT ?,?,?,? WHERE NOT EXISTS(SELECT 1 FROM jx_messages WHERE uid=? AND created>?)',version,uid,body,now,uid,now-5000).run()
 if(!r.meta.changes)return fail('请稍后再发',429)
 }else if(a==='delete'){
 await q('DELETE FROM jx_messages WHERE id=? AND version=? AND (uid=? OR ?=1)',x.id,version,uid,+admin).run()
 }else if(a==='like'){
 await q('INSERT OR IGNORE INTO jx_hearts SELECT id,? FROM jx_messages WHERE version=? AND id=?',uid,version,x.id).run()
 }else if(a!=='read')return fail('操作无权限或参数错误')
 let list=(await q(`SELECT n.*,(SELECT count(*) FROM jx_ballots WHERE version=n.version AND value=1) likes,
 (SELECT count(*) FROM jx_ballots WHERE version=n.version AND value=-1) dislikes,
 (SELECT value FROM jx_ballots WHERE version=n.version AND uid=?) mine,
 (SELECT count(*) FROM jx_messages WHERE version=n.version) total FROM jx_news n ORDER BY created DESC`,uid).all()).results
 let rows=(await q(`SELECT c.id,c.body,c.created,m.badge,c.uid=? AS mine,(SELECT count(*) FROM jx_hearts WHERE id=c.id) hearts,
 EXISTS(SELECT 1 FROM jx_hearts WHERE id=c.id AND uid=?) liked FROM jx_messages c JOIN jx_members m ON c.uid=m.uid
 WHERE c.version=? AND c.id<? ORDER BY c.id DESC LIMIT 21`,uid,uid,version,Number(x.cursor)||Number.MAX_SAFE_INTEGER).all()).results
 let media=x.rich?await q('SELECT image FROM jx_media WHERE version=?',version).first():null
 return json({image:media?.image||'',...profile,...list.find(n=>n.version===version),list,comments:rows.slice(0,20),more:rows.length>20})
}
const inflight=new Map()
let cooldown=0
async function market(u){
 let path=u.pathname.slice(8),params=u.searchParams
 if(path==='time')return json({serverTime:Date.now()})
 const routes={'ticker/24hr':15,exchangeInfo:300,'ticker/price':1,klines:3,fundingRate:60,premiumIndex:3,oi:20,tiers:180,whales:60,prices:1}
 if(!Object.hasOwn(routes,path))return fail('未知资源',404)
 let target=new URL(path==='prices'?'https://fapi.binance.com/fapi/v2/ticker/price':path==='whales'?'https://fapi.binance.com/futures/data/topLongShortPositionRatio':path==='tiers'?'https://www.binance.com/bapi/futures/v1/friendly/future/common/brackets':path==='oi'?'https://fapi.binance.com/futures/data/openInterestHist':'https://fapi.binance.com/fapi/v1/'+path)
 if(!['prices','tiers','exchangeInfo','ticker/24hr'].includes(path)){
 let symbol=params.get('symbol')
 if(!/^[\p{L}0-9_]{1,40}USDT$/u.test(symbol))return fail('无效合约',400)
 target.searchParams.set('symbol',symbol)
 }
 if(path==='klines'){
 if(!['1m','5m','15m','1h','4h','1d'].includes(params.get('interval'))||!['80','240','1000'].includes(params.get('limit')))return fail('无效周期',400)
 for(let k of ['interval','limit'])target.searchParams.set(k,params.get(k))
 }
 if(['oi','whales'].includes(path)){target.searchParams.set('period','5m');target.searchParams.set('limit','4')}
 if(path==='oi'||path==='fundingRate')for(let k of path==='oi'?['endTime']:['startTime','endTime']){
 if(!/^\d{13}$/.test(params.get(k)))return fail('时间错误',400)
 target.searchParams.set(k,params.get(k))
 }
 let key=new Request(site+'/__cache/'+path+target.search),hit=await caches.default.match(key)
 if(hit)return new Response(hit.body,{headers:{...cors,'Content-Type':'application/json'}})
 if(cooldown>Date.now())return fail('行情限频',429)
 if(!inflight.has(key.url))inflight.set(key.url,(async()=>{
 let r=await fetch(target,{redirect:'error',signal:AbortSignal.timeout(9000)})
 if([418,429].includes(r.status))cooldown=Date.now()+1000*Math.max(+r.headers.get('retry-after')||0,r.status===418?1800:60)
 if(!r.ok)return fail('行情请求失败',r.status)
 let data=await r.json()
 if(path==='tiers')data={...(Array.isArray(data)?{data}:data),_jxFetchedAt:Date.now()}
 await caches.default.put(key,Response.json(data,{headers:{'Cache-Control':'public,max-age='+routes[path]}})).catch(()=>{})
 return json(data)
 })().finally(()=>inflight.delete(key.url)))
 return (await inflight.get(key.url)).clone()
}
export default {async fetch(req,env){try{return await handle(req,env)}catch{return fail('服务暂时不可用',503)}}}

