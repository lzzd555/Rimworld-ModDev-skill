import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1] / 'skills/rimworld-mod'


class DialogueTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((SKILL / 'assets/dialogue.json').read_text())
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.directory = Path(tmp.name)
        self.page = self.directory / 'test.html'

    def render(self):
        src = self.directory / 'flow.json'
        src.write_text(json.dumps(self.data))
        return subprocess.run([sys.executable, str(SKILL / 'scripts/dialogue_preview.py'),
                               str(src), '--out', str(self.page)], capture_output=True, text=True)

    def test_scenes_and_safe_offline_output(self):
        self.data['nodes']['call']['text']['zh'] = '</script><script>alert(0)</script>'
        result = self.render()
        self.assertEqual(result.returncode, 0, result.stderr)
        paths = list(json.loads(result.stdout)['reachableOutcomes'].values())
        self.assertEqual(paths, [['standby'], ['signal', 'standby']])
        self.assertEqual(list(json.loads(result.stdout)['visibleChoices'].values()),
                         [{'ask': [1]}, {'ask': [0, 1]}])
        page = self.page.read_text()
        self.assertNotIn('<script>alert(0)', page)
        self.assertNotEqual(self.render().returncode, 0)
        self.assertEqual(page, self.page.read_text())

    def test_misspelled_gate_cannot_expose_a_secret(self):
        choice = self.data['nodes']['ask']['choices'][0]
        choice['require'] = choice.pop('requires')
        self.assertIn('unknown fields', self.render().stderr)
        self.assertFalse(self.page.exists())

    def test_repeatable_question_must_have_exit_in_every_scene(self):
        self.data['nodes']['route'] = {'speaker':'A', 'text':{'zh':'再问', 'en':'Ask'}, 'next':'ask'}
        self.assertEqual(self.render().returncode, 0)
        self.page.unlink()
        self.data['nodes']['ask']['choices'][1]['requires'] = 'log'
        self.assertIn('no exit', self.render().stderr)
        self.assertFalse(self.page.exists())

    def test_uncovered_missing_target_and_translation(self):
        self.data['scenes'].pop('已读航海日志')
        self.assertIn('uncovered', self.render().stderr)
        self.data['nodes']['call']['next'] = 'broken'
        self.assertIn('unknown target', self.render().stderr)
        del self.data['nodes']['call']['text']['en']
        self.assertIn('missing text', self.render().stderr)
