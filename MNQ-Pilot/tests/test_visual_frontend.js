'use strict';
require('./test_interactive_chart.js');
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function fakeContext() {
  const noOp = () => {};
  return {clearRect:noOp,setTransform:noOp,beginPath:noOp,moveTo:noOp,lineTo:noOp,
    stroke:noOp,fill:noOp,arc:noOp,closePath:noOp,fillRect:noOp,fillText:noOp,save:noOp,
    createRadialGradient(){return{addColorStop:noOp}},
    restore:noOp,setLineDash:noOp,measureText:value=>({width:String(value).length*6})};
}

function bootNeuronField({reduced=false}={}) {
  const listeners={document:{},window:{}};
  const document={hidden:false,addEventListener(name,fn){listeners.document[name]=fn},removeEventListener(name){delete listeners.document[name]}};
  let nextRaf=0,cancelled=[],scheduled=null;
  const window={devicePixelRatio:3,matchMedia(){return{matches:reduced}},requestAnimationFrame(callback){scheduled=callback;nextRaf+=1;return nextRaf},cancelAnimationFrame(id){cancelled.push(id)},addEventListener(name,fn){listeners.window[name]=fn},removeEventListener(name){delete listeners.window[name]}};
  const canvas=fakeElement('desk-neuron-field','CANVAS'),arcs=[],activity=[];
  const context=fakeContext();context.arc=(...args)=>arcs.push(args);canvas.getContext=()=>context;
  const source=fs.readFileSync(path.join(__dirname,'..','dist','neuron-field.js'),'utf8');
  vm.runInNewContext(source,{document,window,performance:{now:()=>100},Date,Number,Math,Set,parseInt},{filename:'neuron-field.js'});
  return {field:window.createNeuronField(canvas,{onActivity:mode=>activity.push(mode)}),document,window,listeners,cancelled,canvas,arcs,activity,tick(now){arcs.length=0;scheduled(now);return arcs.map(a=>[...a])}};
}

function fakeElement(id = '', tagName = 'DIV') {
  const classes = new Set(id === 'master' ? ['active'] : []);
  const style = {setProperty(name,value){this[name]=value}};
  const listeners = {};
  return {id,tagName,value:'',textContent:'',hidden:false,disabled:false,dataset:{},
    style,children:[],listeners,width:0,height:0,href:'',target:'',rel:'',classList:{
      contains:value=>classes.has(value),add:value=>classes.add(value),remove:value=>classes.delete(value),
      toggle:(value,enabled)=>enabled?classes.add(value):classes.delete(value)},
    addEventListener(name,fn){listeners[name]=fn},click(){if(listeners.click)listeners.click({target:this})},setAttribute(){},replaceChildren(...values){this.children=values},
    append(...values){this.children.push(...values)},querySelector(){return null},
    getBoundingClientRect(){return {width:800,height:320}},getContext(){return fakeContext()}};
}

function allChildren(root) {
  const values = [root];
  root.children.forEach(child => {if (child && typeof child === 'object') values.push(...allChildren(child))});
  return values;
}
const renderedText = root => allChildren(root).map(value=>value.textContent||'').filter(Boolean).join(' | ');

