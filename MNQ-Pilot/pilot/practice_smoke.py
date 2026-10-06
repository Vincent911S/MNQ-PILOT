"""Isolated, locally approved one-entry Practice diagnostic, never a strategy.

Default CLI is read-only. Execution additionally requires an approved local
manifest and exact console consent. No existing broker guard is changed.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import argparse
import hashlib
import json
import os
from pathlib import Path
import time
import uuid

from .coverage_calendar import default_calendar
from .domain import trading_day
from .order_intents import utc, integer, text_id
from .practice_preflight import practice_account, collect_preflight
from .practice_smoke_feed import SmokeFeed, price
from .practice_smoke_readback import normalize_rows, summarize_closed
from .practice_readback_diagnostics import ReadbackValidationError, safe_rows
from .projectx import ProjectX, ProjectXError


ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / 'reports' / 'practice-certification'


@dataclass(frozen=True)
class Envelope:
    account_id: int
    account_name: str
    contract_id: str
    approved: bool = False

    def __post_init__(self):
        integer(self.account_id, 1)
        text_id(self.account_name)
        if self.contract_id != 'CON.F.US.MNQ.Z26' or type(self.approved) is not bool:
            raise ValueError('Envelope identity or approval invalid')

    def account(self, accounts):
        value = practice_account(accounts, self.account_id)
        if value['name'] != self.account_name:
            raise ValueError('Pinned Practice account name changed')
        return value

    def payload(self, ask, tag):
        ask = price(ask)
        if ask <= 10:
            raise ValueError('Bracket would have invalid price')
        text_id(tag)
        return {'accountId': self.account_id, 'contractId': self.contract_id,
                'type': 1, 'side': 0, 'size': 1, 'limitPrice': ask, 'customTag': tag,
                'stopLossBracket': {'ticks': -40, 'type': 4},
                'takeProfitBracket': {'ticks': 40, 'type': 1}}


class Journal:
    """Exclusive persistent reservation. Never removed/reset by this runner.

