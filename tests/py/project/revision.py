"""Byte-checked inverses of reviewed root, separator and drive corrections."""
import hashlib


PATH = 'python/substrate/project/project_tools.py'
BEFORE = (102471, '79e9b035bd211f4a44623573d64f88f5bf47a049725c18dc90d985f47c6a7877')
AFTER = (102513, 'bf56de3b5f0e94a94b5b129bfed991c4d5445b4da118c241ff1ff12022163295')
OLD = b"    rel = godot_path[len('res://'):] if godot_path.startswith('res://') else godot_path\r\n"
NEW = b"    rel = (godot_path[len('res://'):] if godot_path.startswith('res://') else godot_path).replace('\\\\', '/')\r\n"
DRIVE_AFTER = (102824, 'e8c8664a381b13d8ae2fd270ac55580a5a6cfdcb56edae3ceed34d0fda37af54')
DRIVE_CONDITION = b"    if rel[1:2] == ':' and not os.path.splitdrive(rel)[0]:\r\n"
SCAN_AFTER = (102839, '4cb523dc91722950caab0d18757cd750dca8bb66412e56e1525d66b7d2c76427')
SCAN_OLD = b'        self._rel_dirs = {self.root_identity: ""}\r\n'
SCAN_NEW = b'        self._rel_dirs = dict.fromkeys(self._canonical_dirs, "")\r\n'


def before_scan_root_alias_identity(path, raw):
    if path != PATH:
        return raw
    if (len(raw), hashlib.sha256(raw).hexdigest()) != SCAN_AFTER:
        raise ValueError('Unexpected project scan-root source endpoint')
    if raw.count(SCAN_NEW) != 1:
        raise ValueError('Unexpected project scan-root source endpoint replacements')
    previous = raw.replace(SCAN_NEW, SCAN_OLD, 1)
    if (len(previous), hashlib.sha256(previous).hexdigest()) != DRIVE_AFTER:
        raise ValueError('Unexpected project scan-root source endpoint preimage')
    return previous


def before_foreign_drive_identity(path, raw):
    if path != PATH:
        return raw
    raw = before_scan_root_alias_identity(path, raw)
    if (len(raw), hashlib.sha256(raw).hexdigest()) != DRIVE_AFTER:
        raise ValueError('Unexpected project drive source endpoint')
    previous = raw
    for error in (b'ValueError', b'_PathOutsideError'):
        start = previous.index(DRIVE_CONDITION)
        end = previous.index(b'\r\n', start + len(DRIVE_CONDITION)) + 2
        block = previous[start:end]
        if not block.startswith(DRIVE_CONDITION + b'        raise ' + error + b'('):
            raise ValueError('Unexpected project drive source endpoint replacements')
        previous = previous[:start] + previous[end:]
    if (len(previous), hashlib.sha256(previous).hexdigest()) != AFTER:
        raise ValueError('Unexpected project drive source endpoint preimage')
    return previous


def before_separator_identity(path, raw):
    if path != PATH:
        return raw
    raw = before_foreign_drive_identity(path, raw)
    if (len(raw), hashlib.sha256(raw).hexdigest()) != AFTER:
        raise ValueError('Unexpected project separator source endpoint')
    if raw.count(NEW) != 2:
        raise ValueError('Unexpected project separator source endpoint replacements')
    previous = raw.replace(NEW, OLD)
    if (len(previous), hashlib.sha256(previous).hexdigest()) != BEFORE:
        raise ValueError('Unexpected project separator source endpoint preimage')
    return previous
