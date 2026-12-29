#!/usr/bin/env python3
"""Unit & integration tests for multi-agent AI-Proficiency decoupling (Claude, Codex, Antigravity, T3)."""
import importlib.util
import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / 'skills' / 'ai-pilot-eval' / 'scripts'


def load_mod(name, filename):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ag = load_mod('ti_ag_ma', 'agents.py')
ex_all = load_mod('ti_ex_all_ma', 'extract_all.py')
ye = load_mod('ti_ye_ma', 'y_enrich.py')


class TestMultiAgentDecoupling(unittest.TestCase):
    def test_host_detection_and_default_single_agent_scope(self):
        self.assertEqual(ag.detect_current_agent({'CODEX_THREAD_ID': 'x'})['label'], 'codex')
        self.assertEqual(ag.detect_current_agent({'ANTIGRAVITY_AGENT': '1'})['label'], 'antigravity')
        self.assertEqual(ag.detect_current_agent({'T3_ACP_MCP_NODE': '/bin/node'})['label'], 't3')
        self.assertEqual(ag.detect_current_agent({'CLAUDECODE': '1'})['label'], 'claude')
        self.assertIsNone(ag.detect_current_agent({}))

        chosen = ex_all.resolve_agents('current', env={'CODEX_THREAD_ID': 'c1'})
        self.assertEqual([e['label'] for e in chosen], ['codex'])
        with self.assertRaises(ValueError):
            ex_all.resolve_agents('current', env={})

        fake_rows = [
            {'id': 'codex', 'supported': True, 'recent': 4},
            {'id': 'antigravity', 'supported': True, 'recent': 2},
            {'id': 'claude-code', 'supported': True, 'recent': 0},
        ]
        with mock.patch.object(ex_all.det, 'detect', return_value=fake_rows):
            self.assertEqual([e['label'] for e in ex_all.resolve_agents('current', all_agents=True)], ['codex', 'antigravity'])

    def test_y_enrich_and_ymeasure_on_non_claude_agent(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            home = d / 'home'
            proj_dir = home / 'projects' / 'demo-app'
            proj_dir.mkdir(parents=True)
            data_dir = d / 'data'
            data_dir.mkdir()

            turns = [
                {
                    'tid': 'codex:demo-app#0001', 'session': 's1', 'ts': '2026-12-10T09:00:00Z',
                    'user': '重构模块并核验 [Image attached at: /tmp/a.png]',
                    'model': 'gpt-6.1-sol', 'duration_sec': 120,
                    'skills': ['coding-workflow'],
                    'actions': ['subagent:review', 'mcp:plannotator', 'search_web'],
                    'claude': '已完成',
                },
                {
                    'tid': 'codex:demo-app#0002', 'session': 's1', 'ts': '2026-12-10T09:05:00Z',
                    'user': '还是不对，换个方式', 'revises_prev': '纠正',
                    'model': 'gpt-5-mini', 'duration_sec': 45, 'claude': '已修正',
                },
            ]
            (data_dir / 'codex_demo.json').write_text(json.dumps({'project': 'codex:demo-app', 'turns': turns}, ensure_ascii=False))
            manifest = {
                'since': '2026-12-01', 'until': '2026-12-14', 'created': '2026-12-14T10:00',
                'agent': 'codex',
                'agents': [{'id': 'codex', 'label': 'codex', 'name': 'Codex', 'turns': 2, 'projects': 1}],
                'projects': {
                    'codex:demo-app': {
                        'file': 'codex_demo.json', 'turns': 2, 'chars': 300,
                        'sessions': {'s1': {'first': '2026-12-10T09:00:00Z', 'last': '2026-12-10T09:05:00Z', 'turns': 2, 'chars': 300}},
                    },
                },
            }
            (data_dir / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False))

            act = ye.enrich_directory(data_dir, want_y=True, home=home)
            self.assertIn('codex:demo-app', act)
            self.assertIn('s1', act['codex:demo-app'])
            m_after = json.loads((data_dir / 'manifest.json').read_text())
            self.assertEqual(m_after['projects']['codex:demo-app']['cwd'], str(proj_dir))
            enriched = json.loads((data_dir / 'codex_demo.json').read_text())['turns']
            self.assertEqual(enriched[0]['y']['m'], 'gpt-6.1-sol')
            self.assertEqual(enriched[0]['y']['at'], 120)
            self.assertEqual(enriched[0]['y']['img'], 1)
            self.assertEqual(enriched[0]['y']['bg'], 1)
            self.assertEqual(enriched[0]['y']['fix'], 1)
            self.assertIn('Skill', enriched[0]['y']['tools'])
            self.assertIn('Agent', enriched[0]['y']['tools'])

            ym_out = d / 'ymeasure.json'
            r = subprocess.run([sys.executable, '-X', 'utf8', '-I', str(SCRIPTS / 'ymeasure.py'), '--data', str(data_dir), '--out', str(ym_out)],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            ym = json.loads(ym_out.read_text())
            self.assertEqual(ym['sessions'], 1)

    def test_workbench_scans_codex_antigravity_and_t3(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            home = d / 'home'
            # Codex assets
            (home / '.codex' / 'skills' / 'my-codex-skill').mkdir(parents=True)
            (home / '.codex' / 'skills' / 'my-codex-skill' / 'SKILL.md').write_text('# skill\n')
            (home / '.codex' / 'automations' / 'daily-sync').mkdir(parents=True)
            (home / '.codex' / 'hooks.json').write_text(json.dumps({'hooks': {'PreToolUse': [{'cmd': 'echo'}]}}))
            (home / '.codex' / 'config.toml').write_text('[mcp_servers.memory]\ncommand = "x"\n')
            (home / '.codex' / 'AGENTS.md').write_text('# Global Codex Rules\n')

            # Antigravity assets
            (home / '.gemini' / 'skills' / 'agy-skill').mkdir(parents=True)
            (home / '.gemini' / 'skills' / 'agy-skill' / 'SKILL.md').write_text('# agy\n')
            (home / '.gemini' / 'GEMINI.md').write_text('# Gemini Rules\n')

            # T3 workflow & scheduled_tasks
            (home / '.t3' / 'workflows' / 'uat-loop').mkdir(parents=True)
            t3_db = home / '.t3' / 'userdata' / 'statev2.sqlite'
            t3_db.parent.mkdir(parents=True)
            con = sqlite3.connect(str(t3_db))
            con.execute('CREATE TABLE scheduled_tasks (title TEXT, enabled INTEGER, run_count INTEGER)')
            con.execute('INSERT INTO scheduled_tasks VALUES ("daily-check", 1, 4)')
            con.commit()
            con.close()

            # Project folder with AGENTS.md & project skill
            proj = home / 'projects' / 'my-repo'
            (proj / 'skills' / 'repo-skill').mkdir(parents=True)
            (proj / 'skills' / 'repo-skill' / 'SKILL.md').write_text('# repo skill\n')
            (proj / 'AGENTS.md').write_text('# Repo AGENTS\n')

            data_dir = d / 'data'
            data_dir.mkdir()
            manifest = {
                'agents': [{'id': 'codex', 'label': 'codex', 'name': 'Codex'}],
                'projects': {'codex:my-repo': {'cwd': str(proj), 'file': 'x.json', 'turns': 1, 'chars': 10, 'sessions': {}}},
                'excluded_sessions': {},
            }
            (data_dir / 'manifest.json').write_text(json.dumps(manifest))

            wb_out = d / 'workbench.json'
            r = subprocess.run([
                sys.executable, '-X', 'utf8', '-I', str(SCRIPTS / 'workbench.py'),
                '--data', str(data_dir), '--out', str(wb_out), '--home', str(home),
            ], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            wb = json.loads(wb_out.read_text())
            self.assertIn('my-codex-skill', wb['user']['skills'])
            self.assertIn('agy-skill', wb['user']['skills'])
            self.assertIn('PreToolUse', wb['totals']['hooks'])
            self.assertIn('memory', wb['totals']['mcp_servers'])
            self.assertEqual(wb['automation']['scheduled'], 3)  # 1 codex automation + 1 t3 workflow + 1 t3 schedule
            self.assertEqual(wb['totals']['projects_with_instruction_files'], 1)
            self.assertEqual(wb['totals']['project_skills'], 1)

    def test_i18n_packs_have_no_hardcoded_claude_and_dynamic_agents(self):
        for lang in ('zh', 'zh-Hant', 'en'):
            raw = (REPO / 'skills' / 'ai-pilot-eval' / 'assets' / 'i18n' / f'{lang}.json').read_text(encoding='utf-8')
            self.assertNotIn('claude', raw.lower(), f'{lang}.json still hardcodes claude')
            pack = json.loads(raw)
            self.assertIn('{agents}', pack['s']['src'])
        for ref in ('rubric.md', 'calibration.md'):
            txt = (REPO / 'skills' / 'ai-pilot-eval' / 'references' / ref).read_text(encoding='utf-8')
            self.assertNotIn('Claude', txt, f'{ref} still refers to Claude in prose')

    def test_codex_filters_subagent_callbacks_and_unwraps_inbox_replies(self):
        codex_mod = load_mod('ti_codex_clean_test', 'extract_codex.py')
        self.assertEqual(codex_mod.clean_user_text('Delegated task node:delegated-task:abc finished'), '')
        self.assertEqual(codex_mod.clean_user_text('[T3 Code: the agent in T3 thread "abc" replied]'), '')
        self.assertEqual(codex_mod.clean_user_text('Background command completed (exit 0): /bin/zsh -lc echo hi'), '')
        inbox_msg = (
            "[T3 Code: this message came through T3 Code's tools, not from the user typing in this chat.]\n\n"
            "Plannotator Inbox: a reply (msg_123)\n"
            "This is a user reply from Plannotator Inbox.\n"
            "[Thread msg_001: 4 messages]\n\n"
            "把分页改成 20 条，并跑一遍测试。"
        )
        self.assertEqual(codex_mod.clean_user_text(inbox_msg), '把分页改成 20 条，并跑一遍测试。')



class TestYScoringVersion(unittest.TestCase):
    def test_reference_points_and_rubric_version_stay_in_sync(self):
        agg = load_mod('ti_agg_ver', 'aggregate.py')
        ym = load_mod('ti_ym_ver', 'ymeasure.py')
        self.assertEqual(agg.YREFS_DATE, ym.REFS['date'])
        rubric_y = (REPO / 'skills' / 'ai-pilot-eval' / 'references' / 'rubric-y.md').read_text(encoding='utf-8')
        self.assertIn(f'v{agg.Y_RUBRIC_VERSION}', rubric_y.splitlines()[0])
        self.assertIn(f'"y_rubric_version": "{agg.Y_RUBRIC_VERSION}"', rubric_y)


if __name__ == '__main__':
    unittest.main()
