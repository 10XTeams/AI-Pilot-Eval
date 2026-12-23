"""Headline numbers of the report's journey page: skill runs, longest AI work on one instruction, active days."""
import importlib.util
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / 'skills' / 'ai-pilot-eval' / 'scripts'


def load_mod(name, file):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ym = load_mod('ti_ym_journey', 'ymeasure.py')
agg = load_mod('ti_agg_journey', 'aggregate.py')


class TestJourney(unittest.TestCase):
    def uses(self, user, skills=()):
        return ym.skill_uses({'user': user, 'skills': list(skills)}, ym.BUILTIN_CMDS)

    def test_typed_skill_counts_once(self):
        self.assertEqual(self.uses('/opera:next'), ['opera:next'])
        self.assertEqual(self.uses('/next now', ['opera:next']), ['opera:next'])

    def test_controls_paths_and_text_are_not_skills(self):
        for u in ('/clear', '/goal finish it', '/Users/me/file.txt', '/ hello', '/', 'plain'):
            self.assertEqual(self.uses(u), [], u)

    def test_repeated_calls_all_count(self):
        self.assertEqual(self.uses('go', ['a', 'a', 'b']), ['a', 'a', 'b'])

    def test_machines_merge(self):
        a = {'journey': {'skills': {'x': 2}, 'days': ['2026-12-01', '2026-12-02'], 'longest_s': 90}}
        b = {'journey': {'skills': {'x': 1, 'y': 1}, 'days': ['2026-12-02'], 'longest_s': 400}}
        self.assertEqual(agg.merge_measure([a, b])['journey'],
                         {'skill_runs': 4, 'skill_kinds': 2, 'longest_s': 400, 'active_days': 2, 'days': ['2026-12-01', '2026-12-02'],
                          'first_day': '2026-12-01', 'last_day': '2026-12-02'})

    def test_older_measurement_leaves_it_out(self):
        self.assertIsNone(agg.merge_measure([{'journey': {'skills': {}, 'days': [], 'longest_s': 1}}, {}])['journey'])


if __name__ == '__main__':
    unittest.main()
