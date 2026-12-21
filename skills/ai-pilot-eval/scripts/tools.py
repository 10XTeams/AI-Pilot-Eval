#!/usr/bin/env python3
"""Step 1c: the user declares which of the skills, subagents and MCP servers used in the selected projects they wrote.

Lists every tool the selected conversations used, one row per plugin (its skills, subagents and MCP servers
together) or per standalone skill, subagent type and MCP server, with how often it was used and where it came
from (a plugin from a local folder or a marketplace, project or user configuration, built in). The source is shown
for reference only: nothing is pre-selected and only the rows the user declares count as theirs. A project's
configuration being committed by the user does not show who wrote the tool it wires in.

Writes own_tools.json and marks, on every turn of the project files, the user's own tools used in it
(`own`). Raters read `own` (rubric.md, rubric-y.md); aggregate.py scores Y6 from it.

Usage:
  tools.py --data RUN/data [--workbench RUN/workbench.json]                 # list
  tools.py --data RUN/data [--workbench …] --own 1,3,5-8 [--out RUN/own_tools.json]
  tools.py --data RUN/data [--workbench …] --own none                       # the user wrote none of them
If the user does not answer, do not run --own: Y6 then uses behaviour only.
"""
import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

# slash commands that are the agent's own controls, not tools someone built
BUILTIN_CMDS = {
    'clear', 'compact', 'model', 'exit', 'resume', 'config', 'status', 'cost', 'mcp', 'context', 'help', 'fast',
    'effort', 'rename', 'reload-plugins', 'reload-skills', 'permissions', 'plugin', 'doctor', 'statusline', 'login',
    'logout', 'theme', 'goal', 'loop', 'btw', 'feedback', 'init', 'memory', 'agents', 'hooks', 'ide', 'add-dir',
    'export', 'vim', 'bug', 'upgrade', 'usage', 'rewind', 'tasks', 'todos', 'output-style', 'terminal-setup',
    'privacy-settings', 'release-notes', 'sandbox', 'bashes', 'workflows', 'review', 'pr-comments',
}
BUILTIN_AGENTS = {'general-purpose', 'explore', 'plan', 'statusline-setup', 'claude-code-guide', 'fork', 'output-style-setup'}
NAME = re.compile(r'^[A-Za-z0-9][\w.:-]*$')
KIND_ZH = {'plugin': '插件', 'skill': 'skill', 'agent': '子代理', 'mcp': 'MCP'}


def used_in(turn):
    """(kind, name) of every tool a turn used: skills (called or typed as a slash command), subagent types, MCP."""
    out = set()
    for s in turn.get('skills') or []:
        out.add(('skill', str(s)))
    u = turn.get('user') or ''
    if u.startswith('/'):
        tok = u.split()[0][1:]
        if NAME.match(tok) and tok.lower() not in BUILTIN_CMDS:
            out.add(('skill', tok))
    for a in turn.get('subagents') or []:
        out.add(('agent', str(a)))
    for k in ((turn.get('y') or {}).get('tools') or {}):
        if k.startswith('mcp:'):
            out.add(('mcp', k[4:]))
    return out


def row_of(kind, name):
    """The row a tool is listed under: its plugin when it has one, otherwise the tool itself."""
    if kind in ('skill', 'agent') and ':' in name:
        return ('plugin', name.split(':', 1)[0])
    if kind == 'mcp':
        m = re.match(r'plugin_([^_]+)_', name)
        if m:
            return ('plugin', m.group(1))
    return (kind, name)


def source(row, wb):
    """Where the tool came from, shown to help the user answer; never counted as a declaration."""
    kind, name = row
    if kind == 'agent' and name.lower() in BUILTIN_AGENTS:
        return '内置'
    if not wb:
        return ''
    tot, user, projects = wb.get('totals') or {}, wb.get('user') or {}, wb.get('projects') or {}
    if kind == 'plugin':
        if name in (tot.get('own_plugins') or []):
            return '从本地文件夹安装的插件'
        mk = next((p.get('marketplace') for p in user.get('plugins') or [] if p.get('name') == name), None)
        return f'插件市场（{mk}）' if mk else ''
    field = {'skill': 'skills', 'agent': 'agents', 'mcp': 'mcp_servers'}[kind]
    for pname, p in projects.items():
        if name in (p.get(field) or []):
            return f'项目 {pname} 的配置'
    if name in (user.get(field) or []):
        return '用户级配置'
    return ''


