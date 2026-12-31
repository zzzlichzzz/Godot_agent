"""Direct Godot loader arguments in a C# snapshot. No evaluation or compiler IO."""
import posixpath
import re
from unicodedata import category

from . import IncompleteSource, parse, parse_bytes, spelling, walk
from .symbols import NAMED, TYPES, _identifier, field, value


_LOADERS = {
    'GD': {'Load'},
    'ResourceLoader': {
        'Load', 'LoadThreadedRequest', 'LoadThreadedGetStatus', 'LoadThreadedGet',
        'Exists', 'HasCached', 'GetCachedRef', 'GetDependencies', 'GetResourceUid',
        'GetResourceType', 'ListDirectory',
    },
}


class UncertainPath(ValueError):
    def __init__(self, node, reason):
        super().__init__('строка %d: %s' % (node.start_point.row + 1, reason))


def _name(node):
    if node.type == 'generic_name':
        node = next((c for c in node.named_children if c.type == 'identifier'), None)
    return value(node)


def _receiver(node):
    """Read identifiers from the tree, skipping trivia between member accesses."""
    if node.type == 'identifier':
        return value(node)
    if node.type == 'alias_qualified_name':
        return '::'.join(value(n) for n in node.named_children if n.type == 'identifier')
    if node.type in ('member_access_expression', 'qualified_name'):
        left = field(node, 'qualifier' if node.type == 'qualified_name' else 'expression')
        if left.type in ('identifier', 'alias_qualified_name'):
            return _receiver(left) + '.' + value(field(node))
    return ''


def _using(node, shadowed, aliases, static, imports):
    alias = value(field(node))
    target = next(n for n in reversed(node.named_children) if n.type != 'comment')
    target = _receiver(target).removeprefix('global::')
    if target in aliases:
        raise UncertainPath(node, 'импорт загрузчика через псевдоним')
    is_static = any(c.type == 'static' for c in node.children)
    loader = target.removeprefix('Godot.')
    # A global import can affect later calls in another source file.
    if any(c.type == 'global' for c in node.children) and (
            (alias and (target == 'Godot' or alias in ('Godot', *_LOADERS))) or
            (loader in _LOADERS and (alias or is_static))):
        raise UncertainPath(node, 'глобальный псевдоним или статический импорт загрузчика')
    if alias:
        shadowed.add(alias)
        if target == 'Godot':
            aliases.update(alias + sep + name for name in _LOADERS for sep in ('.', '::'))
        elif loader in _LOADERS:
            aliases.add(alias)
    elif is_static:
        static.update(_LOADERS.get(loader, ()))
    elif target == 'Godot':
        imports.append((node.end_byte, node.parent.end_byte))


def _argument(call):
    args = [n for n in field(call, 'arguments').named_children if n.type == 'argument']
    paths = [n for i, n in enumerate(args) if value(field(n)) == 'path' or (i == 0 and not field(n))]
    if len(paths) != 1:
        raise UncertainPath(call, 'не удалось определить аргумент пути')
    arg = paths[0]
    parts = [n for n in arg.named_children if n.type != 'comment' and n != field(arg)]
    if len(parts) != 1 or parts[0].type not in ('string_literal', 'verbatim_string_literal'):
        raise UncertainPath(arg, 'для загрузки ресурса нужен прямой строковый путь')
    return parts[0]


def _literal_path(literal):
    prefix = 2 if literal.type == 'verbatim_string_literal' else 1
    path = spelling(literal)[prefix:-1]
    if any(c in path for c in '\\"\r\n'):
        raise UncertainPath(literal, 'неподдерживаемое экранирование пути ресурса')
    return prefix, path


def _replacement(literal, moves, folded, directory):
    prefix, path = _literal_path(literal)
    if path.startswith('/') or re.match(r'^(?!res://)[a-zA-Z][\w+.-]*://', path):
        return None
    # Godot resolves relative loader arguments from res://, not the caller's folder.
    style = 'res://' if path.startswith('res://') else './' if path.startswith('./') else ''
    relative = path[len(style):]
    if relative.startswith('/'):
        raise UncertainPath(literal, 'лишний разделитель в начале пути ресурса')
    rel = posixpath.normpath(relative)
    if ':' in relative or rel == '..' or rel.startswith('../'):
        raise UncertainPath(literal, 'неподдерживаемый путь ресурса')
    old = 'res://' + rel
    new = moves.get(old)
    if directory and (old == directory[0] or old.startswith(directory[0] + '/')):
        new = directory[1] + old[len(directory[0]):]
    if new is None:
        if old.casefold() in folded or (directory and (old + '/').casefold().startswith((directory[0] + '/').casefold())):
            raise UncertainPath(literal, 'регистр пути отличается от переносимого ресурса')
        return None
    if any(c in new for c in '"\\\r\n\x85\u2028\u2029'):
        raise UncertainPath(literal, 'новый путь нельзя безопасно записать в строку C#')
    after = style + new[6:] + ('/' if path.endswith('/') else '')
    return literal.start_byte + prefix, literal.end_byte - 1, after.encode('utf-8')


def _visible_in_other_files(node):
    if node.type == 'variable_declarator':
        return node.parent.parent.type in ('field_declaration', 'event_field_declaration')
    return node.type in TYPES or node.type in ('property_declaration', 'enum_declaration', 'delegate_declaration')


