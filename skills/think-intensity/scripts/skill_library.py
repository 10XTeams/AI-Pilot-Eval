"""Evidence of skill maintenance, organization and reuse. Read-only; no skill code is run."""
import json
import re
import subprocess
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

DEFAULT_ROOTS = (
    '.config/magpie/library/skills', '.agents/skills', '.codex/skills', '.claude/skills',
    '.hermes/skills', '.pi/agent/skills', '.copilot/skills', '.gemini/skills',
    '.config/opencode/skills', '.cursor/skills', '.kimi/skills',
)
IGNORE = {'node_modules', 'vendor', 'examples', 'fixtures', 'dist', 'build', '__pycache__'}
REMOTES = {'github', 'gitlab', 'well-known', 'git', 'url', 'registry'}
COMMAND = re.compile(r'(?:^|\s)[$/]([a-zA-Z][\w-]{1,80})(?![\w/-])')
EDIT = r'(?:整理|修改|更新|合并|归档|修正|改进|优化|创建|新建|编写|写入|补充|沉淀|保存|完善|(?:update|edit|create|organize|revise|merge)\b)'
TARGET = r'(?:技能|\bskills?\b|SKILL\.md)'
DIRECTIVE = re.compile(
    rf'{EDIT}(?:(?!使用|调用|找|借助|用来)[^，,。！？\n]){{0,16}}{TARGET}'
    rf'|{TARGET}(?:本身|文件|内容|的规则|的流程)?\s*(?:也|需要|重新|再|帮我|请)?\s*{EDIT}', re.I)
CHECK = re.compile(r'(?:\b(?:pytest|vitest|jest|unittest|go test|cargo test|npm (?:run )?test|git diff)\b|'
                   r'测试通过|验证通过|验收通过|\b\d+\s+(?:tests? )?passed\b)', re.I)
USE_CASE = re.compile(r'适用|触发|使用场景|何时|用于|当.{1,32}时|示例|\b(?:use when|use this|when to use|trigger[s]?|example[s]?|when_to_use)\b', re.I)


def read_json(path):
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, RecursionError):
        return {}


def key(name):
    return str(name).strip().casefold().split('/')[-1].split(':')[-1]


def timestamp(value):
    try:
        dt = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError, OverflowError):
        return None


def git(repo, *args):
    try:
        result = subprocess.run(['git', '-C', str(repo), *args], text=True, errors='replace',
                                capture_output=True, timeout=10)
        return result.stdout if result.returncode == 0 else ''
    except (OSError, subprocess.TimeoutExpired):
        return ''


def project_skills(roots, start, end, authors):
    """An add can be a copied package. Only later tracked changes count as revisions."""
    for raw in roots:
        folder = Path(raw).expanduser()
        try:
            repos = [folder] if (folder / '.git').exists() else list(folder.iterdir())
        except OSError:
            continue
        for repo in repos:
            if not (repo / '.git').exists():
                continue
            paths = git(repo, 'ls-files', '-z', '--', ':(glob)**/SKILL.md').split('\0')
            paths = [p for p in paths if p and not IGNORE.intersection(Path(p).parts)]
            if not paths:
                continue
            emails = authors or {git(repo, 'config', 'user.email').strip().casefold()}
            # One history query per repository. Use exact author emails, never display-name substrings.
            history = git(repo, 'log', '--no-merges', '--no-renames', '--format=%x1e%at%x09%ae',
                          '--name-status', '--diff-filter=AM', '--since=' + start.isoformat(),
                          '--until=' + end.isoformat(), '--', ':(glob)**/SKILL.md')
            changes = defaultdict(list)
            for entry in history.split('\x1e'):
                if not entry.strip():
                    continue
                info, *lines = entry.splitlines()
                epoch, _, email = info.partition('\t')
                if not epoch.isdigit() or not email or email.casefold() not in emails:
                    continue
                event = datetime.fromtimestamp(int(epoch), start.tzinfo)
                if not start <= event < end:
                    continue
                for line in lines:
                    op, _, rel = line.partition('\t')
                    if op in ('A', 'M'):
                        changes[rel].append((event, op))
            for path in paths:
                yield repo / path, changes[path]


def skill_files(root, depth=0):
    """Visit known skill roots and category directories, skipping archives and router stubs."""
    try:
        path = root / 'SKILL.md'
        if path.is_file():
            if 'skill-router' not in path.resolve().parts and 'magpie-skills' != root.name:
                yield path, depth > 1
            return
        if depth >= 3:
            return
        for d in sorted(root.iterdir()):
            if d.name.startswith('.') or d.name in IGNORE or not d.is_dir():
                continue
            if not d.is_symlink() or (d / 'SKILL.md').is_file():
                yield from skill_files(d, depth + 1)
    except (OSError, RuntimeError):
        return


