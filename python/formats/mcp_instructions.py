"""Shared, project-independent discovery guidance for MCP and AGENTS.md."""
from python.kernel.errors import AppError


PRIORITY = """For Godot project source and scenes, use Godot Agent MCP first:

- `tree`: find files and directories.
- `search`: find literal text in GDScript, C# and other supported files.
- `functions`: inspect GDScript functions.
- `usages`: find symbol declarations and references.
- `scene`: inspect scene nodes, scripts, instances and resources.
- `read`: read a known `res://` source path.

Use the tool names exposed by the connected client. Use generic `grep`, `glob`
and file readers for documentation, unsupported formats, cross-checks or when
MCP is unavailable. Respect access restrictions and existing project rules."""

START = '<!-- godot-agent:mcp:start -->'
END = '<!-- godot-agent:mcp:end -->'
BLOCK = START + '\n## Godot Agent MCP\n\n' + PRIORITY + '\n' + END + '\n'


def proposal(raw):
    """Append only. Never regenerate an existing block, even after a manual edit."""
    try:
        text = (raw or b'').decode('utf-8-sig')
    except UnicodeDecodeError:
        raise AppError('invalid_input', 'AGENTS.md: нужен текст UTF-8.') from None
    if '\0' in text:
        raise AppError('invalid_input', 'AGENTS.md содержит двоичные данные.')
    lines = text.replace('\r\n', '\n').replace('\r', '\n').split('\n')
    markers = [i for i, line in enumerate(lines) if 'godot-agent:mcp' in line.casefold()]
    if markers:
        if len(markers) != 2 or [lines[i].strip() for i in markers] != [START, END]:
            raise AppError('conflict', 'Проверьте границы блока Godot Agent в AGENTS.md.')
        existing = '\n'.join(lines[markers[0]:markers[1] + 1]) + '\n'
        return ('INSTALLED' if existing == BLOCK else 'CUSTOM'), ''
    if PRIORITY in '\n'.join(lines):
        return 'CUSTOM', ''
    newline = '\r\n' if '\r\n' in text else ('\r' if '\r' in text and '\n' not in text else '\n')
    gap = 0 if not text or lines[-2:] == ['', ''] else (1 if lines[-1] == '' else 2)
    return 'PREPARED', newline * gap + BLOCK.replace('\n', newline)
