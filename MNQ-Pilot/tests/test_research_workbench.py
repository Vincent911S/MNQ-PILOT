import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pilot import research_workbench as workbench


class ResearchWorkbenchTests(unittest.TestCase):
    def test_lists_only_explicit_finalized_orderflow_folders(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            market = root / 'orderflow'
            market.mkdir()
            good = market / 'orderflow-20261008T191242Z-78a5f395'
            good.mkdir()
            (good / 'FINAL.json').write_text('{}')
            incomplete = market / 'orderflow-20261009T191242Z-78a5f395'
            incomplete.mkdir()
            unrelated = market / 'practice-run-20261008T191242Z-78a5f395'
            unrelated.mkdir()
            (unrelated / 'FINAL.json').write_text('{}')
            self.assertEqual(workbench.archives(root), [good])

    def test_archive_inventory_excludes_paths_rejected_as_links(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            good = root / 'orderflow' / 'orderflow-20261008T191242Z-78a5f395'
            good.mkdir(parents=True)
            (good / 'FINAL.json').write_text('{}')
            with patch.object(workbench.confluence_pipeline, '_no_links',
                              side_effect=workbench.confluence_pipeline.PipelineError('linked')):
                self.assertEqual(workbench.archives(root), [])

    def test_selection_rejects_empty_duplicate_and_out_of_range(self):
        available = [Path('one'), Path('two')]
        self.assertEqual(workbench.select_archives('2, 1', available), [available[1], available[0]])
        for answer in ('', '1,1', '0', '3', '1, x'):
            with self.subTest(answer=answer), self.assertRaises(ValueError):
                workbench.select_archives(answer, available)

    def test_campaign_forwards_explicit_selection_and_frozen_limits(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            market = root / 'orderflow'
            market.mkdir()
            selected = []
            for suffix in ('78a5f395', '78a5f396'):
                folder = market / f'orderflow-20261008T191242Z-{suffix}'
                folder.mkdir()
                (folder / 'FINAL.json').write_text('{}')
                selected.append(folder)
            answers = iter(('1', '2,1', 'R'))
            with patch.object(workbench.confluence_pipeline, 'run_campaign', return_value={
                    'campaign_id': 'campaign-test', 'status': 'insufficient_data', 'blockers': []}) as campaign:
                self.assertEqual(workbench.run(read=lambda _: next(answers), write=lambda _: None, reports=root), 0)
            campaign.assert_called_once_with([selected[1], selected[0]],
                commission_per_side_usd=0.75, slippage_per_side_usd=0.50,
                max_trials=500, allow_practice=False, reports_root=root)

    def test_audit_only_never_starts_campaign(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            folder = root / 'orderflow' / 'orderflow-20261008T191242Z-78a5f395'
            folder.mkdir(parents=True)
            (folder / 'FINAL.json').write_text('{}')
            answers = iter(('1', '1', 'A'))
            with patch.object(workbench.confluence_pipeline, 'audit_sources', return_value={
                    'status': 'accepted', 'blockers': []}) as audit, \
                 patch.object(workbench.confluence_pipeline, 'run_campaign') as campaign:
                self.assertEqual(workbench.run(read=lambda _: next(answers), write=lambda _: None, reports=root), 0)
            audit.assert_called_once_with([folder], allow_practice=False)
            campaign.assert_not_called()

    def test_reference_import_forwards_exact_provenance_without_shell(self):
        answers = iter(('2', 'export.csv', 'MNQZ6', 'CME_MINI:MNQ1!', 'vwap-1',
                        'session UTC, upper 1 sigma', '2026-10-08 session', '60',
                        '2026-10-08T19:45:00+00:00', 'time', 'VWAP', '', 'upper'))
        with patch.object(workbench.chart_reference_import, 'main', return_value=0) as imported:
            self.assertEqual(workbench.run(read=lambda _: next(answers), write=lambda _: None), 0)
        args = imported.call_args.args[0]
        self.assertEqual(args[:4], ['--input', 'export.csv', '--contract-id', 'MNQZ6'])
        self.assertIn('--captured-at', args)
        self.assertNotIn('--upper-column', args)
        self.assertEqual(args[-2:], ['--lower-column', 'upper'])

    def test_reference_import_parser_rejection_is_reported(self):
        answers = iter(('2',) + ('value',) * 12)
        messages = []
        with patch.object(workbench.chart_reference_import, 'main', side_effect=SystemExit(2)):
            self.assertEqual(workbench.run(read=lambda _: next(answers), write=messages.append), 1)
        self.assertTrue(any('Import rejected' in message for message in messages))

    def test_shadow_requires_explicit_existing_model_and_run(self):
        with tempfile.TemporaryDirectory() as temp:
            model = Path(temp) / 'model.json'
            model.write_text('{}')
            run_id = 'orderflow-20261008T191242Z-78a5f395'
            answers = iter(('3', str(model), run_id))
            with patch.object(workbench.WorkspaceRepository, 'runs', return_value=[(Path(run_id), Path('receipts.jsonl'))]), \
                 patch.object(workbench.confluence_shadow, 'run_shadow', return_value=Path('evidence')) as shadow:
                self.assertEqual(workbench.run(read=lambda _: next(answers), write=lambda _: None), 0)
            shadow.assert_called_once_with(workbench.ROOT, model, run_id=run_id, seconds=300)

    def test_shadow_missing_model_or_run_rejects_before_output(self):
        with tempfile.TemporaryDirectory() as temp:
            model = Path(temp) / 'model.json'
            model.write_text('{}')
            for answers in (('3', str(model.with_name('missing.json')), 'orderflow-20261008T191242Z-78a5f395'),
                            ('3', str(model), 'latest'),
                            ('3', str(model), 'orderflow-20261008T191242Z-78a5f395')):
                with self.subTest(answers=answers), \
                     patch.object(workbench.WorkspaceRepository, 'runs', return_value=[]), \
                     patch.object(workbench.confluence_shadow, 'run_shadow') as shadow:
                    prompts = iter(answers)
                    self.assertEqual(workbench.run(read=lambda _: next(prompts), write=lambda _: None), 1)
                    shadow.assert_not_called()

    def test_invalid_choice_and_missing_sources_do_not_invoke_pipeline(self):
        with tempfile.TemporaryDirectory() as temp:
            for answers in (('bad',), ('1',)):
                with self.subTest(answers=answers), \
                     patch.object(workbench.confluence_pipeline, 'run_campaign') as campaign:
                    prompts = iter(answers)
                    self.assertEqual(workbench.run(read=lambda _: next(prompts),
                                                   write=lambda _: None, reports=Path(temp)), 1)
                    campaign.assert_not_called()


if __name__ == '__main__':
    unittest.main()
