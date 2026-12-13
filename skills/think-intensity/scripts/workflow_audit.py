#!/usr/bin/env python3
"""Read-only audit of real local AI workflows, scheduled jobs, automations, and attention leverage.

Focuses strictly on AI Agent workflows, scheduled tasks, and automation hooks (excluding generic CI/CD):
  1. Agent Autoloop (~/.agent-autoloop/rules.json + hub.db facts)
  2. Hermes Cron (~/.hermes/cron/jobs.json + executions.db)
  3. Agent workflows, scheduled tasks & hooks (~/.t3/workflows, ~/.t3/userdata/statev2.sqlite scheduled_tasks,
     ~/.codex/automations, ~/.claude/hooks, ~/.codex/hooks.json, ~/.cursor/hooks.json)
"""
import json
import math
import shutil
import sqlite3
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

SKIP_NAMES = {'.DS_Store', '.run-jitter-salt', '.gitkeep'}


def _parse_ts(val):
    if val is None:
        return None
    if isinstance(val, (int, float)):
        v = float(val)
        if v > 1e12:
            v /= 1000.0
        return datetime.fromtimestamp(v, tz=timezone.utc)
    s = str(val).strip()
    if not s:
        return None
    if s.endswith('Z'):
        s = s[:-1] + '+00:00'
    try:
        dt = datetime.fromisoformat(s)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _connect_copy(db_path):
    """Copy SQLite DB (+ wal/shm if present) to a temp dir for lock-free read-only inspection."""
    tmp = tempfile.mkdtemp(prefix='ti-wf-')
    dst = Path(tmp) / db_path.name
    shutil.copyfile(db_path, dst)
    for suf in ('-wal', '-shm'):
        extra = Path(str(db_path) + suf)
        if extra.is_file():
            try:
                shutil.copyfile(extra, Path(str(dst) + suf))
            except OSError:
                pass
    return sqlite3.connect(str(dst)), tmp


def _audit_autoloop(home, start_dt, end_dt, tz):
    base = home / '.agent-autoloop'
    rules_file = base / 'rules.json'
    hub_db = base / 'hub.db'
    if not rules_file.is_file() and not hub_db.is_file():
        return None

    rule_names = []
    if rules_file.is_file():
        try:
            data = json.loads(rules_file.read_text(encoding='utf-8'))
            for r in data.get('rules') or []:
                if isinstance(r, dict) and r.get('name'):
                    rule_names.append(str(r['name']))
        except (OSError, ValueError):
            pass

    finished = answers = cards = 0
    active_days = set()
    if hub_db.is_file():
        con = tmp = None
        try:
            con, tmp = _connect_copy(hub_db)
            for (raw,) in con.execute('SELECT fact FROM facts'):
                try:
                    f = json.loads(raw)
                except ValueError:
                    continue
                dt = _parse_ts(f.get('at'))
                if not dt or not (start_dt <= dt < end_dt):
                    continue
                kind = f.get('type') or ''
                if kind == 'finish':
                    finished += 1
                    active_days.add(dt.astimezone(tz).strftime('%Y-%m-%d'))
                elif kind == 'answer':
                    answers += 1
                elif kind == 'delivered':
                    cards += 1
        except sqlite3.DatabaseError:
            pass
        finally:
            if con:
                con.close()
            if tmp:
                shutil.rmtree(tmp, ignore_errors=True)

    silent = max(0, finished - answers)
    return {
        'id': 'autoloop',
        'name': 'Agent Autoloop 规则中台',
        'defined': len(rule_names),
        'runs': finished,
        'succeeded': finished,
        'silent_runs': silent,
        'human_interventions': answers,
        'cards_delivered': cards,
        'active_days': len(active_days),
        'items': rule_names[:12],
    }


