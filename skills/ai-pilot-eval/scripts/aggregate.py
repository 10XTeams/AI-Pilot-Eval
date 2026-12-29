#!/usr/bin/env python3
"""Aggregate rater results into summary.json.

Computes the five dimensions (weighted by demand: 低1 中2 高3), the total out of 100
(fixed budgets per group 低 1 : 中 2 : 高 3), attitudes, the reliance spectrum per task group, per-project scores, evidence cases, and — when a re-rating
file is given — inter-rater agreement. Several --results dirs can be merged (e.g. one
per machine).

When the raters also scored AI Proficiency (rubric-y.md), adds `y`: six dimensions weighted like X
(低1 中2 高3), the measured parts of Y3–Y6 (Y4/Y5 from ymeasure.py, Y3 from the workbench and tool use, Y6 from the
user's own tools marked by tools.py), the tool-use table for the report, a total out of 100 with its level,
weak spots, scores per work type and the cross-axis check (were amplified outputs looked at, X ③).
The two axes are never added together.

With --manifest, adds `tokens`: token use of the rated turns, read from the `usage` the extractors write next to
each project's turns (per local day and model, per agent, per task group, top problems and projects). Shown only.

Usage: aggregate.py --results DIR [--results DIR2 …] --out summary.json
                    [--rerate rerate.result.json] [--manifest manifest.json …]
                    [--ymeasure ymeasure.json …] [--workbench workbench.json] [--own-tools own_tools.json]
"""
import argparse
import importlib.util
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from math import log, log2
from pathlib import Path

RUBRIC_VERSION = '5.0'
MIN_N = 3  # a dimension needs at least this many problems to count toward the total
W = {'低': 1, '中': 2, '高': 3}
# the total is a weighted sum: each group owns a fixed share of 100 in proportion to W
BUDGET = {'低探索性': 100 / 6, '中探索性': 200 / 6, '高探索性': 300 / 6}
V = {'U': 1.0, 'F': 0.6, 'N': 0.0}
ST = ['①', '②', '③', '④', '⑤']
DIM = {'①': '意图清晰', '②': '独立判断', '③': '验证', '④': '理解', '⑤': '担当与标准'}
FEATURES = ['不确定性', '主干决定数', '后果', '新颖度', '冲突']
ATT = {'T1': '求真', 'T2': '开放', 'T3': '好奇', 'T4': '独立', 'T5': '审慎'}
# AI Proficiency (Y axis), docs/Y轴-AI熟练度.md section 7
YD = ['Y1', 'Y2', 'Y3', 'Y4', 'Y5', 'Y6']
YW = {'Y1': 10, 'Y2': 20, 'Y3': 10, 'Y4': 15, 'Y5': 25, 'Y6': 20}   # Y2.0: long runs weigh more
Y_RUBRIC_VERSION = 'Y2.2'   # bump with YMIX or the reference points, so old and new Y scores stay distinguishable
YREFS_DATE = '2026-12-28'     # must match ymeasure.REFS['date']; older ymeasure.json files carry the old reference points
Y_MIDHIGH = {'Y5'}         # dimensions scored on medium/high-demand problems only (long runs: its measurement is too)
YMIX2 = 0.5                # Y2 = 0.5 × behaviour + 0.5 × measured context load (context_measure), Y2.1
Y2_HIGH_OK = 0.10          # share of instructions served at >= 60 % of the context window that still earns all of the load part
Y2_HIGH_BAD = 0.40         # ... at or above this share the load part is 0, and Y2 is capped at Y2_CAP ("often")
Y2_CAP = 0.5               # = a raw 3: Y2's ceiling when the context often runs above 60 %
Y2_LOAD_W = 0.7            # measured Y2 = 0.7 × load + 0.3 × handling (share of high-load runs the user ended)
Y2_MIN_TURNS = 30          # fewer instructions with a context reading: no measured part
Y2_MIN_EPISODES = 3        # fewer high-load runs that ended one way or the other: handling is left out
YMIX3 = 0.5                # Y3 = 0.5 × behaviour + 0.5 × measured tool set-up and use (tool_measure)
Y3_TRIGGER_FULL = 0.20     # share of medium/high problems that used a skill, MCP or subagent that earns the full trigger part
Y3_MIN_PROBLEMS = 10       # fewer medium/high problems: the trigger part is left out
YMIX = 0.3                 # Y4/Y5 = 0.3 × behaviour + 0.7 × measured (measured-first; behaviour only when the logs are too thin)
YMIX6 = 0.5                # Y6 = 0.5 × behaviour + 0.5 × measured own tools (own_measure), when tools.py ran
Y6_BUILT_FULL = 3          # distinct own tools used in the period that earn all of the "built" half (log scale: 1 -> 0.5)
Y6_USE_FULL = 0.20         # share of medium/high problems that used an own tool that earns all of the "use" half
Y6_MIN_PROBLEMS = 10       # fewer medium/high problems: the use half is left out
LONG_BASIS = ('充分', '部分', '简单')
SIMPLE_MAX_TURNS = 20      # a project with fewer instructions than this in the period is simple: no rules file expected
SIMPLE_MIN_SESSIONS = 3    # ... or with fewer conversations (no context to rebuild), or with no medium/high problem   # how well a /goal or /loop input states its basis (rubric.md); 简单 runs leave Y5's measure
Y_MIN_DIMS = 4             # fewer covered dimensions: no Y total
Y5_MIN_EPISODES = 10
Y5_P90_W = 0.5             # measured Y5 = 0.5 × P90 + 0.5 × P50 of run length, both weighted by time (Y2.2)
Y5_DROP_LONGEST = 1        # the longest run is left out first: a long run has to happen twice to count
Y4_MIN_MINUTES = 60
YLEVELS = [(80, 'L4'), (60, 'L3'), (40, 'L2'), (0, 'L1')]
AT_EDGES = [45, 120, 300, 900, 3600]   # seconds: buckets of the run-length distribution shown in the report
WORK = ['开发', '设计', '研究', '日常']


def stage_val(p, s):
    if s in ('②', '④') and p['demand']['level'] == '高':
        pt = [V[x[s]] for x in p.get('per_trunk', []) if x.get(s) in V]
        if pt:
            return sum(pt) / len(pt)
    v = p['stages'].get(s, {}).get('v')
    return V.get(v)


def dims(ps):
    out = {}
    for s in ST:
        num = den = 0.0; n = 0
        for p in ps:
            val = stage_val(p, s)
            if val is None:
                continue
            k = 0.5 if p['stages'][s].get('shared') else 1.0
            w = W[p['demand']['level']] * k
            num += w * val; den += w; n += 1
        out[DIM[s]] = {'score': round(num / den * 10, 1) if den else None, 'n': n}
    return out


