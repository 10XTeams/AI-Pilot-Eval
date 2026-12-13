#!/usr/bin/env python3
"""Dual-Axis ThinkIntensity v5.0 Scoring Engine (Y: Think Intensity x X: AI Proficiency).

Consumes an extracted multi-client data directory (--data), runs the 4-level hygiene &
contractual-delegation pipeline (hygiene.py), optionally cross-checks local Git repos
(--git-roots) to detect cross-device blind spots and measure delivery leverage, optionally
blends an LLM rater summary (--summary), and emits a privacy-safe report-payload.v1.json.

Usage:
  python3 -I score_dual_axis.py --data $RUN/data --out $RUN/payload.v1.json
      [--profile swe] [--git-roots ~/projects] [--user-alias Restry] [--strict-privacy]
"""
import argparse
import hashlib
import importlib.util
import json
import math
import os
import re
import socket
import subprocess
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parent.parent.parent


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, HERE / file)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


hyg = _load('ti_hygiene', 'hygiene.py')
library = _load('ti_skill_library', 'skill_library.py')
rubric = _load('ti_assessment', 'assessment.py')
rubric_v6 = _load('ti_rubric_v6', 'rubric_v6.py')
wf_audit = _load('ti_workflow_audit', 'workflow_audit.py')
traj_mod = _load('ti_trajectory', 'trajectory.py')

# Cognitive depth patterns (Y1 & Y2)
L4_PATTERNS = [
    re.compile(r'架构|设计|方案|重构|迁移|退役|边界|核心|定位|逻辑|模型|抽象|体系|机制|流程|策略|原则|范式|编排|调度|协议|状态机|持久化|上下文|隔离|多租户'),
    re.compile(r'因为.{2,40}(所以|因此|导致|那|就)'),
    re.compile(r'不是.{1,25}而是'),
    re.compile(r'(第一|1[\.、]).{4,}(第二|2[\.、])'),
    re.compile(r'一直以来我的设计|我的想法是|我觉得应该|重新设计|重新定位|对比.*分析|整体.*效果|architecture|refactor|trade-?off|boundary|schema', re.I),
]
L3_PATTERNS = [
    re.compile(r'瞎编|验证过|确认一下|核对|有意义吗|为什么.{0,12}(这么|这样|要|会|不)|太丑|AI味|乱七八糟|太傻|不对|问题不小|正确答案|不对劲|你觉得怎么样|说的对吗|有没有必要|靠谱吗|review|审视|质疑|合理吗|矛盾|证据', re.I),
    re.compile(r'/ask-matt|/grill-me|Preview annotation', re.I),
]
L2_PATTERNS = [
    re.compile(r'报错|异常|失败|挂了|打不开|慢|卡|不正常|为什么|怎么|排查|诊断|检查|修复|定位|原因|日志|看下|看看|分析一下|梳理|查一下|找一下|对比|状态|debug|fix|investigate|trace', re.I),
]
L1_SHORT_EXACT = re.compile(
    r'^(ok|okay|yes|no|好的|好|行|嗯|继续|提交|提交吧|推吧|推送|推送到远程|发吧|可以|没问题|确认|同意|按这个来|改吧|修吧|做吧|开始吧|跑吧|试试|再试试|看下|谢谢|收到|明白|懂了|是的|对|对的|没错|go|continue|done|ship|commit|push)[\s!！。\.？\?]*$',
    re.I,
)

# Model tier heuristics for X2 (Model Routing & Cost Awareness)
# Use strict word boundaries so 'gemini' never falsely matches 'mini'!
LIGHT_MODEL_RE = re.compile(r'(?<![a-z])(haiku|mini|flash|nano|lite|fast|small|4o-mini|gpt-4\.1-mini|gpt-5-mini|o4-mini|auto-fast)(?![a-z])', re.I)
MID_MODEL_RE = re.compile(r'(?<![a-z])(sonnet|smart-split|gpt-4\.1|gpt-4o|deepseek|qwen|kimi|mimo)(?![a-z])', re.I)
FLAGSHIP_MODEL_RE = re.compile(r'(?<![a-z])(opus|pro|max|xhigh|o1|o3|gpt-5|gpt-6|gemini-3|gemini-4|sol|neon|carbon|astra)(?![a-z])', re.I)


def model_tier(model_name):
    if not model_name:
        return 'unknown'
    m = str(model_name).lower()
    if LIGHT_MODEL_RE.search(m):
        return 'light'
    if FLAGSHIP_MODEL_RE.search(m):
        return 'flagship'
    if MID_MODEL_RE.search(m):
        return 'mid'
    return 'mid'


def _curve(val, scale, cap):
    """Smooth diminishing-returns saturation curve (0..cap) to prevent naive 100.0 clipping."""
    if val <= 0:
        return 0.0
    return cap * (1.0 - math.exp(-val / scale))


def classify_depth(turn):
    text = hyg.strip_ide_markers(turn.get('user', ''))
    n = len(text)
    l4 = sum(1 for p in L4_PATTERNS if p.search(text))
    l3 = sum(1 for p in L3_PATTERNS if p.search(text))
    l2 = sum(1 for p in L2_PATTERNS if p.search(text))
    q_marks = text.count('？') + text.count('?')
    clauses = len([c for c in re.split(r'[。！？\n;；]+', text) if len(c.strip()) >= 4])
    # Contractual delegation with explicit skill/rules is at least L3-equivalent depth
    if turn.get('delegation_mode') == 'contractual_delegation':
        if l4 >= 1 or n >= 70 or clauses >= 3:
            return 'L4', round(min(10.0, 7.2 + 0.7 * l4 + min(1.8, n / 150.0)), 2)
        return 'L3', round(min(8.5, 5.6 + min(1.8, n / 100.0)), 2)
    if L1_SHORT_EXACT.match(text) or (n <= 18 and l3 == 0 and l4 == 0 and q_marks == 0):
        return 'L1', 1.0
    if l4 >= 2 or (l4 >= 1 and (n >= 55 or clauses >= 3)) or (n >= 140 and (l3 >= 1 or l4 >= 1 or clauses >= 4)):
        return 'L4', round(min(10.0, 6.5 + 0.8 * l4 + 0.5 * l3 + min(2.0, n / 150.0)), 2)
    if l3 >= 1 or (q_marks >= 2 and n >= 35):
        return 'L3', round(min(8.5, 4.5 + 0.9 * l3 + 0.4 * q_marks + min(1.5, n / 120.0)), 2)
    if l2 >= 1 or n >= 35 or q_marks >= 1:
        return 'L2', round(min(5.5, 2.5 + 0.5 * l2 + min(1.5, n / 100.0)), 2)
    return 'L1', 1.2


