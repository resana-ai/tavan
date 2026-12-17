"""The issuer's signing key, from configuration (``TAVAN_BADGE_SIGNING_KEY``, a base64 PKCS#8 PEM
from Vault), and the ``did:web`` document that publishes its public half.

RS256 is the algorithm every Open Badges 3.0 verifier must support; ES256 and EdDSA keys work too.
There is no key in the repository: dev keys are generated into the untracked env file, and in tests
a fresh one is made per run.
"""

import base64
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519, rsa

from tavan_api.settings import Settings, get_settings


@dataclass(frozen=True)
class IssuerKey:
    private_pem: bytes
    alg: str
    kid: str  # the verification method id: ``did:web:…#key-1``
    did: str
    public_jwk: dict[str, Any]

    def sign(self, payload: dict[str, Any], headers: dict[str, Any] | None = None) -> str:
        return jwt.encode(
            payload,
            self.private_pem,
            algorithm=self.alg,
            headers={"kid": self.kid, "typ": "JWT", **(headers or {})},
        )


def _algorithm(key: Any) -> tuple[str, Any]:
    if isinstance(key, rsa.RSAPrivateKey):
        return "RS256", jwt.algorithms.RSAAlgorithm
    if isinstance(key, ec.EllipticCurvePrivateKey):
        return "ES256", jwt.algorithms.ECAlgorithm
    if isinstance(key, ed25519.Ed25519PrivateKey):
        return "EdDSA", jwt.algorithms.OKPAlgorithm
    raise ValueError("unsupported signing key type (use RSA, P-256 or Ed25519)")


def load_key(settings: Settings) -> IssuerKey:
    raw = settings.badge_signing_key
    if raw is None:
        raise RuntimeError("TAVAN_BADGE_SIGNING_KEY is not configured")
    pem = base64.b64decode(raw.get_secret_value())
    private = serialization.load_pem_private_key(pem, password=None)
    alg, algorithm = _algorithm(private)
    jwk = algorithm.to_jwk(private.public_key(), as_dict=True)
    kid = f"{settings.badge_issuer_did}#{settings.badge_key_id}"
    jwk.update({"kid": kid, "use": "sig", "alg": alg})
    return IssuerKey(
        private_pem=pem, alg=alg, kid=kid, did=settings.badge_issuer_did, public_jwk=jwk
    )


@lru_cache
def issuer_key() -> IssuerKey:
    return load_key(get_settings())


def did_document(key: IssuerKey, *, base_url: str) -> dict[str, Any]:
    """The ``did:web`` document served at ``/.well-known/did.json``."""
    return {
        "@context": ["https://www.w3.org/ns/did/v1", "https://w3id.org/security/jwk/v1"],
        "id": key.did,
        "alsoKnownAs": [base_url],
        "verificationMethod": [
            {
                "id": key.kid,
                "type": "JsonWebKey",
                "controller": key.did,
                "publicKeyJwk": key.public_jwk,
            }
        ],
        "assertionMethod": [key.kid],
        "authentication": [key.kid],
        "service": [
            {
                "id": f"{key.did}#verify",
                "type": "TavanBadgeVerification",
                "serviceEndpoint": f"{base_url}/api/v1/badges/verify",
            }
        ],
    }
