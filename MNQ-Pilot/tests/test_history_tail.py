"""Completed-minute publication lag must not weaken validation or budgets."""
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from pilot.domain import stamp
from pilot.historical import EmptyDatasetError, download_tail, read_bars
from pilot.history_plan import BudgetedHistoryClient, HistoryBudgetExceeded, HistoryLimits


class TailTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.root / 'tail.csv'
        self.cancel = threading.Event()
        self.start = stamp('2026-09-15T14:30:00Z')
        self.end = stamp('2026-09-15T14:31:00Z')
        self.bar = dict(t=self.start.isoformat(), o=23000, h=23001,
                        l=22999, c=23000, v=10)
        self.client = Mock()
        self.budget = BudgetedHistoryClient(self.client, 'MNQ', HistoryLimits(), self.cancel)
        self.budget.tail = True

    def run_tail(self):
        return download_tail(self.budget, {'id': 'MNQ'}, self.start, self.end,
                             self.path, self.cancel, lambda *args: None)

    def test_empty_then_published_reuses_exact_completed_interval(self):
        self.client.call.side_effect = [{'bars': []}, {'bars': [self.bar]}]
        with patch.object(self.cancel, 'wait', return_value=False) as wait:
            self.assertEqual(self.run_tail()['rows'], 1)
        wait.assert_called_once_with(2)
        self.assertEqual(self.budget.requests, 2)
        calls = self.client.call.call_args_list
        self.assertEqual(calls[0], calls[1])
        self.assertFalse(calls[0].args[1]['includePartialBar'])
        self.assertEqual(list(read_bars(self.path))[0].volume, 10)

    def test_permanently_empty_stops_after_five_requests(self):
        self.client.call.return_value = {'bars': []}
        with patch.object(self.cancel, 'wait', return_value=False) as wait:
            with self.assertRaises(EmptyDatasetError): self.run_tail()
        self.assertEqual(wait.call_count, 4)
        self.assertEqual(self.budget.requests, 5)
        self.assertEqual(list(read_bars(self.path)), [])

    def test_bad_ohlc_is_not_retried(self):
        self.client.call.return_value = {'bars': [dict(self.bar, h=22900)]}
        with patch.object(self.cancel, 'wait') as wait:
            with self.assertRaisesRegex(ValueError, 'invalid OHLC'): self.run_tail()
        wait.assert_not_called()
        self.assertEqual(self.budget.requests, 1)

    def test_transport_error_is_not_retried(self):
        self.client.call.side_effect = OSError('offline')
        with self.assertRaises(OSError): self.run_tail()
        self.assertEqual(self.budget.requests, 1)

    def test_cancellation_during_retry_stops_without_another_request(self):
        self.client.call.return_value = {'bars': []}
        with patch.object(self.cancel, 'wait', return_value=True):
            with self.assertRaises(InterruptedError): self.run_tail()
        self.assertEqual(self.budget.requests, 1)

    def test_retry_cannot_exceed_shared_request_budget(self):
        self.budget.requests = self.budget.limits.requests - 1
        self.client.call.return_value = {'bars': []}
        with patch.object(self.cancel, 'wait', return_value=False):
            with self.assertRaisesRegex(HistoryBudgetExceeded, 'REQUEST_BUDGET'): self.run_tail()
        self.assertEqual(self.client.call.call_count, 1)

    def test_only_one_minute_tail_is_eligible(self):
        self.end = self.start
        with self.assertRaisesRegex(ValueError, 'exactly one minute'): self.run_tail()
        self.client.call.assert_not_called()
