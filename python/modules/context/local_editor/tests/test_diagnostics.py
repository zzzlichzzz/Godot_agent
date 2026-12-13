import json

import pytest

from python.kernel.paths import PathPolicy
from python.modules.context.local_editor.diagnostics import fields
from python.modules.context.local_editor.projection import with_revision


def entry(message="Missing function old_api()", **extra):
    return dict(type=2, message=message, sequence=1, file="res://player.gd", line=7,
                function="_ready", stack=[dict(file="res://player.gd", line=7, function="_ready")], **extra)


def project(items, **extra):
    return fields(dict(engine_version="4.8.stable.official", running=True,
                       runtime=dict(status="capturing", items=items), **extra), PathPolicy())


def test_diagnostics_revision_replay():
    value = project([entry()])
    revision = with_revision(value, None)["revision"]
    assert with_revision(value, revision) == dict(revision=revision, unchanged=True)
    assert with_revision(project([]), None)["revision"] != revision


def test_diagnostics_revision_distinguishes_identical_runtime_errors_from_new_runs():
    def snapshot(run_id):
        return fields(dict(engine_version="4.8.stable.official", running=True,
                           runtime=dict(status="paused", run_id=run_id, items=[entry()])), PathPolicy())

    first = snapshot("a" * 32)
    repeated = snapshot("b" * 32)
    assert first["items"] == repeated["items"]
    assert first["runtime"] == dict(running=True, status="paused", run_id="a" * 32)
    first_revision = with_revision(first, None)["revision"]
    repeated_revision = with_revision(repeated, None)["revision"]
    assert repeated_revision != first_revision
    assert with_revision(repeated, first_revision)["revision"] == repeated_revision


def test_build_issues_survive_runtime_overflow_and_share_public_filtering():
    issue = dict(type=0, sequence=1, file='res://Game.cs', line=5, message='CS0117: token=hidden')
    denied = dict(issue, file='res://addons/Game.cs', message='private')
    build = dict(status='report', revision='a' * 64, items=[issue, denied])
    data = project([entry()] * 32, build=build)
    assert data['dotnet_build'] == 'report' and len(data['items']) == 32 and data['dropped'] == 1
    assert data['dotnet_build_revision'] == 'a' * 64
    assert data['items'][-1] == dict(id=1, kind='error', source='editor', message='CS0117: [redacted]',
        location=dict(path='res://Game.cs', line=5, function=''), stack=[])
    assert 'private' not in str(data)
    build['status'] = 'unknown'
    missing = project([], build=build)
    assert missing['dotnet_build'] == 'unavailable' and 'dotnet_build_revision' not in missing and not missing['items']
    assert 'dotnet_build' not in project([])


def test_dotnet_report_revision_accepts_only_opaque_hex_token():
    for revision in ('../private', 'A' * 64, 'a' * 63, 7):
        data = project([], build=dict(status='report', revision=revision, items=[]))
        assert data['dotnet_build'] == 'report'
        assert 'dotnet_build_revision' not in data


def test_diagnostics_severity_location_and_untrusted_allowlist():
    values = [dict(entry(), type=kind, variables={"password": "never-expose"}) for kind in range(4)]
    result = project(values)
    assert result["engine_version"] == "4.8.stable.official"
    assert result["untrusted"] is True
    assert result["runtime"] == dict(running=True, status="capturing")
    assert [i["kind"] for i in result["items"]] == ["error", "warning", "script_error", "shader_error"]
    assert result["items"][0] == dict(id=1, source="runtime", kind="error",
        message="Missing function old_api()", location=dict(path="res://player.gd", line=7, function="_ready"),
        stack=[dict(path="res://player.gd", line=7, function="_ready")])
    assert "never-expose" not in json.dumps(result)


@pytest.mark.parametrize("message,private", [
    ('Failed to open "C:/Users/Private User/keys.cfg"', "Private User"),
    ('Failed to open "/home/private user/keys.cfg"', "private user"),
    (r'Failed \\server\private\key.cfg', "server"),
    ('file:///home/private/file.gd', "private"),
    ('user://logs/private.log', "private"),
    ('{"api_key": "sensitive-credential"}', "sensitive-credential"),
    ('Authorization: Bearer sensitive-credential', "sensitive-credential"),
    ('Authorization: Basic sensitive-credential', 'sensitive-credential'),
    ('github_pat_' + 'abcd' * 10, 'abcd'),
    ('password = "sensitive credential', 'credential'),
    ('Failed to open C:/User Name/private/key.gd', 'private'),
    ('res://addons/Secret Pack/hidden.gd', 'hidden.gd'),
    ('password = "sensitive credential"', "sensitive credential"),
    ('secret=canary token=canary access_token=canary', "canary"),
    ('res://addons/other/secret.gd', "secret.gd"),
    ('res://../outside.gd', "outside.gd"),
])
def test_diagnostics_masks_known_secrets_and_external_or_denied_paths(message, private):
    assert private not in json.dumps(project([entry(message)]))


def test_diagnostics_drops_private_origins_even_with_public_caller():
    values = [dict(entry("private canary"), file="res://addons/other/private.gd"),
              dict(entry("private canary"), stack=[dict(file="res://.godot/private.gd")]),
              dict(entry(), file="res://../private.gd"), dict(entry(), type=True), dict(entry(), type=99)]
    assert project(values)["items"] == []


def test_diagnostics_limits_and_rejects_raw_fields():
    raw = dict(entry("x" * 10000), stack=[dict(file="res://player.gd", line=-2, function="foo()")]*100)
    result = project([raw] * 100, editor=dict(items=[raw] * 100, dropped=5))
    assert len(result["items"]) == 32
    assert result["dropped"] == 173
    assert all(len(i["message"]) <= 1024 and len(i["stack"]) <= 6 for i in result["items"])
    assert result["items"][0]["stack"][0] == dict(path="res://player.gd", line=0, function="")
    assert project([None, {}])["items"] == []
    result = fields(dict(engine_version="C:/private", runtime=dict(status="arbitrary")), PathPolicy())
    assert result["engine_version"] is None
    assert result["runtime"] == dict(running=False, status="debugger_unavailable")
    for run_id in ("../private", "A" * 32, "a" * 31, 7):
        result = fields(dict(runtime=dict(status="stopped", run_id=run_id)), PathPolicy())
        assert "run_id" not in result["runtime"]
    assert fields({"runtime": {"status": []}}, PathPolicy())["runtime"]["status"] == "debugger_unavailable"
