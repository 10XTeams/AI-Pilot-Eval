#!/usr/bin/env python3
"""List the extracted conversations and keep only the ones the user picks.

Usage:
  select.py --data DIR                         # numbered project list
  select.py --data DIR --show 3,7              # list the conversations (sessions) of projects 3 and 7
  select.py --data DIR --keep 1,3,7 [--drop-sessions 0d6d3239,ab12cd34] [--keep-sessions ...]
  select.py --data DIR --keep all --drop 5,9

Projects are numbered by size, largest first (same order every time for the same data).
--keep/--drop take project numbers; --keep-sessions keeps only those sessions within
their projects (other projects untouched); --drop-sessions removes sessions.
Applying a selection rewrites the project files and manifest.json in DIR in place
(the unfiltered data is kept once in DIR/full/, so selecting again starts from everything).
"""
import argparse
import json
import shutil
from pathlib import Path


def ordered(manifest):
    return sorted(manifest['projects'].items(), key=lambda x: -x[1]['chars'])


def nums(s, n):
    if not s:
        return set()
    if s.strip() == 'all':
        return set(range(1, n + 1))
    out = set()
    for part in s.split(','):
        part = part.strip()
        if '-' in part:
            a, b = part.split('-'); out.update(range(int(a), int(b) + 1))
        elif part:
            out.add(int(part))
    bad = [i for i in out if not 1 <= i <= n]
    if bad:
        raise SystemExit(f'No project numbered {bad}; valid 1–{n}')
    return out


def main_lang(projects):
    """Same as extract.py: share of turns per language; 'primary' is the report default."""
    n = {}
    for p in projects.values():
        for s in p.get('sessions', {}).values():
            for k, v in s.get('langs', {}).items():
                n[k] = n.get(k, 0) + v
    if 'zh*' in n:                               # undecided Chinese turns join the more common script
        k = 'zh-Hant' if n.get('zh-Hant', 0) > n.get('zh', 0) else 'zh'
        n[k] = n.get(k, 0) + n.pop('zh*')
    tot = sum(n.values())
    if not tot:
        return {'primary': 'en', 'shares': {}}
    shares = {k: round(v / tot, 2) for k, v in sorted(n.items(), key=lambda x: -x[1]) if v / tot >= .005}
    return {'primary': next(iter(shares)), 'shares': shares}


def show_projects(items, only=None):
    print(f"{'#':>3}  {'turns':>5}  {'chars':>7}  {'convs':>5}  last        project")
    for i, (name, p) in enumerate(items, 1):
        if only is not None:
            if name not in only:
                continue
            p = only[name]
        ss = p.get('sessions', {})
        last = max((s['last'] for s in ss.values()), default='')[:10]
        print(f"{i:>3}  {p['turns']:>5}  {p['chars']:>7}  {len(ss):>5}  {last:<10}  {name}")


def show_sessions(items, which):
    for i in sorted(which):
        name, p = items[i - 1]
        print(f"\n[{i}] {name}")
        for sid, s in sorted(p.get('sessions', {}).items(), key=lambda x: x[1]['first']):
            print(f"   {sid}  {s['first'][:10]}  {s['turns']:>3} turns  {s['chars']:>6} chars  {s['title']}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True)
    ap.add_argument('--show', help='project numbers whose conversations to list')
    ap.add_argument('--keep', help="project numbers to keep, e.g. 1,3,5-8 or 'all'")
    ap.add_argument('--drop', help='project numbers to remove (applied after --keep)')
    ap.add_argument('--keep-sessions', help='session ids; within their projects keep only these')
    ap.add_argument('--drop-sessions', help='session ids to remove')
    a = ap.parse_args()

    d = Path(a.data)
    full = d / 'full'
    manifest = json.loads(((full if full.is_dir() else d) / 'manifest.json').read_text())
    items = ordered(manifest)
    n = len(items)

    if a.show:
        show_sessions(items, nums(a.show, n)); return
    if not (a.keep or a.drop or a.keep_sessions or a.drop_sessions):
        show_projects(items)
        print('lang:', json.dumps(main_lang(manifest['projects'])))
        return

    keep = nums(a.keep or 'all', n) - nums(a.drop, n)
    ksess = {x.strip() for x in (a.keep_sessions or '').split(',') if x.strip()}
    dsess = {x.strip() for x in (a.drop_sessions or '').split(',') if x.strip()}
    if not full.is_dir():
        full.mkdir()
        for name, p in items:
            shutil.copy2(d / p['file'], full / p['file'])
        shutil.copy2(d / 'manifest.json', full / 'manifest.json')

    out = dict(manifest, projects={})
    for i, (name, p) in enumerate(items, 1):
        f = d / p['file']
        if i not in keep:
            if f.exists():
                f.unlink()
            continue
        sess = dict(p.get('sessions', {}))
        mine = ksess & set(sess)
        allowed = (mine or set(sess)) - dsess
        if not allowed:
            if f.exists():
                f.unlink()
            continue
        data = json.loads((full / p['file']).read_text())
        data['turns'] = [t for t in data['turns'] if t['session'] in allowed]   # tids keep their numbers
        f.write_text(json.dumps(data, ensure_ascii=False, separators=(',', ':')))
        sess = {k: v for k, v in sess.items() if k in allowed}
        out['projects'][name] = dict(p, sessions=sess, turns=sum(s['turns'] for s in sess.values()),
                                     chars=sum(s['chars'] for s in sess.values()))
    out['total_turns'] = sum(p['turns'] for p in out['projects'].values())
    out['total_chars'] = sum(p['chars'] for p in out['projects'].values())
    out['est_tokens'] = int(out['total_chars'] * 1.15)
    out['lang'] = main_lang(out['projects'])
    out['selection'] = {k: v for k, v in vars(a).items() if k in ('keep', 'drop', 'keep_sessions', 'drop_sessions') and v}
    (d / 'manifest.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(json.dumps({k: out[k] for k in ('total_turns', 'total_chars', 'est_tokens', 'lang')}))
    show_projects(items, out['projects'])        # same numbers as the full list


if __name__ == '__main__':
    main()
