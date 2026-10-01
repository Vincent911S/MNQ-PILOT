from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import json
import unittest

from pilot.practice_smoke import Envelope, Journal, SmokeClient, SmokeRun, read_snapshot, session_check
from pilot.practice_smoke_feed import Prices, SmokeFeed
from pilot.projectx import ProjectX, ProjectXError, UncertainOrder


NOW = datetime(2026, 10, 1, 1, 0, tzinfo=timezone.utc)
CONTRACT = 'CON.F.US.MNQ.Z26'
ENV = Envelope(123, 'PRAC-V2-123-456', CONTRACT, True)
ACCOUNT = {'id': 123, 'name': ENV.account_name, 'balance': 150000., 'simulated': True, 'canTrade': True}


def order(identity, side=0, kind=1, status=2, fill=1, filled=23000., limit=23000., stop=None):
    return {'id': identity, 'accountId': 123, 'contractId': CONTRACT,
            'creationTimestamp': NOW.isoformat(), 'updateTimestamp': NOW.isoformat(),
            'side': side, 'type': kind, 'status': status, 'size': 1, 'fillVolume': fill,
            'filledPrice': filled, 'limitPrice': limit, 'stopPrice': stop, 'customTag': 'test'}


def snapshot(*, filled=True, position=True, protection=True, flat=False):
    parent = order(10, status=2 if filled else 1, fill=int(filled), filled=23000. if filled else None)
    stop = order(11, 1, 4, 1, 0, None, None, 22990.)
    target = order(12, 1, 1, 1, 0, None, 23010.)
    for row in (stop, target):
        row['customTag'] = None
    orders = [parent, stop, target] if filled else [parent]
    opens = [stop, target] if filled and protection else []
    if not filled:
        opens = [parent]
    positions = [{'id': 20, 'accountId': 123, 'contractId': CONTRACT,
                  'creationTimestamp': NOW.isoformat(), 'type': 1, 'size': 1, 'averagePrice': 23000.}] if position else []
    trades = []
    balance = 150000.
    if flat:
        positions, opens = [], []
        stop.update(status=3)
        target.update(status=2, fillVolume=1, filledPrice=23010.)
        for ident, oid, side, px, pnl in ((30, 10, 0, 23000., None), (31, 12, 1, 23010., 20.)):
            trades.append({'id': ident, 'orderId': oid, 'accountId': 123, 'contractId': CONTRACT,
                'creationTimestamp': NOW.isoformat(), 'side': side, 'size': 1, 'price': px,
                'fees': 1., 'profitAndLoss': pnl, 'voided': False})
        balance += 18.
    return {'orders': orders, 'open': opens, 'positions': positions, 'trades': trades,
            'account': {**ACCOUNT, 'balance': balance}}


