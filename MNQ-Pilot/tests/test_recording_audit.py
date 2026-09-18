"""Synthetic-only checks for the bounded, read-only recording evidence audit."""
import hashlib
import io
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from pilot.cli import main
from pilot.domain import Print
from pilot.recording_audit import AuditLimits, RecordingAuditError, audit_recording


STAMP = "2026-09-15T14:00:00+00:00"


class RecordingAuditTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.root / "fixture.sqlite"

    def database(self, provenance=True):
        db = sqlite3.connect(self.path)
        db.execute("CREATE TABLE prints(id INTEGER PRIMARY KEY,timestamp TEXT,price REAL,volume INTEGER,side INTEGER)")
        if provenance:
            db.execute("""CREATE TABLE print_provenance(
                print_id INTEGER PRIMARY KEY,contract_id TEXT,connection_id TEXT,sequence INTEGER,
                received_at TEXT,provider TEXT,schema_version INTEGER)""")
        return db

    def add(self, db, row_id, sequence=1, contract="MNQ-A", connection="epoch-A",
            event_time=STAMP, received=STAMP, price=23000, volume=1, side=1, provenance=True):
        db.execute("INSERT INTO prints VALUES (?,?,?,?,?)", (row_id,event_time,price,volume,side))
        if provenance:
            db.execute("INSERT INTO print_provenance VALUES (?,?,?,?,?,?,?)",
                       (row_id,contract,connection,sequence,received,"projectx",1))

    def audit(self, limits=AuditLimits()):
        return audit_recording(self.path, limits)

    def test_legacy_empty_and_valid_statuses(self):
        with closing(self.database(False)) as db:
            self.add(db,1,provenance=False);db.commit()
        report=self.audit();self.assertEqual(report["status"],"unavailable")
        self.assertEqual(report["counts"]["legacy_unknown_prints_scanned"],1)
        self.path.unlink()
        with closing(self.database()) as db:db.commit()
        self.assertEqual(self.audit()["status"],"unavailable")
        self.path.unlink()
        with closing(self.database()) as db:self.add(db,1);db.commit()
        report=self.audit();self.assertEqual(report["status"],"observed")
        self.assertEqual(report["evidence_scope"],"persisted_prints")
        self.assertFalse(report["controls_trading"])

    def test_partial_invalid_and_dangling_provenance_are_bounded(self):
        with closing(self.database()) as db:
            self.add(db,1)
            db.execute("INSERT INTO prints VALUES (2,?,?,?,?)",(STAMP,23000,1,1))
            db.execute("INSERT INTO print_provenance VALUES (2,'MNQ-A',NULL,2,?,'projectx',1)",(STAMP,))
            self.add(db,3,price=23000.10)
            db.execute("INSERT INTO print_provenance VALUES (99,'MNQ-A','x',1,?,'projectx',1)",(STAMP,))
            db.commit()
        report=self.audit(AuditLimits(max_examples=1))
        self.assertEqual(report["status"],"invalid")
        self.assertEqual(report["anomalies_scanned"]["incomplete_provenance"],{"count":1,"row_id_examples":[2]})
        self.assertEqual(report["anomalies_scanned"]["invalid_print"]["count"],1)
        self.assertEqual(sum(len(v["row_id_examples"]) for v in report["anomalies_scanned"].values())
                         + sum(len(v["row_id_examples"]) for v in report["observations_scanned"].values()),1)
        self.assertEqual(report["counts"]["dangling_provenance_rows_whole_snapshot"],1)

    def test_mixed_identity_sequence_and_epoch_chronology(self):
        with closing(self.database()) as db:
            for args in ((1,3,"MNQ-A","a"),(2,5,"MNQ-A","a"),(3,4,"MNQ-A","a"),
                         (4,5,"MNQ-A","a"),(5,1,"MNQ-A","b"),(6,6,"MNQ-B","a")):
                self.add(db,*args)
            db.commit()
        report=self.audit()
        self.assertEqual(report["status"],"invalid")
        self.assertTrue(report["groups"][0]["unobserved_prefix"])
        self.assertEqual(report["observations_scanned"]["local_receipt_forward_hole"]["count"],1)
        self.assertEqual(report["anomalies_scanned"]["sequence_regression"]["count"],1)
        self.assertEqual(report["anomalies_scanned"]["sequence_duplicate"]["count"],1)
        self.assertEqual(report["anomalies_scanned"]["obsolete_connection_reappearance"]["count"],1)
        self.assertEqual(report["anomalies_scanned"]["connection_across_contracts"]["count"],1)

    def test_forward_hole_alone_is_observed_not_provider_loss(self):
        with closing(self.database()) as db:
            self.add(db,1,sequence=1);self.add(db,2,sequence=3);db.commit()
        report=self.audit()
        self.assertEqual(report["status"],"observed")
        self.assertEqual(report["observations_scanned"]["local_receipt_forward_hole"]["count"],1)
        self.assertEqual(report["provider_delivery_completeness"],"unverified")

    def test_timestamp_and_skew_extrema(self):
        with closing(self.database()) as db:
            self.add(db,1,event_time="2026-09-15T14:00:02Z",received="2026-09-15T14:00:05Z")
            self.add(db,2,sequence=2,event_time="2026-09-15T14:00:01Z",received="2026-09-15T14:00:00Z")
            db.commit()
        report=self.audit();group=report["groups"][0]
        self.assertEqual(report["anomalies_scanned"]["timestamp_regression"]["count"],1)
        self.assertEqual(report["observations_scanned"]["receive_before_event"]["count"],1)
        self.assertEqual(group["min_receive_minus_event_seconds"],-1.0)
        self.assertEqual(group["max_receive_minus_event_seconds"],3.0)

    def test_row_and_group_limits_mark_incomplete(self):
        with closing(self.database()) as db:
            self.add(db,1);self.add(db,2,sequence=1,connection="b");db.commit()
        self.assertEqual(self.audit(AuditLimits(max_rows=1))["status"],"incomplete")
        report=self.audit(AuditLimits(max_groups=1))
        self.assertEqual(report["status"],"incomplete")
        self.assertFalse(report["scan_complete"])
        self.assertEqual(report["counts"]["unprocessed_valid_rows_at_group_limit"],1)

    def test_present_all_null_provenance_is_incomplete_and_storage_types_are_strict(self):
        with closing(self.database()) as db:
            db.execute("INSERT INTO prints VALUES (1,?,?,?,?)",(STAMP,23000,1,1))
            db.execute("INSERT INTO print_provenance VALUES (1,NULL,NULL,NULL,NULL,NULL,NULL)")
            db.execute("INSERT INTO prints VALUES (2,?,?,?,?)",(STAMP,23000,1.5,1))
            db.commit()
        report=self.audit()
        self.assertEqual(report["counts"]["legacy_unknown_prints_scanned"],0)
        self.assertEqual(report["anomalies_scanned"]["incomplete_provenance"]["count"],1)
        self.assertEqual(report["anomalies_scanned"]["invalid_print"]["count"],1)

    def test_read_only_audit_preserves_file_and_schema(self):
        with closing(self.database()) as db:self.add(db,1);db.commit()
        before=hashlib.sha256(self.path.read_bytes()).digest()
        report=self.audit()
        after=hashlib.sha256(self.path.read_bytes()).digest()
        self.assertEqual(before,after);self.assertEqual(report["status"],"observed")
        self.path.unlink()  # Portable proof that the connection was closed on Windows.

    def test_committed_wal_is_seen_and_later_commit_is_outside_snapshot(self):
        writer=self.enterContext(closing(self.database()))
        self.assertEqual(writer.execute("PRAGMA journal_mode=WAL").fetchone()[0],"wal")
        self.add(writer,1);writer.commit()  # Remains in the WAL while writer is open.
        appended=False
        def append_after_snapshot(*args,**kwargs):
            nonlocal appended
            if not appended:
                appended=True
                self.add(writer,2,sequence=2);writer.commit()
            return Print(*args,**kwargs)
        with patch("pilot.recording_audit.Print",side_effect=append_after_snapshot):
            report=self.audit()
        self.assertEqual(report["counts"]["total_prints"],1)
        self.assertEqual(report["counts"]["scanned_prints"],1)
        self.assertEqual(writer.execute("SELECT COUNT(*) FROM prints").fetchone(),(2,))

    def test_malformed_schema_and_values_fail_closed_without_echo(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("CREATE TABLE prints(id INTEGER,timestamp TEXT,price REAL,volume INTEGER,side INTEGER)")
            db.commit()
        with self.assertRaisesRegex(RecordingAuditError,"unsupported prints schema"):
            self.audit()
        self.path.unlink()
        with closing(self.database()) as db:
            self.add(db,1,sequence="secret-invalid");db.commit()
        report=self.audit()
        self.assertEqual(report["anomalies_scanned"]["invalid_provenance"]["count"],1)
        self.assertNotIn("secret-invalid",json.dumps(report))

    def test_text_identity_schema_and_nullable_desc_identity_never_echo_values(self):
        sentinel="raw-secret-row-identity"
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("CREATE TABLE prints(id TEXT PRIMARY KEY,timestamp TEXT,price REAL,volume INTEGER,side INTEGER)")
            db.execute("INSERT INTO prints VALUES (?,?,?,?,?)",(sentinel,STAMP,23000,1,1));db.commit()
        with self.assertRaisesRegex(RecordingAuditError,"unsupported prints schema") as caught:
            self.audit()
        self.assertNotIn(sentinel,str(caught.exception))
        self.path.unlink()
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("CREATE TABLE prints(id INTEGER PRIMARY KEY DESC,timestamp TEXT,price REAL,volume INTEGER,side INTEGER)")
            db.execute("INSERT INTO prints VALUES (NULL,?,?,?,?)",(STAMP,23000,1,1));db.commit()
        report=self.audit()
        self.assertEqual(report["anomalies_scanned"]["invalid_print"],{"count":1,"row_id_examples":[]})
        self.assertNotIn("null",json.dumps(report).lower())

    def test_non_integer_provenance_schema_version_is_invalid(self):
        with closing(self.database()) as db:
            self.add(db,1)
            db.execute("UPDATE print_provenance SET schema_version=1.0")
            db.commit()
        # SQLite INTEGER affinity normalizes integral numeric values; text preserves the mismatch.
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("UPDATE print_provenance SET schema_version='1.0x'");db.commit()
        report=self.audit()
        self.assertEqual(report["anomalies_scanned"]["invalid_provenance"]["count"],1)

    def test_cli_explicit_output_no_overwrite_or_data_folder(self):
        with closing(self.database()) as db:self.add(db,1);db.commit()
        output=self.root/"report.json"
        old=Path.cwd();os.chdir(self.root)
        try:
            with patch("sys.argv",["pilot","audit-recording","--database",str(self.path),"--output",str(output)]),redirect_stdout(io.StringIO()):main()
            self.assertTrue(output.exists());self.assertFalse((self.root/"data").exists())
            with patch("sys.argv",["pilot","audit-recording","--database",str(self.path),"--output",str(output)]),redirect_stdout(io.StringIO()),self.assertRaisesRegex(SystemExit,"already exists"):main()
        finally:os.chdir(old)

    def test_invalid_limits(self):
        for kwargs in ({"max_rows":0},{"max_groups":0},{"max_examples":0}):
            with self.assertRaises(ValueError):AuditLimits(**kwargs)


if __name__ == "__main__":unittest.main()
