"""Exact outer release proofs; retain every historical source and corpus pin."""
import hashlib


SCENE = 'python/substrate/editing/scene_actions.py'
TRANSACTION = 'python/substrate/editing/transaction_actions.py'
OVERLAY = 'editor/core/structural_overlay.gd'
REVISIONS = {
    SCENE: {
        'before': [17866, '428e6d98a8d81badb65981e5fe8c50541800102b6a892da79d53287375025f1c'],
        'after': [20224, '669a6581226b3a4d10712c222ddfa8d16bff19f3809f84dfeb0c63b110a8398a'],
        'before_commit': '463b162ae58a97d3f99a9e78e99b40c853489750',
        'reverse': [
            [13, 15, 'from project_tools import _resolve_safe_path, can_write_project_path\n'],
            [95, 118, ''],
            [122, 123, '    if kind not in _SCALAR_TYPES and kind not in _VARIANT_ARITY:\n'],
            [142, 146, ''],
            [179, 183, ''],
            [184, 185, '                "property": prop, "value": normalize_variant(raw["value"])}\n'],
            [264, 268, ''],
        ],
    },
    TRANSACTION: {
        'before': [20130, '0ce3f0146530451f010af50105aa6dfcd74ef4660a7955894342e40ed1f4c112'],
        'after': [20306, 'd9006d2b0a567983d43e3e684131cd4301927466dfabcdddfe26c97331d49150'],
        'before_commit': 'b1b971180b050b2f17d82b176927ce427086478e',
        'reverse': [
            [14, 14, '\n'],
            [63, 64, 'def _canonical(project_root, value, allow_addons,\n'
                      '               allow_self_edit=False, addon_dir=None):\n'],
            [66, 68, '        raise TransactionError("Некорректный или запрещённый путь: %s" % path)\n'],
            [77, 79, '        raise TransactionError("project.godot изменяется только через edit_project_settings")\n'],
        ],
    },
    OVERLAY: {
        'before': [3342, '2cda5ad218375e6c7bec6d4d75f19df3abfc20098dee6678ba114ba10d0f45f5'],
        'after': [3606, '2fb2f0c581bcf0a3b4603b38354a3e95e220abda01ab02a0a5be5771448e3cc2'],
        'before_commit': 'e5f5584f54d03db1bbf66ae3fdbb6ff1f1cee46f',
        'reverse': [[35, 39, '']],
    },
}


def before_0121(path, raw):
    if path not in REVISIONS:
        return raw
    spec = REVISIONS[path]
    if [len(raw), hashlib.sha256(raw).hexdigest()] != spec['after']:
        raise ValueError('Unreviewed release source endpoint: ' + path)
    lines = raw.decode('utf-8').splitlines(keepends=True)
    for start, end, previous in reversed(spec['reverse']):
        lines[start:end] = [previous]
    previous = ''.join(lines).encode('utf-8')
    if [len(previous), hashlib.sha256(previous).hexdigest()] != spec['before']:
        raise ValueError('Historical release source preimage drifted: ' + path)
    return previous
