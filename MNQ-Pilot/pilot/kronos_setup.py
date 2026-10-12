"""Explicit one-time download of pinned public research assets. No credentials."""
import argparse
from pathlib import Path
import urllib.request

from .learned_data import sha256_file, write_json

CODE_REVISION = '67b630e67f6a18c9e9be918d9b4337c960db1e9a'
MODEL_REVISION = '901c26c1332695a2a8f243eb2f37243a37bea320'
TOKENIZER_REVISION = '0e0117387f39004a9016484a186a908917e22426'
FILES = {**{f'vendor/model/{name}': f'https://raw.githubusercontent.com/shiyu-coder/Kronos/{CODE_REVISION}/model/{name}'
             for name in ('__init__.py', 'kronos.py', 'module.py')},
         'vendor/LICENSE': f'https://raw.githubusercontent.com/shiyu-coder/Kronos/{CODE_REVISION}/LICENSE',
         **{f'{folder}/{name}': f'https://huggingface.co/NeoQuasar/{repo}/resolve/{revision}/{name}'
            for folder, repo, revision in [('model', 'Kronos-small', MODEL_REVISION),
                                           ('tokenizer', 'Kronos-Tokenizer-base', TOKENIZER_REVISION)]
            for name in ('config.json', 'model.safetensors')}}


def prepare(destination):
    root = Path(destination)
    root.mkdir(parents=True, exist_ok=False)
    files = {}
    try:
        for relative, url in FILES.items():
            path = root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            total = 0
            with urllib.request.urlopen(url, timeout=60) as response, path.open('xb') as target:
                while chunk := response.read(1024 * 1024):
                    total += len(chunk)
                    if total > 512 * 1024 * 1024:
                        raise ValueError('Model download size bound')
                    target.write(chunk)
            files[relative] = {'sha256': sha256_file(path), 'bytes': total, 'url': url}
        result = {'schema_version': 1, 'code_revision': CODE_REVISION, 'model_revision': MODEL_REVISION,
                  'tokenizer_revision': TOKENIZER_REVISION, 'files': files,
                  'license': 'MIT; see vendor/LICENSE', 'execution_authorized': False}
        write_json(root/'assets.json', result)
        return result
    except Exception as exc:
        write_json(root/'FAILED.json', {'error_type': type(exc).__name__, 'status': 'incomplete_assets'})
        raise


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output', required=True, type=Path)
    args = p.parse_args()
    prepare(args.output)
    print('Pinned research assets saved. Subsequent inference is local/offline.')


if __name__ == '__main__':
    main()
