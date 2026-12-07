"""Additive ownership does not widen scope, net masks, paths or source authority."""
import copy
import json
import pytest
from tests.py.integration.test_graphics_ai import call
from tests.py.integration.test_graphics_silhouette_expand import drawing6, seed, view, disk_bytes, EXPAND


@pytest.mark.parametrize('invisible,local,accepted', [
    (False, False, False), (False, True, False), (True, False, True), (True, True, False),
])
def test_permanent_rendered_and_local_private_masks_keep_their_existing_meanings(tmp_path, invisible, local, accepted):
    with drawing6(tmp_path) as (agent, ports, identity):
        frozen = dict(editable_runs=[[1, 1, 2]], feedback='Synthetic bounded correction only')
        revision = seed(agent, identity, edit=frozen)['revision']
        view(agent, identity, 'before')
        before = copy.deepcopy(ports['graphics_drafts'].load('draft_test')); original = disk_bytes(ports, identity)
        at = [5, 5, 5] if invisible else [3, 3, 3]
        optional = dict(query=dict(editable_runs=[[1, 1, 2]])) if local else {}
        reply = call(agent, identity, 'draft_batch', 'expand', expected_revision=revision, ok=accepted,
                     operations=[dict(EXPAND, runs=[at])], **optional)
        if accepted:
            assert reply['last_effect']['visual_changed_pixels'] == 0
            assert reply['last_effect']['draft_changed_pixels'] == 2
            assert reply['last_effect']['region_changed_pixels'] == 1
            after = ports['graphics_drafts'].load('draft_test')
            assert after['workflow']['edit'] == before['workflow']['edit']
            assert reply['edit']['protected_pixels_unchanged'] and reply['edit']['changed_pixels'] == 2
            compared = view(agent, identity, 'after', compare_to_revision=revision)['comparison']
            assert compared['visual_changed_pixels'] == 0 and compared['region_changed_pixels'] == 1
            assert compared['region_changed_bounds'] == [5, 5, 6, 6]
            assert compared['region_changed_runs'] == [[5, 5, 5]]
            assert after['workflow']['regions']['a'] == [7, 35]
            assert disk_bytes(ports, identity)[1] == original[1]
        else:
            assert reply['kind'] == 'denied'
            assert reply['details']['reason'] == ('local_edit_escaped' if invisible else 'protected_pixels_changed')
            assert reply['details']['atomic'] and reply['details']['draft_unchanged']
            assert reply['details']['current_revision'] == revision
            assert ports['graphics_drafts'].load('draft_test') == before and disk_bytes(ports, identity) == original


@pytest.mark.parametrize('return_owner', [False, True])
def test_local_guard_counts_same_color_ownership_and_only_net_changes(tmp_path, return_owner):
    with drawing6(tmp_path) as (agent, ports, identity):
        revision = seed(agent, identity)['revision']; original = disk_bytes(ports, identity)
        operations = [EXPAND, dict(op='region_transfer', from_role='a', to_role='b', runs=[[1, 1, 1]])]
        if return_owner: operations.append(dict(op='region_transfer', from_role='b', to_role='a', runs=[[1, 1, 1]]))
        answer = call(agent, identity, 'draft_batch', 'net', expected_revision=revision, operations=operations,
                      query=dict(editable_runs=[[3, 3, 3]]), ok=return_owner)
        if return_owner:
            assert answer['last_effect']['visual_changed_pixels'] == answer['last_effect']['region_changed_pixels'] == 1
            assert answer['last_effect']['draft_changed_pixels'] == 2
            saved = ports['graphics_drafts'].load('draft_test')['workflow']
            assert saved['regions'] == {'a': [7, 21], 'b': [8]}
        else:
            assert answer['kind'] == 'denied' and answer['details']['reason'] == 'local_edit_escaped'
            assert answer['details']['draft_unchanged'] and answer['details']['atomic']
            assert disk_bytes(ports, identity) == original


