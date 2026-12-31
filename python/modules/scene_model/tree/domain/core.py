"""describe_scene rendering ported verbatim, project_tools.py:1309-1367.

Frozen ba0535d4dec43c32750e601a6ca86e377abc6af3. Parsing only in formats;
original quirks/order retained. Data projection stays complete after text cut.
"""
from python.formats import tscn

DEFAULT_MAX_CHARS = 12000
TRUNCATION_SUFFIX = '\n… (сводка обрезана — сцена очень большая)'


def describe(raw, max_chars=DEFAULT_MAX_CHARS):
    text = raw.decode('utf-8-sig', errors='replace').replace('\r\n', '\n').replace('\r', '\n')
    parsed = tscn.rows(text)
    return _describe_rows(text, parsed, max_chars)


def _describe_rows(text, parsed, max_chars):
    nodes = []
    for n in parsed['nodes']:
        parent = n['parent']
        depth = 0 if parent is None else 1 if parent == '.' else parent.count('/') + 2
        path = '.' if parent is None else n['name'] if parent == '.' else parent + '/' + n['name']
        nodes.append(dict(n, depth=depth, path=path))
    if not nodes:
        raise ValueError('В файле не найдено ни одного узла [node].')
    out = []
    for n in nodes:
        extra = []
        if n['type']:
            extra.append(n['type'])
        if n['instance']:
            extra.append('инстанс: %s' % n['instance'])
        row = '  ' * n['depth'] + '- ' + n['name'] + ((' (' + ', '.join(extra) + ')') if extra else '')
        if n['script']:
            row += '  [скрипт: %s]' % n['script']
        out.append(row)
    connections = parsed['connections']
    if connections:
        out.append('')
        out.append('Сигналы ([connection]):')
        for c in connections:
            frm = c['from'] if c['from'] not in ('', '.') else '<root>'
            to = c['to'] if c['to'] not in ('', '.') else '<root>'
            out.append('- %s.%s -> %s.%s()' % (frm, c['signal'], to, c['method']))
    resources = parsed['resources']
    if resources['ext'] or resources['sub']:
        out.append('')
        out.append('Ресурсы (id/uid для точных ссылок в ExtResource/SubResource):')
        for r in resources['ext']:
            line = '- ext id=%s %s: %s' % (r['id'], r['type'], r['path'])
            if r['uid']:
                line += ' (uid=%s)' % r['uid']
            out.append(line)
        for r in resources['sub']:
            out.append('- sub id=%s %s' % (r['id'], r['type']))
    result = '\n'.join(out)
    truncated = len(result) > max_chars
    if truncated:
        result = result[:max_chars] + TRUNCATION_SUFFIX
    return {'text': result, 'truncated': truncated, 'nodes': nodes,
            'connections': connections, 'resources': resources}


def _source_status(path, source_texts, source_status):
    if not path:
        return 'ambiguous'
    if path in source_texts:
        return 'available'
    return source_status.get(path, 'missing')


def _source_record(path, status, seen, records):
    if not path or path in seen:
        return
    seen.add(path)
    records.append({'path': path, 'status': status})


def _node_record(row, path, parent, depth, source, origin, change='none',
                 source_status='available', overrides=None):
    node = dict(row, path=path, parent=parent, depth=depth,
                source=source, origin=origin, change=change,
                source_status=source_status)
    if overrides:
        node['overrides'] = [
            {'property': key, 'value': value} for key, value in overrides.items()
        ]
    return node


def _effective_path(root_name, raw_path):
    return root_name if raw_path == '.' else root_name + '/' + raw_path


def _effective_parent(root_name, raw_parent):
    if raw_parent is None:
        return None
    return root_name if raw_parent == '.' else root_name + '/' + raw_parent


def _render_provenance(nodes):
    out = []
    for node in nodes:
        extra = []
        if node['type']:
            extra.append(node['type'])
        if node['instance']:
            extra.append('инстанс: %s' % node['instance'])
        row = '  ' * node['depth'] + '- ' + node['name']
        if extra:
            row += ' (' + ', '.join(extra) + ')'
        if node['script']:
            row += '  [скрипт: %s]' % node['script']
        row += '  [источник: %s; происхождение: %s]' % (
            node['source'] or '<неизвестен>', node['origin'])
        if node['change'] != 'none':
            row += '; изменение: %s' % node['change']
        out.append(row)
    return '\n'.join(out)


