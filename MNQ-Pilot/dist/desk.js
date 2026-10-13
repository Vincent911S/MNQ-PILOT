'use strict';
(() => {
  const byId = id => document.getElementById(id);
  const model = {
    app: null,
    data: null,
    research: null,
    supervision: null,
    researchTeam: null,
    teamSelectedNode: null,
    selectedRun: '',
    selectedIndex: -1,
    selectedNode: 'supervisor',
    followLatest: true,
    loading: false,
    researchLoading: false,
    supervisionLoading: false,
    teamLoading: false,
    requestVersion: 0,
    researchVersion: 0,
    supervisionVersion: 0,
    teamVersion: 0,
    lastSequence: null,
    playTimer: null,
    lastResearchFetch: 0,
    lastSupervisionFetch: 0,
    lastTeamFetch: 0,
    supervisionFetchedAt: null,
    neuronField: null,
    fieldLabelTimer: null,
    playbackSession: 0,
    interactiveChart: null,
  };

  const nodeNames = {
    data: 'Market data', technical: 'Technical', regime: 'Regime', orderflow: 'Order flow',
    strategy: 'Strategy', decision: 'Decision', supervisor: 'Supervisor', risk: 'Risk',
    execution: 'Execution', research: 'Research', news: 'News + context',
  };
  const activityNodes = ['data', 'technical', 'regime', 'orderflow', 'strategy', 'decision'];
  const activityColors = {data: '#58d9ff', technical: '#61e7c8', regime: '#b993ff', orderflow: '#ffad62', strategy: '#f6dd61', decision: '#ff6f9f', other: '#687b91'};
  const recordNodeMappings = [
    ['order_flow', 'orderflow'], ['orderflow', 'orderflow'], ['technical', 'technical'], ['regime', 'regime'],
    ['strategy', 'strategy'], ['decision', 'decision'], ['research', 'research'], ['news', 'news'],
    ['frame', 'data'], ['capture', 'data'], ['task', 'supervisor'], ['runtime', 'supervisor'],
  ];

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

  function frameNodeStatus(frame, name) {
    if (!frame) return 'unavailable';
    if (name === 'data') return statusOf(frame.recorded_status || 'recorded');
    if (name === 'technical') return statusOf(frame.observations && frame.observations.technical);
    if (name === 'regime') return statusOf(frame.observations && frame.observations.regime);
    if (name === 'orderflow') return statusOf(frame.observations && (frame.observations.order_flow || frame.observations.orderflow));
    if (name === 'strategy') return statusOf(frame.strategy);
    if (name === 'decision') return frame.decision ? 'recorded' : 'unavailable';
    return 'unavailable';
  }

  function recordKind(record) {
    const kind = String(record && record.kind || '').toLowerCase();
    if (kind.includes('order_flow') || kind.includes('orderflow')) return 'orderflow';
    if (kind.includes('technical')) return 'technical';
    if (kind.includes('regime')) return 'regime';
    if (kind.includes('strategy')) return 'strategy';
    if (kind.includes('decision')) return 'decision';
    if (kind.includes('frame') || kind.includes('capture')) return 'data';
    return 'other';
  }

  function evidenceBuckets(records, maximum = 24) {
    const valid = asArray(records).filter(record => hasValue(record && record.sequence) && Number.isFinite(Number(record.sequence)))
      .slice().sort((a, b) => Number(a.sequence) - Number(b.sequence));
    if (!valid.length) return [];
    const size = Math.max(1, Math.ceil(valid.length / Math.max(1, maximum)));
    const buckets = [];
    for (let offset = 0; offset < valid.length; offset += size) {
      const group = valid.slice(offset, offset + size);
      const counts = {};
      group.forEach(record => { const kind = recordKind(record); counts[kind] = (counts[kind] || 0) + 1; });
      buckets.push({from: Number(group[0].sequence), to: Number(group[group.length - 1].sequence), total: group.length, counts});
    }
    return buckets;
  }

  function journalPrefix(records, frameIds) {
    const allowed = new Set(asArray(frameIds).filter(hasValue).map(String));
    if (!allowed.size) return [];
    const values = asArray(records);
    const matchingSequences = values.filter(record => hasValue(record && record.frame_id) && allowed.has(String(record.frame_id)) && hasValue(record.sequence) && Number.isFinite(Number(record.sequence))).map(record => Number(record.sequence));
    if (!matchingSequences.length) return values.filter(record => hasValue(record && record.frame_id) && allowed.has(String(record.frame_id)));
    const cutoffSequence = Math.max(...matchingSequences);
    return values.filter(record => hasValue(record && record.sequence) && Number.isFinite(Number(record.sequence)) && Number(record.sequence) <= cutoffSequence);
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
    if (name === 'research' && teamIsCurrent() && model.researchTeam && model.researchTeam.run_id) return statusOf(model.researchTeam.status);
    if (name === 'research') return statusOf(model.supervision && model.supervision.configuration && model.supervision.configuration.model_status || model.supervision || 'unavailable');
    if (name === 'news') return statusOf(model.supervision && model.supervision.configuration && model.supervision.configuration.news_status || model.supervision && model.supervision.news || 'unavailable');
    if (name === 'risk' || name === 'execution') return 'separate';
    return 'unavailable';
  }

  function renderNodes() {
    const liveTeam = teamIsCurrent() && model.researchTeam && model.researchTeam.scope === 'live_advisory' ? model.researchTeam : null;
    setText('desk-map-kind', liveTeam ? 'QWEN ANALYSTS · ONE LOCAL MODEL' : 'RECORDED OPERATIONS MAP');
    const roleMap = {technical:'market', orderflow:'flow', regime:'quality', strategy:'bull', decision:'bear', supervisor:'manager'};
    document.querySelectorAll('[data-desk-node]').forEach(button => {
      const name = button.dataset.deskNode;
      const role = liveTeam && asArray(liveTeam.nodes).find(n => n.id === roleMap[name]);
      button.hidden = Boolean(liveTeam && !role);
      const heading = button.querySelector('span');
      if (heading) heading.textContent = role ? role.title : nodeNames[name];
      if (role) {
        const expired = ['stale', 'interrupted', 'invalid', 'failed'].includes(liveTeam.status);
        const state = expired ? 'stale' : role.status;
        button.dataset.status = state;
        button.classList.toggle('selected', name === model.selectedNode);
        button.title = `${role.title} · ${state}`;
        const label = button.querySelector('em');
        if (label) label.textContent = state === 'completed' && role.output ? role.output.stance.replaceAll('_',' ').toUpperCase() : state.toUpperCase();
        if (model.neuronField && role.status === 'running' && !expired)
          model.neuronField.flash(name, 'live', `${liveTeam.run_id}:${role.id}`);
        return;
      }
      const state = nodeState(name);
      button.classList.toggle('selected', name === model.selectedNode);
      button.dataset.status = state;
      button.title = `${nodeNames[name]} · ${state.replaceAll('_', ' ')}`;
      const label = button.querySelector('em');
      if (label && name !== 'risk' && name !== 'execution') {
        const frame = selectedFrame();
        const detached = !supervisionIsLive() || Boolean(frame && !isCurrentFrame(frame));
        const current = detached && (name === 'research' || name === 'news') ? 'CURRENT ' : '';
        const prefix = name === 'research' ? (teamIsCurrent() && model.researchTeam && model.researchTeam.run_id ? 'TEAM · ' : `LEDGER · ${current}AI `) : current;
        label.textContent = `${prefix}${state.replaceAll('_', ' ').toUpperCase()}`;
      }
    });
    if (model.neuronField) model.neuronField.setSelected(model.selectedNode);
  }

  function inspectorPayload() {
    const frame = selectedFrame();
    const name = model.selectedNode;
    const roleMap = {technical:'market', orderflow:'flow', regime:'quality', strategy:'bull', decision:'bear', supervisor:'manager'};
    if (teamIsCurrent() && model.researchTeam && model.researchTeam.scope === 'live_advisory') {
      const role = asArray(model.researchTeam.nodes).find(n => n.id === roleMap[name]);
      if (role) return {scope:'live_advisory', title:role.title, status:model.researchTeam.status,
        report:role, controls_trading:false, review_at:model.researchTeam.created_at};
    }
    const currentTeam = teamIsCurrent() ? teamSummary() : undefined;
    if (name === 'data') return frame;
    if (name === 'technical' || name === 'regime' || name === 'orderflow') return observation(name);
    if (name === 'strategy') return frame && frame.strategy;
    if (name === 'decision') return frame && frame.decision;
    if (name === 'supervisor') return frame ? {
      status: nodeState(name), controls_trading: false, frame_id: frame.frame_id,
      task_id: frame.task_id, generation: frame.generation,
      runtime: isCurrentFrame(frame) ? model.data && model.data.runtime : undefined,
      archive_note: isCurrentFrame(frame) ? undefined : 'Current live runtime omitted from historical/as-of inspector',
      slow_research_layer: isCurrentFrame(frame) && model.supervision ? {
        status: model.supervision.status,
        model_status: model.supervision.configuration && model.supervision.configuration.model_status,
        news_status: model.supervision.configuration && model.supervision.configuration.news_status,
        controls_trading: false,
      } : undefined,
      post_run_research_team: isCurrentFrame(frame) ? currentTeam : undefined,
      recorded_decision_id: frame.decision_id || (frame.decision && frame.decision.decision_id),
    } : teamIsCurrent() ? {runtime: model.data && model.data.runtime, post_run_research_team: currentTeam, controls_trading: false} : model.data && model.data.runtime;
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
    if (name === 'research' && !isCurrentFrame(frame)) return {
      status: 'current_research_context_not_attached_to_historical_frame',
      note: 'Use the separately labeled current ledger and slow research panels below.',
      controls_trading: false,
    };
    if (name === 'research') return {
      ledger_analysis: selectedResearch() || model.research,
      supervised_research: model.supervision ? {
        status: model.supervision.status,
        model_status: model.supervision.configuration && model.supervision.configuration.model_status,
        jobs: asArray(model.supervision.jobs).length,
        proposals: asArray(model.supervision.proposals).length,
        controls_trading: false,
      } : {status: 'unavailable', controls_trading: false},
      post_run_research_team: currentTeam,
    };
    if (name === 'news') return isCurrentFrame(frame) && model.supervision ? {
      status: model.supervision.news && model.supervision.news.status,
      source_status: model.supervision.configuration && model.supervision.configuration.news_status,
      documents: newsRecords(model.supervision.news, 'documents').length,
      assessments: newsRecords(model.supervision.news, 'assessments').length,
      sources: newsRecords(model.supervision.news, 'sources').length,
      authority: 'research_and_explanatory_context_only', controls_trading: false,
    } : {status: 'current_context_not_attached_to_historical_frame', controls_trading: false};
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

  function openInspector() {
    const panel = byId('desk-inspector');
    if (panel) { panel.hidden = false; byId('desk-inspector-close').focus(); }
  }
  function closeInspector() {
    const panel = byId('desk-inspector');
    if (panel) panel.hidden = true;
    const node = document.querySelector(`[data-desk-node="${model.selectedNode}"]`);
    if (node) node.focus();
  }

  function renderInspector() {
    const payload = inspectorPayload();
    const frame = selectedFrame();
    if (payload && payload.scope === 'live_advisory') {
      setText('desk-inspector-title', payload.title);
      setStatus(byId('desk-node-status'), payload.status === 'stale' ? 'stale' : payload.report.status);
      setText('desk-inspector-summary', payload.report.summary || 'Waiting for this role’s review.');
      const facts = byId('desk-inspector-facts'); facts.replaceChildren();
      appendFact(facts, 'Review', timeLabel(payload.review_at));
      appendFact(facts, 'Opinion', payload.status === 'stale' ? 'Outdated' : payload.report.output && payload.report.output.stance);
      const features = byId('desk-features'); features.replaceChildren();
      if (payload.report.output) {
        teamDetail(features, 'Uncertainties', asArray(payload.report.output.uncertainties).join(' · '));
        teamDetail(features, 'Next checks', asArray(payload.report.output.next_tests).join(' · '));
      }
      setText('desk-output', safeJson(payload));
      return;
    }
    setText('desk-inspector-title', nodeNames[model.selectedNode]);
    setStatus(byId('desk-node-status'), nodeState(model.selectedNode));
    const summaries = {
      data: 'Frozen frame identity, timing, contract, provider, and recorded chart inputs.',
      technical: 'Shared deterministic technical observations captured for this frame.',
      regime: 'Recorded regime interface output. Missing classification remains unavailable.',
      orderflow: 'Recorded order-flow observation only. Missing depth is never inferred as zero.',
      strategy: 'M3 strategy evaluation against the selected frozen frame.',
      decision: 'M4 shadow arbitration. It cannot approve risk or authorize execution.',
      supervisor: 'This node is the deterministic frame coordinator. The slower AI research layer is shown separately below and has no trading authority.',
      risk: 'The legacy local paper risk boundary is separate from the shadow decision record.',
      execution: 'The legacy local paper execution state is separate; no shadow decision is shown as executed.',
      research: 'Local ledger evidence and current supervised research stay separate from frame decisions. Neither can self-promote or place an order.',
      news: 'Current source and model status only. News interpretations are research context and are never combined with frame directional-balance percentages.',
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
    if (model.interactiveChart) {
      const source = chartBars(), frame = selectedFrame();
      const result = model.interactiveChart.setSource({bars: source.bars,
        identity: JSON.stringify([model.selectedRun, model.data && model.data.run_id,
          frame && frame.provider, frame && frame.contract_id, frame && frame.connection_id, source.fallback]),
        anchor: !source.fallback && frame && frame.chart_bar_anchor,
        decision: !source.fallback && frame && frame.decision});
      setText('desk-chart-basis', `${source.basis} · ${frame && frame.contract_id || 'contract unavailable'} · UTC`);
      const empty = byId('desk-chart-empty');
      empty.hidden = !result.error && result.count > 0;
      empty.textContent = result.error || 'Select a frame with recorded bars.';
      setText('desk-chart-time', frame ? `${timeLabel(frame.event_time || frame.occurred_at)} · ${frame.frame_id || 'frame ID unavailable'}` : '—');
      return;
    }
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
    const volumes = bars.map(bar => hasValue(bar.volume) && Number.isFinite(Number(bar.volume)) && Number(bar.volume) >= 0 ? Number(bar.volume) : null);
    const hasVolume = volumes.some(volume => volume !== null);
    const left = 10, right = width - 70, top = 15, bottom = hasVolume ? height - 84 : height - 29;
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
    if (hasVolume) {
      const volumeTop = bottom + 15, volumeBottom = height - 29;
      const volumeMax = Math.max(...volumes.filter(volume => volume !== null), 1);
      ctx.fillStyle = '#718397'; ctx.fillText('RECORDED VOLUME', left, volumeTop - 4);
      volumes.forEach((volume, index) => {
        if (volume === null) return;
        const x = left + (index + .5) * step;
        const barHeight = volume === 0 ? 1 : volume / volumeMax * (volumeBottom - volumeTop);
        ctx.fillStyle = bars[index].close >= bars[index].open ? 'rgba(99,213,204,.38)' : 'rgba(227,120,138,.38)';
        ctx.fillRect(x - Math.max(1, Math.min(7, step * .4)) / 2, volumeBottom - barHeight, Math.max(1, Math.min(7, step * .4)), barHeight);
      });
    }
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
    if (!followLatest) flashSelectedPlayback();
  }

  function flashSelectedPlayback() {
    const frame = selectedFrame();
    if (!frame || !model.neuronField) return;
    const key = `${model.playbackSession}:${model.selectedRun || 'current'}:${frame.frame_id || model.selectedIndex}`;
    ['data','technical','regime','orderflow','strategy','decision']
      .filter(name => frameNodeStatus(frame, name) !== 'unavailable')
      .forEach(name => model.neuronField.flash(name, 'playback', key));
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

  function asOfFrames() {
    const frames = asArray(model.data && model.data.frames);
    return model.selectedIndex >= 0 ? frames.slice(0, model.selectedIndex + 1) : [];
  }

  function asOfRecords() {
    const records = asArray(model.data && model.data.records);
    return journalPrefix(records, asOfFrames().map(frame => frame && frame.frame_id));
  }

  function renderActivityMatrix() {
    const container = byId('desk-activity-matrix');
    if (!container) return;
    container.replaceChildren();
    const frames = asOfFrames().slice(-30);
    setText('desk-activity-basis', frames.length ? `${frames.length} frames through selected evidence` : 'No recorded frames');
    if (!frames.length) {
      const empty = document.createElement('p'); empty.className = 'muted small'; empty.textContent = 'No recorded specialist evidence.'; container.append(empty); return;
    }
    const table = document.createElement('div'); table.className = 'desk-lane-grid';
    table.style.setProperty('--desk-frame-count', String(frames.length));
    activityNodes.forEach(name => {
      const label = document.createElement('button'); label.type = 'button'; label.className = 'desk-lane-label';
      label.textContent = nodeNames[name]; label.addEventListener('click', () => { model.selectedNode = name; renderNodes(); renderInspector(); openInspector(); });
      table.append(label);
      frames.forEach(frame => {
        const cell = document.createElement('button'); cell.type = 'button'; cell.className = 'desk-lane-cell';
        const state = frameNodeStatus(frame, name); cell.dataset.status = state;
        if (frame === selectedFrame()) cell.classList.add('selected');
        const absoluteIndex = asArray(model.data.frames).indexOf(frame);
        cell.setAttribute('aria-label', `${nodeNames[name]}, frame ${absoluteIndex + 1}, ${statusLabel(state)}`);
        cell.title = `${nodeNames[name]} · ${statusLabel(state)} · ${timeLabel(frame.event_time || frame.occurred_at)}`;
        cell.addEventListener('click', () => { model.selectedNode = name; selectFrame(absoluteIndex, false); openInspector(); });
        table.append(cell);
      });
    });
    container.append(table);
  }

  function drawThroughput() {
    const canvas = byId('desk-throughput-chart');
    if (!canvas || !masterVisible()) return;
    const records = asOfRecords();
    const buckets = evidenceBuckets(records);
    const empty = byId('desk-throughput-empty'); empty.hidden = Boolean(buckets.length);
    setText('desk-throughput-count', buckets.length ? `${records.length} records through frame` : '—');
    const legend = byId('desk-kind-legend'); legend.replaceChildren();
    const kinds = [...new Set(buckets.flatMap(bucket => Object.keys(bucket.counts)))];
    kinds.forEach(kind => { const item = document.createElement('span'); item.style.setProperty('--kind-color', activityColors[kind]); item.textContent = kind === 'orderflow' ? 'order flow' : kind; legend.append(item); });
    const {context: ctx, width, height} = canvasSize(canvas); ctx.clearRect(0, 0, width, height);
    if (!buckets.length) return;
    const left = 12, right = width - 8, top = 12, bottom = height - 22;
    const max = Math.max(...buckets.map(bucket => bucket.total), 1);
    const gap = Math.max(2, Math.min(7, (right - left) / buckets.length * .16));
    const barWidth = Math.max(2, (right - left) / buckets.length - gap);
    buckets.forEach((bucket, index) => {
      const x = left + index * ((right - left) / buckets.length) + gap / 2;
      let y = bottom;
      kinds.forEach(kind => {
        const count = bucket.counts[kind] || 0; if (!count) return;
        const h = count / max * (bottom - top); y -= h;
        ctx.fillStyle = activityColors[kind]; ctx.globalAlpha = .82; ctx.fillRect(x, y, barWidth, h);
      });
    });
    ctx.globalAlpha = 1; ctx.fillStyle = '#708296'; ctx.font = '10px Segoe UI';
    ctx.fillText(`#${buckets[0].from}`, left, height - 5);
    const last = `#${buckets[buckets.length - 1].to}`; const widthOfLast = ctx.measureText ? ctx.measureText(last).width : 35;
    ctx.fillText(last, Math.max(left, right - widthOfLast), height - 5);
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

  function firstValue(value, names) {
    if (!value || typeof value !== 'object') return null;
    for (const name of names) if (hasValue(value[name])) return value[name];
    return null;
  }

  function compactValue(value) {
    if (!hasValue(value)) return null;
    if (Array.isArray(value)) return value.slice(0, 8).map(compactValue).filter(Boolean).join(', ');
    if (typeof value === 'object') return Object.entries(value).slice(0, 8).map(([key, item]) => `${String(key).replaceAll('_', ' ')}: ${valueLabel(item)}`).join('; ');
    return valueLabel(value);
  }

  function latestTime(values, fields) {
    const candidates = [];
    asArray(values).forEach(value => fields.forEach(field => {
      const candidate = value && value[field];
      if (!hasValue(candidate)) return;
      const instant = new Date(candidate).getTime();
      if (Number.isFinite(instant)) candidates.push({instant, value: candidate});
    }));
    candidates.sort((left, right) => right.instant - left.instant);
    return candidates.length ? candidates[0].value : null;
  }

  function supervisionIsLive() {
    return Boolean(model.data && model.data.mode === 'live' && model.selectedRun === '');
  }

  function safeHttps(value) {
    if (typeof value !== 'string' || !value.trim()) return null;
    try {
      const parsed = new URL(value);
      return parsed.protocol === 'https:' && parsed.hostname && !parsed.username && !parsed.password ? parsed.href : null;
    } catch (_) { return null; }
  }

  function unwrapped(value) {
    if (!value || typeof value !== 'object' || Array.isArray(value)) return value;
    if (!value.payload || typeof value.payload !== 'object' || Array.isArray(value.payload)) return value;
    return {...value, ...value.payload};
  }

  function newsRecords(news, name) {
    if (!news || typeof news !== 'object') return [];
    const direct = news[name];
    if (Array.isArray(direct)) return direct.map(unwrapped);
    const latest = unwrapped(news.latest);
    return latest && Array.isArray(latest[name]) ? latest[name].map(unwrapped) : [];
  }

  function compactStatus(element, value) {
    const status = statusOf(value);
    element.textContent = status.replaceAll('_', ' ').toUpperCase();
    element.dataset.status = status;
  }

  function sourceIdentity(source) {
    if (typeof source === 'string') return source;
    return firstValue(source, ['source_id', 'id', 'name', 'source', 'publisher', 'title', 'evidence_id']) || 'Source';
  }

  function sourceUrl(source) {
    if (typeof source === 'string') return source;
    return firstValue(source, ['url', 'source_url', 'citation_url', 'link']);
  }

  function sourceMap() {
    const news = model.supervision && model.supervision.news;
    const sources = newsRecords(news, 'sources').concat(newsRecords(news, 'documents'));
    const mapping = new Map();
    sources.forEach(source => {
      if (!source || typeof source !== 'object') return;
      ['source_id', 'evidence_id', 'id', 'name'].forEach(key => { if (hasValue(source[key])) mapping.set(String(source[key]), source); });
    });
    return mapping;
  }

  function linksFor(item, mapping) {
    const values = [];
    asArray(item && (item.sources || item.citations || item.links)).forEach(value => values.push(value));
    asArray(item && item.source_ids).forEach(id => values.push(mapping.get(String(id)) || {source_id: id}));
    asArray(item && item.evidence_ids).forEach(id => values.push({...unwrapped(mapping.get(String(id)) || {evidence_id: id}), _citationRole: 'Supports'}));
    asArray(item && item.contradictory_evidence_ids).forEach(id => values.push({...unwrapped(mapping.get(String(id)) || {evidence_id: id}), _citationRole: 'Contradicts'}));
    const direct = item && sourceUrl(item);
    if (direct) values.push(item);
    const seen = new Set();
    return values.filter(value => {
      const key = `${sourceIdentity(value)}|${sourceUrl(value) || ''}`;
      if (seen.has(key)) return false;
      seen.add(key); return true;
    });
  }

  function appendCompactItem(container, item) {
    const card = document.createElement('article'); card.className = 'desk-compact-item';
    const head = document.createElement('div'); head.className = 'desk-compact-item-head';
    const title = document.createElement('strong'); title.textContent = item.title || 'Untitled record';
    const status = document.createElement('span'); status.className = 'desk-mini-status'; compactStatus(status, item.status || 'unknown');
    head.append(title, status); card.append(head);
    if (item.description) { const description = document.createElement('p'); description.textContent = item.description; card.append(description); }
    if (item.time) { const time = document.createElement('time'); time.textContent = timeLabel(item.time); card.append(time); }
    if (asArray(item.links).length) {
      const links = document.createElement('div'); links.className = 'desk-source-links';
      item.links.forEach(source => {
        const safe = safeHttps(sourceUrl(source));
        if (safe) {
          const anchor = document.createElement('a'); anchor.className = 'desk-source-link';
          anchor.href = safe; anchor.target = '_blank'; anchor.rel = 'noopener noreferrer';
          anchor.textContent = `${source._citationRole ? `${source._citationRole}: ` : ''}${sourceIdentity(source)}`; links.append(anchor);
        } else {
          const unavailable = document.createElement('span'); unavailable.className = 'desk-source-unlinked';
          unavailable.textContent = `${source._citationRole ? `${source._citationRole}: ` : ''}${sourceIdentity(source)} · citation unavailable`; links.append(unavailable);
        }
      });
      card.append(links);
    }
    container.append(card);
  }

  function renderCompactEmpty(container, text) {
    const empty = document.createElement('p'); empty.className = 'muted small'; empty.textContent = text; container.append(empty);
  }

  function renderSupervisionJobs(supervision) {
    const container = byId('desk-supervision-jobs'); container.replaceChildren();
    const jobs = asArray(supervision && supervision.jobs);
    if (!jobs.length) { renderCompactEmpty(container, 'No current job evidence.'); return; }
    jobs.slice().reverse().slice(0, 30).forEach(job => {
      const identity = firstValue(job, ['job_id', 'id']);
      const kind = firstValue(job, ['kind', 'job_kind', 'type']);
      const method = [firstValue(job, ['method', 'model']), firstValue(job, ['method_version', 'model_version'])].filter(Boolean).join(' · ');
      appendCompactItem(container, {
        title: [kind, identity].filter(Boolean).join(' · ') || 'Research job', status: job.status,
        description: [firstValue(job, ['reason', 'summary', 'message']), method,
          job.deadline_at ? `Deadline ${timeLabel(job.deadline_at)}` : null,
          job.input_sha256 ? `Input ${String(job.input_sha256).slice(0, 12)}` : null,
          job.output_sha256 ? `Output ${String(job.output_sha256).slice(0, 12)}` : null].filter(Boolean).join(' · '),
        time: firstValue(job, ['completed_at', 'created_at', 'started_at']), links: [],
      });
    });
  }

  function renderSupervisionInterpretations(supervision) {
    const container = byId('desk-supervision-interpretations'); container.replaceChildren();
    const news = supervision && supervision.news;
    const assessments = newsRecords(news, 'assessments');
    if (!assessments.length) { renderCompactEmpty(container, 'No attributed news or market-context interpretations.'); return; }
    const mapping = sourceMap();
    assessments.slice().reverse().slice(0, 30).forEach(item => {
      const entities = asArray(item.entities).concat(asArray(item.sectors)).join(', ');
      const dimensions = [firstValue(item, ['direction', 'sentiment']), firstValue(item, ['relevance']),
        firstValue(item, ['horizon', 'time_horizon']), firstValue(item, ['uncertainty'])].filter(Boolean).join(' · ');
      const attribution = [firstValue(item, ['method', 'model']), firstValue(item, ['method_version', 'model_version']), hasValue(item.schema_version) ? `schema ${item.schema_version}` : null].filter(Boolean).join(' · ');
      appendCompactItem(container, {
        title: entities || firstValue(item, ['label', 'headline', 'title', 'assessment_id', 'id']) || 'Market-context interpretation',
        status: item.status || (item.stale === true ? 'stale' : 'recorded'),
        description: [dimensions, attribution].filter(Boolean).join(' · '),
        time: firstValue(item, ['generated_at', 'as_of', 'first_received_at', 'created_at']), links: linksFor(item, mapping),
      });
      asArray(item.claims).slice(0, 30).forEach(claim => appendCompactItem(container, {
        title: String(firstValue(claim, ['kind']) || 'claim').replaceAll('_', ' '),
        status: item.stale === true ? 'stale' : 'attributed',
        description: firstValue(claim, ['text']) || 'Claim text unavailable.',
        time: item.as_of,
        links: asArray(claim.evidence_ids).map(id => {
          const evidence = unwrapped(mapping.get(String(id)) || {evidence_id: id});
          const contradicts = asArray(item.contradictory_evidence_ids).map(String).includes(String(id));
          return {...evidence, _citationRole: contradicts ? 'Contradicts' : 'Supports'};
        }),
      }));
    });
  }

  function renderSupervisionProposals(supervision) {
    const container = byId('desk-supervision-proposals'); container.replaceChildren();
    const entries = asArray(supervision && supervision.proposals).map(item => ({item, kind: 'Proposal'}))
      .concat(asArray(supervision && supervision.reviews).map(item => ({item, kind: 'Review'})));
    if (!entries.length) { renderCompactEmpty(container, 'No proposals or reviews. Human review remains required.'); return; }
    entries.slice().reverse().slice(0, 30).forEach(({item, kind}) => {
      const method = [firstValue(item, ['method', 'model']), firstValue(item, ['method_version', 'model_version'])].filter(Boolean).join(' · ');
      const proposalDetails = kind === 'Proposal' ? [
        compactValue(item.rationale) ? `Rationale: ${compactValue(item.rationale)}` : null,
        compactValue(item.falsification) ? `Falsification: ${compactValue(item.falsification)}` : null,
        compactValue(item.evaluation_plan) ? `Evaluation: ${compactValue(item.evaluation_plan)}` : null,
        compactValue(item.required_data) ? `Required data: ${compactValue(item.required_data)}` : null,
        compactValue(item.feature_availability) ? `Feature availability: ${compactValue(item.feature_availability)}` : null,
        compactValue(item.intended_comparison) ? `Comparison: ${compactValue(item.intended_comparison)}` : null,
        compactValue(item.cost_model) ? `Costs: ${compactValue(item.cost_model)}` : null,
        compactValue(item.acceptance_criteria) ? `Acceptance: ${compactValue(item.acceptance_criteria)}` : null,
        item.model_sha256 ? `Model ${String(item.model_sha256).slice(0, 12)}` : null,
        item.prompt_sha256 ? `Prompt ${String(item.prompt_sha256).slice(0, 12)}` : null,
      ] : [compactValue(item.observations), compactValue(item.limitations)];
      appendCompactItem(container, {
        title: `${kind} · ${firstValue(item, ['title', 'hypothesis', 'proposal_id', 'review_id', 'id']) || 'Untitled'}`,
        status: item.status || item.review_status || 'recorded',
        description: [firstValue(item, ['summary', 'interpretation', 'reason', 'outcome']), method, ...proposalDetails,
          kind === 'Proposal' ? 'Human review required; no automatic promotion.' : 'Review record only; no automatic activation.'].filter(Boolean).join(' · '),
        time: firstValue(item, ['reviewed_at', 'completed_at', 'created_at']), links: linksFor(item, sourceMap()),
      });
    });
  }

  function renderSupervisionSources(supervision) {
    const container = byId('desk-supervision-sources'); container.replaceChildren();
    const news = supervision && supervision.news;
    const entries = newsRecords(news, 'sources').map(item => ({item, kind: 'Source'}))
      .concat(newsRecords(news, 'documents').map(item => ({item, kind: 'Document'})));
    if (!entries.length) { renderCompactEmpty(container, 'No configured source or document evidence.'); return; }
    entries.slice().reverse().slice(0, 40).forEach(({item, kind}) => {
      const source = typeof item === 'object' && item !== null ? item : {name: String(item)};
      const digest = firstValue(source, ['content_sha256', 'hash', 'document_hash', 'sha256']);
      const provenance = [firstValue(source, ['source', 'publisher', 'provider', 'provenance']), hasValue(source.version) ? `version ${source.version}` : firstValue(source, ['document_version']),
        digest ? `hash ${String(digest).slice(0, 12)}` : null].filter(Boolean).join(' · ');
      const availability = [source.published_at ? `Published ${timeLabel(source.published_at)}` : 'Publication time unknown',
        source.updated_at ? `Updated ${timeLabel(source.updated_at)}` : null,
        source.event_at ? `Event ${timeLabel(source.event_at)}` : null,
        source.first_received_at ? `First received ${timeLabel(source.first_received_at)}` : null,
        source.available_at ? `Available ${timeLabel(source.available_at)}` : null,
        source.supersedes ? `Supersedes ${source.supersedes}` : null].filter(Boolean).join(' · ');
      appendCompactItem(container, {
        title: `${kind} · ${firstValue(source, ['title']) || sourceIdentity(source)}`, status: source.status || (source.retracted ? 'retracted' : 'recorded'),
        description: [firstValue(source, ['summary', 'description', 'reason']), provenance, availability,
          source.checked_at ? `Checked ${timeLabel(source.checked_at)}` : null,
          source.next_poll_at ? `Next eligible poll ${timeLabel(source.next_poll_at)}` : null].filter(Boolean).join(' · '),
        time: firstValue(source, ['available_at', 'first_received_at', 'updated_at', 'published_at', 'event_time', 'retrieved_at', 'checked_at']),
        links: sourceUrl(source) ? [source] : [],
      });
    });
  }

  function flattenBudgets(value) {
    if (!value || typeof value !== 'object') return [];
    const output = [];
    Object.entries(value).slice(0, 16).forEach(([name, item]) => {
      if (item && typeof item === 'object' && !Array.isArray(item)) {
        Object.entries(item).slice(0, 8).forEach(([child, childValue]) => output.push([`${name} ${child}`, childValue]));
      } else output.push([name, item]);
    });
    return output.slice(0, 24);
  }

  function renderSupervisionBudgets(supervision) {
    const container = byId('desk-supervision-budgets'); container.replaceChildren();
    const values = flattenBudgets(supervision && supervision.budgets);
    if (!values.length) values.push(['Budget evidence', 'Not reported']);
    values.forEach(([name, value]) => {
      const group = document.createElement('div'); const term = document.createElement('dt'); const detail = document.createElement('dd');
      term.textContent = String(name).replaceAll('_', ' '); detail.textContent = hasValue(value) ? valueLabel(value) : 'Unknown';
      group.append(term, detail); container.append(group);
    });
  }

  function renderSupervisionLimitations(supervision) {
    const container = byId('desk-supervision-limitations'); container.replaceChildren();
    const limitations = asArray(supervision && supervision.limitations);
    if (!limitations.length) { renderCompactEmpty(container, 'No limitations were reported. Availability remains bounded by the displayed status.'); return; }
    limitations.slice(0, 30).forEach(value => { const paragraph = document.createElement('p'); paragraph.textContent = `• ${value}`; container.append(paragraph); });
  }

  function renderSupervision() {
    const supervision = model.supervision;
    const live = supervisionIsLive();
    const frame = selectedFrame();
    const historicalFrame = Boolean(frame && !isCurrentFrame(frame));
    const panel = document.querySelector('.desk-supervision-panel');
    if (panel) panel.classList.toggle('is-archive-context', !live || historicalFrame);
    setStatus(byId('desk-supervision-status'), supervision || 'unavailable');
    const asOf = firstValue(supervision, ['generated_at', 'as_of', 'updated_at']);
    const fetched = model.supervisionFetchedAt ? timeLabel(model.supervisionFetchedAt) : null;
    setText('desk-supervision-scope', !live
      ? `Archive/as-of frame selected. Current research and news polling is paused${fetched ? `; last retrieved current context ${fetched}` : ''}. This panel is not evidence available to the selected frame.`
      : historicalFrame
        ? `A historical frame within the live run is selected. This is separately current research context${asOf ? ` as of ${timeLabel(asOf)}` : fetched ? ` last retrieved ${fetched}` : ''}; it is not evidence available to that frame and cannot affect trading.`
        : `Current research context${asOf ? ` as of ${timeLabel(asOf)}` : ''}. It is separate from frame directional balance and cannot promote, change risk, or route an order.`);
    const configuration = supervision && supervision.configuration || {};
    const news = supervision && supervision.news || {};
    setText('desk-model-status', statusLabel(configuration.model_status || 'unavailable'));
    const recordedMethods = asArray(supervision && supervision.proposals).concat(asArray(supervision && supervision.reviews), newsRecords(news, 'assessments'))
      .flatMap(item => [item && item.method, item && item.method_version, item && item.model_version, item && hasValue(item.schema_version) ? `schema ${item.schema_version}` : null]).filter(Boolean);
    setText('desk-model-version', [firstValue(configuration, ['model_method', 'model_name', 'model']), firstValue(configuration, ['model_method_version', 'model_version', 'method_version']), ...new Set(recordedMethods)].filter(Boolean).join(' · ') || 'No recorded method version');
    setText('desk-news-status', statusLabel(configuration.news_status || news || 'unavailable'));
    const newsTime = firstValue(news, ['generated_at', 'as_of', 'updated_at', 'last_success_at']) ||
      latestTime(newsRecords(news, 'sources'), ['checked_at']) || latestTime(newsRecords(news, 'documents'), ['available_at', 'first_received_at']);
    setText('desk-news-freshness', newsTime ? `Evidence ${timeLabel(newsTime)}` : 'No reported source freshness');
    const jobs = asArray(supervision && supervision.jobs);
    setText('desk-job-count', supervision && Array.isArray(supervision.jobs) ? numberLabel(jobs.length, 0) : '—');
    const running = jobs.filter(job => statusOf(job) === 'running').length;
    const failed = jobs.filter(job => statusOf(job) === 'failed').length;
    setText('desk-job-note', supervision ? [running ? `${running} running` : null, failed ? `${failed} failed` : null, !running && !failed ? 'No active or failed jobs' : null].filter(Boolean).join(' · ') : 'No job evidence');
    renderSupervisionJobs(supervision); renderSupervisionInterpretations(supervision);
    renderSupervisionProposals(supervision); renderSupervisionSources(supervision);
    renderSupervisionBudgets(supervision); renderSupervisionLimitations(supervision);
  }

  function teamIsCurrent() {
    const frame = selectedFrame();
    return supervisionIsLive() && (!frame || isCurrentFrame(frame));
  }

  function teamSummary() {
    const team = model.researchTeam;
    if (!team) return {status: 'unavailable', scope: 'post_run_research', controls_trading: false};
    return {
      status: team.status, scope: team.scope, run_id: team.run_id,
      created_at: team.created_at, controls_trading: false,
      reports: asArray(team.nodes).map(node => ({id: node.id, status: node.status})),
      proposal_stance: team.proposal && team.proposal.stance || 'no_proposal',
    };
  }

  function teamDetail(parent, label, value) {
    if (!hasValue(value)) return;
    const row = document.createElement('p');
    const name = document.createElement('strong'); name.textContent = `${label} `;
    const detail = document.createElement('span'); detail.textContent = String(value);
    row.append(name, detail); parent.append(row);
  }

  function renderCombinedShadow(team) {
    const panel = byId('desk-combined-shadow');
    if (!panel) return;
    panel.replaceChildren();
    if (!teamIsCurrent() || !team) return;
    const shadow = team.combined_shadow;
    if (!shadow || typeof shadow !== 'object') return;
    const state = statusOf(shadow);
    const age = Date.now() - Date.parse(shadow.at || '');
    const stale = state === 'decisions_recorded' && !(age >= 0 && age < 5 * 60 * 1000);
    teamDetail(panel, 'Combined shadow', state === 'ready'
      ? 'Native preflight ready only · no shadow decision recorded · orders disabled'
      : `${statusLabel(state)} · ${stale ? 'stale retained research' : 'retained research'} · orders disabled`);
    if (shadow.orders_enabled !== false) {
      teamDetail(panel, 'Integrity', 'Order-disabled evidence could not be verified; no decision displayed.');
      return;
    }
    if (state !== 'decisions_recorded') {
      teamDetail(panel, 'Path', 'Kronos forecast → Qwen evidence → Decision → Risk → Nautilus SIM → Execution disabled');
      if (shadow.reason) teamDetail(panel, 'Availability', shadow.reason);
      return;
    }
    const forecast = shadow.kronos || {};
    const forecastMove = Number(forecast.mean_predicted_close) - Number(forecast.last_close);
    const move = Number.isFinite(forecastMove) && hasValue(forecast.mean_predicted_close) && hasValue(forecast.last_close)
      ? ` · mean move ${numberLabel(forecastMove)} pts / ${numberLabel(forecast.horizon_minutes, 0)} min` : '';
    teamDetail(panel, 'Kronos forecast', `${statusLabel(forecast)}${move} · ${asArray(forecast.paths).length} paths · available ${forecast.available_at ? timeLabel(forecast.available_at) : 'unknown'}`);
    const sameReview = shadow.team_run && team.run_id && shadow.team_run === team.run_id;
    teamDetail(panel, 'Qwen evidence', sameReview
      ? `${statusLabel(team.status)} · manager ${team.proposal && team.proposal.stance || 'no proposal'} · one shared model, not independent approval`
      : 'Matching Qwen cycle not shown here; retained decision does not prove a current review');
    const decisions = asArray(shadow.decisions);
    decisions.forEach(decision => {
      const name = String(decision.variant || 'variant').replaceAll('_', ' ');
      const verdict = decision.status === 'candidate' ? 'recorded shadow candidate' : 'rejected';
      teamDetail(panel, `Decision · ${name}`, `${verdict} · ${decision.reason || 'reason unavailable'} · no current executable signal`);
    });
    if (!decisions.length) teamDetail(panel, 'Decision', 'No variant decisions recorded');
    const recordedAt = shadow.at ? timeLabel(shadow.at) : 'unknown time';
    teamDetail(panel, 'Risk → Execution', `Recorded ${recordedAt} · existing limits retained · broker orders disabled`);
    teamDetail(panel, 'Nautilus SIM', shadow.nautilus && shadow.nautilus.status === 'awaiting_future_quote_replay'
      ? 'Awaiting future quote replay · no simulated fill result yet'
      : `${statusLabel(shadow.nautilus)} · simulation only`);
    const sim = shadow.nautilus || {};
    const simAge = Date.now() - Date.parse(sim.at || '');
    const simLive = sim.status === 'running' && simAge >= 0 && simAge < 15000;
    asArray(sim.results).forEach(row => {
      const qty = Number(row.open_quantity || 0);
      const position = qty ? `${qty > 0 ? 'LONG' : 'SHORT'} ${Math.abs(qty)} MNQ` : 'flat';
      const marked = qty && hasValue(row.marked_trade_net_usd)
        ? ` · open trade ${moneyLabel(row.marked_trade_net_usd)} estimated net` : '';
      teamDetail(panel, `SIM · ${String(row.variant || '').replaceAll('_', ' ')}`,
        `${simLive ? 'UPDATING' : 'RETAINED'} · ${position}${marked} · closed net ${moneyLabel(row.net_usd)} · ${numberLabel(row.attempts, 0)} attempts${!simLive && row.censored ? ' · incomplete outcome' : ''}`);
    });
    if (sim.reason) teamDetail(panel, 'SIM status', sim.reason);
  }

  function renderTeamReport(node) {
    const inspector = byId('desk-team-inspector');
    const body = byId('desk-team-inspector-body'); body.replaceChildren();
    if (!node || !teamIsCurrent()) { inspector.hidden = true; return; }
    model.teamSelectedNode = node.id;
    inspector.hidden = false;
    setText('desk-team-inspector-title', node.title || node.id || 'Research report');
    compactStatus(byId('desk-team-inspector-status'), node.status || 'missing');
    teamDetail(body, 'Summary', node.summary || 'No report summary recorded.');
    teamDetail(body, 'Completed', node.completed_at ? timeLabel(node.completed_at) : null);
    const output = node.output && typeof node.output === 'object' ? node.output : null;
    if (output) {
      teamDetail(body, 'Hypothesis', output.stance || 'unknown');
      teamDetail(body, 'Report', output.summary);
    }
    const evidence = asArray(output && output.evidence_ids).length ? output.evidence_ids : node.evidence_ids;
    const uncertainty = asArray(output && output.uncertainties).length ? output.uncertainties : node.uncertainties;
    teamDetail(body, 'Evidence IDs', asArray(evidence).join(' · ') || 'None recorded');
    teamDetail(body, 'Uncertainties', asArray(uncertainty).join(' · ') || 'None recorded');
    teamDetail(body, 'Next tests', asArray(output && output.next_tests).join(' · ') || 'None recorded');
    teamDetail(body, 'Started', node.started_at ? timeLabel(node.started_at) : null);
    teamDetail(body, 'Authority', 'Advisory/research only · no trading control');
  }

  function renderResearchTeam() {
    const current = teamIsCurrent();
    renderNodes();
    const panel = byId('desk-team-nodes'); panel.replaceChildren();
    const meta = byId('desk-team-meta'); meta.replaceChildren();
    const proposal = byId('desk-team-proposal'); proposal.replaceChildren();
    byId('desk-team-inspector').hidden = true;
    const team = current ? model.researchTeam : null;
    renderLiveOverview(team);
    renderCombinedShadow(team);
    compactStatus(byId('desk-team-status'), team && team.status || (current ? 'unavailable' : 'detached'));
    if (team && team.scope === 'live_advisory' && team.automatic) {
      const service = team.automatic;
      compactStatus(byId('desk-team-status'), service.status === 'cooldown' && service.source_fresh ? 'monitoring' : service.status);
    }
    if (!current) {
      setText('desk-team-scope', 'Current saved research is detached from this archive or historical frame. No current report is shown as past evidence.');
      renderCompactEmpty(panel, 'Select the current frame to inspect saved post-run research.');
      return;
    }
    setText('desk-team-scope', 'Current saved post-run research only. The chain shows saved evidence and reports, not information available to a past frame or a trading signal. Hypotheses have no trade authority.');
    if (!team) { renderCompactEmpty(panel, 'Research team endpoint unavailable.'); return; }
    setText('desk-team-kind', team.scope === 'live_advisory' ? 'LIVE ADVISORY · QWEN ROLE TEAM' : 'SAVED POST-RUN RESEARCH · OBSERVATION ONLY');
    setText('desk-team-chain', team.scope === 'live_advisory' ? 'Market + flow + quality → Bull case → Bear challenge → Team synthesis' : 'Candle evidence → Kronos → Nautilus → Analysts → Bull / bear → Manager');
    if (team.scope === 'live_advisory') setText('desk-team-scope', 'Live advisory · click any agent for its full report. Trading unchanged.');
    if (team.automatic) teamDetail(meta, 'Automatic reviews', `${team.automatic.status} · newest fresh snapshot · ${team.automatic.interval_seconds || 300}s minimum cadence · no overlapping reviews`);
    if (team.packet && team.packet.expires_at) teamDetail(meta, 'Evidence expires', timeLabel(team.packet.expires_at));
    if (team.reason) teamDetail(meta, 'Availability', team.reason);
    teamDetail(meta, 'Run', team.run_id);
    teamDetail(meta, 'Saved', team.created_at ? timeLabel(team.created_at) : null);
    const packet = team.packet && typeof team.packet === 'object' ? team.packet : null;
    if (packet) {
      const history = packet.historical_context;
      if (history && history.summary) teamDetail(meta, 'Earlier-session OHLCV',
        `${history.status} · ${history.summary.bars} bars · open ${numberLabel(history.summary.open)} · high ${numberLabel(history.summary.high)} · low ${numberLabel(history.summary.low)} · fetched ${timeLabel(history.available_at)} · ${history.missing_minutes} missing minutes`);
      teamDetail(meta, 'Contract', packet.contract_id);
      teamDetail(meta, 'Review', packet.review_at ? timeLabel(packet.review_at) : null);
      const candles = packet.candles || {};
      teamDetail(meta, 'Candle evidence', hasValue(candles.count) ? `${numberLabel(candles.count, 0)} completed · ${timeLabel(candles.start)} to ${timeLabel(candles.end)}` : null);
      const kronos = packet.kronos || {};
      teamDetail(meta, 'Kronos', hasValue(kronos.windows) ? `${numberLabel(kronos.windows, 0)} windows · MAE ${numberLabel(kronos.mae_points)} points · persistence ${numberLabel(kronos.persistence_mae_points)} · drift ${numberLabel(kronos.drift_mae_points)}` : null);
      const nautilus = packet.nautilus || {};
      teamDetail(meta, 'Nautilus offline', hasValue(nautilus.position_state) ? `${nautilus.position_state} · ${numberLabel(nautilus.fill_count, 0)} simulated fills · ${moneyLabel(nautilus.simulated_net_usd)} net` : null);
      const news = packet.news || {};
      const documentCount = Array.isArray(news.documents) ? news.documents.length : news.documents;
      teamDetail(meta, 'News evidence', hasValue(news.status) ? `${news.status} · ${numberLabel(documentCount, 0)} ${Number(documentCount) === 1 ? 'document' : 'documents'}` : null);
      const hashes = packet.source_hashes && typeof packet.source_hashes === 'object' ? Object.entries(packet.source_hashes).slice(0, 8) : [];
      if (hashes.length) teamDetail(meta, 'Source hashes', hashes.map(([name, hash]) => `${name}: ${String(hash).slice(0, 12)}`).join(' · '));
    }
    const method = team.model || {};
    teamDetail(meta, 'Model', method.model ? `${method.model}${method.digest ? ` · ${String(method.digest).slice(0, 12)}` : ''}` : 'No model report');
    const budgets = team.budgets || {};
    teamDetail(meta, 'Bounded calls', hasValue(budgets.max_calls) ? `${numberLabel(budgets.calls_used, 0)} / ${numberLabel(budgets.max_calls, 0)} · ${numberLabel(budgets.output_tokens_per_call, 0)} output tokens/call` : null);
    const nodes = asArray(team.nodes);
    if (!nodes.length) renderCompactEmpty(panel, 'No research reports recorded.');
    nodes.forEach(node => {
      const button = document.createElement('button'); button.type = 'button'; button.className = 'desk-team-node';
      const title = document.createElement('strong'); title.textContent = node.title || node.id || 'Research node';
      const status = document.createElement('span'); status.className = 'desk-mini-status'; compactStatus(status, node.status || 'missing');
      const summary = document.createElement('small'); summary.textContent = node.summary || (node.status === 'running' ? 'Reviewing evidence now…' : 'Waiting for this role’s turn');
      button.dataset.state = node.status;
      const verdict = document.createElement('b'); verdict.className = 'desk-agent-verdict';
      const expired = ['stale', 'interrupted', 'invalid', 'failed'].includes(team.status);
      const stance = !expired && node.output && node.output.stance;
      verdict.textContent = expired ? 'OUTDATED' : node.status === 'running' ? 'REVIEWING' : stance ? (stance === 'no_proposal' ? 'WAIT' : stance.toUpperCase()) : 'WAITING';
      verdict.dataset.stance = stance || 'unknown';
      button.append(title, status, verdict, summary);
      button.addEventListener('click', () => renderTeamReport(node)); panel.append(button);
    });
    const selectedReport = nodes.find(node => node.id === model.teamSelectedNode);
    if (selectedReport) renderTeamReport(selectedReport);
    const result = team.proposal;
    teamDetail(proposal, 'Manager hypothesis', result ? `${result.stance || 'unknown'} · ${result.summary || 'No summary recorded.'}` : 'No proposal recorded.');
    if (result && team.scope !== 'live_advisory') {
      teamDetail(proposal, 'Evidence IDs', asArray(result.evidence_ids).join(' · ') || 'None recorded');
      teamDetail(proposal, 'Uncertainties', asArray(result.uncertainties).join(' · ') || 'None recorded');
      teamDetail(proposal, 'Next tests', asArray(result.next_tests).join(' · ') || 'None recorded');
    }
  }

  function renderLiveOverview(team) {
    const automatic = team && team.automatic || {};
    const watch = automatic.market_watch || {};
    const age = Date.now() - Date.parse(automatic.updated_at || '');
    const sourceAge = Date.now() - Date.parse(watch.as_of || '');
    const live = automatic.source_fresh === true && watch.status === 'live' &&
      age >= 0 && age <= 20000 && sourceAge >= 0 && sourceAge <= 15000 &&
      ['reviewing', 'cooldown'].includes(automatic.status);
    const validPercent = v => typeof v === 'number' && Number.isFinite(v) && v >= 0 && v <= 100;
    const pressure = live && validPercent(watch.buy_pct) && validPercent(watch.sell_pct) &&
      Math.abs(watch.buy_pct + watch.sell_pct - 100) < .01;
    setText('advisory-buy', pressure ? `${numberLabel(watch.buy_pct, 1)}%` : '—');
    setText('advisory-sell', pressure ? `${numberLabel(watch.sell_pct, 1)}%` : '—');
    const bar = byId('advisory-pressure-fill');
    if (bar) { bar.style.width = pressure ? `${watch.buy_pct}%` : '0%'; bar.parentElement && (bar.parentElement.hidden = !pressure); }
    setText('advisory-pressure-note', pressure ? 'Classified trade volume · last 60s' : 'Waiting for fresh, fully classified 60s volume');
    setText('advisory-movement', live && watch.movement !== 'unavailable' ? `${watch.movement || 'unavailable'} · ${numberLabel(watch.price_change_60s)} pts / 60s` : 'Waiting for fresh market data');
    setText('advisory-atr', live ? `${numberLabel(watch.observed_atr_14)} pts` : '—');
    setText('advisory-depth', live ? watch.depth_status || 'unavailable' : 'unavailable');
    const history = team && team.packet && team.packet.historical_context;
    setText('advisory-history', live && history && history.summary && ['available','partial'].includes(history.status)
      ? `${history.summary.bars} bars · ${history.status}` : 'unavailable');
    const opinion = team && team.status === 'completed' && team.proposal;
    setText('advisory-verdict', live && opinion ? (opinion.stance === 'no_proposal' ? 'WAIT' : opinion.stance.toUpperCase()) : live ? 'REVIEWING' : 'WAITING FOR DATA');
    setText('advisory-service', live ? (automatic.status === 'reviewing' ? 'Qwen reviewing · market monitoring active' : 'Monitoring · next review follows fresh data') : 'Live monitoring unavailable');
    setText('advisory-asof', live ? timeLabel(watch.as_of, false) : 'No fresh observation');
  }

  function renderAll() {
    renderSummary(); renderFrameControls(); renderNodes(); renderInspector();
    renderActivityMatrix(); renderTimeline(); renderSentiment(); renderResearch(); renderSupervision(); renderResearchTeam(); drawDeskChart(); drawThroughput();
  }

  function pulseNewRecords(records) {
    const sequences = asArray(records).map(record => Number(record.sequence)).filter(Number.isFinite);
    if (!sequences.length) return;
    const latest = Math.max(...sequences);
    if (model.lastSequence === null) { model.lastSequence = latest; return; }
    if (latest <= model.lastSequence) return;
    asArray(records).filter(record => Number(record.sequence) > model.lastSequence && record.task_id).forEach(record => {
      const kind = String(record.kind || '').toLowerCase();
      const match = recordNodeMappings.find(([needle]) => kind.includes(needle));
      if (!match) return;
      const button = document.querySelector(`[data-desk-node="${match[1]}"]`);
      if (!button) return;
      button.classList.remove('event-pulse');
      void button.offsetWidth;
      button.classList.add('event-pulse');
      if (model.neuronField) model.neuronField.flash(match[1], 'live', `${model.data && model.data.run_id || 'current'}:${record.sequence}`);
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

  async function refreshSupervision(force = false) {
    if (!masterVisible() || !supervisionIsLive()) { renderSupervision(); return; }
    const now = Date.now();
    if (model.supervisionLoading || (!force && now - model.lastSupervisionFetch < 15000)) return;
    model.supervisionLoading = true;
    const version = ++model.supervisionVersion;
    try {
      const response = await fetch('/api/supervision', {cache: 'no-store'});
      if (!response.ok) throw new Error('supervision_endpoint_unavailable');
      const data = await response.json();
      if (version !== model.supervisionVersion || !supervisionIsLive()) return;
      if (Number(data.schema_version) !== 1) throw new Error('unsupported_supervision_response');
      model.supervision = data;
      model.lastSupervisionFetch = now;
      model.supervisionFetchedAt = new Date().toISOString();
      renderSupervision(); renderNodes();
      if (model.selectedNode === 'supervisor' || model.selectedNode === 'research' || model.selectedNode === 'news') renderInspector();
    } catch (_) {
      if (version !== model.supervisionVersion || !supervisionIsLive()) return;
      model.supervision = {
        schema_version: 1, status: 'unavailable', controls_trading: false,
        configuration: {model_status: 'unavailable', news_status: 'unavailable'},
        jobs: [], news: {status: 'unavailable', documents: [], assessments: [], sources: []},
        proposals: [], reviews: [], budgets: {}, limitations: ['Local supervision endpoint unavailable.'],
      };
      model.lastSupervisionFetch = now;
      model.supervisionFetchedAt = new Date().toISOString();
      renderSupervision(); renderNodes();
      if (model.selectedNode === 'supervisor' || model.selectedNode === 'research' || model.selectedNode === 'news') renderInspector();
    } finally { model.supervisionLoading = false; }
  }

  async function refreshResearchTeam(force = false) {
    if (!masterVisible() || !teamIsCurrent()) { renderResearchTeam(); return; }
    const now = Date.now();
    if (model.teamLoading || (!force && now - model.lastTeamFetch < 2500)) return;
    model.teamLoading = true;
    const version = ++model.teamVersion;
    try {
      const response = await fetch('/api/research-team', {cache: 'no-store'});
      if (!response.ok) throw new Error('research_team_endpoint_unavailable');
      const data = await response.json();
      if (version !== model.teamVersion || !teamIsCurrent()) return;
      if (Number(data.schema_version) !== 1 || !['post_run_research', 'live_advisory'].includes(data.scope) || data.controls_trading !== false)
        throw new Error('invalid_research_team_response');
      model.researchTeam = data;
    } catch (_) {
      if (version !== model.teamVersion || !teamIsCurrent()) return;
      model.researchTeam = {schema_version: 1, status: 'unavailable', scope: 'post_run_research', controls_trading: false,
        packet: null, nodes: [], proposal: null, reason: 'Local research team endpoint unavailable.'};
    } finally {
      model.teamLoading = false;
      if (version === model.teamVersion && teamIsCurrent()) {
        model.lastTeamFetch = now;
        renderResearchTeam();
        if (model.selectedNode === 'supervisor' || model.selectedNode === 'research') renderInspector();
      }
    }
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
    refreshSupervision(force);
    refreshResearchTeam(force);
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
    model.playbackSession += 1;
    model.followLatest = false;
    model.playTimer = window.setInterval(() => {
      const currentFrames = asArray(model.data && model.data.frames);
      if (model.selectedIndex >= currentFrames.length - 1) { stopPlayback(); return; }
      selectFrame(model.selectedIndex + 1, false);
    }, 900);
    setText('desk-play', 'Pause playback');
  }

  function bindEvents() {
    const chartContainer = byId('desk-interactive-chart');
    if (chartContainer && window.PilotInteractiveChart) {
      model.interactiveChart = window.PilotInteractiveChart.create(chartContainer, {
        onReadout: text => setText('desk-chart-readout', text),
        onSelect: time => {
          // Only already-visible evidence may be selected from a candle.
          const frames = asOfFrames();
          const index = frames.findIndex(frame => window.PilotInteractiveChart.chartTime(frame.chart_bar_anchor) === time);
          if (index >= 0) { stopPlayback(); selectFrame(index, false); }
          else setText('desk-chart-readout', 'No agent frame was recorded for this candle in the visible evidence window.');
        },
      });
    }
    if (model.interactiveChart) {
      byId('desk-chart').hidden = true;
      chartContainer.hidden = false;
    } else {
      if (chartContainer) chartContainer.hidden = true;
      setText('desk-chart-readout', 'Interactive library unavailable · static recorded-chart fallback');
    }
    for (const [id, method] of [['desk-chart-fit', 'fit'], ['desk-chart-latest', 'latest']]) {
      const button = byId(id);
      if (button) { button.disabled = !model.interactiveChart; button.addEventListener('click', () => model.interactiveChart && model.interactiveChart[method]()); }
    }
    const fieldCanvas = byId('desk-neuron-field');
    const motionButton = byId('desk-motion');
    const activityLabel = byId('desk-field-activity');
    if (fieldCanvas && typeof window.createNeuronField === 'function') {
      model.neuronField = window.createNeuronField(fieldCanvas, {onActivity: mode => {
        if (!activityLabel) return;
        activityLabel.textContent = mode === 'playback' ? 'RECORDED PLAYBACK PULSE' : 'NEW ATTRIBUTED RECORD';
        activityLabel.dataset.mode = mode;
        if (model.fieldLabelTimer) window.clearTimeout(model.fieldLabelTimer);
        model.fieldLabelTimer = window.setTimeout(() => { activityLabel.textContent = 'AMBIENT TOPOLOGY · DECORATIVE'; delete activityLabel.dataset.mode; }, 1400);
      }});
      if (motionButton && model.neuronField && model.neuronField.isPaused()) { motionButton.textContent = 'Resume motion'; motionButton.setAttribute('aria-pressed', 'true'); }
    }
    if (!model.neuronField && motionButton) { motionButton.disabled = true; motionButton.textContent = 'Motion unavailable'; }
    if (motionButton) motionButton.addEventListener('click', () => {
      if (!model.neuronField) return;
      const paused = model.neuronField.setPaused(!model.neuronField.isPaused());
      motionButton.textContent = paused ? 'Resume motion' : 'Pause motion';
      motionButton.setAttribute('aria-pressed', String(paused));
    });
    document.querySelectorAll('[data-desk-node]').forEach(button => button.addEventListener('click', () => {
      model.selectedNode = button.dataset.deskNode; renderNodes(); renderInspector(); openInspector();
    }));
    byId('desk-inspector-close').addEventListener('click', closeInspector);
    byId('desk-inspector').addEventListener('keydown', event => {
      if (event.key === 'Escape') { event.preventDefault(); closeInspector(); }
    });
    byId('desk-run').addEventListener('change', event => {
      stopPlayback(); model.selectedRun = event.target.value; model.followLatest = true;
      model.supervisionVersion += 1;
      model.teamVersion += 1;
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
    window.addEventListener('resize', () => { if (masterVisible()) { drawDeskChart(); drawThroughput(); drawMonteCarlo(selectedResearch() && selectedResearch().monte_carlo); } });
    document.addEventListener('visibilitychange', () => { if (!document.hidden && masterVisible()) refreshDesk(true); });
    window.addEventListener('pagehide', event => { if (event.persisted) return; if (model.neuronField) model.neuronField.destroy(); if (model.interactiveChart) model.interactiveChart.destroy(); });
  }

  window.__deskEvidence = {evidenceBuckets, frameNodeStatus, journalPrefix, recordKind};
  window.activateMasterDesk = () => { if (model.neuronField) model.neuronField.setActive(true); renderAll(); refreshDesk(true); };
  window.suspendMasterDesk = () => { stopPlayback(); if (model.neuronField) model.neuronField.setActive(false); };
  bindEvents();
  renderAll();
  refreshDesk(true);
  window.setInterval(() => refreshDesk(false), 3000);
})();
