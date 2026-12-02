"""ADR-0109: reversible known-log wire transport, never project normalization."""
import json
import os


def transport_log_bytes(data, sandbox, *, source_separator=os.sep,
                        source_newline=os.linesep, target_separator='\\',
                        target_newline='\r\n'):
    if (source_separator not in ('/', '\\') or target_separator not in ('/', '\\')
            or source_newline not in ('\n', '\r\n') or target_newline not in ('\n', '\r\n')):
        raise ValueError('unsupported native log dialect')
    start = data.find(b'{')
    if start == -1:
        if data.strip(b'x'):
            raise ValueError('unexpected rotation bytes')
        return data
    prefix = data[:start]
    if prefix.strip(b'x'):
        raise ValueError('unexpected log prefix')
    ending = source_newline.encode('ascii')
    output = [prefix]
    for line in data[start:].splitlines(keepends=True):
        if not line.endswith(ending):
            raise ValueError('unexpected native log newline')
        body = line[:-len(ending)]
        if body.endswith(b'\r'):
            raise ValueError('unexpected native log newline')
        record = json.loads(body.decode('utf-8'))
        root = record.get('root') if isinstance(record, dict) else None
        relative = next((name for name in ('project', 'fallback-project')
                         if root == str(sandbox) + source_separator + name), None)
        if relative is None:
            raise ValueError('unexpected native log root')
        suffix = ('"root": ' + json.dumps(root, ensure_ascii=False) + '}').encode('utf-8')
        if not body.endswith(suffix):
            raise ValueError('unexpected native log field order')
        replacement = ('"root": ' + json.dumps(str(sandbox) + target_separator + relative,
                                                 ensure_ascii=False) + '}').encode('utf-8')
        output.append(body[:-len(suffix)] + replacement + target_newline.encode('ascii'))
    return b''.join(output)
