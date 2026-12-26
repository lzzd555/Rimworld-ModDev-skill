import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / 'skills/rimworld-debug/scripts/content_load.py'
SPEC = importlib.util.spec_from_file_location('content_load', SCRIPT)
content = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(content)


class ContentMatrixTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.write('About/About.xml', '''<ModMetaData><packageId>Example.Test</packageId>
          <modDependencies><li><packageId>Core.Dependency</packageId></li></modDependencies>
          </ModMetaData>''')
        self.write('LoadFolders.xml', '''<loadFolders><v1.6><li>Common</li></v1.6>
          <v1.7><li>Common</li>
            <li IfModActive="X.A, X.B">Any</li>
            <li IfModActiveAll="X.A,X.B">Both</li>
            <li IfModNotActive="X.A, X.B">Neither</li>
          </v1.7></loadFolders>''')
        self.write('Common/Defs/item.xml', '<Defs><ThingDef><defName>Base</defName></ThingDef></Defs>')
        self.write('Common/Defs/gated.xml', '''<Defs>
          <ThingDef MayRequire="X.A, X.B"><defName>Double</defName></ThingDef>
          <ThingDef MayRequireAnyOf="X.B, X.A"><defName>Either</defName></ThingDef>
          </Defs>''')
        self.write('Any/Defs/item.xml', '<Defs><ThingDef><defName>Variant</defName></ThingDef></Defs>')
        self.write('Both/Textures/both.png', 'both')
        self.write('Neither/Textures/none.png', 'none')
        self.config = self.write('ModsConfig.xml', '''<ModsConfigData><activeMods>
          <li>EXAMPLE.Test</li><li>Core.Dependency</li><li>x.a_steam</li>
          </activeMods></ModsConfigData>''')

    def write(self, name, body):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding='utf-8')
        return path

    def cli(self, command, *args, code=0):
        proc = subprocess.run([sys.executable, '-B', str(SCRIPT), command, '--root', str(self.root),
                               '--target', '1.7', *map(str, args)], capture_output=True, text=True)
        self.assertEqual(code, proc.returncode, proc.stderr or proc.stdout)
        return json.loads(proc.stdout)

    def test_config_filters_before_shadowing(self):
        report = self.cli('check', '--active-mods', self.config)
        self.assertEqual(report['defKeys'], ['ThingDef:Either', 'ThingDef:Variant'])
        self.assertEqual(report['shadowed'], ['Common/Defs/item.xml'])
        self.assertEqual(report['roles']['Textures'], 0)
        self.assertEqual(report['unverified'], [])
        self.assertFalse(report['evidence']['gameLoaded'])

    def test_unknown_and_unconfigured_conditions_remain_candidates(self):
        report = content.audit(self.root, '1.7')
        self.assertEqual(report['defKeys'], ['ThingDef:Base'])
        self.assertIn('ThingDef:Variant', report['conditionalDefKeys'])
        self.assertIsNone(content.folder_enabled({'IfModActiveAll': 'x.a', 'Future': 'x.b'}, {'x.a'}))
        self.write('Common/Defs/future.xml',
                   '<Defs><ThingDef MayRequireAllOf="X.A"><defName>Unknown</defName></ThingDef></Defs>')
        report = content.audit(self.root, '1.6', active_mods={'x.a', 'core.dependency'})
        self.assertEqual(report['conditionalDefKeys'], ['ThingDef:Unknown'])

    def test_matrix_reports_changes_and_preserves_config(self):
        before = self.config.read_bytes()
        out = self.root / '.local/matrix.json'
        report = self.cli('matrix', '--optional', 'X.B', '--optional', 'x.a',
                          '--active-mods', self.config, '--out', out, '--limit', '1')
        self.assertEqual(len(report['cases']), 4)
        self.assertTrue(report['cases'][-1]['truncated'])
        cases = json.loads(out.read_text(encoding='utf-8'))['cases']
        self.assertEqual(cases[0]['roles']['Textures'], 1)
        self.assertEqual(cases[1]['switchedFiles'], ['Defs/item.xml'])
        self.assertEqual(cases[2]['removedDefs'], ['ThingDef:Base'])
        self.assertIn('ThingDef:Double', cases[3]['addedDefs'])
        self.assertEqual(cases[3]['addedFiles'], ['Textures/both.png'])
        self.assertEqual(cases[3]['removedFiles'], ['Textures/none.png'])
        self.assertEqual(before, self.config.read_bytes())
        self.cli('check', '--out', out, code=2)

    def test_conflict_and_dependency_risks_are_case_specific(self):
        self.write('Any/Defs/conflict.xml', '<Defs><ThingDef><defName>Variant</defName></ThingDef></Defs>')
        report = self.cli('matrix', '--optional', 'x.a', code=1)
        self.assertTrue(report['inferredBase'])
        self.assertTrue(report['cases'][0]['passed'])
        self.assertEqual(report['cases'][1]['errors'][0]['code'], 'duplicate_def')
        cases = content.matrix(self.root, '1.7', ['Core.Dependency'])['cases']
        self.assertEqual(cases[0]['errors'][0]['code'], 'missing_dependency')
        self.assertTrue(cases[1]['passed'])

    def test_current_disk_baseline_uses_same_conditions(self):
        report = self.cli('check', '--active-mods', self.config, '--baseline-target', '1.6', code=1)
        self.assertEqual(report['comparison']['missingDefKeys'], ['ThingDef:Base'])
        self.assertFalse(report['comparison']['conditionalEvidence'])

    def test_version_specific_dependency_and_fallback(self):
        self.write('About/About.xml', '''<ModMetaData><packageId>Example.Test</packageId>
          <supportedVersions><li>1.6</li></supportedVersions>
          <modDependenciesByVersion><v1.6><li><packageId>Core.New</packageId></li>
          </v1.6></modDependenciesByVersion></ModMetaData>''')
        for target in ('1.6', '1.7'):
            result = content.audit(self.root, target, active_mods={'example.test'})
            self.assertEqual(result['dependencies'], ['core.new'])
            self.assertEqual(result['errors'][0]['code'], 'missing_dependency')

    def test_reject_invalid_inputs(self):
        self.cli('check', '--active-mods', self.write('invalid.xml', '<broken>'), code=2)
        self.cli('check', '--active-mods', self.write('empty.xml', '<ModsConfigData><activeMods/></ModsConfigData>'), code=2)
        self.cli('matrix', code=2)
        self.cli('matrix', '--optional', 'a', '--baseline-target', '1.6', code=2)
        with self.assertRaises(ValueError):
            content.matrix(self.root, '1.7', list('abcdef'))
