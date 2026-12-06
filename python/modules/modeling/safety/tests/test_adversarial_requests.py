"""Public-port refusals validate bounded declarations before hashing interiors."""
import hashlib
import json
import sys
import pytest
from ..api import ModelSafety
from .. import domain
from .support import box, core, document, hinge


def nested_json():
    # Preserve the full JSON-shaped input without a version-dependent decoder
    # depth limit or any change to the process recursion limit.
    value = 0
    for _ in range(16385):
        value = [value]
    return value


def test_nested_fixture_preserves_depth_and_recursion_limit():
    limit = sys.getrecursionlimit()
    value, depth = nested_json(), 0
    while isinstance(value, list):
        assert len(value) == 1
        value, depth = value[0], depth + 1
    assert type(value) is int and value == 0 and depth == 16385
    assert sys.getrecursionlimit() == limit


class NoMeshes:
    def __init__(self, real):
        self.real = real

    def __getattr__(self, name):
        return getattr(self.real, name)

    def meshes(self, *args, **kwargs):
        raise AssertionError('unsupported request reached geometry allocation')


def assert_refusal(report, code):
    assert report['qualification'] == 'unverified'
    assert report['coverage']['complete'] is False
    assert report['renderer_evidence'] == 'not_attested'
    assert report['request_digest'] is None
    assert report['reasons'] == [dict(code=code)]
    assert len(json.dumps(report, sort_keys=True, separators=(',', ':')).encode()) <= 4096


def test_deep_valid_json_motion_returns_bounded_refusal_without_recursion_limit_change():
    port, doc, limit = core(), document(box('a')), sys.getrecursionlimit()
    before = port.serialize(doc)
    try:
        report = ModelSafety().qualify(port, doc, motions=nested_json(),
            budgets={'max_report_bytes': 4096})
    except RecursionError as exc:
        # Do not copy the encoder's thousands of exception notes into evidence.
        raise AssertionError('API leaked RecursionError: '+str(exc)) from None
    assert_refusal(report, 'unsupported_motion')
    assert report['document_valid'] is True
    assert report['source_digest'] == hashlib.sha256(before).hexdigest()
    assert port.serialize(doc) == before and sys.getrecursionlimit() == limit


@pytest.mark.parametrize('location', ['entry', 'group', 'axis', 'min_deg', 'max_deg', 'extra'])
def test_nested_motion_fields_are_not_walked_by_the_request_serializer(monkeypatch, location):
    row = hinge()[0]
    motions = [nested_json()] if location == 'entry' else [dict(row, **{location: nested_json()})]
    def forbidden(value):
        raise AssertionError('malformed declaration reached request hashing')
    monkeypatch.setattr(domain, 'stable', forbidden)
    port, doc = core(), document(dict(op='add', id='hinge', type='group'), box('a', parent='hinge'))
    before = port.serialize(doc)
    report = ModelSafety().qualify(NoMeshes(port), doc, motions=motions)
    assert_refusal(report, 'unsupported_motion')
    assert report['document_valid'] is True and port.serialize(doc) == before


@pytest.mark.parametrize('field,value', [
    ('group', None), ('group', False), ('group', 1), ('group', ''),
    ('group', 'absent'), ('group', 'a'), ('group', 'g'*32768),
    ('axis', None), ('axis', False), ('axis', 1), ('axis', 'X'), ('axis', 'x'*32768),
    ('min_deg', False), ('min_deg', '0'), ('min_deg', None),
    ('min_deg', float('nan')), ('min_deg', float('inf')), ('min_deg', 10**1000),
    ('max_deg', float('-inf')), ('max_deg', -10**1000), ('max_deg', 361),
    ('min_deg', 91),
], ids=[
    'null-group', 'bool-group', 'int-group', 'empty-group', 'missing-group', 'nongroup', 'long-group',
    'null-axis', 'bool-axis', 'int-axis', 'uppercase-axis', 'long-axis',
    'bool-angle', 'string-angle', 'null-angle', 'nan-angle', 'inf-angle', 'huge-min',
    'negative-inf-angle', 'huge-max', 'outside-range', 'reversed-range',
])
def test_invalid_motion_scalars_refuse_before_hashing_or_meshing(monkeypatch, field, value):
    def forbidden(request):
        raise AssertionError('invalid scalar reached request hashing')
    monkeypatch.setattr(domain, 'stable', forbidden)
    doc = document(dict(op='add', id='hinge', type='group'), box('a', parent='hinge'))
    report = ModelSafety().qualify(NoMeshes(core()), doc, motions=[dict(hinge()[0], **{field: value})])
    assert_refusal(report, 'unsupported_motion')


@pytest.mark.parametrize('location', ['root-budget', 'budget-value', 'unknown-budget', 'profile', 'profile-object'])
def test_nested_budgets_and_profiles_do_not_inflate_reports_or_touch_meshes(location):
    value = nested_json()
    request = {
        'root-budget': dict(budgets=value),
        'budget-value': dict(budgets={'max_pairs': value}),
        'unknown-budget': dict(budgets={'unknown': value}),
        'profile': dict(profile=value),
        'profile-object': dict(profile={'unknown': value}),
    }[location]
    report = ModelSafety().qualify(NoMeshes(core()), document(box('a')), **request)
    assert_refusal(report, 'invalid_budgets' if 'budget' in location else 'unknown_profile')
    assert report['document_valid'] is (None if 'budget' in location else True)


@pytest.mark.parametrize('error', [RecursionError, TypeError, ValueError, OverflowError])
def test_request_serialization_failure_remains_a_typed_bounded_refusal(monkeypatch, error):
    def fail(request):
        raise error('untrusted payload must not enter the report')
    monkeypatch.setattr(domain, 'stable', fail)
    report = ModelSafety().qualify(NoMeshes(core()), document(box('a')))
    assert_refusal(report, 'unsupported_motion')


@pytest.mark.parametrize('moving', [False, True])
def test_valid_request_digest_retains_original_scalar_encoding_and_is_deterministic(moving):
    port = core()
    doc = document(dict(op='add', id='hinge', type='group'), box('a', [.5, 0, 0], parent='hinge'))
    before = port.serialize(doc)
    motions = [dict(max_deg=90.0, group='hinge', min_deg=-0.0, axis='z')] if moving else []
    source_digest = hashlib.sha256(before).hexdigest()
    request = dict(source=source_digest, profile='godot463_compatibility_v1', motions=motions)
    expected = hashlib.sha256(json.dumps(request, sort_keys=True, separators=(',', ':'),
        ensure_ascii=True, allow_nan=False).encode()).hexdigest()
    first = ModelSafety().qualify(port, doc, motions=motions)
    second = ModelSafety().qualify(port, doc, motions=tuple(motions))
    assert first == second and first['qualification'] == 'qualified'
    assert first['source_digest'] == source_digest and first['request_digest'] == expected
    assert first['renderer_evidence'] == 'not_attested' and port.serialize(doc) == before
