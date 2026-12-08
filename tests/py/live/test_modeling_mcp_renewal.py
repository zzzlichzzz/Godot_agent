"""Real Godot renewal/consent races with inert transports, not provider acceptance."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[3]
SOURCES = ("editor/native/modeling/mcp.gd", "editor/native/modeling/client.gd",
           "editor/native/modeling/json_exact.gd", "editor/native/modeling/json_exact_binary64.gd",
           "editor/native/modeling/ui.gd",
           "editor/native/agent_theme.gd")


def test_native_mcp_renewal_retries_only_with_unchanged_autoconsent(tmp_path):
    godot = os.environ.get("GODOT_AGENT_GODOT_BIN")
    if not godot or not Path(godot).is_file():
        pytest.skip("real Godot binary required; a skip is not native acceptance")
    project = tmp_path / "project"
    project.mkdir()
    originals = {path: (ROOT / path).read_bytes() for path in SOURCES}
    for path, raw in originals.items():
        target = project / "addons/godot_agent" / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
    (project / "project.godot").write_text('config_version=5\n[application]\n'
        'config/name="Isolated native MCP renewal"\n[rendering]\n'
        'renderer/rendering_method="gl_compatibility"\n', encoding="utf-8")
    project_before = (project / "project.godot").read_bytes()
    (project / "agent_server_stub.gd").write_text('''extends Node
class_name AgentServer
static func json_headers() -> PackedStringArray:
    assert(false,"This regression must never contact a live runtime")
    return PackedStringArray()
static func local_url(_path: String,_port: int) -> String:
    assert(false,"This regression must never issue native authority")
    return ""
''', encoding="utf-8")
    shutil.copyfile(ROOT / "tests/godot/modeling/mcp_renewal.gd", project / "probe.gd")
    env = dict(os.environ, APPDATA=str(tmp_path / "roaming"),
               LOCALAPPDATA=str(tmp_path / "local"), TEMP=str(tmp_path / "scratch"),
               TMP=str(tmp_path / "scratch"))
    for name in ("roaming", "local", "scratch"):
        (tmp_path / name).mkdir()
    for label, args in (("import", ["--editor", "--import"]),
                        ("probe", ["--script", "res://probe.gd"])):
        run = subprocess.run([godot, "--headless", "--path", str(project), *args],
            env=env, capture_output=True, text=True, encoding="utf-8", timeout=90)
        output = run.stdout + run.stderr
        (tmp_path / (label + ".log")).write_text(output, encoding="utf-8")
        assert run.returncode == 0, output
        assert "SCRIPT ERROR" not in output and "Parse Error" not in output and "ERROR:" not in output, output
    assert "MODELING_NATIVE_MCP_RENEWAL_OK" in output, output
    result = json.loads((project / "result.json").read_text("utf-8"))
    assert result["cases"] == 34 and result["live_dispatch"] is False
    assert result["maximum_prepare_attempts"] == 3
    assert result["limits_and_server_deadlines_unchanged"] is True
    assert all((ROOT / path).read_bytes() == raw and
               (project / "addons/godot_agent" / path).read_bytes() == raw
               for path, raw in originals.items())
    assert (project / "project.godot").read_bytes() == project_before
    assert hashlib.sha256(project_before).hexdigest() == result["project_sha256"]
