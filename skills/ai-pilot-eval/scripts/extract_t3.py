#!/usr/bin/env python3
"""Extract user-authored turns from local T3 Code transcripts (~/.t3/userdata/statev2.sqlite).

Reads native user threads (skipping subagent/delegated child threads and imported transcripts
from Claude/Codex/Pi so cross-agent runs do not double-count), recording active model,
elapsed duration, and assistant responses into the standard AI Pilot Eval turn format.
"""
import argparse
import importlib.util
import json
import os
import re
import shutil
import sqlite3
import sys
import tempfile
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, HERE / file)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


ex = _load('ti_extract', 'extract.py')
ag = _load('ti_agents', 'agents.py')

SELF_MARK = re.compile(r'think-intensity|ai-pilot-rating|ai-pilot-eval|ti-rater|pilot-rater|评测我最近\s*30\s*天的思考强度|最近\s*30\s*天的\s*AI\s*驾驭力评(?:级|估)')
SYNTHETIC_PREFIX = (
    '[T3 Code: this message came through',
    'Context handoff (full_thread_summary):',
    'The plannotator plugin sent a message:',
    'Plannotator Inbox:',
    'Delegated task node:',
)


def t3_dbs(extra):
    if extra:
        out = []
        for p in extra:
            pp = Path(p)
            out.append(pp if pp.is_file() else pp / 'userdata' / 'statev2.sqlite')
        return [p for p in out if p.is_file()]
    return [h / '.t3' / 'userdata' / 'statev2.sqlite' for h in ag.homes() if (h / '.t3' / 'userdata' / 'statev2.sqlite').is_file()]


def connect_copy(db):
    tmp = tempfile.mkdtemp(prefix='ti-t3-')
    dst = Path(tmp) / 'statev2.sqlite'
    shutil.copyfile(db, dst)
    for suf in ('-wal', '-shm'):
        src_extra = Path(str(db) + suf)
        if src_extra.is_file():
            try:
                shutil.copyfile(src_extra, Path(str(dst) + suf))
            except OSError:
                pass
    return sqlite3.connect(str(dst)), tmp


def clean_user(text):
    t = (text or '').strip()
    t = re.sub(r'\[Assistant quote\]\(t3-citation://[^\)]+\)\s*', '', t)
    t = re.sub(r'\[([^\]]+)\]\(t3-context://v1/preview-annotation/[^\)]+\)', r'\1', t)
    return t.strip()