def collect(data, wb):
    m = json.loads((Path(data) / 'manifest.json').read_text())
    rows = {}
    for pname, p in (m.get('projects') or {}).items():
        f = Path(data) / p['file']
        if not f.exists():
            continue
        for t in json.loads(f.read_text()).get('turns') or []:
            for kind, name in used_in(t):
                r = rows.setdefault(row_of(kind, name), {'items': set(), 'turns': 0, 'projects': set()})
                r['items'].add(f'{kind}:{name}')
                r['turns'] += 1
                r['projects'].add(pname)
    out = []
    for (kind, name), r in sorted(rows.items(), key=lambda x: (-x[1]['turns'], x[0])):
        out.append({'kind': kind, 'name': name, 'items': sorted(r['items']), 'turns': r['turns'],
                    'projects': sorted(r['projects']), 'source_hint': source((kind, name), wb)})
    for i, r in enumerate(out, 1):
        r['n'] = i
    return m, out


def pick(spec, n):
    got = set()
    for part in re.split(r'[,，\s]+', spec.strip()):
        if not part:
            continue
        a, _, b = part.partition('-')
        lo, hi = int(a), int(b or a)
        if not (1 <= lo <= hi <= n):
            raise SystemExit(f'--own: {part} is outside 1–{n}')
        got.update(range(lo, hi + 1))
    return got


def annotate(data, manifest, own_items):
    """Write `own` (the user's own tools used in that turn) onto every turn; returns the number of turns marked."""
    n = 0
    for p in (manifest.get('projects') or {}).values():
        f = Path(data) / p['file']
        if not f.exists():
            continue
        blob = json.loads(f.read_text())
        for t in blob.get('turns') or []:
            mine = sorted(name for kind, name in used_in(t) if f'{kind}:{name}' in own_items)
            t.pop('own', None)
            if mine:
                t['own'] = mine
                n += 1
        f.write_text(json.dumps(blob, ensure_ascii=False, separators=(',', ':')))
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True)
    ap.add_argument('--workbench')
    ap.add_argument('--own', help='row numbers the user declared as theirs (1,3,5-8), or "none"')
    ap.add_argument('--out', help='own_tools.json [<data>/../own_tools.json]')
    a = ap.parse_args()
    wb = json.loads(Path(a.workbench).read_text()) if a.workbench and Path(a.workbench).exists() else None
    manifest, rows = collect(a.data, wb)
    if a.own is None:
        print(f"{'#':>3}  {'类型':<4} {'名称':<28} {'轮次':>5} {'项目':>4}  来源（仅供参考）")
        for r in rows:
            print(f"{r['n']:>3}  {KIND_ZH[r['kind']]:<4} {r['name'][:28]:<28} {r['turns']:>5} {len(r['projects']):>4}  {r['source_hint']}"
                  + (f"（{len(r['items'])} 项）" if r['kind'] == 'plugin' else ''))
        print(f"{len(rows)} tools. Ask the user which rows they wrote; record with --own 1,3,5-8 or --own none")
        return
    mode = a.own.strip().lower()
    if mode == 'detected':
        raise SystemExit('--own detected is gone: own tools are declared by the user (--own 1,3,5-8 or --own none)')
    chosen = set() if mode == 'none' else pick(a.own, len(rows))
    for r in rows:
        r['own'] = r['n'] in chosen
        r['source'] = 'declared' if r['own'] else None
    items = {i for r in rows if r['own'] for i in r['items']}
    marked = annotate(a.data, manifest, items)
    out = Path(a.out) if a.out else Path(a.data).resolve().parent / 'own_tools.json'
    out.write_text(json.dumps({'declared': True, 'mode': 'none' if mode == 'none' else 'rows', 'rows': rows},
                              ensure_ascii=False, indent=1))
    print(f"own tools: {sum(r['own'] for r in rows)} of {len(rows)} rows ({len(items)} tools), marked on {marked} turns -> {out}")


if __name__ == '__main__':
    sys.exit(main())
