#!/usr/bin/env python3
"""Extract several agents' transcripts into one data folder.

Runs each chosen agent's extractor (see agents.py) with --label, so project names read
"<label>:<project>" (e.g. "copilot:my-app"), then merges the project files and manifests
into --out. select.py, batch.py and every later step work on the result unchanged, and
aggregate.py scores each agent separately as well as together.

Usage:
  extract_all.py --out DIR [--agents current | --agents claude,copilot | --all-agents]
                 [--current-agent LABEL]
                 [--days 30 | --since YYYY-MM-DD [--until YYYY-MM-DD]]
                 [--include REGEX] [--exclude REGEX] [--max-turns-per-project N]
                 [--source LABEL=PATH ...]
By default (`--agents current`), only the currently running host agent is extracted.
Pass `--all-agents` (or `--agents all`) to opt in to every supported agent detected
with sessions in the period, or pass a comma-separated `--agents` list.
"""
import argparse
import hashlib
import importlib.util
import json
import shutil
import socket
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, HERE / file)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


ag = load('ti_agents', 'agents.py')
det = load('ti_detect', 'detect.py')
ex = load('ti_extract', 'extract.py')
ye = load('ti_y_enrich', 'y_enrich.py')
sc = load('ti_skill_choices', 'skill_choices.py')


