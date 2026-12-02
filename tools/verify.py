"""ADR-0106: focused development checks and complete native acceptance gates."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_tests
import selfcheck
from checkout_fixtures import fingerprint as fixture_fingerprint, prepare as prepare_checkout_fixtures

ROOT = Path(__file__).resolve().parents[1]
LIVE = "tests/py/live"
# These cases are mandatory on the other native job, not missing prerequisites.
WINDOWS_CASES = (
    "tests/py/channels_t1/test_stale_endpoint_archive.py::"
    "test_win32_access_denied_treats_pid_as_live_fail_closed",
    "tests/py/channels_t1/test_stale_endpoint_archive.py::"
    "test_win32_wait_without_exit_proof_is_fail_closed",
    "tests/py/channels_t1/test_stale_endpoint_archive.py::"
    "test_exited_pid_with_retained_handle_does_not_block_startup",
    # Captured with a real Windows non-sharing handle; POSIX permits replacement.
    "tests/py/engine_cache/test_history_reference.py::"
    "test_history_corpus[history-023-busy-real-Windows-file]",
)
LINUX_FILES = (LIVE + "/test_linux_owned_browser.py", LIVE + "/test_browser_setup_dock.py")


def platform_exclusions(platform):
    if platform == "win32":
        return ["--ignore=" + path for path in LINUX_FILES]
    if platform == "linux":
        return ["--ignore=" + LIVE + "/test_console_shutdown.py",
                *("--deselect=" + case for case in WINDOWS_CASES)]
    raise ValueError("full/release require native Windows or Linux")


def source_identity():
    """Ignore generated candidate binaries, never read ignored secrets."""
    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT).decode().strip()
    names = subprocess.check_output(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=ROOT)
    digest = hashlib.sha256()
    for name in sorted(set(names.split(b"\0")) - {b""}):
        relative = os.fsdecode(name)
        if relative.startswith("python/dist/"):
            continue
        path = ROOT / relative
        digest.update(name + b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest() if path.is_file() else b"deleted")
    digest.update(b"checkout-fixtures\0" + fixture_fingerprint(ROOT))
    return {"commit": head, "source_sha256": digest.hexdigest()}


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("profile", choices=("quick", "full", "release"))
    result.add_argument("--module", action="append", default=[])
    result.add_argument("--test", action="append", default=[])
    result.add_argument("--phase", choices=("all", "offline", "live"), default="all")
    result.add_argument("--report", type=Path)
    return result


def validate(args):
    if args.profile == "quick":
        if not args.module and not args.test:
            raise ValueError("quick requires --module and/or --test; static-only is not acceptance")
        if args.phase != "all":
            raise ValueError("quick does not have partial acceptance phases")
    elif args.module or args.test:
        raise ValueError("full/release cannot select only some modules or tests")


def live_environment():
    names = ("GODOT_AGENT_GODOT_BIN", "GODOT_AGENT_TEST_SERVER_EXE",
             "GODOT_AGENT_CHROME_PATH", "GODOT_AGENT_CHROMEDRIVER_PATH")
    missing = [name for name in names if not Path(os.environ.get(name, "")).is_file()]
    if missing:
        return "needs_live", "missing native prerequisites: " + ", ".join(missing)
    return "ok", "Godot, packaged native server, Chrome and ChromeDriver available"


def native_binary_identity():
    path = Path(os.environ.get("GODOT_AGENT_TEST_SERVER_EXE", ""))
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def module_checks(record, module_ids, include_unit):
    for module_id in module_ids:
        here = selfcheck.module_dir(module_id)
        record(module_id + ":module", lambda: selfcheck.check_module(module_id, here))
        if include_unit:
            record(module_id + ":unit", lambda: selfcheck.check_unit(module_id, here))
        record(module_id + ":corpus", lambda: selfcheck.check_corpus(module_id))


def execute_profile(args):
    validate(args)
    prepare_checkout_fixtures(ROOT)
    before = source_identity()
    binary_before = native_binary_identity()
    checks = []

    def record(name, operation):
        started = time.monotonic()
        try:
            status, detail = operation()
        except Exception as exc:
            status, detail = "fail", "%s: %s" % (type(exc).__name__, exc)
        item = dict(name=name, status=status, detail=detail,
                    seconds=round(time.monotonic() - started, 2))
        checks.append(item)
        # JSON over a console pipe must also work with Windows legacy codepages.
        # The persisted report below remains human-readable UTF-8.
        print(json.dumps(item, ensure_ascii=True), flush=True)
        return status == "ok"

    offline = args.profile == "quick" or args.phase in ("all", "offline")
    if offline:
        for name, cmd in selfcheck.STATIC_CHECKS:
            record(name, lambda: selfcheck.run_check(name, cmd))
        if args.profile == "quick":
            module_checks(record, sorted(set(args.module)), include_unit=True)
            if args.test:
                record("selected-tests", lambda: run_tests.run_suite(args.test))
        else:
            loaded, failed = selfcheck._catalogue()
            from python.runtime.module_plans import PLANNED_MODULES
            record("discovery", lambda: ("fail", repr(failed)) if failed else
                   ("ok", "%d implemented module manifests; %d explicitly planned scaffolds: %s" %
                    (len(loaded), len(PLANNED_MODULES), ', '.join(PLANNED_MODULES))))
            module_checks(record, sorted(item.spec.id for item in loaded), include_unit=False)
            extra = ["--ignore=" + LIVE, *platform_exclusions(sys.platform)]
            record("all-offline-tests", lambda: run_tests.run_suite(
                list(run_tests.TARGETS), extra=extra, timeout=3600))
    if args.profile != "quick" and args.phase in ("all", "live"):
        if record("native-environment", live_environment):
            record("all-native-live-tests", lambda: run_tests.run_suite(
                [LIVE], extra=platform_exclusions(sys.platform), timeout=3600))
    after = source_identity()
    if before != after:
        record("source-stability", lambda: ("fail", "sources changed during verification; repeat it"))
    if binary_before != native_binary_identity():
        record("binary-stability", lambda: ("fail", "native binary changed during verification"))
    status = "ok" if checks and all(c["status"] == "ok" for c in checks) else "fail"
    return dict(profile=args.profile, phase=args.phase, platform=sys.platform, source=before,
                native_server_sha256=binary_before, status=status, checks=checks,
                native_complete=args.profile != "quick" and
                args.phase == "all" and status == "ok")


def main(argv=None):
    command = parser()
    args = command.parse_args(argv)
    try:
        report = execute_profile(args)
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        command.error(str(exc))
    path = args.report or ROOT / "reports" / "verification" / (
        "%s-%s-%s.json" % (args.profile, args.phase, sys.platform))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: report[key] for key in
                      ("profile", "phase", "platform", "status", "native_complete")}, ensure_ascii=False))
    return 0 if report["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
