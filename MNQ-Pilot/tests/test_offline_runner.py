import os
import unittest
from unittest.mock import patch
from tools.run_offline_tests import audit_network, clear_broker_environment


class OfflineRunnerTests(unittest.TestCase):
    def test_external_dns_and_connections_are_blocked_before_io(self):
        for event,args in [('socket.getaddrinfo',('gateway.projectx.com',443)),
                           ('socket.connect',(None,('203.0.113.1',443))),
                           ('socket.sendto',(None,b'fixture',('203.0.113.1',53)))]:
            with self.subTest(event=event),self.assertRaises(RuntimeError):audit_network(event,args)

    def test_loopback_remains_available_for_local_server_tests(self):
        for host in ('localhost','127.0.0.1','::1'):
            audit_network('socket.getaddrinfo',(host,8765))
            audit_network('socket.connect',(None,(host,8765)))

    def test_runner_removes_broker_environment_without_modifying_other_settings(self):
        with patch.dict(os.environ,{'TOPSTEPX_API_KEY':'synthetic','PROJECTX_USERNAME':'synthetic',
                                    'PILOT_PRACTICE_ORDERS':'YES','PILOT_TEST_SENTINEL':'keep'}):
            clear_broker_environment()
            self.assertNotIn('TOPSTEPX_API_KEY',os.environ)
            self.assertNotIn('PROJECTX_USERNAME',os.environ)
            self.assertNotIn('PILOT_PRACTICE_ORDERS',os.environ)
            self.assertEqual(os.environ['PILOT_TEST_SENTINEL'],'keep')
