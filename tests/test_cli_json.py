"""Public archive readers reject duplicate JSON keys instead of hiding values."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_curriculum_runtime import engine, SKILL_ROOT


class StrictJsonCliTests(unittest.TestCase):
    def reject_duplicate(self, text):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'fictional.json'
            path.write_text(text, encoding='utf-8')
            commands = [
                ['learning_engine.py', 'validate', str(path)],
                ['curriculum_runtime.py', 'validate', str(path)],
                ['adaptive_learning.py', 'metrics', '--state', str(path)],
                ['goal_management.py', 'metrics', '--state', str(path)],
            ]
            for name, *args in commands:
                with self.subTest(tool=name):
                    run = subprocess.run([sys.executable, '-B', str(SKILL_ROOT / 'scripts' / name), *args],
                                         text=True, encoding='utf-8', capture_output=True, timeout=30)
                    self.assertIn(run.returncode, (1, 2), run.stdout + run.stderr)
                    self.assertIn('duplicate', (run.stdout + run.stderr).lower())
                    self.assertNotIn('Traceback', run.stdout + run.stderr)
            self.assertEqual(text, path.read_text(encoding='utf-8'))

    def test_duplicate_active_goal_cannot_silently_select_the_last_value(self):
        original = json.dumps(engine.new_state('Fictional duplicate-key test'), ensure_ascii=False)
        self.reject_duplicate('{"active_goal_id":"silently-hidden-goal",' + original[1:])

    def test_duplicate_nested_profile_value_is_not_silently_overwritten(self):
        original = json.dumps(engine.new_state('Fictional duplicate-key test'), ensure_ascii=False)
        needle = '"display_name": "Fictional duplicate-key test"'
        self.assertIn(needle, original)
        self.reject_duplicate(original.replace(needle, '"display_name":"silently-hidden-name",' + needle, 1))


if __name__ == '__main__':
    unittest.main()
