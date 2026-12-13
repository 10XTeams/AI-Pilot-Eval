#!/usr/bin/env python3
"""Time-sliced evolution trajectory (M1 -> M2 -> M3) & 4-stage AI adoption classifier.

Models the practical adoption arc users experience with AI:
  1. 尝鲜 (fresh)       — short queries, low critique, no rules/workflows yet
  2. 怀疑 (skeptical)   — testing AI on real work, rising pushback/abandonment, low delegation
  3. 痛苦 (friction)    — high effort & repeated corrections/micro-babysitting without sedimentation
  4. 破局 (breakthrough) — sustained depth + rule/skill/workflow leverage + long autonomous runs
"""
import re
from collections import Counter
from datetime import date, timedelta

REWORK_RE = re.compile(
    r'你.{0,10}(?:错了|弄错|搞错|做错|误解|理解错|漏了)|还是.{0,12}(?:不对|不行|报错|没有|错误|不正常|没好)|'
    r'不是.{1,25}而是|我说的是|我的意思是|我指的是|重新.{0,8}(?:检查|核对|修改)|又错了|怎么又|'
    r'\b(?:you misunderstood|still broken|wrong again|i meant)\b',
    re.I,
)
CRITIQUE_RE = re.compile(
    r'瞎编|验证过|确认一下|核对|有意义吗|为什么.{0,12}(?:这么|这样|要|会|不)|太丑|AI味|不对|问题不小|'
    r'正确答案|你确定|靠谱吗|质疑|合理吗|矛盾|证据|\b(?:did you verify|hallucinat|disagree|prove)\b',
    re.I,
)

STAGES = {
    'fresh': ('尝鲜期', '以单轮问答和简单尝试为主，还未遇到复杂边界，也尚未沉淀规则或流程。'),
    'skeptical': ('怀疑期', '开始拿真实业务考 AI，质疑和中途打断增多，但还没找到稳定约束它的方法。'),
    'friction': ('痛苦期', '投入不小但反复拉扯纠偏、注意力被高频切碎，踩过的坑还没沉淀成流程。'),
    'breakthrough': ('破局期', '把约束沉淀成技能或工作流，靠事前定边界 + 长任务托管 + 事后核验放大产出。'),
}


def _slice_windows(since_str, until_str):
    """Partition [since, until] into rich chronological windows for trajectory playback.

    Produces ~8-12 slices over a 90-day span (~7-9 days each), ~5-7 over 30-50d,
    and 3-4 over 14-29d so evolution trajectories show real motion rather than 2-3 coarse dots.
    """
    d0 = date.fromisoformat(since_str)
    d1 = date.fromisoformat(until_str)
    total = (d1 - d0).days + 1
    if total < 10:
        return [('第 1 阶段', since_str, until_str)]
    if total >= 60:
        n_slices = min(12, max(8, round(total / 8)))
    elif total >= 30:
        n_slices = min(8, max(5, round(total / 6)))
    else:
        n_slices = min(5, max(3, round(total / 5)))
    step = total / n_slices
    out = []
    for i in range(n_slices):
        s = d0 + timedelta(days=int(round(i * step)))
        e = d0 + timedelta(days=int(round((i + 1) * step)) - 1) if i < n_slices - 1 else d1
        if s <= e:
            out.append((f'第 {i + 1} 期', s.isoformat(), e.isoformat()))
    return out


def classify_stage(y_score, x_score, metrics, prev_metrics=None, workflow_active=False):
    """Classify a single period into fresh | skeptical | friction | breakthrough."""
    rework = metrics['rework_rate']
    critique = metrics['critique_rate']
    delegation = metrics['delegation_rate']
    long_run = metrics['long_run_rate']
    l34 = metrics['l34_rate']
    l1 = metrics['l1_rate']
    interrupt = metrics['interrupt_rate']

    # 4. Breakthrough: strong depth + strong proficiency OR clear sedimentation/workflow + long autonomous runs
    sedimented = delegation >= 0.08 or workflow_active
    if (y_score >= 70 and x_score >= 70 and sedimented) or (
        y_score >= 65 and x_score >= 65 and long_run >= 0.35 and delegation >= 0.06 and rework <= 0.16
    ) or (
        y_score >= 60 and x_score >= 72 and (sedimented or long_run >= 0.35) and rework <= 0.14
    ):
        return 'breakthrough'

    # 3. Friction (痛苦期): high rework/babysitting OR high micro-chatter + high effort without sedimentation
    if (rework >= 0.14 and not (delegation >= 0.10 and long_run >= 0.40)) or (
        l34 >= 0.20 and l1 >= 0.36 and delegation < 0.06
    ) or (
        prev_metrics is not None and rework > prev_metrics['rework_rate'] + 0.04 and x_score < 68
    ):
        return 'friction'

    # 2. Skeptical (怀疑期): questioning/pushback or interruptions rising, or mid-level adoption not yet sedimented
    if critique >= 0.07 or interrupt >= 0.06 or (l34 >= 0.18 and x_score < 60) or y_score >= 60 or x_score >= 60:
        return 'skeptical'

    # 1. Fresh (尝鲜期): lightweight exploration, low critique, low rework, low workflow
    return 'fresh'


