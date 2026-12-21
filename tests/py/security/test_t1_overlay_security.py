"""SEC-T1-OVERLAY: all refused before process invocation or project effects."""
import json
import os
from pathlib import Path
import subprocess
import pytest
from python.kernel.errors import AppError

ROOT = Path(__file__).resolve().parents[3]

def fixture(tmp_path, state=None):
    from python.substrate.engine.structural_overlay import EngineOverlay
    project = tmp_path / 'project'; project.mkdir(exist_ok=True)
    (project / 'project.godot').write_bytes(b'config_version=5\n')
    (project / 'level.tscn').write_bytes(b'[gd_scene format=3]\n\n[node name="Root" type="Node"]\n')
    calls = []
    def runner(argv, **options):
        calls.append(argv)
        return type('Result', (), dict(returncode=7, stdout=b'D:/private/secret traceback'))()
    return EngineOverlay(project, state or tmp_path / 'state', ROOT, godot_bin=tmp_path / 'godot.exe', runner=runner), project, calls

def action():
    return dict(action='edit_scene', scene='res://level.tscn', operations=[])

@pytest.mark.parametrize('relative', ['../outside.tscn', 'res://addons/secret.tscn', 'res://.agent_history/secret.tscn'])
def test_forbidden_target_never_launches_engine(tmp_path, relative):
    adapter, project, calls = fixture(tmp_path)
    request = action(); request['scene'] = relative
    with pytest.raises(AppError) as caught: adapter.prepare(request)
    assert caught.value.kind == 'denied' and not calls


@pytest.mark.parametrize('line', [
    'tracks/0/path = NodePath("D:/asset.tres")', 'tracks/0/path = NodePath("user://asset.tres")',
    'tracks/0/path = NodePath("../Mesh:visible")', 'tracks/0/path = "A:visible"',
    'tracks/0/path = NodePath("A:visible") ; "D:/asset.tres"', 'other = NodePath("A:visible")',
    '[ext_resource type="Material" path="A:visible" id="1"]',
])
def test_animation_path_exception_does_not_exempt_other_references(tmp_path, line):
    adapter, project, calls = fixture(tmp_path)
    raw = ('[gd_resource type="Animation" format=3]\n\n[resource]\n' + line + '\n').encode()
    (project / 'anim.tres').write_bytes(raw)
    with pytest.raises(AppError) as caught:
        adapter.prepare(dict(action='edit_resource', resource='res://anim.tres', operations=[]))
    assert caught.value.kind == 'denied' and not calls
    assert (project / 'anim.tres').read_bytes() == raw

@pytest.mark.parametrize('reference', ['D:/private/include.gdshaderinc', 'user://include.gdshaderinc',
                                      'res://../outside/include.gdshaderinc', 'res://addons/include.gdshaderinc',
                                      '../outside/include.gdshaderinc', '..\\outside\\include.gdshaderinc'])
def test_shader_include_is_policy_checked_before_engine_io(tmp_path, reference):
    adapter, project, calls = fixture(tmp_path)
    with (project/'level.tscn').open('ab') as scene:
        scene.write(b'[ext_resource type="Shader" path="res://shader.gdshader" id="1"]\n')
    (project/'shader.gdshader').write_text('shader_type spatial;\n#include "'+reference+'"\n', encoding='utf-8')
    with pytest.raises(AppError) as caught: adapter.prepare(action())
    assert caught.value.kind == 'denied' and not calls

def test_project_owned_state_is_refused_before_creation(tmp_path):
    adapter, project, calls = fixture(tmp_path, tmp_path / 'project' / 'scratch')
    with pytest.raises(AppError) as caught: adapter.prepare(action())
    assert caught.value.kind == 'denied' and not calls and not (project / 'scratch').exists()

@pytest.mark.parametrize('payload', [b'[ext_resource type="Script" path="res://evil.gd" id="1"]\n', b'script = ExtResource("1")\n'])
def test_script_bearing_asset_refused_before_import(tmp_path, payload):
    adapter, project, calls = fixture(tmp_path)
    (project / 'level.tscn').write_bytes(payload)
    with pytest.raises(AppError) as caught: adapter.prepare(action())
    assert caught.value.kind == 'denied' and not calls

def test_script_autoload_refused_before_import(tmp_path):
    adapter, project, calls = fixture(tmp_path)
    (project / 'project.godot').write_bytes(b'config_version=5\n[autoload]\nDanger="*res://evil.gd"\n')
    with pytest.raises(AppError) as caught: adapter.prepare(action())
    assert caught.value.kind == 'denied' and not calls

