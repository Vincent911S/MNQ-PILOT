'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function element(tagName='DIV') {
  const classes=new Set();
  return {tagName:String(tagName).toUpperCase(),textContent:'',className:'',children:[],value:'',colSpan:1,
    classList:{add:value=>classes.add(value),remove:value=>classes.delete(value),contains:value=>classes.has(value),toggle(value,on){on?classes.add(value):classes.delete(value)}},
    append(...items){this.children.push(...items)},replaceChildren(...items){this.children=items},addEventListener(){},
    set innerHTML(_){throw new Error('Unsafe HTML insertion')},get innerHTML(){return ''}};
}

function boot() {
  const document={readyState:'loading',createElement:tag=>element(tag),addEventListener(){},getElementById(){return element()}};
  const window={setInterval(){},addEventListener(){},devicePixelRatio:1};
  const source=fs.readFileSync(path.join(__dirname,'..','dist','practice-desk.js'),'utf8');
  vm.runInNewContext(source,{document,window,Number,Date,Math,JSON,String,Array,Intl,Promise,encodeURIComponent,fetch:async()=>{}},{filename:'practice-desk.js'});
  return {api:window.PracticeDesk,document};
}

const {api}=boot();
const plain=value=>JSON.parse(JSON.stringify(value));

test('missing and non-finite numbers stay absent instead of becoming zero',()=>{
  for(const value of [null,undefined,NaN,Infinity,-Infinity]){
    assert.equal(api.money(value),'—');
    assert.equal(api.number(value),'—');
  }
  assert.equal(api.money(0),'$0.00');
  assert.equal(api.money(-25.5),'−$25.50');
});

test('staleness follows explicit state and bounded snapshot age',()=>{
  assert.equal(api.isStale({status:'running',age_seconds:12}),false);
  assert.equal(api.isStale({status:'stale',age_seconds:1}),true);
  assert.equal(api.isStale({status:'running',age_seconds:91}),true);
  assert.equal(api.isStale({status:'running',age_seconds:null}),false);
});

test('candidate ranking keeps broker closes distinct and sorts closed net descending',()=>{
  const rows=plain(api.candidateRanking([
    {candidate_id:'actual-low',source:'broker',closed:'2026-10-04T20:00:00Z',net:-4},
    {candidate_id:'actual-high',source:'broker',closed:'2026-10-04T20:01:00Z',net:7},
    {candidate_id:'actual-high',source:'broker',closed:'2026-10-04T20:02:00Z',net:3},
    {candidate_id:'ignored-paper-trade',source:'paper',closed:true,net:999},
    {candidate_id:'ignored-open',source:'broker',closed:null,net:500},
  ],[
    {variant_id:'paper-low',closed_net:-30,trade_count:8},
    {variant_id:'paper-high',closed_net:40,trade_count:5},
    {variant_id:'paper-censored',closed_net:400,trade_count:2,censored:true},
  ]));
  assert.deepEqual(rows.map(row=>row.candidate_id),['actual-high','actual-low','paper-high','paper-low','paper-censored']);
  assert.equal(rows[0].practice_closed_net,10);
  assert.equal(rows[0].practice_samples,2);
  assert.equal(rows[2].paper_closed_net,40);
  assert.ok(!rows.some(row=>row.candidate_id==='ignored-paper-trade'||row.candidate_id==='ignored-open'));
});

test('Practice sample count stays unknown until a run account is confirmed',()=>{
  const paper=[{variant_id:'candidate-a',closed_net:4,trade_count:2}];
  assert.equal(api.candidateRanking([],paper)[0].practice_samples,null);
  assert.equal(api.candidateRanking([],paper,true)[0].practice_samples,0);
  assert.equal(api.candidateRanking([{candidate_id:'candidate-a',source:'broker',closed:true,net:1}],paper)[0].practice_samples,1);
});

