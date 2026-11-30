"""Composition of the internal updater; never activated by model tools."""
import argparse
import configparser
import os
from pathlib import Path
import time

from python.modules.deployment.updates import app, domain
from python.formats import addon_release
from python.substrate.deployment.update_store import UpdateStore
from python.substrate.deployment import releases


def alive(pid):
    if pid <= 0:
        return False
    if os.name == 'nt':
        import ctypes
        kernel = ctypes.windll.kernel32
        kernel.OpenProcess.restype = ctypes.c_void_p
        handle = kernel.OpenProcess(0x100000, False, pid)
        if not handle:
            return False
        try:
            return kernel.WaitForSingleObject(ctypes.c_void_p(handle), 0) == 258
        finally:
            kernel.CloseHandle(ctypes.c_void_p(handle))
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False


def main(argv):
    parser = argparse.ArgumentParser(description='Godot Agent addon update (not a model tool)')
    parser.add_argument('operation', choices=('check', 'prepare', 'apply', 'rollback'))
    parser.add_argument('--addon', required=True)
    parser.add_argument('--job', required=True)
    parser.add_argument('--digest')
    parser.add_argument('--approved', action='store_true')
    parser.add_argument('--parent', type=int, default=0)
    args = parser.parse_args(argv)
    store = UpdateStore(args.addon, args.job, addon_release)
    try:
        store.validate()
        if args.operation in ('check', 'prepare'):
            info = releases.latest(addon_release)
            cfg = configparser.ConfigParser(interpolation=None)
            cfg.read(store.addon / 'plugin.cfg', encoding='utf-8')
            current = cfg.get('plugin', 'version').strip('"')
            info['current_version'] = current
            info['has_update'] = domain.version(info['version']) > domain.version(current)
            if args.operation == 'prepare':
                if not info['has_update']:
                    raise ValueError('No newer complete release')
                archive = store.job / 'release.zip'
                releases.download(info, archive, addon_release)
                info.update(app.prepare(store, archive, info['sha256'], releases.current_platform()))
            result = {'ok': True, **info}
        else:
            if not args.approved or not args.digest:
                raise ValueError('Approval/digest required')
            deadline = time.monotonic() + 3600
            while args.parent and alive(args.parent):
                if time.monotonic() > deadline:
                    raise ValueError('Editor did not close; deployment unchanged')
                time.sleep(0.5)
            result = getattr(app, args.operation)(store, args.digest, args.approved)
        store.save('result.json', result)
        return 0
    except Exception as exc:
        # Generic diagnostic: no archive bodies, tokens or private file contents.
        store.save('result.json', {'ok': False, 'error': str(exc)[:300], 'kind': type(exc).__name__})
        return 2
