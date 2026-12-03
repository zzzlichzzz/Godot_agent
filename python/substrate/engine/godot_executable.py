"""One local Godot resolver shared by file IO and isolated scene serialization."""
import os
import shutil
from python.kernel.errors import AppError


class MissingGodot(AppError):
    def __init__(self):
        super().__init__('unavailable', 'Не найден Godot. Запустите сервер из панели Godot или укажите путь к редактору в GODOT_AGENT_GODOT_BIN.')


def engine():
    binary = os.environ.get('GODOT_AGENT_GODOT_BIN') or shutil.which('godot4') or shutil.which('godot')
    if not binary or not os.path.isabs(binary) or not os.path.isfile(binary):
        raise MissingGodot()
    return binary
