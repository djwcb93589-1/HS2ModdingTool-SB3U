"""Archive-only checks with synthetic bytes. No game or SB3Utility required."""
import csv
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest import mock
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'modules/packaging/scripts'))
import build_zipmod as pack


class BuildTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = mock.patch.dict(os.environ, HS2MOD_GAME_ZIP_READER='')
        env.start()
        self.addCleanup(env.stop)
        task = Path(tmp.name)
        work = task / '_packaging'
        self.stage = work / 'stage'
        shutil.copytree(ROOT / 'templates/zipmod-stage', self.stage)
        self.data = pack.read_json(ROOT / 'templates/zipmod.example.json')
        self.job = work / 'zipmod.json'
        self.output = work / self.data['output']
        self.bundle = self.stage / self.data['files'][1]
        self.bundle.parent.mkdir(parents=True)
        self.bundle.write_bytes(b'Synthetic payload')
        self.table = self.stage / self.data['files'][2]
        self.registry = task / 'ids.jsonl'
        self.record = dict(modKey='example', guid='example.outfit', status='reserved', start=123456, end=123456)
        self.registry.write_text(json.dumps(self.record), encoding='utf-8')

    def build(self, **kwargs):
        self.job.write_text(json.dumps(self.data), encoding='utf-8-sig')
        return pack.build(self.job, registry=self.registry, **kwargs)

    def edit_item(self, **changes):
        with self.table.open(encoding='utf-8-sig', newline='') as src:
            rows = list(csv.reader(src))
        for key, value in changes.items():
            rows[4][rows[3].index(key)] = value
        with self.table.open('w', encoding='utf-8-sig', newline='') as dst:
            csv.writer(dst).writerows(rows)

    def test_template_and_explicit_files(self):
        (self.stage / 'private.log').write_text('omitted', encoding='utf-8')
        self.edit_item(Name='Example, Top')
        report = self.build()
        self.assertEqual(report['maker']['rows'], 1)
        self.assertEqual(report['bundle_readback'], 'not performed')
        self.assertEqual(report['crc'], 'pass')
        self.assertEqual(report['local_headers'], 'pass')
        with ZipFile(self.output) as archive:
            self.assertEqual(archive.namelist(), self.data['files'])
            for name in self.data['files']:
                self.assertEqual(archive.read(name), (self.stage / name).read_bytes())
        before = self.output.read_bytes()
        with self.assertRaisesRegex(ValueError, 'new .zipmod'):
            self.build()
        self.assertEqual(self.output.read_bytes(), before)

    def test_no_delivery_until_readback(self):
        def verify(candidate):
            self.assertFalse(self.output.exists())
            with ZipFile(candidate) as archive:
                _, category, row = next(pack.maker_rows(archive))
                self.assertEqual(category, 240)
                self.assertEqual(row['MainData'], 'example_top')
            return {'checked': 1}

        with self.assertRaisesRegex(ValueError, 'readback failed'):
            self.build(verify_bundle=mock.Mock(side_effect=ValueError('readback failed')))
        self.assertFalse(self.output.exists())
        self.assertEqual(self.build(verify_bundle=verify)['bundle_readback'], {'checked': 1})

    def test_unsafe_paths_and_unexpected_types(self):
        for entry in ('abdata/../private.png', 'abdata//extra.png', 'abdata/.secret.png',
                      'abdata/file.txt', 'abdata/x.png:alt.png', 'abdata\\x.png', '/abdata/x.png',
                      self.data['files'][1].upper()):
            with self.subTest(entry=entry), self.assertRaises(ValueError):
                self.data['files'].append(entry)
                self.build()
            self.data['files'].pop()
        self.assertFalse(self.output.exists())

    def test_unregistered_and_overlapping_ranges(self):
        self.record['guid'] = 'other'
        self.registry.write_text(json.dumps(self.record), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'not allocated'):
            self.build()
        self.record['guidAliases'] = ['example.outfit']
        self.registry.write_text('\n'.join([json.dumps(self.record)] * 2), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'Overlapping'):
            self.build()
        self.registry.write_text(json.dumps(self.record), encoding='utf-8')
        self.assertEqual(self.build()['maker']['id_registry'], 'pass')

    def test_category_alias_reuses_only_the_same_prefab(self):
        alias = pack.LIST_DIR + '00/alias.csv'
        target = self.stage / alias
        self.data['files'].append(alias)
        shutil.copyfile(self.table, target)
        with self.assertRaisesRegex(ValueError, 'duplicate category'):
            self.build()
        data = self.table.read_text(encoding='utf-8').replace('240', '242', 1)
        target.write_text(data.replace('example_top', 'other'), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'different Prefab'):
            self.build()
        target.write_text(data, encoding='utf-8')
        maker = self.build()['maker']
        self.assertEqual((maker['rows'], maker['prefabs']), (2, 1))

    def test_references_and_explicit_dependencies(self):
        self.edit_item(MainAB='missing.unity3d')
        with self.assertRaisesRegex(ValueError, 'MainAB'):
            self.build()
        self.edit_item(MainAB='chara/example/top.unity3d', ThumbAB='chara/example/thumbs')
        with self.assertRaisesRegex(ValueError, 'missing PNG'):
            self.build()
        png = 'abdata/chara/example/thumbs/example_thumb.png'
        (self.stage / png).parent.mkdir()
        (self.stage / png).write_bytes(b'Synthetic thumbnail')
        self.data['files'].append(png)
        self.edit_item(OverBodyMaskAB='other.unity3d')
        with self.assertRaisesRegex(ValueError, 'OverBodyMaskAB'):
            self.build()
        self.data['external_bundles'] = ['other.unity3d']
        self.assertEqual(self.build()['maker']['external_bundles'], ['other.unity3d'])

    def test_list_required_and_columns_checked(self):
        self.table.write_bytes(self.table.read_bytes().rstrip() + b',extra')
        with self.assertRaisesRegex(ValueError, 'column count'):
            self.build()
        self.data['files'].pop()
        with self.assertRaisesRegex(ValueError, 'Maker CSV'):
            self.build()
        self.assertFalse(self.output.exists())


if __name__ == '__main__':
    unittest.main()
