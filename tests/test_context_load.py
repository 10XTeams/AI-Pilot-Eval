"""Y2 context load (Y2.1): per-instruction context peak and automatic compactions from the transcripts,
high-load runs and how they ended (ymeasure.py), and the measured part and cap of Y2 (aggregate.py)."""
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / 'skills' / 'ai-pilot-eval' / 'scripts'


def load_mod(name, filename):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ex = load_mod('ti_ex_ctx', 'extract.py')
ym = load_mod('ti_ym_ctx', 'ymeasure.py')
agg = load_mod('ti_agg_ctx', 'aggregate.py')


def iso(t):
    return t.strftime('%Y-%m-%dT%H:%M:%S.000Z')


def usage(prompt):
    return {'input_tokens': 10, 'cache_read_input_tokens': prompt - 10, 'cache_creation_input_tokens': 0, 'output_tokens': 5}


class TestWindow(unittest.TestCase):
    def test_window_by_model_and_observed_prompt(self):
        self.assertEqual(ex.ctx_window('claude-opus-5-5'), 1_000_000)
        self.assertEqual(ex.ctx_window('claude-haiku-4-5'), 200_000)
        self.assertEqual(ex.ctx_window('claude-sonnet-4-6[1m]'), 1_000_000)
        self.assertEqual(ex.ctx_window('claude-haiku-4-5', 300_000), 1_000_000)    # a bigger prompt proves a bigger window
        self.assertEqual(ex.ctx_pct('claude-opus-5-5', 650_000), 65)
        self.assertIsNone(ex.ctx_pct('claude-opus-5-5', 0))


class TestExtract(unittest.TestCase):
    def test_ctx_and_auto_compaction_on_the_turn(self):
        t0 = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(hours=2)
        lines = [
            {'type': 'user', 'timestamp': iso(t0), 'message': {'content': '重构登录模块'}, 'entrypoint': 'cli'},
            {'type': 'assistant', 'timestamp': iso(t0 + timedelta(seconds=5)),
             'message': {'id': 'a', 'model': 'claude-opus-5-5', 'usage': usage(640_000), 'content': [{'type': 'text', 'text': '好'}]}},
            # a subagent's big context is its own, not the user's
            {'type': 'assistant', 'timestamp': iso(t0 + timedelta(seconds=6)), 'isSidechain': True,
             'message': {'id': 's', 'model': 'claude-opus-5-5', 'usage': usage(990_000), 'content': []}},
            {'type': 'system', 'subtype': 'compact_boundary', 'timestamp': iso(t0 + timedelta(seconds=9)),
             'compactMetadata': {'trigger': 'auto', 'preTokens': 700_000}},
            {'type': 'user', 'timestamp': iso(t0 + timedelta(minutes=3)),
             'message': {'content': '<command-name>/compact</command-name><command-args></command-args>'}},
            {'type': 'user', 'timestamp': iso(t0 + timedelta(minutes=4)), 'message': {'content': '继续写测试'}},
            {'type': 'assistant', 'timestamp': iso(t0 + timedelta(minutes=4, seconds=5)),
             'message': {'id': 'b', 'model': 'claude-opus-5-5', 'usage': usage(50_000), 'content': [{'type': 'text', 'text': '好'}]}},
        ]
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / 'projects' / '-Users-me-demo'
            proj.mkdir(parents=True)
            (proj / 'abcdef12-0000-0000-0000-000000000000.jsonl').write_text('\n'.join(json.dumps(x) for x in lines) + '\n')
            out = Path(td) / 'data'
            r = subprocess.run([sys.executable, '-X', 'utf8', '-I', str(SCRIPTS / 'extract.py'), '--out', str(out), '--days', '2',
                                '--projects-dir', str(Path(td) / 'projects')], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            m = json.loads((out / 'manifest.json').read_text())
            (_, p), = m['projects'].items()
            t1, t2 = json.loads((out / p['file']).read_text())['turns']
            self.assertEqual(t1['y']['ctx'], 70)       # the compaction's preTokens, above the last call's 64 %
            self.assertEqual(t1['y']['ac'], 1)
            self.assertEqual(t2['y']['ctx'], 5)
            self.assertNotIn('ac', t2['y'])
            self.assertEqual(t2['y']['pre'], ['/compact'])


def turn(sess, minute, ctx=None, pre=None, ac=0):
    y = {}
    if ctx:
        y['ctx'] = ctx
    if pre:
        y['pre'] = pre
    if ac:
        y['ac'] = ac
    return {'session': sess, 'ts': f'2026-12-01T10:{minute:02d}', 'y': y}


class TestContextLoad(unittest.TestCase):
    def measure(self, turns):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / 'p.json').write_text(json.dumps({'turns': turns}))
            return ym.context_load(d, {'projects': {'p': {'file': 'p.json'}}})

    def test_runs_and_how_they_end(self):
        c = self.measure([
            # s1: a high run the user ends with /compact, then one that ran full on its own
            turn('s1', 0, 30), turn('s1', 1, 65), turn('s1', 2, 70), turn('s1', 3, 10, ['/compact']),
            turn('s1', 4, 62), turn('s1', 5, 85, ac=1), turn('s1', 6, 12),
            # s2 ends high; s3 opens with /clear right after: handled
            turn('s2', 10, 75), turn('s3', 20, 5, ['/clear']),
            # s4 ends high and nothing follows: ended
            turn('s4', 40, 66),
        ])
        self.assertEqual((c['turns'], c['high'], c['very']), (10, 6, 1))
        self.assertEqual(c['episodes'], {'handled': 2, 'auto': 1, 'ended': 1, 'other': 0})
        self.assertEqual((c['compact'], c['clear'], c['auto_compact']), (1, 1, 1))


class TestScore(unittest.TestCase):
    def ymeas(self, turns, high, handled=0, auto=0):
        return {'context': {'high_pct': 60, 'very_pct': 80, 'turns': turns, 'high': high, 'very': 0,
                            'auto_compact': auto, 'compact': handled, 'clear': 0,
                            'episodes': {'handled': handled, 'auto': auto, 'ended': 0, 'other': 0}}}

    def test_load_scale_and_handling(self):
        self.assertIsNone(agg.context_measure(self.ymeas(20, 0)))                # too few readings
        self.assertEqual(agg.context_measure(self.ymeas(100, 10))['score'], 1.0)  # 10 %: still full
        self.assertEqual(agg.context_measure(self.ymeas(100, 25))['load'], 0.5)
        m = agg.context_measure(self.ymeas(100, 25, handled=1, auto=3))
        self.assertEqual(m['handling'], 0.25)
        self.assertEqual(m['score'], round(0.7 * 0.5 + 0.3 * 0.25, 3))
        self.assertIsNone(agg.context_measure(self.ymeas(100, 25, handled=1, auto=1))['handling'])  # < 3 runs

    def test_often_above_60_caps_y2(self):
        probs = [{'id': f'p{i}', 'demand': {'level': '中'}, 'stages': {}, 'work_type': '开发',
                  'y': {'Y2': {'v': 5}}} for i in range(4)]
        ys = agg.y_summary(probs, {}, self.ymeas(100, 45, handled=5, auto=0), None, None)
        d = ys['dims']['Y2']
        self.assertTrue(ys['context']['often'])
        self.assertEqual(d['score'], agg.Y2_CAP)           # 0.5 × 1 + 0.5 × 0.3 = 0.65, capped at 0.5
        ys = agg.y_summary(probs, {}, self.ymeas(100, 5), None, None)
        self.assertEqual(ys['dims']['Y2']['score'], 1.0)


if __name__ == '__main__':
    unittest.main()