test('candidate renderer treats identifiers as text and never parses markup',()=>{
  const host=element('TBODY');
  api.renderCandidateRows(host,[{candidate_id:'<img src=x onerror=alert(1)>',variant:{family:'<img src=x onerror=alert(1)>',lookback:20,direction:'long',reward_risk:2},practice_closed_net:5,practice_samples:1,paper_closed_net:9,paper_samples:2,paper_censored:false}],false);
  const flatten=root=>[root,...root.children.flatMap(child=>typeof child==='object'?flatten(child):[])];
  const rendered=flatten(host);
  assert.ok(rendered.some(item=>item.textContent.includes('<Img Src=X Onerror=Alert(1)>')));
  assert.equal(rendered.some(item=>item.tagName==='IMG'||item.tagName==='SCRIPT'),false);
  assert.equal(rendered.find(item=>item.textContent==='+$5.00').className,'positive');
});

test('normalized broker order enums render readable type, state, side, size, and prices',()=>{
  assert.deepEqual(plain(api.orderPresentation({id:41,type:1,status:2,side:0,size:3,limitPrice:23000,stopPrice:null,filledPrice:23000.25})),{
    title:'LIMIT · FILLED',meta:'BUY 3 · fill 23,000.25 · limit 23,000.00',detail:'Order 41',rejected:false,
  });
  assert.deepEqual(plain(api.orderPresentation({id:42,type:4,status:5,side:1,size:1,limitPrice:null,stopPrice:22990,filledPrice:null})),{
    title:'STOP · REJECTED',meta:'SELL 1 · stop 22,990.00',detail:'Order 42',rejected:true,
  });
  assert.equal(api.orderPresentation({type:2,status:6,side:0,size:null}).meta,'BUY —');
});

test('absent position is unknown without a fresh complete account snapshot',()=>{
  assert.deepEqual(plain(api.positionPresentation(null,'not_started',null,false)),{state:'UNKNOWN',summary:'Position unknown'});
  assert.deepEqual(plain(api.positionPresentation(null,'review_required',{id:1},false)),{state:'UNKNOWN',summary:'Position unknown'});
  assert.deepEqual(plain(api.positionPresentation(null,'running',{id:1},true)),{state:'UNKNOWN',summary:'Position unknown'});
  assert.deepEqual(plain(api.positionPresentation(null,'running',{id:1},false)),{state:'FLAT',summary:'No open position'});
  assert.deepEqual(plain(api.positionPresentation({side:-1,quantity:2},'stale',null,true)),{state:'LAST SHORT',summary:'Last recorded: Short 2 MNQ'});
});

test('completed flat evidence never claims current live exposure',()=>{
  assert.deepEqual(plain(api.positionPresentation(null,'stopped',{id:1},true,{is_final:true,reconciled_flat:true})),{state:'FLAT AT END',summary:'Flat at final readback; monitoring stopped'});
  assert.equal(api.positionPresentation(null,'running',{id:1},false,{account_snapshot_fresh:false}).state,'UNKNOWN');
  assert.equal(api.positionPresentation(null,'review_required',{id:1},false,{is_final:true,reconciled_flat:false}).state,'UNKNOWN');
});

test('connection-fault shutdown is interrupted even for older completed records',()=>{
  const d={status:'stopped',phase:'completed',is_final:true,reconciled_flat:true,reason:'CONNECTION_FAULT'};
  assert.deepEqual(plain(api.completionPresentation(d)),{completed:false,interrupted:true,title:'Stopped early — connection fault'});
  assert.equal(api.completionPresentation({...d,reason:'DURATION_LIMIT'}).completed,true);
  assert.equal(api.completionPresentation({...d,reason:'MARKET_CONTINUITY_BREAK'}).interrupted,true);
  assert.equal(api.completionPresentation({...d,status:'review_required'}).completed,false);
});

