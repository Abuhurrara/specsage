"""Random secrets. Only their hashes are stored, so a leaked database cannot be used to sign in.

A plain SHA-256 is enough here because the secrets are long and random. Passwords are not, and
use Argon2 instead.
"""

import hashlib
import hmac
import secrets

API_KEY_PREFIX = "specsage_"


def new_token() -> str:
    return secrets.token_urlsafe(32)


def new_api_key() -> str:
    return API_KEY_PREFIX + new_token()


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def csrf_token(session_token: str) -> str:
    """Bound to one session. Pages on other sites cannot read it, so they cannot send it."""
    return hmac.new(session_token.encode(), b"csrf", hashlib.sha256).hexdigest()


def csrf_matches(session_token: str, supplied: str) -> bool:
    return hmac.compare_digest(csrf_token(session_token).encode(), supplied.encode())
