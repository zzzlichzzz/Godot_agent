"""One root-owned server launch survives link disposal; failures remain retryable."""
import pytest

from .test_qwen_dock_turn import dock_http, isolated_native_project


@pytest.mark.needs_live
def test_shared_launch_disposal_failure_and_retry(dock_http):
    _app, project, _state, _driver, run_probe = dock_http
    worker = project/'addons/godot_agent/editor/native/agent_server_launch.gd'
    source = worker.read_text('utf-8')
    spawn = '\t\tvar pid := OS.create_process(executable, args, true)\n'
    assert source.count(spawn) == 1
    # Only the disposable primitive is replaced. No actual process is started.
    source = source.replace(spawn, '\t\tOS.delay_msec(350)\n'
        '\t\tvar log := FileAccess.open("user://server-spawns", FileAccess.READ_WRITE)\n'
        '\t\tif log == null: log = FileAccess.open("user://server-spawns", FileAccess.WRITE_READ)\n'
        '\t\tlog.seek_end()\n\t\tlog.store_line(JSON.stringify({"exe":executable,"args":Array(args)}))\n'
        '\t\tlog.close()\n\t\tvar pid := 0 if executable == "fail" else 424242\n')
    worker.write_text(source, 'utf-8')
    run_probe('''@tool
extends EditorPlugin
func _enter_tree(): call_deferred("run")
func need(value: bool, message: String):
    if not value:
        push_error("SERVER_LIFECYCLE: " + message)
        get_tree().quit(1)
        assert(false)
func link():
    var instance = load("res://addons/godot_agent/editor/native/agent_server_link.gd").new()
    get_tree().root.add_child(instance)
    return instance
func settled():
    var end := Time.get_ticks_msec()+5000
    while get_tree().root.get_node_or_null("_GodotAgentServerLaunch") != null and Time.get_ticks_msec()<end:
        await get_tree().process_frame
    need(get_tree().root.get_node_or_null("_GodotAgentServerLaunch")==null,"worker leaked")
func run():
    for i in 90: await get_tree().process_frame
    var a = link()
    var first := [{"executable":"ok","args":PackedStringArray(["--panel-state","external state"]),"cached":true}]
    var began := Time.get_ticks_usec()
    need(a._start_server_launch(first),"launch did not start")
    # Deep copy: later caller edits cannot change the background argv.
    first[0].args[1] = "mutated"
    var b = link()
    need(b._start_server_launch([{"executable":"duplicate"}]),"shared launch rejected")
    a.free()
    need((Time.get_ticks_usec()-began)/1000.0<150,"link disposal waited on creation")
    await settled()
    need(b._server_launch_result.get("pid",0)==424242,"remaining link missed completion")
    var entries := FileAccess.get_file_as_string("user://server-spawns").strip_edges().split("\\n")
    need(entries.size()==1,"duplicate server creation")
    var entry = JSON.parse_string(entries[0])
    need(entry.exe=="ok" and entry.args==["--panel-state","external state","--godot-bin",OS.get_executable_path()],"argv or copy boundary")
    need(FileAccess.get_file_as_string("user://godot_agent_server.pid").strip_edges()=="424242","positive owned PID not recorded")
    b._server_launch_result = {}
    b._server_wait_left = 100
    b._server_start_attempted = true
    need(b._start_server_launch([{"executable":"fail"}]),"failure attempt rejected")
    await settled()
    need(b._server_launch_result.get("pid",-1)==0 and b._server_wait_left==0 and not b._server_start_attempted,"failure did not unblock/retry")
    need(FileAccess.get_file_as_string("user://godot_agent_server.pid").strip_edges()=="424242","failed launch replaced owned PID")
    need(b._start_server_launch([{"executable":"ok"}]),"retry rejected")
    b.free()
    await settled()
    need(FileAccess.get_file_as_string("user://godot_agent_server.pid").strip_edges()=="424242","ownerless worker lost PID")
    print("SERVER_LIFECYCLE PASS")
    get_tree().quit()
''')
