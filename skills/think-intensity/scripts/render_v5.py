#!/usr/bin/env python3
"""Build an offline ThinkIntensity report from a v5 payload.

Usage: python3 -I render_v5.py --payload payload.v1.json --out report.html [--inline]
"""
import argparse
import json
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
ASSETS = SKILL / 'assets'


def _thresholds(payload):
    """Older reports only carry the profile ID. Never resolve arbitrary input paths."""
    profile = payload.get('role_profile') or {}
    if profile.get('quadrant_thresholds'):
        return profile['quadrant_thresholds']
    name = profile.get('id', 'swe')
    if name in ('swe', 'pm'):
        path = SKILL.parents[1] / 'profiles' / f'{name}.json'
        if path.is_file():
            return json.loads(path.read_text(encoding='utf-8'))['quadrant_thresholds']
    return None


def _preview_data(payload):
    """Keep case text, identifiers and local skill names out of chat previews."""
    preview = {key: payload[key] for key in (
        'schema_version', 'role_profile', 'window', 'hygiene', 'axes', 'quadrant',
        'trajectory', 'understanding', 'rubric_version', 'pending', 'outcomes', 'scored_turns',
        'execution_stats', 'agents', 'models', 'weekly', 'daily', 'hourly', 'recommendations',
    ) if key in payload}
    if payload.get('workflows'):
        wf = dict(payload['workflows'])
        wf['sources'] = [{k: v for k, v in s.items() if k != 'items'} for s in (wf.get('sources') or [])]
        preview['workflows'] = wf
    preview['sub_dimensions'] = [{k: v for k, v in d.items() if k != 'example'}
                                 for d in payload.get('sub_dimensions', [])]
    preview['skills'] = {key: value for key, value in (payload.get('skills') or {}).items()
                         if key in ('unique_count', 'total_triggered')}
    library = (payload.get('skills') or {}).get('library')
    if library:
        preview['skills']['library'] = {k: v for k, v in library.items() if k != 'examples'}
    preview['case_count'] = len(payload.get('evidence') or [])
    return preview


def build_html(payload, inline=False):
    """Inline the local template, styles, code and data. Keep user input out of markup."""
    template = (ASSETS / 'report-v5.html').read_text(encoding='utf-8')
    css = (ASSETS / 'report-v5.css').read_text(encoding='utf-8')
    js = (ASSETS / 'report-v5.js').read_text(encoding='utf-8')
    data = json.dumps({'report': _preview_data(payload) if inline else payload,
                       'thresholds': _thresholds(payload)},
                      ensure_ascii=False, allow_nan=False, separators=(',', ':'))
    return (template.replace('@@MODE@@', 'inline' if inline else 'standalone')
            .replace('/*@@STYLE@@*/', css)
            .replace('/*@@SCRIPT@@*/', js)
            .replace('@@PAYLOAD@@', data.replace('<', r'\u003c')))


def main():
    parser = argparse.ArgumentParser(description='Render a self-contained ThinkIntensity v5 report.')
    parser.add_argument('--payload', required=True)
    parser.add_argument('--out', required=True)
    parser.add_argument('--inline', action='store_true', help='Embed a preview without private cases or skill names')
    args = parser.parse_args()
    payload = json.loads(Path(args.payload).read_text(encoding='utf-8'))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build_html(payload, inline=args.inline), encoding='utf-8')
    print(f'Rendered v5 report: {out} ({out.stat().st_size} bytes)')


if __name__ == '__main__':
    main()