class TransportTests(unittest.TestCase):
    def test_long_stop_ticks_are_negative_without_changing_distance(self):
        payload = ENV.payload(23000., 'test')
        self.assertEqual(payload['stopLossBracket'], {'ticks': -40, 'type': 4})
        self.assertEqual(payload['takeProfitBracket'], {'ticks': 40, 'type': 1})
        self.assertEqual(payload['limitPrice'] + payload['stopLossBracket']['ticks'] * .25, 22990.)

    def test_previous_positive_stop_payload_is_refused_before_send(self):
        client = SmokeClient('local', 'local', ENV)
        payload = ENV.payload(23000., 'test')
        payload['stopLossBracket']['ticks'] = 40
        with patch.object(ProjectX, '_request') as request:
            with self.assertRaises(ValueError):
                client.mutate(None, 'Order/place', payload)
            request.assert_not_called()

    def test_transport_direct_paths_and_inherited_flags_do_not_enable_writes(self):
        client = SmokeClient('local', 'local', ENV)
        client.practice_id = 123
        for method in (client.call, client._request):
            with self.assertRaises(ProjectXError):
                method('Order/place', ENV.payload(23000., 'test'))
        with self.assertRaises(ProjectXError):
            client.verify_practice(123)

    def test_envelope_cannot_change_account_contract_size_or_brackets(self):
        with TemporaryDirectory() as tmp, JournalContext(tmp) as journal:
            client = SmokeClient('local', 'local', ENV)
            for key, value in (('accountId', 999), ('size', 2), ('contractId', 'wrong'),
                               ('stopLossBracket', {'ticks': 2000, 'type': 4})):
                payload = ENV.payload(23000., 'test')
                payload[key] = value
                with self.assertRaises((ValueError, ProjectXError)):
                    client.mutate(journal, 'Order/place', payload)
            self.assertEqual(journal.used, set())

    def test_unapproved_manifest_cannot_write(self):
        client = SmokeClient('local', 'local', Envelope(123, ENV.account_name, CONTRACT))
        with self.assertRaises(ProjectXError):
            client.mutate(None, 'Order/place', ENV.payload(23000., 'test'))

    def test_intent_precedes_send_and_uncertain_send_cannot_repeat(self):
        with TemporaryDirectory() as tmp, JournalContext(tmp) as journal:
            client = SmokeClient('local', 'local', ENV)
            client.token, client.token_time = 'local', 1e20
            client.before_entry = lambda payload: None
            def fail(path, payload):
                self.assertIn('mutation_intent', journal.path.read_text())
                raise UncertainOrder('uncertain')
            with patch.object(ProjectX, '_request', side_effect=fail) as request:
                with self.assertRaises(UncertainOrder):
                    client.mutate(journal, 'Order/place', ENV.payload(23000., 'test'))
                with self.assertRaises(ValueError):
                    client.mutate(journal, 'Order/place', ENV.payload(23000., 'test'))
                self.assertEqual(request.call_count, 1)
            self.assertIsNone(client.practice_id)
            self.assertIsNone(client._ticket)

    def test_rejected_ack_with_order_id_is_not_success(self):
        with TemporaryDirectory() as tmp, JournalContext(tmp) as journal:
            client = SmokeClient('local', 'local', ENV)
            client.token, client.token_time = 'local', 1e20
            client.before_entry = lambda payload: None
            with patch.object(ProjectX, '_request', return_value={'success': False, 'errorCode': 2, 'orderId': 999}):
                with self.assertRaises(ProjectXError):
                    client.mutate(journal, 'Order/place', ENV.payload(23000., 'test'))

    def test_freshness_rechecked_at_http_boundary(self):
        with TemporaryDirectory() as tmp, JournalContext(tmp) as journal:
            client = SmokeClient('local', 'local', ENV)
            client.token, client.token_time = 'local', 1e20
            def stale(payload):
                raise ValueError('stale')
            client.before_entry = stale
            with patch.object(ProjectX, '_request') as request:
                with self.assertRaises(ValueError):
                    client.mutate(journal, 'Order/place', ENV.payload(23000., 'test'))
                request.assert_not_called()

    def test_reservation_survives_close_and_blocks_restart(self):
        with TemporaryDirectory() as tmp:
            first = Journal(tmp, ENV)
            with self.assertRaises(FileExistsError):
                Journal(tmp, ENV)
            first.close()
            with self.assertRaises(FileExistsError):
                Journal(tmp, ENV)

    def test_journal_failure_prevents_transport(self):
        with TemporaryDirectory() as tmp, JournalContext(tmp) as journal:
            client = SmokeClient('local', 'local', ENV)
            with patch.object(journal, 'append', side_effect=OSError), patch.object(ProjectX, '_request') as request:
                with self.assertRaises(OSError):
                    client.mutate(journal, 'Order/place', ENV.payload(23000., 'test'))
                request.assert_not_called()

    def test_account_pin_and_calendar_reject_changes(self):
        with self.assertRaises(ValueError):
            ENV.account([{**ACCOUNT, 'name': 'Practice renamed'}])
        calendar = SimpleNamespace(digest='test', session=lambda day: SimpleNamespace(verified=False, intervals=()))
        with self.assertRaises(ValueError):
            session_check(NOW, calendar)
        calendar.session = lambda day: SimpleNamespace(verified=True, intervals=((NOW-timedelta(hours=1), NOW+timedelta(minutes=9)),))
        with self.assertRaises(ValueError):
            session_check(NOW, calendar)


class JournalContext:
    def __init__(self, root):
        self.journal = Journal(root, ENV)
    def __enter__(self):
        return self.journal
    def __exit__(self, *args):
        self.journal.close()


