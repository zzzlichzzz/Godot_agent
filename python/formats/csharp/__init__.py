"""C# syntax over a permitted in-memory source, without a project or a build."""
from dataclasses import dataclass

from python.kernel.text import normalize_newlines


class ParserUnavailable(Exception):
    """The source-mode environment lacks a compatible grammar or runtime."""


class IncompleteSource(Exception):
    """The grammar could not determine reliable declaration boundaries."""


def parse(text):
    return parse_bytes(normalize_newlines(text).encode('utf-8'))


def parse_bytes(data):
    """Use caller-provided UTF-8 offsets for byte-preserving edits."""
    # Keep discovery, GDScript and literal search independent of native bindings.
    try:
        from tree_sitter import Language, Parser
        import tree_sitter_c_sharp
        language = Language(tree_sitter_c_sharp.language())
        # The grammar shapes are part of this adapter: 0.25.x silently drops #else declarations.
        if language.semantic_version != (0, 23, 5):
            raise ParserUnavailable
        parser = Parser(language)
    except (ImportError, OSError, AttributeError, TypeError, ValueError) as exc:
        raise ParserUnavailable from exc
    try:
        root = parser.parse(data).root_node
    except ValueError as exc:
        raise IncompleteSource from exc
    return data, root


def walk(root):
    """Preorder; avoid Python recursion on deeply nested syntax."""
    stack = [root]
    while stack:
        node = stack.pop()
        yield node
        stack.extend(reversed(node.named_children))


def spelling(node):
    return node.text.decode('utf-8')


METHOD_KINDS = frozenset({
    'method_declaration', 'local_function_statement', 'constructor_declaration',
    'destructor_declaration', 'operator_declaration', 'conversion_operator_declaration',
})


def method_name(node):
    if node.type == 'operator_declaration':
        return 'operator ' + spelling(node.child_by_field_name('operator'))
    if node.type == 'conversion_operator_declaration':
        return 'operator ' + spelling(node.child_by_field_name('type'))
    return ('~' if node.type == 'destructor_declaration' else '') + spelling(node.child_by_field_name('name'))


@dataclass(frozen=True)
class Method:
    name: str
    start_line: int
    end_line: int
    start_byte: int
    end_byte: int
    node: object

    def excerpt(self, data):
        return dict(name=self.name, start_line=self.start_line, end_line=self.end_line,
                    snippet=data[self.start_byte:self.end_byte].decode('utf-8'))


def _span(data, node):
    # Include contiguous standalone comments, never another member's trailing comment.
    head = node
    while True:
        comment = head.prev_named_sibling
        if (comment is None or comment.type != 'comment'
                or comment.end_point.row + 1 != head.start_point.row
                or data[comment.start_byte-comment.start_point.column:comment.start_byte].strip()
                or data[comment.end_byte:head.start_byte].strip()):
            break
        head = comment
    start = head.start_byte - head.start_point.column
    if data[start:head.start_byte].strip():
        start = head.start_byte  # Members may share a line, including with their enclosing type.
    return Method(method_name(node), head.start_point.row + 1, node.end_point.row + 1,
                  start, node.end_byte, node)


def methods(text):
    data, root = parse(text)
    if root.has_error:
        raise IncompleteSource
    return data, [_span(data, node) for node in walk(root) if node.type in METHOD_KINDS]
