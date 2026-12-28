# Running on the Resana Hire Stack (Core v2)

1. Core v2 serves `http://core.localhost:8080`; its manifest directory links Tavan's `deploy/resana/product.yaml`. After a change to the manifest (`uv run python -m tavan_api.manifest > deploy/resana/product.yaml`), validate it (`cd resana-core && uv run --frozen python scripts/sync_manifests.py --check ../tavan-temp`, and `python -m resana_core.tools.check_event_contracts contracts/events --manifest deploy/resana/product.yaml`) and reload Core once (`reload.sh`).
2. Start Tavan with the stack scripts: API (`:8700`), relay, grader, scheduler, sandbox, web (`tavan.localhost:3700`) and player (`tavan.localhost:3710`). Settings that differ from a laptop: `TAVAN_PLATFORM_MODE=http`, `TAVAN_OIDC_ISSUER=http://core.localhost:8080`, `TAVAN_OIDC_JWKS_URL=.../.well-known/jwks.json`, `TAVAN_PLATFORM_CLIENT_ID=tavan-api` with its dev secret, `TAVAN_CORE_REGISTER=false`.
3. Sign in as the demo person on Core (`/signin`), open `http://tavan.localhost:3700`, and drive the flow: build an assessment from a role template, invite a candidate with a link, take it in the player, read the report.
4. Through Core's MCP gateway (`/mcp`, a token for the resource `http://core.localhost:8080/mcp`): `tavan.list_assessments` runs; `tavan.invite_to_assessment` is `outward` and answers `pending_approval` until a person decides in Core.
5. Events: `rpk topic consume tavan.attempt` shows CloudEvents with `tenantid`, `source` = the public URL.

Core's cookie names (`resana_*`) are never used by Tavan; its own are `tavan_session`, `tavan_org`, `tavan_oidc`, `tavan_player_session`, `tavan_at_<attempt>`, `tavan_dv_<attempt>`.
