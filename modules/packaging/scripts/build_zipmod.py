"""Pack an explicit set of prepared HS2 Maker files without changing their contents."""
import argparse
import csv
import io
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import stat
import sys
import tempfile
import xml.etree.ElementTree as ET
from zipfile import BadZipFile, ZipFile, ZipInfo, ZIP_DEFLATED

from check_zipmod import inspect
from registry import allocations

ROOT = Path(__file__).resolve().parents[3]
LIST_DIR = 'abdata/list/characustom/'


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def registry_path(registry):
    explicit = registry or os.environ.get('HS2MOD_ID_REGISTRY')
    if explicit:
        return Path(explicit)
    config = ROOT / '.local/config.json'
    settings = read_json(config) if config.is_file() else {}
    return ROOT / (settings.get('id_registry') or '.local/registry/mod-ids.jsonl')


def positive_id(value, label):
    if not value.isascii() or not value.isdecimal() or not 0 < int(value) <= 0x7fffffff:
        raise ValueError(f'{label}: expected a positive integer.')
    return int(value)


def maker_rows(archive):
    """Yield (CSV path, category number, named cells) from the actual archive."""
    required = {'ID', 'MainAB', 'MainData'}
    for name in archive.namelist():
        if not name.startswith(LIST_DIR) or not name.lower().endswith('.csv'):
            continue
        data = archive.read(name).decode('utf-8-sig')
        rows = [[v.strip() for v in row] for row in csv.reader(io.StringIO(data, newline=''), strict=True)
                if row and any(v.strip() for v in row)]
        if len(rows) < 5 or rows[3][0] != 'ID':
            raise ValueError(f'{name}: expected three metadata rows, ID header and at least one item.')
        category = positive_id(rows[0][0], name + ' category')
        columns = rows[3]
        if not required.issubset(columns) or len(set(columns)) != len(columns):
            raise ValueError(f'{name}: expected unique columns including ID, MainAB, MainData.')
        for number, cells in enumerate(rows[4:], 5):
            if len(cells) != len(columns):
                raise ValueError(f'{name} row {number}: column count differs from the header.')
            row = dict(zip(columns, cells))
            if any(row[key] in ('', '0') for key in required):
                raise ValueError(f'{name} row {number}: ID, MainAB and MainData must be populated.')
            yield name, category, row


def check_lists(archive, registry, external):
    xml = ET.fromstring(archive.read('manifest.xml'))
    if xml.tag != 'manifest' or any(len(xml.findall(k)) != 1 for k in ('guid', 'name', 'version', 'author')):
        raise ValueError('Expected a manifest with one guid, name, version and author.')
    ranges = allocations(registry, xml.findtext('guid').strip())
    names = set(archive.namelist())
    seen, prefabs, tables, used = set(), {}, set(), set()

    def check_bundle(path, label, local=False):
        if not path.lower().endswith('.unity3d'):
            raise ValueError(f'{label}: expected a .unity3d bundle.')
        if 'abdata/' + path in names:
            return
        if not local and path in external:
            used.add(path)
            return
        raise ValueError(f'{label}: missing abdata/{path}.')

    for name, category, row in maker_rows(archive):
        tables.add(name)
        key = positive_id(row['ID'], name + ' ID')
        if not any(start <= key <= end for start, end in ranges):
            raise ValueError(f'{name}: ID {key} is not allocated to this manifest GUID.')
        if (category, key) in seen:
            raise ValueError(f'{name}: duplicate category {category} ID {key}.')
        seen.add((category, key))
        prefab = (row['MainAB'], row['MainData'])
        if prefabs.setdefault(key, prefab) != prefab:
            raise ValueError(f'{name}: ID {key} is already used for a different Prefab.')
        check_bundle(row['MainAB'], name + ' MainAB', local=True)
        for field, path in row.items():
            if field == 'MainAB' or not field.endswith('AB') or path in ('', '0'):
                continue
            if field == 'ThumbAB':
                asset = row.get('ThumbTex', '')
                if asset in ('', '0'):
                    raise ValueError(f'{name}: ThumbAB requires ThumbTex.')
                if not path.lower().endswith('.unity3d'):
                    if f'abdata/{path}/{asset}.png' not in names:
                        raise ValueError(f'{name}: missing PNG thumbnail for {asset}.')
                    continue
            check_bundle(path, name + ' ' + field)
    if not seen:
        raise ValueError(f'Expected a Maker CSV under {LIST_DIR}.')
    for node in xml.findall('MaterialEditor/Shader'):
        path = node.get('AssetBundle', '').strip()
        if path:
            check_bundle(path, 'MaterialEditor Shader')
    if used != external:
        raise ValueError('Remove unused external_bundles entries: ' + ', '.join(sorted(external - used)))
    return {'tables': len(tables), 'rows': len(seen), 'prefabs': len(prefabs),
            'id_registry': 'pass', 'external_bundles': sorted(used)}