The M5 IntentStore is strategy-plan-specific; do not forge a continuation signal
to put a diagnostic through it. Reuse its identity/time validators, but keep this
one-shot journal separate. A crash (even pre-send) requires operator review.
"""
    def __init__(self, root, envelope):
        root = Path(root)
        root.mkdir(parents=True, exist_ok=True)
        self.path = root / f'smoke-account-{envelope.account_id}.jsonl'
        self.used = set()
        self.file = self.path.open('x', encoding='utf-8', newline='\n')
        try:
            self.append('reserved', account_id=envelope.account_id,
                        contract_id=envelope.contract_id, schema_version=1,
                        code_sha256={name: hashlib.sha256((ROOT / 'pilot' / name).read_bytes()).hexdigest()
                            for name in ('practice_smoke.py', 'practice_smoke_feed.py',
                                         'practice_smoke_readback.py', 'projectx.py',
                                         'practice_preflight.py', 'order_intents.py',
                                         'domain.py', 'coverage_calendar.py')})
        except BaseException:
            self.file.close()
            raise

    def append(self, event, **values):
        self.file.write(json.dumps({'event': event, 'at': datetime.now(timezone.utc).isoformat(),
                                    **values}, allow_nan=False) + '\n')
        self.file.flush()
        os.fsync(self.file.fileno())

    def intent(self, key, path, payload):
        if key in self.used:
            raise ValueError('Mutation already attempted; reconciliation required')
        self.used.add(key)
        self.append('mutation_intent', key=key, endpoint=path, payload=payload)

    def close(self):
        self.file.close()


class SmokeClient(ProjectX):
    """HTTP-boundary gate; inherited environment flags cannot enable writes."""
    def __init__(self, username, key, envelope):
        super().__init__(username, key)
        self.envelope = envelope
        self._ticket = None
        self.before_entry = None

    def verify_practice(self, account_id):
        raise ProjectXError('Use the isolated diagnostic approval path')

    def call(self, path, payload):
        if path in self.WRITE:
            raise ProjectXError('Direct broker mutations are disabled')
        return super().call(path, payload)

    def _request(self, path, payload):
        if path in self.WRITE:
            if self._ticket != (path, payload):
                raise ProjectXError('No one-use diagnostic transport permission')
            self._ticket = None
            if path == 'Order/place':
                if self.before_entry is None:
                    raise ProjectXError('Fresh entry check missing')
                self.before_entry(payload)
        elif path not in self.READ | {'Auth/loginKey'}:
            raise ProjectXError('Endpoint refused')
        return super()._request(path, payload)

    def mutate(self, journal, path, payload):
        if not self.envelope.approved or payload.get('accountId') != self.envelope.account_id:
            raise ProjectXError('Local account-pinned test approval required')
        if path == 'Order/place':
            if payload != self.envelope.payload(payload.get('limitPrice'), payload.get('customTag')):
                raise ValueError('Order exceeds approved envelope')
            key = 'entry'
        elif path == 'Order/cancel':
            integer(payload.get('orderId'), 1)
            if set(payload) != {'accountId', 'orderId'}:
                raise ValueError('Cancel payload invalid')
            key = 'cancel-' + str(payload['orderId'])
        elif path == 'Position/closeContract':
            if payload != {'accountId': self.envelope.account_id, 'contractId': self.envelope.contract_id}:
                raise ValueError('Close payload invalid')
            key = 'close'
        else:
            raise ProjectXError('Mutation outside smoke-test scope')
        with self.lock:
            journal.intent(key, path, payload)
            self._ticket = (path, dict(payload))
            self.practice_id = self.envelope.account_id
            try:
                result = super().call(path, payload)
                if (not isinstance(result, dict) or result.get('success') is not True
                        or result.get('errorCode', 0) != 0):
                    raise ProjectXError('Mutation not acknowledged')
                # Retain only bounded structured acknowledgement, no server prose.
                oid = result.get('orderId')
                journal.append('mutation_ack', key=key,
                               order_id=oid if type(oid) is int and oid > 0 else None, success=True)
                return result
            finally:
                self.practice_id = None
                self._ticket = None


def session_check(now, calendar=None):
    now = utc(now)
    calendar = calendar or default_calendar()
    session = calendar.session(trading_day(now))
    if not session.verified or not any(a <= now < b - timedelta(minutes=10) for a, b in session.intervals):
        raise ValueError('Session closed, near close, or calendar unverified')
    return calendar.digest


def read_snapshot(api, envelope, since, clock, *, allow_average_prices=False):
    started = utc(clock())
    result = {}
    endpoints = (('orders', 'Order/search', 'orders'), ('trades', 'Trade/search', 'trades'),
                 ('positions', 'Position/searchOpen', 'positions'), ('open', 'Order/searchOpen', 'orders'))
    for key, path, kind in endpoints:
        payload = {'accountId': envelope.account_id}
        if key in ('orders', 'trades'):
            payload.update(startTimestamp=since.isoformat(), endTimestamp=utc(clock()).isoformat())
        response = api.call(path, payload)
        if (not isinstance(response, dict) or response.get('success') is not True
                or response.get('errorCode', 0) != 0):
            raise ReadbackValidationError(path, 'response', 'Readback unsuccessful')
        rows = response.get(kind)
        try:
            result[key] = normalize_rows(rows, kind, envelope.account_id, envelope.contract_id,
                                         allow_average_prices=allow_average_prices)
        except ValueError as error:
            # Fixed local validator messages only. Transport exceptions bypass this
            # boundary and are still represented by class, never provider prose.
            raise ReadbackValidationError(path, 'normalization', str(error),
                safe_rows(rows, kind, envelope, set())) from None
        for row in result[key]:
            created = datetime.fromisoformat(row['creationTimestamp'])
            updated = datetime.fromisoformat(row.get('updateTimestamp', row['creationTimestamp']))
            if created < since or updated > utc(clock()) + timedelta(seconds=1):
                raise ReadbackValidationError(path, 'timestamp_window',
                    'Readback timestamp outside the test window', safe_rows(rows, kind, envelope, set()))
    accounts = api.accounts()  # Transport exceptions must not expose their text.
    try:
        result['account'] = envelope.account(accounts)
    except (ValueError, ProjectXError):
        raise ReadbackValidationError('Account/search', 'account_identity',
                                      'Bounded Practice account validation failed') from None
    if not 0 <= (utc(clock()) - started).total_seconds() <= 10:
        raise ReadbackValidationError('snapshot', 'duration', 'Readback too slow')
    return result


class SmokeRun:
    def __init__(self, api, envelope, journal, feed, *, clock=None, monotonic=None, sleep=None):
        self.api, self.envelope, self.journal, self.feed = api, envelope, journal, feed
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.monotonic, self.sleep = monotonic or time.monotonic, sleep or time.sleep
        self.tag = 'pilot-smoke-' + uuid.uuid4().hex
        self.parent_id = None
        self.protection_seen = False
        self.reasons = []

    def _mutate(self, path, **payload):
        return self.api.mutate(self.journal, path, {'accountId': self.envelope.account_id, **payload})

    def _parent(self, snapshot):
        matches = [o for o in snapshot['orders'] if o.get('customTag') == self.tag]
        if len(matches) != 1:
            raise ValueError('Parent identity not established')
        p = matches[0]
        if (p['id'] != self.parent_id or p['side'] != 0 or p['size'] != 1 or p['type'] != 1
                or p['limitPrice'] != self.limit_price or p['status'] == 0):
            raise ValueError('Parent identity or quantity mismatch')
        if p['fillVolume'] and (p['fillVolume'] != 1 or p['filledPrice'] > self.limit_price):
            raise ValueError('Entry fill violates limit or size')
        for row in snapshot['orders'] + snapshot['open']:
            if datetime.fromisoformat(row['creationTimestamp']) < self.since:
                raise ValueError('Order predates reserved test')
            if row['id'] == p['id']:
                continue
            if (row['side'] != 1 or row['size'] != 1 or row['type'] not in (1, 2, 4)
                    or (row['type'] == 2 and 'close' not in self.journal.used)):
                raise ValueError('Unexpected order in exclusively reserved account')
        positions = snapshot['positions']
        if len(positions) > 1 or any(v['type'] != 1 or v['size'] != 1 for v in positions):
            raise ValueError('Unexpected position; operator reconciliation required')
        if positions and p['fillVolume'] == 1 and positions[0]['averagePrice'] != p['filledPrice']:
            raise ValueError('Position and fill prices disagree')
        if p['status'] == 2 and any(o['id'] == p['id'] for o in snapshot['open']):
            raise ValueError('Parent terminal and open-order evidence conflict')
        return p

    def _protection(self, snapshot, parent):
        exits = [o for o in snapshot['open'] if o['id'] != parent['id']]
        stops = [o for o in exits if o['type'] == 4 and o['status'] == 1
                 and o['fillVolume'] == 0 and o['stopPrice'] == parent['filledPrice'] - 10]
        targets = [o for o in exits if o['type'] == 1 and o['status'] == 1
                   and o['fillVolume'] == 0 and o['limitPrice'] == parent['filledPrice'] + 10]
        good = len(exits) == 2 and len(stops) == len(targets) == 1
        if good:
            self.protection_seen = True
        return good

    def run(self):
        self.since = utc(self.clock()) - timedelta(seconds=2)
        # Recheck complete empty-account preflight after console consent and
        # reservation; the earlier interactive preview does not authorize a send.
        preflight = collect_preflight(self.api, self.envelope.account_id, self.clock)
        self.envelope.account([preflight['account']])
        if (preflight['status'] != 'READ_ONLY_PREFLIGHT_PASS'
                or preflight['contract']['id'] != self.envelope.contract_id):
            raise ValueError('Fresh preflight blocked')
        digest = session_check(self.clock())
        prices = self.feed.snapshot().checked(self.clock())
        self.limit_price = prices.ask
        start_balance = preflight['account']['balance']
        self.journal.append('pre_send', prices=prices.evidence(), calendar_digest=digest,
                            start_balance=start_balance, tag=self.tag)
        def before_entry(payload):
            session_check(self.clock())
            latest = self.feed.snapshot().checked(self.clock())
            if latest.ask != payload['limitPrice']:
                raise ValueError('Ask moved before dispatch; no chasing or resubmission')
        self.api.before_entry = before_entry
        started = self.monotonic()
        try:
            reply = self.api.mutate(self.journal, 'Order/place', self.envelope.payload(prices.ask, self.tag))
            integer(reply.get('orderId'), 1)
            self.parent_id = reply['orderId']
            result = self._observe(started, start_balance)
        except (Exception, KeyboardInterrupt) as error:
            # No compensating mutation after uncertain transport/readback.
            # Native protection is deliberately retained; observe only.
            self.journal.append('halted', error_type=type(error).__name__,
                                status='REVIEW_REQUIRED', native_protection_retained=True)
            for _ in range(3):
                try:
                    self.journal.append('halt_readback', snapshot=read_snapshot(
                        self.api, self.envelope, self.since, self.clock))
                except Exception:
                    break
                self.sleep(1)
            result = {'status': 'REVIEW_REQUIRED', 'reasons': ['HALTED_RECONCILE_WITHOUT_RESENDING']}
        self.journal.append('result', result=result, certified=False)
        self.api.before_entry = None
        return result

    def _observe(self, started, start_balance):
        first_fill = None
        flat_reads = 0
        final_since = None
        while self.monotonic() - started < 100:
            s = read_snapshot(self.api, self.envelope, self.since, self.clock)
            self.journal.append('readback', snapshot=s)
            p = self._parent(s)
            if s['positions'] or s['open']:
                flat_reads, final_since = 0, None
            now = self.monotonic()
            try:
                observed = self.feed.snapshot().checked(self.clock())
                self.journal.append('market', prices=observed.evidence())
                session_check(self.clock())
            except ValueError:
                if 'STALE_OR_CLOSED_MARKET' not in self.reasons:
                    self.reasons.append('STALE_OR_CLOSED_MARKET')
            filled = p['status'] == 2 and p['fillVolume'] == 1
            terminal = p['status'] in (2, 3, 4, 5)
            if filled and first_fill is None:
                first_fill = now
            if not terminal:
                if now - started >= 15 or self.reasons:
                    key = 'cancel-' + str(p['id'])
                    if key not in self.journal.used:
                        self._mutate('Order/cancel', orderId=p['id'])
            elif filled and s['positions']:
                if not self._protection(s, p) and 'NATIVE_PROTECTION_NOT_VERIFIED' not in self.reasons:
                    self.reasons.append('NATIVE_PROTECTION_NOT_VERIFIED')
                if (now - first_fill >= 30 or self.reasons) and 'close' not in self.journal.used:
                    # Fresh terminal parent + expected single position. Brackets
                    # stay at broker during close; a race is never auto-retried.
                    self._mutate('Position/closeContract', contractId=self.envelope.contract_id)
            elif terminal and not s['positions']:
                # Empty positions alone is not terminal-exit evidence.
                exits = [o for o in s['orders'] if o['id'] != p['id'] and o['status'] == 2]
                exit_confirmed = (len(exits) == 1 and exits[0]['side'] == 1
                                  and exits[0]['fillVolume'] == 1)
                no_fill = p['fillVolume'] == 0 and p['status'] in (3, 4, 5)
                if no_fill or exit_confirmed:
                    if any(o['id'] == p['id'] for o in s['open']):
                        self.sleep(1)
                        continue
                    for order in s['open']:
                        # Only validated test-shaped exits in this exclusively
                        # reserved, initially empty account; no other instruments.
                        key = 'cancel-' + str(order['id'])
                        if key not in self.journal.used:
                            self._mutate('Order/cancel', orderId=order['id'])
                    if not s['open']:
                        flat_reads += 1
                        if final_since is None:
                            final_since = now
                        if flat_reads >= 2:
                            result = summarize_closed(s['orders'], s['trades'], self.parent_id,
                                self.limit_price, start_balance, s['account']['balance'], self.protection_seen)
                            # Allow eventual history/balance settlement, without
                            # claiming empty REST reads are atomic snapshots.
                            if result['status'] != 'REVIEW_REQUIRED' or now - final_since >= 10:
                                if self.reasons:
                                    result['status'] = 'REVIEW_REQUIRED'
                                    result['reasons'] = list(result.get('reasons', [])) + self.reasons
                                result['flat_reads'] = flat_reads
                                result['protection_attribution'] = 'exclusive_account_shape_and_price; not provider parent-link proof'
                                return result
                    else:
                        flat_reads = 0
                else:
                    flat_reads = 0
            else:
                flat_reads = 0
            self.sleep(1)
        return {'status': 'REVIEW_REQUIRED', 'reasons': ['OBSERVATION_TIMEOUT'],
                'native_protection_retained': True}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args(argv)
    journal = feed = None
    stage = 'local_manifest'
    try:
        manifest = json.loads((REPORTS / 'smoke-manifest.json').read_text(encoding='utf-8'))
        envelope = Envelope(**manifest)
        if args.execute and not envelope.approved:
            raise ValueError('Exact test envelope approval has not been recorded locally')
        stage = 'local_credentials'
        from .credentials import collect_credentials
        username, key = collect_credentials()
        api = SmokeClient(username, key, envelope)
        del username, key
        stage = 'account_preflight'
        preflight = collect_preflight(api, envelope.account_id)
        envelope.account([preflight['account']])
        if preflight['status'] != 'READ_ONLY_PREFLIGHT_PASS' or preflight['contract']['id'] != envelope.contract_id:
            raise ValueError('Account preflight blocked')
        stage = 'session_calendar'
        session_check(datetime.now(timezone.utc))
        print('Account:', envelope.account_id, envelope.account_name)
        print('MNQZ6: BUY 1 limit at fresh ask; native stop/target 40 ticks each.')
        print('USD 20 nominal stop risk PLUS fees/slippage; not a guaranteed loss cap.')
        print('15s entry expiry; 30s holding target; API delays/uncertainty can exceed these.')
        print('No retries. Keep this account exclusive; no browser/manual/copy-trading orders.')
        print('Ctrl+C halts the test; uncertain state retains protection and requires manual inspection.')
        if args.execute:
            phrase = f'APPROVE ONE MNQ {envelope.account_id}'
            print('Auto OCO Brackets and session/news calendar must be reviewed before continuing.')
            if input('Type ' + phrase + ' to confirm this exact test: ').strip() != phrase:
                raise ValueError('Local test confirmation not supplied')
            stage = 'exclusive_reservation'
            journal = Journal(REPORTS, envelope)
        stage = 'market_quote_and_trade'
        feed = SmokeFeed(api, envelope.contract_id)
        feed.start()
        deadline = time.monotonic() + 20
        while True:
            try:
                prices = feed.snapshot()
                break
            except ValueError:
                if feed.fault or time.monotonic() >= deadline:
                    raise ValueError('Fresh bid/ask/trade check failed')
                time.sleep(.1)
        print('Validated bid/ask/trade:', prices.bid, prices.ask, prices.trade)
        if not args.execute:
            path = REPORTS / f'smoke-preview-{uuid.uuid4().hex}.json'
            with path.open('x', encoding='utf-8') as output:
                json.dump({'status': 'READ_ONLY_PREVIEW_PASS', 'account_id': envelope.account_id,
                           'contract_id': envelope.contract_id, 'prices': prices.evidence(),
                           'captured_at': datetime.now(timezone.utc).isoformat(),
                           'order_permission': False, 'certified': False}, output, indent=2)
            print('READ-ONLY PREVIEW COMPLETE. No order permission enabled.')
            print('Evidence:', path)
            return 0
        stage = 'single_order_test'
        result = SmokeRun(api, envelope, journal, feed).run()
        print('Test result:', result['status'])
        print('Evidence:', journal.path)
        if result['status'] == 'REVIEW_REQUIRED':
            print('Inspect TopstepX orders/positions immediately. Do not rerun or delete the journal.')
        return 0 if result['status'] == 'PASS' else 1
    except (Exception, KeyboardInterrupt) as exc:
        print('Diagnostic stopped at', stage, ':', type(exc).__name__, '(private details withheld).')
        REPORTS.mkdir(parents=True, exist_ok=True)
        path = REPORTS / f'smoke-blocked-{uuid.uuid4().hex}.json'
        with path.open('x', encoding='utf-8') as output:
            json.dump({'status': 'BLOCKED', 'stage': stage, 'error_type': type(exc).__name__,
                       'captured_at': datetime.now(timezone.utc).isoformat(),
                       'order_attempt_possible': journal is not None and 'entry' in journal.used,
                       'market': feed.diagnostics() if feed else None,
                       'certified': False}, output, indent=2)
        print('Diagnostic:', path)
        if journal:
            print('Reservation retained:', journal.path)
            print('Inspect the account; do not assume it is flat or restart the test.')
        return 1
    finally:
        if feed:
            feed.stop()
        if journal:
            journal.close()


if __name__ == '__main__':
    raise SystemExit(main())
