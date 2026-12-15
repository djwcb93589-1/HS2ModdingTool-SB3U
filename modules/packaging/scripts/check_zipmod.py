"""Check ZIP local headers, payloads and manifest, optionally with the installed game reader."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import struct
import subprocess
import sys
import tempfile
import zipfile
import xml.etree.ElementTree as ET


def check_local_header(stream, entry):
    stream.seek(entry.header_offset)
    header = stream.read(30)
    if len(header) != 30 or header[:4] != b'PK\x03\x04':
        raise ValueError(f'{entry.filename}: missing local ZIP header.')
    flags, method = struct.unpack_from('<HH', header, 6)
    crc, packed, size, name_len, extra_len = struct.unpack_from('<IIIHH', header, 14)
    if flags != entry.flag_bits or method != entry.compress_type:
        raise ValueError(f'{entry.filename}: inconsistent ZIP flags or compression method.')
    stream.seek(name_len, os.SEEK_CUR)
    extra = stream.read(extra_len)
    local64 = None
    pos = 0
    while pos < extra_len:
        if pos + 4 > len(extra):
            raise ValueError(f'{entry.filename}: truncated local extra field.')
        tag, length = struct.unpack_from('<HH', extra, pos)
        pos += 4
        if pos + length > len(extra):
            raise ValueError(f'{entry.filename}: truncated local extra field.')
        if tag == 1:
            # A local ZIP64 size field contains both original and compressed sizes.
            if length < 16 or local64 is not None:
                raise ValueError(f'{entry.filename}: invalid local ZIP64 sizes.')
            local64 = struct.unpack_from('<QQ', extra, pos)
        pos += length

    marker = 0xffffffff
    if marker in (size, packed) and local64 is None:
        raise ValueError(f'{entry.filename}: missing local ZIP64 sizes.')
    descriptor = bool(flags & 8)
    size_ok = all(v == e or v == marker or (descriptor and v == 0)
                  for v, e in ((size, entry.file_size), (packed, entry.compress_size)))
    if not size_ok or (crc != entry.CRC and not (descriptor and crc == 0)):
        raise ValueError(f'{entry.filename}: local ZIP header disagrees with the central directory.')
    if local64 is not None and any(v != e and not (descriptor and v == 0)
                                   for v, e in zip(local64, (entry.file_size, entry.compress_size))):
        raise ValueError(f'{entry.filename}: stale local ZIP64 sizes.')
    if descriptor:
        stream.seek(entry.compress_size, os.SEEK_CUR)
        data = stream.read(24)
        fmt = '<IQQ' if local64 is not None or max(entry.file_size, entry.compress_size) >= marker else '<III'
        expected = struct.pack(fmt, entry.CRC, entry.compress_size, entry.file_size)
        if not (data.startswith(expected) or data.startswith(b'PK\x07\x08' + expected)):
            raise ValueError(f'{entry.filename}: data descriptor disagrees with the central directory.')


def check_game_reader(path, reader):
    with tempfile.TemporaryDirectory() as work:
        report = Path(work) / 'game-zip.json'
        result = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
                                 '-File', str(Path(__file__).with_name('TestGameZip.ps1').resolve()),
                                 '-ArchivePath', str(Path(path).resolve()), '-ReaderAssembly', str(Path(reader).resolve()),
                                 '-ReportPath', str(report)], stdout=subprocess.DEVNULL)
        if result.returncode:
            raise ValueError(f'Game ZIP verification failed for {path} (exit {result.returncode}).')
        return json.loads(report.read_text(encoding='utf-8-sig'))


def inspect(path, game_zip_reader=None, require_bundle=True):
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if len({n.casefold() for n in names}) != len(names):
            raise ValueError('Duplicate archive entry names.')
        for name in names:
            p = PurePosixPath(name)
            if p.is_absolute() or '..' in p.parts or '\\' in name or ':' in name:
                raise ValueError('Unsafe archive entry path.')
        for entry in archive.infolist():
            check_local_header(archive.fp, entry)
        bad = archive.testzip()
        if bad:
            raise ValueError('CRC failed for an archive entry.')
        if 'manifest.xml' not in names:
            raise ValueError('Missing root manifest.xml.')
        xml = ET.fromstring(archive.read('manifest.xml'))
        for key in ('guid', 'name', 'version', 'author'):
            if not (xml.findtext(key) or '').strip():
                raise ValueError('Missing manifest field: ' + key)
        bundles = [n for n in names if n.lower().endswith('.unity3d')]
        if require_bundle and not bundles:
            raise ValueError('No AssetBundle entries.')
        fingerprint = hashlib.sha256()
        archive.fp.seek(0)
        for block in iter(lambda: archive.fp.read(1024 * 1024), b''):
            fingerprint.update(block)
        result = {'entries': len(names), 'bundles': len(bundles), 'crc': 'pass', 'local_headers': 'pass',
                  'manifest': 'pass', 'archive_sha256': fingerprint.hexdigest(),
                  'bundle_readback': 'not performed', 'game_zip_reader': 'not performed'}
        reader = game_zip_reader or os.environ.get('HS2MOD_GAME_ZIP_READER')
        if reader:
            result['game_zip_reader'] = check_game_reader(path, reader)
            if result['game_zip_reader']['archive_sha256'] != result['archive_sha256']:
                raise ValueError('The game reader saw a different archive during verification.')
        return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input', required=True)
    p.add_argument('--report')
    p.add_argument('--game-zip-reader', help='Installed game SharpZipLib DLL (defaults to HS2MOD_GAME_ZIP_READER).')
    p.add_argument('--allow-no-bundle', action='store_true', help='Also accept Sideloader archives containing only data.')
    args = p.parse_args()
    try:
        result = inspect(args.input, args.game_zip_reader, require_bundle=not args.allow_no_bundle)
        text = json.dumps(result, indent=2) + '\n'
        if args.report:
            target = Path(args.report)
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open('x', encoding='utf-8') as stream:
                stream.write(text)
        print(text)
    except (OSError, ValueError, KeyError, ImportError, zipfile.BadZipFile, ET.ParseError) as exc:
        print('ERROR: ' + str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
