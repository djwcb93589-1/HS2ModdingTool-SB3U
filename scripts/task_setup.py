"""Start a new Agent workspace next to the original file, keeping existing work intact."""
import json
import os
from pathlib import Path
import shutil

TEMPLATES = Path(__file__).resolve().parents[1] / 'templates'


def create(source, template=None):
    source = Path(source).resolve(strict=True)
    if not source.is_file() or source.suffix.casefold() != '.blend':
        raise ValueError('Expected a .blend project.')
    root = source.parent
    outputs = {
        '_rigging/export_groups.json': TEMPLATES / 'export_groups.example.json',
        '_packaging/sb3.json': TEMPLATES / 'sb3.example.json',
        '_packaging/zipmod.json': TEMPLATES / 'zipmod.example.json',
    }
    stage = TEMPLATES / 'zipmod-stage'
    for rel in ('manifest.xml', 'abdata/list/characustom/00/fo_top_00.csv'):
        outputs['_packaging/stage/' + rel] = stage / rel
    if template:
        template = Path(template).resolve(strict=True)
        if template.suffix.lower() != '.unity3d':
            raise ValueError('Expected a trusted template .unity3d file.')
        outputs['_packaging/input/template.unity3d'] = template
    for item in outputs.values():
        if not item.is_file():
            raise FileNotFoundError(str(item))
    task = json.loads((TEMPLATES / 'task.example.json').read_text(encoding='utf-8'))
    task['source_blend'] = source.name
    for entry in task['stages']:
        if entry.get('blend') == 'model.blend':
            entry['blend'] = source.name
            entry['inputs'][entry['inputs'].index('model.blend')] = source.name
    # Resolve all targets before writing anything, including pre-existing directory links.
    dirs = ('_fitting', '_rigging', '_packaging/input', '_workflow', 'deliverables')
    for rel in [*dirs, *outputs, 'task.json', 'STATUS.md']:
        path = root / rel
        if path.resolve() != path or (rel in dirs and path.exists() and not path.is_dir()):
            raise ValueError('Unexpected workspace link or file: ' + rel)
        if rel not in dirs and os.path.lexists(path):
            raise FileExistsError('Resume existing work instead of initializing over ' + rel)
    for rel in dirs:
        (root / rel).mkdir(parents=True, exist_ok=True)
    for rel, item in outputs.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        with item.open('rb') as src, target.open('xb') as dst:
            shutil.copyfileobj(src, dst)
    with (root / 'task.json').open('x', encoding='utf-8') as f:
        json.dump(task, f, indent=2, ensure_ascii=False)
        f.write('\n')
    with (root / 'STATUS.md').open('x', encoding='utf-8') as f:
        f.write(f"""# 制作记录

原始工程 `{source.name}`，保留原件。已初始化通用上装示例，分类、名称、模板映射、GUID 和 ID 待核实。

## 要求与保护范围

待记录部件、承载关系、驱动、半脱、授权素材和基线。

## 进度与验证

- 贴合和绑定待制作或核验。任务示例只分析场景并导出指定对象。
- SB3U 模板{'已复制，兼容性待查' if template else '待指定'}。导出、替换、归档、Bundle 回读、游戏实测均未执行。

## 反馈与处理

## 交付与下一步
""")
    return {'task': str(root / 'task.json'), 'status': str(root / 'STATUS.md'),
            'template_copied': bool(template), 'next': 'Review the scene, part type and template before editing.'}
