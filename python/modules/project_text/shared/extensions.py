"""Pure normalization for extension filters shared by tree and search."""


def normalize_only_exts(values):
    """Only an omitted filter (None) leaves the permitted extensions unrestricted."""
    if values is None:
        return None
    if not isinstance(values, (list, tuple, set, frozenset)):
        return frozenset()
    result = set()
    for value in values:
        if not isinstance(value, str):
            return frozenset()
        suffix = value.removeprefix(".")
        # The tree represents extensionless files with ""; never select them by accident.
        if suffix and suffix == suffix.strip():
            result.add("." + suffix.lower())
    return frozenset(result)
