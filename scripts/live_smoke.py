"""A1 uses the durable ledger shared with the paired evaluator."""
import argparse
import json
from support.data import ROOT
from support.evaluation import execute


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--url', default='http://127.0.0.1:5621')
    parser.add_argument('--timeout', type=float, default=180)
    parser.add_argument('--report')
    args = parser.parse_args()
    row = next(r for r in json.loads((ROOT/'fixtures/evaluation.json').read_text())['rows'] if r['id'] == 'combined-1')
    path, result = execute('live', 'dev-smoke-A1', [row], args.url, args.timeout, report=args.report)
    first = result['first_attempts'].get(row['id'])
    tools = {t.get('name') for t in ((first or {}).get('response') or {}).get('trace', [])}
    passed = result['structured_passes'] == 1 and tools >= {'get_order', 'search_policy'}
    print(json.dumps(dict(report=str(path), passed=passed, status=result['status'])))
    return 0 if passed else 1


if __name__ == '__main__':
    raise SystemExit(main())
