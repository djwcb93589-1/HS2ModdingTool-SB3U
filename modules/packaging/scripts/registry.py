"""Check a private HS2 ID allocation file and append explicit reservations."""
from contextlib import contextmanager
import json
import os
from pathlib import Path


def _valid_range(start, end):
    return type(start) is int and type(end) is int and 0 < start <= end <= 0x7fffffff


def _name(value):
    return isinstance(value, str) and bool(value.strip()) and value.isprintable()


def _owners(item):
    return {name.strip().casefold() for name in [item.get('guid') or '', *(item.get('guidAliases') or [])]}


def _parse(raw):
    rows = []
    for number, line in enumerate(raw.decode('utf-8-sig').splitlines(), 1):
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except ValueError as exc:
            raise ValueError(f'Invalid JSON on ID registry line {number}.') from exc
        if (not isinstance(item, dict) or not _valid_range(item.get('start'), item.get('end'))
                or item.get('status') not in ('reserved', 'occupied') or not _name(item.get('modKey'))
                or not isinstance(item.get('guid') or '', str)
                or not isinstance(item.get('guidAliases') or [], list)
                or not all(_name(alias) for alias in item.get('guidAliases') or [])):
            raise ValueError(f'Invalid ID allocation on registry line {number}.')
        rows.append(item)
    rows.sort(key=lambda r: r['start'])
    if any(b['start'] <= a['end'] for a, b in zip(rows, rows[1:])):
        raise ValueError('Overlapping allocations in ID registry.')
    return rows


def allocations(path, guid):
    """Unassigned historical ranges still block reuse, but cannot authorize packing."""
    if not _name(guid):
        raise ValueError('Provide a manifest GUID.')
    return [(row['start'], row['end']) for row in _parse(Path(path).read_bytes())
            if guid.strip().casefold() in _owners(row)]


@contextmanager
def _exclusive(stream):
    """Fail fast on competing writers. The OS releases locks if the process exits."""
    stream.seek(0)
    if os.name == 'nt':
        import msvcrt
        try:
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise OSError('Cannot lock the ID registry. Close other writers and retry.') from exc
        try:
            yield
        finally:
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            yield
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)


def reserve(path: Path, mod_key: str, guid: str, start: int, end: int | None = None) -> dict:
    """Append one inclusive range. Repeating an existing reservation preserves its status."""
    if end is None:
        end = start
    if not _valid_range(start, end):
        raise ValueError('Supply integers with 1 <= start <= end <= 2147483647.')
    if not _name(mod_key) or not _name(guid):
        raise ValueError('Provide a nonempty mod key and GUID.')
    if not path:
        raise ValueError('Configure id_registry before reserving IDs.')
    path = Path(path)
    mod_key, guid = mod_key.strip(), guid.strip()
    item = {'modKey': mod_key, 'guid': guid, 'start': start, 'end': end, 'status': 'reserved'}
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a+b') as stream, _exclusive(stream):
        raw = stream.read()
        for row in _parse(raw):
            if all(row.get(key) == item[key] for key in ('modKey', 'guid', 'start', 'end')):
                return row
            if row['start'] <= end and start <= row['end']:
                raise ValueError('Requested IDs overlap an existing allocation.')
            if mod_key.casefold() == row['modKey'].strip().casefold() or guid.casefold() in _owners(row):
                raise ValueError('This mod key or GUID has an allocation. Review the existing range.')
        newline = b'\r\n' if b'\r\n' in raw else b'\n'
        separator = newline if raw and not raw.endswith((b'\n', b'\r')) else b''
        stream.write(separator + json.dumps(item, ensure_ascii=False).encode('utf-8') + newline)
        stream.flush()
        os.fsync(stream.fileno())
    return item
