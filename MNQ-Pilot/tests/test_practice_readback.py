from datetime import timedelta
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from pilot.domain import Config, stamp
from pilot.market_data import TradeEvent
from pilot.practice_candidate import CandidateRun
from pilot.practice_candidate_client import CandidateClient
from pilot.practice_candidate_feed import CandidateFeed
from pilot.practice_readback import ReadbackWorker, ReadOnlySnapshotClient, ReadbackResult
from pilot.practice_records import RunJournal
from pilot.practice_smoke_feed import Prices
from pilot.sessions import paper_config
from test_practice_candidate import NOW, POLICY, SPEC, path


def flat():
    return {'positions':[], 'open':[], 'orders':[], 'trades':[], 'account':{'balance':150000.}}


class ReadbackTests(unittest.TestCase):
    def test_read_only_routes_and_cancellation_stop_next_endpoint(self):
        api=Mock(); cancel=Event(); client=ReadOnlySnapshotClient(api,cancel)
        with self.assertRaisesRegex(ValueError,'read-only'):client.call('Order/place',{})
        api.call.assert_not_called()
        api.call.side_effect=lambda *_:cancel.set()
        with self.assertRaisesRegex(ValueError,'cancelled'):client.call('Order/search',{})
        with self.assertRaisesRegex(ValueError,'cancelled'):client.accounts()
        self.assertEqual(api.call.call_count,1)

    def test_result_is_delivered_once_and_shutdown_joins(self):
        entered,release=Event(),Event()
        def reader(*_):entered.set();release.wait(2);return flat()
        worker=ReadbackWorker(None,POLICY,NOW,reader=reader)
        try:
            worker.request();self.assertTrue(entered.wait(1))
            with self.assertRaises(ValueError):worker.request()
            self.assertIsNone(worker.take());release.set()
            end=time.monotonic()+2; result=None
            while result is None and time.monotonic()<end:
                result=worker.take();time.sleep(.005)
            self.assertIsNotNone(result);self.assertEqual(result.sequence,1)
            self.assertEqual(result.snapshot,flat());self.assertFalse(worker.pending)
            self.assertIsNone(worker.take())
        finally:release.set();self.assertTrue(worker.close())
        self.assertFalse(worker.thread.is_alive())

    def test_worker_failure_is_sanitized_and_not_retried(self):
        reader=Mock(side_effect=RuntimeError('private provider text'))
        worker=ReadbackWorker(None,POLICY,NOW,reader=reader)
        try:
            worker.request();end=time.monotonic()+2;result=None
            while result is None and time.monotonic()<end:
                result=worker.take();time.sleep(.005)
            self.assertEqual(result.error,'RuntimeError');self.assertIsNone(result.snapshot)
            self.assertEqual(reader.call_count,1)
        finally:self.assertTrue(worker.close())

    def test_expired_failed_and_overlong_results_halt_without_mutations(self):
        for age,elapsed,error in ((3,1,None),(0,11,None),(0,1,'RuntimeError')):
            with self.subTest(age=age,elapsed=elapsed,error=error),TemporaryDirectory() as tmp:
                journal=RunJournal(tmp,POLICY,'preview',clock=lambda:NOW)
                api=CandidateClient('local','local',POLICY)
                feed=CandidateFeed(api,POLICY.contract_id,clock=lambda:NOW)
                worker=Mock(pending=False)
                worker.take.return_value=ReadbackResult(1,NOW-timedelta(seconds=elapsed+age),NOW-timedelta(seconds=age),elapsed,flat(),error)
                worker.close.return_value=True
                run=CandidateRun(api,POLICY,journal,feed,paper_config(Config(),'all','scalp'),SPEC,path(),150000.,clock=lambda:NOW)
                try:
                    with patch('pilot.practice_candidate.ReadbackWorker',return_value=worker),patch('pilot.practice_candidate.market_reason',return_value=None),patch.object(feed,'snapshot',return_value=Prices(23000.,23000.25,23000.,NOW,NOW,NOW,NOW)),patch.object(api,'mutate') as mutate:
                        result=run.run()
                    self.assertEqual(result['status'],'review_required');self.assertFalse(result['reconciled_flat'])
                    self.assertEqual(run.flat_reads,0);mutate.assert_not_called();worker.close.assert_called_once()
                    self.assertTrue(api.readback_pending())
                finally:journal.close()

    def test_cancellation_during_endpoint_prevents_the_rest_of_batch(self):
        entered,release=Event(),Event(); api=Mock()
        def endpoint(*_):entered.set();release.wait(2);return {'success':True}
        api.call.side_effect=endpoint
        def reader(client,*_):
            client.call('Order/search',{})
            client.call('Trade/search',{})
        worker=ReadbackWorker(api,POLICY,NOW,reader=reader)
        try:
            worker.request();self.assertTrue(entered.wait(1))
            self.assertFalse(worker.close(timeout=.01))
            release.set();self.assertTrue(worker.close())
            self.assertEqual(api.call.call_count,1)
        finally:release.set();worker.close()

    def test_delayed_account_read_does_not_starve_live_trade_consumer(self):
        start=time.monotonic()
        clock=lambda:NOW+timedelta(seconds=time.monotonic()-start)
        stopped=Event(); first_completed=[]; reads=[]
        def reader(*_):
            reads.append(time.monotonic())
            if len(reads)==1:
                time.sleep(2.15)  # exceeds the unchanged two-second market gate
                first_completed.append(clock())
            return flat()
        with TemporaryDirectory() as tmp:
            journal=RunJournal(tmp,POLICY,'preview',clock=clock)
            api=CandidateClient('local','local',POLICY)
            feed=CandidateFeed(api,POLICY.contract_id,clock=clock)
            run=CandidateRun(api,POLICY,journal,feed,paper_config(Config(),'all','scalp'),
                             SPEC,path(),150000.,clock=clock,preview_seconds=2.4)
            run.market=SimpleNamespace(atr=None,update=lambda _:None,signals=lambda _:[])
            run.phase='waiting_for_market'
            def produce():
                seq=0
                while not stopped.wait(.02):
                    seq+=1;t=clock()
                    feed.events.put(TradeEvent(POLICY.contract_id,'test',seq,t,t,23000.,1,-1))
            producer=Thread(target=produce);producer.start()
            def quote():
                t=clock();return Prices(23000.,23000.25,23000.,t,t,t,t)
            factory=lambda *a,**kw:ReadbackWorker(*a,**kw,reader=reader)
            try:
                with patch('pilot.practice_candidate.ReadbackWorker',side_effect=factory),patch('pilot.practice_candidate.market_reason',return_value=None),patch.object(feed,'snapshot',side_effect=quote),patch.object(api,'mutate') as mutate:
                    result=run.run()
                mutate.assert_not_called()
                self.assertEqual(result['status'],'stopped');self.assertEqual(result['phase'],'completed')
                self.assertTrue(result['reconciled_flat']);self.assertGreaterEqual(len(reads),2)
                self.assertFalse(any(e['event']=='coverage_reset' for e in run.events))
                rows=[json.loads(line) for line in (journal.path/'receipts.jsonl').read_text().splitlines()]
                self.assertGreater(sum(stamp(r['processed_at'])<first_completed[0] for r in rows),20)
                self.assertLess(max((stamp(r['processed_at'])-stamp(r['identity']['received_at'])).total_seconds() for r in rows),2)
                self.assertFalse(run.readbacks.thread.is_alive())
            finally:
                stopped.set();producer.join(2);journal.close()


if __name__=='__main__':unittest.main()
