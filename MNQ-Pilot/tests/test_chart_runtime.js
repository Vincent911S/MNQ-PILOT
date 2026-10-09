'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const Indicators=require('../dist/chart-indicators.js'),Tools=require('../dist/chart-tools.js');
const base=1791482400;
function element(tag='div'){
  const handlers={},classes=new Set();return {tagName:tag.toUpperCase(),value:'',textContent:'',children:[],style:{setProperty(){}},hidden:false,checked:false,clientWidth:800,clientHeight:400,
    classList:{add:x=>classes.add(x),remove:x=>classes.delete(x),toggle(x,on){on?classes.add(x):classes.delete(x)}},
    addEventListener(name,callback){handlers[name]=callback},fire(name,event={}){handlers[name]&&handlers[name](event)},append(...items){this.children.push(...items)},replaceChildren(...items){this.children=items},setAttribute(){},getBoundingClientRect(){return {left:0,top:0,width:800,height:400}},querySelector(){return element()},scrollIntoView(){},setPointerCapture(){},releasePointerCapture(){},hasPointerCapture(){return false},getContext(){return {scale(){},beginPath(){},moveTo(){},lineTo(){},stroke(){},fill(){},fillRect(){},strokeRect(){},ellipse(){},fillText(){},setLineDash(){},closePath(){}}},set innerHTML(_){throw new Error('Unsafe HTML')},get innerHTML(){return ''}};
}
function harness(researchOverride){
  const timers=[],els=new Map(),get=id=>{if(!els.has(id))els.set(id,element());return els.get(id)},series=[],storage=new Map(),timeScale={options:()=>({barSpacing:6}),applyOptions(){},fitCalls:0,logicalRange:null,fitContent(){this.fitCalls++;this.logicalRange={from:-2,to:5}},getVisibleLogicalRange(){return this.logicalRange&&{...this.logicalRange}},setVisibleLogicalRange(range){this.logicalRange={...range}},getVisibleRange(){throw new Error('Clamped time range must not drive streaming viewport')},setVisibleRange(){throw new Error('Clamped time range must not reset streaming viewport')},subscribeVisibleTimeRangeChange(){},timeToCoordinate:()=>100,coordinateToTime:()=>base};
  const chart={timeScale:()=>timeScale,addSeries(){const s={data:[],setData(rows){for(let i=1;i<rows.length;i++)assert.ok(rows[i].time>rows[i-1].time);this.data=rows},applyOptions(){},priceScale:()=>({applyOptions(){}}),priceToCoordinate:p=>200-p,coordinateToPrice:y=>200-y,createPriceLine:()=>({}),removePriceLine(){}};series.push(s);return s},subscribeCrosshairMove(){},subscribeClick(callback){this.click=callback}};
  const document={readyState:'complete',hidden:false,body:element('body'),activeElement:element(),createElement:element,getElementById:get,addEventListener(){}};
  const window={ChartIndicators:Indicators,ChartTools:Tools,LightweightCharts:{CandlestickSeries:1,LineSeries:2,HistogramSeries:3,CrosshairMode:{Normal:0},createChart:()=>chart},devicePixelRatio:1,localStorage:{getItem:key=>storage.get(key)||null,setItem:(key,value)=>storage.set(key,value)},setInterval(callback){timers.push(callback)},addEventListener(){}};
  get('chart-frame').value='1';get('chart-type').value='candle';get('drawing-tool').value='pan';get('drawing-color').value='#c084fc';get('drawing-width').value='2';get('drawing-style').value='solid';get('drawing-rr').value='2';get('vwap-band').value='1';for(const name of ['sma','ema','bb','rsi','atr'])get(`period-${name}`).value=name==='sma'?'2':'14';
  const sample={schema_version:1,status:'archived',as_of:'2026-10-08T18:03:00Z',source:{contract_id:'MNQZ6',run_id:'orderflow-20261008T180000Z-abcdef12',provider:'projectx'},runs:[],candles:[{timestamp:'2026-10-08T18:00:00Z',open:100,high:101,low:99,close:100,volume:10,complete:true,vwap:100,vwap_stddev:.5},{timestamp:'2026-10-08T18:01:00Z',open:100,high:102,low:100,close:101,volume:12,complete:true,vwap:100.5,vwap_stddev:.6},{timestamp:'2026-10-08T18:02:00Z',open:101,high:103,low:100,close:102,volume:14,complete:false,vwap:101,vwap_stddev:.7}],profile:{levels:[],poc:100,vwap:101},footprints:[],features:{},agents:[],research:{status:'research_only',latest:{session_count:3,trial_summary:{attempted:7,failed:2},selection:{basis:'validation_only'},holdout_comparison:{consumption_count:1,neural:{records:5,net_directional_markout_usd:12.3456},baseline:{records:5,net_directional_markout_usd:-2.25}},limitations:['No account simulation']}},pipeline:{schema_version:1,status:'collecting',campaign_id:'campaign-1',source_counts:{orderflow:12},eligible_sessions:3,required_sessions:15,observations:58,blockers:['Need 12 more sessions'],research_report:null,execution_authorized:false,promotion_eligible:false},shadow:{status:'waiting',reason:'No frozen model',observations:0},execution:{status:'disarmed'},liquidity:{status:'unavailable',levels:[]}};
  if(researchOverride)sample.research=researchOverride;
  const fetch=async url=>({ok:true,json:async()=>url==='/api/practice-desk'?{schema_version:1,status:'halted',is_final:true,snapshot_at:'2026-10-08T18:03:00Z',metrics:{closed_net:10,trades:1},history:{scope:'account'}}:sample});
  const source=fs.readFileSync(path.join(__dirname,'..','dist','orderflow-workspace.js'),'utf8');vm.runInNewContext(source,{document,window,fetch,Number,Date,Math,JSON,String,Array,Set,Map,Intl,Promise,encodeURIComponent},{filename:'orderflow-workspace.js'});
  return {get,chart,series,storage,sample,timeScale,refresh:()=>timers[0](true)};
}
test('runtime boots, plots completed aggregates and display studies, then saves a local annotation',async()=>{
  const app=harness();await new Promise(resolve=>setImmediate(resolve));
  assert.equal(app.series[0].data.length,3);
  assert.equal(app.get('research-report').children.length,7);
  assert.equal(app.get('research-pipeline-status').textContent,'COLLECTING');
  const neural=app.get('research-report').children.find(panel=>panel.children[0].textContent==='Holdout neural');
  assert.ok(neural.children[1].children.some(cell=>cell.textContent==='12.3456'));
  assert.equal(app.get('practice-status').textContent,'HISTORICAL STOPPED');
  app.get('chart-frame').value='3';app.get('chart-frame').fire('change');assert.equal(app.series[0].data.length,0);
  app.get('chart-frame').value='1';app.get('chart-frame').fire('change');
  app.get('study-sma').checked=true;app.get('study-sma').fire('change');assert.ok(app.series.some(s=>s.data.some(p=>p.value===100.5)));
  app.get('drawing-tool').value='level';app.get('drawing-tool').fire('change',{target:app.get('drawing-tool')});app.chart.click({point:{x:100,y:100},time:base});
  assert.ok([...app.storage.keys()].some(key=>key.includes('MNQZ6')));
  const shell=app.get('chart-shell'),pointer=(y)=>({button:0,pointerId:1,clientX:100,clientY:y,preventDefault(){},stopPropagation(){}});
  shell.fire('pointerdown',pointer(100));shell.fire('pointermove',pointer(90));shell.fire('pointerup',pointer(90));
  assert.ok([...app.storage.values()].some(value=>value.includes('"price":110')));
  app.get('drawing-tool').value='path';app.get('drawing-tool').fire('change',{target:app.get('drawing-tool')});
  app.chart.click({point:{x:100,y:100},time:base});app.chart.click({point:{x:100,y:90},time:base});app.get('drawing-finish').fire('click');
  assert.ok([...app.storage.values()].some(value=>value.includes('"type":"path"')));
  app.get('drawing-tool').value='brush';app.get('drawing-tool').fire('change',{target:app.get('drawing-tool')});
  shell.fire('pointerdown',pointer(100));shell.fire('pointermove',pointer(95));shell.fire('pointerup',pointer(90));
  assert.ok([...app.storage.values()].some(value=>value.includes('"type":"brush"')));
});
test('insufficient research data shows its reason without a fabricated holdout panel',async()=>{
  const app=harness({status:'insufficient_data',reason:'Only one observed session',latest:{session_count:1,trial_summary:{attempted:0},selection:null,holdout_comparison:null,limitations:['No holdout available']}});
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(app.get('research-status').textContent,'INSUFFICIENT DATA');
  assert.equal(app.get('research-reason').textContent,'Only one observed session');
  assert.ok(!app.get('research-report').children.some(panel=>panel.children[0].textContent.startsWith('Holdout')));
});


