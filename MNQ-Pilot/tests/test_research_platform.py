from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json
import csv
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pilot.domain import Config, Print, Signal
from pilot.engine import Engine
from pilot.journal import Journal
from pilot.market import Market
from pilot.market_data import TradeEvent
from pilot.research_platform import ResearchEngine, ResearchPolicy, evaluate, source_manifest, run_recording, validation_rows
from pilot.research_evidence import EvidenceStore
from pilot.sessions import paper_config


START = datetime(2026, 9, 8, 13, 35, tzinfo=timezone.utc)


def events(count=220):
    for i in range(count):
        ts = START+timedelta(seconds=i)
        price = 100 if i<=60 else 99.75 if i<200 else 97
        yield TradeEvent('CON.F.US.MNQ.U26', 'test', i+1, ts, ts, price, 2, 1)


def signals(market, cfg):
    ts = market.last.timestamp
    if (ts-START).total_seconds() not in (60, 120):
        return []
    return [Signal('test', 1, 100, 98, .8, [1.]*7, [125], 'fixture', ts.isoformat())]


class ResearchPlatformTests(unittest.TestCase):
    def run_fixture(self, rows=None, **kwargs):
        with patch.object(Market, 'signals', signals):
            return evaluate(events() if rows is None else rows, Config(), **kwargs)

    def test_overlap_and_same_candidate_stream_account_capacity(self):
        report = self.run_fixture()
        self.assertEqual(len(report['candidates']), 2)
        independent = [o for o in report['outcomes'] if o['mode']=='research_independent']
        account = [o for o in report['outcomes'] if o['mode']=='account_simulation']
        self.assertEqual([o['status'] for o in independent], ['closed', 'closed'])
        self.assertEqual(sorted(o['status'] for o in account), ['closed', 'portfolio_excluded'])
        self.assertEqual(set(o['candidate_id'] for o in independent), set(o['candidate_id'] for o in account))
        self.assertNotIn('equity_curve', report['metrics']['research_independent'])
        self.assertTrue(report['metrics']['account_simulation']['valid'])
        for o in independent:
            self.assertLess(o['mae_points'], 0)
            self.assertGreater(o['fees'], 0)
            self.assertAlmostEqual(o['r_multiple'], o['net']/o['initial_risk'])

    def test_deterministic_report_despite_random_paper_ids(self):
        self.assertEqual(self.run_fixture(), self.run_fixture())

    def test_session_does_not_select_evaluation_mode(self):
        for session in ('ny', 'all'):
            for independent in (True, False):
                engine = ResearchEngine(paper_config(Config(), session, 'continuation'), independent)
                try:
                    engine.day_count = 99
                    self.assertEqual(engine.independent_trials, independent)
                    self.assertEqual(engine.entry_block(START) is None, independent)
                finally:
                    engine.close()

    def test_gap_censors_before_new_price_and_invalidates_account(self):
        rows = list(events())
        rows = rows[:130]+rows[140:]
        report = self.run_fixture(rows)
        self.assertEqual(len(report['gaps']), 1)
        self.assertFalse(report['metrics']['account_simulation']['valid'])
        self.assertIsNone(report['metrics']['account_simulation']['equity_curve'])
        censored = [o for o in report['outcomes'] if o['status']=='censored']
        self.assertEqual(len(censored), 3)
        self.assertTrue(all(o['net'] is None for o in censored))
        self.assertTrue(all(o['outcome_end']==rows[129].timestamp.isoformat() for o in censored))

    def test_end_of_recording_does_not_fabricate_exit(self):
        report = self.run_fixture(list(events(150)))
        self.assertFalse(report['metrics']['account_simulation']['valid'])
        self.assertTrue(any(o['status']=='censored' for o in report['outcomes']))

    def test_horizon_exit_and_pending_expiry_are_separate(self):
        report = self.run_fixture(policy=ResearchPolicy(horizon_seconds=20))
        closed = [o for o in report['outcomes'] if o['status']=='closed']
        self.assertTrue(closed)
        self.assertTrue(all(o['reason']=='M6 declared holding horizon' for o in closed))
        rows = [replace(e, price=100) for e in events(180)]
        expired = self.run_fixture(rows)
        self.assertTrue(all(o['status']=='unfilled' for o in expired['outcomes']))

    def test_observations_precede_outcomes_and_remain_detached(self):
        seen = {}
        def candidate(cid, payload):
            seen[cid] = json.dumps(payload, sort_keys=True)
        def outcome(cid, mode, payload):
            self.assertIn(cid, seen)
        report = self.run_fixture(candidate_sink=candidate, outcome_sink=outcome)
        for candidate in report['candidates']:
            self.assertEqual(json.dumps(candidate, sort_keys=True), seen[candidate['candidate_id']])
            self.assertLessEqual(candidate['observed_at'], candidate['available_at'])

    def test_reject_unknown_mixed_receipt_reorder_and_empty(self):
        rows = list(events(3))
        bad = [[], [Print(START, 100, 1)],
               [rows[0], replace(rows[1], contract_id='OTHER')],
               [rows[0], rows[0]],
               [replace(rows[0], received_at=START-timedelta(seconds=1))],
               [rows[1], rows[0]]]
        for case in bad:
            with self.subTest(case=case), self.assertRaises(ValueError):
                self.run_fixture(case)

    def test_resource_bounds_fail_visibly(self):
        for policy in (ResearchPolicy(max_events=5), ResearchPolicy(max_candidates=1),
                       ResearchPolicy(max_active_trials=1)):
            with self.subTest(policy=policy), self.assertRaisesRegex(ValueError, 'bound exceeded'):
                self.run_fixture(policy=policy)

    def test_source_manifest_covers_extracted_fill_and_risk_owners(self):
        sources = source_manifest()
        self.assertIn('risk.py', sources)
        self.assertIn('paper_execution.py', sources)
        self.assertIn('research_platform.py', sources)
        self.assertIn('tools/validate_research.py', sources)

    def test_account_fills_and_costs_match_unchanged_legacy_engine(self):
        journal = Journal(':memory:')
        try:
            legacy = Engine(paper_config(Config(), 'ny', 'continuation'), journal, source='replay')
            legacy.armed = True
            with patch.object(Market, 'signals', signals):
                for event in events():
                    legacy.on_print(event.to_print())
            report = self.run_fixture()
            outcomes = [o for o in report['outcomes'] if o['mode']=='account_simulation' and o['status']=='closed']
            trades = journal.trades()
            self.assertEqual(len(trades), len(outcomes))
            for actual, expected in zip(outcomes, trades):
                for key in ('net', 'fees', 'quantity', 'fills', 'opened'):
                    self.assertEqual(actual[key], expected[key])
            self.assertEqual(report['metrics']['account_simulation']['net'], legacy.balance)
        finally:
            journal.close()

    def test_scalp_reprice_preserves_candidate_link(self):
        engine = ResearchEngine(paper_config(Config(), 'ny', 'scalp'), True)
        try:
            engine.pending = {'candidate_id': 'candidate'}
            # Repricing rebuilds plans; use a valid legacy plan with the link removed.
            from pilot.risk import plan_trade_checked
            signal = signals(type('M', (), {'last': type('P', (), {'timestamp': START+timedelta(seconds=60)})()})(), None)[0]
            plan, _ = plan_trade_checked(signal, Config(), 0, -2000, 0)
            engine.fill_entry(plan, next(events()).to_print())
            self.assertEqual(engine.position['candidate_id'], 'candidate')
        finally:
            engine.close()

    def test_end_to_end_immutable_recording_and_retained_run(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            recording = root/'recording.csv'
            rows = [{k: v for k, v in e.metadata().items() if k!='event_id'} for e in events()]
            with recording.open('w', newline='') as output:
                writer = csv.DictWriter(output, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
            original = recording.read_bytes()
            with EvidenceStore(root/'evidence.sqlite') as store, patch.object(Market, 'signals', signals):
                run_id, report = run_recording(recording, store)
                evidence = store.read_run(run_id)
                self.assertEqual(len(evidence['candidates']), 2)
                self.assertEqual(len(evidence['outcomes']), 4)
                _, repeated = run_recording(recording, store)
                self.assertEqual(report['report_sha256'], repeated['report_sha256'])
                self.assertEqual(recording.read_bytes(), original)
                self.assertEqual(report['dataset_sha256'], __import__('hashlib').sha256(original).hexdigest())

    def test_sink_failure_cannot_return_success(self):
        def fail(*args):
            raise OSError('fixture store failure')
        with self.assertRaisesRegex(OSError, 'store failure'):
            self.run_fixture(outcome_sink=fail)

    def test_validation_uses_receipt_availability_not_backdated_event_time(self):
        delayed = [replace(event, received_at=event.received_at+timedelta(seconds=3)) for event in events()]
        report = self.run_fixture(delayed)
        rows = validation_rows(report)
        for row in rows:
            self.assertEqual(datetime.fromisoformat(row['observed_at'])-
                             datetime.fromisoformat(row['market_observed_at']), timedelta(seconds=3))
        outcomes = {o['candidate_id']: o for o in report['outcomes'] if o['mode']=='research_independent'}
        self.assertTrue(all(row['outcome_end']==outcomes[row['candidate_id']]['outcome_available_at'] for row in rows))


if __name__ == '__main__':
    unittest.main()
