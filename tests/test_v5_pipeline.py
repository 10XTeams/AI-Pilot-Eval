#!/usr/bin/env python3
"""Regression & calibration test suite for ThinkIntensity v5.0 (Hygiene + Dual-Axis Quadrant).

Verifies:
1. Eddy's scenario: explicit skill/workflow contractual delegation ("不要中途反复提问" + post-check)
   is classified as `contractual_delegation` and rewarded, NEVER penalized as `blind_handover`.
2. Resley's scenario: network interruption / error retries and connectivity probes ("ping", "say yes")
   are stripped as `infra_retry` / `probe_noise` and excluded from valid denominators.
3. Eddy's model routing rule: always using the strongest flagship model on trivial prompts caps X2.
4. End-to-end score_dual_axis.py + render_v5.py execution and report-payload.v1.json contract conformance.
"""
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / 'skills' / 'think-intensity' / 'scripts'


def load_mod(name, filename):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


hyg = load_mod('ti_hygiene_test', 'hygiene.py')
dual = load_mod('ti_dual_test', 'score_dual_axis.py')
renderer = load_mod('ti_render_test', 'render_v5.py')


def embedded_data(html):
    return json.loads(html.split('<script id="payload" type="application/json">', 1)[1].split('</script>', 1)[0])


class TestV5Report(unittest.TestCase):
    def test_local_and_inline_reports(self):
        """Local evidence survives literal HTML. Embedded previews expose only the counts."""
        payload = {
            'role_profile': {'id': 'pm', 'name': 'PM'},
            'user_alias': 'PrivateAlias',
            'device_id': 'PrivateDevice',
            'evidence': [{'id': 'PrivateId', 'project': 'PrivateProject',
                          'quote': '</script><b>PrivateQuote</b>'}],
            'skills': {'unique_count': 36, 'total_triggered': 90,
                       'top': [{'skill': 'PrivateSkill', 'turns': 3}]},
            'axes': {'think_intensity': 85, 'ai_proficiency': 76, 'composite': 81},
        }
        local = renderer.build_html(payload)
        inline = renderer.build_html(payload, inline=True)
        self.assertEqual(embedded_data(local)['report'], payload)
        self.assertNotIn('</script><b>PrivateQuote', local)
        for private_field in ('Alias', 'Device', 'Id', 'Project', 'Quote', 'Skill'):
            self.assertNotIn('Private' + private_field, inline)
        view = embedded_data(inline)
        self.assertEqual(view['thresholds']['x_mid'], 55)
        self.assertEqual(view['report']['case_count'], 1)
        self.assertEqual(view['report']['skills'], {'unique_count': 36, 'total_triggered': 90})
        self.assertEqual(view['report']['axes'], payload['axes'])
        for page in (local, inline):
            self.assertIn('rel="icon" href="data:image/svg+xml', page)
            self.assertNotIn('<script src=', page)
            self.assertNotIn('@@', page)
            self.assertEqual(page.count('<details class="chapter"'), 5)
            self.assertIn('id="results" data-key="5" hidden', page)
            self.assertNotIn('<details open', page)
            self.assertIn('data-q-mode="personal" aria-pressed="true"', page)