def _provenance_view(text, parsed, max_chars, scene_path, source_texts,
                     source_status):
    details = tscn.provenance(text)
    if not details['nodes']:
        raise ValueError('В файле не найдено ни одного узла [node].')
    root_name = details['nodes'][0]['name']
    scene_source = scene_path or '<текущая сцена>'
    source_texts = dict(source_texts or {})
    source_status = dict(source_status or {})
    source_texts.setdefault(scene_source, text)
    sources = []
    seen_sources = set()
    _source_record(scene_source, 'current', seen_sources, sources)
    records = []
    consumed = set()

    def source_children(path, prefix, override_map, stack):
        status = _source_status(path, source_texts, source_status)
        _source_record(path, status, seen_sources, sources)
        if status != 'available':
            return
        if path in stack:
            source_status[path] = 'cycle'
            for item in sources:
                if item['path'] == path:
                    item['status'] = 'cycle'
            return
        source_text = source_texts[path]
        if isinstance(source_text, bytes):
            source_text = source_text.decode('utf-8-sig', errors='replace')
        source_rows = tscn.rows(source_text)
        source_details = tscn.provenance(source_text)
        if not source_details['nodes']:
            source_status[path] = 'invalid'
            for item in sources:
                if item['path'] == path:
                    item['status'] = 'invalid'
            return
        next_stack = set(stack)
        next_stack.add(path)
        for index, detail in enumerate(source_details['nodes'][1:], 1):
            row = source_rows['nodes'][index]
            relative = detail['path']
            effective = prefix + '/' + relative if prefix else relative
            parent = effective.rsplit('/', 1)[0] if '/' in effective else prefix
            overrides = override_map.get(relative)
            change = 'override' if overrides else 'none'
            records.append(_node_record(
                row, effective, parent, effective.count('/') + 0,
                path, 'inherited', change, 'available', overrides))
            child_path = detail['instance']
            if child_path:
                source_children(child_path, effective, {}, next_stack)

    current_rows = parsed['nodes']
    current_details = details['nodes']
    if len(current_rows) != len(current_details):
        raise ValueError('Структура сцены не согласована')

    root_detail = current_details[0]
    root_row = current_rows[0]
    root_instance = root_detail['instance']
    root_is_instance = bool(root_detail['instance_id'])
    root_status = _source_status(root_instance, source_texts, source_status) \
        if root_is_instance else 'current'
    records.append(_node_record(
        root_row, root_name, None, 0,
        root_instance if root_is_instance else scene_source,
        'instance' if root_is_instance else 'local', 'none', root_status))
    if root_instance:
        overrides = {}
        for index, detail in enumerate(current_details[1:], 1):
            if detail['path']:
                overrides[detail['path']] = detail['properties']
        source_children(root_instance, root_name, overrides, set())

    for index, detail in enumerate(current_details[1:], 1):
        if root_instance and detail['path'] in {
                child['path'].removeprefix(root_name + '/') for child in records
                if child['origin'] == 'inherited'
        }:
            consumed.add(index)
            continue
        row = current_rows[index]
        effective = _effective_path(root_name, detail['path'])
        parent = _effective_parent(root_name, detail['parent'])
        source = scene_source
        status = 'current'
        is_instance = bool(detail['instance_id'])
        records.append(_node_record(
            row, effective, parent, effective.count('/'),
            detail['instance'] if is_instance else source,
            'instance' if is_instance else 'local', 'none',
            _source_status(detail['instance'], source_texts, source_status)
            if is_instance else status, detail['properties']))
        if detail['instance']:
            source_children(detail['instance'], effective, {}, set())

    result = {
        'text': _render_provenance(records),
        'truncated': False,
        'nodes': records,
        'connections': parsed['connections'],
        'resources': parsed['resources'],
        'provenance': {
            'scene': scene_source,
            'sources': sources,
            'runtime': {
                'status': 'separate',
                'tool': 'inspect_runtime',
                'executed': False,
            },
        },
    }
    if len(result['text']) > max_chars:
        result['text'] = result['text'][:max_chars] + TRUNCATION_SUFFIX
        result['truncated'] = True
    return result


def describe_with_sources(raw, max_chars=DEFAULT_MAX_CHARS, scene_path=None,
                          source_texts=None, source_status=None):
    """Describe a saved scene with opt-in source facts; never executes Godot."""
    text = raw.decode('utf-8-sig', errors='replace').replace('\r\n', '\n').replace('\r', '\n')
    parsed = tscn.rows(text)
    return _provenance_view(text, parsed, max_chars, scene_path,
                            source_texts, source_status)
