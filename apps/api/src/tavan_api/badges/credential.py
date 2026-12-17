"""Building and checking the OpenBadgeCredential (Open Badges 3.0 on VC Data Model 2.0).

The credential is secured as a VC-JWT (JWS compact, ``vc`` claim) and also served in its JSON-LD
form with a ``JwtProof2020`` proof carrying the same JWS, as Open Badges 3.0 describes. Nothing
about the holder's answers or exact score is in it: the level, the test version, the dates and the
issuer only (spec §3 "صفحه‌ی تأیید").
"""

import hashlib
from datetime import datetime
from typing import Any

import jwt

from tavan_api.badges.keys import IssuerKey

VC_CONTEXT = "https://www.w3.org/ns/credentials/v2"
OB_CONTEXT = "https://purl.imsglobal.org/spec/ob/v3p0/context-3.0.3.json"
SCHEMA_ID = (
    "https://purl.imsglobal.org/spec/ob/v3p0/schema/json/ob_v3p0_achievementcredential_schema.json"
)
LEVELS = {
    "basic": ("Basic", "پایه"),
    "intermediate": ("Intermediate", "متوسط"),
    "advanced": ("Advanced", "پیشرفته"),
}


def iso(at: datetime) -> str:
    return at.astimezone(tz=__import__("datetime").UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def identity_hash(email: str, salt: str) -> str:
    """OB 3.0 hashed identifier (``sha256$…``): the holder proves it is theirs by revealing the email."""
    return "sha256$" + hashlib.sha256((email.strip().lower() + salt).encode()).hexdigest()


def build(
    *,
    key: IssuerKey,
    base_url: str,
    api_url: str,
    badge_id: str,
    achievement: dict[str, Any],
    level: str,
    test_version: int,
    issued_at: datetime,
    expires_at: datetime,
    status_list_id: str,
    status_index: int,
    holder_email: str | None,
    salt: str,
    renews: str | None = None,
) -> dict[str, Any]:
    """The credential document (without proof)."""
    level_en, level_fa = LEVELS.get(level, (level.title(), level))
    credential_id = f"{base_url}/b/{badge_id}"
    achievement_id = f"{base_url}/achievements/{achievement['id']}"
    subject: dict[str, Any] = {
        "type": ["AchievementSubject"],
        "achievement": {
            "id": achievement_id,
            "type": ["Achievement"],
            "achievementType": "Badge",
            "name": achievement["name_en"],
            "description": f"Passed the Tavan assessment “{achievement['name_en']}” at the {level_en} level (test version {test_version}).",
            "criteria": {"narrative": achievement["criteria_md"]},
            "creator": {"id": key.did, "type": ["Profile"], "name": "Tavan"},
            "image": {
                "id": f"{api_url}/v1/badges/{badge_id}/image.png",
                "type": "Image",
                "caption": achievement["name_en"],
            },
            "alignment": [
                {
                    "type": ["Alignment"],
                    "targetName": a.get("name", a.get("uri", "")),
                    "targetUrl": a["uri"],
                    "targetFramework": a.get("framework", "ESCO"),
                    "targetType": "ext:Skill",
                }
                for a in achievement.get("alignment", [])
            ],
            "resultDescription": [
                {
                    "id": f"{achievement_id}#level",
                    "type": ["ResultDescription"],
                    "name": "Level",
                    "resultType": "RubricCriterionLevel",
                    "allowedValue": list(LEVELS),
                }
            ],
            "inLanguage": "fa",
            "otherIdentifier": [
                {
                    "type": "IdentifierEntry",
                    "identifier": achievement["id"],
                    "identifierType": "name",
                }
            ],
        },
        "result": [
            {
                "type": ["Result"],
                "resultDescription": f"{achievement_id}#level",
                "achievedLevel": level,
                "status": "Completed",
            }
        ],
    }
    if holder_email:
        subject["identifier"] = [
            {
                "type": "IdentityObject",
                "identityType": "emailAddress",
                "hashed": True,
                "identityHash": identity_hash(holder_email, salt),
                "salt": salt,
            }
        ]
    credential: dict[str, Any] = {
        "@context": [VC_CONTEXT, OB_CONTEXT],
        "id": credential_id,
        "type": ["VerifiableCredential", "OpenBadgeCredential"],
        "name": f"{achievement['name_en']} — {level_en}",
        "issuer": {
            "id": key.did,
            "type": ["Profile"],
            "name": "Tavan (Resana AI)",
            "url": base_url,
            "image": {"id": f"{base_url}/icon.svg", "type": "Image"},
        },
        "validFrom": iso(issued_at),
        "validUntil": iso(expires_at),
        "credentialSubject": subject,
        "credentialStatus": {
            "id": f"{api_url}/v1/status-lists/{status_list_id}#{status_index}",
            "type": "BitstringStatusListEntry",
            "statusPurpose": "revocation",
            "statusListIndex": str(status_index),
            "statusListCredential": f"{api_url}/v1/status-lists/{status_list_id}",
        },
        "credentialSchema": [{"id": SCHEMA_ID, "type": "1EdTechJsonSchemaValidator2019"}],
        "evidence": [
            {
                "type": ["Evidence"],
                "name": "Tavan assessment",
                "description": f"Proctor-free assessment, test version {test_version}; the result was reviewed by people where it was close to the cut score or flagged.",
                "narrative": level_fa,
            }
        ],
    }
    if renews:
        credential["relatedResource"] = [
            {"id": f"{base_url}/b/{renews}", "type": ["RelatedResource"], "name": "renews"}
        ]
    return credential


def sign(key: IssuerKey, credential: dict[str, Any]) -> str:
    """VC-JWT: the JWT claims mirror the credential (``iss``, ``jti``, ``nbf``, ``exp``) and carry it
    whole in ``vc``."""
    payload: dict[str, Any] = {
        "iss": key.did,
        "jti": credential["id"],
        "nbf": int(
            datetime.fromisoformat(credential["validFrom"].replace("Z", "+00:00")).timestamp()
        ),
        "vc": credential,
    }
    if "validUntil" in credential:
        payload["exp"] = int(
            datetime.fromisoformat(credential["validUntil"].replace("Z", "+00:00")).timestamp()
        )
    return key.sign(payload)


def with_proof(credential: dict[str, Any], jws: str) -> dict[str, Any]:
    """The JSON-LD form: the credential with a JwtProof2020 that carries the compact JWS."""
    return {**credential, "proof": {"type": "JwtProof2020", "jwt": jws}}


def decode(jws: str, key: IssuerKey, *, verify_exp: bool = False) -> dict[str, Any]:
    """Verify the JWS with the issuer's public key; returns the claims. Raises ``jwt.PyJWTError``."""
    public = jwt.PyJWK(key.public_jwk).key
    claims: dict[str, Any] = jwt.decode(
        jws,
        public,
        algorithms=[key.alg],
        options={"verify_exp": verify_exp, "verify_aud": False, "verify_nbf": False},
    )
    if claims.get("iss") != key.did:
        raise jwt.InvalidIssuerError("the credential was not issued by this issuer")
    return claims
