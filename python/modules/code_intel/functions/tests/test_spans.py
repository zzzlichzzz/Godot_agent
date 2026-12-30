"""Function signatures, repeated names and strings use the original source coordinates."""
from ..domain import core


def test_nested_methods_and_continuations_with_a_dedented_string():
    text = '''class Outer:
    class Inner:
        static func show(
            n: int = 4
        ) -> String:
            var label = """test
func hidden(): pass
"""
            return label + str(
                n
            )
    func show(): pass
func show():
    return 1 + \\
2
func show(): pass
'''
    assert core.list_names(text) == ['show'] * 4
    found, missing = core.extract(text.replace('\n', '\r\n'), ['show', 'hidden'])
    assert missing == ['hidden']
    assert [(item['start_line'], item['end_line']) for item in found] == [(3, 11), (12, 12), (13, 15)]
    assert found[0]['snippet'] == '\n'.join(text.splitlines()[2:11])


def test_valid_inline_annotation_and_unicode_name():
    text = '@rpc("any_peer") func отправить(): pass\n'
    assert core.list_names(text) == ['отправить']
    assert core.extract(text, ['отправить'])[0][0]['snippet'] == text.rstrip()
