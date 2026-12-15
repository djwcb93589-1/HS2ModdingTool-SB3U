"""Inspect Git candidate/index bytes without staging or changing Git configuration."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import sys
import zipfile
from xml.etree.ElementTree import ParseError
from reference_assets import REFERENCE_PATHS, reference_text

ROOT = Path(__file__).resolve().parents[1]
TEXT_EXT = {'.md', '.py', '.ps1', '.json', '.toml', '.txt', '.yml', '.yaml', '.xml', '.tsv'}
PRIVATE_PARTS = {'.local', 'workspaces', '.runtime', '.git', '.env', 'library', 'temp', 'logs', 'usersettings', '_work', 'node_modules', '.venv'}
PRIVATE_PARTS.update({'_fitting', '_rigging', '_head', '_packaging', '_plugins', '_workflow', 'deliverables', 'stage', 'sb3-work'})
PATTERNS = {
    'absolute-drive-path': re.compile(r'(?<![A-Za-z])[A-Za-z]:[\\/][^\s\"\'<>]+'),
    'personal-unix-path': re.compile(r'/(?:Users|home)/[^/\s]+/'),
    'network-share': re.compile(r'\\\\[A-Za-z0-9_.-]+\\[^\s]+'),
    'email': re.compile(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b'),
    'private-key': re.compile(r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----'),
    'credential': re.compile(r'\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{20,})'),
    'embedded-auth': re.compile(r'https?://[^/\s:]+:[^/\s@]+@'),
}


def git(root, *args):
    # Per-invocation trust for an explicitly selected local checkout; no global mutation.
    return subprocess.check_output(['git', '-c', 'safe.directory=' + root.as_posix(), '-C', str(root), *args], stderr=subprocess.PIPE)


def candidates(root, scope):
    args = ['ls-files', '-z', '--cached']
    if scope == 'working':
        args += ['--others', '--exclude-standard']
    names = sorted(set(git(root, *args).decode('utf-8').strip('\0').split('\0')) - {''})
    for name in names:
        if scope == 'staged':
            data = git(root, 'show', ':' + name)
        else:
            path = root / name
            if not path.exists():
                continue
            if path.is_symlink() or (hasattr(path, 'is_junction') and path.is_junction()):
                yield name, None
                continue
            data = path.read_bytes()
        yield name, data


def scan_bytes(name, data, terms=(), reference_hashes=None):
    issues = []
    if name in REFERENCE_PATHS:
        if data is None:
            return [('link-outside-public-tree', 0)]
        expected = (reference_hashes or {}).get(name)
        if not expected or hashlib.sha256(data).hexdigest() != expected:
            issues.append(('unreviewed-reference-content', 0))
        try:
            extracted = reference_text(name, data).encode('utf-8')
            issues += scan_bytes(name + '.txt', extracted, terms)
        except (ValueError, OSError, UnicodeError, struct.error, zipfile.BadZipFile, ParseError, IndexError):
            issues.append(('invalid-reference-structure', 0))
        return sorted(set(issues))
    path = Path(name)
    if path.name.casefold() in ('privacy-terms.json', 'sb3.json', 'zipmod.json', 'status.md', 'task.json', 'mod-ids.jsonl'):
        issues.append(('private-task-file', 0))
    if any(p.casefold() in PRIVATE_PARTS or p.casefold().startswith('.env.') for p in path.parts):
        issues.append(('private-location', 0))
    if (path.suffix.lower() not in TEXT_EXT and path.name not in ('.gitignore', '.gitattributes', 'LICENSE')
            and name != 'templates/zipmod-stage/abdata/list/characustom/00/fo_top_00.csv'):
        issues.append(('unreviewed-file-type', 0))
    if data is None:
        return issues + [('link-outside-public-tree', 0)]
    try:
        text = data.decode('utf-8-sig')
    except UnicodeDecodeError:
        return issues + [('binary-content', 0)]
    if '\0' in text:
        issues.append(('binary-content', 0))
    for label, regex in PATTERNS.items():
        if regex.search(name):
            issues.append((label, 0))
        for match in regex.finditer(text):
            issues.append((label, text.count('\n', 0, match.start()) + 1))
    folded = (name + '\n' + text).casefold()
    for term in terms:
        if term and term.casefold() in folded:
            # Never echo sensitive matches in a report.
            issues.append(('local-deny-term', 0))
    return sorted(set(issues))


def check(root=ROOT, scope='working', terms_file=None):
    config_path = root / '.local/config.json'
    config = json.loads(config_path.read_text(encoding='utf-8-sig')) if not terms_file and config_path.is_file() else {}
    configured = config.get('privacy_terms')
    terms_path = Path(terms_file) if terms_file else root / (configured or '.local/privacy-terms.json')
    if (terms_file or configured) and not terms_path.is_file():
        raise FileNotFoundError(f'Configured privacy terms file is missing: {terms_path}')
    terms = json.loads(terms_path.read_text(encoding='utf-8-sig')).get('terms', []) if terms_path.is_file() else []
    findings, count = [], 0
    reference_hashes = {}
    manifest_name = 'resources/references/manifest.json'
    try:
        raw = git(root, 'show', ':' + manifest_name) if scope == 'staged' else (root / manifest_name).read_bytes()
        reference_hashes = json.loads(raw.decode('utf-8-sig'))['sha256']
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError):
        pass
    for name, data in candidates(root, scope):
        count += 1
        for label, line in scan_bytes(name, data, terms, reference_hashes):
            findings.append({'file': name, 'line': line, 'rule': label})
    return {'scope': scope, 'files_checked': count, 'local_terms_loaded': bool(terms), 'findings': findings}


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scope', choices=('working', 'staged', 'both'), default='both')
    parser.add_argument('--terms', help='Private JSON deny terms, never committed')
    args = parser.parse_args(argv)
    try:
        if Path(git(ROOT, 'rev-parse', '--show-toplevel').decode('utf-8').strip()).resolve() != ROOT:
            raise ValueError('Run the privacy check in the tool repository, not in a nested copy.')
        scopes = ('working', 'staged') if args.scope == 'both' else (args.scope,)
        results = [check(scope=s, terms_file=args.terms) for s in scopes]
    except subprocess.CalledProcessError:
        parser.error('Git could not read this checkout. Run in a Git repository with Git installed.')
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return int(any(r['findings'] for r in results))


if __name__ == '__main__':
    raise SystemExit(main())
