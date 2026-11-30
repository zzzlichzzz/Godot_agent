"""Fixed-origin GitHub release adapter. No credentials or arbitrary URLs."""
import json
import platform
import urllib.request
from .update_store import atomic

API = 'https://api.github.com/repos/zzzlichzzz/Godot_agent/releases/latest'


class ReleaseRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        from urllib.parse import urlsplit
        value = urlsplit(newurl)
        if value.scheme != 'https' or value.port not in (None, 443) or value.username or value.password or value.hostname not in (
                'api.github.com', 'github.com', 'release-assets.githubusercontent.com', 'objects.githubusercontent.com'):
            raise ValueError('Untrusted release redirect')
        return super().redirect_request(request, fp, code, msg, headers, newurl)


def open_release(request, timeout):
    return urllib.request.build_opener(ReleaseRedirect()).open(request, timeout=timeout)


def current_platform():
    if platform.machine().lower() not in ('amd64', 'x86_64'):
        raise ValueError('Only x86-64 releases supported')
    value = {'Windows': 'windows-x86_64', 'Linux': 'linux-x86_64'}.get(platform.system())
    if not value:
        raise ValueError('Unsupported release platform')
    return value


def latest(policy):
    request = urllib.request.Request(API, headers={'User-Agent': 'Godot-Agent-Updater', 'Accept': 'application/vnd.github+json'})
    with open_release(request, timeout=20) as response:
        body = response.read(2_000_001)
    if len(body) > 2_000_000:
        raise ValueError('Release metadata too large')
    return policy.asset(json.loads(body, object_pairs_hook=policy.unique), current_platform())


def download(info, target, policy):
    # Only a selection returned by the fixed-origin release validator is accepted.
    release = {'tag_name': info['tag'], 'assets': [{'name': info['download_url'].rsplit('/', 1)[-1],
        'browser_download_url': info['download_url'], 'digest': 'sha256:' + info['sha256']}]}
    checked = policy.asset(release, current_platform())
    request = urllib.request.Request(checked['download_url'], headers={'User-Agent': 'Godot-Agent-Updater'})
    with open_release(request, timeout=120) as response:
        # GitHub redirects assets to its HTTPS release storage; never HTTP/local.
        from urllib.parse import urlsplit
        final = urlsplit(response.url)
        if final.scheme != 'https' or final.hostname not in ('github.com', 'release-assets.githubusercontent.com', 'objects.githubusercontent.com'):
            raise ValueError('Untrusted asset redirect')
        body = response.read(400_000_001)
    if len(body) > 400_000_000:
        raise ValueError('Release archive too large')
    atomic(target, body)
