import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt
import pyotp
from cryptography.fernet import Fernet, InvalidToken

from app.config import settings


MFA_CHALLENGE_MINUTES = 5
MFA_SETUP_MINUTES = 10
RECOVERY_CODE_COUNT = 10


class MfaConfigurationError(RuntimeError):
    pass


def _fernet() -> Fernet:
    key = settings.mfa_encryption_key
    if not key:
        raise MfaConfigurationError("MFA_ENCRYPTION_KEY is not configured")
    try:
        return Fernet(key.encode("utf-8"))
    except (ValueError, TypeError) as exc:
        raise MfaConfigurationError("MFA_ENCRYPTION_KEY is invalid") from exc


def encrypt_mfa_secret(secret: str) -> str:
    return _fernet().encrypt(secret.encode("utf-8")).decode("ascii")


def decrypt_mfa_secret(ciphertext: str) -> str:
    try:
        return _fernet().decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except (InvalidToken, UnicodeDecodeError, ValueError) as exc:
        raise MfaConfigurationError("Stored MFA secret cannot be decrypted") from exc


def generate_totp_secret() -> str:
    return pyotp.random_base32()


def build_provisioning_uri(secret: str, email: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=email, issuer_name="Didban Newsroom")


def verify_totp_counter(
    secret: str,
    code: str,
    *,
    last_counter: int | None = None,
    now: datetime | None = None,
    window: int = 1,
) -> int | None:
    if not code.isdigit() or len(code) != 6:
        return None
    totp = pyotp.TOTP(secret)
    current_counter = (
        totp.timecode(now.astimezone(timezone.utc) if now.tzinfo else now.replace(tzinfo=timezone.utc))
        if now is not None
        else totp.timecode(datetime.now(timezone.utc))
    )
    for candidate in range(current_counter + window, current_counter - window - 1, -1):
        if last_counter is not None and candidate <= last_counter:
            continue
        if hmac.compare_digest(totp.generate_otp(candidate), code):
            return candidate
    return None


def verify_totp(secret: str, code: str, *, now: datetime | None = None) -> bool:
    return verify_totp_counter(secret, code, now=now) is not None


def generate_recovery_codes() -> tuple[list[str], list[str]]:
    raw_codes = [secrets.token_urlsafe(16) for _ in range(RECOVERY_CODE_COUNT)]
    return raw_codes, [digest_recovery_code(code) for code in raw_codes]


def digest_recovery_code(code: str) -> str:
    normalized = code.strip()
    return hmac.new(
        settings.jwt_secret_key.encode("utf-8"),
        normalized.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def create_mfa_challenge(user_id: str) -> tuple[str, str, datetime]:
    now = datetime.now(timezone.utc)
    challenge_id = str(uuid4())
    expires_at = now + timedelta(minutes=MFA_CHALLENGE_MINUTES)
    payload = {
        "sub": user_id,
        "jti": challenge_id,
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "iat": now,
        "nbf": now,
        "exp": expires_at,
        "typ": "mfa_challenge",
    }
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm="HS256")
    return token, challenge_id, expires_at


def decode_mfa_challenge(token: str) -> dict:
    payload = jwt.decode(
        token,
        settings.jwt_secret_key,
        algorithms=["HS256"],
        issuer=settings.jwt_issuer,
        audience=settings.jwt_audience,
        options={"require": ["sub", "jti", "iss", "aud", "iat", "nbf", "exp"]},
    )
    if payload.get("typ") != "mfa_challenge":
        raise jwt.InvalidTokenError("Unexpected token type")
    return payload