def metadata(path):
    """Use only the local document's structure. Never follow links embedded in its text."""
    try:
        with path.open('rb') as stream:
            text = stream.read(131072).decode('utf-8', errors='replace').replace('\r\n', '\n')
    except OSError:
        return None
    header = re.match(r'^\ufeff?---\n(.*?)\n---(?:\n|$)', text, re.S)
    head = header[1] if header else ''
    name = re.search(r'(?m)^name:\s*([^\n]+)', head)
    title = name[1].strip(" '\"") if name else path.parent.name
    described = bool(name and re.search(r'(?m)^description:[ \t]*(?:[>|][-+]?\n[ \t]+)?[^\s>|]', head))
    organized = bool(re.search(r'(?m)^\s*(tags|category|related_skills):[ \t]*(?!\[\])[^\s]', head))
    for child in ('references', 'scripts', 'assets', 'examples'):
        if child + '/' in text and (path.parent / child).is_dir():
            organized = True
    return key(title), described and bool(USE_CASE.search(text)), organized


def read_sources(root):
    """Read installation receipts, not agent configuration secrets or remote repositories."""
    remote, bundled, creators = set(), set(), {}
    lock = read_json(root.parent / '.skill-lock.json')
    entries = lock.get('skills')
    for name, item in (entries.items() if isinstance(entries, dict) else ()):
        if isinstance(item, dict) and item.get('sourceType') in REMOTES:
            remote.add(key(name))
    if root.parent.name == 'library':
        entries = read_json(root.parent.parent / 'library.json').get('skills') or []
        for item in entries:
            if not isinstance(item, dict):
                continue
            source = item.get('source')
            if item.get('from') or (isinstance(source, dict) and source.get('kind') in REMOTES):
                remote.add(key(item.get('name')))
    hub = read_json(root / '.hub' / 'lock.json')
    remote.update(key(s) for s in (hub.get('installed') or {}))
    try:
        bundled.update(key(s.split(':')[0]) for s in (root / '.bundled_manifest').read_text().splitlines())
    except (OSError, ValueError):
        pass
    for name, item in read_json(root / '.usage.json').items():
        if isinstance(item, dict) and item.get('created_by') in ('agent', 'curator', 'user'):
            creators[key(name)] = item['created_by']
    return remote, bundled, creators


def ledger(root, sessions, start, end, creators):
    """Separate automated management from a change following a user's explicit request."""
    try:
        stream = (root / '.curator_ledger.jsonl').open(encoding='utf-8', errors='replace')
    except OSError:
        return
    with stream:
        for line in stream:
            try:
                event = json.loads(line)
            except (ValueError, RecursionError):
                continue
            if not isinstance(event, dict) or not event.get('skill'):
                continue
            when = timestamp(event.get('ts'))
            action, actor = event.get('action'), event.get('actor')
            if event.get('before') is not None and event.get('before') == event.get('after'):
                continue
            name = key(event['skill'])
            # Creation identifies provenance even if it predates the assessment window.
            if action == 'create' and when and actor in ('agent', 'curator', 'user'):
                creators.setdefault(name, actor)
            if not when or not start <= when < end or action not in ('patch', 'write_file', 'create', 'archive', 'delete', 'remove_file'):
                continue
            if actor == 'curator':
                yield name, when, 'automatic'
                continue
            if actor == 'user':
                yield name, when, 'user'
                continue
            if actor != 'agent':
                continue
            # Hermes exports the last eight session characters and UTC timestamps to the minute.
            linked = event.get('evidence')
            sid = str(linked.get('session_id') or '')[-8:] if isinstance(linked, dict) else ''
            preceding = [t for t in sessions.get(sid, ()) if 0 <= (when-t[0]).total_seconds() <= 1800]
            prompt = max(preceding, key=lambda pair: pair[0])[1] if preceding else ''
            directed = DIRECTIVE.search(prompt) and not re.search(r'不要.{0,8}(?:改|更新|整理|写)|do not (?:edit|change)', prompt, re.I)
            yield name, when, 'requested' if directed else 'assistant'


