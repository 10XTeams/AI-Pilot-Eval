"""Y evidence from Codex and GitHub Copilot logs: tools (web search, MCP, image generation), questions to the
user, subagents, slash commands typed before an instruction (`pre`), the model "auto" resolved to, and how
y_enrich.py carries them into `y`."""
import importlib.util
import json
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


codex = load_mod('ti_codex_ev', 'extract_codex.py')
cli = load_mod('ti_cli_ev', 'extract_copilot_cli.py')
vsc = load_mod('ti_vsc_ev', 'extract_copilot.py')
ye = load_mod('ti_ye_ev', 'y_enrich.py')

T0 = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(hours=3)
SINCE, UNTIL = T0 - timedelta(days=1), T0 + timedelta(days=1)


def iso(sec):
    return (T0 + timedelta(seconds=sec)).strftime('%Y-%m-%dT%H:%M:%S.000Z')


def write_jsonl(path, rows):
    path.write_text('\n'.join(json.dumps(r, ensure_ascii=False) for r in rows) + '\n')
    return path


def item(sec, it):
    return {'type': 'event_msg', 'timestamp': iso(sec), 'payload': {'type': 'item_completed', 'item': it}}


class TestCodex(unittest.TestCase):
    def test_tools_questions_and_subagents(self):
        rows = [
            {'type': 'session_meta', 'timestamp': iso(0), 'payload': {'id': 'abcd1234', 'cwd': '/w/demo', 'originator': 'codex_cli_rs'}},
            {'type': 'turn_context', 'timestamp': iso(0), 'payload': {'model': 'gpt-6.2', 'effort': 'high'}},
            item(1, {'type': 'UserMessage', 'content': [{'type': 'text', 'text': '调研 3D 打印的尺寸'}]}),
            item(5, {'type': 'Extension', 'kind': 'web.search', 'query': 'figurine sizes'}),
            item(6, {'type': 'Extension', 'kind': 'web.search', 'query': 'sandstone'}),
            item(7, {'type': 'Extension', 'kind': 'image_gen.generation'}),
            item(8, {'type': 'McpToolCall', 'server': 'github', 'tool': 'get_issue'}),
            {'type': 'response_item', 'timestamp': iso(9), 'payload': {'type': 'function_call', 'name': 'request_user_input',
             'arguments': json.dumps({'questions': [{'question': '用哪种材质？', 'options': [{'label': '树脂'}, {'label': '砂岩'}]}]})}},
            {'type': 'response_item', 'timestamp': iso(10), 'payload': {'type': 'function_call', 'name': 'spawn_agent', 'arguments': '{}'}},
            item(20, {'type': 'AgentMessage', 'content': [{'type': 'text', 'text': '好的'}]}),
        ]
        with tempfile.TemporaryDirectory() as td:
            turns, _, _, skip = codex.extract_session(write_jsonl(Path(td) / 'r.jsonl', rows), SINCE, UNTIL)
        self.assertIsNone(skip)
        (t,) = turns
        self.assertEqual(t['tools'], {'WebSearch': 2, 'ImageGen': 1, 'mcp:github': 1})
        self.assertEqual(json.loads(t['asked'][0]), [{'q': '用哪种材质？', 'options': ['树脂', '砂岩']}])
        self.assertIn('subagent: spawn_agent', t['actions'])


class TestCopilotCli(unittest.TestCase):
    def test_pre_resolved_model_and_tools(self):
        def ev(sec, typ, data, **kw):
            return {'type': typ, 'timestamp': iso(sec), 'data': data, **kw}
        rows = [
            ev(0, 'session.start', {'context': {'cwd': '/w/demo'}}),
            ev(1, 'session.model_change', {'newModel': 'auto'}),
            ev(2, 'user.message', {'content': '/compact'}),
            ev(3, 'user.message', {'content': '/clear'}),
            ev(4, 'user.message', {'content': '修复登录页的报错'}),
            ev(5, 'session.auto_mode_resolved', {'chosenModel': 'mai-code-2-flash'}),
            ev(6, 'tool.execution_start', {'toolName': 'github-get_issue', 'mcpServerName': 'github', 'arguments': {}}),
            ev(7, 'tool.execution_start', {'toolName': 'web_fetch', 'arguments': {'url': 'https://example.com'}}),
            ev(9, 'assistant.message', {'content': '已修复'}),
            ev(10, 'user.message', {'content': '再跑一遍测试'}),
        ]
        with tempfile.TemporaryDirectory() as td:
            turns, _, _ = cli.from_events(write_jsonl(Path(td) / 'events.jsonl', rows), 'sess0001', SINCE, UNTIL)
        t1, t2 = turns
        self.assertEqual(t1['pre'], ['/compact', '/clear'])
        self.assertEqual(t1['model'], 'mai-code-2-flash')            # not "auto"
        self.assertEqual(t1['tools'], {'mcp:github': 1, 'WebSearch': 1})
        self.assertNotIn('pre', t2)                                   # commands go to the next instruction only
        self.assertEqual(t2['model'], 'mai-code-2-flash')
        self.assertTrue(t1['auto_model'] and t2['auto_model'])         # Copilot picked it, not the user

    def test_explicit_model_is_not_auto(self):
        rows = [{'type': 'session.model_change', 'timestamp': iso(1), 'data': {'newModel': 'claude-sonnet-5'}},
                {'type': 'user.message', 'timestamp': iso(2), 'data': {'content': '写测试'}}]
        with tempfile.TemporaryDirectory() as td:
            (t,) = cli.from_events(write_jsonl(Path(td) / 'events.jsonl', rows), 'sess0002', SINCE, UNTIL)[0]
        self.assertNotIn('auto_model', t)


