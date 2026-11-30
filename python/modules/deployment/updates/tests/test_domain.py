"""Pure release corpus and strict identities; no adapter imports."""
import json
from pathlib import Path
import pytest
from python.formats import addon_release as domain


def test_independent_path_corpus():
    root = Path(__file__).resolve().parents[5]
    corpus = json.loads((root / 'fixtures/corpus/deployment/updates/paths.json').read_text())
    for value in corpus['accepted']:
        assert domain.relative(value) == value
    for value in corpus['rejected']:
        with pytest.raises(ValueError):
            domain.relative(value)


def test_stable_versions_only_and_digest_identity():
    assert domain.version('v0.8.0') > domain.version('0.1.0')
    for value in ('latest', 'v1.0.0-rc1', '1.0', '../1.0.0'):
        with pytest.raises(ValueError):
            domain.version(value)
    assert domain.digest({'a': 1, 'b': 2}) == domain.digest({'b': 2, 'a': 1})
