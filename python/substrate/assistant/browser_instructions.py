"""Choose the instruction prefix for a verified provider conversation."""
from hashlib import sha256


def digest(text):
    return sha256(text.encode()).hexdigest()


def prefix(system, record, target, verified, local):
    current = digest(system)
    if local == (record.get('url'), current): return ''
    if not (verified and target and record.get('primed') and record.get('prompt_url', target) == target):
        return system
    delivered = record.get('prompt_hash')
    if delivered == current: return ''
    # An additive protocol update need not replay the entire prompt. Prove that
    # removing exactly this one capability reconstructs the previously sent bytes.
    before, header, rest = system.partition('\nREAD actions (arguments):\n')
    for line in rest.splitlines(keepends=True) if header else ():
        if not line.startswith('- '): break
        if digest(before + header + rest.replace(line, '', 1)) == delivered:
            return 'Additional READ action (arguments):\n' + line.rstrip()
    return system