test('streaming ticks and new candles preserve fractional zoom/pan and whitespace',async()=>{
  const app=harness();await new Promise(resolve=>setImmediate(resolve));
  assert.equal(app.timeScale.fitCalls,1);
  app.timeScale.logicalRange={from:-12.25,to:18.75};
  app.sample.candles[2].close=102.25;
  await app.refresh();
  assert.deepEqual(app.timeScale.logicalRange,{from:-12.25,to:18.75});
  app.sample.candles.push({...app.sample.candles[2],timestamp:'2026-10-08T18:03:00Z'});
  await app.refresh();
  assert.deepEqual(app.timeScale.logicalRange,{from:-12.25,to:18.75});
  assert.equal(app.timeScale.fitCalls,1);
  app.get('chart-fit').fire('click');assert.equal(app.timeScale.fitCalls,2);
});

test('rolling window preserves anchored bars and empty refresh does not refit recovery',async()=>{
  const app=harness();await new Promise(resolve=>setImmediate(resolve));
  app.timeScale.logicalRange={from:.25,to:4.75};
  app.sample.candles.shift();await app.refresh();
  assert.deepEqual(app.timeScale.logicalRange,{from:-.75,to:3.75});
  const saved=app.sample.candles;app.sample.candles=[];await app.refresh();
  app.timeScale.logicalRange=null;app.sample.candles=saved;await app.refresh();
  assert.deepEqual(app.timeScale.logicalRange,{from:-.75,to:3.75});
  assert.equal(app.timeScale.fitCalls,1);
});