async function boot({supervision, supervisionError = false, team = null, teamError = false, mode = 'live', noCanvas = false, frames = [], interactive = false} = {}) {
  const elements = new Map();
  const getElement = id => {if(!elements.has(id))elements.set(id,fakeElement(id));return elements.get(id)};
  const panel = fakeElement('supervision-panel');
  const document = {hidden:false,getElementById:getElement,querySelectorAll(){return []},
    querySelector(selector){return selector==='.desk-supervision-panel'?panel:null},
    createElement(tag){return fakeElement('',String(tag).toUpperCase())},
    createElementNS(_,tag){return fakeElement('',String(tag).toUpperCase())},addEventListener(){}};
  const windowEvents = {}, chartSources = [];
  let chartSelect;
  const window = {devicePixelRatio:1,addEventListener(name,fn){windowEvents[name]=fn},setInterval(){return 1},clearInterval(){},setTimeout(){return 1}};
  if (interactive) window.PilotInteractiveChart = {chartTime:t=>Date.parse(t)/1000,create(_, options){
    chartSelect=options.onSelect;
    return {setSource(source){chartSources.push(source);return {count:source.bars.length}},fit(){},latest(){},destroy(){}};
  }};
  if (noCanvas) window.createNeuronField = () => null;
  const fetchCalls=[];
  const fetch=async url=>{fetchCalls.push(String(url));
    if(String(url).startsWith('/api/supervision')){if(supervisionError)throw Error('private upstream text must not render');return{ok:true,async json(){return supervision}}}
    if(String(url).startsWith('/api/research-team')){if(teamError)throw Error('private model diagnostic must not render');return{ok:true,async json(){return team || {schema_version:1,status:'missing',scope:'post_run_research',controls_trading:false,packet:null,nodes:[],proposal:null,budgets:{calls_used:0,max_calls:6,output_tokens_per_call:500},reason:'No saved review'}}}}
    if(String(url).startsWith('/api/desk-research'))return{ok:true,async json(){return{schema_version:1,status:'insufficient_data',source:'paper',strategies:[],limitations:[]}}};
    return{ok:true,async json(){return{schema_version:2,mode,run_id:mode==='archive'?'archive.jsonl':null,runs:[],runtime:null,records:[],frames,truncated:false,integrity:'not_available'}}}};
  const source=fs.readFileSync(path.join(__dirname,'..','dist','desk.js'),'utf8');
  vm.runInNewContext(source,{document,window,fetch,console,Intl,Date,Number,JSON,String,Array,Math,Promise,URL},{filename:'desk.js'});
  for(let index=0;index<6;index+=1)await new Promise(resolve=>setImmediate(resolve));
  return{getElement,fetchCalls,panel,window,windowEvents,chartSources,chartSelect};
}

test('interactive desk isolates archive prices and candle clicks cannot jump to future evidence',async()=>{
  const first='2026-10-02T18:00:00Z',second='2026-10-02T18:01:00Z';
  const candle=t=>[t,100,102,99,101,20];
  const frames=[{frame_id:'a',contract_id:'MNQ-A',chart_bar_anchor:first,bars:[candle(first)]},
    {frame_id:'b',contract_id:'MNQ-A',chart_bar_anchor:second,bars:[candle(first),candle(second)]}];
  const page=await boot({supervision:disabled,mode:'archive',frames,interactive:true});
  assert.equal(page.chartSources.at(-1).bars.length,2);
  page.windowEvents['pilot:state']({detail:{chart:{bars:[[second,900,902,899,901,999]]}}});
  assert.equal(page.chartSources.at(-1).bars[0].open,100);
  page.chartSelect(Date.parse(first)/1000);assert.equal(page.chartSources.at(-1).bars.length,1);
  page.chartSelect(Date.parse(second)/1000);assert.equal(page.chartSources.at(-1).bars.length,1);
  assert.equal(page.getElement('desk-chart').hidden,true);
});

const disabled={schema_version:1,status:'disabled',controls_trading:false,
  configuration:{model_status:'disabled',news_status:'disabled'},jobs:[],
  news:{status:'disabled',documents:[],assessments:[],sources:[]},proposals:[],reviews:[],budgets:{},
  limitations:['Services require explicit configuration.']};

test('missing canvas context leaves the desk usable with motion disabled',async()=>{
  const page=await boot({supervision:disabled,noCanvas:true});
  assert.equal(page.getElement('desk-motion').disabled,true);
  assert.equal(page.getElement('desk-motion').textContent,'Motion unavailable');
  assert.equal(page.getElement('desk-supervision-status').textContent,'DISABLED');
});

test('master desk boots with disabled supervision and no frame',async()=>{
  const page=await boot({supervision:disabled});
  assert.equal(page.getElement('desk-decision-status').textContent,'—');
  assert.equal(page.getElement('desk-paper-net').textContent,'Hidden');
  assert.equal(page.getElement('desk-frame-position').textContent,'No frames');
  assert.equal(page.getElement('desk-chart-empty').hidden,false);
  assert.equal(page.getElement('desk-supervision-status').textContent,'DISABLED');
  assert.equal(page.getElement('desk-model-status').textContent,'DISABLED');
  assert.equal(page.getElement('desk-news-status').textContent,'DISABLED');
  assert.equal(page.fetchCalls.filter(value=>value==='/api/supervision').length,1);
});

