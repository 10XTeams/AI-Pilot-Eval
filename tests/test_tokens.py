"""Token use: captured per turn by the extractors, kept out of what raters read, summarised by aggregate.py."""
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


ex = load_mod('ti_ex_tok', 'extract.py')
agg = load_mod('ti_agg_tok', 'aggregate.py')


def iso(t):
    return t.strftime('%Y-%m-%dT%H:%M:%S.000Z')


class TestClaudeTokens(unittest.TestCase):
    def test_usage_is_deduplicated_attributed_and_kept_out_of_turns(self):
        t0 = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(hours=2)
        u1 = {'input_tokens': 10, 'cache_read_input_tokens': 1000, 'cache_creation_input_tokens': 200, 'output_tokens': 50}
        u2 = {'input_tokens': 5, 'cache_read_input_tokens': 3000, 'cache_creation_input_tokens': 0, 'output_tokens': 70}
        lines = [
            {'type': 'user', 'timestamp': iso(t0), 'message': {'content': '把首页按钮改成蓝色'}, 'entrypoint': 'cli'},
            # one reply logged once per content block, each line repeating the same usage: counted once
            {'type': 'assistant', 'timestamp': iso(t0 + timedelta(seconds=5)),
             'message': {'id': 'msg_a', 'model': 'claude-opus-5-5', 'usage': u1, 'content': [{'type': 'text', 'text': '好的'}]}},
            {'type': 'assistant', 'timestamp': iso(t0 + timedelta(seconds=6)),
             'message': {'id': 'msg_a', 'model': 'claude-opus-5-5', 'usage': u1, 'content': [{'type': 'tool_use', 'name': 'Edit', 'input': {}}]}},
            {'type': 'assistant', 'timestamp': iso(t0 + timedelta(seconds=7)),
             'message': {'id': 'msg_err', 'model': '<synthetic>', 'usage': u2, 'content': []}},
            {'type': 'user', 'timestamp': iso(t0 + timedelta(minutes=5)), 'message': {'content': '再把字号调大'}},
            {'type': 'assistant', 'timestamp': iso(t0 + timedelta(minutes=5, seconds=3)),
             'message': {'id': 'msg_b', 'model': 'claude-haiku-5-5', 'usage': u2, 'content': [{'type': 'text', 'text': '已调整'}]}},
        ]
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / 'projects' / '-Users-me-demo'
            proj.mkdir(parents=True)
            sess = proj / 'abcdef12-0000-0000-0000-000000000000.jsonl'
            sess.write_text('\n'.join(json.dumps(x) for x in lines) + '\n')
            # a subagent call during the first instruction
            sub = proj / sess.stem / 'subagents'
            sub.mkdir(parents=True)
            (sub / 'agent-1.jsonl').write_text(json.dumps(
                {'type': 'assistant', 'timestamp': iso(t0 + timedelta(seconds=30)), 'isSidechain': True,
                 'message': {'id': 'msg_sub', 'model': 'claude-haiku-5-5', 'usage': u2, 'content': []}}) + '\n')
            out = Path(td) / 'data'
            r = subprocess.run([sys.executable, '-X', 'utf8', '-I', str(SCRIPTS / 'extract.py'), '--out', str(out), '--days', '2',
                                '--projects-dir', str(Path(td) / 'projects')], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            m = json.loads((out / 'manifest.json').read_text())
            (name, p), = m['projects'].items()
            blob = json.loads((out / p['file']).read_text())
            self.assertTrue(all('_tok' not in t and 'usage' not in t for t in blob['turns']))
            usage = blob['usage']
            first, second = blob['turns'][0]['tid'], blob['turns'][1]['tid']
            day = (t0 + timedelta(seconds=5)).astimezone().date().isoformat()
            rows1 = {r[1]: r[2:] for r in usage[first]}
            self.assertEqual(rows1['claude-opus-5-5'], [10, 1000, 200, 50, 1])   # msg_a once, not twice
            self.assertEqual(rows1['claude-haiku-5-5'], [5, 3000, 0, 70, 1])     # the subagent call
            self.assertNotIn('<synthetic>', rows1)
            self.assertEqual([r[1:] for r in usage[second]], [['claude-haiku-5-5', 5, 3000, 0, 70, 1]])
            self.assertEqual(usage[first][0][0], day)


class TestTokenSummary(unittest.TestCase):
    def test_summary_scopes_to_rated_turns_and_splits_shared_turns(self):
        today = datetime.now().date()
        d1, d2 = (today - timedelta(days=2)).isoformat(), today.isoformat()
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            usage = {'claude:p#0001': [[d1, 'claude-opus-5-5', 100, 800, 50, 50, 2]],
                     'claude:p#0002': [[d2, 'claude-haiku-5-5', 10, 80, 0, 10, 1]],
                     'claude:p#0003': [[d2, 'claude-opus-5-5', 1, 1, 1, 1, 1]]}    # not rated: left out
            (d / 'p.json').write_text(json.dumps({'project': 'claude:p', 'turns': [], 'usage': usage}))
            (d / 'q.json').write_text(json.dumps({'project': 'copilot:q', 'turns': []}))
            (d / 'manifest.json').write_text(json.dumps({
                'since': d1, 'until': d2, 'agent': 'multi',
                'agents': [{'id': 'claude-code', 'label': 'claude', 'name': 'Claude Code'},
                           {'id': 'github-copilot', 'label': 'copilot', 'name': 'GitHub Copilot (VS Code)'}],
                'projects': {'claude:p': {'file': 'p.json', 'turns': 3}, 'copilot:q': {'file': 'q.json', 'turns': 1}}}))
            tmap = {'claude:p#0001': ['A', 'B'], 'claude:p#0002': ['B'], 'copilot:q#0001': ['C']}
            st = {s: {'v': 'U'} for s in '①②③④⑤'}
            problems = [{'id': 'A', 'demand': {'level': '高'}, 'stages': st, 'per_trunk': []},
                        {'id': 'B', 'demand': {'level': '低'}, 'stages': st, 'per_trunk': []},
                        {'id': 'C', 'demand': {'level': '中'}, 'stages': st, 'per_trunk': []}]
            t = agg.token_summary([d / 'manifest.json'], tmap, problems)
        self.assertEqual(t['totals']['tokens'], 1000 + 100)
        self.assertEqual(t['totals']['calls'], 3)
        self.assertEqual(t['totals']['active_days'], 2)
        self.assertEqual([x['day'] for x in t['days']], [d1, (today - timedelta(days=1)).isoformat(), d2])
        self.assertEqual(t['levels']['高']['tokens'], 500)          # turn 1 split between A and B
        self.assertEqual(t['levels']['低']['tokens'], 600)
        ags = {a['agent']: a for a in t['agents']}
        self.assertTrue(ags['claude']['recorded'])
        self.assertFalse(ags['copilot']['recorded'])                 # rated, but its logs keep no tokens
        self.assertEqual(t['models'][0]['model'], 'claude-opus-5-5')



class TestParallelLines(unittest.TestCase):
    def run_ymeasure(self, subs):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / 'manifest.json').write_text(json.dumps({'projects': {'p': {'file': 'p.json', 'sessions': {'s1': {}}}}}))
            act = {'p': {'s1': {'human': [[0, 'msg'], [300, 'msg'], [600, 'msg']], 'act': [[0, 600]], 'main': [[0, 600]],
                                'subs': subs, 'waits': []}}}
            (d / 'activity.json').write_text(json.dumps(act))
            r = subprocess.run([sys.executable, '-X', 'utf8', '-I', str(SCRIPTS / 'ymeasure.py'), '--data', str(d), '--out', str(d / 'y.json')],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            return json.loads((d / 'y.json').read_text())

    def test_concurrent_subagents_in_one_conversation_count_as_parallel_lines(self):
        y = self.run_ymeasure([[[60, 300]], [[60, 300]], [[60, 300]]])     # three subagents at once for 4 minutes
        self.assertEqual(y['fo_obs'], 1.0)                                 # one session
        self.assertEqual(y['lines'], 1.8)                                  # (1 + 4 x 3 + 5 x 1) / 10 minutes

    def test_one_foreground_subagent_is_still_one_line(self):
        y = self.run_ymeasure([[[60, 300]]])
        self.assertEqual(y['lines'], 1.0)



class TestToolMeasure(unittest.TestCase):
    def test_setup_and_use_on_medium_and_high_problems_only(self):
        wb = {'user': {'skills': ['a'], 'agents': [], 'mcp_servers': [], 'plugins': [{'skills': 0, 'agents': 2, 'mcp': 0}]},
              'projects': {'p1': {'instruction_files': ['CLAUDE.md']}, 'p2': {'instruction_files': []}}}
        problems = [{'id': f'P{i}', 'demand': {'level': '中' if i < 10 else '低'}} for i in range(14)]
        tmap = {f't{i}': [f'P{i}'] for i in range(14)}
        uses = {'t0': (True, False, False), 't1': (False, True, False), 't10': (True, True, True)}   # t10 is low-demand
        m = agg.tool_measure(problems, tmap, uses, wb)
        self.assertEqual(m['setup']['score'], round((1 + 1 + 0 + .5) / 4, 3))   # skill yes, agent via plugin, no MCP, 1 of 2 projects
        self.assertEqual(m['trigger']['base'], 10)                              # low-demand problems are not in the base
        self.assertEqual(m['trigger']['share'], .2)
        self.assertEqual(m['trigger']['score'], 1.0)                            # 20% earns the full part
        self.assertEqual(m['score'], round((.625 + 1) / 2, 3))



class TestLongRunsMidHighOnly(unittest.TestCase):
    def test_low_demand_problems_do_not_count_for_long_runs(self):
        mk = lambda lv, v: {'demand': {'level': lv}, 'y': {'Y5': {'v': v}, 'Y2': {'v': v}}}
        d = agg.ydims([mk('低', 1), mk('中', 5), mk('高', 5)])
        self.assertEqual(d['Y5']['n'], 2)               # the low-demand problem is left out
        self.assertEqual(d['Y5']['behavior'], 1.0)
        self.assertEqual(d['Y2']['n'], 3)               # other dimensions still count every problem


if __name__ == '__main__':
    unittest.main()
