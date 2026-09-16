"""Contract ingress, cache integrity, coverage and unchanged feature semantics."""
import csv
import json
import shutil
import tempfile
import threading
import unittest
from dataclasses import FrozenInstanceError
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from pilot.backfill import prepare_history, seed_market
from pilot.domain import Config, Print, stamp
from pilot.history_cache import HistoryCache, load_history, missing_ranges
from pilot.market import Bar, Market
from pilot.market_data import TradeEvent, observed_coverage
from pilot.server import App, ROOT
from pilot.sessions import paper_config


START = stamp('2025-09-15T14:00:00Z')
END = START + timedelta(minutes=20)


def bars():
    return [Bar((START+timedelta(minutes=i)).isoformat(),23000,23002,22999,23001,100) for i in range(20)]


def write_bars(path, rows):
    with path.open('w', newline='') as output:
        writer = csv.writer(output)
        writer.writerow(['timestamp','open','high','low','close','volume'])
        for b in rows:
            writer.writerow([b.timestamp,b.open,b.high,b.low,b.close,b.volume])


class CacheTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.cache = HistoryCache(self.root/'history', 'MNQ-EXPIRY-A')
        self.cancel = threading.Event()

    def save(self, rows=None):
        self.assertTrue(self.cache.save(bars() if rows is None else rows, START, END, self.cancel))

    def test_round_trip_and_full_hit_never_calls_provider(self):
        self.save()
        with patch('pilot.historical.download_bars') as download:
            rows, reused = load_history(object(), {'id':'MNQ-EXPIRY-A'}, START, END,
                                       self.root, self.cache, self.cancel, lambda *args: None)
        download.assert_not_called()
        self.assertEqual(rows, bars())
        self.assertEqual(reused, 20)

    def test_contract_separation_and_legacy_csv_ignored(self):
        self.save()
        other = HistoryCache(self.root/'history', 'MNQ-EXPIRY-B')
        self.assertNotEqual(self.cache.path, other.path)
        self.assertEqual(other.load(START, END), [])
        write_bars(self.root/'history'/'legacy.csv', bars())
        self.cache.path.unlink()
        self.assertEqual(self.cache.load(START, END), [])

    def test_mismatched_request_contract_is_rejected_before_download(self):
        with patch('pilot.historical.download_bars') as download:
            with self.assertRaisesRegex(ValueError,'contract'):
                load_history(object(),{'id':'MNQ-B'},START,END,self.root,self.cache,self.cancel,lambda *args: None)
        download.assert_not_called()

    def test_fragmented_cache_falls_back_to_single_range(self):
        end=START+timedelta(minutes=40)
        sparse=[Bar((START+timedelta(minutes=i)).isoformat(),23000,23001,22999,23000,1) for i in range(0,40,2)]
        self.cache.save(sparse,START,end,self.cancel)
        with patch('pilot.historical.download_bars',side_effect=lambda c,k,l,r,p,*args: write_bars(p,sparse)) as download:
            rows,reused=load_history(object(),{'id':'MNQ-EXPIRY-A'},START,end,self.root,self.cache,self.cancel,lambda *args: None)
        download.assert_called_once()
        self.assertEqual(download.call_args.args[2:4],(START,end))
        self.assertEqual(rows,sparse)
        self.assertEqual(reused,0)

    def test_tampered_data_identity_schema_and_partial_flag_are_misses(self):
        self.save()
        original = json.loads(self.cache.path.read_text())
        for key, value in [('csv',original['csv']+'bad'),('contract_id','MNQ-B'),
                           ('schema_version',2),('provider','other'),('include_partial',True),
                           ('resolution_seconds',300),('end_exclusive','2099-01-01T00:00:00Z')]:
            with self.subTest(field=key):
                document = dict(original)
                document[key] = value
                self.cache.path.write_text(json.dumps(document))
                self.assertEqual(self.cache.load(START,END), [])
        self.cache.path.write_text('{truncated')
        self.assertEqual(self.cache.load(START,END), [])

    def test_invalid_duplicate_or_partial_bars_rejected_on_load(self):
        for rows in [bars()+bars()[-1:], [Bar(START.replace(second=30).isoformat(),23000,23002,22999,23001,100)]]:
            self.save(rows)
            self.assertEqual(self.cache.load(START,END), [])

    def test_cancelled_save_and_failed_replace_preserve_previous_cache(self):
        self.save()
        previous = self.cache.path.read_bytes()
        self.cancel.set()
        self.assertFalse(self.cache.save([],START,END,self.cancel))
        self.cancel.clear()
        with patch.object(Path,'replace',side_effect=OSError('test locked file')):
            with self.assertRaises(OSError):
                self.cache.save([],START,END,self.cancel)
        self.assertEqual(self.cache.path.read_bytes(), previous)
        self.assertEqual(list(self.cache.path.parent.glob('*.tmp')), [])

    def test_missing_ranges_refetch_holes_without_synthesizing_bars(self):
        self.save(bars()[:5]+bars()[10:])
        requested = []
        def download(client, contract, left, right, path, cancel, progress):
            requested.append((left,right))
            write_bars(path,bars()[5:10])
        with patch('pilot.historical.download_bars',side_effect=download):
            rows,reused = load_history(object(),{'id':'MNQ-EXPIRY-A'},START,END,self.root,self.cache,self.cancel,lambda *args: None)
        self.assertEqual(requested,[(START+timedelta(minutes=5),START+timedelta(minutes=10))])
        self.assertEqual(reused,15)
        self.assertEqual(rows,bars())

    def test_missing_range_still_empty_is_not_cached_as_complete(self):
        self.save(bars()[10:])
        with patch('pilot.historical.download_bars',side_effect=lambda c,k,l,r,p,*args: write_bars(p,[])) as download:
            rows,_ = load_history(object(),{'id':'MNQ-EXPIRY-A'},START,END,self.root,self.cache,self.cancel,lambda *args: None)
        self.assertEqual(rows,bars()[10:])
        self.assertEqual(missing_ranges(rows,START,END),[(START,START+timedelta(minutes=10))])
        download.assert_called_once()

    def test_cancelled_download_does_not_return_or_publish_partial_data(self):
        def download(*args):
            self.cancel.set()
        with patch('pilot.historical.download_bars',side_effect=download):
            with self.assertRaises(InterruptedError):
                load_history(object(),{'id':'MNQ-EXPIRY-A'},START,END,self.root,self.cache,self.cancel,lambda *args: None)
        self.assertFalse(self.cache.path.exists())

    def test_out_of_range_provider_rows_are_rejected(self):
        self.save(bars()[10:])
        with patch('pilot.historical.download_bars',side_effect=lambda c,k,l,r,p,*args: write_bars(p,bars())):
            with self.assertRaisesRegex(ValueError,'outside'):
                load_history(object(),{'id':'MNQ-EXPIRY-A'},START,END,self.root,self.cache,self.cancel,lambda *args: None)

    def test_cache_and_original_seed_produce_identical_market_features(self):
        self.save()
        original, cached = Market(paper_config(Config(),'all','scalp')), Market(paper_config(Config(),'all','scalp'))
        seed_market(original,prepare_history(bars(),END))
        seed_market(cached,prepare_history(self.cache.load(START,END),END))
        for minute in range(6):
            p = Print(END+timedelta(minutes=minute),23001+minute*.25,7,1)
            original.update(p)
            cached.update(p)
            self.assertEqual(original.snapshot(),cached.snapshot())
            self.assertEqual(original.signals(original.cfg),cached.signals(cached.cfg))


