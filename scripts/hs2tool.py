"""Local module runner and section-level knowledge lookup (standard library only)."""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import uuid
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

ROOT = Path(__file__).resolve().parents[1]
MODULES = ('fitting', 'rigging', 'packaging')
sys.path.insert(0, str(ROOT / 'modules/packaging/scripts'))


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def config_path(value):
    return (ROOT / value).resolve()


def load_config(path=None):
    path = Path(path) if path else ROOT / '.local/config.json'
    defaults = read_json(ROOT / 'config/local.example.json')
    overrides = read_json(path) if path.is_file() else {}
    return dict(defaults, **overrides)


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def inspect_packaged_output(path, env):
    checker = ROOT / 'modules/packaging/scripts/check_zipmod.py'
    result = subprocess.run([sys.executable, str(checker), '--input', str(path), '--allow-no-bundle'],
                            env=env, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if result.returncode:
        raise RuntimeError(f'ZIP verification failed for {path.name}: {result.stderr.strip()}')
    return json.loads(result.stdout)


def inside(root, value):
    path = (root / value).resolve()
    if path == root or not path.is_relative_to(root):
        raise ValueError('Task path escapes its root: ' + str(value))
    return path


def public_task_guard(task):
    if task.is_relative_to(ROOT):
        rel = task.relative_to(ROOT)
        if not rel.parts or rel.parts[0] not in ('.local', 'workspaces'):
            raise ValueError('Tasks inside this repository must use .local/ or workspaces/.')


def sections(path):
    lines = path.read_text(encoding='utf-8-sig').splitlines()
    title, start, body, fenced = path.stem, 1, [], False
    for number, line in enumerate(lines, 1):
        if line.startswith('```'):
            fenced = not fenced
        if not fenced and re.match(r'^#{1,6} ', line):
            if body:
                yield title, start, '\n'.join(body)
            title, start, body = line.lstrip('# '), number, [line]
        else:
            body.append(line)
    if body:
        yield title, start, '\n'.join(body)


def find_knowledge(query, module=None, limit=10):
    roots = [ROOT / 'modules' / module] if module else [ROOT / 'modules', ROOT / 'docs']
    terms = query.casefold().split()
    matches = []
    for root in roots:
        for path in sorted(root.rglob('*.md')):
            for title, line, body in sections(path):
                score = sum(5 * title.casefold().count(t) + body.casefold().count(t) for t in terms)
                if score and all(t in body.casefold() or t in title.casefold() for t in terms):
                    matches.append((score, path.relative_to(ROOT).as_posix(), line, title))
    return sorted(matches, key=lambda m: (-m[0], m[1], m[2]))[:limit]


def heading_anchor(title):
    return re.sub(r'\s+', '-', re.sub(r'[^\w\s-]', '', title.casefold()).strip())


def read_knowledge(reference):
    """Read one public Markdown section including its children, never a private path."""
    relative, _, anchor = reference.partition('#')
    path = inside(ROOT, relative)
    if path.suffix != '.md' or path.relative_to(ROOT).parts[0] not in ('docs', 'modules'):
        raise ValueError('Knowledge references must be public docs/ or modules/ Markdown.')
    lines = path.read_text(encoding='utf-8-sig').splitlines()
    headings, fence = [], None
    explicit, pending = {}, []
    counts = {}
    for i, line in enumerate(lines):
        fenced = re.match(r'^\s{0,3}(`{3,}|~{3,})', line)
        if fenced:
            token = fenced.group(1)
            if fence is None:
                fence = token
            elif token[0] == fence[0] and len(token) >= len(fence):
                fence = None
            continue
        if fence is None:
            html_anchor = re.fullmatch(r'\s*<a\s+(?:id|name)=[\"\x27]([^\"\x27]+)[\"\x27]\s*>\s*</a>\s*', line)
            if html_anchor:
                pending.append(html_anchor.group(1))
                continue
        match = re.match(r'^(#{1,6})\s+(.+?)\s*#*$', line)
        if match and fence is None:
            title = match.group(2)
            key = heading_anchor(title)
            suffix = counts.get(key, 0)
            counts[key] = suffix + 1
            headings.append((i, len(match.group(1)), title, key + (f'-{suffix}' if suffix else '')))
            for alias in pending:
                explicit[alias] = i
            pending.clear()
        elif line.strip() and fence is None:
            pending.clear()
    if not anchor:
        # No anchor means the introductory block, not an accidental full-book read.
        end = next((i for i, level, _, _ in headings if level > 1), len(lines))
        return {'path': relative, 'line': 1, 'text': '\n'.join(lines[:end]).rstrip()}
    for j, (start, level, title, key) in enumerate(headings):
        if anchor not in (key, title) and explicit.get(anchor) != start:
            continue
        end = next((i for i, depth, _, _ in headings[j + 1:] if depth <= level), len(lines))
        return {'path': relative, 'line': start + 1, 'title': title, 'text': '\n'.join(lines[start:end]).rstrip()}
    raise ValueError('Knowledge heading not found: ' + reference)


def route_knowledge(query=None, stage=None):
    """Choose a part/stage reading route; this never executes a modeling operation."""
    catalog = read_json(ROOT / 'docs/part_routes.json')
    if catalog.get('schema_version') != 1:
        raise ValueError('Unknown part route schema')
    if query is None:
        return [{'id': p['id'], 'name': p['name'], 'aliases': p['aliases']} for p in catalog['parts']]
    query = query.strip().casefold()
    if not query:
        raise ValueError('Part query must not be empty')
    exact, partial = [], []
    for part in catalog['parts']:
        names = [part['id'], part['name'], *part['aliases']]
        if any(query == n.casefold() for n in names):
            exact.append(part)
        elif any(query in n.casefold() for n in names):
            partial.append(part)
    result = []
    for part in exact or partial:
        stages = {k: {'workflow': catalog['stage_workflows'][k], **v}
                  for k, v in part['stages'].items() if stage is None or stage == k}
        if stages:
            result.append({'id': part['id'], 'name': part['name'], 'classify': part['classify'],
                           'stages': stages, 'stop_when': part['stop_when']})
    if not result:
        raise ValueError('No matching part/stage. Use route to inspect types or find for related rules; '
                         'add a new type when existing workflows do not fit (docs/documentation.md).')
    return result


def expand(value, task, config, module=None):
    if not isinstance(value, str):
        raise ValueError('Arguments must be strings')
    def replace(match):
        key = match.group(1)
        if key == 'task':
            return str(task)
        if key == 'repo':
            return str(ROOT)
        if key == 'work' and module in MODULES:
            return str(inside(task, '_' + module))
        if key.startswith('config:') and config.get(key[7:]):
            return str(config_path(config[key[7:]]))
        raise ValueError('Unknown or empty placeholder: ' + key)
    return re.sub(r'\$\{([^}]+)\}', replace, value)


def script_path(value, task):
    if value.startswith('repo:'):
        result = inside(ROOT, value[5:])
        if result.relative_to(ROOT).parts[0] not in ('scripts', 'modules'):
            raise ValueError('Repository scripts must come from scripts/ or modules/.')
        return result
    return inside(task, value)


def command(stage, task, config):
    engine = stage.get('engine')
    args = [expand(a, task, config, stage.get('module')) for a in stage.get('args', [])]
    if engine in ('blender', 'python'):
        script = script_path(stage['script'], task)
        if engine == 'python':
            return [sys.executable, str(script), *args]
        if not config.get('blender'):
            raise ValueError('Configure blender in the private config.')
        cmd = [str(config_path(config['blender'])), '--factory-startup', '--disable-autoexec', '--python-use-system-env', '--background']
        if stage.get('blend'):
            cmd.append(str(inside(task, stage['blend'])))
        return [*cmd, '--python-exit-code', '1', '--python', str(script), '--', *args]
    raise ValueError('Unsupported engine: ' + str(engine))


def task_location(path, data):
    source = data.get('source_blend')
    if source is None:
        return path.parent, None
    if not isinstance(source, str) or not source:
        raise ValueError('source_blend must name the original Blender project.')
    source = (path.parent / source).resolve(strict=True)
    if not source.is_file() or source.suffix.lower() != '.blend':
        raise ValueError('source_blend must be an existing .blend file.')
    if not path.is_relative_to(source.parent):
        raise ValueError('Keep task.json beside the original Blend or in its module subdirectory.')
    return source.parent, source


def load_task(path, selected=None):
    path = Path(path).resolve(strict=True)
    data = read_json(path)
    task, source = task_location(path, data)
    public_task_guard(task)
    if data.get('schema_version') != 1:
        raise ValueError('Expected schema_version: 1')
    stages = data.get('stages')
    if not isinstance(stages, list) or not stages:
        raise ValueError('Task requires nonempty stages.')
    seen, outputs = set(), set()
    for stage in stages:
        if not isinstance(stage, dict):
            raise ValueError('Each stage must be an object.')
        name = stage.get('id', '')
        if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]*', name) or name in seen:
            raise ValueError('Stage IDs must be unique identifiers.')
        if stage.get('module') not in MODULES:
            raise ValueError('Unknown module for ' + name)
        if stage.get('engine') not in ('blender', 'python'):
            raise ValueError('Unknown engine for ' + name)
        if stage['engine'] == 'blender' and source is None:
            raise ValueError('Blender tasks require source_blend to keep the original project root fixed.')
        for field in ('inputs', 'outputs', 'args', 'depends_on'):
            values = stage.get(field, [])
            if not isinstance(values, list) or not all(isinstance(v, str) and v for v in values):
                raise ValueError(field + ' must be an array of nonempty strings.')
        if not isinstance(stage.get('script'), str) or not stage['script']:
            raise ValueError('Python/Blender stages require a script.')
        inputs = [inside(task, v) for v in stage.get('inputs', [])]
        if stage.get('blend'):
            blend = inside(task, stage['blend'])
            if blend not in inputs:
                raise ValueError('blend must also be declared in inputs.')
        stage_outputs = [inside(task, v) for v in stage.get('outputs', [])]
        if not stage_outputs or len(set(stage_outputs)) != len(stage_outputs):
            raise ValueError('Each stage requires unique explicit output files.')
        for output in stage_outputs:
            if output in inputs or output in outputs or output in (path, source) or output.name == 'STATUS.md':
                raise ValueError('Conflicting/protected output: ' + str(output))
            outputs.add(output)
        if set(stage.get('depends_on', [])) - seen:
            raise ValueError('Dependencies must name preceding stages (no cycles).')
        if not isinstance(stage.get('timeout', 3600), (int, float)) or not math.isfinite(stage.get('timeout', 3600)) or stage.get('timeout', 3600) <= 0:
            raise ValueError('timeout must be positive')
        seen.add(name)
    if selected:
        stages = [s for s in stages if s['id'] == selected]
        if not stages:
            raise ValueError('Unknown stage ID: ' + selected)
    return task, stages


