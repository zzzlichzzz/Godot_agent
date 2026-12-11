"""Fixed-origin GitHub release adapter. No credentials or arbitrary URLs."""
import json
import hashlib
import http.client
import os
import platform
import time
import urllib.request
import uuid
from .update_store import ordinary

API = 'https://api.github.com/repos/zzzlichzzz/Godot_agent/releases/latest'


class ReleaseHTTPSConnection(http.client.HTTPSConnection):
    def putheader(self, header, *values):
        # Some HTTPS intermediaries stall release responses on forced close.
        # urllib still closes each one-shot connection in do_open/response.close.
        if header.lower() == 'connection' and values == ('close',):
            return
        return super().putheader(header, *values)


class ReleaseHTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, request):
        return self.do_open(ReleaseHTTPSConnection, request, context=self._context)


class ReleaseRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        from urllib.parse import urlsplit
        value = urlsplit(newurl)
        if value.scheme != 'https' or value.port not in (None, 443) or value.username or value.password or value.hostname not in (
                'api.github.com', 'github.com', 'release-assets.githubusercontent.com', 'objects.githubusercontent.com'):
            raise ValueError('Untrusted release redirect')
        return super().redirect_request(request, fp, code, msg, headers, newurl)


def open_release(request, timeout):
    return urllib.request.build_opener(ReleaseHTTPSHandler(), ReleaseRedirect()).open(request, timeout=timeout)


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


def download(info, target, policy, progress=None):
    # Only a selection returned by the fixed-origin release validator is accepted.
    release = {'tag_name': info['tag'], 'assets': [{'name': info['download_url'].rsplit('/', 1)[-1],
        'browser_download_url': info['download_url'], 'digest': 'sha256:' + info['sha256']}]}
    checked = policy.asset(release, current_platform())
    request = urllib.request.Request(checked['download_url'], headers={'User-Agent': 'Godot-Agent-Updater'})
    ordinary(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(target.name + '.' + uuid.uuid4().hex + '.download-tmp')
    deadline = time.monotonic() + 900
    try:
        with open_release(request, timeout=20) as response:
            from urllib.parse import urlsplit
            final = urlsplit(response.url)
            if (final.scheme != 'https' or final.port not in (None, 443) or final.username or final.password
                    or final.hostname not in ('github.com', 'release-assets.githubusercontent.com', 'objects.githubusercontent.com')):
                raise ValueError('Untrusted asset redirect')
            length = getattr(response, 'headers', {}).get('Content-Length')
            total = int(length) if length is not None else 0
            if total < 0 or total > 400_000_000:
                raise ValueError('Release archive too large')
            received, checksum = 0, hashlib.sha256()
            read = getattr(response, 'read1', response.read)
            if progress:
                progress(0, total)
            with open(ordinary(temp), 'xb') as stream:
                os.chmod(temp, 0o600)
                while True:
                    if time.monotonic() > deadline:
                        raise TimeoutError('Release download deadline exceeded')
                    chunk = read(256 * 1024)
                    if not chunk:
                        break
                    received += len(chunk)
                    if received > 400_000_000 or total and received > total:
                        raise ValueError('Release archive too large')
                    checksum.update(chunk)
                    stream.write(chunk)
                    if progress:
                        progress(received, total)
                if total and received != total:
                    raise ValueError('Incomplete release download')
                if checksum.hexdigest() != checked['sha256']:
                    raise ValueError('Release archive checksum mismatch')
                stream.flush()
                os.fsync(stream.fileno())
            ordinary(target)
            os.replace(temp, target)
    finally:
        temp.unlink(missing_ok=True)
