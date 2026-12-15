import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import check_public as privacy
import hs2tool as runner


class ReferenceTests(unittest.TestCase):
    def test_bundled_references_inspected_and_pinned(self):
        hashes = json.loads((ROOT / 'resources/references/manifest.json').read_text())['sha256']
        self.assertEqual(set(hashes), privacy.REFERENCE_PATHS)
        for name, expected in hashes.items():
            data = (ROOT / name).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), expected)
            self.assertEqual(privacy.scan_bytes(name, data, reference_hashes=hashes), [])
            self.assertTrue(privacy.scan_bytes(name, data + b'changed', reference_hashes=hashes))
        with zipfile.ZipFile(ROOT / 'resources/references/standard-bones.xlsx') as z:
            self.assertFalse(any(n.startswith(('xl/media/', 'xl/drawings/')) for n in z.namelist()))

    def test_other_model_paths_still_blocked(self):
        self.assertTrue(privacy.scan_bytes('resources/references/other.obj', b'v 0 0 0\n'))

    def test_geometry_numbers_do_not_become_identity_matches(self):
        name = 'resources/references/head-reference.obj'
        data = b'v 0.123456 1 2\nf 1/1/1 2/2/2 3/3/3\n'
        hashes = {name: hashlib.sha256(data).hexdigest()}
        self.assertEqual(privacy.scan_bytes(name, data, ['12345'], hashes), [])
        for added in (b'# author 12345\n', b'o 12345\n', b'v private_name 0 0\n', b'mtllib external.mtl\n'):
            changed = data + added
            hashes[name] = hashlib.sha256(changed).hexdigest()
            self.assertTrue(privacy.scan_bytes(name, changed, ['12345', 'private_name'], hashes))

    def test_workbook_inner_metadata_scanned_even_when_hash_matches(self):
        name = 'resources/references/standard-bones.xlsx'
        cases = [('docProps/core.xml', '<root>fictional_private_name</root>'),
                 ('_rels/.rels', '<Relationships><Relationship TargetMode="External" Target="outside.xlsx" /></Relationships>'),
                 ('xl/media/image.png', 'unexpected-image')]
        for member, content in cases:
            buffer = io.BytesIO()
            with zipfile.ZipFile(buffer, 'w') as z:
                z.writestr(member, content)
            data = buffer.getvalue()
            self.assertTrue(privacy.scan_bytes(name, data, ['fictional_private_name'],
                            {name: hashlib.sha256(data).hexdigest()}))

    def test_staged_manifest_cannot_be_replaced_by_working_manifest(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            command = ['git', '-c', 'safe.directory=' + root.as_posix(), '-C', str(root)]
            subprocess.run(command + ['init'], check=True, capture_output=True)
            name = 'resources/references/head-reference.obj'
            path = root / name; path.parent.mkdir(parents=True)
            path.write_bytes(b'v 0 0 0\n')
            manifest = path.parent / 'manifest.json'
            manifest.write_text(json.dumps({'sha256': {name: 'incorrect'}}))
            subprocess.run(command + ['add', '.'], check=True, capture_output=True)
            manifest.write_text(json.dumps({'sha256': {name: hashlib.sha256(path.read_bytes()).hexdigest()}}))
            self.assertFalse(privacy.check(root, 'working')['findings'])
            self.assertTrue(privacy.check(root, 'staged')['findings'])

    def test_public_references_without_private_configuration(self):
        with tempfile.TemporaryDirectory() as temp:
            config = runner.load_config(Path(temp) / 'missing.json')
            self.assertTrue(runner.config_path(config['bone_list']).is_file())
        found = runner.find_assets({}, module='rigging')
        self.assertEqual(len(found), 3)
        self.assertTrue(all(a['scope'] == 'public' and a['exists'] for a in found))
        found = runner.find_assets({'asset_catalog': '.local/assets/catalog.json'}, 'standard-body')
        self.assertEqual(len(found), 1)


if __name__ == '__main__':
    unittest.main()
