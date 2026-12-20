#!/usr/bin/env python3
"""Multi-agent snapshot of the user's AI workbench, as evidence for Y3 (tools) and Y6 (workbench).

Supports Claude Code, Codex, Antigravity, T3 Code, Copilot, Hermes, Pi, and shared agent roots
(~/.agents, ~/.config/magpie/library). Run after select.py: inspects only user agent config roots
and the working folders of the selected projects.

Lists names and counts ONLY — never file contents or secrets:
  - instruction files (AGENTS.md, CLAUDE.md, GEMINI.md, .github/copilot-instructions.md)
  - skills (SKILL.md), custom agents, commands, hooks, permission rules, MCP server names
  - local plugins, scheduled tasks / automations / agent workflows (excluding repo CI/CD)
  - share of git commits to those configuration paths made by the local git user.

Usage: workbench.py --data DIR --out workbench.json [--home ~] [--claude-dir ~/.claude]
"""
from pathlib import Path
import sys
# select.py next to this script shadows the standard 'select' module that subprocess needs
sys.path[:] = [p for p in sys.path if p and Path(p).resolve() != Path(__file__).resolve().parent]
import argparse
import json
import re
import shutil
import sqlite3
import subprocess
import tempfile
from datetime import datetime

CAP = 40
CONF = [
    '.claude', '.codex', '.agents', '.gemini', '.cursor', '.copilot',
    'skills', 'agents', 'commands', 'hooks', '.claude-plugin',
    'AGENTS.md', 'CLAUDE.md', 'GEMINI.md', '.mcp.json', '.github/copilot-instructions.md',
]
SKIP_NAMES = {'.DS_Store', '.gitkeep', '.run-jitter-salt'}


def load_json(p):
    try:
        return json.loads(Path(p).read_text(encoding='utf-8'))
    except Exception:
        return None


def md_info(p, root=None):
    try:
        rel = str(p.relative_to(root)) if root else p.name
        return {
            'path': rel,
            'lines': sum(1 for _ in p.open(errors='ignore')),
            'modified': datetime.fromtimestamp(p.stat().st_mtime).strftime('%Y-%m-%d'),
        }
    except Exception:
        return None


def names(paths):
    out = sorted({
        p.parent.name if p.name == 'SKILL.md' else p.stem
        for p in paths
        if p.name not in SKIP_NAMES and not p.name.startswith('.')
    })
    return out[:CAP] + ([f'… +{len(out) - CAP}'] if len(out) > CAP else [])


def settings_info(files):
    hooks, allow, deny, ask, mode, sandbox, plugins = set(), 0, 0, 0, None, False, []
    for f in files:
        j = load_json(f)
        if not isinstance(j, dict):
            continue
        h = j.get('hooks')
        if isinstance(h, dict):
            hooks |= {k for k, v in h.items() if v}
        pm = j.get('permissions') or {}
        if isinstance(pm, dict):
            allow += len(pm.get('allow') or [])
            deny += len(pm.get('deny') or [])
            ask += len(pm.get('ask') or [])
            mode = pm.get('defaultMode') or mode
        sandbox = sandbox or bool((j.get('sandbox') or {}).get('enabled'))
        plugins += [k for k, v in (j.get('enabledPlugins') or {}).items() if v]
    return {
        'hooks': sorted(hooks), 'allow': allow, 'deny': deny, 'ask': ask,
        'default_mode': mode, 'sandbox': sandbox, 'enabled_plugins': sorted(set(plugins)),
    }


def _mcp_names_from_json(path):
    j = load_json(path)
    if not isinstance(j, dict):
        return []
    srvs = j.get('mcpServers') or j.get('mcp_servers') or {}
    return sorted(srvs.keys()) if isinstance(srvs, dict) else []


