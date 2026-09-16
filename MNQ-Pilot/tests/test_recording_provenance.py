"""Offline migration/restore, atomic receipts and portable contract-safe exports."""
import csv
import shutil
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from pilot.backtest_jobs import BacktestJobs
from pilot.domain import Print, stamp
from pilot.feeds import read_csv
from pilot.historical import inspect_dataset
from pilot.journal import Journal
from pilot.market_data import TradeEvent
from pilot.recording import FIELDS,has_provenance
from pilot.server import App,ROOT


TIME=stamp('2025-09-15T14:00:00Z')


def event(contract='MNQ-A',sequence=1,connection='connection-A'):
    return TradeEvent(contract,connection,sequence,TIME,TIME,23000,3,1)


class ProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.root/'data').mkdir()
        self.path=self.root/'data'/'shadow.sqlite'
        self.journal=self.enterContext(closing(Journal(self.path)))

    def backups(self):
        return list((self.root/'data'/'backups').glob('*.sqlite'))

    def test_backup_restores_committed_wal_and_preserves_legacy_unknown(self):
        self.journal.save('account',{'balance':100})
        self.journal.record_print(Print(TIME,23000,2))
        e=event();self.journal.record_print(e.to_print(),e)
        self.assertEqual(len(self.backups()),1)
        with closing(sqlite3.connect(self.backups()[0])) as restored:
            self.assertEqual(restored.execute('PRAGMA integrity_check').fetchone(),('ok',))
            self.assertFalse(has_provenance(restored))
            self.assertEqual(restored.execute('SELECT COUNT(*) FROM prints').fetchone(),(1,))
            self.assertEqual(restored.execute('SELECT payload FROM state WHERE key="account"').fetchone(),('{"balance": 100}',))
        restored_path=self.root/'restored.sqlite'
        shutil.copy(self.backups()[0],restored_path)
        with closing(Journal(restored_path)) as restored:
            self.assertEqual(restored.load('account'),{'balance':100})
            self.assertEqual(restored.db.execute('SELECT volume FROM prints').fetchall(),[(2,)])
        rows=self.journal.db.execute('SELECT t.id,p.contract_id FROM prints t LEFT JOIN print_provenance p ON p.print_id=t.id ORDER BY t.id').fetchall()
        self.assertEqual(rows,[(1,None),(2,'MNQ-A')])

    def test_backup_failure_prevents_schema_and_receipt_changes(self):
        self.journal.save('account',{'balance':100})
        with patch('pilot.recording.sqlite3.connect',side_effect=OSError('backup blocked')):
            with self.assertRaises(OSError):self.journal.prepare_recording()
        self.assertFalse(has_provenance(self.journal.db))
        self.assertEqual(self.journal.load('account'),{'balance':100})
        self.assertEqual(self.backups(),[])

    def test_duplicate_event_rolls_back_print_and_provenance_together(self):
        e=event();self.journal.record_print(e.to_print(),e)
        with self.assertRaises(sqlite3.IntegrityError):self.journal.record_print(e.to_print(),e)
        self.assertEqual(self.journal.db.execute('SELECT COUNT(*) FROM prints').fetchone(),(1,))
        self.assertEqual(self.journal.db.execute('SELECT COUNT(*) FROM print_provenance').fetchone(),(1,))

    def test_equal_timestamp_distinct_receipts_and_reopen_do_not_duplicate_backup(self):
        for sequence in (1,2):
            e=event(sequence=sequence);self.journal.record_print(e.to_print(),e)
        with closing(Journal(self.path)) as reopened:
            reopened.prepare_recording()
            self.assertEqual(reopened.db.execute('SELECT sequence FROM print_provenance ORDER BY print_id').fetchall(),[(1,),(2,)])
        self.assertEqual(len(self.backups()),1)

    def test_mismatched_envelope_cannot_be_bound_to_print(self):
        with self.assertRaises(ValueError):self.journal.record_print(Print(TIME,23001,3,1),event())
        self.assertFalse(has_provenance(self.journal.db))
        self.assertEqual(self.backups(),[])

    def export(self):
        jobs=BacktestJobs(self.root)
        jobs.recorded();jobs.thread.join(3)
        self.assertFalse(jobs.thread.is_alive())
        self.assertEqual(jobs.job['status'],'complete',jobs.job)
        return jobs

    def test_export_splits_rollover_and_legacy_with_identity_round_trip(self):
        self.journal.record_print(Print(TIME,23000,2))
        for e in (event(),event('MNQ-B',connection='connection-B')):
            self.journal.record_print(e.to_print(),e)
        jobs=self.export()
        self.assertEqual(len(jobs.job['dataset_ids']),3)
        metadata=[]
        for identity in jobs.job['dataset_ids']:
            info,path=jobs.dataset(identity)
            metadata.append(info)
            self.assertEqual(len(list(read_csv(path))),1)
            inspected=inspect_dataset(path,'ticks')
            self.assertEqual(inspected['contract_id'],info['contract_id'])
            with path.open(newline='') as source:
                row=next(csv.DictReader(source))
            if info['contract_id']:
                self.assertEqual(row['received_at'],TIME.isoformat())
                self.assertEqual(row['sequence'],'1')
                self.assertEqual(info['provenance_status'],'recorded')
            else:self.assertEqual(info['provenance_status'],'unknown')
        self.assertEqual({m['contract_id'] for m in metadata},{None,'MNQ-A','MNQ-B'})
        self.assertEqual(list(jobs.folder.glob('*.importing')),[])

    def test_legacy_export_is_read_only_and_does_not_trigger_migration(self):
        self.journal.record_print(Print(TIME,23000,2))
        jobs=self.export()
        info,path=jobs.dataset(jobs.job['dataset_id'])
        self.assertEqual(info['provenance_status'],'unknown')
        self.assertIsNone(info['contract_id'])
        self.assertFalse(has_provenance(self.journal.db))
        self.assertEqual(self.backups(),[])

    def test_export_reimport_preserves_contract_metadata_and_print_values(self):
        e=event();self.journal.record_print(e.to_print(),e)
        jobs=self.export()
        before,path=jobs.dataset(jobs.job['dataset_id'])
        jobs.import_csv({'kind':'ticks','name':'portable.csv','csv':path.read_text(encoding='utf-8')})
        jobs.thread.join(3)
        self.assertFalse(jobs.thread.is_alive())
        self.assertEqual(jobs.job['status'],'complete',jobs.job)
        after,imported=jobs.dataset(jobs.job['dataset_id'])
        self.assertEqual(after['contract_id'],before['contract_id'])
        self.assertEqual(list(read_csv(imported)),list(read_csv(path)))


