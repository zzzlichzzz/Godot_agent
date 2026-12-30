"""A StringName may denote an indirect call, a bound method or plain data."""
from .test_core import _find


def test_argument_positions_and_static_binding_are_distinct():
    text = '''extends Node
func ping(): pass
func run(other):
    Callable(self, &"ping").call()
    other.call(&"ping")
    other.rpc_id(peer(1, 2), &"ping")
    other.callv(
        &"ping", [])
    other.call("different", &"ping")
    print(&"ping")
    other.call("ping" + suffix)
    other.emit_signal(&"ping")
    other.call_deferred("ping")
'''
    result = _find({'Hero.gd': text}, 'function', 'ping', 'res://Hero.gd:2')
    assert [(p['line'], p['link'], p['confidence']) for p in result['usages']] == [
        (2, 'declaration', 'proven'), (4, 'callable', 'proven'), (5, 'string', 'dynamic'),
        (6, 'string', 'dynamic'), (8, 'string', 'dynamic'), (13, 'string', 'dynamic')]
    assert [p['note'] for p in result['usages'][2:]] == [
        name + '() по имени' for name in ('call', 'rpc_id', 'callv', 'call_deferred')]
