"""Preserve old extraction acceptance and separately pinned current acceptance."""
import json
from pathlib import Path

from .source_inputs import _before_revision, before_responsiveness, before_development_modeling


ROOT = Path(__file__).resolve().parents[3]
TRANSITIONS = json.loads((ROOT/
    'fixtures/corpus/scene_model/native_semantic_revision.json').read_bytes())['files']


def historical_source(fact, current):
    current = before_responsiveness(fact['path'], current)
    current = before_development_modeling(fact['path'], current)
    spec = TRANSITIONS.get(fact['path'])
    if spec is None:
        return current
    if fact != spec['before']:
        raise ValueError('Historical semantic fact differs from original golden')
    revision = {fact['path']: {**spec, 'before': [spec['before'][key]
        for key in ('bytes', 'sha256')], 'after': [spec['after'][key]
        for key in ('bytes', 'sha256')]}}
    return _before_revision(revision, fact['path'], current)
