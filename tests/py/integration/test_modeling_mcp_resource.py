"""MCP planning may outlive a grant; resource metadata is not renewed authority."""
import pytest
from python.substrate.editor import modeling_mcp
from tests.py.integration.test_modeling_mcp import ai, connection, manual, permit, setup


def test_resource_reports_exact_remaining_lease_only_for_current_context(tmp_path,monkeypatch):
    agent,ports,identity,server,bridge=setup(tmp_path)
    try:
        scope=permit(agent,ports,server,identity)
        grant=ports['modeling_links'].load(bridge.connection_id)['grant']
        monkeypatch.setattr(modeling_mcp,'time',lambda:grant['expires_at']-.125)
        resource=connection(server)
        assert resource['scope']==scope
        assert resource['expires_at']==grant['expires_at']
        assert resource['remaining_seconds']==pytest.approx(.125)
        assert resource['remaining_commands']==8
        monkeypatch.setattr(modeling_mcp,'time',lambda:grant['expires_at'])
        expired=connection(server)
        assert expired['consent']=='expired'
        assert not {'scope','expires_at','remaining_seconds','remaining_commands'} & expired.keys()
    finally:
        bridge.close()


@pytest.mark.parametrize('state',['unapproved','refused','stale'])
def test_resource_never_exposes_lease_metadata_without_exact_approved_context(tmp_path,state):
    agent,ports,identity,server,bridge=setup(tmp_path)
    try:
        if state=='refused':
            permit(agent,ports,server,identity,approved=False)
        if state=='stale':
            permit(agent,ports,server,identity)
            manual(agent,ports,action='batch',identity=identity,expected_revision=0,
                   request_id='manual-change',operations=[dict(op='add',type='box',id='human')])
        resource=connection(server)
        assert not {'scope','expires_at','remaining_seconds','remaining_commands'} & resource.keys()
    finally:
        bridge.close()


def test_precomputed_client_batch_uses_late_scope_without_rebinding_old_draft(tmp_path):
    agent,ports,identity,server,bridge=setup(tmp_path)
    try:
        old=permit(agent,ports,server,identity)
        assert ai(server,old,'draft_create','old-create',expected_revision=0)['ok']
        operations=[dict(op='add',type='box',id='part')]
        # A separate native decision, not the resource read, authorizes this new cycle.
        permit(agent,ports,server,identity)
        resource=connection(server)
        current=resource['scope']
        assert current['draft_id']!=old['draft_id']
        assert resource['remaining_seconds']<=120
        before=ports['modeling_drafts'].load(old['draft_id'])
        denied=ai(server,old,'draft_batch','old-batch',expected_revision=0,operations=operations)
        assert not denied['ok']
        assert ports['modeling_drafts'].load(old['draft_id'])==before
        assert ai(server,current,'draft_create','create',expected_revision=0)['ok']
        changed=ai(server,current,'draft_batch','batch',expected_revision=0,operations=operations)
        assert changed['ok'],changed
        assert manual(agent,ports,action='state',identity=identity)['summary']['elements']==0
        offered=ai(server,current,'draft_offer','offer')
        assert offered['ok'] and offered['result']['state']=='APPLIED',offered
        assert manual(agent,ports,action='state',identity=identity)['summary']['elements']==1
    finally:
        bridge.close()
