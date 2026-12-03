"""Byte-checked inverse of the two reviewed path-separator corrections."""
import hashlib


PATH = 'python/substrate/project/project_tools.py'
BEFORE = (102471, '79e9b035bd211f4a44623573d64f88f5bf47a049725c18dc90d985f47c6a7877')
AFTER = (102513, 'bf56de3b5f0e94a94b5b129bfed991c4d5445b4da118c241ff1ff12022163295')
OLD = b"    rel = godot_path[len('res://'):] if godot_path.startswith('res://') else godot_path\r\n"
NEW = b"    rel = (godot_path[len('res://'):] if godot_path.startswith('res://') else godot_path).replace('\\\\', '/')\r\n"


def before_separator_identity(path, raw):
    if path != PATH:
        return raw
    if (len(raw), hashlib.sha256(raw).hexdigest()) != AFTER:
        raise ValueError('Unexpected project separator source endpoint')
    if raw.count(NEW) != 2:
        raise ValueError('Unexpected project separator source endpoint replacements')
    previous = raw.replace(NEW, OLD)
    if (len(previous), hashlib.sha256(previous).hexdigest()) != BEFORE:
        raise ValueError('Unexpected project separator source endpoint preimage')
    return previous
