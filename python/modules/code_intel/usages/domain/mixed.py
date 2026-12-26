"""Match syntactic C# and cross-language references, never guessing compiler overload resolution."""
from collections import defaultdict

from python.formats import gdscript
from python.formats.csharp.references import references
from python.formats.csharp.symbols import TYPES, container, value
from python.modules.code_intel.shared import bound_names

from .evidence import owner_shadows_name


def place(path, ref, link, note=None, dynamic=False):
    return dict(path=path, line=ref['line'], column=ref['column'], link=link, note=note,
                confidence='dynamic' if dynamic else 'probable' if note else 'proven')


def same_type(left, right):
    return (left.get('partial') and right.get('partial') and left['kind'] == right['kind'] == 'class_name'
            and left['qualified'] == right['qualified'] and left['node'].type == right['node'].type)


def _arity_ok(target, count):
    span = target.get('arity')
    return not span or count is None or span[0] <= count <= span[1]


def _owner_paths(declarations, target):
    """Only a script's own top-level type can own a serialized scene connection."""
    owner = target['owner']
    return {d['path'] for d in declarations if d.get('qualified') == owner
            and d['name'] == d['path'].rsplit('/',1)[-1][:-3]
            and container(d['node'], TYPES) is None and (d['partial'] or d['path']==target['path'])}


def _bound_type(ref, types):
    # Only exclude an unrelated type if it has a competing declaration.
    # Unresolved types, aliases and inherited members stay uncertain.
    receiver = ref['typed'] if ref['typed'] is not None else ref['receiver']
    receiver = receiver.removeprefix('global::').rstrip('?')
    scope = ref['owner']
    while scope:
        if scope + '.' + receiver in types:
            return scope + '.' + receiver
        scope = scope.rpartition('.')[0]
    if receiver in types:
        return receiver
    choices = {item for item in types if item.endswith('.' + receiver)}
    return next(iter(choices)) if len(choices)==1 else None


def _match(ref, target, competitors, types, path):
    kind, owner = target['kind'], target['owner']
    role, receiver = ref['context'], ref['receiver']
    condition = 'Выбор ветви #if неизвестен.' if target['conditional'] or ref['conditional'] else None
    if target['node'].type == 'constructor_declaration':
        if ref['constructor'] and _arity_ok(target, ref['count']):
            resolved = _bound_type(dict(ref, typed=ref['type_position']), types)
            if resolved in (None, owner):
                return 'call', 'Вызов конструктора; тип и перегрузку нужно проверить.'
        return None
    if target.get('local'):
        if target['path'] == path and ref['local_fn'] == target['node'].start_byte and _arity_ok(target,ref['count']):
            return role, condition
        return None
    if ref['local']:
        return None
    if kind in ('class_name', 'enum'):
        if role == 'call' or (role != 'type' and receiver):
            return None
        scope_type = _bound_type(dict(ref, typed=ref['type_position'] or ref['name']), types)
        if scope_type and scope_type != target['qualified']:
            return None
        return role, 'Имя типа; ссылка не проверена компилятором.'
    if role == 'type' or (role == 'call' and kind not in ('function','signal')):
        return None
    if role == 'call' and not _arity_ok(target, ref['count']):
        return None
    if kind == 'enum_member' and receiver and not ('.'+owner).endswith('.'+receiver):
        return None
    if receiver in ('MethodName','SignalName','PropertyName'):
        if kind != {'MethodName':'function','SignalName':'signal','PropertyName':'variable'}[receiver]:
            return None
        return 'member', 'Имя Godot; требуется проверить сгенерированный член.'
    if receiver not in ('', 'this'):
        resolved = _bound_type(ref, types)
        if resolved and resolved != owner and resolved in competitors:
            return None
        return role, 'Получатель или перегрузка не подтверждены компилятором.'
    if ref['owner'] != owner:
        if ref['owner'] in competitors:
            return None
        return role, 'Возможна унаследованная или импортированная ссылка C#.'
    if len(competitors[owner]) != 1:
        return role, 'Есть одноимённые объявления; перегрузка не определена.'
    if kind == 'function' and role != 'call':
        return role, 'Имя метода вне прямого вызова.'
    return role, condition


