"""Freedesktop per-user directories; relative XDG overrides are not valid."""
from pathlib import Path


def _base(env, key, default):
    raw = Path(env.get(key) or '')
    if raw.is_absolute():
        return raw
    home = Path(env.get('HOME') or Path.home())
    if not home.is_absolute():
        raise ValueError('An absolute home directory is required')
    return home / default


def data_home(env):
    return _base(env, 'XDG_DATA_HOME', '.local/share')


def state_home(env):
    return _base(env, 'XDG_STATE_HOME', '.local/state')
