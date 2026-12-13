#!/usr/bin/env python3
"""ThinkIntensity v6.0 Orthogonal 8-Dimension Rubric & Understanding Ownership Checkup.

Core principle: "AI can think and execute for us, but cannot understand for us."
- Y Axis (人的理解与把关, 55%):
    Y1 问题与边界定义 (25%)  — clear goals, scope, constraints & acceptance criteria (concise prompts welcome)
    Y2 机制追问与内化 (25%)  — probing rationale, assumptions, trade-offs & edge cases (never penalizes IDE push/ok)
    Y3 前提纠偏与批判 (25%)  — catching concept/scope/premise errors vs passive error-pasting
    Y4 实证核验与担责 (25%)  — verifying outcomes with tests/diffs/logs & contractual closure
- X Axis (AI 杠杆与沉淀, 45%):
    X1 契约式可控授权 (25%)  — driving AI with explicit rules, skills & workflows instead of micro-babysitting
    X2 并行与长程托管 (25%)  — autonomous long runs (>=60s), subagents & multi-session orchestration
    X3 个人技能沉淀   (25%)  — local skill library organization, cross-day reuse & personal maintenance (hard asset)
    X4 定时与工作流接管 (25%) — local scheduled jobs, rules & agent workflows excluding CI/CD (hard asset)

Every negative/risk signal is strictly verified inside transcript turns (zero guessing about off-chat IDE diffs).
"""
import math
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone


def _curve(val, scale, cap):
    if val <= 0:
        return 0.0
    return cap * (1.0 - math.exp(-val / scale))


# --- Adjacent-turn & understanding ownership patterns ---
WRITE_ACT_RE = re.compile(
    r'(edit|write|patch|replace|create|delete|apply|bash|shell|exec|run_command|commit|deploy|multi_replace)',
    re.I,
)
AI_CHOICE_RE = re.compile(
    r'(方案\s*[A-C1-3]|选项\s*[A-C1-3]|选哪|哪种方式|哪一种|是否需要|要不要|你倾向|你希望怎么|请确认|确认一下|'
    r'option\s*[A-C1-3]|which approach|should we|do you want me to|would you prefer|trade-?off)',
    re.I,
)
CHOICE_PUNT_RE = re.compile(
    r'^(你看着办|随便|都行|都可以|你决定吧?|全权交给你|你自己定|帮我定吧|无所谓|'
    r'whatever you think|up to you|your call|just pick one|you decide)[\s!！。\.？\?~～]*$',
    re.I,
)
BOUNDARY_RE = re.compile(
    r'(不要|不能|不需要|不允许|必须|只能|只需|限制|保留|禁止|避免|仅限|不得|前提|兼容|边界|范围|条件|'
    r'验收|标准|先.{1,30}(?:再|然后)|只读|不要动|按.{0,12}(?:流程|规范|原则)|'
    r'\b(?:only|must|without|keep|avoid|scope|constraint|read-only|verify before)\b)',
    re.I,
)
STEPS_DECOMP_RE = re.compile(
    r'(第一步|第二步|第三步|分阶段|分步|分批|拆成|拆解|逐个|逐步|依次|按顺序|'
    r'先.{1,40}(?:再|然后|之后|通过后)|(?:1\.|1、).{2,60}(?:2\.|2、)|'
    r'\b(?:step\s*1|first\b.{1,50}\bthen|phase\s*1|break\s+(?:it|this)\s+down)\b)',
    re.I,
)
CONTEXT_EXAMPLE_RE = re.compile(
    r'(例如|比如|示例|举例|参考|参照|对照|对比|背景是|现状是|目前是|当前是|输入|输出|预期是|期望是|就像|类似|'
    r'文件|目录|接口|字段|日志|截图|附件|分支|仓库|'
    r'\b(?:for example|e\.g\.|like this|reference|context|expected|input|output|few-shot)\b)',
    re.I,
)
WISHFUL_RE = re.compile(
    r'^(?:请)?(?:帮我|给我|直接)?(?:做|写|生成|优化|重构|实现|设计|开发|改)一?[个下份套].{2,22}$',
    re.I,
)
RISK_GUARD_RE = re.compile(
    r'(脱敏|隐私|不要上传|不出本机|本地(?:直开|保存|运行)|只读|不要动(?:生产|线上|业务代码)|不动(?:线上|生产)|'
    r'先备份|备份|回滚|权限|隔离|白名单|不入库|不要提交(?:密码|密钥|token|\.env)|保密|敏感|'
    r'\b(?:redact|sanitize|privacy|read-only|backup|rollback|sandbox|whitelist|do not commit|no upload)\b)',
    re.I,
)
# Exclude generic `high-entropy` (commit hashes/URLs/IDs); only count real credential redactions.
REDACTED_TOKEN_RE = re.compile(r'\[REDACTED:(?!high-entropy\])([a-zA-Z0-9_-]+)\]')

ANCHOR_BANDS = (
    (85.0, 4, '4 级 · 系统编排'),
    (70.0, 3, '3 级 · 规范协作'),
    (55.0, 2, '2 级 · 主动把关'),
    (35.0, 1, '1 级 · 单轮问答'),
    (0.0, 0, '0 级 · 无意识使用'),
)

