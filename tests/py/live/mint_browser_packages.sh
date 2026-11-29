#!/bin/sh
# Run only inside the disposable Mint 22.1 build image; /candidate is mounted read-only.
set -eu
test ! -x /usr/bin/chromium
export DEBIAN_FRONTEND=noninteractive
apt-get -q update
# Mint's build container starts with Ubuntu's newer base-files. Use the signed
# Xia desktop package for distro identity inside this disposable container.
apt-get -qy --no-remove --allow-downgrades install 'base-files=13ubuntu10mint22.1.0+xia'
apt-get -qy --no-install-recommends install pkexec polkitd dbus
. /etc/os-release
echo "Checking packaged helper on $PRETTY_NAME"
test "$ID:$VERSION_ID" = linuxmint:22.1
check_packages() {
    code=0
    runuser -u nobody -- /candidate --check-browser-deps || code=$?
    test "$code" -eq "$1"
}
# No HTTP server or authorization agent running; a check cannot install anything.
check_packages 21
test ! -x /usr/bin/chromium
mkdir -p /run/dbus
dbus-uuidgen --ensure
dbus-daemon --system --fork

# Reproduce the reported failure through the packaged HTTP service as a desktop user.
runuser -u nobody -- /usr/bin/python3 - <<'PY'
import json, os, subprocess, tempfile, time
from pathlib import Path
from urllib import error, request
with tempfile.TemporaryDirectory() as directory:
    root=Path(directory); project=root/'project'; state=root/'state'; project.mkdir()
    (project/'project.godot').write_text('config_version=5\n[application]\nconfig/name="MintProbe"\n')
    process=subprocess.Popen(['/candidate','--project',project,'--state',state], env=dict(os.environ,HOME=directory))
    endpoint=state/'http_endpoint.json'
    try:
        end=time.monotonic()+40
        while not endpoint.exists() and time.monotonic()<end and process.poll() is None: time.sleep(.1)
        port=json.loads(endpoint.read_bytes())['port']; token=(state/'godot_agent_token.txt').read_text().strip()
        def post(path,body):
            req=request.Request(f'http://127.0.0.1:{port}'+path, data=json.dumps(body).encode(),
                                headers={'X-Agent-Token':token,'Content-Type':'application/json'})
            try: response=request.urlopen(req,timeout=30)
            except error.HTTPError as exc: response=exc
            with response: return response.status,json.load(response)
        status,body=post('/chats/new',{'site_id':'qwen'}); assert status==503, status
        assert body.get('browser_setup')=={'id':'mint22','packages':'chromium'}, body.get('error')
        assert not Path('/usr/bin/chromium').exists()
        assert post('/server/shutdown',{})[0]==200
        assert process.wait(timeout=15)==0
    finally:
        if process.poll() is None: process.terminate();process.wait(timeout=10)
PY

# A non-admin without an authorization agent cannot install a package.
if runuser -u nobody -- /candidate --install-browser-deps mint22; then exit 1; fi
test ! -x /usr/bin/chromium
# Exercise the same pkexec → signed repository → version recheck as an authorized user.
/candidate --install-browser-deps mint22
/usr/bin/chromium --version
/usr/bin/chromedriver --version
check_packages 20
/candidate --install-browser-deps mint22
