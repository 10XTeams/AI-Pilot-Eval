#!/usr/bin/env python3
"""Choices the user made inside a skill's own page, attached to the turn where the user came back.

Some skills ask the user to decide on a page of their own instead of in the chat: Opera Stage's
decision page writes `docs/decision/<report>.decisions.json`. The transcript then shows only
"answered, go on", so raters could not tell that the user made the calls. This adds, to the first
turn of the project at or after each submission, a `skill_choices` entry that counts who decided
each item. It records counts only, never what was chosen (rubric: a choice made on the page is the
user's judgment; its content is not needed).

    {"skill": "opera", "report": "018-1209-Spec-Question-Report",
     "user": 17, "delegated": 0, "unattended": 0, "default": 6}

user = picked on the page by the user (no `decided_by`, or `po…`); delegated = the user handed the item
to the AI; unattended = decided by the AI during an unattended run; default = left at the default.

Called by extract_all.py. Standalone, for an existing run whose manifest has no `cwd`:
    skill_choices.py --data RUN/data [--cwd PROJECT=PATH …]
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

KINDS = ('user', 'delegated', 'unattended', 'default', 'other')


def who(item):
    by = str(item.get('decided_by') or '').strip().lower()
    if not by or by.startswith('po'):
        return 'user'
    return by if by in KINDS else 'other'


def minute(ts):
    """ISO time -> 'YYYY-MM-DDTHH:MM' in UTC, the form turns carry in `ts`."""
    try:
        d = datetime.fromisoformat(str(ts).replace('Z', '+00:00'))
    except ValueError:
        return None
    if d.tzinfo:
        d = d.astimezone(timezone.utc)
    return d.strftime('%Y-%m-%dT%H:%M')


def opera_submissions(root):
    """[(submitted minute, report name, counts)] from Opera decision files under root (and its parent)."""
    out, seen = [], set()
    for base in (Path(root), Path(root).parent):
        for f in sorted((base / 'docs' / 'decision').glob('*.decisions.json')):
            if f.resolve() in seen:
                continue
            seen.add(f.resolve())
            try:
                d = json.loads(f.read_text())
            except (OSError, ValueError):
                continue
            items = d.get('items') if isinstance(d, dict) else None
            at = minute(d.get('submitted_at')) if isinstance(d, dict) and d.get('submitted_at') else None
            if not isinstance(items, dict) or not at:
                continue
            counts = {k: 0 for k in KINDS}
            for it in items.values():
                if isinstance(it, dict):
                    counts[who(it)] += 1
            counts = {k: v for k, v in counts.items() if v}
            if counts:
                out.append((at, f.name[:-len('.decisions.json')], counts))
    return out


def attach(data, manifest, cwds=None):
    """Add `skill_choices` to the project files in `data`. Returns the number of submissions attached."""
    data = Path(data)
    since = str(manifest.get('since') or '')[:10]
    until = str(manifest.get('until') or '')[:10]
    n = 0
    for name, p in (manifest.get('projects') or {}).items():
        root = (cwds or {}).get(name) or p.get('cwd')
        if not root or not Path(root).is_dir():
            continue
        subs = [s for s in opera_submissions(root) if (not since or s[0][:10] >= since) and (not until or s[0][:10] <= until)]
        if not subs:
            continue
        f = data / p['file']
        blob = json.loads(f.read_text())
        turns = blob.get('turns') or []
        for t in turns:
            t.pop('skill_choices', None)               # idempotent on re-runs
        hit = 0
        for at, report, counts in subs:
            t = next((t for t in turns if t.get('ts', '') >= at), None)
            if t is None:
                continue                               # submitted after the last rated turn
            t.setdefault('skill_choices', []).append({'skill': 'opera', 'report': report, **counts})
            hit += 1
        if hit:
            f.write_text(json.dumps(blob, ensure_ascii=False, separators=(',', ':')))
            n += hit
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True, help='the run data folder with manifest.json')
    ap.add_argument('--cwd', action='append', default=[], metavar='PROJECT=PATH',
                    help='project folder for a manifest entry that has no cwd; repeatable')
    a = ap.parse_args()
    m = json.loads((Path(a.data) / 'manifest.json').read_text())
    cwds = dict(x.split('=', 1) for x in a.cwd)
    print(f'skill_choices: {attach(a.data, m, cwds)} page submissions attached')


if __name__ == '__main__':
    sys.exit(main())
