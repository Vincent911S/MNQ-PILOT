'use strict';
// Presentation adapter only. All prices and decisions come from the selected source.
(() => {
  const finite = value => value !== null && value !== undefined && value !== '' &&
    typeof value !== 'boolean' && Number.isFinite(Number(value));
  function chartTime(value) {
    if (typeof value === 'number' && Number.isFinite(value) && value > 0)
      return Math.floor(value > 1e12 ? value / 1000 : value);
    if (typeof value !== 'string' || !/(Z|[+-]\d\d:\d\d)$/i.test(value)) return null;
    const parsed = Date.parse(value);
    return Number.isFinite(parsed) ? Math.floor(parsed / 1000) : null;
  }
  function prepare(bars) {
    const candles = [], volumes = [], seen = new Set();
    if (!Array.isArray(bars) || bars.length > 5000) return {error: 'Chart input exceeds its supported window.'};
    for (const bar of bars) {
      const time = chartTime(bar && bar.timestamp);
      if (!bar || time === null || !['open', 'high', 'low', 'close'].every(key => finite(bar[key])))
        return {error: 'Chart unavailable: invalid price or timezone-qualified timestamp.'};
      const candle = {time, open: Number(bar.open), high: Number(bar.high), low: Number(bar.low), close: Number(bar.close)};
      if (candle.high < Math.max(candle.open, candle.close, candle.low) || candle.low > Math.min(candle.open, candle.close))
        return {error: 'Chart unavailable: inconsistent OHLC values.'};
      if (seen.has(time)) return {error: 'Chart unavailable: duplicate bar timestamps.'};
      seen.add(time); candles.push(candle);
      if (finite(bar.volume) && Number(bar.volume) >= 0) volumes.push({time, value: Number(bar.volume),
        color: candle.close >= candle.open ? '#39d8bd66' : '#ff648b66'});
    }
    candles.sort((a,b) => a.time-b.time); volumes.sort((a,b) => a.time-b.time);
    return {candles, volumes};
  }
  function create(container, {onSelect = () => {}, onReadout = () => {}} = {}) {
    const L = window.LightweightCharts;
    if (!container || !L) return null;
    let chart;
    try {
      chart = L.createChart(container, {
        autoSize: true, layout: {background: {type: 'solid', color: '#0c131c'}, textColor: '#9eb2c9', attributionLogo: true},
        grid: {vertLines: {color: '#182636'}, horzLines: {color: '#182636'}},
        rightPriceScale: {borderColor: '#2a3d50', scaleMargins: {top: .12, bottom: .26}},
        timeScale: {timeVisible: true, secondsVisible: false, borderColor: '#2a3d50', rightOffset: 3},
        crosshair: {mode: L.CrosshairMode.Normal},
        localization: {timeFormatter: time => new Date(Number(time)*1000).toISOString().replace('T',' ').replace('.000Z',' UTC')},
        handleScroll: {mouseWheel: true, pressedMouseMove: true, horzTouchDrag: true, vertTouchDrag: false},
        handleScale: {axisPressedMouseMove: true, mouseWheel: true, pinch: true},
      });
    } catch (_) { if (chart) chart.remove(); return null; }
    const candles = chart.addSeries(L.CandlestickSeries, {upColor: '#39d8bd', downColor: '#ff648b',
      borderVisible: false, wickUpColor: '#39d8bd', wickDownColor: '#ff648b',
      priceFormat: {type: 'price', precision: 2, minMove: .25}});
    const volume = chart.addSeries(L.HistogramSeries, {priceScaleId: '', priceFormat: {type: 'volume'}, lastValueVisible: false, priceLineVisible: false});
    volume.priceScale().applyOptions({scaleMargins: {top: .8, bottom: 0}});
    const markers = L.createSeriesMarkers(candles, []);
    let key = null, signature = null, loaded = false, disposed = false;
    let knownTimes = new Set();
    const select = event => { if (!disposed && knownTimes.has(event.time)) onSelect(event.time); };
    const hover = event => {
      const c = event.seriesData && event.seriesData.get(candles);
      const v = event.seriesData && event.seriesData.get(volume);
      onReadout(c && finite(c.close) ? `${new Date(Number(event.time)*1000).toISOString().slice(0,16).replace('T',' ')} UTC · O ${c.open.toFixed(2)} H ${c.high.toFixed(2)} L ${c.low.toFixed(2)} C ${c.close.toFixed(2)} · Vol ${v ? v.value : 'unavailable'}` : 'Drag to pan · scroll or pinch to zoom · click a candle to inspect recorded evidence');
    };
    chart.subscribeClick(select); chart.subscribeCrosshairMove(hover);
    return {
      setSource({bars, identity, anchor, decision}) {
        if (disposed) return {error: 'Chart closed.'};
        const data = prepare(bars);
        const changed = key !== identity;
        key = identity;
        if (data.error) {
          candles.setData([]); volume.setData([]); markers.setMarkers([]);
          knownTimes.clear(); signature = null; loaded = false; onReadout(data.error); return data;
        }
        const next = JSON.stringify(data);
        if (changed || signature !== next) {
          // Preserve the user's absolute visible time range across rolling windows.
          const range = !changed && loaded ? chart.timeScale().getVisibleRange() : null;
          candles.setData(data.candles); volume.setData(data.volumes);
          knownTimes = new Set(data.candles.map(bar => bar.time));
          if (data.candles.length) {
            if (range) chart.timeScale().setVisibleRange(range);
            else chart.timeScale().fitContent();
          }
          signature = next; loaded = data.candles.length > 0;
          hover({});
        }
        const at = chartTime(anchor);
        markers.setMarkers(decision && knownTimes.has(at) ? [{time: at, position: 'aboveBar', color: '#ffd16c', shape: 'circle', text: 'Shadow decision'}] : []);
        return {count: data.candles.length};
      },
      fit() { if (!disposed && loaded) chart.timeScale().fitContent(); },
      latest() { if (!disposed && loaded) chart.timeScale().scrollToRealTime(); },
      destroy() {
        if (disposed) return;
        disposed = true; chart.unsubscribeClick(select); chart.unsubscribeCrosshairMove(hover);
        markers.detach(); chart.remove(); knownTimes.clear();
      },
    };
  }
  window.PilotInteractiveChart = {create, prepare, chartTime};
})();