def perf(d):
    """How well a group did, 0–1: mean of its dimensions with at least MIN_N problems; None if none qualify."""
    xs = [v['score'] for v in d.values() if v['score'] is not None and v['n'] >= MIN_N]
    return sum(xs) / len(xs) / 10 if xs else None


def perf_low(d):
    """Routine tasks are scored on clear intent only: once the goal is stated, letting go is right,
    so ② and ④ (often N there because the user delegated) must not pull the score down."""
    v = d['意图清晰']
    return v['score'] / 10 if v['score'] is not None and v['n'] >= MIN_N else None


def yval(p, k):
    if k in Y_MIDHIGH and p['demand']['level'] == '低':
        return None
    v = ((p.get('y') or {}).get(k) or {}).get('v')
    return (v - 1) / 4 if isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 5 else None


def ydims(ps):
    out = {}
    for k in YD:
        num = den = raw = 0.0; n = 0
        for p in ps:
            v = yval(p, k)
            if v is None:
                continue
            w = W[p['demand']['level']]
            num += w * v; den += w; raw += w * (v * 4 + 1); n += 1
        out[k] = {'behavior': round(num / den, 3) if den else None, 'mean': round(raw / den, 2) if den else None, 'n': n}
    return out


def clip(x):
    return max(0.0, min(1.0, x))


def pct(xs, q):
    xs = sorted(xs)
    k = (len(xs) - 1) * q
    f = int(k)
    return xs[f] + (xs[min(f + 1, len(xs) - 1)] - xs[f]) * (k - f)


def wpct(xs, q):
    """Percentile weighted by the values themselves: the run length at which runs that long or shorter add up to
    q of all the time. Many short discussion turns barely move it."""
    xs = sorted(xs)
    need, acc = q * sum(xs), 0
    for x in xs:
        acc += x
        if acc >= need - 1e-9:
            return x


def merge_measure(ms):
    """Several ymeasure.json files (one per machine) into one."""
    if not ms:
        return None
    s = lambda k: sum(m.get(k) or 0 for m in ms)
    am, sm, lm = s('active_minutes'), s('streams_minutes'), s('lines_minutes')
    ait, aip = s('ai_hours'), s('ai_hours_present')
    ith = sum((m.get('it') or {}).get('sum_h') or 0 for m in ms)
    big = max(ms, key=lambda m: m.get('active_minutes') or 0)
    turns = {}
    for m in ms:
        turns.update(m.get('turns') or {})
    cs = [m['context'] for m in ms if m.get('context')]
    ctx = None
    if cs:
        ctx = {k: cs[0][k] for k in ('high_pct', 'very_pct')}
        for k in ('turns', 'high', 'very', 'auto_compact', 'compact', 'clear'):
            ctx[k] = sum(x.get(k) or 0 for x in cs)
        ctx['episodes'] = {k: sum((x.get('episodes') or {}).get(k) or 0 for x in cs) for k in ('handled', 'auto', 'ended', 'other')}
        big_c = max(cs, key=lambda x: x.get('turns') or 0)
        ctx['p50'], ctx['p90'] = big_c.get('p50'), big_c.get('p90')
    js, journey = [m['journey'] for m in ms if m.get('journey')], None
    if len(js) == len(ms):          # a machine measured without it would make the totals too low
        sk = Counter()
        for j in js:
            sk.update(j.get('skills') or {})
        days = sorted({x for j in js for x in j.get('days') or []})
        journey = {'skill_runs': sum(sk.values()), 'skill_kinds': len(sk), 'longest_s': max(j.get('longest_s') or 0 for j in js),
                   'active_days': len(days), 'days': days, 'first_day': days[0] if days else None, 'last_day': days[-1] if days else None}
    return {'journey': journey, 'sessions': s('sessions'), 'subagent_runs': s('subagent_runs'), 'present_hours': round(s('present_hours'), 1),
            'active_minutes': am, 'fo_obs': round(s('active_sum') / am, 3) if am else None,
            'streams': round(s('streams_sum') / sm, 3) if sm else None,
            'lines': round(s('lines_sum') / lm, 3) if lm else None, 'lines_minutes': lm,
            'lines_scope': 'all' if all(m.get('lines_scope') == 'all' for m in ms) else None,
            'concurrency': big.get('concurrency'), 'idle_share': big.get('idle_share'),
            'ai_hours': round(ait, 1), 'ai_hours_present': round(aip, 1),
            'away_share': round(1 - aip / ait, 3) if ait else None,
            'it': big.get('it'), 'fo_pred': round((aip + ith) / ith, 2) if ith else None,
            'queue_wait': big.get('queue_wait'), 'params': big.get('params'), 'turns': turns, 'context': ctx}


def at_dist(turns, tmap, level):
    """Run length per instruction, bucketed: all instructions with AI work, and the ones Y5 counts
    (uncorrected, in 中/高 problems). Shown only; the time includes commands and tests the AI waited on."""
    alls, y5 = [], []
    for tid, v in turns.items():
        alls.append(v[0])
        if not v[1] and any(level.get(pid) in ('中', '高') for pid in tmap.get(tid, [])):
            y5.append(v[0])
    if not alls:
        return None
    lo = [0] + AT_EDGES
    hi = AT_EDGES + [None]
    inb = lambda x, a, b: x >= a and (b is None or x < b)
    tot = sum(alls)
    return {'edges': AT_EDGES, 'n': len(alls), 'n_y5': len(y5), 'sum_h': round(tot / 3600, 1),
            'p50_s': round(pct(alls, .5)), 'p90_s': round(pct(alls, .9)),
            'buckets': [{'lo': a, 'hi': b, 'n': sum(inb(x, a, b) for x in alls),
                         'n_y5': sum(inb(x, a, b) for x in y5),
                         'time_share': round(sum(x for x in alls if inb(x, a, b)) / tot, 3) if tot else 0}
                        for a, b in zip(lo, hi)]}


def tool_use(manifest_paths):
    """Per instruction (tid): did it use a skill, an MCP server, a subagent? Read from the project files next to each
    manifest (the `y.tools`, `skills` and `actions` the extractors keep)."""
    out = {}
    for mp in manifest_paths:
        mp = Path(mp)
        m = json.loads(mp.read_text())
        for p in (m.get('projects') or {}).values():
            f = mp.parent / p['file']
            if not f.exists():
                continue
            for t in json.loads(f.read_text()).get('turns') or []:
                tools = (t.get('y') or {}).get('tools') or {}
                acts = t.get('actions') or []
                out[t['tid']] = (bool(t.get('skills')) or 'Skill' in tools,
                                 any(k.startswith('mcp:') for k in tools),
                                 'Agent' in tools or 'Task' in tools or any(str(a).startswith('subagent:') for a in acts))
    return out


