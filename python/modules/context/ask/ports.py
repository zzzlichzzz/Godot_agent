"""Module-owned structural read port; implementations belong to substrate."""
from typing import Callable, Iterable, Protocol, runtime_checkable

# Consume the filtered snapshot inside its lifetime. None marks a skipped source.
Scripts = Iterable[tuple[str, str | None]]
Lookup = Callable[[Scripts, bool], str]
Reference = Callable[[Scripts, bool, Callable[[], Scripts]], str | None]


@runtime_checkable
class Librarian(Protocol):
    def answer(self, query: str, budget_chars: int, *, allow_addons: bool = False,
               allow_self_edit: bool = False, target: str | None = None,
               lookup: Lookup | None = None, reference: Reference | None = None,
               file_match: Callable[[str], bool] | None = None) -> str: ...
