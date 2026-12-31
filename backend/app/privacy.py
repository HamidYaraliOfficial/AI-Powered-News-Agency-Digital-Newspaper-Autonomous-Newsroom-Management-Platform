from cryptography.fernet import Fernet, InvalidToken

from app.config import settings


def _cipher() -> Fernet:
    if not settings.tip_pii_encryption_key:
        raise RuntimeError("Private tip encryption is not configured.")
    try:
        return Fernet(settings.tip_pii_encryption_key.encode("utf-8"))
    except (ValueError, TypeError) as exc:
        raise RuntimeError("Private tip encryption key is invalid.") from exc


def encrypt_private(value: str | None) -> str | None:
    if value is None:
        return None
    return _cipher().encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_private(value: str | None) -> str | None:
    if value is None:
        return None
    try:
        return _cipher().decrypt(value.encode("ascii")).decode("utf-8")
    except InvalidToken as exc:
        raise RuntimeError("Private tip data cannot be decrypted with the configured key.") from exc
