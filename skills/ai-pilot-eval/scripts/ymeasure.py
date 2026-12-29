#!/usr/bin/env python3
"""Measured part of the AI Proficiency axis (Y4 parallel, Y5 long-running), on the conversations
the user selected. Run after select.py.

Uses the fan-out model of Olsen & Wood (CHI 2004), see docs/Y轴-AI熟练度.md 7.6:
  presence   human actions (any selected session) chained with gaps <= PRESENCE_GAP
  lines      parallel lines of AI work, sampled per minute over all AI work, present or away (scored, Y2.0): each
             session counts max(1 if its main thread is working, number of its subagents running at that moment),
             so several subagents running at once in one conversation are parallel work, while a single foreground
             subagent the main thread waits on is still one line. Running several lines while away is part of the
             skill. `lines_present` keeps the earlier while-present figure (shown only)
  FO_obs     sessions with AI activity, sampled per minute while present (shown); with every subagent
             and the main thread as separate streams (shown)
  IT         per human action: t - max(previous human action anywhere, moment this session became
             ready); gaps > IT_CAP are breaks; while the AI is still busy, from the previous action
  FO_pred    (AI work while present + IT) / IT — diagnostic only, too sensitive to thresholds
  queue wait session ready while the user was acting in another session, until they came back
Per instruction (tid): AI work until the next human action in that session (`y.at` from
extract.py), whether it was corrected, and whether it ran mostly while the user was away.
Y5 is scored in aggregate.py, because only medium/high-demand problems count.
Context load (Y2's measured part, scored in aggregate.py): per instruction, the main thread's peak context as a
percent of the model's window (`y.ctx`). `high` = instructions served at >= CTX_HIGH %; an episode is a run of such
instructions in one conversation, ended by the user (/compact or /clear before the next instruction), by an automatic
compaction (`y.ac`), or by the conversation ending (not counted either way).

Usage: ymeasure.py --data DIR --out ymeasure.json
"""
import argparse
import importlib.util
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

_spec = importlib.util.spec_from_file_location('ti_tools', Path(__file__).resolve().parent / 'tools.py')
_tools = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_tools)
BUILTIN_CMDS = _tools.BUILTIN_CMDS

IT_CAP = 600
CTX_HIGH = 60     # percent of the context window above which an instruction counts as served at high load
CTX_VERY = 80
MANAGE = ('/clear', '/compact')
CLEAR_GAP = 3600  # seconds: a conversation opened with /clear this soon after one that ended at high load handles it
PRESENCE_GAP = 900
# at_lo_s 45 s = population median turn (Anthropic 2026-02); at_hi_s 3 h (since 2026-12-28, 1 h before): a task
# settled first and then delivered in one 3 h run earns all, well above the published P99.9 (~45 min); c_ref 4 from Jellyfish, applied to parallel lines (sessions and concurrent
# subagents) since 2026-12-20. 'date' names the reference set (bump it when any value changes).
REFS = {'at_lo_s': 45, 'at_hi_s': 10800, 'c_ref': 4, 'source': 'Anthropic, Measuring AI agent autonomy in practice (2026-02); '
        'Jellyfish, Measuring AI Agent Concurrency', 'date': '2026-12-28'}


def measure(iv, lo, hi):
    return sum(max(0.0, min(b, hi) - max(a, lo)) for a, b in iv)


def pct(xs, q):
    if not xs:
        return None
    xs = sorted(xs)
    k = (len(xs) - 1) * q
    f = int(k)
    return xs[f] + (xs[min(f + 1, len(xs) - 1)] - xs[f]) * (k - f)


def active(iv, m):
    return any(a <= m < b for a, b in iv)


def _ts(s):
    dt = datetime.fromisoformat(s[:-1] + '+00:00' if s.endswith('Z') else s)
    return (dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)).timestamp()


def skill_uses(turn, builtin):
    """Names of the skills an instruction ran, one entry per run: the ones the AI called, plus one the user typed as a
    slash command unless the AI's own call for it is already there."""
    out = [str(s) for s in turn.get('skills') or [] if s]
    u = turn.get('user') or ''
    if u.startswith('/') and len(u) > 1 and not u[1].isspace():
        tok = u.split()[0][1:]
        if re.match(r'^[A-Za-z0-9][\w.:-]*$', tok) and tok.lower() not in builtin \
                and not any(s == tok or s.split(':')[-1] == tok.split(':')[-1] for s in out):
            out.append(tok)
    return out