def collect_git_commits(roots, since_date, until_date, tz_offset_hours=8):
    """Scan local git repositories under --git-roots for personal non-merge commits."""
    if not roots:
        return []
    tz = timezone(timedelta(hours=tz_offset_hours))
    # Detect current git global user identity for personal filtering
    ident_keys = set()
    for k in ('user.name', 'user.email'):
        r = subprocess.run(['git', 'config', '--global', k], capture_output=True, text=True)
        v = r.stdout.strip().lower()
        if v:
            ident_keys.add(v)
            if '@' in v:
                ident_keys.add(v.split('@')[0])
    ident_keys.update({'restry', 'louis', 'leway', 'resley'})

    commits = []
    seen_sha = set()
    for root in roots:
        rp = Path(root).expanduser()
        if not rp.is_dir():
            continue
        candidates = [rp] if (rp / '.git').is_dir() else [p for p in sorted(rp.iterdir()) if (p / '.git').is_dir()]
        for repo in candidates:
            out = subprocess.run(
                [
                    'git', '-C', str(repo), 'log',
                    f'--since={since_date} 00:00:00 +0800',
                    f'--until={until_date} 23:59:59 +0800',
                    '--no-merges',
                    '--format=%H|%at|%an|%ae|%s',
                ],
                capture_output=True, text=True,
            ).stdout.strip()
            for line in out.splitlines():
                parts = line.split('|', 4)
                if len(parts) != 5:
                    continue
                sha, ts_s, an, ae, subj = parts
                if sha in seen_sha:
                    continue
                ident = f'{an} {ae}'.lower()
                is_fork = repo.name in ('plannotator', 'agent-autoloop', 'ThinkIntensity')
                is_me = any(k in ident for k in ident_keys) or (not is_fork and an == '--show-origin')
                if not is_me:
                    continue
                seen_sha.add(sha)
                ts = int(ts_s)
                dt = datetime.fromtimestamp(ts, tz)
                commits.append({
                    'repo': repo.name,
                    'date': dt.strftime('%Y-%m-%d'),
                    'hour': dt.hour,
                    'ts': ts,
                    'subject': subj[:100],
                })
    return commits