test('three-candidate team keeps frozen names, priorities, warmups, and reasons distinct',()=>{
  const view=plain(api.candidateTeamPresentation({
    status:'running',age_seconds:2,phase:'observing',candidate_owner:null,
    candidates:[
      {candidate_id:'band',name:'Band2.5R short',direction:'short',priority:1,completed_minutes:16,required_minutes:16,history_ready:true,status:'observing',last_reason:'NO_SIGNAL'},
      {candidate_id:'ema',name:'EMA30 both',direction:'both',priority:2,completed_minutes:16,required_minutes:60,history_ready:false,status:'warming',last_reason:'HISTORY_INCOMPLETE'},
      {candidate_id:'channel',name:'Channel10 short',direction:'short',priority:3,completed_minutes:16,required_minutes:16,history_ready:true,status:'signal',last_reason:'ENTRY_LOCK_BUSY'},
    ],
    warm_start:{status:'ready',reason:'PROVIDER_OHLCV',seam:'2026-10-05T18:00:00Z',seeded_minutes:60},
  }));
  assert.equal(view.ownerLabel,'NO ENTRY OWNER');
  assert.deepEqual(view.rows.map(row=>[row.name,row.priority,row.completed_minutes,row.required_minutes,row.state]),[
    ['Band2.5R short',1,16,16,'OBSERVING'],
    ['EMA30 both',2,16,60,'WARMING'],
    ['Channel10 short',3,16,16,'SIGNAL'],
  ]);
  assert.equal(view.rows[0].history_ready,true);
  assert.equal(view.rows[1].progress,16/60*100);
  assert.equal(view.rows[2].last_reason,'ENTRY_LOCK_BUSY');
  assert.equal(view.warmStart.status,'READY');
  assert.match(view.warmStart.copy,/60 min seeded/);
  assert.match(view.warmStart.copy,/PROVIDER_OHLCV/);
});

test('old single-candidate archives retain the existing desk without a team claim',()=>{
  assert.equal(api.candidateTeamPresentation({status:'stopped',is_final:true,warmup:{completed_minutes:16,required_minutes:16,history_ready:true}}),null);
  assert.equal(api.candidateTeamPresentation({status:'stale',candidates:[]}),null);
});

test('candidate owner overrides scan status and stale or final evidence is historical',()=>{
  const candidate={candidate_id:'ema',name:'EMA30 both',direction:'both',priority:2,completed_minutes:60,required_minutes:60,history_ready:true,status:'observing',last_reason:null};
  const pending=plain(api.candidateTeamPresentation({status:'stale',phase:'pending',candidate_owner:'ema',candidates:[candidate]}));
  assert.equal(pending.ownerLabel,'LAST RECORDED · PENDING OWNER · EMA30 both');
  assert.equal(pending.rows[0].state,'LAST RECORDED · PENDING OWNER');
  assert.equal(pending.rows[0].tone,'selected');
  const position=plain(api.candidateTeamPresentation({status:'stopped',is_final:true,phase:'position',candidate_owner:'ema',candidates:[{...candidate,status:'blocked'}]}));
  assert.equal(position.ownerLabel,'AT END · POSITION OWNER · EMA30 both');
  assert.equal(position.rows[0].state,'AT END · POSITION OWNER');
});

test('paper candidate description uses readable settings and a short identifier',()=>{
  assert.deepEqual(plain(api.candidateDescription({candidate_id:'1234567890abcdef',variant:{family:'opening_breakout',lookback:20,direction:'long',reward_risk:2}})),{
    label:'Opening Breakout · 20 bars · LONG · 2.0 R',shortId:'12345678',
  });
});

test('learning strings and structured entries remain literal text',()=>{
  assert.deepEqual(plain(api.learningPresentation('<img src=x onerror=alert(1)>')),{at:'—',detail:'<img src=x onerror=alert(1)>'});
  assert.equal(api.learningPresentation({proposal:'review this candidate'}).detail,'review this candidate');
  assert.equal(api.learningPresentation(null).detail,'—');
});

test('stale paper evidence has an explicit timestamped status',()=>{
  const stale=api.paperPresentation({status:'stale',snapshot_at:'2026-10-04T20:00:00Z'});
  assert.equal(stale.stale,true);
  assert.match(stale.label,/^Paper snapshot stale • as of /);
  assert.doesNotMatch(stale.label,/—$/);
  assert.deepEqual(plain(api.paperPresentation({status:'unavailable'})),{label:'Paper evidence unavailable',stale:true});
});