def execute_task(path, config, selected=None, dry_run=False):
    task, stages = load_task(path, selected)
    plans = [(s, command(s, task, config)) for s in stages]
    if dry_run:
        return {'task': str(task), 'stages': [{'id': s['id'], 'module': s['module'],
                'command': cmd, 'inputs': s.get('inputs', []), 'outputs': s['outputs']} for s, cmd in plans]}
    # Preflight the whole requested chain before starting any process.
    available = set()
    protected = {inside(task, v) for s in stages for v in s.get('inputs', [])}
    _, original = task_location(Path(path).resolve(), read_json(path))
    if original:
        protected.add(original)
    for s, cmd in plans:
        if not Path(cmd[0]).is_file():
            raise FileNotFoundError('Executable is missing: ' + cmd[0])
        if not script_path(s['script'], task).is_file():
            raise FileNotFoundError('Stage script is missing: ' + s['script'])
        for name in s.get('inputs', []):
            p = inside(task, name)
            if not p.is_file() and p not in available:
                raise FileNotFoundError('Stage input is missing: ' + str(p))
        for name in s['outputs']:
            p = inside(task, name)
            if p.exists():
                raise FileExistsError('Choose a new output; refusing existing artifact: ' + str(p))
            available.add(p)
    baseline = {str(p): digest(p) for p in protected if p.is_file()}
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '-' + uuid.uuid4().hex[:8]
    run_dir = inside(task, '_workflow/runs/' + run_id)
    run_dir.mkdir(parents=True)
    state = {'run_id': run_id, 'status': 'running', 'stages': [], 'input_hashes': baseline,
             'validation_scope': 'process exit, declared artifacts and declared input hashes; no game acceptance'}
    def save():
        (run_dir / 'run.json').write_text(json.dumps(state, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    save()
    env = dict(os.environ, HS2MOD_ROOT=str(ROOT), HS2MOD_TASK_ROOT=str(task),
               TEMP=str(run_dir), TMP=str(run_dir), TMPDIR=str(run_dir), PYTHONDONTWRITEBYTECODE='1',
               PYTHONUTF8='1', PYTHONIOENCODING='utf-8', PYTHONNOUSERSITE='1')
    env['PYTHONPATH'] = os.pathsep.join(str(ROOT / 'modules' / m / 'scripts') for m in ('fitting', 'rigging'))
    for key, var in [('id_registry','HS2MOD_ID_REGISTRY'), ('bone_list','HS2MOD_BONE_LIST'),
                     ('sb3_directory','HS2MOD_SB3_DIRECTORY'), ('game_zip_reader','HS2MOD_GAME_ZIP_READER')]:
        if config.get(key):
            env[var] = str(config_path(config[key]))
    try:
        for stage, cmd in plans:
            work = inside(task, '_' + stage['module'])
            stage_dir = inside(task, '_' + stage['module'] + '/runs/' + run_id + '/' + stage['id'])
            stage_dir.mkdir(parents=True)
            env.update(HS2MOD_MODULE=stage['module'], HS2MOD_WORK_ROOT=str(work),
                       HS2MOD_RUN_ROOT=str(stage_dir), TEMP=str(stage_dir), TMP=str(stage_dir), TMPDIR=str(stage_dir))
            # Factory workers must not initialize or clean up the interactive user's addons.
            blender_user = stage_dir / 'blender-user'
            env['BLENDER_USER_RESOURCES'] = str(blender_user)
            for key, folder in [('CONFIG', 'config'), ('SCRIPTS', 'scripts'), ('EXTENSIONS', 'extensions'), ('DATAFILES', 'datafiles')]:
                env['BLENDER_USER_' + key] = str(blender_user / folder)
            item = {'id': stage['id'], 'module': stage['module'], 'status': 'running',
                    'work_directory': str(work), 'run_directory': str(stage_dir)}
            state['stages'].append(item)
            save()
            log = stage_dir / 'process.log'
            with log.open('wb') as stream:
                flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
                result = subprocess.run(cmd, cwd=task, env=env, stdout=stream,
                                        stderr=subprocess.STDOUT, timeout=stage.get('timeout', 3600), creationflags=flags)
            item['exit_code'] = result.returncode
            if result.returncode:
                raise RuntimeError('Stage failed: ' + stage['id'] + '; inspect ' + str(log))
            marker = stage.get('success_marker')
            if marker and marker not in log.read_text(encoding='utf-8', errors='replace'):
                raise RuntimeError('Success marker not found: ' + stage['id'])
            artifacts = {}
            for name in stage['outputs']:
                p = inside(task, name)
                if not p.is_file() or not p.stat().st_size:
                    raise RuntimeError('Missing/empty output: ' + str(p))
                if stage['module'] == 'packaging' and p.suffix.lower() == '.zipmod':
                    archive = inspect_packaged_output(p, env)
                    if (stage.get('script') == 'repo:scripts/hs2tool.py'
                            and stage.get('args', [])[:1] == ['pack']):
                        verified = read_json(log)
                        if (verified.get('archive_sha256') != archive['archive_sha256']
                                or not isinstance(verified.get('bundle_readback'), dict)
                                or verified['bundle_readback'].get('reader') != 'SB3Utility'):
                            raise RuntimeError('SB3Utility report differs from the published archive.')
                        archive.update(maker=verified['maker'], bundle_readback=verified['bundle_readback'])
                    item.setdefault('archive_checks', {})[name] = archive
                    artifacts[name] = archive['archive_sha256']
                else:
                    artifacts[name] = digest(p)
            for p, before in baseline.items():
                if not Path(p).is_file() or digest(p) != before:
                    raise RuntimeError('Declared input was modified: ' + p)
            # Subsequent stages must preserve the preceding stage's artifacts too.
            baseline.update({str(inside(task, name)): hash_value for name, hash_value in artifacts.items()})
            item.update(status='complete', outputs=artifacts)
            save()
        state['status'] = 'complete'
    except BaseException as exc:
        state['status'] = 'failed'
        state['error'] = str(exc)
        if state['stages'] and state['stages'][-1]['status'] == 'running':
            state['stages'][-1]['status'] = 'failed'
        raise
    finally:
        save()
    return {'status': state['status'], 'report': str(run_dir / 'run.json')}


def local_path(config, key):
    # Forward explicit settings to the packaged CLI when run as a task stage.
    value = os.environ.get('HS2MOD_' + key.upper()) or config.get(key)
    return config_path(value) if value else None


def doctor(config, probe=False):
    result = {}
    for key in ('blender', 'sb3_directory', 'game_zip_reader', 'bone_list', 'id_registry', 'asset_catalog'):
        path = local_path(config, key)
        if not path:
            result[key] = 'not configured'
        elif key == 'sb3_directory':
            result[key] = 'present' if (path / 'SB3Utility.dll').is_file() else 'missing'
        else:
            result[key] = 'present' if path.is_file() else 'missing'
    if probe:
        import sb3u
        if result['blender'] != 'present':
            raise ValueError('Set blender in .local/config.json (see docs/install.md).')
        version = subprocess.check_output([str(local_path(config, 'blender')), '--version'],
                                          timeout=30, text=True, encoding='utf-8', errors='replace')
        if not version.startswith('Blender '):
            raise ValueError('Expected a Blender executable.')
        result['blender'] = version.splitlines()[0]
        result['sb3_probe'] = sb3u.read_bundle(local_path(config, 'sb3_directory'))
    return result


def initialize(blender=None, sb3=None):
    path = ROOT / '.local/config.json'
    config = read_json(ROOT / 'config/local.example.json')
    if blender:
        config['blender'] = str(Path(blender).resolve(strict=True))
    if sb3:
        config['sb3_directory'] = str(Path(sb3).resolve(strict=True))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as output:
        json.dump(config, output, ensure_ascii=False, indent=2)
        output.write('\n')
    return {'created': '.local/config.json'}


def find_assets(config, query='', module=None):
    catalogs = [('public', ROOT / 'resources/catalog.json')]
    value = config.get('asset_catalog')
    if value and config_path(value).is_file():
        catalogs.append(('private', config_path(value)))
    elif value and value != '.local/assets/catalog.json':
        raise FileNotFoundError('Private asset catalog is missing; see docs/assets.md')
    found = []
    for scope, catalog in catalogs:
        data = read_json(catalog)
        if data.get('schema_version') != 1:
            raise ValueError('Asset catalog requires schema_version: 1')
        for entry in data.get('assets', []):
            if module and module not in entry.get('modules', []):
                continue
            if query and query.casefold() not in json.dumps(entry, ensure_ascii=False).casefold():
                continue
            path = inside(catalog.parent, entry['path'])
            found.append(dict(entry, scope=scope, resolved_path=str(path), exists=path.exists()))
    return found


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', help='Private environment JSON')
    sub = parser.add_subparsers(dest='action', required=True)
    init = sub.add_parser('init', help='Create .local/config.json once, without overwriting it.')
    start = sub.add_parser('init-task', help='Start work next to a .blend without changing the original.')
    start.add_argument('--blend', type=Path, required=True)
    start.add_argument('--template', type=Path, help='Copy this trusted .unity3d into _packaging/input/.')
    reserve = sub.add_parser('reserve', help='Register an explicit ID range in your private registry.')
    reserve.add_argument('--mod-key', required=True)
    reserve.add_argument('--guid', required=True)
    reserve.add_argument('--start', required=True, type=int)
    reserve.add_argument('--end', type=int)
    init.add_argument('--blender')
    init.add_argument('--sb3-directory')
    sub.add_parser('doctor').add_argument('--probe', action='store_true',
                                         help='Start Blender --version and load SB3U libraries.')
    check = sub.add_parser('inspect', help='Read a trusted .fbx, .unity3d or .zipmod with SB3Utility.')
    check.add_argument('--input', required=True, type=Path)
    check.add_argument('--report', type=Path)
    for action, help_text in [('edit', 'Replace template assets in a new Bundle with SB3Utility.'),
                              ('pack', 'Check and assemble a Maker zipmod with SB3U readback.')]:
        sub.add_parser(action, help=help_text).add_argument('--job', required=True, type=Path)
    assets = sub.add_parser('assets', help='Search bundled references and optional private assets; results stay local.')
    assets.add_argument('query', nargs='?', default='')
    assets.add_argument('--module', choices=MODULES)
    search = sub.add_parser('find')
    search.add_argument('query')
    search.add_argument('--module', choices=MODULES)
    search.add_argument('--limit', type=int, default=10)
    route = sub.add_parser('route', help='Part-specific reading, tool and validation route; no edits.')
    route.add_argument('query', nargs='?')
    route.add_argument('--stage', choices=MODULES)
    section = sub.add_parser('read', help='Read a public file#heading and its child sections.')
    section.add_argument('reference')
    for action in ('plan', 'run'):
        p = sub.add_parser(action)
        p.add_argument('--task', required=True)
        p.add_argument('--stage', help='Run just this stage; its inputs must already exist.')
    args = parser.parse_args(argv)
    try:
        if args.action == 'route':
            print(json.dumps(route_knowledge(args.query, args.stage), ensure_ascii=False, indent=2))
            return 0
        if args.action == 'read':
            result = read_knowledge(args.reference)
            print(f"{result['path']}:{result['line']}\n{result['text']}")
            return 0
        if args.action == 'find':
            for _, path, line, title in find_knowledge(args.query, args.module, args.limit):
                print(f'{path}:{line}  {title}')
            return 0
        if args.action == 'init':
            if args.config:
                parser.error('init only creates the default .local/config.json')
            print(json.dumps(initialize(args.blender, args.sb3_directory)))
            return 0
        if args.config and not Path(args.config).is_file():
            parser.error('Explicit --config file does not exist.')
        config = load_config(args.config)
        if args.action == 'init-task':
            import task_setup
            public_task_guard(args.blend.resolve(strict=True).parent)
            result = task_setup.create(args.blend, args.template)
        elif args.action == 'reserve':
            from registry import reserve
            result = reserve(local_path(config, 'id_registry'), args.mod_key, args.guid, args.start, args.end)
        elif args.action == 'assets':
            result = find_assets(config, args.query, args.module)
        elif args.action == 'doctor':
            result = doctor(config, args.probe)
        elif args.action in ('inspect', 'edit', 'pack'):
            import sb3u
            directory = local_path(config, 'sb3_directory')
            reader = local_path(config, 'game_zip_reader')
            if args.action == 'inspect':
                result = sb3u.inspect(directory, args.input, reader)
                if args.report:
                    args.report.parent.mkdir(parents=True, exist_ok=True)
                    with args.report.open('x', encoding='utf-8') as stream:
                        json.dump(result, stream, ensure_ascii=False, indent=2)
                    result = {'report': str(args.report)}
            elif args.action == 'edit':
                result = sb3u.edit(directory, args.job)
            else:
                result = sb3u.pack(directory, args.job, local_path(config, 'id_registry'), reader)
        else:
            result = execute_task(args.task, config, args.stage, args.action == 'plan')
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (ValueError, KeyError, OSError, RuntimeError, TypeError, csv.Error, BadZipFile, ParseError, subprocess.SubprocessError) as exc:
        print('ERROR: ' + str(exc), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