def score_subset(valid_turns, profile, commits_count=0, tz_offset_hours=8):
    """Compute Y-axis (Think Intensity), X-axis (AI Proficiency), and 6 sub-dimensions for a set of valid turns."""
    n = len(valid_turns)
    if n == 0:
        return {
            'think_intensity': 0.0, 'ai_proficiency': 0.0, 'composite': 0.0,
            'sub_dimensions': [], 'models': {}, 'skills': {},
        }

    tz = timezone(timedelta(hours=tz_offset_hours))
    lvls = Counter(t['level'] for t in valid_turns)
    del_modes = Counter(t.get('delegation_mode', 'routine') for t in valid_turns)

    l4_rate = lvls['L4'] / n
    l34_rate = (lvls['L3'] + lvls['L4']) / n
    l1_rate = lvls['L1'] / n
    non_search_rate = (lvls['L2'] + lvls['L3'] + lvls['L4']) / n

    # Complex-task effective runtime bonus (Eddy: runtime is a correlated auxiliary signal, not sole proxy)
    complex_durs = [t['duration_sec'] for t in valid_turns if t['level'] in ('L3', 'L4') and isinstance(t.get('duration_sec'), (int, float)) and t['duration_sec'] > 0]
    med_complex_dur = sorted(complex_durs)[len(complex_durs) // 2] if complex_durs else 0
    dur_bonus = _curve(max(0, med_complex_dur - 15), 140.0, 8.0)

    # --- Y1: Problem Definition & Solving Depth (0-100, calibrated: avg dev ~52, practitioner ~72, frontier ~86+) ---
    y1 = min(98.0, round(
        26.0
        + _curve(l4_rate, 0.13, 36.0)
        + _curve(l34_rate, 0.24, 24.0)
        + _curve(non_search_rate, 0.55, 8.0)
        + dur_bonus,
        1,
    ))

    # --- Y2: Process Participation, Verification & Contractual Control (0-100) ---
    contract_cnt = del_modes['contractual_delegation']
    collab_cnt = del_modes['interactive_collab']
    blind_cnt = del_modes['blind_handover']
    engaged_rate = (contract_cnt + collab_cnt) / n
    critique_turns = sum(1 for t in valid_turns if hyg.CRITIQUE_SIGNAL_RE.search(hyg.strip_ide_markers(t.get('user', ''))))
    critique_rate = critique_turns / n
    blind_rate = blind_cnt / n
    y2 = max(15.0, min(98.0, round(
        28.0
        + _curve(engaged_rate, 0.26, 36.0)
        + _curve(critique_rate, 0.08, 24.0)
        + _curve(contract_cnt / n, 0.10, 12.0)
        - min(30.0, blind_rate * 260.0),
        1,
    )))

    # --- X1: Skill & Tool Orchestration (0-100) ---
    intentional_skill_turns = sum(
        1 for t in valid_turns
        if (t.get('delegation_mode') == 'contractual_delegation')
        or (1 <= len(t.get('skills') or []) <= 4)
    )
    unique_skills = Counter(
        sk for t in valid_turns
        if 1 <= len(t.get('skills') or []) <= 4
        for sk in (t.get('skills') or [])
    )
    action_turns = sum(1 for t in valid_turns if t.get('actions'))
    skill_rate = intentional_skill_turns / n
    action_rate = action_turns / n
    x1 = min(97.0, round(
        22.0
        + _curve(skill_rate, 0.12, 36.0)
        + _curve(len(unique_skills), 10.0, 22.0)
        + _curve(action_rate, 0.12, 20.0),
        1,
    ))

    # --- X2: Model Routing & Cost Awareness (0-100) ---
    model_counts = Counter(t['model'] for t in valid_turns if t.get('model'))
    tier_counts = Counter(model_tier(t['model']) for t in valid_turns if t.get('model'))
    total_modeled = sum(model_counts.values())
    routing_note = '未采集到模型字段，按中性基线 62 分计'
    if total_modeled >= 5:
        unique_models = len(model_counts)
        flagship_share = tier_counts['flagship'] / total_modeled
        light_mid_share = (tier_counts['light'] + tier_counts['mid']) / total_modeled
        ent = -sum((c / total_modeled) * math.log2(c / total_modeled) for c in model_counts.values()) if unique_models > 1 else 0.0
        max_ent = math.log2(max(2, min(unique_models, 6)))
        diversity = min(1.0, ent / max_ent) if max_ent > 0 else 0.0

        aligned = 0.0
        for t in valid_turns:
            if not t.get('model'):
                continue
            tier = model_tier(t['model'])
            if t['level'] in ('L3', 'L4') and tier in ('flagship', 'mid'):
                aligned += 1.0
            elif t['level'] in ('L1', 'L2') and tier in ('light', 'mid'):
                aligned += 1.0
            elif t['level'] == 'L2' and tier == 'flagship':
                aligned += 0.45
            elif t['level'] == 'L1' and tier == 'flagship':
                aligned += 0.15
        align_rate = aligned / total_modeled

        raw_x2 = 24.0 + diversity * 28.0 + align_rate * 38.0 + _curve(unique_models, 6.0, 10.0)
        cap = profile.get('always_max_model_cap', 72)
        if flagship_share >= 0.85 and light_mid_share < 0.15:
            x2 = min(float(cap), round(raw_x2, 1))
            routing_note = f'{flagship_share*100:.0f}% 轮次使用高档旗舰模型（单档封顶 {cap} 分）：建议简单排查/文案改用轻量模型'
        else:
            x2 = min(96.0, round(raw_x2, 1))
            routing_note = f'覆盖 {unique_models} 个模型，高档 {flagship_share*100:.0f}% / 中轻档 {light_mid_share*100:.0f}%，匹配率 {align_rate * 100:.0f}%'
    else:
        x2 = 62.0

    # --- X3: Multi-Task Parallel & Async Orchestration (0-100) ---
    subagent_turns = sum(1 for t in valid_turns if any(a.startswith('subagent:') for a in (t.get('actions') or [])))
    hour_sessions = defaultdict(set)
    day_projects = defaultdict(set)
    day_switches = defaultdict(int)
    prev_proj_day = {}
    for t in valid_turns:
        ts_sec = hyg.parse_ts_sec(t.get('ts'))
        if ts_sec is None:
            continue
        dt = datetime.fromtimestamp(ts_sec, tz)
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
    multi_proj_days = sum(1 for ps in day_projects.values() if len(ps) >= 2)
    avg_sw = sum(day_switches.values()) / active_days
    switch_tax_pen = max(0.0, (avg_sw - 18.0) * 0.6)
    x3 = max(20.0, min(97.0, round(
        24.0
        + _curve(subagent_turns / n, 0.035, 28.0)
        + _curve(parallel_hours / max(1, len(hour_sessions)), 0.16, 26.0)
        + _curve(multi_proj_days / active_days, 0.48, 22.0)
        - min(16.0, switch_tax_pen),
        1,
    )))

    # --- X4: Task Pacing, Runtime Orchestration & Sustainability (0-100) ---
    durs = [t['duration_sec'] for t in valid_turns if isinstance(t.get('duration_sec'), (int, float)) and t['duration_sec'] > 0]
    long_runs = sum(1 for x in durs if x >= 60)
    late_turns = 0
    for t in valid_turns:
        ts_sec = hyg.parse_ts_sec(t.get('ts'))
        if ts_sec is not None:
            hr = datetime.fromtimestamp(ts_sec, tz).hour
            if hr >= 23 or hr < 5:
                late_turns += 1
    late_rate = late_turns / n
    batch_discipline = 1.0 - max(0.0, l1_rate - 0.18) * 1.4
    delivery_bonus = _curve(commits_count / max(1, n), 0.22, 16.0) if profile.get('git_delivery_enabled') and commits_count > 0 else 0.0
    x4 = max(25.0, min(97.0, round(
        30.0
        + _curve(long_runs / max(1, len(durs) or n), 0.32, 24.0)
        + max(0.0, min(20.0, batch_discipline * 20.0))
        + max(0.0, 14.0 - late_rate * 90.0)
        + delivery_bonus,
        1,
    )))

    w = profile['weights']
    y_score = round(y1 * w['Y1_problem_depth'] + y2 * w['Y2_verification_control'], 1)
    x_score = round(
        x1 * w['X1_skill_orchestration']
        + x2 * w['X2_model_routing']
        + x3 * w['X3_parallel_async']
        + x4 * w['X4_pacing_rhythm'],
        1,
    )
    composite = round((y_score * 0.55 + x_score * 0.45), 1)

    sub_dims = [
        {
            'code': 'Y1', 'axis': 'Y', 'name': '问题定义与求解深度', 'score': y1, 'weight': w['Y1_problem_depth'],
            'formula_summary': f'L4 架构占比 {l4_rate*100:.1f}% · L3+L4 高阶占比 {l34_rate*100:.1f}% · 复杂任务中位耗时 {int(med_complex_dur)}s',
            'raw_metrics': {'l4_rate': round(l4_rate, 3), 'l34_rate': round(l34_rate, 3), 'median_complex_dur_sec': int(med_complex_dur)},
        },
        {
            'code': 'Y2', 'axis': 'Y', 'name': '过程参与与实证校验', 'score': y2, 'weight': w['Y2_verification_control'],
            'formula_summary': f'契约式授权 {contract_cnt} 轮（正向计分）· 互动批判 {critique_turns} 轮 · 盲目甩手 {blind_cnt} 轮（{blind_rate*100:.1f}%）',
            'raw_metrics': {'contractual_delegation': contract_cnt, 'critique_turns': critique_turns, 'blind_handover': blind_cnt},
        },
        {
            'code': 'X1', 'axis': 'X', 'name': 'Skill 与工具编排', 'score': x1, 'weight': w['X1_skill_orchestration'],
            'formula_summary': f'记录到 {len(unique_skills)} 种技能 · 技能或流程授权 {intentional_skill_turns} 轮 · 工具操作 {action_turns} 轮',
            'raw_metrics': {'skill_turns': intentional_skill_turns, 'unique_skills': len(unique_skills), 'action_turns': action_turns},
        },
        {
            'code': 'X2', 'axis': 'X', 'name': '模型路由与成本意识', 'score': x2, 'weight': w['X2_model_routing'],
            'formula_summary': routing_note,
            'raw_metrics': {'modeled_turns': total_modeled, 'unique_models': len(model_counts), 'tiers': dict(tier_counts)},
        },
        {
            'code': 'X3', 'axis': 'X', 'name': '多任务并行与异步驾驭', 'score': x3, 'weight': w['X3_parallel_async'],
            'formula_summary': f'子代理派发 {subagent_turns} 轮 · 并发多会话时段 {parallel_hours} 小时 · 多项目活跃日 {multi_proj_days}/{active_days}',
            'raw_metrics': {'subagent_turns': subagent_turns, 'parallel_hours': parallel_hours, 'avg_daily_switches': round(avg_sw, 1)},
        },
        {
            'code': 'X4', 'axis': 'X', 'name': '任务节奏与执行编排', 'score': x4, 'weight': w['X4_pacing_rhythm'],
            'formula_summary': f'长程托管任务（≥60s）{long_runs} 轮 · 深夜占比 {late_rate*100:.1f}%' + (f' · 个人提交 {commits_count} 次' if commits_count else ''),
            'raw_metrics': {'long_runs': long_runs, 'late_rate': round(late_rate, 3), 'commits': commits_count},
        },
    ]

    return {
        'think_intensity': y_score,
        'ai_proficiency': x_score,
        'composite': composite,
        'sub_dimensions': sub_dims,
        'models': {
            'total_modeled': total_modeled,
            'tiers': dict(tier_counts),
            'top': [{'model': m, 'turns': c, 'tier': model_tier(m)} for m, c in model_counts.most_common(10)],
        },
        'skills': {
            'total_triggered': intentional_skill_turns,
            'unique_count': len(unique_skills),
            'top': [{'skill': s, 'turns': c} for s, c in unique_skills.most_common(12)],
        },
    }


def apply_skill_library(overall, assessment, profile):
    """Add the personal library once. Per-tool comparisons retain the original four X signals."""
    overall['skills']['library'] = assessment
    weight = profile.get('skill_library_weight', 0)
    if not 0 <= weight <= 1:
        raise ValueError('skill_library_weight must be between 0 and 1')
    if not weight or assessment['score'] is None or not overall['sub_dimensions']:
        return
    dims = overall['sub_dimensions']
    if any(d['code'] == 'X5' for d in dims):
        raise ValueError('skill library already scored')
    for dim in dims:
        if dim['axis'] == 'X':
            dim['weight'] = round(dim['weight'] * (1 - weight), 10)
    dims.append({
        'code': 'X5', 'axis': 'X', 'name': '技能积累', 'weight': weight,
        'score': assessment['score'],
        'formula_summary': (f"有维护记录的技能 {assessment['maintained']} 项，"
                            f"跨日修改 {assessment['iterated']} 项，修改后复用 {assessment['reused_after_edit']} 项。"),
        'raw_metrics': assessment['components'],
    })
    x = round(sum(d['score']*d['weight'] for d in dims if d['axis'] == 'X'), 1)
    overall['ai_proficiency'] = x
    overall['composite'] = round(overall['think_intensity'] * 0.55 + x * 0.45, 1)


def assign_quadrant(y, x, valid_turns_count, profile):
    th = profile['quadrant_thresholds']
    is_frontier = (
        y >= th['frontier_y']
        and x >= th['frontier_x']
        and valid_turns_count >= th.get('frontier_min_valid_turns', 40)
    )
    if is_frontier:
        return {
            'id': 'frontier',
            'label': 'Frontier · 前沿 10× 实践者',
            'is_frontier': True,
            'reason': f'思考强度 {y}（≥{th["frontier_y"]}）且 AI 熟练度 {x}（≥{th["frontier_x"]}），兼具深度问题定义与高杠杆多任务编排能力。',
        }
    if y >= th['y_mid'] and x >= th['x_mid']:
        return {
            'id': 'practitioner',
            'label': '实践引领者',
            'is_frontier': False,
            'reason': f'双轴均过线（思考 {y} / 熟练 {x}），具备稳定的 AI 协作习惯，补齐薄弱子项即可迈入 Frontier 区间。',
        }
    if y >= th['y_mid'] and x < th['x_mid']:
        return {
            'id': 'solo_thinker',
            'label': '独立思考者',
            'is_frontier': False,
            'reason': f'思考强度高（{y}），但 AI 编排熟练度偏低（{x}），属于团队中最值得优先导入 Skill 与并行工作流的高潜人群。',
        }
    if y < th['y_mid'] and x >= th['x_mid']:
        return {
            'id': 'tool_operator',
            'label': '工具执行者',
            'is_frontier': False,
            'reason': f'工具熟练度高（{x}），但问题定义与实证把关偏弱（{y}），存在高速产出低质或未经验证结果的风险。',
        }
    return {
        'id': 'info_seeker',
        'label': '信息查询者',
        'is_frontier': False,
        'reason': f'双轴仍处于起步阶段（思考 {y} / 熟练 {x}），主要将 AI 用作搜索引擎或单轮问答助手。',
    }


def build_recommendations(axes, sub_dims, hygiene_sum, gap_days, profile, models=None, understanding=None):
    by_code = {d['code']: d for d in sub_dims}
    if profile.get('rubric_version') == '6.0':
        advice_v6 = {
            'Y1': ('派活前先钉死范围和验收标准。', '哪怕只有两句话，也明确“不能动什么”和“怎么算做完”。'),
            'Y2': ('面对复杂方案多问一句“为什么”。', 'AI 可以替你出方案，但要追问原理、假设与替代路径，把理解留在自己手里。'),
            'Y3': ('遇报错别只贴日志，先给方向或追问根因。', '把“用不了”升级为“预期现象 + 怀疑前提”，避免沦为报错搬运工。'),
            'Y4': ('连续返工时用硬证据逼出根因。', '要求 AI 贴出真实配置 diff、构建哈希或运行日志，避免多轮人肉盲试。'),
            'X1': ('把高频流程沉淀为契约式授权。', '用技能或明确步骤放手让 AI 跑完整闭环，减少碎步微操。'),
            'X2': ('敢交长程任务与子代理并行。', '把可独立验证的子任务成批托管，同时控制日均跨项目碎切。'),
            'X3': ('持续整理与迭代自己的核心技能。', '重点维护和复用自己改过的技能，而不是堆砌外部下载数量。'),
            'X4': ('把重复巡检和同步交给定时任务/工作流。', '让稳定规则静默跑完，释放你的注意力给高判断力问题。'),
        }
        recs = []
        for d in sorted((x for x in sub_dims if x['code'] in advice_v6 and x['score'] < 78), key=lambda x: x['score'])[:3]:
            recs.append({
                'id': 'action-' + d['code'],
                'axis': d['name'],
                'title': advice_v6[d['code']][0],
                'target': advice_v6[d['code']][1],
            })
        if understanding and understanding.get('rework_streaks', 0) >= 1 and len(recs) < 3:
            recs.append({
                'id': 'action-rework-streak',
                'axis': '理解归属体检',
                'title': f"本周期出现 {understanding['rework_streaks']} 处连续返工拉扯段。",
                'target': '遇到连续 2 轮“还是不行”时，直接让 AI 输出真实 diff/日志/状态对照再改。',
            })
        if models and models.get('total_modeled', 0) >= 10:
            fl = (models.get('tiers') or {}).get('flagship', 0)
            share = fl / models['total_modeled']
            if share >= 0.85:
                recs.append({
                    'id': 'tip-model-cost',
                    'axis': '成本与耗时提示（不扣分）',
                    'title': f'高档旗舰模型占比 {share*100:.0f}%，可按需对简单排查改用轻量模型。',
                    'target': '仅作速度与成本参考，不再封顶或扣减能力分。',
                })
        return recs[:4]
    if profile.get('behavior_weights'):
        advice = {
            'Y3': ('描述异常时附上预期结果。', '同一操作，预期与实际各写一句。'),
            'Y4': ('排查时先列可能的原因。', '每个原因配一项能排除它的检查。'),
            'Y5': ('把判断依据写下来。', '保留一条支持或推翻结论的证据。'),
            'Y6': ('用反例检查方案。', '补一个失败场景和应对步骤。'),
            'Y7': ('复用旧做法前先检查适用条件。', '写明新场景与原场景的区别。'),
            'X4': ('分步执行时约定验收条件。', '关键步骤未通过时先停下。'),
            'X5': ('下次使用改过的技能时记录结果。', '注明是否通过核验、是否需要返工。'),
            'X6': ('交给 AI 前明确分工。', '写明哪些决定需要本人确认。'),
            'X7': ('给出任务背景和限制。', '附上实际样例和验收标准。'),
            'X8': ('指出偏差时也给出预期。', '让 AI 用同一个样例复测。'),
            'X9': ('给自动化任务补齐触发条件。', '写明何时运行、失败后通知谁。'),
            'X10': ('让同事试用一次。', '记录对方能否独立完成。'),
        }
        candidates = sorted((d for d in sub_dims if d['code'] in advice and d['score'] < 75),
                            key=lambda d: d['score'])
        return [{'id': 'action-' + d['code'], 'axis': d['name'], 'title': advice[d['code']][0],
                 'target': advice[d['code']][1]} for d in candidates[:2]]
    recs = []
    # Check weakest sub-dimensions & structural signals
    x2 = by_code['X2']
    if x2['score'] <= profile.get('always_max_model_cap', 72) + 2 and x2['raw_metrics'].get('modeled_turns', 0) >= 5:
        recs.append({
            'id': 'rec-model-routing',
            'axis': 'X2 · 模型路由',
            'title': '建立「简单任务切轻量模型，架构疑难切旗舰」的分级习惯',
            'target': '目标：轻量/中档模型承接 ≥25% 简单排查与文案轮次',
            'body': f'当前 X2 得分 {x2["score"]}（{x2["formula_summary"]}）。始终使用最高档模型并不代表高熟练度，反而拉长等待时间并抬高成本。',
        })
    avg_sw = by_code['X3']['raw_metrics'].get('avg_daily_switches', 0)
    if avg_sw >= 12:
        recs.append({
            'id': 'rec-switch-tax',
            'axis': 'X3 · 并发控制',
            'title': '给高阶思考黄金时段设置并行上限（WIP ≤ 2）',
            'target': f'目标：活跃日均项目切换从 {avg_sw} 次压降至 ≤ 12 次',
            'body': '多线程与多客户端并行大幅提升了吞吐，但高频跨项目微批注会摊薄架构专注力。把上午与晚间高峰锁定给 1–2 个核心项目，零碎巡检集中到下午批处理。',
        })
    if hygiene_sum['blind_handover_turns'] >= 5:
        recs.append({
            'id': 'rec-contract',
            'axis': 'Y2 · 契约授权',
            'title': '把模糊的一句话放权升级为「Skill + 验收清单」契约授权',
            'target': f'目标：盲目甩手轮次从 {hygiene_sum["blind_handover_turns"]} 轮降至接近 0',
            'body': '系统已把带 Skill/规范约束与事后验收的授权正向计分（本周期识别出 '
                    f'{hygiene_sum["contractual_delegation_turns"]} 轮契约式授权）；建议把剩下的模糊放手轮次也补上明确验收条件。',
        })
    if by_code['X1']['score'] < 75:
        recs.append({
            'id': 'rec-skills',
            'axis': 'X1 · Skill 沉淀',
            'title': '把高频重复工作流固化为可复用的 Skill 或项目指令',
            'target': '目标：Skill 覆盖率提升至 ≥ 15%',
            'body': f'当前识别到 {by_code["X1"]["raw_metrics"]["unique_skills"]} 种 Skill 触发。将重复的评审、发布、测试流程沉淀为固定 Skill，可直接拉升 X1 与 Y2 双轴表现。',
        })
    late_pct = by_code['X4']['raw_metrics'].get('late_rate', 0) * 100
    if len(recs) < 3:
        recs.append({
            'id': 'rec-rhythm',
            'axis': 'X4 · 节奏与留白',
            'title': '保持批处理派发与周期性完整离线留白',
            'target': f'现状：深夜占比 {late_pct:.1f}%，建议每周固定 1 天离线',
            'body': '把单条像素级/零散反馈攒齐 5–8 条后一次性派发，让 Agent 完整跑完一轮再做结构化验收，可同步提高单位思考密度与长期可持续性。',
        })
    return recs[:4]


def main():
    ap = argparse.ArgumentParser(description='Score ThinkIntensity v5.0 Dual-Axis Quadrant payload.')
    ap.add_argument('--data', required=True, help='Extracted data folder containing manifest.json')
    ap.add_argument('--out', required=True, help='Output JSON path (report-payload.v1.json)')
    ap.add_argument('--profile', default='swe', help='Role profile name in profiles/<name>.json or file path')
    ap.add_argument('--git-roots', action='append', default=[], help='Optional local project root(s) for commit leverage & cross-device gap detection')
    ap.add_argument('--snapshot', help='Reuse dated Git counts and skill inventory from a matching previous report')
    root_args = ap.add_mutually_exclusive_group()
    root_args.add_argument('--skill-root', action='append', help='Use these skill folders instead of auto-discovery (repeatable)')
    root_args.add_argument('--no-skill-library', action='store_true', help='Skip inventory and reweight remaining indicators')
    ap.add_argument('--no-workflow-audit', action='store_true', help='Skip read-only local workflow & cron audit')
    ap.add_argument('--workflow-home', help='Override home folder for workflow_audit.py (mainly for tests)')
    ap.add_argument('--trajectory', action='store_true',
                    help='Opt in to compute multi-period evolution trajectory playback (disabled by default)')
    ap.add_argument('--calibration', help='Optional calibration-feedback.json exported from report to apply user overrides')
    ap.add_argument('--skill-author-email', action='append', default=[], help='Exact Git author email for skill revisions. Defaults to the repository identity.')
    ap.add_argument('--user-alias', default='User', help='Display alias for the evaluated individual')
    ap.add_argument('--strict-privacy', action='store_true', help='Strip all user quotes and project names from payload')
    ap.add_argument('--tz-offset', type=int, default=8, help='Local timezone offset in hours [8]')
    a = ap.parse_args()
    if a.snapshot and (a.git_roots or a.skill_root or a.skill_author_email):
        ap.error('--snapshot cannot be combined with live repository or library sources')

    prof_path = Path(a.profile) if Path(a.profile).is_file() else (REPO_ROOT / 'profiles' / f'{a.profile}.json')
    profile = json.loads(prof_path.read_text())

    data_dir = Path(a.data)
    manifest = json.loads((data_dir / 'manifest.json').read_text())
    agent_names = {x['label']: x['name'] for x in manifest.get('agents') or []}

    all_turns = []
    for pname, pinfo in manifest.get('projects', {}).items():
        fp = data_dir / pinfo['file']
        if not fp.is_file():
            continue
        blob = json.loads(fp.read_text())
        agent = pname.split(':', 1)[0] if ':' in pname else (manifest.get('agent') or 'unknown')
        for t in blob.get('turns', []):
            t['agent'] = agent
            t['_project'] = pname
            all_turns.append(t)

    annotated, hygiene_sum = hyg.classify_turns(all_turns)

    # Apply user calibration overrides (--calibration calibration-feedback.json) if supplied
    cal_applied = 0
    if a.calibration and Path(a.calibration).is_file():
        cal_data = json.loads(Path(a.calibration).read_text(encoding='utf-8'))
        fb_map = {
            str(x.get('id')): str(x.get('verdict'))
            for x in (cal_data.get('feedback') or [])
            if isinstance(x, dict) and x.get('id') and x.get('verdict')
        }
        if fb_map:
            for t in annotated:
                verdict = fb_map.get(t.get('tid'))
                if not verdict or verdict == 'accurate':
                    continue
                if verdict == 'fp_network':
                    t['hygiene'] = 'infra_retry'
                    cal_applied += 1
                elif verdict == 'fp_temp':
                    t['hygiene'] = 'probe_noise'
                    cal_applied += 1
                elif verdict == 'fp_skill':
                    t['hygiene'] = 'valid'
                    t['delegation_mode'] = 'contractual_delegation'
                    cal_applied += 1
            if cal_applied:
                hygiene_sum = {
                    'raw_turns': len(annotated),
                    'valid_turns': sum(1 for t in annotated if t['hygiene'] == 'valid'),
                    'dropped_infra_retry': sum(1 for t in annotated if t['hygiene'] == 'infra_retry'),
                    'dropped_probe_noise': sum(1 for t in annotated if t['hygiene'] in ('probe_noise', 'synthetic')),
                    'dropped_cross_client_dup': sum(1 for t in annotated if t['hygiene'] == 'duplicate'),
                    'contractual_delegation_turns': sum(1 for t in annotated if t['hygiene'] == 'valid' and t.get('delegation_mode') == 'contractual_delegation'),
                    'interactive_collab_turns': sum(1 for t in annotated if t['hygiene'] == 'valid' and t.get('delegation_mode') == 'interactive_collab'),
                    'blind_handover_turns': sum(1 for t in annotated if t['hygiene'] == 'valid' and t.get('delegation_mode') == 'blind_handover'),
                    'routine_turns': sum(1 for t in annotated if t['hygiene'] == 'valid' and t.get('delegation_mode') == 'routine'),
                    'calibration_overrides': cal_applied,
                }

    valid_turns = [t for t in annotated if t['hygiene'] == 'valid']
    for t in valid_turns:
        t['level'], t['cog_score'] = classify_depth(t)

    tz = timezone(timedelta(hours=a.tz_offset))
    dates_seen = []
    for t in valid_turns:
        sec = hyg.parse_ts_sec(t.get('ts'))
        if sec is not None:
            dt = datetime.fromtimestamp(sec, tz)
            t['_date'] = dt.strftime('%Y-%m-%d')
            t['_hour'] = dt.hour
            dates_seen.append(t['_date'])

    since_str = (manifest.get('since') or (min(dates_seen) if dates_seen else date.today().isoformat()))[:10]
    until_str = (manifest.get('until') or (max(dates_seen) if dates_seen else date.today().isoformat()))[:10]
    d0 = date.fromisoformat(since_str)
    d1 = date.fromisoformat(until_str)
    total_days = max(1, (d1 - d0).days + 1)
    all_dates = [(d0 + timedelta(days=i)).isoformat() for i in range(total_days)]

    frozen_library = None
    if a.snapshot:
        counts = Counter(t.get('_date') for t in valid_turns)
        commits_by_day, frozen_library = rubric.snapshot_inputs(
            json.loads(Path(a.snapshot).read_text()), manifest, since_str, until_str, hygiene_sum,
            {day: counts[day] for day in all_dates}, profile, a.strict_privacy)
    else:
        commits_by_day = Counter(c['date'] for c in collect_git_commits(
            a.git_roots, since_str, until_str, a.tz_offset))
    commit_count = sum(commits_by_day.values())

    # Daily & cross-device gap detection (L3)
    by_day = {d: {'date': d, 'total': 0, 'L4': 0, 'L3': 0, 'L2': 0, 'L1': 0, 'commits': commits_by_day.get(d, 0), 'contractual': 0, 'switches': 0} for d in all_dates}
    prev_p = {}
    for t in valid_turns:
        dk = t.get('_date')
        if dk not in by_day:
            continue
        r = by_day[dk]
        r['total'] += 1
        r[t['level']] += 1
        if t.get('delegation_mode') == 'contractual_delegation':
            r['contractual'] += 1
        p = t.get('_project', '')
        if dk in prev_p and prev_p[dk] != p:
            r['switches'] += 1
        prev_p[dk] = p

    gap_days = []
    daily_out = []
    for d in all_dates:
        r = by_day[d]
        is_gap = (r['total'] <= 5 and r['commits'] >= 3)
        if is_gap:
            gap_days.append(d)
        r['cross_device_gap'] = is_gap
        r['l34_pct'] = round((r['L3'] + r['L4']) / r['total'] * 100, 1) if r['total'] else 0.0
        daily_out.append(r)

    # Weekly rollup
    weekly_out = []
    for idx in range(0, len(daily_out), 7):
        chunk = daily_out[idx:idx + 7]
        tot = sum(x['total'] for x in chunk)
        l34 = sum(x['L3'] + x['L4'] for x in chunk)
        weekly_out.append({
            'week': f'W{idx // 7 + 1:02d}',
            'range': f'{chunk[0]["date"][5:]}–{chunk[-1]["date"][5:]}',
            'total': tot,
            'L4': sum(x['L4'] for x in chunk),
            'L3': sum(x['L3'] for x in chunk),
            'L2': sum(x['L2'] for x in chunk),
            'L1': sum(x['L1'] for x in chunk),
            'l34_pct': round(l34 / tot * 100, 1) if tot else 0.0,
            'commits': sum(x['commits'] for x in chunk),
            'switches': sum(x['switches'] for x in chunk),
            'contractual': sum(x['contractual'] for x in chunk),
        })

    # Hourly distribution
    hourly_out = [{'hour': h, 'total': 0, 'l34': 0} for h in range(24)]
    for t in valid_turns:
        hr = t.get('_hour')
        if hr is not None:
            hourly_out[hr]['total'] += 1
            if t['level'] in ('L3', 'L4'):
                hourly_out[hr]['l34'] += 1

    # Overall Dual-Axis Score
    scored = rubric.personal_turns(valid_turns) if (profile.get('behavior_weights') or profile.get('rubric_version') == '6.0') else valid_turns
    if not scored:
        ap.error('No personal turns left to assess in this window')
    use_v6 = profile.get('rubric_version') == '6.0'

    # Read-only local skill library & workflow audits (hard assets)
    lib_assessment = None
    if not a.no_skill_library and profile.get('skill_library_weight'):
        lib_assessment = frozen_library if a.snapshot else library.assess(
            scored, since_str, until_str, roots=a.skill_root, projects=a.git_roots,
            authors=a.skill_author_email, tz_offset=a.tz_offset, strict=a.strict_privacy)

    workflows = None
    if not a.no_workflow_audit:
        if a.snapshot:
            snap_wf = json.loads(Path(a.snapshot).read_text()).get('workflows')
            if isinstance(snap_wf, dict):
                workflows = dict(snap_wf)
                if a.strict_privacy and workflows.get('sources'):
                    workflows['sources'] = [{k: v for k, v in s.items() if k != 'items'} for s in workflows['sources']]
        else:
            workflows = wf_audit.assess(
                since_str, until_str, home=a.workflow_home, git_roots=a.git_roots,
                author_emails=a.skill_author_email, tz_offset=a.tz_offset, strict_privacy=a.strict_privacy,
            )

    understanding = None
    if use_v6:
        base_stats = score_subset(scored, profile, commits_count=commit_count, tz_offset_hours=a.tz_offset)
        overall = rubric_v6.score_v6(
            scored, profile, skill_library=lib_assessment, workflows=workflows,
            tz_offset_hours=a.tz_offset, strict_privacy=a.strict_privacy, include_hard_assets=True,
        )
        overall['models'] = base_stats['models']
        overall['execution_stats'] = next((d['raw_metrics'] for d in base_stats['sub_dimensions'] if d['code'] == 'X4'), {})
        if lib_assessment:
            overall['skills']['library'] = lib_assessment
        understanding = overall['understanding']
    else:
        overall = score_subset(scored, profile, commits_count=commit_count, tz_offset_hours=a.tz_offset)
        if lib_assessment:
            apply_skill_library(overall, lib_assessment, profile)
        rubric.apply(overall, scored, profile, a.strict_privacy)
        if workflows and workflows.get('score') is not None:
            dims = overall['sub_dimensions']
            x9 = next((d for d in dims if d['code'] == 'X9'), None)
            wf_score = workflows['score']
            wf_metrics = {
                'defined_total': workflows['defined_total'],
                'runs_total': workflows['runs_total'],
                'succeeded_total': workflows['succeeded_total'],
                'silent_runs': workflows['silent_runs'],
                'human_interventions': workflows['human_interventions'],
                'silent_rate': workflows['silent_rate'],
            }
            if x9 is not None:
                x9['score'] = round(wf_score * 0.7 + x9['score'] * 0.3, 1) if workflows['runs_total'] > 0 else round(wf_score * 0.5 + x9['score'] * 0.5, 1)
                x9['formula_summary'] = workflows['summary']
                x9['raw_metrics'] = {**(x9.get('raw_metrics') or {}), **wf_metrics}
            else:
                overall['pending'] = [p for p in overall.get('pending', []) if p.get('code') != 'X9']
                dims.append({
                    'code': 'X9', 'axis': 'X', 'name': '自动化', 'score': wf_score,
                    'weight': 0.0, 'formula_summary': workflows['summary'], 'raw_metrics': wf_metrics,
                })
                dims.sort(key=lambda d: (d['axis'] != 'Y', int(d['code'][1:])))
            b_weights = profile.get('behavior_weights')
            if b_weights:
                x_group = [d for d in dims if d['axis'] == 'X']
                reserved = next((d['weight'] for d in x_group if d['code'] == 'X5'), 0.0)
                total_w = sum(b_weights.get(d['code'], 0.08) for d in x_group if d['code'] != 'X5')
                if total_w > 0:
                    for d in x_group:
                        if d['code'] != 'X5':
                            d['weight'] = (1.0 - reserved) * b_weights.get(d['code'], 0.08) / total_w
                    overall['ai_proficiency'] = round(sum(d['score'] * d['weight'] for d in x_group), 1)
                    overall['composite'] = round(overall['think_intensity'] * 0.55 + overall['ai_proficiency'] * 0.45, 1)

    quadrant = assign_quadrant(overall['think_intensity'], overall['ai_proficiency'], len(scored), profile)

    # Multi-period evolution trajectory (disabled by default; enable explicitly via --trajectory)
    trajectory = None
    if a.trajectory:
        if use_v6:
            def _traj_score(ts, prof, commits_count=0, tz_offset_hours=8):
                return rubric_v6.score_v6(
                    ts, prof, skill_library=None, workflows=None,
                    tz_offset_hours=tz_offset_hours, strict_privacy=True, include_hard_assets=False,
                )
            trajectory = traj_mod.build_trajectory(
                scored, annotated, commits_by_day, since_str, until_str, profile,
                _traj_score, lambda *args, **kwargs: None, assign_quadrant, tz_offset=a.tz_offset, workflows=workflows,
            )
        else:
            trajectory = traj_mod.build_trajectory(
                scored, annotated, commits_by_day, since_str, until_str, profile,
                score_subset, rubric.apply, assign_quadrant, tz_offset=a.tz_offset, workflows=workflows,
            )

    # Per-Agent Dual-Axis Coordinates
    by_agent = defaultdict(list)
    for t in scored:
        by_agent[t.get('agent') or 'unknown'].append(t)
    agents_out = []
    for lab, ts_list in sorted(by_agent.items(), key=lambda x: -len(x[1])):
        if use_v6:
            ag_sc = rubric_v6.score_v6(
                ts_list, profile, skill_library=None, workflows=None,
                tz_offset_hours=a.tz_offset, strict_privacy=True, include_hard_assets=False,
            )
            ag_models = score_subset(ts_list, profile, commits_count=0, tz_offset_hours=a.tz_offset)['models']
        else:
            ag_sc = score_subset(ts_list, profile, commits_count=0, tz_offset_hours=a.tz_offset)
            rubric.apply(ag_sc, ts_list, profile, strict=True)
            ag_models = ag_sc['models']
        ag_q = assign_quadrant(ag_sc['think_intensity'], ag_sc['ai_proficiency'], len(ts_list), profile)
        agents_out.append({
            'label': lab,
            'name': agent_names.get(lab, lab),
            'valid_turns': len(ts_list),
            'think_intensity': ag_sc['think_intensity'],
            'ai_proficiency': ag_sc['ai_proficiency'],
            'composite': ag_sc['composite'],
            'rated_count': len(ag_sc['sub_dimensions']),
            'quadrant_id': ag_q['id'],
            'quadrant_label': ag_q['label'],
            'is_frontier': ag_q['is_frontier'],
            'skills_triggered': ag_sc['skills']['total_triggered'],
            'models_used': [m['model'] for m in ag_models['top'][:3]],
        })

    # Curated Evidence & Calibration Audit Items (privacy-safe)
    def _clean_quote(raw_text, limit=180):
        s = hyg.strip_ide_markers(raw_text or '')
        s = re.sub(r'```[a-zA-Z0-9_-]*\s*', '', s)
        s = re.sub(r'\n{2,}', '\n', s).strip()
        if len(s) > limit:
            return s[:limit].rstrip() + '…'
        return s

    def mk_ev(t, kind, tag, explanation):
        snippet = '[已启用严格隐私脱敏]' if a.strict_privacy else _clean_quote(t.get('user', ''), 180)
        proj = '[redacted]' if a.strict_privacy else t.get('_project', '')
        sk_list = (t.get('skills') or [])[:4]
        return {
            'id': t.get('tid') or hashlib.md5(snippet.encode('utf-8')).hexdigest()[:10],
            'kind': kind,
            'tag': tag,
            'agent': t.get('agent', ''),
            'project': proj,
            'date': t.get('_date') or (t.get('ts') or '')[:10],
            'delegation_mode': t.get('delegation_mode', ''),
            'hygiene': t.get('hygiene', 'valid'),
            'skills': sk_list,
            'skills_total': len(t.get('skills') or []),
            'model': t.get('model') or '',
            'quote': snippet,
            'explanation': explanation,
        }

    if use_v6:
        evidence = list(overall.get('evidence_v6') or [])
    else:
        evidence = []
        # 1. Top Contractual Delegation highlights
        contracts = sorted(
            [t for t in scored if t.get('delegation_mode') == 'contractual_delegation' and len(hyg.strip_ide_markers(t.get('user', ''))) >= 22],
            key=lambda x: (-len(x.get('skills') or []), -x.get('cog_score', 0)),
        )
        for t in contracts[:3]:
            sks = t.get('skills') or []
            if len(sks) > 3:
                sk = f"{'、'.join(sks[:3])} 等 {len(sks)} 项技能"
            elif sks:
                sk = '、'.join(sks)
            else:
                sk = '显式流程约束'
            evidence.append(mk_ev(t, 'contractual_delegation', '契约式授权（正向加分）', f'触发 {sk} 并带明确执行约束或验收要求，按正向授权计分，不判定为盲目放手。'))

        # 2. Top L4 / L3 Critical Thinking highlights
        l4s = sorted(
            [
                t for t in scored
                if t['level'] in ('L4', 'L3')
                and t.get('delegation_mode') == 'interactive_collab'
                and 35 <= len(hyg.strip_ide_markers(t.get('user', ''))) <= 260
                and not hyg.strip_ide_markers(t.get('user', '')).startswith(('/var/', '/tmp/', '/Users/', 'http://', 'https://'))
            ],
            key=lambda x: -x.get('cog_score', 0),
        )
        seen_ev_id = {e['id'] for e in evidence}
        for t in l4s:
            if t.get('tid') in seen_ev_id:
                continue
            evidence.append(mk_ev(t, 'highlight', f'{t["level"]} · 深度架构 / 实证核验', '在执行前主动界定边界或提出反幻觉核验，直接拉升思考强度 Y 轴。'))
            seen_ev_id.add(t.get('tid'))
            if sum(1 for e in evidence if e['kind'] == 'highlight') >= 3:
                break

        # 3. Genuine Blind Handover gaps
        blinds = [t for t in scored if t.get('delegation_mode') == 'blind_handover']
        for t in blinds[:2]:
            evidence.append(mk_ev(t, 'gap', '疑似直接放权', '未检测到技能调用、前置约束或事后验收记录，属于疑似直接放权样本。'))

    # Excluded Infra Retry / Probe samples (proving noise cleanup transparency!)
    dropped = [t for t in annotated if t['hygiene'] in ('infra_retry', 'probe_noise') and len(hyg.strip_ide_markers(t.get('user', ''))) >= 2]
    for t in dropped[:2]:
        lbl = '已剔除 · 网络/中断重试' if t['hygiene'] == 'infra_retry' else '已剔除 · 连通性探针'
        evidence.append(mk_ev(t, 'excluded', lbl, '卫生管道已自动将其移出分母，不拉低任何维度得分。'))

    recs = build_recommendations(
        overall, overall['sub_dimensions'], hygiene_sum, gap_days, profile,
        models=overall.get('models'), understanding=understanding,
    )
    active_days = sum(1 for d in daily_out if d['total'] > 0)

    outcomes_list = rubric.outcomes(scored)
    if workflows and workflows.get('runs_total', 0) > 0:
        sr = f"{workflows['silent_rate']}%" if workflows.get('silent_rate') is not None else '—'
        outcomes_list.insert(0, {
            'code': 'attention',
            'name': '工作流接管与注意力释放',
            'status': 'measured',
            'note': (
                f"本机自动化资产 {workflows['defined_total']} 项，周期内实跑 {workflows['runs_total']} 次，"
                f"成功 {workflows['succeeded_total']} 次；其中 {workflows['silent_runs']} 次静默完成"
                f"（免打扰率 {sr}，人工仅介入 {workflows['human_interventions']} 次）。"
            ),
            'observation': f"覆盖 {workflows['active_days']} 个活跃日，源自本机只读执行日志（非对话自述）。",
        })

    payload = {
        'schema_version': '5.0',
        'generated_at': datetime.now(tz).strftime('%Y-%m-%d %H:%M'),
        'device_id': manifest.get('device_id') or hashlib.sha256(socket.gethostname().encode('utf-8')).hexdigest()[:12],
        'user_alias': a.user_alias,
        'strict_privacy': bool(a.strict_privacy),
        'role_profile': {'id': profile['id'], 'name': profile['name'],
                         'quadrant_thresholds': profile['quadrant_thresholds']},
        'window': {
            'since': since_str,
            'until': until_str,
            'days': total_days,
            'active_days': active_days,
            'cross_device_gap_days': gap_days,
            'commits_total': commit_count,
        },
        'hygiene': hygiene_sum,
        'axes': {
            'think_intensity': overall['think_intensity'],
            'ai_proficiency': overall['ai_proficiency'],
            'composite': overall['composite'],
        },
        'quadrant': quadrant,
        'trajectory': trajectory,
        'workflows': workflows,
        'understanding': understanding,
        'sub_dimensions': overall['sub_dimensions'],
        'rubric_version': '6.0' if use_v6 else ('5.1' if profile.get('behavior_weights') else '5.0'),
        'pending': overall.get('pending', []),
        'outcomes': outcomes_list,
        'scored_turns': len(scored),
        'execution_stats': overall.get('execution_stats', {}),
        'agents': agents_out,
        'models': overall['models'],
        'skills': overall['skills'],
        'daily': daily_out,
        'weekly': weekly_out,
        'hourly': hourly_out,
        'evidence': evidence,
        'recommendations': recs,
    }

    out_path = Path(a.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2))
    print(f'Payload written: {out_path}')
    print(f'  Hygiene: raw={hygiene_sum["raw_turns"]} -> valid={hygiene_sum["valid_turns"]} '
          f'(infra_retry=-{hygiene_sum["dropped_infra_retry"]}, probe=-{hygiene_sum["dropped_probe_noise"]}, dup=-{hygiene_sum["dropped_cross_client_dup"]})')
    print(f'  Delegation: contractual={hygiene_sum["contractual_delegation_turns"]}, collab={hygiene_sum["interactive_collab_turns"]}, blind={hygiene_sum["blind_handover_turns"]}')
    print(f'  Axes: Y(Think Intensity)={overall["think_intensity"]} | X(AI Proficiency)={overall["ai_proficiency"]} | Composite={overall["composite"]}')
    print(f'  Quadrant: {quadrant["label"]} (Frontier={quadrant["is_frontier"]}) | Cross-device gap days={len(gap_days)}')
    for ag in agents_out:
        print(f'    [{ag["label"]:11s}] n={ag["valid_turns"]:4d}  Y={ag["think_intensity"]:5.1f}  X={ag["ai_proficiency"]:5.1f}  -> {ag["quadrant_label"]}')


if __name__ == '__main__':
    main()