class CoverageTests(unittest.TestCase):
    def test_gaps_and_tail_do_not_claim_complete_session(self):
        quality = observed_coverage(bars()[:5]+bars()[10:],START,END)
        self.assertEqual(quality['unobserved_minutes'],5)
        self.assertEqual(quality['contiguous_tail_minutes'],10)
        self.assertEqual(quality['session_coverage'],'unverified')
        self.assertEqual(len(quality['unobserved_intervals']),1)

    def test_empty_coverage_and_duplicate_rows(self):
        quality = observed_coverage([],START,END)
        self.assertEqual(quality['unobserved_minutes'],20)
        self.assertEqual(quality['contiguous_tail_minutes'],0)
        with self.assertRaises(ValueError):
            observed_coverage(bars()+bars()[-1:],START,END)

    def test_utc_normalization_at_both_dst_transitions(self):
        for text in ['2025-03-09T01:59:00-05:00','2025-11-02T01:59:00-04:00']:
            start=stamp(text)
            rows=[Bar((start+timedelta(minutes=i)).isoformat(),23000,23001,22999,23000,1) for i in range(3)]
            quality=observed_coverage(rows,start,start+timedelta(minutes=3))
            self.assertEqual(quality['unobserved_minutes'],0)
            self.assertEqual(quality['contiguous_tail_minutes'],3)


