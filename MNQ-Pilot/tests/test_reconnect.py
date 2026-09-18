"""Offline socket epochs, recovery ownership and deterministic replay boundaries."""
import csv
import json
import shutil
import tempfile
import threading
import time
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock, patch

from pilot.backfill import prepare_history
from pilot.backtest import run_backtest
from pilot.domain import Config, Print, stamp
from pilot.engine import Engine
from pilot.feeds import read_events
from pilot.historical import inspect_dataset
from pilot.journal import Journal
from pilot.market import Bar
from pilot.market_data import TradeEvent
from pilot.market_state import ReplayContinuity, StreamEvidence, historical_handoff, reset_market
from pilot.projectx import TradeStream
from pilot.recording import FIELDS
from pilot.server import App, ROOT
from pilot.sessions import paper_config

T = stamp('2026-09-15T14:31:00Z')


def receipt(epoch='one', sequence=1, seconds=0):
    t = T+timedelta(seconds=seconds)
    return TradeEvent('MNQ', epoch, sequence, t, t, 23000+seconds*.25, 2, 1)


class BoundaryTests(unittest.TestCase):
    def test_epoch_change_is_a_gap_even_with_equal_trade_timestamps(self):
        boundary = ReplayContinuity(30)
        self.assertFalse(boundary.observe(receipt()))
        self.assertFalse(boundary.observe(receipt(sequence=2)))
        self.assertTrue(boundary.observe(receipt('two')))

    def test_legacy_time_gap_behavior_is_preserved(self):
        boundary = ReplayContinuity(30)
        self.assertFalse(boundary.observe(receipt().to_print()))
        self.assertFalse(boundary.observe(receipt(seconds=30).to_print()))
        self.assertTrue(boundary.observe(receipt(seconds=61).to_print()))

    def test_reset_preserves_position_and_last_mark_but_discards_features(self):
        with closing(Journal(':memory:')) as j:
            e = Engine(Config(), j, 'replay')
            p = receipt().to_print();e.market.update(p)
            position = {'remaining': 1};e.position = position
            reset_market(e)
            self.assertIs(e.position, position)
            self.assertEqual(e.market.last, p)
            self.assertFalse(e.market.bars)
            self.assertEqual(e.market.volume, 0)

    def test_live_and_offline_handoff_have_identical_features_and_decisions(self):
        cfg = paper_config(Config(), 'all', 'scalp')
        rows = [Bar((T-timedelta(minutes=i)).isoformat(), 23000, 23002, 22999, 23001, 100) for i in range(20, 0, -1)]
        context = prepare_history(rows, T)
        buffered = [receipt(seconds=-1).to_print()]+[receipt(sequence=i+1, seconds=i).to_print() for i in range(90)]
        with closing(Journal(':memory:')) as a, closing(Journal(':memory:')) as b:
            live, replay = Engine(cfg, a, 'shadow'), Engine(cfg, b, 'replay')
            for engine in (live, replay):
                engine.market, tail = historical_handoff(cfg, context, buffered, T)
                for p in tail:engine.on_print(p)
            self.assertEqual(live.market.snapshot(), replay.market.snapshot())
            self.assertEqual(live.market.feature_readiness(), replay.market.feature_readiness())
            self.assertEqual(a.decisions(), b.decisions())
            self.assertEqual(live.market.volume, 2180)

    def test_handoff_rejects_wrong_seam_late_or_disordered_buffer(self):
        context = prepare_history([Bar((T-timedelta(minutes=1)).isoformat(), 23000, 23002, 22999, 23001, 100)], T)
        for seam, values in ((T+timedelta(minutes=1), [receipt().to_print()]),
                             (T, [receipt().to_print()]),
                             (T, [receipt(seconds=-1).to_print(), receipt(seconds=-2).to_print()])):
            with self.assertRaises(ValueError):historical_handoff(Config(), context, values, seam)

    def test_evidence_is_typed_and_serializable(self):
        value = StreamEvidence('MNQ', 'one', 'gap', T, 7, 'socket interrupted')
        self.assertEqual(json.loads(json.dumps(value.metadata()))['last_sequence'], 7)
        with self.assertRaises(ValueError):StreamEvidence('MNQ', '', 'gap', T, 0, '')


class RecordingBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.root/'ticks.csv'

    def write(self, events):
        with self.path.open('w', newline='') as f:
            w = csv.writer(f);w.writerow(['timestamp', 'price', 'volume', 'side', *FIELDS])
            for e in events:
                m = e.metadata()
                w.writerow([e.timestamp.isoformat(), e.price, e.volume, e.side, *[m[k] for k in FIELDS]])

    def test_reader_retains_epochs_and_rejects_reappearing_obsolete_epoch(self):
        self.write([receipt(), receipt('two'), receipt('one', 2)])
        with self.assertRaisesRegex(ValueError, 'Obsolete'):list(read_events(self.path))

    def test_backtest_resets_at_short_reconnect_and_preserves_legacy_results(self):
        self.write([receipt(), receipt('two', seconds=1), receipt('two', 2, 2)])
        cfg = paper_config(Config(), 'all', 'scalp')
        report = run_backtest(self.path, inspect_dataset(self.path, 'ticks'), cfg, 'ema', threading.Event(), lambda *a: None)
        self.assertEqual(report['gap_resets'], 1)
        self.write([receipt(), receipt('one', 2, 1), receipt('one', 3, 2)])
        report = run_backtest(self.path, inspect_dataset(self.path, 'ticks'), cfg, 'ema', threading.Event(), lambda *a: None)
        self.assertEqual(report['gap_resets'], 0)


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        shutil.copy(ROOT/'config.json', self.root/'config.json')
        self.app = App(self.root);self.app.adaptive_enabled = False
        self.app.change_source('shadow')
        self.app.contract = {'id': 'MNQ', 'name': 'MNQ'}
        self.app.client = object()
        self.releases = []
        self.addCleanup(self.cleanup)

    def cleanup(self):
        self.app.stop()
        for release in self.releases:release.set()
        for worker in (self.app.thread, self.app.history_thread):
            if worker:
                worker.join(3);self.assertFalse(worker.is_alive())
        self.app.close()

    def test_new_epoch_resets_receipts_and_records_gap_once(self):
        a = self.app
        with patch.object(a, 'begin_history') as history:
            a.transport_epoch(a.client, a.contract)
            old = a.connection_id;a.receipt_sequence = 12
            a.transport_disconnected('test disconnect')
            a.pause_data('same gap')
            a.transport_epoch(a.client, a.contract)
        self.assertNotEqual(old, a.connection_id)
        self.assertEqual(a.receipt_sequence, 0)
        self.assertEqual(history.call_count, 2)
        rows = [json.loads(r[0]) for r in a.journal.db.execute("SELECT payload FROM events WHERE kind='market_stream' ORDER BY id")]
        self.assertEqual([r['kind'] for r in rows], ['epoch_started', 'gap', 'epoch_started'])
        self.assertEqual(rows[1]['last_sequence'], 12)
        self.assertTrue(a.engine.data_paused)
        self.assertIsNone(a.last_received)

    def test_old_receipt_after_epoch_switch_is_rejected(self):
        a = self.app
        with patch.object(a, 'begin_history'):
            a.transport_epoch(a.client, a.contract);old = a.connection_id
            a.transport_epoch(a.client, a.contract)
        now = datetime.now(timezone.utc)
        with patch.object(a, 'receive') as receive:
            a.receive_event(TradeEvent('MNQ', old, 1, now, now, 23000, 1))
        receive.assert_not_called()

    def test_cancelled_history_cannot_publish_into_reconnected_epoch(self):
        a = self.app;entered, release = threading.Event(), threading.Event()
        self.releases.append(release)
        def download(*args):
            entered.set()
            if not release.wait(3):raise TimeoutError('gate not released')
            args[-1](.5, 'obsolete progress')
            raise ValueError('obsolete failure')
        with patch('pilot.historical.download_bars', side_effect=download) as loader:
            a.transport_epoch(a.client, a.contract)
            self.assertTrue(entered.wait(3))
            worker = a.history_thread;cancel = a.history_cancel
            a.transport_disconnected('disconnect')
            a.engine.armed = True
            a.transport_epoch(a.client, a.contract)
            self.assertIs(a.history_thread, worker)
            self.assertTrue(cancel.is_set())
            self.assertTrue(a.history_retry)
            self.assertFalse(a.engine.armed)
            state = a.history_status, a.engine.market
            release.set();worker.join(3);self.assertFalse(worker.is_alive())
            self.assertEqual((a.history_status, a.engine.market), state)
            self.assertEqual(loader.call_count, 1)
        with patch.object(a, 'begin_history') as history:
            p = Print(datetime.now(timezone.utc), 23000, 1)
            a.receive(p)
        history.assert_called_once_with(a.client, a.contract)

    def test_open_position_keeps_receiving_prices_and_defers_history_until_flat(self):
        a = self.app;a.engine.position = {'remaining': 1}
        with patch.object(a, 'start_lab'):
            a.transport_epoch(a.client, a.contract)
        self.assertFalse(a.bootstrap);self.assertTrue(a.history_retry)
        with patch.object(a.engine, 'on_print') as deliver, patch.object(a, 'begin_history') as history:
            p = Print(datetime.now(timezone.utc), 23000, 1)
            a.receive(p);deliver.assert_called_once_with(p);history.assert_not_called()
            a.engine.position = None
            a.receive(p);history.assert_called_once()

    def test_stop_interrupts_the_history_seam_wait(self):
        a = self.app;entered = threading.Event()
        with patch('pilot.server.load_history', return_value=([], 0)), patch('pilot.server.HistoryCancellation.wait', autospec=True) as wait:
            def block(cancel, timeout):
                entered.set();return cancel.event.wait(3)
            wait.side_effect = block
            a.begin_history(a.client, a.contract)
            self.assertTrue(entered.wait(3));a.stop()
            a.history_thread.join(3);self.assertFalse(a.history_thread.is_alive())
        self.assertFalse(a.bootstrap)

    def test_pending_recovery_cannot_be_armed_before_worker_drain(self):
        self.app.history_retry = True
        with self.assertRaisesRegex(ValueError, 'recovery'):
            self.app.action('/api/arm', {})
        self.assertFalse(self.app.engine.armed)

    def test_connect_records_distinct_epoch_receipts_atomically(self):
        a = self.app
        def stream(client, contract, receive, status, fault, on_disconnect, on_epoch):
            value = Mock()
            def run():
                for epoch in range(2):
                    on_epoch()
                    p = Print(datetime.now(timezone.utc), 23000, 1)
                    receive(p);receive(p)
                    if epoch == 0:on_disconnect('fixture reconnect')
            value.run.side_effect = run
            return value
        with patch('pilot.server.ProjectX') as client, patch('pilot.server.TradeStream', side_effect=stream), patch.object(a, 'begin_history'):
            client.return_value.select_mnq.return_value = {'id': 'MNQ', 'name': 'MNQ'}
            a.connect();a.thread.join(3);self.assertFalse(a.thread.is_alive())
        rows = a.journal.db.execute('SELECT connection_id,sequence FROM print_provenance ORDER BY print_id').fetchall()
        self.assertEqual([r[1] for r in rows], [1, 2, 1, 2])
        self.assertNotEqual(rows[0][0], rows[2][0])
        self.assertEqual(a.journal.db.execute('SELECT COUNT(*) FROM prints').fetchone()[0], 4)


