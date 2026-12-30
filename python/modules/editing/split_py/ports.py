"""Consumer-owned filesystem and WAL seams for split planning/application."""
import json
from typing import Protocol, runtime_checkable

from .domain import arch


@runtime_checkable
class FileSystem(Protocol):
    def is_file(self, rel: str) -> bool: ...
    def exists(self, rel: str) -> bool: ...
    def read_raw(self, rel: str) -> bytes: ...
    def list_files(self) -> list[str]: ...


@runtime_checkable
class Journal(Protocol):
    def write_prepared(self, plan: dict, detail: dict | None = None) -> None: ...


def read_map(fs: FileSystem, prefix, policy):
    """Use the same optional architecture map for planning and confirmation."""
    rel = prefix + 'docs/architecture_map.json'
    try:
        raw = None if policy.deny_reason(rel) else json.loads(fs.read_raw(rel).decode('utf-8-sig'))
    except (OSError, ValueError):
        raw = None
    return arch.load_map(raw)
