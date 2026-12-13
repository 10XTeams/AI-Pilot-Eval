"""Local-only scoring checks. Fixtures never inspect the user's actual skill folders."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    'dual', REPO / 'skills/think-intensity/scripts/score_dual_axis.py')
dual = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dual)


class SkillLibraryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.root = self.home / 'skills'
        self.root.mkdir()
        self.profile = json.loads((REPO / 'profiles/swe.json').read_text())

    def skill(self, slug, organized=True):
        path = self.root / slug
        path.mkdir(parents=True)
        body = f'---\nname: {path.name}\ndescription: Use when checking deployment.\n'
        if organized:
            body += 'tags: [release]\n'
        (path / 'SKILL.md').write_text(body + '---\nVerify the result.\n')
        return path

    @staticmethod
    def turns(name='release'):
        return [{'ts': f'2026-12-0{i}T03:00', 'agent': 'hermes', 'session': 'a1b2c3d4',
                 'user': '使用技能检查部署', 'skills': [name], 'level': 'L3',
                 'actions': ['bash: pytest'], 'delegation_mode': 'routine'}
                for i in range(1, 4)]

    def events(self, *rows):
        events = [{'skill': name, 'actor': actor, 'action': 'patch', 'ts': when,
                   'evidence': {'session_id': 'full-session-a1b2c3d4'}} for name, actor, when in rows]
        (self.root / '.curator_ledger.jsonl').write_text(
            'invalid\n' + '\n'.join(json.dumps(e) for e in events))

    def assess(self, turns, **options):
        return dual.library.assess(turns, '2026-12-01', '2026-12-03', roots=[self.root], **options)

    def test_source_is_independent_of_maintenance(self):
        src = self.skill('release')
        (src / '.source.json').write_text('{"source_url":"https://example.org/tool"}')
        (self.root / 'alias').symlink_to(src, target_is_directory=True)
        self.skill('auto')
        self.skill('mystery')
        self.skill('.archive/old')
        (self.root / '.usage.json').write_text('{"auto":{"created_by":"agent"}}')
        self.events(('release', 'curator', '2026-12-02T03:05Z'),
                    ('release', 'agent', '2026-12-01T03:05Z'),
                    ('release', 'user', '2026-12-04T03:05Z'))
        turns = self.turns()
        turns[0]['user'] = '找个技能，来优化一下这个页面'
        automatic = self.assess(turns)
        self.assertEqual(automatic['maintained'], 0)
        self.assertEqual(automatic['components']['maintenance'], 0)
        self.assertEqual(automatic['total'], 3)
        self.assertEqual(automatic['by_source']['generated']['total'], 1)
        self.assertEqual(automatic['by_source']['unknown']['total'], 1)
        turns[0]['user'] = '帮我整理一下发布技能并补充验收步骤'
        audit = self.assess(turns)
        self.assertEqual(audit['by_source']['external']['maintained'], 1)
        self.assertEqual(audit['requested'], 1)
        self.assertEqual(audit['iterated'], 0)
        self.assertEqual(audit['examples'][0]['reuse_days'], 2)
        self.assertGreater(audit['score'], automatic['score'])
        self.assertNotIn('examples', self.assess(turns, strict=True))
        self.assertNotIn('release', json.dumps(self.assess(turns, strict=True)))

    def test_sparse_unknown_and_bulk_loads_do_not_lower_scores(self):
        turns = self.turns()
        self.assertEqual(self.assess(turns)['status'], 'no_library')
        self.skill('release')
        report = self.assess(turns)
        self.assertEqual(report['status'], 'unknown_origin')
        self.assertIsNone(report['score'])
        overall = dual.score_subset(turns, self.profile)
        before = overall['ai_proficiency']
        dual.apply_skill_library(overall, report, self.profile)
        self.assertEqual(overall['ai_proficiency'], before)
        self.assertEqual(len(overall['sub_dimensions']), 6)
        for t in turns:
            t['skills'] = ['release', 'a', 'b', 'c', 'd']
        self.assertEqual(self.assess(turns)['matched'], 0)
        turns[0]['user'] = '/release'
        turns[1]['user'] = '/release'
        turns[1]['hygiene'] = 'infra_retry'
        self.assertEqual(self.assess(turns)['matched'], 1)
        self.assertEqual(self.assess(turns)['reused'], 0)

    def test_creation_before_window_only_identifies_source(self):
        self.skill('release')
        self.skill('manual')
        (self.root / '.usage.json').write_text('{"manual":{"created_by":"user"}}')
        (self.root / '.curator_ledger.jsonl').write_text(json.dumps({
            'actor': 'agent', 'action': 'create', 'skill': 'release', 'ts': '2026-10-01T09:00Z'
        }))
        audit = self.assess(self.turns())
        self.assertEqual(audit['by_source']['generated']['total'], 1)
        self.assertEqual(audit['by_source']['user']['total'], 1)
        self.assertEqual(audit['maintained'], 0)
        self.assertEqual(audit['status'], 'no_history')
        self.assertIsNone(audit['score'])

    def test_sustained_use_and_verification_beat_volume(self):
        self.skill('release', organized=False)
        self.events(('release','user','2026-12-01T04:00Z'), ('release','user','2026-12-02T04:00Z'))
        turns = self.turns()
        for t in turns:
            t['actions'] = []
        report = self.assess(turns)
        self.assertEqual(report['iterated'], 1)
        self.assertEqual(report['verified'], 0)
        self.assertEqual(report['organized'], 0)
        for i in range(20):
            self.skill(f'download-{i}')
        self.assertEqual(self.assess(turns)['score'], report['score'])
        turns[-1]['actions'] = ['bash: npm run test']
        richer = self.assess(turns)
        self.assertGreater(richer['score'], report['score'])
        self.assertIsNone(self.assess([turns[0]]*100)['score'])
        for name in ['swe', 'pm']:
            profile = json.loads((REPO / f'profiles/{name}.json').read_text())
            result = dual.score_subset(turns, profile)
            y = result['think_intensity']
            dual.apply_skill_library(result, richer, profile)
            self.assertEqual(result['think_intensity'], y)
            xs = [d for d in result['sub_dimensions'] if d['axis']=='X']
            self.assertAlmostEqual(sum(d['weight'] for d in xs), 1)
            self.assertEqual(xs[-1]['weight'], .2)
            self.assertEqual(result['ai_proficiency'], round(sum(d['weight']*d['score'] for d in xs), 1))
            self.assertEqual(result['composite'], round(.55*y+.45*result['ai_proficiency'], 1))

    def test_git_add_alone_and_similar_email_are_not_personal_edits(self):
        repo = self.home / 'repo'
        repo.mkdir()
        path = repo / 'skills/release/SKILL.md'
        path.parent.mkdir(parents=True)
        def run(*args, email='me@example.test'):
            env = dict(os.environ, GIT_AUTHOR_NAME='Fixture', GIT_COMMITTER_NAME='Fixture',
                       GIT_AUTHOR_EMAIL=email, GIT_COMMITTER_EMAIL=email,
                       GIT_AUTHOR_DATE='2026-12-01T03:00:00Z', GIT_COMMITTER_DATE='2026-12-01T03:00:00Z')
            subprocess.run(['git', '-C', str(repo), '-c', 'commit.gpgSign=false', '-c', 'core.hooksPath=/dev/null',
                            *args], env=env, check=True, capture_output=True)
        run('init')
        path.write_text('---\nname: release\ndescription: Use when testing\n---\n')
        run('add', '.')
        run('commit', '-m', 'Import')
        path.write_text(path.read_text() + 'Team edit\n')
        run('commit', '-am', 'Team edit', email='not-me@example.test')
        options = {'projects': [repo], 'authors': ['me@example.test']}
        report = self.assess(self.turns(), **options)
        self.assertEqual(report['git_added'], 1)
        self.assertEqual(report['git_edited'], 0)
        path.write_text(path.read_text() + 'Personal edit\n')
        run('commit', '-am', 'Personal edit')
        report = self.assess(self.turns(), **options)
        self.assertEqual(report['git_edited'], 1)
        self.assertEqual(report['reused_after_edit'], 1)


if __name__ == '__main__':
    unittest.main()
