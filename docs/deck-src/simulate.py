"""Simulate different people through the real aggregate.py and check whether their scores separate.
Feeds slides 17-18 of the methodology deck (build.js: the persona points and the `data` ranges).

Usage: python3 -I simulate.py [aggregate.py] [runs per persona, 20] [on|off rater noise] [out.json]

Each persona: X skill sx (0-1, latent quality of each verdict), Y mean my (1-5), task mix (低/中/高 shares),
problem count n, measured parallel lines fo and median run length at (seconds); TOOLS holds the Y3 measured
inputs (skills / subagents / MCP configured, share of projects with a rules file, trigger share).
Rater noise: each X verdict moves one step (U<->F<->N) with probability EPS_X[stage]; each Y value moves +-1 with EPS_Y.
NA structure per level follows the real run (2026-12-14-y-trial).
"""
import json, random, subprocess, sys, tempfile, statistics as st
from pathlib import Path

AGG = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else str(Path(__file__).resolve().parents[2] / 'skills/ai-pilot-eval/scripts/aggregate.py')
SEEDS = int(sys.argv[2]) if len(sys.argv) > 2 else 20
NOISE = (sys.argv[3] if len(sys.argv) > 3 else 'on') == 'on'

STAGES = ['①', '②', '③', '④', '⑤']
# probability a stage is NA, by level (from the real run)
NA_X = {'低': {'①': 0, '②': .68, '③': 1, '④': .54, '⑤': 1}, '中': {s: 0 for s in STAGES}, '高': {s: 0 for s in STAGES}}
NA_Y = {'低': .9, '中': .55, '高': .1}
# rater disagreement: exact agreement in the real rerate was 0.92 / 0.36 / 0.91 / 0.73 / 0.91 -> flip prob ~ (1-exact)/2
EPS_X = {'①': .04, '②': .32, '③': .05, '④': .14, '⑤': .05}
EPS_Y = .3
LV = ['低', '中', '高']

PERSONAS = {
    'A 驾驭者':           dict(sx=.85, my=4.2, mix=(.5, .3, .2), n=50, fo=2.5, at=480),
    'B 手工匠':           dict(sx=.85, my=1.8, mix=(.5, .3, .2), n=50, fo=1.0, at=30),
    'C 行动者':           dict(sx=.30, my=4.2, mix=(.5, .3, .2), n=50, fo=2.5, at=480),
    'D 旁观者':           dict(sx=.30, my=1.8, mix=(.5, .3, .2), n=50, fo=1.0, at=30),
    'E 普通':             dict(sx=.55, my=3.0, mix=(.5, .3, .2), n=50, fo=1.2, at=90),
    'F 普通+一档':        dict(sx=.65, my=3.5, mix=(.5, .3, .2), n=50, fo=1.6, at=180),
    'G 驾驭者·只做例行':  dict(sx=.85, my=4.2, mix=(.9, .1, 0), n=50, fo=2.5, at=480),
    'H 驾驭者·样本少':    dict(sx=.85, my=4.2, mix=(.5, .3, .2), n=15, fo=2.5, at=480),
    'I 像本机用户':       dict(sx=.70, my=3.1, mix=(.69, .22, .09), n=54, fo=1.0, at=74),
}
# Y3 measured inputs (Y1.1+): set-up flags (skills, subagents, MCP), share of projects with a rules file, trigger share
TOOLS_HI, TOOLS_LO = dict(su=(1, 1, 1), rules=.9, trig=.35), dict(su=(0, 0, 0), rules=.2, trig=.03)
# Y2 measured inputs (Y2.1+): share of instructions served at >= 60 % context, share of high-load runs the user ended
CTX = {'A 驾驭者': (.05, .8), 'B 手工匠': (.30, .3), 'C 行动者': (.05, .8), 'D 旁观者': (.30, .3), 'E 普通': (.20, .5),
       'F 普通+一档': (.12, .6), 'G 驾驭者·只做例行': (.05, .8), 'H 驾驭者·样本少': (.05, .8), 'I 像本机用户': (.05, .7)}
# Y6 measured inputs (Y2.0+): how many own tools the persona uses, and the share of medium/high problems that use one
OWN = {'A 驾驭者': (3, .3), 'B 手工匠': (0, 0), 'C 行动者': (3, .3), 'D 旁观者': (0, 0), 'E 普通': (1, .05),
       'F 普通+一档': (2, .15), 'G 驾驭者·只做例行': (3, .3), 'H 驾驭者·样本少': (3, .3), 'I 像本机用户': (2, .15)}