def _mcp_names_from_toml(path):
    try:
        text = Path(path).read_text(encoding='utf-8', errors='replace')
    except OSError:
        return []
    return sorted(set(re.findall(r'(?m)^\[mcp_servers\.([A-Za-z0-9_-]+)\]', text)))


def _count_t3_schedules(home):
    db = home / '.t3' / 'userdata' / 'statev2.sqlite'
    if not db.is_file():
        return 0
    tmp = tempfile.mkdtemp(prefix='ti-wb-')
    con = None
    try:
        dst = Path(tmp) / db.name
        shutil.copyfile(db, dst)
        for suf in ('-wal', '-shm'):
            extra = Path(str(db) + suf)
            if extra.is_file():
                try:
                    shutil.copyfile(extra, Path(str(dst) + suf))
                except OSError:
                    pass
        con = sqlite3.connect(str(dst))
        tabs = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if 'scheduled_tasks' not in tabs:
            return 0
        rows = con.execute('SELECT COUNT(*) FROM scheduled_tasks WHERE enabled = 1 OR run_count > 0').fetchone()
        return int(rows[0]) if rows else 0
    except Exception:
        return 0
    finally:
        if con:
            con.close()
        shutil.rmtree(tmp, ignore_errors=True)


def _count_dir_entries(path):
    if not path.is_dir():
        return 0
    return sum(1 for p in path.iterdir() if not p.name.startswith('.') and p.name not in SKIP_NAMES)


def _count_json_list(path, key):
    j = load_json(path)
    if isinstance(j, dict):
        items = j.get(key)
        if isinstance(items, (list, dict)):
            return len(items)
    elif isinstance(j, list):
        return len(j)
    return 0


def git_share(cwd, me):
    if not me:
        return None
    try:
        r = subprocess.run(['git', '-C', cwd, 'log', '--format=%ae', '--', *CONF],
                           capture_output=True, text=True, timeout=20)
    except Exception:
        return None
    authors = [x.strip().lower() for x in r.stdout.splitlines() if x.strip()]
    return {'commits': len(authors), 'own_share': round(sum(x == me for x in authors) / len(authors), 2)} if authors else None


def project(cwd, me):
    root = Path(cwd)
    if not root.is_dir():
        return None
    cl = root / '.claude'
    inst_candidates = [
        root / 'AGENTS.md', root / 'CLAUDE.md', cl / 'CLAUDE.md', root / 'CLAUDE.local.md',
        root / 'GEMINI.md', root / '.github' / 'copilot-instructions.md',
    ]
    mds = [m for m in (md_info(x, root) for x in inst_candidates if x.is_file()) if m]
    nested = (list(root.glob('*/AGENTS.md')) + list(root.glob('*/CLAUDE.md')))[:CAP]

    skill_paths = []
    for pat in (
        '.claude/skills/*/SKILL.md', '.codex/skills/*/SKILL.md', '.agents/skills/*/SKILL.md',
        '.gemini/skills/*/SKILL.md', 'skills/*/SKILL.md', '*/skills/*/SKILL.md',
    ):
        skill_paths.extend(root.glob(pat))

    agent_paths = list(cl.glob('agents/*.md')) + list(root.glob('agents/*.md')) + list(root.glob('.agents/*.md'))
    cmd_paths = list(cl.glob('commands/*.md')) + list(root.glob('commands/*.md'))
    manifests = []
    for m in list(root.glob('.claude-plugin/plugin.json')) + list(root.glob('*/.claude-plugin/plugin.json')):
        j = load_json(m)
        if isinstance(j, dict):
            manifests.append(j.get('name') or m.parent.parent.name)

    mcp_names = _mcp_names_from_json(root / '.mcp.json')
    settings = settings_info([
        cl / 'settings.json', cl / 'settings.local.json',
        root / '.codex' / 'hooks.json', root / '.cursor' / 'hooks.json',
    ])
    return {
        'instruction_files': mds,
        'claude_md': mds,  # backwards-compatible alias for existing templates
        'nested_instruction_files': len(nested),
        'nested_claude_md': len(nested),
        'skills': names(skill_paths),
        'agents': names(agent_paths),
        'commands': names(cmd_paths),
        'settings': settings,
        'mcp_json': bool(mcp_names) or (root / '.mcp.json').exists(),
        'mcp_servers': mcp_names,
        'plugin_manifests': sorted(set(manifests)),
        'git': git_share(cwd, me),
    }


