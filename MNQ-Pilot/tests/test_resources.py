"""Connection ownership checks that also detect leaks on POSIX systems.

Windows refuses to unlink an open database; POSIX may allow it. Retaining the
connection and checking that it is closed makes these tests portable.
"""
import shutil
import sqlite3
import tempfile
import threading
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from pilot.backtest_jobs import BacktestJobs
from pilot.domain import Print, stamp
from pilot.journal import Journal
from pilot.server import App, ROOT


class ResourceTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        shutil.copy(ROOT / 'config.json', self.root / 'config.json')

    def app(self):
        return self.enterContext(closing(App(self.root)))

    def assert_closed(self, connection):
        with self.assertRaises(sqlite3.ProgrammingError):
            connection.execute('SELECT 1')

    def test_journal_close_is_repeatable_and_preserves_committed_state(self):
        path = self.root / 'journal.sqlite'
        with closing(Journal(path)) as journal:
            journal.save('saved', {'value': 42})
            journal.close()
            journal.close()
            self.assert_closed(journal.db)
        with closing(Journal(path)) as restored:
            self.assertEqual(restored.load('saved'), {'value': 42})
        path.unlink()

    def test_source_and_session_replacements_close_previous_connections(self):
        app = self.app()
        previous = app.journal.db
        app.change_source('shadow')
        self.assert_closed(previous)
        for session in ('all', 'ny'):
            previous = app.journal.db
            app.action('/api/session-mode', {'session': session})
            self.assert_closed(previous)
            self.assertEqual(app.journal.db.execute('SELECT 1').fetchone(), (1,))

    def test_demo_replacement_closes_intermediate_journal(self):
        app = self.app()
        opened = []
        def journal(path):
            result = Journal(path)
            opened.append(result.db)
            return result
        with patch('pilot.server.Journal', side_effect=journal), patch('pilot.server.demo_prints', return_value=iter(())):
            app.demo()
            app.thread.join(5)
        self.assertFalse(app.thread.is_alive())
        self.assertEqual(len(opened), 2)
        self.assert_closed(opened[0])
        app.close()
        self.assert_closed(opened[1])

    def test_failed_engine_construction_closes_new_journal_keeps_current(self):
        app = self.app()
        previous = app.journal
        opened = []
        def journal(path):
            result = Journal(path)
            opened.append(result.db)
            return result
        with patch('pilot.server.Journal', side_effect=journal), patch('pilot.server.Engine', side_effect=ValueError('test failure')):
            with self.assertRaisesRegex(ValueError, 'test failure'):
                app.change_source('shadow')
        self.assertIs(app.journal, previous)
        self.assertEqual(previous.db.execute('SELECT 1').fetchone(), (1,))
        self.assert_closed(opened[0])

    def test_close_preserves_trading_state_and_stop_keeps_journal_readable(self):
        app = self.app()
        app.stop()
        self.assertIsInstance(app.journal.trades(), list)
        app.engine.armed = True
        position = {'remaining': 1}
        app.engine.position = position
        app.close()
        app.close()
        self.assertTrue(app.engine.armed)
        self.assertIs(app.engine.position, position)
        self.assert_closed(app.journal.db)

    def test_close_refuses_each_active_worker(self):
        app = self.app()
        for owner, name in ((app, 'thread'), (app, 'history_thread'), (app.backtests, 'thread')):
            with self.subTest(worker=name, owner=type(owner).__name__):
                release = threading.Event()
                worker = threading.Thread(target=release.wait)
                setattr(owner, name, worker)
                worker.start()
                try:
                    with self.assertRaisesRegex(RuntimeError, 'Stop and join'):
                        app.close()
                    self.assertEqual(app.journal.db.execute('SELECT 1').fetchone(), (1,))
                finally:
                    release.set()
                    worker.join(5)
                self.assertFalse(worker.is_alive())

    def check_recording_connection(self, fail):
        jobs = BacktestJobs(self.root)
        with closing(Journal(self.root / 'data' / 'shadow.sqlite')) as journal:
            journal.record_print(Print(stamp('2026-09-15T14:00:00Z'), 23000, 1, 1))
        opened = []
        connect = sqlite3.connect
        def tracked_connect(*args, **kwargs):
            result = connect(*args, **kwargs)
            opened.append(result)
            return result
        def stop_worker():
            jobs.cancel.set()
            if jobs.thread:
                jobs.thread.join(5)
                self.assertFalse(jobs.thread.is_alive())
        self.addCleanup(stop_worker)
        with patch('pilot.backtest_jobs.sqlite3.connect', side_effect=tracked_connect):
            if fail:
                with patch('pilot.backtest_jobs.csv.writer', side_effect=ValueError('test export failure')):
                    jobs.recorded()
                    jobs.thread.join(5)
            else:
                jobs.recorded()
                jobs.thread.join(5)
        self.assertFalse(jobs.thread.is_alive())
        self.assertEqual(jobs.job['status'], 'failed' if fail else 'complete', jobs.job)
        self.assertEqual(len(opened), 1)
        self.assert_closed(opened[0])
        self.assertFalse(list(jobs.folder.glob('*.importing')))
        (self.root / 'data' / 'shadow.sqlite').unlink()

    def test_recording_export_closes_connection(self):
        self.check_recording_connection(False)

    def test_recording_export_error_closes_connection(self):
        self.check_recording_connection(True)


if __name__ == '__main__':
    unittest.main()
