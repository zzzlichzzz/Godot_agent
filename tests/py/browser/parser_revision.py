"""Explicit source-provenance extension; all original observations remain frozen."""
from copy import deepcopy
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
MANIFEST = json.loads((ROOT / 'fixtures/corpus/browser/runtime/manifest.json').read_bytes())
ORIGINALS = {entry['id']: entry for entry in MANIFEST['cases']}
# Reviewed 9020c20 behavior: raw DOM provenance must survive action extraction.
# These literals come from the frozen DOM inputs, never runtime.observe().
SOURCES = {
    'kimi-dom-0': 'Ответ\n===DONE===',
    'kimi-dom-2': 'Ответ\n```agent_action\n{"action":"done"}\n```\n===DONE===',
}


def current_expected(entry):
    expected = deepcopy(entry['expected'])
    if entry['id'] in SOURCES:
        if entry != ORIGINALS[entry['id']]:
            raise ValueError('Original Kimi acceptance case was changed')
        if set(expected['answer']) != {'text', 'actionRaw'}:
            raise ValueError('Original Kimi answer shape was changed')
        expected['answer']['source'] = SOURCES[entry['id']]
    return expected
