from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import check_public as privacy


class PrivacyTests(unittest.TestCase):
    def test_uses_configured_external_terms(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve() / 'repo'
            (root / '.local').mkdir(parents=True)
            subprocess.run(['git', 'init', str(root)], check=True, capture_output=True)
            (root / '.gitignore').write_text('.local/\n')
            (root / 'note.md').write_text('synthetic-private-item')
            (root / '.local/config.json').write_text(json.dumps({'privacy_terms': '../terms.json'}))
            terms = root.parent / 'terms.json'
            terms.write_text(json.dumps({'terms': ['synthetic-private-item']}))
            checked = privacy.check(root)
            self.assertTrue(checked['local_terms_loaded'])
            self.assertEqual(checked['findings'][0]['rule'], 'local-deny-term')
            terms.unlink()
            with self.assertRaises(FileNotFoundError):
                privacy.check(root)

    def test_sensitive_patterns(self):
        # Synthetic strings assembled so the public test file itself is clean.
        samples = [chr(81) + ':' + chr(92) + 'private' + chr(92) + 'tool.exe',
                   'sample' + '@' + 'invalid.test', 'sk-' + 'x' * 25,
                   'https://' + 'account:' + 'secret@' + 'invalid.test/repo']
        for sample in samples:
            self.assertTrue(privacy.scan_bytes('example.md', sample.encode()))

    def test_private_name_and_binary(self):
        self.assertTrue(privacy.scan_bytes('.local/notes.md', b'notes'))
        self.assertTrue(privacy.scan_bytes('example.md', bytes([255, 0])))
        self.assertTrue(privacy.scan_bytes('source.py', b'fictional_private_name', ['fictional_private_name']))

    def test_index_reads_staged_blob_not_working_file(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            def git(*args):
                subprocess.run(['git', '-c', 'safe.directory=' + root.as_posix(), '-C', str(root), *args], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            git('init')
            path = root / 'note.md'
            path.write_text('sample' + '@' + 'invalid.test')
            git('add', 'note.md')
            path.write_text('clean working copy')
            self.assertFalse(privacy.check(root, 'working')['findings'])
            self.assertTrue(privacy.check(root, 'staged')['findings'])

    def test_tracked_ignored_private_file_is_checked(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            command = ['git', '-c', 'safe.directory=' + root.as_posix(), '-C', str(root)]
            subprocess.run(command + ['init'], check=True, capture_output=True)
            (root / '.gitignore').write_text('.local/\n')
            (root / '.local').mkdir()
            (root / '.local/notes.md').write_text('private task')
            subprocess.run(command + ['add', '-f', '.local/notes.md'], check=True, capture_output=True)
            self.assertTrue(privacy.check(root, 'working')['findings'])


if __name__ == '__main__':
    unittest.main()
