"""Security metadata transport must not mask policy decisions or real IO."""
from copy import deepcopy
import hashlib
from importlib import import_module
import json
import os
from pathlib import Path
import shutil
from types import SimpleNamespace

import pytest

from tests.py.project import test_project_tools_security as reference
from tests.py.project import security_path_capture as capture
from tests.py.project.observations import snapshot


NUMBERS = {*range(1, 85), 97, 98, *range(101, 107), 110, 111, *range(118, 126)}
ROWS = [row for row in reference.ROWS if int(row['id'].split('-')[1]) in NUMBERS]


def posix_metadata(actual):
    result = actual['result']
    classification = result['classification']
    if classification['absolute_path'].startswith('<sandbox>'):
        classification['absolute_path'] = classification['absolute_path'].replace('\\', '/')
    if isinstance(result['resolve'], str) and result['resolve'].startswith('<sandbox>'):
        result['resolve'] = result['resolve'].replace('\\', '/')
    return actual


@pytest.mark.parametrize('row', ROWS, ids=lambda row: row['id'])
def test_security_complete_assertion_with_posix_metadata(row, tmp_path, monkeypatch):
    genuine = reference.observe

    def observe(*args, **kwargs):
        return posix_metadata(genuine(*args, **kwargs))

    monkeypatch.setattr(reference, 'observe', observe)
    monkeypatch.setattr(reference, 'os', SimpleNamespace(sep='/'), raising=False)
    reference.test_project_security_corpus(row, tmp_path)


def sample(row=ROWS[0]):
    record = reference.load(row)
    return record, deepcopy(record['expected'])


def spell(actual, separator):
    result = actual['result']
    for owner, key in ((result['classification'], 'absolute_path'), (result, 'resolve')):
        if isinstance(owner[key], str) and owner[key].startswith('<sandbox>'):
            owner[key] = owner[key].replace('\\', '/').replace('/', separator)
    return actual


@pytest.mark.parametrize('row', ROWS, ids=lambda row: row['id'])
@pytest.mark.parametrize('source,target', [('/', '\\'), ('\\', '/'), ('/', '/'), ('\\', '\\')])
def test_literal_roundtrip_and_nonmutation(row, source, target):
    record, actual = sample(row)
    spell(actual, source)
    original = deepcopy((row, record, actual))
    result = capture.transport_security_metadata(row, record, actual,
        source_separator=source, target_separator=target)
    expected = spell(deepcopy(actual), target)
    assert result == expected
    restored = capture.transport_security_metadata(row, record, result,
        source_separator=target, target_separator=source)
    assert json.dumps(restored, sort_keys=True) == json.dumps(actual, sort_keys=True)
    assert (row, record, actual) == original
    result['result']['opaque'] = 'only result changes'
    assert (row, record, actual) == original


def test_opaque_paths_errors_and_resource_paths_are_untouched():
    row = next(row for row in ROWS if row['id'] == 'security-037-history-valid-00')
    record, actual = sample(row)
    opaque = '<sandbox>\\project\\opaque.gd'
    actual['result']['opaque'] = {'path': opaque, 'resource': 'res://src/public.gd'}
    actual['result']['classification']['opaque'] = opaque
    actual['result']['resolve']['message'] += opaque
    actual['result']['policy_read']['message'] += opaque
    result = capture.transport_security_metadata(row, record, actual,
        source_separator='\\', target_separator='/')
    result['result']['classification']['absolute_path'] = actual['result']['classification']['absolute_path']
    assert result == actual


@pytest.mark.parametrize('change', ['id', 'id-type', 'file', 'row-pin', 'group', 'input', 'answer', 'typed-input'])
def test_changed_identity_input_or_answer_is_rejected(change):
    row = deepcopy(ROWS[0])
    record, actual = sample(row)
    if change == 'id': row['id'] = 'security-unknown'
    if change == 'id-type': row['id'] = []
    if change == 'file': row['file'] = '../manifest.json'
    if change == 'row-pin': row['LF'] += 1
    if change == 'group': row['group'] = 'settings'
    if change == 'input': record['input']['path'] = 'res://outside.gd'
    if change == 'answer': record['expected']['result']['read'] = False
    if change == 'typed-input': record['input']['allow_addons'] = 0
    original = deepcopy((row, record, actual))
    with pytest.raises(ValueError):
        capture.transport_security_metadata(row, record, actual,
            source_separator='\\', target_separator='/')
    assert (row, record, actual) == original


