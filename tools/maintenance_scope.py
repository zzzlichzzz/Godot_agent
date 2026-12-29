"""Suggest a reviewable quick scope from tracked and untracked changes."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import verify


def changed(base):
    def git(*args):
        return subprocess.check_output(['git', *args], cwd=ROOT)
    commit = git('rev-parse', '--verify', '--end-of-options', base + '^{commit}').decode().strip()
    paths = (git('diff', '--no-renames', '--name-only', '-z', commit, '--') +
             git('ls-files', '--others', '--exclude-standard', '-z'))
    return sorted(set(map(os.fsdecode, paths.split(b'\0'))) - {''})


# Cross-cutting adapters have multiple consumers; list the regressions at the boundary.
IO = (('editing.file_refactor', 'project_text.search'), (
    'integration/test_godot_io_recovery', 'live/test_project_file_walk', 'live/test_mcp_file_rename',
    'live/test_mcp_classdb', 'integration/test_api_snapshot', 'contract/test_navigation_views'))
PANEL = (('assistant.write',), ('panel_tf/test_failure_stage', 'security/test_panel_turn_timings',
                                'panel_tf/test_panel_read_series', 'live/test_chat_scene_lint'))
READS = (('context.ask', 'project_text.search'), ('security/test_librarian_index_views',
          'contract/test_navigation_views', 'live/test_installed_reads'))
BOUNDARIES = {
    'python/substrate/fs/godot_io.py': IO,
    'python/substrate/engine/file_session.py': IO,
    'python/substrate/fs/project_view.py': READS,
    'python/substrate/panel_timings.py': PANEL,
    'python/runtime/http_services.py': PANEL,
    'python/modules/assistant/write/operations/turn.py': PANEL,
    **{f'python/channels/http/{name}.py': PANEL for name in ('turn_clock', 'routes_chat', 'session')},
    'tools/check_limits.py': ((), ('contract/test_resource_ops_area_limits',)),
    'tools/maintenance_reads.py': ((), ('tools/test_maintenance', 'live/test_installed_reads')),
    'tools/maintenance_scope.py': ((), ('tools/test_maintenance',)),
    'tools/patch_evidence.py': ((), ('tools/test_maintenance', 'tools/test_verification_profiles')),
}


def suggest(paths):
    modules, tests, gaps = set(), set(), []
    for path in sorted(set(paths)):
        file = ROOT / path
        if not file.is_file() or file.is_symlink():
            gaps.append(path)
        elif path in BOUNDARIES:
            owners, targets = BOUNDARIES[path]
            modules.update(owners)
            tests.update(f'tests/py/{name}.py' for name in targets)
        elif path.startswith('tests/py/') and file.match('test_*.py'):
            tests.add(path)
        elif path.startswith('contract/capabilities/') and file.suffix == '.json':
            owner = json.loads(file.read_bytes())['module_id']
            modules.add(owner)
            contract = f'tests/py/contract/test_{file.stem}_contract.py'
            if (ROOT / contract).is_file():
                tests.add(contract)
        elif path.startswith('python/modules/') and len(Path(path).parts) >= 5:
            owner = '.'.join(Path(path).parts[2:4])
            if not (verify.selfcheck.module_dir(owner) / 'module.py').is_file():
                gaps.append(path)
                continue
            modules.add(owner)
            if file.match('test_*.py'):
                tests.add(path)
        elif file.suffix == '.md':
            tests.add('tests/py/final_t1/test_final_package_docs.py')
        else:
            gaps.append(path)
    return dict(modules=sorted(modules), tests=sorted(tests), gaps=gaps)


def reviewed(plan, modules, tests, covered):
    if set(covered) != set(plan['gaps']) or (covered and not tests):
        raise ValueError('review every gap with --covered PATH and supply explicit --test targets')
    owners = sorted(set(plan['modules']).union(modules))
    targets = sorted(set(plan['tests']).union(tests))
    for owner in owners:
        if not re.fullmatch(r'[a-z0-9_]+\.[a-z0-9_]+', owner) or not (
                verify.selfcheck.module_dir(owner) / 'module.py').is_file():
            raise ValueError('unknown module: ' + owner)
    if not owners and not targets:
        raise ValueError('empty selection')
    for target in targets:
        path = target.split('::', 1)[0]
        resolved = (ROOT / path).resolve()
        if (not path.startswith(('tests/py/', 'python/modules/')) or '\\' in path or ':' in path
                or any(p in ('', '.', '..') for p in path.split('/'))
                or not resolved.is_relative_to(ROOT) or not resolved.exists()):
            raise ValueError('invalid test target: ' + target)
    return [f'--module={m}' for m in owners] + [f'--test={t}' for t in targets]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', default='HEAD')
    for option in ('module', 'test', 'covered'):
        parser.add_argument('--' + option, action='append', default=[])
    parser.add_argument('--run', action='store_true', help='run quick after reviewing the suggestions')
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    plan = suggest(changed(args.base))
    print(json.dumps(plan, indent=2), flush=True)
    try:
        options = reviewed(plan, args.module, args.test, args.covered)
    except ValueError as error:
        parser.error(str(error))
    if args.run:
        if args.report:
            options.append('--report=' + str(args.report.resolve()))
        return verify.main(['quick', *options])
    print(json.dumps(['tools/verify.py', 'quick', *options]))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
