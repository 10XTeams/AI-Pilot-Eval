#!/usr/bin/env python3
"""Unit tests for default single-current-agent scope vs explicit --all-agents opt-in."""
import importlib.util
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / 'skills' / 'think-intensity' / 'scripts'


def load_mod(name, filename):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ag = load_mod('ti_agents_scope_test', 'agents.py')
ex_all = load_mod('ti_extract_all_scope_test', 'extract_all.py')


class TestAgentScopeSelection(unittest.TestCase):
    def test_detect_current_agent_from_env(self):
        self.assertEqual(ag.detect_current_agent({'CLAUDECODE': '1'})['label'], 'claude')
        self.assertEqual(ag.detect_current_agent({'CODEX_THREAD_ID': 't-1'})['label'], 'codex')
        self.assertEqual(ag.detect_current_agent({'T3_ACP_MCP_NODE': '/usr/bin/node'})['label'], 't3')
        self.assertEqual(ag.detect_current_agent({'ANTIGRAVITY_AGENT': '1'})['label'], 'antigravity')
        self.assertEqual(ag.detect_current_agent({'THINK_INTENSITY_AGENT': 'hermes'})['label'], 'hermes')
        self.assertIsNone(ag.detect_current_agent({}))

    def test_default_current_selects_only_single_running_agent(self):
        chosen = ex_all.resolve_agents('current', env={'CODEX_THREAD_ID': 'abc'})
        self.assertEqual([e['label'] for e in chosen], ['codex'])

        chosen_explicit = ex_all.resolve_agents('current', current_agent='claude', env={})
        self.assertEqual([e['label'] for e in chosen_explicit], ['claude'])

    def test_default_current_never_silently_falls_back_to_all(self):
        with self.assertRaises(ValueError) as ctx:
            ex_all.resolve_agents('current', env={})
        self.assertIn('--all-agents', str(ctx.exception))

    def test_explicit_all_agents_and_named_list(self):
        fake_rows = [
            {'id': 'claude-code', 'supported': True, 'recent': 5},
            {'id': 'codex', 'supported': True, 'recent': 3},
            {'id': 'hermes', 'supported': True, 'recent': 0},
        ]
        with mock.patch.object(ex_all.det, 'detect', return_value=fake_rows):
            all_via_flag = ex_all.resolve_agents('current', all_agents=True)
            self.assertEqual([e['label'] for e in all_via_flag], ['claude', 'codex'])

            all_via_arg = ex_all.resolve_agents('all')
            self.assertEqual([e['label'] for e in all_via_arg], ['claude', 'codex'])

        picked = ex_all.resolve_agents('claude,codex,claude')
        self.assertEqual([e['label'] for e in picked], ['claude', 'codex'])


if __name__ == '__main__':
    unittest.main()
