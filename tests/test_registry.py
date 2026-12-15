import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'modules/packaging/scripts'))
import registry


class RegistryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'registry' / 'mod-ids.jsonl'

    def test_new_file_retry_and_adjacent_range(self):
        row = registry.reserve(self.path, 'example', 'example.outfit', 123456)
        self.assertEqual(row['status'], 'reserved')
        self.assertEqual(row['end'], 123456)
        original = self.path.read_bytes()
        self.assertEqual(registry.reserve(self.path, 'example', 'example.outfit', 123456), row)
        self.assertEqual(self.path.read_bytes(), original)
        registry.reserve(self.path, 'second', 'example.second', 123457, 123460)
        self.assertTrue(self.path.read_bytes().startswith(original))
        self.assertEqual(registry.allocations(self.path, 'EXAMPLE.SECOND'), [(123457, 123460)])

    def test_keep_legacy_information_and_aliases(self):
        row = dict(modKey='测试', guid='example.demo', start=5, end=6,
                   status='occupied', guidAliases=['example.classic'], extra='keep')
        original = json.dumps(row, ensure_ascii=False).encode('utf-8-sig')
        self.path.parent.mkdir()
        self.path.write_bytes(original)
        self.assertEqual(registry.reserve(self.path, '测试', 'example.demo', 5, 6), row)
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(registry.allocations(self.path, 'example.classic'), [(5, 6)])
        with self.assertRaisesRegex(ValueError, 'GUID'):
            registry.reserve(self.path, 'other', 'Example.Classic', 7)
        registry.reserve(self.path, 'other', 'example.other', 7)
        self.assertTrue(self.path.read_bytes().startswith(original + b'\n'))
        self.assertEqual(registry.allocations(self.path, 'example.other'), [(7, 7)])

    def test_reject_conflicts_without_writing(self):
        registry.reserve(self.path, 'example', 'example.demo', 5, 8)
        original = self.path.read_bytes()
        for args in [('a', 'b', 4, 5), ('a', 'b', 8, 9), ('a', 'b', 6, 7),
                     ('a', 'b', 1, 9), ('Example', 'other', 10, 10), ('a', 'example.demo', 1, 2)]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                registry.reserve(self.path, *args)
        self.assertEqual(self.path.read_bytes(), original)

    def test_reject_invalid_inputs_without_creating_a_file(self):
        for args in [(' ', 'b', 1, 2), ('a', '', 1, 2), ('a', 'b', 0, 1), ('a', 'b', True, 2),
                     ('a', 'b', 3, 2), ('a', 'b', 1, 0x80000000)]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                registry.reserve(self.path, *args)
        self.assertFalse(self.path.exists())

    def test_reject_corrupt_or_overlapping_records(self):
        registry.reserve(self.path, 'a', 'example.a', 1, 2)
        valid = self.path.read_bytes()
        for raw in (valid * 2, b'{"broken":', b'[]', b'{"start":0}'):
            self.path.write_bytes(raw)
            with self.assertRaises(ValueError):
                registry.reserve(self.path, 'b', 'example.b', 3)
            self.assertEqual(self.path.read_bytes(), raw)

    def test_competing_writer_cannot_append(self):
        registry.reserve(self.path, 'a', 'example.a', 1)
        original = self.path.read_bytes()
        with self.path.open('a+b') as stream, registry._exclusive(stream):
            with self.assertRaises(OSError):
                registry.reserve(self.path, 'b', 'example.b', 2)
        self.assertEqual(self.path.read_bytes(), original)
        registry.reserve(self.path, 'b', 'example.b', 2)
        self.assertEqual(registry.allocations(self.path, 'example.b'), [(2, 2)])


if __name__ == '__main__':
    unittest.main()