def test_engine_diagnostics_are_not_a_client_message(tmp_path):
    adapter, project, calls = fixture(tmp_path)
    with pytest.raises(AppError) as caught: adapter.prepare(action())
    assert caught.value.kind == 'unavailable'
    assert 'private' not in str(caught.value) and 'traceback' not in str(caught.value)
    assert len(calls) == 1

def test_relative_executable_is_not_a_shell_command(tmp_path):
    adapter, project, calls = fixture(tmp_path)
    adapter.godot_bin = 'godot --execute injected'
    with pytest.raises(AppError) as caught: adapter.prepare(action())
    assert caught.value.kind == 'unavailable' and not calls

def test_absent_executable_has_no_implicit_discovery(tmp_path, monkeypatch):
    monkeypatch.delenv('GODOT_AGENT_GODOT_BIN', raising=False)
    adapter, project, calls = fixture(tmp_path)
    adapter.godot_bin = ''
    with pytest.raises(AppError) as caught: adapter.prepare(action())
    assert caught.value.kind == 'unavailable' and not calls


@pytest.mark.parametrize('marker', ['._sc_', '_sc_'])
def test_self_contained_editor_cannot_write_its_installation(tmp_path, marker):
    adapter, _, calls = fixture(tmp_path)
    flag = tmp_path / marker
    flag.touch()
    with pytest.raises(AppError) as caught:
        adapter.prepare(action())
    assert not calls and caught.value.kind == 'unavailable'
    assert caught.value.details == {'reason': 'self_contained_editor'}
    assert 'GODOT_AGENT_GODOT_BIN' in caught.value.hint and str(tmp_path) not in str(caught.value.payload())
    assert flag.is_file() and not (tmp_path / 'editor_data').exists()


def test_each_editor_launch_uses_a_clean_private_profile(tmp_path, monkeypatch):
    adapter, project, calls = fixture(tmp_path)
    parent = tmp_path / 'shared'
    parent.mkdir()
    cache = parent / 'editor_doc_cache-4.8.res'
    cache.write_bytes(b'OTHER_BUILD')
    keys = ('HOME', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'TMP', 'TEMP', 'TMPDIR',
            'XDG_CONFIG_HOME', 'XDG_CACHE_HOME', 'XDG_DATA_HOME', 'XDG_STATE_HOME', 'DOTNET_CLI_HOME')
    for key in keys:
        monkeypatch.setenv(key, str(parent))
    monkeypatch.setenv('GODOT_AGENT_MCP_EDITOR_STATE', 'PARENT_MAILBOX')
    monkeypatch.setenv('GODOT_AGENT_MCP_DIAGNOSTICS', '1')
    monkeypatch.setenv('UNRELATED_SETTING', 'PARENT_ONLY')
    monkeypatch.setenv('DOTNET_ROOT', str(tmp_path / 'sdk'))
    profiles = []

    def inspect(argv, **options):
        calls.append(argv)
        scratch = Path(argv[argv.index('--path') + 1])
        env = options['env']
        profile = Path(env['HOME'])
        assert profile.is_relative_to(adapter.state) and not profile.is_relative_to(scratch)
        assert profile not in profiles and profile.is_dir() and not list(profile.iterdir())
        assert all(Path(env[key]).is_relative_to(profile) for key in keys)
        assert env['GODOT_AGENT_OVERLAY_ROOT'] == str(scratch)
        assert not {'GODOT_AGENT_MCP_EDITOR_STATE', 'GODOT_AGENT_MCP_DIAGNOSTICS', 'UNRELATED_SETTING'} & env.keys()
        assert env.get('PATH') == os.environ.get('PATH') and env['DOTNET_ROOT'] == os.environ['DOTNET_ROOT']
        assert env['DOTNET_CLI_TELEMETRY_OPTOUT'] == '1'
        assert options['stdin'] == subprocess.DEVNULL and Path(options['cwd']) == scratch
        profiles.append(profile)
        (profile / cache.name).write_bytes(b'PREVIEW')
        return subprocess.CompletedProcess(argv, 0 if '--import' in argv else 7)

    adapter.runner = inspect
    with pytest.raises(AppError) as caught:
        adapter.prepare(action())
    assert caught.value.details == dict(phase='prepare', reason='nonzero_exit', exit_code=7)
    assert len(calls) == len(profiles) == 2 and not list(adapter.state.iterdir())
    assert cache.read_bytes() == b'OTHER_BUILD' and os.environ['HOME'] == str(parent)
    assert not (project / cache.name).exists()

