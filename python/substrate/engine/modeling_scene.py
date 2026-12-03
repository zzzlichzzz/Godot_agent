"""Allowlisted Godot serialization in an empty, owned scratch project, never a game."""
from base64 import b64decode
import json
from pathlib import Path
import struct
import subprocess
import tempfile
from threading import Lock
from python.kernel.errors import AppError
from python.kernel.limits import READ_TEXT_MAX_BYTES
from python.substrate.engine.godot_executable import engine

SCRIPT = Path(__file__).resolve().parents[3] / 'editor/core/modeling_scene_io.gd'
MAX_PACKET = 48 * 1024 * 1024


class ModelingScene:
    def __init__(self):
        self._lock = Lock()

    def serialize(self, spec):
        if (not isinstance(spec, dict) or not isinstance(spec.get('elements'), list)
                or len(spec['elements'])>1000):
            raise AppError('invalid_input', 'Неверная спецификация экспорта.')
        if not self._lock.acquire(blocking=False):
            raise AppError('unavailable', 'Сборка сцены уже выполняется; повторите после завершения.')
        try:
            return self._serialize(spec)
        finally:
            self._lock.release()

    @staticmethod
    def _serialize(spec):
        try:
            packet = json.dumps(dict(spec=spec,max_output_bytes=READ_TEXT_MAX_BYTES),
                                ensure_ascii=True,allow_nan=False,separators=(',',':')).encode('ascii')
        except (ValueError, TypeError):
            raise AppError('invalid_input', 'Спецификация сцены не является конечными JSON-данными.') from None
        if len(packet)>MAX_PACKET:
            raise AppError('invalid_input', 'Превышен бюджет сборки сцены.')
        try:
            with tempfile.TemporaryDirectory(prefix='godot-agent-modeling-') as scratch:
                (Path(scratch)/'project.godot').write_text('config_version=5\n','utf-8')
                with subprocess.Popen([engine(),'--headless','--no-header','--path',scratch,
                    '--script',str(SCRIPT)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,cwd=scratch,
                    creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as process:
                    try:
                        stdout, _ = process.communicate(struct.pack('<I',len(packet))+packet,timeout=30)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.communicate()
                        raise
                    returncode = process.returncode
        except (OSError, subprocess.TimeoutExpired):
            raise AppError('unavailable', 'Godot не завершил сборку сцены за 30 секунд.') from None
        lines = stdout.splitlines()
        payload = next((line[8:] for line in lines if line.startswith(b'GDMODEL:')), None)
        if payload is None or returncode!=0:
            kind = 'invalid_input' if b'GDMODEL_ERROR:limit' in lines or b'GDMODEL_ERROR:invalid' in lines else 'unavailable'
            raise AppError(kind, 'Godot не подтвердил сцену или превышен существующий файловый лимит.')
        try:
            raw = b64decode(payload, validate=True)
        except ValueError:
            raise AppError('unavailable', 'Повреждён ответ сериализатора сцены.') from None
        if len(raw)>READ_TEXT_MAX_BYTES or not raw.startswith(b'[gd_scene '):
            raise AppError('invalid_input', 'Сцена превышает существующий файловый лимит или имеет неверный формат.')
        return raw
