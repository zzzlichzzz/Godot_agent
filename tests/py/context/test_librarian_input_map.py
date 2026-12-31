from tests.py.context.ask_composition import isolated_activation


def input_lines(project, query):
    with isolated_activation():
        from python.substrate.llm import runtime_bindings
        runtime_bindings.register()
        from python.substrate.context.librarian import _input_map_lines
        return _input_map_lines(str(project), query)


def test_input_map_is_shown_only_for_control_queries(tmp_path):
    (tmp_path / 'project.godot').write_text(
        '[application]\nconfig/name="Map"\n[input]\n'
        'jump={"deadzone":0.2,"events":[]}\ninteract={"deadzone":0.2,"events":[]}\n',
        encoding='utf-8')
    lines = input_lines(tmp_path, 'jump input')
    assert lines[0].startswith('INPUT MAP')
    assert lines[1:] == ['- jump', '- interact']
    assert input_lines(tmp_path, 'health') == []


def test_missing_input_section_is_reported_as_empty_and_missing_file_is_unavailable(tmp_path):
    project = tmp_path / 'project.godot'
    project.write_text('[application]\nconfig/name="Map"\n', encoding='utf-8')
    lines = input_lines(tmp_path, 'input actions')
    assert len(lines) == 2 and 'no user-defined actions' in lines[1]
    project.unlink()
    assert input_lines(tmp_path, 'input actions') == []
