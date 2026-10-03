"""Read-only Phase 3 HTTP integration; no research service starts."""
from http.server import ThreadingHTTPServer
from pathlib import Path
import json
import shutil
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from pilot.server import App, ROOT, handler


class SupervisionHttpTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)
        shutil.copy(ROOT / 'config.json', self.root / 'config.json')
        self.app = App(self.root)
        self.http = ThreadingHTTPServer(('127.0.0.1', 0), handler(self.app))
        self.thread = threading.Thread(target=self.http.serve_forever)
        self.thread.start()
        self.url = 'http://127.0.0.1:' + str(self.http.server_port)

    def tearDown(self):
        self.http.shutdown()
        self.thread.join(timeout=5)
        self.http.server_close()
        self.app.close()
        self.folder.cleanup()

    def test_missing_store_is_disabled_and_does_not_create_files_or_change_account(self):
        before = set(self.root.rglob('*'))
        account = (self.app.engine.armed, self.app.engine.balance, self.app.engine.position)
        with urlopen(self.url + '/api/supervision') as response:
            result = json.load(response)
        self.assertEqual(result['schema_version'], 1)
        self.assertEqual(result['status'], 'disabled')
        self.assertFalse(result['controls_trading'])
        self.assertEqual(result['jobs'], [])
        self.assertEqual(before, set(self.root.rglob('*')))
        self.assertEqual(account, (self.app.engine.armed, self.app.engine.balance, self.app.engine.position))
        self.assertIsNone(self.app.thread)

    def test_host_guard_and_arbitrary_query_are_rejected(self):
        for request, code in ((Request(self.url + '/api/supervision', headers={'Host': 'elsewhere.test'}), 403),
                              (self.url + '/api/supervision?path=outside', 400)):
            with self.assertRaises(HTTPError) as failure:
                urlopen(request)
            self.assertEqual(failure.exception.code, code)
            failure.exception.close()

    def test_storage_error_does_not_disclose_private_error_text(self):
        with patch('pilot.research_supervisor.supervision_document', side_effect=ValueError('private diagnostic text')):
            with self.assertRaises(HTTPError) as failure:
                urlopen(self.url + '/api/supervision')
            self.assertEqual(failure.exception.code, 500)
            self.assertEqual(json.load(failure.exception), {'error': 'supervision_snapshot_failed'})
            failure.exception.close()


if __name__ == '__main__':
    unittest.main()
