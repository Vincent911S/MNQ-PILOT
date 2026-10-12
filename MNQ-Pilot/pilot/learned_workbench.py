"""Local, explicit research launcher. No credentials, broker or promotion controls."""
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import sys
import uuid

from .learned_data import from_capture, from_csv

ROOT = Path(__file__).resolve().parents[1]


def output_path(label, suffix=''):
    root = ROOT/'reports'/'learned-research'
    root.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    return root/f'{label}-{stamp}-{uuid.uuid4().hex[:8]}{suffix}'


def read_path(prompt):
    return Path(input(prompt).strip().strip('"')).expanduser().resolve()


def main():
    print('MNQ PILOT | Offline learned research')
    print('1. Audit a market-only capture and export completed candles')
    print('2. Import historical CSV with an explicit dated contract')
    print('3. Run a frozen Kronos forecast benchmark (not trade P&L)')
    print('4. Run Nautilus one-round-trip plumbing check (not a strategy)')
    print('Other input exits. Results are retained under reports/learned-research.')
    choice = input('Choose: ').strip()
    if choice not in ('1', '2', '3', '4'):
        return
    if choice in ('1', '2'):
        source = read_path('Capture directory: ' if choice == '1' else 'CSV path: ')
        output = output_path('candles', '.json')
        if choice == '1':
            data = from_capture(source, output)
        else:
            contract = input('Exact contract ID, e.g. CON.F.US.MNQ.Z26: ').strip()
            interval = int(input('Bar interval seconds (60 or 300): ').strip())
            data = from_csv(source, output, contract, interval)
        print(f"Saved {len(data['bars'])} completed candles: {output}")
        return
    source = read_path('Candle evidence JSON path: ')
    module = 'pilot.kronos_research' if choice == '3' else 'pilot.nautilus_offline'
    output = output_path('kronos' if choice == '3' else 'nautilus')
    command = [sys.executable, '-B', '-m', module, '--input', str(source), '--output', str(output)]
    if choice == '3':
        print('Default context: 128 candles; 32 windows; 4 paths; 5-bar horizon.')
        print('A 16-candle context is suitable only for a short integration smoke check.')
        context = int(input('Context candles [128]: ').strip() or '128')
        command += ['--assets', str(ROOT/'.venv-learned'/'kronos-assets'), '--context', str(context)]
    else:
        print('One-contract plumbing check: $0.75 commission per side plus a separate 1-tick slippage sensitivity.')
        command += ['--commission-per-side', '0.75', '--slippage-ticks', '1']
    result = subprocess.run(command, cwd=ROOT, check=False)
    print(f"{'Finished' if result.returncode == 0 else 'Stopped; failure evidence retained'}: {output}")


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError) as exc:
        print(f'Research stopped: {type(exc).__name__}: {exc}')
        sys.exit(1)
