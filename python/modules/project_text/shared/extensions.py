"""Pure normalization for extension filters shared by tree and search."""


def normalize_only_exts(values):
    """Return a closed extension filter, accepting ``cs`` and ``.cs`` alike.

    Schema validation normally supplies a list of strings.  Keeping malformed
    values in the resulting set would still be safe, but treating non-string
    input as an empty filter makes direct domain calls fail closed as well.
    In particular, ``None`` and an empty list never become an unrestricted
    query.
    """
    if values is None:
        return None
    if not isinstance(values, (list, tuple, set, frozenset)):
        return frozenset()
    result = set()
    for value in values:
        if not isinstance(value, str):
            continue
        value = value.lower()
        result.add("." + value if value.isalnum() else value)
    return frozenset(result)
