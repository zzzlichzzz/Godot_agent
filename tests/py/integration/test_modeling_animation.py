"""Bounded rigid clips are source data and target stable element IDs."""
from copy import deepcopy

import pytest

from python.kernel.errors import AppError
from python.modules.modeling.editor.app import ModelingCore


def clip():
    return {
        'id': 'button_press', 'name': 'Button press', 'kind': 'button_press',
        'duration_seconds': .2, 'loop': False,
        'tracks': [{'element_id': 'button', 'keys': [
            {'time': 0, 'translation_delta': [0, 0, 0], 'rotation_delta': [0, 0, 0, 1]},
            {'time': .08, 'translation_delta': [0, -.06, 0], 'rotation_delta': [0, 0, 0, 1]},
            {'time': .2, 'translation_delta': [0, 0, 0], 'rotation_delta': [0, 0, 0, 1]},
        ]}],
    }


def source(basis=None, locked=False):
    core = ModelingCore()
    document, _ = core.apply(core.new('animated-control'), [
        {'op': 'upgrade_schema', 'version': 6},
        {'op': 'add', 'id': 'button', 'type': 'cylinder', 'locked': False,
         'basis': basis or [1,0,0,0,1,0,0,0,1],
         'geometry': {'radius': .04, 'height': .03, 'segments': 12}},
        {'op': 'animation_clip_set', 'clip': clip()},
        *([{'op':'set','id':'button','changes':{'locked':True}}] if locked else []),
    ], 'make-press')
    return core, document


def test_schema_six_preserves_old_documents_and_round_trips_authored_rigid_clips():
    core = ModelingCore()
    legacy = core.new('legacy')
    before = deepcopy(legacy)
    upgraded, _ = core.apply(legacy, [{'op': 'upgrade_schema', 'version': 6}], 'upgrade-six')
    assert legacy == before and 'animations' not in legacy
    assert upgraded['schema_version'] == 6 and upgraded['animations'] == []

    core, document = source()
    assert core.parse(core.serialize(document)) == document
    result = core.read(document, 'animations', ids=['button'])
    assert result['revision'] == document['revision']
    assert result['items'] == [clip()]
    assert core.export_spec(document)['animations'] == [clip()]
    assert core.export_spec(document)['schema_version'] == 5


@pytest.mark.parametrize('change', [
    lambda value: value.update(duration_seconds=float('nan')),
    lambda value: value['tracks'][0]['keys'][1].update(rotation_delta=[0, 0, 0, 2]),
    lambda value: value['tracks'][0]['keys'][1].update(time=0),
    lambda value: value['tracks'][0].update(element_id='missing'),
    lambda value: value.update(tracks=[None]),
    lambda value: value.update(confirmed=True),
])
def test_invalid_clip_refuses_atomically(change):
    core = ModelingCore()
    seed = core.new('invalid-animation')
    document, _ = core.apply(seed, [
        {'op': 'upgrade_schema', 'version': 6},
        {'op': 'add', 'id': 'button', 'type': 'cylinder'},
    ], 'seed')
    bad = clip()
    change(bad)
    before = deepcopy(document)
    with pytest.raises(AppError):
        core.apply(document, [{'op': 'animation_clip_set', 'clip': bad}], 'bad-clip')
    assert document == before


def test_rigid_tracks_refuse_shear_and_locked_targets():
    core = ModelingCore()
    seed = core.new('sheared-animation')
    sheared, _ = core.apply(seed, [
        {'op': 'upgrade_schema', 'version': 6},
        {'op': 'add', 'id': 'button', 'type': 'box', 'basis': [1,0,0,.2,1,0,0,0,1]},
    ], 'shear')
    before = deepcopy(sheared)
    with pytest.raises(AppError):
        core.apply(sheared, [{'op': 'animation_clip_set', 'clip': clip()}], 'shear-clip')
    assert sheared == before

    locked_core, locked = source(locked=True)
    before = deepcopy(locked)
    with pytest.raises(AppError, match='locked'):
        locked_core.apply(locked, [{'op': 'animation_clip_set', 'clip': clip()}], 'locked-clip')
    assert locked == before


def test_rigid_tracks_refuse_scaled_or_sheared_ancestors_atomically():
    core = ModelingCore()
    seed = core.new('scaled-animation-parent')
    source, _ = core.apply(seed, [
        {'op': 'upgrade_schema', 'version': 6},
        {'op': 'add', 'id': 'arm', 'type': 'group', 'basis': [2,0,0,0,1,0,0,0,1]},
        {'op': 'add', 'id': 'button', 'type': 'box', 'parent': 'arm'},
    ], 'scaled-parent')
    before = deepcopy(source)
    with pytest.raises(AppError, match='orthonormal'):
        core.apply(source, [{'op': 'animation_clip_set', 'clip': clip()}], 'scaled-clip')
    assert source == before


def test_animation_scope_requires_explicit_field_and_cannot_target_private_parts():
    core, document = source()
    selected = core.context(document, ['button'], ['id', 'type', 'animations'])
    assert selected['animations'] == [clip()]
    updated = deepcopy(document)
    updated['animations'][0]['name'] = 'Forged'
    core.check_scope(document, updated, selected['ids'], selected['fields'])

    without_permission = core.context(document, ['button'], ['id', 'type'])
    with pytest.raises(AppError, match='scope'):
        core.check_scope(document, updated, without_permission['ids'], without_permission['fields'])

    with pytest.raises(AppError):
        core.context(document, ['button'], ['id', 'animations'])
