"""Split scans retain native files-before-subdirectories order for any fs adapter."""
from types import SimpleNamespace

import pytest

from python.modules.editing.split_gd.app import call as gd_call
from python.modules.editing.split_py.app import call as py_call


@pytest.mark.parametrize('call,extension,tool', [
    (gd_call, 'gd', 'split_gd_scan'), (py_call, 'py', 'split_scan'),
])
@pytest.mark.parametrize('prefix', ['', 'inner/'])
@pytest.mark.parametrize('listing', ['lexical', 'reverse', 'interleaved'])
def test_scan_order_is_native_and_does_not_read_denied_neighbors(call, extension, tool, prefix, listing):
    donor = 'donor.' + extension
    ordered = ['b.txt', 'z.txt', 'a/note.txt', 'a/deep/ref.txt', 'b/note.txt']
    files = {prefix + name: (donor + '\n').encode() for name in ordered}
    files.update({prefix + 'plugin.cfg': b'[plugin]\n',
                  prefix + donor: b'extends Node\n' if extension == 'gd' else b'# donor\n',
                  prefix + '.godot/ignored.txt': b'never read',
                  prefix + 'node_modules/ignored.txt': b'never read',
                  prefix + 'c/private.txt': b'never read'})
    if prefix:
        files['outside.txt'] = b'never read'
    paths = sorted(files)
    if listing == 'reverse':
        paths.reverse()
    elif listing == 'interleaved':
        paths = paths[::2] + paths[1::2]
    original = paths[:]
    reads = []

    def read_raw(path):
        assert path.startswith(prefix) and path in files
        assert '/ignored.txt' not in path and not path.endswith('private.txt')
        reads.append(path)
        return files[path]

    fs = SimpleNamespace(is_file=lambda path: path in files,
                         list_files=lambda: paths, read_raw=read_raw)
    policy = SimpleNamespace(deny_reason=lambda path: 'private' if path.endswith('private.txt') else '')
    context = SimpleNamespace(port=lambda name: fs, path_policy=policy)
    answer = call(tool, {'path': 'res://' + prefix + donor}, context)

    assert [row['file'] for row in answer['occurrences']] == ordered
    assert reads == [prefix + name for name in [donor, 'b.txt', 'plugin.cfg', 'z.txt',
                                               'a/note.txt', 'a/deep/ref.txt', 'b/note.txt']]
    assert paths == original
