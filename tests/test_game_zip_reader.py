"""Optional Windows integration tests with an explicitly supplied reader assembly."""
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
import zipfile

SCRIPT = Path(__file__).resolve().parents[1] / 'modules/packaging/scripts/TestGameZip.ps1'
READER = os.environ.get('HS2MOD_TEST_ZIP_READER')


@unittest.skipUnless(os.name == 'nt' and READER, 'Set HS2MOD_TEST_ZIP_READER to the local game ZIP reader')
class GameZipReaderTests(unittest.TestCase):
    def run_reader(self, archive, report):
        return subprocess.run(
            ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(SCRIPT),
             '-ArchivePath', str(archive), '-ReaderAssembly', READER, '-ReportPath', str(report)],
            capture_output=True, timeout=30,
        )

    def test_streams_payload_and_refuses_existing_report(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            archive, report = root / 'valid.zip', root / 'report.json'
            payload = bytes(range(256)) * 1024
            with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as z:
                z.writestr('assets/sample.bin', payload)
                z.writestr('empty.txt', b'')
            result = self.run_reader(archive, report)
            self.assertEqual(result.returncode, 0, result.stderr)
            data = json.loads(report.read_text('utf8'))
            self.assertTrue(data['test_archive'])
            self.assertEqual(data['entries'][0]['sha256'], hashlib.sha256(payload).hexdigest())
            self.assertEqual(data['entries'][0]['bytes'], len(payload))
            before = report.read_bytes()
            self.assertNotEqual(self.run_reader(archive, report).returncode, 0)
            self.assertEqual(before, report.read_bytes())

    def test_rejects_unsafe_duplicate_and_corrupt_archives(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for kind, names in [('unsafe', ['../outside.txt']), ('duplicate', ['Item.txt', 'item.txt'])]:
                archive, report = root / (kind + '.zip'), root / (kind + '.json')
                with zipfile.ZipFile(archive, 'w') as z:
                    for name in names:
                        z.writestr(name, b'data')
                self.assertNotEqual(self.run_reader(archive, report).returncode, 0)
                self.assertFalse(report.exists())
            archive, report = root / 'corrupt.zip', root / 'corrupt.json'
            with zipfile.ZipFile(archive, 'w') as z:
                z.writestr('sample.bin', b'unique-payload')
            archive.write_bytes(archive.read_bytes().replace(b'unique-payload', b'broken-payload'))
            self.assertNotEqual(self.run_reader(archive, report).returncode, 0)
            self.assertFalse(report.exists())

    def test_repack_with_stale_local_zip64_sizes(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            archive, report = root / 'repacked.zip', root / 'report.json'
            for stale in (True, False):
                entry = zipfile.ZipInfo('manifest.xml')
                if stale:
                    entry.extract_version = 45
                    entry.extra = struct.pack('<HHQQ', 1, 16, 320, 80)
                with zipfile.ZipFile(archive, 'w') as z:
                    z.writestr(entry, b'<manifest/>')
                with zipfile.ZipFile(archive) as z:
                    self.assertIsNone(z.testzip())
                result = self.run_reader(archive, report)
                self.assertEqual(result.returncode == 0, not stale, result.stderr)
                self.assertEqual(report.exists(), not stale)


if __name__ == '__main__':
    unittest.main()
