"""Byte-preserving text patches for the transaction editor."""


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
    normalized = source.replace("\r\n", "\n").replace("\r", "\n")
    search = operation["search"]
    count = normalized.count(search)
    if count != 1:
        return None, count
    start = normalized.index(search)
    end = start + len(search)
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
    return bom + candidate.encode("utf-8"), count
