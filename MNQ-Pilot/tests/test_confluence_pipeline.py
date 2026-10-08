from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pilot.confluence_pipeline import audit_sources, pipeline_status, run_campaign, seal, PipelineError, main
from pilot.market_data import TradeEvent

AT = datetime(2026,1,5,12,tzinfo=timezone.utc)
ID = 'campaign-20261008T120000Z-00000001'


def capture(root, index=0, *, stop='duration_limit', ack=True, rows=130):
    at = AT+timedelta(days=index)
    name = 'orderflow-'+at.strftime('%Y%m%dT%H%M%SZ')+'-'+f'{index:08x}'
    path = root/name; path.mkdir(parents=True)
    connection = f'connection-{index}'
    plan = {'schema_version':1,'mode':'market_only','created_at':(at-timedelta(seconds=1)).isoformat(),
            'seconds':1800,'max_events':1000,'connection_id':connection,'broker_orders_enabled':False,
            'source_sha256':{'source.py':'1'*64}}
    (path/'plan.json').write_text(json.dumps(plan))
    (path/'contract.json').write_text(json.dumps({'id':'MNQZ26','name':'MNQZ26','tickSize':.25,'tickValue':.5}))
    records=[]
    for i in range(rows):
        when=at+timedelta(seconds=i)
        event=TradeEvent('MNQZ26',connection,i+1,when,when,1000+(1 if index%2 else -1)*i*.25,1,1)
        records.append({'kind':'trade','identity':event.metadata(),'processed_at':when.isoformat()})
    raw=''.join(json.dumps(v)+'\n' for v in records).encode()
    (path/'receipts.jsonl').write_bytes(raw)
    final={'schema_version':1,'status':'archived','finished_at':(at+timedelta(seconds=rows)).isoformat(),
           'stop_reason':stop,'receipts':rows,'receipts_sha256':hashlib.sha256(raw).hexdigest(),
           'subscriptions_acknowledged':ack,'broker_orders_enabled':False,'pre_ack_depth':0}
    (path/'FINAL.json').write_text(json.dumps(final))
    return path


def campaign(paths, root, **kwargs):
    return run_campaign(paths,reports_root=root/'reports',commission_per_side_usd=.75,
                        slippage_per_side_usd=.5,max_trials=12,campaign_id=ID,**kwargs)


