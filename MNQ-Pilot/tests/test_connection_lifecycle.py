"""Deterministic cancellation races; no network, credentials or broker orders."""
import shutil
import sqlite3
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from pilot.projectx import TradeStream
from pilot.server import App, ROOT


class ConnectionTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        shutil.copy(ROOT / 'config.json', self.root / 'config.json')
        self.app = App(self.root)
        self.app.adaptive_enabled = False
        self.releases = []
        self.addCleanup(self.cleanup_app)

    def cleanup_app(self):
        self.app.stop()
        for event in self.releases:
            event.set()
        for worker in [self.app.thread, self.app.history_thread]:
            if worker:
                worker.join(3)
                self.assertFalse(worker.is_alive())
        db = self.app.journal.db
        self.app.close()
        with self.assertRaises(sqlite3.ProgrammingError):
            db.execute('SELECT 1')

    def gate(self):
        entered, release = threading.Event(), threading.Event()
        self.releases.append(release)
        def block():
            entered.set()
            if not release.wait(3):
                raise TimeoutError('test gate was not released')
        return entered, release, block

    def join_feed(self):
        self.app.thread.join(3)
        self.assertFalse(self.app.thread.is_alive())

    def test_stop_during_contract_lookup_does_not_start_stream_or_history(self):
        entered, release, block = self.gate()
        def select():
            block()
            return {'id': 'MNQ', 'name': 'MNQ'}
        with patch('pilot.server.ProjectX') as client, patch('pilot.server.TradeStream') as stream, patch.object(self.app, 'begin_history') as history:
            client.return_value.select_mnq.side_effect = select
            self.app.connect()
            self.assertTrue(entered.wait(3))
            self.app.stop()
            release.set()
            self.join_feed()
            stream.assert_not_called()
            history.assert_not_called()
            self.assertIsNone(self.app.contract)
            self.assertFalse(self.app.engine.armed)

    def test_cancelled_lookup_error_does_not_halt_or_overwrite_stopped_state(self):
        entered, release, block = self.gate()
        def select():
            block()
            raise ValueError('late lookup failure')
        with patch('pilot.server.ProjectX') as client:
            client.return_value.select_mnq.side_effect = select
            self.app.connect()
            self.assertTrue(entered.wait(3))
            self.app.stop()
            state = self.app.connection, self.app.engine.halt
            release.set()
            self.join_feed()
            self.assertEqual((self.app.connection, self.app.engine.halt), state)

    def test_old_stream_callbacks_are_ignored_after_stop_and_replacement(self):
        streams = []
        def make_stream(client, contract, receive, status, fault, on_disconnect, on_epoch):
            stream = Mock()
            stream.callbacks = (receive, status, fault, on_disconnect)
            streams.append(stream)
            return stream
        with patch('pilot.server.ProjectX') as client, patch('pilot.server.TradeStream', side_effect=make_stream), patch.object(self.app, 'begin_history'):
            client.return_value.select_mnq.return_value = {'id': 'MNQ', 'name': 'MNQ'}
            for _ in range(3):
                self.app.connect()
                self.join_feed()
                self.app.stop()
                streams[-1].stop.assert_called()
            self.app.change_source('demo')
            engine, market = self.app.engine, self.app.engine.market
            before = self.app.connection, engine.halt, engine.data_paused
            for stream in streams:
                receive, status, fault, disconnect = stream.callbacks
                receive(object())  # Must be ignored before any parsing/recording.
                status('obsolete status')
                fault('obsolete failure')
                disconnect('obsolete disconnect')
            self.assertIs(self.app.engine, engine)
            self.assertIs(engine.market, market)
            self.assertEqual((self.app.connection, engine.halt, engine.data_paused), before)

    def test_active_callbacks_and_errors_still_reach_app(self):
        def make_stream(client, contract, receive, status, fault, on_disconnect, on_epoch):
            stream = Mock()
            def run():
                status('active status')
                self.assertEqual(self.app.connection, 'active status')
                raise ValueError('active failure')
            stream.run.side_effect = run
            return stream
        with patch('pilot.server.ProjectX') as client, patch('pilot.server.TradeStream', side_effect=make_stream), patch.object(self.app, 'begin_history'):
            client.return_value.select_mnq.return_value = {'id': 'MNQ', 'name': 'MNQ'}
            self.app.connect()
            self.join_feed()
            self.assertEqual(self.app.connection, 'active failure')

    def test_repeated_stop_releases_running_stream_without_callback_deadlock(self):
        entered = threading.Event()
        def make_stream(client, contract, receive, status, fault, on_disconnect, on_epoch):
            stopped = threading.Event()
            self.releases.append(stopped)
            stream = Mock()
            stream.stop.side_effect = stopped.set
            def run():
                entered.set()
                if not stopped.wait(3):
                    raise TimeoutError('stream not stopped')
                on_disconnect('late shutdown callback')
            stream.run.side_effect = run
            return stream
        with patch('pilot.server.ProjectX') as client, patch('pilot.server.TradeStream', side_effect=make_stream), patch.object(self.app, 'begin_history'):
            client.return_value.select_mnq.return_value = {'id': 'MNQ', 'name': 'MNQ'}
            for _ in range(3):
                entered.clear()
                self.app.connect()
                self.assertTrue(entered.wait(3))
                self.app.stop()
                self.app.stop()
                self.join_feed()
                self.assertEqual(self.app.connection, 'Stopping feed')
                self.assertFalse(self.app.engine.data_paused)

    def test_cancelled_successful_history_download_cannot_begin_handoff(self):
        entered, release, block = self.gate()
        def download(*args):
            block()
        self.app.change_source('shadow')
        market = self.app.engine.market
        directories = {p.name for p in (self.root / 'data').iterdir() if p.is_dir()}
        with patch('pilot.historical.download_bars', side_effect=download) as loader:
            self.app.begin_history(object(), {'id': 'MNQ'})
            self.assertTrue(entered.wait(3))
            self.app.stop()
            release.set()
            self.app.history_thread.join(3)
            self.assertFalse(self.app.history_thread.is_alive())
            loader.assert_called_once()
        self.assertIs(self.app.engine.market, market)
        self.assertFalse(self.app.bootstrap)
        self.assertEqual(self.app.history_buffer, [])
        self.assertEqual({p.name for p in (self.root / 'data').iterdir() if p.is_dir()}, directories)

    def test_stop_during_history_ignores_late_progress_and_failure(self):
        entered, release, block = self.gate()
        def download(client, contract, start, end, path, cancel, progress):
            block()
            progress(.5, 'obsolete progress')
            raise ValueError('obsolete history failure')
        self.app.change_source('shadow')
        market = self.app.engine.market
        with patch('pilot.historical.download_bars', side_effect=download):
            self.app.begin_history(object(), {'id': 'MNQ'})
            self.assertTrue(entered.wait(3))
            self.app.stop()
            status = self.app.history_status
            release.set()
            self.app.history_thread.join(3)
            self.assertFalse(self.app.history_thread.is_alive())
        self.assertEqual(self.app.history_status, status)
        self.assertIs(self.app.engine.market, market)
        self.assertFalse(self.app.bootstrap)
        self.assertIsNone(self.app.lab)

    def test_source_replacement_waits_for_cancelled_history_worker(self):
        entered, release, block = self.gate()
        def download(*args):
            block()
            raise InterruptedError('cancelled')
        self.app.change_source('shadow')
        with patch('pilot.historical.download_bars', side_effect=download):
            self.app.begin_history(object(), {'id': 'MNQ'})
            self.assertTrue(entered.wait(3))
            self.app.stop()
            with self.assertRaisesRegex(ValueError, 'history'):
                self.app.change_source('demo')
            release.set()
            self.app.history_thread.join(3)
            self.assertFalse(self.app.history_thread.is_alive())
            self.app.change_source('demo')