def assess(turns, since, until, roots=None, projects=(), authors=(), tz_offset=8, strict=False):
    """Join a dated usage window with a current skill inventory. Never infer human authorship."""
    tz = timezone(timedelta(hours=tz_offset))
    start = datetime.fromisoformat(since).replace(tzinfo=tz)
    end = datetime.fromisoformat(until).replace(tzinfo=tz) + timedelta(days=1)
    roots = [Path(p).expanduser() for p in roots] if roots is not None else [Path.home()/p for p in DEFAULT_ROOTS]
    sessions = defaultdict(list)
    activity = defaultdict(set)
    checked = set()
    for t in turns:
        when = timestamp(t.get('ts'))
        if t.get('hygiene', 'valid') != 'valid' or not when or not start <= when < end:
            continue
        prompt = t.get('user') or ''
        if t.get('agent') == 'hermes' and t.get('session'):
            sessions[str(t['session'])[-8:]].append((when, prompt))
        names = {key(n) for n in t.get('skills') or [] if n}
        # A bulk context injection is not evidence that every skill was used.
        explicit = {key(n) for n in COMMAND.findall(prompt)}
        if len(names) > 4:
            names &= explicit
        names.update(explicit)
        verified = CHECK.search(' '.join(t.get('actions') or []) + ' ' +
                                (t.get('claude') or t.get('claude_head') or ''))
        for name in names:
            activity[name].add(when.astimezone(tz).date())
            if verified:
                checked.add(name)

    records = {}
    addresses = {}
    edits = defaultdict(set)
    evidence = defaultdict(set)
    automation = defaultdict(set)
    added, git_edits = set(), set()

    def register(path, grouped, origin='unknown'):
        try:
            address = path.resolve()
        except (RuntimeError, OSError):
            return None
        if address not in addresses:
            addresses[address] = metadata(path)
        entry = addresses[address]
        if not entry:
            return None
        name, described, indexed = entry
        item = records.setdefault(name, {'origins': set(), 'documented': False, 'organized': False})
        if origin != 'unknown':
            item['origins'].add(origin)
        item['documented'] |= described
        item['organized'] |= grouped or indexed
        return name

    for root in roots:
        if not root.is_dir():
            continue
        remote, bundled, creators = read_sources(root)
        for name, when, kind in ledger(root, sessions, start, end, creators):
            if kind in ('user', 'requested'):
                edits[name].add(when.astimezone(tz).date())
                evidence[name].add(kind)
            else:
                automation[kind].add(name)
        for path, grouped in skill_files(root):
            slug = key(path.parent.name)
            source = read_json(path.parent / '.source.json')
            origin = 'unknown'
            if slug in bundled:
                origin = 'bundled'
            elif slug in remote or source.get('source_url') or source.get('source_commit'):
                origin = 'external'
            elif slug in creators:
                origin = 'user' if creators[slug] == 'user' else 'generated'
            register(path, grouped, origin)

    identities = {email.strip().casefold() for email in authors if email.strip()}
    for path, changes in project_skills(projects, start, end, identities):
        name = register(path, False)
        if not name:
            continue
        for when, op in changes:
            if op == 'A':
                added.add(name)
            else:
                git_edits.add(name)
                evidence[name].add('git')
                edits[name].add(when.date())

    # Resolve a skill name once across all clients. Conflicting receipts remain unknown.
    origins = {name: next(iter(r['origins'])) if len(r['origins']) == 1 else 'unknown'
               for name, r in records.items()}
    used = records.keys() & activity.keys()
    maintained = records.keys() & edits.keys()
    repeated = {n for n in used if len(activity[n]) >= 2}
    tracked_again = {n for n in maintained & used if max(activity[n]) > min(edits[n])}
    revised_again = {n for n in maintained if len(edits[n]) >= 2}
    documented = sum(records[n]['documented'] for n in used)
    organized = sum(records[n]['organized'] for n in used)
    n = len(used)
    days = {d for k in used for d in activity[k]}
    known = sum(origins[k] != 'unknown' or k in maintained for k in used)
    # Missing metadata or a tiny sample must not turn into a zero proficiency score.
    status = 'rated'
    if not records:
        status = 'no_library'
    elif len(days) < 2 or sum(len(activity[k]) for k in used) < 3:
        status = 'sparse'
    elif n * 2 < len(activity):
        status = 'low_coverage'
    elif not maintained and known * 2 < n:
        status = 'unknown_origin'
    elif not maintained and not any(automation.values()) and not added:
        status = 'no_history'

    parts = {
        'organization': round((15*documented + 10*organized)/max(n, 1), 1),
        'reuse': round(20*len(repeated)/max(n, 1), 1),
        'verification': round(15*len(checked & used)/max(n, 1), 1),
        'maintenance': 5 * (min(3, len(maintained)) + min(2, len(revised_again)) + min(3, len(tracked_again))),
    }
    by_source = {}
    for origin in ('external', 'generated', 'bundled', 'user', 'unknown'):
        members = {name for name, value in origins.items() if value == origin}
        by_source[origin] = {'total': len(members), 'used': len(members & used),
                             'reused': len(members & repeated), 'maintained': len(members & maintained)}
    result = {
        'status': status, 'score': round(sum(parts.values()), 1) if status == 'rated' else None,
        'as_of': datetime.now(tz).date().isoformat(),
        'total': len(records), 'by_source': by_source,
        'seen': len(activity), 'matched': n, 'documented': documented, 'organized': organized,
        'reused': len(repeated), 'verified': len(checked & used),
        'maintained': len(maintained), 'iterated': len(revised_again), 'reused_after_edit': len(tracked_again),
        'git_added': len(added), 'git_edited': len(git_edits),
        'requested': sum('requested' in evidence[k] for k in maintained),
        'automatic': len(automation['automatic']), 'assistant': len(automation['assistant']),
        'components': parts if status == 'rated' else {},
    }
    if not strict:
        result['examples'] = [
            {'skill': name, 'source': origins[name], 'signals': sorted(evidence[name]),
             'first_edit': min(edits[name]).isoformat(), 'edit_days': len(edits[name]),
             'reuse_days': sum(day > min(edits[name]) for day in activity.get(name, ()))}
            for name in sorted(maintained)
        ]
    return result
