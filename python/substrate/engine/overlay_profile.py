"""Disposable editor profile for one process of a structural preview (ADR-0148)."""
import os
from pathlib import Path
import sys
import tempfile

from python.kernel.errors import AppError


_SYSTEM = ('SYSTEMROOT', 'WINDIR', 'LANG', 'LC_ALL', 'PATH', 'PATHEXT',
           'DOTNET_ROOT', 'DOTNET_ROOT_X64', 'DOTNET_ROOT_X86', 'DOTNET_ROOT_ARM64',
           'DOTNET_HOST_PATH', 'DOTNET_MSBUILD_SDK_RESOLVER_CLI_DIR')
_PROFILE = ('HOME', 'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'TEMP', 'TMP', 'TMPDIR',
            'XDG_DATA_HOME', 'XDG_CONFIG_HOME', 'XDG_CACHE_HOME', 'XDG_STATE_HOME', 'DOTNET_CLI_HOME')


def _check_editor(binary):
    # Self-contained EditorPaths ignores both the OS profile and XDG overrides.
    folder = Path(binary).resolve().parent
    locations = [folder]
    if sys.platform == 'darwin' and folder.name == 'MacOS' and folder.parent.name == 'Contents':
        locations.append(folder.parent.parent.parent)
    for location in locations:
        for marker in ('._sc_', '_sc_'):
            try:
                (location / marker).lstat()
            except FileNotFoundError:
                continue
            raise AppError('unavailable', 'Self-contained Godot не позволяет изолировать профиль предпросмотра.',
                           hint='Укажите обычную установку той же версии Godot в GODOT_AGENT_GODOT_BIN.',
                           details=dict(reason='self_contained_editor'))


def editor_environment(binary, project):
    _check_editor(binary)
    # Both editions of 4.8 name an incompatible cache editor_doc_cache-4.8.res.
    # Keep even the second launch independent of the first. The enclosing
    # TemporaryDirectory owns cleanup on success, timeout and failed startup.
    home = tempfile.mkdtemp(prefix='home-', dir=project.parent)
    env = {key: os.environ[key] for key in _SYSTEM if key in os.environ}
    env.update(dict.fromkeys(_PROFILE, home))
    env.update(GODOT_AGENT_OVERLAY_ROOT=str(project), DOTNET_CLI_TELEMETRY_OPTOUT='1',
               DOTNET_NOLOGO='1', DOTNET_CLI_WORKLOAD_UPDATE_NOTIFY_DISABLE='1')
    return env