test('supervision endpoint failure is sanitized and remains read-only',async()=>{
  const page=await boot({supervisionError:true});
  assert.equal(page.getElement('desk-supervision-status').textContent,'UNAVAILABLE');
  const limitations=renderedText(page.getElement('desk-supervision-limitations'));
  assert.match(limitations,/Local supervision endpoint unavailable/);
  assert.doesNotMatch(limitations,/private upstream text/);
});

test('ready untrusted news is text-only and only safe HTTPS citations become links',async()=>{
  const supervision={schema_version:1,status:'idle',controls_trading:false,
    configuration:{model_status:'ready',news_status:'available'},
    jobs:[{job_id:'job-1',kind:'news_assessment',status:'succeeded',created_at:'2026-10-02T18:00:00Z',completed_at:'2026-10-02T18:00:01Z',reason:null}],
    news:{status:'ready',sources:[{source_id:'source-1',status:'available',checked_at:'2026-10-02T18:00:00Z',reason:null,next_poll_at:'2026-10-02T18:15:00Z'}],
      documents:[
        {evidence_id:'evil',source_id:'source-1',source:'<img onerror=alert(1)>',title:'<script>headline</script>',summary:'untrusted summary',url:'javascript:alert(1)',version:1,content_sha256:'a'.repeat(64),first_received_at:'2026-10-02T18:00:00Z',available_at:'2026-10-02T18:00:00Z'},
        {evidence_id:'userinfo',source_id:'source-1',source:'Private-looking source',title:'Credential URL',summary:'must remain unlinked',url:'https://user:pass@news.example/private',version:1,content_sha256:'c'.repeat(64),first_received_at:'2026-10-02T18:00:00Z',available_at:'2026-10-02T18:00:00Z'},
        {evidence_id:'safe',source_id:'source-1',source:'Public source',title:'Safe headline',summary:'bounded summary',url:'https://news.example/item',version:1,content_sha256:'b'.repeat(64),first_received_at:'2026-10-02T18:00:00Z',available_at:'2026-10-02T18:00:00Z'}],
      assessments:[{assessment_id:'assessment-1',as_of:'2026-10-02T18:00:02Z',direction:'mixed',horizon:'intraday',uncertainty:'high',relevance:'MNQ context',entities:['NASDAQ'],sectors:['technology'],claims:[
        {kind:'fact',text:'<b>reported fact</b>',evidence_ids:['safe']},
        {kind:'interpretation',text:'untrusted interpretation',evidence_ids:['evil']}],
        evidence_ids:['safe'],contradictory_evidence_ids:['evil'],stale:false,method:'bounded_context_v1',schema_version:1}]},
    proposals:[{proposal_id:'proposal-1',created_at:'2026-10-02T18:00:03Z',status:'pending_human_review',method:'bounded_proposal_v1',controls_trading:false,hypothesis:'<img src=x> hypothesis',rationale:'test rationale',falsification:'reject on failure',evaluation_plan:'M6 only',evidence_ids:['safe','local-m6-report-1','local-m6-report-2']}],
    reviews:[],budgets:{day_utc:'2026-10-02',job_limit:4,jobs_used:1},limitations:['No proven alpha.']};
  const page=await boot({supervision});
  assert.equal(page.getElement('desk-supervision-status').textContent,'IDLE');
  const interpretations=renderedText(page.getElement('desk-supervision-interpretations'));
  assert.match(interpretations,/<b>reported fact<\/b>/);
  assert.match(interpretations,/untrusted interpretation/);
  const proposals=renderedText(page.getElement('desk-supervision-proposals'));
  assert.match(proposals,/<img src=x> hypothesis/);
  assert.match(proposals,/Human review required; no automatic promotion/);
  assert.match(proposals,/local-m6-report-1/);
  assert.match(proposals,/local-m6-report-2/);
  const rendered=[page.getElement('desk-supervision-interpretations'),page.getElement('desk-supervision-sources')].flatMap(allChildren);
  const anchors=rendered.filter(value=>value.tagName==='A');
  assert.equal(anchors.length,3);
  assert.ok(anchors.every(value=>value.href==='https://news.example/item'));
  assert.ok(anchors.every(value=>value.target==='_blank'&&value.rel==='noopener noreferrer'));
  assert.ok(rendered.every(value=>!String(value.href||'').startsWith('javascript:')));
  assert.ok(rendered.every(value=>!String(value.href||'').includes('user:pass@')));
});