@pytest.mark.parametrize('payload', [
    b'[ext_resource type="Resource" path="res://../outside/secret.tres" id="1"]\n',
    b'[ext_resource type="Resource" path="D:/private/secret.tres" id="1"]\n',
    b'[ext_resource type="Resource" path="user://secret.tres" id="1"]\n',
    b'[ext_resource type="Resource" path="res://addons/secret.tres" id="1"]\n',
    b'[ext_resource type="Scrip\\u0074" path="res://evil.\\u0067d" id="1"]\n',
    b'"script" = ExtResource("1")\n',
])
def test_external_or_encoded_engine_reference_never_imported(tmp_path, payload):
    adapter, project, calls = fixture(tmp_path)
    (project / 'level.tscn').write_bytes(payload)
    with pytest.raises(AppError) as caught: adapter.prepare(action())
    assert caught.value.kind == 'denied' and not calls


@pytest.mark.parametrize(('field', 'body', 'kind'), [
    (b'status', b'status = NodePath("../Notice")\n', 'unavailable'),
    (b'status', b'status = NodePath("..")\n', 'unavailable'),
    (b'status', b'status = NodePath("../../Notice")\n', 'denied'),
    (b'status', b'status = NodePath("../Notice/..")\n', 'denied'),
    (b'status', b'status = NodePath("/root/Notice")\n', 'denied'),
    (b'status', b'status = "../Notice"\n', 'denied'),
    (b'other', b'status = NodePath("../Notice")\n', 'denied'),
    (b'status', b'text = "first\nstatus = NodePath("../Notice")\nlast"\n', 'denied'),
])
def test_parent_steps_only_in_marked_in_scene_node_ports(tmp_path, field, body, kind):
    adapter, project, calls = fixture(tmp_path)
    scene = project/'level.tscn'
    with scene.open('ab') as stream:
        stream.write(b'[node name="Notice" type="Label" parent="."]\n'
                     b'[node name="Coordinator" type="Node" parent="." node_paths=PackedStringArray("'
                     + field + b'")]\n' + body)
    original = scene.read_bytes()
    with pytest.raises(AppError) as caught:
        adapter.prepare(action())
    assert caught.value.kind == kind and len(calls) == (1 if kind == 'unavailable' else 0)
    assert scene.read_bytes() == original


@pytest.mark.parametrize('reference', [
    '../owned-plugin/plugin.cfg', '..\\owned-plugin\\plugin.cfg', './../owned-plugin/plugin.cfg', '..',
    'res://editor/../owned-plugin/plugin.cfg', 'res://editor/./owned-plugin/plugin.cfg',
    'res://editor//owned-plugin/plugin.cfg', 'res:///owned-plugin/plugin.cfg',
    'res://editor\\owned-plugin/plugin.cfg', 'res://editor/owned:plugin/plugin.cfg',
    'user://editor/owned-plugin/plugin.cfg', 'D:/editor/owned-plugin/plugin.cfg',
    'res://editor/owned-plugin/other.cfg',
])
def test_relative_editor_plugin_reference_is_checked_before_engine(tmp_path,reference):
    adapter,project,calls=fixture(tmp_path)
    (project/'project.godot').write_text('config_version=5\n[editor_plugins]\nenabled=PackedStringArray("'+reference+'")\n',encoding='utf-8')
    with pytest.raises(AppError) as caught: adapter.prepare(action())
    assert caught.value.kind=='denied' and not calls


@pytest.mark.parametrize('relative', ['addons/example', 'editor/voxel_atlas_refresh', '.'])
def test_enabled_editor_plugin_is_not_copied_or_enabled_in_scratch(tmp_path, relative):
    adapter,project,_=fixture(tmp_path)
    plugin=project/relative; plugin.mkdir(parents=True, exist_ok=True)
    cfg=plugin/'plugin.cfg'; cfg.write_bytes(b'[plugin]\nscript="editor.gd"\n')
    script=plugin/'editor.gd'; script.write_bytes(b'@tool\nextends EditorPlugin\n')
    settings=project/'project.godot'
    reference = 'res://' + (relative + '/' if relative != '.' else '') + 'plugin.cfg'
    settings.write_bytes(('config_version=5\r\n[editor_plugins]\r\nenabled=PackedStringArray("' + reference + '")\r\n[application]\r\nconfig/name="T1"\r\n').encode('utf-8'))
    before={p:p.read_bytes() for p in (settings,cfg,script)}
    inspected=[]
    def inspect(argv,**options):
        scratch=Path(argv[argv.index('--path')+1]); inspected.append(scratch)
        assert scratch!=project and not list(scratch.rglob('plugin.cfg'))
        assert not list(scratch.rglob('editor.gd'))
        assert (scratch/'project.godot').read_bytes()==b'config_version=5\r\n[application]\r\nconfig/name="T1"\r\n'
        return type('Result',(),dict(returncode=1))()
    adapter.runner=inspect
    with pytest.raises(AppError) as caught: adapter.prepare(action())
    assert caught.value.kind=='unavailable' and len(inspected)==1
    assert before=={p:p.read_bytes() for p in before}


