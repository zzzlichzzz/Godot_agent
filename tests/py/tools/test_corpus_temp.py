"""Owned fixture cleanup retries transient Windows deletion, never test assertions."""
import pytest


@pytest.mark.parametrize('winerror', [32, 145])
def test_transient_windows_cleanup_is_bounded_and_really_retried(monkeypatch, winerror):
    from tools import corpus_temp
    calls, delays = [], []
    monkeypatch.setattr(corpus_temp.time, 'sleep', delays.append)
    def cleanup():
        calls.append(None)
        if len(calls) < 3:
            error = OSError('delete pending')
            error.winerror = winerror
            raise error
    corpus_temp.cleanup_with_retry(cleanup, platform='nt')
    assert len(calls) == 3 and delays == [0.05, 0.1]


@pytest.mark.parametrize('platform,winerror,count', [('nt', 145, 6), ('nt', 5, 1), ('posix', 145, 1)])
def test_cleanup_failure_is_never_ignored(monkeypatch, platform, winerror, count):
    from tools import corpus_temp
    calls = []
    monkeypatch.setattr(corpus_temp.time, 'sleep', lambda delay: None)
    error = OSError('persistent failure')
    error.winerror = winerror
    def cleanup():
        calls.append(None)
        raise error
    with pytest.raises(OSError) as captured:
        corpus_temp.cleanup_with_retry(cleanup, platform=platform)
    assert captured.value is error and len(calls) == count


def test_real_owned_corpus_directory_is_removed():
    from pathlib import Path
    from tools.corpus_temp import CorpusDirectory
    with CorpusDirectory(prefix='corpus-cleanup-test-') as work:
        folder = Path(work)
        (folder / 'raw.bin').write_bytes(b'\x00\xff\r\n')
    assert not folder.exists()


def test_modeling_ai_corpus_retries_delete_pending_and_removes_every_tree(monkeypatch, tmp_path):
    from pathlib import Path
    import tempfile
    from tools import corpus_temp, modeling_ai_replay
    attempts, delays = {}, []
    original_remove = corpus_temp.CorpusDirectory._rmtree
    original_retry = corpus_temp.cleanup_with_retry
    monkeypatch.setattr(tempfile, 'tempdir', str(tmp_path))
    monkeypatch.setattr(corpus_temp.time, 'sleep', delays.append)
    monkeypatch.setattr(corpus_temp, 'cleanup_with_retry',
                        lambda cleanup: original_retry(cleanup, platform='nt'))

    def remove(cls, name, *args, **kwargs):
        attempts[name] = attempts.get(name, 0) + 1
        if attempts[name] == 1:
            error = OSError('Windows directory still has delete-pending entries')
            error.winerror = 145
            raise error
        return original_remove(name, *args, **kwargs)

    monkeypatch.setattr(corpus_temp.CorpusDirectory, '_rmtree', classmethod(remove))
    folder = Path(__file__).resolve().parents[3] / 'fixtures/corpus/modeling/ai'
    result = modeling_ai_replay.replay(folder,
        lambda actual, expected, path: '' if actual == expected else repr(actual))
    assert result == (3, 3, [])
    assert len(attempts) == 3 and set(attempts.values()) == {2}
    assert delays == [0.05] * 3
    assert not any(Path(name).exists() for name in attempts)
