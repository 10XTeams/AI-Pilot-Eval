#!/usr/bin/env python3
"""4-level Hygiene Pipeline & Contractual Delegation Classifier for ThinkIntensity v5.0.

Solves two core calibration failures surfaced during user testing:
1. False negatives on contractual delegation (Eddy's case): a user who invokes a skill,
   provides explicit rules/workflow constraints, or instructs "follow the process without
   stopping to ask" and verifies output afterward is exercising high-proficiency delegation,
   NOT blind surrender.
2. Infra & noise pollution (Resley's case): network interruptions, empty-response retries,
   connectivity probes ("ping", "say yes", "are u ok"), and cross-client duplicates must be
   labeled and excluded from thinking denominators rather than penalized as weak prompts.

Can be imported by score_dual_axis.py or run standalone on an extracted data directory.
"""
import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

# L1: Infra / network / abort recovery prompts
INFRA_RECOVERY_RE = re.compile(
    r'^(断网了|网络断了|刚才断了|卡住了|卡了|重试|重来|重新试一下|再试一次|再跑一遍|刚才没回|没收到|怎么又报错了|怎么报错了|'
    r'retry|try again|network error|timed? ?out|connection lost|continue from where|resume)\b',
    re.I,
)
ERROR_REPLY_RE = re.compile(
    r'(agent executor error|network error|rate limit|429 too many|502 bad gateway|503 service|econnreset|etimedout|'
    r'stream disconnected|request interrupted|failed to fetch|overloaded_error)',
    re.I,
)

# L2: Connectivity probes & trivial smoke pings
PROBE_EXACT = {
    'ping', 'pong', 'test', 'testing', 'hi', 'hello', 'hey', 'say yes', 'say hi', 'say hi to me',
    'reply with exactly: ok', 'are u ok', 'are u ok ?', 'hey , are u ok ?', 'are you ok', 'are you ok?',
    'are u alright ?', 'how are you doing today?', 'hello, what are you doing today?', '你好', '在吗', '测试',
}
SYNTHETIC_PREFIXES = (
    '[CONTEXT COMPACTION',
    '[IMPORTANT:',
    '[ASYNC DELEGATION BATCH COMPLETE',
    '[T3 Code: this message came through',
    'Context handoff (full_thread_summary):',
    'The plannotator plugin sent a message:',
    'Plannotator Inbox:',
    'Delegated task node:',
    'Background command completed',
    '[acp_delegate completed]',
    '<subagent_notification>',
    '<orca_context>',
    '[Orca:',
    '# AGENTS.md instructions for ',
    'Base directory for this skill:',
    '本轮通过后台 codex exec 运行',
)

# L4: Contractual delegation & verification signals
CONTRACT_PHRASES = re.compile(
    r'(不要中途(反复)?提问|别中途问|按(照)?(既定|已有|上面|这个)?流程|按规范|按\s*AGENTS\.md|按\s*SKILL|按技能|'
    r'使用.{0,24}(技能|skill)|用.{0,24}(skill|技能)|先跑测试|跑完测试|自检|验收标准|按计划执行|'
    r'do not ask|without asking|follow the (skill|workflow|plan|spec)|run tests before|verify before)',
    re.I,
)
POST_VERIFY_USER_RE = re.compile(
    r'(测试|验收|核对|对比|检查|确认一下|截图|diff|review|准确性|日志|为什么|不对|有问题|漏了|验证|重新看|'
    r'check|verify|test|compare|audit|review|screenshot|diff|mismatch|wrong)',
    re.I,
)
POST_VERIFY_ACTION_RE = re.compile(
    r'(test|pytest|vitest|jest|npm run (test|typecheck|lint|build|format)|cargo test|go test|git diff|git status|verify|check)',
    re.I,
)
USER_SKILL_TRIGGER_RE = re.compile(
    r'(?:^|\n)\s*/(?!Users|tmp|var|etc|opt|home|usr|bin|api|v1|static|dev|proc)[a-zA-Z][a-zA-Z0-9_-]{2,28}\b'
    r'|(?:^|\s)\$[a-zA-Z][a-zA-Z0-9_-]{2,28}\b',
)
RUBBER_STAMP_RE = re.compile(
    r'^(ok|okay|yes|go|continue|sure|好的|好|行|嗯|继续|做吧|改吧|推吧|提交吧|按你说的来)[\s!！。\.？\?]*$',
    re.I,
)
COMPLEX_SIGNAL_RE = re.compile(
    r'(架构|设计|方案|重构|迁移|退役|边界|核心|定位|逻辑|模型|抽象|体系|机制|流程|策略|原则|范式|编排|调度|协议|状态机|持久化|上下文|隔离|多租户|权限|安全|部署|发布|'
    r'architecture|design|refactor|migrate|schema|protocol|orchestrat|security|deploy|pipeline|trade-?off)',
    re.I,
)
CRITIQUE_SIGNAL_RE = re.compile(
    r'(瞎编|验证过|确认一下|核对|有意义吗|为什么.{0,12}(这么|这样|要|会|不)|太丑|AI味|乱七八糟|太傻|不对|问题不小|正确答案|不对劲|你觉得怎么样|说的对吗|有没有必要|靠谱吗|review|审视|质疑|合理吗|矛盾|'
    r'hallucinat|did you verify|prove|evidence|why did you|disagree|wrong|inconsistent)',
    re.I,
)