NEXT_STEP_HINTS = {
    'Y1': {
        0: '派活前先写清目标、范围和 1 条“不要动什么”的红线。',
        1: '把大需求拆成“先查原因 → 再改 → 再验证”两三步，并附上示例或文件路径。',
        2: '在复杂任务开头固定给齐背景、示例和禁止项，减少一句式“许愿提问”。',
        3: '持续用结构化子任务 + 少样本参考驱动复杂需求，迈向 4 级系统编排。',
        4: '已达到 4 级：能稳定把模糊问题拆成带边界和示例的结构化子任务。',
    },
    'Y2': {
        0: 'AI 给出复杂方案后，养成多问一句“为什么选这个、边界在哪”的习惯。',
        1: '不要把方案选择题直接甩给 AI 拍板，先问清各方案代价再自己做决定。',
        2: '面对长耗时改动或核心设计，主动让 AI 讲清底层逻辑或画架构图。',
        3: '在关键架构决策上持续追问隐含假设与反例，把理解权牢牢留在手里。',
        4: '已达到 4 级：持续拆箱追问原理，从不把“理解”外包给 AI。',
    },
    'Y3': {
        0: '报错时先说明你在做什么、预期是什么，不要只丢一句“报错了修一下”。',
        1: '发现 AI 输出不对时，先指出它哪条前提或范围想偏了，再让它改。',
        2: '减少纯贴报错片段，优先给排查方向或反例，逼出真正根因。',
        3: '把高频纠偏过的概念边界沉淀成项目规则，避免重复踩同一个坑。',
        4: '已达到 4 级：能敏锐纠出概念与前提错，高质量迭代闭环稳定。',
    },
    'Y4': {
        0: 'AI 改完代码或配置后，至少要求跑一遍测试或给出改动核对证据。',
        1: '遇到连续返工时，要求贴出实际生效的配置 diff、日志或截图，不要盲目重试。',
        2: '关键操作前补上只读排查、备份/回滚和数据脱敏红线，切勿粘贴明文密钥。',
        3: '把验收标准和安全/脱敏红线前置到派活指令里，实现稳定可问责闭环。',
        4: '已达到 4 级：具备扎实的实证核验、数据脱敏与结果问责习惯。',
    },
    'X1': {
        0: '把最常重复的一件事写清步骤和验收标准，尝试让 AI 按流程一次跑完。',
        1: '开始使用现成技能（Skill）或项目规范文件，减少一步一盯的微操。',
        2: '把核心工作流配齐“技能 + 边界 + 验收”，提升按规交办比例。',
        3: '扩大跨场景的规范化交办覆盖面，让 AI 在明确护栏内独立交付。',
        4: '已达到 4 级：熟练用技能与清晰规则放心交办，既不微操也不盲放。',
    },
    'X2': {
        0: '尝试把一个完整小需求打包派发，而不是一句一句挤牙膏式问答。',
        1: '把耗时较长的调研或重构交给 AI 独立跑完一轮再集中验收。',
        2: '善用子代理或多会话并行处理互不干扰的任务，同时控制单日切换频率。',
        3: '进一步提升长程任务独立完成度，减少中途碎步打断。',
        4: '已达到 4 级：能熟练驾驭长程任务托管与多线并行协作。',
    },
    'X3': {
        0: '先挑选 1–2 个高频场景，整理成带触发说明的个人 SKILL.md。',
        1: '不要只停留在网上下载技能，按自己真实踩坑经历动手改一版。',
        2: '对常用个人技能持续跨日迭代，并在复用时配上测试核验。',
        3: '定期清理失效技能、保持目录清晰，让个人技能库成为稳定复利资产。',
        4: '已达到 4 级：形成了整理、修订、跨日复用的个人技能沉淀闭环。',
    },
    'X4': {
        0: '挑一个每周都要重复做的巡检或汇报动作，先做成一个定时任务或自动流程。',
        1: '给已有自动流程补上失败告警与校验步骤，减少人工手动补跑。',
        2: '把更多重复判断交给定时任务或 Agent 工作流后台静默跑完。',
        3: '持续压低人工介入次数、提高免打扰完成率，释放核心注意力。',
        4: '已达到 4 级：多条定时任务与自动流程稳定静默运行，注意力释放显著。',
    },
}


def anchor_for(code, score):
    for threshold, lvl, label in ANCHOR_BANDS:
        if score >= threshold:
            hint = NEXT_STEP_HINTS.get(code, {}).get(lvl, '')
            return lvl, label, hint
    return 0, '0 级 · 无意识使用', ''
