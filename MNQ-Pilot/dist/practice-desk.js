'use strict';
(() => {
  const byId = id => document.getElementById(id);
  const finite = value => typeof value === 'number' && Number.isFinite(value);
  const text = value => value === null || value === undefined || value === '' ? '—' : String(value);
  const number = (value, digits = 2) => finite(value) ? value.toLocaleString('en-US', {minimumFractionDigits: digits, maximumFractionDigits: digits}) : '—';
  const money = value => finite(value) ? `${value < 0 ? '−' : value > 0 ? '+' : ''}$${Math.abs(value).toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2})}` : '—';
  const integer = value => finite(value) ? Math.trunc(value).toLocaleString('en-US') : '—';
  const percent = value => finite(value) ? `${number(value, 1)}%` : '—';
  const statusLabel = value => text(value).replaceAll('_', ' ').toUpperCase();
  const dateTime = value => {
    if (!value) return '—';
    const parsed = new Date(value);
    return Number.isFinite(parsed.getTime()) ? parsed.toLocaleString([], {month:'short', day:'numeric', hour:'2-digit', minute:'2-digit', second:'2-digit'}) : '—';
  };
  const isStale = data => !data || data.status === 'stale' || (finite(data.age_seconds) && data.age_seconds > 90);
  const orderTypes = {1:'LIMIT', 2:'MARKET', 4:'STOP'};
  const orderStatuses = {0:'NONE', 1:'OPEN', 2:'FILLED', 3:'CANCELLED', 4:'EXPIRED', 5:'REJECTED', 6:'PENDING'};
  const orderSides = {0:'BUY', 1:'SELL'};
  function orderPresentation(order) {
    const value=order&&typeof order==='object'?order:{};
    const kind=orderTypes[value.type]||`TYPE ${text(value.type)}`;
    const status=orderStatuses[value.status]||`STATUS ${text(value.status)}`;
    const side=orderSides[value.side]||`SIDE ${text(value.side)}`;
    const prices=[];
    if(finite(value.filledPrice))prices.push(`fill ${number(value.filledPrice)}`);
    if(finite(value.limitPrice))prices.push(`limit ${number(value.limitPrice)}`);
    if(finite(value.stopPrice))prices.push(`stop ${number(value.stopPrice)}`);
    return {title:`${kind} · ${status}`,meta:`${side} ${integer(value.size)}${prices.length?` · ${prices.join(' · ')}`:''}`,detail:`Order ${text(value.id)}`,rejected:value.status===5};
  }
  function positionPresentation(position,status,account,stale,evidence={}) {
    if(evidence.phase==='entry_reconciling')return {state:'RECONCILING',summary:'Entry acknowledged; verifying broker history'};
    if(evidence.is_final&&evidence.reconciled_flat&&status==='stopped')return {state:'FLAT AT END',summary:'Flat at final readback; monitoring stopped'};
    if(position){const historical=stale||evidence.is_final||evidence.account_snapshot_fresh===false;return {state:(historical?'LAST ':'')+(position.side===1?'LONG':position.side===-1?'SHORT':'UNKNOWN'),summary:(historical?'Last recorded: ':'')+(position.side===1?`Long ${integer(position.quantity)} MNQ`:position.side===-1?`Short ${integer(position.quantity)} MNQ`:'Position side unknown')};}
    const confirmedFlat=!stale&&Boolean(account)&&evidence.account_snapshot_fresh!==false&&['running','preview'].includes(status);
    return confirmedFlat?{state:'FLAT',summary:'No open position'}:{state:'UNKNOWN',summary:'Position unknown'};
  }
  function candidateDescription(row) {
    const variant=row?.variant,shortId=String(row?.candidate_id??'—').slice(0,8);
    if(!variant||typeof variant!=='object')return {label:'Candidate',shortId};
    const family=String(variant.family??'Candidate').replaceAll('_',' ').replace(/\b\w/g,letter=>letter.toUpperCase());
    const lookback=finite(variant.lookback)?`${integer(variant.lookback)} bars`:'lookback —';
    const direction=variant.direction?String(variant.direction).toUpperCase():'DIRECTION —';
    const reward=finite(variant.reward_risk)?`${number(variant.reward_risk,1)} R`:'R —';
    return {label:`${family} · ${lookback} · ${direction} · ${reward}`,shortId};
  }
  function learningPresentation(value) {
    if(typeof value==='string')return {at:'—',detail:value};
    const row=value&&typeof value==='object'?value:{};
    return {at:dateTime(row.at),detail:text(row.text??row.reason??row.observation??row.proposal)};
  }
  function paperPresentation(paper) {
    if(paper?.status==='stale')return {label:`Paper snapshot stale • as of ${dateTime(paper.snapshot_at)}`,stale:true};
    if(!paper||paper.status==='unavailable')return {label:'Paper evidence unavailable',stale:true};
    return {label:paper.snapshot_at?`Paper snapshot • as of ${dateTime(paper.snapshot_at)}`:'Paper snapshot time unavailable',stale:false};
  }
  const node = (tag, value, className) => {
    const item = document.createElement(tag);
    if (value !== undefined) item.textContent = String(value);
    if (className) item.className = className;
    return item;
  };
  const setText = (id, value) => { const target = byId(id); if (target) target.textContent = value; };
  const setTone = (id, value, stale) => {
    const target = byId(id); if (!target) return;
    target.classList.remove('positive', 'negative', 'stale-value');
    if (stale && finite(value)) target.classList.add('stale-value');
    else if (finite(value) && value > 0) target.classList.add('positive');
    else if (finite(value) && value < 0) target.classList.add('negative');
  };

  function candidateRanking(trades, paperCandidates, practiceConfirmed = false) {
    const rows = new Map();
    for (const trade of Array.isArray(trades) ? trades : []) {
      if (!trade || trade.source !== 'broker' || !trade.closed || !trade.candidate_id || trade.strategy_performance_eligible === false || trade.classification === 'manual_intervention') continue;
      const key = String(trade.candidate_id);
      const row = rows.get(key) || {candidate_id:key, variant:null, practice_closed_net:null, practice_samples:practiceConfirmed?0:null, paper_closed_net:null, paper_samples:null, paper_censored:false};
      row.practice_samples = (finite(row.practice_samples)?row.practice_samples:0) + 1;
      if (finite(trade.net)) row.practice_closed_net = (row.practice_closed_net === null ? 0 : row.practice_closed_net) + trade.net;
      rows.set(key, row);
    }
    for (const candidate of Array.isArray(paperCandidates) ? paperCandidates : []) {
      if (!candidate || !candidate.variant_id) continue;
      const key = String(candidate.variant_id);
      const row = rows.get(key) || {candidate_id:key, variant:null, practice_closed_net:null, practice_samples:practiceConfirmed?0:null, paper_closed_net:null, paper_samples:null, paper_censored:false};
      row.variant = candidate.variant && typeof candidate.variant === 'object' ? candidate.variant : null;
      row.paper_closed_net = finite(candidate.closed_net) ? candidate.closed_net : null;
      row.paper_samples = finite(candidate.trade_count) ? candidate.trade_count : null;
      row.paper_censored = Boolean(candidate.censored);
      rows.set(key, row);
    }
    return [...rows.values()].sort((left, right) => {
      const leftActual = finite(left.practice_closed_net), rightActual = finite(right.practice_closed_net);
      if (leftActual !== rightActual) return leftActual ? -1 : 1;
      if (leftActual && left.practice_closed_net !== right.practice_closed_net) return right.practice_closed_net - left.practice_closed_net;
      const leftPaper = finite(left.paper_closed_net) && !left.paper_censored, rightPaper = finite(right.paper_closed_net) && !right.paper_censored;
      if (leftPaper !== rightPaper) return leftPaper ? -1 : 1;
      if (leftPaper && left.paper_closed_net !== right.paper_closed_net) return right.paper_closed_net - left.paper_closed_net;
      return left.candidate_id.localeCompare(right.candidate_id);
    });
  }

  function renderCandidateRows(host, rows, stale) {
    const practiceStale = typeof stale === 'object' ? Boolean(stale.practice) : Boolean(stale);
    const paperStale = typeof stale === 'object' ? Boolean(stale.paper) : Boolean(stale);
    host.replaceChildren();
    if (!rows.length) {
      const tr = node('tr'), td = node('td', 'No candidate evidence', 'empty-cell'); td.colSpan = 6; tr.append(td); host.append(tr); return;
    }
    rows.forEach((row, index) => {
      const tr = node('tr');
      const name = node('td'); const wrap = node('span', undefined, 'candidate-name');const description=candidateDescription(row),copy=node('span',undefined,'candidate-copy');
      copy.append(node('span',description.label),node('small',description.shortId,'candidate-id'));wrap.append(copy);
      if (finite(row.practice_closed_net)) wrap.append(node('span', 'BROKER', 'chip broker'));
      if (finite(row.paper_closed_net) || finite(row.paper_samples)) wrap.append(node('span', 'PAPER', 'chip paper'));
      name.append(wrap);
      const actual = node('td', money(row.practice_closed_net));
      const actualSamples = node('td', integer(row.practice_samples));
      const paperValue = row.paper_censored ? 'CENSORED' : money(row.paper_closed_net);
      const paper = node('td', paperValue); const paperSamples = node('td', integer(row.paper_samples));
      if (!practiceStale) {
        if (finite(row.practice_closed_net)) actual.className = row.practice_closed_net > 0 ? 'positive' : row.practice_closed_net < 0 ? 'negative' : '';
      } else if (finite(row.practice_closed_net)) actual.className = 'stale-value';
      if (!paperStale) {
        if (finite(row.paper_closed_net) && !row.paper_censored) paper.className = row.paper_closed_net > 0 ? 'positive' : row.paper_closed_net < 0 ? 'negative' : '';
      } else if (finite(row.paper_closed_net)) paper.className = 'stale-value';
      tr.append(node('td', index + 1), name, actual, actualSamples, paper, paperSamples); host.append(tr);
    });
  }

  function renderTrades(trades, stale) {
    const host = byId('trade-rows'); host.replaceChildren();
    const values = (Array.isArray(trades) ? trades : []).slice().reverse();
    if (!values.length) { const tr=node('tr'),td=node('td','No recorded closed broker trades','empty-cell');td.colSpan=8;tr.append(td);host.append(tr);return; }
    for (const trade of values) {
      const net = node('td', money(trade.net));
      if (!stale && finite(trade.net)) net.className = trade.net > 0 ? 'positive' : trade.net < 0 ? 'negative' : '';
      else if (stale) net.className = 'stale-value';
      const attribution=trade.classification==='interrupted_management'?'Reconciled · Management interrupted':trade.classification==='manual_intervention'?'Reconciled · Manual intervention':'Automated';
      const tr=node('tr'),candidate=node('td');candidate.append(node('span',text(trade.candidate_id)),node('small',attribution, 'candidate-id'));tr.append(node('td',dateTime(trade.closed)),candidate,node('td',trade.side===1?'LONG':trade.side===-1?'SHORT':'—'),node('td',integer(trade.quantity)),node('td',number(trade.entry)),node('td',number(trade.exit)),net,node('td',money(trade.fees)));host.append(tr);
    }
  }

  function stackItem(title, meta, detail, tone) {
    const item=node('div',undefined,'stack-item');
    item.append(node('strong',title,tone||''),node('small',meta));
    if(detail && detail !== '—') item.append(node('p',detail));
    return item;
  }
  function renderOrders(orders) {
    const host=byId('order-list');host.replaceChildren();const values=Array.isArray(orders)?orders:[];
    if(!values.length){host.append(node('p','No orders reported','empty-copy'));return;}
    for(const order of values.slice().reverse()){const view=orderPresentation(order);host.append(stackItem(view.title,view.meta,view.detail,view.rejected?'negative':''));}
  }
  function renderEvents(events) {
    const host=byId('event-list');host.replaceChildren();const values=Array.isArray(events)?events:[];
    if(!values.length){host.append(node('p','No events reported','empty-copy'));return;}
    for(const event of values.slice().reverse().slice(0,20)){
      const content=`${text(event.event)} ${text(event.reason)}`.toLowerCase();const tone=/(fault|reject|error|stop)/.test(content)?'negative':'';
      host.append(stackItem(statusLabel(event.event),dateTime(event.at),text(event.reason),tone));
    }
  }
  function renderLearning(learning) {
    const value=learning && typeof learning==='object'?learning:{};setText('learning-status',statusLabel(value.status));
    setText('promotion-chip',value.auto_promotion===false?'NO AUTO-PROMOTION':value.auto_promotion===true?'AUTO-PROMOTION REPORTED':'AUTO-PROMOTION —');
    const host=byId('learning-list');host.replaceChildren();
    const observations=Array.isArray(value.observations)?value.observations:[],proposals=Array.isArray(value.proposals)?value.proposals:[];
    for(const observation of observations.slice(-8).reverse()){const view=learningPresentation(observation);host.append(stackItem('OBSERVATION',view.at,view.detail));}
    for(const proposal of proposals.slice(-8).reverse()){const view=learningPresentation(proposal);host.append(stackItem('PROPOSAL · REVIEW ONLY',view.at,view.detail));}
    if(!host.children.length)host.append(node('p','No learning observations','empty-copy'));
  }

  function updateRuns(runs) {
    const picker=byId('run-picker'), previous=picker.value;picker.replaceChildren();const current=node('option','Account overview');current.value='';picker.append(current);
    for(const run of Array.isArray(runs)?runs:[]){if(!run||!run.run_id)continue;const option=node('option',`${run.run_id} · ${statusLabel(run.status)} · ${dateTime(run.at)}`);option.value=String(run.run_id);picker.append(option);}
    if([...picker.children].some(option=>option.value===previous))picker.value=previous;
  }

  function renderChart(points, stale) {
    const canvas=byId('equity-chart'), empty=byId('equity-empty');if(!canvas||typeof canvas.getContext!=='function')return;
    const values=(Array.isArray(points)?points:[]).filter(point=>point&&finite(point.net));setText('equity-count',`${values.length} SAMPLE${values.length===1?'':'S'}`);empty.hidden=values.length>0;
    const rect=canvas.getBoundingClientRect(), width=Math.max(1,rect.width),height=Math.max(1,rect.height),dpr=window.devicePixelRatio||1;canvas.width=width*dpr;canvas.height=height*dpr;
    const ctx=canvas.getContext('2d');if(!ctx)return;ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,width,height);if(!values.length)return;
    const nets=values.map(point=>point.net), min=Math.min(0,...nets),max=Math.max(0,...nets),span=Math.max(1,max-min),pad={x:18,y:18},x=index=>pad.x+(width-pad.x*2)*(values.length===1?1:index/(values.length-1)),y=value=>pad.y+(max-value)/span*(height-pad.y*2);
    ctx.strokeStyle='#203849';ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(pad.x,y(0));ctx.lineTo(width-pad.x,y(0));ctx.stroke();
    const gradient=ctx.createLinearGradient?ctx.createLinearGradient(0,0,width,0):null;if(gradient){gradient.addColorStop(0,stale?'#6c8290':'#64a7ff');gradient.addColorStop(1,stale?'#85949b':'#48e1dc');ctx.strokeStyle=gradient}else ctx.strokeStyle=stale?'#85949b':'#48e1dc';ctx.lineWidth=2.5;ctx.beginPath();values.forEach((point,index)=>index?ctx.lineTo(x(index),y(point.net)):ctx.moveTo(x(index),y(point.net)));ctx.stroke();
    const latest=values.at(-1);ctx.fillStyle=stale?'#85949b':latest.net>=0?'#62e6a8':'#ff6f88';ctx.beginPath();ctx.arc(x(values.length-1),y(latest.net),4,0,Math.PI*2);ctx.fill();
  }

  function renderLimitations(limitations) {
    const host=byId('limitations');host.replaceChildren();const values=Array.isArray(limitations)?limitations:[];
    if(!values.length){host.append(node('li','No limitations reported.'));return;}for(const value of values)host.append(node('li',text(value)));
  }

  function completionPresentation(data) {
    const ended=data?.status==='stopped'&&data?.is_final&&data?.reconciled_flat;
    const completed=Boolean(ended&&data.reason==='DURATION_LIMIT');
    const interrupted=Boolean(ended&&!completed);
    return {completed,interrupted,title:interrupted?(data.reason==='CONNECTION_FAULT'?'Stopped early — connection fault':'Practice run stopped early'):completed?(data.mode?.includes('PREVIEW')?'Read-only preview completed':'Practice run completed'):null};
  }

  function candidateTeamPresentation(data) {
    const candidates=Array.isArray(data?.candidates)?data.candidates:null;
    if(!candidates||!candidates.length)return null;
    const stale=isStale(data),final=Boolean(data?.is_final),owner=data?.candidate_owner===null||data?.candidate_owner===undefined?null:String(data.candidate_owner),phase=String(data?.phase??'').toLowerCase();
    const prefix=final?'AT END · ':stale?'LAST RECORDED · ':'';
    const ownerKind=/position|in_position|open/.test(phase)?'POSITION OWNER':/pending|entry|order/.test(phase)?'PENDING OWNER':'ENTRY OWNER';
    const rows=candidates.map(value=>{
      const row=value&&typeof value==='object'?value:{};
      const candidateId=text(row.candidate_id),isOwner=owner!==null&&candidateId===owner;
      const rawStatus=['warming','observing','signal','blocked','selected'].includes(row.status)?row.status:'blocked';
      const state=isOwner?ownerKind:statusLabel(rawStatus);
      const completed=finite(row.completed_minutes)?Math.max(0,Math.trunc(row.completed_minutes)):null,required=finite(row.required_minutes)?Math.max(0,Math.trunc(row.required_minutes)):null;
      const progress=finite(completed)&&finite(required)&&required>0?Math.max(0,Math.min(100,completed/required*100)):0;
      return {candidate_id:candidateId,name:text(row.name),direction:statusLabel(row.direction),priority:finite(row.priority)?Math.trunc(row.priority):null,completed_minutes:completed,required_minutes:required,history_ready:row.history_ready===true,state:`${prefix}${state}`,tone:isOwner?'selected':rawStatus,progress,last_reason:text(row.last_reason)};
    }).sort((left,right)=>(left.priority??Number.MAX_SAFE_INTEGER)-(right.priority??Number.MAX_SAFE_INTEGER));
    const ownerRow=rows.find(row=>row.candidate_id===owner),ownerLabel=ownerRow?`${prefix}${ownerKind} · ${ownerRow.name}`:owner?`${prefix}${ownerKind} · ${owner}`:final?'NO OWNER AT END':stale?'NO RECORDED OWNER':'NO ENTRY OWNER';
    const warm=data?.warm_start&&typeof data.warm_start==='object'?data.warm_start:null;
    const warmCopy=warm?[finite(warm.seeded_minutes)?`${integer(warm.seeded_minutes)} min seeded`:null,warm.seam?`seam ${text(warm.seam)}`:null,warm.reason?text(warm.reason):null].filter(Boolean).join(' · '):null;
    return {rows,ownerLabel,warmStart:warm?{status:`${prefix}${statusLabel(warm.status)}`,copy:warmCopy||'No historical seed detail reported.'}:null};
  }

  function renderCandidateTeam(data) {
    const section=byId('candidate-team'),view=candidateTeamPresentation(data);
    section.hidden=!view;
    if(!view)return;
    setText('candidate-owner',view.ownerLabel);
    const warm=byId('warm-start');warm.hidden=!view.warmStart;
    if(view.warmStart){setText('warm-start-status',view.warmStart.status);setText('warm-start-copy',view.warmStart.copy);}
    const host=byId('candidate-team-rows');host.replaceChildren();
    for(const row of view.rows){
      const item=node('article',undefined,'candidate-team-row'),header=node('header'),title=node('h2',row.name),meta=node('small',`${row.direction} · PRIORITY ${integer(row.priority)} · ${row.candidate_id}`),state=node('span',row.state,`chip outline candidate-state ${row.tone}`);
      header.append(title,meta);
      const progress=node('div',undefined,'candidate-progress'),ready=row.history_ready?'HISTORY READY':'HISTORY INCOMPLETE',copy=node('small',`${integer(row.completed_minutes)} / ${integer(row.required_minutes)} MIN · ${ready}`),bar=node('div',undefined,'candidate-progress-bar'),fill=node('i');fill.style.width=`${row.progress}%`;bar.append(fill);progress.append(copy,node('small',`${number(row.progress,0)}%`),bar);
      item.append(header,state,progress,node('p',row.last_reason==='—'?'No suppression reason reported.':`Latest reason · ${row.last_reason}`,'candidate-reason'));host.append(item);
    }
  }

  function render(data, paper) {
    const scope=data?.history?.scope==='run'?'Selected run':'Account history';
    const unresolved=data?.history?.unresolved_runs?.length||0;
    setText('history-scope',`${scope} · ${integer(data?.history?.run_count)} execution runs${unresolved?` · ${unresolved} unresolved`:''}`);
    setText('ledger-copy',`${scope} · recorded closes, including reconciled manual trades`);
    const realized=data?.equity_basis==='closed_trade_net';
    setText('equity-basis',realized?`${scope} · cumulative closed-trade net; open P&L shown separately`:'Selected run · marked-equity estimate including open P&L');
    setText('equity-empty',realized?'No recorded closed trades':'No marked-equity observations');
    const stale=isStale(data),status=data?.status||'not_started',metrics=data?.metrics||{},account=data?.account||null,prices=data?.prices||null,position=data?.position||null;
    const {completed,interrupted,title}=completionPresentation(data);
    document.body.classList.toggle('stale',stale);setText('snapshot-status',statusLabel(status));setText('mode-chip',statusLabel(data?.mode||'PRACTICE'));
    const dot=byId('freshness-dot');dot.className=`status-dot ${completed?'idle':stale?'stale':status==='running'?'live':['stopped','review_required'].includes(status)?'fault':'idle'}`;
    setText('snapshot-time',data?.snapshot_at?`${dateTime(data.snapshot_at)} · ${finite(data.age_seconds)?`${Math.round(data.age_seconds)}s old`:'age —'}`:'No Practice snapshot');
    const problem=['stopped','review_required','stale'].includes(status);const banner=byId('fault-banner');banner.className=`fault-banner ${completed||status==='running'&&!stale?'good':problem?status==='review_required'||status==='stopped'?'fault':'warn':'neutral'}`;
    setText('fault-title',title|| (status==='running'&&!stale?'Practice observation active':status==='review_required'?'Review required':status==='stopped'?'Practice runner stopped':stale?'Practice evidence is stale':status==='preview'?'Practice preview':'Practice runner not started'));
    const detail=data?.feed_fault?.fault_reason;
    setText('fault-reason',data?.reason?`${data.reason}${detail?` · ${detail} (${text(data.feed_fault.fault_stage)})`:data.reason==='CONNECTION_FAULT'?' · Detailed cause was not recorded.':''}`:(!data?.snapshot_at?'Waiting for read-only Practice evidence. No values are inferred.':'No fault reported.'));
    setText('account-balance',money(account?.balance));setTone('account-balance',account?.balance,stale);setText('account-name',account?.name||'No account reported');setText('account-id',`ID ${text(account?.id)}`);
    setText('contract-id',text(data?.contract_id));setText('bid',number(prices?.bid));setText('ask',number(prices?.ask));setText('trade-price',number(prices?.trade));setText('price-time',prices?.at?`BROKER · ${dateTime(prices.at)}`:'No broker price');
    const positionView=positionPresentation(position,status,account,stale,data||{}),positionCard=byId('position-card');positionCard.classList.remove('flat','long','short');positionCard.classList.add(position?.side===1?'long':position?.side===-1?'short':'flat');
    setText('position-state',positionView.state);setText('position-summary',positionView.summary);setText('position-unrealized',money(position?.unrealized));setTone('position-unrealized',position?.unrealized,stale);setText('position-entry',number(position?.entry));setText('position-stop',number(position?.stop));setText('position-target',number(position?.target));setText('position-candidate',`BROKER · Candidate ${text(position?.candidate_id)}`);
    const warming=['running','preview'].includes(status)&&data?.warmup?.history_ready===false;
    setText('orders-chip',data?.orders_enabled===true?'ENABLED':data?.orders_enabled===false?'LOCKED':'—');setText('phase',interrupted?'STOPPED EARLY':completed?'COMPLETED':warming?`WARMUP ${integer(data.warmup.completed_minutes)} / ${integer(data.warmup.required_minutes)} MIN`:statusLabel(data?.phase));setText('protection-copy',completed||interrupted?'Flat at final readback; monitoring stopped.':finite(position?.stop)?`Native protection reported at ${number(position.stop)}.`:warming?'Building complete one-minute history before evaluating entries.':data?.reason||'No native stop reported.');setText('orders-state',data?.orders_enabled===true?'ENABLED':data?.orders_enabled===false?'LOCKED':'—');
    const metricMap=[['closed-net',metrics.closed_net,money],['day-net',metrics.day_net,money],['open-net',metrics.unrealized,money],['fees',metrics.fees,money],['drawdown-headroom',metrics.drawdown_headroom,money],['combine-net',metrics.combine_net,money],['consistency',metrics.consistency_pct,percent]];
    for(const [id,value,format] of metricMap){setText(id,format(value));if(id!=='consistency'&&id!=='fees'&&id!=='drawdown-headroom')setTone(id,value,stale);}
    setText('trade-count',integer(metrics.trades));setText('record-copy',`W ${integer(metrics.wins)} · L ${integer(metrics.losses)}`);setText('loss-floor',`Virtual floor ${money(metrics.loss_floor)}`);setText('profit-target',`Target ${money(metrics.profit_target)}`);setText('daily-target',money(metrics.daily_profit_target));
    const targetPct=finite(metrics.combine_net)&&finite(metrics.profit_target)&&metrics.profit_target>0?Math.max(0,Math.min(100,metrics.combine_net/metrics.profit_target*100)):null;byId('target-progress').style.width=finite(targetPct)?`${targetPct}%`:'0';setText('target-progress-copy',finite(targetPct)?`${number(targetPct,1)}%`:'—');
    const virtualStart=50000,headroomPct=finite(metrics.drawdown_headroom)&&finite(metrics.loss_floor)&&virtualStart!==metrics.loss_floor?Math.max(0,Math.min(100,metrics.drawdown_headroom/(virtualStart-metrics.loss_floor)*100)):null;byId('headroom-progress').style.width=finite(headroomPct)?`${headroomPct}%`:'0';setText('headroom-copy',money(metrics.drawdown_headroom));
    const paperView=paperPresentation(paper),paperStatus=byId('paper-status');paperStatus.textContent=paperView.label;paperStatus.classList.toggle('stale',paperView.stale);
    updateRuns(data?.runs);renderCandidateTeam(data);renderChart(data?.equity,stale);renderCandidateRows(byId('candidate-rows'),candidateRanking(data?.trades,paper?.candidates,Boolean(data?.run_id&&account)),{practice:stale,paper:paperView.stale});renderTrades(data?.trades,stale);renderOrders(data?.orders);renderEvents(data?.events);renderLearning(data?.learning);renderLimitations(data?.limitations);
  }

  let busy=false,version=0,currentData=null,currentPaper=null;
  async function getJson(url) { const response=await fetch(url,{method:'GET',cache:'no-store'});if(!response.ok)throw new Error('Unavailable');const value=await response.json();if(value.schema_version!==1)throw new Error('Unsupported schema');return value; }
  async function refresh(force=false) {
    if(busy||(!force&&document.hidden))return;busy=true;const request=++version;
    try{
      const run=byId('run-picker').value;const [practice,paper]=await Promise.all([getJson('/api/practice-desk'+(run?'?run='+encodeURIComponent(run):'')),getJson('/api/forward-paper')]);
      if(request===version){currentData=practice;currentPaper=paper;render(practice,paper);}
    }catch(_){if(request===version)render({schema_version:1,mode:'PRACTICE',status:'stale',snapshot_at:null,age_seconds:null,reason:'Local read-only Practice evidence is unavailable.',runs:currentData?.runs||[],metrics:{},trades:[],orders:[],events:[],learning:{auto_promotion:false},limitations:['Local Practice endpoint unavailable; no values are inferred.']},currentPaper||{candidates:[],status:'unavailable'});}
    finally{busy=false;}
  }
  function boot(){byId('run-picker').addEventListener('change',()=>{version++;busy=false;refresh(true)});window.addEventListener('resize',()=>{if(currentData)renderChart(currentData.equity,isStale(currentData))});refresh(true);window.setInterval(refresh,5000);}
  window.PracticeDesk={finite,money,number,isStale,orderPresentation,positionPresentation,completionPresentation,candidateTeamPresentation,candidateDescription,learningPresentation,paperPresentation,candidateRanking,renderCandidateRows,renderTrades,renderChart};
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',boot);else boot();
})();
