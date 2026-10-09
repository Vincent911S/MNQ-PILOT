'use strict';
// Read-only presentation adapter. Market, agent, research, and Practice values
// are rendered only when supplied by their respective local evidence endpoints.
(() => {
  const byId = id => document.getElementById(id);
  const finite = value => typeof value === 'number' && Number.isFinite(value);
  const text = value => value === null || value === undefined || value === '' ? '—' : String(value);
  const number = (value, digits = 2) => finite(value) ? value.toLocaleString('en-US', {minimumFractionDigits:digits, maximumFractionDigits:digits}) : '—';
  const integer = value => finite(value) ? Math.trunc(value).toLocaleString('en-US') : '—';
  const money = value => finite(value) ? `${value < 0 ? '−' : value > 0 ? '+' : ''}$${Math.abs(value).toLocaleString('en-US', {minimumFractionDigits:2, maximumFractionDigits:2})}` : '—';
  const statusLabel = value => text(value).replaceAll('_', ' ').toUpperCase();
  const dateTime = value => {
    if (!value) return '—';
    const parsed = new Date(value);
    return Number.isFinite(parsed.getTime()) ? `${parsed.toLocaleString('en-US', {timeZone:'UTC', month:'short', day:'numeric', hour:'2-digit', minute:'2-digit', second:'2-digit', hour12:false})} UTC` : '—';
  };
  const node = (tag, value, className) => {
    const item = document.createElement(tag);
    if (value !== undefined) item.textContent = String(value);
    if (className) item.className = className;
    return item;
  };
  const setText = (id, value) => { const target=byId(id); if(target) target.textContent=String(value); };

  function chartTime(value) {
    if (finite(value) && value > 0) return Math.floor(value > 1e12 ? value / 1000 : value);
    if (typeof value !== 'string' || !/(Z|[+-]\d\d:\d\d)$/i.test(value)) return null;
    const parsed=Date.parse(value);
    return Number.isFinite(parsed) ? Math.floor(parsed/1000) : null;
  }

  function prepareCandles(values) {
    if (!Array.isArray(values) || values.length > 5000) return {error:'Chart input exceeds its supported window.',candles:[],volumes:[]};
    const candles=[],volumes=[],seen=new Set();
    for (const row of values) {
      const time=chartTime(row && row.timestamp);
      if (!row || time === null || !['open','high','low','close'].every(key => finite(row[key])))
        return {error:'Invalid candle evidence.',candles:[],volumes:[]};
      const candle={time,open:row.open,high:row.high,low:row.low,close:row.close};
      if (candle.high < Math.max(candle.open,candle.close,candle.low) || candle.low > Math.min(candle.open,candle.close) || seen.has(time))
        return {error:'Inconsistent or duplicate candle evidence.',candles:[],volumes:[]};
      seen.add(time);candles.push(candle);
      if (finite(row.volume) && row.volume >= 0) volumes.push({time,value:row.volume,color:row.close>=row.open?'#45d3a066':'#f15d7966'});
    }
    candles.sort((a,b)=>a.time-b.time);volumes.sort((a,b)=>a.time-b.time);
    return {candles,volumes,error:null};
  }

  function statusPresentation(data) {
    const status=data && ['live','archived','stale','unavailable','invalid'].includes(data.status) ? data.status : 'invalid';
    const titles={live:'LIVE OBSERVATION',archived:'ARCHIVED EVIDENCE',stale:'STALE EVIDENCE',unavailable:'EVIDENCE UNAVAILABLE',invalid:'INVALID EVIDENCE'};
    const fallback={live:'Receiving local evidence.',archived:'Viewing a preserved run.',stale:'The latest snapshot is stale.',unavailable:'No order-flow evidence is available.',invalid:'The order-flow response is invalid.'};
    return {status,title:titles[status],reason:text(data && data.reason) === '—' ? fallback[status] : String(data.reason),historical:status==='archived'||status==='stale'};
  }

  function normalizedLevels(levels) {
    if (!Array.isArray(levels)) return [];
    return levels.filter(row => row && finite(row.price) && ['buy','sell','unknown','total','delta'].every(key => row[key] === null || row[key] === undefined || finite(row[key])))
      .filter(row => ['buy','sell','unknown','total'].every(key => !finite(row[key]) || row[key] >= 0))
      .map(row => ({price:row.price,buy:finite(row.buy)?row.buy:null,sell:finite(row.sell)?row.sell:null,unknown:finite(row.unknown)?row.unknown:null,total:finite(row.total)?row.total:null,delta:finite(row.delta)?row.delta:null}));
  }

  function profilePresentation(profile) {
    const levels=normalizedLevels(profile && profile.levels).filter(row => finite(row.total) && row.total >= 0).sort((a,b)=>b.price-a.price);
    const maximum=levels.reduce((value,row)=>Math.max(value,row.total),0);
    return {levels,maximum,poc:finite(profile && profile.poc)?profile.poc:null,vah:finite(profile && profile.vah)?profile.vah:null,val:finite(profile && profile.val)?profile.val:null,vwap:finite(profile && profile.vwap)?profile.vwap:null,total:finite(profile && profile.total)?profile.total:null};
  }

  function footprintPresentation(footprints, selected) {
    const list=Array.isArray(footprints)?footprints.filter(row=>row&&chartTime(row.timestamp)!==null):[];
    const chosen=list.find(row=>String(row.timestamp)===String(selected))||list[list.length-1]||null;
    return {list,chosen,levels:normalizedLevels(chosen&&chosen.levels).sort((a,b)=>b.price-a.price)};
  }

  function footprintAtChartTime(footprints, time) {
    const selected=chartTime(time);
    if(selected===null||!Array.isArray(footprints))return null;
    const minute=Math.floor(selected/60);
    return footprints.find(row=>row&&chartTime(row.timestamp)!==null&&Math.floor(chartTime(row.timestamp)/60)===minute)||null;
  }

  function tradingViewReference(reference,contract,asOf,first,last) {
    const cutoff=chartTime(asOf);
    if(!reference||reference.status!=='available'||reference.source!=='TradingView'||reference.contract_id!==contract||cutoff===null)return [];
    return (Array.isArray(reference.values)?reference.values:[]).filter(row=>{
      const time=chartTime(row&&row.timestamp),available=chartTime(row&&row.available_at);
      return time!==null&&available!==null&&available>=time&&available<=cutoff&&time>=first&&time<=last&&finite(row.value)&&row.value>0;
    }).map(row=>({time:chartTime(row.timestamp),value:row.value,upper:finite(row.upper)&&row.upper>=row.value?row.upper:null,lower:finite(row.lower)&&row.lower<=row.value?row.lower:null}));
  }

  function apiUrl(runId) { return '/api/orderflow-workspace'+(runId?`?run=${encodeURIComponent(runId)}`:''); }

  const Indicators=window.ChartIndicators,Tools=window.ChartTools;
  let chart=null,candleSeries=null,lineSeries=null,volumeSeries=null,priceLines=[],chartSignature=null,chartCandleBounds=null,priceLineSignature=null,chartViewport=null;
  let lastChartInput=null,lastReferences={},lastAsOf=null,lastContract=null,displayBars=[],studySeries={},drawings=[],drawingContract='unknown',drawingTool='pan',pendingPoints=[],selectedDrawing=null,editAnchor=null,dragState=null,brushState=null,undoStack=[],redoStack=[],currentFootprints=[];
  function initChart() {
    const L=window.LightweightCharts,host=byId('price-chart');
    if (!L||!host) return;
    try {
      chart=L.createChart(host,{autoSize:true,layout:{background:{type:'solid',color:'#071019'},textColor:'#79919e',attributionLogo:true},grid:{vertLines:{color:'#10212d'},horzLines:{color:'#10212d'}},rightPriceScale:{borderColor:'#1b3444',scaleMargins:{top:.08,bottom:.25}},timeScale:{timeVisible:true,secondsVisible:false,borderColor:'#1b3444',rightOffset:4},crosshair:{mode:L.CrosshairMode.Normal},localization:{timeFormatter:time=>new Date(Number(time)*1000).toISOString().replace('T',' ').replace('.000Z',' UTC')},handleScroll:{mouseWheel:true,pressedMouseMove:true,horzTouchDrag:true,vertTouchDrag:false},handleScale:{axisPressedMouseMove:true,mouseWheel:true,pinch:true}});
      candleSeries=chart.addSeries(L.CandlestickSeries,{upColor:'#45d3a0',downColor:'#f15d79',borderVisible:false,wickUpColor:'#45d3a0',wickDownColor:'#f15d79',priceFormat:{type:'price',precision:2,minMove:.01}});
      lineSeries=chart.addSeries(L.LineSeries,{color:'#54e1d4',lineWidth:2,visible:false,priceFormat:{type:'price',precision:2,minMove:.01}});
      volumeSeries=chart.addSeries(L.HistogramSeries,{priceScaleId:'',priceFormat:{type:'volume'},lastValueVisible:false,priceLineVisible:false});
      volumeSeries.priceScale().applyOptions({scaleMargins:{top:.82,bottom:0}});
      chart.subscribeCrosshairMove(event=>{
        const selected=chartTime(event.time),bar=displayBars.find(item=>item.time===selected);
        if(bar)setText('chart-readout',`${new Date(bar.time*1000).toISOString().slice(0,16).replace('T',' ')} UTC · O ${number(bar.open)} H ${number(bar.high)} L ${number(bar.low)} C ${number(bar.close)} · Vol ${integer(bar.volume)}`);
      });
      chart.subscribeClick(handleChartClick);
      if(chart.timeScale().subscribeVisibleTimeRangeChange)chart.timeScale().subscribeVisibleTimeRangeChange(renderDrawingLayer);
    } catch (_) { chart=null;candleSeries=null;volumeSeries=null; }
  }
  function updateChart(candles, profile, identity) {
    lastChartInput={candles,profile,identity};
    const prepared=prepareCandles(candles),empty=byId('chart-empty'),frame=Number(byId('chart-frame').value)||1;
    if(!chart)initChart();
    // Logical coordinates retain zoom, fractional pan and empty space beyond bars.
    // Time ranges are clamped to existing candles and shrink on each setData.
    const visible=chart&&chart.timeScale().getVisibleLogicalRange();
    if(chartViewport&&visible)chartViewport.range={...visible};
    if(prepared.error||!chart||!Indicators){
      displayBars=[];if(chart&&candleSeries&&volumeSeries){candleSeries.setData([]);lineSeries.setData([]);volumeSeries.setData([]);for(const series of Object.values(studySeries))series.setData([]);priceLines.forEach(line=>{try{candleSeries.removePriceLine(line)}catch(_){}});priceLines=[];chartSignature=null;priceLineSignature=null;chartCandleBounds=null;}
      if(empty)empty.hidden=false;setText('chart-readout',prepared.error||'Interactive chart library unavailable.');return;
    }
    const source=new Map(candles.map(row=>[chartTime(row.timestamp),row]));
    const input=prepared.candles.map(bar=>{const raw=source.get(bar.time)||{};return {...bar,volume:finite(raw.volume)&&raw.volume>=0?raw.volume:null,vwap:finite(raw.vwap)?raw.vwap:null,vwap_stddev:finite(raw.vwap_stddev)?raw.vwap_stddev:null,complete:raw.complete===true};});
    const bars=Indicators.aggregate(input,frame),signature=JSON.stringify({bars,frame}),changed=chartSignature!==signature,identityChanged=identity!==updateChart.identity;
    const prior=chartViewport&&chartViewport.identity===identity&&chartViewport.frame===frame?chartViewport:null;
    let restore=prior&&prior.range?{...prior.range}:null;
    if(restore&&bars.length){const previousIndex=prior.times.indexOf(bars[0].time);if(previousIndex>=0){restore.from-=previousIndex;restore.to-=previousIndex;}else{const nextIndex=bars.findIndex(bar=>bar.time===prior.times[0]);if(nextIndex>=0){restore.from+=nextIndex;restore.to+=nextIndex;}}}
    displayBars=bars;
    const line=bars.map(bar=>({time:bar.time,value:bar.close})),volumes=bars.filter(bar=>finite(bar.volume)).map(bar=>({time:bar.time,value:bar.volume,color:bar.close>=bar.open?'#45d3a066':'#f15d7966'}));
    if(changed||identityChanged){candleSeries.setData(bars.map(({time,open,high,low,close})=>({time,open,high,low,close})));lineSeries.setData(line);volumeSeries.setData(volumes);chartSignature=signature;updateChart.identity=identity;}
    const lineMode=byId('chart-type').value==='line';candleSeries.applyOptions({visible:!lineMode});lineSeries.applyOptions({visible:lineMode});
    chartCandleBounds=bars.length?{first:bars[0].time,last:bars[bars.length-1].time}:null;
    if(empty){empty.hidden=bars.length>0;empty.querySelector('span').textContent=prepared.candles.length&&!bars.length?'No complete contiguous bars at this interval.':'The selected run has no valid recorded candles.';}
    updateStudies(bars,frame);
    if(bars.length){
      if(restore)chart.timeScale().setVisibleLogicalRange(restore);
      else if(!prior)chart.timeScale().fitContent();
      chartViewport={identity,frame,times:bars.map(bar=>bar.time),range:chart.timeScale().getVisibleLogicalRange()};
    }
    const levelsSignature=JSON.stringify([profile.poc,profile.vah,profile.val,profile.vwap]);
    if(levelsSignature===priceLineSignature){renderDrawingLayer();return;}
    priceLines.forEach(line=>{try{candleSeries.removePriceLine(line)}catch(_){}});priceLines=[];priceLineSignature=levelsSignature;
    const definitions=[['POC',profile.poc,'#ff7ad9',2],['VAH',profile.vah,'#f4bd64',1],['VAL',profile.val,'#54e1d4',1],['Observed segment VWAP',profile.vwap,'#5c9dff',2]];
    for(const [title,price,color,width] of definitions)if(finite(price))priceLines.push(candleSeries.createPriceLine({price,color,lineWidth:width,lineStyle:2,axisLabelVisible:true,title}));
    renderDrawingLayer();
  }
  function studyPeriod(name){const input=byId(`period-${name}`),value=Number(input.value);return Number.isInteger(value)&&value>=2&&value<=200?value:null;}
  function setStudyLine(key,points,color,bars,align=true){
    if(!studySeries[key])studySeries[key]=chart.addSeries(window.LightweightCharts.LineSeries,{color,lineWidth:2,priceLineVisible:false,lastValueVisible:false,priceFormat:{type:'price',precision:2,minMove:.01}});
    const values=new Map(points.map(p=>[p.time,p.value]));studySeries[key].setData(align?bars.map(bar=>values.has(bar.time)?{time:bar.time,value:values.get(bar.time)}:{time:bar.time}):points);
    studySeries[key].applyOptions({visible:points.length>0});
  }
  function drawMini(id,label,points,bars,color,limits){
    const panel=byId(`${id}-panel`),canvas=byId(`${id}-canvas`);panel.hidden=!byId(`study-${id}`).checked;if(panel.hidden)return;
    const latest=points[points.length-1];setText(`${id}-label`,latest?`${label} · ${number(latest.value)}`:`${label} · warming up / unavailable`);
    const box=canvas.getBoundingClientRect(),ratio=window.devicePixelRatio||1;canvas.width=Math.max(1,Math.round(box.width*ratio));canvas.height=Math.max(1,Math.round(box.height*ratio));const ctx=canvas.getContext('2d');if(!ctx||!points.length||!bars.length)return;ctx.scale(ratio,ratio);
    const values=points.map(p=>p.value),lo=limits?limits[0]:Math.min(...values),hi=limits?limits[1]:Math.max(...values),span=Math.max(hi-lo,1e-9),start=bars[0].time,end=bars[bars.length-1].time,width=box.width,height=box.height;
    ctx.strokeStyle=color;ctx.lineWidth=1.5;ctx.beginPath();let previous=null;for(const p of points){if(previous&&p.time-previous.time>Number(byId('chart-frame').value)*60){ctx.stroke();ctx.beginPath();previous=null;}const x=(p.time-start)/Math.max(1,end-start)*width,y=height-7-(p.value-lo)/span*(height-22);if(previous)ctx.lineTo(x,y);else ctx.moveTo(x,y);previous=p;}ctx.stroke();
  }
  function updateStudies(bars,frame){
    if(!chart||!Indicators)return;
    const enabled=name=>byId(`study-${name}`).checked,period=name=>studyPeriod(name),messages=[];
    const sma=enabled('sma')&&period('sma')?Indicators.sma(bars,period('sma'),frame):[],ema=enabled('ema')&&period('ema')?Indicators.ema(bars,period('ema'),frame):[],bb=enabled('bb')&&period('bb')?Indicators.bollinger(bars,period('bb'),2,frame):[];
    const exact=enabled('vwap')?Indicators.observedVwap(bars,Number(byId('vwap-band').value)):[];
    const apply=(key,points,color,align=true)=>setStudyLine(key,points,color,bars,align);
    apply('sma',sma,'#f4bd64');apply('ema',ema,'#a58aff');
    apply('bb-middle',bb.map(p=>({time:p.time,value:p.middle})),'#6d98d8');apply('bb-upper',bb.map(p=>({time:p.time,value:p.upper})),'#6d98d8');apply('bb-lower',bb.map(p=>({time:p.time,value:p.lower})),'#6d98d8');
    apply('vwap',exact.map(p=>({time:p.time,value:p.value})),'#5c9dff');apply('vwap-upper',exact.filter(p=>finite(p.upper)).map(p=>({time:p.time,value:p.upper})),'#3e6daf');apply('vwap-lower',exact.filter(p=>finite(p.lower)).map(p=>({time:p.time,value:p.lower})),'#3e6daf');
    const reference=lastReferences&&lastReferences.tradingview_vwap||{},tv=enabled('tv-vwap')&&bars.length?tradingViewReference(reference,lastContract,lastAsOf,bars[0].time,bars[bars.length-1].time+frame*60-1):[];
    apply('tv-vwap',tv.map(p=>({time:p.time,value:p.value})),'#f7d36a',false);apply('tv-upper',tv.filter(p=>finite(p.upper)).map(p=>({time:p.time,value:p.upper})),'#b58a46',false);apply('tv-lower',tv.filter(p=>finite(p.lower)).map(p=>({time:p.time,value:p.lower})),'#b58a46',false);
    const rsi=enabled('rsi')&&period('rsi')?Indicators.rsi(bars,period('rsi'),frame):[],atr=enabled('atr')&&period('atr')?Indicators.atr(bars,period('atr'),frame):[];
    const panels=byId('study-panels');panels.hidden=!enabled('rsi')&&!enabled('atr');
    drawMini('rsi',`RSI ${period('rsi')||'?'}`,rsi,bars,'#c084fc',[0,100]);drawMini('atr',`ATR ${period('atr')||'?'}`,atr,bars,'#54e1d4');
    for(const [name,values] of [['SMA',sma],['EMA',ema],['Bollinger',bb],['RSI',rsi],['ATR',atr],['Observed VWAP',exact]])if(enabled(name==='Bollinger'?'bb':name==='Observed VWAP'?'vwap':name.toLowerCase())&&!values.length)messages.push(`${name}: insufficient exact evidence / warmup`);
    if(enabled('vwap')&&exact.length&&!exact.some(p=>finite(p.upper)))messages.push('Observed VWAP bands: exact dispersion unavailable');
    setText('study-status',messages.length?messages.join(' · '):'Display-only studies use recorded bars. Observed VWAP bands require exact trade VWAP and dispersion fields.');
    setText('tv-vwap-status',reference.status==='available'?`TradingView reference · ${reference.source_symbol||'symbol unavailable'} · ${reference.anchor||'anchor unavailable'} · ${reference.capture_method||'capture unavailable'}${enabled('tv-vwap')&&!tv.length?' · no values in selected chart window':''}`:'TradingView VWAP values not connected.');
  }
  function handleChartClick(event) {
    if(!event||!event.point||!candleSeries||!chart)return;
    const price=(byId('chart-type').value==='line'?lineSeries:candleSeries).coordinateToPrice(event.point.y),time=chart.timeScale().coordinateToTime(event.point.x);
    const normalized=chartTime(time);
    const frame=Number(byId('chart-frame').value)||1,active=byId('chart-type').value==='line'?lineSeries:candleSeries;
    const project=point=>({x:chart.timeScale().timeToCoordinate(Math.floor(point.time/(frame*60))*frame*60),y:active.priceToCoordinate(point.price)});
    if(drawingTool==='pan'&&!editAnchor){
      const hit=Tools&&Tools.hitTest(drawings,event.point.x,event.point.y,project,byId('chart-shell').clientWidth,byId('chart-shell').clientHeight);
      if(hit){selectDrawing(hit);return;}
      selectDrawing(null);const match=footprintAtChartTime(currentFootprints,event.time),picker=byId('footprint-picker');
      if(match&&picker){picker.value=String(match.timestamp);renderFootprintRows(picker.value);if(window.matchMedia&&window.matchMedia('(max-width: 850px)').matches)byId('footprint-panel').scrollIntoView({behavior:'smooth',block:'nearest'});}return;
    }
    if(!finite(price)||normalized===null||!chartCandleBounds||normalized<chartCandleBounds.first||normalized>chartCandleBounds.last)return;
    const observed=displayBars.find(bar=>bar.time===normalized);if(!observed)return;
    const snapped=byId('drawing-magnet').checked?[observed.open,observed.high,observed.low,observed.close].reduce((a,b)=>Math.abs(b-price)<Math.abs(a-price)?b:a):price;
    const point={time:normalized,price:snapped};
    if(editAnchor){const selected=drawings.find(item=>item.id===selectedDrawing);if(selected&&!selected.locked){const revised=Tools.moveDrawing(selected,editAnchor,point,null,chartCandleBounds);if(revised){commitDrawings(drawings.map(item=>item.id===selectedDrawing?revised:item));setText('drawing-hint','Anchor updated.');}else setText('drawing-hint','Invalid anchor geometry; drawing unchanged.');}editAnchor=null;return;}
    if(drawingTool==='path'){pendingPoints=Tools.appendPoint(pendingPoints,point);setText('drawing-hint',`${pendingPoints.length} path points · Enter, double-click, or Finish path to save · Escape cancels.`);byId('drawing-finish').disabled=pendingPoints.length<2;renderDrawingLayer();return;}
    if(drawingTool==='brush')return;
    if(!Tools||!Tools.TYPES[drawingTool])return;
    pendingPoints.push(point);const required=Tools.TYPES[drawingTool];
    if(pendingPoints.length<required){setText('drawing-hint',`Place point ${pendingPoints.length+1} of ${required}.`);return;}
    const item=makeDrawing(drawingTool,pendingPoints);
    pendingPoints=[];if(item){commitDrawings([...drawings,item]);selectDrawing(item.id);setTool('pan');}else setText('drawing-hint','Invalid drawing geometry. For long, place stop below entry; for short, above entry.');
  }
  function makeDrawing(type,points){return Tools.sanitizeDrawing({id:`${Date.now()}-${Math.random().toString(36).slice(2,8)}`,type,a:points[0],b:points[1],c:points[2],points:type==='path'||type==='brush'?points:undefined,color:byId('drawing-color').value,width:Number(byId('drawing-width').value),style:byId('drawing-style').value,text:byId('drawing-note').value,rr:Number(byId('drawing-rr').value)});}
  function finishPath(){if(drawingTool!=='path')return;if(pendingPoints.length<2){setText('drawing-hint','Add at least two recorded points to finish a path.');return;}const item=makeDrawing('path',pendingPoints);if(item){commitDrawings([...drawings,item]);selectDrawing(item.id);}setTool('pan');}
  function renderDrawingLayer() {
    const canvas=byId('drawing-layer');if(!canvas||!chart||!candleSeries)return;
    const box=canvas.getBoundingClientRect(),ratio=window.devicePixelRatio||1;canvas.width=Math.max(1,Math.round(box.width*ratio));canvas.height=Math.max(1,Math.round(box.height*ratio));
    const ctx=canvas.getContext('2d');if(!ctx)return;ctx.scale(ratio,ratio);ctx.font='11px Segoe UI';
    const frame=Number(byId('chart-frame').value)||1,priceSeries=byId('chart-type').value==='line'?lineSeries:candleSeries;
    const project=point=>point?{x:chart.timeScale().timeToCoordinate(Math.floor(point.time/(frame*60))*frame*60),y:priceSeries.priceToCoordinate(point.price)}:null;
    const segment=(a,b)=>{if(!a||!b||![a.x,a.y,b.x,b.y].every(finite))return;ctx.beginPath();ctx.moveTo(a.x,a.y);ctx.lineTo(b.x,b.y);ctx.stroke();};
    const label=(value,x,y)=>{ctx.fillStyle='#dbeaf0';ctx.fillText(String(value).slice(0,80),Math.max(5,x),Math.max(12,Math.min(box.height-6,y)));ctx.fillStyle=ctx.strokeStyle;};
    for(const item of drawings){if(item.hidden)continue;const a=project(item.a),b=project(item.b),c=project(item.c);if(!a||!finite(a.y))continue;ctx.strokeStyle=item.color;ctx.fillStyle=item.color;ctx.lineWidth=item.width;ctx.setLineDash(item.style==='dash'?[7,5]:item.style==='dot'?[2,4]:[]);
      if(item.type==='level'){segment({x:0,y:a.y},{x:box.width,y:a.y});label(number(item.a.price),8,a.y-5);}
      else if(item.type==='vertical'&&finite(a.x)){segment({x:a.x,y:0},{x:a.x,y:box.height});label(dateTime(item.a.time*1000),a.x+5,16);}
      else if(item.type==='note'&&finite(a.x)){label(item.text||'Note',a.x+5,a.y-5);}
      else if(item.points){const projected=item.points.map(project);for(let i=1;i<projected.length;i++)segment(projected[i-1],projected[i]);}
      else if(b&&[a.x,a.y,b.x,b.y].every(finite)){
        if(['trend','ray','extended','arrow'].includes(item.type)){const ends=Tools.extendLine(a,b,box.width,box.height,item.type==='arrow'?'trend':item.type);if(ends)segment(...ends);if(item.type==='arrow'){const wings=Tools.arrowHead(a,b);if(wings){segment(wings[0],b);segment(wings[1],b);}}}
        else if(item.type==='channel'&&c&&finite(c.x)&&finite(c.y)){const dx=b.x-a.x,dy=c.y-(a.y+(b.y-a.y)*(c.x-a.x)/(Math.abs(dx)>1e-9?dx:1e-9));segment(a,b);segment({x:a.x,y:a.y+dy},{x:b.x,y:b.y+dy});ctx.globalAlpha=.09;ctx.beginPath();ctx.moveTo(a.x,a.y);ctx.lineTo(b.x,b.y);ctx.lineTo(b.x,b.y+dy);ctx.lineTo(a.x,a.y+dy);ctx.closePath();ctx.fill();ctx.globalAlpha=1;}
        else if(item.type==='ellipse'){const rx=Math.abs(b.x-a.x)/2,ry=Math.abs(b.y-a.y)/2;if(rx>0&&ry>0){ctx.beginPath();ctx.ellipse((a.x+b.x)/2,(a.y+b.y)/2,rx,ry,0,0,Math.PI*2);ctx.stroke();ctx.globalAlpha=.1;ctx.fill();ctx.globalAlpha=1;}}
        else if(item.type==='rectangle'||item.type==='measure'){ctx.strokeRect(Math.min(a.x,b.x),Math.min(a.y,b.y),Math.abs(a.x-b.x),Math.abs(a.y-b.y));if(item.type==='rectangle'){ctx.globalAlpha=.12;ctx.fillRect(Math.min(a.x,b.x),Math.min(a.y,b.y),Math.abs(a.x-b.x),Math.abs(a.y-b.y));ctx.globalAlpha=1;}else label(`${number(item.b.price-item.a.price)} pts · ${Math.round(Math.abs(item.b.time-item.a.time)/60)} min`,Math.min(a.x,b.x)+4,Math.min(a.y,b.y)-5);}
        else if(item.type==='fib'||item.type==='fibext'){if(item.type==='fibext'&&(!c||!finite(c.x)))continue;for(const level of Tools.fibPrices(item.a,item.b,item.type==='fibext',item.c)){const y=priceSeries.priceToCoordinate(level.price),left=item.type==='fibext'?Math.min(c.x,b.x):Math.min(a.x,b.x),right=item.type==='fibext'?Math.max(c.x,b.x):Math.max(a.x,b.x);if(finite(y)){segment({x:left,y},{x:right,y});label(`${level.ratio} · ${number(level.price)}`,left+4,y-3);}}}
        else if(item.type==='long'||item.type==='short'){const risk=Tools.riskPrices(item.type,item.a,item.b,item.rr),target=priceSeries.priceToCoordinate(risk.target),left=Math.min(a.x,b.x),right=Math.max(a.x,b.x);if(finite(target)){ctx.globalAlpha=.13;ctx.fillStyle='#5ee3a4';ctx.fillRect(left,Math.min(a.y,target),right-left,Math.abs(a.y-target));ctx.fillStyle='#ff6680';ctx.fillRect(left,Math.min(a.y,b.y),right-left,Math.abs(a.y-b.y));ctx.globalAlpha=1;ctx.fillStyle=item.color;segment({x:left,y:a.y},{x:right,y:a.y});segment({x:left,y:b.y},{x:right,y:b.y});segment({x:left,y:target},{x:right,y:target});label(`${number(item.rr)}R annotation · ${number(risk.risk)} pts risk`,left+4,a.y-5);}}
      }
      if(item.id===selectedDrawing&&!item.locked){ctx.setLineDash([]);for(const p of [a,b,c])if(p&&finite(p.x)&&finite(p.y)){ctx.fillStyle='#e8f1f4';ctx.fillRect(p.x-3,p.y-3,6,6);}}
    }
    if((drawingTool==='path'||drawingTool==='brush')&&pendingPoints.length){ctx.strokeStyle='#cfe8ef';ctx.lineWidth=2;ctx.setLineDash([5,4]);const projected=pendingPoints.map(project);for(let i=1;i<projected.length;i++)segment(projected[i-1],projected[i]);for(const p of projected)if(p&&finite(p.x)&&finite(p.y)){ctx.fillStyle='#cfe8ef';ctx.fillRect(p.x-2,p.y-2,4,4);}}
  }
  function setTool(tool) {
    drawingTool=tool;pendingPoints=[];editAnchor=null;byId('drawing-tool').value=tool;
    byId('drawing-finish').disabled=true;
    setText('drawing-hint',tool==='pan'?'Select a candle for its footprint; select and drag a drawing to edit.':tool==='path'?'Click points, then Enter, double-click, or Finish path. Escape cancels.':tool==='brush'?'Press and drag across observed bars. Release to save; Escape cancels.':`Place ${Tools&&Tools.TYPES[tool]||1} point${Tools&&Tools.TYPES[tool]===1?'':'s'} on observed bars. Escape cancels.`);
    renderDrawingLayer();
  }
  function commitDrawings(next){undoStack.push(drawings.map(item=>({...item})));if(undoStack.length>50)undoStack.shift();redoStack=[];drawings=Tools.sanitizeDrawings(next);Tools.save(window.localStorage,drawingContract,drawings);renderDrawingList();renderDrawingLayer();}
  function restoreDrawingChange(direction){const from=direction==='undo'?undoStack:redoStack,to=direction==='undo'?redoStack:undoStack;if(!from.length)return;to.push(drawings.map(item=>({...item})));drawings=from.pop();Tools.save(window.localStorage,drawingContract,drawings);if(!drawings.some(item=>item.id===selectedDrawing))selectedDrawing=null;renderDrawingList();renderDrawingLayer();}
  function selectDrawing(id){selectedDrawing=id;editAnchor=null;const item=drawings.find(value=>value.id===id);if(item){byId('drawing-color').value=item.color;byId('drawing-width').value=String(item.width);byId('drawing-style').value=item.style;byId('drawing-note').value=item.text;byId('drawing-rr').value=String(item.rr);}renderDrawingList();renderDrawingLayer();}
  function modifySelected(patch){const item=drawings.find(value=>value.id===selectedDrawing);if(!item||item.locked&&!(Object.hasOwn(patch,'locked')||Object.hasOwn(patch,'hidden')))return;commitDrawings(drawings.map(value=>value.id===selectedDrawing?{...value,...patch}:value));}
  function renderDrawingList() {
    const host=byId('drawing-list');if(!host)return;host.replaceChildren();
    if(!drawings.length)host.append(node('span','No saved drawings','muted'));
    for(const item of drawings){const row=node('span',undefined,'drawing-item'),label=node('button',`${item.type.replaceAll('_',' ')} ${number(item.a.price)}`),remove=node('button','×');if(item.id===selectedDrawing)row.classList.add('selected');if(item.hidden)row.classList.add('hidden');if(item.locked)row.classList.add('locked');label.type='button';label.addEventListener('click',()=>selectDrawing(item.id));remove.type='button';remove.setAttribute('aria-label',`Remove ${item.type} drawing`);remove.addEventListener('click',()=>{commitDrawings(drawings.filter(value=>value.id!==item.id));if(selectedDrawing===item.id)selectDrawing(null);});row.append(label,remove);host.append(row);}
    const selected=drawings.find(item=>item.id===selectedDrawing),clear=byId('clear-drawings');if(clear)clear.disabled=!drawings.length;
    for(const id of ['drawing-delete','drawing-lock','drawing-hide','drawing-edit-a','drawing-edit-b','drawing-edit-c'])byId(id).disabled=!selected||(id.startsWith('drawing-edit')&&(selected.locked||!selected[id.slice(-1)]));
    byId('drawing-undo').disabled=!undoStack.length;byId('drawing-redo').disabled=!redoStack.length;
    byId('drawing-lock').textContent=selected&&selected.locked?'Unlock':'Lock';byId('drawing-hide').textContent=selected&&selected.hidden?'Show':'Hide';
  }
  function selectDrawingContract(contract,run) {const next=`${contract||'unknown'}:${run||'no-run'}`;if(next===drawingContract)return;drawingContract=next;drawings=Tools?Tools.load(window.localStorage,next):[];selectedDrawing=null;undoStack=[];redoStack=[];setText('drawing-scope',`Saved locally · ${contract||'unknown'} · ${run||'no run'}`);renderDrawingList();renderDrawingLayer();}

  function updateRuns(runs) {
    const picker=byId('run-picker');if(!picker)return;const previous=picker.value;picker.replaceChildren();const latest=node('option','Latest available');latest.value='';picker.append(latest);
    for(const item of Array.isArray(runs)?runs:[]){if(!item||!item.run_id)continue;const option=node('option',`${item.kind?statusLabel(item.kind)+' · ':''}${item.run_id}`);option.value=item.run_id;picker.append(option);}
    if([...picker.children].some(option=>option.value===previous))picker.value=previous;
  }
  function renderProfile(profile) {
    const view=profilePresentation(profile),host=byId('profile-chart');if(!host)return;host.replaceChildren();
    setText('legend-poc',number(view.poc));setText('legend-vah',number(view.vah));setText('legend-val',number(view.val));setText('legend-vwap',number(view.vwap));
    setText('profile-summary',view.levels.length?`${integer(view.total)} included volume · ${view.levels.length} price levels · ${dateTime(profile.start)} to ${dateTime(profile.end)}`:'No profile evidence. Observed volume is not reconstructed from candles.');
    if(!view.levels.length){host.append(node('p','No profile levels','empty-copy'));return;}
    for(const level of view.levels){const row=node('div',undefined,'profile-row'),atPoc=level.price===view.poc,inValue=finite(view.val)&&finite(view.vah)&&level.price>=view.val&&level.price<=view.vah;if(atPoc)row.classList.add('poc-row');if(inValue)row.classList.add('value-row');const track=node('div',undefined,'profile-track'),scale=view.maximum?level.total/view.maximum*100:0;const knownTotal=(level.buy||0)+(level.sell||0)+(level.unknown||0)||level.total||1;for(const [key,className] of [['buy','profile-buy'],['sell','profile-sell'],['unknown','profile-unknown']]){const bar=node('i',undefined,className);bar.style.width=`${scale*(finite(level[key])?level[key]/knownTotal:0)}%`;track.append(bar);}row.append(node('span',number(level.price),'price'),track,node('span',integer(level.total)));host.append(row);}
  }
  function renderFootprints(footprints) {
    currentFootprints=Array.isArray(footprints)?footprints:[];const picker=byId('footprint-picker'),previous=picker.value,view=footprintPresentation(currentFootprints,previous);picker.replaceChildren();
    if(!view.list.length){const option=node('option','No minutes');option.value='';picker.append(option);}else for(const item of view.list){const option=node('option',dateTime(item.timestamp));option.value=String(item.timestamp);picker.append(option);}if(view.chosen)picker.value=String(view.chosen.timestamp);renderFootprintRows(picker.value);
  }
  function renderFootprintRows(selected) {
    const view=footprintPresentation(currentFootprints,selected),host=byId('footprint-rows');host.replaceChildren();const row=view.chosen||{};
    byId('footprint-meta').replaceChildren(node('span',`Total ${integer(row.total)}`),node('span',`Buy ${integer(row.buy)}`),node('span',`Sell ${integer(row.sell)}`),node('span',`Unknown ${integer(row.unknown)}`),node('span',`Delta ${finite(row.delta)&&row.delta>0?'+':''}${integer(row.delta)}`));
    if(!view.levels.length){const tr=node('tr'),td=node('td','No footprint evidence','empty-cell');td.colSpan=6;tr.append(td);host.append(tr);return;}
    const maximum=Math.max(0,...view.levels.map(level=>finite(level.total)?level.total:0));
    for(const level of view.levels){const tr=node('tr'),delta=node('td',`${finite(level.delta)&&level.delta>0?'+':''}${integer(level.delta)}`,finite(level.delta)?level.delta>0?'positive':level.delta<0?'negative':'':'');if(maximum&&finite(level.total))tr.style.setProperty('--heat',String(Math.min(.18,level.total/maximum*.18)));tr.append(node('td',number(level.price)),node('td',integer(level.buy),'buy-value'),node('td',integer(level.sell),'sell-value'),node('td',integer(level.unknown),'unknown-value'),node('td',integer(level.total)),delta);host.append(tr);}
  }
  function renderLiquidity(liquidity) {
    const value=liquidity&&typeof liquidity==='object'?liquidity:{},host=byId('liquidity-list');setText('liquidity-status',statusLabel(value.status||'unavailable'));setText('liquidity-basis',value.basis?`${value.basis} · Visible anonymous orders; no institution identity is inferred.`:value.reason||'No measured depth evidence. Visible orders are never attributed to institutions.');host.replaceChildren();
    if(value.reason)host.append(node('p',value.reason.replaceAll('_',' '),'subcopy'));
    if(value.first_fault){const fault=value.first_fault;host.append(node('p',`First fault · receipt ${integer(fault.receipt_sequence)} · ${dateTime(fault.received_at)}`,'subcopy'));}
    if(value.transport){const transport=value.transport;host.append(node('p',transport.status==='unavailable'?'Message grouping unavailable in this recording':`Transport groups · ${integer(transport.completed_groups)} complete${transport.pending_elements?` · ${integer(transport.pending_elements)} elements pending`:''}`,'subcopy'));}
    if(value.recovery&&value.recovery.required)host.append(node('p',value.recovery.action||'Fresh market connection required.','subcopy'));
    const levels=Array.isArray(value.levels)?value.levels.filter(row=>row&&finite(row.price)&&finite(row.quantity)&&row.quantity>=0):[];if(!levels.length){host.append(node('p','No eligible depth levels','empty-copy'));return;}for(const level of levels){const reportedSide=String(level.side||'unknown').toLowerCase(),side=reportedSide==='buy'?'bid':reportedSide==='sell'?'ask':reportedSide,row=node('div',undefined,`liquidity-row ${side}`);row.append(node('span',statusLabel(reportedSide),'side'),node('strong',number(level.price)),node('small',`${integer(level.quantity)} shown`));host.append(row);}
  }
  function formatValue(value,units) {if(typeof value==='number'&&!finite(value))return '—';if(!finite(value))return text(value);if(units==='$')return money(value);if(units==='%')return `${number(value,1)}%`;return `${number(value)}${units?` ${units}`:''}`;}
  function renderFeatures(features) {
    const host=byId('feature-grid');host.replaceChildren();const entries=features&&typeof features==='object'?Object.entries(features):[];if(!entries.length){host.append(node('p','No feature evidence','empty-copy'));return;}for(const [name,value] of entries){const detail=value&&typeof value==='object'?value:{},tile=node('article',undefined,`feature-tile ${detail.status||'unavailable'}`),header=node('header');header.append(node('strong',name.replaceAll('_',' ')),node('span',statusLabel(detail.status||'unavailable'),'chip'));tile.append(header,node('b',formatValue(detail.value,detail.units)),node('small',detail.basis||'Basis unavailable'));host.append(tile);}
  }
  function scalarEntries(value,limit=6) {return value&&typeof value==='object'?Object.entries(value).filter(([,item])=>item===null||['string','number','boolean'].includes(typeof item)).slice(0,limit):[];}
  function agentMetricEntries(value) {
    if(!value||typeof value!=='object')return [];
    return Object.entries(value).slice(0,8).map(([name,metric])=>{
      if(metric&&typeof metric==='object'){
        const state=statusLabel(metric.status||'unavailable');
        return [name,`${formatValue(metric.value,metric.units)} · ${state}`];
      }
      return [name,finite(metric)?number(metric):text(metric)];
    });
  }
  function renderDefinitionList(entries,rawNumbers=false) {const list=node('dl');for(const [key,value] of entries){list.append(node('dt',key.replaceAll('_',' ')),node('dd',typeof value==='number'?(rawNumbers?String(value):number(value)):text(value)));}return list;}
  function renderAgents(agents) {
    const host=byId('agent-grid');host.replaceChildren();const list=Array.isArray(agents)?agents:[];if(!list.length){host.append(node('p','No agent observations','empty-copy'));return;}for(const agent of list){const card=node('article',undefined,'agent-card'),header=node('header');header.append(node('strong',agent.name||agent.id||'Unnamed agent'),node('span',statusLabel(agent.status||'unknown'),'chip'));card.append(header,node('p',agent.detail||'No recorded detail.'));const entries=agentMetricEntries(agent.metrics);if(agent.as_of)entries.push(['as of',dateTime(agent.as_of)]);card.append(renderDefinitionList(entries));host.append(card);}
  }
  function renderResearch(research) {
    const value=research&&typeof research==='object'?research:{},host=byId('research-report');setText('research-status',statusLabel(value.status||'unavailable'));setText('research-reason',value.reason||'No research report is attached to this snapshot.');host.replaceChildren();
    if(!value.latest||typeof value.latest!=='object'){host.append(node('p','No trained or evaluated model is claimed.','empty-copy'));return;}
    const report=value.latest,groups=[];
    groups.push(['Report',scalarEntries(report,20).filter(([key])=>!['schema_version'].includes(key))]);
    for(const key of ['trial_summary','selection','costs','source_status'])if(report[key]&&typeof report[key]==='object')groups.push([key,scalarEntries(report[key],20)]);
    if(report.split&&typeof report.split==='object'){const split=report.split;groups.push(['Chronological split',scalarEntries(split.counts,10).concat(scalarEntries(split.purged,10))]);}
    const comparison=report.holdout_comparison;if(value.status==='research_only'&&comparison&&typeof comparison==='object'){
      groups.push(['Holdout context',scalarEntries(comparison,10)]);
      for(const key of ['neural','baseline','abstain_baseline'])if(comparison[key]&&typeof comparison[key]==='object')groups.push([`Holdout ${key}`,scalarEntries(comparison[key],30)]);
    }
    if(Array.isArray(report.limitations))groups.push(['Limitations',report.limitations.filter(item=>typeof item==='string').slice(0,10).map((item,index)=>[String(index+1),item])]);
    for(const [name,entries] of groups){if(!entries.length)continue;const panel=node('section',undefined,'research-panel');panel.append(node('strong',name.replaceAll('_',' ')),renderDefinitionList(entries,true));host.append(panel);}
    if(!host.children.length)host.append(node('p','The report has no displayable scalar evidence.','empty-copy'));
  }
  function pipelinePresentation(pipeline,shadow){
    const valid=pipeline&&pipeline.schema_version===1&&typeof pipeline.status==='string';
    const source=valid&&pipeline.source_counts&&typeof pipeline.source_counts==='object'?pipeline.source_counts:{};
    const count=value=>finite(value)&&value>=0?value:null;
    return {status:valid?pipeline.status:'unavailable',campaign:valid&&typeof pipeline.campaign_id==='string'?pipeline.campaign_id:null,sessions:valid?count(pipeline.eligible_sessions):null,required:valid?count(pipeline.required_sessions):null,observations:valid?count(pipeline.observations):null,sources:Object.entries(source).filter(([,value])=>count(value)!==null).slice(0,8),blockers:valid&&Array.isArray(pipeline.blockers)?pipeline.blockers.filter(item=>typeof item==='string').slice(0,6):[],report:valid&&(typeof pipeline.research_report==='string'||pipeline.research_report&&typeof pipeline.research_report==='object')?pipeline.research_report:null,shadow:shadow&&typeof shadow.status==='string'?shadow:null};
  }
  function renderPipeline(pipeline,shadow){
    const view=pipelinePresentation(pipeline,shadow),host=byId('research-pipeline-content');setText('research-pipeline-status',statusLabel(view.status));host.replaceChildren();
    const shadowPanel=()=>{if(!view.shadow)return;const panel=node('div',undefined,'pipeline-shadow'),latest=view.shadow.last_observation||{};panel.append(node('strong',`Shadow · ${statusLabel(view.shadow.status)}`),node('span',`${view.shadow.reason||'No status reason'} · ${finite(view.shadow.observations)?integer(view.shadow.observations):'—'} observations`));if(latest&&typeof latest==='object'&&latest.status)panel.append(node('span',`Last · ${statusLabel(latest.status)}${latest.direction?` · ${latest.direction}`:''}${finite(latest.expected_signed_points)?` · ${number(latest.expected_signed_points)} points`:''}`));host.append(panel);};
    if(view.status==='unavailable'){host.append(node('p','No local pipeline report is connected yet.','pipeline-empty'));shadowPanel();return;}
    const metrics=node('dl',undefined,'pipeline-metrics');
    for(const [key,value] of [['Campaign',view.campaign],['Research sessions',view.sessions],['Required sessions',view.required],['Observations',view.observations]])metrics.append(node('dt',key),node('dd',typeof value==='number'?integer(value):text(value)));
    host.append(metrics);
    if(view.sessions!==null&&view.required!==null&&view.required>0){const progress=node('div',undefined,'pipeline-progress'),fill=node('span');fill.style.width=`${Math.min(100,view.sessions/view.required*100)}%`;progress.setAttribute('role','progressbar');progress.setAttribute('aria-valuemin','0');progress.setAttribute('aria-valuemax',String(view.required));progress.setAttribute('aria-valuenow',String(Math.min(view.sessions,view.required)));progress.append(fill);host.append(progress);}
    if(view.sources.length){const sources=node('div',undefined,'pipeline-sources');sources.append(node('strong','Sources'));for(const [name,count] of view.sources)sources.append(node('span',`${name.replaceAll('_',' ')} · ${integer(count)}`));host.append(sources);}
    if(view.blockers.length){const list=node('ul',undefined,'pipeline-blockers');for(const reason of view.blockers)list.append(node('li',reason.replaceAll('_',' ')));host.append(node('strong','Next blockers','pipeline-label'),list);}
    if(view.report){const latest=node('p',undefined,'pipeline-report');latest.textContent=typeof view.report==='string'?'Research report recorded':`Research report · ${statusLabel(view.report.status||'status unavailable')}${view.report.reason?` · ${view.report.reason}`:''}`;host.append(latest);}
    shadowPanel();
  }
  function readinessPresentation(value){
    if(!value||value.schema_version!==1||value.execution_authorized!==false||value.promotion_eligible!==false||value.status!=='not_accepted')return {status:'unavailable',next:'Verified readiness summary unavailable.',stages:[]};
    const states=new Set(['pending','evidence_available','invalid','requires_approval','requires_provider_evidence']);
    return {status:'research only',next:typeof value.next_action==='string'?value.next_action:'Acceptance review remains open.',stages:(Array.isArray(value.stages)?value.stages:[]).filter(row=>row&&typeof row.title==='string'&&states.has(row.state)&&typeof row.evidence==='string'&&typeof row.next_action==='string').slice(0,8)};
  }
  function renderReadiness(value){
    const view=readinessPresentation(value),host=byId('buildout-stages');setText('buildout-status',statusLabel(view.status));setText('buildout-next',view.next);host.replaceChildren();
    for(const row of view.stages){const card=node('section',undefined,`buildout-stage ${row.state}`);card.append(node('strong',row.title),node('span',statusLabel(row.state),'chip'),node('p',row.evidence),node('small',row.next_action));host.append(card);}
  }
  function renderPractice(data) {
    const status=data&&data.status?data.status:'unavailable',metrics=data&&data.metrics||{},historical=data&&data.is_final===true;setText('practice-status',historical?'HISTORICAL STOPPED':statusLabel(status));setText('practice-net',money(metrics.closed_net));setText('practice-trades',integer(metrics.trades));setText('practice-day',money(metrics.day_net));setText('practice-room',money(metrics.drawdown_headroom));setText('practice-note',data&&data.snapshot_at?`${historical?'Historical stopped snapshot':'Current snapshot'} · ${data.history&&data.history.scope==='run'?'selected run':'recorded account history'} · ${dateTime(data.snapshot_at)}${historical?' · not a current exposure check':''}${data.reason?` · ${data.reason}`:''}`:'Practice evidence unavailable; no account values are inferred.');
  }
  function render(data) {
    const view=statusPresentation(data),source=data&&data.source||{},profile=profilePresentation(data&&data.profile||{}),identity=`${source.run_id||''}:${source.contract_id||''}:${source.connection_id||''}`;lastReferences=data&&data.references||{};lastAsOf=data&&data.as_of;lastContract=source.contract_id;document.body.classList.toggle('historical',view.historical);const banner=byId('state-banner');banner.className=`state-banner ${view.status}`;setText('state-title',view.title);setText('state-reason',view.reason);setText('state-scope',source.scope?statusLabel(source.scope):'READ ONLY');setText('source-contract',text(source.contract_id));setText('source-provider',text(source.provider));setText('source-run',text(source.run_id));setText('source-window',source.first_at||source.last_at?`${dateTime(source.first_at)} → ${dateTime(source.last_at)}`:'—');setText('snapshot-time',dateTime(data&&data.as_of));setText('chart-title',`${source.contract_id||'MNQ'} · candles and traded volume`);updateRuns(data&&data.runs);selectDrawingContract(source.contract_id,source.run_id);updateChart(data&&data.candles||[],profile,identity);renderProfile(data&&data.profile||{});renderFootprints(data&&data.footprints||[]);renderLiquidity(data&&data.liquidity);renderFeatures(data&&data.features);renderAgents(data&&data.agents);renderResearch(data&&data.research);renderPipeline(data&&data.pipeline,data&&data.shadow);renderReadiness(data&&data.readiness);const execution=data&&data.execution||{};setText('execution-boundary',execution.status==='disarmed'?`Execution · DISARMED${execution.reason?` · ${execution.reason}`:''}`:'Execution · INVALID / UNAVAILABLE');
  }
  async function getJson(url) {const response=await fetch(url,{method:'GET',cache:'no-store'});if(!response.ok)throw new Error('Unavailable');const value=await response.json();if(value.schema_version!==1)throw new Error('Unsupported schema');return value;}
  let workspaceBusy=false,workspaceVersion=0,practiceBusy=false;
  async function refreshWorkspace(force=false){if(workspaceBusy||(!force&&document.hidden))return;workspaceBusy=true;const request=++workspaceVersion;try{const value=await getJson(apiUrl(byId('run-picker').value));if(request===workspaceVersion)render(value);}catch(_){if(request===workspaceVersion)render({schema_version:1,status:'unavailable',reason:'Local order-flow endpoint unavailable; no values are inferred.',runs:[],candles:[],footprints:[],profile:{levels:[],coverage:'observed_trades_only'},liquidity:{status:'unavailable',levels:[]},features:{},agents:[],research:{status:'unavailable',latest:null},execution:{status:'disarmed',reason:'No validated evidence.'}});}finally{workspaceBusy=false;}}
  async function refreshPractice(){if(practiceBusy||document.hidden)return;practiceBusy=true;try{renderPractice(await getJson('/api/practice-desk'));}catch(_){renderPractice({status:'unavailable',metrics:{}});}finally{practiceBusy=false;}}
  function redrawChart(){if(lastChartInput)updateChart(lastChartInput.candles,lastChartInput.profile,lastChartInput.identity);}
  function pointerChartPoint(event){
    if(!chart||!displayBars.length)return null;const shell=byId('chart-shell'),box=shell.getBoundingClientRect(),x=event.clientX-box.left,y=event.clientY-box.top,time=chartTime(chart.timeScale().coordinateToTime(x)),active=byId('chart-type').value==='line'?lineSeries:candleSeries,price=active.coordinateToPrice(y);
    const bar=displayBars.find(item=>item.time===time);if(!finite(price)||!bar)return null;
    const snapped=byId('drawing-magnet').checked?[bar.open,bar.high,bar.low,bar.close].reduce((a,b)=>Math.abs(b-price)<Math.abs(a-price)?b:a):price;
    return {time,price:snapped};
  }
  function cancelDrag(){const shell=byId('chart-shell');if(brushState){const pointerId=brushState.pointerId;brushState=null;pendingPoints=[];shell.classList.remove('dragging');if(shell.hasPointerCapture(pointerId))shell.releasePointerCapture(pointerId);}if(!dragState){renderDrawingLayer();return;}const pointerId=dragState.pointerId;drawings=dragState.origin;dragState=null;shell.classList.remove('dragging');if(shell.hasPointerCapture(pointerId))shell.releasePointerCapture(pointerId);renderDrawingLayer();}
  function startDrawingDrag(event){
    if(drawingTool==='brush'&&event.button===0){const first=pointerChartPoint(event);if(!first)return;const shell=byId('chart-shell');pendingPoints=[first];brushState={pointerId:event.pointerId};shell.classList.add('dragging');shell.setPointerCapture(event.pointerId);event.preventDefault();event.stopPropagation();renderDrawingLayer();return;}
    if(!selectedDrawing||drawingTool!=='pan'||!Tools||event.button!==0)return;const selected=drawings.find(item=>item.id===selectedDrawing);if(!selected||selected.locked||selected.hidden)return;
    const shell=byId('chart-shell'),box=shell.getBoundingClientRect(),x=event.clientX-box.left,y=event.clientY-box.top,frame=Number(byId('chart-frame').value)||1,active=byId('chart-type').value==='line'?lineSeries:candleSeries;
    const project=point=>({x:chart.timeScale().timeToCoordinate(Math.floor(point.time/(frame*60))*frame*60),y:active.priceToCoordinate(point.price)});
    const handle=['a','b','c'].find(key=>{if(!selected[key])return false;const p=project(selected[key]);return finite(p.x)&&finite(p.y)&&Math.hypot(p.x-x,p.y-y)<=10;});
    const body=!handle&&Tools.drawingDistance(selected,x,y,project,box.width,box.height)<=8;
    if(!handle&&!body)return;const from=pointerChartPoint(event);if(!from)return;
    dragState={id:selected.id,mode:handle||'body',from,origin:drawings.map(item=>({...item})),last:null,pointerId:event.pointerId};shell.classList.add('dragging');shell.setPointerCapture(event.pointerId);event.preventDefault();event.stopPropagation();
  }
  function moveDrawingDrag(event){
    if(brushState&&event.pointerId===brushState.pointerId){const point=pointerChartPoint(event);if(point){pendingPoints=Tools.appendPoint(pendingPoints,point);renderDrawingLayer();}event.preventDefault();event.stopPropagation();return;}
    if(!dragState||event.pointerId!==dragState.pointerId)return;const point=pointerChartPoint(event);if(!point)return;const original=dragState.origin.find(item=>item.id===dragState.id);if(!original)return;
    const candidate=Tools.moveDrawing(original,dragState.mode,point,dragState.from,chartCandleBounds);if(!candidate)return;
    drawings=dragState.origin.map(item=>item.id===dragState.id?candidate:item);dragState.last=drawings;renderDrawingLayer();event.preventDefault();event.stopPropagation();
  }
  function finishDrawingDrag(event){if(brushState&&event.pointerId===brushState.pointerId){const shell=byId('chart-shell'),point=pointerChartPoint(event);if(point)pendingPoints=Tools.appendPoint(pendingPoints,point);brushState=null;shell.classList.remove('dragging');if(shell.hasPointerCapture(event.pointerId))shell.releasePointerCapture(event.pointerId);const item=pendingPoints.length>=2?makeDrawing('brush',pendingPoints):null;pendingPoints=[];if(item){commitDrawings([...drawings,item]);selectDrawing(item.id);setTool('pan');}else{setText('drawing-hint','Brush needs at least two distinct observed points.');renderDrawingLayer();}event.preventDefault();event.stopPropagation();return;}if(!dragState||event.pointerId!==dragState.pointerId)return;const state=dragState;dragState=null;const shell=byId('chart-shell');shell.classList.remove('dragging');if(shell.hasPointerCapture(event.pointerId))shell.releasePointerCapture(event.pointerId);if(state.last){drawings=state.origin;commitDrawings(state.last);}event.preventDefault();event.stopPropagation();}
  function boot(){
    initChart();byId('run-picker').addEventListener('change',()=>{workspaceVersion++;workspaceBusy=false;refreshWorkspace(true)});byId('footprint-picker').addEventListener('change',event=>renderFootprintRows(event.target.value));
    byId('drawing-tool').addEventListener('change',event=>setTool(event.target.value));
    byId('drawing-finish').addEventListener('click',finishPath);
    for(const id of ['chart-frame','chart-type','vwap-band','period-sma','period-ema','period-bb','period-rsi','period-atr','study-sma','study-ema','study-bb','study-rsi','study-atr','study-vwap','study-tv-vwap'])byId(id).addEventListener('change',redrawChart);
    byId('chart-fit').addEventListener('click',()=>{if(chart)chart.timeScale().fitContent();renderDrawingLayer()});
    for(const [id,factor] of [['zoom-in',1.4],['zoom-out',1/1.4]])byId(id).addEventListener('click',()=>{if(chart){const scale=chart.timeScale(),spacing=scale.options().barSpacing;scale.applyOptions({barSpacing:Math.max(2,Math.min(80,spacing*factor))});renderDrawingLayer();}});
    byId('drawing-undo').addEventListener('click',()=>restoreDrawingChange('undo'));byId('drawing-redo').addEventListener('click',()=>restoreDrawingChange('redo'));
    byId('drawing-delete').addEventListener('click',()=>{if(selectedDrawing){commitDrawings(drawings.filter(item=>item.id!==selectedDrawing));selectDrawing(null);}});
    byId('clear-drawings').addEventListener('click',()=>{if(drawings.length){commitDrawings([]);selectDrawing(null);}});
    for(const anchor of ['a','b','c'])byId(`drawing-edit-${anchor}`).addEventListener('click',()=>{const item=drawings.find(value=>value.id===selectedDrawing);if(item&&!item.locked&&item[anchor]){setTool('pan');editAnchor=anchor;setText('drawing-hint',`Place new point ${anchor.toUpperCase()} on an observed bar. Escape cancels.`);}});
    for(const [id,key,convert] of [['drawing-color','color',value=>value],['drawing-width','width',Number],['drawing-style','style',value=>value],['drawing-note','text',value=>value],['drawing-rr','rr',Number]])byId(id).addEventListener('change',event=>modifySelected({[key]:convert(event.target.value)}));
    byId('drawing-lock').addEventListener('click',()=>{const item=drawings.find(value=>value.id===selectedDrawing);if(item)modifySelected({locked:!item.locked});});
    byId('drawing-hide').addEventListener('click',()=>{const item=drawings.find(value=>value.id===selectedDrawing);if(item)modifySelected({hidden:!item.hidden});});
    const shell=byId('chart-shell');shell.addEventListener('pointerdown',startDrawingDrag,true);shell.addEventListener('pointermove',moveDrawingDrag,true);shell.addEventListener('pointerup',finishDrawingDrag,true);shell.addEventListener('pointercancel',cancelDrag,true);shell.addEventListener('dblclick',event=>{if(drawingTool==='path'){event.preventDefault();event.stopPropagation();finishPath();}},true);
    document.addEventListener('keydown',event=>{const tag=document.activeElement&&document.activeElement.tagName,editing=['INPUT','TEXTAREA','SELECT'].includes(tag);if(event.key==='Escape'){cancelDrag();setTool('pan');return;}if(event.key==='Enter'&&drawingTool==='path'&&!['INPUT','TEXTAREA'].includes(tag)){event.preventDefault();finishPath();return;}if(editing)return;if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==='z'){event.preventDefault();restoreDrawingChange(event.shiftKey?'redo':'undo');return;}if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==='y'){event.preventDefault();restoreDrawingChange('redo');return;}if(event.key==='Delete'&&selectedDrawing){commitDrawings(drawings.filter(item=>item.id!==selectedDrawing));selectDrawing(null);}});
    window.addEventListener('resize',()=>{renderDrawingLayer();redrawChart()});renderDrawingList();refreshWorkspace(true);refreshPractice();window.setInterval(refreshWorkspace,2000);window.setInterval(refreshPractice,5000);
  }
  window.OrderflowWorkspace={finite,number,money,chartTime,prepareCandles,statusPresentation,normalizedLevels,profilePresentation,footprintPresentation,footprintAtChartTime,tradingViewReference,pipelinePresentation,readinessPresentation,agentMetricEntries,apiUrl};
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',boot);else boot();
})();