def resolve_agents(agents_arg, all_agents=False, current_agent=None, since=None, env=None):
    """Resolve which agent entries to extract.

    Default is strictly the single currently running host agent (`current`).
    Multi-agent extraction happens only when explicitly requested via `--all-agents`,
    `--agents all`, or a comma-separated list of agent labels.
    """
    spec = 'all' if all_agents else (agents_arg or 'current').strip()
    if spec == 'all':
        if since is None:
            since = datetime.now(timezone.utc) - timedelta(days=30)
        return [ag.lookup(r['id']) for r in det.detect(since) if r['supported'] and r['recent']]
    if spec == 'current':
        entry = ag.lookup(current_agent.strip()) if current_agent else ag.detect_current_agent(env=env)
        if not entry:
            known = ', '.join(x['label'] for x in ag.AGENTS)
            raise ValueError(
                'Cannot detect the currently running host agent. '
                f'Pass --agents <label> (known: {known}) or --all-agents to include all detected agents.'
            )
        if not entry['extractor']:
            raise ValueError(f'{entry["name"]} is detected but not supported yet (no extractor).')
        return [entry]
    chosen = []
    seen = set()
    for k in (x.strip() for x in spec.split(',') if x.strip()):
        entry = ag.lookup(k)
        if not entry:
            raise ValueError(f'Unknown agent "{k}". Known: ' + ', '.join(x['label'] for x in ag.AGENTS))
        if not entry['extractor']:
            raise ValueError(f'{entry["name"]} is detected but not supported yet (no extractor).')
        if entry['id'] not in seen:
            seen.add(entry['id'])
            chosen.append(entry)
    return chosen


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    ap.add_argument('--agents', default='current',
                    help='"current" (default: only the currently running agent), "all", or comma-separated labels')
    ap.add_argument('--all-agents', action='store_true',
                    help='opt in to extract every supported local agent with sessions in the period')
    ap.add_argument('--current-agent',
                    help='explicit label of the currently running host agent when --agents current is used')
    ap.add_argument('--days', type=int, default=30)
    ap.add_argument('--since')
    ap.add_argument('--until')
    ap.add_argument('--include')
    ap.add_argument('--exclude')
    ap.add_argument('--max-turns-per-project', type=int, default=0)
    ap.add_argument('--source', action='append', default=[], metavar='LABEL=PATH',
                    help='custom transcript location for one agent, e.g. copilot=/path/to/Code/User; repeatable')
    ap.add_argument('--no-y', action='store_true',
                    help='leave out AI Proficiency (Y axis) turn evidence and activity.json')
    a = ap.parse_args()

    now = datetime.now(timezone.utc)
    until = datetime.fromisoformat(a.until).replace(tzinfo=timezone.utc) + timedelta(days=1) if a.until else now
    since = datetime.fromisoformat(a.since).replace(tzinfo=timezone.utc) if a.since else until - timedelta(days=a.days)
    try:
        chosen = resolve_agents(a.agents, all_agents=a.all_agents, current_agent=a.current_agent, since=since)
    except ValueError as err:
        sys.exit(str(err))
    if not chosen:
        sys.exit('No supported agent with sessions in the period. Run detect.py to see what is on this machine.')

    custom = {}
    for item in a.source:
        lab, _, path = item.partition('=')
        entry = ag.lookup(lab.strip())
        if not entry or not path:
            sys.exit(f'--source expects LABEL=PATH with a known label, got "{item}"')
        custom.setdefault(entry['label'], []).append(path)

    out = Path(a.out)
    parts = out / '.parts'
    if parts.exists():
        shutil.rmtree(parts)
    common = []
    for opt in ('days', 'since', 'until', 'include', 'exclude', 'max_turns_per_project'):
        v = getattr(a, opt)
        if v not in (None, 0, ''):
            common += ['--' + opt.replace('_', '-'), str(v)]

    merged = None
    merged_activity = {}
    agents_meta = []
    for entry in chosen:
        dst = parts / entry['label']
        # -X utf8 is not inherited and -I ignores PYTHONUTF8; without it Windows reads transcripts in the ANSI code page
        cmd = [sys.executable, '-X', 'utf8', '-I', str(HERE / entry['extractor']), '--out', str(dst), '--label', entry['label'], *common]
        if a.no_y and entry['extractor'] == 'extract.py':
            cmd.append('--no-y')
        paths = custom.get(entry['label'], [])
        if entry['extractor'] == 'extract.py':
            paths = paths[-1:]                       # extract.py reads a single projects folder
        for path in paths:
            cmd += [entry['home_opt'], path]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0:
            print(f'[{entry["label"]}] extractor failed, skipped:\n{r.stderr.strip()[-800:]}', file=sys.stderr)
            continue
        part_act = ye.enrich_directory(dst, want_y=not a.no_y)
        m = json.loads((dst / 'manifest.json').read_text())
        if merged is None:
            merged = {k: m[k] for k in ('since', 'until', 'created')}
            merged.update({'projects': {}, 'excluded_sessions': {}, 'entrypoint_filter': {}, 'sources': {}})
        for name, p in m['projects'].items():
            out.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(dst / p['file'], out / p['file'])
            merged['projects'][name] = p
        if not a.no_y:
            for pname, sess_map in part_act.items():
                merged_activity.setdefault(pname, {}).update(sess_map)
        for k, v in m.get('excluded_sessions', {}).items():
            merged['excluded_sessions'][f"{entry['label']}:{k}"] = v
        merged['entrypoint_filter'][entry['label']] = m.get('entrypoint_filter')
        merged['redacted'] = merged.get('redacted', 0) + m.get('redacted', 0)
        merged['sources'][entry['label']] = m.get('sources') or custom.get(entry['label']) or [entry['where']]
        agents_meta.append({'id': entry['id'], 'label': entry['label'], 'name': entry['name'],
                            'turns': m.get('total_turns', 0), 'projects': len(m['projects'])})
    if merged is None:
        sys.exit('Every extractor failed; see the messages above.')
    merged['agents'] = agents_meta
    merged['agent'] = agents_meta[0]['id'] if len(agents_meta) == 1 else 'multi'
    merged['y'] = not a.no_y
    merged['device_id'] = hashlib.sha256(socket.gethostname().encode('utf-8')).hexdigest()[:12]
    shutil.rmtree(parts, ignore_errors=True)
    out.mkdir(parents=True, exist_ok=True)
    if not a.no_y:
        (out / 'activity.json').write_text(json.dumps(merged_activity, separators=(',', ':')), encoding='utf-8')
    for x in agents_meta:
        print(f"[{x['label']}] {x['name']}: {x['turns']} turns in {x['projects']} projects")
    # choices the user made on a skill's own page (Opera Stage decisions): counts only, on the turn they came back
    merged['skill_choices'] = sc.attach(out, merged)
    if merged['skill_choices']:
        print(f"skill pages: {merged['skill_choices']} decision submissions attached")
    ex.write_manifest(out, merged)


if __name__ == '__main__':
    main()