API_KINDS = {
    'function': {'call', 'call_deferred', 'callv', 'has_method', 'callable', 'rpc', 'rpc_id'},
    'signal': {'connect', 'disconnect', 'is_connected', 'has_signal', 'emit_signal', 'signal', 'to_signal'},
    'variable': {'get', 'set', 'set_deferred'},
}


def _api_matches(kind, name):
    return any(name.lower() == api.replace('_', '') for api in API_KINDS.get(kind, ()))


def _arguments(tokens):
    """Map direct argument positions and call sizes in one pass, including nested expressions."""
    stack, counts, strings = [], {}, {}
    for i, token in enumerate(tokens):
        value = token['value']
        if value in ('(', '[', '{'):
            stack.append([i, 0])
        elif stack and value == ',':
            stack[-1][1] += 1
        elif stack and value in (')', ']', '}'):
            start, commas = stack.pop()
            if value == ')' and tokens[start]['value'] == '(':
                counts[start-1] = commas + int(i > start+1 and tokens[i-1]['value'] != ',')
        elif stack and token['kind']=='string':
            opening, number = stack[-1]
            pos = i-1 if tokens[i-1]['value']=='&' else i
            if (opening and tokens[opening]['value']=='(' and tokens[pos-1]['value'] in ('(', ',')
                    and i+1<len(tokens) and tokens[i+1]['value'] in (',', ')')):
                api = tokens[opening-1]['value']
                if number == int(api in ('Callable','Signal','rpc_id')):
                    strings[i] = api
    return counts, strings


def _from_gd(index, target, owners):
    name, kind = target['name'], target['kind']
    own = {entry['path'] for entry in index['files'] if any(
        d['name'] == name and d['kind'] == kind and d['owner'] == 'script' for d in entry['declarations'])}
    other = {d['name'] for e in index['files'] if e['path'] in own for d in e['declarations']
             if d['kind'] == 'class_name' and d['name'] != target['owner'].rsplit('.', 1)[-1]}
    for entry in index['files']:
        if name not in entry['text']:
            continue
        inherits = (entry['parent_path'] in owners or
                    entry['parent_class'] == target['owner'].rsplit('.', 1)[-1])
        tokens = [t for t in gdscript.tokenize(entry['text']) if t['kind'] != 'newline']
        positions = {t['start']:i for i,t in enumerate(tokens)}
        counts, strings = _arguments(tokens)
        annotations = {}
        for d in entry['declarations']:
            i = positions.get(d['start'])
            if i is not None and d['kind'] in ('variable', 'parameter'):
                typed = i + 2 < len(tokens) and tokens[i+1]['value'] == ':'
                annotations[d['owner'], d['name']] = tokens[i+2]['value'] if typed else ''
        for ref in entry['references']:
            if ref['name'] != name:
                continue
            i = positions.get(ref['start'])
            if i is None or (i in counts and (kind not in ('function','signal') or not _arity_ok(target, counts[i]))):
                continue
            is_class = kind in ('class_name', 'enum')
            if is_class:
                if ref['context']!='type' and not (i+1<len(tokens) and tokens[i+1]['value']=='.'):
                    continue
            elif ref['context'] == 'member' and i >= 2:
                receiver = tokens[i-2]['value']
                typed = annotations.get((ref['owner'], receiver), annotations.get(('script', receiver), receiver))
                if (receiver == 'self' and entry['path'] in own) or typed in other:
                    continue
            else:
                if (not inherits or entry['path'] in own or ref['context'] not in ('call', 'identifier')
                        or owner_shadows_name(ref['owner'], name, entry['declarations'])):
                    continue
            yield place(entry['path'], ref, ref['context'], 'Связь GDScript с C# требует проверки типа получателя.')
        for i, api in strings.items():
            t = tokens[i]
            if api.lower() in API_KINDS.get(kind, ()) and t['value'] in ('"'+name+'"', "'"+name+"'"):
                yield place(entry['path'], dict(t, column=t['column']+1), 'string', api+'() по имени', True)


