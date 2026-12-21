# tools/run_tests.py - unit- и contract-тесты с машинным вердиктом (R-18).
# Использование: python tools/run_tests.py [цели...] [--json]
# Зачем обёртка: сам pytest JSON-вердикта не печатает, а selfcheck без вердикта
# считает проверку невыполненной. Здесь к его выводу добавляется последняя
# строка с вердиктом; skip/xfail и пустой JUnit не дают успешный результат.

import json
import os
import subprocess
import sys
import tempfile
import threading
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools.native_test_scope import platform_exclusions

TARGETS = ("python/modules", "tests/py")
_CONSOLE = threading.Lock()


def console_print(text):
    # Child output/JUnit stay UTF-8; only escape characters the parent console
    # cannot display. Reporting must never replace the actual pytest verdict.
    encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
    with _CONSOLE:
        print(text.encode(encoding, errors="backslashreplace").decode(encoding))


def verdict(status, detail):
    console_print(json.dumps({"status": status, "detail": detail}, ensure_ascii=False))
    return 0 if status == "ok" else 1


def junit_verdict(path, returncode):
    if returncode:
        return "fail", "pytest: код %d" % returncode
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError):
        return "fail", "нет корректного JUnit-отчёта"
    if root.tag not in ("testsuite", "testsuites"):
        return "fail", "неизвестный формат JUnit"
    suites = [root] if root.tag == "testsuite" else root.findall(".//testsuite")
    cases = [case for suite in suites for case in suite.findall("testcase")]
    if not cases:
        return "fail", "обязательный набор пуст"
    if any(c.find("failure") is not None or c.find("error") is not None for c in cases):
        return "fail", "JUnit содержит ошибку"
    skipped = sum(c.find("skipped") is not None for c in cases)
    if skipped:
        return "needs_live", "%d случаев, %d skip/xfail: проверка не завершена" % (len(cases), skipped)
    return "ok", "%d случаев, без ошибок и пропусков" % len(cases)


def _offline_profile(env, work):
    # Change only this child's copy, never the parent or the native live suite.
    for keys in (("HOME", "USERPROFILE"), ("TMP", "TEMP", "TMPDIR"), ("APPDATA",),
                 ("LOCALAPPDATA",), ("XDG_DATA_HOME",), ("XDG_CONFIG_HOME",),
                 ("XDG_CACHE_HOME",), ("XDG_STATE_HOME",), ("DOTNET_CLI_HOME",)):
        folder = Path(work) / keys[0].lower()
        folder.mkdir()
        env.update(dict.fromkeys(keys, str(folder)))
    for key in ("GODOT_AGENT_STATE_DIR", "GODOT_AGENT_CONFIG_DIR", "GODOT_AGENT_MCP_EDITOR_STATE"):
        env.pop(key, None)


def run_suite(targets, extra=(), timeout=900, *, isolated_profile=False):
    extra = tuple(extra)
    native = platform_exclusions(sys.platform) if sys.platform in ("win32", "linux") else ()
    native = [option for option in native if option not in extra]
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    # Внешний -k/-m не должен незаметно превращать полный набор в выборочный.
    env.pop("PYTEST_ADDOPTS", None)
    with tempfile.TemporaryDirectory(prefix="agent-tests-", dir=env.get("RUNNER_TEMP")) as work:
        if isolated_profile:
            _offline_profile(env, work)
        report = Path(work) / "tests.xml"
        argv = [sys.executable, "-B", "-m", "pytest", *map(str, targets), *native, *extra,
                "-o", "xfail_strict=true", "--junitxml=" + str(report),
                "--basetemp=" + str(Path(work) / "pytest")]
        try:
            done = subprocess.run(argv, cwd=str(ROOT), capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=timeout, env=env)
        except OSError as exc:
            return "not_implemented", "pytest не запускается: %s" % exc
        except subprocess.TimeoutExpired:
            return "fail", "таймаут pytest после %s с" % timeout
        output = (done.stdout or "").rstrip()
        if output:
            console_print(output)
        if "no module named pytest" in (done.stderr or "").lower():
            return "not_implemented", "нет pytest (см. pyproject.toml, dev-зависимости)"
        status, detail = junit_verdict(report, done.returncode)
        if status != "ok" and done.stderr:
            console_print(done.stderr.rstrip())
        return status, detail


def main(argv):
    targets = [item for item in argv[1:] if not item.startswith("--")] or list(TARGETS)
    return verdict(*run_suite(targets))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