class ResourcePathScan:
    """One rename only. Remember ambiguous names across files, never their syntax trees."""
    def __init__(self, moves, *, directory=None):
        self.moves = moves
        self.directory = directory
        self.folded = {key.casefold() for key in moves}
        self.declarations = set()
        self.used = set()

    def _calls(self, root):
        shadowed, aliases, static = set(), set(), set()
        members, imports = [], []
        for node in walk(root):
            if node.type in ('identifier', 'implicit_parameter'):
                name = value(node)
                if '\\' in name or (not name.isascii() and any(category(c) == 'Cf' for c in name)):
                    raise UncertainPath(node, 'неоднозначное написание идентификатора')
                if name in static:
                    ref = node.parent if node.parent.type == 'generic_name' else node
                    if ref.parent.type != 'member_access_expression' or field(ref.parent) != ref:
                        raise UncertainPath(node, 'неоднозначная загрузка через using static')
            if node.type in NAMED or node.type == 'recursive_pattern':
                name = value(_identifier(node))
                shadowed.add(name)
                if name in ('Godot', *_LOADERS) and _visible_in_other_files(node):
                    if name in self.used:
                        raise UncertainPath(node, 'объявление перекрывает имя загрузчика ' + name)
                    self.declarations.add(name)
            elif node.type in ('tuple_pattern', 'from_clause', 'let_clause', 'join_clause', 'join_into_clause',
                               'query_expression'):
                shadowed.update(value(c) for c in node.named_children if c.type == 'identifier')
            elif node.type == 'using_directive':
                _using(node, shadowed, aliases, static, imports)
            elif node.type == 'member_access_expression' and _name(field(node)) in _LOADERS['ResourceLoader']:
                members.append(node)

        for member in members:
            receiver = _receiver(field(member, 'expression'))
            if receiver in aliases:
                raise UncertainPath(member, 'загрузка через псевдоним типа')
            loader = receiver.removeprefix('global::Godot.').removeprefix('Godot.')
            if _name(field(member)) not in _LOADERS.get(loader, ()):
                continue
            call = member.parent
            if call.type != 'invocation_expression' or field(call, 'function') != member:
                raise UncertainPath(member, 'метод загрузки передан без прямого вызова')
            yield call, loader, receiver, shadowed, imports

    def _edit(self, call, loader, receiver, shadowed, imports, *, preview=False):
        literal = _argument(call)
        edit = _replacement(literal, self.moves, self.folded, self.directory)
        if edit or (preview and _literal_path(literal)[1].startswith('uid://')):
            # Even global::Godot.GD may resolve to a type in this project.
            names = (loader, 'Godot') if receiver.startswith('Godot.') else (loader,)
            for name in names:
                if name in shadowed or name in self.declarations:
                    raise UncertainPath(call, 'другое объявление перекрывает имя загрузчика ' + name)
            if receiver == loader and not any(a <= call.start_byte < b for a, b in imports):
                raise UncertainPath(call, 'для короткого имени загрузчика требуется using Godot')
            self.used.update(names)
        return literal, edit

    def preview(self, text):
        """Report individual uncertain arguments. Rewriting still rejects the first one."""
        _, root = self._source(text)
        for call, loader, receiver, shadowed, imports in self._calls(root):
            line = call.start_point.row + 1
            try:
                literal, edit = self._edit(call, loader, receiver, shadowed, imports, preview=True)
            except UncertainPath:
                yield line, None, False
            else:
                yield line, _literal_path(literal)[1], bool(edit)

    @staticmethod
    def _source(text):
        raw = text.encode('utf-8')
        if any(c in text for c in '\x00\x85\u2028\u2029'):
            raise IncompleteSource
        # A lone CR ends a C# line comment too. Keep every original byte offset.
        _, root = parse_bytes(re.sub(rb'\r(?!\n)', b'\n', raw))
        if root.has_error:
            raise IncompleteSource
        return raw, root

    def rewrite(self, text):
        """Return updated text and occurrence count, or refuse an incomplete scan."""
        raw, root = self._source(text)
        edits = sorted(edit for args in self._calls(root) if (edit := self._edit(*args)[1]))
        if not edits:
            return text, 0
        parts, offset = [], 0
        for start, end, replacement in edits:
            parts.extend((raw[offset:start], replacement))
            offset = end
        parts.append(raw[offset:])
        return b''.join(parts).decode('utf-8'), len(edits)


def resource_links(text):
    """Syntactic, file-local loader calls. Never infer a path from a computed argument."""
    _, root = parse(text)
    if root.has_error or any(c in text for c in '\x00\x85\u2028\u2029'):
        raise IncompleteSource
    for call, loader, receiver, shadowed, imports in ResourcePathScan({})._calls(root):
        name = _name(field(field(call, 'function')))
        if name not in ('Load', 'LoadThreadedRequest', 'LoadThreadedGet'):
            continue
        ambiguous = (loader in shadowed or (receiver.startswith('Godot.') and 'Godot' in shadowed)
                     or (receiver == loader and not any(a <= call.start_byte < b for a, b in imports)))
        try:
            path = None if ambiguous else _literal_path(_argument(call))[1]
        except UncertainPath:
            path = None
        yield call.start_point.row + 1, loader + '.' + name, path
