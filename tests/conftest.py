"""Explicit source-input revisions; preserve each manifest's capture boundary."""
import json
from pathlib import Path
from tools.checkout_fixtures import prepare as prepare_checkout_fixtures
from tests.py.panel_tf.native_semantics import TRANSITIONS, historical_source
from tests.py.panel_tf.source_inputs import (
    BUG_REGISTER_REVISIONS,D116_REVISIONS,D122_REVISIONS,PANEL_PATH,PATH,revised_bug_register_fact,
    D123_REVISIONS,revised_dock_fact,revised_d116_fact,revised_relative_observer_fact,revised_panel_fact,
    D124_TRANSCRIPT,revised_transcript_fact,
    D124_VISUAL,revised_workspace_fact,D126_CHAT,revised_chat_fact,SOURCE_REVISIONS,before_d128,RELEASE_0121,
    revised_entry_fact, RESPONSIVENESS, SERVER_LAUNCH, RELEASE_WORKFLOW, UPDATER, MCP_RELEASE, DIAGNOSTICS, CLASSDB, OVERLAY_TREE, CHAT_DOCK, INSTRUCTIONS, FILE_WALK, PANEL_REFACTOR, PANEL_REQUESTS, PANEL_REPLIES, PANEL_PENDING,
)

ROOT=Path(__file__).resolve().parents[1]
prepare_checkout_fixtures(ROOT)
MAINTENANCE_SCRIPT_FACTS={fact['path']:fact for fact in json.loads((
    ROOT/'fixtures/corpus/scene_model/maintenance_script_facts/manifest.json'
).read_bytes())['script_facts']}

def pytest_collection_modifyitems(items):
    target=ROOT/'tests/py/formats/test_scene_deps_facts.py';revised=0;revised_panel=0;revised_d116=0
    for item in items:
        if Path(item.path)!=target or getattr(item,'originalname',None)!='test_handlers_and_code_facts_differential_all_gd':continue
        fact=item.callspec.params['fact']
        path=fact['path']
        if path in MAINTENANCE_SCRIPT_FACTS:
            # These separately captured facts already include the older revisions.
            assert fact==MAINTENANCE_SCRIPT_FACTS[path],'Maintenance capture fact differs from its frozen manifest'
            continue
        raw=(ROOT/path).read_bytes()
        current=before_d128(path,raw)
        if fact['path']==PATH:
            before=(ROOT/'fixtures/corpus/scene_model/tf_observer_source/before.txt').read_bytes()
            item.callspec.params['fact']=revised_relative_observer_fact(fact,before,current);revised+=1
        elif fact['path']==PANEL_PATH:
            item.callspec.params['fact']=revised_panel_fact(fact,current);revised_panel+=1
        elif fact['path'] in D126_CHAT:
            item.callspec.params['fact']=revised_chat_fact(fact,current)
        elif fact['path'] in D124_VISUAL:
            item.callspec.params['fact']=revised_workspace_fact(fact,current)
        elif fact['path'] in D116_REVISIONS:
            item.callspec.params['fact']=revised_d116_fact(fact,current);revised_d116+=1
        elif fact['path'] in D123_REVISIONS:
            item.callspec.params['fact']=revised_dock_fact(fact,current)
        elif fact['path']=='editor/native/agent_entry.gd':
            item.callspec.params['fact']=revised_entry_fact(fact,current)
        elif fact['path'] in BUG_REGISTER_REVISIONS:
            item.callspec.params['fact']=revised_bug_register_fact(fact,current)
        elif fact['path']==D124_TRANSCRIPT:
            item.callspec.params['fact']=revised_transcript_fact(fact,current)
        elif fact['path'] in D122_REVISIONS:
            item.callspec.params['fact']=revised_bug_register_fact(fact,current,D122_REVISIONS)
        for revisions in SOURCE_REVISIONS:
            # Preserve the former acceptance input. The outer responsiveness
            # proof is reversed by historical_source; new semantics have their
            # own independent manifest, not a replacement of these goldens.
            if revisions is RELEASE_WORKFLOW and path not in PANEL_REFACTOR:
                continue
            if any(revisions is outer for outer in (RESPONSIVENESS, SERVER_LAUNCH, UPDATER,
                                                      MCP_RELEASE, DIAGNOSTICS, CLASSDB, OVERLAY_TREE, CHAT_DOCK,
                                                      RELEASE_0121, INSTRUCTIONS, FILE_WALK, PANEL_REQUESTS, PANEL_REPLIES, PANEL_PENDING)):
                continue
            if path in revisions:
                prior=item.callspec.params['fact']
                assert [prior['bytes'],prior['sha256']]==revisions[path]['before']
                size,sha=revisions[path]['after'];item.callspec.params['fact']=dict(prior,bytes=size,sha256=sha)
        if path in TRANSITIONS:
            historical_source(fact,raw)
            item.callspec.params['fact']=fact
    assert revised<=1,'D90 observer input must not be duplicated'
    assert revised_panel<=1,'D112 panel input must not be duplicated'
    assert revised_d116<=len(D116_REVISIONS),'D116 panel/locale inputs must not be duplicated'
