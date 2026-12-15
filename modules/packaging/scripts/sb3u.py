"""SB3Utility bridge for trusted local templates, using x86 Windows PowerShell."""
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import tempfile
from zipfile import ZipFile

from build_zipmod import build, maker_rows
from check_zipmod import inspect as check_zip

HERE = Path(__file__).resolve().parent


def invoke(directory, script, *args):
    if not directory:
        raise ValueError('Set sb3_directory in .local/config.json (see docs/install.md).')
    if os.name != 'nt':
        raise OSError('SB3Utility needs Windows and x86 Windows PowerShell.')
    ps = Path(os.environ['SystemRoot']) / 'SysWOW64/WindowsPowerShell/v1.0/powershell.exe'
    if not ps.is_file():
        raise OSError('Missing Windows PowerShell (x86).')
    cmd = [str(ps), '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
           '-File', str(HERE / script), '-Sb3Directory', str(directory), *map(str, args)]
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=900)
    if result.returncode:
        message = result.stdout.decode('mbcs', errors='replace').strip()
        raise RuntimeError(f'{script} failed ({result.returncode}): {message}')


def read_bundle(directory, path=None):
    with tempfile.TemporaryDirectory() as tmp:
        report = Path(tmp) / 'readback.json'
        operation = ['-BundlePath', Path(path).resolve(strict=True)] if path else ['-Probe']
        invoke(directory, 'Read-Sb3Bundle.ps1', '-ReportPath', report, *operation)
        return json.loads(report.read_text(encoding='utf-8-sig'))


def edit(directory, job_path):
    job_path = Path(job_path).resolve(strict=True)
    job = json.loads(job_path.read_text(encoding='utf-8-sig'))
    target = (job_path.parent / job['output']).resolve()
    if target.suffix.lower() != '.unity3d' or os.path.lexists(target):
        raise ValueError('Choose a new .unity3d output for SB3U.')
    invoke(directory, 'Edit-Sb3Bundle.ps1', '-JobPath', job_path)
    saved = read_bundle(directory, target)
    return {'output': str(target), 'cabinet': saved['cabinet'], 'assets': len(saved['assets'])}


def exposed(bundle):
    # Only locally exported assets can satisfy a list lookup. A nested object
    # with the right display name is insufficient.
    assets = {item['path_id']: item for item in bundle['assets']}
    for entry in bundle['container']:
        asset = assets.get(entry['path_id'])
        if entry['file_id'] or not asset:
            continue
        key = PurePosixPath(entry['key'])
        yield asset['type'], {value.casefold() for value in (
            key.as_posix(), key.name, key.stem, asset['name']) if value}


def verify_rows(archive, bundles):
    lookup = {k: list(exposed(v)) for k, v in bundles.items()}
    count = 0
    for name, category, row in maker_rows(archive):
        for ab, field, kind in [('MainAB', 'MainData', 'GameObject'), ('ThumbAB', 'ThumbTex', 'Texture2D')]:
            path = row.get(ab, '')
            key = 'abdata/' + path
            if ab == 'ThumbAB' and key not in lookup:
                # The builder separately checks PNG paths and declared external dependencies.
                continue
            value = row.get(field, '').casefold()
            if not any(t == kind and value in keys for t, keys in lookup.get(key, [])):
                raise ValueError(f"{name} ({category}/{row['ID']}): {field}={value!r} is not an "
                                 f"exported {kind} in {path}.")
            count += 1
    return count


def read_archive(directory, path):
    bundles = {}
    with ZipFile(path) as archive, tempfile.TemporaryDirectory() as folder:
        for info in archive.infolist():
            if not info.filename.lower().endswith('.unity3d'):
                continue
            # Never extract an archive-supplied path. Each bundle gets its own folder.
            target = Path(folder) / str(len(bundles)) / 'abdata' / 'bundle.unity3d'
            target.parent.mkdir(parents=True)
            with archive.open(info) as src, target.open('xb') as dst:
                shutil.copyfileobj(src, dst, length=1024 * 1024)
            bundle = read_bundle(directory, target)
            if any(b['cabinet'].casefold() == bundle['cabinet'].casefold() for b in bundles.values()):
                raise ValueError('Two bundled files use the same CAB identifier.')
            bundles[info.filename] = bundle
        count = verify_rows(archive, bundles)
    return {'reader': 'SB3Utility', 'list_targets': count, 'bundles': bundles}


def inspect(directory, path, reader=None):
    path = Path(path).resolve(strict=True)
    if path.suffix.lower() in ('.unity3d', '.fbx'):
        return read_bundle(directory, path)
    if path.suffix.lower() != '.zipmod':
        raise ValueError('Expected .fbx, .unity3d or .zipmod.')
    result = check_zip(path, reader)
    result['bundle_readback'] = read_archive(directory, path)
    return result


def pack(directory, job, registry, reader=None):
    def verify(path):
        report = read_archive(directory, path)
        # The full inventory remains available using inspect --input final.zipmod.
        report['bundles'] = {k: {'cabinet': v['cabinet'], 'assets': len(v['assets'])}
                             for k, v in report['bundles'].items()}
        return report
    return build(job, registry, reader, verify_bundle=verify)
