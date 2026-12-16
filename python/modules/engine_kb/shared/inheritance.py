"""C.11 by specification: pure inheritance/member rules from gd_api_cache."""

# Old ClassDB exports lost METHOD_FLAG_VARARG and retained only the fixed
# prefix. Match the declaring class AND its old pair, never a derived override.
_LEGACY_VARARGS = {
    'Object': {'call': 1, 'call_deferred': 1, 'emit_signal': 1},
    'Node': {'rpc': 1, 'rpc_id': 2, 'call_thread_safe': 1, 'call_deferred_thread_group': 1},
    'SceneTree': {'call_group': 2, 'call_group_flags': 3},
    'ClassDB': {'class_call_static': 2},
    'EditorUndoRedoManager': {'add_do_method': 2, 'add_undo_method': 2},
    'GDScript': {'new': 0}, 'CSharpScript': {'new': 0}, 'JavaScriptBridge': {'create_object': 1},
    'TreeItem': {'call_recursive': 1}, 'AwaitTweener': {'_signal_callback': 0},
    'GDScriptFunctionState': {'_signal_callback': 0},
}


def _arity(owner, method, pair):
    if isinstance(pair, (list, tuple)) and len(pair) == 2:
        low, high = pair
        if type(low) is int and low >= 0 and (high == 2147483647 or
                low == high == _LEGACY_VARARGS.get(owner, {}).get(method)):
            return [low, -1]
    return pair


def resolve_chain(classes, class_name, max_depth=30):
    """Nearest first; stop at missing/falsy record, cycle or depth budget."""
    chain, seen = [], set()
    current = class_name
    while current and current not in seen and len(chain) < max_depth:
        info = classes.get(current)
        if not info:
            break
        seen.add(current)
        chain.append(current)
        current = info.get('inherits') or None
    return chain


def collect_members(classes, chain):
    """Nearest method wins; properties/signals are independent unions."""
    methods, properties, signals = {}, set(), set()
    for name in chain:
        info = classes.get(name) or {}
        for method, arity in (info.get('methods') or {}).items():
            methods.setdefault(method, _arity(name, method, arity))
        properties.update(info.get('properties') or [])
        signals.update(info.get('signals') or [])
    return methods, properties, signals


def collect_signatures(classes, chain):
    """Only str/str entries; nearest signature wins, including empty string."""
    signatures = {}
    for name in chain:
        info = classes.get(name) or {}
        for method, signature in (info.get('signatures') or {}).items():
            if isinstance(method, str) and isinstance(signature, str):
                signatures.setdefault(method, signature)
    return signatures
