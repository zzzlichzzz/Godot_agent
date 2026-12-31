"""Optional move evidence from the same read-only project snapshot."""
from python.formats import csharp, tscn_lint_syntax as tscn
from python.formats.csharp.resource_paths import ResourcePathScan, UncertainPath
from python.formats.gdscript.resource_links import resource_links


def _identity(path, text):
    if path.lower().endswith('.uid'):
        return text.strip()
    if path.lower().endswith(('.tscn', '.tres', '.import')):
        for line in text.splitlines():
            if line.startswith(('[gd_scene ', '[gd_resource ', 'uid=')):
                return tscn.attrs(line).get('uid')
    return None


def _owners(moves, documents, issues):
    owners = {}
    for path in moves:
        if path in issues:
            continue
        uid = _identity(path, documents[path]['text'])
        if uid is None:
            continue
        if not isinstance(uid, str) or not uid.startswith('uid://') or not tscn.valid_uid_match(uid[6:]):
            issues[path] = 'invalid_uid'
        else:
            owners.setdefault(uid, []).append(path)
    for paths in owners.values():
        if len(paths) > 1:
            for path in paths:
                issues[path] = 'ambiguous_uid'
    return {uid for uid, paths in owners.items() if len(paths) == 1}


def _calls(path, text, scan):
    if path.lower().endswith('.cs'):
        yield from scan.preview(text)
    elif path.lower().endswith('.gd'):
        for line, _, target in resource_links(text):
            yield line, target, False
    elif path.lower().endswith(('.tscn', '.tres')):
        for number, line in enumerate(text.splitlines(), 1):
            if line.lstrip().startswith('[ext_resource '):
                attrs = tscn.attrs(line)
                for uid in dict.fromkeys((attrs.get('uid'), attrs.get('path'))):
                    if isinstance(uid, str) and uid.startswith('uid://'):
                        yield number, uid, False


def _row(path, data, count):
    return dict(path=path, bom=data['bom'], occurrences=count, exact_matches=count, rel_matches=[])


def add_links(result, documents, issues):
    old, new = result['old_path'], result['new_path']
    directory = result['is_directory']
    moves = {p: new + p[len(old):] for p in documents
             if (p.startswith(old + '/') if directory else p in (old, old + '.uid', old + '.import'))}
    if directory:
        # The transaction carries .uid files only with their owning resource.
        moves = {p: dest for p, dest in moves.items() if not p.lower().endswith('.uid') or p[:-4] in moves}
    owners = _owners(moves, documents, issues)
    scan = ResourcePathScan(moves, directory=(old, new) if directory else None)
    rows = {r['path']: r for r in result['files']}
    dynamic, references = [], []
    for path, data in sorted(documents.items()):
        if path in moves and path != old and path not in rows:
            rows[path] = _row(path, data, 0)
        if path in issues:
            continue
        count = 0
        try:
            for line, target, changed in _calls(path, data['text'], scan):
                count += changed
                if target is None:
                    dynamic.append(dict(path=path, line=line))
                elif target in owners:
                    references.append(dict(path=path, line=line, uid=target))
        except csharp.ParserUnavailable:
            issues[path] = 'parser_unavailable'
        except (csharp.IncompleteSource, UncertainPath, ValueError):
            issues[path] = 'incomplete_source'
        if count:
            if path != old:
                rows[path] = _row(path, data, count)
            result['reference_count'] += count
    result['files'] = [rows[p] for p in sorted(rows)]
    result['file_count'] = len(rows) + int(not directory)
    result['links'] = dict(changed_paths=sorted(set(rows) | moves.keys() | set(moves.values())),
                           dynamic=dynamic, uid_references=references,
                           unavailable=[dict(path=p, reason=r) for p, r in sorted(issues.items())])
