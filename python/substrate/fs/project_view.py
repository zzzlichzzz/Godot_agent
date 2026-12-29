"""Short-lived Godot-read input for preparers which require a physical tree."""
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import RLock

from python.kernel.errors import AppError
from python.kernel.paths import PathPolicy, normalize_rel
from .godot_io import GodotFiles, MAX_BYTES

_index_base = None
_index_lock = RLock()


def view_addon(root, original, addon):
    """Preserve project-relative policy identity in a materialized view."""
    try: return str(Path(root) / Path(addon).resolve().relative_to(Path(original).resolve()))
    except ValueError: return str(addon)


def exact_inputs(action):
    """Inputs required by path-based native normalizers (engine dependencies are captured separately)."""
    if not isinstance(action,dict): return None
    kind = action.get('action')
    if kind in ('create_scene', 'edit_scene', 'edit_resource', 'edit_project_settings'):
        def paths(value):
            if isinstance(value, dict):
                for key, item in value.items():
                    if key != 'summary': yield from paths(item)
            elif isinstance(value, list):
                for item in value: yield from paths(item)
            elif isinstance(value, str) and value.startswith('res://'):
                yield value[6:]
        return {'project.godot', *paths(action)}
    if kind in ('transaction', 'plan'):
        ops=action.get('operations', action.get('steps', [])); checks=action.get('checks', [])
        if not isinstance(ops,list) or not isinstance(checks,list): return set()
        groups = [exact_inputs(op) for op in ops]
        checked={c['path'][6:] for c in checks if isinstance(c,dict) and isinstance(c.get('path'),str) and c['path'].startswith('res://')}
        return None if None in groups else checked.union(*groups)
    if kind not in ('create_file', 'patch_file', 'move_file', 'delete_file'): return None
    paths = {p[6:] for p in (action.get('path'), action.get('dest')) if isinstance(p,str) and p.startswith('res://')}
    if kind == 'move_file': paths |= {p+'.uid' for p in paths}
    return paths


@contextmanager
def project_view(root, addon, *, action=None, allow_addons=False, allow_self_edit=False, indexed=False,
                 suffixes=None, stable_index=False, supplement=None, pre_read=None, omitted=None,
                 snapshot_digests=None):
    if snapshot_digests is not None and (not stable_index or snapshot_digests):
        raise AppError('invalid_input', 'Для отпечатков нужен пустой словарь и полный снимок индекса')
    if supplement is not None and not stable_index:
        raise AppError('invalid_input', 'Дополнительные исходники допустимы только для чтения индекса')
    if stable_index and (not indexed or action is not None):
        raise AppError('invalid_input', 'Стабильная идентичность допустима только для полного read-снимка индекса')
    fs = GodotFiles(root, MAX_BYTES)
    extra = GodotFiles(root, supplement.max_bytes) if supplement is not None else None
    policy = PathPolicy(root, allow_addons, allow_self_edit, addon)
    inputs = exact_inputs(action)
    if action and action.get('action') == 'rename_symbol': suffixes={'.gd','.uid','.tscn','.tres','.godot'} if action.get('kind')!='class_name' else None
    with TemporaryDirectory(prefix='godot-agent-view-') as folder:
        base = Path(folder)
        if base.is_relative_to(Path(root).resolve()):
            raise AppError('denied', 'Снимок должен находиться вне рабочего проекта')
        if inputs is None:
            def accept(row):
                rel = row['path']
                if any(s.casefold() in {'.godot','.git','.agent_history','__pycache__','node_modules'} for s in rel.split('/')):
                    if omitted is not None: omitted.add(rel)
                    return False
                if not policy.can_read(rel):
                    if omitted is not None: omitted.add(rel)
                    return row['type']=='dir' and rel=='addons' and allow_self_edit
                if row['type']=='dir' or suffixes is None or Path(rel).suffix.lower() in suffixes:
                    return True
                # A supplemental source never enters the native tree or its persisted index.
                return supplement is not None and supplement.accept(rel)
            rows,cut=fs.list_entries_bounded('',accept,60000)
            if omitted is not None: omitted.update(fs.skipped_links)
            if cut: raise AppError('unavailable','Снимок проекта превышает лимит обхода')
        else:
            rows=[]
            for rel in sorted(inputs):
                if not rel or normalize_rel(rel)!=rel: raise AppError('invalid_input','Некорректный путь: res://'+rel)
                if not policy.can_read(rel):
                    if policy.is_addon(rel): raise AppError('invalid_input','Изменение res://addons требует явного запроса пользователя и разрешённой политики доступа: res://'+rel)
                    raise AppError('denied','Путь действия закрыт')
                if fs.is_file(rel): rows.append(dict(path=rel,type='file'))
                elif fs.is_dir(rel): rows.append(dict(path=rel,type='dir'))
                else:
                    for parent in Path(rel).parents:
                        if parent!=Path('.') and fs.is_dir(parent.as_posix()):
                            rows.append(dict(path=parent.as_posix(),type='dir')); break
        if pre_read is not None:
            pre_read(tuple(row['path'] for row in rows if row['type'] == 'file'))
        total=0; fingerprint=hashlib.sha256(str(Path(root).resolve()).encode()) if indexed else None
        if stable_index:
            scope = [allow_addons, allow_self_edit, str(Path(addon).resolve()),
                     sorted(suffixes) if suffixes is not None else None]
            fingerprint.update(b'\0stable-read-index-v1\0' + json.dumps(scope).encode())
        # The librarian indexes files only. Keep traversal and all policy checks, but
        # avoid creating empty branches and re-opening each file's parent. Sorted
        # directory rows precede their children; other consumers need the full tree.
        parents = None
        if snapshot_digests is not None:
            parents = set()
            for row in rows:
                if row['type'] != 'file':
                    continue
                path = Path(row['path'])
                if suffixes is None or path.suffix.lower() in suffixes:
                    parents.update(p.as_posix() for p in path.parents)
        for row in rows:
            rel=row['path']; dest=base/rel
            if indexed and not stable_index: fingerprint.update(rel.encode()+b'\0'+row['type'].encode()+b'\0')
            if row['type'] == 'dir':
                if parents is None:
                    dest.mkdir(parents=True, exist_ok=True)
                elif rel in parents:
                    dest.mkdir()
                continue
            if supplement is not None and suffixes is not None and dest.suffix.lower() not in suffixes:
                if supplement.full:
                    supplement.incomplete = True
                    continue
                try:
                    body = extra.read_raw(rel)
                except OSError:
                    body = None
                total += len(body) if body is not None else 0
                if total>256*1024*1024: raise AppError('unavailable','Снимок проекта превышает лимит байтов')
                supplement.add(rel, body)
                continue
            data=fs.read_raw(rel); total+=len(data)
            if indexed and not stable_index: fingerprint.update(hashlib.sha256(data).digest())
            if total>256*1024*1024: raise AppError('unavailable','Снимок проекта превышает лимит байтов')
            if parents is None:
                dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            if snapshot_digests is not None:
                # Record only materialized files, never excluded or supplemental sources.
                snapshot_digests[rel] = hashlib.sha256(data).digest()
        if not indexed:
            yield str(base); return
        # Ordinary indexed views remain content-addressed. A caller maintaining
        # byte-verified deltas may opt into a stable, policy-scoped read identity.
        # Neither mode retains project bytes between calls.
        global _index_base
        with _index_lock:
            if _index_base is None: _index_base=TemporaryDirectory(prefix='godot-agent-index-')
            fixed=Path(_index_base.name)/fingerprint.hexdigest()
            base.rename(fixed)
            try: yield str(fixed)
            finally: fixed.rename(base)