def context_load(d, manifest):
    """Y2 context load over the selected conversations (see the module docstring). Raw counts, so that several
    machines' files can be merged. A conversation that ends in a high-load run counts as handled when the user's next
    conversation in the same project, started within CLEAR_GAP of it, opens with /clear (Claude Code starts a new
    conversation file on /clear)."""
    c = {'high_pct': CTX_HIGH, 'very_pct': CTX_VERY, 'turns': 0, 'high': 0, 'very': 0,
         'auto_compact': 0, 'compact': 0, 'clear': 0,
         'episodes': {'handled': 0, 'auto': 0, 'ended': 0, 'other': 0}}
    peaks, by_sess = [], defaultdict(list)
    for name, p in manifest['projects'].items():
        f = d / p['file']
        if f.exists():
            for t in json.loads(f.read_text())['turns']:
                by_sess[(name, t['session'])].append(t)
    ends = defaultdict(list)                          # project -> [(first ts, last ts, ended high, opens with /clear)]
    for (name, _), ts in by_sess.items():
        ts.sort(key=lambda t: t['ts'])
        ep = False                                    # a high-load run is open
        for y in (t.get('y') or {} for t in ts):
            pre = ' '.join(y.get('pre') or [])
            c['compact'] += pre.count('/compact')
            c['clear'] += pre.count('/clear')
            c['auto_compact'] += y.get('ac') or 0
            if ep and any(m in pre for m in MANAGE):  # the user ended the run
                c['episodes']['handled'] += 1
                ep = False
            x = y.get('ctx')
            if x:
                c['turns'] += 1
                peaks.append(x)
                c['high'] += x >= CTX_HIGH
                c['very'] += x >= CTX_VERY
            if x and x >= CTX_HIGH:
                ep = True
                if y.get('ac'):                       # the context ran full and was compacted automatically
                    c['episodes']['auto'] += 1
                    ep = False
            elif ep:
                c['episodes']['other'] += 1           # fell below the line with no command the logs show
                ep = False
        first_pre = ' '.join((ts[0].get('y') or {}).get('pre') or [])
        ends[name].append((_ts(ts[0]['ts']), _ts(ts[-1]['ts']), ep, '/clear' in first_pre))
    for ss in ends.values():
        for a0, a1, high, _ in ss:
            if not high:
                continue
            nxt = [b0 for b0, _, _, clr in ss if clr and a1 <= b0 <= a1 + CLEAR_GAP]
            c['episodes']['handled' if nxt else 'ended'] += 1
    c['p50'], c['p90'] = pct(peaks, .5), pct(peaks, .9)
    return c


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True)
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    d = Path(a.data)
    manifest = json.loads((d / 'manifest.json').read_text())
    if not (d / 'activity.json').exists():
        raise SystemExit('No activity.json: the data was extracted with --no-y')
    activity = json.loads((d / 'activity.json').read_text())

    S = {}
    for name, p in manifest['projects'].items():
        for sid in p.get('sessions', {}):
            r = activity.get(name, {}).get(sid)
            if r and r['human']:
                S[(name, sid)] = r
    acts = sorted((t, k, kind) for k, r in S.items() for t, kind in r['human'])
    windows = []
    for t, _, _ in acts:
        if windows and t - windows[-1][1] <= PRESENCE_GAP:
            windows[-1][1] = t
        else:
            windows.append([t, t])
    win_iv = [[w0, w1 + 60] for w0, w1 in windows]

    def win_of(t):
        return next((i for i, (w0, w1) in enumerate(windows) if w0 <= t <= w1), None)

    # when each session handed control back: end of its last AI activity before each human action
    ready = defaultdict(list)
    eps = []
    for k, r in S.items():
        hs = [t for t, kind in r['human'] if kind != 'answer']   # answers are waits inside the episode
        for i, (t, kind) in enumerate(r['human']):
            if kind != 'msg':
                continue
            nxt = next((x for x in hs if x > t + 0.5), float('inf'))
            at = measure(r['act'], t, nxt - 5) if nxt - 5 > t else 0.0
            end = max((min(b, nxt) for x, b in r['act'] if x < nxt - 5 and b > t), default=t)
            ready[k].append(end)
            eps.append({'k': k, 't': t, 'at': at, 'ready': end, 'next': nxt})
        ready[k].extend(w[0] for w in r['waits'])
        ready[k].sort()

    its, prev_t = [], None
    for t, k, _ in acts:
        if prev_t is not None and t - prev_t < 2:
            continue                                   # one action logged as several records
        rs = [x for x in ready[k] if x <= t]
        busy = active(S[k]['act'], t - 1)
        cands = [prev_t] if busy else [x for x in (prev_t, rs[-1] if rs else None) if x is not None]
        if cands and cands[0] is not None:
            it = t - max(cands)
            if 0 <= it <= IT_CAP:
                its.append(it)
        prev_t = t

    qw = []
    for e in eps:
        if e['at'] <= 0 or e['next'] == float('inf'):
            continue
        wi = win_of(e['ready'])
        if wi is None or wi != win_of(e['next']):
            continue
        if any(e['ready'] < t < e['next'] and k != e['k'] for t, k, _ in acts):
            qw.append(e['next'] - e['ready'])

    def lines_at(m):
        return sum(max(1 if active(r['main'], m) else 0, sum(1 for x in r['subs'] if active(x, m))) for r in S.values())

    samples, streams, lines, dist = [], [], [], defaultdict(int)
    for w0, w1 in windows:
        m = w0
        while m <= w1:
            n = sum(1 for r in S.values() if active(r['act'], m))
            s = sum(1 for r in S.values() if active(r['main'], m)) + \
                sum(1 for r in S.values() for x in r['subs'] if active(x, m))
            ln = lines_at(m)
            samples.append(n); streams.append(s); lines.append(ln); dist[min(ln, 4)] += 1
            m += 60
    # scored: every minute with AI work, whether or not the user was there (merged main and subagent intervals)
    spans = sorted([x0, x1] for r in S.values() for iv in [r['main'], *r['subs']] for x0, x1 in iv if x1 > x0)
    merged = []
    for x0, x1 in spans:
        if merged and x0 <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], x1)
        else:
            merged.append([x0, x1])
    all_lines = []
    for x0, x1 in merged:
        m = x0 - x0 % 60
        while m < x1:
            ln = lines_at(m)
            if ln:
                all_lines.append(ln)
            m += 60
    P = len(samples)
    act_min = [x for x in samples if x > 0]
    str_min = [x for x in streams if x > 0]
    line_min = [x for x in lines if x > 0]
    at_total = sum(measure(r['act'], -1e18, 1e18) for r in S.values())
    at_present = sum(measure(r['act'], w0, w1) for r in S.values() for w0, w1 in win_iv)
    sum_it = sum(its)

    # per instruction, keyed by tid: [seconds of AI work, corrected 0/1, mostly while away 0/1]
    turns, skills, days = {}, Counter(), set()
    for name, p in manifest['projects'].items():
        f = d / p['file']
        if not f.exists():
            continue
        for t in json.loads(f.read_text())['turns']:
            y = t.get('y') or {}
            skills.update(skill_uses(t, BUILTIN_CMDS))
            if t.get('ts'):
                days.add(datetime.fromtimestamp(_ts(t['ts'])).strftime('%Y-%m-%d'))
            if y.get('at'):
                k = (name, t['session'])
                away = 0
                if k in S:
                    # approximate start: the turn's minute; presence windows are minutes wide anyway
                    ts_raw = t['ts'][:-1] + '+00:00' if t['ts'].endswith('Z') else t['ts']
                    dt0 = datetime.fromisoformat(ts_raw)
                    t0 = (dt0 if dt0.tzinfo else dt0.replace(tzinfo=timezone.utc)).timestamp()
                    away = int(measure(win_iv, t0, t0 + y['at']) < y['at'] / 2)
                turns[t['tid']] = [y['at'], y.get('fix', 0), away]

    out = {
        'context': context_load(d, manifest),
        'sessions': len(S), 'projects': len({n for n, _ in S}),
        'subagent_runs': sum(len(r['subs']) for r in S.values()),
        'present_hours': round(P / 60, 1), 'presence_windows': len(windows),
        'active_minutes': len(act_min), 'active_sum': sum(act_min),
        'fo_obs': round(sum(act_min) / len(act_min), 3) if act_min else None,
        'streams': round(sum(str_min) / len(str_min), 3) if str_min else None,
        'streams_minutes': len(str_min), 'streams_sum': sum(str_min),
        'lines': round(sum(all_lines) / len(all_lines), 3) if all_lines else None,
        'lines_minutes': len(all_lines), 'lines_sum': sum(all_lines), 'lines_scope': 'all',
        'lines_present': round(sum(line_min) / len(line_min), 3) if line_min else None,
        'idle_share': round(1 - len(act_min) / P, 3) if P else None,
        'concurrency': {('4+' if k == 4 else str(k)): round(v / P, 3) for k, v in sorted(dist.items())} if P else {},
        'ai_hours': round(at_total / 3600, 1), 'ai_hours_present': round(at_present / 3600, 1),
        'away_share': round(1 - at_present / at_total, 3) if at_total else None,
        'it': {'n': len(its), 'p50_s': pct(its, .5), 'p90_s': pct(its, .9), 'sum_h': round(sum_it / 3600, 1)},
        'fo_pred': round((at_present + sum_it) / sum_it, 2) if sum_it else None,
        'queue_wait': {'n': len(qw), 'p50_s': pct(qw, .5), 'p90_s': pct(qw, .9)},
        'params': {'it_cap_s': IT_CAP, 'presence_gap_s': PRESENCE_GAP, 'refs': REFS},
        # headline numbers for the report's journey page; shown only, never scored
        'journey': {'skills': dict(skills), 'days': sorted(days),
                    'longest_s': round(max((v[0] for v in turns.values()), default=0))},
        'turns': turns,
    }
    for k in ('it', 'queue_wait'):
        out[k] = {x: (round(v) if isinstance(v, float) else v) for x, v in out[k].items()}
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1))
    show = {k: v for k, v in out.items() if k not in ('turns', 'params', 'journey')}
    print(json.dumps(show, ensure_ascii=False))
    print(f'{len(turns)} instructions with AI work -> {a.out}')


if __name__ == '__main__':
    main()
