import importlib.util
import io
from pathlib import Path
import struct
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def module(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


zipcheck = module('zipcheck', 'modules/packaging/scripts/check_zipmod.py')


class ArtifactTests(unittest.TestCase):
    def test_local_zip64_sizes_survive_repack_only_if_regenerated(self):
        manifest = b'<manifest><guid>example</guid><name>Demo</name><version>1</version><author>tester</author></manifest>'
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'example.zipmod'
            for stale in (True, False):
                info = zipfile.ZipInfo('manifest.xml')
                if stale:
                    info.extra = struct.pack('<HHQQ', 1, 16, 15, 12)
                with zipfile.ZipFile(path, 'w') as z:
                    z.writestr(info, manifest)
                    z.writestr('abdata/example.unity3d', b'example')
                with zipfile.ZipFile(path) as z:
                    self.assertIsNone(z.testzip())
                if stale:
                    with self.assertRaisesRegex(ValueError, 'manifest.xml.*ZIP64'):
                        zipcheck.inspect(path)
                else:
                    self.assertEqual(zipcheck.inspect(path)['local_headers'], 'pass')

    def test_local_sizes_with_seekable_and_streamed_zip32_or_zip64(self):
        class Stream(io.BytesIO):
            def seek(self, *args):
                raise io.UnsupportedOperation

        for sink in (io.BytesIO, Stream):
            for force64 in (False, True):
                with self.subTest(stream=sink.__name__, zip64=force64):
                    data = sink()
                    with zipfile.ZipFile(data, 'w', zipfile.ZIP_DEFLATED) as z:
                        with z.open('manifest.xml', 'w', force_zip64=force64) as f:
                            f.write(b'<manifest><guid>x</guid><name>x</name><version>1</version><author>x</author></manifest>')
                        z.writestr('abdata/example.unity3d', b'x')
                    raw = io.BytesIO(data.getvalue())
                    with zipfile.ZipFile(raw) as z:
                        for entry in z.infolist():
                            zipcheck.check_local_header(raw, entry)
                    broken = bytearray(data.getvalue())
                    if sink is Stream:
                        # Change the descriptor length, leaving payload and central CRC intact.
                        broken[broken.index(b'PK\x07\x08') + 8] ^= 1
                    else:
                        offset = 30 + len('manifest.xml') + 4 if force64 else 18
                        broken[offset] ^= 1
                    with self.assertRaisesRegex(ValueError, 'manifest.xml'):
                        zipcheck.inspect(io.BytesIO(broken))

    def test_zip_crc_and_manifest(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'example.zipmod'
            with zipfile.ZipFile(path, 'w') as z:
                z.writestr('manifest.xml', '<manifest><guid>example.mod</guid><name>Example</name><version>1</version><author>default</author></manifest>')
                z.writestr('abdata/example.unity3d', 'synthetic bundle; not a real Unity asset')
            result = zipcheck.inspect(path)
            self.assertEqual(result['crc'], 'pass')
            self.assertEqual(result['bundle_readback'], 'not performed')

    def test_zip_traversal_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'example.zipmod'
            with zipfile.ZipFile(path, 'w') as z:
                z.writestr('../escaped', 'invalid')
            with self.assertRaises(ValueError):
                zipcheck.inspect(path)


if __name__ == '__main__':
    unittest.main()
