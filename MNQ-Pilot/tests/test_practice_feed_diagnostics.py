from dataclasses import asdict
from datetime import timedelta
import json
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from pilot.practice_candidate import CandidateRun, main
from pilot.practice_candidate_feed import CandidateFeed
from pilot.practice_candidate_client import CandidateClient
from pilot.practice_records import RunJournal, write_once, digest, verified_events
from pilot.practice_readback import ReadbackResult
from pilot.domain import Config
from pilot.sessions import paper_config
from test_practice_candidate import NOW, POLICY, SPEC, path
from test_practice_readback import flat


class FeedDiagnosticTests(unittest.TestCase):
    def exercise(self, tail):
        messages = ['{}\x1e', json.dumps({'type':3,'invocationId':'quotes'})+'\x1e',
                    json.dumps({'type':3,'invocationId':'trades'})+'\x1e'] + tail
        socket = Mock()
        socket.recv.side_effect = messages
        connect = Mock(return_value=socket)
        feed = CandidateFeed(SimpleNamespace(token='private-secret'), POLICY.contract_id,
                             clock=lambda:NOW, connect=connect)
        feed._run()
        socket.close.assert_called_once()
        connect.assert_called_once()
        return feed

    def test_socket_close_retains_fixed_reason_stage_and_last_receipt(self):
        feed = self.exercise([''])
        d=feed.diagnostics()
        self.assertTrue(d['fault'])
        self.assertEqual((d['fault_reason'],d['fault_stage']),('Socket closed','receive'))
        self.assertEqual(d['last_frame_at'],NOW.isoformat())
        self.assertEqual(d['fault_at'],NOW.isoformat())
        self.assertEqual(d['frames'],3)
        self.assertNotIn('private-secret',json.dumps(d))

    def test_server_close_retains_flags_without_provider_prose(self):
        feed=self.exercise([json.dumps({'type':7,'error':'private-secret','allowReconnect':True})+'\x1e'])
        d=feed.diagnostics()
        self.assertEqual(d['fault_reason'],'Market connection closed')
        self.assertEqual(d['fault_stage'],'market_message')
        self.assertEqual(d['server_close'],{'error_present':True,'allow_reconnect':True})
        self.assertNotIn('private-secret',json.dumps(d))

    def test_decode_and_transport_errors_keep_class_only(self):
        for tail,reason,stage in ((['private-secret\x1e'],'JSONDecodeError','decode_frame'),
                                  ([OSError('private-secret')],'OSError','receive')):
            feed=self.exercise(tail)
            d=feed.diagnostics()
            self.assertEqual((d['fault_reason'],d['fault_stage']),(reason,stage))
            self.assertNotIn('private-secret',json.dumps(d))

    def test_regressing_quote_diagnostic_is_distinct_from_disconnect(self):
        def quote(at):
            return json.dumps({'type':1,'target':'GatewayQuote','arguments':[POLICY.contract_id,
                {'symbol':'F.US.MNQ','timestamp':at.isoformat(),'bestBid':23000.}]})+'\x1e'
        feed=self.exercise([quote(NOW),quote(NOW-timedelta(seconds=1))])
        self.assertEqual(feed.diagnostics()['fault_reason'],'Regressing quote side time')
        self.assertEqual(feed.diagnostics()['fault_stage'],'market_message')

    def test_connect_failure_has_no_token_or_url(self):
        feed=CandidateFeed(SimpleNamespace(token='private-secret'),POLICY.contract_id,
            clock=lambda:NOW,connect=Mock(side_effect=OSError('Bearer private-secret')))
        feed._run()
        d=feed.diagnostics()
        self.assertEqual((d['fault_reason'],d['fault_stage']),('OSError','connect'))
        self.assertNotIn('private-secret',json.dumps(d))


class RunnerDiagnosticsTests(unittest.TestCase):
    def test_fault_saved_once_and_final_shutdown_is_not_successful_completion(self):
        with TemporaryDirectory() as folder:
            journal=RunJournal(folder,POLICY,'preview',clock=lambda:NOW)
            try:
                plan={'policy':asdict(POLICY),'mode':'preview','created_at':NOW.isoformat()}
                write_once(journal.path/'plan.json',plan);journal.append('plan',digest=digest(plan))
                api=CandidateClient('local','local',POLICY)
                feed=CandidateFeed(api,POLICY.contract_id,clock=lambda:NOW)
                feed.fault=True;feed.fault_reason='Socket closed';feed.fault_stage='receive'
                run=CandidateRun(api,POLICY,journal,feed,paper_config(Config(),'all','scalp'),SPEC,
                                 path(),150000.,clock=lambda:NOW,sleep=lambda _:None)
                run.market_verified=True
                run.flat_reads=2;run.last_read=NOW
                worker=Mock(pending=False)
                worker.take.return_value=ReadbackResult(1,NOW,NOW,0,flat(),None)
                worker.close.return_value=True
                with patch('pilot.practice_candidate.ReadbackWorker',return_value=worker),patch.object(api,'mutate') as mutation:
                    result=run.run()
                mutation.assert_not_called()
                self.assertEqual(result['phase'],'stopped_early')
                self.assertEqual(result['reason'],'CONNECTION_FAULT')
                self.assertTrue(result['reconciled_flat'])
                self.assertEqual(result['feed_fault']['fault_reason'],'Socket closed')
                events=verified_events(journal.path)
                self.assertEqual(sum(e['event']=='feed_fault' for e in events),1)
                self.assertFalse(any(e['event']=='mutation_intent' for e in events))
                self.assertEqual(result['warmup'],{'completed_minutes':0,'required_minutes':16,'history_ready':False})
            finally:journal.close()

    def test_preview_duration_cannot_change_execution_duration(self):
        for args in (['--preview-seconds','59'],['--preview-seconds','1201'],
                     ['--execute','--preview-seconds','1200']):
            with self.subTest(args=args),patch('pilot.practice_candidate.collect_preflight') as preflight:
                with self.assertRaises(SystemExit):main(args)
                preflight.assert_not_called()


if __name__=='__main__':unittest.main()
