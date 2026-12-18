#!/usr/bin/env python3
"""Pack extracted projects into rater batches of roughly --target-chars each.

Large projects are split at day boundaries (never inside a day), small projects are
packed together. Writes <out>/bNN.json ({project: [turn…]}) and <out>/index.json.

Usage: batch.py --data EXTRACT_DIR --out BATCH_DIR [--target-chars 180000]
"""
import argparse
import json
from pathlib import Path


def size(turns):
    return sum(len(json.dumps(t, ensure_ascii=False)) for t in turns)


def split_by_day(turns, target):
    days = {}
    for t in turns:
        days.setdefault(t['ts'][:10], []).append(t)
    chunks, cur = [], []
    for d in sorted(days):
        if cur and size(cur) + size(days[d]) > target:
            chunks.append(cur); cur = []
        cur += days[d]
    if cur:
        chunks.append(cur)
    return chunks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--target-chars', type=int, default=180000)
    a = ap.parse_args()
    data, out = Path(a.data), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((data / 'manifest.json').read_text())

    pieces = []                                        # (project, turns, split_note)
    for name, meta in manifest['projects'].items():
        turns = json.loads((data / meta['file']).read_text())['turns']
        if size(turns) > a.target_chars:
            parts = split_by_day(turns, a.target_chars)
            for i, part in enumerate(parts, 1):
                pieces.append((name, part, f'{i}/{len(parts)}'))
        else:
            pieces.append((name, turns, None))
    pieces.sort(key=lambda p: -size(p[1]))

    batches = []                                       # first-fit decreasing
    for name, turns, note in pieces:
        s = size(turns)
        for b in batches:
            if b['chars'] + s <= a.target_chars and name not in b['projects']:
                break
        else:
            b = {'projects': {}, 'chars': 0, 'splits': {}}
            batches.append(b)
        b['projects'][name] = turns
        b['chars'] += s
        if note:
            b['splits'][name] = note

    index = []
    for i, b in enumerate(batches, 1):
        bid = f'b{i:02d}'
        (out / f'{bid}.json').write_text(json.dumps(b['projects'], ensure_ascii=False, separators=(',', ':')))
        index.append({'batch': bid, 'chars': b['chars'], 'turns': sum(len(v) for v in b['projects'].values()),
                      'projects': list(b['projects']), 'split_parts': b['splits']})
    (out / 'index.json').write_text(json.dumps(index, ensure_ascii=False, indent=1))
    for x in index:
        print(f"{x['batch']}: {x['turns']} turns, {x['chars']} chars, {', '.join(x['projects'])}"
              + (f"  (split {x['split_parts']})" if x['split_parts'] else ''))


if __name__ == '__main__':
    main()
