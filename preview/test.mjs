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
assert.equal(reply.list.length,2)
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
