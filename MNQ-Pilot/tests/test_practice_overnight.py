from dataclasses import asdict, replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pilot.practice_candidate import main
from pilot.practice_policy import PracticePolicy, account_path, entry_plan
import test_practice_candidate as fixtures


class OvernightTests(unittest.TestCase):
    def setUp(self):
        self.policy=replace(fixtures.POLICY, experiment='three-candidate', test_profile='overnight-v1',
                            max_entries=6, duration_minutes=360)

    def test_legacy_policy_and_default_launchers_remain_bounded(self):
        old=asdict(fixtures.POLICY);old.pop('test_profile')
        legacy=PracticePolicy(**old)
        self.assertEqual((legacy.test_profile,legacy.max_entries,legacy.duration_minutes),('standard',3,120))
        with self.assertRaises(ValueError): replace(legacy,max_entries=6,duration_minutes=360)
        with self.assertRaises(ValueError): replace(legacy,test_profile='overnight-v1',max_entries=6,duration_minutes=360)

    def test_exact_approved_envelope_only(self):
        for changes in ({'max_entries':7},{'max_entries':True},{'duration_minutes':361},
                        {'max_losses':3},{'daily_loss':2000.},{'trade_risk':500.},
                        {'hold_seconds':3600},{'entry_seconds':60},{'reserve':0.},
                        {'test_profile':'unknown'},{'max_contracts':20}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):replace(self.policy,**changes)

    def test_prior_attempts_and_losses_carry_into_overnight_profile(self):
        records=[{'mode':'execute','status':'stopped','reconciled_flat':True,
                  'start_balance':150000.,'end_balance':150455.6,'trading_day':'2026-10-05',
                  'entries':3,'losses':1}]
        carry=account_path(records,150455.6,fixtures.NOW)
        self.assertEqual((carry['entries'],carry['losses']),(3,1))
        for count in (3,4,5):
            entry_plan(self.policy,fixtures.signal(),fixtures.prices(),{**carry,'entries':count},fixtures.NOW)
        for changes in ({'entries':6},{'losses':2},{'day_net':-1000.},{'day_net':1500.},{'net':-1800.}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                entry_plan(self.policy,fixtures.signal(),fixtures.prices(),{**carry,**changes},fixtures.NOW)

    def test_profile_does_not_change_signal_geometry_or_quantity(self):
        baseline=replace(fixtures.POLICY,experiment='three-candidate')
        args=(fixtures.signal(),fixtures.prices(),fixtures.path(),fixtures.NOW)
        self.assertEqual(entry_plan(baseline,*args),entry_plan(self.policy,*args))

    def test_prepare_is_separate_disarmed_and_never_overwrites(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp); reports=root/'reports'/'practice-runs'; reports.mkdir(parents=True)
            cert=root/'reports'/'practice-certification';cert.mkdir()
            (cert/'smoke-manifest.json').write_text(json.dumps({'account_id':123,'account_name':fixtures.POLICY.account_name,'contract_id':fixtures.POLICY.contract_id}))
            standard=reports/'candidate-team-manifest.json';standard.write_text('{"preserved":true}')
            with patch('pilot.practice_candidate.ROOT',root),patch('pilot.practice_candidate.REPORTS',reports),patch('pilot.practice_candidate.source_hashes',return_value={'test':'hash'}):
                self.assertEqual(main(['--prepare','--team','--overnight']),0)
                with self.assertRaises(FileExistsError):main(['--prepare','--team','--overnight'])
            m=json.loads((reports/'candidate-overnight-manifest.json').read_text())
            self.assertEqual((m['policy']['max_entries'],m['policy']['duration_minutes']),(6,360))
            self.assertFalse(m['policy']['approved']);self.assertIsNone(m['baseline_review']);self.assertIsNone(m['expires_at'])
            self.assertEqual(standard.read_text(),'{"preserved":true}')

    def test_wrong_launcher_profile_refused_before_credentials(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'candidate-team-manifest.json').write_text(json.dumps({'policy':asdict(self.policy)}))
            with patch('pilot.practice_candidate.REPORTS',root),patch('pilot.credentials.collect_credentials') as credentials:
                self.assertEqual(main(['--team']),1)
                credentials.assert_not_called()
        with self.assertRaises(SystemExit):main(['--overnight'])


if __name__=='__main__':unittest.main()
