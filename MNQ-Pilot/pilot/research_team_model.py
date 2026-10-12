"""Dedicated loopback-only, digest-pinned Qwen inference. No cloud or tool access."""
from __future__ import annotations

import argparse
import json
import multiprocessing
import os
from pathlib import Path
import queue
import subprocess
import sys
import time
import urllib.request

from .learned_data import write_json, sha256_file
from .research_supervisor import ModelUncertainError, _NoRedirect
from .research_team_evidence import read_json

HOST = 'http://127.0.0.1:11435'
VERSION = '0.40.3'
MODEL = 'qwen3.5:9b'


def install_root():
    if sys.platform == 'win32':
        return Path(os.environ['LOCALAPPDATA'])/'MNQ-PILOT'
    return Path.home()/'.local'/'share'/'mnq-pilot'


def request(endpoint, payload=None, timeout=5, limit=65536):
    if endpoint not in ('version', 'tags', 'generate'):
        raise ValueError('Unsupported local research endpoint')
    data = json.dumps(payload, allow_nan=False).encode() if payload is not None else None
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    req = urllib.request.Request(HOST+'/api/'+endpoint, data=data,
                                 headers={'Content-Type': 'application/json'})
    with opener.open(req, timeout=timeout) as response:
        body = response.read(limit+1)
    if len(body) > limit:
        raise ValueError('Local response size bound')
    return json.loads(body)


def ensure_service():
    """Starts only our portable installation, hidden and loopback-bound."""
    root = install_root()
    try:
        version = request('version')['version']
    except OSError:
        binary = root/('ollama-v'+VERSION)/('ollama.exe' if sys.platform == 'win32' else 'ollama')
        if not binary.is_file():
            raise ValueError('Local research runtime not installed')
        env = {**os.environ, 'OLLAMA_HOST': '127.0.0.1:11435', 'OLLAMA_NO_CLOUD': '1',
               'OLLAMA_MODELS': str(root/'models'), 'OLLAMA_NUM_PARALLEL': '1',
               'OLLAMA_MAX_LOADED_MODELS': '1', 'OLLAMA_CONTEXT_LENGTH': '16384',
               'OLLAMA_KEEP_ALIVE': '2m'}
        with (root/'ollama-service.log').open('ab') as log:
            subprocess.Popen([str(binary), 'serve'], env=env, cwd=root, stdout=log, stderr=log,
                creationflags=(subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS) if sys.platform == 'win32' else 0,
                start_new_session=sys.platform != 'win32')
        for _ in range(30):
            time.sleep(.2)
            try:
                version = request('version')['version']
                break
            except OSError:
                continue
        else:
            raise ValueError('Dedicated local model service unavailable')
    if version != VERSION:
        raise ValueError('Local runtime version differs from reviewed installation')


def _generate_child(channel, payload, timeout):
    try:
        channel.put(('ok', request('generate', payload, timeout, 65536)))
    except BaseException:
        channel.put(('error', None))


class LocalTeamModel:
    def __init__(self):
        ensure_service()
        config, _ = read_json(install_root()/'research-model.json', 16384)
        if config.get('source_model') != MODEL or config.get('runtime_version') != VERSION:
            raise ValueError('Unapproved local model configuration')
        binary = install_root()/('ollama-v'+VERSION)/('ollama.exe' if sys.platform == 'win32' else 'ollama')
        if sha256_file(binary) != config.get('runtime_binary_sha256'):
            raise ValueError('Local runtime binary differs from pinned installation')
        self.identity = {'model': config['model'], 'digest': config['digest'],
                         'runtime_version': VERSION, 'adapter': 'dedicated_ollama_loopback_v1',
                         'cloud_enabled': False, 'tools': False, 'context_tokens': 16384}
        self.verify()

    def verify(self):
        records = request('tags')['models']
        matches = [r for r in records if r.get('name') == self.identity['model']]
        if len(matches) != 1 or matches[0].get('digest') != self.identity['digest']:
            raise ValueError('Local model missing or its pinned digest changed')

    def generate(self, prompt, *, schema, deadline_seconds, max_response_bytes, num_predict):
        self.verify()
        if len(prompt.encode()) > 14000 or num_predict > 1024:
            raise ValueError('Local model context/output budget exceeded')
        payload = {'model': self.identity['model'], 'prompt': prompt, 'stream': False,
            'think': False, 'format': schema, 'keep_alive': '2m',
            'options': {'num_predict': num_predict, 'num_ctx': 16384, 'temperature': 0, 'seed': 1729}}
        context = multiprocessing.get_context('spawn')
        channel = context.Queue(maxsize=1)
        process = context.Process(target=_generate_child, args=(channel, payload, deadline_seconds))
        process.start()
        try:
            status, result = channel.get(timeout=deadline_seconds)
        except queue.Empty as exc:
            raise ModelUncertainError('Local model deadline exceeded') from exc
        finally:
            process.join(.2)
            if process.is_alive():
                process.terminate()
                process.join(3)
            if process.is_alive():
                process.kill()
                process.join(3)
            channel.close()
            channel.join_thread()
            process.close()
        if status != 'ok' or result.get('done') is not True or result.get('model') != self.identity['model']:
            raise ModelUncertainError('Uncertain local inference result')
        if result.get('done_reason') != 'stop':
            raise ValueError('Model output was truncated before completion')
        raw = result.get('response')
        if not isinstance(raw, str) or len(raw.encode()) > max_response_bytes:
            raise ValueError('Oversized model output')
        # Identity is checked again so mutable tags cannot silently change mid-call.
        self.verify()
        return json.loads(raw)


def pin_model():
    ensure_service()
    records = request('tags')['models']
    matches = [r for r in records if r.get('name') == MODEL]
    if len(matches) != 1:
        raise ValueError('Download the approved local model first')
    digest = matches[0]['digest']
    if len(digest) != 64 or any(c not in '0123456789abcdef' for c in digest):
        raise ValueError('Invalid model digest')
    # Alias is created by the local CLI without re-downloading weights.
    root = install_root()
    alias = 'mnq-research:qwen35-9b-'+digest[:12]
    binary = root/('ollama-v'+VERSION)/('ollama.exe' if sys.platform == 'win32' else 'ollama')
    env = {**os.environ, 'OLLAMA_HOST': '127.0.0.1:11435'}
    subprocess.run([str(binary), 'cp', MODEL, alias], env=env, check=True,
                   creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0)
    write_json(root/'research-model.json', {'model': alias, 'digest': digest, 'source_model': MODEL,
        'runtime_version': VERSION, 'runtime_binary_sha256': sha256_file(binary), 'cloud_enabled': False})
    print('Pinned local research model:', alias)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pin', action='store_true')
    args = parser.parse_args()
    pin_model() if args.pin else ensure_service()
