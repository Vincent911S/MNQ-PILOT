'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const elements = new Map();
function element() { return {value:'',textContent:'',children:[],classList:{contains:()=>true},
  append(...items){this.children.push(...items)},replaceChildren(){this.children=[]},
  setAttribute(){},addEventListener(){}}; }
const document = {hidden:false,createElement:element,getElementById(id){if(!elements.has(id))elements.set(id,element());return elements.get(id)}};
const window = {setInterval(){}};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../dist/forward-panel.js'),'utf8'),
  {window,document,fetch:async()=>({ok:true,json:async()=>({schema_version:1,status:'waiting_for_snapshot',runs:[],candidates:[]})}),Number,Date,Math,JSON,encodeURIComponent});
test('profit/loss/zero have distinct heatmap tones',()=>{
  assert.equal(window.__forwardView.tone({marked_net:25},false),'profit');
  assert.equal(window.__forwardView.tone({marked_net:-25},false),'loss');
  assert.equal(window.__forwardView.tone({marked_net:0},false),'neutral');
});
test('censored, stale and absent values never look like a current profit',()=>{
  assert.equal(window.__forwardView.tone({marked_net:25,censored:true},false),'unavailable');
  assert.equal(window.__forwardView.tone({marked_net:25},true),'unavailable');
  assert.equal(window.__forwardView.tone({marked_net:null},false),'unavailable');
  assert.equal(window.__forwardView.money(null),'—');
  assert.equal(window.__forwardView.money(-25),'−$25.00');
});