TOOLS = {'A 驾驭者': TOOLS_HI, 'B 手工匠': TOOLS_LO, 'C 行动者': TOOLS_HI, 'D 旁观者': TOOLS_LO,
         'E 普通': dict(su=(1, 0, 1), rules=.5, trig=.12), 'F 普通+一档': dict(su=(1, 1, 1), rules=.7, trig=.2),
         'G 驾驭者·只做例行': TOOLS_HI, 'H 驾驭者·样本少': TOOLS_HI, 'I 像本机用户': dict(su=(1, 1, 1), rules=.6, trig=.15)}


def verdict(r, sx):
    u = r.gauss(sx, .18)
    return 'U' if u > .66 else 'F' if u > .33 else 'N'


def shift(r, v, eps):
    if r.random() >= eps:
        return v
    return {'U': 'F', 'N': 'F'}.get(v) or r.choice('UN')


def ctx_load(r, name, n):
    hi, hand = CTX[name]
    high = sum(r.random() < hi for _ in range(n))
    runs = max(1, high // 4)
    handled = sum(r.random() < hand for _ in range(runs))
    return {'high_pct': 60, 'very_pct': 80, 'turns': n, 'high': high, 'very': high // 3, 'auto_compact': runs - handled,
            'compact': handled, 'clear': 0, 'episodes': {'handled': handled, 'auto': runs - handled, 'ended': 0, 'other': 0}}


def person(name, cfg, seed, root):
    r = random.Random(f'{name}-{seed}')
    n = cfg['n']
    levels = [LV[0]] * round(n * cfg['mix'][0]) + [LV[1]] * round(n * cfg['mix'][1])
    levels += [LV[2]] * (n - len(levels))
    probs, tmap, turns, pturns = [], {}, {}, []
    r2 = random.Random(f'{name}-{seed}-tools'); tc = TOOLS[name]
    r3 = random.Random(f'{name}-{seed}-own'); n_own, own_use = OWN[name]; k_own = 0
    for i, lv in enumerate(levels):
        pid = f'b01-S-{i:02d}'
        stages = {}
        for s in STAGES:
            if r.random() < NA_X[lv][s]:
                stages[s] = {'v': 'NA', 'why': ''}
            else:
                v = verdict(r, cfg['sx'])
                if NOISE:
                    v = shift(r, v, EPS_X[s])
                stages[s] = {'v': v, 'why': '', 'shared': False}
        y = {}
        for k in ['Y1', 'Y2', 'Y3', 'Y4', 'Y5', 'Y6']:
            if r.random() < NA_Y[lv]:
                y[k] = {'v': 'NA'}
            else:
                v = round(r.gauss(cfg['my'], .6)) + ((r.choice([-1, 1]) if r.random() < EPS_Y else 0) if NOISE else 0)
                y[k] = {'v': max(1, min(5, v))}
        per_trunk = []
        if lv == '高':
            for _ in range(r.randint(2, 4)):
                per_trunk.append({'②': shift(r, verdict(r, cfg['sx']), EPS_X['②'] if NOISE else 0),
                                  '④': shift(r, verdict(r, cfg['sx']), EPS_X['④'] if NOISE else 0)})
        good = sum(stages[s]['v'] == 'U' for s in STAGES)
        probs.append({'id': pid, 'project': 'sim', 'title': pid, 'demand': {'level': lv}, 'stages': stages,
                      'collab': {'v': lv != '低' and good >= 4 and r.random() < .5}, 'overcontrol': {'v': False},
                      'confirm_use': {'v': False}, 'work_type': '开发', 'y': y, 'per_trunk': per_trunk})
        used = lv != '低' and r2.random() < tc['trig']
        mine = n_own and lv != '低' and r3.random() < own_use
        for j in range(r.randint(1, 4)):          # instructions of this problem, with measured run length
            tid = f'sim#{i:02d}{j}'
            tmap[tid] = [pid]
            turns[tid] = [max(2, round(r.lognormvariate(0, 1.1) * cfg['at'])), int(r.random() < .1), 0]
            pt = {'tid': tid, 'y': {'tools': {'Skill': 1} if used and j == 0 else {}}}
            if mine and j == 0:
                pt['own'] = [f'own-{k_own % n_own}']; k_own += 1
            pturns.append(pt)
    T = {f'T{k}': {'score': max(1, min(5, round(1 + 4 * cfg['sx'] + r.gauss(0, .5))))} for k in range(1, 6)}
    d = Path(root, 'results'); d.mkdir(parents=True)
    (d / 'b01.result.json').write_text(json.dumps({'rubric_version': '5.0', 'y_rubric_version': 'Y2.2', 'rater_model': 'sim',
                                                   'lang': 'zh', 'problems': probs, 'turn_map': tmap, 'T': T}, ensure_ascii=False))
    par = max(1.0, r.gauss(cfg['fo'], .15))     # parallel lines (Y1.0+), same draw as the old fan-out
    ym = {'active_minutes': 300, 'active_sum': 300 * par, 'lines_minutes': 300, 'lines_sum': 300 * par, 'lines_scope': 'all', 'away_share': .5,
          'ai_hours': 10, 'ai_hours_present': 5,
          'context': ctx_load(r, name, len(turns)),
          'params': {'refs': {'at_lo_s': 45, 'at_hi_s': 10800, 'c_ref': 4, 'date': '2026-12-28'}}, 'turns': turns}
    Path(root, 'ym.json').write_text(json.dumps(ym))
    P = {f'p{k}': {'instruction_files': ['CLAUDE.md'] if k < round(10 * tc['rules']) else []} for k in range(10)}
    sk, ag, mc = tc['su']
    wb = {'user': {'skills': ['s'] * sk, 'agents': ['a'] * ag, 'mcp_servers': ['m'] * mc, 'plugins': []}, 'projects': P,
          'totals': {}, 'automation': {}}
    Path(root, 'wb.json').write_text(json.dumps(wb))
    dd = Path(root, 'data'); dd.mkdir()
    (dd / 'sim.json').write_text(json.dumps({'turns': pturns}))
    Path(root, 'own.json').write_text(json.dumps({'declared': True, 'rows': []}))
    (dd / 'manifest.json').write_text(json.dumps({'agent': 'claude', 'projects': {'sim': {'file': 'sim.json', 'turns': len(pturns)}}}))
    pr = subprocess.run([sys.executable, '-I', AGG, '--results', str(d), '--ymeasure', str(Path(root, 'ym.json')),
                    '--workbench', str(Path(root, 'wb.json')), '--manifest', str(dd / 'manifest.json'),
                    '--own-tools', str(Path(root, 'own.json')),
                    '--out', str(Path(root, 's.json'))], capture_output=True, text=True)
    if pr.returncode: raise SystemExit(pr.stderr)
    s = json.loads(Path(root, 's.json').read_text())
    y = s.get('y') or {}
    DIMS.setdefault(name, []).append({k: v['score'] for k, v in y['dims'].items()} | {'m3': (y.get('tools') or {}).get('score')})
    COV.setdefault(name, []).append({k: (v['n'], v['counted']) for k, v in y['dims'].items()})
    return s['total'], (s.get('y') or {}).get('total'), (s.get('y') or {}).get('level'), (s.get('y') or {}).get('quadrant')


DIMS = {}
COV = {}
out = {}
for name, cfg in PERSONAS.items():
    xs, ys, lvs, qs = [], [], [], []
    for seed in range(SEEDS):
        with tempfile.TemporaryDirectory() as t:
            x, y, lv, q = person(name, cfg, seed, t)
        xs.append(x); ys.append(y); lvs.append(lv); qs.append(q)
    out[name] = dict(xs=xs, ys=ys, lvs=lvs, qs=qs)
    nn = sum(y is None for y in ys)
    if nn:
        print(f"  {name}: {nn}/{len(ys)} runs without a Y total; e.g.", [c for c, y in zip(COV[name], ys) if y is None][0])
    ys = [y for y in ys if y is not None] or [0]
    from collections import Counter
    print(f"{name:<16} X {st.mean(xs):5.1f} ±{st.pstdev(xs):4.1f} [{min(xs):5.1f}–{max(xs):5.1f}]   "
          f"Y {st.mean(ys):5.1f} ±{st.pstdev(ys):4.1f} [{min(ys):5.1f}–{max(ys):5.1f}]   "
          f"等级 {dict(Counter(lvs))}   象限 {dict(Counter(qs))}", flush=True)
for name, rows in DIMS.items():
    print(f"  {name:<16} " + ' '.join(f"{k}={st.mean([x[k] for x in rows if x[k] is not None] or [-0.01]) * 100:4.0f}" for k in rows[0]))
Path(sys.argv[4] if len(sys.argv) > 4 else 'sim_out.json').write_text(json.dumps(out, ensure_ascii=False))