def _audit_hermes_cron(home, start_dt, end_dt, tz):
    base = home / '.hermes' / 'cron'
    jobs_file = base / 'jobs.json'
    exec_db = base / 'executions.db'
    if not jobs_file.is_file() and not exec_db.is_file():
        return None

    job_names = {}
    if jobs_file.is_file():
        try:
            raw = json.loads(jobs_file.read_text(encoding='utf-8'))
            jobs = raw.get('jobs', raw) if isinstance(raw, dict) else raw
            if isinstance(jobs, list):
                for j in jobs:
                    if isinstance(j, dict):
                        jid = str(j.get('id') or j.get('name') or '')
                        if jid:
                            job_names[jid] = str(j.get('name') or jid)
            elif isinstance(jobs, dict):
                for k, j in jobs.items():
                    if isinstance(j, dict):
                        job_names[str(k)] = str(j.get('name') or k)
        except (OSError, ValueError):
            pass

    runs = succeeded = failed = silent = 0
    active_days = set()
    active_jobs = set()
    if exec_db.is_file():
        con = tmp = None
        try:
            con, tmp = _connect_copy(exec_db)
            cols = {r[1] for r in con.execute('PRAGMA table_info(executions)').fetchall()}
            if {'job_id', 'status', 'started_at'}.issubset(cols):
                has_handoff = 'handoff_pending' in cols
                sel = 'SELECT job_id, status, started_at' + (', handoff_pending' if has_handoff else ', 0') + ' FROM executions'
                for jid, st, started, handoff in con.execute(sel):
                    dt = _parse_ts(started)
                    if not dt or not (start_dt <= dt < end_dt):
                        continue
                    runs += 1
                    active_jobs.add(str(jid))
                    active_days.add(dt.astimezone(tz).strftime('%Y-%m-%d'))
                    low = str(st or '').lower()
                    if low in ('completed', 'succeeded', 'success', 'ok', 'done'):
                        succeeded += 1
                        if not handoff:
                            silent += 1
                    elif low in ('failed', 'error', 'timeout'):
                        failed += 1
        except sqlite3.DatabaseError:
            pass
        finally:
            if con:
                con.close()
            if tmp:
                shutil.rmtree(tmp, ignore_errors=True)

    return {
        'id': 'hermes-cron',
        'name': 'Hermes 定时任务',
        'defined': max(len(job_names), len(active_jobs)),
        'active_jobs': len(active_jobs),
        'runs': runs,
        'succeeded': succeeded,
        'failed': failed,
        'silent_runs': silent,
        'human_interventions': max(0, succeeded - silent),
        'active_days': len(active_days),
        'items': list(job_names.values())[:12],
    }


def _audit_hooks_and_automations(home):
    items = []
    # Claude hooks dir
    ch = home / '.claude' / 'hooks'
    if ch.is_dir():
        for p in sorted(ch.iterdir()):
            if p.is_file() and not p.name.startswith('.') and p.name not in SKIP_NAMES:
                items.append(f'claude-hook:{p.name}')

    # Codex automations dir
    ca = home / '.codex' / 'automations'
    if ca.is_dir():
        for p in sorted(ca.iterdir()):
            if not p.name.startswith('.') and p.name not in SKIP_NAMES:
                items.append(f'codex-automation:{p.name}')

    # Codex / Cursor hooks.json
    for label, rel in (('codex-hooks', '.codex/hooks.json'), ('cursor-hooks', '.cursor/hooks.json')):
        fp = home / rel
        if fp.is_file():
            try:
                data = json.loads(fp.read_text(encoding='utf-8'))
                hooks = data.get('hooks', data) if isinstance(data, dict) else {}
                if isinstance(hooks, dict) and hooks:
                    for ev_name, entries in hooks.items():
                        if entries:
                            items.append(f'{label}:{ev_name}')
            except (OSError, ValueError):
                pass

    # T3 local workflows dir (~/.t3/workflows)
    t3_wf = home / '.t3' / 'workflows'
    if t3_wf.is_dir():
        for p in sorted(t3_wf.iterdir()):
            if not p.name.startswith('.') and p.name not in SKIP_NAMES:
                items.append(f't3-workflow:{p.name}')

    # T3 scheduled tasks
    t3_db = home / '.t3' / 'userdata' / 'statev2.sqlite'
    t3_runs = 0
    if t3_db.is_file():
        con = tmp = None
        try:
            con, tmp = _connect_copy(t3_db)
            tabs = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if 'scheduled_tasks' in tabs:
                for title, enabled, rcnt in con.execute('SELECT title, enabled, run_count FROM scheduled_tasks'):
                    if enabled or (rcnt or 0) > 0:
                        items.append(f't3-schedule:{title or "task"}')
                        t3_runs += int(rcnt or 0)
        except sqlite3.DatabaseError:
            pass
        finally:
            if con:
                con.close()
            if tmp:
                shutil.rmtree(tmp, ignore_errors=True)

    if not items and t3_runs == 0:
        return None
    return {
        'id': 'hooks-automations',
        'name': 'Agent 工作流与定时/Hook',
        'defined': len(items),
        'runs': t3_runs,
        'succeeded': t3_runs,
        'silent_runs': t3_runs,
        'human_interventions': 0,
        'active_days': 0,
        'items': items[:12],
    }