class FeedTests(unittest.TestCase):
    def quote(self, feed, when=NOW, **fields):
        feed.accept({'type': 1, 'target': 'GatewayQuote', 'arguments': [CONTRACT,
            {'symbol': 'F.US.MNQ', 'timestamp': when.isoformat(), **fields}]})

    def test_observed_ask_only_startup_waits_for_bid_and_trade(self):
        feed = self.make()
        for kind in ('quotes', 'trades'):
            feed.accept({'type': 3, 'invocationId': kind})
        self.quote(feed, bestAsk=30849.)
        self.assertFalse(feed.fault)
        with self.assertRaises(ValueError):
            feed.snapshot()
        self.quote(feed, bestBid=30848.75)
        with self.assertRaises(ValueError):
            feed.snapshot()
        feed.accept({'type': 1, 'target': 'GatewayTrade', 'arguments': [CONTRACT,
            {'symbolId': 'F.US.MNQ', 'price': 30849., 'timestamp': NOW.isoformat()}]})
        self.assertEqual(feed.snapshot().bid, 30848.75)

    def test_partial_update_does_not_refresh_the_omitted_side(self):
        feed = self.make()
        self.populate(feed)
        later = NOW + timedelta(seconds=3)
        feed.clock = lambda: later
        self.quote(feed, later, bestAsk=23000.)
        feed.accept({'type': 1, 'target': 'GatewayTrade', 'arguments': [CONTRACT,
            {'symbolId': 'F.US.MNQ', 'price': 23000., 'timestamp': later.isoformat()}]})
        with self.assertRaises(ValueError):
            feed.snapshot()
        self.assertEqual(feed.bid[1:], (NOW, NOW))
        self.quote(feed, later, bestBid=22999.75)
        evidence = feed.snapshot().evidence()
        self.assertEqual(evidence['bid_at'], later.isoformat())
        self.assertEqual(evidence['ask_at'], later.isoformat())

    def test_non_price_patch_does_not_refresh_either_side(self):
        feed = self.make()
        self.populate(feed)
        previous = (feed.bid, feed.ask)
        self.quote(feed, NOW + timedelta(seconds=1), lastPrice=23000.)
        self.assertEqual((feed.bid, feed.ask), previous)

    def test_null_invalid_and_regressing_updates_are_not_applied(self):
        feed = self.make()
        self.populate(feed)
        previous = (feed.bid, feed.ask)
        for fields in ({'bestAsk': None}, {'bestBid': 0}, {'bestBid': 22999.5, 'bestAsk': 23000.1}):
            with self.assertRaises(ValueError):
                self.quote(feed, **fields)
            self.assertEqual((feed.bid, feed.ask), previous)
        with self.assertRaises(ValueError):
            self.quote(feed, NOW - timedelta(seconds=1), bestAsk=23000.)

    def test_future_partial_side_cannot_hide_behind_older_quote_time(self):
        feed = self.make()
        self.populate(feed)
        self.quote(feed, NOW + timedelta(seconds=2), bestAsk=23000.)
        with self.assertRaises(ValueError):
            feed.snapshot()

    def make(self):
        return SmokeFeed(SimpleNamespace(token='local'), CONTRACT, clock=lambda: NOW)

    def populate(self, feed):
        for kind in ('quotes', 'trades'):
            feed.accept({'type': 3, 'invocationId': kind})
        feed.accept({'type': 1, 'target': 'GatewayQuote', 'arguments': [CONTRACT,
            {'symbol': 'F.US.MNQ', 'bestBid': 22999.75, 'bestAsk': 23000., 'timestamp': NOW.isoformat()}]})
        feed.accept({'type': 1, 'target': 'GatewayTrade', 'arguments': [CONTRACT,
            {'symbolId': 'F.US.MNQ', 'price': 23000., 'timestamp': NOW.isoformat()}]})

    def test_acknowledged_same_contract_quote_trade(self):
        feed = self.make()
        self.populate(feed)
        self.assertEqual(feed.snapshot().ask, 23000.)
        feed.fault = True
        with self.assertRaises(ValueError):
            feed.snapshot()

    def test_pre_ack_data_cannot_arm(self):
        feed = self.make()
        feed.accept({'type': 1, 'target': 'GatewayTrade', 'arguments': [CONTRACT, {}]})
        with self.assertRaises(ValueError):
            feed.snapshot()

    def test_wrong_contract_and_subscription_rejection(self):
        feed = self.make()
        self.populate(feed)
        for message in ({'type': 1, 'target': 'GatewayQuote', 'arguments': ['wrong', {}]},
                        {'type': 3, 'invocationId': 'quotes', 'error': 'rejected'}):
            with self.assertRaises(ValueError):
                feed.accept(message)

    def test_stale_future_off_tick_crossed_and_wide_prices(self):
        for delta in (-3, 2):
            p = Prices(23000., 23000.25, 23000., NOW+timedelta(seconds=delta), NOW, NOW, NOW)
            with self.assertRaises(ValueError):
                p.checked(NOW)
        for bid, ask in ((23000.1, 23000.25), (23001., 23000.), (23000., 23002.), (True, 23000.)):
            with self.assertRaises(ValueError):
                Prices(bid, ask, 23000., NOW, NOW, NOW, NOW).checked(NOW)

    def test_market_diagnostics_do_not_retain_arbitrary_provider_strings(self):
        feed = self.make()
        self.populate(feed)
        with self.assertRaises(ValueError):
            feed.accept({'type': 1, 'target': 'GatewayQuote', 'arguments': [CONTRACT,
                {'symbol': 'private-secret', 'timestamp': 'private-secret',
                 'bestBid': 'private-secret', 'bestAsk': 23000., 'extra': 'private-secret'}]})
        data = json.dumps(feed.diagnostics())
        self.assertNotIn('private-secret', data)
        self.assertIn('timestamp_valid', data)

    def test_socket_failure_is_latched_and_token_not_reported(self):
        def fail(*args, **kwargs):
            raise OSError('private-token')
        feed = SmokeFeed(SimpleNamespace(token='private-token'), CONTRACT, connect=fail)
        feed._run()
        self.assertTrue(feed.fault)
        self.assertEqual(feed.diagnostics()['fault_reason'], 'OSError')
        self.assertNotIn('private-token', json.dumps(feed.diagnostics()))