def _plugin_parts(entries):
    """What an installed plugin brings: counts of its skills, subagents and MCP servers (latest install)."""
    rows = entries if isinstance(entries, list) else [entries]
    path = next((Path(r['installPath']) for r in reversed(rows) if isinstance(r, dict) and r.get('installPath')), None)
    if not path or not path.is_dir():
        return {'skills': 0, 'agents': 0, 'mcp': 0}
    mcp = (load_json(path / '.mcp.json') or {}).get('mcpServers') or \
        (load_json(path / '.claude-plugin' / 'plugin.json') or {}).get('mcpServers') or {}
    return {'skills': len(list(path.glob('skills/*/SKILL.md'))), 'agents': len(list(path.glob('agents/*.md'))),
            'mcp': len(mcp) if isinstance(mcp, dict) else 0}


def _collect_user_workbench(home, claude_dir, active_labels):
    """Collect user-level workbench assets across all active & shared local agent homes."""
    H_claude = Path(claude_dir)
    H_codex = home / '.codex'
    H_gemini = home / '.gemini'
    H_agents = home / '.agents'
    H_t3 = home / '.t3'
    H_hermes = home / '.hermes'
    H_pi = home / '.pi' / 'agent'
    H_copilot = home / '.copilot'
    H_magpie = home / '.config' / 'magpie' / 'library'

    inst_files = []
    for cand in (
        H_claude / 'CLAUDE.md', H_codex / 'AGENTS.md', H_agents / 'AGENTS.md',
        H_gemini / 'GEMINI.md', H_gemini / 'AGENTS.md',
    ):
        if cand.is_file():
            info = md_info(cand, home)
            if info:
                inst_files.append(info)

    skill_roots = [
        H_claude / 'skills', H_codex / 'skills', H_agents / 'skills',
        H_gemini / 'skills', H_gemini / 'config' / 'skills',
        H_hermes / 'skills', H_pi / 'skills', H_copilot / 'skills',
        H_magpie / 'skills',
    ]
    skill_paths = []
    for sr in skill_roots:
        if sr.is_dir():
            skill_paths.extend(sr.glob('*/SKILL.md'))
            skill_paths.extend(sr.glob('*/*/SKILL.md'))

    agent_paths = list(H_claude.glob('agents/*.md')) + list(H_codex.glob('agents/*.md')) + list(H_agents.glob('*.md'))
    cmd_paths = list(H_claude.glob('commands/*.md')) + list(H_codex.glob('prompts/*.md'))

    settings = settings_info([
        H_claude / 'settings.json', H_claude / 'settings.local.json',
        H_codex / 'hooks.json', home / '.cursor' / 'hooks.json',
    ])
    if (H_claude / 'hooks').is_dir():
        hook_scripts = [p.name for p in (H_claude / 'hooks').iterdir()
                        if p.is_file() and not p.name.startswith('.') and p.name not in SKIP_NAMES]
        settings['hooks'] = sorted(set(settings['hooks']) | set(hook_scripts))

    mcp_servers = sorted(set(
        _mcp_names_from_json(H_claude / 'settings.json')
        + _mcp_names_from_json(home / '.mcp.json')
        + _mcp_names_from_json(H_gemini / 'settings.json')
        + _mcp_names_from_toml(H_codex / 'config.toml')
    ))

    mk = load_json(H_claude / 'plugins' / 'known_marketplaces.json') or {}
    local_mk = sorted(
        k for k, v in mk.items()
        if isinstance(v, dict) and ((v.get('source') or {}).get('source') == 'directory' or v.get('source') == 'directory')
    )
    inst = (load_json(H_claude / 'plugins' / 'installed_plugins.json') or {}).get('plugins') or {}
    plugins = [
        {'name': k.split('@')[0], 'marketplace': k.split('@')[-1], 'local': k.split('@')[-1] in local_mk,
         **_plugin_parts(inst[k])}
        for k in sorted(inst)
    ]

    scheduled = (
        _count_dir_entries(H_claude / 'scheduled-tasks')
        + _count_dir_entries(H_claude / 'jobs')
        + _count_dir_entries(H_codex / 'automations')
        + _count_dir_entries(H_t3 / 'workflows')
        + _count_t3_schedules(home)
        + _count_json_list(H_hermes / 'cron' / 'jobs.json', 'jobs')
        + _count_json_list(home / '.agent-autoloop' / 'rules.json', 'rules')
    )

    return {
        'active_agents': active_labels,
        'instruction_files': inst_files,
        'claude_md': inst_files[0] if inst_files else None,
        'skills': names(skill_paths),
        'agents': names(agent_paths),
        'commands': names(cmd_paths),
        'settings': settings,
        'mcp_servers': mcp_servers,
        'plugins': plugins,
        'local_marketplaces': local_mk,
        'scheduled': scheduled,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--home', default=str(Path.home()), help='User home directory for multi-agent workbench scan')
    ap.add_argument('--claude-dir', help='Override ~/.claude directory (defaults to <home>/.claude)')
    a = ap.parse_args()
    home = Path(a.home).expanduser()
    claude_dir = Path(a.claude_dir).expanduser() if a.claude_dir else (home / '.claude')
    manifest = json.loads((Path(a.data) / 'manifest.json').read_text(encoding='utf-8'))
    try:
        me = subprocess.run(['git', 'config', '--global', 'user.email'],
                            capture_output=True, text=True).stdout.strip().lower()
    except Exception:
        me = ''

    active_labels = [x.get('label') for x in (manifest.get('agents') or []) if isinstance(x, dict) and x.get('label')]
    if not active_labels and manifest.get('agent'):
        active_labels = [manifest['agent']]

    user = _collect_user_workbench(home, claude_dir, active_labels)
    projects = {}
    for name, p in manifest.get('projects', {}).items():
        if p.get('cwd'):
            info = project(p['cwd'], me)
            if info:
                projects[name] = info

    sdk = sum(v for k, v in (manifest.get('excluded_sessions') or {}).items()
              if k.startswith('sdk') or ':sdk' in k)
    own_plugins = sorted(
        {m for x in projects.values() for m in x['plugin_manifests']}
        | {pl['name'] for pl in user['plugins'] if pl['local']}
    )
    all_hooks = sorted(set(user['settings']['hooks']) | {h for x in projects.values() for h in x['settings']['hooks']})
    all_mcp = sorted(set(user['mcp_servers']) | {m for x in projects.values() for m in x['mcp_servers']})
    with_inst = sum(bool(x['instruction_files']) for x in projects.values())

    out = {
        'created': datetime.now().isoformat(timespec='seconds'),
        'agents': active_labels,
        'user': user,
        'projects': projects,
        'automation': {'sdk_sessions': sdk, 'scheduled': user['scheduled']},
        'totals': {
            'projects_with_instruction_files': with_inst,
            'projects_with_claude_md': with_inst,
            'project_skills': sum(len(x['skills']) for x in projects.values()),
            'own_plugins': own_plugins,
            'hooks': all_hooks,
            'mcp_servers': all_mcp,
            'allow_rules': user['settings']['allow'] + sum(x['settings']['allow'] for x in projects.values()),
        },
    }
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(out['totals'] | out['automation'], ensure_ascii=False))


if __name__ == '__main__':
    main()
