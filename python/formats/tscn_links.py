"""Direct resource references from text. No IO, UID resolution or code execution."""
import re

from .tscn import _parse_attrs


def _headers(text):
    # A string property can span several lines and contain apparent headers.
    quoted = False
    for number, line in enumerate(text.split('\n'), 1):
        top = not quoted
        for marker in re.finditer(r'\\.|[";]', line):
            if marker[0] == '"':
                quoted = not quoted
            elif marker[0] == ';' and not quoted:
                line = line[:marker.start()]
                break
        if not top:
            continue
        header = line.strip()
        if re.match(r'^\[(?:gd_scene|gd_resource|ext_resource|node)\b', header):
            if quoted or not header.endswith(']'):
                raise ValueError('incomplete header')
            yield number, header[1:-1].split(None, 1)[0], _parse_attrs(header)
    if quoted:
        raise ValueError('incomplete string')


def scene(text, resource):
    """Record declarations once, including unused resources, in source order."""
    headers = _headers(text)
    first = next(headers, None)
    if not first or first[1] != ('gd_resource' if resource else 'gd_scene'):
        raise ValueError('missing header')
    externals, instances = {}, set()
    for line, kind, attrs in headers:
        if kind == 'ext_resource':
            key = attrs.get('id')
            if not key or key in externals or not attrs.get('path'):
                raise ValueError('ambiguous external resource')
            externals[key] = line, attrs
        elif kind == 'node' and 'instance' in attrs:
            match = re.fullmatch(r'ExtResource\("?([^"()]+)"?\)', attrs['instance'])
            if not match:
                raise ValueError('unsupported instance')
            instances.add(match[1])
    if instances - externals.keys():
        raise ValueError('missing instance')
    for key, (line, attrs) in externals.items():
        kind = 'script' if attrs.get('type') == 'Script' else 'resource'
        yield line, 'instance' if key in instances else kind, attrs['path']