def parse_ts_sec(ts_str):
    if not ts_str:
        return None
    s = str(ts_str).strip()
    if len(s) == 16:
        s += ':00'
    if s.endswith('Z'):
        s = s[:-1] + '+00:00'
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    except ValueError:
        return None


def strip_ide_markers(text):
    t = re.sub(r'\[IDE [^\]]+\]', '', text or '').strip()
    t = re.sub(r'\n*\[Image attached at:.*?\]', '', t, flags=re.S).strip()
    return t


def _has_post_verification(turn, next_turn):
    """True when either this turn ran verification commands/checks OR the user's next turn verifies output."""
    acts = ' '.join(turn.get('actions') or [])
    if POST_VERIFY_ACTION_RE.search(acts):
        return True
    reply = (turn.get('claude_head') or '') + ' ' + (turn.get('claude') or '')
    if re.search(r'(passed|0 errors|exit code 0|验证通过|测试通过|SHA256|screenshot|验收)', reply, re.I):
        return True
    if next_turn and next_turn.get('session') == turn.get('session'):
        nt = strip_ide_markers(next_turn.get('user', ''))
        if POST_VERIFY_USER_RE.search(nt):
            return True
    return False


def classify_turns(turns):
    """Annotate a chronologically sorted list of unified turns with `hygiene` and `delegation_mode`.

    Returns (annotated_turns, summary_dict).
    """
    ordered = sorted(turns, key=lambda x: (x.get('ts') or '', x.get('tid') or ''))
    seen_hash_ts = defaultdict(list)
    prev_by_session = {}
    counts = Counter()
    delegation_counts = Counter()

    # Pass 1: L1 infra_retry, L2 probe_noise / synthetic / cross-client duplicate
    for t in ordered:
        raw_user = (t.get('user') or '').strip()
        typed = strip_ide_markers(raw_user)
        low = typed.lower().strip()
        ts_sec = parse_ts_sec(t.get('ts'))
        sess_key = (t.get('agent') or '', t.get('session') or '')
        prev = prev_by_session.get(sess_key)

        reply = ((t.get('claude_head') or '') + ' ' + (t.get('claude') or '')).strip()
        has_err_reply = bool(t.get('error')) or bool(ERROR_REPLY_RE.search(reply))
        prev_failed = False
        if prev is not None:
            p_ts = parse_ts_sec(prev.get('ts'))
            p_reply = ((prev.get('claude_head') or '') + ' ' + (prev.get('claude') or '')).strip()
            near = (ts_sec is not None and p_ts is not None and 0 <= (ts_sec - p_ts) <= 300)
            if near and (prev.get('interrupted') or prev.get('error') or not p_reply or ERROR_REPLY_RE.search(p_reply)):
                prev_failed = True

        hygiene = 'valid'
        if not typed or any(typed.startswith(p) for p in SYNTHETIC_PREFIXES):
            hygiene = 'synthetic'
        elif low in PROBE_EXACT or (len(typed) <= 8 and re.fullmatch(r'[\?\!？！\.。\s]+', typed)):
            hygiene = 'probe_noise'
        elif t.get('interrupted') and not reply:
            hygiene = 'infra_retry'
        elif has_err_reply and (len(typed) <= 24 or INFRA_RECOVERY_RE.match(typed)):
            hygiene = 'infra_retry'
        elif prev_failed and (INFRA_RECOVERY_RE.match(typed) or t.get('revises_prev') == '重复' or (prev and strip_ide_markers(prev.get('user', ''))[:120] == typed[:120])):
            hygiene = 'infra_retry'
        elif INFRA_RECOVERY_RE.match(typed) and len(typed) <= 28:
            hygiene = 'infra_retry'
        else:
            norm = re.sub(r'\s+', ' ', typed).strip()
            h = hashlib.md5(norm[:240].encode('utf-8', errors='ignore')).hexdigest()
            if ts_sec is not None and len(norm) >= 16 and any(abs(ts_sec - p) <= 1800 for p in seen_hash_ts[h]):
                hygiene = 'duplicate'
            elif ts_sec is not None:
                seen_hash_ts[h].append(ts_sec)

        t['hygiene'] = hygiene
        counts[hygiene] += 1
        prev_by_session[sess_key] = t

    # Pass 2: L4 delegation_mode (contractual_delegation vs interactive_collab vs blind_handover vs routine)
    valid_only = [t for t in ordered if t['hygiene'] == 'valid']
    by_sess = defaultdict(list)
    for t in valid_only:
        by_sess[(t.get('agent') or '', t.get('session') or '')].append(t)

    for sess_turns in by_sess.values():
        for idx, t in enumerate(sess_turns):
            nxt = sess_turns[idx + 1] if idx + 1 < len(sess_turns) else None
            typed = strip_ide_markers(t.get('user', ''))
            skills = t.get('skills') or []
            actions = t.get('actions') or []
            explicit_skill_cmd = bool(USER_SKILL_TRIGGER_RE.search(typed))
            has_contract = bool(CONTRACT_PHRASES.search(typed))
            # Distinguish intentional user skill invocation from agent background auto-loading (e.g. Hermes loading 10+ skills)
            focused_skill_use = (1 <= len(skills) <= 4) and (explicit_skill_cmd or has_contract or len(typed) >= 40)
            has_subagent = any(a.startswith('subagent:') for a in actions)
            has_critique = bool(CRITIQUE_SIGNAL_RE.search(typed))
            has_complex = bool(COMPLEX_SIGNAL_RE.search(typed)) or len(typed) >= 85
            has_answers = bool(t.get('answers')) and not all('Autopilot' in str(a) for a in t.get('answers') or [])
            post_verified = _has_post_verification(t, nxt)
            flags = t.get('claude_flags') or []

            if (explicit_skill_cmd or has_contract or focused_skill_use) and (post_verified or len(typed) >= 24 or has_subagent):
                mode = 'contractual_delegation'
            elif has_critique or has_answers or (has_complex and not RUBBER_STAMP_RE.match(typed)):
                mode = 'interactive_collab'
            elif (
                (bool(re.match(r'^(帮我做一下|你看着办|随便改|全权交给你|你来决定吧?|帮我搞定|都交给你了|just do it|whatever you think|up to you)[\s!！。\.?？]*$', typed, re.I)))
                or (t.get('autopilot') and flags and RUBBER_STAMP_RE.match(typed))
            ) and not explicit_skill_cmd and not has_contract and not post_verified:
                mode = 'blind_handover'
            else:
                mode = 'routine'

            t['delegation_mode'] = mode
            delegation_counts[mode] += 1

    summary = {
        'raw_turns': len(ordered),
        'valid_turns': counts['valid'],
        'dropped_infra_retry': counts['infra_retry'],
        'dropped_probe_noise': counts['probe_noise'] + counts['synthetic'],
        'dropped_cross_client_dup': counts['duplicate'],
        'contractual_delegation_turns': delegation_counts['contractual_delegation'],
        'interactive_collab_turns': delegation_counts['interactive_collab'],
        'blind_handover_turns': delegation_counts['blind_handover'],
        'routine_turns': delegation_counts['routine'],
    }
    return ordered, summary


