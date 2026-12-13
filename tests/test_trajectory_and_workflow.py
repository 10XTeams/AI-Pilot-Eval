#!/usr/bin/env python3
"""Unit & integration tests for trajectory.py (4-stage adoption arc) and workflow_audit.py."""
import importlib.util
import json
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / 'skills' / 'think-intensity' / 'scripts'


def load_mod(name, filename):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


traj = load_mod('ti_traj_test', 'trajectory.py')
wf = load_mod('ti_wf_test', 'workflow_audit.py')
ren = load_mod('ti_ren_test', 'render_v5.py')


class TestTrajectoryStages(unittest.TestCase):
    def test_four_adoption_stages(self):
        # 1. Fresh (尝鲜期)
        self.assertEqual(
            traj.classify_stage(42, 35, {
                'rework_rate': 0.02, 'critique_rate': 0.01, 'delegation_rate': 0.0,
                'l34_rate': 0.08, 'l1_rate': 0.50, 'long_run_rate': 0.05, 'interrupt_rate': 0.0,
            }),
            'fresh',
        )
        # 2. Skeptical (怀疑期)
        self.assertEqual(
            traj.classify_stage(58, 45, {
                'rework_rate': 0.06, 'critique_rate': 0.12, 'delegation_rate': 0.02,
                'l34_rate': 0.24, 'l1_rate': 0.25, 'long_run_rate': 0.12, 'interrupt_rate': 0.08,
            }),
            'skeptical',
        )
        # 3. Friction (痛苦期): high rework & babysitting without sedimentation
        self.assertEqual(
            traj.classify_stage(64, 56, {
                'rework_rate': 0.18, 'critique_rate': 0.10, 'delegation_rate': 0.03,
                'l34_rate': 0.26, 'l1_rate': 0.42, 'long_run_rate': 0.15, 'interrupt_rate': 0.05,
            }),
            'friction',
        )
        # 4. Breakthrough (破局期): high depth + proficiency + sedimentation/workflows
        self.assertEqual(
            traj.classify_stage(82, 81, {
                'rework_rate': 0.07, 'critique_rate': 0.11, 'delegation_rate': 0.14,
                'l34_rate': 0.34, 'l1_rate': 0.18, 'long_run_rate': 0.58, 'interrupt_rate': 0.01,
            }, workflow_active=True),
            'breakthrough',
        )

    def test_slice_windows_90d(self):
        wins = traj._slice_windows('2026-09-12', '2026-12-10')
        self.assertGreaterEqual(len(wins), 8)
        self.assertLessEqual(len(wins), 12)
        self.assertEqual(wins[0][1], '2026-09-12')
        self.assertEqual(wins[-1][2], '2026-12-10')


class TestWorkflowAudit(unittest.TestCase):
    def test_autoloop_hermes_hooks_and_privacy(self):
        with tempfile.TemporaryDirectory() as td:
            home = Path(td)
            # Autoloop rules + hub.db
            al = home / '.agent-autoloop'
            al.mkdir()
            (al / 'rules.json').write_text(json.dumps({'rules': [{'name': 'Secret Morning Brief'}, {'name': 'Ops Watch'}]}))
            con = sqlite3.connect(str(al / 'hub.db'))
            con.execute('CREATE TABLE facts (seq INTEGER PRIMARY KEY, fact TEXT)')
            ts_ms = int(datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc).timestamp() * 1000)
            for i in range(10):
                con.execute('INSERT INTO facts (fact) VALUES (?)', (json.dumps({'type': 'finish', 'at': ts_ms + i * 60000}),))
            con.execute('INSERT INTO facts (fact) VALUES (?)', (json.dumps({'type': 'answer', 'at': ts_ms + 900000}),))
            con.commit()
            con.close()

            # Hermes cron
            hc = home / '.hermes' / 'cron'
            hc.mkdir(parents=True)
            (hc / 'jobs.json').write_text(json.dumps({'jobs': [{'id': 'j1', 'name': 'Private Sync Job'}]}))
            econ = sqlite3.connect(str(hc / 'executions.db'))
            econ.execute('CREATE TABLE executions (id TEXT, job_id TEXT, status TEXT, started_at TEXT, handoff_pending INTEGER)')
            for i in range(5):
                econ.execute('INSERT INTO executions VALUES (?, ?, ?, ?, ?)', (f'e{i}', 'j1', 'completed', '2026-12-02T08:00:00+08:00', 0))
            econ.execute('INSERT INTO executions VALUES (?, ?, ?, ?, ?)', ('e5', 'j1', 'failed', '2026-12-03T08:00:00+08:00', 0))
            econ.commit()
            econ.close()

            # Claude hook & T3 workflow
            ch = home / '.claude' / 'hooks'
            ch.mkdir(parents=True)
            (ch / 'notify.sh').write_text('#!/bin/sh\n')
            t3w = home / '.t3' / 'workflows'
            t3w.mkdir(parents=True)
            (t3w / 'daily-review.yaml').write_text('name: daily-review\n')

            # Repo GitHub Actions CI/CD must NOT be counted as AI workflow automation
            fake_repo = home / 'projects' / 'demo-repo'
            gh_wf = fake_repo / '.github' / 'workflows'
            gh_wf.mkdir(parents=True)
            (gh_wf / 'ci.yml').write_text('name: CI\n')

            res = wf.assess('2026-11-11', '2026-12-10', home=home, git_roots=[str(home / 'projects')], strict_privacy=False)
            self.assertEqual(res['defined_total'], 5)
            self.assertNotIn('github-actions', [s['id'] for s in res['sources']])
            self.assertNotIn('ci.yml', json.dumps(res, ensure_ascii=False))
            self.assertEqual(res['runs_total'], 16)
            self.assertEqual(res['succeeded_total'], 15)
            self.assertEqual(res['silent_runs'], 14)  # 9 autoloop silent + 5 hermes silent
            self.assertEqual(res['human_interventions'], 1)
            self.assertIsNotNone(res['score'])

            # Strict privacy strips rule/job/hook names
            priv = wf.assess('2026-11-11', '2026-12-10', home=home, strict_privacy=True)
            raw_str = json.dumps(priv, ensure_ascii=False)
            self.assertNotIn('Secret Morning Brief', raw_str)
            self.assertNotIn('Private Sync Job', raw_str)

            # Inline preview strips workflow item names too
            prev = ren._preview_data({'workflows': res, 'sub_dimensions': [], 'skills': {}, 'evidence': []})
            self.assertNotIn('Secret Morning Brief', json.dumps(prev, ensure_ascii=False))


if __name__ == '__main__':
    unittest.main()