class CsvProvenanceTests(unittest.TestCase):
    def test_partial_provenance_is_rejected_instead_of_assuming_identity(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'ticks.csv'
            path.write_text('timestamp,price,volume,side,contract_id\n2025-09-15T14:00:00Z,23000,3,1,MNQ-A\n',encoding='utf-8')
            with self.assertRaisesRegex(ValueError,'Incomplete'):
                list(read_csv(path))

    def check_rows(self, events):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'ticks.csv'
            with path.open('w',newline='') as output:
                writer=csv.writer(output);writer.writerow(['timestamp','price','volume','side',*FIELDS])
                for e in events:
                    writer.writerow([TIME.isoformat(),23000,3,1,*([e.metadata()[k] for k in FIELDS] if e else ['']*len(FIELDS))])
            return list(read_csv(path))

    def test_mixed_contract_or_unknown_rows_rejected(self):
        for rows in ([event(),event('MNQ-B')],[None,event()],[event(),None]):
            with self.subTest(rows=rows),self.assertRaisesRegex(ValueError,'Mixed'):
                self.check_rows(rows)

    def test_duplicate_receipt_rejected_but_equal_time_trades_preserved(self):
        with self.assertRaisesRegex(ValueError,'sequence'):self.check_rows([event(),event()])
        self.assertEqual(len(self.check_rows([event(),event(sequence=2)])),2)
        self.assertEqual(len(self.check_rows([event(),event(connection='new-connection')])),2)

    def test_live_ingress_records_identity_only_after_existing_freshness_checks(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);shutil.copy(ROOT/'config.json',root/'config.json')
            with closing(App(root)) as app:
                app.change_source('shadow');app.contract={'id':'MNQ-A'};app.connection_id='connection-A';app.bootstrap=True
                with patch('pilot.server.datetime') as clock:
                    clock.now.return_value=TIME
                    app.receive_event(event())
                    clock.now.return_value=stamp('2025-09-16T14:00:00Z')
                    app.receive_event(event(sequence=2))
                self.assertEqual(app.journal.db.execute('SELECT COUNT(*) FROM prints').fetchone(),(1,))
                self.assertEqual(app.journal.db.execute('SELECT contract_id,sequence FROM print_provenance').fetchall(),[('MNQ-A',1)])
                app.stop()
