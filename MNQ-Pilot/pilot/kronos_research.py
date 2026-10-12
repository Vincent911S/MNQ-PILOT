"""Frozen Kronos candle benchmark. Forecast evidence only, never order instructions."""
from __future__ import annotations

import argparse
import importlib.metadata
import json
import math
from pathlib import Path
import random
import statistics
import sys
import time
from datetime import timedelta

from .domain import trading_day
from .learned_data import load_dataset, sha256_file, write_json, utc
from .kronos_setup import CODE_REVISION, MODEL_REVISION, TOKENIZER_REVISION, FILES

METHOD = 'kronos-frozen-causal-candle-close-v1'


def source_hashes():
    return {name: sha256_file(Path(__file__).with_name(name)) for name in
            ('kronos_research.py', 'kronos_setup.py', 'learned_data.py', 'domain.py')}


def verify_assets(root):
    root = Path(root)
    if (root/'FAILED.json').exists():
        raise ValueError('Incomplete Kronos assets')
    manifest = json.loads((root/'assets.json').read_text(encoding='utf-8'))
    for name, value in [('code_revision', CODE_REVISION), ('model_revision', MODEL_REVISION),
                        ('tokenizer_revision', TOKENIZER_REVISION)]:
        if manifest.get(name) != value:
            raise ValueError('Unapproved Kronos revision')
    if set(manifest.get('files', {})) != set(FILES):
        raise ValueError('Kronos asset inventory mismatch')
    for relative in FILES:
        path, evidence = root/relative, manifest['files'][relative]
        if path.is_symlink() or path.resolve().is_relative_to(root.resolve()) is False:
            raise ValueError('Linked asset outside research bundle')
        if evidence.get('url') != FILES[relative] or sha256_file(path) != evidence.get('sha256'):
            raise ValueError('Kronos asset digest mismatch')
    return manifest


class KronosBackend:
    """Only imports pinned local source and safetensors. Never calls a model hub."""
    def __init__(self, assets):
        self.manifest = verify_assets(assets)
        try:
            import numpy as np
            import pandas as pd
            import torch
            from safetensors.torch import load_file
        except ImportError as exc:
            raise RuntimeError('Use the separate learned-research environment') from exc
        if 'model' in sys.modules:
            raise RuntimeError('Kronos module namespace already occupied; use a separate process')
        vendor = str((Path(assets)/'vendor').resolve())
        sys.path.insert(0, vendor)
        try:
            from model import Kronos, KronosTokenizer, KronosPredictor
        finally:
            sys.path.remove(vendor)
        def construct(kind, folder):
            path = Path(assets)/folder
            instance = kind(**json.loads((path/'config.json').read_text(encoding='utf-8')))
            instance.load_state_dict(load_file(str(path/'model.safetensors'), device='cpu'), strict=True)
            return instance.eval()
        torch.set_num_threads(2)
        torch.use_deterministic_algorithms(True)
        self.np, self.pd, self.torch = np, pd, torch
        self.predictor = KronosPredictor(construct(Kronos, 'model'), construct(KronosTokenizer, 'tokenizer'),
                                        device='cpu', max_context=512)
        self.metadata = {'name': 'Kronos-small', 'code_revision': CODE_REVISION,
            'model_revision': MODEL_REVISION, 'tokenizer_revision': TOKENIZER_REVISION,
            'asset_manifest_sha256': sha256_file(Path(assets)/'assets.json'), 'device': 'cpu',
            'packages': {name: importlib.metadata.version(name) for name in
                         ('torch', 'numpy', 'pandas', 'huggingface_hub', 'safetensors', 'einops')},
            'pretraining_overlap': 'unknown', 'weights_updated': False}

    def forecast(self, context, timestamps, seed):
        random.seed(seed)
        self.np.random.seed(seed % (2**32))
        self.torch.manual_seed(seed)
        # Upstream uses this proxy when amount is absent; make it explicit and auditable.
        frame = self.pd.DataFrame([{**{k: b[k] for k in ('open', 'high', 'low', 'close', 'volume')},
            'amount': b['volume'] * sum(b[k] for k in ('open', 'high', 'low', 'close'))/4} for b in context])
        x = self.pd.Series(self.pd.to_datetime([b['timestamp'] for b in context], utc=True))
        y = self.pd.Series(self.pd.to_datetime(timestamps, utc=True))
        with self.torch.inference_mode():
            prediction = self.predictor.predict(frame, x, y, len(timestamps), T=1.0, top_p=.9,
                                                 sample_count=1, verbose=False)
        return prediction['close'].tolist()


def windows(data, context, horizon, stride):
    """Contiguous same-session prefixes; omitted windows retained with explicit reasons."""
    bars, interval = data['bars'], data['interval_seconds']
    for end in range(context, len(bars)-horizon+1, stride):
        history, future = bars[end-context:end], bars[end:end+horizon]
        all_bars = history + future
        reason = None
        if any((utc(b['timestamp'])-utc(a['timestamp'])).total_seconds() != interval for a, b in zip(all_bars, all_bars[1:])):
            reason = 'missing_interval'
        elif len({trading_day(utc(b['timestamp'])) for b in all_bars}) != 1:
            reason = 'session_boundary'
        decision = utc(history[-1]['available_at'])
        if any(utc(b['available_at']) > decision for b in history):
            reason = 'context_not_available'
        if decision >= utc(future[0]['timestamp']) + timedelta(seconds=interval):
            reason = 'delayed_context_past_first_target_close'
        yield history, future, reason


