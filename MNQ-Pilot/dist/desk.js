'use strict';
(() => {
  const byId = id => document.getElementById(id);
  const model = {
    app: null,
    data: null,
    research: null,
    selectedRun: '',
    selectedIndex: -1,
    selectedNode: 'supervisor',
    followLatest: true,
    loading: false,
    researchLoading: false,
    requestVersion: 0,
    researchVersion: 0,
    lastSequence: null,
    playTimer: null,
    lastResearchFetch: 0,
  };

  const nodeNames = {
    data: 'Market data', technical: 'Technical', regime: 'Regime', orderflow: 'Order flow',
    strategy: 'Strategy', decision: 'Decision', supervisor: 'Supervisor', risk: 'Risk',
    execution: 'Execution', research: 'Research', news: 'News + context',
  };

  function masterVisible() {
    return byId('master') && byId('master').classList.contains('active');
  }

  function hasValue(value) {
    return value !== null && value !== undefined && value !== '';
  }

  function asArray(value) {
    return Array.isArray(value) ? value : [];
  }

  function statusOf(value, fallback = 'unavailable') {
    const raw = typeof value === 'string' ? value : value && (value.status || value.recorded_status);
    if (!hasValue(raw)) return fallback;
    return String(raw).toLowerCase().replaceAll(' ', '_');
  }

  function statusLabel(value) {
    return statusOf(value).replaceAll('_', ' ').toUpperCase();
  }

  function setStatus(element, value) {
    if (!element) return;
    const status = statusOf(value);
    element.textContent = status.replaceAll('_', ' ').toUpperCase();
    element.dataset.status = status === 'invalid' || status === 'error' ? 'failed' : status;
  }

  function timeLabel(value, includeDate = true) {
    if (!hasValue(value)) return '—';
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return String(value);
    const options = includeDate
      ? {timeZone: 'America/New_York', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit'}
      : {timeZone: 'America/New_York', hour: '2-digit', minute: '2-digit', second: '2-digit'};
    return `${date.toLocaleString('en-US', options)} ET`;
  }

  function numberLabel(value, maximumFractionDigits = 2) {
    if (!hasValue(value)) return '—';
    return Number.isFinite(Number(value))
      ? new Intl.NumberFormat('en-US', {maximumFractionDigits}).format(Number(value))
      : '—';
  }

  function moneyLabel(value) {
    if (!hasValue(value)) return '—';
    return Number.isFinite(Number(value))
      ? new Intl.NumberFormat('en-US', {style: 'currency', currency: 'USD'}).format(Number(value))
      : '—';
  }

  function valueLabel(value) {
    if (!hasValue(value)) return '—';
    if (typeof value === 'boolean') return value ? 'Yes' : 'No';
    if (typeof value === 'number') return numberLabel(value, 6);
    if (Array.isArray(value)) return value.map(valueLabel).join(', ');
    if (typeof value === 'object') return JSON.stringify(value);
    return String(value);
  }

  function safeJson(value) {
    try { return JSON.stringify(value, null, 2); } catch (_) { return 'Recorded output could not be displayed.'; }
  }

  function selectedFrame() {
    const frames = asArray(model.data && model.data.frames);
    return model.selectedIndex >= 0 && model.selectedIndex < frames.length ? frames[model.selectedIndex] : null;
  }

  function selectedResearch() {
    const strategies = asArray(model.research && model.research.strategies);
    const select = byId('desk-research-strategy');
    const index = select ? Number(select.value) : -1;
    return Number.isInteger(index) && index >= 0 && index < strategies.length ? strategies[index] : null;
  }

  function isCurrentFrame(frame) {
    if (!frame || !model.data || model.data.mode !== 'live') return false;
    return frame.current === true;
  }

  function reasonsOf(value) {
    if (!value) return [];
    return asArray(value.reasons || value.reason_codes).map(String);
  }

  function observation(name) {
    const frame = selectedFrame();
    if (!frame) return null;
    const observations = frame.observations || {};
    if (name === 'orderflow') return observations.order_flow || observations.orderflow || null;
    return observations[name] || null;
  }

  function setText(id, value) {
    const element = byId(id);
    if (element) element.textContent = hasValue(value) ? String(value) : '—';
  }

  function currentModeLabel() {
    if (!model.data) return 'UNAVAILABLE';
    return model.data.mode === 'archive' ? 'ARCHIVED REPLAY' : 'LIVE OBSERVER';
  }

  function sourceLabel(frame) {
    if (!frame) return 'NO RECORDED FRAME';
    const provider = frame.provider || 'provider unavailable';
    const source = frame.source || (model.data && model.data.mode) || 'recorded';
    return `${String(source).toUpperCase()} · ${String(provider).toUpperCase()}`;
  }

  function renderRunOptions() {
    const select = byId('desk-run');
    if (!select || !model.data) return;
    const previous = model.selectedRun;
    select.replaceChildren();
    const current = document.createElement('option');
    current.value = '';
    current.textContent = 'Current run';
    select.append(current);
    asArray(model.data.runs).forEach(run => {
      if (!run || !hasValue(run.id)) return;
      const option = document.createElement('option');
      option.value = String(run.id);
      const size = Number.isFinite(Number(run.bytes)) ? ` · ${numberLabel(run.bytes, 0)} bytes` : '';
      option.textContent = `${run.active ? 'Active' : 'Archive'} · ${run.id}${size}`;
      select.append(option);
    });
    select.value = previous;
    if (select.value !== previous) {
      const matchingRun = asArray(model.data.runs).find(run => String(run.id) === String(model.data.run_id));
      select.value = matchingRun && !matchingRun.active ? String(matchingRun.id) : '';
      model.selectedRun = select.value;
    }
  }

  function renderSummary() {
    const data = model.data;
    const frame = selectedFrame();
    const decision = frame && frame.decision;
    const runtime = data && data.runtime;
    setText('desk-mode', currentModeLabel());
    byId('desk-mode').dataset.status = data ? (data.mode === 'archive' ? 'stale' : 'ready') : 'failed';
    setText('desk-provenance', sourceLabel(frame));
    const integrity = data && data.integrity;
    setText('desk-integrity', integrity ? `INTEGRITY ${statusLabel(integrity)}` : 'INTEGRITY UNKNOWN');
    byId('desk-integrity').dataset.status = integrity ? statusOf(integrity) : 'unavailable';
    setText('desk-selected-time', frame ? timeLabel(frame.event_time || frame.occurred_at || frame.evaluated_at) : '—');
    setText('desk-frame-id', frame ? `Frame ${frame.frame_id || 'identifier unavailable'} · ${isCurrentFrame(frame) ? 'current' : 'historical/as-of'}` : 'No frame selected');
    setText('desk-price', frame ? numberLabel(frame.price) : '—');
    setText('desk-contract', frame ? `${frame.contract_id || 'Contract unavailable'} · ${frame.provider || 'provider unavailable'}` : 'Contract unavailable');
    setText('desk-decision-status', decision ? (isCurrentFrame(frame) ? statusLabel(frame.recorded_status || 'current') : 'RECORDED') : '—');
    const decisionReasons = reasonsOf(decision);
    const recordedState = frame && !isCurrentFrame(frame) && frame.recorded_status ? `Status at recording: ${frame.recorded_status}` : null;
    setText('desk-decision-reason', decision ? [recordedState, decisionReasons.join(' · ') || (decision.selected_candidate_id ? `Selected ${decision.selected_candidate_id}` : 'No shadow candidate selected')].filter(Boolean).join(' · ') : 'No decision record');
    const recordCount = data ? asArray(data.records).length : null;
    setText('desk-record-count', recordCount === null ? '—' : numberLabel(recordCount, 0));
    const runtimeStatus = data && data.mode === 'archive' ? 'ARCHIVED RECORD' : runtime ? statusLabel(runtime) : (data && data.error ? 'FAILED' : 'Endpoint unavailable');
    const truncated = data && data.truncated ? ' · response truncated' : '';
    setText('desk-runtime-status', `${runtimeStatus}${truncated}`);

    const paperCard = byId('desk-paper-card');
    if (!isCurrentFrame(frame)) {
      paperCard.classList.add('is-historical');
      setText('desk-paper-net', 'Hidden');
      setText('desk-paper-note', 'Historical selection · current paper state is not overlaid');
    } else {
      paperCard.classList.remove('is-historical');
      setText('desk-paper-net', model.app && hasValue(model.app.day_net) && Number.isFinite(Number(model.app.day_net)) ? moneyLabel(model.app.day_net) : '—');
      setText('desk-paper-note', model.app ? `${hasValue(model.app.unrealized) ? `${moneyLabel(model.app.unrealized)} open · ` : ''}${model.app.source || 'local'} paper snapshot · separate from shadow decision` : 'Current paper snapshot unavailable');
    }
    const paperRiskCard = byId('desk-paper-risk-card');
    if (!isCurrentFrame(frame)) {
      paperRiskCard.classList.add('is-historical');
      setText('desk-paper-risk', 'Hidden');
      setText('desk-paper-risk-note', 'Historical selection · current guard state is not overlaid');
    } else {
      paperRiskCard.classList.remove('is-historical');
      const guard = !model.app ? '—' : model.app.halt ? 'Halted' : model.app.data_paused ? 'Data paused' : model.app.day_locked ? 'Day locked' : model.app.armed ? 'Monitoring' : 'Paused';
      setText('desk-paper-risk', guard);
      const maxTrades = model.app && model.app.config && model.app.config.max_trades_per_day;
      setText('desk-paper-risk-note', model.app && hasValue(model.app.trades_today) ? `${model.app.trades_today}${hasValue(maxTrades) ? ` / ${maxTrades}` : ''} trades · legacy paper boundary` : 'Separate from shadow arbitration');
    }
  }

  function nodeState(name) {
    const frame = selectedFrame();
    if (name === 'data') return frame ? (isCurrentFrame(frame) ? (frame.recorded_status || 'ready') : 'recorded') : 'unavailable';
    if (name === 'technical' || name === 'regime' || name === 'orderflow') return statusOf(observation(name));
    if (name === 'strategy') return statusOf(frame && frame.strategy);
    if (name === 'decision') return frame && frame.decision ? (isCurrentFrame(frame) ? statusOf(frame.recorded_status || 'recorded') : 'recorded') : 'unavailable';
    if (name === 'supervisor') return frame ? (isCurrentFrame(frame) ? statusOf((model.data && model.data.runtime) || frame.recorded_status, 'ready') : 'recorded') : statusOf(model.data && model.data.runtime);
    if (name === 'research') return statusOf(selectedResearch() || model.research);
    if (name === 'news') return 'planned';
    if (name === 'risk' || name === 'execution') return 'separate';
    return 'unavailable';
  }

  function renderNodes() {
    document.querySelectorAll('[data-desk-node]').forEach(button => {
      const name = button.dataset.deskNode;
      const state = nodeState(name);
      button.classList.toggle('selected', name === model.selectedNode);
      button.dataset.status = state;
      const label = button.querySelector('em');
      if (label && name !== 'news' && name !== 'risk' && name !== 'execution') label.textContent = state.replaceAll('_', ' ').toUpperCase();
    });
    renderActiveLink();
  }

  function renderActiveLink() {
    const group = byId('desk-active-link');
    if (!group) return;
    group.replaceChildren();
    const paths = {
      data: 'M115 305 L290 105 M115 305 L290 235 M115 305 L290 375 M115 305 L290 505',
      technical: 'M115 305 L290 105 L500 305', regime: 'M115 305 L290 235 L500 305',
      orderflow: 'M115 305 L290 375 L500 305', strategy: 'M115 305 L290 505 L500 305',
      supervisor: 'M290 105 L500 305 M290 235 L500 305 M290 375 L500 305 M290 505 L500 305',
      decision: 'M500 305 L710 305', risk: 'M500 305 L710 125', execution: 'M500 305 L710 485',
      research: 'M500 305 L710 125 L890 105', news: 'M500 305 L710 485 L890 505',
    };
    if (!paths[model.selectedNode]) return;
    const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    path.setAttribute('d', paths[model.selectedNode]);
    group.append(path);
  }

  function inspectorPayload() {
    const frame = selectedFrame();
    const name = model.selectedNode;
    if (name === 'data') return frame;
    if (name === 'technical' || name === 'regime' || name === 'orderflow') return observation(name);
    if (name === 'strategy') return frame && frame.strategy;
    if (name === 'decision') return frame && frame.decision;
    if (name === 'supervisor') return frame ? {
      status: nodeState(name), controls_trading: false, frame_id: frame.frame_id,
      task_id: frame.task_id, generation: frame.generation,
      runtime: isCurrentFrame(frame) ? model.data && model.data.runtime : undefined,
      archive_note: isCurrentFrame(frame) ? undefined : 'Current live runtime omitted from historical/as-of inspector',
      recorded_decision_id: frame.decision_id || (frame.decision && frame.decision.decision_id),
    } : model.data && model.data.runtime;
    if (name === 'risk') return isCurrentFrame(frame) && model.app ? {
      boundary: 'legacy_local_paper', shadow_decision_executed: false, day_locked: model.app.day_locked,
      data_paused: model.app.data_paused, entry_permission: model.app.armed,
      base_trade_risk: model.app.config && model.app.config.base_trade_risk,
      max_trade_risk: model.app.config && model.app.config.max_trade_risk,
      bot_daily_loss: model.app.config && model.app.config.bot_daily_loss,
    } : {status: 'not_shown_for_historical_frame', boundary: 'legacy_local_paper', shadow_decision_executed: false};
    if (name === 'execution') return isCurrentFrame(frame) && model.app ? {
      boundary: 'legacy_local_paper', shadow_decision_executed: false,
      execution: model.app.execution, pending: model.app.pending, position: model.app.position,
    } : {status: 'not_shown_for_historical_frame', boundary: 'legacy_local_paper', shadow_decision_executed: false};
    if (name === 'research') return selectedResearch() || model.research;
    if (name === 'news') return {
      status: 'planned_phase_3', authority: 'research_and_explanatory_context_only',
      active_news_feed: false, note: 'No news or AI context agent is running in Phase 2.',
    };
    return null;
  }

  function appendFact(list, label, value) {
    if (!hasValue(value)) return;
    const term = document.createElement('dt');
    const detail = document.createElement('dd');
    term.textContent = label;
    detail.textContent = valueLabel(value);
    list.append(term, detail);
  }

  function featureRows(payload) {
    if (!payload) return [];
    if (Array.isArray(payload.features)) return payload.features;
    if (model.selectedNode === 'decision') {
      return asArray(payload.candidates).map(item => ({
        name: item.candidate && item.candidate.candidate_id || item.candidate_id || 'candidate',
        status: item.disposition || item.status || 'recorded', value: item.candidate && item.candidate.signal && item.candidate.signal.side,
        units: 'record', reasons: item.reasons || item.reason_codes || [], basis: item.candidate && item.candidate.score_basis,
      }));
    }
    if (model.selectedNode === 'strategy') {
      const candidates = payload.candidate ? [payload.candidate] : asArray(payload.candidates);
      return candidates.map(item => ({
        name: item.candidate_id || item.strategy || 'candidate', status: item.status || 'recorded',
        value: item.signal && (item.signal.side || item.signal.strategy), units: 'record', reasons: item.reasons || [], basis: item.score_basis,
      }));
    }
    return [];
  }

  function renderInspector() {
    const payload = inspectorPayload();
    const frame = selectedFrame();
    setText('desk-inspector-title', nodeNames[model.selectedNode]);
    setStatus(byId('desk-node-status'), nodeState(model.selectedNode));
    const summaries = {
      data: 'Frozen frame identity, timing, contract, provider, and recorded chart inputs.',
      technical: 'Shared deterministic technical observations captured for this frame.',
      regime: 'Recorded regime interface output. Missing classification remains unavailable.',
      orderflow: 'Recorded order-flow observation only. Missing depth is never inferred as zero.',
      strategy: 'M3 strategy evaluation against the selected frozen frame.',
      decision: 'M4 shadow arbitration. It cannot approve risk or authorize execution.',
      supervisor: 'Coordinates this observational record and its provenance. It has no trading authority.',
      risk: 'The legacy local paper risk boundary is separate from the shadow decision record.',
      execution: 'The legacy local paper execution state is separate; no shadow decision is shown as executed.',
      research: 'Phase 2 analysis derived from the bounded local trade ledger. It cannot promote a strategy or place an order.',
      news: 'The News and Market Context AI agent is planned for Phase 3 and is not running here.',
    };
    setText('desk-inspector-summary', summaries[model.selectedNode]);
    const facts = byId('desk-inspector-facts');
    facts.replaceChildren();
    appendFact(facts, 'Frame', frame && frame.frame_id);
    appendFact(facts, 'Task', frame && frame.task_id);
    appendFact(facts, 'Generation', frame && frame.generation);
    appendFact(facts, 'Observation', payload && payload.observation_id);
    appendFact(facts, 'Decision', (payload && payload.decision_id) || (frame && frame.decision_id));
    appendFact(facts, 'Evaluated', (payload && payload.evaluated_at) ? timeLabel(payload.evaluated_at) : null);
    appendFact(facts, 'Expires', (payload && payload.expires_at) ? timeLabel(payload.expires_at) : null);
    const reasons = reasonsOf(payload);
    appendFact(facts, 'Reasons', reasons.length ? reasons.join(' · ') : null);
    if (!facts.children.length) appendFact(facts, 'Evidence', 'Unavailable for the selected frame');

    const container = byId('desk-features');
    container.replaceChildren();
    const features = featureRows(payload);
    if (!features.length) {
      const empty = document.createElement('p');
      empty.className = 'muted small';
      empty.textContent = payload ? 'No feature list was recorded for this component.' : 'No recorded inputs.';
      container.append(empty);
    } else {
      features.forEach(feature => {
        const row = document.createElement('div');
        row.className = 'desk-feature';
        const title = document.createElement('strong');
        const value = document.createElement('span');
        const detail = document.createElement('small');
        title.textContent = `${feature.name || 'feature'} · ${statusLabel(feature)}`;
        value.textContent = feature.value === null || feature.value === undefined
          ? '—'
          : `${valueLabel(feature.value)}${feature.units ? ` ${feature.units}` : ''}`;
        const featureReasons = reasonsOf(feature);
        detail.textContent = [feature.basis, featureReasons.join(' · ')].filter(Boolean).join(' · ') || 'No additional basis recorded.';
        row.append(title, value, detail);
        container.append(row);
      });
    }
    setText('desk-output', payload ? safeJson(payload) : 'No recorded output.');
  }

  function barParts(bar) {
    const numeric = value => hasValue(value) && Number.isFinite(Number(value)) ? Number(value) : Number.NaN;
    if (Array.isArray(bar)) return {timestamp: bar[0], open: numeric(bar[1]), high: numeric(bar[2]), low: numeric(bar[3]), close: numeric(bar[4]), volume: bar[5]};
    return bar ? {timestamp: bar.timestamp, open: numeric(bar.open), high: numeric(bar.high), low: numeric(bar.low), close: numeric(bar.close), volume: bar.volume} : null;
  }

  function chartBars() {
    const frame = selectedFrame();
    const recorded = asArray(frame && frame.bars).map(barParts).filter(Boolean);
    if (recorded.length) return {bars: recorded, basis: 'Selected recorded frame', fallback: false};
    if (isCurrentFrame(frame) && model.app) {
      const current = asArray((model.app.chart && model.app.chart.bars) || (model.app.market && model.app.market.bars)).map(barParts).filter(Boolean);
      if (current.length) return {bars: current, basis: 'Current workspace fallback · no historical overlay', fallback: true};
    }
    return {bars: [], basis: 'No recorded bars', fallback: false};
  }

  function canvasSize(canvas) {
    const rect = canvas.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    canvas.width = Math.max(1, Math.round(rect.width * dpr));
    canvas.height = Math.max(1, Math.round(rect.height * dpr));
    const context = canvas.getContext('2d');
    context.setTransform(dpr, 0, 0, dpr, 0, 0);
    return {context, width: rect.width, height: rect.height};
  }

  function drawDeskChart() {
    const canvas = byId('desk-chart');
    if (!canvas || !masterVisible()) return;
    const {context: ctx, width, height} = canvasSize(canvas);
    ctx.clearRect(0, 0, width, height);
    const source = chartBars();
    setText('desk-chart-basis', source.basis);
    const empty = byId('desk-chart-empty');
    empty.hidden = source.bars.length > 0;
    if (!source.bars.length) return;
    const bars = source.bars.filter(bar => [bar.open, bar.high, bar.low, bar.close].every(Number.isFinite));
    if (!bars.length) {
      empty.hidden = false;
      empty.textContent = 'Recorded bars are not valid OHLC values.';
      return;
    }
    const frame = selectedFrame();
    const prices = bars.flatMap(bar => [bar.low, bar.high]);
    let min = Math.min(...prices), max = Math.max(...prices);
    const padding = Math.max(.5, (max - min) * .09);
    min -= padding; max += padding;
    const left = 10, right = width - 70, top = 15, bottom = height - 29;
    const y = price => top + (max - price) / Math.max(.000001, max - min) * (bottom - top);
    const step = Math.max(1, (right - left) / bars.length);
    ctx.font = '10px Segoe UI';
    for (let index = 0; index < 5; index += 1) {
      const price = min + (max - min) * index / 4;
      const yy = y(price);
      ctx.strokeStyle = '#202c38'; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(left, yy); ctx.lineTo(right, yy); ctx.stroke();
      ctx.fillStyle = '#718397'; ctx.fillText(numberLabel(price), right + 8, yy + 3);
    }
    bars.forEach((bar, index) => {
      const x = left + (index + .5) * step;
      const up = bar.close >= bar.open;
      ctx.strokeStyle = up ? '#63d5cc' : '#e3788a';
      ctx.fillStyle = up ? '#63d5cc' : '#e3788a';
      ctx.beginPath(); ctx.moveTo(x, y(bar.high)); ctx.lineTo(x, y(bar.low)); ctx.stroke();
      const bodyWidth = Math.max(2, Math.min(9, step * .55));
      ctx.fillRect(x - bodyWidth / 2, Math.min(y(bar.open), y(bar.close)), bodyWidth, Math.max(1, Math.abs(y(bar.close) - y(bar.open))));
    });
    const anchor = frame && frame.chart_bar_anchor;
    const decision = frame && frame.decision;
    if (!source.fallback && hasValue(anchor) && decision) {
      let anchorIndex = bars.findIndex(bar => String(bar.timestamp) === String(anchor));
      if (anchorIndex < 0 && Number.isInteger(Number(anchor)) && Number(anchor) >= 0 && Number(anchor) < bars.length) anchorIndex = Number(anchor);
      if (anchorIndex >= 0) {
        const x = left + (anchorIndex + .5) * step;
        ctx.save(); ctx.setLineDash([4, 4]); ctx.strokeStyle = '#eabc75';
        ctx.beginPath(); ctx.moveTo(x, top); ctx.lineTo(x, bottom); ctx.stroke(); ctx.restore();
        ctx.fillStyle = '#eabc75'; ctx.fillText('SHADOW DECISION', Math.min(right - 105, x + 6), top + 12);
      }
    }
    ctx.fillStyle = '#718397';
    [0, Math.floor(bars.length / 2), bars.length - 1].forEach(index => {
      const label = timeLabel(bars[index].timestamp, false).replace(' ET', '');
      const x = Math.min(right - 38, Math.max(left, left + index * step));
      ctx.fillText(label, x, height - 8);
    });
    setText('desk-chart-time', frame ? `${timeLabel(frame.event_time || frame.occurred_at)} · ${frame.frame_id || 'frame ID unavailable'}` : '—');
  }

  function selectFrame(index, followLatest = false) {
    const frames = asArray(model.data && model.data.frames);
    if (!frames.length) model.selectedIndex = -1;
    else model.selectedIndex = Math.max(0, Math.min(frames.length - 1, Number(index)));
    model.followLatest = Boolean(followLatest && model.selectedIndex === frames.length - 1);
    renderAll();
  }

  function renderFrameControls() {
    const frames = asArray(model.data && model.data.frames);
    const range = byId('desk-frame-range');
    range.max = String(Math.max(0, frames.length - 1));
    range.value = String(Math.max(0, model.selectedIndex));
    range.disabled = !frames.length;
    setText('desk-frame-position', frames.length ? `Frame ${model.selectedIndex + 1} of ${frames.length}` : 'No frames');
    ['desk-first', 'desk-prev', 'desk-next', 'desk-last', 'desk-play'].forEach(id => { byId(id).disabled = !frames.length; });
    setText('desk-play', model.playTimer ? 'Pause playback' : 'Play recorded frames');
  }

  function renderTimeline() {
    const timeline = byId('desk-timeline');
    timeline.replaceChildren();
    const records = asArray(model.data && model.data.records).slice().sort((a, b) => Number(b.sequence || 0) - Number(a.sequence || 0));
    setText('desk-timeline-count', records.length ? `${records.length} recorded${model.data && model.data.truncated ? ' · truncated' : ''}` : 'No records');
    if (!records.length) {
      const empty = document.createElement('p'); empty.className = 'muted small';
      empty.textContent = model.data && model.data.error ? String(model.data.error) : 'No durable activity records are available for this run.';
      timeline.append(empty); return;
    }
    const frame = selectedFrame();
    records.slice(0, 120).forEach(record => {
      const button = document.createElement('button');
      button.type = 'button'; button.className = 'desk-event-button';
      if (frame && record.frame_id === frame.frame_id) button.classList.add('selected');
      const time = document.createElement('time');
      time.textContent = timeLabel(record.occurred_at, false);
      const content = document.createElement('span');
      const title = document.createElement('strong');
      const detail = document.createElement('small');
      title.textContent = `${record.kind || 'record'} · ${statusLabel(record)}`;
      detail.textContent = [record.task_id ? `Task ${record.task_id}` : null, record.frame_id ? `Frame ${record.frame_id}` : null, reasonsOf(record).join(' · ')].filter(Boolean).join(' · ') || 'No additional attribution recorded.';
      content.append(title, detail); button.append(time, content);
      if (record.frame_id) button.addEventListener('click', () => {
        const index = asArray(model.data.frames).findIndex(candidate => candidate.frame_id === record.frame_id);
        if (index >= 0) selectFrame(index, false);
      }); else button.disabled = true;
      timeline.append(button);
    });
  }

  function percentValue(value) {
    if (!hasValue(value)) return null;
    const numeric = Number(value);
    return Number.isFinite(numeric) ? Math.max(0, Math.min(100, numeric)) : null;
  }

  function renderSentiment() {
    const frame = selectedFrame();
    const sentiment = frame && frame.sentiment;
    setStatus(byId('desk-sentiment-status'), sentiment);
    setText('desk-sentiment-label', sentiment ? (sentiment.label || 'Recorded assessment') : 'No recorded assessment.');
    const ready = statusOf(sentiment) === 'ready';
    const bullish = ready ? percentValue(sentiment.bullish_pct) : null;
    const bearish = ready ? percentValue(sentiment.bearish_pct) : null;
    const neutral = ready ? percentValue(sentiment.neutral_pct) : null;
    const show = bullish !== null && bearish !== null && neutral !== null;
    byId('desk-sentiment-bars').hidden = !show;
    if (show) {
      setText('desk-bullish', `${numberLabel(bullish, 1)}%`); byId('desk-bullish-bar').style.width = `${bullish}%`;
      setText('desk-bearish', `${numberLabel(bearish, 1)}%`); byId('desk-bearish-bar').style.width = `${bearish}%`;
      setText('desk-neutral', `${numberLabel(neutral, 1)}%`); byId('desk-neutral-bar').style.width = `${neutral}%`;
    }
    const components = byId('desk-sentiment-components'); components.replaceChildren();
    asArray(sentiment && sentiment.components).forEach(component => {
      const row = document.createElement('div'); row.className = 'desk-context-item';
      const name = document.createElement('span'); const direction = document.createElement('strong');
      name.textContent = component.name || 'component';
      const comparison = hasValue(component.left) && hasValue(component.right) ? `${valueLabel(component.left)} vs ${valueLabel(component.right)}` : null;
      direction.textContent = [component.direction, component.status, comparison, hasValue(component.value) ? valueLabel(component.value) : null].filter(Boolean).join(' · ');
      row.append(name, direction); components.append(row);
    });
    const note = sentiment
      ? [sentiment.method ? `Method: ${sentiment.method}` : null, sentiment.horizon ? `Horizon: ${sentiment.horizon}` : null,
         hasValue(sentiment.coverage_pct) ? `Coverage: ${numberLabel(sentiment.coverage_pct, 1)}%` : null,
         sentiment.historical || sentiment.as_of ? `Recorded as-of: ${timeLabel(sentiment.as_of || frame.event_time)}` : null,
         reasonsOf(sentiment).join(' · ')].filter(Boolean).join(' · ')
      : 'Percentages appear only for a ready recorded assessment.';
    setText('desk-sentiment-note', note);
  }

  function renderResearchOptions() {
    const select = byId('desk-research-strategy');
    const previous = select.value;
    const strategies = asArray(model.research && model.research.strategies);
    select.replaceChildren();
    if (!strategies.length) {
      const option = document.createElement('option'); option.value = ''; option.textContent = 'No results available'; select.append(option);
      return;
    }
    strategies.forEach((strategy, index) => {
      const option = document.createElement('option'); option.value = String(index);
      option.textContent = [strategy.strategy, strategy.session, strategy.contract_id, strategy.model_version, strategy.evaluation_mode].filter(Boolean).join(' · ') || `Result ${index + 1}`;
      select.append(option);
    });
    select.value = previous && Number(previous) < strategies.length ? previous : '0';
  }

  function addMetric(container, label, value) {
    const card = document.createElement('div'); card.className = 'desk-metric';
    const title = document.createElement('span'); const output = document.createElement('strong');
    title.textContent = label; output.textContent = hasValue(value) ? String(value) : '—';
    card.append(title, output); container.append(card);
  }

  function renderResearch() {
    const result = selectedResearch();
    setStatus(byId('desk-research-status'), result || model.research);
    const metrics = byId('desk-research-metrics'); metrics.replaceChildren();
    if (!result) {
      setText('desk-research-sample', model.research && model.research.source ? `Source: ${model.research.source}` : 'Sample unavailable');
      addMetric(metrics, 'Net', '—'); addMetric(metrics, 'Expectancy', '—'); addMetric(metrics, 'Profit factor', '—');
      addMetric(metrics, 'Win rate', '—'); addMetric(metrics, 'Max drawdown', '—'); addMetric(metrics, '+2 ticks / side net', '—');
      renderMonteCarloSummary(null);
      drawMonteCarlo(null);
      setText('desk-research-method', 'This panel analyzes the current local trade ledger and is not tied to the selected archive frame. Walk-forward, out-of-sample validation, and alpha proof remain pending unless explicitly recorded.');
      renderLimitations(); return;
    }
    const sample = [hasValue(result.eligible_trades) ? `${result.eligible_trades} eligible trades` : null,
      hasValue(result.excluded_trades) ? `${result.excluded_trades} excluded` : null,
      hasValue(result.sessions) ? `${result.sessions} sessions` : null,
      result.contract_id ? `Contract ${result.contract_id}` : null,
      result.model_version ? `Model ${result.model_version}` : null,
      result.evaluation_mode ? `Mode ${result.evaluation_mode}` : null,
      result.simulation_basis ? `Basis ${result.simulation_basis}` : null].filter(Boolean).join(' · ');
    setText('desk-research-sample', sample || 'Sample details unavailable');
    const values = result.metrics || {};
    addMetric(metrics, 'Net', moneyLabel(values.net));
    addMetric(metrics, 'Expectancy', moneyLabel(values.expectancy));
    addMetric(metrics, 'Profit factor', numberLabel(values.profit_factor));
    const winRate = hasValue(values.win_rate) ? Number(values.win_rate) : Number.NaN;
    addMetric(metrics, 'Win rate', Number.isFinite(winRate) ? `${numberLabel(winRate <= 1 ? winRate * 100 : winRate, 1)}%` : '—');
    addMetric(metrics, 'Max drawdown', moneyLabel(values.max_drawdown));
    addMetric(metrics, '+2 ticks / side net', moneyLabel(values.extra_2_ticks_each_side_net));
    addMetric(metrics, 'Average R', numberLabel(values.average_r, 4));
    addMetric(metrics, 'R sample', numberLabel(values.r_sample, 0));
    const monte = result.monte_carlo;
    renderMonteCarloSummary(monte);
    drawMonteCarlo(monte);
    const method = monte ? [monte.method, hasValue(monte.seed) ? `seed ${monte.seed}` : null,
      hasValue(monte.simulations) ? `${monte.simulations} resamples` : null,
      hasValue(monte.block_sessions) ? `${monte.block_sessions}-session blocks` : null,
      hasValue(monte.horizon_sessions) ? `${monte.horizon_sessions}-session horizon` : null,
      asArray(monte.paths).length ? `${monte.paths.length} displayed paths` : null].filter(Boolean).join(' · ') : (result.reason || 'Monte Carlo evidence unavailable.');
    setText('desk-research-method', `Current local ledger analysis; not tied to the selected archive/as-of frame. ${method || 'Method unavailable'}. Bands are pointwise percentiles across resampled realized-ledger paths, not forecast probabilities. Maximum drawdown is realized-trade drawdown in USD. Walk-forward, untouched out-of-sample validation, and alpha proof remain pending.`);
    renderLimitations();
  }

  function renderLimitations() {
    const container = byId('desk-research-limitations'); container.replaceChildren();
    const limitations = asArray(model.research && model.research.limitations);
    limitations.forEach(item => {
      const paragraph = document.createElement('p'); paragraph.textContent = `• ${item}`; container.append(paragraph);
    });
  }

  function intervalLabel(value) {
    if (!value || !hasValue(value.p05) || !hasValue(value.p50) || !hasValue(value.p95)) return 'Unavailable';
    return `p05 ${moneyLabel(value.p05)} · p50 ${moneyLabel(value.p50)} · p95 ${moneyLabel(value.p95)}`;
  }

  function renderMonteCarloSummary(monte) {
    const container = byId('desk-mc-summary');
    container.replaceChildren();
    [['Terminal net · USD', monte && monte.terminal_net], ['Maximum drawdown · realized trades · USD', monte && monte.max_drawdown]].forEach(([label, value]) => {
      const row = document.createElement('div');
      const title = document.createElement('span'); const output = document.createElement('strong');
      title.textContent = label; output.textContent = intervalLabel(value); row.append(title, output); container.append(row);
    });
  }

  function bandArrays(monte) {
    if (!monte) return null;
    const bands = monte.bands || monte.percentile_bands;
    if (!bands) return null;
    const p05 = Array.isArray(bands) ? bands.map(point => point && point.p05) : asArray(bands.p05 || bands.lower);
    const p50 = Array.isArray(bands) ? bands.map(point => point && point.p50) : asArray(bands.p50 || bands.median);
    const p95 = Array.isArray(bands) ? bands.map(point => point && point.p95) : asArray(bands.p95 || bands.upper);
    return p05.length && p50.length && p95.length ? {p05, p50, p95} : null;
  }

  function drawMonteCarlo(monte) {
    const canvas = byId('desk-mc-chart');
    if (!canvas || !masterVisible()) return;
    const {context: ctx, width, height} = canvasSize(canvas);
    ctx.clearRect(0, 0, width, height);
    const paths = asArray(monte && monte.paths).filter(path => Array.isArray(path) && path.length && path.every(value => Number.isFinite(Number(value))));
    const bands = bandArrays(monte);
    const empty = byId('desk-mc-empty');
    const available = paths.length || bands;
    empty.hidden = Boolean(available);
    if (!available) {
      empty.textContent = monte && monte.reason ? String(monte.reason) : 'Monte Carlo evidence unavailable.';
      return;
    }
    const sequences = paths.concat(bands ? [bands.p05, bands.p50, bands.p95] : []);
    const numbers = sequences.flat().filter(hasValue).map(Number).filter(Number.isFinite).concat([0]);
    const min = Math.min(...numbers), max = Math.max(...numbers);
    const pad = Math.max(1, (max - min) * .08);
    const low = min - pad, high = max + pad;
    const left = 48, right = width - 12, top = 13, bottom = height - 25;
    const maxLength = Math.max(...sequences.map(sequence => sequence.length));
    const x = index => left + index / Math.max(1, maxLength - 1) * (right - left);
    const y = value => top + (high - Number(value)) / Math.max(.000001, high - low) * (bottom - top);
    ctx.font = '10px Segoe UI';
    [low, 0, high].forEach(value => {
      const yy = y(value); ctx.strokeStyle = value === 0 ? '#3d4b58' : '#202b36';
      ctx.beginPath(); ctx.moveTo(left, yy); ctx.lineTo(right, yy); ctx.stroke();
      ctx.fillStyle = '#708296'; ctx.fillText(moneyLabel(value), 2, yy + 3);
    });
    if (bands) {
      ctx.beginPath();
      bands.p95.forEach((value, index) => index ? ctx.lineTo(x(index), y(value)) : ctx.moveTo(x(index), y(value)));
      for (let index = bands.p05.length - 1; index >= 0; index -= 1) ctx.lineTo(x(index), y(bands.p05[index]));
      ctx.closePath(); ctx.fillStyle = 'rgba(109,231,224,.10)'; ctx.fill();
      ctx.beginPath(); bands.p50.forEach((value, index) => index ? ctx.lineTo(x(index), y(value)) : ctx.moveTo(x(index), y(value)));
      ctx.strokeStyle = '#6de7e0'; ctx.lineWidth = 2; ctx.stroke();
    }
    paths.forEach(path => {
      ctx.beginPath(); path.forEach((value, index) => index ? ctx.lineTo(x(index), y(value)) : ctx.moveTo(x(index), y(value)));
      ctx.strokeStyle = 'rgba(116,141,245,.24)'; ctx.lineWidth = 1; ctx.stroke();
    });
    ctx.fillStyle = '#708296'; ctx.fillText('Session path', right - 62, height - 7);
  }

  function renderAll() {
    renderSummary(); renderFrameControls(); renderNodes(); renderInspector();
    renderTimeline(); renderSentiment(); renderResearch(); drawDeskChart();
  }

  function pulseNewRecords(records) {
    const sequences = asArray(records).map(record => Number(record.sequence)).filter(Number.isFinite);
    if (!sequences.length) return;
    const latest = Math.max(...sequences);
    if (model.lastSequence === null) { model.lastSequence = latest; return; }
    if (latest <= model.lastSequence) return;
    const mappings = [
      ['order_flow', 'orderflow'], ['orderflow', 'orderflow'], ['technical', 'technical'], ['regime', 'regime'],
      ['strategy', 'strategy'], ['decision', 'decision'], ['research', 'research'], ['frame', 'data'],
      ['capture', 'data'], ['task', 'supervisor'], ['runtime', 'supervisor'],
    ];
    asArray(records).filter(record => Number(record.sequence) > model.lastSequence && record.task_id).forEach(record => {
      const kind = String(record.kind || '').toLowerCase();
      const match = mappings.find(([needle]) => kind.includes(needle));
      if (!match) return;
      const button = document.querySelector(`[data-desk-node="${match[1]}"]`);
      if (!button) return;
      button.classList.remove('event-pulse');
      void button.offsetWidth;
      button.classList.add('event-pulse');
      window.setTimeout(() => button.classList.remove('event-pulse'), 950);
    });
    model.lastSequence = latest;
  }

  function acceptDeskData(data, requestedRun) {
    const previousFrame = selectedFrame();
    const previousFrameId = previousFrame && previousFrame.frame_id;
    model.data = data;
    renderRunOptions();
    const frames = asArray(data.frames);
    let index = previousFrameId ? frames.findIndex(frame => frame.frame_id === previousFrameId) : -1;
    if (model.followLatest || index < 0) index = frames.length - 1;
    model.selectedIndex = index;
    if (requestedRun !== model.selectedRun && requestedRun !== '') return;
    pulseNewRecords(data.records);
    renderAll();
  }

  async function refreshResearch(force = false) {
    const now = Date.now();
    if (model.researchLoading || (!force && now - model.lastResearchFetch < 30000)) return;
    model.researchLoading = true;
    const version = ++model.researchVersion;
    try {
      const response = await fetch('/api/desk-research', {cache: 'no-store'});
      if (!response.ok) throw new Error(`Research endpoint unavailable (${response.status})`);
      const data = await response.json();
      if (version !== model.researchVersion) return;
      model.research = data;
      model.lastResearchFetch = now;
      renderResearchOptions(); renderResearch(); renderNodes(); renderInspector();
    } catch (error) {
      if (version !== model.researchVersion) return;
      model.research = {status: 'unavailable', source: 'local endpoint', strategies: [], limitations: [error.message]};
      model.lastResearchFetch = now;
      renderResearchOptions(); renderResearch(); renderNodes(); renderInspector();
    } finally { model.researchLoading = false; }
  }

  async function refreshDesk(force = false) {
    if ((!masterVisible() && !force) || model.loading) return;
    model.loading = true;
    const requestedRun = model.selectedRun;
    const version = ++model.requestVersion;
    try {
      const query = requestedRun ? `?run=${encodeURIComponent(requestedRun)}` : '';
      const response = await fetch(`/api/visual-desk${query}`, {cache: 'no-store'});
      if (!response.ok) throw new Error(`Visual desk endpoint unavailable (${response.status})`);
      const data = await response.json();
      if (version !== model.requestVersion || requestedRun !== model.selectedRun) return;
      if (Number(data.schema_version) !== 2) throw new Error('Unsupported visual desk response');
      acceptDeskData(data, requestedRun);
    } catch (error) {
      if (version !== model.requestVersion || requestedRun !== model.selectedRun) return;
      model.data = {schema_version: 2, mode: requestedRun ? 'archive' : 'live', runs: [], frames: [], records: [], status: 'unavailable', error: error.message};
      model.selectedIndex = -1;
      renderRunOptions(); renderAll();
    } finally { model.loading = false; }
    refreshResearch(force);
  }

  function stopPlayback() {
    if (model.playTimer) window.clearInterval(model.playTimer);
    model.playTimer = null;
    setText('desk-play', 'Play recorded frames');
  }

  function togglePlayback() {
    if (model.playTimer) { stopPlayback(); return; }
    const frames = asArray(model.data && model.data.frames);
    if (!frames.length) return;
    if (model.selectedIndex >= frames.length - 1) model.selectedIndex = -1;
    model.followLatest = false;
    model.playTimer = window.setInterval(() => {
      const currentFrames = asArray(model.data && model.data.frames);
      if (model.selectedIndex >= currentFrames.length - 1) { stopPlayback(); return; }
      model.selectedIndex += 1;
      renderAll();
    }, 900);
    setText('desk-play', 'Pause playback');
  }

  function bindEvents() {
    document.querySelectorAll('[data-desk-node]').forEach(button => button.addEventListener('click', () => {
      model.selectedNode = button.dataset.deskNode; renderNodes(); renderInspector();
    }));
    byId('desk-run').addEventListener('change', event => {
      stopPlayback(); model.selectedRun = event.target.value; model.followLatest = true;
      model.selectedIndex = -1; model.lastSequence = null; refreshDesk(true);
    });
    byId('desk-frame-range').addEventListener('input', event => { stopPlayback(); selectFrame(Number(event.target.value), false); });
    byId('desk-first').addEventListener('click', () => { stopPlayback(); selectFrame(0, false); });
    byId('desk-prev').addEventListener('click', () => { stopPlayback(); selectFrame(model.selectedIndex - 1, false); });
    byId('desk-next').addEventListener('click', () => { stopPlayback(); selectFrame(model.selectedIndex + 1, false); });
    byId('desk-last').addEventListener('click', () => { stopPlayback(); selectFrame(asArray(model.data && model.data.frames).length - 1, true); });
    byId('desk-play').addEventListener('click', togglePlayback);
    byId('desk-research-strategy').addEventListener('change', () => { renderResearch(); renderNodes(); renderInspector(); });
    window.addEventListener('pilot:state', event => {
      model.app = event.detail;
      if (masterVisible()) { renderSummary(); drawDeskChart(); if (model.selectedNode === 'risk' || model.selectedNode === 'execution') renderInspector(); }
    });
    window.addEventListener('resize', () => { if (masterVisible()) { drawDeskChart(); drawMonteCarlo(selectedResearch() && selectedResearch().monte_carlo); } });
    document.addEventListener('visibilitychange', () => { if (!document.hidden && masterVisible()) refreshDesk(true); });
  }

  window.activateMasterDesk = () => { renderAll(); refreshDesk(true); };
  bindEvents();
  renderAll();
  refreshDesk(true);
  window.setInterval(() => refreshDesk(false), 3000);
})();
