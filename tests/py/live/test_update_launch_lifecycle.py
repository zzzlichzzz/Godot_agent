"""A pending trusted helper launch must not retain/freeze a disabled dock."""
import pytest

from .test_qwen_dock_turn import dock_http, isolated_native_project


@pytest.mark.needs_live
def test_cancel_retry_apply_and_owner_disposal(dock_http):
    _app, project, _state, _driver, run_probe = dock_http
    worker = project / 'addons/godot_agent/editor/native/agent_update_launch.gd'
    source = worker.read_text('utf-8')
    signature = 'func _run(source: String, helper: String, job: String, args: PackedStringArray, fresh: bool) -> Dictionary:\n'
    assert source.count(signature) == 1
    # Delay only a disposable worker. No network, archive or arbitrary process.
    source = source.replace(signature, signature + '\tOS.delay_msec(400)\n', 1)
    spawn = '\tvar pid := OS.create_process(helper, args, false)\n'
    assert source.count(spawn) == 1
    source = source.replace(spawn, '\tvar record := FileAccess.open(job.path_join("spawn-probe"), FileAccess.WRITE)\n'
        '\trecord.store_string(JSON.stringify(Array(args)))\n\trecord.close()\n\tvar pid := -1\n', 1)
    worker.write_text(source, 'utf-8')
    run_probe('''@tool
extends EditorPlugin
func _enter_tree(): call_deferred("run")
func need(value: bool, message: String):
    if not value:
        push_error("LAUNCH: " + message)
        get_tree().quit(1)
        assert(false)
func settled(updater):
    var deadline := Time.get_ticks_msec() + 4000
    while is_instance_valid(updater._launcher) and Time.get_ticks_msec() < deadline:
        await get_tree().process_frame
    need(not is_instance_valid(updater._launcher), "worker was not reaped")
func run():
    for i in 90: await get_tree().process_frame
    var p = Engine.get_meta("_godot_agent_entry_owner")._dock
    var updater = p._updater
    await settled(updater)
    var failures: Array = []
    updater.update_error.connect(func(message): failures.append(message))
    # Missing installed source fails on the worker, then permits retry.
    updater.check_for_updates(true)
    need(is_instance_valid(updater._launcher), "check launch was synchronous")
    await settled(updater)
    need(failures.size() == 1 and updater._pid <= 0, "missing helper failure")
    updater.check_for_updates(true)
    var job: String = updater._job
    updater.cancel_update()
    await settled(updater)
    need(not DirAccess.dir_exists_absolute(job), "cancelled before effects")
    need(failures.size() == 1, "cancellation is not an error")
    # Apply is already explicitly approved: cancellation cannot interrupt it.
    DirAccess.make_dir_recursive_absolute(job)
    updater._launch("apply", false)
    updater.cancel_update()
    await settled(updater)
    need(FileAccess.file_exists(job.path_join("spawn-probe")), "approved apply was cancelled")
    var args = JSON.parse_string(FileAccess.get_file_as_string(job.path_join("spawn-probe")))
    need(args.slice(0, 2) == ["--agent-update", "apply"] and "--approved" in args, "fixed apply envelope")
    # Removing the updater must not wait for its in-flight check or orphan it.
    updater._launch("check", true)
    job = updater._job
    var launcher = updater._launcher
    var began := Time.get_ticks_usec()
    updater.free()
    p._updater = null
    need((Time.get_ticks_usec()-began)/1000.0 < 100, "dock disposal waited on worker")
    need(is_instance_valid(launcher), "root worker must outlive the dock")
    var deadline := Time.get_ticks_msec() + 4000
    while is_instance_valid(launcher) and Time.get_ticks_msec() < deadline:
        await get_tree().process_frame
    need(not is_instance_valid(launcher), "cancelled worker leaked after owner removal")
    need(not DirAccess.dir_exists_absolute(job), "removed owner still launched check")
    need(not FileAccess.file_exists("user://godot_agent_server.pid"), "chat server started on enable")
    print("LAUNCH lifecycle PASS")
    get_tree().quit()
''')
