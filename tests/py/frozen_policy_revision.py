"""Reverse exactly the reviewed frozen-policy binding; retain earlier source pins."""
import hashlib

PATH = 'python/runtime/bootstrap.py'
BEFORE = (11526, '90476c021f2b1e177b371a571d1c76f050beabfb0447091baded2ddf5cad18b5')
AFTER = (11604, '65c72de331dc23c96f8dcc9acfd64b89dc41757ad7ee108ff15b29905acd7407')
IMPORT = b'    from python.runtime.exe_binding import policy_agent_dir\n'
CURRENT = b'                        allow_self_edit=allow_self_edit, agent_dir=policy_agent_dir(AGENT_DIR))\n'
PREVIOUS = b'                        allow_self_edit=allow_self_edit, agent_dir=AGENT_DIR)\n'


def before_frozen_policy(path, raw):
    if path != PATH:
        return raw
    if (len(raw), hashlib.sha256(raw).hexdigest()) != AFTER:
        raise ValueError('Unreviewed frozen-policy source endpoint')
    if raw.count(IMPORT) != 1 or raw.count(CURRENT) != 1:
        raise ValueError('Frozen-policy binding is not the exact reviewed change')
    previous = raw.replace(IMPORT, b'').replace(CURRENT, PREVIOUS)
    if (len(previous), hashlib.sha256(previous).hexdigest()) != BEFORE:
        raise ValueError('Historical bootstrap preimage drifted')
    return previous
