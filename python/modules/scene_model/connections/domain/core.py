"""Raw fields plus literal display rows; no handler validation or project IO."""
from python.formats import tscn
from python.formats import gdscript


def describe(raw):
    text=raw.decode('utf-8-sig',errors='replace').replace('\r\n','\n').replace('\r','\n')
    connections=tscn.fields(text)[2]
    rows=tscn.rows(text)
    if not rows['nodes']:
        raise ValueError('В файле не найдено ни одного узла [node].')
    display=rows['connections']
    lines=[]
    for link in display:
        frm=link['from'] if link['from'] not in ('','.') else '<root>'
        to=link['to'] if link['to'] not in ('','.') else '<root>'
        lines.append('- %s.%s -> %s.%s()'%(frm,link['signal'],to,link['method']))
    return {'connections':connections,'text':'\n'.join(lines)}


def _join(prefix, value):
    value = value or '.'
    if value == '.':
        return prefix
    return prefix + '/' + value


def _scripts_for_scene(text, prefix):
    ext, nodes, _ = tscn.fields(text)
    result = {}
    for node in nodes:
        resource = ext.get(node.get('script_id')) or {}
        path = resource.get('path')
        if path:
            result[_join(prefix, node['path'])] = path
    return result


def _handler(script_path, method, scripts, script_status):
    if not script_path:
        return 'unknown', None, 'uncertain'
    if script_path not in scripts:
        return 'unknown', script_path, 'uncertain'
    try:
        declarations = gdscript.parse(
            scripts[script_path].decode('utf-8-sig', errors='replace'), script_path)['declarations']
    except (ValueError, SyntaxError):
        return 'unknown', script_path, 'uncertain'
    found = any(item['kind'] == 'function' and item['name'] == method for item in declarations)
    return ('found' if found else 'missing'), script_path, ('proven' if found else 'missing')


def _code_sender(owner, sender):
    if sender.startswith(('$', '%')):
        return _join(owner, sender[1:])
    if sender.startswith('get_node('):
        quoted = sender.split('"', 2)
        if len(quoted) == 3:
            return _join(owner, quoted[1])
    return sender


def describe_with_analysis(raw, scene_path, scenes, scene_status, scripts,
                           script_status):
    """Add bounded saved/code connection facts while preserving ``describe``."""
    text = raw.decode('utf-8-sig', errors='replace').replace('\r\n', '\n').replace('\r', '\n')
    parsed = tscn.rows(text)
    if not parsed['nodes']:
        raise ValueError('В файле не найдено ни одного узла [node].')
    saved = []
    script_nodes = {}
    visited = set()

    def visit(path, scene_text, prefix, stack):
        key = (path, prefix)
        if key in visited or path in stack:
            return
        visited.add(key)
        if isinstance(scene_text, bytes):
            scene_text = scene_text.decode('utf-8-sig', errors='replace')
        ext, nodes, connections = tscn.fields(scene_text)
        script_nodes.update(_scripts_for_scene(scene_text, prefix))
        for link in connections:
            frm = _join(prefix, link['from'])
            to = _join(prefix, link['to'])
            handler_path = script_nodes.get(to)
            status, source, confidence = _handler(
                handler_path, link['method'], scripts, script_status)
            saved.append({
                'from': frm, 'to': to, 'signal': link['signal'],
                'method': link['method'], 'source_scene': path,
                'handler_status': status, 'handler_source': source,
                'confidence': confidence,
            })
        next_stack = set(stack)
        next_stack.add(path)
        for node in nodes:
            resource = ext.get(node.get('instance_id')) or {}
            child = resource.get('path')
            if child and child in scenes:
                visit(child, scenes[child], _join(prefix, node['path']), next_stack)

    ext, nodes, _ = tscn.fields(text)
    root = nodes[0]['name'] if nodes else '<?> '
    visit(scene_path, text, root, set())

    code = []
    for script_path, script_raw in scripts.items():
        script_text = script_raw.decode('utf-8-sig', errors='replace')
        owners = [node for node, path in script_nodes.items() if path == script_path]
        for link in gdscript.signal_links(script_text):
            for owner in owners or ['.']:
                code.append({
                    'source': script_path, 'line': link['line'],
                    'from': _code_sender(owner, link['sender']),
                    'to': owner, 'signal': link['signal'],
                    'method': link['method'], 'kind': link['kind'],
                    'confidence': link['confidence'],
                })
    return {
        'connections': parsed['connections'],
        'text': '\n'.join('- %s.%s -> %s.%s()' % (
            link['from'] if link['from'] not in ('', '.') else '<root>',
            link['signal'], link['to'] if link['to'] not in ('', '.') else '<root>',
            link['method']) for link in parsed['connections']),
        'analysis': {
            'saved': saved,
            'code': code,
            'sources': [{'path': path, 'status': status}
                        for path, status in sorted({**scene_status, **script_status}.items())],
        },
    }
