"""Split source utf-8-sig replacement decoder, including native partial-BOM behavior."""
import codecs


def decode(raw):
    decoder = codecs.getincrementaldecoder('utf-8-sig')(errors='replace')
    return decoder.decode(raw, final=True)


def normalized(raw):
    return decode(raw).replace('\r\n', '\n').replace('\r', '\n')