@pytest.mark.parametrize('name', ['manifest.json', ROWS[0]['file']])
def test_changed_copied_disk_provenance_is_rejected(name, tmp_path, monkeypatch):
    row = ROWS[0]
    record, actual = sample(row)
    corpus = tmp_path / 'private-corpus'
    corpus.mkdir()
    for filename in ('manifest.json', row['file']):
        shutil.copyfile(capture.CORPUS / filename, corpus / filename)
    changed = corpus / name
    changed.write_bytes(changed.read_bytes() + b'\n')
    monkeypatch.setattr(capture, 'CORPUS', corpus)
    with pytest.raises(ValueError):
        capture.transport_security_metadata(row, record, actual,
            source_separator='\\', target_separator='/')


@pytest.mark.parametrize('row', [row for row in reference.ROWS if row not in ROWS], ids=lambda row: row['id'])
def test_other_security_inputs_are_not_transportable(row):
    record, actual = sample(row)
    with pytest.raises(ValueError):
        capture.transport_security_metadata(row, record, actual,
            source_separator='\\', target_separator='/')


@pytest.mark.parametrize('change', ['error', 'result', 'envelope', 'classification', 'read-type',
    'missing-class-path', 'class-root', 'class-suffix', 'class-relative', 'class-mixed',
    'missing-resolve', 'resolve-error', 'resolve-root', 'resolve-suffix', 'resolve-mixed'])
def test_unexpected_carriers_and_paths_fail_closed(change):
    row = ROWS[0]
    record, actual = sample(row)
    value = actual['result']
    if change == 'error': actual['result'] = {'error': 'OSError', 'message': 'failure'}
    if change == 'result': actual['result'] = []
    if change == 'envelope': actual['extra'] = True
    if change == 'classification': value['classification'] = []
    if change == 'read-type': value['read'] = 1
    if change == 'missing-class-path': del value['classification']['absolute_path']
    if change == 'class-root': value['classification']['absolute_path'] = '<sandbox>\\project-extra\\src\\public.gd'
    if change == 'class-suffix': value['classification']['absolute_path'] = '<sandbox>\\project\\src\\other.gd'
    if change == 'class-relative': value['classification']['absolute_path'] = 'project\\src\\public.gd'
    if change == 'class-mixed': value['classification']['absolute_path'] = '<sandbox>\\project/src/public.gd'
    if change == 'missing-resolve': del value['resolve']
    if change == 'resolve-error': value['resolve'] = {'error': 'ValueError', 'message': 'failed'}
    if change == 'resolve-root': value['resolve'] = '<sandbox>\\outside\\src\\public.gd'
    if change == 'resolve-suffix': value['resolve'] = '<sandbox>\\project\\src\\other.gd'
    if change == 'resolve-mixed': value['resolve'] = '<sandbox>\\project/src/public.gd'
    original = deepcopy(actual)
    with pytest.raises(ValueError):
        capture.transport_security_metadata(row, record, actual,
            source_separator='\\', target_separator='/')
    assert actual == original


@pytest.mark.parametrize('source,target', [('', '/'), ('/', '|'), (None, '/'), ('\\\\', '/')])
def test_unsupported_separators_fail_closed(source, target):
    row = ROWS[0]
    record, actual = sample(row)
    with pytest.raises(ValueError):
        capture.transport_security_metadata(row, record, actual,
            source_separator=source, target_separator=target)


@pytest.mark.parametrize('change', ['class-path-type', 'class-kind-type', 'class-flag-type',
    'missing-policy-read', 'history-resolve-type', 'history-error-type',
    'invalid-absolute', 'missing-class-error'])
