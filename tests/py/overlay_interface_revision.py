"""Reverse only ADR-0113's explicit pure-analyzer composition binding."""
import hashlib

PATH = 'python/runtime/bootstrap.py'
BEFORE = (11604, '65c72de331dc23c96f8dcc9acfd64b89dc41757ad7ee108ff15b29905acd7407')
AFTER = (11716, 'f1a4799c0c0af3765ad10e7cfbd01a65b4e0252dd975cb4fc566b7fa2eeeb4c6')
IMPORT = b'    from python.formats.gdscript.overlay_interface import project_interface\n'
CURRENT = b'engine_overlay=EngineOverlay(project_root, state, AGENT_DIR, script_interface=project_interface)'
PREVIOUS = b'engine_overlay=EngineOverlay(project_root, state, AGENT_DIR)'


def before_overlay_interface(path, raw):
    if path != PATH:
        return raw
    if (len(raw), hashlib.sha256(raw).hexdigest()) != AFTER:
        raise ValueError('Unreviewed overlay-interface source endpoint')
    if raw.count(IMPORT) != 1 or raw.count(CURRENT) != 1:
        raise ValueError('Overlay interface is not the exact reviewed binding')
    previous = raw.replace(IMPORT, b'').replace(CURRENT, PREVIOUS)
    if (len(previous), hashlib.sha256(previous).hexdigest()) != BEFORE:
        raise ValueError('Historical bootstrap preimage drifted')
    return previous
