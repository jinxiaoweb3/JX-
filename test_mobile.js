// Test the shipped position manager with synthetic closed candles and no network.
const assert=require('node:assert/strict');
const html=require('node:fs').readFileSync('JX-Mobile.html','utf8');
const src=html.split('<script>')[1].split('</script>')[0];
new Function(src);
const code=src.slice(src.indexOf('function ema('),src.indexOf('function signal('))+
    src.slice(src.indexOf('async function manage()'),src.indexOf('setInterval(()=>{poll();scan();manage()'));
async function trial(direction,style,age,stale){
    const now=1800000030000;
    const state={pos:{d:direction,hold:15,opened:now-age*60000,style,s:'SAMPLEUSDT'}};
    const candles=async(s,period)=>{
        const span=parseInt(period)*60000,end=Math.floor(now/span)*span-(stale?span:0);
        return Array.from({length:79},(_,j)=>[end-(79-j)*span,0,0,0,180-j,1,end-(78-j)*span-1]);
    };
    let reason=null;
    const run=new Function('state','candles','exit','Date',
      'const document={hidden:false},clock=0,offline=true,quote=()=>100;let lastTrend=0;'+code+';return manage()');
    await run(state,candles,v=>reason=v,{now:()=>now});
    return reason;
}
(async()=>{
    for (const style of [0,1,2,3,4,5]){
        assert.equal(await trial(1,style,16,false),'趋势反转');
        assert.equal(await trial(-1,style,16,false),null);
        assert.equal(await trial(1,style,14,false),null);
        assert.equal(await trial(1,style,16,true),null);
    }
    console.log('Mobile trend exits: 24 cases passed');
})().catch(e=>{console.error(e);process.exitCode=1});
const tiers=new Function('nameOK',src.slice(src.indexOf('function parseTiers'),src.indexOf('function tier('))+';return {parseTiers,resolveTier}')(s=>s.endsWith('USDT'));
for(const n of [10,20,40,50,75]){
    const data={data:[{symbol:'ATUSDT',brackets:[{bracketNotionalFloor:0,bracketNotionalCap:1000,maxOpenPosLeverage:n}]}]};
    const rows=tiers.parseTiers(data).ATUSDT;
    assert.equal(tiers.resolveTier(rows,125,2),n);
    assert.equal(tiers.resolveTier(rows,3,2),3);
}
assert.equal(tiers.resolveTier(null,125,2),0);
assert.equal(tiers.resolveTier([[0,100,50],[100,200,20]],125,6),20);
assert.equal(tiers.resolveTier([[0,100,50],[101,200,20]],125,6),0);
console.log('Mobile tier checks passed');
const appendBar=new Function('period',src.slice(src.indexOf('function pushBar('),src.indexOf('async function loadChart('))+';return pushBar')('1m');
const candle=(t,v)=>[t,1,3,1,2,v,t+59999];
let bars=appendBar([],candle(0,1));
assert.equal(bars.length,1);
bars=appendBar(bars,candle(0,3));
assert.equal(appendBar(bars,candle(0,2))[0][5],3);
assert.equal(appendBar(bars,candle(60000,1)).length,2);
assert.deepEqual(appendBar(bars,candle(120000,1)),[candle(120000,1)]);
console.log('WS cold start, update and gap checks passed');
const migration=new Function('nameOK',src.slice(src.indexOf('function fresh()'),src.indexOf('const key='))+';return {fresh,checked}')(()=>true);
let legacy=migration.fresh();
assert.equal(legacy.wallet,10000);
delete legacy.capital;legacy.wallet=48;
assert.equal(migration.checked(migration.checked(legacy)).wallet,9998);
const mobileTier=new Function('offline','allowOne','imported','tierData',src.slice(src.indexOf('function resolveTier'),src.indexOf('async function updateTiers'))+';return tier');
const book={time:Date.now(),tiers:{ATUSDT:[[0,10000,50]]}},request={lev:125,margin:2};
assert.equal(mobileTier(false,false,null,null)('ATUSDT',request),0);
assert.equal(mobileTier(false,true,null,null)("ATUSDT",request),0);
assert.equal(mobileTier(false,true,{time:Date.now(),tiers:{}},book)('ATUSDT',request),50);
for (const n of [1,10,50,75,125]){
  assert.equal(mobileTier(true,false,null,null)('ATUSDT',{lev:n}),n);
  assert.equal(mobileTier(false,true,null,null)('ATUSDT',{lev:n}),0);
}
console.log('Mobile migration, real tier priority and 1-125x practice checks passed');

const ai=new Function(src.slice(src.indexOf('function checkedBars'),src.indexOf('let queue='))+';return {checkedBars,simulate,compareAI,decideAI}')();
let bars45=Array.from({length:500},(_,i)=>[i*60000,100,100,100,100,5,(i+1)*60000-1]);
let costs45={margin:10,lev:2,sl:5,tp:5,fee:.001,slip:0};
let flat45=ai.simulate(ai.checkedBars(bars45,30000000),bars45.map(()=>({d:1})),[{t:12000000,rate:.01}],costs45,'d');
assert.ok(Math.abs(flat45.net+.24)<1e-8);
assert.throws(()=>ai.checkedBars(bars45.filter((_,i)=>i!==250),30000000));
let wave45=bars45.map((b,i)=>[b[0],100,102,98,100+Math.sin(i/10),10,b[6]]);
assert.deepEqual(ai.decideAI(wave45,280),ai.decideAI(wave45.slice(0,281),280));
assert.equal(ai.compareAI(wave45,[],costs45).length,3);
console.log('AI fees, funding, causal features and gaps passed');
assert.equal(mobileTier(false,true,null,{...book,time:Date.now()-900001})('ATUSDT',request),0);
console.log('Expired tiers block online simulation');
const levels46=new Function(src.slice(src.indexOf('function levels46'),src.indexOf('function positionLines'))+';return levels46')();
for(let d of [-1,1]){
 const lines=levels46({entry:100,d,lev:10,qty:2,fee:.1,mm:.005,tp:100+d*2,sl:100-d});
 assert.equal(lines.length,5);assert.ok((lines[1][1]-100)*d>0);assert.ok((lines[2][1]-100)*d<0)
}
const book46=new Function('state',src.slice(src.indexOf('function positions'),src.indexOf('function fresh'))+';return {positions,choosePos,findPos}')({pos:{s:'A'},extra:[{s:'B'}]})
book46.choosePos('B');assert.equal(book46.positions()[0].s,'B');assert.equal(book46.positions().length,2)
console.log('Position switching and price levels passed')
