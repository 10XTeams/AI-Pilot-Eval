"""Choices made on a skill's own page (Opera Stage decisions): counted by who decided, attached to the turn the
user came back on, never with what was chosen."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / 'skills' / 'ai-pilot-eval' / 'scripts'
spec = importlib.util.spec_from_file_location('ti_skill_choices', SCRIPTS / 'skill_choices.py')
sc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sc)
agg_spec = importlib.util.spec_from_file_location('ti_agg_sc', SCRIPTS / 'aggregate.py')
agg = importlib.util.module_from_spec(agg_spec)
agg_spec.loader.exec_module(agg)


def decisions(path, submitted, items):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({'schema': 1, 'source': 'spec-question', 'submitted_at': submitted,
                                'items': {f'k{i}': x for i, x in enumerate(items)}}))


class TestSkillChoices(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = Path(self.tmp.name)
        self.proj, self.data = t / 'proj', t / 'data'
        self.data.mkdir()
        turns = [{'tid': 'p#0001', 'ts': '2026-12-09T08:20', 'user': 'spec question'},
                 {'tid': 'p#0002', 'ts': '2026-12-09T08:35', 'user': 'answered, go on'},
                 {'tid': 'p#0003', 'ts': '2026-12-10T09:00', 'user': 'next'}]
        (self.data / 'p.json').write_text(json.dumps({'project': 'p', 'turns': turns}))
        self.manifest = {'since': '2026-12-01', 'until': '2026-12-20',
                         'projects': {'p': {'file': 'p.json', 'cwd': str(self.proj)}}}
        pick = lambda c, **k: {'id': 'Q', 'choice': c, 'note': '', **k}
        decisions(self.proj / 'docs/decision/018-Spec-Question-Report.decisions.json', '2026-12-09T08:31:52Z',
                  [pick('A'), pick('C'), pick('defer'), pick('A', decided_by='default'),
                   pick('B', decided_by='po (chat, AskUserQuestion)')])
        decisions(self.proj / 'docs/decision/020-PostClose-Report.decisions.json', '2026-12-10T08:00:00Z',
                  [pick('A', decided_by='unattended'), pick('A', decided_by='delegated', basis='source')])
        decisions(self.proj / 'docs/decision/001-Old-Report.decisions.json', '2026-11-01T08:00:00Z', [pick('A')])
        (self.proj / 'docs/decision/002-Unsubmitted.decisions.json').write_text(
            json.dumps({'schema': 1, 'submitted_at': None, 'items': {'k': pick('A')}}))

    def tearDown(self):
        self.tmp.cleanup()

    def turns(self):
        return {t['tid']: t for t in json.loads((self.data / 'p.json').read_text())['turns']}

    def test_counts_on_the_turn_after_each_submission(self):
        self.assertEqual(sc.attach(self.data, self.manifest), 2)
        t = self.turns()
        self.assertNotIn('skill_choices', t['p#0001'])
        self.assertEqual(t['p#0002']['skill_choices'],
                         [{'skill': 'opera', 'report': '018-Spec-Question-Report', 'user': 3 + 1, 'default': 1}])
        self.assertEqual(t['p#0003']['skill_choices'],
                         [{'skill': 'opera', 'report': '020-PostClose-Report', 'delegated': 1, 'unattended': 1}])

    def test_no_choice_content_reaches_the_turn(self):
        sc.attach(self.data, self.manifest)
        text = json.dumps(self.turns(), ensure_ascii=False)
        for word in ('"choice"', 'defer', 'basis', '"note"'):
            self.assertNotIn(word, text)

    def test_idempotent_and_skips_missing_folders(self):
        sc.attach(self.data, self.manifest)
        sc.attach(self.data, self.manifest)
        self.assertEqual(len(self.turns()['p#0002']['skill_choices']), 1)
        gone = {**self.manifest, 'projects': {'p': {'file': 'p.json', 'cwd': str(self.proj / 'missing')}}}
        self.assertEqual(sc.attach(self.data, gone), 0)

    def test_cwd_override_for_old_manifests(self):
        old = {**self.manifest, 'projects': {'p': {'file': 'p.json'}}}
        self.assertEqual(sc.attach(self.data, old), 0)
        self.assertEqual(sc.attach(self.data, old, {'p': str(self.proj)}), 2)

    def test_rubric_documents_the_field_and_version(self):
        rubric = (REPO / 'skills/ai-pilot-eval/references/rubric.md').read_text()
        self.assertIn(f'v{agg.RUBRIC_VERSION}', rubric.splitlines()[0])
        self.assertIn(f'"rubric_version": "{agg.RUBRIC_VERSION}"', rubric)
        self.assertIn('`skill_choices`', rubric)
        self.assertIn('在 skill 自带页面里做的选择', rubric)


if __name__ == '__main__':
    unittest.main()