def cross_references(index, target):
    """Additional links across the language boundary, or within the C# tree."""
    cs_target = 'node' in target
    if not cs_target and target['owner'] != 'script' and target['kind'] in ('variable', 'constant', 'parameter'):
        # Local bindings aren't members that a C# receiver can access.
        if any(d['id'] == target['owner'] and d['kind'] == 'function'
               for entry in index['files'] if entry['path'] == target['path'] for d in entry['declarations']):
            return
    name = target['name']
    sources = index.get('csharp', ())
    declarations = [d for entry in sources for d in entry['declarations']]
    competitors = defaultdict(list)
    members = defaultdict(set)
    types = {d['qualified'] for d in declarations if 'qualified' in d}
    for d in declarations:
        if d['kind'] == 'variable':
            members[d['owner'], d['name']].add(d['type'])
        if d['name'] == name and d['kind']==target['kind']:
            competitors[d['owner']].append(d)
            if cs_target and d is not target and same_type(d, target):
                yield place(d['path'], d, 'declaration')
    for entry in sources:
        if name.encode('utf8') not in entry['data']:
            continue
        for ref in references(entry, {name}):
            if ref['context']=='string':
                if not target.get('local') and _api_matches(target['kind'], ref['api']):
                    yield place(entry['path'], ref, 'string', ref['api']+'() по имени', True)
                continue
            if ref['typed'] is None:
                declared = members.get((ref['owner'], ref['receiver'].removeprefix('this.')))
                if declared and len(declared) == 1:
                    ref['typed'] = next(iter(declared))
            if cs_target:
                hit = _match(ref, target, competitors, types, entry['path'])
                if hit:
                    yield place(entry['path'], ref, *hit)
            elif ref['receiver'] and (ref['context'] in ('member','call')):
                if _bound_type(ref, types) not in competitors:
                    yield place(entry['path'], ref, ref['context'], 'Возможная связь C# с GDScript; тип не подтверждён.')
    if not cs_target or target.get('local'):
        return
    owners = _owner_paths(declarations, target)
    yield from _from_gd(index, target, owners)
    if target['kind'] in ('function','signal'):
        note = 'Перегрузка в подключении сцены не определена.' if len(competitors[target['owner']])>1 else None
        if target['conditional']:
            note = 'Выбор ветви #if неизвестен.'
        for path,text in index.get('scenes', {}).items():
            for line,col,link in bound_names.places(path,text,target['kind'],name,owners):
                yield place(path, dict(line=line,column=col), link, note)


def attach(result, entry, fn):
    """Keep the same bounded function card shape as GDScript; only same-file dependencies."""
    method = fn['method']
    members = defaultdict(list)
    for d in entry['declarations']:
        if d['owner'] == fn['owner'] and d is not fn:
            members[d['name']].append(d)
    rows = {}
    for ref in references(entry, members, method.node):
        if ref['context']=='string' or ref['local'] or ref['receiver'] not in ('','this'):
            continue
        matches = [d for d in members[ref['name']] if _arity_ok(d, ref['count'])]
        if len(matches)!=1:
            continue
        d = matches[0]
        node = d['node']
        if node.type=='variable_declarator':
            node = node.parent.parent
        rows[d['name']] = dict(name=d['name'],kind=d['kind'],line=d['line'],definition=value(node).split('\n',1)[0][:240])
    return dict(result, function_context=dict(start_line=method.start_line, end_line=method.end_line,
                body=method.excerpt(entry['data'])['snippet'], members=list(rows.values())))