class LifecycleTests(unittest.TestCase):
    def exercise(self, snapshots, *, fault=False, stop_after=None):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        journal = Journal(temp.name, ENV)
        self.addCleanup(journal.close)
        journal.used.add('entry')
        ticks = [0.]
        feed = SimpleNamespace(snapshot=lambda: Prices(22999.75, 23000., 23000., NOW, NOW, NOW, NOW))
        if fault:
            def unavailable():
                raise ValueError('stale')
            feed.snapshot = unavailable
        actions = []
        def mutate(j, path, payload):
            key = 'close' if path == 'Position/closeContract' else 'cancel-' + str(payload['orderId'])
            j.intent(key, path, payload)
            actions.append((path, payload))
            if stop_after:
                raise stop_after
            return {'success': True}
        run = SmokeRun(SimpleNamespace(mutate=mutate), ENV, journal, feed,
                       clock=lambda: NOW, monotonic=lambda: ticks[0], sleep=lambda s: ticks.__setitem__(0, ticks[0]+s))
        run.parent_id, run.limit_price, run.tag, run.since = 10, 23000., 'test', NOW-timedelta(seconds=2)
        items = iter(snapshots)
        last = [snapshots[-1]]
        def read(*args):
            last[0] = next(items, last[0])
            return deepcopy(last[0])
        with patch('pilot.practice_smoke.read_snapshot', side_effect=read), patch('pilot.practice_smoke.session_check'):
            result = run._observe(0., 150000.)
        return result, actions, run

    def test_protected_round_trip_and_two_flat_reads(self):
        result, actions, run = self.exercise([snapshot(), snapshot(flat=True), snapshot(flat=True)])
        self.assertEqual(result['status'], 'PASS')
        self.assertGreaterEqual(result['flat_reads'], 2)
        self.assertEqual(actions, [])
        self.assertTrue(run.protection_seen)

    def test_immediate_exit_without_protection_evidence_is_review(self):
        result, actions, _ = self.exercise([snapshot(flat=True)])
        self.assertEqual(result['status'], 'REVIEW_REQUIRED')
        self.assertEqual(actions, [])

    def test_missing_protection_requests_close_once_never_cancels_stops(self):
        result, actions, _ = self.exercise([snapshot(protection=False), snapshot(flat=True)])
        self.assertEqual(result['status'], 'REVIEW_REQUIRED')
        self.assertEqual([x[0] for x in actions], ['Position/closeContract'])

    def test_stale_market_requests_close_with_protection_retained(self):
        result, actions, _ = self.exercise([snapshot(), snapshot(flat=True)], fault=True)
        self.assertEqual(result['status'], 'REVIEW_REQUIRED')
        self.assertEqual([x[0] for x in actions], ['Position/closeContract'])

    def test_fill_during_cancel_race_is_observed_not_reentered(self):
        result, actions, _ = self.exercise([snapshot(filled=False, position=False)]*17 +
                                          [snapshot(), snapshot(flat=True), snapshot(flat=True)])
        self.assertEqual(result['status'], 'PASS')
        self.assertEqual([x[0] for x in actions], ['Order/cancel'])

    def test_unfilled_cancel_is_inconclusive(self):
        done = snapshot(filled=False, position=False)
        done['orders'][0]['status'] = 3
        done['open'] = []
        result, actions, _ = self.exercise([snapshot(filled=False, position=False)]*17 + [done, done])
        self.assertEqual(result['status'], 'INCONCLUSIVE')
        self.assertEqual(len(actions), 1)

    def test_wrong_position_stops_before_any_compensating_order(self):
        bad = snapshot()
        bad['positions'][0]['type'] = 2
        with self.assertRaises(ValueError):
            self.exercise([bad])

    def test_uncertain_close_is_not_retried_or_followed_by_cancellation(self):
        with self.assertRaises(UncertainOrder):
            self.exercise([snapshot(protection=False)], stop_after=UncertainOrder('unknown'))

    def test_thirty_second_close_not_retried_even_if_state_stays_open(self):
        result, actions, _ = self.exercise([snapshot()])
        self.assertEqual(result['status'], 'REVIEW_REQUIRED')
        self.assertEqual([x[0] for x in actions], ['Position/closeContract'])

    def test_filled_parent_still_open_blocks_compensating_close(self):
        bad = snapshot(protection=False)
        bad['open'] = [bad['orders'][0]]
        with self.assertRaises(ValueError):
            self.exercise([bad])

    def test_flat_reads_must_be_consecutive(self):
        result, actions, _ = self.exercise([snapshot(), snapshot(flat=True), snapshot(),
                                            snapshot(flat=True), snapshot(flat=True)])
        self.assertEqual(result['status'], 'PASS')
        self.assertEqual(result['flat_reads'], 2)