UNBOX_RE = re.compile(
    r'(怎么算|怎么得出|原理|机制|依据|为什么[^。！？\n]{0,22}(?:选|用|这样|这么|会|要|不|没|慢|多|少|切|报错|失败|异常)|'
    r'画一下|画个图|架构是什么|讲清楚|解释一下|边界在哪|有什么区别|区别是什么|意义是什么|'
    r'如果[^。！？\n]{0,20}(?:失败|出错|断开|没有|变化)|万一|反例|风险|核心概念|逻辑是什么|'
    r'\b(?:why did|how does|what if|trade-?off|edge case|counterexample|rationale|mechanism)\b)',
    re.I,
)
PREMISE_FIX_RE = re.compile(
    r'(不是.{1,26}而是|我说的.{0,12}是|我指的是|我的意思是|不是这种|不应该|不该把|搞错了|弄错了|理解错了|'
    r'概念不对|前提|范围不对|方向不对|逻辑不对|有意义吗|合理吗|你确定|矛盾|瞎编|验证过吗|不对，|'
    r'\b(?:not .* but|i meant|you misunderstood|wrong premise|disagree|hallucinat|are you sure)\b)',
    re.I,
)
ERROR_PASTE_RE = re.compile(
    r'(报错了?|用不了|又报错|看下这个错|帮我修|修一下|修复一下|解决一下|怎么报错|'
    r'traceback|error:|exception|command exited|failed with|toast-message-text)',
    re.I,
)
VERIFY_RE = re.compile(
    r'(验证|核对|实测|确认|验收|检查|测试(?!环境|服务器|分支|账号|域名|地址)|截图|diff|对比|跑一遍|复查|回执|重算|'
    r'\b(?:verify|validate|check|tests?|review|compare|git diff|screenshot)\b)',
    re.I,
)
REWORK_FRUSTRATION_RE = re.compile(
    r'(还是没变|还是没有|还是不行|还是不对|又错了|怎么又|没生效|不靠谱|乱七八糟|太丑|没用|'
    r'\b(?:still broken|still not|wrong again|not working)\b)',
    re.I,
)
ROOT_EVIDENCE_RE = re.compile(
    r'(diff|日志|log|哈希|hash|截图|对比|实测|代码位置|堆栈|配置|原因|根因|验证)',
    re.I,
)
AUTOMATION_CONV_RE = re.compile(
    r'(定时任务|工作流|workflow|cron|schedule|自动(?:化|运行|执行|同步|巡检|生成|发送|监控)|变成个?技能|沉淀成?技能)',
    re.I,
)
MACHINE_NOISE_RE = re.compile(
    r'^(?:Subject:|───|Replying to:|<t3_context|\[Historical |Context handoff|Gateway message origin|任务来源[:：])',
    re.I,
)
SECRET_RE = re.compile(
    r'(密码|密钥|口令|授权码|token\b|cookie|secret|password|api.?key|bearer|123456|admin\b|[a-z0-9_-]{28,})',
    re.I,
)


def _strip_text(turn):
    raw = (turn.get('user') or '').strip()
    if not raw or len(raw) > 1400 or MACHINE_NOISE_RE.search(raw):
        return ''
    t = re.sub(r'\[IDE [^\]]+\]', '', raw)
    t = re.sub(r'\n*\[Image attached at:.*?\]', '', t, flags=re.S)
    t = re.sub(r'```[a-zA-Z0-9_-]*\s*', '', t)
    return re.sub(r'\s+', ' ', t).strip()


def _is_complex_ai(turn):
    if not turn:
        return False
    acts = turn.get('actions') or []
    write_acts = sum(1 for a in acts if WRITE_ACT_RE.search(str(a)))
    dur = turn.get('duration_sec') or 0
    reply = (turn.get('claude') or '') + ' ' + (turn.get('claude_head') or '')
    return write_acts >= 2 or (isinstance(dur, (int, float)) and dur >= 60) or len(reply) >= 800


def _ai_posed_choice(turn):
    if not turn:
        return False
    reply = (turn.get('claude_head') or '') + ' ' + (turn.get('claude') or '')
    return bool(AI_CHOICE_RE.search(reply))


def _scene_key(turn):
    return (turn.get('agent') or '', turn.get('_project') or '', turn.get('session') or '', turn.get('_date') or '')


def _safe_quote(text, limit=180):
    s = re.sub(r'\s+', ' ', text or '').strip()
    return s[:limit].rstrip() + ('…' if len(s) > limit else '')


def _pick_example(turns_list, strict=False):
    if strict:
        return None
    for t in turns_list:
        txt = _strip_text(t)
        if 16 <= len(txt) <= 150 and not SECRET_RE.search(txt) and '/Users/' not in txt and 'http://' not in txt and 'https://' not in txt:
            return {'date': t.get('_date') or (t.get('ts') or '')[:10], 'agent': t.get('agent') or '', 'text': txt}
    return None


