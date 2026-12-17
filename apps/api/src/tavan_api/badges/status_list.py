"""W3C Bitstring Status List v1.0: a gzip-compressed, base64url-encoded bitstring where bit *i*
(counting from the most significant bit of the first byte) says whether the credential with
``statusListIndex`` *i* is revoked. 131 072 bits is the specification's minimum list size, which
keeps one holder's revocation from being guessable from a small list."""

import base64
import gzip

from tavan_api.models.badges import STATUS_LIST_SIZE


def new_bits() -> bytes:
    return bytes(STATUS_LIST_SIZE // 8)


def get_bit(bits: bytes, index: int) -> bool:
    return bool(bits[index // 8] & (0x80 >> (index % 8)))


def set_bit(bits: bytes, index: int, value: bool = True) -> bytes:
    if not 0 <= index < STATUS_LIST_SIZE:
        raise IndexError(index)
    data = bytearray(bits)
    mask = 0x80 >> (index % 8)
    data[index // 8] = (data[index // 8] | mask) if value else (data[index // 8] & ~mask & 0xFF)
    return bytes(data)


def encode(bits: bytes) -> str:
    """Multibase base64url (no padding), prefix ``u``."""
    return "u" + base64.urlsafe_b64encode(gzip.compress(bits, mtime=0)).decode().rstrip("=")


def decode(encoded: str) -> bytes:
    if not encoded.startswith("u"):
        raise ValueError("encodedList must be multibase base64url (prefix u)")
    raw = encoded[1:]
    return gzip.decompress(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))
