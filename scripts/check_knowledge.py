"""Check public Markdown links and part-route references without loading private data."""
import json
from pathlib import Path
import re
from urllib.parse import unquote

from hs2tool import ROOT, inside, read_knowledge


def inspect():
    issues, count = [], 0
    files = [ROOT / 'README.md', ROOT / 'AGENTS.md',
             *(ROOT / 'docs').rglob('*.md'), *(ROOT / 'modules').rglob('*.md')]
    for source in files:
        for match in re.finditer(r'(?<!!)\[[^\]\n]+\]\((<[^>]+>|[^\s)]+)(?:\s+"[^"]*")?\)',
                                 source.read_text(encoding='utf-8-sig')):
            target = unquote(match.group(1).strip('<>'))
            if re.match(r'[a-zA-Z]+:', target):
                continue
            relative, _, anchor = target.partition('#')
            path = (source.parent / relative).resolve() if relative else source
            error = None
            if not path.is_relative_to(ROOT):
                error = 'outside repository'
            elif not path.exists():
                error = 'missing target'
            elif anchor and path.suffix == '.md' and path.relative_to(ROOT).parts[0] in ('docs', 'modules'):
                try:
                    read_knowledge(path.relative_to(ROOT).as_posix() + '#' + anchor)
                except ValueError:
                    error = 'missing heading'
            if error:
                issues.append({'file': source.relative_to(ROOT).as_posix(), 'target': target, 'error': error})
            count += 1
    catalog = json.loads((ROOT / 'docs/part_routes.json').read_text(encoding='utf-8'))
    for stage, ref in catalog.get('stage_workflows', {}).items():
        try:
            read_knowledge(ref)
        except (OSError, ValueError) as exc:
            issues.append({'stage': stage, 'target': ref, 'error': str(exc)})
    routes = 0
    for part in catalog['parts']:
        for stage, route in part['stages'].items():
            routes += 1
            if stage not in catalog.get('stage_workflows', {}):
                issues.append({'part': part['id'], 'stage': stage, 'error': 'missing stage workflow'})
            branches = route.get('conditional', [])
            for branch in branches:
                if not branch.get('when') or not branch.get('read'):
                    issues.append({'part': part['id'], 'stage': stage, 'error': 'conditional needs when/read'})
            entries = [route, *branches]
            for ref in (ref for entry in entries for ref in entry.get('read', [])):
                try:
                    read_knowledge(ref)
                except (OSError, ValueError) as exc:
                    issues.append({'part': part['id'], 'stage': stage, 'target': ref, 'error': str(exc)})
            for ref in (ref for entry in entries for ref in entry.get('tools', [])):
                try:
                    path = inside(ROOT, ref)
                    if path.relative_to(ROOT).parts[0] not in ('scripts', 'modules') or not path.is_file():
                        raise ValueError('missing public tool')
                except ValueError as exc:
                    issues.append({'part': part['id'], 'stage': stage, 'target': ref, 'error': str(exc)})
    return {'links_checked': count, 'routes_checked': routes, 'issues': issues}


if __name__ == '__main__':
    report = inspect()
    print(json.dumps(report, ensure_ascii=True, indent=2))
    raise SystemExit(bool(report['issues']))