def entries(root, files):
    if (not isinstance(files, list) or not all(isinstance(n, str) for n in files)
            or 'manifest.xml' not in files or len({n.casefold() for n in files}) != len(files)):
        raise ValueError('Provide a files array with manifest.xml and unique archive paths.')
    for name in files:
        rel = PurePosixPath(name)
        allowed = (name == 'manifest.xml' or name.startswith('abdata/') and
                   (rel.suffix.lower() in ('.unity3d', '.png') or
                    name.startswith(LIST_DIR) and rel.suffix.lower() == '.csv'))
        if (not allowed or rel.as_posix() != name or any(c in name for c in '\\:\0')
                or any(p.startswith('.') or p.endswith((' ', '.')) for p in rel.parts)):
            raise ValueError(f'Invalid archive path or file type: {name!r}')
        source = root
        for part in rel.parts:
            source = source / part
            info = source.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise ValueError(f'Links are not allowed in staging: {name!r}')
        if not source.is_file() or not source.resolve().is_relative_to(root) or not info.st_size:
            raise ValueError(f'Expected a nonempty staged file: {name!r}')
        yield name, source


def build(job_path, registry=None, game_zip_reader=None, verify_bundle=None):
    """Publish a new file only after all configured readers accept the same candidate."""
    job_path = Path(job_path).resolve(strict=True)
    job = read_json(job_path)
    if not isinstance(job, dict) or set(job) - {'staging', 'files', 'output', 'external_bundles'}:
        raise ValueError('Expected staging, files, output and optional external_bundles in job.')
    root = (job_path.parent / job['staging']).resolve(strict=True)
    output = (job_path.parent / job['output']).absolute()
    if output.suffix.lower() != '.zipmod' or os.path.lexists(output):
        raise ValueError('Choose a new .zipmod output path.')
    external = job.get('external_bundles', [])
    if not isinstance(external, list) or not all(isinstance(p, str) for p in external):
        raise ValueError('external_bundles must be a list of bundle names.')
    sources = list(entries(root, job['files']))
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as folder:
        candidate = Path(folder) / output.name
        with ZipFile(candidate, 'x') as archive:
            for name, source in sources:
                # Use fresh headers without source timestamps, permissions or stale ZIP64 data.
                info = ZipInfo(name)
                info.file_size = source.stat().st_size
                info.compress_type = ZIP_DEFLATED
                with source.open('rb') as src, archive.open(info, 'w') as dst:
                    shutil.copyfileobj(src, dst, length=1024 * 1024)
        report = inspect(candidate, game_zip_reader)
        with ZipFile(candidate) as archive:
            report['maker'] = check_lists(archive, registry_path(registry), set(external))
        if verify_bundle is not None:
            report['bundle_readback'] = verify_bundle(candidate)
        if os.name == 'nt':
            candidate.rename(output)
        else:
            os.link(candidate, output)
    report['output'] = str(output.resolve())
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job', required=True, type=Path)
    parser.add_argument('--registry', type=Path, help='Private allocation registry (JSONL)')
    parser.add_argument('--game-zip-reader', type=Path, help='Installed game SharpZipLib DLL')
    args = parser.parse_args()
    try:
        report = build(args.job, args.registry, args.game_zip_reader)
    except (OSError, ValueError, KeyError, TypeError, csv.Error, BadZipFile, ET.ParseError) as exc:
        print('ERROR:', exc, file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