@pytest.mark.parametrize('extension',['gd','gdc'])
def test_relative_executable_resource_reference_is_checked_before_engine(tmp_path,extension):
    adapter,project,calls=fixture(tmp_path)
    (project/'level.tscn').write_text('[gd_scene format=3]\n[ext_resource type="Resource" path="../outside/owned.'+extension+'" id="1"]\n[node name="Root" type="Node"]\n',encoding='utf-8')
    with pytest.raises(AppError) as caught: adapter.prepare(action())
    assert caught.value.kind=='denied' and not calls


@pytest.mark.parametrize('changed', ['project.godot', '_t1_overlay/harness.gd',
                                     '_t1_overlay/native/agent_scene_executor.gd', '_t1_overlay/plugin.cfg'])
def test_overlay_import_drift_blocks_plugin_activation(tmp_path, changed):
    adapter, project, calls = fixture(tmp_path)
    original = (project / 'level.tscn').read_bytes()

    def tamper(argv, **options):
        calls.append(argv)
        scratch = Path(argv[argv.index('--path') + 1])
        if '--import' in argv:
            (scratch / changed).write_bytes(b'unexpected bytes')
        return type('Result', (), dict(returncode=0))()

    adapter.runner = tamper
    with pytest.raises(AppError) as caught:
        adapter.prepare(action())
    assert caught.value.kind == 'conflict' and len(calls) == 1
    assert (project / 'level.tscn').read_bytes() == original and not list(adapter.state.iterdir())


@pytest.mark.parametrize('changed', [False, True])
def test_only_owned_harness_enabled_during_second_phase_and_no_settings_delta(tmp_path, changed):
    import hashlib

    adapter, project, calls = fixture(tmp_path)
    settings = project / 'project.godot'
    original = (b'config_version=5\r\n[editor_plugins]\r\nenabled=PackedStringArray("res://outside/plugin.cfg")\r\n'
                b'[application]\r\nconfig/name="Test"\r\n')
    settings.write_bytes(original)

    def inspect(argv, **options):
        calls.append(argv)
        scratch = Path(argv[argv.index('--path') + 1])
        raw = (scratch / 'project.godot').read_bytes()
        assert b'outside' not in raw and not (scratch / 'outside').exists()
        if '--import' in argv:
            assert b'editor_plugins' not in raw and not list(scratch.rglob('plugin.cfg'))
        else:
            config = scratch / '_t1_overlay/plugin.cfg'
            assert list(scratch.rglob('plugin.cfg')) == [config]
            assert config.read_bytes() == b'[plugin]\nname="Overlay"\nscript="harness.gd"\n'
            assert (config.parent / 'harness.gd').read_bytes() == (ROOT / 'editor/core/structural_overlay.gd').read_bytes()
            assert raw.count(b'[editor_plugins]') == 1
            assert raw.endswith(b'enabled=PackedStringArray("res://_t1_overlay/plugin.cfg")\n')
            if changed:
                raw += b'; unexpected change despite already_satisfied\n'
                (scratch / 'project.godot').write_bytes(raw)
            result = dict(ok=True, already_satisfied=True, project_hash=hashlib.sha256(raw).hexdigest())
            Path(argv[-1]).write_text(json.dumps(dict(preview=dict(ok=True), result=result)), encoding='utf8')
        return type('Result', (), dict(returncode=0))()

    adapter.runner = inspect
    request = dict(action='edit_project_settings', operations=[])
    if changed:
        with pytest.raises(AppError) as caught:
            adapter.prepare(request)
        assert caught.value.kind == 'conflict'
    else:
        files, _ = adapter.prepare(request)
        assert not files
    assert len(calls) == 2 and settings.read_bytes() == original
    assert not list(adapter.state.iterdir())