test('a different evidence run intentionally fits once, then retains its own view',async()=>{
  const app=harness();await new Promise(resolve=>setImmediate(resolve));
  app.timeScale.logicalRange={from:-15,to:20};
  app.sample.source.run_id='orderflow-20261008T190000Z-abcdef12';await app.refresh();
  assert.equal(app.timeScale.fitCalls,2);
  app.timeScale.logicalRange={from:0,to:8};app.sample.candles[2].close=102.25;await app.refresh();
  assert.deepEqual(app.timeScale.logicalRange,{from:0,to:8});assert.equal(app.timeScale.fitCalls,2);
});

test('depth fault shows actionable recovery and retained receipt identity',async()=>{
  const app=harness();await new Promise(resolve=>setImmediate(resolve));
  app.sample.liquidity={status:'invalid',basis:'anonymous',reason:'LOCKED_OBSERVED_BOOK',levels:[],
    first_fault:{receipt_sequence:58947,received_at:'2026-10-08T19:15:51Z'},
    transport:{status:'unavailable'},recovery:{required:true,action:'Start a fresh market-only capture.'}};
  await app.refresh();
  const lines=app.get('liquidity-list').children.map(child=>child.textContent);
  assert.ok(lines.some(line=>line.includes('LOCKED OBSERVED BOOK')));
  assert.ok(lines.some(line=>line.includes('58,947')));
  assert.ok(lines.includes('Message grouping unavailable in this recording'));
  assert.ok(lines.includes('Start a fresh market-only capture.'));
  assert.ok(lines.includes('No eligible depth levels'));
});
