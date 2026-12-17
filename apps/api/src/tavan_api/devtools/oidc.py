"""A stand-in for "Sign in with Resana" for laptops, CI and Playwright: pick a persona, get a token.

It is a development tool, not a Core: it serves OIDC discovery, a JWKS, an authorize page that lists
the personas of the API's in-process Core stand-in (``tavan_api.platform.personas``), and a token
endpoint (authorization code with PKCE, password grant with the persona as the username, client
credentials). Tokens are RS256 and carry the scopes Tavan registers. Never run it outside dev.

    uv run python -m tavan_api.devtools.oidc --port 8790   # issuer http://localhost:8790/resana
"""

import argparse
import base64
import hashlib
import html
import secrets
import time
from typing import Annotated
from urllib.parse import urlencode

import jwt
import uvicorn
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import FastAPI, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from tavan_api.platform.personas import NAMES, PERSONAS

USER_SCOPES = [
    "tavan.attempts:write", "tavan.badges:read", "tavan.badges:write", "tavan.assessments:read", "tavan.assessments:write",
    "tavan.invitations:write", "tavan.results:read", "tavan.items:write", "tavan.reviews:write", "tavan.org:admin", "tavan.sandbox:write",
]  # fmt: skip
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
KID = "dev-" + secrets.token_hex(4)
CODES: dict[str, dict[str, str]] = {}


def _b64(n: int) -> str:
    return (
        base64.urlsafe_b64encode(n.to_bytes((n.bit_length() + 7) // 8, "big")).rstrip(b"=").decode()
    )


def build(issuer: str, audience: str) -> FastAPI:
    app = FastAPI(title="Tavan dev identity", docs_url=None, redoc_url=None)

    def mint(sub: str, scope: str, ttl: int = 3600, **extra: object) -> str:
        now = int(time.time())
        claims = {
            "iss": issuer,
            "aud": audience,
            "sub": sub,
            "iat": now,
            "exp": now + ttl,
            "scope": scope,
            "name": NAMES.get(sub, sub),
            **extra,
        }
        return jwt.encode(claims, KEY, algorithm="RS256", headers={"kid": KID})

    def scopes_for(persona: str) -> str:
        return " ".join([*USER_SCOPES, "tavan.ops"] if persona == "usr_ops" else USER_SCOPES)

    @app.get("/resana/.well-known/openid-configuration")
    def discovery(request: Request) -> dict[str, object]:
        base = str(request.base_url).rstrip("/") + "/resana"
        return {"issuer": issuer, "authorization_endpoint": f"{base}/authorize", "token_endpoint": f"{base}/token", "jwks_uri": f"{base}/jwks", "end_session_endpoint": f"{base}/logout", "response_types_supported": ["code"], "code_challenge_methods_supported": ["S256"]}  # fmt: skip

    @app.get("/resana/jwks")
    def jwks() -> dict[str, object]:
        numbers = KEY.public_key().public_numbers()
        return {
            "keys": [
                {
                    "kty": "RSA",
                    "use": "sig",
                    "alg": "RS256",
                    "kid": KID,
                    "n": _b64(numbers.n),
                    "e": _b64(numbers.e),
                }
            ]
        }

    @app.get("/resana/authorize", response_model=None)
    def authorize(
        redirect_uri: str,
        state: str = "",
        code_challenge: str = "",
        persona: Annotated[str | None, Query()] = None,
    ) -> HTMLResponse | RedirectResponse:
        if persona is not None:
            return _redirect(persona, redirect_uri, state, code_challenge)
        items = "".join(
            f'<li><a href="?{html.escape(urlencode({"redirect_uri": redirect_uri, "state": state, "code_challenge": code_challenge, "persona": uid}))}">{html.escape(str(p["name"]))} <small>({uid})</small></a></li>'
            for uid, p in PERSONAS.items()
        )
        return HTMLResponse(f'<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8"><title>Sign in (dev)</title><body style="font-family:sans-serif;max-width:32rem;margin:3rem auto"><h1>ورود با رسانا (آزمایشی)</h1><ul>{items}</ul></body></html>')  # fmt: skip

    def _redirect(persona: str, redirect_uri: str, state: str, challenge: str) -> RedirectResponse:
        if persona not in PERSONAS:
            raise HTTPException(400, "unknown persona")
        code = secrets.token_urlsafe(24)
        CODES[code] = {"sub": persona, "challenge": challenge}
        return RedirectResponse(
            f"{redirect_uri}?{urlencode({'code': code, 'state': state})}", status_code=302
        )

    @app.post("/resana/token")
    def token(
        grant_type: Annotated[str, Form()],
        code: Annotated[str, Form()] = "",
        code_verifier: Annotated[str, Form()] = "",
        username: Annotated[str, Form()] = "",
        scope: Annotated[str, Form()] = "",
    ) -> JSONResponse:
        if grant_type == "authorization_code":
            grant = CODES.pop(code, None)
            if grant is None:
                return JSONResponse({"error": "invalid_grant"}, status_code=400)
            if (
                grant["challenge"]
                and base64.urlsafe_b64encode(hashlib.sha256(code_verifier.encode()).digest())
                .rstrip(b"=")
                .decode()
                != grant["challenge"]
            ):
                return JSONResponse({"error": "invalid_grant"}, status_code=400)
            persona = grant["sub"]
        elif grant_type == "password" and username in PERSONAS:
            persona = username
        elif grant_type == "client_credentials":
            return JSONResponse(
                {
                    "access_token": mint("tavan", scope or "platform", token_type="service"),
                    "token_type": "Bearer",
                    "expires_in": 3600,
                }
            )
        else:
            return JSONResponse({"error": "unsupported_grant_type"}, status_code=400)
        return JSONResponse(
            {
                "access_token": mint(persona, scopes_for(persona)),
                "token_type": "Bearer",
                "expires_in": 3600,
            }
        )

    @app.get("/resana/logout")
    def logout(post_logout_redirect_uri: str = "/") -> RedirectResponse:
        return RedirectResponse(post_logout_redirect_uri, status_code=302)

    return app


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8790)
    parser.add_argument("--audience", default="tavan")
    parser.add_argument("--issuer", default=None)
    args = parser.parse_args()
    uvicorn.run(
        build(args.issuer or f"http://localhost:{args.port}/resana", args.audience),
        host="0.0.0.0",
        port=args.port,
        log_level="warning",
    )


if __name__ == "__main__":
    main()
