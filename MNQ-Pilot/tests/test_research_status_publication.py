import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from pilot.research_team import atomic_status


class StatusPublicationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'status.json'
        atomic_status(self.path,{'state':'old'})

    def test_permanent_permission_error_is_not_suppressed(self):
        with patch('pilot.research_team.os.replace',side_effect=PermissionError('test')) as replace:
            with self.assertRaises(PermissionError):atomic_status(self.path,{'state':'new'})
        self.assertEqual(replace.call_count,1)
        self.assertEqual(json.loads(self.path.read_text()),{'state':'old'})
        self.assertEqual(list(self.path.parent.glob('*.tmp')),[])

    def test_bounded_windows_sharing_retries_keep_same_bytes(self):
        error=PermissionError('test');error.winerror=32
        original=os.replace
        with patch('pilot.research_team.os.name','nt'), patch('pilot.research_team.time.sleep') as sleep:
            with patch('pilot.research_team.os.replace',side_effect=[error,error,None]) as replace:
                atomic_status(self.path,{'state':'new'})
            self.assertEqual(replace.call_count,3);self.assertEqual(sleep.call_count,2)
            self.assertEqual(len({args.args for args in replace.call_args_list}),1)
            with patch('pilot.research_team.os.replace',side_effect=error) as replace:
                with self.assertRaises(PermissionError):atomic_status(self.path,{'state':'new'})
            self.assertEqual(replace.call_count,6)

    def test_real_windows_reader_release_allows_atomic_publication(self):
        if os.name != 'nt':
            # POSIX permits replacing an open path; the mock test covers the retry.
            atomic_status(self.path,{'state':'new'})
        else:
            reader=self.path.open('rb')
            release=threading.Timer(.1,reader.close)
            release.start()
            try:atomic_status(self.path,{'state':'new'})
            finally:release.join();reader.close()
        self.assertEqual(json.loads(self.path.read_text()),{'state':'new'})
        self.assertEqual(list(self.path.parent.glob('*.tmp')),[])
