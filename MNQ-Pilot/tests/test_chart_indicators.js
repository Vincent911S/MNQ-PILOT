'use strict';
const test=require('node:test'),assert=require('node:assert/strict');
const I=require('../dist/chart-indicators.js');
const base=1791482400;
const bars=(closes,step=60)=>closes.map((close,i)=>({time:base+i*step,open:close-1,high:close+1,low:close-2,close,volume:10,vwap:close-.25,vwap_stddev:.5,complete:true}));

test('aggregation uses only complete contiguous aligned buckets and never fills missing minutes',()=>{
  const raw=bars([10,11,12,13,14,15]);
  assert.equal(I.aggregate(raw,3).length,2);
  assert.deepEqual(I.aggregate(raw,3)[0],{time:base,open:9,high:13,low:8,close:12,volume:30,vwap:11.75,vwap_stddev:.5});
  assert.equal(I.aggregate([raw[0],raw[2],raw[3]],3).length,0);
  assert.equal(I.aggregate(raw.slice(0,2),3).length,0);
  assert.equal(I.aggregate([{...raw[0],complete:false},raw[1],raw[2]],3).length,0);
});

test('SMA and EMA seed only after full period, reset after a gap, and ignore future bars',()=>{
  const raw=bars([10,11,12,13,14]);
  assert.deepEqual(I.sma(raw.slice(0,3),3).map(x=>x.value),[11]);
  assert.deepEqual(I.ema(raw.slice(0,3),3).map(x=>x.value),[11]);
  assert.deepEqual(I.ema(raw,3).map(x=>x.value),[11,12,13]);
  const withGap=[...raw.slice(0,3),...bars([20,21,22],60).map(b=>({...b,time:b.time+600}))];
  assert.deepEqual(I.sma(withGap,3).map(x=>x.value),[11,21]);
  assert.deepEqual(I.sma(raw.slice(0,4),3),I.sma([...raw.slice(0,4),{...raw[4],close:999}],3).slice(0,2));
});

test('Wilder RSI and ATR require previous close and never emit warmup values',()=>{
  const rising=bars([10,11,12,13,14]);
  assert.deepEqual(I.rsi(rising,3).map(x=>x.value),[100,100]);
  assert.equal(I.rsi(bars([10,10,10,10]),3)[0].value,50);
  assert.equal(I.rsi(rising.slice(0,3),3).length,0);
  assert.equal(I.atr(rising.slice(0,3),3).length,0);
  assert.equal(I.atr(rising.slice(0,4),3)[0].value,3);
});

test('Bollinger uses population deviation, and exact VWAP bands stay unavailable without fields',()=>{
  const data=bars([10,12,14]);
  const bb=I.bollinger(data,3,2)[0];assert.equal(bb.middle,12);assert.ok(Math.abs(bb.upper-(12+2*Math.sqrt(8/3)))<1e-10);
  assert.equal(I.bollinger(data.slice(0,2),3).length,0);
  assert.equal(I.observedVwap(data.map(({vwap,vwap_stddev,...rest})=>rest)).length,0);
  assert.deepEqual(I.observedVwap(data,2)[0],{time:base,value:9.75,upper:10.75,lower:8.75});
  assert.deepEqual(I.observedVwap(data.map(({vwap_stddev,...rest})=>rest))[0],{time:base,value:9.75,upper:null,lower:null});
});
