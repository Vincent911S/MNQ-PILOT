'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function element(tagName='DIV') {
  const classes=new Set();
  return {tagName:String(tagName).toUpperCase(),textContent:'',className:'',children:[],value:'',hidden:false,
    classList:{add:value=>classes.add(value),remove:value=>classes.delete(value),contains:value=>classes.has(value),toggle(value,on){on?classes.add(value):classes.delete(value)}},
    append(...items){this.children.push(...items)},replaceChildren(...items){this.children=items},addEventListener(){},setAttribute(){},
    set innerHTML(_){throw new Error('Unsafe HTML insertion')},get innerHTML(){return ''}};
}
function boot() {
  const document={readyState:'loading',createElement:tag=>element(tag),addEventListener(){},getElementById(){return element()}};
  const window={setInterval(){},addEventListener(){},devicePixelRatio:1,localStorage:null};
  const source=fs.readFileSync(path.join(__dirname,'..','dist','orderflow-workspace.js'),'utf8');
  vm.runInNewContext(source,{document,window,Number,Date,Math,JSON,String,Array,Set,Map,Intl,Promise,encodeURIComponent,fetch:async()=>{}},{filename:'orderflow-workspace.js'});
  return window.OrderflowWorkspace;
}
const api=boot();
const plain=value=>JSON.parse(JSON.stringify(value));

test('candles require timezone-qualified unique consistent OHLC evidence',()=>{
  const good=[{timestamp:'2026-10-08T18:00:00Z',open:100,high:102,low:99,close:101,volume:17}];
  assert.deepEqual(plain(api.prepareCandles(good)),{candles:[{time:1791482400,open:100,high:102,low:99,close:101}],volumes:[{time:1791482400,value:17,color:'#45d3a066'}],error:null});
  assert.equal(api.prepareCandles([{...good[0],timestamp:'2026-10-08T18:00:00'}]).error,'Invalid candle evidence.');
  assert.equal(api.prepareCandles([good[0],good[0]]).error,'Inconsistent or duplicate candle evidence.');
  assert.equal(api.prepareCandles([{...good[0],high:100.5}]).error,'Inconsistent or duplicate candle evidence.');
});

test('profile keeps explicit unknown-side volume and automatic levels',()=>{
  const view=plain(api.profilePresentation({poc:100,vah:101,val:99,vwap:100.25,total:30,levels:[
    {price:99,buy:3,sell:2,unknown:5,total:10,delta:1},
    {price:100,buy:8,sell:4,unknown:8,total:20,delta:4},
    {price:null,buy:99,sell:0,unknown:0,total:99,delta:99},
  ]}));
  assert.equal(view.levels.length,2);
  assert.deepEqual(view.levels.map(row=>[row.price,row.unknown]),[[100,8],[99,5]]);
  assert.equal(view.maximum,20);
  assert.deepEqual([view.poc,view.vah,view.val,view.vwap],[100,101,99,100.25]);
  assert.equal(api.profilePresentation({levels:[{price:101,buy:-1,sell:2,unknown:0,total:1,delta:-3}]}).levels.length,0);
});

test('footprint selection is deterministic and never converts absent side data to zero',()=>{
  const rows=[
    {timestamp:'2026-10-08T18:00:00Z',levels:[{price:100,buy:null,sell:3,unknown:4,total:7,delta:null}]},
    {timestamp:'2026-10-08T18:01:00Z',levels:[{price:101,buy:5,sell:2,unknown:0,total:7,delta:3}]},
  ];
  const selected=plain(api.footprintPresentation(rows,'2026-10-08T18:00:00Z'));
  assert.equal(selected.chosen.timestamp,'2026-10-08T18:00:00Z');
  assert.equal(selected.levels[0].buy,null);
  assert.equal(selected.levels[0].unknown,4);
  assert.equal(api.footprintPresentation(rows,'missing').chosen.timestamp,'2026-10-08T18:01:00Z');
  assert.equal(api.footprintAtChartTime(rows,'2026-10-08T18:00:45Z').timestamp,'2026-10-08T18:00:00Z');
  assert.equal(api.footprintAtChartTime(rows,'2026-10-08T17:59:59Z'),null);
});

test('agent inspector keeps typed values and unavailable evidence distinct',()=>{
  const entries=plain(api.agentMetricEntries({classification_coverage:{value:.75,units:'ratio',status:'ready'},gamma_exposure:{value:null,units:'requires_options_units',status:'unavailable'}}));
  assert.deepEqual(entries,[['classification_coverage','0.75 ratio · READY'],['gamma_exposure','— · UNAVAILABLE']]);
});

test('live, archive, stale, unavailable, and invalid states stay distinct',()=>{
  assert.deepEqual(plain(api.statusPresentation({status:'live'})),{status:'live',title:'LIVE OBSERVATION',reason:'Receiving local evidence.',historical:false});
  assert.equal(api.statusPresentation({status:'archived'}).historical,true);
  assert.equal(api.statusPresentation({status:'stale'}).historical,true);
  assert.equal(api.statusPresentation({status:'unavailable'}).status,'unavailable');
  assert.equal(api.statusPresentation({status:'running'}).status,'invalid');
  assert.equal(api.statusPresentation({status:'live',reason:'GAP'}).reason,'GAP');
});