def compute_period_metrics(turns, raw_turns_in_period=None):
    n = max(1, len(turns))
    rework = sum(1 for t in turns if REWORK_RE.search(t.get('user') or ''))
    critique = sum(1 for t in turns if CRITIQUE_RE.search(t.get('user') or ''))
    delegation = sum(1 for t in turns if t.get('delegation_mode') == 'contractual_delegation')
    l34 = sum(1 for t in turns if t.get('level') in ('L3', 'L4'))
    l1 = sum(1 for t in turns if t.get('level') == 'L1')
    durs = [t['duration_sec'] for t in turns if isinstance(t.get('duration_sec'), (int, float)) and t['duration_sec'] > 0]
    long_runs = sum(1 for d in durs if d >= 60)
    raw_pool = raw_turns_in_period if raw_turns_in_period is not None else turns
    interrupts = sum(1 for t in raw_pool if t.get('interrupted'))
    return {
        'rework_rate': round(rework / n, 3),
        'critique_rate': round(critique / n, 3),
        'delegation_rate': round(delegation / n, 3),
        'l34_rate': round(l34 / n, 3),
        'l1_rate': round(l1 / n, 3),
        'long_run_rate': round(long_runs / max(1, len(durs)), 3) if durs else 0.0,
        'interrupt_rate': round(interrupts / max(1, len(raw_pool)), 3),
    }


def build_trajectory(
    scored_turns,
    annotated_turns,
    commits_by_day,
    since_str,
    until_str,
    profile,
    score_fn,
    apply_rubric_fn,
    assign_quadrant_fn,
    tz_offset=8,
    workflows=None,
):
    """Build multi-period trajectory points on the 4-quadrant map + adoption stage diagnosis."""
    windows = _slice_windows(since_str, until_str)
    wf_active = bool(workflows and (workflows.get('succeeded_total', 0) >= 5 or workflows.get('defined_total', 0) >= 3))

    points = []
    prev_m = None
    for idx, (label, s_date, e_date) in enumerate(windows):
        sub_scored = [t for t in scored_turns if s_date <= (t.get('_date') or '') <= e_date]
        if len(sub_scored) < 8:
            continue
        sub_raw = [t for t in annotated_turns if s_date <= (t.get('_date') or (t.get('ts') or '')[:10]) <= e_date]
        p_commits = sum(c for d, c in commits_by_day.items() if s_date <= d <= e_date)

        sc = score_fn(sub_scored, profile, commits_count=p_commits, tz_offset_hours=tz_offset)
        apply_rubric_fn(sc, sub_scored, profile, strict=True)
        q = assign_quadrant_fn(sc['think_intensity'], sc['ai_proficiency'], len(sub_scored), profile)
        pm = compute_period_metrics(sub_scored, sub_raw)
        # Only credit active workflows in periods where they are plausibly active (latest or if defined broadly)
        period_wf = wf_active and (idx == len(windows) - 1 or len(windows) == 1 or pm['delegation_rate'] >= 0.07)
        stage_id = classify_stage(sc['think_intensity'], sc['ai_proficiency'], pm, prev_m, workflow_active=period_wf)
        stage_name, _ = STAGES[stage_id]

        points.append({
            'id': f'P{len(points) + 1}',
            'name': f'第 {len(points) + 1} 期',
            'range': f'{s_date[5:]}–{e_date[5:]}',
            'since': s_date,
            'until': e_date,
            'valid_turns': len(sub_scored),
            'commits': p_commits,
            'think_intensity': sc['think_intensity'],
            'ai_proficiency': sc['ai_proficiency'],
            'composite': sc['composite'],
            'quadrant_id': q['id'],
            'quadrant_label': q['label'],
            'stage': stage_id,
            'stage_label': stage_name,
            'metrics': pm,
        })
        prev_m = pm

    if not points:
        return None

    first, last = points[0], points[-1]
    dy = round(last['think_intensity'] - first['think_intensity'], 1)
    dx = round(last['ai_proficiency'] - first['ai_proficiency'], 1)
    d_rework = round((last['metrics']['rework_rate'] - first['metrics']['rework_rate']) * 100, 1)
    d_long = round((last['metrics']['long_run_rate'] - first['metrics']['long_run_rate']) * 100, 1)

    cur_stage = last['stage']
    cur_label, cur_desc = STAGES[cur_stage]
    stage_path = [p['stage_label'] for p in points]
    if len(points) >= 2:
        y_lbl, x_lbl = ('理解把关', 'AI 杠杆') if profile.get('rubric_version') == '6.0' else ('思考', '熟练')
        trend_str = f'{y_lbl} {dy:+.1f}、{x_lbl} {dx:+.1f}'
        if d_rework < -1.0:
            trend_str += f'，纠偏返工率下降 {abs(d_rework):.1f}%'
        elif d_rework > 1.5:
            trend_str += f'，近期纠偏摩擦上升 {d_rework:.1f}%'
        summary = f'共 {len(points)} 个时段（{first["range"]} → {last["range"]}）：{trend_str}。当前处于「{cur_label}」— {cur_desc}'
    else:
        summary = f'当前处于「{cur_label}」— {cur_desc}'

    return {
        'current_stage': cur_stage,
        'stage_label': cur_label,
        'stage_description': cur_desc,
        'stage_path': stage_path,
        'summary': summary,
        'delta': {
            'think_intensity': dy,
            'ai_proficiency': dx,
            'rework_pct': d_rework,
            'long_run_pct': d_long,
        },
        'points': points,
    }
