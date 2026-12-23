"""ADR-0149: isolated numeric exports must have the actual, inert default."""
import json
from pathlib import Path

import pytest

from python.formats.gdscript.overlay_interface import project_interface
from python.kernel.errors import AppError
from tests.py.security.test_scene_script_isolation import fixture, request


CASES = json.loads((Path(__file__).resolve().parents[3] /
                    'fixtures/corpus/assistant/write/cases/numeric_exports.json').read_bytes())


@pytest.mark.parametrize('case', CASES.values(), ids=CASES.keys())
def test_engine_receives_only_the_numeric_declaration(tmp_path, case):
    adapter, project, calls = fixture(tmp_path)
    source = ('extends Node2D\n' + case['source'] + ' # comment\n'
              'static var probe = FileAccess.open("res://PRIVATE_CANARY", FileAccess.WRITE)\n').encode()
    (project / 'game.gd').write_bytes(source)
    runner = adapter.runner

    def inspect(argv, **kwargs):
        scratch = Path(argv[argv.index('--path') + 1])
        assert (scratch / 'game.gd').read_bytes() == ('extends Node2D\n' + case['projected'] + '\n').encode()
        return runner(argv, **kwargs)

    adapter.runner = inspect
    with pytest.raises(AppError) as caught:
        adapter.prepare(request())
    assert caught.value.kind == 'unavailable' and len(calls) == 1
    assert (project / 'game.gd').read_bytes() == source


@pytest.mark.parametrize(('source', 'expected'), [
    ('@export_flags_2d_physics\nvar layers: int = 0x80000000', '@export_flags_2d_physics var layers: int = 2147483648'),
    ('@export_flags_3d_physics var value: int', '@export_flags_3d_physics var value: int = 0'),
    ('@export_flags_3d_physics var value = 7', '@export_flags_3d_physics var value: int = 7'),
    ('const BASE: int = 42\n@export var value := BASE-2', '@export var value: int = 40'),
    ('const BASE = -1.25\n@export var value: float = BASE + 2', '@export var value: float = 0.75'),
    ('const BASE: float = 2\n@export_range(0, 5)\nvar value := BASE', '@export var value: float = 2.0'),
    ('const BASE := 2\n@export var value := BASE + 0.5', '@export var value: float = 2.5'),
    ('const A := 1.4600\n@export var value := A-1', '@export var value: float = 1.46 - 1'),
    ('const A := 0.10\n@export var value := A+0.20', '@export var value: float = 0.1 + 0.2'),
    ('const A := 9007199254740993\n@export var value: float = A', '@export var value: float = 9007199254740993'),
])
def test_numeric_exports_preserve_type_and_default(source, expected):
    interface = project_interface(('extends Node\r\n' + source.replace('\n', '\r\n') + '\r\n').encode())
    assert interface.render({'Node': {}}, {}, {}) == ('extends Node\n' + expected + '\n').encode()


@pytest.mark.parametrize('source', [
    '@export_flags_3d_physics(PRIVATE_CANARY()) var mask := 1',
    '@export_flags_3d_physics var mask := 0x100000000',
    '@export_flags_3d_physics var mask := 0xFF FF',
    '@export_flags_3d_physics var mask: float = 1',
    '@export_flags_3d_physics var mask := 1.0',
    '@export_flags_3d_physics var mask := 0x20 | PRIVATE_CANARY()',
    '@export_flags_3d_physics var mask: int = 0x20:\n\tget: return 1',
    '@export_flags_3d_physics var mask: Node',
    '@export_flags_3d_physics\n@export var mask := 1',
    'class Inner:\n\t@export_flags_3d_physics var mask := 1',
    '@tool\n@export_flags_3d_physics var mask := 1',
    'const BASE := PRIVATE_CANARY()\n@export var value := BASE + 1',
    'const BASE := 2\nconst BASE := 3\n@export var value := BASE + 1',
    'const BASE := 2\n@export var value := BASE + 1\nvar BASE = 5',
    'func f():\n\tconst BASE := 2\n@export var value := BASE + 1',
    '@export var value := BASE + 1\nconst BASE := 1',
    'const BASE := 1\n@export var value := BASE + PRIVATE_CANARY()',
    'const BASE := 1\n@export var value := BASE + 1; PRIVATE_CANARY()',
    'const BASE := 1\n@export var value := BASE + 1:\n\tget: return 2',
    'const BASE := 1\n@export var value := BA SE + 1',
    'const BASE := 1 2\n@export var value := BASE + 1',
    'const BASE := 1\n@export var value := BASE + 0 .1',
    'const BASE := 1\n@export_range(PRIVATE_CANARY(), 2) var value := BASE + 1',
    'const BASE := 1\n@export var value: int = BASE + 0.25',
    'const BASE := 1\nconst COPY := BASE\n@export var value := COPY + 1',
    'const BASE := 9223372036854775807\n@export var value := BASE + 1',
    'const BASE := 0.45999999999999996\n@export var value := BASE - 1',
    'const BASE := 1\n@export var value := BASE + 0.00000000000000001',
    'const BASE := 1e308\n@export var value := BASE + 1e308',
    'const BASE := ' + '9' * 5000 + '\n@export var value := BASE + 1',
])
def test_unsafe_numeric_exports_refuse_before_godot(tmp_path, source):
    adapter, project, calls = fixture(tmp_path)
    (project / 'game.gd').write_bytes(('extends Node2D\n' + source + '\n').encode())
    with pytest.raises(AppError) as caught:
        adapter.prepare(request())
    assert caught.value.kind == 'denied' and not calls
    assert 'PRIVATE_CANARY' not in str(caught.value.payload())
