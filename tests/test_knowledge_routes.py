"""Public routes must resolve to usable, bounded reading instructions."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import hs2tool


class KnowledgeRoutesTests(unittest.TestCase):
    def test_catalog_references_and_tools_resolve(self):
        catalog = json.loads((ROOT / 'docs/part_routes.json').read_text(encoding='utf-8'))
        self.assertEqual(set(catalog['stage_workflows']), set(hs2tool.MODULES))
        for ref in catalog['stage_workflows'].values():
            self.assertTrue(hs2tool.read_knowledge(ref)['text'])
        ids = [p['id'] for p in catalog['parts']]
        self.assertEqual(len(ids), len(set(ids)))
        for part in catalog['parts']:
            self.assertTrue(part['classify'])
            self.assertTrue(part['stop_when'])
            for stage, route in part['stages'].items():
                with self.subTest(part=part['id'], stage=stage):
                    self.assertIn(stage, hs2tool.MODULES)
                    self.assertTrue(route['checks'])
                    self.assertTrue(route['avoid'])
                    self.assertTrue(route['read'])
                    branches = route.get('conditional', [])
                    for branch in branches:
                        self.assertTrue(branch['when'])
                        self.assertTrue(branch['read'])
                    for entry in [route, *branches]:
                        for ref in entry['read']:
                            self.assertTrue(hs2tool.read_knowledge(ref)['text'])
                        for ref in entry.get('tools', []):
                            path = hs2tool.inside(ROOT, ref)
                            self.assertTrue(path.is_file(), ref)
                            self.assertIn(path.relative_to(ROOT).parts[0], ('scripts', 'modules'))

    def test_alias_and_stage_select_only_relevant_work(self):
        self.assertGreaterEqual(len(hs2tool.route_knowledge()), 10)
        result = hs2tool.route_knowledge('机械关节', 'rigging')
        self.assertEqual([p['id'] for p in result], ['joint'])
        self.assertEqual(list(result[0]['stages']), ['rigging'])
        self.assertEqual(result[0]['stages']['rigging']['workflow'],
                         'modules/rigging/docs/workflow.md')
        for query, stage in [('unknown-part', None), ('', None), ('surface', 'rigging')]:
            with self.subTest(query=query, stage=stage), self.assertRaises(ValueError):
                hs2tool.route_knowledge(query, stage)

    def test_optional_diagnostics_do_not_become_unconditional_work(self):
        cloth = hs2tool.route_knowledge('cloth', 'rigging')[0]['stages']['rigging']
        dynamics = 'modules/rigging/docs/dynamics.md#播放顺序与原生替代'
        self.assertNotIn(dynamics, cloth['read'])
        self.assertTrue(any(dynamics in b['read'] and b['when'] for b in cloth['conditional']))
        material = hs2tool.route_knowledge('surface', 'packaging')[0]
        self.assertEqual(list(material['stages']), ['packaging'])
        self.assertEqual(material['stages']['packaging']['workflow'],
                         'modules/packaging/docs/workflow.md')
        effect = hs2tool.route_knowledge('粒子', 'packaging')[0]
        self.assertEqual(effect['id'], 'effect')
        self.assertNotIn('rigging', effect['stages'])

    def test_three_stages_keep_hair_and_accessories(self):
        self.assertEqual(set(hs2tool.MODULES), {'fitting', 'rigging', 'packaging'})
        hair, = hs2tool.route_knowledge('头发')
        self.assertEqual(hair['id'], 'head')
        self.assertEqual(set(hair['stages']), set(hs2tool.MODULES))
        for query in ('头模', '插件'):
            with self.subTest(query=query), self.assertRaises(ValueError):
                hs2tool.route_knowledge(query)

    def test_packaging_routes_include_builder_and_checker(self):
        for entry in hs2tool.route_knowledge():
            with self.subTest(part=entry['id']):
                route, = hs2tool.route_knowledge(entry['id'])
                if 'packaging' not in route['stages']:
                    continue
                stage = route['stages']['packaging']
                self.assertIn('modules/packaging/scripts/sb3u.py', stage['tools'])
                self.assertIn('modules/packaging/scripts/build_zipmod.py', stage['tools'])
                self.assertIn('modules/packaging/scripts/check_zipmod.py', stage['tools'])

    def test_sections_include_children_but_not_siblings_or_fenced_headings(self):
        fixture = ('# Guide\nIntro.\n\n## Part\nBody.\n```text\n## Fake\n```\n'
                   '### Child\nChild body.\n~~~\n## Also fake\n~~~\n'
                   '<a id="symptom"></a>\n## Other\nOther body.\n## Part\nSecond occurrence.\n')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / 'docs').mkdir()
            (root / 'docs/example.md').write_text(fixture, encoding='utf-8')
            with patch.object(hs2tool, 'ROOT', root):
                result = hs2tool.read_knowledge('docs/example.md#part')
                self.assertEqual(result['line'], 4)
                self.assertIn('Child body.', result['text'])
                self.assertIn('## Also fake', result['text'])
                self.assertNotIn('Other body.', result['text'])
                self.assertIn('Second occurrence.', hs2tool.read_knowledge('docs/example.md#part-1')['text'])
                self.assertEqual(hs2tool.read_knowledge('docs/example.md#symptom')['text'], '## Other\nOther body.')
                self.assertEqual(hs2tool.read_knowledge('docs/example.md')['text'], '# Guide\nIntro.')
                with self.assertRaises(ValueError):
                    hs2tool.read_knowledge('docs/example.md#fake')
                for ref in ('../outside.md', '.local/private.md', 'docs/../.local/private.md', 'docs/a.py'):
                    with self.subTest(ref=ref), self.assertRaises(ValueError):
                        hs2tool.read_knowledge(ref)

    def test_public_queries_ignore_invalid_private_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = Path(tmp) / 'invalid.json'
            config.write_text('not json', encoding='utf-8')
            for args in [('route', 'shoe', '--stage', 'packaging'),
                         ('read', 'docs/part_types.md#三个独立判断')]:
                completed = subprocess.run([sys.executable, str(ROOT / 'scripts/hs2tool.py'),
                                            '--config', str(config), *args],
                                           capture_output=True, encoding='utf-8')
                self.assertEqual(completed.returncode, 0, completed.stderr)
                self.assertTrue(completed.stdout.strip())


if __name__ == '__main__':
    unittest.main()
