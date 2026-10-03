'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

function fakeContext() {
  const noOp = () => {};
  return {
    clearRect: noOp, setTransform: noOp, beginPath: noOp, moveTo: noOp,
    lineTo: noOp, stroke: noOp, fill: noOp, closePath: noOp, fillRect: noOp,
    fillText: noOp, save: noOp, restore: noOp, setLineDash: noOp,
  };
}

function fakeElement(id = '') {
  const classes = new Set(id === 'master' ? ['active'] : []);
  const element = {
    id, value: '', textContent: '', hidden: false, disabled: false, dataset: {},
    style: {}, children: [], width: 0, height: 0,
    classList: {
      contains: value => classes.has(value),
      add: value => classes.add(value),
      remove: value => classes.delete(value),
      toggle: (value, enabled) => enabled ? classes.add(value) : classes.delete(value),
    },
    addEventListener() {}, setAttribute() {},
    replaceChildren(...values) { this.children = values; },
    append(...values) { this.children.push(...values); },
    querySelector() { return null; },
    getBoundingClientRect() { return {width: 800, height: 320}; },
    getContext() { return fakeContext(); },
  };
  return element;
}

test('master desk boots with a valid empty live response', async () => {
  const elements = new Map();
  const getElement = id => {
    if (!elements.has(id)) elements.set(id, fakeElement(id));
    return elements.get(id);
  };
  const document = {
    hidden: false,
    getElementById: getElement,
    querySelectorAll() { return []; },
    querySelector() { return null; },
    createElement() { return fakeElement(); },
    createElementNS() { return fakeElement(); },
    addEventListener() {},
  };
  const window = {
    devicePixelRatio: 1,
    addEventListener() {},
    setInterval() { return 1; },
    clearInterval() {},
    setTimeout() { return 1; },
  };
  const fetch = async url => ({
    ok: true,
    async json() {
      if (String(url).startsWith('/api/desk-research')) {
        return {schema_version: 1, status: 'insufficient_data', source: 'paper', strategies: [], limitations: []};
      }
      return {schema_version: 2, mode: 'live', run_id: null, runs: [], runtime: null,
        records: [], frames: [], truncated: false, integrity: 'not_available'};
    },
  });
  const source = fs.readFileSync(path.join(__dirname, '..', 'dist', 'desk.js'), 'utf8');
  vm.runInNewContext(source, {document, window, fetch, console, Intl, Date, Number, JSON, String, Array, Math, Promise}, {filename: 'desk.js'});
  await new Promise(resolve => setImmediate(resolve));
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(getElement('desk-decision-status').textContent, '—');
  assert.equal(getElement('desk-paper-net').textContent, 'Hidden');
  assert.equal(getElement('desk-frame-position').textContent, 'No frames');
  assert.equal(getElement('desk-chart-empty').hidden, false);
});
