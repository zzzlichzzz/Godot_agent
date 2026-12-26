"""Module-owned structural read port; implementations belong to substrate."""
from typing import Callable, Iterable, Protocol, runtime_checkable

# Consume the filtered snapshot inside its lifetime. None marks a skipped source.
Lookup = Callable[[Iterable[tuple[str, str | None]], bool], str]


@runtime_checkable
class Librarian(Protocol):
    def answer(self, query: str, budget_chars: int, *, allow_addons: bool = False,
               allow_self_edit: bool = False, target: str | None = None,
               lookup: Lookup | None = None) -> str: ...
