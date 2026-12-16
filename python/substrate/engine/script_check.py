"""Run the Godot compiler on one isolated script, without starting a project."""
import os
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from python.kernel.errors import AppError
from .structural_overlay import contains, plain

# Godot loads and compiles the resource before branching on --check-only.
# Fail closed on static initialization and compile-time file loading. Scan the
# original text (even comments/strings), not a lexer that could disagree with Godot.
_LOAD_OR_INIT = re.compile(
    r'\b(?:preload|_static_init)\b|\bstatic\b(?![ \t]+func[ \t])'
    r'|\bextends\b(?![ \t]+[A-Za-z_][A-Za-z_0-9]*(?=[:. \t#\r\n]|$))', re.ASCII)
_PARSE_ERROR = re.compile(r'^SCRIPT ERROR: (Parse Error:[^\r\n]+)', re.MULTILINE)
# The temporary project has neither the global class registry nor autoloads.
# The compiler emits exactly the same diagnostics for an actual misspelling.
_UNRESOLVED = re.compile(
    r'Parse Error: (?:Could not find base class "[^"\r\n]+"|'
    r'Could not find type "[^"\r\n]+" in the current scope|'
    r'Identifier "[^"\r\n]+" not declared in the current scope)\.')
_LINE = re.compile(r'res://probe\.gd:(\d+)')
_PROJECT = b'config_version=5\n[application]\nconfig/name="Godot Agent script check"\n'
MAX_REPORT_BYTES = 64 * 1024
TIMEOUT = 20


def _unavailable(reason):
    return dict(problems=[], checked=False, auto_fixable=False,
                unavailable=[dict(kind='headless', reason=reason)])


def _report(code, log):
    error = _PARSE_ERROR.search(log)
    if error:
        if _UNRESOLVED.fullmatch(error[1]):
            return _unavailable('unresolved_in_isolation')
        line = _LINE.search(log, error.end())
        # Keep only the first compiler diagnostic, not process logs or paths.
        message = ''.join(c for c in error[1][:512] if c.isprintable())
        return dict(problems=[f'Godot (строка {line[1]}): {message}' if line else f'Godot: {message}'],
                    auto_fixable=False)
    if code == 0 and 'SCRIPT ERROR:' not in log:
        return dict(problems=[], auto_fixable=False)
    return _unavailable('godot_check_failed')


class GodotScriptCheck:
    def __init__(self, project, state, addon, godot_bin):
        self.project, self.state, self.addon = map(Path, map(os.path.abspath, (project, state, addon)))
        self.godot_bin = Path(godot_bin)

    def check(self, raw):
        if (not self.godot_bin.is_absolute() or not self.godot_bin.is_file()
                or (os.name == 'nt' and self.godot_bin.suffix.lower() != '.exe')):
            return _unavailable('godot_not_configured')
        try:
            text = raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            return _unavailable('invalid_utf8')
        if '\x00' in text or _LOAD_OR_INIT.search(text):
            return _unavailable('unsafe_for_isolated_check')
        try:
            if any(contains(root, self.state) or contains(self.state, root) for root in (self.project, self.addon)):
                return _unavailable('isolation_unavailable')
            plain(self.state)
            self.state.mkdir(parents=True, exist_ok=True)
            plain(self.state)
            with TemporaryDirectory(prefix='script-check-', dir=self.state) as folder:
                return self._run(Path(folder), raw)
        except subprocess.TimeoutExpired:
            return _unavailable('godot_check_timeout')
        except (OSError, AppError):
            return _unavailable('isolation_unavailable')

    def _run(self, work, raw):
        (work / 'project.godot').write_bytes(_PROJECT)
        (work / 'probe.gd').write_bytes(raw)
        env = {name: os.environ[name] for name in ('SYSTEMROOT', 'WINDIR', 'LANG') if name in os.environ}
        env.update(dict.fromkeys(('HOME', 'APPDATA', 'LOCALAPPDATA', 'XDG_DATA_HOME', 'XDG_CONFIG_HOME',
                                  'XDG_CACHE_HOME', 'TMPDIR', 'TEMP', 'TMP'), str(work)))
        argv = [str(self.godot_bin), '--headless', '--path', '.', '--log-file', 'res://engine.log',
                '--check-only', '--script', 'res://probe.gd']
        with subprocess.Popen(argv, cwd=work, env=env, shell=False, stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as child:
            try:
                code = child.wait(timeout=TIMEOUT)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
                raise
        with (work / 'engine.log').open('rb') as handle:
            log = handle.read(MAX_REPORT_BYTES + 1)
        if len(log) > MAX_REPORT_BYTES:
            return _unavailable('godot_report_too_large')
        return _report(code, log.decode('utf-8', 'replace'))
