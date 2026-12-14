#!/usr/bin/env python3
"""Snapshot of the user's Claude Code workbench, as evidence for Y3 (tools) and Y6 (workbench).
Run after select.py: looks at ~/.claude and the working folders of the selected projects only.

Lists names and counts, never file contents: skills, agents, commands, hooks, permission mode and
rule counts, installed plugins (and whether they come from a local folder, i.e. probably the
user's own), CLAUDE.md files (lines, last change), plugin manifests in the project folders, and the
share of commits to those configuration paths made by the local git user. Programmatic sdk-*
sessions counted by extract.py are reported as automation.

Usage: workbench.py --data DIR --out workbench.json [--claude-dir ~/.claude]
"""
from pathlib import Path
import sys
# select.py next to this script shadows the standard 'select' module that subprocess needs
sys.path[:] = [p for p in sys.path if p and Path(p).resolve() != Path(__file__).resolve().parent]
import argparse
import json
import subprocess
from datetime import datetime
from pathlib import Path

CAP = 40
CONF = ['.claude', 'skills', 'agents', 'commands', 'hooks', '.claude-plugin', 'CLAUDE.md', '.mcp.json']


def load(p):
    try:
        return json.loads(Path(p).read_text())
    except Exception:
        return None


def md_info(p):
    try:
        return {'path': p.name if p.parent.name != '.claude' else '.claude/' + p.name,
                'lines': sum(1 for _ in p.open(errors='ignore')),
                'modified': datetime.fromtimestamp(p.stat().st_mtime).strftime('%Y-%m-%d')}
    except Exception:
        return None


def names(paths):
    out = sorted({p.parent.name if p.name == 'SKILL.md' else p.stem for p in paths})
    return out[:CAP] + ([f'… +{len(out) - CAP}'] if len(out) > CAP else [])


def settings_info(files):
    hooks, allow, deny, ask, mode, sandbox, plugins = set(), 0, 0, 0, None, False, []
    for f in files:
        j = load(f)
        if not isinstance(j, dict):
            continue
        hooks |= set((j.get('hooks') or {}).keys())
        pm = j.get('permissions') or {}
        allow += len(pm.get('allow') or []); deny += len(pm.get('deny') or []); ask += len(pm.get('ask') or [])
        mode = pm.get('defaultMode') or mode
        sandbox = sandbox or bool((j.get('sandbox') or {}).get('enabled'))
        plugins += [k for k, v in (j.get('enabledPlugins') or {}).items() if v]
    return {'hooks': sorted(hooks), 'allow': allow, 'deny': deny, 'ask': ask, 'default_mode': mode,
            'sandbox': sandbox, 'enabled_plugins': sorted(set(plugins))}


def git_share(cwd, me):
    if not me:
        return None
    try:
        r = subprocess.run(['git', '-C', cwd, 'log', '--format=%ae', '--', *CONF], capture_output=True, text=True, timeout=20)
    except Exception:
        return None
    authors = [x.strip().lower() for x in r.stdout.splitlines() if x.strip()]
    return {'commits': len(authors), 'own_share': round(sum(x == me for x in authors) / len(authors), 2)} if authors else None


def project(cwd, me):
    root = Path(cwd)
    if not root.is_dir():
        return None
    cl = root / '.claude'
    mds = [m for m in (md_info(x) for x in [root / 'CLAUDE.md', cl / 'CLAUDE.md', root / 'CLAUDE.local.md'] if x.exists()) if m]
    nested = [x for x in root.glob('*/CLAUDE.md')][:CAP]
    skills = list(cl.glob('skills/*/SKILL.md')) + list(root.glob('skills/*/SKILL.md')) + list(root.glob('*/skills/*/SKILL.md'))
    manifests = []
    for m in list(root.glob('.claude-plugin/plugin.json')) + list(root.glob('*/.claude-plugin/plugin.json')):
        j = load(m)
        if isinstance(j, dict):
            manifests.append(j.get('name') or m.parent.parent.name)
    return {'claude_md': mds, 'nested_claude_md': len(nested),
            'skills': names(skills), 'agents': names(list(cl.glob('agents/*.md')) + list(root.glob('agents/*.md'))),
            'commands': names(list(cl.glob('commands/*.md')) + list(root.glob('commands/*.md'))),
            'settings': settings_info([cl / 'settings.json', cl / 'settings.local.json']),
            'mcp_json': (root / '.mcp.json').exists(), 'plugin_manifests': sorted(set(manifests)),
            'git': git_share(cwd, me)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--claude-dir', default=str(Path.home() / '.claude'))
    a = ap.parse_args()
    manifest = json.loads((Path(a.data) / 'manifest.json').read_text())
    H = Path(a.claude_dir)
    try:
        me = subprocess.run(['git', 'config', '--global', 'user.email'], capture_output=True, text=True).stdout.strip().lower()
    except Exception:
        me = ''

    mk = load(H / 'plugins' / 'known_marketplaces.json') or {}
    local_mk = sorted(k for k, v in mk.items() if isinstance(v, dict) and (v.get('source') or {}).get('source') == 'directory'
                      or isinstance(v, dict) and v.get('source') == 'directory')
    inst = (load(H / 'plugins' / 'installed_plugins.json') or {}).get('plugins') or {}
    plugins = [{'name': k.split('@')[0], 'marketplace': k.split('@')[-1], 'local': k.split('@')[-1] in local_mk}
               for k in sorted(inst)]
    user = {'claude_md': md_info(H / 'CLAUDE.md') if (H / 'CLAUDE.md').exists() else None,
            'skills': names(list(H.glob('skills/*/SKILL.md')) + list(H.glob('skills/*/*/SKILL.md'))),
            'agents': names(list(H.glob('agents/*.md'))), 'commands': names(list(H.glob('commands/*.md'))),
            'settings': settings_info([H / 'settings.json', H / 'settings.local.json']),
            'plugins': plugins, 'local_marketplaces': local_mk,
            'scheduled': len(list(H.glob('scheduled-tasks/*'))) + len(list(H.glob('jobs/*/')))}
    projects = {}
    for name, p in manifest['projects'].items():
        if p.get('cwd'):
            info = project(p['cwd'], me)
            if info:
                projects[name] = info
    sdk = sum(v for k, v in (manifest.get('excluded_sessions') or {}).items() if k.startswith('sdk'))
    out = {'created': datetime.now().isoformat(timespec='seconds'), 'user': user, 'projects': projects,
           'automation': {'sdk_sessions': sdk, 'scheduled': user['scheduled']},
           'totals': {'projects_with_claude_md': sum(bool(x['claude_md']) for x in projects.values()),
                      'project_skills': sum(len(x['skills']) for x in projects.values()),
                      'own_plugins': sorted({m for x in projects.values() for m in x['plugin_manifests']}
                                            | {pl['name'] for pl in plugins if pl['local']}),
                      'hooks': sorted(set(user['settings']['hooks']) | {h for x in projects.values() for h in x['settings']['hooks']}),
                      'allow_rules': user['settings']['allow'] + sum(x['settings']['allow'] for x in projects.values())}}
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(json.dumps(out['totals'] | out['automation'], ensure_ascii=False))


if __name__ == '__main__':
    main()