class SocketEpochTests(unittest.TestCase):
    def test_each_socket_subscription_precedes_its_receipts_and_closes(self):
        client = Mock(token='fixture', token_time=time.monotonic())
        first, second = Mock(), Mock()
        trade = json.dumps({'type': 1, 'target': 'GatewayTrade', 'arguments': ['MNQ', {'timestamp': T.isoformat(), 'price': 23000, 'volume': 1}]})+'\x1e'
        ack = json.dumps({'type': 3, 'invocationId': 'trades'})+'\x1e'
        first.recv.side_effect = ['{}\x1e'+ack+trade, '']
        second.recv.side_effect = ['{}\x1e'+ack+trade]
        observed = []
        def receive(p):
            observed.append('print')
            if observed.count('print') == 2:stream.stop()
        stream = TradeStream(client, 'MNQ', receive, Mock(), Mock(),
                             on_disconnect=lambda message: observed.append('gap'),
                             on_epoch=lambda: observed.append('epoch'))
        with patch('websocket.create_connection', side_effect=[first, second]), patch.object(stream.stop_event, 'wait', return_value=False):
            stream.run()
        self.assertEqual(observed, ['epoch', 'print', 'gap', 'epoch', 'print'])
        first.close.assert_called();second.close.assert_called()

    def test_pre_ack_trades_are_bounded_and_released_in_order_after_matching_success(self):
        client = Mock(token='fixture', token_time=time.monotonic())
        socket = Mock()
        first = {'timestamp': T.isoformat(), 'price': 23000, 'volume': 1}
        second = {'timestamp': T.isoformat(), 'price': 23000.25, 'volume': 2}
        frames = [
            {},
            {'type': 3, 'invocationId': 'other'},
            {'type': 1, 'target': 'GatewayTrade', 'arguments': ['MNQ', [first, second]]},
            {'type': 3, 'invocationId': 'trades'},
        ]
        observed = [];pre_ack_snapshots=[]
        def recv():
            frame=frames.pop(0)
            if frame.get('invocationId')!='trades':pre_ack_snapshots.append(list(observed))
            return json.dumps(frame)+'\x1e'
        socket.recv.side_effect=recv
        stream = TradeStream(client, 'MNQ', lambda trade: observed.append(('print', trade.price)), Mock(), Mock(),
                             on_disconnect=lambda message: stream.stop(),
                             on_epoch=lambda: observed.append(('epoch', None)))
        stream.on_status.side_effect = lambda message: observed.append(('status', message))
        original_print = stream.on_print
        def receive(trade):
            original_print(trade)
            if len([item for item in observed if item[0]=='print']) == 2:stream.stop()
        stream.on_print = receive
        with patch('websocket.create_connection', return_value=socket):stream.run()
        self.assertTrue(all(snapshot==[] for snapshot in pre_ack_snapshots))
        self.assertEqual(observed, [('epoch', None), ('status', 'Connected; waiting for trade prints'),
                                    ('print', 23000.0), ('print', 23000.25)])

    def test_rejected_subscription_reconnects_without_publishing_epoch(self):
        client = Mock(token='fixture', token_time=time.monotonic())
        socket = Mock()
        socket.recv.return_value = '{}\x1e'+json.dumps({'type': 3, 'invocationId': 'trades', 'error': ''})+'\x1e'
        gaps=[]
        stream = TradeStream(client, 'MNQ', Mock(), Mock(), Mock(), on_epoch=Mock())
        def disconnect(message):gaps.append(message);stream.stop()
        stream.on_disconnect=disconnect
        with patch('websocket.create_connection', return_value=socket):stream.run()
        stream.on_epoch.assert_not_called();self.assertEqual(len(gaps), 1)

    def test_subscription_ack_timeout_reconnects_without_publishing_epoch(self):
        clock=[100.0]
        client = Mock(token='fixture', token_time=clock[0])
        socket = Mock();frames=['{}\x1e',json.dumps({'type':6})+'\x1e']
        def recv():
            frame=frames.pop(0)
            if not frames:clock[0]+=16
            return frame
        socket.recv.side_effect=recv
        gaps=[]
        stream = TradeStream(client, 'MNQ', Mock(), Mock(), Mock(), on_epoch=Mock())
        def disconnect(message):gaps.append(message);stream.stop()
        stream.on_disconnect=disconnect
        with patch('websocket.create_connection', return_value=socket),patch('pilot.projectx.time.monotonic',side_effect=lambda:clock[0]):stream.run()
        stream.on_epoch.assert_not_called();self.assertEqual(len(gaps), 1)

    def test_pre_ack_buffer_overflow_reconnects_without_delivering_trades(self):
        client = Mock(token='fixture', token_time=time.monotonic())
        socket = Mock()
        trade = {'type': 1, 'target': 'GatewayTrade', 'arguments': ['MNQ', {'timestamp': T.isoformat(), 'price': 23000, 'volume': 1}]}
        socket.recv.return_value = '{}\x1e'+json.dumps(trade)+'\x1e'
        gaps=[]
        stream = TradeStream(client, 'MNQ', Mock(), Mock(), Mock(), on_epoch=Mock())
        stream.PRE_ACK_MAX_PRINTS=0
        def disconnect(message):gaps.append(message);stream.stop()
        stream.on_disconnect=disconnect
        with patch('websocket.create_connection', return_value=socket):stream.run()
        stream.on_print.assert_not_called();stream.on_epoch.assert_not_called();self.assertEqual(len(gaps), 1)

    def test_pre_ack_byte_overflow_reconnects_before_conversion(self):
        client = Mock(token='fixture', token_time=time.monotonic())
        socket = Mock()
        trade = {'type': 1, 'target': 'GatewayTrade', 'arguments': ['MNQ', {'timestamp': T.isoformat(), 'price': 23000, 'volume': 1}]}
        socket.recv.return_value = '{}\x1e'+json.dumps(trade)+'\x1e'
        gaps=[]
        stream = TradeStream(client, 'MNQ', Mock(), Mock(), Mock(), on_epoch=Mock());stream.PRE_ACK_MAX_BYTES=1
        def disconnect(message):gaps.append(message);stream.stop()
        stream.on_disconnect=disconnect
        with patch('websocket.create_connection', return_value=socket):stream.run()
        stream.on_print.assert_not_called();stream.on_epoch.assert_not_called();self.assertEqual(len(gaps), 1)

    def test_stop_from_epoch_callback_does_not_publish_status_or_buffered_trade(self):
        client = Mock(token='fixture', token_time=time.monotonic())
        socket = Mock()
        trade = {'type': 1, 'target': 'GatewayTrade', 'arguments': ['MNQ', {'timestamp': T.isoformat(), 'price': 23000, 'volume': 1}]}
        ack = {'type': 3, 'invocationId': 'trades'}
        socket.recv.return_value='{}\x1e'+json.dumps(trade)+'\x1e'+json.dumps(ack)+'\x1e'
        status=Mock();receive=Mock()
        stream = TradeStream(client, 'MNQ', receive, status, Mock())
        stream.on_epoch=stream.stop
        with patch('websocket.create_connection', return_value=socket):stream.run()
        status.assert_not_called();receive.assert_not_called();socket.close.assert_called()


if __name__ == '__main__':unittest.main()
