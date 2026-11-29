"""Desktop-only distro package selection. The HTTP browser path can report, never install."""
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess

CHROME = 'GODOT_AGENT_CHROME_PATH'
DRIVER = 'GODOT_AGENT_CHROMEDRIVER_PATH'
PACKAGES = {'mint22': ('chromium',), 'debian': ('chromium', 'chromium-driver')}
_CHROMIUM, _DRIVER = '/usr/bin/chromium', '/usr/bin/chromedriver'
_PKEXEC, _APT = '/usr/bin/pkexec', '/usr/bin/apt-get'
# Startup discovery may have populated CHROME itself, before packages were installed.
auto_chrome = None


def _release():
    try: return platform.freedesktop_os_release()
    except OSError: return {}


def plan_id():
    release = _release()
    if release.get('ID') == 'debian': return 'debian'
    if (release.get('ID') == 'linuxmint' and release.get('VERSION_ID','').split('.')[0] == '22'
            and release.get('UBUNTU_CODENAME') == 'noble'): return 'mint22'
    return None


def _executable(path):
    return bool(path and Path(path).is_absolute() and Path(path).is_file() and os.access(path, os.X_OK))


def _explicit():
    chrome = os.environ.get(CHROME)
    return bool((chrome and chrome != auto_chrome) or os.environ.get(DRIVER))


def _build(binary, label):
    try:
        output = subprocess.check_output([binary, '--version'], cwd='/', stdin=subprocess.DEVNULL,
                                         stderr=subprocess.DEVNULL, timeout=5)
    except (OSError, subprocess.SubprocessError): return None
    match = re.search(rb'^'+label+rb' (\d+\.\d+\.\d+)\.\d+\b', output, re.M)
    return match[1] if match else None


def system_pair():
    if _executable(_CHROMIUM) and _executable(_DRIVER):
        build = _build(_CHROMIUM, b'Chromium')
        if build and build == _build(_DRIVER, b'ChromeDriver'): return _CHROMIUM, _DRIVER
    return None


def browser_paths():
    if not _explicit() and plan_id():
        pair = system_pair()
        if pair: return pair
    return os.environ.get(CHROME) or _CHROMIUM, os.environ.get(DRIVER) or shutil.which('chromedriver')


def offer():
    plan = plan_id()
    if plan and not _explicit() and _executable(_PKEXEC) and _executable(_APT) and not system_pair(): return plan
    return None


class DependencyError(RuntimeError):
    def __init__(self, message):
        super().__init__(message)
        plan = offer()
        self.browser_setup = {'id':plan, 'packages':' '.join(PACKAGES[plan])} if plan else None


def install(expected):
    """Invoked only by the desktop helper entry. Arguments never select a command or package."""
    plan = plan_id()
    if not plan or expected != plan or _explicit(): return 1
    if system_pair(): return 0
    if not _executable(_PKEXEC) or not _executable(_APT): return 1
    argv = [_PKEXEC, '--disable-internal-agent', _APT, '--assume-yes', '--no-remove', 'install', *PACKAGES[plan]]
    env = {k:os.environ[k] for k in ('LANG','LC_MESSAGES','DISPLAY','WAYLAND_DISPLAY','XDG_RUNTIME_DIR',
                                      'DBUS_SESSION_BUS_ADDRESS','XAUTHORITY') if k in os.environ}
    try:
        code = subprocess.call(argv, cwd='/', env=dict(env, PATH='/usr/bin:/bin'), stdin=subprocess.DEVNULL,
                               umask=0o022)
    except OSError: return 1
    if code == 126: return 126  # polkit dialog dismissed
    return 0 if code == 0 and system_pair() else 1