class TestV5Calibration(unittest.TestCase):
    def test_contractual_delegation_not_penalized(self):
        """Eddy's case: user invokes a skill, sets explicit rules ('不要中途提问'), and verifies afterward."""
        turns = [
            {
                'tid': 'codex:app#0001', 'agent': 'codex', 'session': 's1', 'ts': '2026-12-09T10:00',
                'user': '使用 coding-workflow skill 重构订单状态机，按 AGENTS.md 规范执行，不要中途反复提问，改完跑完测试给我看结果。',
                'skills': ['coding-workflow'],
                'actions': ['bash: npm run test'],
                'claude': '已完成重构，npm run test 全部 42 个用例验证通过。',
                'model': 'gpt-6.1-sol', 'duration_sec': 140,
            },
            {
                'tid': 'codex:app#0002', 'agent': 'codex', 'session': 's1', 'ts': '2026-12-09T10:05',
                'user': '我看一下 git diff 和测试结果，确认边界条件有没有漏掉。',
                'claude': '已输出 diff 与边界用例清单。',
                'model': 'gpt-6.1-sol', 'duration_sec': 30,
            },
        ]
        annotated, summary = hyg.classify_turns(turns)
        self.assertEqual(annotated[0]['hygiene'], 'valid')
        self.assertEqual(annotated[0]['delegation_mode'], 'contractual_delegation')
        self.assertEqual(summary['contractual_delegation_turns'], 1)
        self.assertEqual(summary['blind_handover_turns'], 0)

    def test_infra_retry_and_probes_excluded(self):
        """Resley's case: interrupted network drops, retries, and smoke pings must be stripped."""
        turns = [
            {
                'tid': 'claude:app#0001', 'agent': 'claude', 'session': 's2', 'ts': '2026-12-09T11:00',
                'user': 'ping', 'claude': 'pong',
            },
            {
                'tid': 'claude:app#0002', 'agent': 'claude', 'session': 's2', 'ts': '2026-12-09T11:01',
                'user': 'Reply with exactly: OK', 'claude': 'OK',
            },
            {
                'tid': 'claude:app#0003', 'agent': 'claude', 'session': 's2', 'ts': '2026-12-09T11:05',
                'user': '帮我分析多租户隔离的架构边界与权限模型',
                'interrupted': True, 'claude': '',
            },
            {
                'tid': 'claude:app#0004', 'agent': 'claude', 'session': 's2', 'ts': '2026-12-09T11:06',
                'user': '刚才断了，重试一下',
                'claude': '好的，开始分析多租户隔离架构边界...',
            },
            {
                'tid': 'claude:app#0005', 'agent': 'claude', 'session': 's2', 'ts': '2026-12-09T11:07',
                'user': '你这个租户字段归属是我一直质疑的点，为什么不放在独立表而放进主表？给出实证依据。',
                'claude': '对比两种方案的查询与隔离代价如下...',
            },
        ]
        annotated, summary = hyg.classify_turns(turns)
        self.assertEqual(annotated[0]['hygiene'], 'probe_noise')
        self.assertEqual(annotated[1]['hygiene'], 'probe_noise')
        self.assertEqual(annotated[2]['hygiene'], 'infra_retry')
        self.assertEqual(annotated[3]['hygiene'], 'infra_retry')
        self.assertEqual(annotated[4]['hygiene'], 'valid')
        self.assertEqual(summary['valid_turns'], 1)
        self.assertEqual(summary['dropped_infra_retry'], 2)
        self.assertEqual(summary['dropped_probe_noise'], 2)

    def test_always_max_model_capped(self):
        """Eddy's rule: always using flagship model on trivial prompts caps X2 model routing."""
        self.assertEqual(dual.model_tier('copilot/gemini-4-neon'), 'flagship')
        self.assertEqual(dual.model_tier('gpt-5-mini'), 'light')
        profile = json.loads((REPO / 'profiles' / 'swe.json').read_text())
        turns = [
            {
                'tid': f'claude:p#{i:04d}', 'agent': 'claude', 'session': 's3',
                'ts': f'2026-12-09T12:{i:02d}', 'user': 'ok' if i % 2 == 0 else '看看报错日志',
                'model': 'claude-opus-4-6', 'duration_sec': 12,
                'level': 'L1' if i % 2 == 0 else 'L2', 'delegation_mode': 'routine', '_project': 'claude:p',
            }
            for i in range(12)
        ]
        res = dual.score_subset(turns, profile)
        x2 = next(d for d in res['sub_dimensions'] if d['code'] == 'X2')
        self.assertLessEqual(x2['score'], profile['always_max_model_cap'])

    def test_end_to_end_cli_and_render(self):
        """Run score_dual_axis.py and render_v5.py end-to-end on synthetic multi-agent data."""
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            data_dir = d / 'data'
            data_dir.mkdir()
            turns_a = [
                {
                    'tid': 'codex:demo#0001', 'session': 's1', 'ts': '2026-12-08T09:00',
                    'user': '设计新的双轴评估 Schema，保证原对话不上传云端，使用 $design-spec 按流程执行。',
                    'skills': ['design-spec'], 'actions': ['bash: pytest', 'subagent: schema-check'],
                    'model': 'gpt-6.1-sol', 'duration_sec': 95, 'claude': '测试通过。',
                },
                {
                    'tid': 'codex:demo#0002', 'session': 's1', 'ts': '2026-12-08T09:05',
                    'user': '这句关于 SSO 的描述是你自己瞎编的还是验证过？拿出代码证据。',
                    'model': 'gpt-5-mini', 'duration_sec': 22, 'claude': '核查后已修正。',
                },
            ]
            (data_dir / 'codex_demo.json').write_text(json.dumps({'project': 'codex:demo', 'turns': turns_a}, ensure_ascii=False))
            manifest = {
                'since': '2026-12-01', 'until': '2026-12-10', 'created': '2026-12-10T12:00',
                'agent': 'codex', 'device_id': 'testdevice01',
                'agents': [{'id': 'codex', 'label': 'codex', 'name': 'Codex', 'turns': 2, 'projects': 1}],
                'projects': {'codex:demo': {'file': 'codex_demo.json', 'turns': 2, 'chars': 500, 'sessions': {}}},
            }
            (data_dir / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False))

            payload_path = d / 'payload.json'
            html_path = d / 'report.html'
            r1 = subprocess.run([
                sys.executable, '-I', str(SCRIPTS / 'score_dual_axis.py'),
                '--data', str(data_dir), '--out', str(payload_path), '--user-alias', 'Tester',
                '--skill-root', str(d / 'empty-skills'),
            ], capture_output=True, text=True)
            self.assertEqual(r1.returncode, 0, r1.stderr)
            payload = json.loads(payload_path.read_text())
            for req_key in ('schema_version', 'device_id', 'axes', 'quadrant', 'sub_dimensions', 'hygiene', 'agents', 'evidence'):
                self.assertIn(req_key, payload)
            self.assertEqual(payload['schema_version'], '5.0')
            self.assertIsNone(payload['trajectory'])
            self.assertEqual(payload['skills']['library']['status'], 'no_library')
            self.assertEqual(payload['hygiene']['contractual_delegation_turns'], 1)

            r2 = subprocess.run([
                sys.executable, '-I', str(SCRIPTS / 'render_v5.py'),
                '--payload', str(payload_path), '--out', str(html_path),
            ], capture_output=True, text=True)
            self.assertEqual(r2.returncode, 0, r2.stderr)
            html = html_path.read_text()
            self.assertEqual(embedded_data(html)['report'], payload)
            self.assertEqual(embedded_data(html)['thresholds']['x_mid'], 60)
            self.assertIn('前沿 10×', html)
            self.assertIn('演进轨迹', html)
            self.assertNotIn('exportCalBtn', html)


if __name__ == '__main__':
    unittest.main()