def score_v6(
    valid_turns,
    profile,
    skill_library=None,
    workflows=None,
    tz_offset_hours=8,
    strict_privacy=False,
    include_hard_assets=True,
):
    """Compute v6.0 8-dimension orthogonal scores + Understanding Ownership Checkup."""
    n = len(valid_turns)
    if n == 0:
        return {
            'think_intensity': 0.0,
            'ai_proficiency': 0.0,
            'composite': 0.0,
            'sub_dimensions': [],
            'pending': [],
            'understanding': {
                'verdict': 'insufficient',
                'verdict_label': '样本不足',
                'summary': '周期内有效对话不足，暂无法生成理解归属体检。',
                'unbox_turns': 0,
                'unbox_scenes': 0,
                'premise_fix_turns': 0,
                'error_paste_turns': 0,
                'choice_punt_turns': 0,
                'rework_streaks': 0,
                'complex_ai_turns': 0,
            },
            'models': {'total_modeled': 0, 'tiers': {}, 'top': []},
            'skills': {'total_triggered': 0, 'unique_count': 0, 'top': []},
            'evidence_v6': [],
        }

    tz = timezone(timedelta(hours=tz_offset_hours))
    by_sess = defaultdict(list)
    for t in valid_turns:
        by_sess[(t.get('agent') or '', t.get('session') or '')].append(t)

    all_scenes = {_scene_key(t) for t in valid_turns if t.get('_date')}
    total_scenes = max(1, len(all_scenes))

    # Track per-signal turns & scenes
    boundary_turns, boundary_scenes = [], set()
    decomp_turns, context_turns, wishful_turns = [], [], []
    unbox_turns, unbox_scenes, unbox_after_complex = [], set(), []
    premise_turns, premise_scenes = [], set()
    error_paste_turns = []
    verify_turns, verify_scenes = [], set()
    risk_guard_turns, user_secret_pastes = [], 0
    choice_punt_turns = []
    rework_streaks = []
    auto_conv_scenes = set()

    complex_ai_count = 0
    contract_turns = []
    blind_turns = []

    for skey, sturns in by_sess.items():
        rework_buf = []
        for i, t in enumerate(sturns):
            raw_u = t.get('user') or ''
            # Count plaintext secrets pasted by the user (already masked by redact.py as [REDACTED:kind])
            red_hits = REDACTED_TOKEN_RE.findall(raw_u)
            if red_hits:
                user_secret_pastes += len(red_hits)
            txt = _strip_text(t)
            sc = _scene_key(t)
            prev = sturns[i - 1] if i > 0 else None
            nxt = sturns[i + 1] if i + 1 < len(sturns) else None
            prev_complex = _is_complex_ai(prev)
            if prev_complex:
                complex_ai_count += 1

            if t.get('delegation_mode') == 'contractual_delegation':
                contract_turns.append(t)
            if t.get('delegation_mode') == 'blind_handover':
                blind_turns.append(t)

            if not txt:
                continue

            # Y1: Problem framing — boundaries + structured decomposition + context/few-shot vs wishful prompts
            has_bound = bool(BOUNDARY_RE.search(txt) or t.get('delegation_mode') == 'contractual_delegation')
            has_decomp = bool(STEPS_DECOMP_RE.search(txt))
            has_ctx = bool(CONTEXT_EXAMPLE_RE.search(txt) and len(txt) >= 24)
            if has_bound or has_decomp:
                boundary_turns.append(t)
                boundary_scenes.add(sc)
            if has_decomp:
                decomp_turns.append(t)
            if has_ctx:
                context_turns.append(t)
            if WISHFUL_RE.match(txt) and not has_bound and not has_decomp and not has_ctx:
                wishful_turns.append(t)

            # Risk / privacy / safety guardrails (Accountability & Data Redaction awareness)
            if RISK_GUARD_RE.search(txt):
                risk_guard_turns.append(t)

            # Y2: Mechanism inquiry & unboxing (pure positive; never penalizes IDE commit/ok)
            if UNBOX_RE.search(txt) and len(txt) >= 12:
                unbox_turns.append(t)
                unbox_scenes.add(sc)
                if prev_complex:
                    unbox_after_complex.append((prev, t))

            # Confirmed choice-punt: AI explicitly offered options/trade-off & user punted judgment back
            if _ai_posed_choice(prev) and CHOICE_PUNT_RE.match(txt):
                choice_punt_turns.append((prev, t))

            # Y3: Premise correction vs passive error-pasting
            is_premise = bool(PREMISE_FIX_RE.search(txt) and len(txt) >= 14)
            has_hypothesis = bool(re.search(r'(为什么|因为|可能是|是不是|已经|怀疑|估计|预期|应该)', txt))
            is_err_paste = bool(
                ERROR_PASTE_RE.search(txt)
                and not is_premise
                and not has_hypothesis
                and not UNBOX_RE.search(txt)
                and not BOUNDARY_RE.search(txt)
                and len(txt) <= 140
            )
            if is_premise:
                premise_turns.append((prev, t))
                premise_scenes.add(sc)
            elif is_err_paste:
                error_paste_turns.append((prev, t))

            # Y4: Verification & accountability
            acts_str = ' '.join(str(a) for a in (t.get('actions') or []))
            nxt_txt = _strip_text(nxt) if nxt else ''
            has_verify = bool(
                VERIFY_RE.search(txt)
                or VERIFY_RE.search(acts_str)
                or (t.get('delegation_mode') == 'contractual_delegation')
                or (nxt_txt and VERIFY_RE.search(nxt_txt))
            )
            if has_verify:
                verify_turns.append(t)
                verify_scenes.add(sc)

            # Chronic rework streak without root-cause evidence (>=3 frustration turns within 8 turns in same session)
            if REWORK_FRUSTRATION_RE.search(txt) and not ROOT_EVIDENCE_RE.search(txt):
                if rework_buf and (i - rework_buf[-1][0]) > 8:
                    if len(rework_buf) >= 3:
                        rework_streaks.append([x[1] for x in rework_buf])
                    rework_buf = []
                rework_buf.append((i, t))

            if AUTOMATION_CONV_RE.search(txt):
                auto_conv_scenes.add(sc)

        if len(rework_buf) >= 3:
            rework_streaks.append([x[1] for x in rework_buf])

    # --- Compute Y1..Y4 ---
    lvls = Counter(t.get('level', 'L2') for t in valid_turns)
    l34_rate = (lvls['L3'] + lvls['L4']) / n
    non_search_rate = (lvls['L2'] + lvls['L3'] + lvls['L4']) / n

    boundary_rate = len(boundary_turns) / n
    decomp_ctx_rate = (len(decomp_turns) + len(context_turns)) / n
    wishful_pen = min(8.0, (len(wishful_turns) / n) * 90.0) if len(wishful_turns) >= 3 else 0.0
    y1 = max(18.0, min(98.0, round(
        24.0
        + _curve(boundary_rate, 0.24, 30.0)
        + _curve(decomp_ctx_rate, 0.22, 16.0)
        + _curve(l34_rate, 0.24, 22.0)
        + _curve(non_search_rate, 0.55, 8.0)
        - wishful_pen,
        1,
    )))

    unbox_rate = len(unbox_turns) / n
    unbox_scene_rate = len(unbox_scenes) / total_scenes
    punt_rate = len(choice_punt_turns) / max(1, complex_ai_count or n)
    y2 = max(18.0, min(98.0, round(
        28.0
        + _curve(unbox_rate, 0.055, 36.0)
        + _curve(unbox_scene_rate, 0.20, 30.0)
        - min(24.0, punt_rate * 220.0),
        1,
    )))

    premise_rate = len(premise_turns) / n
    premise_scene_rate = len(premise_scenes) / total_scenes
    err_denom = len(premise_turns) + len(error_paste_turns)
    err_paste_share = (len(error_paste_turns) / err_denom) if err_denom >= 3 else 0.0
    y3 = max(18.0, min(98.0, round(
        26.0
        + _curve(premise_rate, 0.018, 38.0)
        + _curve(premise_scene_rate, 0.08, 30.0)
        - min(18.0, max(0.0, err_paste_share - 0.25) * 28.0),
        1,
    )))

    verify_rate = len(verify_turns) / n
    contract_rate = len(contract_turns) / n
    risk_bonus = _curve(len(risk_guard_turns) / n, 0.02, 10.0)
    secret_pen = min(6.0, max(0, user_secret_pastes - 2) * 0.5)
    blind_rate = (len(blind_turns) + len(choice_punt_turns)) / n
    streak_pen = min(8.0, len(rework_streaks) * 2.0)
    y4 = max(18.0, min(98.0, round(
        28.0
        + _curve(verify_rate, 0.22, 42.0)
        + _curve(contract_rate, 0.12, 20.0)
        + risk_bonus
        - min(20.0, blind_rate * 220.0 + streak_pen + secret_pen),
        1,
    )))

    # --- Compute X1..X4 ---
    intentional_skill_turns = sum(
        1 for t in valid_turns
        if t.get('delegation_mode') == 'contractual_delegation'
        or (1 <= len(t.get('skills') or []) <= 4)
    )
    unique_skills = Counter(
        sk for t in valid_turns
        if 1 <= len(t.get('skills') or []) <= 4
        for sk in (t.get('skills') or [])
    )
    x1 = min(96.0, round(
        24.0
        + _curve(contract_rate, 0.11, 44.0)
        + _curve(len(unique_skills), 10.0, 28.0),
        1,
    ))

    # X2: Parallel & long-range delegation
    durs = [t['duration_sec'] for t in valid_turns if isinstance(t.get('duration_sec'), (int, float)) and t['duration_sec'] > 0]
    long_runs = sum(1 for x in durs if x >= 60)
    long_run_rate = long_runs / max(1, len(durs) or n)
    subagent_turns = sum(1 for t in valid_turns if any(str(a).startswith('subagent:') for a in (t.get('actions') or [])))
    hour_sessions = defaultdict(set)
    day_projects = defaultdict(set)
    day_switches = defaultdict(int)
    prev_proj_day = {}
    for t in valid_turns:
        ts_str = t.get('ts') or ''
        try:
            s = ts_str[:-1] + '+00:00' if ts_str.endswith('Z') else (ts_str + ':00' if len(ts_str) == 16 else ts_str)
            dt = datetime.fromisoformat(s)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            dt = dt.astimezone(tz)
        except ValueError:
            continue
        dkey = dt.strftime('%Y-%m-%d')
        hkey = dt.strftime('%Y-%m-%d %H')
        hour_sessions[hkey].add((t.get('agent'), t.get('session')))
        proj = t.get('_project', '')
        day_projects[dkey].add(proj)
        if dkey in prev_proj_day and prev_proj_day[dkey] != proj:
            day_switches[dkey] += 1
        prev_proj_day[dkey] = proj

    parallel_hours = sum(1 for s in hour_sessions.values() if len(s) >= 2)
    active_days = max(1, len(day_projects))
    avg_sw = sum(day_switches.values()) / active_days
    switch_tax = max(0.0, (avg_sw - 18.0) * 0.6)
    x2 = max(20.0, min(96.0, round(
        24.0
        + _curve(long_run_rate, 0.30, 32.0)
        + _curve(subagent_turns / n, 0.035, 22.0)
        + _curve(parallel_hours / max(1, len(hour_sessions)), 0.16, 18.0)
        - min(14.0, switch_tax),
        1,
    )))

    # Assemble sub-dimensions & pending
    w_cfg = profile.get('v6_weights') or {
        'Y1': 25, 'Y2': 25, 'Y3': 25, 'Y4': 25,
        'X1': 25, 'X2': 25, 'X3': 25, 'X4': 25,
    }
    pending = []
    sub_dims = [
        {
            'code': 'Y1', 'axis': 'Y', 'name': '先定规矩再派活', 'score': y1, 'weight': 0.0,
            'plain_desc': '派活前把目标、范围、分步拆解和参考背景先说清，避免一句式“许愿提问”。',
            'formula_summary': (
                f'边界/拆解 {len(boundary_turns)} 轮（{boundary_rate*100:.1f}%）· '
                f'分步拆解 {len(decomp_turns)} 轮 · 给背景/示例 {len(context_turns)} 轮 · '
                f'复杂议题 {l34_rate*100:.1f}%'
                + (f' · 许愿式提问 {len(wishful_turns)} 轮' if wishful_turns else '')
            ),
            'raw_metrics': {
                'boundary_turns': len(boundary_turns), 'boundary_scenes': len(boundary_scenes),
                'decomp_turns': len(decomp_turns), 'context_turns': len(context_turns),
                'wishful_turns': len(wishful_turns), 'l34_rate': round(l34_rate, 3),
            },
            **({'example': ex} if (ex := _pick_example(boundary_turns, strict_privacy)) else {}),
        },
        {
            'code': 'Y2', 'axis': 'Y', 'name': '追问背后的道理', 'score': y2, 'weight': 0.0,
            'plain_desc': 'AI 给出复杂方案后，会多问一句为什么这么做、依据是什么，不稀里糊涂照单全收。',
            'formula_summary': f'追问原理或依据 {len(unbox_turns)} 轮（覆盖 {len(unbox_scenes)} 个场景）· 把选择题甩回给 AI {len(choice_punt_turns)} 次',
            'raw_metrics': {'unbox_turns': len(unbox_turns), 'unbox_scenes': len(unbox_scenes), 'choice_punt_turns': len(choice_punt_turns)},
            **({'example': ex} if (ex := _pick_example([t for _, t in unbox_after_complex] or unbox_turns, strict_privacy)) else {}),
        },
        {
            'code': 'Y3', 'axis': 'Y', 'name': '抓出 AI 想偏的地方', 'score': y3, 'weight': 0.0,
            'plain_desc': '能看出 AI 在概念、范围或前提上想偏了，而不是只把报错原样贴回去喊“修一下”。',
            'formula_summary': f'纠出前提或概念偏差 {len(premise_turns)} 轮（{len(premise_scenes)} 场景）· 只丢报错让 AI 修 {len(error_paste_turns)} 轮',
            'raw_metrics': {'premise_turns': len(premise_turns), 'premise_scenes': len(premise_scenes), 'error_paste_turns': len(error_paste_turns)},
            **({'example': ex} if (ex := _pick_example([t for _, t in premise_turns], strict_privacy)) else {}),
        },
        {
            'code': 'Y4', 'axis': 'Y', 'name': '干完活自己验收', 'score': y4, 'weight': 0.0,
            'plain_desc': 'AI 改完后自己用测试/diff/日志把关，并守住备份、只读与数据脱敏红线（委派工作不委派责任）。',
            'formula_summary': (
                f'验收核对 {len(verify_turns)} 轮（{verify_rate*100:.1f}%）· 按规交办 {len(contract_turns)} 轮 · '
                f'安全/脱敏边界 {len(risk_guard_turns)} 轮 · 反复返工段 {len(rework_streaks)} 处'
                + (f' · 对话含 {user_secret_pastes} 处已脱敏明文凭据' if user_secret_pastes else '')
            ),
            'raw_metrics': {
                'verify_turns': len(verify_turns), 'contract_turns': len(contract_turns),
                'risk_guard_turns': len(risk_guard_turns), 'user_secret_pastes': user_secret_pastes,
                'rework_streaks': len(rework_streaks),
            },
            **({'example': ex} if (ex := _pick_example(verify_turns, strict_privacy)) else {}),
        },
        {
            'code': 'X1', 'axis': 'X', 'name': '定好规则放心交办', 'score': x1, 'weight': 0.0,
            'plain_desc': '用现成技能或明确步骤让 AI 自己跑完一件事，不用一步一盯，也不是盲目撒手。',
            'formula_summary': f'按技能或既定步骤交办 {len(contract_turns)} 轮（{contract_rate*100:.1f}%）· 主动用到 {len(unique_skills)} 种技能',
            'raw_metrics': {'contract_turns': len(contract_turns), 'unique_skills': len(unique_skills), 'intentional_skill_turns': intentional_skill_turns},
            **({'example': ex} if (ex := _pick_example(contract_turns, strict_privacy)) else {}),
        },
        {
            'code': 'X2', 'axis': 'X', 'name': '交大活、多线并行', 'score': x2, 'weight': 0.0,
            'plain_desc': '敢把耗时更长的完整任务交给 AI 独立推进，或同时开多个会话/子代理一起干活。',
            'formula_summary': f'单轮长任务（≥60s）{long_runs} 轮 · 派发子代理 {subagent_turns} 轮 · 多会话并行 {parallel_hours} 小时',
            'raw_metrics': {'long_runs': long_runs, 'subagent_turns': subagent_turns, 'parallel_hours': parallel_hours, 'avg_daily_switches': round(avg_sw, 1)},
        },
    ]

    # X3: Skill library sedimentation (hard asset, personal score only)
    if include_hard_assets:
        if skill_library and skill_library.get('score') is not None:
            sub_dims.append({
                'code': 'X3', 'axis': 'X', 'name': '自己整理复用技能', 'score': skill_library['score'], 'weight': 0.0,
                'plain_desc': '把常用做法整理、修改成自己的技能并反复复用，而不是光在网上下载从不打理。',
                'formula_summary': (
                    f"有本人维护记录的技能 {skill_library['maintained']} 项，"
                    f"跨日修改 {skill_library['iterated']} 项，修改后再次复用 {skill_library['reused_after_edit']} 项。"
                ),
                'raw_metrics': skill_library['components'],
            })
        else:
            pending.append({'code': 'X3', 'name': '自己整理复用技能', 'scenes': skill_library.get('matched', 0) if skill_library else 0, 'days': 0})

        # X4: Scheduled tasks & Agent workflows (hard asset + conversation automation rules; no CI/CD)
        conv_auto_score = min(88.0, round(32.0 + _curve(len(auto_conv_scenes), 6.0, 52.0), 1)) if len(auto_conv_scenes) >= 3 else None
        if workflows and workflows.get('score') is not None:
            wf_score = workflows['score']
            if workflows.get('runs_total', 0) > 0:
                x4_score = round(wf_score * 0.75 + (conv_auto_score if conv_auto_score is not None else wf_score) * 0.25, 1)
            else:
                x4_score = round(wf_score * 0.55 + (conv_auto_score if conv_auto_score is not None else wf_score) * 0.45, 1)
            sub_dims.append({
                'code': 'X4', 'axis': 'X', 'name': '定时与自动流程', 'score': x4_score, 'weight': 0.0,
                'plain_desc': '把每天/每周重复要做的事做成定时任务或自动流程，让 AI 后台静默跑完、少打扰自己。',
                'formula_summary': workflows['summary'],
                'raw_metrics': {
                    'defined_total': workflows['defined_total'],
                    'runs_total': workflows['runs_total'],
                    'succeeded_total': workflows['succeeded_total'],
                    'silent_runs': workflows['silent_runs'],
                    'human_interventions': workflows['human_interventions'],
                    'silent_rate': workflows['silent_rate'],
                },
            })
        elif conv_auto_score is not None:
            sub_dims.append({
                'code': 'X4', 'axis': 'X', 'name': '定时与自动流程', 'score': conv_auto_score, 'weight': 0.0,
                'plain_desc': '把每天/每周重复要做的事做成定时任务或自动流程，让 AI 后台静默跑完、少打扰自己。',
                'formula_summary': f'对话中出现 {len(auto_conv_scenes)} 个定时任务或自动流程搭建场景（暂未捕获本地执行日志）。',
                'raw_metrics': {'conv_scenes': len(auto_conv_scenes)},
            })
        else:
            pending.append({'code': 'X4', 'name': '定时与自动流程', 'scenes': len(auto_conv_scenes), 'days': 0})

    # Attach 0-4 behavioral anchor level & concrete next-step hint to every dimension
    for d in sub_dims:
        lvl, lbl, hint = anchor_for(d['code'], d['score'])
        d['anchor_level'] = lvl
        d['anchor_label'] = lbl
        d['next_step'] = hint

    # Normalize weights per axis across rated dimensions only (never 0-score missing items!)
    axis_scores = {}
    for axis, target in (('Y', 'think_intensity'), ('X', 'ai_proficiency')):
        group = [d for d in sub_dims if d['axis'] == axis]
        tot_w = sum(w_cfg.get(d['code'], 25) for d in group) or 1
        for d in group:
            d['weight'] = round(w_cfg.get(d['code'], 25) / tot_w, 4)
        axis_scores[target] = round(sum(d['score'] * d['weight'] for d in group), 1)

    composite = round(axis_scores['think_intensity'] * 0.55 + axis_scores['ai_proficiency'] * 0.45, 1)
    overall_lvl, overall_lvl_label, _ = anchor_for('OVERALL', composite)

    # Understanding & Accountability Checkup ("Delegate work, never understanding or accountability")
    if y2 >= 65 and y3 >= 65 and len(choice_punt_turns) <= 2 and err_paste_share < 0.45:
        u_verdict = 'retained'
        u_label = '理解与问责在手'
        u_summary = '面对复杂方案能持续追问原理与纠偏前提，没有把“理解”和“把关责任”外包给 AI。'
    elif y2 < 45 and (len(choice_punt_turns) >= 3 or err_paste_share >= 0.5 or len(rework_streaks) >= 3):
        u_verdict = 'outsourced'
        u_label = '理解外包预警'
        u_summary = '较少追问 AI 方案背后的原理与假设，容易停留在搬运报错或把取舍甩回给 AI。'
    else:
        u_verdict = 'mixed'
        u_label = '局部外包风险'
        u_summary = '多数主线任务能自主把关，但在部分排查或高频返工场景下仍可多追问一层根因。'

    understanding = {
        'verdict': u_verdict,
        'verdict_label': u_label,
        'summary': u_summary,
        'overall_anchor_level': overall_lvl,
        'overall_anchor_label': overall_lvl_label,
        'unbox_turns': len(unbox_turns),
        'unbox_scenes': len(unbox_scenes),
        'premise_fix_turns': len(premise_turns),
        'error_paste_turns': len(error_paste_turns),
        'choice_punt_turns': len(choice_punt_turns),
        'rework_streaks': len(rework_streaks),
        'risk_guard_turns': len(risk_guard_turns),
        'user_secret_pastes': user_secret_pastes,
        'complex_ai_turns': complex_ai_count,
    }

    # Curated undeniable v6 evidence cases (Good + Risk/Improvement)
    ev = []
    seen_ids = set()

    def _add_ev(turn, kind, tag, explanation, prev_turn=None):
        tid = turn.get('tid') or f"{kind}-{len(ev)}"
        if tid in seen_ids:
            return False
        txt = _strip_text(turn)
        if not txt or (not strict_privacy and SECRET_RE.search(txt)):
            return False
        seen_ids.add(tid)
        quote = '[已启用严格隐私脱敏]' if strict_privacy else _safe_quote(txt, 180)
        prev_ctx = ''
        if prev_turn and not strict_privacy:
            p_head = _safe_quote((prev_turn.get('claude_head') or prev_turn.get('claude') or '').replace('#', ''), 95)
            if p_head and not SECRET_RE.search(p_head):
                prev_ctx = p_head
        ev.append({
            'id': tid,
            'kind': kind,
            'tag': tag,
            'agent': turn.get('agent', ''),
            'project': '[redacted]' if strict_privacy else turn.get('_project', ''),
            'date': turn.get('_date') or (turn.get('ts') or '')[:10],
            'delegation_mode': turn.get('delegation_mode', ''),
            'hygiene': turn.get('hygiene', 'valid'),
            'skills': (turn.get('skills') or [])[:4],
            'skills_total': len(turn.get('skills') or []),
            'model': turn.get('model') or '',
            'prev_context': prev_ctx,
            'quote': quote,
            'explanation': explanation,
        })
        return True

    # 1. Good: mechanism unboxing after complex AI turn (up to 2)
    c_unbox = sorted(unbox_after_complex, key=lambda pair: -len(_strip_text(pair[1])))
    added_u = 0
    for prev_t, cur_t in c_unbox:
        txt = _strip_text(cur_t)
        if 18 <= len(txt) <= 180 and _add_ev(
            cur_t, 'unbox_inquiry', '理解留存 · 机制追问',
            '在 AI 给出复杂方案或长耗时分析后，没有吞下黑盒结果，而是主动追问原理、依据或替代路径（正向拉升 Y2）。',
            prev_turn=prev_t,
        ):
            added_u += 1
            if added_u >= 2:
                break

    # 2. Good: premise correction (up to 2)
    added_p = 0
    for prev_t, cur_t in sorted(premise_turns, key=lambda pair: -len(_strip_text(pair[1]))):
        txt = _strip_text(cur_t)
        if 20 <= len(txt) <= 190 and _add_ev(
            cur_t, 'premise_fix', '理解留存 · 前提纠偏',
            '直接揪出 AI 在系统定位、范围或前提上的偏差，体现人对全局与概念的独立理解（正向拉升 Y3）。',
            prev_turn=prev_t,
        ):
            added_p += 1
            if added_p >= 2:
                break

    # 3. Good: contractual delegation / sedimentation (up to 2)
    added_c = 0
    for cur_t in sorted(contract_turns, key=lambda x: (-len(x.get('skills') or []), -len(_strip_text(x)))):
        txt = _strip_text(cur_t)
        if 22 <= len(txt) <= 220 and _add_ev(
            cur_t, 'contractual_delegation', '做得好 · 定好规则放心交办',
            '用现成技能或明确步骤把事交出去，同时写清了边界或验收条件，既不一步一盯也不盲目撒手（正向拉升 X1 与 Y4）。',
        ):
            added_c += 1
            if added_c >= 2:
                break

    # 4. Risk: passive error-pasting without root-cause diagnosis (up to 2)
    added_e = 0
    for prev_t, cur_t in error_paste_turns:
        txt = _strip_text(cur_t)
        if 8 <= len(txt) <= 150 and _add_ev(
            cur_t, 'error_paste', '改进样本 · 搬运式报错',
            '仅抛出现象或错误片段让 AI 修，缺少预期行为说明或根因追问；即便修好也易把理解外包给 AI（影响 Y3）。',
            prev_turn=prev_t,
        ):
            added_e += 1
            if added_e >= 2:
                break

    # 5. Risk: chronic rework streak without root-cause evidence (up to 2)
    added_r = 0
    for streak in rework_streaks:
        rep = streak[-1]
        if _add_ev(
            rep, 'rework_streak', f'改进样本 · 连续返工（{len(streak)} 轮）',
            f'同一会话连续 {len(streak)} 轮反复反馈“没变/不行”，未要求 AI 贴出配置 diff、日志或构建哈希逼出根因（影响 Y4）。',
        ):
            added_r += 1
            if added_r >= 2:
                break

    # 6. Risk: confirmed choice punt (when AI asked user to pick and user punted)
    for prev_t, cur_t in choice_punt_turns[:2]:
        _add_ev(
            cur_t, 'choice_punt', '改进样本 · 选择题甩回 AI',
            '上一轮 AI 明确提出方案取舍或边界问题，本轮直接交给 AI 拍板且未给约束（影响 Y2）。',
            prev_turn=prev_t,
        )

    return {
        'think_intensity': axis_scores['think_intensity'],
        'ai_proficiency': axis_scores['ai_proficiency'],
        'composite': composite,
        'sub_dimensions': sub_dims,
        'pending': pending,
        'understanding': understanding,
        'skills': {
            'total_triggered': intentional_skill_turns,
            'unique_count': len(unique_skills),
            'top': [{'skill': s, 'turns': c} for s, c in unique_skills.most_common(12)],
        },
        'evidence_v6': ev,
    }