def run_benchmark(input_path, output, *, assets=None, context=128, horizon=5,
                  stride=5, paths=4, max_windows=32, seed=1729, backend_factory=None):
    for name, value, low, high in [('context', context, 16, 512), ('horizon', horizon, 1, 30),
            ('stride', stride, 1, 512), ('paths', paths, 1, 16), ('max_windows', max_windows, 1, 256),
            ('seed', seed, 0, 2**31-1)]:
        if type(value) is not int or not low <= value <= high:
            raise ValueError(f'Invalid {name} bound')
    if max_windows * paths * horizon > 8192:
        raise ValueError('Forecast token budget exceeded')
    input_path, output = Path(input_path), Path(output)
    before = sha256_file(input_path)
    data = load_dataset(input_path)
    if sha256_file(input_path) != before:
        raise ValueError('Input changed while loading')
    code_hashes = source_hashes()
    output.mkdir(parents=True, exist_ok=False)
    plan = {'schema_version': 1, 'method': METHOD, 'input_sha256': before,
            'contract_id': data['contract_id'], 'source_status': data['source_status'], 'source': data['source'],
            'context': context, 'horizon': horizon, 'stride': stride, 'paths': paths,
            'max_windows': max_windows, 'seed': seed, 'source_code_sha256': code_hashes,
            'amount_basis': 'OHLC_mean_times_contract_volume_proxy_not_exchange_turnover',
            'clock_features': 'UTC', 'mode': 'offline_exploratory_forecast_benchmark',
            'execution_authorized': False, 'promotion_eligible': False}
    write_json(output/'plan.json', plan)
    results, rejected, backend = [], [], None
    try:
        for history, future, reason in windows(data, context, horizon, stride):
            if len(results) + len(rejected) >= max_windows:
                break
            origin = history[-1]['available_at']
            if reason:
                rejected.append({'origin': origin, 'reason': reason})
                continue
            if backend is None:
                backend = backend_factory() if backend_factory else KronosBackend(assets)
                write_json(output/'backend.json', backend.metadata)
            # Predictor receives only the past and deterministic future timestamps, never target values.
            timestamps = [(utc(history[-1]['timestamp'])+timedelta(seconds=data['interval_seconds']*i)).isoformat()
                          for i in range(1, horizon+1)]
            sample_paths = []
            begin = time.perf_counter()
            for sample in range(paths):
                values = backend.forecast([dict(b) for b in history], timestamps,
                                          seed + len(results)*paths + sample)
                if len(values) != horizon or any(type(v) not in (int, float) or not math.isfinite(v) or v <= 0 for v in values):
                    raise ValueError('Invalid forecast path')
                sample_paths.append(values)
            latency = time.perf_counter()-begin
            predicted = statistics.mean(p[-1] for p in sample_paths)
            actual, last = future[-1]['close'], history[-1]['close']
            drift = last + horizon*(last-history[0]['close'])/(context-1)
            results.append({'decision_at': origin, 'context_start': history[0]['timestamp'],
                'label_available_at': future[-1]['available_at'], 'target_timestamp': future[-1]['timestamp'],
                'last_close': last, 'actual_close': actual, 'predicted_close': predicted,
                'persistence_close': last, 'linear_drift_close': drift, 'paths': sample_paths,
                'sample_up_share_uncalibrated': sum(p[-1] > last for p in sample_paths)/paths,
                'inference_seconds': latency})
        if sha256_file(input_path) != before:
            raise ValueError('Input changed during benchmark')
        if source_hashes() != code_hashes:
            raise ValueError('Research code changed during benchmark')
        write_json(output/'predictions.json', {'predictions': results, 'rejected_windows': rejected})
        metrics = {}
        for name, key in [('kronos', 'predicted_close'), ('persistence', 'persistence_close'), ('linear_drift', 'linear_drift_close')]:
            metrics[name] = {'close_mae_points': statistics.mean(abs(r[key]-r['actual_close']) for r in results) if results else None}
        report = {'schema_version': 1, 'status': 'exploratory_complete' if results else 'insufficient_contiguous_bars',
            'method': METHOD, 'windows': len(results), 'rejected_windows': len(rejected), 'metrics': metrics,
            'observed_sessions': sorted({str(trading_day(utc(r['decision_at']))) for r in results}),
            'plan_sha256': sha256_file(output/'plan.json'), 'predictions_sha256': sha256_file(output/'predictions.json'),
            'backend_sha256': sha256_file(output/'backend.json') if backend is not None else None,
            'execution_authorized': False, 'promotion_eligible': False, 'weights_updated': False,
            'limitations': ['Forecast errors are not executable trade P&L.',
                'Pretraining overlap is unknown; this is not certified out-of-sample evaluation.',
                'Short context and overlapping windows can overstate support; no edge claim.',
                'Sample shares are not calibrated probabilities; amount is a declared proxy.',
                'Calendar gaps and session boundaries are excluded, not filled.',
                'Historical inference timing is measured, not live delivery certification.']}
        write_json(output/'report.json', report)
        return report
    except Exception as exc:
        write_json(output/'FAILED.json', {'status': 'failed', 'error_type': type(exc).__name__,
                                         'completed_windows': len(results), 'execution_authorized': False})
        write_json(output/'partial-predictions.json', {'predictions': results, 'rejected_windows': rejected})
        raise


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    for flag in ('input', 'output', 'assets'):
        p.add_argument('--'+flag, required=True, type=Path)
    for flag, default in [('context',128), ('horizon',5), ('stride',5), ('paths',4), ('max-windows',32), ('seed',1729)]:
        p.add_argument('--'+flag, type=int, default=default)
    a = p.parse_args(argv)
    result = run_benchmark(a.input, a.output, assets=a.assets, context=a.context, horizon=a.horizon,
                          stride=a.stride, paths=a.paths, max_windows=a.max_windows, seed=a.seed)
    print(json.dumps({'status': result['status'], 'windows': result['windows'], 'metrics': result['metrics']}))


if __name__ == '__main__':
    main()
