"""Keyed hashing and field encryption for personal data at rest.

- ``contact_key`` — HMAC-SHA256 of a normalised phone/email with a per-tenant key: finds
  duplicates without storing or exposing the raw value (e.g. "already referred" checks).
- ``FieldCipher`` — AES-256-GCM for fields that must be readable later by authorised people only
  (bank IBAN, national id, a candidate's contact before consent). Keys come from Vault via settings.
"""

import base64
import hashlib
import hmac
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

_VERSION = b"v1"


def derive_key(secret: bytes, *context: str) -> bytes:
    """Derive a 32-byte sub-key (e.g. per tenant) from the service secret with HMAC-SHA256."""
    return hmac.new(secret, "\x1f".join(context).encode(), hashlib.sha256).digest()


def contact_key(secret: bytes, tenant_id: str, value: str) -> str:
    """Deterministic, tenant-scoped key for a normalised contact value."""
    key = derive_key(secret, "contact", tenant_id)
    return hmac.new(key, value.encode(), hashlib.sha256).hexdigest()


class FieldCipher:
    """AES-256-GCM with a random nonce; the tenant id is bound as associated data."""

    def __init__(self, secret: bytes) -> None:
        self._secret = secret

    def _aead(self, tenant_id: str) -> AESGCM:
        return AESGCM(derive_key(self._secret, "field", tenant_id))

    def encrypt(self, tenant_id: str, plaintext: str) -> str:
        nonce = os.urandom(12)
        sealed = self._aead(tenant_id).encrypt(nonce, plaintext.encode(), tenant_id.encode())
        return base64.urlsafe_b64encode(_VERSION + nonce + sealed).decode()

    def decrypt(self, tenant_id: str, token: str) -> str:
        raw = base64.urlsafe_b64decode(token.encode())
        if raw[:2] != _VERSION:
            raise ValueError("unknown ciphertext version")
        nonce, sealed = raw[2:14], raw[14:]
        return self._aead(tenant_id).decrypt(nonce, sealed, tenant_id.encode()).decode()


def token_hash(token: str) -> str:
    """Store only the hash of bearer-like links (candidate status pages, signing links)."""
    return hashlib.sha256(token.encode()).hexdigest()


# --- contributor pseudonyms (spec §5: ``contributor_hash``) ---------------------------------------

PURPOSES = frozenset({"salary", "review", "interview", "vote", "report", "access", "suggestion"})


def contributor_hash(key: bytes, purpose: str, user_id: str) -> str:
    """The pseudonym of a user for one kind of contribution: HMAC-SHA256, 32 hex characters.

    The same person has a different pseudonym for a salary, a review, a vote and so on, so a copy
    of one table does not link a person's contributions across tables. A caller who knows the
    user id (the user themself, or a DSR) recomputes it; nobody can go the other way without the
    :class:`LinkVault`.
    """
    if purpose not in PURPOSES:
        raise ValueError(f"unknown pseudonym purpose: {purpose}")
    return hmac.new(
        derive_key(key, "contributor", purpose), user_id.encode(), hashlib.sha256
    ).hexdigest()[:32]


def fingerprint(key: bytes, kind: str, value: str) -> str:
    """A keyed hash of a network or device signal (kept 90 days for anti-fraud, never the raw value)."""
    return hmac.new(derive_key(key, "signal", kind), value.encode(), hashlib.sha256).hexdigest()[
        :32
    ]


class LinkVault:
    """Encrypts the user id inside a ``ContributorLink`` with a key of its own (spec §4).

    The key is separate from the pseudonym key and from the field cipher: reading the links needs
    this vault, which only the DSR, the author notifications and the two-person ``ops`` access path
    construct. ``context`` binds the ciphertext to its pseudonym, so a row cannot be moved.
    """

    def __init__(self, secret: bytes) -> None:
        self._cipher = FieldCipher(derive_key(secret, "link-vault"))

    def seal(self, contributor: str, user_id: str) -> str:
        return self._cipher.encrypt(contributor, user_id)

    def open(self, contributor: str, sealed: str) -> str:
        return self._cipher.decrypt(contributor, sealed)