test('archive selection never polls current supervision',async()=>{
  const page=await boot({supervision:disabled,mode:'archive'});
  assert.equal(page.fetchCalls.filter(value=>value==='/api/supervision').length,0);
  assert.match(page.getElement('desk-supervision-scope').textContent,/polling is paused/);
});

test('research team remains a current post-run view and detaches from archive frames',async()=>{
  const team={schema_version:1,status:'completed',scope:'post_run_research',controls_trading:false,
    run_id:'saved-1',packet:null,nodes:[{id:'manager',title:'Research manager',status:'completed',summary:'Saved review'}],proposal:null};
  const archive=await boot({supervision:disabled,team,mode:'archive'});
  assert.equal(archive.fetchCalls.filter(value=>value==='/api/research-team').length,0);
  assert.match(archive.getElement('desk-team-scope').textContent,/detached/);
  assert.doesNotMatch(renderedText(archive.getElement('desk-team-nodes')),/Saved review/);
  const historical=await boot({supervision:disabled,team,mode:'live',frames:[{frame_id:'old',current:false}]});
  assert.equal(historical.fetchCalls.filter(value=>value==='/api/research-team').length,0);
  assert.doesNotMatch(renderedText(historical.getElement('desk-team-nodes')),/Saved review/);
  assert.doesNotMatch(historical.getElement('desk-output').textContent,/saved-1/);
});

test('combined shadow preflight and retained decisions never appear as executable orders',async()=>{
  const base={schema_version:1,status:'completed',scope:'live_advisory',controls_trading:false,
    run_id:'qwen-cycle-1',nodes:[],proposal:{stance:'bullish'},automatic:{},packet:null};
  const ready=await boot({supervision:disabled,team:{...base,combined_shadow:{status:'ready',orders_enabled:false}}});
  const readyText=renderedText(ready.getElement('desk-combined-shadow'));
  assert.match(readyText,/Native preflight ready only/);
  assert.match(readyText,/orders disabled/);
  assert.doesNotMatch(readyText,/shadow candidate/);
  const shadow={status:'decisions_recorded',orders_enabled:false,at:'2026-10-11T01:00:00Z',
    team_run:'qwen-cycle-1',kronos:{status:'completed',last_close:25000,mean_predicted_close:25003,
      horizon_minutes:5,paths:[[1],[2],[3],[4]],available_at:'2026-10-11T00:59:00Z'},
    nautilus:{status:'awaiting_future_quote_replay'},decisions:[
      {variant:'kronos',status:'candidate',reason:'SHADOW_ONLY'},
      {variant:'kronos_flow',status:'rejected',reason:'FLOW_DEPTH_UNAVAILABLE'}]};
  const page=await boot({supervision:disabled,team:{...base,combined_shadow:shadow}});
  const text=renderedText(page.getElement('desk-combined-shadow'));
  assert.match(text,/stale retained research · orders disabled/);
  assert.match(text,/mean move 3/);
  assert.match(text,/manager bullish · one shared model, not independent approval/);
  assert.match(text,/recorded shadow candidate · SHADOW_ONLY · no current executable signal/);
  assert.match(text,/rejected · FLOW_DEPTH_UNAVAILABLE/);
  assert.match(text,/Awaiting future quote replay · no simulated fill result yet/);
  assert.match(text,/Risk → Execution.*broker orders disabled/);
  const archive=await boot({supervision:disabled,team:{...base,combined_shadow:shadow},mode:'archive'});
  assert.equal(renderedText(archive.getElement('desk-combined-shadow')),'');
  const mismatched=await boot({supervision:disabled,team:{...base,run_id:'other-cycle',combined_shadow:shadow}});
  assert.match(renderedText(mismatched.getElement('desk-combined-shadow')),/Matching Qwen cycle not shown here/);
});