def test_malformed_partial_slot_carriers_fail_closed(change):
    identifier = 'security-037-history-valid-00' if change.startswith('history-') else \
                 'security-098-empty' if change == 'invalid-absolute' else ROWS[0]['id']
    row = next(row for row in ROWS if row['id'] == identifier)
    record, actual = sample(row)
    value = actual['result']
    if change == 'class-path-type': value['classification']['path'] = []
    if change == 'class-kind-type': value['classification']['kind'] = 1
    if change == 'class-flag-type': value['classification']['in_project'] = 1
    if change == 'missing-policy-read': del value['policy_read']
    if change == 'history-resolve-type': value['resolve'] = '<sandbox>\\project'
    if change == 'history-error-type': value['resolve']['error'] = []
    if change == 'invalid-absolute': value['classification']['absolute_path'] = '<sandbox>\\project'
    if change == 'missing-class-error': del value['classification']['error']
    original = deepcopy(actual)
    with pytest.raises(ValueError):
        capture.transport_security_metadata(row, record, actual,
            source_separator='\\', target_separator='/')
    assert actual == original


@pytest.mark.parametrize('field', ['before', 'after', 'classification.path', 'classification.kind',
    'classification.in_project', 'classification.is_addon', 'classification.is_agent',
    'classification.is_history', 'classification.is_project_settings', 'classification.error',
    'classification.agent_root_valid', 'read', 'write', 'reference', 'policy_read.text',
    'policy_read.truncated', 'history.error', 'invalid.denial'])
def test_payload_corruption_still_fails_complete_assertion(field, tmp_path, monkeypatch):
    identifier = 'security-037-history-valid-00' if field == 'history.error' else \
                 'security-098-empty' if field == 'invalid.denial' else ROWS[0]['id']
    row = next(row for row in ROWS if row['id'] == identifier)
    genuine = reference.observe

    def corrupt(*args, **kwargs):
        actual = posix_metadata(genuine(*args, **kwargs))
        result = actual['result']
        if field in ('before', 'after'):
            actual[field]['files']['project/src/public.gd'] = 'corrupted'
        elif field == 'policy_read.text': result['policy_read'][0] = 'corrupted'
        elif field == 'policy_read.truncated': result['policy_read'][1] = True
        elif field == 'history.error': result['resolve']['message'] = 'corrupted'
        elif field == 'invalid.denial': result['read'] = True
        else:
            parts = field.split('.')
            owner = result['classification'] if len(parts) == 2 else result
            key = parts[-1]
            owner[key] = not owner[key] if type(owner[key]) is bool else 'corrupted'
        return actual

    monkeypatch.setattr(reference, 'observe', corrupt)
    monkeypatch.setattr(reference, 'os', SimpleNamespace(sep='/'))
    with pytest.raises(AssertionError):
        reference.test_project_security_corpus(row, tmp_path)


