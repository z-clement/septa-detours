"""Clean free-text fields (locations, reason) into ``CleanText | None``."""


def clean_text(raw: str) -> str | None:
    """Trim and collapse whitespace; blank input means "not given".

    ``"22nd  &  Chestnut "`` gives ``"22nd & Chestnut"``; ``""`` and
    ``"   "`` give ``None``. Inner runs collapse because they're typing
    slips and match compares street names (``SourceText`` keeps the
    original). ``str.split()`` splits on any Unicode whitespace, the set
    ``CleanText`` rejects at the ends, so the result always fits it.
    Never raises: blank is normal (a missing ``location_end``, say).
    """
    return " ".join(raw.split()) or None