test('research team missing model and endpoint failure are accurately labeled',async()=>{
  const blocked={schema_version:1,status:'blocked',scope:'post_run_research',controls_trading:false,
    packet:null,nodes:[{id:'forecast',title:'Kronos analyst',status:'missing',summary:'No forecast evidence'},
      {id:'manager',title:'Research manager',status:'blocked',summary:'Local model unavailable'}],proposal:null,
    model:null,budgets:{calls_used:0,max_calls:6,output_tokens_per_call:500},reason:'No local model installed'};
  const page=await boot({supervision:disabled,team:blocked});
  assert.equal(page.getElement('desk-team-status').textContent,'BLOCKED');
  assert.match(renderedText(page.getElement('desk-team-meta')),/No local model installed/);
  assert.match(renderedText(page.getElement('desk-team-nodes')),/No forecast evidence/);
  assert.match(renderedText(page.getElement('desk-team-proposal')),/No proposal recorded/);
  const failure=await boot({supervision:disabled,teamError:true});
  assert.equal(failure.getElement('desk-team-status').textContent,'UNAVAILABLE');
  assert.match(renderedText(failure.getElement('desk-team-meta')),/Local research team endpoint unavailable/);
  assert.doesNotMatch(renderedText(failure.getElement('desk-team-meta')),/private model diagnostic/);
});

test('research team renders actual reports and untrusted text only as text',async()=>{
  const hostile='<img src=x onerror=alert(1)>';
  const team={schema_version:1,status:'completed',scope:'post_run_research',controls_trading:false,
    run_id:'saved-2',created_at:'2026-10-11T20:00:00Z',model:{model:'local-qwen',digest:'a'.repeat(64)},
    packet:{contract_id:'MNQ-Z',review_at:'2026-10-11T19:00:00Z',candles:{count:29,start:'2026-10-11T17:00:00Z',end:'2026-10-11T18:00:00Z'},
      kronos:{windows:4,mae_points:4.2,persistence_mae_points:3.4,drift_mae_points:3.2},
      nautilus:{position_state:'flat',fill_count:2,simulated_net_usd:-16.5},news:{status:'available',documents:[{evidence_id:'news-1'}]},source_hashes:{candles:'b'.repeat(64)}},
    nodes:[{id:'bull',title:'Bull researcher',status:'completed',summary:hostile,output:{stance:'bullish',summary:'Hypothesis only',evidence_ids:['e1'],uncertainties:['timing'],next_tests:['later session']},completed_at:'2026-10-11T20:00:00Z'},
      {id:'bear',title:'Bear researcher',status:'invalid',summary:'Schema invalid'}],
    proposal:{stance:'mixed',summary:'Test chronologically',evidence_ids:['e1'],uncertainties:['sample size'],next_tests:['unseen sessions']},
    budgets:{calls_used:2,max_calls:6,output_tokens_per_call:500}};
  const page=await boot({supervision:disabled,team});
  assert.equal(page.fetchCalls.filter(value=>value==='/api/research-team').length,1);
  assert.equal(page.getElement('desk-team-status').textContent,'COMPLETED');
  assert.match(renderedText(page.getElement('desk-team-meta')),/29 completed/);
  assert.match(renderedText(page.getElement('desk-team-meta')),/available · 1 document/);
  assert.match(page.getElement('desk-team-scope').textContent,/not information available to a past frame/);
  assert.match(renderedText(page.getElement('desk-team-proposal')),/mixed/);
  const nodes=page.getElement('desk-team-nodes').children;
  assert.equal(nodes.length,2);
  assert.equal(nodes[0].children[1].textContent,'COMPLETED');
  assert.equal(nodes[1].children[1].textContent,'INVALID');
  nodes[0].click();
  assert.equal(page.getElement('desk-team-inspector').hidden,false);
  assert.match(renderedText(page.getElement('desk-team-inspector-body')),/e1/);
  assert.match(renderedText(page.getElement('desk-team-inspector-body')),/later session/);
  assert.equal(nodes[0].children[3].textContent,hostile);
  assert.equal(allChildren(page.getElement('desk-team-nodes')).filter(value=>value.tagName==='IMG').length,0);
  assert.match(page.getElement('desk-output').textContent,/post_run_research_team/);
});

