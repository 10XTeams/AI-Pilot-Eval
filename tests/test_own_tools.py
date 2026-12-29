"""Rubric v5.0 / Y2.0: the user's own tools (Step 1c), Y6 measured, long runs judged on their input, new weights."""
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / 'skills' / 'ai-pilot-eval' / 'scripts'


def load(name, fn):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / fn)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


tools = load('ti_tools_t', 'tools.py')
agg = load('ti_agg_own', 'aggregate.py')


def turn(tid, user, **kw):
    return {'tid': tid, 'ts': '2026-12-10T08:00', 'session': 's', 'user': user, **kw}


class TestTools(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / 'data'
        self.data.mkdir()
        turns = [
            turn('p#0001', '/opera:spec-consistency', skills=['opera:spec-consistency']),
            turn('p#0002', 'go', skills=['opera:next'], subagents=['opera:writer', 'general-purpose']),
            turn('p#0003', 'check the page', y={'tools': {'mcp:plugin_playwright_playwright': 2}}),
            turn('p#0004', 'make a chart', skills=['dataviz']),
            turn('p#0005', '/goal finish it', skills=['my-review']),
            turn('p#0006', '/compact'),
        ]
        (self.data / 'p.json').write_text(json.dumps({'project': 'p', 'turns': turns}))
        (self.data / 'manifest.json').write_text(json.dumps({'projects': {'p': {'file': 'p.json', 'cwd': '/x/p'}}}))
        self.wb = {'totals': {'own_plugins': ['opera']},
                   'user': {'plugins': [{'name': 'opera', 'local': True}, {'name': 'playwright', 'marketplace': 'official', 'local': False}],
                            'skills': ['dataviz']},
                   'projects': {'p': {'skills': ['my-review'], 'git': {'own_share': 0.9}}}}

    def tearDown(self):
        self.tmp.cleanup()

    def test_rows_group_by_plugin_with_source_only(self):
        _, rows = tools.collect(self.data, self.wb)
        by = {(r['kind'], r['name']): r for r in rows}
        self.assertEqual(set(by), {('plugin', 'opera'), ('plugin', 'playwright'), ('skill', 'dataviz'),
                                   ('skill', 'my-review'), ('agent', 'general-purpose')})
        self.assertEqual(by[('plugin', 'opera')]['items'], ['agent:opera:writer', 'skill:opera:next', 'skill:opera:spec-consistency'])
        self.assertEqual(by[('plugin', 'opera')]['source_hint'], '从本地文件夹安装的插件')
        self.assertEqual(by[('agent', 'general-purpose')]['source_hint'], '内置')
        for r in rows:                                                    # nothing is pre-selected as the user's
            self.assertNotIn('detected', r)
            self.assertNotIn('own', r)

    def test_confirm_marks_turns(self):
        wbf = Path(self.tmp.name) / 'wb.json'
        wbf.write_text(json.dumps(self.wb))
        _, rows = tools.collect(self.data, self.wb)
        n = next(r['n'] for r in rows if r['name'] == 'opera')
        out = Path(self.tmp.name) / 'own.json'
        subprocess.run([sys.executable, '-X', 'utf8', '-I', str(SCRIPTS / 'tools.py'), '--data', str(self.data), '--workbench', str(wbf),
                        '--own', str(n), '--out', str(out)], check=True, capture_output=True)
        t = {x['tid']: x for x in json.loads((self.data / 'p.json').read_text())['turns']}
        self.assertEqual(t['p#0001']['own'], ['opera:spec-consistency'])
        self.assertEqual(t['p#0002']['own'], ['opera:next', 'opera:writer'])
        self.assertNotIn('own', t['p#0005'])
        o = json.loads(out.read_text())
        self.assertTrue(o['declared'])
        # the user wrote none of them: marks are cleared; "detected" no longer exists
        subprocess.run([sys.executable, '-X', 'utf8', '-I', str(SCRIPTS / 'tools.py'), '--data', str(self.data), '--workbench', str(wbf),
                        '--own', 'none', '--out', str(out)], check=True, capture_output=True)
        t = {x['tid']: x for x in json.loads((self.data / 'p.json').read_text())['turns']}
        self.assertFalse(any('own' in x for x in t.values()))
        self.assertEqual(json.loads(out.read_text())['mode'], 'none')
        r = subprocess.run([sys.executable, '-X', 'utf8', '-I', str(SCRIPTS / 'tools.py'), '--data', str(self.data), '--workbench', str(wbf),
                            '--own', 'detected', '--out', str(out)], capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)


def prob(pid, level, **kw):
    return {'id': pid, 'demand': {'level': level}, 'stages': {s: {'v': 'F'} for s in agg.ST}, **kw}


class TestScoring(unittest.TestCase):
    def test_weights(self):
        self.assertEqual(sum(agg.YW.values()), 100)
        self.assertEqual(agg.YW['Y5'], 25)
        self.assertEqual((agg.YW['Y1'], agg.YW['Y3']), (10, 10))

    def test_own_measure(self):
        probs = [prob(f'p{i}', '中') for i in range(10)] + [prob('low', '低')]
        tmap = {f't{i}': [f'p{i}'] for i in range(10)} | {'tl': ['low']}
        tt = {'t0': {'own': {'a'}}, 't1': {'own': {'a', 'b'}}, 'tl': {'own': {'c'}}}
        m = agg.own_measure(probs, tmap, tt)
        self.assertEqual(m['built']['n'], 3)                 # a, b, c: three own tools used
        self.assertEqual(m['built']['score'], 1.0)
        self.assertEqual(m['use']['used'], 2)                 # 2 of 10 medium/high problems
        self.assertEqual(m['use']['score'], 1.0)              # 20% earns all
        one = agg.own_measure(probs, tmap, {'t0': {'own': {'a'}}})
        self.assertEqual(one['built']['score'], 0.5)
        self.assertEqual(one['use']['score'], 0.5)
        few = agg.own_measure(probs[:5], {'t0': ['p0']}, {'t0': {'own': {'a'}}})
        self.assertIsNone(few['use'])                         # fewer than 10 medium/high problems: built only

    def test_y6_and_y5_in_summary(self):
        def yv(v):
            return {k: {'v': v} for k in agg.YD}
        probs = [prob(f'p{i}', '中', y=yv(3)) for i in range(12)]
        probs[0]['long_runs'] = [{'tid': 'bare', 'basis': '简单', 'why': 'x'}]
        tmap = {f't{i}': [f'p{i}'] for i in range(12)} | {'bare': ['p0']}
        ym = {'active_minutes': 0, 'params': {'refs': {'at_lo_s': 45, 'at_hi_s': 10800, 'c_ref': 4, 'date': agg.YREFS_DATE}},
              'turns': {f't{i}': [120, 0, 0] for i in range(12)} | {'bare': [3600, 0, 0]}}
        tt = {'t0': {'used': {('skill', 'a')}, 'own': {'a'}, 'user': 'go'}}
        y = agg.y_summary(probs, tmap, ym, None, 50, {}, tt, {'declared': True, 'rows': []})
        self.assertLess(y['measured']['y5_p90_s'], 3600)      # the bare /goal hour is left out
        self.assertEqual(y['dims']['Y6']['mix'], 0.5)
        self.assertIsNotNone(y['dims']['Y6']['measured'])
        self.assertEqual(y['usage']['long_runs']['简单'], {'n': 1, 'secs': 3600})
        plain = agg.y_summary(probs, tmap, ym, None, 50, {}, tt, None)   # no Step 1c: behaviour only
        self.assertIsNone(plain['dims']['Y6']['measured'])

    def test_simple_projects_need_no_rules_file(self):
        stats = {'a': {'turns': 10, 'sessions': 5}, 'b': {'turns': 50, 'sessions': 2},
                 'c': {'turns': 50, 'sessions': 5}, 'd': {'turns': 50, 'sessions': 5}}
        probs = [prob('pc', '高'), prob('pd', '低')]
        tmap = {'c#0001': ['pc'], 'd#0001': ['pd']}
        self.assertEqual(agg.simple_projects(probs, tmap, stats), {'a': 'turns', 'b': 'sessions', 'd': 'low_only'})
        wb = {'user': {}, 'projects': {'a': {}, 'b': {}, 'c': {'instruction_files': ['CLAUDE.md']}, 'd': {}}}
        su = agg.tool_measure(probs, tmap, {}, wb, stats)['setup']
        self.assertEqual((su['projects'], su['with_rules'], su['rules_share']), (1, 1, 1.0))   # only c counts
        self.assertEqual(su['without_rules'], [])
        self.assertEqual(set(su['simple']), {'a', 'b', 'd'})

    def test_versions(self):
        self.assertEqual(agg.RUBRIC_VERSION, '5.0')
        self.assertEqual(agg.Y_RUBRIC_VERSION, 'Y2.2')
        rubric = (REPO / 'skills/ai-pilot-eval/references/rubric.md').read_text()
        for s in ('长程命令', '`own`', '"long_runs"'):
            self.assertIn(s, rubric)


class TestLongRunMeasure(unittest.TestCase):
    """Y2.2: Y5 from the P90 and P50 of run length weighted by time, the longest run left out."""
    def y5(self, minutes, fix=0):
        n = len(minutes)
        probs = [prob(f'p{i}', '中', y={k: {'v': 3} for k in agg.YD}) for i in range(n)]
        ym = {'params': {'refs': {'at_lo_s': 45, 'at_hi_s': 10800, 'c_ref': 4, 'date': agg.YREFS_DATE}},
              'turns': {f't{i}': [m * 60, fix, 0] for i, m in enumerate(minutes)}}
        return agg.y_summary(probs, {f't{i}': [f'p{i}'] for i in range(n)}, ym, None, 50)['measured']

    def test_weighted_percentile(self):
        xs = [2, 3, 5, 8, 10, 12, 15, 20, 25, 30]
        self.assertEqual((agg.wpct(xs, .5), agg.wpct(xs, .9)), (20, 30))

    def test_discussion_then_one_long_run_is_not_penalised(self):
        talk = [1, 2, 3]
        a = self.y5([2, 3, 5, 8, 10, 12, 15, 20, 25, 30] * 10)['y5']
        b = self.y5((talk * 7)[:20] * 10 + [180] * 10)['y5']
        c = self.y5((talk * 2)[:5] * 10 + [60] * 10)['y5']
        self.assertEqual((a, b, c), (0.636, 1.0, 0.8))
        self.assertEqual(self.y5(talk * 40 + [60] * 10)['y5'], c)      # more discussion, same score

    def test_single_long_run_does_not_decide(self):
        m = self.y5([2] * 95 + [240])
        self.assertEqual((m['y5_p90_s'], m['y5_p50_s'], m['y5_episodes']), (120, 120, 96))

    def test_gate_and_corrected(self):
        self.assertIsNone(self.y5([60] * 9)['y5'])
        self.assertIsNotNone(self.y5([60] * 10)['y5'])
        self.assertIsNone(self.y5([60] * 20, fix=1)['y5'])


class TestParallelWhileAway(unittest.TestCase):
    """Y2.0: parallel lines count over all AI work, including while the user is away."""
    def test_lines_count_unattended_subagents(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            t0 = 1_800_000_000
            act = {'p': {'s1': {'human': [[t0, 'msg']], 'act': [[t0, t0 + 7200]], 'main': [[t0, t0 + 120]],
                                'subs': [[[t0 + 120, t0 + 3720]], [[t0 + 120, t0 + 3720]], [[t0 + 120, t0 + 3720]]], 'waits': []}}}
            (d / 'activity.json').write_text(json.dumps(act))
            (d / 'p.json').write_text(json.dumps({'project': 'p', 'turns': []}))
            (d / 'manifest.json').write_text(json.dumps({'projects': {'p': {'file': 'p.json', 'sessions': {'s1': {}}}}}))
            subprocess.run([sys.executable, '-X', 'utf8', '-I', str(SCRIPTS / 'ymeasure.py'), '--data', str(d), '--out', str(d / 'ym.json')],
                           check=True, capture_output=True)
            ym = json.loads((d / 'ym.json').read_text())
            self.assertEqual(ym['lines_scope'], 'all')
            self.assertGreater(ym['lines'], 2.5)               # three subagents for an hour while the user was away
            self.assertGreaterEqual(ym['lines_minutes'], 60)
            self.assertLessEqual(ym['lines_present'] or 1, 1.5)

    def test_old_measure_is_stale(self):
        ym = {'lines': 2.0, 'lines_minutes': 100, 'lines_sum': 200, 'params': {'refs': {'at_lo_s': 45, 'at_hi_s': 10800, 'c_ref': 4, 'date': agg.YREFS_DATE}},
              'turns': {}}
        probs = [prob(f'p{i}', '中', y={k: {'v': 3} for k in agg.YD}) for i in range(4)]
        self.assertTrue(agg.y_summary(probs, {}, agg.merge_measure([ym]), None, 50)['refs_stale'])
        ym['lines_scope'] = 'all'
        y = agg.y_summary(probs, {}, agg.merge_measure([ym]), None, 50)
        self.assertFalse(y['refs_stale'])
        self.assertEqual(y['measured']['y4'], 0.5)             # 2 lines: log2(2) / log2(4)


class TestVerifyLongRuns(unittest.TestCase):
    def run_verify(self, problems):
        with tempfile.TemporaryDirectory() as d:
            batch = [{'id': 'p1', 'turns': [turn('x#1', '/goal 完成本次迭代'), turn('x#2', 'ok')]}]
            res = {'problems': problems}
            b, r = Path(d) / 'b.json', Path(d) / 'r.json'
            b.write_text(json.dumps(batch, ensure_ascii=False)); r.write_text(json.dumps(res, ensure_ascii=False))
            return subprocess.run([sys.executable, '-X', 'utf8', '-I', str(SCRIPTS / 'verify.py'), '--batch', str(b), '--result', str(r), '--rerate'],
                                  capture_output=True, text=True)

    def problem(self, long_runs):
        st = {s: {'v': 'NA'} for s in agg.ST}
        st['①'] = {'v': 'F'}
        return {'id': 'p1', 'demand': {f: 1 for f in agg.FEATURES} | {'level': '中'}, 'stages': st,
                'collab': {'v': False}, 'overcontrol': {'v': False}, 'confirm_use': {'v': False}, 'long_runs': long_runs}

    def test_goal_turn_must_be_tagged(self):
        out = self.run_verify([self.problem([])])
        self.assertIn('missing from long_runs', out.stdout)
        ok = self.run_verify([self.problem([{'tid': 'x#1', 'basis': '简单', 'why': '只要求完成迭代'}])])
        self.assertNotIn('long_runs', ok.stdout)
        bad = self.run_verify([self.problem([{'tid': 'x#2', 'basis': '很好', 'why': ''}])])
        self.assertIn('is not a /goal//loop turn', bad.stdout)
        self.assertIn('basis must be', bad.stdout)


if __name__ == '__main__':
    unittest.main()
