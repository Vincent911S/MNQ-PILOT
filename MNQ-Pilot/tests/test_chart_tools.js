'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const T=require('../dist/chart-tools.js');
const a={time:100,price:100},b={time:200,price:90},c={time:150,price:110};
const drawing=(type,extra={})=>({id:`${type}-1`,type,a,b,c,color:'#abcdef',width:3,style:'dash',...extra});

test('tool drawings are typed, bounded and contract-scoped in local storage',()=>{
  const values=new Map(),storage={getItem:key=>values.get(key)||null,setItem:(key,val)=>values.set(key,val)};
  assert.equal(T.save(storage,'MNQZ6',[drawing('channel'),drawing('note',{text:'x'.repeat(250)}),drawing('trend',{a:{time:0,price:1}})]),true);
  const loaded=T.load(storage,'MNQZ6');assert.equal(loaded.length,2);assert.equal(loaded[1].text.length,180);assert.equal(T.load(storage,'MNQH7').length,0);
  assert.equal(T.load(storage,'MNQZ6:earlier-run').length,0);
  assert.equal(T.sanitizeDrawing(drawing('broker_order')),null);
});

test('fib, risk-reward and extended-line geometry remains annotation-only',()=>{
  assert.deepEqual(T.fibPrices(a,b).map(x=>x.ratio),[0,.236,.382,.5,.618,.786,1]);
  assert.deepEqual(T.fibPrices(a,b,true,c).map(x=>x.price),[110,103.82,100,97.28,93.82,90,83.82]);
  assert.equal(T.sanitizeDrawing(drawing('fibext',{c:null})),null);
  assert.deepEqual(T.riskPrices('long',a,b),{entry:100,stop:90,target:120,risk:10,reward:20});
  assert.deepEqual(T.riskPrices('long',a,b,3),{entry:100,stop:90,target:130,risk:10,reward:30});
  assert.equal(T.riskPrices('short',a,b),null);
  assert.deepEqual(T.riskPrices('short',a,{time:200,price:110}),{entry:100,stop:110,target:80,risk:10,reward:20});
  const ray=T.extendLine({x:10,y:20},{x:20,y:30},100,100,'ray');assert.deepEqual(ray[0],{x:10,y:20});assert.ok(ray[1].x>20);
});

test('hit testing selects only nearby visible geometry',()=>{
  const project=p=>({x:p.time/10,y:p.price});
  const items=[drawing('trend'),drawing('level',{id:'level-1',a:{time:100,price:50}}),drawing('note',{id:'note-1',a:{time:100,price:10},hidden:true})];
  assert.equal(T.hitTest(items,15,95,project,100,100),'trend-1');
  assert.equal(T.hitTest(items,50,50,project,100,100),'level-1');
  assert.equal(T.hitTest(items,10,10,project,100,100),null);
});

test('anchor and body edits preserve valid shape geometry within observed time bounds',()=>{
  const bounds={first:50,last:300},item=T.sanitizeDrawing(drawing('rectangle'));
  const moved=T.moveDrawing(item,'body',{time:120,price:103},{time:100,price:100},bounds);
  assert.deepEqual(moved.a,{time:120,price:103});assert.deepEqual(moved.b,{time:220,price:93});
  assert.equal(T.moveDrawing(item,'body',{time:400,price:103},{time:100,price:100},bounds),null);
  assert.deepEqual(T.moveDrawing(item,'b',{time:250,price:88},null,bounds).b,{time:250,price:88});
  assert.equal(T.moveDrawing(T.sanitizeDrawing(drawing('long')),'b',{time:150,price:105},null,bounds),null);
});
