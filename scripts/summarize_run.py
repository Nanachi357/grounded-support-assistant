"""Reconstruct a killed run without changing it; also read historical formats."""
import argparse
import json
from support.evaluation import read_events, summary

parser=argparse.ArgumentParser()
parser.add_argument('report')
args=parser.parse_args()
events=read_events(args.report)
if any(e.get('kind')=='run_started' for e in events):
    result=summary(events)
else:
    result=dict(format='historical', records=len(events), evidence=events,
                limitation='No durable attempt-start records in the historical format; interruption states cannot be reconstructed.')
print(json.dumps(result,indent=2))