test('evidence derivation keeps missing sequence absent and groups recorded kinds',async()=>{
  const page=await boot({supervision:disabled});
  const api=page.window.__deskEvidence;
  const buckets=api.evidenceBuckets([
    {sequence:null,kind:'decision'}, {kind:'strategy'},
    {sequence:4,kind:'technical_outcome'}, {sequence:5,kind:'decision'},
    {sequence:6,kind:'order_flow_observation'},
  ],2);
  assert.equal(buckets.length,2);
  assert.deepEqual(JSON.parse(JSON.stringify(buckets)),[
    {from:4,to:5,total:2,counts:{technical:1,decision:1}},
    {from:6,to:6,total:1,counts:{orderflow:1}},
  ]);
});

test('recorded frame readiness never invents absent specialist output',async()=>{
  const page=await boot({supervision:disabled});
  const api=page.window.__deskEvidence;
  const frame={recorded_status:'ready',observations:{technical:{status:'ready'},regime:null},decision:{decision_id:'d-1'}};
  assert.equal(api.frameNodeStatus(frame,'technical'),'ready');
  assert.equal(api.frameNodeStatus(frame,'regime'),'unavailable');
  assert.equal(api.frameNodeStatus(frame,'decision'),'recorded');
  assert.equal(api.frameNodeStatus(frame,'orderflow'),'unavailable');
});

test('journal prefix follows sequence through selected frame despite later write times',async()=>{
  const page=await boot({supervision:disabled});
  const records=[
    {sequence:10,kind:'task',occurred_at:'2026-10-02T18:01:00Z'},
    {sequence:11,kind:'outcome',frame_id:'frame-1',occurred_at:'2026-10-02T18:01:01Z'},
    {sequence:12,kind:'decision',frame_id:'frame-1',occurred_at:'2026-10-02T18:01:02Z'},
    {sequence:13,kind:'task',occurred_at:'2026-10-02T18:02:00Z'},
    {sequence:14,kind:'outcome',frame_id:'frame-2',occurred_at:'2026-10-02T18:02:01Z'},
  ];
  const prefix=page.window.__deskEvidence.journalPrefix(records,['frame-1']);
  assert.deepEqual(prefix.map(record=>record.sequence),[10,11,12]);
});

test('neuron field is dense, bounded, and has no initial evidence pulse',()=>{
  const page=bootNeuronField();
  assert.ok(page.field._state.neurons.length>=300);
  assert.ok(page.field._state.neurons.length<400);
  assert.equal(page.field._state.signals.length,0);
  assert.equal(page.canvas.width,1600); // CSS width 800 at capped 2x DPR
  assert.ok(page.field._state.edges.length<400);
  page.field.destroy();
});

test('neuron evidence flashes deduplicate records and keep particles bounded',()=>{
  const page=bootNeuronField();
  assert.equal(page.field.flash('technical','live','sequence-11'),true);
  assert.equal(page.field.flash('technical','live','sequence-11'),false);
  assert.equal(page.field._state.signals.length,2);
  for(let index=0;index<100;index+=1)page.field.flash('news','playback',`frame-${index}`);
  assert.ok(page.field._state.signals.length<=32);
  assert.equal(page.field.flash('missing','live','sequence-12'),false);
  page.field.destroy();
});

test('reduced motion and page visibility stop the animation lifecycle',()=>{
  const page=bootNeuronField({reduced:true});
  assert.equal(page.field.isPaused(),true);
  assert.equal(page.field._state.raf,null);
  page.field.setPaused(false);
  assert.notEqual(page.field._state.raf,null);
  page.field.setActive(false);
  assert.equal(page.field._state.raf,null);
  page.field.setActive(true);
  assert.notEqual(page.field._state.raf,null);
  page.document.hidden=true;page.listeners.document.visibilitychange();
  assert.equal(page.field._state.raf,null);
  assert.ok(page.cancelled.length>=1);
  page.field.destroy();
  assert.equal(page.field._state.disposed,true);
});