def _curve(val, scale, cap):
    if val <= 0:
        return 0.0
    return cap * (1.0 - math.exp(-val / scale))


def assess(since_str, until_str, home=None, git_roots=None, author_emails=None, tz_offset=8, strict_privacy=False):
    """Run read-only local AI workflow & attention-leverage audit for [since_str, until_str]."""
    tz = timezone(timedelta(hours=tz_offset))
    start_dt = datetime.fromisoformat(since_str + 'T00:00:00').replace(tzinfo=tz)
    end_dt = datetime.fromisoformat(until_str + 'T00:00:00').replace(tzinfo=tz) + timedelta(days=1)
    base_home = Path(home).expanduser() if home else Path.home()

    sources = []
    for entry in (
        _audit_autoloop(base_home, start_dt, end_dt, tz),
        _audit_hermes_cron(base_home, start_dt, end_dt, tz),
        _audit_hooks_and_automations(base_home),
    ):
        if entry:
            sources.append(entry)

    defined_total = sum(s['defined'] for s in sources)
    runs_total = sum(s['runs'] for s in sources)
    succeeded_total = sum(s['succeeded'] for s in sources)
    silent_total = sum(s['silent_runs'] for s in sources)
    human_int = sum(s['human_interventions'] for s in sources)
    max_active_days = max((s['active_days'] for s in sources), default=0)
    success_rate = round(succeeded_total / runs_total * 100, 1) if runs_total else None
    silent_rate = round(silent_total / succeeded_total * 100, 1) if succeeded_total else None

    if defined_total == 0 and runs_total == 0:
        score = None
        summary = '本机未检测到已配置或运行中的定时任务、Agent 工作流或自动化规则。'
    else:
        built_pts = _curve(defined_total, 8.0, 30.0)
        live_pts = _curve(succeeded_total, 80.0, 26.0) + _curve(max_active_days, 18.0, 14.0)
        silent_pts = _curve(silent_total, 60.0, 18.0) + ((silent_rate / 100.0) * 12.0 if silent_rate is not None else 0.0)
        score = round(min(96.0, 16.0 + built_pts + live_pts + silent_pts), 1)
        if runs_total > 0:
            summary = (
                f'共查到 {defined_total} 项定时任务/工作流资产，周期内实际运行 {runs_total} 次'
                f'（成功 {succeeded_total} 次，静默完成免打扰 {silent_total} 次，人工仅介入 {human_int} 次）。'
            )
        else:
            summary = f'共查到 {defined_total} 项定时任务/工作流资产，暂未捕获本地执行日志。'

    cleaned_sources = []
    for s in sources:
        row = dict(s)
        if strict_privacy:
            row.pop('items', None)
        cleaned_sources.append(row)

    return {
        'score': score,
        'defined_total': defined_total,
        'runs_total': runs_total,
        'succeeded_total': succeeded_total,
        'silent_runs': silent_total,
        'human_interventions': human_int,
        'active_days': max_active_days,
        'success_rate': success_rate,
        'silent_rate': silent_rate,
        'summary': summary,
        'sources': cleaned_sources,
    }
