"""Completed-draft cleanup ignores read timestamps, not foreign changes or WAL."""
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from python.substrate.store.modeling_drafts import ModelingDraftStore
from python.substrate.store.modeling_store import ModelingStore


def fixture(tmp_path):
    store = ModelingStore(tmp_path/'state', tmp_path/'project')
    drafts = ModelingDraftStore(store)
    with store.locked():
        drafts.save('old', None, dict(status='rejected', updated_at=0))
    return store, drafts


def watch_stat(monkeypatch, drafts, change):
    original = os.lstat
    target = drafts._path('old')
    seen = []

    def observed(path, *args, **kwargs):
        info = original(path, *args, **kwargs)
        if os.fspath(path) != target:
            return info
        fields = {name: getattr(info, name) for name in dir(info) if name.startswith('st_')}
        fields.setdefault('st_file_attributes', 0)
        fields.setdefault('st_reparse_tag', 0)
        if seen:
            change(fields)
        snapshot = SimpleNamespace(**fields)
        seen.append(snapshot)
        return snapshot

    monkeypatch.setattr(os, 'lstat', observed)
    return seen


def test_completed_draft_read_access_time_does_not_prevent_pruning(tmp_path, monkeypatch):
    store, drafts = fixture(tmp_path)

    def accessed(fields):
        fields['st_atime'] += 1
        fields['st_atime_ns'] += 1_000_000_000

    seen = watch_stat(monkeypatch, drafts, accessed)
    with store.locked():
        drafts.prune_completed(now=8*86400)
    assert len(seen) == 2
    assert seen[0].st_atime_ns != seen[1].st_atime_ns
    assert drafts.load('old') is None


@pytest.mark.parametrize('field', [
    'st_dev', 'st_ino', 'st_mode', 'st_nlink', 'st_uid', 'st_gid',
    'st_size', 'st_mtime_ns', 'st_ctime_ns',
    'st_file_attributes', 'st_reparse_tag'])
def test_completed_draft_identity_changes_refuse_pruning(tmp_path, monkeypatch, field):
    store, drafts = fixture(tmp_path)
    before = drafts.load('old')
    watch_stat(monkeypatch, drafts, lambda fields: fields.update({field: fields[field]+1}))
    with store.locked():
        drafts.prune_completed(now=8*86400)
    assert drafts.load('old') == before


def test_pruning_preserves_active_recent_and_pending_intent_drafts(tmp_path):
    store, drafts = fixture(tmp_path)
    payloads = dict(active=dict(status='draft', updated_at=0),
                    recent=dict(status='accepted', updated_at=8*86400),
                    pending=dict(status='accepted', updated_at=0))
    with store.locked():
        for name, payload in payloads.items():
            drafts.save(name, None, payload)
    intent = drafts._path('pending')[:-5]+'.intent'
    with open(intent, 'wb') as stream:
        stream.write(b'pending WAL must not be touched')
    before = {name: Path(drafts._path(name)).read_bytes() for name in payloads}
    with store.locked():
        drafts.prune_completed(now=8*86400)
    assert drafts.load('old') is None
    assert {name: Path(drafts._path(name)).read_bytes() for name in payloads} == before
    with open(intent, 'rb') as stream:
        assert stream.read() == b'pending WAL must not be touched'


def test_payload_changed_during_pruning_is_preserved(tmp_path, monkeypatch):
    store, drafts = fixture(tmp_path)
    original = drafts.load
    reads = []
    changed = dict(status='draft', updated_at=0, owner='later edit')

    def load(name):
        old = original(name)
        if name == 'old':
            reads.append(name)
            if len(reads) == 2:
                drafts.save(name, store.digest(old), changed)
                return original(name)
        return old

    monkeypatch.setattr(drafts, 'load', load)
    with store.locked():
        drafts.prune_completed(now=8*86400)
    assert original('old') == changed
