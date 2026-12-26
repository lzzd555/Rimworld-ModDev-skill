import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'skills/rimworld-mod/scripts/resource_lookup.py'


class ResourceLookupTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for name in ('base', 'addon'):
            self.write(name + '/About/About.xml', f'<ModMetaData><packageId>{name}</packageId></ModMetaData>')
        self.write('base/LoadFolders.xml', '''<loadFolders><v1.7>
            <li>Common</li><li IfModActive="other">Linked</li></v1.7></loadFolders>''')
        self.write('base/Common/Defs/stats.xml', '''<Defs><ThingDef Name="HatBase" Abstract="True">
            <statBases><Mass>0.3</Mass></statBases></ThingDef></Defs>''')
        self.write('base/Common/Languages/ChineseSimplified/DefInjected/ThingDef/hats.xml',
                   '<LanguageData><Cap.label>软帽</Cap.label></LanguageData>')
        self.write('base/Common/Textures/Hat_east.png', 'inventory only')
        self.write('base/Common/Textures/Hat_east.png.meta', 'non-image')
        self.hat = '''<Defs><ThingDef ParentName="HatBase"><defName>Cap</defName>
            <apparel><wornGraphicPath>Hat</wornGraphicPath></apparel></ThingDef></Defs>'''
        self.write('base/Linked/Defs/cap.xml', self.hat)
        self.write('addon/LoadFolders.xml', '''<loadFolders><v1.7><li>Common</li>
            <li IfModNotActive="other">Fallback</li></v1.7></loadFolders>''')
        self.write('addon/Fallback/Defs/cap.xml', self.hat)
        self.write('addon/Fallback/Patches/patch.xml', '<Patch><xpath>Defs/ThingDef[defName="Cap"]</xpath></Patch>')

    def write(self, path, text):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding='utf-8')

    def lookup(self, term, extra=''):
        self.write('config.xml', f'<ModsConfigData><activeMods><li>Base</li><li>Addon</li>{extra}</activeMods></ModsConfigData>')
        result = subprocess.run([sys.executable, '-B', str(SCRIPT), '--root', 'base', '--root', 'addon',
                                 '--target', '1.7', '--query', term, '--active-mods', 'config.xml'],
                                cwd=self.root, capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_translation_finds_fallback_and_shared_textures(self):
        for extra, provider in [('', 'addon'), ('<li>other</li>', 'base')]:
            result = self.lookup('软帽', extra)
            self.assertEqual(len(result['definitions']), 2)
            hits = [r for r in result['definitions'] if r['state'] == 'selected']
            self.assertEqual([r['provider'] for r in hits], [provider])
            self.assertEqual(hits[0]['scalarCandidates']['statBases']['Mass'], '0.3')
            self.assertEqual([x['provider'] for x in result['textures']], ['base'])
            self.assertFalse(result['missingTextureCandidates'])
            self.assertEqual(result['patches'][0]['state'], 'inactive' if extra else 'selected')
            self.assertFalse(result['duplicates'])

    def test_cross_provider_duplicate(self):
        self.write('addon/Common/Defs/extra.xml', self.hat)
        result = self.lookup('Cap', '<li>other</li>')
        self.assertEqual(result['duplicates'][0]['defKey'], 'ThingDef:Cap')

    def test_optional_gene_and_missing_texture(self):
        self.write('base/Linked/Defs/gene.xml', '<Defs><XenotypeDef><defName>X</defName></XenotypeDef></Defs>')
        self.write('addon/Common/Defs/pawn.xml', '''<Defs><PawnKindDef><defName>Scout</defName>
            <texPath>Unprovided</texPath><xenotypeSet><xenotypeChances><X>1</X></xenotypeChances>
            </xenotypeSet><hediff MayRequire="missing">Skip</hediff></PawnKindDef></Defs>''')
        result = self.lookup('Scout')
        self.assertEqual(result['missingTextureCandidates'], ['unprovided'])
        self.assertEqual([r['reference'] for r in result['referenceRisks']], ['XenotypeDef:X'])
        self.assertFalse(self.lookup('Scout', '<li>other</li>')['referenceRisks'])
