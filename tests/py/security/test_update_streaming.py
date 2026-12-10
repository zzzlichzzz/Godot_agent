"""Only measured bytes advance progress; failed downloads never publish an archive."""
import hashlib
import io

import pytest

from python.formats import addon_release
from python.substrate.deployment import releases


def response(monkeypatch, data, headers=None):
    class Stream(io.BytesIO):
        url = 'https://release-assets.githubusercontent.com/asset'

        def read1(self, size):
            return self.read(size)

    stream = Stream(data)
    stream.headers = headers or {}
    monkeypatch.setattr(releases, 'open_release', lambda *a, **kw: stream)
    monkeypatch.setattr(releases, 'current_platform', lambda: 'windows-x86_64')
    return stream


def info(data):
    return dict(tag='v0.10.4', download_url='https://github.com/zzzlichzzz/Godot_agent/releases/download/v0.10.4/godot-agent-v0.10.4-windows-x86_64.zip',
                sha256=hashlib.sha256(data).hexdigest())


def test_download_reports_received_bytes_before_atomic_publication(monkeypatch, tmp_path):
    data = b'x' * 700000
    response(monkeypatch, data, {'Content-Length': str(len(data))})
    target = tmp_path / 'release.zip'
    events = []

    def progress(current, total):
        assert not target.exists()
        events.append((current, total))

    releases.download(info(data), target, addon_release, progress=progress)
    assert target.read_bytes() == data
    assert events[0] == (0, len(data)) and events[-1] == (len(data), len(data))
    assert len(events) > 2 and all(a[0] < b[0] for a, b in zip(events, events[1:]))
    assert list(tmp_path.iterdir()) == [target]


@pytest.mark.parametrize('failure', ['hash', 'short', 'large', 'timeout'])
def test_bad_download_preserves_previous_archive(monkeypatch, tmp_path, failure):
    data = b'bounded bytes'
    stream = response(monkeypatch, data, {'Content-Length': str(400000001 if failure == 'large' else len(data) + (failure == 'short'))})
    if failure == 'timeout':
        stream.read = lambda *_: (_ for _ in ()).throw(TimeoutError('idle'))
    target = tmp_path / 'release.zip'
    target.write_bytes(b'previous verified archive')
    selected = info(b'other' if failure == 'hash' else data)
    with pytest.raises((ValueError, TimeoutError)):
        releases.download(selected, target, addon_release, progress=lambda *_: None)
    assert target.read_bytes() == b'previous verified archive'
    assert list(tmp_path.iterdir()) == [target]


def test_unknown_length_is_not_a_fabricated_percentage(monkeypatch, tmp_path):
    data = b'unknown length'
    response(monkeypatch, data)
    events = []
    releases.download(info(data), tmp_path / 'release.zip', addon_release,
                      progress=lambda current, total: events.append((current, total)))
    assert events == [(0, 0), (len(data), 0)]


def test_download_observes_deadline_between_available_reads(monkeypatch, tmp_path):
    data = b'x' * 700000
    stream = response(monkeypatch, data)
    original = stream.read1
    reads = []

    def available(size):
        reads.append(size)
        return original(size)

    stream.read1 = available
    times = iter([0, 1, 901])
    monkeypatch.setattr(releases.time, 'monotonic', lambda: next(times))
    with pytest.raises(TimeoutError, match='deadline'):
        releases.download(info(data), tmp_path / 'release.zip', addon_release)
    assert reads == [256 * 1024] and not list(tmp_path.iterdir())
