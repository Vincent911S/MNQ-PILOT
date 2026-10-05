from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from http.server import ThreadingHTTPServer
from urllib.request import urlopen
from urllib.error import HTTPError

from pilot.forward_view import forward_document
from pilot.server import handler


class ForwardViewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.reports = self.root/'reports'
        self.run = self.reports/'forward-paper-20261005T010000Z-1234abcd'
        self.run.mkdir(parents=True)
        self.save('plan.json', {'settings': {'starting_balance': 100, 'paper_session': 'all'}})
        self.row = {'variant_id': 'id', 'variant': {'family': 'ema_pullback'},
                    'status': 'observing', 'metrics': {'net': 5},
                    'equity_curve': [{'equity': 112}], 'trades': [],
                    'open_position': {'side': 1, 'entry': 20000, 'remaining': 1, 'targets': []}}
        self.save('status.json', {'candidates': [self.row], 'accepted_prints': 20, 'paper_session': 'all'})

    def save(self, name, value):
        (self.run/name).write_text(json.dumps(value), encoding='utf-8')

    def test_marked_pnl_includes_open_costs_without_summing_candidate_accounts(self):
        report = forward_document(self.reports)
        row = report['candidates'][0]
        self.assertEqual(row['marked_net'], 12)
        self.assertEqual(row['closed_net'], 5)
        self.assertEqual(row['open_net_estimate'], 7)
        self.assertFalse(report['broker_orders_enabled'])
        self.assertNotIn('portfolio_net', report)

    def test_censored_path_never_displays_valid_marked_profit(self):
        self.row.update(status='censored', metrics=None, partial_closed_metrics={'net': 5})
        self.save('status.json', {'candidates': [self.row]})
        row = forward_document(self.reports)['candidates'][0]
        self.assertIsNone(row['marked_net'])
        self.assertIsNone(row['open_net_estimate'])
        self.assertEqual(row['closed_net'], 5)

    def test_old_snapshot_stale_and_final_preferred(self):
        future = datetime.fromtimestamp((self.run/'status.json').stat().st_mtime+120, timezone.utc)
        self.assertEqual(forward_document(self.reports, now=future)['status'], 'stale')
        self.save('FINAL.json', {'candidates': [], 'stop_reason': 'operator_stop'})
        self.assertEqual(forward_document(self.reports, now=future)['status'], 'stopped')
        self.assertEqual(forward_document(self.reports)['candidates'], [])

    def test_missing_malformed_oversized_and_path_traversal_fail_closed(self):
        (self.run/'status.json').write_text('{', encoding='utf-8')
        self.assertEqual(forward_document(self.reports)['status'], 'unavailable')
        (self.run/'status.json').unlink()
        self.assertEqual(forward_document(self.reports)['status'], 'waiting_for_snapshot')
        with self.assertRaises(ValueError):
            forward_document(self.reports, '../../config.json')
        self.assertEqual(forward_document(self.root/'absent')['candidates'], [])
        self.assertFalse((self.root/'absent').exists())

    def test_read_only_http_projection_host_and_query_guards(self):
        app = SimpleNamespace(root=self.root)
        server = ThreadingHTTPServer(('127.0.0.1', 0), handler(app))
        worker = threading.Thread(target=server.serve_forever)
        worker.start()
        try:
            base = f'http://127.0.0.1:{server.server_port}'
            with urlopen(base+'/api/forward-paper') as response:
                data = json.load(response)
            self.assertEqual(data['candidates'][0]['marked_net'], 12)
            with self.assertRaises(HTTPError) as error:
                urlopen(base+'/api/forward-paper?unexpected=1')
            self.assertEqual(error.exception.code, 400)
        finally:
            server.shutdown(); server.server_close(); worker.join()


if __name__ == '__main__':
    unittest.main()