test('ambient particles circulate without inventing agent activity or accumulating events',()=>{
  const page=bootNeuronField(),first=page.tick(1000),later=page.tick(2400);
  assert.notDeepEqual(first,later);
  assert.ok(later.length>page.field._state.neurons.length);
  assert.ok(later.length<450);
  for(let i=0;i<120;i++)page.tick(2500+i*16);
  assert.equal(page.field._state.signals.length,0);
  assert.equal(page.field._state.seen.size,0);
  assert.deepEqual(page.activity,[]);
  page.field.setPaused(true);page.arcs.length=0;page.listeners.window.resize();
  assert.equal(page.arcs.length,page.field._state.neurons.length);
  page.field.destroy();
});

test('live advisory shows actual role activity and remains detached from archives',async()=>{
  const team={schema_version:1,status:'running',scope:'live_advisory',controls_trading:false,
    automatic:{status:'reviewing'},nodes:[{id:'flow',title:'Order flow',status:'running'}],
    packet:{expires_at:'2026-10-13T01:03:00Z'},budgets:{},proposal:null};
  const page=await boot({supervision:disabled,team});
  assert.match(page.getElement('desk-team-scope').textContent,/Live advisory/);
  assert.match(renderedText(page.getElement('desk-team-nodes')),/Reviewing evidence now/);
  assert.match(renderedText(page.getElement('desk-team-meta')),/reviewing/);
  const archive=await boot({supervision:disabled,team,mode:'archive'});
  assert.doesNotMatch(renderedText(archive.getElement('desk-team-nodes')),/Reviewing evidence now/);
});


test('continuous overview separates monitoring, pressure and Qwen opinion and hides stale values',async()=>{
  const now=new Date().toISOString();
  const team={schema_version:1,status:'completed',scope:'live_advisory',controls_trading:false,
    automatic:{status:'cooldown',source_fresh:true,updated_at:now,interval_seconds:60,
      market_watch:{status:'live',as_of:now,buy_pct:62.5,sell_pct:37.5,movement:'falling',price_change_60s:-2,depth_status:'invalid'}},
    nodes:[{id:'market',title:'Market structure',status:'completed',output:{stance:'bearish'},summary:'Price falling.'}],
    proposal:{stance:'no_proposal',summary:'Wait for confirmation.'}};
  const page=await boot({team});
  assert.equal(page.getElement('desk-team-status').textContent,'MONITORING');
  assert.equal(page.getElement('advisory-buy').textContent,'62.5%');
  assert.equal(page.getElement('advisory-sell').textContent,'37.5%');
  assert.equal(page.getElement('advisory-verdict').textContent,'WAIT');
  assert.match(page.getElement('advisory-movement').textContent,/falling/);
  assert.match(renderedText(page.getElement('desk-team-nodes')),/BEARISH/);
  team.automatic.updated_at='2020-01-01T00:00:00Z';
  const stale=await boot({team});
  assert.equal(stale.getElement('advisory-buy').textContent,'—');
  assert.equal(stale.getElement('advisory-verdict').textContent,'WAITING FOR DATA');
  const archive=await boot({team,mode:'archive'});
  assert.equal(archive.getElement('advisory-buy').textContent,'—');
});

test('continuous native simulation shows open marked net and stale incomplete outcomes',async()=>{
  const now=new Date().toISOString();
  const team={schema_version:1,status:'completed',scope:'live_advisory',controls_trading:false,nodes:[],
    combined_shadow:{status:'decisions_recorded',orders_enabled:false,at:now,decisions:[],
      nautilus:{status:'running',at:now,results:[{variant:'kronos',open_quantity:-6,
        marked_trade_net_usd:-100.32,net_usd:0,attempts:1,censored:true}]}}};
  const page=await boot({team});
  const text=renderedText(page.getElement('desk-combined-shadow'));
  assert.match(text,/UPDATING.*SHORT 6 MNQ/);
  assert.match(text,/100.32.*estimated net/);
  assert.doesNotMatch(text,/incomplete outcome/);
  team.combined_shadow.nautilus.at='2020-01-01T00:00:00Z';
  const stale=await boot({team});
  assert.match(renderedText(stale.getElement('desk-combined-shadow')),/RETAINED.*incomplete outcome/);
  const archive=await boot({team,mode:'archive'});
  assert.doesNotMatch(renderedText(archive.getElement('desk-combined-shadow')),/SHORT 6 MNQ/);
});