class ConfluencePipelineTests(unittest.TestCase):
    def test_latest_launcher_does_not_skip_incomplete_capture(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            capture(root/'reports'/'orderflow', 0)
            newest = capture(root/'reports'/'orderflow', 1)
            (newest/'FINAL.json').unlink()
            result = {'status':'blocked','campaign_id':'test','eligible_sessions':0,'observations':0,'blockers':['incomplete']}
            with patch('pilot.confluence_pipeline.ROOT', root), \
                 patch('pilot.confluence_pipeline.run_campaign', return_value=result) as run:
                self.assertEqual(main(['--latest-capture','--commission-per-side-usd','.75','--slippage-per-side-usd','.50']), 1)
            self.assertEqual(run.call_args.args[0], [newest])

    def test_latest_launcher_requires_capture_before_research(self):
        with tempfile.TemporaryDirectory() as directory:
            with patch('pilot.confluence_pipeline.ROOT', Path(directory)), \
                 patch('pilot.confluence_pipeline.run_campaign') as run:
                with self.assertRaises(SystemExit):
                    main(['--latest-capture','--commission-per-side-usd','.75','--slippage-per-side-usd','.50'])
                run.assert_not_called()

    def test_stream_audit_preserves_time_identity_and_volume(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); source=capture(root/'sources')
            before=(source/'receipts.jsonl').read_bytes()
            audit=audit_sources([source])
            self.assertEqual(audit['source_counts'],{'accepted':1,'excluded':0,'invalid':0})
            summary=audit['sources'][0]
            self.assertEqual(summary['trade_volume'],130)
            self.assertTrue(summary['volume_conserved'])
            self.assertEqual(summary['missing_event_kinds'],['quote','depth'])
            self.assertFalse(summary['synchronized_depth_verified'])
            self.assertEqual(audit['observed_session_count'],1)
            self.assertEqual((source/'receipts.jsonl').read_bytes(),before)

    def test_single_session_campaign_is_immutable_honestly_insufficient_and_visible(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); source=capture(root/'sources')
            result=campaign([source],root)
            self.assertEqual(result['status'],'insufficient_data')
            self.assertEqual(result['eligible_sessions'],1)
            self.assertEqual(result['required_sessions'],15)
            self.assertEqual(result['observations'],2)
            self.assertEqual(result['sessions_remaining'],14)
            doc=pipeline_status(root/'reports')
            self.assertEqual(doc['research_report']['status'],'insufficient_data')
            self.assertIn('report_sha256',doc['research_report'])
            self.assertFalse(doc['execution_authorized'])
            with self.assertRaises(FileExistsError):campaign([source],root)
            self.assertFalse((root/'data'/'confluence-holdouts').exists())

    def test_invalid_hash_count_partial_or_missing_final_blocks_before_research(self):
        for defect in ('hash','count','partial','missing'):
            with self.subTest(defect=defect),tempfile.TemporaryDirectory() as directory:
                root=Path(directory);source=capture(root/'sources')
                final=json.loads((source/'FINAL.json').read_text())
                if defect=='hash':final['receipts_sha256']='0'*64
                if defect=='count':final['receipts']-=1
                if defect=='partial':
                    raw=(source/'receipts.jsonl').read_bytes()[:-1]
                    (source/'receipts.jsonl').write_bytes(raw)
                    final['receipts_sha256']=hashlib.sha256(raw).hexdigest()
                (source/'FINAL.json').write_text(json.dumps(final))
                if defect=='missing':(source/'FINAL.json').unlink()
                with patch('pilot.confluence_pipeline.run_research') as research:
                    result=campaign([source],root)
                self.assertEqual(result['status'],'blocked')
                self.assertEqual(result['source_counts']['invalid'],1)
                research.assert_not_called()
                self.assertTrue((root/'reports'/'confluence-pipeline'/ID/'audit.json').exists())

    def test_unsuccessful_or_unacknowledged_capture_is_retained_excluded(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            a=capture(root/'sources',stop='capture_fault_FeedError')
            b=capture(root/'sources',1,ack=False)
            result=campaign([a,b],root)
            self.assertEqual(result['status'],'blocked')
            self.assertEqual(result['source_counts']['excluded'],2)
            self.assertIn('capture_stop_not_successful',result['blockers'])
            self.assertIn('subscriptions_not_acknowledged',result['blockers'])

    def test_duplicate_sources_and_combined_bytes_fail_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); a=capture(root/'sources'); b=capture(root/'sources',1)
            self.assertEqual(audit_sources([a,a])['status'],'invalid')
            bound=max((a/'receipts.jsonl').stat().st_size,(b/'receipts.jsonl').stat().st_size)+1
            with patch('pilot.confluence_pipeline.MAX_DATASET_BYTES',bound):
                audit=audit_sources([a,b])
            self.assertEqual(audit['source_counts']['invalid'],2)
            self.assertIn('combined_source_byte_bound',audit['blockers'])

    def test_mutation_after_build_retains_failed_campaign_without_evaluation(self):
        from pilot.confluence_dataset import build_dataset
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); source=capture(root/'sources')
            def change(*args,**kwargs):
                result=build_dataset(*args,**kwargs)
                with (source/'receipts.jsonl').open('ab') as handle:handle.write(b'\n')
                return result
            with patch('pilot.confluence_pipeline.build_dataset',side_effect=change), patch('pilot.confluence_pipeline.run_research') as research:
                result=campaign([source],root)
            self.assertEqual(result['status'],'failed')
            self.assertIn('source_changed_after_audit',result['blockers'])
            research.assert_not_called()
            self.assertTrue((root/'reports'/'confluence-pipeline'/ID/'dataset.jsonl').exists())

    def test_report_and_audit_tampering_cannot_enter_status_projection(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);source=capture(root/'sources')
            result=campaign([source],root)
            report=root/'reports'/result['research_report']
            report.write_text(report.read_text().replace('insufficient_data','research_only'))
            self.assertEqual(pipeline_status(root/'reports')['status'],'invalid')
            self.assertEqual(pipeline_status(root/'reports',campaign_id='../escape')['status'],'invalid')

    def test_absent_and_incomplete_campaign_status_is_read_only(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            self.assertEqual(pipeline_status(root/'reports')['status'],'unavailable')
            self.assertFalse((root/'reports').exists())
            (root/'reports'/'confluence-pipeline'/ID).mkdir(parents=True)
            self.assertEqual(pipeline_status(root/'reports')['status'],'incomplete')
            self.assertEqual(list((root/'reports'/'confluence-pipeline'/ID).iterdir()),[])

    def test_practice_requires_opt_in_and_symlinks_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            source=root/'practice-run-20261008T120000Z-00000001';source.mkdir()
            self.assertEqual(audit_sources([source])['source_counts']['excluded'],1)
            with patch.object(Path,'is_symlink',return_value=True):
                audit=audit_sources([source],allow_practice=True)
            self.assertEqual(audit['blockers'],['symlink_or_junction_not_permitted'])

    def test_full_session_inventory_uses_existing_fixed_research_gate(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            paths=[capture(root/'sources',i) for i in range(15)]
            from pilot.confluence_research import run_research
            with patch('pilot.confluence_pipeline.run_research',wraps=run_research) as research:
                result=campaign(paths,root)
            self.assertEqual(research.call_args.kwargs['minimum_sessions'],15)
            self.assertEqual(result['eligible_sessions'],15)
            self.assertEqual(result['observations'],30)
            self.assertIn(result['status'],('research_only','insufficient_data'))
            self.assertFalse(result['promotion_eligible'])
            if result['status']=='research_only':
                self.assertIn('shared_versioned_gap_and_sampling_parity_required',result['blockers'])
            self.assertEqual(pipeline_status(root/'reports')['status'],result['status'])

    def test_invalid_costs_do_not_create_campaign(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            with self.assertRaises(PipelineError):
                run_campaign([],reports_root=root,commission_per_side_usd=float('nan'),slippage_per_side_usd=0)
            self.assertEqual(list(root.iterdir()),[])


if __name__=='__main__':unittest.main()
