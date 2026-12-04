"""Real child MCP stdio -> native exact-client pixel consent -> installed HTTP state."""
import json
import time
import pytest
from tests.py.integration.test_graphics_stdio import Stdio
from tests.py.integration.test_graphics_turn import actions
from tests.py.live.test_modeling_native_roundtrip import run_native_roundtrip


def wait_json(path, timeout=40):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        if path.is_file():
            try:return json.loads(path.read_text('utf-8'))
            except (ValueError,OSError):pass
        time.sleep(.05)
    raise AssertionError('Native MCP rendezvous did not complete: '+path.name)


@pytest.mark.needs_live
def test_actual_stdio_native_pixel_consent_and_single_history_entry(tmp_path):
    def interact(project,state):
        client=Stdio(project,state/'rebuild_state',tmp_path/'mcp.log')
        try:
            client.rpc('initialize',clientInfo=dict(name='Native staged graphics acceptance',version='1'))
            resource=client.resource()
            assert resource['consent']=='not_requested' and 'scope' not in resource
            (project/'mcp_client.json').write_text(json.dumps(dict(connection_id=resource['connection_id'])),encoding='utf-8')
            selected=wait_json(project/'native-approved.json')
            scope=client.resource()['scope']
            assert scope['context']['identity']==selected['identity']
            for command in actions(selected['identity']):
                args=dict(command);tool=args.pop('action')
                if tool=='graphics_ai':
                    args['draft_id']=scope['draft_id']
                    if 'expected_revision' in args: args['expected_revision']+=scope['context']['revision']
                answer=client.rpc('tools/call',name=tool,arguments=args)
                assert not answer.get('isError'),(args.get('command'),answer)
            assert client.resource()['consent']=='applied'
            (project/'mcp_done.json').write_text('{}',encoding='utf-8')
            wait_json(project/'native-verified.json')
        finally:client.close()
    run_native_roundtrip(tmp_path,'ai_roundtrip','GRAPHICS_AI_NATIVE_STDIO_OK',
        scenario_directory='graphics',editor_plugin=True,interaction=interact)
    evidence=wait_json(tmp_path/'project/native-verified.json')
    assert evidence['one_undo'] and evidence['manual_preserved'] and evidence['native_consent']