@pytest.mark.parametrize('operation', [
    dict(EXPAND, role='PRIVATE_ROLE_DO_NOT_ECHO'), dict(EXPAND, role=['PRIVATE_ROLE_DO_NOT_ECHO']),
    dict(EXPAND, role={'path': 'PRIVATE_PATH_DO_NOT_ECHO'}),
    dict(EXPAND, path='PRIVATE_PATH_DO_NOT_ECHO'), dict(EXPAND, layer='layer_1'),
    dict(EXPAND, source_layer='layer_1'), dict(EXPAND, color=[1, 2, 3, 255]),
    {'op': 'silhouette_expand', 'runs': [[3, 3, 3]]}, {'op': 'silhouette_expand', 'role': 'a'},
])
def test_no_role_path_source_selector_or_extra_fields_are_authority_or_echoed(tmp_path, operation):
    with drawing6(tmp_path) as (agent, ports, identity):
        revision = seed(agent, identity)['revision']; original = disk_bytes(ports, identity)
        failed = call(agent, identity, 'draft_batch', 'invalid', expected_revision=revision,
                      operations=[EXPAND, operation], ok=False)
        assert failed['kind'] == 'invalid_input' and 'PRIVATE_' not in json.dumps(failed)
        assert disk_bytes(ports, identity) == original


def test_expansion_requires_the_existing_approved_recipient_and_scope(tmp_path):
    with drawing6(tmp_path) as (agent, ports, identity):
        revision = seed(agent, identity)['revision']; before = disk_bytes(ports, identity)
    failed = call(agent, identity, 'draft_batch', 'no-authority', expected_revision=revision,
                  operations=[EXPAND], ok=False)
    assert failed['kind'] in ('unavailable', 'denied') and disk_bytes(ports, identity) == before


def test_narrowed_local_mask_inside_permanent_mask_accepts_only_the_valid_addition(tmp_path):
    with drawing6(tmp_path) as (agent, ports, identity):
        frozen = dict(editable_runs=[[1, 1, 2], [3, 3, 3]], feedback='Frozen synthetic cells')
        revision = seed(agent, identity, edit=frozen)['revision']
        before = copy.deepcopy(ports['graphics_drafts'].load('draft_test')); original = disk_bytes(ports, identity)
        reply = call(agent, identity, 'draft_batch', 'narrow', expected_revision=revision, operations=[EXPAND],
                     query=dict(editable_runs=[[3, 3, 3]]))
        local = reply['last_effect']['local_edit']
        assert local == dict(editable_pixels=1, protected_pixels=35, protected_pixels_unchanged=True,
                             protected_draft_pixels_unchanged=True, protected_ownership_unchanged=True)
        assert reply['edit']['changed_pixels'] == 3 and reply['edit']['protected_pixels_unchanged']
        assert ports['graphics_drafts'].load('draft_test')['workflow']['edit'] == before['workflow']['edit']
        assert disk_bytes(ports, identity)[1] == original[1]


def test_local_mask_alone_rejects_late_visible_escape_and_keeps_saved_bytes(tmp_path):
    with drawing6(tmp_path) as (agent, ports, identity):
        revision = seed(agent, identity)['revision']; before = disk_bytes(ports, identity)
        failed = call(agent, identity, 'draft_batch', 'local-late', expected_revision=revision, ok=False,
                      operations=[EXPAND, dict(EXPAND, runs=[[4, 4, 4]])], query=dict(editable_runs=[[3, 3, 3]]))
        assert failed['kind'] == 'denied'
        assert failed['details'] == dict(reason='local_edit_escaped', outside_count=1,
            outside_bounds=[4, 4, 5, 5], outside_sample=[[4, 4]], sample_truncated=False,
            atomic=True, current_revision=revision, draft_unchanged=True)
        assert disk_bytes(ports, identity) == before


def test_guide_distinguishes_addition_relocation_and_existing_material_ownership():
    from python.modules.graphics.editor.skill import call as skill
    tools = skill(dict(command='load', section='tools'))['content']
    review = skill(dict(command='load', section='review'))['content']
    for phrase in ('silhouette_expand', '1-256 strict inclusive in-bounds', 'it may still be unassigned',
                   'silhouette_expand_occupied', 'silhouette_move', 'region_transfer', 'region_changed_pixels',
                   'not relocation', 'source erasure', 'Later phases still require deliberate draft_back'):
        assert phrase in tools
    for phrase in ('Expansion adds coverage', 'relocation moves coverage', 'material transfer changes existing ownership'):
        assert phrase in review