test('run identifiers are encoded into the read-only endpoint',()=>{
  assert.equal(api.apiUrl(''),'/api/orderflow-workspace');
  assert.equal(api.apiUrl('run one&two'),'/api/orderflow-workspace?run=run%20one%26two');
});

test('TradingView reference overlay requires supplied source, identity and availability at snapshot cutoff',()=>{
  const reference={status:'available',source:'TradingView',contract_id:'MNQZ6',values:[
    {timestamp:'2026-10-08T18:00:00Z',available_at:'2026-10-08T18:00:01Z',value:100,upper:101,lower:99},
    {timestamp:'2026-10-08T18:01:00Z',available_at:'2026-10-08T18:05:00Z',value:102},
  ]};
  const first=api.chartTime('2026-10-08T18:00:00Z'),last=api.chartTime('2026-10-08T18:02:00Z');
  assert.deepEqual(plain(api.tradingViewReference(reference,'MNQZ6','2026-10-08T18:02:00Z',first,last)),[{time:first,value:100,upper:101,lower:99}]);
  assert.deepEqual(plain(api.tradingViewReference(reference,'MNQH7','2026-10-08T18:02:00Z',first,last)),[]);
  assert.deepEqual(plain(api.tradingViewReference({...reference,source:'Local'},'MNQZ6','2026-10-08T18:02:00Z',first,last)),[]);
});

test('pipeline progress keeps absent evidence unavailable and supplied zero distinct',()=>{
  const missing=plain(api.pipelinePresentation(null,null));
  assert.equal(missing.status,'unavailable');assert.equal(missing.sessions,null);assert.equal(missing.observations,null);
  const supplied=plain(api.pipelinePresentation({schema_version:1,status:'collecting',campaign_id:'campaign-1',source_counts:{recorded:4,unknown:null},eligible_sessions:0,required_sessions:15,observations:0,blockers:['Need more independent sessions'],research_report:null},{status:'waiting',observations:0}));
  assert.equal(supplied.sessions,0);assert.equal(supplied.required,15);assert.equal(supplied.observations,0);
  assert.deepEqual(supplied.sources,[['recorded',4]]);assert.equal(supplied.blockers[0],'Need more independent sessions');assert.equal(supplied.shadow.status,'waiting');
  const recorded=plain(api.pipelinePresentation({schema_version:1,status:'evaluated',research_report:'confluence/campaign-1/report.json'},null));
  assert.equal(recorded.report,'confluence/campaign-1/report.json');
});

test('workspace assets expose evidence and local chart controls without broker controls',()=>{
  const script=fs.readFileSync(path.join(__dirname,'..','dist','orderflow-workspace.js'),'utf8');
  const html=fs.readFileSync(path.join(__dirname,'..','dist','orderflow-workspace.html'),'utf8');
  assert.match(script,/getJson\(apiUrl\(byId\('run-picker'\)\.value\)\)/);
  assert.match(script,/getJson\('\/api\/practice-desk'\)/);
  assert.match(script,/setInterval\(refreshWorkspace,2000\)/);
  assert.match(script,/setInterval\(refreshPractice,5000\)/);
  assert.doesNotMatch(script,/method\s*:\s*['"](?:POST|PUT|PATCH|DELETE)['"]/i);
  assert.doesNotMatch(script,/innerHTML/);
  assert.doesNotMatch(html,/<form\b|submit|buy order|sell order|place order/i);
  assert.match(html,/OBSERVED TRADES ONLY/);
  assert.match(html,/Unknown-side volume is retained/);
  assert.match(html,/Visible orders are never attributed to institutions/);
  assert.match(html,/Research results cannot arm an account/);
  assert.match(html,/Execution · DISARMED/);
  assert.match(html,/vendor\/lightweight-charts\.js/);
});

test('existing workspaces link to the new read-only surface',()=>{
  const index=fs.readFileSync(path.join(__dirname,'..','dist','index.html'),'utf8');
  const practice=fs.readFileSync(path.join(__dirname,'..','dist','practice-desk.html'),'utf8');
  assert.match(index,/href="\/orderflow-workspace\.html"[^>]*>[^<]*<span>≋<\/span> Flow workspace/);
  assert.match(practice,/href="orderflow-workspace\.html">Flow workspace/);
});

test('readiness panel never trusts an execution or promotion claim',()=>{
  const valid={schema_version:1,status:'not_accepted',execution_authorized:false,promotion_eligible:false,next_action:'Collect evidence',stages:[{title:'Research',state:'pending',evidence:'One session',next_action:'Collect more'}]};
  assert.equal(api.readinessPresentation(valid).stages.length,1);
  assert.equal(api.readinessPresentation({...valid,execution_authorized:true}).status,'unavailable');
  assert.equal(api.readinessPresentation({...valid,promotion_eligible:true}).stages.length,0);
  assert.equal(api.readinessPresentation({...valid,stages:[{title:'Practice',state:'certified',evidence:'Untrusted',next_action:'Trade'}]}).stages.length,0);
});
