"""The parser and its notices must ship in each native server."""
from importlib.metadata import distribution

import pytest
from PyInstaller.archive.readers import CArchiveReader


@pytest.mark.needs_live
@pytest.mark.parametrize('feedback_executable', [True], indirect=True, ids=['installed'])
def test_native_csharp_parser_and_licenses(feedback_executable):
    archive = CArchiveReader(str(feedback_executable))
    paths = {name.replace('\\', '/'): name for name in archive.toc}
    for package in ('tree-sitter', 'tree-sitter-c-sharp'):
        dist = distribution(package)
        module = package.replace('-', '_')
        assert any(path.startswith(module + '/_binding.') and path.endswith(('.so', '.pyd'))
                   for path in paths)
        key = f'{module}-{dist.version}.dist-info/licenses/LICENSE'
        assert key in paths
        notice = archive.extract(paths[key])
        assert notice == dist.locate_file(key).read_bytes()
        assert b'MIT License' in notice and b'Copyright' in notice
