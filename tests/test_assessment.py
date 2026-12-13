"""Assessment 5.1 uses synthetic local prompts only."""
import importlib.util
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'skills/think-intensity/scripts'


def load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / (name + '.py'))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


engine = load('score_dual_axis')
renderer = load('render_v5')
rubric = engine.rubric


def make_turn(text, day=1, reply='已处理'):
    date = f'2026-12-{day:02}'
    return {'user': text, 'agent': 'codex', 'ts': date + 'T00:01', '_date': date,
            'session': 's', '_project': 'demo', 'claude': reply, 'level': 'L3',
            'delegation_mode': 'interactive_collab'}


def sample(*texts):
    return [make_turn(s, day) for day in range(1, 4) for s in texts]


class AssessmentTests(unittest.TestCase):
    def test_grouping_and_coverage(self):
        one = make_turn('为什么页面会报错？可能是字段变了，请核对日志。')
        rated, wait = rubric.measure([one]*50)
        self.assertFalse(rated)
        self.assertEqual(next(w['scenes'] for w in wait if w['code']=='Y4'), 1)
        turns = sample('为什么会失败？', one['user'])
        rated, wait = rubric.measure(turns)
        score = next(d for d in rated if d['code']=='Y4')
        self.assertEqual(score['raw_metrics'], {'scenes': 3, 'days': 3, 'checks': [3, 3]})
        self.assertEqual(score['score'], 100)
        self.assertTrue(any(w['code']=='X10' for w in wait))

    def test_behavior_anchors(self):
        turns = sample(
            '发现页面显示不一致，原来应该显示 4 个字段。',
            '我认为这个逻辑不成立，因为原文有反例。万一接口失败，如何恢复？',
            '把质检的流程应用到财务审核，必须保留已有的复核步骤。',
            '我负责验收，你负责改页面。先检查日志再修改代码，测试失败就停止。',
            '你弄错了接口，我说的是测试分支，改成新版。',
            '请设置每天自动生成报告，失败时通知我。',
            '同事已经独立跑通我给的部署脚本，反馈安装步骤需要更新。')
        measured, pending = rubric.measure(turns)
        codes = {d['code'] for d in measured}
        self.assertEqual(codes, set(rubric.RULES)-{'Y4'})
        self.assertEqual([w['code'] for w in pending], ['Y4'])
        self.assertFalse(any('example' in i for i in rubric.measure(turns, True)[0]))
        self.assertTrue(any('example' in i for i in measured))
        brief = renderer._preview_data({'sub_dimensions':measured})
        self.assertFalse(any('example' in i for i in brief['sub_dimensions']))

    def test_proxies_avoid_noise_and_do_not_score_intent_as_outcome(self):
        original = '每小时检查收件箱，' + '先核对项目日志再自动生成报告，失败时通知我。'*5
        turns = sample(original, '让同事以后也能使用这个脚本。')
        remaining = rubric.personal_turns(turns)
        self.assertEqual(len(remaining), 3)
        self.assertFalse(any('X10' == d['code'] for d in rubric.measure(remaining)[0]))
        self.assertFalse(rubric.user_text(make_turn('Subject: 团队已经使用了脚本')))
        text = '你弄错了，请改成新接口。'
        self.assertFalse(any(d['code']=='X8' for d in rubric.measure(sample(text))[0]))
        self.assertFalse(rubric.measure([dict(t,hygiene='infra_retry') for t in turns])[0])

    def test_outcomes_separate_reports_from_confirmations(self):
        claim = make_turn('如果客户已经采用了，预计返工率从 8% 降到 5%。',
                          reply='同一提示词，请求耗时从 8.84 秒降到 5.08 秒。15 tests passed。客户已经验收通过。')
        rows = rubric.outcomes([claim]*5)
        self.assertEqual({r['status'] for r in rows}, {'pending'})
        self.assertIn('8.84', rows[0]['observation'])
        self.assertIn('1 个场景', rows[1]['observation'])
        facts = [make_turn(s) for s in [
            '同一任务人工耗时从 3 小时降到 1 小时，我用了 AI。',
            '返工率从 8% 降到 5%。',
            '我之前不会处理这类报表，现在独立完成了。',
            '客户已经正式采用了新流程。']]
        self.assertTrue(all(r['status']=='self_reported' for r in rubric.outcomes(facts)))

    def test_weights_and_delivery_activity(self):
        turns = sample('你负责更新这个项目，等我验收。先检查代码再提交，执行测试。')
        for role in ['pm','swe']:
            profile = json.loads((ROOT / f'profiles/{role}.json').read_text())
            results = []
            for commits in [0, 3000]:
                result = engine.score_subset(turns, profile, commits_count=commits)
                engine.apply_skill_library(result, {'score':65, 'maintained':2, 'iterated':1,
                                                    'reused_after_edit':1, 'components':{}}, profile)
                rubric.apply(result, turns, profile)
                for axis, name in [('Y','think_intensity'), ('X','ai_proficiency')]:
                    group = [d for d in result['sub_dimensions'] if d['axis']==axis]
                    self.assertAlmostEqual(sum(d['weight'] for d in group),1)
                    self.assertEqual(result[name],round(sum(d['score']*d['weight'] for d in group),1))
                self.assertAlmostEqual(next(d['weight'] for d in group if d['code']=='X5'),.2)
                results.append(result['composite'])
            self.assertEqual(results[0], results[1])

    def test_snapshot_must_match(self):
        window = {'since':'2026-10-01', 'until':'2026-10-01','commits_total':2}
        snapshot = {'window':window,'device_id':'a', 'hygiene':{}, 'role_profile':{'id':'swe'},
                    'daily':[{'date':'2026-10-01','total':3,'commits':2}],
                    'skills':{'library':{'status':'rated','examples':['local']}}}
        args = [snapshot, {'device_id':'a'},window['since'],window['until'],{},
                {'2026-10-01':3},{'id':'swe'},True]
        commits, library = rubric.snapshot_inputs(*args)
        self.assertEqual(commits, {'2026-10-01':2})
        self.assertNotIn('examples',library)
        self.assertIn('examples',snapshot['skills']['library'])
        args[5]['2026-10-01'] = 4
        with self.assertRaises(ValueError):
            rubric.snapshot_inputs(*args)


if __name__ == '__main__':
    unittest.main()