class TradeStreamCancellationTests(unittest.TestCase):
    def run_blocked(self, stage):
        entered, release = threading.Event(), threading.Event()
        client = Mock(token='test-token', token_time=time.monotonic())
        socket = Mock()
        def block():
            entered.set()
            if not release.wait(3):
                raise TimeoutError('test gate was not released')
        def login():
            block()
            client.token = 'test-token'
        def connect(*args, **kwargs):
            if stage == 'socket':
                block()
            return socket
        if stage == 'login':
            client.token = None
            client.login.side_effect = login
        stream = TradeStream(client, 'MNQ', Mock(), Mock(), Mock())
        with patch('websocket.create_connection', side_effect=connect) as create:
            worker = threading.Thread(target=stream.run)
            worker.start()
            try:
                self.assertTrue(entered.wait(3))
                stream.stop()
                release.set()
                worker.join(3)
                self.assertFalse(worker.is_alive())
                if stage == 'login':
                    create.assert_not_called()
                else:
                    socket.close.assert_called()
                socket.send.assert_not_called()
                stream.on_fault.assert_not_called()
            finally:
                release.set()
                stream.stop()
                worker.join(3)

    def test_stop_during_login_does_not_open_socket(self):
        self.run_blocked('login')

    def test_stop_during_socket_creation_closes_socket_without_handshake(self):
        self.run_blocked('socket')
