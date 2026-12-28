"""Runtime product identity comes from the same manifest shipped with the addon."""
import configparser
from pathlib import Path

from python.formats.addon_release import version


def version_from_manifest(path):
    config = configparser.ConfigParser(interpolation=None)
    with Path(path).open('r', encoding='utf-8') as source:
        config.read_file(source)
    if not config.has_option('plugin', 'version'):
        raise ValueError('Addon manifest has no plugin version')
    value = config.get('plugin', 'version').strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
        value = value[1:-1].strip()
    version(value)
    return value


def addon_version():
    """Read plugin.cfg from the source root or PyInstaller onefile bundle."""
    return version_from_manifest(Path(__file__).resolve().parents[2] / 'plugin.cfg')
