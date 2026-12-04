"""Opt-in real browser model, never API, intercepted HTML or synthetic responses."""
import os
from pathlib import Path
import pytest
from python.runtime.bootstrap import build_agent, default_ports
from python.substrate.assistant.interactive_gateway import InteractiveGateway
from python.substrate.assistant.native_bindings import NativeBindings
from python.substrate.llm.browser.sites import get_site
from tests.py.integration.test_graphics_publication import invoke


@pytest.mark.needs_live
def test_real_browser_staged_drawing_with_explicit_pixel_scope(tmp_path):
    site_id=os.environ.get('GODOT_AGENT_GRAPHICS_BROWSER_SITE','')
    if not site_id:
        pytest.skip('explicit ready browser site required; skipped is NOT browser acceptance')
    site=get_site(site_id); assert site, 'unknown explicit browser site'
    assert os.environ.get('GODOT_AGENT_CHROME_PATH'), 'explicit installed Chrome required'
    project=tmp_path/'project'; project.mkdir()
    (project/'project.godot').write_text('config_version=5\n',encoding='utf-8')
    state=tmp_path/'state'
    NativeBindings().register()
    gateway=InteractiveGateway(project,state,Path(__file__).resolve().parents[3])
    from python.substrate.llm.api import chat_store
    rec=chat_store.create_chat(str(gateway.storage_base),url=site['new_chat_url'],title='Synthetic Graphics browser acceptance',primed=False)
    rec=chat_store.update_chat(str(gateway.storage_base),rec['id'],kind='site',site_id=site_id)
    gateway._record=rec
    ports=default_ports(str(project),'browser-graphics',state_dir=str(state))
    ports['interactive_gateway']=gateway
    agent=build_agent(str(project),'browser-graphics',ports=ports)
    identity=invoke(agent,ports,action='new',request_id='new',chat_id=rec['id'],name='Synthetic browser drawing',width=4,height=4)['identity']
    context=invoke(agent,ports,action='ai_context',identity=identity)
    scope=dict(ticket_id='browser_acceptance',draft_id='browser_draft',context=context,transport='panel',recipient=gateway.graphics_recipient(rec['id']))
    try:
        with ports['graphics_ai_authority'].approve(scope):
            reply=agent.call('assistant_turn',dict(graphics=dict(ticket_id=scope['ticket_id']),
                text='Draw a synthetic 2x2 blue square at x1..2,y1..2 on this 4x4 canvas. Use one body ramp; preserve transparent border. Inspect every stage; no shadows/details are needed. Complete and offer.'))
        assert reply['ok'], {'kind':reply.get('kind'), 'message':'live browser drawing did not complete'}
        assert reply['result']['state']=='graphics_applied', 'real browser model did not finish the staged workflow'
        cp=ports['graphics_store'].load(identity['document_id'])
        assert len(cp['session']['undo'])==1 and len(cp['session']['document']['layers'])==6
        assert sorted(p.name for p in project.iterdir())==['project.godot']
    finally:
        gateway.close()
