#!/usr/bin/env python3
"""Unit tests for ThinkIntensity v6.0 orthogonal 8-dimension rubric & understanding checkup."""
import importlib.util
import json
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / 'skills' / 'think-intensity' / 'scripts'


def load_mod(name, filename):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / filename)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


v6 = load_mod('ti_rubric_v6_test', 'rubric_v6.py')
ren = load_mod('ti_render_v6_test', 'render_v5.py')
PROFILE = json.loads((REPO / 'profiles' / 'swe.json').read_text(encoding='utf-8'))


class TestRubricV6(unittest.TestCase):
    def test_ide_commit_push_never_penalized_as_choice_punt(self):
        turns = [
            {
                'tid': 't1', 'agent': 'copilot', 'session': 's1', '_project': 'copilot:app', '_date': '2026-12-01',
                'ts': '2026-12-01T10:00:00+08:00', 'level': 'L4', 'delegation_mode': 'interactive_collab',
                'user': '先分析登录路由和权限边界，不要改动线上配置，改完跑完测试给我看。',
                'claude': '已完成 12 个文件的权限边界重构并跑通全部单测。', 'duration_sec': 320,
                'actions': ['edit_file', 'edit_file', 'bash: pytest'],
            },
            {
                'tid': 't2', 'agent': 'copilot', 'session': 's1', '_project': 'copilot:app', '_date': '2026-12-01',
                'ts': '2026-12-01T10:10:00+08:00', 'level': 'L1', 'delegation_mode': 'routine',
                'user': '提交当前分支代码并推送。',
                'claude': '已提交并推送。', 'duration_sec': 15,
            },
            {
                'tid': 't3', 'agent': 'copilot', 'session': 's1', '_project': 'copilot:app', '_date': '2026-12-01',
                'ts': '2026-12-01T10:12:00+08:00', 'level': 'L1', 'delegation_mode': 'routine',
                'user': '继续',
                'claude': '继续执行下一步。', 'duration_sec': 20,
            },
        ]
        res = v6.score_v6(turns, PROFILE, include_hard_assets=True)
        self.assertEqual(res['understanding']['choice_punt_turns'], 0)
        # Missing X3/X4 must go to pending, never scored as 0
        self.assertEqual({p['code'] for p in res['pending']}, {'X3', 'X4'})
        x_weights = sum(d['weight'] for d in res['sub_dimensions'] if d['axis'] == 'X')
        self.assertAlmostEqual(x_weights, 1.0, places=3)

    def test_distinguishes_understanding_retained_vs_outsourced(self):
        good_turns = [
            {
                'tid': 'g1', 'agent': 'codex', 'session': 's1', '_project': 'codex:app', '_date': '2026-12-01',
                'ts': '2026-12-01T09:00:00+08:00', 'level': 'L4', 'delegation_mode': 'contractual_delegation',
                'user': '按规范分析架构，先不要改业务代码，改完跑单测验证。',
                'claude': '建议先建一套模拟测试底座再做迁移，共分三步……' + '说明' * 420, 'duration_sec': 180,
                'skills': ['arch-review'], 'actions': ['bash: pytest'],
            },
            {
                'tid': 'g2', 'agent': 'codex', 'session': 's1', '_project': 'codex:app', '_date': '2026-12-01',
                'ts': '2026-12-01T09:10:00+08:00', 'level': 'L4', 'delegation_mode': 'interactive_collab',
                'user': '这个测试底座的意义是什么？为什么不直接用真实数据？',
                'claude': '解释如下……', 'duration_sec': 45,
            },
            {
                'tid': 'g3', 'agent': 'codex', 'session': 's2', '_project': 'codex:app', '_date': '2026-12-02',
                'ts': '2026-12-02T09:00:00+08:00', 'level': 'L4', 'delegation_mode': 'interactive_collab',
                'user': '不对，我说的自动化是定时任务和工作流，不是这种 CI/CD，范围不对。',
                'claude': '已按定时任务与工作流口径重做。', 'duration_sec': 90,
            },
        ]
        bad_turns = [
            {
                'tid': 'b1', 'agent': 'codex', 'session': 's9', '_project': 'codex:app', '_date': '2026-12-01',
                'ts': '2026-12-01T10:00:00+08:00', 'level': 'L1', 'delegation_mode': 'routine',
                'user': '报错了，用不了啊。',
                'claude': '这里有方案 A 和方案 B 两种处理方式，你倾向选哪一种？', 'duration_sec': 30,
            },
            {
                'tid': 'b2', 'agent': 'codex', 'session': 's9', '_project': 'codex:app', '_date': '2026-12-01',
                'ts': '2026-12-01T10:02:00+08:00', 'level': 'L1', 'delegation_mode': 'blind_handover',
                'user': '你看着办',
                'claude': '已按方案 A 修改。', 'duration_sec': 25,
            },
            {
                'tid': 'b3', 'agent': 'codex', 'session': 's9', '_project': 'codex:app', '_date': '2026-12-01',
                'ts': '2026-12-01T10:05:00+08:00', 'level': 'L1', 'delegation_mode': 'routine',
                'user': '还是没变', 'claude': '我再调一下。', 'duration_sec': 20,
            },
            {
                'tid': 'b4', 'agent': 'codex', 'session': 's9', '_project': 'codex:app', '_date': '2026-12-01',
                'ts': '2026-12-01T10:07:00+08:00', 'level': 'L1', 'delegation_mode': 'routine',
                'user': '还是不行', 'claude': '我再试一次。', 'duration_sec': 20,
            },
            {
                'tid': 'b5', 'agent': 'codex', 'session': 's9', '_project': 'codex:app', '_date': '2026-12-01',
                'ts': '2026-12-01T10:09:00+08:00', 'level': 'L1', 'delegation_mode': 'routine',
                'user': '又错了，不靠谱', 'claude': '抱歉再改。', 'duration_sec': 20,
            },
        ]
        good = v6.score_v6(good_turns, PROFILE, include_hard_assets=False)
        bad = v6.score_v6(bad_turns, PROFILE, include_hard_assets=False)
        self.assertGreater(good['think_intensity'], bad['think_intensity'] + 20)
        self.assertEqual(good['understanding']['verdict'], 'retained')
        self.assertEqual(bad['understanding']['choice_punt_turns'], 1)
        self.assertEqual(bad['understanding']['error_paste_turns'], 1)
        self.assertEqual(bad['understanding']['rework_streaks'], 1)

        # Inline preview keeps aggregate understanding stats without raw quotes
        prev = ren._preview_data({'understanding': good['understanding'], 'sub_dimensions': good['sub_dimensions'], 'evidence': good['evidence_v6']})
        self.assertEqual(prev['understanding']['verdict'], 'retained')
        self.assertNotIn('测试底座', json.dumps(prev, ensure_ascii=False))

    def test_problem_framing_risk_redaction_and_zero_to_four_anchors(self):
        framed_turns = [
            {
                'tid': 'f1', 'agent': 'codex', 'session': 's1', '_project': 'codex:app', '_date': '2026-12-01',
                'ts': '2026-12-01T09:00:00+08:00', 'level': 'L4', 'delegation_mode': 'contractual_delegation',
                'user': '第一步先只读分析权限模块，例如参考 src/auth.py 的写法；第二步先备份再改；全程本地脱敏不要上传云端。',
                'claude': '已完成并跑通测试。', 'duration_sec': 120, 'actions': ['bash: pytest'],
            },
        ]
        risky_turns = [
            {
                'tid': 'r1', 'agent': 'codex', 'session': 's2', '_project': 'codex:app', '_date': '2026-12-01',
                'ts': '2026-12-01T10:00:00+08:00', 'level': 'L1', 'delegation_mode': 'routine',
                'user': '帮我做一个登录页面', 'claude': '好的。', 'duration_sec': 15,
            },
            {
                'tid': 'r2', 'agent': 'codex', 'session': 's2', '_project': 'codex:app', '_date': '2026-12-01',
                'ts': '2026-12-01T10:05:00+08:00', 'level': 'L1', 'delegation_mode': 'routine',
                'user': '这是我的线上的密钥 [REDACTED:api_key] 和 [REDACTED:password]，帮我直接连上去改',
                'claude': '已处理。', 'duration_sec': 15,
            },
        ]
        framed = v6.score_v6(framed_turns, PROFILE, include_hard_assets=False)
        risky = v6.score_v6(risky_turns, PROFILE, include_hard_assets=False)
        f_y1 = next(d for d in framed['sub_dimensions'] if d['code'] == 'Y1')
        r_y1 = next(d for d in risky['sub_dimensions'] if d['code'] == 'Y1')
        self.assertGreater(f_y1['score'], r_y1['score'])
        self.assertGreaterEqual(f_y1['raw_metrics']['decomp_turns'], 1)
        self.assertGreaterEqual(f_y1['raw_metrics']['context_turns'], 1)
        self.assertGreaterEqual(r_y1['raw_metrics']['wishful_turns'], 1)
        self.assertEqual(framed['understanding']['risk_guard_turns'], 1)
        self.assertEqual(risky['understanding']['user_secret_pastes'], 2)
        for d in framed['sub_dimensions']:
            self.assertIn(d['anchor_level'], (0, 1, 2, 3, 4))
            self.assertTrue(d['anchor_label'])
            self.assertTrue(d['next_step'])
        self.assertIn(framed['understanding']['overall_anchor_level'], (0, 1, 2, 3, 4))


if __name__ == '__main__':
    unittest.main()
