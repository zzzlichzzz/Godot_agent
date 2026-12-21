"""Risk-scoped patch checks and complete native acceptance gates (ADR-0106/0116)."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import time

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_tests
import selfcheck
from checkout_fixtures import fingerprint as fixture_fingerprint, prepare as prepare_checkout_fixtures
from tools.native_test_scope import WINDOWS_CASES, LINUX_CASES, LINUX_FILES, platform_exclusions

ROOT = Path(__file__).resolve().parents[1]
LIVE = "tests/py/live"
STRICT_SUITE_TIMEOUT = 4500
PATCH_SUITE_TIMEOUT = 1800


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


def patch_behavior_identity(test_targets=()):
    """Fingerprint product, test, and gate code while ignoring prose-only edits."""
    names = subprocess.check_output(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=ROOT)
    suffixes = {".bat", ".bin", ".cfg", ".cmd", ".gd", ".gdignore", ".gdshader",
                ".gdshaderinc", ".godot", ".html", ".import", ".ini", ".json",
                ".jsonl", ".png", ".ps1", ".py", ".scn", ".shader", ".sh",
                 ".md", ".toml", ".tres", ".tscn", ".txt", ".uid", ".xml", ".yaml", ".yml"}
    docs_test = ROOT / "tests/py/final_t1/test_final_package_docs.py"
    reads_docs = False
    for target in test_targets:
        test_path = ROOT / target.split("::", 1)[0].replace("\\", "/")
        if test_path.is_dir():
            reads_docs = any(path == docs_test for path in test_path.rglob(docs_test.name))
        else:
            reads_docs = test_path == docs_test
        if reads_docs:
            break
    relevant = []
    for name in sorted(set(names.split(b"\0")) - {b""}):
        relative = os.fsdecode(name).replace("\\", "/")
        if relative.startswith("python/dist/"):
            continue  # A committed candidate is checked by its own SHA, not by source identity.
        if not (relative in {"plugin.cfg", "project.godot", "pyproject.toml"}
                or "/" not in relative and Path(relative).suffix.lower() in suffixes
                or relative.startswith(("python/", "editor/", "contract/", "tests/", "fixtures/",
                                        "tools/", ".github/workflows/"))
                or reads_docs and (relative.startswith("docs/")
                                   or relative in {"README.md", "RULES.md"})):
            continue
        suffix = Path(relative).suffix.lower()
        # Markdown under product/test/fixture trees may be executable prompt or test data.
        markdown_input = (
            relative.startswith("fixtures/") and relative != "fixtures/README.md"
            or relative.startswith(("tests/", "python/", "editor/", "contract/"))
            and Path(relative).name.lower() != "readme.md"
            or reads_docs and (relative.startswith("docs/")
                               or relative in {"README.md", "RULES.md"})
        )
        if suffix == ".md" and not markdown_input:
            if not reads_docs or not (relative.startswith("docs/")
                                      or relative in {"README.md", "RULES.md"}):
                continue
        relevant.append((name, ROOT / relative))
    digest = hashlib.sha256()
    for name, path in relevant:
        digest.update(name + b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest() if path.is_file() else b"deleted")
    # Some frozen test inputs need Git-inexpressible ignored directory entries.
    digest.update(b"checkout-fixtures\0" + fixture_fingerprint(ROOT))
    return digest.hexdigest()


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("profile", choices=("quick", "patch", "full", "release"))
    result.add_argument("--module", action="append", default=[])
    result.add_argument("--test", action="append", default=[])
    result.add_argument("--artifact", action="append", choices=("linux", "windows"), default=[],
                        help="affected platform artifact; patch reports bind this selection to server hashes")
    result.add_argument("--reuse-report", type=Path,
                        help="reuse matching successful patch checks from an earlier JSON report")
    result.add_argument("--phase", choices=("all", "offline", "live"), default="all")
    result.add_argument("--report", type=Path)
    return result


def validate(args):
    if args.profile in ("quick", "patch"):
        if not args.module and not args.test:
            raise ValueError("%s requires --module and/or --test; static-only is not acceptance" % args.profile)
        if args.profile == "patch" and (not args.module or not args.test):
            raise ValueError("patch requires at least one --module and one --test")
        if args.profile != "patch" and args.artifact:
            raise ValueError("--artifact is supported only by the patch profile")
        if args.profile == "patch":
            if any(not re.fullmatch(r"[a-z0-9_]+(?:\.[a-z0-9_]+)*", value)
                   for value in args.module):
                raise ValueError("patch module IDs must be dotted lowercase identifiers")
            for target in args.test:
                path_text = target.split("::", 1)[0].replace("\\", "/")
                parts = path_text.split("/")
                candidate = ROOT / Path(*parts)
                try:
                    candidate.resolve().relative_to(ROOT.resolve())
                    inside_checkout = True
                except ValueError:
                    inside_checkout = False
                if (not path_text or path_text.startswith("-") or path_text.startswith("/")
                        or ":" in path_text or any(part in ("", ".", "..") for part in parts)
                        or not inside_checkout or not candidate.exists()):
                    raise ValueError("patch test target must exist inside the checkout: " + target)
        if args.phase != "all":
            raise ValueError("quick/patch do not have partial acceptance phases")
    elif args.module or args.test or args.artifact:
        raise ValueError("full/release do not accept scoped modules, tests, or artifacts")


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


def environment_identity():
    tools = {}
    for name in ("GODOT_AGENT_GODOT_BIN", "GODOT_BIN", "GODOT_AGENT_TEST_SERVER_EXE",
                 "GODOT_AGENT_CHROME_PATH", "GODOT_AGENT_CHROMEDRIVER_PATH"):
        value = os.environ.get(name)
        path = Path(value or "")
        tools[name] = dict(
            path_sha256=hashlib.sha256(os.fsencode(os.path.normcase(os.path.abspath(value)))).hexdigest()
            if value else None,
            file_sha256=hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None,
        )
    distributions = sorted((distribution.metadata.get("Name", "").casefold(), distribution.version)
                           for distribution in importlib.metadata.distributions())
    dependencies_sha256 = hashlib.sha256(json.dumps(
        distributions, ensure_ascii=True, separators=(",", ":")).encode("utf-8")).hexdigest()
    environment_values = {
        name: value for name, value in os.environ.items()
        if name.upper().startswith(("GODOT_AGENT_", "GODOT_", "PYTHON"))
        or name.upper() in {"PATH", "HOME", "USERPROFILE", "TEMP", "TMP", "DISPLAY"}
    }
    if "DISPLAY" in environment_values:
        environment_values["DISPLAY"] = "available" if environment_values["DISPLAY"] else "unavailable"
    environment_sha256 = hashlib.sha256(json.dumps(
        environment_values, sort_keys=True, ensure_ascii=True).encode("utf-8")).hexdigest()
    return dict(python=platform.python_version(), platform=sys.platform,
                implementation=platform.python_implementation(),
                python_executable_sha256=(hashlib.sha256(Path(sys.executable).read_bytes()).hexdigest()
                                           if Path(sys.executable).is_file() else None),
                os=platform.platform(), dependencies_sha256=dependencies_sha256,
                environment_sha256=environment_sha256, tools=tools)


def patch_check_names(args):
    names = []
    for module_id in sorted(set(args.module)):
        names.extend((module_id + ":module", module_id + ":unit", module_id + ":corpus"))
    if args.test:
        names.append("selected-tests")
    return names


def load_reusable_checks(args, behavior, binary, environment):
    if args.reuse_report is None:
        return None
    if args.profile != "patch":
        raise ValueError("--reuse-report is supported only by the patch profile")
    path = args.reuse_report
    try:
        previous = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError("cannot read reusable verification report: %s" % exc) from exc
    if not isinstance(previous, dict):
        raise ValueError("reuse report must be a JSON object")
    if previous.get("profile") != "patch" or previous.get("status") != "ok" \
            or previous.get("patch_complete") is not True:
        raise ValueError("reuse report is not a successful complete patch report")
    if previous.get("platform") != sys.platform:
        raise ValueError("reuse report platform does not match")
    old_source = previous.get("source", {})
    if not isinstance(old_source, dict):
        raise ValueError("reuse report source identity is malformed")
    if not behavior or previous.get("patch_behavior_sha256") != behavior:
        raise ValueError("reuse report patch behavior fingerprint does not match")
    selection = dict(modules=sorted(set(args.module)), tests=list(args.test),
                     artifacts=sorted(set(args.artifact)))
    if previous.get("selection") != selection:
        raise ValueError("reuse report selected modules/tests do not match")
    if previous.get("native_server_sha256") != binary:
        raise ValueError("reuse report packaged-server SHA256 does not match")
    if previous.get("environment") != environment:
        raise ValueError("reuse report verification environment does not match")
    raw_checks = previous.get("checks")
    if not isinstance(raw_checks, list) or any(not isinstance(item, dict) for item in raw_checks):
        raise ValueError("reuse report checks are malformed")
    checks = {item.get("name"): item for item in raw_checks}
    required = patch_check_names(args)
    if any(name not in checks or checks[name].get("status") != "ok" for name in required):
        raise ValueError("reuse report lacks successful checks for the selected patch scope")
    report_hash = hashlib.sha256(path.read_bytes()).hexdigest()
    return [dict(name=name, status="ok", detail="reused from %s (%s)" %
                 (old_source.get("commit", "unknown"), checks[name].get("detail", "")), seconds=0.0)
            for name in required], dict(path=str(path.resolve()), sha256=report_hash,
                                       source_commit=old_source.get("commit"), checks=required)


def module_checks(record, module_ids, include_unit):
    for module_id in module_ids:
        here = selfcheck.module_dir(module_id)
        record(module_id + ":module", lambda: selfcheck.check_module(module_id, here))
        if include_unit:
            record(module_id + ":unit", lambda: selfcheck.check_unit(module_id, here))
        record(module_id + ":corpus", lambda: selfcheck.check_corpus(module_id))


def measure(name, operation):
    started = time.monotonic()
    try:
        status, detail = operation()
    except Exception as exc:
        status, detail = "fail", "%s: %s" % (type(exc).__name__, exc)
    return dict(name=name, status=status, detail=detail,
                seconds=round(time.monotonic() - started, 2))


def strict_suites(phase, record):
    # Only the two pytest subprocesses overlap. Keep native ports and the
    # browser cache with live; offline may itself launch a headless Godot.
    suites = []
    if phase in ("all", "offline"):
        suites.append(("all-offline-tests", lambda: run_tests.run_suite(
            list(run_tests.TARGETS), extra=["--ignore=" + LIVE, *platform_exclusions(sys.platform)],
            timeout=STRICT_SUITE_TIMEOUT, isolated_profile=True)))
    if phase in ("all", "live") and record("native-environment", live_environment):
        suites.append(("all-native-live-tests", lambda: run_tests.run_suite(
            [LIVE], extra=platform_exclusions(sys.platform), timeout=STRICT_SUITE_TIMEOUT)))
    with ThreadPoolExecutor(max_workers=2) as pool:
        jobs = [pool.submit(measure, name, operation) for name, operation in suites]
        # Only the caller writes the report; join both before checking input stability.
        return [job.result() for job in jobs]


def execute_profile(args):
    validate(args)
    prepare_checkout_fixtures(ROOT)
    before = source_identity()
    behavior_before = patch_behavior_identity(args.test)
    binary_before = native_binary_identity()
    if args.profile == "patch" and not binary_before:
        raise ValueError("patch requires GODOT_AGENT_TEST_SERVER_EXE and its SHA256")
    environment_before = environment_identity()
    reusable = load_reusable_checks(args, behavior_before, binary_before, environment_before)
    checks = []

    def publish(item):
        checks.append(item)
        # JSON over a console pipe must also work with Windows legacy codepages.
        # The persisted report below remains human-readable UTF-8.
        print(json.dumps(item, ensure_ascii=True), flush=True)
        return item["status"] == "ok"

    def record(name, operation):
        return publish(measure(name, operation))

    scoped = args.profile in ("quick", "patch")
    offline = scoped or args.phase in ("all", "offline")
    if offline:
        for name, cmd in selfcheck.STATIC_CHECKS:
            record(name, lambda: selfcheck.run_check(name, cmd))
        if scoped:
            if reusable:
                reused_checks, _ = reusable
                for item in reused_checks:
                    publish(item)
            else:
                module_checks(record, sorted(set(args.module)), include_unit=True)
                if args.test:
                    extra = platform_exclusions(sys.platform) if args.profile == "patch" else ()
                    timeout = PATCH_SUITE_TIMEOUT if args.profile == "patch" else 900
                    record("selected-tests", lambda: run_tests.run_suite(
                        args.test, extra=extra, timeout=timeout))
        else:
            loaded, failed = selfcheck._catalogue()
            from python.runtime.module_plans import PLANNED_MODULES
            record("discovery", lambda: ("fail", repr(failed)) if failed else
                   ("ok", "%d implemented module manifests; %d explicitly planned scaffolds: %s" %
                    (len(loaded), len(PLANNED_MODULES), ', '.join(PLANNED_MODULES))))
            module_checks(record, sorted(item.spec.id for item in loaded), include_unit=False)
    if not scoped:
        for item in strict_suites(args.phase, record):
            publish(item)
    after = source_identity()
    if before != after:
        record("source-stability", lambda: ("fail", "sources changed during verification; repeat it"))
    if behavior_before != patch_behavior_identity(args.test):
        record("behavior-stability", lambda: ("fail", "patch behavior inputs changed during verification"))
    if binary_before != native_binary_identity():
        record("binary-stability", lambda: ("fail", "native binary changed during verification"))
    if environment_before != environment_identity():
        record("environment-stability", lambda: ("fail", "verification environment changed during run"))
    status = "ok" if checks and all(c["status"] == "ok" for c in checks) else "fail"
    selection = dict(modules=sorted(set(args.module)), tests=list(args.test),
                     artifacts=sorted(set(args.artifact)))
    return dict(profile=args.profile, phase=args.phase, platform=sys.platform, source=before,
                selection=selection, environment=environment_before,
                patch_behavior_sha256=behavior_before,
                reused=reusable[1] if reusable else None,
                native_server_sha256=binary_before, status=status, checks=checks,
                patch_complete=args.profile == "patch" and status == "ok",
                native_complete=args.profile not in ("quick", "patch") and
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
                      ("profile", "phase", "platform", "status", "patch_complete", "native_complete")},
                     ensure_ascii=False))
    return 0 if report["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
