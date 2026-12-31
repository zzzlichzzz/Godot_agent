"""substrate/editor/client.py - клиент моста: примитив в редактор и ответ.

Python только спрашивает, слушает GDScript (ADR-0007, R-14): здесь `port.json`,
кадры, handshake и один in-flight на соединение. Смысл ответа проверяет
модуль-вклад (`context.editor_context/domain`), схемы отдаёт словарь
примитивов, «сколько ждать и повторять» - `retry.py`. Сети наружу нет: адрес
моста только петлевой (SEC-03).
"""

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import socket
import threading

from python.kernel.errors import AppError, KINDS

from . import framing, retry, verbs_catalog
from .session import Session

#: Адрес моста: только петля (SEC-03, ADR-0007).
HOST = "127.0.0.1"
#: Переменная окружения с путём к `port.json` (в редакторе - `user://godot_agent/port.json`).
PORT_FILE_ENV = "GODOT_AGENT_PORT_FILE"
#: Сколько читать из сокета за раз.
CHUNK = 65536
_UNBOUND = object()


def _reason(exc):
    """Причина отказа из `details` - по ней решается, повторять ли вызов."""
    details = exc.details if isinstance(exc.details, dict) else {}
    return str(details.get("reason") or "")


class EditorClient:
    """Ленивый клиент: соединяется при первом `call`, а не при создании."""

    def __init__(self, port_file=None, *, project_root=None):
        self._port_file = (port_file if port_file is not None
                           else os.environ.get(PORT_FILE_ENV, ""))
        # Match ProjectSettings.globalize_path("res://").md5_text() in Godot.
        # This is a project identifier; the bridge still requires its own token.
        self._project = ""
        if project_root is not None:
            root = Path(os.path.abspath(project_root)).as_posix().rstrip("/") + "/"
            self._project = hashlib.md5(root.encode("utf-8"), usedforsecurity=False).hexdigest()
        self._sock = None
        self._session = None
        self._endpoint = None
        self._snapshot = None
        self._buffer = b""
        self._lock = threading.RLock()

    @contextmanager
    def snapshot_scope(self):
        """Keep the first successful read and all remaining frames in one session."""
        with self._lock:
            self._snapshot = _UNBOUND
            try:
                yield self._project
                self._refresh()
            finally:
                self._snapshot = None

    def call(self, verb, args=None):
        """Вызвать примитив: один in-flight, повторы только по политике `retry`."""
        with self._lock:
            tries = 0
            while True:
                try:
                    result = self._call_once(verb, args)
                    if self._snapshot is _UNBOUND:
                        self._snapshot = self._session
                    return result
                except AppError as exc:
                    # A late frame has no request id. Even after the last retry
                    # it must not be mistaken for the next call's reply.
                    again = tries < retry.attempts(_reason(exc))
                    if again or exc.kind == "engine_down":
                        self.close()
                    if not again:
                        raise
                    tries += 1

    def result_schema(self, verb):
        """Схема ответа примитива из словаря: модуль substrate не импортирует (R-11)."""
        return verbs_catalog.result_schema(verb)

    def verbs_version(self):
        """Версия словаря, которую клиент ждёт от сервера."""
        return verbs_catalog.version()

    def close(self):
        """Закрыть соединение; следующий `call` соединится заново."""
        with self._lock:
            sock, self._sock = self._sock, None
            self._session = None
            self._endpoint = None
            self._buffer = b""
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass

    # --- один вызов -----------------------------------------------------
    def _call_once(self, verb, args):
        sock, session = self._connect()
        sock.settimeout(retry.REPLY_TIMEOUT)
        try:
            sock.sendall(framing.encode(session.frame(verb, args)))
            reply = self._read(sock)
        except framing.FrameError as exc:
            raise AppError("engine_down", str(exc),
                           details={"reason": exc.reason}) from None
        except socket.timeout:
            raise AppError("engine_down", "мост не ответил на %r" % (verb,),
                           hint="Таймаут кадра: повтор один раз (retry.py)",
                           details={"reason": "timeout"}) from None
        except OSError:
            raise AppError("engine_down", "соединение с мостом оборвалось",
                           details={"reason": "truncated"}) from None
        self._drain(sock)
        return self._result(verb, reply)

    @staticmethod
    def _result(verb, reply):
        """`{"ok": true, "result": …}` либо отказ сервера с причиной."""
        result = reply.get("result")
        if reply.get("ok") is True and isinstance(result, dict):
            return result
        error = reply.get("error") if isinstance(reply.get("error"), dict) else {}
        kind = str(error.get("kind") or "engine_down")
        raise AppError(kind if kind in KINDS else "engine_down",
                       str(error.get("message") or "мост отказал в %r" % (verb,)),
                       hint="Коды: editor/bridge/dispatch/error_codes.gd",
                       details={"reason": str(error.get("reason") or "truncated")})

    # --- соединение -----------------------------------------------------
    def _refresh(self):
        try:
            info = self._read_port_file()
        except AppError:
            self.close()
            raise
        if self._endpoint != info:
            self.close()
        if self._snapshot is not None and self._snapshot is not _UNBOUND and self._snapshot is not self._session:
            raise AppError("engine_down", "соединение сменилось во время чтения снимка",
                           details={"reason": "session_changed"})
        if self._project and info["project_hash"] and self._project != info["project_hash"]:
            raise AppError("engine_down", "мост другого проекта", details={"reason": "wrong_project"})
        return info

    def _connect(self):
        info = self._refresh()
        if self._sock is not None and self._session is not None:
            return self._sock, self._session
        try:
            sock = socket.create_connection((HOST, info["port"]),
                                            retry.CONNECT_TIMEOUT)
        except OSError:
            raise AppError("engine_down", "мост не принимает соединения",
                           hint="Порт устарел или редактор закрыт (ADR-0007)",
                           details={"reason": "connect_failed"}) from None
        session = Session()
        try:
            sock.settimeout(retry.HANDSHAKE_TIMEOUT)
            sock.sendall(framing.encode(session.hello(
                info["token"], verbs_catalog.version(), self._project or info["project_hash"])))
            self._buffer = b""
            hello = self._read(sock)
            if hello.get("ok") is False:
                self._result("hello", hello)
            session.accept(hello)
        except framing.FrameError as exc:
            sock.close()
            raise AppError("engine_down", str(exc),
                           details={"reason": exc.reason}) from None
        except socket.timeout:
            sock.close()
            raise AppError("engine_down", "мост молчит на hello",
                           details={"reason": "timeout"}) from None
        except OSError:
            sock.close()
            raise AppError("engine_down", "мост оборвал handshake",
                           details={"reason": "truncated"}) from None
        except AppError:
            sock.close()
            raise
        self._sock, self._session, self._endpoint = sock, session, info
        return sock, session

    def _read_port_file(self):
        """Адрес и токен, которые записал редактор; нет файла - `no_bridge`."""
        if not self._port_file:
            raise AppError("unavailable", "адрес моста неизвестен",
                           hint="Редактор пишет user://godot_agent/port.json, "
                                "путь к нему - в %s" % PORT_FILE_ENV,
                           details={"reason": "no_bridge"})
        try:
            with open(self._port_file, "r", encoding="utf-8") as handle:
                info = json.load(handle)
        except (OSError, ValueError):
            raise AppError("unavailable", "мост не запущен: нет port.json",
                           details={"reason": "no_bridge"}) from None
        port = info.get("port") if isinstance(info, dict) else None
        if not isinstance(port, int) or isinstance(port, bool) or not 1 <= port <= 65535:
            raise AppError("unavailable", "port.json испорчен",
                           details={"reason": "no_bridge"})
        return {"port": port, "token": str(info.get("token") or ""),
                "project_hash": str(info.get("project_hash") or "")}

    def _read(self, sock):
        """Один кадр из сокета; обрыв посреди кадра - `truncated`, не битый JSON."""
        while True:
            obj, rest = framing.decode(self._buffer)
            if obj is not None:
                self._buffer = rest
                return obj
            chunk = sock.recv(CHUNK)
            if not chunk:
                raise AppError("engine_down", "мост закрыл соединение",
                               details={"reason": "truncated"})
            self._buffer += chunk

    def _drain(self, sock):
        """Ответ мог прийти дважды: второй кадр - мусор, его не тащим в следующий вызов."""
        try:
            sock.setblocking(False)
            while sock.recv(CHUNK):
                pass
        except (BlockingIOError, InterruptedError, OSError):
            pass
        finally:
            self._buffer = b""
            try:
                sock.settimeout(retry.REPLY_TIMEOUT)
            except OSError:
                pass
