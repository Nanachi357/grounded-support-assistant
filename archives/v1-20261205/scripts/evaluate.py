"""Primary first attempts, explicit resume, diagnostic repeats kept separately."""
import argparse
import json
from support.data import ROOT
from support.evaluation import execute


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--mode', choices=['baseline', 'live'], required=True)
    parser.add_argument('--split', choices=['dev', 'final'], default='dev')
    parser.add_argument('--url', default='http://127.0.0.1:5621')
    parser.add_argument('--timeout', type=float, default=180)
    parser.add_argument('--report')
    parser.add_argument('--resume')
    parser.add_argument('--retry-failed', action='store_true')
    parser.add_argument('--protocol')
    args = parser.parse_args()
    rows = [r for r in json.loads((ROOT/'fixtures/evaluation.json').read_text())['rows'] if r['split'] == args.split]
    path, result = execute(args.mode, args.split, rows, args.url, args.timeout,
                           args.report, args.resume, args.retry_failed, args.protocol)
    print(json.dumps(dict(report=str(path), status=result['status'],
                          structured_passes=result['structured_passes'], denominator=result['denominator'])))
    return 0 if result['status'] == 'complete' else 1


if __name__ == '__main__':
    raise SystemExit(main())
