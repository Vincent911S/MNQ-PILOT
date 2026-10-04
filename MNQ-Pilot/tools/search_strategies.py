"""Run a local exploratory family grid. No credentials or network access."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pilot.domain import Config
from pilot.strategy_search import run_search


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv', type=Path)
    parser.add_argument('--output', type=Path, required=True, help='New directory; never overwritten')
    parser.add_argument('--config', type=Path, default=Path(__file__).resolve().parents[1] / 'config.json')
    parser.add_argument('--development', nargs='+', required=True, help='Explicit NY calendar dates')
    parser.add_argument('--confirmation', nargs='+', required=True, help='Later NY calendar dates')
    args = parser.parse_args()
    result = run_search(args.csv, args.output, Config.load(args.config), args.development,
                        args.confirmation, progress=lambda x: print(x, flush=True))
    print(f"Recorded {result['trials']} trials; {result['failed']} failed; "
          f"{result['censored']} censored. Promotion eligible: 0 (exploratory only).")
    return 1 if result['failed'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
