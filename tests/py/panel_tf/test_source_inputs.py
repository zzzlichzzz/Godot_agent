"""D90 changes one input identity, never the accepted extraction goldens."""
from importlib import import_module
import json
from pathlib import Path
from types import SimpleNamespace
import pytest

ROOT=Path(__file__).resolve().parents[3]
PATH='editor/core/resource_publication_observer.gd'

def inputs():
    rows=json.loads((ROOT/'fixtures/corpus/scene_model/t1_script_facts/manifest.json').read_bytes())['script_facts']
    fact=next(row for row in rows if row['path']==PATH)
    current=import_module('tests.py.panel_tf.source_inputs').before_relative_observer((ROOT/PATH).read_bytes())
    return fact,(ROOT/'fixtures/corpus/scene_model/tf_observer_source/before.txt').read_bytes(),current

def test_d90_input_revision_keeps_original_fact_and_all_business_goldens():
    revise=import_module('tests.py.panel_tf.source_inputs').revised_fact
    fact,before,current=inputs();original=dict(fact);updated=revise(fact,before,current)
    assert fact==original and fact['bytes']==370 and updated['bytes']==409
    assert updated['sha256']=='4e61db341215fc73142098265e243fb12a996f5a35348b3fcaa77faf9ed90f47'
    assert {k:v for k,v in updated.items() if k not in ('bytes','sha256')}=={k:v for k,v in fact.items() if k not in ('bytes','sha256')}

@pytest.mark.parametrize('which',['before','current'])
def test_d90_input_revision_refuses_any_unproved_source_drift(which):
    revise=import_module('tests.py.panel_tf.source_inputs').revised_fact
    fact,before,current=inputs()
    with pytest.raises(ValueError):revise(fact,before+b'X' if which=='before' else before,current+b'X' if which=='current' else current)

def test_d90_input_revision_cannot_rebind_any_other_source():
    revise=import_module('tests.py.panel_tf.source_inputs').revised_fact
    fact,before,current=inputs()
    with pytest.raises(ValueError):revise(dict(fact,path='editor/native/agent_resource_executor.gd'),before,current)


@pytest.mark.parametrize('extra', [b'X', b'\n', b'# unrelated change\n'])
def test_relative_observer_transition_refuses_unreviewed_drift(extra):
    revise=import_module('tests.py.panel_tf.source_inputs').before_relative_observer
    with pytest.raises(ValueError):revise((ROOT/PATH).read_bytes()+extra)


def test_relative_observer_transition_preserves_every_other_byte():
    module=import_module('tests.py.panel_tf.source_inputs')
    current=(ROOT/PATH).read_bytes()
    previous=module.before_relative_observer(current)
    assert previous.replace(module.NEW,b'extends "../native/agent_resource_executor.gd"',1)==current
    assert previous!=current and len(current)==380


def test_collection_hook_checks_both_observer_revisions_without_changing_goldens():
    from tests import conftest as hook
    fact, _, _ = inputs()
    original = dict(fact)
    item = SimpleNamespace(path=ROOT/'tests/py/formats/test_scene_deps_facts.py',
        originalname='test_handlers_and_code_facts_differential_all_gd',
        callspec=SimpleNamespace(params={'fact': fact}))
    hook.pytest_collection_modifyitems([item])
    updated = item.callspec.params['fact']
    assert updated['bytes'] == 380
    assert updated['sha256'] == '0887035095ea1dc5dffb34636bcf3748020d6904bcfd5d8264b2308de64ee405'
    assert fact == original
    assert {k:v for k,v in updated.items() if k not in ('bytes','sha256')} == {
        k:v for k,v in original.items() if k not in ('bytes','sha256')}


def script_facts():
    base = ROOT/'fixtures/corpus/scene_model'
    return [fact for name in ('scene_deps', 't1_script_facts',
            'd122_script_facts', 'd134_script_facts', 'maintenance_script_facts')
        for fact in json.loads((base/name/'manifest.json').read_bytes())['script_facts']]


@pytest.mark.parametrize('fact', script_facts(), ids=lambda fact: fact['path'])
def test_collection_replays_every_source_identity_without_changing_extraction_goldens(fact):
    import copy
    import hashlib
    from tests import conftest as hook
    from tests.py.panel_tf.native_semantics import historical_source
    original = copy.deepcopy(fact)
    item = SimpleNamespace(path=ROOT/'tests/py/formats/test_scene_deps_facts.py',
        originalname='test_handlers_and_code_facts_differential_all_gd',
        callspec=SimpleNamespace(params={'fact': fact}))
    hook.pytest_collection_modifyitems([item])
    updated = item.callspec.params['fact']
    current = (ROOT/fact['path']).read_bytes()
    current_identity = (len(current), hashlib.sha256(current).hexdigest())
    # Replay the same input the differential test receives after collection.
    # Its byte identity selects the capture; the original facts stay frozen.
    raw = current if (updated['bytes'], updated['sha256']) == current_identity else historical_source(updated, current)
    assert (updated['bytes'], updated['sha256']) == (len(raw), hashlib.sha256(raw).hexdigest())
    assert fact == original
    assert {k:v for k,v in updated.items() if k not in ('bytes', 'sha256')} == {
        k:v for k,v in original.items() if k not in ('bytes', 'sha256')}


@pytest.mark.parametrize('field,value', [('bytes', 0), ('sha256', '0'*64),
                                      ('handlers', ['invented_handler'])])
def test_collection_refuses_rebound_maintenance_capture(field, value):
    import copy
    from tests import conftest as hook
    fact = copy.deepcopy(next(iter(hook.MAINTENANCE_SCRIPT_FACTS.values())))
    fact[field] = value
    item = SimpleNamespace(path=ROOT/'tests/py/formats/test_scene_deps_facts.py',
        originalname='test_handlers_and_code_facts_differential_all_gd',
        callspec=SimpleNamespace(params={'fact': fact}))
    with pytest.raises(AssertionError, match='Maintenance capture fact differs'):
        hook.pytest_collection_modifyitems([item])
