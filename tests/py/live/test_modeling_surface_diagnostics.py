"""Actual packaged MCP and Godot/native HTTP, with fixed scripted test operations."""
import json
import os
import time

import pytest
from tests.py.integration.test_graphics_stdio import Stdio
from tests.py.live.test_modeling_native_roundtrip import run_native_roundtrip


def wait_for(path):
    deadline=time.monotonic()+35
    while not path.exists() and time.monotonic()<deadline:
        time.sleep(.1)
    assert path.exists(),f'Native test rendezvous missing: {path.name}'


def exchange(project,state):
    wait_for(project/'native-ready.marker')
    client=Stdio(project,state/'rebuild_state',project.parent/'surface-mcp.log',
                 os.environ['GODOT_AGENT_TEST_SERVER_EXE'])
    try:
        client.rpc('initialize',clientInfo=dict(name='Scripted native diagnostic test',version='1'))

        def connection():
            reply=client.rpc('resources/read',uri='godot-agent://modeling/connection')
            return json.loads(reply['contents'][0]['text'])

        pending=connection()
        assert 'scope' not in pending
        (project/'mcp-connection.marker').write_text(pending['connection_id'],encoding='utf-8')
        deadline=time.monotonic()+30
        approved=connection()
        while 'scope' not in approved and time.monotonic()<deadline:
            time.sleep(.1)
            approved=connection()
        assert approved['consent']=='approved',approved
        scope=approved['scope']

        def command(name,**extra):
            reply=client.rpc('tools/call',name='modeling_ai',arguments=dict(command=name,
                identity=scope['context']['identity'],draft_id=scope['draft_id'],request_id=name,**extra))
            answer=json.loads(reply['content'][0]['text'])
            assert answer['ok'],answer
            return answer['result']

        command('draft_create',expected_revision=0)
        batch=command('draft_batch',expected_revision=0,operations=[
            dict(op='add',type='box',id=id,name='Part '+id) for id in ('a','b')])
        diagnosed=command('draft_diagnostics')
        for result in (batch,diagnosed):
            issue=result['diagnostics']['issues'][0]
            assert result['diagnostics']['valid'] is True
            assert issue['code']=='coplanar_surface_overlap' and issue['repair_applied'] is False
            assert {issue['element_id'],issue['other_element_id']}=={'a','b'}
            assert issue['face']==issue['other_face']=='left/-X'
            assert issue['face_space']=='element' and issue['coordinate_space']=='world'
            assert issue['normal']==[-1,0,0] and issue['overlap_area']==pytest.approx(.5)
        (project/'mcp-batch.marker').touch()
        wait_for(project/'native-draft-checked.marker')
        offered=command('draft_offer')
        assert offered['state']=='APPLIED'
        assert offered['diagnostics']['issues']==batch['diagnostics']['issues']
        (project/'mcp-offer.marker').touch()
        wait_for(project/'native-done.marker')
    finally:
        client.close()


@pytest.mark.needs_live
def test_packaged_coplanar_feedback_native_draft_inspection_and_one_undo(tmp_path):
    run_native_roundtrip(tmp_path,'surface_diagnostics','MODELING_SURFACE_DIAGNOSTICS_NATIVE_OK',
                         interaction=exchange)
    assert not (tmp_path/'project/models').exists(),'Diagnostic must not publish files'
