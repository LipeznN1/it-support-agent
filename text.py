"""Shared text helpers."""
import unicodedata


def normalize(s) -> str:
    """Lowercase, without accents: 'Café' -> 'cafe'."""
    s = unicodedata.normalize("NFKD", str(s))
    return "".join(c for c in s if not unicodedata.combining(c)).lower().strip()