class EventTests(unittest.TestCase):
    def event(self, **overrides):
        fields=dict(contract_id='MNQ-A',connection_id='connection-A',sequence=1,
                    received_at=START,timestamp=START,price=23000,volume=3,side=1)
        fields.update(overrides)
        return TradeEvent(**fields)

    def test_immutable_event_round_trip_and_receipt_identity(self):
        first=self.event()
        second=self.event(sequence=2)
        self.assertEqual(first.to_print(),Print(START,23000,3,1))
        self.assertNotEqual(first.metadata()['event_id'],second.metadata()['event_id'])
        self.assertEqual(first.timestamp,second.timestamp)  # Equal-time trades are not deduplicated.
        with self.assertRaises(FrozenInstanceError):
            first.price=1
        json.dumps(first.metadata(),allow_nan=False)

    def test_invalid_identity_price_or_naive_time_rejected(self):
        for fields in [dict(contract_id=''),dict(sequence=0),dict(sequence=True),dict(price=23000.1),
                       dict(received_at=START.replace(tzinfo=None)),dict(provider='other')]:
            with self.subTest(fields=fields),self.assertRaises(ValueError):
                self.event(**fields)

    def test_ingress_rejects_wrong_contract_epoch_and_stopped_feed(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            shutil.copy(ROOT/'config.json',root/'config.json')
            app=App(root)
            try:
                app.contract={'id':'MNQ-A'};app.connection_id='connection-A'
                with patch.object(app,'receive') as receive:
                    app.receive_event(self.event(contract_id='MNQ-B'))
                    app.receive_event(self.event(connection_id='connection-B'))
                    receive.assert_not_called()
                    app.receive_event(self.event())
                    receive.assert_called_once_with(Print(START,23000,3,1),event=self.event())
                    self.assertEqual(app.last_market_event['contract_id'],'MNQ-A')
                    app.stop()
                    app.receive_event(self.event(sequence=2))
                    receive.assert_called_once()
            finally:
                app.close()

    def test_connected_stream_wraps_each_equal_time_print_without_deduplication(self):
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);shutil.copy(ROOT/'config.json',root/'config.json')
            app=App(root)
            def stream(client,contract,receive,*args,**kwargs):
                result=Mock()
                result.run.side_effect=lambda: [receive(Print(START,23000,3,1)) for _ in range(2)]
                return result
            try:
                with patch('pilot.server.ProjectX') as client,patch('pilot.server.TradeStream',side_effect=stream),patch.object(app,'begin_history'),patch.object(app,'receive') as receive:
                    client.return_value.select_mnq.return_value={'id':'MNQ-A','name':'MNQ'}
                    app.connect();app.thread.join(3)
                    self.assertFalse(app.thread.is_alive())
                    self.assertEqual(receive.call_count,2)
                    self.assertEqual(app.last_market_event['sequence'],2)
                    self.assertEqual(app.last_market_event['contract_id'],'MNQ-A')
                    self.assertEqual(app.last_market_event['connection_id'],app.connection_id)
            finally:
                app.stop()
                if app.thread:app.thread.join(3)
                app.close()
