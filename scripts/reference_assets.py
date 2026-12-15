"""Inspect bundled reference payloads without Blender or spreadsheet dependencies."""
from __future__ import annotations

import io
from pathlib import PurePosixPath
import re
import struct
import xml.etree.ElementTree as ET
import zipfile

REFERENCE_PATHS = {
    'resources/references/body.fbx',
    'resources/references/head-reference.obj',
    'resources/references/standard-bones.xlsx',
}


def fbx_strings(data):
    """Walk scalar string properties, including strings after compressed arrays."""
    if not data.startswith(b'Kaydara FBX Binary  \x00\x1a\x00'):
        raise ValueError('Expected binary FBX')
    version = struct.unpack_from('<I', data, 23)[0]
    if version not in (7400, 7500):
        raise ValueError('Unreviewed FBX version')
    fmt = '<QQQB' if version >= 7500 else '<IIIB'
    header = struct.calcsize(fmt)
    sizes = {'Y': 2, 'C': 1, 'I': 4, 'F': 4, 'D': 8, 'L': 8, 'B': 1, 'Z': 1}
    strings = []

    def nodes(start, stop, depth=0):
        if depth > 64:
            raise ValueError('Excessive FBX nesting')
        pos = start
        while pos + header <= stop:
            end, count, size, name_len = struct.unpack_from(fmt, data, pos)
            if end == 0:
                if any(data[pos:pos + header]):
                    raise ValueError('Invalid FBX sentinel')
                return pos + header
            if not pos < end <= stop or count > 100000:
                raise ValueError('Invalid FBX node extent')
            pos += header
            name = data[pos:pos + name_len].decode('utf-8')
            strings.append(name)
            pos += name_len
            prop_end = pos + size
            if prop_end > end:
                raise ValueError('Invalid FBX properties')
            for _ in range(count):
                kind = chr(data[pos]); pos += 1
                if kind in sizes:
                    pos += sizes[kind]
                elif kind in ('S', 'R'):
                    length = struct.unpack_from('<I', data, pos)[0]; pos += 4
                    value = data[pos:pos + length]; pos += length
                    if kind == 'S':
                        strings.append(value.decode('utf-8').replace('\x00', ' '))
                    elif name != 'FileId':
                        raise ValueError('Unreviewed embedded FBX binary property')
                elif kind in 'ilfdbc':
                    length, encoding, compressed = struct.unpack_from('<III', data, pos)
                    if encoding not in (0, 1) or length > 100000000:
                        raise ValueError('Invalid FBX array')
                    pos += 12 + compressed
                else:
                    raise ValueError('Unknown FBX property type')
                if pos > prop_end:
                    raise ValueError('FBX property exceeds its bounds')
            if pos != prop_end:
                raise ValueError('FBX property size mismatch')
            if pos < end and nodes(pos, end, depth + 1) != end:
                raise ValueError('Unexpected FBX trailing node data')
            pos = end
        return pos

    nodes(27, len(data))
    return '\n'.join(strings)


def reference_text(name, data):
    """Extract metadata to scan; reject external references and opaque additions."""
    if name.endswith('.fbx'):
        return fbx_strings(data)
    if name.endswith('.obj'):
        text = data.decode('utf-8-sig')
        metadata = []
        for line in text.splitlines():
            if line.strip() and not line.startswith(('#', 'v ', 'vt ', 'vn ', 'f ', 's ', 'o ', 'g ')):
                raise ValueError('Unreviewed OBJ directive or external material')
            if line.startswith(('#', 'o ', 'g ')):
                metadata.append(line)
            elif line.strip():
                # Geometry numbers can accidentally contain an account number.
                # Validate their grammar instead of treating coordinates as identity text.
                if line != 's off' and not re.fullmatch(r'[vtnfs]+ [0-9eE+./\-\s]+', line):
                    raise ValueError('Non-numeric OBJ geometry')
        return '\n'.join(metadata)
    if name.endswith('.xlsx'):
        texts = []
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if sum(i.file_size for i in archive.infolist()) > 16000000:
                raise ValueError('Oversized workbook')
            names = archive.namelist()
            if len(names) != len(set(names)):
                raise ValueError('Duplicate workbook member')
            for member in archive.infolist():
                path = PurePosixPath(member.filename)
                if path.is_absolute() or '..' in path.parts or '\\' in member.filename:
                    raise ValueError('Unsafe workbook member')
                content = archive.read(member)
                if member.filename.endswith(('.xml', '.rels')):
                    text = content.decode('utf-8-sig')
                    if '<!DOCTYPE' in text or '<!ENTITY' in text:
                        raise ValueError('Unreviewed XML entity declaration')
                    elem = ET.fromstring(text)
                    for node in elem.iter():
                        if node.attrib.get('TargetMode') == 'External':
                            raise ValueError('External workbook relationship')
                    texts.append(text)
                else:
                    raise ValueError('Unreviewed embedded workbook content')
        return '\n'.join(texts)
    raise ValueError('Unreviewed reference file')
