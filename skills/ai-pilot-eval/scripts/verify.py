#!/usr/bin/env python3
"""Check a rater's result against its batch. Exit code 0 = valid.

Usage: verify.py --batch bNN.json --result bNN.result.json [--rerate]
  --rerate: the result re-rates given problems (sample mode); turn_map is not required.
When the batch's turns carry `y` fields (extracted without --no-y), every problem must also have
the AI Proficiency fields of rubric-y.md: work_type and Y1–Y6.
Every /goal or /loop turn must be listed once in some problem's `long_runs`, with the basis its input states
(充分 / 部分 / 简单, rubric.md "长程命令") and a reason.
"""
import argparse
import json
import sys

LEVELS = {'低', '中', '高'}
VALS = {'U', 'F', 'N', 'NA'}
STAGES = ['①', '②', '③', '④', '⑤']
FEATS = ['不确定性', '主干决定数', '后果', '新颖度', '冲突']
YDIMS = ['Y1', 'Y2', 'Y3', 'Y4', 'Y5', 'Y6']
WORK = {'开发', '设计', '研究', '日常'}
LONG_CMDS = ('/goal', '/loop')          # long-running commands whose input basis is rated (rubric.md)
LONG_BASIS = {'充分', '部分', '简单'}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--batch', required=True)
    ap.add_argument('--result', required=True)
    ap.add_argument('--rerate', action='store_true')
    a = ap.parse_args()
    batch = json.load(open(a.batch))
    if isinstance(batch, list):                        # sample file: [{id, turns:[…]}]
        turns = {t['tid']: t for p in batch for t in p['turns']}
    else:
        turns = {t['tid']: t for ts in batch.values() for t in ts}
    res = json.load(open(a.result))
    errs = []
    want_y = any('y' in t for t in turns.values())
    if want_y and not res.get('y_rubric_version'):
        errs.append('y_rubric_version missing: the batch carries Y evidence, so rate rubric-y.md too')

    def quote_ok(q, tid):
        if not q:
            return True
        src = [turns[tid]] if tid in turns else list(turns.values())
        parts = [p.strip() for p in q.replace('…', '...').split('...') if p.strip()]
        return any(all(p in (t.get('user', '') + ' '.join(t.get('answers', []))) for p in parts) for t in src)

    ids = set()
    for p in res.get('problems', []):
        pid = p.get('id', '?')
        if pid in ids:
            errs.append(f'{pid}: duplicate id')
        ids.add(pid)
        d = p.get('demand', {})
        if d.get('level') not in LEVELS:
            errs.append(f'{pid}: demand.level must be 低/中/高')
        if any(not isinstance(d.get(f), int) or not 0 <= d[f] <= 2 for f in FEATS):
            errs.append(f'{pid}: demand features must be ints 0–2')
        else:
            tot = sum(d[f] for f in FEATS)
            exp = '低' if tot <= 3 else '中' if tot <= 6 else '高'
            if d['后果'] == 2 and exp == '低':
                exp = '中'
            raised = exp == '低' and d.get('level') == '中' and str(d.get('raise') or '').strip()
            if d.get('level') != exp and not raised:
                errs.append(f'{pid}: level {d.get("level")} does not match feature total {tot} (expected {exp}'
                            f'{"; raising 低 to 中 needs demand.raise" if exp == "低" and d.get("level") == "中" else ""})')
            if d.get('level') == '低' and not str(d.get('why_low') or '').strip():
                errs.append(f'{pid}: 低 problem needs demand.why_low (why the error is visible at a glance, '
                            f'the result is only for the user, and undo is cheap)')
        for flag in ('collab', 'overcontrol', 'confirm_use'):
            f = p.get(flag)
            if not isinstance(f, dict) or not isinstance(f.get('v'), bool):
                errs.append(f'{pid}: {flag} must be {{"v": true|false}}')
            elif f['v'] and not quote_ok(f.get('quote'), f.get('tid')):
                errs.append(f'{pid}: {flag} quote not verbatim')
        st = p.get('stages', {})
        for s in STAGES:
            v = st.get(s, {})
            if v.get('v') not in VALS:
                errs.append(f'{pid}: stage {s} value missing/invalid')
                continue
            if v.get('tid') and v['tid'] not in turns:
                errs.append(f'{pid}: stage {s} tid {v["tid"]} not in batch')
            if not quote_ok(v.get('quote'), v.get('tid')):
                errs.append(f'{pid}: stage {s} quote not verbatim: {str(v.get("quote"))[:40]}')
        sv = {s: st.get(s, {}).get('v') for s in STAGES}
        trunk = p.get('trunk_decisions') or []
        if d.get('level') == '低':
            for s in ('③', '⑤'):
                if sv[s] not in (None, 'NA'):
                    errs.append(f'{pid}: low-demand problem must have {s} = NA')
        elif (sv['③'] == 'NA') != (sv['⑤'] == 'NA'):
            # on 中/高 problems only a 问答/探索类 problem makes ③ and ⑤ NA, and it makes both NA
            errs.append(f'{pid}: 中/高 problem has ③={sv["③"]} but ⑤={sv["⑤"]}; '
                        f'both are NA only for a 问答/探索类 problem, otherwise ⑤ applies (no closure = N)')
        for s in ('②', '④'):
            if not trunk and sv[s] in ('F', 'N'):
                errs.append(f'{pid}: {s}={sv[s]} but trunk_decisions is empty; '
                            f'list the trunk decision, or use NA (U only for a stated hypothesis / Q&A follow-up)')
            if trunk and sv[s] == 'NA':
                errs.append(f'{pid}: trunk_decisions present, so {s} applies and cannot be NA')
        if want_y:
            if p.get('work_type') not in WORK:
                errs.append(f'{pid}: work_type must be 开发/设计/研究/日常')
            y = p.get('y') or {}
            for k in YDIMS:
                v = y.get(k) or {}
                if not (v.get('v') == 'NA' or (isinstance(v.get('v'), int) and not isinstance(v.get('v'), bool) and 1 <= v['v'] <= 5)):
                    errs.append(f'{pid}: y.{k}.v must be an integer 1–5 or "NA"')
                elif v.get('tid') and v['tid'] not in turns:
                    errs.append(f'{pid}: y.{k} tid {v["tid"]} not in batch')
                elif v.get('v') != 'NA' and not v.get('why'):
                    errs.append(f'{pid}: y.{k} needs a why')
        if d.get('level') == '高':
            pt = p.get('per_trunk') or []
            if not pt:
                errs.append(f'{pid}: high-demand problem needs per_trunk')
            elif len(pt) != len(trunk):
                errs.append(f'{pid}: per_trunk has {len(pt)} entries but trunk_decisions has {len(trunk)}')
            elif any(x.get(s) not in ('U', 'F', 'N') for x in pt for s in ('②', '④')):
                errs.append(f'{pid}: every per_trunk entry needs ② and ④ as U/F/N')
    tagged = {}
    for p in res.get('problems', []):
        for lr in p.get('long_runs') or []:
            tid = lr.get('tid')
            if tid not in turns:
                errs.append(f"{p.get('id')}: long_runs tid {tid} not in batch")
            elif not turns[tid].get('user', '').startswith(LONG_CMDS):
                errs.append(f"{p.get('id')}: long_runs tid {tid} is not a {'/'.join(LONG_CMDS)} turn")
            elif tid in tagged:
                errs.append(f"{p.get('id')}: long_runs tid {tid} already listed in {tagged[tid]}")
            if lr.get('basis') not in LONG_BASIS:
                errs.append(f"{p.get('id')}: long_runs basis must be 充分/部分/简单, got {lr.get('basis')}")
            if not str(lr.get('why') or '').strip():
                errs.append(f"{p.get('id')}: long_runs {tid} needs a why")
            tagged.setdefault(tid, p.get('id'))
    untagged = [t for t, v in turns.items() if v.get('user', '').startswith(LONG_CMDS) and t not in tagged]
    if untagged:
        errs.append(f'{len(untagged)} /goal or /loop turns are missing from long_runs, e.g. {untagged[:3]}')
    if not a.rerate:
        tm = res.get('turn_map', {})
        missing = [t for t in turns if t not in tm]
        if missing:
            errs.append(f'turn_map misses {len(missing)} tids, e.g. {missing[:3]}')
        bad = [x for v in tm.values() for x in v if x not in ids]
        if bad:
            errs.append(f'turn_map points to unknown problem ids, e.g. {bad[:3]}')
        for k in ('T1', 'T2', 'T3', 'T4', 'T5'):
            if not isinstance(res.get('T', {}).get(k, {}).get('score'), (int, float)):
                errs.append(f'T.{k}.score missing')
    for e in errs[:40]:
        print('ERROR', e)
    print(f'{len(res.get("problems", []))} problems, {len(errs)} errors')
    sys.exit(1 if errs else 0)


if __name__ == '__main__':
    main()