def main():
    ap = argparse.ArgumentParser(description='Run 4-level hygiene audit on an extracted ThinkIntensity data folder.')
    ap.add_argument('--data', required=True, help='Directory containing manifest.json and project JSON files')
    ap.add_argument('--write', action='store_true', help='Write hygiene annotations back into project JSON files')
    a = ap.parse_args()

    root = Path(a.data)
    manifest = json.loads((root / 'manifest.json').read_text())
    all_turns = []
    file_map = {}
    for pname, pinfo in manifest.get('projects', {}).items():
        fp = root / pinfo['file']
        if not fp.is_file():
            continue
        blob = json.loads(fp.read_text())
        agent = pname.split(':', 1)[0] if ':' in pname else (manifest.get('agent') or 'unknown')
        for t in blob.get('turns', []):
            t.setdefault('agent', agent)
            t.setdefault('_project', pname)
            all_turns.append(t)
        file_map[pname] = (fp, blob)

    _, summary = classify_turns(all_turns)
    if a.write:
        for pname, (fp, blob) in file_map.items():
            for t in blob.get('turns', []):
                t.pop('_project', None)
            fp.write_text(json.dumps(blob, ensure_ascii=False, separators=(',', ':')))
        manifest['hygiene'] = summary
        (root / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2))

    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
