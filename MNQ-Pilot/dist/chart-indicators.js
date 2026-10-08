'use strict';
// Display-only studies. Inputs are recorded bars; output never enters trading decisions.
((root,factory)=>{const api=factory();if(typeof module==='object'&&module.exports)module.exports=api;root.ChartIndicators=api;})(typeof window!=='undefined'?window:globalThis,()=>{
  const finite=n=>typeof n==='number'&&Number.isFinite(n);
  const FRAMES=[1,3,5,15,30,60];
  function validBar(b){return b&&finite(b.time)&&finite(b.open)&&finite(b.high)&&finite(b.low)&&finite(b.close)&&b.high>=Math.max(b.open,b.close,b.low)&&b.low<=Math.min(b.open,b.close)&&(!('volume'in b)||b.volume===null||finite(b.volume)&&b.volume>=0);}
  function aggregate(bars,minutes){
    if(!FRAMES.includes(minutes)||!Array.isArray(bars))return [];
    const ordered=bars.filter(validBar).slice().sort((a,b)=>a.time-b.time);
    if(minutes===1)return ordered;
    const seconds=minutes*60,out=[];let group=[];let bucket=null;
    const flush=()=>{
      if(group.length!==minutes||group[0].time!==bucket||group.some((b,i)=>b.time!==bucket+i*60||b.complete!==true))return;
      const last=group[group.length-1];out.push({time:bucket,open:group[0].open,high:Math.max(...group.map(b=>b.high)),low:Math.min(...group.map(b=>b.low)),close:last.close,volume:group.every(b=>finite(b.volume))?group.reduce((n,b)=>n+b.volume,0):null,vwap:finite(last.vwap)?last.vwap:null,vwap_stddev:finite(last.vwap_stddev)?last.vwap_stddev:null});
    };
    for(const b of ordered){const next=Math.floor(b.time/seconds)*seconds;if(bucket!==next){if(group.length)flush();bucket=next;group=[];}group.push(b);}
    if(group.length)flush();return out;
  }
  function segments(bars,minutes){const out=[];let part=[];for(const bar of bars){if(!validBar(bar))continue;if(part.length&&bar.time!==part[part.length-1].time+minutes*60){out.push(part);part=[];}part.push(bar);}if(part.length)out.push(part);return out;}
  function sma(bars,period,minutes=1){const out=[];if(!Number.isInteger(period)||period<2)return out;for(const part of segments(bars,minutes)){let sum=0;for(let i=0;i<part.length;i++){sum+=part[i].close;if(i>=period)sum-=part[i-period].close;if(i>=period-1)out.push({time:part[i].time,value:sum/period});}}return out;}
  function ema(bars,period,minutes=1){const out=[];if(!Number.isInteger(period)||period<2)return out;const alpha=2/(period+1);for(const part of segments(bars,minutes)){if(part.length<period)continue;let value=part.slice(0,period).reduce((n,b)=>n+b.close,0)/period;out.push({time:part[period-1].time,value});for(let i=period;i<part.length;i++){value=alpha*part[i].close+(1-alpha)*value;out.push({time:part[i].time,value});}}return out;}
  function rsi(bars,period,minutes=1){const out=[];if(!Number.isInteger(period)||period<2)return out;for(const part of segments(bars,minutes)){if(part.length<=period)continue;let gain=0,loss=0;for(let i=1;i<=period;i++){const d=part[i].close-part[i-1].close;gain+=Math.max(d,0);loss+=Math.max(-d,0);}gain/=period;loss/=period;const value=()=>loss===0?(gain===0?50:100):100-100/(1+gain/loss);out.push({time:part[period].time,value:value()});for(let i=period+1;i<part.length;i++){const d=part[i].close-part[i-1].close;gain=(gain*(period-1)+Math.max(d,0))/period;loss=(loss*(period-1)+Math.max(-d,0))/period;out.push({time:part[i].time,value:value()});}}return out;}
  function bollinger(bars,period,multiplier=2,minutes=1){const out=[];if(!Number.isInteger(period)||period<2||!finite(multiplier)||multiplier<=0)return out;for(const part of segments(bars,minutes)){for(let i=period-1;i<part.length;i++){const close=part.slice(i-period+1,i+1).map(b=>b.close),middle=close.reduce((a,b)=>a+b,0)/period,sd=Math.sqrt(close.reduce((a,b)=>a+(b-middle)**2,0)/period);out.push({time:part[i].time,middle,upper:middle+multiplier*sd,lower:middle-multiplier*sd});}}return out;}
  function atr(bars,period,minutes=1){const out=[];if(!Number.isInteger(period)||period<2)return out;for(const part of segments(bars,minutes)){if(part.length<period+1)continue;const tr=i=>Math.max(part[i].high-part[i].low,Math.abs(part[i].high-part[i-1].close),Math.abs(part[i].low-part[i-1].close));let value=0;for(let i=1;i<=period;i++)value+=tr(i);value/=period;out.push({time:part[period].time,value});for(let i=period+1;i<part.length;i++){value=(value*(period-1)+tr(i))/period;out.push({time:part[i].time,value});}}return out;}
  function observedVwap(bars,multiplier=1){if(!finite(multiplier)||multiplier<0)return [];return Array.isArray(bars)?bars.filter(b=>validBar(b)&&finite(b.vwap)).map(b=>({time:b.time,value:b.vwap,upper:finite(b.vwap_stddev)&&b.vwap_stddev>=0?b.vwap+multiplier*b.vwap_stddev:null,lower:finite(b.vwap_stddev)&&b.vwap_stddev>=0?b.vwap-multiplier*b.vwap_stddev:null})):[];}
  return {FRAMES,aggregate,sma,ema,rsi,bollinger,atr,observedVwap,validBar};
});
