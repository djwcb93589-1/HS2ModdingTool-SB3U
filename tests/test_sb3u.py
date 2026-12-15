"""Synthetic task and archive checks; no third-party binary or game file needed."""
from io import BytesIO
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import check_public
import hs2tool
import task_setup
import sb3u


def sample_bundle():
    return {
        'cabinet': 'CAB-test',
        'assets': [
            {'path_id': '-9007199254740993', 'type': 'GameObject', 'name': 'example_top'},
            {'path_id': '22', 'type': 'Texture2D', 'name': 'example_thumb'},
        ],
        'container': [
            {'file_id': 0, 'path_id': '-9007199254740993', 'key': 'assets/example_top.prefab'},
            {'file_id': 0, 'path_id': '22', 'key': 'assets/example_thumb.png'},
        ],
    }


class BridgeTests(unittest.TestCase):
    def make_archive(self, duplicate=False):
        data = BytesIO()
        csv = 'abdata/list/characustom/00/fo_top_00.csv'
        with ZipFile(data, 'w') as out:
            out.write(ROOT / 'templates/zipmod-stage' / csv, csv)
            out.writestr('abdata/chara/example/top.unity3d', b'synthetic')
            if duplicate:
                out.writestr('abdata/chara/example/copy.unity3d', b'synthetic')
        return data

    def test_actual_archive_bytes_and_exported_targets(self):
        def read(directory, path):
            self.assertEqual(path.read_bytes(), b'synthetic')
            return sample_bundle()
        with patch.object(sb3u, 'read_bundle', side_effect=read):
            self.assertEqual(sb3u.read_archive(None, self.make_archive())['list_targets'], 2)
            with self.assertRaisesRegex(ValueError, 'same CAB'):
                sb3u.read_archive(None, self.make_archive(True))

    def test_an_unexported_or_external_object_cannot_satisfy_the_list(self):
        for field, value in [('file_id', 2), ('path_id', '100')]:
            fake = sample_bundle()
            fake['container'][0][field] = value
            with patch.object(sb3u, 'read_bundle', return_value=fake):
                with self.assertRaisesRegex(ValueError, 'MainData'):
                    sb3u.read_archive(None, self.make_archive())

    def test_thumbnail_must_be_a_texture(self):
        fake = sample_bundle()
        fake['assets'][1]['type'] = 'GameObject'
        with patch.object(sb3u, 'read_bundle', return_value=fake):
            with self.assertRaisesRegex(ValueError, 'ThumbTex'):
                sb3u.read_archive(None, self.make_archive())

    def test_workflow_wont_publish_an_unreadable_bundle(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            blend = root / 'demo.blend'
            blend.write_bytes(b'blend')
            task_setup.create(blend)
            work = root / '_packaging'
            item = work / 'stage/abdata/chara/example/top.unity3d'
            item.parent.mkdir(parents=True)
            item.write_bytes(b'not a valid bundle')
            registry = root / 'ids.jsonl'
            from registry import reserve
            reserve(registry, 'example', 'example.outfit', 123456)
            with patch.dict('os.environ', {'HS2MOD_GAME_ZIP_READER': ''}):
                with self.assertRaisesRegex(ValueError, 'sb3_directory'):
                    sb3u.pack(None, work / 'zipmod.json', registry)
            self.assertFalse(list((root / 'deliverables').iterdir()))

    def test_init_task_keeps_original_and_supports_a_dry_run(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            source, template = root / '演示 1.blend', root / 'sample.unity3d'
            source.write_bytes(b'original')
            template.write_bytes(b'copy')
            result = task_setup.create(source, template)
            task = json.loads(Path(result['task']).read_text(encoding='utf-8'))
            self.assertEqual(task['source_blend'], source.name)
            self.assertEqual((root / '_packaging/input/template.unity3d').read_bytes(), b'copy')
            plan = hs2tool.execute_task(result['task'], {'blender': 'example'}, dry_run=True)
            self.assertEqual([s['id'] for s in plan['stages']], ['fitting', 'rigging', 'edit', 'pack'])
            with self.assertRaises(FileExistsError):
                task_setup.create(source, template)
            self.assertEqual(source.read_bytes(), b'original')
            self.assertEqual(template.read_bytes(), b'copy')

    def test_private_task_files_and_other_tables_are_blocked(self):
        for name in ['sb3.json', 'zipmod.json', 'STATUS.md', 'privacy-terms.json', 'other.csv']:
            self.assertTrue(check_public.scan_bytes(name, b'example'))
        self.assertTrue(check_public.scan_bytes('name' + '@' + 'example.org.md', b'example'))