def tools_mod():
    spec = importlib.util.spec_from_file_location('ti_tools_ag', Path(__file__).with_name('tools.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def turn_tools(manifest_paths):
    """Per instruction (tid): every tool it used as (kind, name), the user's own tools among them (`own`, set by
    tools.py) and the start of the user's words (to tell user-triggered from AI-triggered)."""
    tm, out = tools_mod(), {}
    for mp in manifest_paths:
        mp = Path(mp)
        m = json.loads(mp.read_text())
        for p in (m.get('projects') or {}).values():
            f = mp.parent / p['file']
            if f.exists():
                for t in json.loads(f.read_text()).get('turns') or []:
                    out[t['tid']] = {'used': tm.used_in(t), 'own': set(t.get('own') or []), 'user': (t.get('user') or '')[:300]}
    return out


def own_measure(problems, tmap, tt):
    """Measured part of Y6: half built (distinct own tools used in the rated turns, log scale), half use (share of
    medium/high problems that used one; Y6_USE_FULL or more earns all of it)."""
    names = {n for tid in tmap for n in (tt.get(tid) or {}).get('own', ())}
    built = clip(log2(len(names) + 1) / log2(Y6_BUILT_FULL + 1))
    base = [p for p in problems if p['demand']['level'] in ('中', '高')]
    by_pid = defaultdict(bool)
    for tid, pids in tmap.items():
        if (tt.get(tid) or {}).get('own'):
            for pid in pids:
                by_pid[pid] = True
    use = None
    if len(base) >= Y6_MIN_PROBLEMS:
        hit = sum(by_pid[p['id']] for p in base)
        use = {'base': len(base), 'used': hit, 'share': round(hit / len(base), 3), 'full_at': Y6_USE_FULL,
               'score': round(clip(hit / len(base) / Y6_USE_FULL), 3)}
    xs = [built] + ([use['score']] if use else [])
    return {'names': sorted(names), 'built': {'n': len(names), 'full_at': Y6_BUILT_FULL, 'score': round(built, 3)},
            'use': use, 'score': round(sum(xs) / len(xs), 3)}


def tool_usage(problems, tmap, tt, own_rows, wb):
    """The report's tool page: per plugin / skill / subagent / MCP server, how many problems used it, how many of
    them were medium/high, who triggered it, and the ③ / ⑤ verdicts on those problems; plus tools set up but unused."""
    tm = tools_mod()
    lvl = {p['id']: p['demand']['level'] for p in problems}
    pv = {p['id']: p for p in problems}
    own_of = {(r['kind'], r['name']): r for r in own_rows or []}
    rows = {}
    for tid, pids in tmap.items():
        t = tt.get(tid)
        if not t:
            continue
        low = t['user'].lower()
        for kind, name in t['used']:
            key = tm.row_of(kind, name)
            r = rows.setdefault(key, {'pids': set(), 'turns': 0, 'by_user': 0, 'own': False, 'items': set()})
            r['pids'].update(pids); r['turns'] += 1; r['items'].add(name)
            short = name.split(':')[-1].lower()
            r['by_user'] += low.startswith('/' + name.lower()) or (len(short) > 3 and short in low)
            r['own'] = r['own'] or name in t['own']
    out = []
    for (kind, name), r in sorted(rows.items(), key=lambda x: -len(x[1]['pids'])):
        mh = [pid for pid in r['pids'] if lvl.get(pid) in ('中', '高')]
        v3 = Counter(pv[pid]['stages'].get('③', {}).get('v') for pid in mh)
        v5 = Counter(pv[pid]['stages'].get('⑤', {}).get('v') for pid in mh)
        o = own_of.get((kind, name))
        out.append({'kind': kind, 'name': name, 'items': len(r['items']), 'problems': len(r['pids']), 'mid_high': len(mh),
                    'turns': r['turns'], 'by_user': r['by_user'], 'by_ai': r['turns'] - r['by_user'],
                    'own': bool(r['own'] or (o or {}).get('own')), 'source': (o or {}).get('source'),
                    'v3': {k: v3[k] for k in 'UFN' if v3[k]}, 'v5': {k: v5[k] for k in 'UFN' if v5[k]}})
    unused = []
    if wb:
        u, used = wb.get('user') or {}, {k for k in rows}
        for pl in u.get('plugins') or []:
            if ('plugin', pl.get('name')) not in used:
                unused.append({'kind': 'plugin', 'name': pl.get('name'), 'own': bool(pl.get('local'))})
        for kind, field in (('skill', 'skills'), ('agent', 'agents'), ('mcp', 'mcp_servers')):
            for n in sorted(set(u.get(field) or []) | {x for p in (wb.get('projects') or {}).values() for x in (p.get(field) or [])}):
                if (kind, n) not in used and not str(n).startswith('plugin_'):
                    unused.append({'kind': kind, 'name': n, 'own': False})
    return {'rows': out, 'unused': unused}


def long_runs(problems, ym):
    """/goal and /loop runs by how well their input states its basis, with the AI's run time (ymeasure)."""
    turns = (ym or {}).get('turns') or {}
    out = {b: {'n': 0, 'secs': 0} for b in LONG_BASIS}
    for p in problems:
        for lr in p.get('long_runs') or []:
            b = lr.get('basis')
            if b in out:
                out[b]['n'] += 1
                out[b]['secs'] += (turns.get(lr.get('tid')) or [0])[0] or 0
    return out if any(v['n'] for v in out.values()) else None


def project_stats(manifest_paths):
    """Instructions and conversations per project in the period, from the manifests."""
    out = {}
    for mp in manifest_paths:
        for name, p in (json.loads(Path(mp).read_text()).get('projects') or {}).items():
            out[name] = {'turns': p.get('turns', 0), 'sessions': len(p.get('sessions') or {})}
    return out


def simple_projects(problems, tmap, stats):
    """Projects that need no rules file: fewer than SIMPLE_MAX_TURNS instructions, fewer than SIMPLE_MIN_SESSIONS
    conversations, or rated problems that are all low-demand. {name: reason}"""
    lvl = {p['id']: p['demand']['level'] for p in problems}
    seen = defaultdict(set)
    for tid, pids in tmap.items():
        for pid in pids:
            if pid in lvl:
                seen[tid.rsplit('#', 1)[0]].add(lvl[pid])
    out = {}
    for name, st in (stats or {}).items():
        if st['turns'] < SIMPLE_MAX_TURNS:
            out[name] = 'turns'
        elif st['sessions'] < SIMPLE_MIN_SESSIONS:
            out[name] = 'sessions'
        elif seen.get(name) and not seen[name] & {'中', '高'}:
            out[name] = 'low_only'
    return out


def tool_measure(problems, tmap, uses, wb, stats=None):
    """Measured part of Y3: half set-up (skills, subagents and MCP servers configured; share of projects with an
    instruction file such as CLAUDE.md / AGENTS.md), half use (share of medium/high problems where a skill, MCP server
    or subagent was used; Y3_TRIGGER_FULL or more earns all of it). None when neither can be judged."""
    setup = None
    if wb:
        u, P = wb.get('user') or {}, wb.get('projects') or {}
        plug = u.get('plugins') or []
        n_sk = len(u.get('skills') or []) + sum(len(x.get('skills') or []) for x in P.values()) + sum(x.get('skills') or 0 for x in plug)
        n_ag = len(u.get('agents') or []) + sum(len(x.get('agents') or []) for x in P.values()) + sum(x.get('agents') or 0 for x in plug)
        n_mcp = len(set(u.get('mcp_servers') or []) | {s for x in P.values() for s in (x.get('mcp_servers') or [])}) + sum(x.get('mcp') or 0 for x in plug)
        simple = simple_projects(problems, tmap, stats)
        PN = {k: x for k, x in P.items() if k not in simple}      # rules files are expected on non-simple projects only
        with_rules = sorted(k for k, x in PN.items() if x.get('instruction_files'))
        rules = len(with_rules) / len(PN) if PN else None
        parts = [1.0 if n_sk else 0.0, 1.0 if n_ag else 0.0, 1.0 if n_mcp else 0.0] + ([rules] if rules is not None else [])
        rule_names = sorted({Path(str(f.get('path') if isinstance(f, dict) else f)).name for x in P.values()
                             for f in (x.get('instruction_files') or [])} - {''})
        setup = {'skills': n_sk, 'agents': n_ag, 'mcp': n_mcp, 'projects': len(PN), 'with_rules': len(with_rules), 'rule_names': rule_names,
                 'without_rules': sorted(k for k in PN if k not in with_rules), 'rules_share': None if rules is None else round(rules, 3),
                 'simple': {k: v for k, v in sorted(simple.items()) if k in P}, 'simple_rule': [SIMPLE_MAX_TURNS, SIMPLE_MIN_SESSIONS],
                 'score': round(sum(parts) / len(parts), 3)}
    base = [p for p in problems if p['demand']['level'] in ('中', '高')]
    by_pid = defaultdict(lambda: [False, False, False])
    for tid, pids in tmap.items():
        f = uses.get(tid)
        if not f:
            continue
        for pid in pids:
            by_pid[pid] = [a or b for a, b in zip(by_pid[pid], f)]
    trig = None
    if uses and len(base) >= Y3_MIN_PROBLEMS:
        hit = [p for p in base if any(by_pid[p['id']])]
        share = len(hit) / len(base)
        trig = {'base': len(base), 'used': len(hit), 'share': round(share, 3),
                'skill': sum(by_pid[p['id']][0] for p in base), 'mcp': sum(by_pid[p['id']][1] for p in base),
                'agent': sum(by_pid[p['id']][2] for p in base), 'full_at': Y3_TRIGGER_FULL,
                'score': round(clip(share / Y3_TRIGGER_FULL), 3)}
    xs = [x['score'] for x in (setup, trig) if x]
    if not xs:
        return None
    return {'setup': setup, 'trigger': trig, 'score': round(sum(xs) / len(xs), 3)}


def context_measure(ym):
    """Measured part of Y2 (Y2.1): context load = how often instructions were served with the main thread's context at
    or above 60 % of the window (Y2_HIGH_OK or less → 1, Y2_HIGH_BAD or more → 0, linear between), and handling = of the
    high-load runs that ended, the share the user ended with /compact or /clear rather than an automatic compaction.
    None when fewer than Y2_MIN_TURNS instructions carry a context reading."""
    c = (ym or {}).get('context')
    if not c or (c.get('turns') or 0) < Y2_MIN_TURNS:
        return None
    share = c['high'] / c['turns']
    load = clip((Y2_HIGH_BAD - share) / (Y2_HIGH_BAD - Y2_HIGH_OK))
    e = c.get('episodes') or {}
    closed = (e.get('handled') or 0) + (e.get('auto') or 0)
    handling = (e.get('handled') or 0) / closed if closed >= Y2_MIN_EPISODES else None
    score = load if handling is None else Y2_LOAD_W * load + (1 - Y2_LOAD_W) * handling
    return {'turns': c['turns'], 'high': c['high'], 'high_share': round(share, 3), 'very_share': round(c['very'] / c['turns'], 3),
            'high_pct': c.get('high_pct', 60), 'p50': c.get('p50'), 'p90': c.get('p90'),
            'compact': c.get('compact'), 'clear': c.get('clear'), 'auto_compact': c.get('auto_compact'), 'episodes': e,
            'load': round(load, 3), 'handling': None if handling is None else round(handling, 3),
            'often': share >= Y2_HIGH_BAD, 'cap': Y2_CAP, 'ok_at': Y2_HIGH_OK, 'bad_at': Y2_HIGH_BAD, 'load_w': Y2_LOAD_W,
            'score': round(score, 3)}


def context_coverage(manifest_paths, tmap):
    """Per agent: rated instructions, and how many carry a context reading (`y.ctx`). Agents whose logs keep no
    context window cannot be measured on Y2's context load, so the report says their Y2 is behaviour only."""
    names = agent_names()
    out = {}
    for mp in manifest_paths:
        mp = Path(mp)
        m = json.loads(mp.read_text())
        labels = {a['label']: a for a in m.get('agents') or []}
        for pname, p in (m.get('projects') or {}).items():
            lab = pname.split(':', 1)[0] if ':' in pname and pname.split(':', 1)[0] in labels else None
            key = lab or m.get('agent') or '?'
            f = mp.parent / p['file']
            if not f.exists():
                continue
            a = out.setdefault(key, {'agent': key, 'name': (labels.get(lab) or {}).get('name') or names.get(key, key),
                                     'turns': 0, 'with_ctx': 0})
            for t in json.loads(f.read_text()).get('turns') or []:
                if tmap and t.get('tid') not in tmap:
                    continue
                a['turns'] += 1
                a['with_ctx'] += bool((t.get('y') or {}).get('ctx'))
    rows = [a | {'share': round(a['with_ctx'] / a['turns'], 3)} for a in out.values() if a['turns']]
    return sorted(rows, key=lambda a: -a['turns'])


def y_summary(problems, tmap, ym, wb, x_total, uses=None, tt=None, own=None, stats=None):
    yp = [p for p in problems if p.get('y')]
    if not yp:
        return None
    d = ydims(yp)
    refs = ((ym or {}).get('params') or {}).get('refs') or {'at_lo_s': 45, 'at_hi_s': 10800, 'c_ref': 4, 'date': YREFS_DATE}
    # Y2.0 counts parallel lines over all AI work (present or away); older ymeasure.json files counted only present minutes
    refs_stale = bool(ym) and (refs.get('date') != YREFS_DATE or ym.get('lines_scope') != 'all')
    # measured parts: Y4 from the observed fan-out, Y5 from the time-weighted P90 and P50 of the run
    # length of uncorrected instructions in 中/高 problems (Y2.2)
    level = {p['id']: p['demand']['level'] for p in problems}
    m4 = m5 = p90 = p50 = None; n5 = 0
    if ym:
        # parallel lines: sessions and subagents running at the same time (ymeasure.py); older files have only fo_obs
        par = ym.get('lines') or ym.get('fo_obs')
        if par and (ym.get('lines_minutes') or ym.get('active_minutes') or 0) >= Y4_MIN_MINUTES:
            m4 = round(clip(log2(max(par, 1)) / log2(refs['c_ref'])), 3)
        # Y2.0: a /goal or /loop whose input only asks for a result (basis 简单) does not count toward the run length
        bare = {lr.get('tid') for p in problems for lr in p.get('long_runs') or [] if lr.get('basis') == '简单'}
        ats = [v[0] for tid, v in (ym.get('turns') or {}).items()
               if not v[1] and tid not in bare and any(level.get(pid) in ('中', '高') for pid in tmap.get(tid, []))]
        n5 = len(ats)
        if n5 >= Y5_MIN_EPISODES:
            kept = sorted(ats)[:-Y5_DROP_LONGEST]
            p90, p50 = wpct(kept, .9), wpct(kept, .5)
            s90, s50 = (clip(log(max(x, 1) / refs['at_lo_s']) / log(refs['at_hi_s'] / refs['at_lo_s'])) for x in (p90, p50))
            m5 = round(Y5_P90_W * s90 + (1 - Y5_P90_W) * s50, 3)
    tm3 = tool_measure(problems, tmap, uses or {}, wb, stats)
    m3 = tm3['score'] if tm3 else None
    cm2 = context_measure(ym)
    m2 = cm2['score'] if cm2 else None
    om = own_measure(problems, tmap, tt or {}) if own is not None else None     # only when the user declared (Step 1c)
    m6 = om['score'] if om else None
    dims = {}
    for k in YD:
        b, n = d[k]['behavior'], d[k]['n']
        m = {'Y2': m2, 'Y3': m3, 'Y4': m4, 'Y5': m5, 'Y6': m6}.get(k)
        mix = {'Y2': YMIX2, 'Y3': YMIX3, 'Y6': YMIX6}.get(k, YMIX)
        counted = b is not None and n >= MIN_N
        sc = (mix * b + (1 - mix) * m if m is not None else b) if counted else None
        if k == 'Y2' and sc is not None and cm2 and cm2['often']:
            sc = min(sc, Y2_CAP)                  # the context often runs above 60 %: Y2 at most a raw 3
        dims[k] = {'score': None if sc is None else round(sc, 3), 'behavior': b, 'mean': d[k]['mean'], 'n': n, 'mix': mix,
                   'measured': m, 'weight': YW[k], 'counted': counted}
    cov = [k for k in YD if dims[k]['counted']]
    wsum = sum(YW[k] for k in cov)
    for k in YD:
        dims[k]['weight_adj'] = round(YW[k] * 100 / wsum, 1) if k in cov else 0
        dims[k]['points'] = round(dims[k]['weight_adj'] * dims[k]['score'], 1) if k in cov else None
    total = round(sum(dims[k]['points'] for k in cov), 1) if len(cov) >= Y_MIN_DIMS else None
    lv = next(l for t, l in YLEVELS if total >= t) if total is not None else None
    ranked = sorted(cov, key=lambda k: dims[k]['score'])
    by_wt = {}
    for w in WORK:
        ps = [p for p in yp if p.get('work_type') == w]
        if ps:
            by_wt[w] = {'n': len(ps), 'levels': dict(Counter(p['demand']['level'] for p in ps)),
                        'dims': {k: v for k, v in ydims(ps).items()}}

    def ev(k, best):
        ps = [p for p in yp if yval(p, k) is not None]
        if not ps:
            return None
        p = sorted(ps, key=lambda p: ((-1 if best else 1) * yval(p, k), -W[p['demand']['level']]))[0]
        y = p['y'][k]
        return {'id': p['id'], 'title': p.get('title'), 'project': p.get('project'), 'v': y['v'], 'why': y.get('why', ''),
                'level': p['demand']['level']}
    evidence = {k: {'best': ev(k, True), 'worst': ev(k, False)} for k in YD}
    # cross-axis: amplified work (Y4 or Y5 ≥ 4) — how much of it did the user look at (X ③)?
    def seen(ps):
        vs = [p['stages']['③'].get('v') for p in ps if p['stages'].get('③', {}).get('v') in ('U', 'F', 'N')]
        c = Counter(vs)
        return {'n': len(vs), 'U': c['U'], 'F': c['F'], 'N': c['N'],
                'seen': round((c['U'] + c['F']) / len(vs), 2) if vs else None}
    amp = [p for p in yp if max(yval(p, 'Y4') or 0, yval(p, 'Y5') or 0) >= .75]     # raw score 4 or 5
    base = [p for p in yp if p['demand']['level'] in ('中', '高')]
    yt = total
    quad = None
    if x_total is not None and yt is not None:
        quad = {(True, True): '驾驭者', (True, False): '手工匠', (False, True): '行动者', (False, False): '旁观者'}[(x_total >= 50, yt >= 50)]
    meas = None
    if ym:
        meas = {k: v for k, v in ym.items() if k != 'turns'} | {'y5_p90_s': None if p90 is None else round(p90),
                                                               'y5_p50_s': None if p50 is None else round(p50),
                                                               'y5_episodes': n5, 'y4': m4, 'y5': m5,
                                                               'at_dist': at_dist(ym.get('turns') or {}, tmap, level)}
    usage = tool_usage(problems, tmap, tt, (own or {}).get('rows'), wb) if tt else None
    if usage:
        usage['declared'] = (own or {}).get('declared')
        usage['long_runs'] = long_runs(problems, ym)
    return {'dims': dims, 'total': total, 'total_max': 100, 'level': lv, 'covered': len(cov), 'mix': YMIX, 'tools': tm3,
            'own': om, 'usage': usage, 'context': cm2,
            'scoring': Y_RUBRIC_VERSION, 'refs_date': refs.get('date'), 'refs_stale': refs_stale,
            'gates': {'y4_min_minutes': Y4_MIN_MINUTES, 'y5_min_episodes': Y5_MIN_EPISODES},
            'min_dims': Y_MIN_DIMS, 'weak': ranked[:2], 'strong': ranked[::-1][:2],
            'short': [k for k in cov if dims[k]['score'] < .25], 'problems': len(yp),
            'work_types': by_wt, 'evidence': evidence, 'measured': meas,
            'cross': {'amplified': seen(amp), 'baseline': seen(base), 'away_share': (ym or {}).get('away_share')},
            'quadrant': quad, 'x_total': x_total,
            'workbench': (wb or {}).get('totals') | (wb or {}).get('automation', {}) if wb else None}


def agent_names():
    """label/id -> display name, from agents.py (loaded by path: `python3 -I` leaves this folder off sys.path)."""
    try:
        spec = importlib.util.spec_from_file_location('ti_agents_ag', Path(__file__).with_name('agents.py'))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        return {k: a['name'] for a in m.AGENTS for k in (a['id'], a['label'])}
    except Exception:
        return {}


def token_summary(manifest_paths, tmap, problems):
    """Token use of the rated conversations: per local day and model, per agent, per task group, per problem.
    Read from the `usage` the extractors put in each project file next to manifest.json; only turns the raters
    mapped to problems count, so the scope is exactly the report's. Shown only; never part of a score."""
    names = agent_names()
    rows, agents, span = [], {}, []
    for mp in manifest_paths:
        mp = Path(mp)
        m = json.loads(mp.read_text())
        span += [m.get('since'), m.get('until')]
        labels = {a['label']: a for a in m.get('agents') or []}
        for pname, p in (m.get('projects') or {}).items():
            lab = pname.split(':', 1)[0] if ':' in pname and pname.split(':', 1)[0] in labels else None
            key = lab or m.get('agent') or '?'
            ag = agents.setdefault(key, {'agent': key, 'name': (labels.get(lab) or {}).get('name') or names.get(key, key),
                                         'turns': 0, 'tokens': 0, 'calls': 0, 'models': Counter(), 'recorded': False})
            ag['turns'] += sum(1 for t in tmap if t.rsplit('#', 1)[0] == pname) if tmap else p.get('turns', 0)
            f = mp.parent / p['file']
            usage = json.loads(f.read_text()).get('usage') or {} if f.exists() else {}
            for tid, rs in usage.items():
                if tmap and tid not in tmap:
                    continue                          # not rated (dropped in selection or sample mode)
                for day, model, inp, cr, cw, out, n in rs:
                    rows.append((tid, key, pname, day, model, inp, cr, cw, out, n))
                    ag['recorded'] = True
    agents = {k: a for k, a in agents.items() if a['turns']}
    if not rows:
        return None
    tot = lambda r: r[5] + r[6] + r[7] + r[8]
    T = {'input': sum(r[5] for r in rows), 'cache_read': sum(r[6] for r in rows), 'cache_write': sum(r[7] for r in rows),
         'output': sum(r[8] for r in rows), 'calls': sum(r[9] for r in rows)}
    T['tokens'] = T['input'] + T['cache_read'] + T['cache_write'] + T['output']
    T['cache_share'] = round(T['cache_read'] / (T['tokens'] - T['output']), 3) if T['tokens'] > T['output'] else None
    models = {}
    for r in rows:
        x = models.setdefault(r[4], {'model': r[4], 'input': 0, 'cache_read': 0, 'cache_write': 0, 'output': 0, 'calls': 0,
                                     'tokens': 0, 'agents': set()})
        for k, v in zip(('input', 'cache_read', 'cache_write', 'output', 'calls'), r[5:]):
            x[k] += v
        x['tokens'] += tot(r); x['agents'].add(r[1])
        agents[r[1]]['tokens'] += tot(r); agents[r[1]]['calls'] += r[9]; agents[r[1]]['models'][r[4]] += tot(r)
    M = sorted(models.values(), key=lambda x: -x['tokens'])
    for x in M:
        x['share'] = round(x['tokens'] / T['tokens'], 6)
        x['agents'] = sorted(x['agents'])
    # every day of the period, zero days included, so the chart shows the gaps
    days = defaultdict(Counter)
    for r in rows:
        days[r[3]][r[4]] += tot(r)
    # the period's days, zero days included so the chart shows the gaps; never past today (the period ends in UTC).
    # A long period (e.g. a year) whose logs only reach back a few weeks starts at the first day with use instead,
    # so the chart is not mostly empty
    first = min(days)
    lo = min([d for d in span if d] + [first])
    if (datetime.fromisoformat(first) - datetime.fromisoformat(lo)).days > 14:
        lo = first
    hi = min(max([d for d in span if d] + list(days)), max(datetime.now().date().isoformat(), max(days)))
    D, d = [], datetime.fromisoformat(lo).date()
    while d.isoformat() <= hi:
        k = d.isoformat()
        D.append({'day': k, 'total': sum(days[k].values()), 'models': dict(days[k])})
        d += timedelta(days=1)
    active = [x for x in D if x['total']]
    T['days'], T['active_days'] = len(D), len(active)
    T['per_active_day'] = round(T['tokens'] / len(active)) if active else None
    # per problem: a turn shared by several problems is split evenly
    P = {p['id']: p for p in problems}
    pt, pm = Counter(), defaultdict(Counter)
    for r in rows:
        ids = [i for i in tmap.get(r[0], []) if i in P]
        for i in ids:
            pt[i] += tot(r) / len(ids); pm[i][r[4]] += tot(r) / len(ids)
    levels = {}
    for lv in ('低', '中', '高'):
        ps = [p for p in problems if p['demand']['level'] == lv]
        vs = sorted(pt[p['id']] for p in ps if pt[p['id']])
        mm = Counter()
        for p in ps:
            mm.update(pm[p['id']])
        levels[lv] = {'n': len(ps), 'n_tok': len(vs), 'tokens': round(sum(vs)),
                      'share': round(sum(vs) / T['tokens'], 4), 'problem_share': round(len(ps) / len(problems), 4) if problems else 0,
                      'median': round(pct(vs, .5)) if vs else None, 'p90': round(pct(vs, .9)) if vs else None,
                      'models': {k: round(v) for k, v in mm.most_common()}}

    def score(p):
        xs = [stage_val(p, s) for s in ST[1:]]
        xs = [x for x in xs if x is not None]
        return round(sum(xs) / len(xs) * 10, 1) if xs else None
    top = [{'id': i, 'title': P[i].get('title'), 'project': P[i].get('project'), 'level': P[i]['demand']['level'],
            'tokens': round(v), 'share': round(v / T['tokens'], 4), 'model': pm[i].most_common(1)[0][0],
            'x': score(P[i])} for i, v in pt.most_common(8)]
    proj = Counter()
    for r in rows:
        proj[r[2]] += tot(r)
    A = sorted(agents.values(), key=lambda a: -a['tokens'])
    for a in A:
        a['share'] = round(a['tokens'] / T['tokens'], 6)
        a['models'] = [k for k, _ in a['models'].most_common()]
    return {'totals': T, 'models': M, 'days': D, 'agents': A, 'levels': levels, 'top_problems': top,
            'projects': [{'project': k, 'tokens': v, 'share': round(v / T['tokens'], 4)} for k, v in proj.most_common(10)],
            'unattributed': round(T['tokens'] - sum(pt.values())), 'tz': 'local'}


def mean_core(d):
    xs = [d[k]['score'] for k in ('独立判断', '验证', '理解', '担当与标准') if d[k]['score'] is not None]
    return round(sum(xs) / len(xs), 1) if xs else None


def group_of(p):
    lv = p['demand']['level']
    if lv == '低':
        return '低探索性'
    if lv == '中':
        return '中探索性'
    return '高探索性'


def flag(p, k):
    return bool((p.get(k) or {}).get('v'))


def state(group, ps, d):
    n = len(ps)
    over = sum(flag(p, 'overcontrol') for p in ps) / n if n else 0
    collab = sum(flag(p, 'collab') for p in ps) / n if n else 0
    if group == '低探索性':
        if over >= 0.25:
            return '过度把控'
        return '卸载' if (d['意图清晰']['score'] or 0) >= 8 else '依从'
    m = mean_core(d)
    if m is None:
        return '—'
    if m >= 8:
        return '协作增强' if collab >= 0.25 else '卸载'
    return '依从' if m >= 5 else '投降'


def case(p):
    return {'id': p['id'], 'project': p.get('project'), 'title': p.get('title'), 'level': p['demand']['level'],
            'note': p.get('note', ''),
            'stages': {s: p['stages'][s].get('v') for s in ST},
            'evidence': [{'stage': s, 'why': p['stages'][s].get('why', ''), 'quote': p['stages'][s].get('quote', '')}
                         for s in ST if p['stages'][s].get('v') not in (None, 'NA')],
            'per_trunk': p.get('per_trunk', [])}


def item(p):
    dm = p['demand']
    return {'id': p['id'], 'project': p.get('project'), 'title': p.get('title'), 'level': dm['level'],
            'group': group_of(p),
            'features': {k: dm.get(k) for k in FEATURES}, 'trunk': p.get('trunk_decisions', []),
            'stages': {s: {k: p['stages'].get(s, {}).get(k, '') for k in ('v', 'why', 'quote')} for s in ST},
            'per_trunk': p.get('per_trunk', []), 'collab': flag(p, 'collab'), 'confirm_use': flag(p, 'confirm_use'),
            'overcontrol': flag(p, 'overcontrol'), 'note': p.get('note', ''),
            'work_type': p.get('work_type'), 'why_low': dm.get('why_low', ''),
            'y': {k: (p.get('y') or {}).get(k, {}).get('v') for k in YD} if p.get('y') else None}


def agreement(orig, rer):
    A = {p['id']: p for p in orig}
    pairs = [(A[p['id']], p) for p in rer if p['id'] in A]
    if not pairs:
        return None
    lv = '低中高'
    out = {'n': len(pairs),
           'demand_exact': round(sum(a['demand']['level'] == b['demand']['level'] for a, b in pairs) / len(pairs), 2),
           'demand_within_one': round(sum(abs(lv.index(a['demand']['level']) - lv.index(b['demand']['level'])) <= 1
                                          for a, b in pairs) / len(pairs), 2),
           'stages': {}}
    for s in ST:
        both = [(stage_val(a, s), stage_val(b, s)) for a, b in pairs]
        both = [(x, y) for x, y in both if x is not None and y is not None]
        if not both:
            continue
        out['stages'][DIM[s]] = {
            'n': len(both),
            'exact': round(sum(abs(x - y) < 0.01 for x, y in both) / len(both), 2),
            'within_one': round(sum(abs(x - y) <= 0.41 for x, y in both) / len(both), 2),
            'mean_orig': round(sum(x for x, _ in both) / len(both) * 10, 1),
            'mean_rerate': round(sum(y for _, y in both) / len(both) * 10, 1)}
    ys = {}
    for k in YD:
        both = [(a['y'][k]['v'], b['y'][k]['v']) for a, b in pairs
                if isinstance(((a.get('y') or {}).get(k) or {}).get('v'), int) and isinstance(((b.get('y') or {}).get(k) or {}).get('v'), int)]
        if both:
            ys[k] = {'n': len(both), 'exact': round(sum(x == y for x, y in both) / len(both), 2),
                     'within_one': round(sum(abs(x - y) <= 1 for x, y in both) / len(both), 2),
                     'mean_orig': round(sum(x for x, _ in both) / len(both), 2),
                     'mean_rerate': round(sum(y for _, y in both) / len(both), 2)}
    if ys:
        out['y'] = ys
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--results', action='append', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--rerate')
    ap.add_argument('--manifest', action='append', default=[])
    ap.add_argument('--ymeasure', action='append', default=[], help='ymeasure.json (one per machine)')
    ap.add_argument('--workbench', help='workbench.json')
    ap.add_argument('--own-tools', help="own_tools.json from tools.py (Step 1c): enables Y6's measured part")
    a = ap.parse_args()

    problems, att, tmap = [], defaultdict(list), defaultdict(list)
    meta = {'rubric': set(), 'model': set(), 'lang': set(), 'y_rubric': set()}
    for d in a.results:
        for rf in sorted(Path(d).glob('b*.result.json')):
            r = json.loads(rf.read_text())
            tag = f'{Path(d).name}/{rf.name.split(".")[0]}'
            for p in r['problems']:
                p['_batch'] = tag
            problems += r['problems']
            for k, v in r.get('T', {}).items():
                if isinstance(v.get('score'), (int, float)):
                    att[k].append((v['score'], len(r['problems']), v.get('reason', ''), v.get('evidence', [])))
            meta['rubric'].add(r.get('rubric_version', '?'))
            meta['model'].add(r.get('rater_model', '?'))
            meta['lang'].add(r.get('lang') or 'zh')      # results from before the lang field were written in Chinese
            if r.get('y_rubric_version'):
                meta['y_rubric'].add(r['y_rubric_version'])
            for tid, pids in (r.get('turn_map') or {}).items():
                tmap[tid] += pids
    if not problems:
        raise SystemExit('no results found')

    D = dims(problems)
    groups = defaultdict(list)
    for p in problems:
        groups[group_of(p)].append(p)
    order = ['低探索性', '中探索性', '高探索性']
    G, missing = [], []
    for g in order:
        ps = groups.get(g, [])
        if not ps:
            missing.append({'group': g, 'n': 0, 'budget': round(BUDGET[g], 1), 'why': 'none'})
            continue
        d = dims(ps)
        pf = perf_low(d) if g == '低探索性' else perf(d)
        if pf is None:
            missing.append({'group': g, 'n': len(ps), 'budget': round(BUDGET[g], 1), 'why': 'thin'})
        G.append({'group': g, 'n': len(ps), 'dims': d, 'mean': mean_core(d), 'state': state(g, ps, d),
                  'budget': round(BUDGET[g], 1), 'perf': None if pf is None else round(pf, 3),
                  'points': round(BUDGET[g] * (pf or 0), 1),
                  'collab': round(sum(flag(p, 'collab') for p in ps) / len(ps), 2),
                  'overcontrol': round(sum(flag(p, 'overcontrol') for p in ps) / len(ps), 2)})
    # total out of 100 = sum of group points; a group with no problems (or too little evidence) adds 0
    total = round(sum(g['points'] for g in G), 1)
    by_proj = defaultdict(list)
    for p in problems:
        by_proj[p.get('project', '?')].append(p)
    P = []
    for k, v in sorted(by_proj.items(), key=lambda x: -len(x[1])):
        d = dims(v)
        P.append({'project': k, 'n': len(v), 'high': sum(p['demand']['level'] == '高' for p in v),
                  'levels': dict(Counter(p['demand']['level'] for p in v)), 'dims': d, 'mean': mean_core(d)})
    T = {k: {'name': ATT[k], 'score': round(sum(x[0] * x[1] for x in v) / sum(x[1] for x in v), 2),
             'min': min(x[0] for x in v), 'max': max(x[0] for x in v),
             'reasons': [{'reason': x[2], 'evidence': x[3]} for x in v if x[2]]} for k, v in sorted(att.items())}

    def score(p):
        xs = [stage_val(p, s) for s in ST[1:]]
        xs = [x for x in xs if x is not None]
        return sum(xs) / len(xs) if xs else None
    hi = [p for p in problems if p['demand']['level'] in ('中', '高') and score(p) is not None]
    strong = sorted([p for p in hi if score(p) >= 0.9], key=lambda p: (-W[p['demand']['level']], -len(p.get('per_trunk', []))))[:3]
    weak = sorted([p for p in hi if score(p) <= 0.3], key=lambda p: (-W[p['demand']['level']], score(p)))[:3]

    summary = {
        'rubric_version': sorted(meta['rubric']), 'rater_model': sorted(meta['model']),
        'comparable': len(meta['rubric']) == 1 and len(meta['model']) == 1 and len(meta['y_rubric']) <= 1,
        'y_rubric_version': sorted(meta['y_rubric']),
        'lang': sorted(meta['lang'])[0] if len(meta['lang']) == 1 else None, 'text_langs': sorted(meta['lang']),
        'scope': [json.loads(Path(m).read_text()) | {'projects': None} for m in a.manifest],
        'problems': len(problems), 'demand': dict(Counter(p['demand']['level'] for p in problems)),
        'dims': D, 'total': total, 'total_max': 100, 'min_n': MIN_N,
        'groups': G, 'groups_missing': missing, 'attitude': T, 'projects': P,
        'confirm_use_rate': round(sum(flag(p, 'confirm_use') for p in problems) / len(problems), 3),
        'cases': {'strong': [case(p) for p in strong], 'weak': [case(p) for p in weak]},
        'items': [item(p) for p in problems],
        'unclosed': [{'id': p['id'], 'title': p.get('title')} for p in problems
                     if p['stages']['⑤'].get('v') == 'N' and re.search(r'放弃|abandon|gave up|give up', p['stages']['⑤'].get('why', ''), re.I)][:10],
    }
    tk = token_summary(a.manifest, tmap, problems) if a.manifest else None
    if tk:
        summary['tokens'] = tk
    if a.rerate:
        summary['agreement'] = agreement(problems, json.loads(Path(a.rerate).read_text())['problems'])
    ym = merge_measure([json.loads(Path(f).read_text()) for f in a.ymeasure])
    wb = json.loads(Path(a.workbench).read_text()) if a.workbench else None
    own = json.loads(Path(a.own_tools).read_text()) if a.own_tools else None
    ys = y_summary(problems, tmap, ym, wb, total, tool_use(a.manifest), turn_tools(a.manifest) if a.manifest else None, own,
                   project_stats(a.manifest))
    if ys:
        summary['y'] = ys
        if a.manifest:
            cc = context_coverage(a.manifest, tmap)
            ys['context_coverage'] = cc
            ys['context_unmeasured'] = [x['name'] for x in cc if x['share'] < 0.5]
        old = sorted(v for v in meta['y_rubric'] if v != Y_RUBRIC_VERSION)
        if old:
            print(f"  note: results were rated under {'/'.join(old)}; Y4/Y5 are now computed with the {Y_RUBRIC_VERSION} scoring "
                  f"mix ({YMIX} behaviour + {round(1 - YMIX, 1)} measured)")
        if ys['refs_stale']:
            summary['comparable'] = False
            print(f"  WARNING: ymeasure.json uses reference points dated {ys['refs_date'] or 'unknown'} or counts parallel lines "
                  f"only while present; current set is {YREFS_DATE}, all AI work; re-run ymeasure.py, then aggregate.py")
    Path(a.out).write_text(json.dumps(summary, ensure_ascii=False, indent=1))
    print(f'{len(problems)} problems · total {total}/100 · text lang {"/".join(sorted(meta["lang"]))}')
    for g in G:
        print(f"  {g['group']}: n={g['n']} points={g['points']}/{g['budget']} mean={g['mean']} collab={g['collab']} -> {g['state']}")
    if ys:
        print(f"  AI 熟练度: {ys['total']}/100 {ys['level'] or ''} (covered {ys['covered']}/6) " +
              ' '.join(f"{k}={'—' if v['score'] is None else round(v['score'] * 100)}" for k, v in ys['dims'].items()) +
              (f" · quadrant {ys['quadrant']}" if ys['quadrant'] else ''))
    if tk:
        t = tk['totals']
        print(f"  tokens: {t['tokens'] / 1e6:.1f}M in {t['calls']} calls over {t['active_days']}/{t['days']} days · "
              + ' '.join(f"{m['model']}={m['share']:.0%}" for m in tk['models'][:4])
              + ' · ' + ' '.join(f"{a['agent']}={a['share']:.0%}" if a['recorded'] else f"{a['agent']}=not recorded" for a in tk['agents']))
    if summary.get('agreement'):
        ag = summary['agreement']
        print(f"  agreement n={ag['n']} demand={ag['demand_exact']} " +
              ' '.join(f"{k}={v['exact']}/{v['within_one']}" for k, v in ag['stages'].items()))


if __name__ == '__main__':
    main()
