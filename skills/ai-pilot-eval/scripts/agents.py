#!/usr/bin/env python3
"""Registry of the AI coding agents AI Pilot Eval knows about.

Each entry says where the agent keeps its local session transcripts and, when supported,
which extractor turns them into AI Pilot Eval turns. detect.py lists what is on this
machine, extract_all.py runs the extractors, aggregate.py names the agents in the report.

To add an agent: write scripts/extract_<agent>.py with the same options and output as
extract.py (including --label), then add an entry here with its `extractor`, `home_opt`
and `find`. An entry with `extractor: None` is listed by detect.py but not rated.
"""
import glob
import importlib.util
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent


def homes():
    """This user's home folders: the current one, plus the Windows profiles when running in WSL."""
    out = [Path.home()]
    if os.environ.get('USERPROFILE'):
        out.append(Path(os.environ['USERPROFILE']))
    out += [Path(p) for p in glob.glob('/mnt/c/Users/*') if Path(p, 'AppData').is_dir()]
    seen, uniq = set(), []
    for h in out:
        try:
            k = h.resolve()
        except OSError:
            continue
        if k not in seen and h.is_dir():
            seen.add(k)
            uniq.append(h)
    return uniq


def _files(patterns):
    out = []
    for pat in patterns:
        out += glob.glob(pat, recursive=True)
    return sorted(set(out))


def _claude():
    return _files([str(Path.home() / '.claude' / 'projects' / '*' / '*.jsonl')])


def _copilot_vscode():
    spec = importlib.util.spec_from_file_location('ti_extract_copilot', HERE / 'extract_copilot.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    pats = []
    for d in m.user_dirs(None):
        pats += [str(d / 'workspaceStorage' / '*' / 'chatSessions' / '*.json*'),
                 str(d / 'globalStorage' / 'emptyWindowChatSessions' / '*.json*')]
    return _files(pats)


def _in_homes(*rel):
    return lambda: _files([str(h.joinpath(*r)) for h in homes() for r in rel])


AGENTS = [
    # home_opt: the extractor's option for a custom location (extract_all.py --source <label>=PATH).
    {'id': 'claude-code', 'label': 'claude', 'name': 'Claude Code',
     'extractor': 'extract.py', 'home_opt': '--projects-dir', 'find': _claude,
     'where': '~/.claude/projects'},
    {'id': 'github-copilot', 'label': 'copilot', 'name': 'GitHub Copilot (VS Code)',
     'extractor': 'extract_copilot.py', 'home_opt': '--vscode-user-dir', 'find': _copilot_vscode,
     'where': 'VS Code user data: workspaceStorage/*/chatSessions'},
    {'id': 'copilot-cli', 'label': 'copilot-cli', 'name': 'GitHub Copilot CLI',
     'extractor': 'extract_copilot_cli.py', 'home_opt': '--copilot-home',
     'find': _in_homes(('.copilot', 'session-state', '*', 'events.jsonl')),
     'where': '~/.copilot/session-state'},
    {'id': 'codex', 'label': 'codex', 'name': 'Codex',
     'extractor': 'extract_codex.py', 'home_opt': '--codex-home',
     'find': _in_homes(('.codex', 'sessions', '**', '*.jsonl'), ('.codex', 'archived_sessions', '**', '*.jsonl')),
     'where': '~/.codex/sessions'},
    {'id': 'hermes', 'label': 'hermes', 'name': 'Hermes Agent',
     'extractor': 'extract_hermes.py', 'home_opt': '--hermes-home',
     'find': _in_homes(('.hermes', 'state.db')),
     'where': '~/.hermes/state.db'},
    {'id': 'pi', 'label': 'pi', 'name': 'Pi',
     'extractor': 'extract_pi.py', 'home_opt': '--pi-home',
     'find': _in_homes(('.pi', 'agent', 'sessions', '*', '*.jsonl')),
     'where': '~/.pi/agent/sessions'},
    {'id': 'antigravity', 'label': 'antigravity', 'name': 'Antigravity',
     'extractor': 'extract_antigravity.py', 'home_opt': '--antigravity-home',
     'find': _in_homes(('.gemini', 'antigravity', 'conversations', '*.db')),
     'where': '~/.gemini/antigravity/conversations'},
    {'id': 't3-code', 'label': 't3', 'name': 'T3 Code',
     'extractor': 'extract_t3.py', 'home_opt': '--t3-home',
     'find': _in_homes(('.t3', 'userdata', 'statev2.sqlite')),
     'where': '~/.t3/userdata/statev2.sqlite'},
]
BY_KEY = {k: a for a in AGENTS for k in (a['id'], a['label'])}


def lookup(key):
    return BY_KEY.get(key)


def detect_current_agent(env=None):
    """Identify the currently running host AI agent from environment signals.

    Returns an entry dict from AGENTS, or None when the host cannot be determined.
    Never falls back to selecting all agents.
    """
    e = os.environ if env is None else env
    explicit = (e.get('AI_PILOT_EVAL_AGENT') or e.get('AI_PILOT_RATING_AGENT') or e.get('THINK_INTENSITY_AGENT') or '').strip()
    if explicit:
        return lookup(explicit)
    # Check specific agent harness signals before broader IDE/container signals.
    checks = (
        ('claude', ('CLAUDECODE', 'CLAUDE_PLUGIN_ROOT', 'CLAUDE_CODE_ENTRYPOINT')),
        ('codex', ('CODEX_THREAD_ID', 'CODEX_SANDBOX', 'CODEX_CI', 'CODEX_HOME')),
        ('hermes', ('HERMES_SESSION_ID', 'HERMES_AGENT', 'HERMES_HOME')),
        ('pi', ('PI_SESSION_ID', 'PI_CODING_AGENT_DIR')),
        ('antigravity', ('ANTIGRAVITY_CLI_ALIAS', 'ANTIGRAVITY_AGENT', 'GEMINI_ANTIGRAVITY_HOME')),
        ('t3', ('T3_CODE_THREAD_ID', 'T3_ACP_MCP_NODE', 'T3_ENVIRONMENT_ID', 'T3_CODE_HOME')),
        ('copilot-cli', ('COPILOT_CLI_SESSION_ID', 'GITHUB_COPILOT_CLI')),
        ('copilot', ('GITHUB_COPILOT_CHAT', 'VSCODE_COPILOT_CHAT')),
    )
    for label, keys in checks:
        if any(e.get(k) for k in keys):
            return lookup(label)
    return None
