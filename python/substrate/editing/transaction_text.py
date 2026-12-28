"""Exact transaction patches, preserving the original encoding and EOLs for C#."""


def _overlapping_count(text, search):
    """Count every start position in linear time, even for long repeated strings."""
    if len(search) == 1:
        return text.count(search)
    # KMP: after a match, retain its longest suffix that can start the next one.
    prefix = [0] * len(search)
    matched = 0
    for i in range(1, len(search)):
        while matched and search[i] != search[matched]:
            matched = prefix[matched - 1]
        if search[i] == search[matched]:
            matched += 1
        prefix[i] = matched
    matched = count = 0
    for char in text:
        while matched and char != search[matched]:
            matched = prefix[matched - 1]
        if char == search[matched]:
            matched += 1
        if matched == len(search):
            count += 1
            matched = prefix[matched - 1]
    return count


def _source_offset(source, normalized_offset):
    offset = 0
    for _ in range(normalized_offset):
        offset += 2 if source.startswith("\r\n", offset) else 1
    return offset


def patch_text_bytes(raw, operation):
    """Return candidate bytes and match count; None count means non-UTF-8."""
    try:
        source = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None, None
    csharp = operation["path"].casefold().endswith(".cs")
    normalized = source.replace("\r\n", "\n")
    if csharp:
        normalized = normalized.replace("\r", "\n")
    search = operation["search"]
    # A nonempty request may have become empty during input sanitization.
    start = normalized.find(search) if search else -1
    if start < 0:
        return None, 0
    if normalized.find(search, start + 1) >= 0:
        return None, _overlapping_count(normalized, search)
    end = start + len(search)
    if not csharp:
        # Retain the existing UTF-8/CRLF normalization for other file types.
        return (normalized[:start] + operation["replace"] + normalized[end:]).encode("utf-8"), 1
    crlf = source.count("\r\n")
    lf = source.count("\n") - crlf
    cr = source.count("\r") - crlf
    styles = ("\r\n", "\n", "\r")
    counts = (crlf, lf, cr)
    newline = styles[max(range(3), key=counts.__getitem__)] if any(counts) else "\n"
    replacement = operation["replace"].replace("\r\n", "\n").replace("\r", "\n").replace("\n", newline)
    candidate = source[:_source_offset(source, start)] + replacement
    candidate += source[_source_offset(source, end):]
    bom = b"\xef\xbb\xbf" if raw.startswith(b"\xef\xbb\xbf") else b""
    return bom + candidate.encode("utf-8"), 1
