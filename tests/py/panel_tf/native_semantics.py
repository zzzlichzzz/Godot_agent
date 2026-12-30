"""Preserve old extraction acceptance and separately pinned current acceptance."""
import json
from pathlib import Path

from .source_inputs import PANEL_PENDING, PANEL_REPLIES, PANEL_REQUESTS, _before_revision, before_responsiveness


ROOT = Path(__file__).resolve().parents[3]
TRANSITIONS = json.loads((ROOT/
    'fixtures/corpus/scene_model/native_semantic_revision.json').read_bytes())['files']


def historical_source(fact, current):
    path = fact['path']
    # Preserve the last capture with the old Stop handlers. Earlier captures
    # still traverse every historical layer through before_responsiveness.
    intermediate = current
    for layer in (PANEL_PENDING, PANEL_REPLIES, PANEL_REQUESTS):
        if path in layer:
            intermediate = _before_revision(layer, path, intermediate)
            if [fact['bytes'], fact['sha256']] == layer[path]['before']:
                return intermediate
    current = before_responsiveness(fact['path'], current)
    spec = TRANSITIONS.get(fact['path'])
    if spec is None:
        return current
    if fact != spec['before']:
        raise ValueError('Historical semantic fact differs from original golden')
    revision = {fact['path']: {**spec, 'before': [spec['before'][key]
        for key in ('bytes', 'sha256')], 'after': [spec['after'][key]
        for key in ('bytes', 'sha256')]}}
    return _before_revision(revision, fact['path'], current)
