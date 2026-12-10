"""Exercise the real download adapter, including its request construction."""
import hashlib
import io

import pytest

from python.formats import addon_release as policy
from python.substrate.deployment import releases


def selection(platform, body):
    name = f'godot-agent-v0.8.1-{platform}.zip'
    return policy.asset({'tag_name': 'v0.8.1', 'assets': [{
        'name': name, 'browser_download_url':
        f'https://github.com/zzzlichzzz/Godot_agent/releases/download/v0.8.1/{name}',
        'digest': 'sha256:' + hashlib.sha256(body).hexdigest()}]}, platform)


@pytest.mark.parametrize('platform', policy.PLATFORMS)
def test_validated_asset_download_preserves_bytes(tmp_path, monkeypatch, platform):
    body = b'release archive bytes\x00\r\n'
    info = selection(platform, body)
    response = io.BytesIO(body)
    response.url = 'https://release-assets.githubusercontent.com/verified/package.zip'
    requests = []
    def open_checked(request, timeout):
        requests.append((request.full_url, timeout))
        return response
    monkeypatch.setattr(releases, 'current_platform', lambda: platform)
    monkeypatch.setattr(releases, 'open_release', open_checked)
    target = tmp_path / 'release.zip'
    releases.download(info, target, policy)
    assert target.read_bytes() == body
    assert requests == [(info['download_url'], 20)]  # bounded idle wait; streaming has a separate total deadline


def test_untrusted_final_asset_origin_never_writes_archive(tmp_path, monkeypatch):
    platform = 'windows-x86_64'
    response = io.BytesIO(b'untrusted')
    response.url = 'http://127.0.0.1/private.zip'
    monkeypatch.setattr(releases, 'current_platform', lambda: platform)
    monkeypatch.setattr(releases, 'open_release', lambda *args, **kwargs: response)
    target = tmp_path / 'release.zip'
    with pytest.raises(ValueError, match='Untrusted asset redirect'):
        releases.download(selection(platform, b'untrusted'), target, policy)
    assert not target.exists()