class RunIntegrationTests(unittest.TestCase):
    def test_rejected_dispatch_records_halt_and_only_reads_afterward(self):
        with TemporaryDirectory() as tmp, JournalContext(tmp) as journal:
            calls = []
            def mutate(j, path, payload):
                j.intent('entry', path, payload)
                calls.append(path)
                raise ProjectXError('rejected')
            api = SimpleNamespace(mutate=mutate)
            feed = SimpleNamespace(snapshot=lambda: Prices(22999.75, 23000., 23000., NOW, NOW, NOW, NOW))
            run = SmokeRun(api, ENV, journal, feed, clock=lambda: NOW, sleep=lambda s: None)
            preflight = {'account': ACCOUNT, 'contract': {'id': CONTRACT}, 'status': 'READ_ONLY_PREFLIGHT_PASS'}
            with patch('pilot.practice_smoke.collect_preflight', return_value=preflight), \
                 patch('pilot.practice_smoke.session_check', return_value='digest'), \
                 patch('pilot.practice_smoke.read_snapshot', return_value={}) as reads:
                result = run.run()
            self.assertEqual(result['status'], 'REVIEW_REQUIRED')
            self.assertEqual(calls, ['Order/place'])
            self.assertEqual(reads.call_count, 3)
            events = [json.loads(line)['event'] for line in journal.path.read_text().splitlines()]
            self.assertIn('halted', events)
            self.assertEqual(events[-1], 'result')

    def test_snapshot_rejects_wrong_scope_and_stale_cycle(self):
        class API:
            def call(self, path, payload):
                key = 'positions' if path.startswith('Position') else 'trades' if path.startswith('Trade') else 'orders'
                return {'success': True, key: []}
            def accounts(self):
                return [ACCOUNT]
        self.assertEqual(read_snapshot(API(), ENV, NOW-timedelta(seconds=2), lambda: NOW)['orders'], [])
        times = iter([NOW, NOW, NOW, NOW+timedelta(seconds=11)])
        with self.assertRaises(ValueError):
            read_snapshot(API(), ENV, NOW-timedelta(seconds=2), lambda: next(times))


if __name__ == '__main__':
    unittest.main()
