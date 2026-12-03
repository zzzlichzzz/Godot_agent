"""Pure publication envelope checks; real funnel cases live in integration/corpus."""
from python.modules.publication.files.service import build_publication, manifest


def test_construction_has_no_resources_or_write_authority():
    assert build_publication(None).__dict__=={}


def test_manifest_exposes_all_changes_but_not_private_preimages():
    record = dict(plan=dict(plan_id='plan_x',digest='digest',confirm_ttl=900,
        steps=[dict(op='mkdir',target='res://models')]),detail=dict(files={
            'res://models/a.txt':dict(action='replace',before_bytes=3,after_bytes=4,before_b64='b2xk')}))
    assert manifest(record)==dict(plan_id='plan_x',digest='digest',confirm_ttl=900,
        directories=['res://models'],files=[dict(path='res://models/a.txt',action='replace',before_bytes=3,after_bytes=4)])
