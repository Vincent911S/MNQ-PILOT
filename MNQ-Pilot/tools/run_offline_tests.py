"""Offline CI entry point: temporary fixtures, no broker credentials or egress."""
import ipaddress
import json
import os
from pathlib import Path
import platform
import sys
import unittest


def loopback(host):
    if host == 'localhost':return True
    try:return ipaddress.ip_address(host).is_loopback
    except ValueError:return False


def audit_network(event, args):
    if event == 'socket.getaddrinfo':
        if not loopback(args[0]):raise RuntimeError('Offline tests forbid external DNS')
    elif event in ('socket.connect', 'socket.sendto'):
        address = args[1] if event == 'socket.connect' else args[-1]
        if not isinstance(address, tuple) or not loopback(address[0]):
            raise RuntimeError('Offline tests forbid non-loopback network access')


def clear_broker_environment():
    for name in tuple(os.environ):
        if name.startswith(('TOPSTEPX_', 'PROJECTX_', 'PILOT_PRACTICE_')):
            os.environ.pop(name, None)


def main():
    root = Path(__file__).resolve().parents[1]
    os.chdir(root);sys.path.insert(0,str(root))
    clear_broker_environment()
    sys.addaudithook(audit_network)
    suite = unittest.defaultTestLoader.discover(str(root/'tests'))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    print(json.dumps({'platform': platform.system(), 'python': platform.python_version(),
                      'tests_run': result.testsRun, 'failed': len(result.failures),
                      'errored': len(result.errors), 'skipped': len(result.skipped),
                      'successful': result.wasSuccessful()}, sort_keys=True))
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':raise SystemExit(main())
