#!/usr/bin/env python3
"""Draw a stratified sample of problems for independent re-rating.

Per batch: up to --per-batch problems, favouring medium/high demand (one low kept
for calibration). Writes a list [{id, project, title, turns:[…]}] with the turns
that belong to each problem, and nothing from the original judgments.

Usage: sample.py --batches DIR --results DIR --out sample.json [--per-batch 5] [--seed 7]
"""
import argparse
import json
import random
from pathlib import Path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--batches', required=True)
    ap.add_argument('--results', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--per-batch', type=int, default=5)
    ap.add_argument('--seed', type=int, default=7)
    a = ap.parse_args()
    rnd = random.Random(a.seed)
    sample = []
    for rf in sorted(Path(a.results).glob('b*.result.json')):
        bid = rf.name.split('.')[0]
        batch = json.loads((Path(a.batches) / f'{bid}.json').read_text())
        res = json.loads(rf.read_text())
        turns = {t['tid']: t for ts in batch.values() for t in ts}
        members = {}
        for tid, pids in res.get('turn_map', {}).items():
            for p in pids:
                members.setdefault(p, []).append(tid)
        probs = [p for p in res['problems'] if members.get(p['id'])]
        nonlow = [p for p in probs if p['demand']['level'] != '低']
        low = [p for p in probs if p['demand']['level'] == '低']
        k = min(len(nonlow), max(a.per_batch - 1, 0))
        pick = rnd.sample(nonlow, k) + rnd.sample(low, min(len(low), a.per_batch - k))
        for p in pick:
            tids = sorted(members[p['id']], key=lambda x: turns[x]['ts'])
            sample.append({'id': p['id'], 'project': p.get('project'), 'title': p.get('title'),
                           'turns': [turns[t] for t in tids]})
    Path(a.out).write_text(json.dumps(sample, ensure_ascii=False))
    print(f'{len(sample)} problems, {sum(len(s["turns"]) for s in sample)} turns -> {a.out}')


if __name__ == '__main__':
    main()
