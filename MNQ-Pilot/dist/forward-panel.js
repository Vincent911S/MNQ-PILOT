'use strict';
(() => {
  const byId = id => document.getElementById(id);
  const names = {opening_breakout: 'Opening breakout', opening_reversal: 'Opening reversal',
    channel_breakout: 'Channel breakout', ema_pullback: 'EMA pullback',
    vwap_reversion: 'VWAP reversion', band_reversion: 'Band reversion'};
  let snapshot = null, selected = null, busy = false, request = 0, runsKey = '';
  const finite = value => typeof value === 'number' && Number.isFinite(value);
  const money = value => finite(value) ? `${value < 0 ? '−' : value > 0 ? '+' : ''}$${Math.abs(value).toFixed(2)}` : '—';
  const label = row => names[row.variant.family] || row.variant.family;
  const node = (tag, text, className) => {
    const element = document.createElement(tag);
    if (text !== undefined) element.textContent = text;
    if (className) element.className = className;
    return element;
  };
  function tone(row, stale) {
    return stale || row.censored || !finite(row.marked_net) ? 'unavailable'
      : row.marked_net > 0 ? 'profit' : row.marked_net < 0 ? 'loss' : 'neutral';
  }
  function detail(row) {
    const host = byId('forward-detail'); host.replaceChildren();
    if (!row) { host.append(node('p', 'Select a candidate tile.', 'muted')); return; }
    byId('forward-detail-title').textContent = label(row);
    const spec = row.variant, position = row.open_position;
    const facts = [
      ['Candidate', row.variant_id], ['Direction', spec.direction],
      ['Parameters', `Lookback ${spec.lookback} · buffer ${spec.buffer} · stop ${spec.stop_atr} ATR · ${spec.reward_risk} R`],
      ['Closed net', money(row.closed_net)], ['Open net estimate', money(row.open_net_estimate)],
      ['Observed evidence', `${row.feature_bars ?? '—'} completed feature bars · ${row.observation_count} hypotheses · ${row.decision_count} decisions`],
      ['Position', position ? `${position.side === 1 ? 'LONG' : 'SHORT'} ${position.remaining} MNQ · entry ${position.entry} · stop ${position.stop}` : 'No open paper position'],
      ['Targets', position ? position.targets.map(t => `${t.price} (${t.quantity})`).join(' / ') : '—'],
      ['State', row.censored ? `CENSORED: ${row.censor_reason || 'incomplete evidence'}; no valid marked P&L` : row.pending ? 'Pending simulated entry' : 'Observing · no readiness inferred from bar count'],
    ];
    if (row.last_decision.length) facts.push(['Latest decision', row.last_decision.map(d => `${d.status || ''}: ${d.reason || ''}`).join(' ')]);
    for (const [key, value] of facts) {
      const line = node('div', undefined, 'forward-fact');
      line.append(node('span', key), node('strong', String(value))); host.append(line);
    }
    if (row.censored) host.append(node('p', 'Closed net is partial evidence only. The open path is excluded from scoring.', 'muted small'));
  }
  function render(data) {
    snapshot = data;
    const rows = Array.isArray(data.candidates) ? data.candidates : [];
    const stale = data.status === 'stale' || data.status === 'unavailable';
    byId('forward-health').textContent = data.status.replaceAll('_', ' ').toUpperCase();
    byId('forward-scope').textContent = `${data.paper_session === 'all' ? 'EXTENDED SESSION' : data.paper_session === 'ny' ? 'NY BASELINE' : 'FORWARD PAPER'} · ${rows.length} separate candidate accounts · NOT a portfolio · NO BROKER ORDERS`;
    byId('forward-meta').textContent = data.snapshot_at
      ? `${data.contract?.name || 'MNQ'} · ${data.accepted_prints ?? '—'} observed prints · snapshot ${new Date(data.snapshot_at).toLocaleTimeString()} (${Math.round(data.snapshot_age_seconds)}s ago) · ${data.stop_reason || 'collector snapshots every 30s; display checks every 5s'}`
      : 'Waiting for a valid collector snapshot. No profits or trades are inferred.';
    const signature = JSON.stringify(data.runs || []);
    if (signature !== runsKey) {
      runsKey = signature;
      const picker = byId('forward-run'), previous = picker.value;
      picker.replaceChildren(); const latest = node('option', 'Latest run'); latest.value = ''; picker.append(latest);
      for (const run of data.runs || []) { const option = node('option', run); option.value = run; picker.append(option); }
      picker.value = previous;
    }
    if (!rows.some(row => row.variant_id === selected)) selected = rows[0]?.variant_id || null;
    const grid = byId('forward-grid'); grid.replaceChildren();
    if (!rows.length) grid.append(node('p', data.error || 'No forward candidate snapshot yet.', 'muted'));
    for (const row of rows) {
      const tile = node('button', undefined, `forward-tile ${tone(row, stale)}${row.variant_id === selected ? ' selected' : ''}`);
      tile.type = 'button'; tile.setAttribute('aria-pressed', String(row.variant_id === selected));
      tile.setAttribute('aria-label', `${label(row)}, ${row.variant.direction}, ${row.variant.reward_risk} R, marked paper P&L ${money(row.marked_net)}${stale ? ', stale snapshot' : ''}`);
      tile.append(node('span', label(row), 'forward-family'), node('small', `${row.variant.direction.toUpperCase()} · ${row.variant.lookback} bars · ${row.variant.reward_risk} R`),
        node('small', `${row.variant_id.slice(0, 6)} · buffer ${row.variant.buffer} · stop ${row.variant.stop_atr} ATR`),
        node('strong', money(row.marked_net), 'forward-pnl'),
        node('span', row.censored ? 'CENSORED' : stale ? 'STALE SNAPSHOT' : `${row.trade_count} closed · ${row.open_position ? 'POSITION OPEN' : row.pending ? 'ENTRY PENDING' : 'NO POSITION'}`, 'forward-tile-state'));
      tile.addEventListener('click', () => { selected = row.variant_id; render(snapshot); });
      grid.append(tile);
    }
    detail(rows.find(row => row.variant_id === selected));
    const host = byId('forward-trades'); host.replaceChildren();
    const trades = rows.flatMap(row => row.trades.map(trade => ({...trade, candidate: row})))
      .sort((a, b) => String(b.closed).localeCompare(String(a.closed))).slice(0, 24);
    if (!trades.length) host.append(node('p', 'No completed simulated trades in this run yet. Warmup does not guarantee a signal.', 'muted'));
    for (const trade of trades) {
      const item = node('div', undefined, 'forward-trade');
      item.append(node('span', `${label(trade.candidate)} · ${trade.candidate.variant.reward_risk} R`),
        node('small', `${trade.side === 1 ? 'LONG' : 'SHORT'} ${trade.quantity} · entry ${trade.entry} · ${new Date(trade.closed).toLocaleTimeString()}`),
        node('strong', money(trade.net), finite(trade.net) && trade.net < 0 ? 'forward-negative' : finite(trade.net) && trade.net > 0 ? 'forward-positive' : ''));
      host.append(item);
    }
  }
  async function refresh(force = false) {
    if (busy || (!force && (document.hidden || !byId('master')?.classList.contains('active')))) return;
    busy = true; const version = ++request;
    try {
      const run = byId('forward-run').value;
      const response = await fetch('/api/forward-paper' + (run ? '?run=' + encodeURIComponent(run) : ''), {cache: 'no-store'});
      if (!response.ok) throw new Error('Forward view unavailable');
      const data = await response.json();
      if (data.schema_version !== 1) throw new Error('Unsupported forward snapshot');
      if (version === request) render(data);
    } catch (_) {
      if (version === request) render({status: 'unavailable', candidates: [], runs: [], error: 'Forward view unavailable. Collector operation is separate; no trades are inferred.'});
    } finally { busy = false; }
  }
  window.__forwardView = {money, tone};
  byId('forward-run').addEventListener('change', () => { request++; busy = false; selected = null; refresh(true); });
  refresh(true); window.setInterval(refresh, 5000);
})();