def extract_db(db, since, until, excluded):
    con, tmp = connect_copy(db)
    con.row_factory = sqlite3.Row
    try:
        proj_map = {}
        for r in con.execute('SELECT project_id, title, workspace_root FROM projection_projects'):
            root = r['workspace_root'] or ''
            name = Path(root).name if root else (r['title'] or '(no-project)')
            proj_map[r['project_id']] = name

        thread_model = {}
        for r in con.execute('SELECT thread_id, model FROM orchestration_v2_projection_provider_sessions WHERE model IS NOT NULL'):
            thread_model[r['thread_id']] = r['model']

        threads = {}
        for r in con.execute('SELECT thread_id, project_id, title, default_provider, runtime_mode, payload_json FROM orchestration_v2_projection_threads'):
            p = json.loads(r['payload_json']) if r['payload_json'] else {}
            threads[r['thread_id']] = {
                'project': proj_map.get(r['project_id'], '(no-project)'),
                'provider': r['default_provider'] or 't3',
                'runtime_mode': r['runtime_mode'] or '',
                'model': thread_model.get(r['thread_id']) or (p.get('modelSelection') or {}).get('model'),
                'created_by': p.get('createdBy'),
            }

        subagent_runs = defaultdict(list)
        try:
            for r in con.execute('SELECT thread_id, run_id, provider, payload_json FROM orchestration_v2_projection_subagents'):
                subagent_runs[(r['thread_id'], r['run_id'])].append(r['provider'] or 'subagent')
        except sqlite3.OperationalError:
            pass

        msgs_by_thread = defaultdict(list)
        for r in con.execute('SELECT thread_id, run_id, role, created_at, payload_json FROM orchestration_v2_projection_messages ORDER BY created_at'):
            msgs_by_thread[r['thread_id']].append(dict(r))

        projects, meta = defaultdict(list), {}
        for tid, rows in msgs_by_thread.items():
            if tid.startswith(('thread:subagent:', 'thread:delegated-task:')):
                excluded['subagent'] = excluded.get('subagent', 0) + 1
                continue
            if tid.startswith('import:'):
                excluded['imported-from-other-agent'] = excluded.get('imported-from-other-agent', 0) + 1
                continue
            tinfo = threads.get(tid, {'project': '(no-project)', 'provider': 't3', 'runtime_mode': '', 'model': None})
            if tinfo.get('created_by') == 'agent' and tid.startswith('mcp:'):
                excluded['agent-launched'] = excluded.get('agent-launched', 0) + 1
                continue
            turns, langs, cur, self_run = [], {}, None, False
            sid = tid[-8:]
            for r in rows:
                when = ex.parse_ts(r['created_at'] or '')
                if not when:
                    continue
                p = json.loads(r['payload_json']) if r['payload_json'] else {}
                role = r['role']
                if role == 'user':
                    if when < since or when >= until:
                        cur = None
                        continue
                    if p.get('createdBy') == 'agent':
                        cur = None
                        continue
                    text = clean_user(p.get('text') or '')
                    if not text or text.startswith(SYNTHETIC_PREFIX):
                        cur = None
                        continue
                    if SELF_MARK.search(text):
                        self_run = True
                    cur = {
                        'session': sid,
                        'ts': when.isoformat()[:16],
                        'user': text[:3000],
                        '_texts': [],
                        '_start_ts': when.timestamp(),
                    }
                    if tinfo.get('model'):
                        cur['model'] = str(tinfo['model'])
                    if tinfo.get('runtime_mode') == 'full-access':
                        cur['autopilot'] = True
                    subs = subagent_runs.get((tid, r['run_id']))
                    if subs:
                        cur['actions'] = [f'subagent: {s}' for s in subs[:6]]
                    sks = re.findall(r'(?:^|\s)[\$/]([a-z0-9][a-z0-9-]{2,32})\b', text)
                    if sks:
                        cur['skills'] = list(dict.fromkeys(sks))[:6]
                    turns.append(cur)
                    lg = ex.turn_lang(text)
                    if lg:
                        langs[lg] = langs.get(lg, 0) + 1
                elif role == 'assistant' and cur is not None:
                    cur['_end_ts'] = when.timestamp()
                    atxt = (p.get('text') or '').strip()
                    if atxt:
                        cur['_texts'].append(atxt)
            if self_run:
                excluded['think-intensity'] = excluded.get('think-intensity', 0) + 1
                continue
            if turns:
                projects[tinfo['project']].extend(turns)
                meta[sid] = (f"t3-{tinfo.get('provider') or 'web'}", langs)
        return projects, meta
    finally:
        con.close()
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    ap.add_argument('--days', type=int, default=30)
    ap.add_argument('--since')
    ap.add_argument('--until')
    ap.add_argument('--include')
    ap.add_argument('--exclude')
    ap.add_argument('--t3-home', action='append')
    ap.add_argument('--max-turns-per-project', type=int, default=0)
    ap.add_argument('--label')
    a = ap.parse_args()

    now = datetime.now(timezone.utc)
    until = datetime.fromisoformat(a.until).replace(tzinfo=timezone.utc) + timedelta(days=1) if a.until else now
    since = datetime.fromisoformat(a.since).replace(tzinfo=timezone.utc) if a.since else until - timedelta(days=a.days)
    dbs = t3_dbs(a.t3_home)
    if not dbs:
        sys.exit('No T3 Code statev2.sqlite found; pass --t3-home <path to .t3>')
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    excluded = {}
    all_projects, all_meta = defaultdict(list), {}
    for db in dbs:
        projs, meta = extract_db(db, since, until, excluded)
        for k, v in projs.items():
            all_projects[k].extend(v)
        all_meta.update(meta)

    manifest = {
        'since': since.date().isoformat(),
        'until': (until - timedelta(seconds=1)).date().isoformat(),
        'created': now.isoformat()[:16],
        'agent': 't3-code',
        'sources': [str(d) for d in dbs],
        'projects': {},
        'excluded_sessions': excluded,
        'entrypoint_filter': None,
    }
    for proj, turns in sorted(all_projects.items()):
        if a.include and not re.search(a.include, proj, re.I):
            continue
        if a.exclude and re.search(a.exclude, proj, re.I):
            continue
        name = f'{a.label}:{proj}' if a.label else proj
        ep_map = {sid: ep for sid, (ep, _) in all_meta.items()}
        lg_map = {sid: lg for sid, (_, lg) in all_meta.items()}
        ex.add_project(out, manifest, name, turns, ep_map, lg_map, max_turns=a.max_turns_per_project, default_ep='t3-web')
    ex.write_manifest(out, manifest)


if __name__ == '__main__':
    main()
