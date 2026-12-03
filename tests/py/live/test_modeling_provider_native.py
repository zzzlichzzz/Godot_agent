"""Opt-in genuine configured provider via production native consent and /chat loop."""
import json
import os
from pathlib import Path

import pytest
from tests.py.live.test_modeling_native_roundtrip import run_native_roundtrip
from tests.py.live.modeling_provider_config import xingchi_settings


@pytest.mark.needs_live
def test_real_configured_provider_native_chest(tmp_path):
    if os.environ.get('GODOT_AGENT_MODELING_LIVE_PROVIDER')!='1':
        pytest.skip('requires explicit real-provider opt-in; skip is not acceptance')
    source=Path(os.environ['APPDATA'])/'Godot_agent'/'api_keys.json'
    original=source.read_bytes()
    settings=json.loads(original)
    # Copy only the explicitly configured default and its credentials to owned external state.
    scoped={key:settings[key] for key in ('version','proxy','dns') if key in settings}
    config=os.environ.get('GODOT_AGENT_MODELING_OPENCODE_CONFIG')
    if config:
        scoped.update(xingchi_settings(config))
    else:
        provider=os.environ.get('GODOT_AGENT_MODELING_PROVIDER') or settings['defaults']['provider']
        assert provider in settings['providers'],'only an already configured provider may be selected'
        defaults=(settings['defaults'] if provider==settings['defaults']['provider'] else
                  dict(provider=provider,model=settings['providers'][provider].get('model','')))
        assert provider and defaults['model']
        scoped.update(defaults=defaults,providers={provider:settings['providers'][provider]})
    try:
        run_native_roundtrip(tmp_path,'provider_roundtrip','MODELING_NATIVE_REAL_PROVIDER_OK',provider_config=scoped)
        evidence=json.loads((tmp_path/'provider-evidence.json').read_text('utf-8'))
        assert evidence['accepted'] and evidence['undo_empty']
        assert evidence['parts']>=8 and evidence['images_sent'] is False
        assert max(abs(a-b) for a,b in zip(evidence['size'],[1.2,.8,.8]))<=.001
        assert abs(evidence['min_y'])<=.001
    finally:
        # Owned test credential copy must not become a long-lived artifact.
        private=tmp_path/'state'/'api_config'/'api_keys.json'
        if private.is_file(): private.unlink()
        assert source.read_bytes()==original,'global provider settings must remain byte-identical'
