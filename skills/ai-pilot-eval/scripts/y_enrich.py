#!/usr/bin/env python3
"""Agent-agnostic AI Proficiency (Y-axis) enrichment & activity.json builder.

For extractors that do not emit Claude-native `turn['y']` or `activity.json`
(Codex, Antigravity, T3 Code, Copilot, Copilot CLI, Hermes, Pi), derives the
unified Y evidence and session activity intervals from standard extracted turn fields:
  - model (`m`), effort (`eff` when present), AI-active duration (`at`)
  - non-basic tools (`tools`: Skill, Agent, WebSearch, Browser, mcp:<name>, plus any `tools` the extractor named)
  - settings and context commands typed before the turn (`pre`), peak context share (`ctx`) when logged
  - multimodal image attachments (`img`), background/subagent spawns (`bg`)
  - next-turn revision signal (`fix`)
  - best-effort local workspace `cwd` lookup so workbench.py can inspect project rules/skills.
"""
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

IMG_RE = re.compile(r'\[(?:Image attached|Attached image|Screenshot|IDE .*image)[^\]]*\]', re.I)
BROWSER_RE = re.compile(r'(preview_|browser|playwright|screenshot|open_url|navigate)', re.I)
SEARCH_RE = re.compile(r'(search_web|web_search|websearch|web_fetch|fetch_url)', re.I)


def _parse_ts(s):
    if not s:
        return None
    val = str(s).strip()
    if len(val) == 16:
        val += ':00'
    if val.endswith('Z'):
        val = val[:-1] + '+00:00'
    try:
        dt = datetime.fromisoformat(val)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except ValueError:
        return None


def infer_cwd(project_name, home=None):
    """Best-effort lookup of a project's local working directory from its readable name."""
    raw = project_name.split(':', 1)[1] if ':' in project_name else project_name
    if not raw or raw.startswith(('feishu-', '(no-folder)', 'http')):
        return None
    base = Path(home).expanduser() if home else Path.home()
    candidates = [
        base / 'projects' / raw,
        base / 'code' / raw,
        base / 'workspace' / raw,
        base / 'dev' / raw,
        base / raw,
    ]
    if raw.startswith('projects-'):
        candidates.insert(0, base / 'projects' / raw[len('projects-'):])
    for cand in candidates:
        if cand.is_dir():
            return str(cand)
    return None


def enrich_directory(data_dir, want_y=True, home=None):
    """Ensure every project in `data_dir` has unified `turn['y']`, `cwd`, and returns `activity` dict."""
    root = Path(data_dir)
    manifest_path = root / 'manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    act_path = root / 'activity.json'
    activity = json.loads(act_path.read_text(encoding='utf-8')) if act_path.is_file() else {}

    for pname, pinfo in manifest.get('projects', {}).items():
        if not pinfo.get('cwd'):
            guessed = infer_cwd(pname, home=home)
            if guessed:
                pinfo['cwd'] = guessed
        if not want_y:
            continue
        fp = root / pinfo['file']
        if not fp.is_file():
            continue
        blob = json.loads(fp.read_text(encoding='utf-8'))
        turns = blob.get('turns', [])
        if not turns:
            continue
        has_native_y = any(isinstance(t.get('y'), dict) and t['y'] for t in turns)
        has_native_act = pname in activity and bool(activity[pname])
        if has_native_y and has_native_act:
            continue

        by_sess = defaultdict(list)
        for t in turns:
            by_sess[t.get('session') or 's0'].append(t)

        proj_act = activity.setdefault(pname, {})
        changed = False
        for sid, sturns in by_sess.items():
            human, act_iv = [], []
            for idx, t in enumerate(sturns):
                ts = _parse_ts(t.get('ts'))
                dur = t.get('duration_sec')
                dur_val = float(dur) if isinstance(dur, (int, float)) and dur > 0 else None
                if ts is not None:
                    human.append([round(ts, 1), 'msg'])
                    span = dur_val if dur_val is not None else 15.0
                    act_iv.append([round(ts, 1), round(ts + span, 1)])
                if not has_native_y:
                    tools = Counter()
                    bg = 0
                    for a in (t.get('actions') or []):
                        a_s = str(a)
                        if a_s.startswith('subagent:') or 'spawn_agent' in a_s or 'invoke_subagent' in a_s or 'delegate_task' in a_s:
                            tools['Agent'] += 1
                            bg += 1
                        elif a_s.startswith('mcp:') or a_s.startswith('mcp_'):
                            srv = a_s.split(':', 1)[-1].split('_', 1)[0][:24]
                            tools[f'mcp:{srv}'] += 1
                        elif SEARCH_RE.search(a_s):
                            tools['WebSearch'] += 1
                        elif BROWSER_RE.search(a_s):
                            tools['Browser'] += 1
                    for _ in (t.get('skills') or []):
                        tools['Skill'] += 1
                    for k, v in (t.pop('tools', None) or {}).items():   # tools the extractor named itself
                        tools[str(k)] += int(v or 1)
                    imgs = len(IMG_RE.findall(t.get('user') or ''))
                    nxt = sturns[idx + 1] if idx + 1 < len(sturns) else None
                    fix = 1 if (nxt and nxt.get('revises_prev')) else 0
                    y_obj = {}
                    if t.get('model'):
                        y_obj['m'] = t['model']
                    if t.get('effort'):
                        y_obj['eff'] = t['effort']
                    if dur_val is not None:
                        y_obj['at'] = int(round(dur_val))
                    if tools:
                        y_obj['tools'] = dict(tools)
                    if imgs:
                        y_obj['img'] = imgs
                    if bg:
                        y_obj['bg'] = bg
                    if fix:
                        y_obj['fix'] = 1
                    if t.get('ctx'):
                        y_obj['ctx'] = t.pop('ctx')
                    if t.get('pre'):
                        y_obj['pre'] = t.pop('pre')       # settings / context commands typed before this turn
                    if t.pop('auto_model', None):
                        y_obj['auto'] = 1                 # the model was picked by the tool's auto mode (Y1)          # peak context, percent of the window (Codex token_count)
                    t['y'] = y_obj
                    changed = True
            if sid not in proj_act and human:
                proj_act[sid] = {'human': human, 'act': act_iv, 'main': act_iv, 'subs': [], 'waits': []}

        if changed:
            blob['turns'] = turns
            fp.write_text(json.dumps(blob, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')

    manifest['y'] = bool(want_y)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding='utf-8')
    if want_y:
        act_path.write_text(json.dumps(activity, separators=(',', ':')), encoding='utf-8')
    return activity
