import {DatabaseSync} from 'node:sqlite'
import {readFileSync} from 'node:fs'
import assert from 'node:assert/strict'
const read=p=>readFileSync(new URL(p,import.meta.url),'utf8').replaceAll('\r','')
const sql=new DatabaseSync(':memory:')
sql.exec(read('schema.sql'))
const DB={prepare:q=>{function stmt(...p){return {bind:stmt,first:()=>sql.prepare(q).get(...p),run:()=>({meta:sql.prepare(q).run(...p)}),all:()=>({results:sql.prepare(q).all(...p)})}}return stmt()},batch:v=>v.map(x=>x.run())}
const worker=Function(read('worker.mjs').replace(/^import.*\n/,'').replace('export default','return').replace('export async','async'))()
const origin='https://jx-paper-beta.gabledanchor1024.chatgpt.site'
async function api(user,action,params={},status=200,token=''){
 const headers={'Content-Type':'application/json',Origin:origin,'oai-authenticated-user-email':user+'@example.test','oai-authenticated-user-id':user}
 if(token)headers['X-JX-Device']=token
 let r=await worker.fetch(new Request(origin+'/feedback',{headers,method:'POST',body:JSON.stringify({action,...params})}),{DB,OWNER_EMAIL:'owner@example.test'})
 assert.equal(r.status,status,action+' '+r.status)
 return r.json()
}
await api('guest','me',{},403)
let invite=await api('owner','invite')
await api('guest','activate',invite)
await api('guest2','activate',invite,403)
await api('guest','notice',{name:'4.5.1',body:'test'},403)
await api('owner','notice',{name:'4.5.1',body:'test'})
await api('guest','vote',{vote:-1})
await api('guest','vote',{vote:1},409)
let reply=await api('guest','post',{body:'👍'})
assert.equal(reply.list.length,3)
let id=reply.comments[0].id
await api('owner','like',{id})
assert.equal((await api('owner','like',{id})).comments[0].hearts,1)
assert.equal((await api('owner','delete',{id})).total,0)
let code=await api('guest','pair')
let {token}=await api('','redeem',code,200,'pairing')
await api('','redeem',code,403,'pairing')
await api('owner','invite',{},403,token)
await api('guest','revoke')
await api('guest','me',{},401,token)
console.log('Invite, votes, comments, device boundaries passed')

const cache=new Map()
globalThis.caches={default:{match:async k=>cache.get(k.url)?.clone(),put:async(k,v)=>cache.set(k.url,v.clone())}}
let calls=0
globalThis.fetch=async u=>{
 calls++
 assert.equal(u.host,'www.binance.com')
 return Response.json([{symbol:'ATUSDT',brackets:[{initialLeverage:50}]}])
}
const market=(p,auth=true)=>worker.fetch(new Request(origin+'/market/'+p,{headers:auth?{'oai-authenticated-user-email':'guest@example.test','oai-authenticated-user-id':'guest'}:{}}),{DB})
assert.equal((await market('tiers',false)).status,401)
assert.equal((await market('unknown')).status,404)
assert.equal((await market('klines?symbol=BTCUSDT&interval=1m&limit=99999')).status,400)
const [one,two]=await Promise.all([market('tiers'),market('tiers')])
assert.equal((await one.json()).data[0].brackets[0].initialLeverage,50)
assert.equal((await two.json())._jxFetchedAt,(await (await market('tiers')).json())._jxFetchedAt)
assert.equal(calls,1)
console.log('Market authentication, route allowlist, request coalescing and cached timestamps passed')
let pack=await api('owner','invites')
assert.equal(new Set(pack.codes).size,10)
await api('guest','invites',{},403)
await api('next','activate',{code:pack.codes[0]})
await api('other','activate',{code:pack.codes[0]},403)
await api('owner','notice',{name:'4.6.0',body:'test',image:'javascript:foo'},400)
await api('owner','notice',{name:'4.6.0',body:'test',image:'data:image/jpeg;base64,/9j/AA=='})
assert.ok((await api('guest','read',{version:'4.6.0',rich:true})).image)
