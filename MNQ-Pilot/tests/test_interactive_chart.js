'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
function boot() {
  const state = {series: [], fits: 0, scrolls: 0, removes: 0, detached: 0, ranges: [], markers: [], readouts: [], selections: []};
  const scale = {getVisibleRange: () => ({from: 100, to: 200}), setVisibleRange: r => state.ranges.push(r), fitContent: () => state.fits++, scrollToRealTime: () => state.scrolls++};
  const chart = {addSeries() { const s = {sets: [], setData(d) {this.sets.push(d)}, priceScale: () => ({applyOptions(){}})}; state.series.push(s); return s; },
    timeScale: () => scale, subscribeClick(fn){state.click=fn}, subscribeCrosshairMove(fn){state.hover=fn},
    unsubscribeClick(fn){assert.equal(fn,state.click)}, unsubscribeCrosshairMove(fn){assert.equal(fn,state.hover)}, remove(){state.removes++}};
  const window = {LightweightCharts: {createChart: () => chart, CrosshairMode: {Normal: 0},
    createSeriesMarkers: () => ({setMarkers: m => state.markers.push(m), detach: () => state.detached++})}};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../dist/interactive-chart.js'),'utf8'), {window, Date, Number, JSON, Set, Math});
  const api = window.PilotInteractiveChart;
  return {state,api, chart:api.create({}, {onSelect: t => state.selections.push(t), onReadout: t => state.readouts.push(t)})};
}
const bar = (time='2026-10-02T18:00:00Z', extra={}) => ({timestamp:time,open:100,high:102,low:99,close:101,volume:20,...extra});
test('chart converts equivalent zoned timestamps; rejects ambiguous times and invalid OHLC',()=>{
  const {api}=boot();
  assert.equal(api.chartTime('2026-10-02T14:00:00-04:00'),api.chartTime('2026-10-02T18:00:00Z'));
  for(const b of [bar('2026-10-02T18:00:00'),bar(null),bar(undefined,{open:null}),bar(undefined,{high:98}),bar(undefined,{close:Infinity})]) assert.ok(api.prepare([b]).error);
  assert.ok(api.prepare([bar(),bar()]).error);
});
test('volume absence stays absent; real zero volume is retained',()=>{
  const {api}=boot();
  assert.equal(api.prepare([bar(undefined,{volume:null})]).volumes.length,0);
  assert.equal(api.prepare([bar(undefined,{volume:0})]).volumes[0].value,0);
});
test('refresh preserves viewport, unchanged data avoids replacement, identity changes reset',()=>{
  const {chart,state}=boot(); const source={bars:[bar()],identity:'run-a'};
  chart.setSource(source);chart.setSource(source);
  assert.equal(state.series[0].sets.length,1);assert.equal(state.fits,1);
  chart.setSource({...source,bars:[bar(undefined,{close:100.5})]});assert.equal(state.ranges.length,1);
  chart.setSource({...source,identity:'run-b'});assert.equal(state.fits,2);
  chart.fit();chart.latest();assert.equal(state.fits,3);assert.equal(state.scrolls,1);
});
test('rewinding removes future bars and markers; unavailable data clears previous prices',()=>{
  const {chart,state}=boot(); const later=bar('2026-10-02T18:01:00Z');
  chart.setSource({bars:[bar(),later],identity:'a',anchor:later.timestamp,decision:{}});
  assert.equal(state.markers.at(-1).length,1);
  chart.setSource({bars:[bar()],identity:'a',anchor:later.timestamp,decision:{}});
  assert.equal(state.series[0].sets.at(-1).length,1);assert.equal(state.markers.at(-1).length,0);
  chart.setSource({bars:[bar(null)],identity:'a'});
  assert.equal(state.series[0].sets.at(-1).length,0);assert.equal(state.series[1].sets.at(-1).length,0);
});
test('clicks only select supplied bars, and teardown releases all chart resources once',()=>{
  const {chart,state,api}=boot();chart.setSource({bars:[bar()],identity:'a'});
  state.click({time:1});assert.equal(state.selections.length,0);
  state.click({time:api.chartTime(bar().timestamp)});assert.equal(state.selections.length,1);
  chart.destroy();chart.destroy();assert.equal(state.removes,1);assert.equal(state.detached,1);
  state.click({time:api.chartTime(bar().timestamp)});assert.equal(state.selections.length,1);
});
test('hover reports actual candle and missing volume without fabricating metrics',()=>{
  const {state,api}=boot();
  state.hover({time:api.chartTime(bar().timestamp),seriesData:new Map([[state.series[0],bar()]])});
  assert.match(state.readouts.at(-1),/O 100.00 H 102.00 L 99.00 C 101.00 · Vol unavailable/);
});