class TestCopilotVSCode(unittest.TestCase):
    def test_auto_model_and_mcp_tool(self):
        p_mcp = {'kind': 'toolInvocationSerialized', 'toolId': 'mcp_github_get_issue', 'source': {'type': 'mcp', 'label': 'github'}}
        p_web = {'kind': 'toolInvocationSerialized', 'toolId': 'vscode_fetchWebPage_internal', 'source': {'type': 'internal'}}
        p_file = {'kind': 'toolInvocationSerialized', 'toolId': 'copilot_readFile', 'source': {'type': 'internal'}}
        self.assertEqual(vsc.tool_name(p_mcp), 'mcp:github')
        self.assertEqual(vsc.tool_name(p_web), 'WebSearch')
        self.assertIsNone(vsc.tool_name(p_file))
        req = {'requestId': 'r1', 'timestamp': int((T0 + timedelta(seconds=1)).timestamp() * 1000),
               'message': {'text': '把首页按钮改成蓝色'}, 'modelId': 'copilot/auto',
               'result': {'details': 'Claude Haiku 4.5 • 1x', 'timings': {'totalElapsed': 4000}},
               'response': [{'value': '好的'}, p_mcp, p_web, p_file]}
        sess = {'version': 3, 'sessionId': 's-vsc-01', 'creationDate': req['timestamp'], 'requests': [req]}
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / 'chat.json'
            f.write_text(json.dumps(sess))
            turns, _ = vsc.extract_session(str(f), SINCE, UNTIL)
        (t,) = turns
        self.assertEqual(t['model'], 'Claude Haiku 4.5')
        self.assertTrue(t['auto_model'])
        self.assertEqual(t['tools'], {'mcp:github': 1, 'WebSearch': 1})


class TestEnrich(unittest.TestCase):
    def test_tools_pre_ctx_move_into_y(self):
        turns = [{'session': 's1', 'ts': '2026-12-01T10:00', 'user': '修复', 'model': 'm', 'duration_sec': 30,
                  'tools': {'mcp:github': 2}, 'skills': ['pdf'], 'pre': ['/compact'], 'ctx': 42, 'auto_model': True}]
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / 'p.json').write_text(json.dumps({'turns': turns}))
            (d / 'manifest.json').write_text(json.dumps({'projects': {'codex:p': {'file': 'p.json'}}}))
            ye.enrich_directory(d)
            (t,) = json.loads((d / 'p.json').read_text())['turns']
        self.assertEqual(t['y']['tools'], {'Skill': 1, 'mcp:github': 2})
        self.assertEqual(t['y']['pre'], ['/compact'])
        self.assertEqual(t['y']['ctx'], 42)
        self.assertEqual(t['y']['auto'], 1)
        self.assertNotIn('auto_model', t)
        self.assertNotIn('tools', t)
        self.assertNotIn('pre', t)


class TestCoverage(unittest.TestCase):
    def test_agents_without_context_readings_are_named(self):
        agg = load_mod('ti_agg_ev', 'aggregate.py')
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / 'a.json').write_text(json.dumps({'turns': [{'tid': 'claude:a#1', 'y': {'ctx': 30}}, {'tid': 'claude:a#2', 'y': {'ctx': 20}}]}))
            (d / 'b.json').write_text(json.dumps({'turns': [{'tid': 'copilot:b#1', 'y': {'m': 'x'}}]}))
            (d / 'manifest.json').write_text(json.dumps({'agents': [{'label': 'claude', 'name': 'Claude Code'},
                                                                    {'label': 'copilot', 'name': 'GitHub Copilot (VS Code)'}],
                                                         'projects': {'claude:a': {'file': 'a.json'}, 'copilot:b': {'file': 'b.json'}}}))
            cc = agg.context_coverage([d / 'manifest.json'], {})
        by = {x['agent']: x for x in cc}
        self.assertEqual((by['claude']['turns'], by['claude']['with_ctx']), (2, 2))
        self.assertEqual(by['copilot']['share'], 0.0)
        self.assertEqual([x['name'] for x in cc if x['share'] < 0.5], ['GitHub Copilot (VS Code)'])


if __name__ == '__main__':
    unittest.main()
