"""Practice-only OHLCV bootstrap. Historical/catch-up data never dispatch orders."""
from dataclasses import asdict
from datetime import timedelta
import queue

from .domain import stamp
from .practice_policy import PracticeFault


def apply_warmup(run, context, buffered):
    """Install features before handing control back to the normal fresh-tick path."""
    seam = stamp(context.seam)
    if context.contract_id != run.policy.contract_id:
        raise PracticeFault('Historical contract identity mismatch')
    run.market = run.new_market(run.clock())
    run.last_event = buffered[-1] if buffered else None
    if context.status not in ('ready', 'partial') or not context.rows:
        return 0, 'NO_USABLE_HISTORY'
    if not buffered or buffered[0].timestamp >= seam:
        return 0, 'LIVE_DID_NOT_COVER_SEAM'
    previous = None
    for event in buffered:
        age = (event.received_at - event.timestamp).total_seconds()
        if (event.contract_id != run.policy.contract_id or
                event.connection_id != buffered[0].connection_id or not -1 <= age <= 2):
            return 0, 'BOOTSTRAP_IDENTITY_OR_PROVIDER_TIME'
        if previous:
            gap = (event.timestamp - previous.timestamp).total_seconds()
            if event.sequence <= previous.sequence or gap < 0 or (event.timestamp >= seam and gap > 10):
                return 0, 'BOOTSTRAP_CONTINUITY_BREAK'
        previous = event
    # Require a completed, contiguous tail, even if the caller bypassed downloader.
    expected = seam
    for bar in reversed(context.rows):
        at = stamp(bar.timestamp)
        if at + timedelta(minutes=1) != expected:
            raise PracticeFault('Historical warmup seam or continuity invalid')
        expected = at
    market = run.new_market(seam)
    for bar in context.rows:
        market.features.append_bar(bar)
    seeded = len(market.features.bars)
    market.seeded_minutes = seeded
    for event in buffered:
        if event.timestamp < seam:
            continue  # Already represented by a complete provider OHLCV candle.
        market.receipt = max(event.timestamp, event.received_at)
        market.identity = event.metadata()
        market.update(event.to_print())
    # No historical or catch-up decision may survive into the live entry path.
    market.observation = None
    market.observations.clear()
    market.closed_batch = False
    run.market = market
    return seeded, None


def warm_start_run(run):
    from .practice_warmup import load_practice_warmup
    buffered = []
    run.phase = 'historical_warmup'
    run.warm_start = {'status': 'loading', 'reason': None, 'seeded_minutes': 0}
    next_publish = run.monotonic()

    def pump():
        nonlocal next_publish
        for _ in range(run.feed.events.qsize()):
            try:
                event = run.feed.events.get_nowait()
            except queue.Empty:
                break
            if (event.sequence <= run.sequence or event.contract_id != run.policy.contract_id or
                    (run.connection_id is not None and event.connection_id != run.connection_id)):
                raise PracticeFault('Bootstrap trade identity invalid')
            run.sequence, run.connection_id = event.sequence, event.connection_id
            run.journal.receipt({'identity': event.metadata(), 'processed_at': run.clock().isoformat(),
                                 'processing_mode': 'startup_no_entries'})
            if len(buffered) >= 200000:
                raise PracticeFault('Bootstrap trade buffer capacity exceeded')
            buffered.append(event)
        if run.feed.fault:
            raise PracticeFault('Bootstrap market connection fault')
        if run.monotonic() >= next_publish:
            run.publish()
            next_publish = run.monotonic() + 2

    # Establish live coverage before choosing the future handoff seam.
    deadline = run.monotonic() + 20
    while not buffered and run.monotonic() < deadline:
        pump()
        if run.feed.stop_event.wait(.1):
            raise PracticeFault('Bootstrap cancelled')
    if not buffered:
        run.warm_start = {'status': 'unavailable', 'reason': 'NO_LIVE_SEAM_COVERAGE', 'seeded_minutes': 0}
        run.event('historical_warmup', **run.warm_start)
        return
    context = load_practice_warmup(run.api, {'id': run.policy.contract_id}, run.journal.path,
        run.feed.stop_event, feed=run.feed, clock=run.clock, monotonic=run.monotonic, on_wait=pump)
    pump()
    seeded, reason = apply_warmup(run, context, buffered)
    run.warm_start = {'status': context.status if seeded else 'unavailable',
        'reason': reason or context.failure_reason, 'seeded_minutes': seeded,
        'seam': stamp(context.seam).isoformat(), 'buffered_receipts': len(buffered),
        'provenance_status': context.provenance_status}
    run.event('historical_warmup', **run.warm_start,
              archive_manifest=[asdict(item) for item in context.archive_manifest])
    run.phase = 'observing' if run.feature_progress()['history_ready'] else 'warmup'