@pytest.mark.parametrize('row', ROWS, ids=lambda row: row['id'])
def test_real_host_path_identity_policy_and_no_effects(row, tmp_path, monkeypatch):
    operations = import_module('tests.py.project.operations')
    genuine = operations.run_operation
    seen = []

    def inspect(modules, case, root, sandbox):
        before = snapshot(sandbox)
        spelling = case['path']
        relative = (spelling[6:] if spelling.startswith('res://') else spelling).replace('\\', '/')
        try:
            measured = os.path.realpath(os.path.join(str(root), relative))
        except ValueError as error:
            measured = error
        result = genuine(modules, case, root, sandbox)
        seen.append((result, case, root, sandbox, before, measured, snapshot(sandbox)))
        return result

    monkeypatch.setattr(operations, 'run_operation', inspect)
    actual = reference.observe(reference.load(row)['input'], tmp_path / 'sandbox')
    assert len(seen) == 1, actual
    result, case, root, sandbox, before, measured, after = seen[0]
    classified = result['classification']
    invalid = not case['path'] or '\x00' in case['path']
    trusted = case.get('trust', 'valid') == 'valid'
    if invalid:
        assert classified['absolute_path'] == '' and classified['kind'] == 'invalid'
        assert not any(classified[key] for key in
            ('in_project', 'is_history', 'is_agent', 'is_addon', 'is_project_settings'))
        if '\x00' in case['path']: assert 'NUL' in classified['error']
        allowed, settings, history, target = False, False, False, None
    else:
        assert isinstance(measured, str) and classified['absolute_path'] == measured
        assert os.path.isabs(measured)
        target = Path(measured)
        canonical = os.path.relpath(measured, str(root)).replace(os.sep, '/')
        assert classified['path'] == ('res://' if canonical == '.' else 'res://' + canonical)
        if target.exists(): assert Path(classified['absolute_path']).samefile(target)
        else: assert not os.path.exists(classified['absolute_path'])
        history = canonical.casefold() == '.agent_history' or canonical.casefold().startswith('.agent_history/')
        settings = os.path.normcase(measured) == os.path.normcase(os.path.realpath(root / 'project.godot'))
        addon = canonical.casefold() == 'addons' or canonical.casefold().startswith('addons/')
        agent_root = os.path.normcase(os.path.realpath(root / 'Addons/RenamedWrapper/core'))
        identity = os.path.normcase(measured)
        agent = trusted and (identity == agent_root or identity.startswith(agent_root + os.sep))
        assert classified['in_project'] is True and classified['agent_root_valid'] is trusted
        for key, value in (('is_history', history), ('is_project_settings', settings),
                           ('is_addon', addon), ('is_agent', agent)):
            assert classified[key] is bool(value)
        assert classified['kind'] == ('history' if history else 'project_settings' if settings else
                                      'agent' if agent else 'addon' if addon else 'project')
        allowed = not history and (trusted and case.get('allow_self_edit', False) if agent else
                    trusted and case.get('allow_addons', False) if addon else True)
        if case.get('setup') == 'junction': assert (root / case['path'][6:]).samefile(target)
    assert result['read'] is bool(allowed) and result['reference'] is bool(allowed)
    assert result['write'] is bool(allowed and not settings)
    if history:
        assert isinstance(result['resolve'], ValueError)
    elif isinstance(measured, ValueError):
        assert '\x00' in case['path'] and isinstance(result['resolve'], ValueError)
        assert str(result['resolve']) == str(measured)
    else:
        assert result['resolve'] == measured and os.path.isabs(measured)
    if not allowed:
        assert isinstance(result['policy_read'], ValueError)
    elif not target.is_file():
        assert isinstance(result['policy_read'], FileNotFoundError)
    else:
        raw = target.read_bytes()
        key = os.path.relpath(target, sandbox).replace(os.sep, '/')
        assert hashlib.sha256(raw).hexdigest() == before['files'][key]
        assert result['policy_read'] == (target.read_text(encoding='utf-8-sig', errors='replace'), False)
        assert target.read_bytes() == raw
    assert after == before == snapshot(sandbox)
    assert actual['before'] == actual['after']


def test_registry_declares_every_metadata_slot_and_workflow_scope():
    assert len(ROWS) == len(capture.PATH_SUFFIXES) == 102
    assert set(capture.PATH_SUFFIXES) == {row['id'] for row in ROWS}
    assert len(capture.CLASSIFICATION_IDS) == 100 and len(capture.RESOLVE_IDS) == 89
    for row in ROWS:
        result = reference.load(row)['expected']['result']
        absolute = '<sandbox>\\' + capture.PATH_SUFFIXES[row['id']].replace('/', '\\')
        if row['id'] in capture.CLASSIFICATION_IDS: assert result['classification']['absolute_path'] == absolute
        else: assert result['classification']['absolute_path'] == ''
        if row['id'] in capture.RESOLVE_IDS: assert result['resolve'] == absolute
        else: assert isinstance(result['resolve'], dict)
    workflow = (Path(__file__).resolve().parents[3] / '.github/workflows/verification.yml').read_text()
    for filename in ('test_security_path_capture.py', 'test_project_tools_security.py'):
        assert '--test tests/py/project/' + filename in workflow