test('stale candidate rows suppress profit and loss styling',()=>{
  const host=element('TBODY');
  api.renderCandidateRows(host,[{candidate_id:'candidate',practice_closed_net:5,practice_samples:1,paper_closed_net:-2,paper_samples:1,paper_censored:false}],true);
  const cells=host.children[0].children;
  assert.equal(cells[2].className,'stale-value');
  assert.equal(cells[4].className,'stale-value');
});

test('dashboard assets expose read-only Practice and forward GET endpoints only',()=>{
  const script=fs.readFileSync(path.join(__dirname,'..','dist','practice-desk.js'),'utf8');
  const html=fs.readFileSync(path.join(__dirname,'..','dist','practice-desk.html'),'utf8');
  assert.match(script,/getJson\('\/api\/practice-desk'/);
  assert.match(script,/getJson\('\/api\/forward-paper'\)/);
  assert.doesNotMatch(script,/method\s*:\s*['"](?:POST|PUT|PATCH|DELETE)['"]/i);
  assert.doesNotMatch(script,/innerHTML/);
  assert.doesNotMatch(html,/<button\b|<form\b/i);
  assert.match(html,/NATIVE STOP/);
  assert.match(html,/NO AUTO-PROMOTION/);
  assert.match(html,/Cumulative closed-trade net; open P&amp;L shown separately/);
  assert.match(html,/Marked estimate · quote less estimated exit fee/);
  assert.match(html,/VIRTUAL \$50K/);
  assert.match(html,/Three frozen candidates scan together · one account entry lock/);
  assert.doesNotMatch(html,/NO PORTFOLIO SUM|GET ONLY/);
});


test('manual reconciliations stay out of automated candidate rankings',()=>{
  const trades=[{candidate_id:'manual',source:'broker',closed:'2026-10-05T02:00:00Z',net:572.8,classification:'manual_intervention',strategy_performance_eligible:false},
    {candidate_id:'auto',source:'broker',closed:'2026-10-05T02:01:00Z',net:50,strategy_performance_eligible:true}];
  assert.deepEqual(plain(api.candidateRanking(trades,[])).map(row=>row.candidate_id),['auto']);
});

test('initial history wait never presents unknown exposure as flat',()=>{
  assert.deepEqual(plain(api.positionPresentation(null,'running',{id:1},false,{phase:'entry_reconciling'})),
    {state:'RECONCILING',summary:'Entry acknowledged; verifying broker history'});
});

test('interrupted management is labeled in ledger and excluded from rankings',()=>{
  const host=element('TBODY'),{api:ledger,document}=boot();document.getElementById=()=>host;
  const trade={candidate_id:'band',source:'broker',classification:'interrupted_management',strategy_performance_eligible:false,closed:'2026-10-06T11:17:22Z',side:-1,quantity:10,net:-117.2,fees:12.2};
  ledger.renderTrades([trade],false);
  const flatten=root=>[root,...root.children.flatMap(child=>typeof child==='object'?flatten(child):[])];
  assert.ok(flatten(host).some(cell=>cell.textContent==='Reconciled · Management interrupted'));
  assert.deepEqual(plain(ledger.candidateRanking([trade],[])),[]);
});

test('account ledger renders manual trade label, close time and actual net',()=>{
  const host=element('TBODY'),{api:ledger,document}=boot();document.getElementById=()=>host;
  ledger.renderTrades([{candidate_id:'ema',classification:'manual_intervention',closed:'2026-10-05T02:00:00Z',side:1,quantity:10,entry:31364.25,exit:31393.5,net:572.8,fees:12.2}],false);
  const flatten=root=>[root,...root.children.flatMap(child=>typeof child==='object'?flatten(child):[])];
  const cells=flatten(host);
  assert.equal(host.children[0].children.length,8);
  assert.ok(cells.some(cell=>cell.textContent==='Reconciled · Manual intervention'));
  assert.ok(cells.some(cell=>cell.textContent==='+$572.80'));
  ledger.renderTrades([],false);assert.equal(host.children[0].children[0].colSpan,8);
});
