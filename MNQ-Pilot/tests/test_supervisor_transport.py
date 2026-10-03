"""Real child-process lifecycle checks; no network or model service is used."""
import json
import multiprocessing
import time
import unittest
from unittest.mock import patch

from pilot.research_supervisor import LocalOllamaAdapter, ModelUncertainError, SupervisorError, _NoRedirect


def fake_model_child(result_queue, payload, timeout, maximum):
    request = json.loads(payload)
    model = request['model']
    mode = model.split(':')[-1]
    if mode == 'hang':
        time.sleep(30)
        return
    if mode == 'transport':
        result_queue.put(('error', 'private transport text'))
        return
    envelope = {'model': model, 'done': True,
                'response': json.dumps({'summary': 'x' * 40000})}
    if mode == 'unfinished': envelope['done'] = False
    if mode == 'wrong': envelope['model'] = 'other-model:1'
    if mode == 'malformed': envelope['response'] = '{'
    result_queue.put(('ok', envelope))


class FixtureContext:
    def __init__(self, context): self.context = context
    def Queue(self, *args, **kwargs): return self.context.Queue(*args, **kwargs)
    def Process(self, *, target, args):
        return self.context.Process(target=fake_model_child, args=args)


class SupervisorTransportTests(unittest.TestCase):
    def invoke(self, mode, deadline=10):
        context = FixtureContext(multiprocessing.get_context('spawn'))
        adapter = LocalOllamaAdapter('fixture:' + mode, local_offline_confirmed=True)
        with patch('pilot.research_supervisor.multiprocessing.get_context', return_value=context):
            return adapter.generate('Synthetic fixture, no private evidence.',
                                    schema={'type': 'object'}, deadline_seconds=deadline,
                                    max_response_bytes=64000, num_predict=1024)

    def test_large_child_response_is_drained_without_join_deadlock(self):
        before = {child.pid for child in multiprocessing.active_children()}
        self.assertEqual(len(self.invoke('large')['summary']), 40000)
        self.assertEqual({child.pid for child in multiprocessing.active_children()}, before)

    def test_deadline_terminates_child_and_reports_uncertain_server_completion(self):
        before = {child.pid for child in multiprocessing.active_children()}
        started = time.monotonic()
        with self.assertRaises(ModelUncertainError):
            self.invoke('hang', deadline=0.2)
        self.assertLess(time.monotonic() - started, 12)
        self.assertEqual({child.pid for child in multiprocessing.active_children()}, before)

    def test_uncertain_response_is_distinct_from_completed_malformed_output(self):
        for mode in ('transport', 'unfinished', 'wrong'):
            with self.subTest(mode=mode), self.assertRaises(ModelUncertainError) as error:
                self.invoke(mode)
            self.assertNotIn('private transport text', str(error.exception))
        with self.assertRaises(SupervisorError):
            self.invoke('malformed')

    def test_local_model_cannot_follow_redirect_to_an_external_service(self):
        self.assertIsNone(_NoRedirect().redirect_request(None, None, 302, '', {},
                                                        'https://outside.example/'))


if __name__ == '__main__': unittest.main()
