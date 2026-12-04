"""Import the delivered scenes and compare real Godot visible pixels and all alpha values."""
import os
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.needs_live
def test_sonic_example_scenes_load_with_exact_nearest_textures(tmp_path):
    source = Path(os.environ.get('GODOT_AGENT_SONIC_EXAMPLE_DIR') or ROOT/'examples/graphics/sonic32')
    if not source.is_dir():
        pytest.fail('Local sprite assets are not distributed with source. Set '
            'GODOT_AGENT_SONIC_EXAMPLE_DIR to the sonic32 directory; missing assets '
            'are not acceptance.', pytrace=False)
    godot = os.environ.get('GODOT_AGENT_GODOT_BIN')
    if not godot:
        pytest.skip('Actual Godot required; not acceptance')
    project = tmp_path/'project'
    target = project/'addons/godot_agent/examples/graphics/sonic32'
    target.mkdir(parents=True)
    for name in ('reference', 'side'):
        for suffix in ('.png', '.tscn'):
            shutil.copyfile(source/(name+suffix), target/(name+suffix))
    (project/'project.godot').write_text(
        'config_version=5\n[application]\nconfig/name="32x32 game sprite import"\n', encoding='utf-8')
    (project/'verify.gd').write_text('''extends SceneTree
func _initialize():
    for name in ["reference", "side"]:
        var base = "res://addons/godot_agent/examples/graphics/sonic32/" + name
        var packed = load(base + ".tscn") as PackedScene
        assert(packed != null)
        var sprite = packed.instantiate() as Sprite2D
        assert(sprite != null and sprite.texture != null)
        assert(sprite.texture_filter == CanvasItem.TEXTURE_FILTER_NEAREST)
        assert(sprite.texture.get_size() == Vector2(32, 32))
        var imported = sprite.texture.get_image()
        var original = Image.new()
        assert(original.load_png_from_buffer(FileAccess.get_file_as_bytes(base + ".png")) == OK)
        assert(imported != null and original != null)
        imported.convert(Image.FORMAT_RGBA8)
        original.convert(Image.FORMAT_RGBA8)
        var actual = imported.get_data()
        var expected = original.get_data()
        assert(actual.size() == expected.size())
        var hidden_rgb_changes = 0
        for i in range(0, expected.size(), 4):
            assert(actual[i+3] == expected[i+3], "Imported texture changed alpha")
            if expected[i+3] != 0:
                assert(actual.slice(i, i+4) == expected.slice(i, i+4), "Imported texture changed a visible pixel")
            elif actual.slice(i, i+3) != expected.slice(i, i+3):
                hidden_rgb_changes += 1
        print(name, ": exact visible RGBA and alpha; invisible RGB fills = ", hidden_rgb_changes)
        sprite.free()
    print("SONIC32_EXAMPLES_OK")
    quit(0)
''', encoding='utf-8')
    env = dict(os.environ, APPDATA=str(tmp_path/'roaming'), LOCALAPPDATA=str(tmp_path/'local'))
    imported = subprocess.run([godot, '--headless', '--editor', '--path', str(project), '--import'],
        capture_output=True, text=True, encoding='utf-8', errors='replace', env=env, timeout=90)
    assert imported.returncode == 0, imported.stdout+imported.stderr
    result = subprocess.run([godot, '--rendering-method', 'gl_compatibility', '--resolution', '64x64',
        '--path', str(project), '--script', 'res://verify.gd', '--quit-after', '2'],
        capture_output=True, text=True, encoding='utf-8', errors='replace', env=env, timeout=40)
    output = imported.stdout+imported.stderr+result.stdout+result.stderr
    (tmp_path/'godot.log').write_text(output, encoding='utf-8')
    assert result.returncode == 0 and 'SONIC32_EXAMPLES_OK' in output, output
    assert 'SCRIPT ERROR' not in output and 'Parse Error' not in output, output
