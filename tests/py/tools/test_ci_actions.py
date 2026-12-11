"""Supported Node 24 actions keep the native evidence ZIP contract."""
from collections import Counter
from pathlib import Path
import re

import pytest

ROOT = Path(__file__).resolve().parents[3]
ACTIONS = {'actions/checkout': 'v7.0.1', 'actions/setup-python': 'v7.1.0',
           'actions/upload-artifact': 'v7.0.2'}


def check_actions(source, counts):
    uses = re.findall(r'^\s*- uses: (actions/[\w-]+)@([^\s#]+)\s*$', source, re.MULTILINE)
    assert Counter(action for action, _ in uses) == counts
    assert all(ACTIONS[action] == version for action, version in uses)
    assert 'FORCE_JAVASCRIPT_ACTIONS_TO_NODE' not in source
    assert 'ACTIONS_ALLOW_USE_UNSECURE_NODE_VERSION' not in source
    for block in source.split('      - uses: actions/upload-artifact@')[1:]:
        upload = re.split(r'\n(?:  \S|      - )', block, maxsplit=1)[0]
        assert re.search(r'^\s+archive: true\s*$', upload, re.MULTILINE)


@pytest.mark.parametrize('name,count', [('verification.yml', 2), ('linux-server.yml', 1)])
def test_workflows_use_explicit_supported_node24_actions(name, count):
    source = (ROOT/'.github/workflows'/name).read_text('utf-8')
    counts = Counter({'actions/checkout': count, 'actions/setup-python': count,
                      'actions/upload-artifact': 2})
    check_actions(source, counts)


@pytest.mark.parametrize('old,new', [
    ('actions/checkout@v7.0.1', 'actions/checkout@v4'),
    ('actions/setup-python@v7.1.0', 'actions/setup-python@v5'),
    ('actions/upload-artifact@v7.0.2', 'actions/upload-artifact@v4'),
    ('          archive: true\n', ''),
    ('          archive: true', '          archive: false'),
])
def test_action_contract_rejects_deprecated_runtime_and_changed_artifact_format(old, new):
    source = (ROOT/'.github/workflows/verification.yml').read_text('utf-8')
    assert old in source
    counts = Counter({'actions/checkout': 2, 'actions/setup-python': 2,
                      'actions/upload-artifact': 2})
    check_actions(source, counts)
    with pytest.raises(AssertionError):
        check_actions(source.replace(old, new, 1), counts)


@pytest.mark.parametrize('override', ['FORCE_JAVASCRIPT_ACTIONS_TO_NODE24',
                                    'ACTIONS_ALLOW_USE_UNSECURE_NODE_VERSION'])
def test_runtime_override_is_not_a_substitute_for_supported_actions(override):
    source = (ROOT/'.github/workflows/verification.yml').read_text('utf-8')
    counts = Counter({'actions/checkout': 2, 'actions/setup-python': 2,
                      'actions/upload-artifact': 2})
    check_actions(source, counts)
    with pytest.raises(AssertionError):
        check_actions(source+'\nenv:\n  '+override+': true\n', counts)


@pytest.mark.parametrize('mutation', ['missing', 'repeated'])
def test_both_evidence_and_candidate_uploads_are_required(mutation):
    source = (ROOT/'.github/workflows/verification.yml').read_text('utf-8')
    counts = Counter({'actions/checkout': 2, 'actions/setup-python': 2,
                      'actions/upload-artifact': 2})
    check_actions(source, counts)
    site = '      - uses: actions/upload-artifact@v7.0.2\n'
    changed = source.replace(site, '', 1) if mutation == 'missing' else source+site
    with pytest.raises(AssertionError):
        check_actions(changed, counts)
